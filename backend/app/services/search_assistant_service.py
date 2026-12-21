import json
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.recovery_plan import RecoveryPlan
from app.models.search_history import AlternativeRoute, DisruptionSearch
from app.schemas.search_history import SearchAssistantChatResponse


def _fmt_duration(minutes: int) -> str:
    if not minutes or minutes <= 0:
        return "Check on provider website"
    hrs, mins = divmod(int(minutes), 60)
    return f"{hrs}h {mins}m" if hrs > 0 else f"{mins}m"


def _fmt_fare(fare: float) -> str:
    if fare and fare > 0:
        return f"₹{fare:,.0f}"
    return "Check live fare on portal"


def _extract_links(route: AlternativeRoute) -> list[dict]:
    if route.booking_links_json:
        try:
            parsed = json.loads(route.booking_links_json)
            if isinstance(parsed, list) and parsed:
                return parsed
        except Exception:
            pass
    if route.booking_url:
        return [{"provider": "Booking Portal", "mode": route.transport_mode, "url": route.booking_url}]
    return []


def _format_route_line(idx: int, r: AlternativeRoute) -> str:
    dep = (
        "Multiple departure times available"
        if "multiple departure" in (r.departure_time or "").lower()
        else r.departure_time
    )
    arr = (
        "Depends on selected bus"
        if "multiple departure" in (r.departure_time or "").lower()
        and "bus" in (r.transport_mode or "").lower()
        and "train" not in (r.transport_mode or "").lower()
        else r.arrival_time
    )
    fare_txt = _fmt_fare(float(r.estimated_fare or 0))
    dur_txt = _fmt_duration(r.journey_duration)
    transfers = (
        "Direct (0 transfers)"
        if r.number_of_transfers == 0
        else f"{r.number_of_transfers} transfer(s){f' — {r.transfer_details}' if r.transfer_details else ''}"
    )
    return (
        f"{idx}. [{r.transport_mode}] {r.service_name} | "
        f"Dep: {dep} → Arr: {arr} | Est. Duration: {dur_txt} | Fare: {fare_txt} | {transfers}"
    )


def answer_searched_routes_query(
    db: Session,
    user_id: int,
    search_id: int,
    message: str,
) -> SearchAssistantChatResponse:
    """Answer user questions strictly from the user's searched alternative routes and saved/recovered plans."""
    search = (
        db.query(DisruptionSearch)
        .filter(DisruptionSearch.id == search_id, DisruptionSearch.user_id == user_id)
        .first()
    )
    if not search:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved search not found for your account.",
        )

    routes: list[AlternativeRoute] = list(search.alternative_routes or [])
    try:
        selected_modes = json.loads(search.selected_transport_modes)
    except Exception:
        selected_modes = []

    user_plans = (
        db.query(RecoveryPlan)
        .filter(
            RecoveryPlan.user_id == user_id,
            RecoveryPlan.status.in_(["Saved", "Applied"]),
        )
        .order_by(RecoveryPlan.created_at.desc())
        .all()
    )
    corridor_plans = [
        p
        for p in user_plans
        if p.source.strip().lower() == search.source.strip().lower()
        and p.destination.strip().lower() == search.destination.strip().lower()
    ]
    recovered_plans = [p for p in user_plans if p.status == "Applied"]
    corridor_recovered = [p for p in corridor_plans if p.status == "Applied"]

    q = (message or "").strip().lower()
    referenced: list[str] = []

    header_context = (
        f"Search #{search.id}: {search.source} → {search.destination} on {search.journey_date} "
        f"(Status: {search.disruption_status}"
        f"{f', +{search.delay_minutes}m delay' if search.delay_minutes > 0 else ''}; "
        f"Modes: {', '.join(selected_modes) or 'Selected modes'})."
    )

    if not routes:
        reply = (
            f"{header_context}\n\n"
            "This saved search returned 0 feasible alternative routes under those filters. "
            "Try searching again on Find Alternative Routes with Train, Bus, and Flight checked or relaxed budget/duration filters."
        )
        return SearchAssistantChatResponse(
            reply=reply,
            search_id=search.id,
            referenced_routes=[],
            saved_plans_count=len(user_plans),
            recovered_plans_count=len(recovered_plans),
        )

    # 1. Saved / Recovered plans intent
    if any(k in q for k in ("saved", "recovered", "my plan", "recovery plan", "bookmark")):
        lines = [header_context, ""]
        if corridor_plans:
            lines.append(
                f"For {search.source} → {search.destination}, you have {len(corridor_plans)} saved card(s) "
                f"in My Recovery Plans ({len(corridor_recovered)} marked as Recovered):"
            )
            for idx, p in enumerate(corridor_plans, start=1):
                tag = "RECOVERED" if p.status == "Applied" else "SAVED"
                lines.append(
                    f"{idx}. [{tag}] {p.transport_combination or p.recommended_mode} — {p.operator_name} "
                    f"({_fmt_duration(p.duration_minutes)}, {_fmt_fare(p.estimated_cost)})"
                )
                referenced.append(p.operator_name)
        else:
            lines.append(
                f"You have not saved any routes for {search.source} → {search.destination} yet "
                f"(Total across all corridors: {len(user_plans)} Saved, {len(recovered_plans)} Recovered). "
                "Click the Save button on any option above to add it to My Recovery Plans."
            )
        return SearchAssistantChatResponse(
            reply="\n".join(lines),
            search_id=search.id,
            referenced_routes=referenced,
            saved_plans_count=len(user_plans),
            recovered_plans_count=len(recovered_plans),
        )

    # 2. Cheapest / Budget / Fare intent
    if any(k in q for k in ("cheap", "cost", "fare", "price", "budget", "rupee", "₹", "lowest", "affordable")):
        priced = sorted([r for r in routes if (r.estimated_fare or 0) > 0], key=lambda r: r.estimated_fare)
        lines = [header_context, ""]
        if priced:
            lines.append("Lowest mentioned fares from your searched results:")
            for idx, r in enumerate(priced[:4], start=1):
                lines.append(_format_route_line(idx, r))
                referenced.append(r.service_name)
            if search.max_budget:
                within = [r for r in priced if r.estimated_fare <= search.max_budget]
                lines.append(
                    f"\nBudget check (Max ₹{search.max_budget:,.0f}): {len(within)} priced option(s) fit within your budget."
                )
        else:
            lines.append(
                "Live fares are loaded dynamically by the official portals for these Indian routes (IRCTC, ConfirmTkt, redBus, AbhiBus, IndiGo, MakeMyTrip) and are not hardcoded."
            )
            direct_first = sorted(routes, key=lambda r: (r.number_of_transfers, r.journey_duration or 99999))[:3]
            lines.append("Direct/fastest options to check live fares for:")
            for idx, r in enumerate(direct_first, start=1):
                lines.append(_format_route_line(idx, r))
                referenced.append(r.service_name)
        return SearchAssistantChatResponse(
            reply="\n".join(lines),
            search_id=search.id,
            referenced_routes=referenced,
            saved_plans_count=len(user_plans),
            recovered_plans_count=len(recovered_plans),
        )

    # 3. Fastest / Quickest / Duration intent
    if any(k in q for k in ("fast", "quick", "short", "duration", "how long", "earliest")):
        timed = sorted(
            [r for r in routes if (r.journey_duration or 0) > 0],
            key=lambda r: (r.journey_duration, r.number_of_transfers),
        )
        lines = [header_context, ""]
        if timed:
            lines.append("Fastest options ranked by estimated journey duration:")
            for idx, r in enumerate(timed[:5], start=1):
                lines.append(_format_route_line(idx, r))
                referenced.append(r.service_name)
        else:
            lines.append("Duration estimates were not available from the live results; verify timings on the booking links.")
        return SearchAssistantChatResponse(
            reply="\n".join(lines),
            search_id=search.id,
            referenced_routes=referenced,
            saved_plans_count=len(user_plans),
            recovered_plans_count=len(recovered_plans),
        )

    # 4. Booking / Seats / Availability / Timings intent
    if any(k in q for k in ("book", "ticket", "seat", "available", "availability", "link", "website", "timing")):
        lines = [
            header_context,
            "",
            "Live seat availability and exact ticket fares must be verified directly on official Indian booking providers (we never claim unverified seat counts):",
        ]
        seen_urls: set[str] = set()
        for r in routes:
            for link in _extract_links(r):
                u = str(link.get("url") or "")
                prov = str(link.get("provider") or r.transport_mode)
                mode = str(link.get("mode") or r.transport_mode)
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    lines.append(f"• {mode} ({prov}): {u}")
            if len(referenced) < 5:
                referenced.append(r.service_name)
        return SearchAssistantChatResponse(
            reply="\n".join(lines),
            search_id=search.id,
            referenced_routes=referenced,
            saved_plans_count=len(user_plans),
            recovered_plans_count=len(recovered_plans),
        )

    # 5. Direct vs Connecting / Multi-Modal / Transfer intent
    if any(k in q for k in ("direct", "connect", "multi", "transfer", "stop", "hub", "combine")):
        direct = [r for r in routes if (r.route_category or "").lower() == "direct" or r.number_of_transfers == 0]
        conn_multi = [r for r in routes if r not in direct]
        lines = [
            header_context,
            "",
            f"Direct Routes ({len(direct)}):",
        ]
        for idx, r in enumerate(direct[:4], start=1):
            lines.append(_format_route_line(idx, r))
            referenced.append(r.service_name)
        lines.append(f"\nConnecting & Multi-Modal Routes ({len(conn_multi)}):")
        for idx, r in enumerate(conn_multi[:6], start=1):
            lines.append(_format_route_line(idx, r))
            referenced.append(r.service_name)
        return SearchAssistantChatResponse(
            reply="\n".join(lines),
            search_id=search.id,
            referenced_routes=referenced,
            saved_plans_count=len(user_plans),
            recovered_plans_count=len(recovered_plans),
        )

    # 6. Mode-specific queries (Train / Bus / Flight)
    asked_modes = [
        m
        for m, kws in (
            ("Train", ("train", "rail", "irctc", "confirmtkt", "express", "vande bharat")),
            ("Bus", ("bus", "rtc", "redbus", "abhibus", "sleeper", "volvo")),
            ("Flight", ("flight", "air", "indigo", "makemytrip", "airport", "fly")),
        )
        if any(k in q for k in kws)
    ]
    if asked_modes:
        matched = [
            r
            for r in routes
            if any(m.lower() in (r.transport_mode or "").lower() for m in asked_modes)
        ]
        lines = [header_context, ""]
        if matched:
            lines.append(f"{' / '.join(asked_modes)} alternatives found ({len(matched)}):")
            for idx, r in enumerate(matched[:6], start=1):
                lines.append(_format_route_line(idx, r))
                referenced.append(r.service_name)
        else:
            lines.append(
                f"No {' / '.join(asked_modes)} options were included because your search was limited to [{', '.join(selected_modes)}]."
            )
        return SearchAssistantChatResponse(
            reply="\n".join(lines),
            search_id=search.id,
            referenced_routes=referenced,
            saved_plans_count=len(user_plans),
            recovered_plans_count=len(recovered_plans),
        )

    # 7. Why / Disruption / Rejection / Comparison / Default catch-all
    direct = [r for r in routes if r.number_of_transfers == 0]
    conn_multi = [r for r in routes if r.number_of_transfers > 0]
    timed = sorted([r for r in routes if (r.journey_duration or 0) > 0], key=lambda r: r.journey_duration)
    best_overall = sorted(routes, key=lambda r: (r.number_of_transfers, r.journey_duration or 99999))[0]

    lines = [
        header_context,
        "",
        f"Found {len(routes)} unique alternative option(s): {len(direct)} Direct and {len(conn_multi)} Connecting/Multi-Modal across [{', '.join(selected_modes)}].",
        f"• Top Recommended Balance: {_format_route_line(1, best_overall)}",
    ]
    referenced.append(best_overall.service_name)
    if timed and timed[0].id != best_overall.id:
        lines.append(f"• Shortest Duration: {_format_route_line(2, timed[0])}")
        referenced.append(timed[0].service_name)

    unselected = [m for m in ("Train", "Bus", "Flight") if m not in selected_modes]
    if unselected:
        lines.append(f"• Excluded Modes: {', '.join(unselected)} (not selected in your search preferences).")

    if corridor_plans:
        lines.append(
            f"• Your Plans for this Route: {len(corridor_plans)} Saved ({len(corridor_recovered)} marked Recovered)."
        )

    lines.append("\nAsk me about cheapest fares, fastest routes, Train/Bus/Flight details, multi-modal hubs, or booking links.")
    return SearchAssistantChatResponse(
        reply="\n".join(lines),
        search_id=search.id,
        referenced_routes=referenced,
        saved_plans_count=len(user_plans),
        recovered_plans_count=len(recovered_plans),
    )
