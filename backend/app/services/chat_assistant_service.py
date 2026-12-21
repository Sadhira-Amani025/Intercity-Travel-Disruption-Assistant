import json
import re
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.chat_assistant import ChatMessage, ChatSession, ConversationContext
from app.models.recovery_plan import RecoveryPlan
from app.models.search_history import AlternativeRoute, DisruptionSearch
from app.models.trip import Trip
from app.schemas.chat_assistant import (
    AssistantChatTurnResponse,
    ChatMessageSchema,
    ChatSessionStateResponse,
    ConversationContextSchema,
)
from app.schemas.journey_recovery import (
    AlternativeRouteCardSchema,
    BookedTrainJourneyRequest,
    DisruptionDetectionResult,
    PreferredMode,
)
from app.services.ai_recovery_agent import rank_routes
from app.services.disruption_detector import detect_train_disruption
from app.services.route_search_engine import web_item_to_route_card
from app.services.web_search_service import run_web_search_for_modes

_NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
}

_BAD_CITY_TOKENS = {
    "go",
    "want",
    "need",
    "travel",
    "get",
    "find",
    "search",
    "alternative",
    "alternatives",
    "routes",
    "route",
    "options",
    "option",
    "trains",
    "train",
    "buses",
    "bus",
    "flights",
    "flight",
    "unable",
    "how",
    "trying",
    "plan",
    "book",
    "switch",
    "me",
}


def _fmt_dur(minutes: int) -> str:
    if not minutes or minutes <= 0:
        return "Check Portal"
    hrs, mins = divmod(int(minutes), 60)
    return f"{hrs}h {mins}m" if hrs > 0 else f"{mins}m"


def _fmt_fare(fare: float) -> str:
    return f"₹{fare:,.0f}" if fare and fare > 0 else "Check on Provider Website"


def _clean_city_phrase(raw: str) -> str:
    words = [w for w in re.sub(r"[^a-zA-Z\s]", " ", raw).split() if w]
    while words and words[0].lower() in _BAD_CITY_TOKENS:
        words.pop(0)
    trailing_stops = {
        "on", "for", "tomorrow", "today", "train", "bus", "flight",
        "is", "was", "are", "were", "has", "been", "got",
        "cancelled", "canceled", "delayed", "suspended", "diverted", "late",
    }
    while words and words[-1].lower() in trailing_stops:
        words.pop()
    return " ".join(w.capitalize() for w in words[:4]).strip()


def _extract_entities(text: str) -> dict:
    """
    Deterministic rule + regex NLP entity & intent extractor fallback (no external LLM API key assumed).
    Extracts source, destination, train_number, travel_date, transport_modes, disruption_type, delay_minutes, ordinals.
    """
    raw = (text or "").strip()
    lower = raw.lower()

    source: Optional[str] = None
    destination: Optional[str] = None

    _STOP_LOOKAHEAD = (
        r"(?=\s+(?:on|by|via|tomorrow|today|next|for|using|with|in|at|after|before|"
        r"is|was|are|were|has|got|cancelled|canceled|delayed|suspended|diverted|late|"
        r"under|below|within)\b|[.,?!]|$)"
    )

    # 1. City pair extraction ("from X to Y", "between X and Y", or "X to Y")
    m_from = re.search(
        r"\bfrom\s+([A-Za-z][A-Za-z\s]{1,38}?)\s+to\s+([A-Za-z][A-Za-z\s]{1,38}?)"
        + _STOP_LOOKAHEAD,
        raw,
        re.I,
    )
    if m_from:
        s_cand = _clean_city_phrase(m_from.group(1))
        d_cand = _clean_city_phrase(m_from.group(2))
        if len(s_cand) >= 2 and len(d_cand) >= 2 and s_cand.lower() != d_cand.lower():
            source, destination = s_cand, d_cand
    else:
        m_btw = re.search(
            r"\bbetween\s+([A-Za-z][A-Za-z\s]{1,35}?)\s+and\s+([A-Za-z][A-Za-z\s]{1,35}?)"
            + _STOP_LOOKAHEAD,
            raw,
            re.I,
        )
        if m_btw:
            s_cand = _clean_city_phrase(m_btw.group(1))
            d_cand = _clean_city_phrase(m_btw.group(2))
            if len(s_cand) >= 2 and len(d_cand) >= 2 and s_cand.lower() != d_cand.lower():
                source, destination = s_cand, d_cand
        else:
            m_to = re.search(
                r"\b([A-Za-z][A-Za-z\s]{1,30}?)\s+(?:to|->)\s+([A-Za-z][A-Za-z\s]{1,30}?)"
                + _STOP_LOOKAHEAD,
                raw,
                re.I,
            )
            if m_to:
                s_words = m_to.group(1).strip().split()
                # Take up to last 2 non-stop words before "to"
                if len(s_words) > 2:
                    s_words = s_words[-2:]
                s_cand = _clean_city_phrase(" ".join(s_words))
                d_cand = _clean_city_phrase(m_to.group(2))
                if (
                    len(s_cand) >= 2
                    and len(d_cand) >= 2
                    and s_cand.lower() not in _BAD_CITY_TOKENS
                    and s_cand.lower() != d_cand.lower()
                ):
                    source, destination = s_cand, d_cand

    # 1b. Single-endpoint extraction fallback ("to reach Hyderabad" or "from Karimnagar")
    if not source and not destination:
        m_reach = re.search(
            r"\b(?:to reach|reach|to go to|towards)\s+([A-Za-z][A-Za-z\s]{1,35}?)"
            r"(?=\s+(?:on|by|via|tomorrow|today|next|for|using|with|before|after)\b|[.,?!]|$)",
            raw,
            re.I,
        )
        if m_reach:
            d_cand = _clean_city_phrase(m_reach.group(1))
            if len(d_cand) >= 2 and d_cand.lower() not in _BAD_CITY_TOKENS:
                destination = d_cand
        else:
            m_src_only = re.search(
                r"\bfrom\s+([A-Za-z][A-Za-z\s]{1,35}?)"
                r"(?=\s+(?:on|by|via|tomorrow|today|next|for|using|with|before|after)\b|[.,?!]|$)",
                raw,
                re.I,
            )
            if m_src_only:
                s_cand = _clean_city_phrase(m_src_only.group(1))
                if len(s_cand) >= 2 and s_cand.lower() not in _BAD_CITY_TOKENS:
                    source = s_cand

    # 2. Travel date extraction
    travel_date: Optional[str] = None
    m_iso = re.search(r"\b(202\d-\d{2}-\d{2})\b", raw)
    if m_iso:
        travel_date = m_iso.group(1)
    elif "day after tomorrow" in lower:
        travel_date = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")
    elif "tomorrow" in lower:
        travel_date = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    elif "today" in lower:
        travel_date = datetime.now().strftime("%Y-%m-%d")

    # 3. Train number extraction (avoid 4-digit years like 2025-2030)
    train_number: Optional[str] = None
    for num_match in re.finditer(r"\b(\d{4,5})\b", raw):
        cand_num = num_match.group(1)
        if cand_num in {"2024", "2025", "2026", "2027", "2028", "2029", "2030"}:
            continue
        train_number = cand_num
        break

    # 4. Requested alternative transport modes (avoid treating "my train is cancelled" or "Train 17058" as an alternative-mode restriction)
    modes: list[PreferredMode] = []
    explicit_alt_mode_request = bool(
        re.search(r"\b(only|show|find|prefer|alternative|alternatives|suggest|search)\b", lower)
    )
    mentions_booked_disruption = bool(
        re.search(r"\b(my\s+(?:train|bus|flight)|cancell?ed|delay(?:ed)?|suspended|diverted|missed connection)\b", lower)
        or re.fullmatch(r"(?:train\s*)?\d{4,5}[.!?\s]*", lower)
    )
    if not mentions_booked_disruption or explicit_alt_mode_request:
        if re.search(r"\b(trains?|rail|railway|irctc|express)\b", lower):
            modes.append("Train")
        if re.search(r"\b(bus|buses|rtc|coach|redbus|abhibus)\b", lower):
            modes.append("Bus")
        if re.search(r"\b(flights?|air|plane|indigo|fly|airport)\b", lower):
            modes.append("Flight")

    # 5. Disruption & delay minutes (supports cancellation, delay, missed connection, suspended, route change)
    disruption_type: Optional[str] = None
    delay_minutes = 0
    if re.search(r"\bcancell?ed\b|\bcancellation\b", lower):
        disruption_type = "Cancelled"
    elif "missed connection" in lower:
        disruption_type = "Missed Connection"
    elif re.search(r"\bsuspend(ed)?\b|\bsuspension\b", lower):
        disruption_type = "Suspended"
    elif re.search(r"\broute change(d)?\b|\bdiverted\b|\bdiversion\b", lower):
        disruption_type = "Route Change"
    elif re.search(r"\bdelay(ed)?\b|\blate\b", lower):
        disruption_type = "Delayed"
        m_hrs = re.search(
            r"(\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight)\s*(?:hrs?|hours?)",
            lower,
        )
        m_mins = re.search(r"(\d+)\s*(?:mins?|minutes?)", lower)
        if m_hrs:
            val_str = m_hrs.group(1)
            hrs_val = float(_NUMBER_WORDS.get(val_str, val_str))
            delay_minutes += int(round(hrs_val * 60))
        if m_mins:
            delay_minutes += int(m_mins.group(1))
        if delay_minutes == 0:
            delay_minutes = 60

    # 5b. Budget, arrival deadline, departure preference, direct-only preference
    max_budget: Optional[float] = None
    m_budget = re.search(
        r"(?:under|below|within|max(?:imum)?\s*budget|budget(?:\s*of)?)\s*(?:rs\.?|inr|₹)?\s*(\d{2,6})",
        lower,
    )
    if m_budget:
        max_budget = float(m_budget.group(1))

    arrive_by_time: Optional[str] = None
    m_arr_by = re.search(
        r"(?:before|by|reach before|arrive before|arrive by)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b",
        lower,
    )
    if m_arr_by:
        hh = int(m_arr_by.group(1))
        mm = int(m_arr_by.group(2) or 0)
        ampm = m_arr_by.group(3)
        if ampm == "pm" and hh < 12:
            hh += 12
        elif ampm == "am" and hh == 12:
            hh = 0
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            arrive_by_time = f"{hh:02d}:{mm:02d}"

    departure_pref: Optional[str] = None
    for slot in ("early morning", "morning", "afternoon", "evening", "night"):
        if slot in lower:
            departure_pref = slot
            break

    direct_only = bool(
        re.search(r"\b(direct trains?|direct bus(?:es)?|direct flights?|direct routes?|non[- ]?stop)\b", lower)
        and "reject" not in lower
        and "exclud" not in lower
    )

    # 6. Ordinal indices referenced ("first", "second", "third", "option 1, 2, or 3", etc.)
    ordinals: list[int] = []
    ordinal_patterns = [
        (r"\b(first|1st|option\s*#?1)\b", 0),
        (r"\b(second|2nd|option\s*#?2)\b", 1),
        (r"\b(third|3rd|option\s*#?3)\b", 2),
        (r"\b(fourth|4th|option\s*#?4)\b", 3),
        (r"\b(fifth|5th|option\s*#?5)\b", 4),
        (r"\b(sixth|6th|option\s*#?6)\b", 5),
        (r"\b(seventh|7th|option\s*#?7)\b", 6),
        (r"\b(eighth|8th|option\s*#?8)\b", 7),
        (r"\b(ninth|9th|option\s*#?9)\b", 8),
    ]
    found_pos: list[tuple[int, int]] = []
    for pat, idx_val in ordinal_patterns:
        for m in re.finditer(pat, lower):
            found_pos.append((m.start(), idx_val))

    # Also catch option lists like "explain option 1, 2, or 3" or "compare 1 and 2"
    if any(
        k in lower
        for k in ("option", "options", "explain", "compare", "between", "vs", "versus", "choice", "choices")
    ):
        sanitized = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", lower)
        sanitized = re.sub(r"\b\d{1,2}:\d{2}\b", " ", sanitized)
        sanitized = re.sub(r"\b\d{1,2}\s*(?:am|pm)\b", " ", sanitized)
        sanitized = re.sub(r"(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d+)?", " ", sanitized)
        sanitized = re.sub(r"\b\d+\s*(?:hours?|hrs?|hr|mins?|minutes?|days?)\b", " ", sanitized)
        sanitized = re.sub(r"\b\d{2,}\b", " ", sanitized)
        for m in re.finditer(r"\b([1-9])\b", sanitized):
            found_pos.append((m.start(), int(m.group(1)) - 1))

    found_pos.sort(key=lambda x: x[0])
    for _, idx_val in found_pos:
        if idx_val not in ordinals:
            ordinals.append(idx_val)

    return {
        "source": source,
        "destination": destination,
        "travel_date": travel_date,
        "train_number": train_number,
        "modes": modes,
        "disruption_type": disruption_type,
        "delay_minutes": delay_minutes,
        "max_budget": max_budget,
        "arrive_by_time": arrive_by_time,
        "departure_pref": departure_pref,
        "direct_only": direct_only,
        "ordinals": ordinals,
        "is_all_modes": any(
            k in lower for k in ("all options", "all modes", "show all", "everything", "reset filter")
        ),
    }


def _classify_intent(
    text: str,
    entities: dict,
    has_current_routes: bool,
    route_id: Optional[str] = None,
) -> str:
    if route_id:
        return "explain_recommendation"
    lower = (text or "").lower()
    if any(
        k in lower
        for k in (
            "why were other routes rejected",
            "why other routes rejected",
            "why routes rejected",
            "why was this route rejected",
            "why was a direct",
            "why was the direct",
            "why rejected",
            "why excluded",
            "rejected options",
            "excluded options",
        )
    ):
        return "explain_rejections"
    if any(
        k in lower
        for k in (
            "feasible",
            "feasibility",
            "enough transfer time",
            "is this connection",
            "is connection",
            "make the connection",
            "can i catch",
            "transfer interval",
        )
    ):
        return "feasibility_check"
    if any(
        k in lower
        for k in (
            "why do you recommend",
            "why recommended",
            "why did you recommend",
            "why this option",
            "why is this recommended",
            "why recommend",
            "why suggest",
        )
    ):
        return "explain_recommendation"
    if "compare" in lower or "difference between" in lower or " vs " in lower or " versus " in lower:
        return "compare_options"
    if any(
        k in lower
        for k in (
            "explain the complete journey",
            "complete journey",
            "explain this route",
            "explain option",
            "explain about",
            "tell me about option",
            "details of option",
            "describe option",
            "what are the disadvantages",
            "disadvantages",
            "drawbacks",
            "pros and cons",
            "step by step",
        )
    ) or (
        ("explain" in lower or "about" in lower or "details" in lower)
        and (bool(entities.get("ordinals")) or "option" in lower or "route" in lower)
    ):
        return "explain_journey_details"
    if entities.get("arrive_by_time") and any(
        k in lower for k in ("can i reach", "reach before", "arrive before", "arrive by")
    ):
        return "deadline_check"
    if any(k in lower for k in ("save ", "bookmark", "add to plan", "add to recovery")):
        return "save_option"
    if any(k in lower for k in ("fewer transfers", "fewest transfers", "minimum transfers", "least transfers")):
        return "sort_transfers"
    if any(k in lower for k in ("fastest", "shortest", "quickest")):
        return "sort_fastest"
    if any(k in lower for k in ("cheapest", "lowest fare", "budget", "affordable")):
        return "sort_cheapest"
    if entities["disruption_type"]:
        return "disruption_recovery"
    if entities["source"] and entities["destination"]:
        return "live_route_search"
    if has_current_routes and entities["is_all_modes"]:
        return "reset_filter"
    if has_current_routes and entities["modes"] and not any(
        k in lower for k in ("refresh", "search live", "new search")
    ):
        return "mode_filter"
    if any(k in lower for k in ("find alternative", "alternative route", "search route", "refresh", "check live")):
        return "live_route_search"
    if any(k in lower for k in ("saved", "recovered", "recovery plan")):
        return "saved_plans_summary"
    if any(k in lower for k in ("book", "ticket", "seat", "website", "link", "availability")):
        return "booking_info"
    if (entities["modes"] or entities["source"] or entities["destination"]) and not has_current_routes:
        return "live_route_search"
    return "general_query"


def _saved_route_to_card(r: AlternativeRoute) -> AlternativeRouteCardSchema:
    mode_label = r.transport_mode or "Train"
    modes_used: list[PreferredMode] = [
        m for m in ("Train", "Bus", "Flight") if m.lower() in mode_label.lower()
    ] or ["Train"]
    booking_links: list[dict[str, str]] = []
    if r.booking_links_json:
        try:
            parsed = json.loads(r.booking_links_json)
            if isinstance(parsed, list):
                booking_links = parsed
        except Exception:
            pass
    if not booking_links and r.booking_url:
        booking_links = [{"provider": "Booking Portal", "mode": mode_label, "url": r.booking_url}]

    segments = []
    if r.segments_json:
        try:
            parsed_seg = json.loads(r.segments_json)
            if isinstance(parsed_seg, list):
                segments = parsed_seg
        except Exception:
            pass

    cat = r.route_category if r.route_category in ("Direct", "Connecting", "Multi-Modal") else (
        "Multi-Modal" if "+" in mode_label and len(modes_used) > 1 else "Connecting" if r.number_of_transfers > 0 else "Direct"
    )

    badges: list[str] = []
    if r.number_of_transfers == 0:
        badges.append("Direct")
    else:
        badges.append(cat)

    return AlternativeRouteCardSchema(
        route_id=f"hist-{r.search_id}-{r.id}",
        route_number=r.id,
        route_category=cat,  # type: ignore[arg-type]
        transport_mode=mode_label,
        transport_modes_used=modes_used,
        service_number=r.service_number or "",
        service_name_or_number=r.service_name,
        departure_location=r.source,
        destination_location=r.destination,
        departure_datetime=r.departure_time,
        arrival_datetime=r.arrival_time,
        estimated_arrival_time=r.arrival_time,
        total_duration_minutes=r.journey_duration,
        estimated_fare=r.estimated_fare,
        intermediate_stops=r.intermediate_stops or "",
        transfers_count=r.number_of_transfers,
        transfer_details=r.transfer_details or ("Direct route" if r.number_of_transfers == 0 else "Transfer"),
        connection_wait_minutes=0,
        is_combined_route=(cat == "Multi-Modal"),
        is_live_verified=False,
        data_source="Saved Search Snapshot",
        availability_status=r.availability_status,
        booking_url=r.booking_url,
        booking_links=booking_links,
        rank_score=0.0,
        rank_position=0,
        ranking_badges=badges,
        ai_explanation=r.ai_explanation or "",
        segments=segments,
    )


def _deserialize_routes(raw_json: Optional[str]) -> list[AlternativeRouteCardSchema]:
    if not raw_json:
        return []
    try:
        items = json.loads(raw_json)
        if not isinstance(items, list):
            return []
        return [AlternativeRouteCardSchema.model_validate(item) for item in items]
    except Exception:
        return []


def _plain_english(text: str) -> str:
    """Ensure chat messages render as clean, natural plain English without raw markdown asterisks."""
    if not text:
        return ""
    cleaned = text.replace("**", "")
    cleaned = re.sub(r'\*"([^"]+)"\*', r'"\1"', cleaned)
    return cleaned


def _serialize_message(msg: ChatMessage) -> ChatMessageSchema:
    meta: dict = {}
    if msg.metadata_json:
        try:
            meta = json.loads(msg.metadata_json)
        except Exception:
            meta = {}
    content = _plain_english(msg.content) if msg.role == "assistant" else msg.content
    return ChatMessageSchema(
        id=msg.id,
        role=msg.role,  # type: ignore[arg-type]
        content=content,
        routes=_deserialize_routes(msg.routes_json),
        used_live_search=bool(meta.get("used_live_search", False)),
        is_historical_data=bool(meta.get("is_historical_data", False)),
        intent=meta.get("intent"),
        feasibility_classification=meta.get("feasibility_classification"),
        created_at=msg.created_at,
    )


def _deserialize_json_list(raw_json: Optional[str]) -> list[dict]:
    if not raw_json:
        return []
    try:
        parsed = json.loads(raw_json)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


def _deserialize_json_dict(raw_json: Optional[str]) -> dict:
    if not raw_json:
        return {}
    try:
        parsed = json.loads(raw_json)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _serialize_context(ctx: ConversationContext) -> ConversationContextSchema:
    displayed = _deserialize_routes(ctx.current_routes_json)
    rejected = _deserialize_json_list(getattr(ctx, "rejected_routes_json", None))
    return ConversationContextSchema(
        selected_search_id=ctx.selected_search_id,
        source=ctx.source,
        destination=ctx.destination,
        travel_date=ctx.travel_date,
        train_number=ctx.train_number,
        disruption_status=ctx.disruption_status,
        delay_minutes=ctx.delay_minutes or 0,
        last_transport_filter=ctx.last_transport_filter,
        pending_clarification=ctx.pending_clarification,
        selected_route_id=getattr(ctx, "selected_route_id", None),
        max_budget=getattr(ctx, "max_budget", None),
        arrive_by_time=getattr(ctx, "arrive_by_time", None),
        departure_preference=getattr(ctx, "departure_preference", None),
        rejected_routes_count=len(rejected),
        displayed_routes_count=len(displayed),
    )


def _parse_hhmm(raw: Optional[str]) -> Optional[int]:
    """Parse clock time like '08:30', '2026-12-18 20:15', or '08:15 PM' into minutes since midnight."""
    text = (raw or "").strip()
    if not text or "~" in text or "multiple" in text.lower() or "check" in text.lower():
        return None
    m12 = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)\b", text, re.I)
    if m12:
        hh, mm = int(m12.group(1)), int(m12.group(2))
        ampm = m12.group(3).lower()
        if ampm == "pm" and hh < 12:
            hh += 12
        elif ampm == "am" and hh == 12:
            hh = 0
        return hh * 60 + mm if 0 <= hh <= 23 and 0 <= mm <= 59 else None
    m24 = re.search(r"\b(\d{2}):(\d{2})\b", text)
    if m24:
        hh, mm = int(m24.group(1)), int(m24.group(2))
        return hh * 60 + mm if 0 <= hh <= 23 and 0 <= mm <= 59 else None
    return None


def _parse_transfer_wait_minutes(route: AlternativeRouteCardSchema) -> Optional[int]:
    """Extract actual or scheduled connection waiting time in minutes if available."""
    if route.connection_wait_minutes and route.connection_wait_minutes > 0:
        return int(route.connection_wait_minutes)
    segs = route.segments or []
    if len(segs) >= 2:
        s0_arr_str = segs[0].arrival_datetime if hasattr(segs[0], "arrival_datetime") else (segs[0].get("arrival_datetime") if isinstance(segs[0], dict) else "")
        s1_dep_str = segs[1].departure_datetime if hasattr(segs[1], "departure_datetime") else (segs[1].get("departure_datetime") if isinstance(segs[1], dict) else "")
        t0 = _parse_hhmm(s0_arr_str)
        t1 = _parse_hhmm(s1_dep_str)
        if t0 is not None and t1 is not None:
            return t1 - t0
    combined = f"{route.transfer_details} {route.intermediate_stops}"
    m_wait = re.search(r"[~+]?(\d+)\s*m(?:in(?:s|utes?)?)?\s*(?:wait|layover|transfer)", combined, re.I)
    if m_wait:
        return int(m_wait.group(1))
    return None


def _evaluate_route_feasibility(
    route: AlternativeRouteCardSchema,
    min_transfer_minutes: int = 30,
) -> tuple[str, str]:
    """Classify route feasibility (FEASIBLE / POTENTIALLY FEASIBLE / NOT FEASIBLE / CANNOT VERIFY) using real route fields."""
    req_min = 45 if "Flight" in (route.transport_modes_used or []) else min_transfer_minutes
    transfers = int(route.transfers_count or 0)
    dep_clock = _parse_hhmm(route.departure_datetime)
    arr_clock = _parse_hhmm(route.arrival_datetime)
    is_live = bool(route.is_live_verified)

    if transfers == 0:
        if (route.total_duration_minutes or 0) <= 0 and dep_clock is None and arr_clock is None:
            return (
                "CANNOT VERIFY",
                f"Classification: CANNOT VERIFY\n\n"
                f"{route.service_name_or_number} is a direct service, but verified departure, arrival, and duration "
                f"details were not included in the search results. Please verify live timings and seats directly via "
                f"{route.data_source} before booking.",
            )
        if dep_clock is not None and arr_clock is not None and is_live:
            return (
                "FEASIBLE",
                f"Classification: FEASIBLE\n\n"
                f"{route.service_name_or_number} is a direct {route.transport_mode} service with 0 transfers "
                f"({route.departure_datetime} to {route.arrival_datetime}, estimated duration {_fmt_dur(route.total_duration_minutes)}). "
                f"Because there is no connecting layover, delay spillover between legs is avoided, though final seat availability "
                f"must still be verified on {route.data_source}.",
            )
        return (
            "POTENTIALLY FEASIBLE",
            f"Classification: POTENTIALLY FEASIBLE\n\n"
            f"{route.service_name_or_number} operates without transfers (0 transfers, estimated duration "
            f"{_fmt_dur(route.total_duration_minutes)}). However, exact fixed departure/arrival clock times are "
            f"currently listed as '{route.departure_datetime}', so feasibility depends on confirming your preferred departure "
            f"and seat availability on {route.data_source}.",
        )

    # Connecting / Multi-Modal evaluation
    wait_mins = _parse_transfer_wait_minutes(route)
    segs = route.segments or []
    different_hub_note = (
        "This connection transfers between surface transport and an airport terminal, requiring extra transit buffer."
        if "Flight" in (route.transport_modes_used or [])
        else f"Transfer takes place via {route.transfer_details}."
    )

    if wait_mins is not None and wait_mins < 0:
        return (
            "NOT FEASIBLE",
            f"Classification: NOT FEASIBLE\n\n"
            f"{route.service_name_or_number} shows a negative connection interval ({wait_mins} minutes), meaning "
            f"the first transport leg is scheduled to arrive after the connecting service departs.",
        )

    if wait_mins is not None and wait_mins < req_min:
        return (
            "NOT FEASIBLE",
            f"Classification: NOT FEASIBLE\n\n"
            f"The estimated transfer wait time ({wait_mins} minutes) is below the required minimum transfer interval "
            f"of {req_min} minutes for this {route.transport_mode} connection. A minor delay on the first leg would likely cause a missed connection.",
        )

    if wait_mins is not None and len(segs) >= 2:
        has_exact_leg_clocks = True
        for seg in segs[:2]:
            s_dep = seg.departure_datetime if hasattr(seg, "departure_datetime") else (seg.get("departure_datetime", "") if isinstance(seg, dict) else "")
            if _parse_hhmm(s_dep) is None:
                has_exact_leg_clocks = False
                break
        if has_exact_leg_clocks and is_live:
            return (
                "FEASIBLE",
                f"Classification: FEASIBLE\n\n"
                f"The connecting service departs {wait_mins} minutes after the first leg's scheduled arrival. "
                f"Based on the required {req_min}-minute transfer interval, this connection appears feasible under the available schedule "
                f"(total estimated duration {_fmt_dur(route.total_duration_minutes)}). {different_hub_note} "
                f"Still, watch for first-leg delays and verify live tickets on {route.data_source}.",
            )
        return (
            "POTENTIALLY FEASIBLE",
            f"Classification: POTENTIALLY FEASIBLE\n\n"
            f"This {route.transport_mode} option estimates a {wait_mins}-minute transfer buffer against the {req_min}-minute "
            f"minimum requirement (total estimated duration {_fmt_dur(route.total_duration_minutes)}). {different_hub_note} "
            f"Because exact fixed clock times for every leg depend on provider schedules ({route.departure_datetime}), "
            f"any first-leg delay could tighten the connection; verify both legs on {route.data_source} before booking.",
        )

    if (route.total_duration_minutes or 0) > 0:
        return (
            "POTENTIALLY FEASIBLE",
            f"Classification: POTENTIALLY FEASIBLE\n\n"
            f"This {route.transport_mode} journey requires {transfers} transfer(s) ({route.transfer_details}) with total "
            f"estimated duration {_fmt_dur(route.total_duration_minutes)}. Specific per-leg clock arrival and departure times "
            f"were not separately verified in the search results, so exact transfer waiting time and delay risk must be confirmed on {route.data_source}.",
        )

    return (
        "CANNOT VERIFY",
        f"Classification: CANNOT VERIFY\n\n"
        f"Feasibility cannot be confirmed for {route.service_name_or_number} because first-leg arrival time, "
        f"connecting departure time, and transfer wait intervals are not available in the retrieved data. "
        f"Check live schedules on {route.data_source}.",
    )


def _build_recommendation_explanation(
    route: AlternativeRouteCardSchema,
    ctx: ConversationContext,
    all_routes: list[AlternativeRouteCardSchema],
    rank_num: int,
) -> str:
    """Dynamically build a natural plain-English recommendation explanation grounded strictly in route facts."""
    src = route.departure_location or ctx.source or "your origin"
    dst = route.destination_location or ctx.destination or "your destination"
    status_desc = (ctx.disruption_status or "disrupted").lower()
    train_ref = f" Train {ctx.train_number}" if ctx.train_number else ""
    dur_str = _fmt_dur(route.total_duration_minutes)
    fare_str = _fmt_fare(route.estimated_fare)
    transfers = int(route.transfers_count or 0)
    wait_mins = _parse_transfer_wait_minutes(route)
    feas_status, _ = _evaluate_route_feasibility(route)

    # Suitability / why recommended
    reasons: list[str] = []
    if ctx.train_number and route.service_number != ctx.train_number:
        reasons.append(f"it gives you an active recovery alternative to your {status_desc}{train_ref}")
    else:
        reasons.append(f"it provides a {route.route_category.lower()} {route.transport_mode.lower()} connection between {src} and {dst}")

    if "Shortest Duration" in (route.ranking_badges or []):
        reasons.append(f"it currently offers the shortest estimated travel time ({dur_str})")
    if "Lowest Mentioned Fare" in (route.ranking_badges or []):
        reasons.append(f"it has the lowest mentioned fare ({fare_str})")
    if transfers == 0:
        reasons.append("it avoids transfer risk with a single direct leg")

    para1 = (
        f"I recommend Option #{rank_num} ({route.service_name_or_number}, {route.transport_mode}) because "
        + " and ".join(reasons)
        + "."
    )

    # Journey flow, duration, transfers & wait time
    if transfers == 0:
        para2 = (
            f"This is a direct journey from {src} to {dst} with 0 transfers and a total estimated duration of {dur_str}. "
            f"Departure schedule: {route.departure_datetime}; arrival estimate: {route.arrival_datetime}."
        )
    else:
        wait_note = f" with an estimated transfer wait time of about {wait_mins} minutes" if wait_mins else ""
        leg_notes = ""
        if route.segments and len(route.segments) >= 2:
            s1, s2 = route.segments[0], route.segments[1]
            s1_name = s1.service_name if hasattr(s1, "service_name") else s1.get("service_name", "Leg 1")
            s2_name = s2.service_name if hasattr(s2, "service_name") else s2.get("service_name", "Leg 2")
            leg_notes = f" Leg 1 uses {s1_name} and Leg 2 continues on {s2_name}."
        para2 = (
            f"You travel via {route.transfer_details}{wait_note}, bringing the total estimated journey duration to {dur_str} "
            f"with {transfers} transfer(s).{leg_notes}"
        )

    # Convenience & feasibility
    if transfers == 0:
        conv_note = f"Convenience & Feasibility ({feas_status}): Single-seat travel means no luggage or station transfer hassle. Estimated fare: {fare_str}."
    else:
        conv_note = f"Convenience & Feasibility ({feas_status}): Connecting services preserve reachability on your travel date, though changing vehicles/stations adds coordination effort. Estimated fare: {fare_str}."

    # Potential disadvantages (honest)
    disadvantages: list[str] = []
    if transfers > 0:
        disadvantages.append("requires changing services mid-way, so a delay on the first leg could affect your onward connection")
    if "Flight" in (route.transport_modes_used or []):
        disadvantages.append("involves airport transit and check-in lead times")
    if (route.estimated_fare or 0) <= 0:
        disadvantages.append("exact live fare was not listed in the web snippet and must be checked on the booking site")
    if not route.is_live_verified:
        disadvantages.append("comes from a previously saved search snapshot rather than a live re-query")
    if "multiple" in (route.departure_datetime or "").lower() or "check" in (route.departure_datetime or "").lower():
        disadvantages.append("exact departure slot depends on choosing an available timing on the provider portal")
    disadvantages.append("live seat availability is not guaranteed until verified on the official portal")

    para4 = "Potential disadvantages: " + "; ".join(disadvantages) + "."

    # Reliability
    para5 = (
        "Information reliability: Please verify the latest timings, platform/boarding point, "
        "and seat availability on the official booking website before purchasing tickets."
    )

    return "\n\n".join([para1, para2, conv_note, para4, para5])


def _format_option_detail_explanation(
    target: AlternativeRouteCardSchema,
    rank_num: int,
) -> str:
    """Build a clear natural-language explanation for a specific route option."""
    dur_str = _fmt_dur(target.total_duration_minutes)
    fare_str = _fmt_fare(target.estimated_fare)
    transfers = int(target.transfers_count or 0)
    feas_c, feas_reason = _evaluate_route_feasibility(target)

    lines = [
        f"Option #{rank_num}: {target.service_name_or_number} ({target.transport_mode} — {target.route_category})",
        (
            f"This option covers {target.departure_location} to {target.destination_location}, "
            f"departing at {target.departure_datetime} and arriving around {target.arrival_datetime} "
            f"(estimated duration: {dur_str})."
        ),
        (
            f"Transfers & Wait Time: {'Direct journey with 0 transfers' if transfers == 0 else f'{transfers} transfer(s) ({target.transfer_details})'}. "
            f"Estimated Fare: {fare_str}."
        ),
    ]
    if target.segments:
        leg_parts: list[str] = []
        for s_idx, seg in enumerate(target.segments, start=1):
            s_mode = seg.mode if hasattr(seg, "mode") else seg.get("mode", "")
            s_svc = seg.service_name if hasattr(seg, "service_name") else seg.get("service_name", "")
            s_dep = seg.departure_location if hasattr(seg, "departure_location") else seg.get("departure_location", "")
            s_dst = seg.destination_location if hasattr(seg, "destination_location") else seg.get("destination_location", "")
            s_dtime = seg.departure_datetime if hasattr(seg, "departure_datetime") else seg.get("departure_datetime", "")
            s_atime = seg.arrival_datetime if hasattr(seg, "arrival_datetime") else seg.get("arrival_datetime", "")
            leg_parts.append(f"Leg {s_idx} ({s_mode}): {s_dep} ({s_dtime}) to {s_dst} ({s_atime}) via {s_svc}")
        lines.append("Journey Legs: " + " | ".join(leg_parts))
    if target.intermediate_stops:
        lines.append(f"Intermediate Stops / Notes: {target.intermediate_stops}")
    lines.append(f"Feasibility ({feas_c}): {feas_reason}")
    lines.append(f"Source: {target.data_source}. Please verify live timings and seat availability on the booking site.")
    return "\n".join(lines)


def _build_route_summary(
    routes: list[AlternativeRouteCardSchema],
    source: str,
    destination: str,
) -> str:
    """Dynamic Section 8 conversational summary after route cards."""
    if not routes:
        return ""
    count = len(routes)
    lines = [
        f"Based on the available search results for {source} → {destination}, I found {count} alternative option(s):"
    ]
    for idx, r in enumerate(routes[:3], start=1):
        dur = _fmt_dur(r.total_duration_minutes)
        xfr = "direct (0 transfers)" if r.transfers_count == 0 else f"{r.transfers_count} transfer(s)"
        lines.append(
            f"Option {idx} offers a {r.transport_mode} journey ({r.service_name_or_number}, est. {dur}, {xfr})."
        )
    if count >= 2:
        lines.append(
            "You can ask Why Recommended?, compare Options 1 and 2, ask which is fastest, "
            "ask if a connection is feasible, or filter to a specific mode."
        )
    else:
        lines.append(
            "You can ask Why Recommended? or ask me to check feasibility and booking details."
        )
    return "\n".join(lines)


def _resolve_target_route(
    current_routes: list[AlternativeRouteCardSchema],
    all_routes: list[AlternativeRouteCardSchema],
    *,
    route_id: Optional[str] = None,
    ordinals: Optional[list[int]] = None,
    ctx_selected_route_id: Optional[str] = None,
    prefer_connecting: bool = False,
) -> tuple[Optional[AlternativeRouteCardSchema], int]:
    pool = current_routes or all_routes
    if not pool:
        return None, 0
    if route_id:
        for idx, r in enumerate(pool, start=1):
            if r.route_id == route_id:
                return r, idx
        for idx, r in enumerate(all_routes, start=1):
            if r.route_id == route_id:
                return r, idx
    if ordinals:
        target_idx = ordinals[0]
        if 0 <= target_idx < len(pool):
            return pool[target_idx], target_idx + 1
    if prefer_connecting:
        for idx, r in enumerate(pool, start=1):
            if r.transfers_count > 0 or r.route_category in ("Connecting", "Multi-Modal"):
                return r, idx
    if ctx_selected_route_id:
        for idx, r in enumerate(pool, start=1):
            if r.route_id == ctx_selected_route_id:
                return r, idx
    return pool[0], 1


def _run_live_chat_search(
    db: Session,
    *,
    source: str,
    destination: str,
    journey_date: str,
    selected_modes: list[PreferredMode],
    train_number: Optional[str] = None,
    current_status: str = "Delayed",
    expected_departure: Optional[str] = None,
    max_budget: Optional[float] = None,
    direct_only: bool = False,
) -> tuple[DisruptionDetectionResult, list[AlternativeRouteCardSchema], list[dict]]:
    disruption = detect_train_disruption(
        db,
        train_number=train_number,
        train_name=None,
        from_station=source,
        to_station=destination,
        journey_date=journey_date,
        scheduled_departure="08:00",
        expected_departure=expected_departure,
        current_status=current_status,
    )
    geo, raw_web = run_web_search_for_modes(
        source=source,
        destination=destination,
        journey_date=journey_date,
        selected_modes=selected_modes,
        use_web_search=True,
        excluded_train_number=train_number,
    )
    allowed = set(selected_modes)
    seen_patterns: set[tuple] = set()
    candidates: list[AlternativeRouteCardSchema] = []
    rejected: list[dict] = []

    if train_number:
        rejected.append(
            {
                "route_label": f"Train {train_number}",
                "reason_code": "disrupted_original",
                "reason": (
                    f"Original Train {train_number} was excluded because it was reported as "
                    f"{current_status.lower()}."
                ),
            }
        )

    for idx, item in enumerate(raw_web, start=1):
        card = web_item_to_route_card(
            item,
            from_station=source,
            to_station=destination,
            journey_date=journey_date,
            geo=geo,
            idx=idx,
        )
        if not all(m in allowed for m in card.transport_modes_used):
            rejected.append(
                {
                    "route_label": card.service_name_or_number,
                    "reason_code": "mode_excluded",
                    "reason": (
                        f"{card.service_name_or_number} ({card.transport_mode}) was excluded because "
                        f"only [{', '.join(selected_modes)}] modes were requested."
                    ),
                }
            )
            continue
        if direct_only and card.transfers_count > 0:
            rejected.append(
                {
                    "route_label": card.service_name_or_number,
                    "reason_code": "direct_only",
                    "reason": (
                        f"{card.service_name_or_number} was excluded because it requires {card.transfers_count} "
                        f"transfer(s) and you asked for direct routes only."
                    ),
                }
            )
            continue
        if max_budget is not None and card.estimated_fare > 0 and card.estimated_fare > max_budget:
            rejected.append(
                {
                    "route_label": card.service_name_or_number,
                    "reason_code": "over_budget",
                    "reason": (
                        f"{card.service_name_or_number} was excluded because its estimated fare "
                        f"(₹{card.estimated_fare:,.0f}) exceeds your ₹{max_budget:,.0f} budget."
                    ),
                }
            )
            continue
        wait_mins = _parse_transfer_wait_minutes(card)
        req_min = 45 if "Flight" in (card.transport_modes_used or []) else 30
        if card.transfers_count > 0 and wait_mins is not None and wait_mins < req_min:
            reason_msg = (
                f"{card.service_name_or_number} was excluded because the first leg arrives after the connecting service departs."
                if wait_mins < 0
                else f"{card.service_name_or_number} was excluded because the transfer time ({wait_mins}m) is below the required {req_min}-minute minimum."
            )
            rejected.append(
                {
                    "route_label": card.service_name_or_number,
                    "reason_code": "insufficient_transfer",
                    "reason": reason_msg,
                }
            )
            continue

        if card.route_category == "Direct" and card.service_number.isdigit():
            pkey: tuple = ("Direct", card.transport_mode.lower(), card.service_number.lower())
        else:
            pkey = (card.route_category.lower(), card.transport_mode.lower())
        if pkey in seen_patterns:
            continue
        seen_patterns.add(pkey)
        candidates.append(card)

    dummy_req = BookedTrainJourneyRequest(
        train_number=train_number,
        from_station=source,
        to_station=destination,
        journey_date=journey_date,
        scheduled_departure="08:00",
        expected_departure=expected_departure,
        current_status=current_status,  # type: ignore[arg-type]
        selected_modes=selected_modes,
        max_budget=max_budget,
    )
    ranked = rank_routes(candidates, dummy_req, disruption)
    return disruption, ranked, rejected


def _save_card_to_recovery_plan(
    db: Session,
    user_id: int,
    card: AlternativeRouteCardSchema,
    travel_date: Optional[str],
) -> RecoveryPlan:
    src = card.departure_location[:120]
    dst = card.destination_location[:120]
    op_clean = card.service_name_or_number[:160]
    combo_value = card.transport_mode[:80]
    dep_clean = (card.departure_datetime or "Check Schedule")[:60]
    arr_clean = (card.arrival_datetime or "Check Website")[:60]
    primary_mode = card.transport_modes_used[0] if card.transport_modes_used else "Train"

    existing = (
        db.query(RecoveryPlan)
        .filter(
            RecoveryPlan.user_id == user_id,
            RecoveryPlan.source == src,
            RecoveryPlan.destination == dst,
            RecoveryPlan.operator_name == op_clean,
            RecoveryPlan.transport_combination == combo_value,
            RecoveryPlan.departure_time == dep_clean,
        )
        .first()
    )
    if existing:
        return existing

    trip = (
        db.query(Trip)
        .filter(Trip.user_id == user_id, Trip.source == src, Trip.destination == dst)
        .order_by(Trip.created_at.desc())
        .first()
    )
    if not trip:
        try:
            dep_dt = datetime.strptime(f"{(travel_date or datetime.now().strftime('%Y-%m-%d'))[:10]} 08:00", "%Y-%m-%d %H:%M")
        except Exception:
            dep_dt = datetime.utcnow()
        trip = Trip(
            user_id=user_id,
            source=src,
            destination=dst,
            travel_datetime=dep_dt,
            transport_type="Train",
            passenger_count=1,
            budget=max(float(card.estimated_fare or 0), 1000.0),
            carrier_name="Booked Journey",
            notes="Auto-linked via AI Recovery Assistant",
            status="Disrupted",
        )
        db.add(trip)
        db.flush()

    normalized_legs = [
        {
            "mode": seg.mode,
            "operator_name": seg.service_name[:160],
            "service_number": seg.service_number[:60],
            "origin_city": seg.departure_location[:120],
            "destination_city": seg.destination_location[:120],
            "stops": seg.intermediate_stops,
            "departure_time": seg.departure_datetime[:60],
            "arrival_time": seg.arrival_datetime[:60],
            "duration_minutes": max(0, seg.duration_minutes),
            "fare_per_passenger": float(seg.estimated_fare or 0),
            "service_status": seg.service_status[:120],
            "booking_url": seg.booking_url[:300],
        }
        for seg in (card.segments or [])
    ]

    plan = RecoveryPlan(
        user_id=user_id,
        trip_id=trip.id,
        disruption_id=None,
        source=src,
        destination=dst,
        recommended_mode=primary_mode[:40],
        transport_combination=combo_value,
        operator_name=op_clean,
        route_summary=f"{src} -> {dst}"[:300],
        departure_time=dep_clean,
        arrival_time=arr_clean,
        duration_minutes=max(1, int(card.total_duration_minutes or 60)),
        estimated_cost=float(card.estimated_fare or 0),
        transfer_locations=(card.transfer_details or "Direct (No transfer)")[:240],
        connection_waiting_minutes=int(card.connection_wait_minutes or 0),
        ranking_category=(card.ranking_badges[0] if card.ranking_badges else card.route_category)[:60],
        availability_status=card.availability_status[:180],
        booking_links_json=json.dumps(card.booking_links or []),
        legs_json=json.dumps(normalized_legs),
        feasibility_score=min(100, max(50, round(float(card.rank_score or 82)))),
        ai_rationale=(card.ai_explanation or "Saved via AI Recovery Assistant.")[:600],
        data_source_label=(card.data_source or "Live Web Search")[:160],
        status="Saved",
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


def _is_session_init_message(msg: ChatMessage) -> bool:
    if not msg.metadata_json:
        return False
    try:
        meta = json.loads(msg.metadata_json)
        return meta.get("intent") == "session_init"
    except Exception:
        return False


def get_or_create_chat_session(
    db: Session,
    user_id: int,
    search_id: Optional[int],
) -> ChatSession:
    """Restore existing persistent chat session or initialize one from saved search context."""
    saved_search: Optional[DisruptionSearch] = None
    if search_id is not None:
        saved_search = (
            db.query(DisruptionSearch)
            .filter(DisruptionSearch.id == search_id, DisruptionSearch.user_id == user_id)
            .first()
        )
        if not saved_search:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Saved journey not found for your account.",
            )

    query = db.query(ChatSession).filter(ChatSession.user_id == user_id)
    if search_id is None:
        session = query.filter(ChatSession.search_id.is_(None)).order_by(ChatSession.id.asc()).first()
    else:
        session = query.filter(ChatSession.search_id == search_id).order_by(ChatSession.id.asc()).first()

    if session and session.context:
        return session

    if not session:
        title = (
            f"{saved_search.source} -> {saved_search.destination} ({saved_search.journey_date})"
            if saved_search
            else "General Travel Recovery Assistant"
        )
        session = ChatSession(user_id=user_id, search_id=search_id, title=title[:200])
        db.add(session)
        db.flush()

    if saved_search:
        cards = [_saved_route_to_card(r) for r in (saved_search.alternative_routes or [])]
        cards_json = json.dumps([c.model_dump() for c in cards])
        ctx = ConversationContext(
            session_id=session.id,
            selected_search_id=saved_search.id,
            source=saved_search.source,
            destination=saved_search.destination,
            travel_date=saved_search.journey_date,
            train_number=(
                saved_search.train_number
                if saved_search.train_number and saved_search.train_number != "Not Specified"
                else None
            ),
            disruption_status=saved_search.disruption_status,
            delay_minutes=saved_search.delay_minutes or 0,
            last_transport_filter="ALL",
            all_routes_json=cards_json,
            current_routes_json=cards_json,
        )
        db.add(ctx)
    else:
        ctx = ConversationContext(
            session_id=session.id,
            selected_search_id=None,
            last_transport_filter="ALL",
            all_routes_json="[]",
            current_routes_json="[]",
        )
        db.add(ctx)

    db.commit()
    db.refresh(session)
    return session


def get_chat_session_state(
    db: Session, user_id: int, search_id: Optional[int]
) -> ChatSessionStateResponse:
    session = get_or_create_chat_session(db, user_id, search_id)
    ctx = session.context
    assert ctx is not None
    # Remove any legacy auto-generated session_init welcome bubbles
    stale_inits = [m for m in session.messages if _is_session_init_message(m)]
    if stale_inits:
        for m in stale_inits:
            db.delete(m)
        db.commit()
        db.refresh(session)
    return ChatSessionStateResponse(
        session_id=session.id,
        search_id=session.search_id,
        context=_serialize_context(ctx),
        messages=[_serialize_message(m) for m in session.messages if not _is_session_init_message(m)],
        current_routes=_deserialize_routes(ctx.current_routes_json),
    )


def clear_chat_session(
    db: Session, user_id: int, search_id: Optional[int]
) -> ChatSessionStateResponse:
    query = db.query(ChatSession).filter(ChatSession.user_id == user_id)
    if search_id is None:
        existing = query.filter(ChatSession.search_id.is_(None)).first()
    else:
        existing = query.filter(ChatSession.search_id == search_id).first()
    if existing:
        db.delete(existing)
        db.commit()

    fresh_session = ChatSession(
        user_id=user_id,
        search_id=None if search_id is None else search_id,
        title="General Travel Recovery Assistant",
    )
    db.add(fresh_session)
    db.flush()
    fresh_ctx = ConversationContext(
        session_id=fresh_session.id,
        selected_search_id=None,
        source=None,
        destination=None,
        travel_date=None,
        train_number=None,
        disruption_status=None,
        delay_minutes=0,
        last_transport_filter="ALL",
        pending_clarification=None,
        all_routes_json="[]",
        current_routes_json="[]",
        rejected_routes_json="[]",
        explanations_json=json.dumps({"__cleared__": True}),
    )
    db.add(fresh_ctx)
    db.commit()
    db.refresh(fresh_session)
    return ChatSessionStateResponse(
        session_id=fresh_session.id,
        search_id=fresh_session.search_id,
        context=_serialize_context(fresh_ctx),
        messages=[],
        current_routes=[],
    )


def _normalize_external_route_context(raw: dict) -> AlternativeRouteCardSchema:
    """Normalize a route card payload from Find Routes, Previous Searches, or Recovery Plans into AlternativeRouteCardSchema."""
    rid = str(raw.get("route_id") or (f"hist-{raw['id']}" if raw.get("id") else "") or raw.get("service_name_or_number") or raw.get("service_name") or "selected-route")
    mode_label = str(raw.get("transport_mode") or "Train")
    raw_modes = raw.get("transport_modes_used")
    if isinstance(raw_modes, list) and raw_modes:
        modes_used: list[PreferredMode] = [m for m in raw_modes if m in ("Train", "Bus", "Flight")] or ["Train"]
    else:
        modes_used = [m for m in ("Train", "Bus", "Flight") if m.lower() in mode_label.lower()] or ["Train"]

    transfers = int(raw.get("transfers_count") if raw.get("transfers_count") is not None else (raw.get("number_of_transfers") or 0))
    raw_cat = raw.get("route_category")
    cat = raw_cat if raw_cat in ("Direct", "Connecting", "Multi-Modal") else (
        "Multi-Modal" if "+" in mode_label and len(modes_used) > 1 else "Connecting" if transfers > 0 else "Direct"
    )
    svc_name = str(raw.get("service_name_or_number") or raw.get("service_name") or "Transport Option")
    dep_loc = str(raw.get("departure_location") or raw.get("source") or "Origin")
    dst_loc = str(raw.get("destination_location") or raw.get("destination") or "Destination")
    dep_dt = str(raw.get("departure_datetime") or raw.get("departure_time") or "Check Schedule")
    arr_dt = str(raw.get("arrival_datetime") or raw.get("arrival_time") or "Check Website")
    fare = max(0.0, float(raw.get("estimated_fare") or 0.0))
    dur = max(
        0,
        int(raw.get("total_duration_minutes") if raw.get("total_duration_minutes") is not None else (raw.get("journey_duration") or 0)),
    )
    raw_links = raw.get("booking_links") if isinstance(raw.get("booking_links"), list) else []
    booking_links: list[dict[str, str]] = [
        {
            "provider": str(link.get("provider") or raw.get("data_source") or "Booking Portal"),
            "mode": str(link.get("mode") or mode_label),
            "url": str(link.get("url") or raw.get("booking_url") or "https://www.irctc.co.in"),
        }
        for link in raw_links
        if isinstance(link, dict)
    ]
    booking_url = str(raw.get("booking_url") or (booking_links[0]["url"] if booking_links else "") or "https://www.irctc.co.in")
    if not booking_links:
        booking_links = [{"provider": str(raw.get("data_source") or "Booking Portal"), "mode": mode_label, "url": booking_url}]

    raw_segs = raw.get("segments") if isinstance(raw.get("segments"), list) else []
    segs: list[dict] = []
    for seg in raw_segs:
        if not isinstance(seg, dict):
            continue
        raw_seg_mode = str(seg.get("mode") or mode_label).lower()
        seg_mode: PreferredMode = (
            "Flight" if "flight" in raw_seg_mode else "Bus" if "bus" in raw_seg_mode else "Train"
        )
        segs.append(
            {
                "mode": seg_mode,
                "service_number": str(seg.get("service_number") or raw.get("service_number") or ""),
                "service_name": str(seg.get("service_name") or seg.get("operator_name") or svc_name),
                "departure_location": str(seg.get("departure_location") or seg.get("origin_city") or dep_loc),
                "destination_location": str(seg.get("destination_location") or seg.get("destination_city") or seg.get("destination") or dst_loc),
                "departure_datetime": str(seg.get("departure_datetime") or seg.get("departure_time") or dep_dt),
                "arrival_datetime": str(seg.get("arrival_datetime") or seg.get("arrival_time") or arr_dt),
                "duration_minutes": max(0, int(seg.get("duration_minutes") or seg.get("journey_duration") or 0)),
                "estimated_fare": max(0.0, float(seg.get("estimated_fare") or seg.get("fare_per_passenger") or 0.0)),
                "intermediate_stops": seg.get("intermediate_stops") or seg.get("stops"),
                "service_status": str(seg.get("service_status") or "Check on Provider Website"),
                "booking_url": str(seg.get("booking_url") or booking_url),
            }
        )

    badges = [str(b) for b in (raw.get("ranking_badges") or []) if b] if isinstance(raw.get("ranking_badges"), list) else []
    return AlternativeRouteCardSchema(
        route_id=rid,
        route_number=int(raw.get("route_number") or raw.get("rank_position") or 1),
        route_category=cat,  # type: ignore[arg-type]
        transport_mode=mode_label,
        transport_modes_used=modes_used,
        service_number=str(raw.get("service_number") or ""),
        service_name_or_number=svc_name,
        departure_location=dep_loc,
        destination_location=dst_loc,
        departure_datetime=dep_dt,
        arrival_datetime=arr_dt,
        estimated_arrival_time=str(raw.get("estimated_arrival_time") or arr_dt),
        total_duration_minutes=dur,
        estimated_fare=fare,
        intermediate_stops=str(raw.get("intermediate_stops") or ""),
        transfers_count=transfers,
        transfer_details=str(raw.get("transfer_details") or ("Direct route" if transfers == 0 else "Transfer")),
        connection_wait_minutes=int(raw.get("connection_wait_minutes") or 0),
        is_combined_route=(cat == "Multi-Modal"),
        is_live_verified=bool(raw.get("is_live_verified", False)),
        data_source=str(raw.get("data_source") or "Transport Provider"),
        availability_status=str(raw.get("availability_status") or "Check availability on official website"),
        booking_url=booking_url,
        booking_links=booking_links,
        rank_score=float(raw.get("rank_score") or 80.0),
        rank_position=int(raw.get("rank_position") or 1),
        ranking_badges=badges,
        ai_explanation=str(raw.get("ai_explanation") or ""),
        segments=segs,
    )


def process_chat_turn(
    db: Session,
    user_id: int,
    search_id: Optional[int],
    user_text: str,
    route_id: Optional[str] = None,
    route_context: Optional[dict] = None,
) -> AssistantChatTurnResponse:
    """Process a user query in either None Mode or Selected Journey Mode with full reasoning & explanations."""
    session = get_or_create_chat_session(db, user_id, search_id)
    ctx = session.context
    assert ctx is not None

    user_msg = ChatMessage(session_id=session.id, role="user", content=user_text.strip())
    db.add(user_msg)
    db.flush()

    all_routes = _deserialize_routes(ctx.all_routes_json)
    current_routes = _deserialize_routes(ctx.current_routes_json)
    rejected_routes = _deserialize_json_list(getattr(ctx, "rejected_routes_json", None))
    explanations_map = _deserialize_json_dict(getattr(ctx, "explanations_json", None))

    entities = _extract_entities(user_text)

    # Hydrate from latest DisruptionSearch only if user has NOT explicitly cleared chat
    if (
        not all_routes
        and search_id is None
        and not route_context
        and not explanations_map.get("__cleared__")
        and not (entities["source"] and entities["destination"])
    ):
        latest_search = (
            db.query(DisruptionSearch)
            .filter(DisruptionSearch.user_id == user_id)
            .order_by(DisruptionSearch.id.desc())
            .first()
        )
        if latest_search and latest_search.alternative_routes:
            hydrated = [_saved_route_to_card(r) for r in latest_search.alternative_routes]
            all_routes = hydrated
            current_routes = hydrated
            ctx.source = ctx.source or latest_search.source
            ctx.destination = ctx.destination or latest_search.destination
            ctx.travel_date = ctx.travel_date or latest_search.journey_date
            ctx.train_number = ctx.train_number or latest_search.train_number
            ctx.disruption_status = ctx.disruption_status or latest_search.disruption_status
            ctx.all_routes_json = json.dumps([r.model_dump() for r in hydrated])
            ctx.current_routes_json = ctx.all_routes_json

    if route_context:
        ext_card = _normalize_external_route_context(route_context)
        all_routes = [ext_card] + [r for r in all_routes if r.route_id != ext_card.route_id]
        current_routes = [ext_card] + [r for r in current_routes if r.route_id != ext_card.route_id]
        ctx.all_routes_json = json.dumps([r.model_dump() for r in all_routes])
        ctx.current_routes_json = json.dumps([r.model_dump() for r in current_routes])
        ctx.source = ext_card.departure_location
        ctx.destination = ext_card.destination_location
        ctx.pending_clarification = None
        explanations_map.pop("__cleared__", None)
        ctx.explanations_json = json.dumps(explanations_map)
        ctx.selected_route_id = ext_card.route_id
        route_id = ext_card.route_id

    # Resolve pending clarification cleanly if user supplies missing journey pieces
    if ctx.pending_clarification and not entities["disruption_type"]:
        if ctx.pending_clarification in ("cancelled", "cancelled_details"):
            entities["disruption_type"] = "Cancelled"
        elif ctx.pending_clarification == "delayed":
            entities["disruption_type"] = "Delayed"

    intent = _classify_intent(
        user_text,
        entities,
        has_current_routes=len(current_routes) > 0,
        route_id=route_id,
    )

    reply_text = ""
    returned_routes: list[AlternativeRouteCardSchema] = []
    used_live_search = False
    is_historical_data = False
    needs_clarification = False
    feasibility_classification: Optional[str] = None
    saved_plan_id: Optional[int] = None

    effective_source = entities["source"] or ctx.source
    effective_dest = entities["destination"] or ctx.destination
    effective_date = (
        entities["travel_date"]
        or ctx.travel_date
        or (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    )
    effective_train = entities["train_number"] or ctx.train_number
    if entities.get("max_budget") is not None:
        ctx.max_budget = entities["max_budget"]
    if entities.get("arrive_by_time"):
        ctx.arrive_by_time = entities["arrive_by_time"]
    if entities.get("departure_pref"):
        ctx.departure_preference = entities["departure_pref"]

    # Track whether user asked for an arrival deadline on a fresh route query
    if intent == "deadline_check" and (not current_routes or (entities["source"] and entities["destination"])):
        if effective_source and effective_dest:
            _, live_routes, rej = _run_live_chat_search(
                db,
                source=effective_source,
                destination=effective_dest,
                journey_date=effective_date,
                selected_modes=entities["modes"] or ["Train", "Bus", "Flight"],
                train_number=effective_train,
                current_status=ctx.disruption_status or "Delayed",
                max_budget=ctx.max_budget,
                direct_only=entities["direct_only"],
            )
            used_live_search = True
            ctx.source = effective_source
            ctx.destination = effective_dest
            ctx.travel_date = effective_date
            all_routes = live_routes
            current_routes = live_routes
            rejected_routes = rej
            ctx.all_routes_json = json.dumps([r.model_dump() for r in live_routes])
            ctx.current_routes_json = ctx.all_routes_json
            ctx.rejected_routes_json = json.dumps(rej)

    # 1. EXPLAIN RECOMMENDATION ("Why do you recommend this option?" or clicking "Why Recommended?")
    if intent == "explain_recommendation":
        target, rank_num = _resolve_target_route(
            current_routes,
            all_routes,
            route_id=route_id,
            ordinals=entities["ordinals"],
            ctx_selected_route_id=getattr(ctx, "selected_route_id", None),
        )
        if not target:
            needs_clarification = True
            reply_text = (
                "No route has been searched or selected yet. Ask for a route first "
                '(for example: "Find alternatives from Hyderabad to Nizamabad").'
            )
        else:
            ctx.selected_route_id = target.route_id
            is_historical_data = bool(search_id is not None and not target.is_live_verified)
            explanation = _build_recommendation_explanation(target, ctx, all_routes, rank_num)
            explanations_map[target.route_id] = explanation
            ctx.explanations_json = json.dumps(explanations_map)
            reply_text = explanation  # Do NOT display duplicate route cards

    # 2. FEASIBILITY CHECK ("Is this connection feasible?", "Enough transfer time?")
    elif intent == "feasibility_check":
        target, rank_num = _resolve_target_route(
            current_routes,
            all_routes,
            route_id=route_id,
            ordinals=entities["ordinals"],
            ctx_selected_route_id=getattr(ctx, "selected_route_id", None),
            prefer_connecting=not bool(entities["ordinals"] or route_id),
        )
        if not target:
            needs_clarification = True
            reply_text = (
                "There is no active journey option to evaluate yet. Please search a corridor or pick a saved journey first."
            )
        else:
            ctx.selected_route_id = target.route_id
            is_historical_data = bool(search_id is not None and not target.is_live_verified)
            feas_class, feas_text = _evaluate_route_feasibility(target)
            feasibility_classification = feas_class
            reply_text = f"Feasibility Evaluation for Option #{rank_num} ({target.service_name_or_number}):\n\n{feas_text}"

    # 3. REJECTED-OPTION EXPLANATIONS ("Why were other routes rejected?" / "Why was a direct route rejected?")
    elif intent == "explain_rejections":
        if not effective_source and not all_routes and not rejected_routes:
            needs_clarification = True
            reply_text = "No route search has been performed yet in this session, so there are no rejected options to explain."
        else:
            is_historical_data = bool(search_id is not None)
            lines: list[str] = []
            if rejected_routes:
                lines.append("Here are the actual reasons routes were excluded during validation:")
                for idx_r, ritem in enumerate(rejected_routes[:8], start=1):
                    lines.append(f"{idx_r}. {ritem.get('reason', ritem.get('route_label', 'Excluded option'))}")
            has_direct_train = any(
                r.route_category == "Direct" and "Train" in (r.transport_modes_used or [])
                for r in all_routes
            )
            if "direct" in user_text.lower() and not has_direct_train:
                lines.append(
                    f"No alternative direct train service was verified in the retrieved search data for {effective_source or 'this route'} → "
                    f"{effective_dest or 'destination'} (beyond any excluded disrupted train"
                    f"{f' {effective_train}' if effective_train else ''}). Rather than inventing unverified schedules, "
                    "only verified connecting and alternative-mode options were kept."
                )
            elif not rejected_routes:
                lines.append(
                    f"None of the retrieved verified candidates for {effective_source} → {effective_dest} failed "
                    "hard transfer or mode validation in this search. "
                    + (
                        "Wait: note that historical snapshots only store the routes kept at search time."
                        if search_id is not None
                        else "If you ask to reach before a specific time or set a budget, I will also list any routes excluded by those constraints."
                    )
                )
            reply_text = "\n\n".join(lines)

    # 4. EXPLAIN OPTION(S) / COMPLETE JOURNEY / DISADVANTAGES ("Explain option 1, 2, or 3", "Explain option 2", etc.)
    elif intent == "explain_journey_details":
        pool = current_routes or all_routes
        if not pool:
            needs_clarification = True
            reply_text = "Search for a corridor first so I can clearly explain the route options for you."
        elif entities["ordinals"] and any(i >= len(pool) or i < 0 for i in entities["ordinals"]):
            bad_nums = [str(i + 1) for i in entities["ordinals"] if i >= len(pool) or i < 0]
            needs_clarification = True
            reply_text = (
                f"Option #{', #'.join(bad_nums)} is not available. Currently there are {len(pool)} option(s) "
                f"(Options 1 to {len(pool)}) for {effective_source or 'your origin'} → {effective_dest or 'your destination'}."
            )
        elif len(entities["ordinals"]) >= 2:
            sections = [
                _format_option_detail_explanation(pool[idx_val], idx_val + 1)
                for idx_val in entities["ordinals"]
            ]
            is_historical_data = bool(search_id is not None and not pool[entities["ordinals"][0]].is_live_verified)
            ctx.selected_route_id = pool[entities["ordinals"][0]].route_id
            reply_text = "\n\n".join(sections)
        else:
            target, rank_num = _resolve_target_route(
                current_routes,
                all_routes,
                route_id=route_id,
                ordinals=entities["ordinals"],
                ctx_selected_route_id=getattr(ctx, "selected_route_id", None),
            )
            assert target is not None
            ctx.selected_route_id = target.route_id
            is_historical_data = bool(search_id is not None and not target.is_live_verified)
            if "disadvantage" in user_text.lower() or "drawback" in user_text.lower() or "risk" in user_text.lower():
                disadv: list[str] = []
                if target.transfers_count > 0:
                    disadv.append(
                        f"Requires {target.transfers_count} transfer(s) ({target.transfer_details}), which introduces connection delay risk if the first leg runs late."
                    )
                if "Flight" in (target.transport_modes_used or []):
                    disadv.append("Involves surface travel to/from the airport plus airport check-in and security waiting time.")
                if (target.estimated_fare or 0) <= 0:
                    disadv.append("Live ticket fare is not shown directly in the search snippet and must be checked on the booking portal.")
                if not target.is_live_verified:
                    disadv.append("Derived from a saved snapshot, so current timings or seats may have changed.")
                disadv.append("Seat/berth availability cannot be guaranteed without checking the official booking site.")
                reply_text = (
                    f"Disadvantages and Risks for Option #{rank_num} ({target.service_name_or_number}):\n\n"
                    + "\n".join(f"• {d}" for d in disadv)
                )
            else:
                reply_text = _format_option_detail_explanation(target, rank_num)

    # 5. ARRIVAL DEADLINE CHECK ("Can I reach before 8 PM?")
    elif intent == "deadline_check":
        deadline_str = entities["arrive_by_time"] or ctx.arrive_by_time or "20:00"
        deadline_mins = _parse_hhmm(deadline_str)
        if not current_routes or deadline_mins is None:
            needs_clarification = True
            reply_text = "Please run a route search first and mention your target arrival time (for example: 'Can I reach before 8 PM?')."
        else:
            is_historical_data = bool(search_id is not None and not current_routes[0].is_live_verified)
            matching: list[AlternativeRouteCardSchema] = []
            unverifiable: list[str] = []
            too_late: list[str] = []
            for r in current_routes:
                arr_m = _parse_hhmm(r.arrival_datetime)
                if arr_m is not None:
                    if arr_m <= deadline_mins:
                        matching.append(r)
                    else:
                        too_late.append(f"{r.service_name_or_number} (arrives {r.arrival_datetime})")
                        rejected_routes.append(
                            {
                                "route_label": r.service_name_or_number,
                                "reason_code": "misses_deadline",
                                "reason": f"{r.service_name_or_number} was excluded for the before-{deadline_str} request because its arrival ({r.arrival_datetime}) is after {deadline_str}.",
                            }
                        )
                else:
                    unverifiable.append(f"{r.service_name_or_number} (arrival: {r.arrival_datetime}, est. {_fmt_dur(r.total_duration_minutes)})")
            ctx.rejected_routes_json = json.dumps(rejected_routes[-20:])
            parts: list[str] = []
            if matching:
                returned_routes = matching[:3]
                parts.append(f"Found {len(matching)} route(s) whose scheduled arrival time is on or before {deadline_str}:")
            else:
                parts.append(f"No retrieved option has a verified arrival clock time strictly before {deadline_str}.")
            if too_late:
                parts.append("Arrives after your deadline: " + "; ".join(too_late[:3]) + ".")
            if unverifiable:
                parts.append(
                    "Cannot confirm arrival clock time for flexible/multi-departure services without checking the provider timetable: "
                    + "; ".join(unverifiable[:3]) + "."
                )
            reply_text = "\n\n".join(parts)

    # 6. LIVE SEARCH / NEW ROUTE / DISRUPTION RECOVERY
    elif intent in ("live_route_search", "disruption_recovery"):
        if not effective_source or not effective_dest:
            needs_clarification = True
            if entities["disruption_type"] == "Cancelled":
                ctx.pending_clarification = "cancelled"
                if entities["train_number"]:
                    ctx.train_number = entities["train_number"]
                reply_text = (
                    "I am sorry to hear that. I can help you find alternative recovery routes.\n\n"
                    "Please provide your Source and Destination stations, Train Number, and Travel Date."
                )
            elif entities["disruption_type"] in ("Delayed", "Suspended", "Route Change", "Missed Connection"):
                ctx.pending_clarification = "delayed"
                if entities["delay_minutes"]:
                    ctx.delay_minutes = entities["delay_minutes"]
                reply_text = (
                    f"To recover from this {entities['disruption_type'].lower()} disruption, please tell me your "
                    "Source and Destination cities (and Travel Date if known)."
                )
            elif effective_dest and not effective_source:
                ctx.destination = effective_dest
                ctx.pending_clarification = "route"
                reply_text = f"Got it — you want to travel to {effective_dest}. Which city or station are you departing from?"
            elif effective_source and not effective_dest:
                ctx.source = effective_source
                ctx.pending_clarification = "route"
                reply_text = f"Got it — you are departing from {effective_source}. What is your destination city?"
            else:
                ctx.pending_clarification = "route"
                reply_text = (
                    'Please tell me both your Source and Destination cities (for example: '
                    '"I want to go from Hyderabad to Warangal tomorrow").'
                )
        elif (
            entities["disruption_type"] == "Cancelled"
            and search_id is None
            and ctx.pending_clarification != "cancelled_details"
            and not effective_train
            and not entities["travel_date"]
            and not entities["modes"]
            and not all_routes
        ):
            needs_clarification = True
            ctx.source = effective_source
            ctx.destination = effective_dest
            ctx.disruption_status = "Cancelled"
            ctx.pending_clarification = "cancelled_details"
            reply_text = (
                f"I'm sorry to hear that. I can help you find alternative ways to reach {effective_dest} from {effective_source}.\n\n"
                "Please provide your train number and travel date (or tell me to search tomorrow's alternatives)."
            )

        if not needs_clarification and effective_source and effective_dest:
            ctx.pending_clarification = None
            req_modes: list[PreferredMode] = (
                entities["modes"]
                if entities["modes"]
                else (["Train", "Bus", "Flight"])
            )
            status_str = entities["disruption_type"] or ctx.disruption_status or "Delayed"
            delay_mins = entities["delay_minutes"] or ctx.delay_minutes or 0
            exp_dep = None
            if status_str == "Delayed" and delay_mins > 0:
                exp_dep = (datetime.strptime("08:00", "%H:%M") + timedelta(minutes=delay_mins)).strftime("%H:%M")

            _, live_routes, new_rejections = _run_live_chat_search(
                db,
                source=effective_source,
                destination=effective_dest,
                journey_date=effective_date,
                selected_modes=req_modes,
                train_number=effective_train,
                current_status=status_str,
                expected_departure=exp_dep,
                max_budget=ctx.max_budget,
                direct_only=entities["direct_only"],
            )
            used_live_search = True
            ctx.source = effective_source
            ctx.destination = effective_dest
            ctx.travel_date = effective_date
            if effective_train:
                ctx.train_number = effective_train
            ctx.disruption_status = status_str
            ctx.delay_minutes = delay_mins
            ctx.last_transport_filter = req_modes[0] if len(req_modes) == 1 else "ALL"
            serialized = json.dumps([r.model_dump() for r in live_routes])
            ctx.all_routes_json = serialized
            ctx.current_routes_json = serialized
            ctx.rejected_routes_json = json.dumps(new_rejections)
            if live_routes:
                ctx.selected_route_id = live_routes[0].route_id
            returned_routes = live_routes

            modes_txt = ", ".join(req_modes)
            if live_routes:
                summary_txt = _build_route_summary(live_routes, effective_source, effective_dest)
                header_line = (
                    f"I checked alternative [{modes_txt}] journeys for {effective_source} → {effective_dest} on {effective_date} "
                    f"(Disruption: {status_str}"
                    + (f", Train {effective_train} excluded" if effective_train else "")
                    + ")."
                )
                reply_text = f"{header_line}\n\n{summary_txt}"
            else:
                reply_text = (
                    f"No live routes matched {effective_source} → {effective_dest} on {effective_date} within [{modes_txt}]. "
                    f'Try asking for all transport modes (for example: "Find alternatives from {effective_source} to {effective_dest}").'
                )

    # 7. MODE FILTER FOLLOW-UP (Strictly match requested mode(s); only fetch live if missing)
    elif intent == "mode_filter":
        req_modes = entities["modes"]
        allowed_lower = {m.lower() for m in req_modes}
        modes_label = " + ".join(req_modes)
        target_filter = req_modes[0] if len(req_modes) == 1 else "ALL"
        filtered = [
            r
            for r in all_routes
            if r.transport_modes_used
            and all(m.lower() in allowed_lower for m in r.transport_modes_used)
            and (not entities["direct_only"] or r.transfers_count == 0)
        ]
        if not filtered and effective_source and effective_dest:
            _, fetched, new_rej = _run_live_chat_search(
                db,
                source=effective_source,
                destination=effective_dest,
                journey_date=effective_date,
                selected_modes=req_modes,
                train_number=effective_train,
                current_status=ctx.disruption_status or "Delayed",
                max_budget=ctx.max_budget,
                direct_only=entities["direct_only"],
            )
            used_live_search = True
            merged = list(all_routes)
            seen = {(c.route_category.lower(), c.transport_mode.lower(), c.service_number.lower()) for c in merged}
            for item in fetched:
                k = (item.route_category.lower(), item.transport_mode.lower(), item.service_number.lower())
                if k not in seen:
                    merged.append(item)
                    seen.add(k)
            ctx.all_routes_json = json.dumps([c.model_dump() for c in merged])
            if new_rej:
                ctx.rejected_routes_json = json.dumps(new_rej)
            filtered = fetched
        else:
            is_historical_data = bool(search_id is not None and not all(r.is_live_verified for r in filtered))

        ctx.last_transport_filter = target_filter
        ctx.current_routes_json = json.dumps([r.model_dump() for r in filtered])
        if filtered:
            ctx.selected_route_id = filtered[0].route_id
        returned_routes = filtered
        if filtered:
            summary_txt = _build_route_summary(filtered, effective_source or "", effective_dest or "")
            reply_text = (
                f"Filtered {effective_source} → {effective_dest} strictly to {modes_label} routes ({len(filtered)} option(s)).\n\n"
                f"{summary_txt}"
            )
        else:
            reply_text = f"No {modes_label} routes were found for {effective_source} → {effective_dest}."

    # 8. RESET FILTER / SHOW ALL MODES
    elif intent == "reset_filter":
        ctx.last_transport_filter = "ALL"
        ctx.current_routes_json = ctx.all_routes_json
        returned_routes = all_routes
        is_historical_data = bool(search_id is not None)
        summary_txt = _build_route_summary(all_routes, effective_source or "", effective_dest or "")
        reply_text = f"Restored all {len(all_routes)} retrieved route options for {effective_source} → {effective_dest}.\n\n{summary_txt}"

    # 9. FEWEST TRANSFERS
    elif intent == "sort_transfers":
        if not current_routes:
            reply_text = 'There are no active routes in this conversation yet. Ask for a route like "I want to go from Hyderabad to Warangal" first.'
        else:
            fewest = sorted(
                current_routes,
                key=lambda r: (r.transfers_count, r.total_duration_minutes if r.total_duration_minutes > 0 else 99999),
            )
            is_historical_data = bool(search_id is not None and not fewest[0].is_live_verified)
            ctx.current_routes_json = json.dumps([r.model_dump() for r in fewest])
            ctx.selected_route_id = fewest[0].route_id
            top = fewest[0]
            returned_routes = fewest[:1]
            reply_text = (
                f"The option with the fewest transfers is Option #1: {top.service_name_or_number} ({top.transport_mode}) "
                f"with {top.transfers_count} transfer(s) ({top.transfer_details}) and estimated duration {_fmt_dur(top.total_duration_minutes)}."
            )

    # 10. FASTEST ROUTE FOLLOW-UP
    elif intent == "sort_fastest":
        if not current_routes:
            reply_text = 'There are no active routes in this conversation yet. Ask for a route like "I want to go from Hyderabad to Warangal" first.'
        else:
            timed = sorted(
                current_routes,
                key=lambda r: (
                    r.total_duration_minutes if r.total_duration_minutes > 0 else 99999,
                    r.transfers_count,
                ),
            )
            is_historical_data = bool(search_id is not None and not timed[0].is_live_verified)
            ctx.current_routes_json = json.dumps([r.model_dump() for r in timed])
            ctx.selected_route_id = timed[0].route_id
            returned_routes = timed[:1]
            top = timed[0]
            reply_text = (
                f"Comparing durations across your {len(timed)} option(s) for {effective_source} → {effective_dest}, "
                f"the fastest option is Option #1: {top.service_name_or_number} ({top.transport_mode}) "
                f"with an estimated total travel time of {_fmt_dur(top.total_duration_minutes)} and {top.transfers_count} transfer(s)."
            )

    # 11. CHEAPEST ROUTE FOLLOW-UP
    elif intent == "sort_cheapest":
        if not current_routes:
            reply_text = "There are no active routes in this conversation yet. Ask for a route first."
        else:
            priced = sorted(
                [r for r in current_routes if (r.estimated_fare or 0) > 0],
                key=lambda r: (r.estimated_fare, r.total_duration_minutes or 99999),
            )
            is_historical_data = bool(search_id is not None and not current_routes[0].is_live_verified)
            if priced:
                ctx.current_routes_json = json.dumps([r.model_dump() for r in priced])
                ctx.selected_route_id = priced[0].route_id
                returned_routes = priced[:1]
                top = priced[0]
                reply_text = (
                    f"The lowest mentioned fare in your current results is {top.service_name_or_number} "
                    f"at ₹{top.estimated_fare:,.0f} ({_fmt_dur(top.total_duration_minutes)})."
                )
            else:
                direct_first = sorted(
                    current_routes,
                    key=lambda r: (r.transfers_count, r.total_duration_minutes or 99999),
                )
                ctx.selected_route_id = direct_first[0].route_id
                returned_routes = direct_first[:1]
                reply_text = (
                    "Exact fares in INR are fetched dynamically on the provider portals "
                    "(IRCTC, ConfirmTkt, redBus, AbhiBus, IndiGo, MakeMyTrip) and are never fabricated. "
                    "This top direct/low-transfer option is shown below so you can verify live pricing directly:"
                )

    # 12. COMPARE OPTIONS (formatted as a clean table)
    elif intent == "compare_options":
        pool = current_routes or all_routes
        if len(pool) < 2:
            reply_text = (
                f"Currently only {len(pool)} option(s) are available — at least 2 options are needed to compare. "
                'Try "Show all options" or search a corridor with multiple modes.'
            )
            returned_routes = pool
        else:
            ords = entities["ordinals"]
            invalid_ords = [i + 1 for i in ords if i < 0 or i >= len(pool)]
            if invalid_ords:
                needs_clarification = True
                reply_text = (
                    f"Option #{', #'.join(map(str, invalid_ords))} is out of range — "
                    f"only Options 1 to {len(pool)} are available to compare."
                )
            else:
                if len(ords) >= 2:
                    chosen_indices = ords[:4]
                elif len(ords) == 1:
                    first_i = ords[0]
                    second_i = 1 if first_i != 1 else 0
                    chosen_indices = [first_i, second_i]
                elif "all" in user_text.lower():
                    chosen_indices = list(range(min(4, len(pool))))
                else:
                    chosen_indices = [0, 1]

                selected_pairs = [(i, pool[i]) for i in chosen_indices]
                returned_routes = [r for _, r in selected_pairs]
                is_historical_data = bool(search_id is not None and not selected_pairs[0][1].is_live_verified)

                def _cell(val: str) -> str:
                    return str(val or "-").replace("|", "/").replace("\n", " ").strip()

                header = "| Metric | " + " | ".join(f"Option #{i + 1}" for i, _ in selected_pairs) + " |"
                sep = "| --- | " + " | ".join("---" for _ in selected_pairs) + " |"
                rows = [
                    "| Service | " + " | ".join(_cell(r.service_name_or_number) for _, r in selected_pairs) + " |",
                    "| Transport Mode | " + " | ".join(_cell(r.transport_mode) for _, r in selected_pairs) + " |",
                    "| Route Type | " + " | ".join(_cell(r.route_category) for _, r in selected_pairs) + " |",
                    "| Departure | " + " | ".join(_cell(r.departure_datetime) for _, r in selected_pairs) + " |",
                    "| Arrival | " + " | ".join(_cell(r.arrival_datetime) for _, r in selected_pairs) + " |",
                    "| Est. Duration | " + " | ".join(_fmt_dur(r.total_duration_minutes) for _, r in selected_pairs) + " |",
                    "| Transfers | "
                    + " | ".join(
                        "Direct (0)" if r.transfers_count == 0 else _cell(f"{r.transfers_count} ({r.transfer_details})")
                        for _, r in selected_pairs
                    )
                    + " |",
                    "| Est. Fare | " + " | ".join(_fmt_fare(r.estimated_fare) for _, r in selected_pairs) + " |",
                    "| Source | " + " | ".join(_cell(r.data_source) for _, r in selected_pairs) + " |",
                ]

                summary_notes: list[str] = []
                timed_pairs = [(i, r) for i, r in selected_pairs if r.total_duration_minutes > 0]
                if timed_pairs:
                    fast_i, fast_r = min(timed_pairs, key=lambda x: x[1].total_duration_minutes)
                    summary_notes.append(f"Fastest: Option #{fast_i + 1} ({_fmt_dur(fast_r.total_duration_minutes)})")
                priced_pairs = [(i, r) for i, r in selected_pairs if (r.estimated_fare or 0) > 0]
                if priced_pairs:
                    cheap_i, cheap_r = min(priced_pairs, key=lambda x: x[1].estimated_fare)
                    summary_notes.append(f"Lowest Fare: Option #{cheap_i + 1} ({_fmt_fare(cheap_r.estimated_fare)})")

                option_labels = ", ".join(f"Option #{i + 1}" for i, _ in selected_pairs)
                table_block = "\n".join([header, sep, *rows])
                takeaway = f"\n\nSummary: {' | '.join(summary_notes)}." if summary_notes else ""
                reply_text = f"Comparison for {option_labels}:\n\n{table_block}{takeaway}"

    # 13. SAVE OPTION (uses EXACT current_routes index)
    elif intent == "save_option":
        if not current_routes:
            reply_text = "There are no displayed route options to save yet. Run a search or select a saved journey first."
        else:
            target_idx = entities["ordinals"][0] if entities["ordinals"] else 0
            if target_idx < 0 or target_idx >= len(current_routes):
                reply_text = (
                    f"Only {len(current_routes)} route option(s) are currently displayed, "
                    f"so option #{target_idx + 1} is out of range."
                )
            else:
                chosen = current_routes[target_idx]
                plan = _save_card_to_recovery_plan(db, user_id, chosen, effective_date)
                saved_plan_id = plan.id
                ctx.selected_route_id = chosen.route_id
                returned_routes = [chosen]
                reply_text = (
                    f"Saved Option #{target_idx + 1}: {chosen.service_name_or_number} "
                    f"({chosen.transport_mode}, {chosen.departure_location} → {chosen.destination_location}) "
                    f"into My Recovery Plans (Plan #{plan.id})."
                )

    # 14. SAVED / RECOVERED PLANS SUMMARY
    elif intent == "saved_plans_summary":
        plans = (
            db.query(RecoveryPlan)
            .filter(RecoveryPlan.user_id == user_id, RecoveryPlan.status.in_(["Saved", "Applied"]))
            .order_by(RecoveryPlan.created_at.desc())
            .all()
        )
        recovered = [p for p in plans if p.status == "Applied"]
        if not plans:
            reply_text = "You currently have 0 saved routes in My Recovery Plans. Click Save on any card to add one."
        else:
            lines = [f"You have {len(plans)} Saved route(s) ({len(recovered)} marked as Recovered):"]
            for idx, p in enumerate(plans[:5], start=1):
                tag = "Recovered" if p.status == "Applied" else "Saved"
                lines.append(
                    f"{idx}. [{tag}] {p.transport_combination or p.recommended_mode}: {p.source} → {p.destination} — {p.operator_name}"
                )
            reply_text = "\n".join(lines)

    # 15. BOOKING INFO / AVAILABILITY
    elif intent == "booking_info":
        if not current_routes:
            reply_text = "Search for a route first so I can attach official IRCTC, ConfirmTkt, redBus, AbhiBus, IndiGo, or MakeMyTrip booking links."
        else:
            returned_routes = current_routes[:3]
            reply_text = (
                "Seat availability and dynamic ticket prices are verified directly on the official booking portals "
                "below (we never fabricate availability). Use the booking button on any card:"
            )

    # 16. GENERAL OVERVIEW / CATCH-ALL
    else:
        if current_routes:
            is_historical_data = bool(search_id is not None and not current_routes[0].is_live_verified)
            returned_routes = current_routes[:4]
            reply_text = (
                f"Here are {len(current_routes)} active route option(s) for {effective_source} → {effective_dest} "
                f"on {effective_date} (Filter: {ctx.last_transport_filter or 'ALL'}). "
                'You can ask "Which is fastest?", "Explain option 1", "Show only trains", '
                'or "Compare option 1 and 2".'
            )
        else:
            needs_clarification = True
            reply_text = (
                'Tell me your origin and destination cities (for example: "I want to travel from Hyderabad to Warangal" '
                'or "Show buses from Karimnagar to Hyderabad").'
            )

    assistant_meta = {
        "intent": intent,
        "used_live_search": used_live_search,
        "is_historical_data": is_historical_data,
        "needs_clarification": needs_clarification,
        "feasibility_classification": feasibility_classification,
    }
    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=reply_text,
        routes_json=json.dumps([r.model_dump() for r in returned_routes]),
        metadata_json=json.dumps(assistant_meta),
    )
    db.add(assistant_msg)
    ctx.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)
    db.refresh(ctx)

    return AssistantChatTurnResponse(
        session_id=session.id,
        search_id=session.search_id,
        intent=intent,
        used_live_search=used_live_search,
        is_historical_data=is_historical_data,
        needs_clarification=needs_clarification,
        feasibility_classification=feasibility_classification,
        saved_plan_id=saved_plan_id,
        context=_serialize_context(ctx),
        user_message=_serialize_message(user_msg),
        assistant_message=_serialize_message(assistant_msg),
        current_routes=_deserialize_routes(ctx.current_routes_json),
    )
