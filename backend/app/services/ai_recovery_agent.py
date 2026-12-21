from typing import Optional

from sqlalchemy.orm import Session

from app.schemas.journey_recovery import (
    AlternativeRouteCardSchema,
    BookedTrainJourneyRequest,
    CorridorInfoSchema,
    DisruptionDetectionResult,
    ModeSearchRequest,
    PreferredMode,
    WebSearchResultSchema,
)
from app.services.disruption_detector import detect_train_disruption
from app.services.route_search_engine import web_item_to_route_card
from app.services.web_search_service import CorridorGeoMetrics, run_web_search_for_modes

RECOVERY_DISCLAIMER = (
    "Results shown below are retrieved directly from live Indian transport sources (IRCTC/ConfirmTkt/RailYatri for trains, "
    "RedBus/IntrCity/AbhiBus for buses, IndiGo/MakeMyTrip for flights, and OpenStreetMap/OSRM geo routing). "
    "Click IRCTC, ConfirmTkt, RedBus, or IndiGo to verify live seats and book tickets."
)


def to_corridor_schema(geo: Optional[CorridorGeoMetrics]) -> Optional[CorridorInfoSchema]:
    if not geo:
        return None
    return CorridorInfoSchema(
        source_name=geo.source_name,
        destination_name=geo.destination_name,
        straight_distance_km=geo.straight_distance_km,
        road_distance_km=geo.road_distance_km,
        driving_duration_minutes=geo.driving_duration_minutes,
        data_source=geo.data_source,
    )


def rank_routes(
    routes: list[AlternativeRouteCardSchema],
    journey: BookedTrainJourneyRequest,
    disruption: DisruptionDetectionResult,
) -> list[AlternativeRouteCardSchema]:
    """Rank live web-searched Indian routes based on extracted fare, duration, and transfers."""
    if not routes:
        return []

    known_fares = [r.estimated_fare for r in routes if r.estimated_fare > 0]
    known_durs = [r.total_duration_minutes for r in routes if r.total_duration_minutes > 0]
    min_fare = min(known_fares) if known_fares else 0.0
    max_fare = max(known_fares) if known_fares else 1.0
    min_dur = min(known_durs) if known_durs else 0
    max_dur = max(known_durs) if known_durs else 1

    fare_span = max(max_fare - min_fare, 1.0)
    dur_span = max(max_dur - min_dur, 1)

    for r in routes:
        fare_score = (
            1.0 - ((r.estimated_fare - min_fare) / fare_span)
            if r.estimated_fare > 0
            else 0.45
        )
        dur_score = (
            1.0 - ((r.total_duration_minutes - min_dur) / dur_span)
            if r.total_duration_minutes > 0
            else 0.45
        )
        transfer_score = 1.0 if r.transfers_count == 0 else 0.65
        has_rich_data = 10.0 if (r.estimated_fare > 0 or r.total_duration_minutes > 0) else 0.0
        r.rank_score = round(
            fare_score * 32.0 + dur_score * 34.0 + transfer_score * 24.0 + has_rich_data,
            1,
        )

    cheapest_candidates = [r for r in routes if r.estimated_fare > 0]
    fastest_candidates = [r for r in routes if r.total_duration_minutes > 0]
    cheapest_id = (
        min(cheapest_candidates, key=lambda r: r.estimated_fare).route_id
        if cheapest_candidates
        else None
    )
    fastest_id = (
        min(fastest_candidates, key=lambda r: r.total_duration_minutes).route_id
        if fastest_candidates
        else None
    )
    best_id = max(routes, key=lambda r: (r.rank_score, -r.transfers_count)).route_id

    routes.sort(
        key=lambda r: (
            -r.rank_score,
            r.transfers_count,
            r.total_duration_minutes if r.total_duration_minutes > 0 else 99999,
        )
    )

    for idx, r in enumerate(routes, start=1):
        r.rank_position = idx
        r.route_number = idx
        badges: list[str] = []
        if r.route_id == best_id:
            badges.append("Best Match")
        if cheapest_id and r.route_id == cheapest_id:
            badges.append("Lowest Mentioned Fare")
        if fastest_id and r.route_id == fastest_id:
            badges.append("Shortest Duration")
        if r.transfers_count == 0:
            badges.append("Direct")
        r.ranking_badges = badges

        details: list[str] = [f"Retrieved from {r.data_source}"]
        if r.estimated_fare > 0:
            details.append(f"mentions fare from ₹{r.estimated_fare:.0f}")
        if r.total_duration_minutes > 0:
            details.append(f"est. duration ~{r.total_duration_minutes} mins")
        target_desc = (
            f"Train {journey.train_number}"
            if journey.train_number
            else "journey"
        )
        r.ai_explanation = (
            f"{', '.join(details)}. Matches your {disruption.detected_status.lower()} "
            f"{target_desc} recovery search for {journey.from_station} -> {journey.to_station}."
        )

    return routes


def split_route_categories(
    routes: list[AlternativeRouteCardSchema],
) -> tuple[
    list[AlternativeRouteCardSchema],
    list[AlternativeRouteCardSchema],
    list[AlternativeRouteCardSchema],
]:
    direct = [r for r in routes if r.route_category == "Direct"]
    connecting = [r for r in routes if r.route_category == "Connecting"]
    multimodal = [r for r in routes if r.route_category == "Multi-Modal"]
    return direct, connecting, multimodal


def _passes_filters(route: AlternativeRouteCardSchema, journey: BookedTrainJourneyRequest) -> bool:
    if (
        journey.max_budget is not None
        and route.estimated_fare > 0
        and route.estimated_fare > journey.max_budget
    ):
        return False
    if (
        journey.max_duration_minutes is not None
        and route.total_duration_minutes > 0
        and route.total_duration_minutes > journey.max_duration_minutes
    ):
        return False
    return True


def run_ai_recovery_agent(
    db: Session,
    journey: BookedTrainJourneyRequest,
) -> tuple[
    DisruptionDetectionResult,
    list[AlternativeRouteCardSchema],
    str,
    Optional[str],
    Optional[CorridorInfoSchema],
    list[WebSearchResultSchema],
]:
    """Execute Indian-only live web search recovery with zero dummy fallback schedules."""
    disruption = detect_train_disruption(
        db,
        train_number=journey.train_number,
        train_name=journey.train_name,
        from_station=journey.from_station,
        to_station=journey.to_station,
        journey_date=journey.journey_date,
        scheduled_departure=journey.scheduled_departure,
        expected_departure=journey.expected_departure,
        scheduled_arrival=journey.scheduled_arrival,
        current_status=journey.current_status,
    )

    geo, raw_web_results = run_web_search_for_modes(
        source=journey.from_station,
        destination=journey.to_station,
        journey_date=journey.journey_date,
        selected_modes=list(journey.selected_modes),
        use_web_search=journey.use_web_search,
        excluded_train_number=journey.train_number,
        excluded_train_name=journey.train_name or (disruption.train_name if journey.train_number else None),
    )
    corridor_info = to_corridor_schema(geo)
    web_results = [WebSearchResultSchema(**item) for item in raw_web_results]

    allowed: set[PreferredMode] = set(journey.selected_modes)
    candidates: list[AlternativeRouteCardSchema] = []
    seen_patterns: set[tuple] = set()
    for idx, item in enumerate(raw_web_results, start=1):
        card = web_item_to_route_card(
            item,
            from_station=journey.from_station,
            to_station=journey.to_station,
            journey_date=journey.journey_date,
            geo=geo,
            idx=idx,
        )
        if not (all(m in allowed for m in card.transport_modes_used) and _passes_filters(card, journey)):
            continue
        # Enforce a unique pattern per alternative route
        if card.route_category == "Direct" and card.service_number.isdigit():
            pattern_key: tuple = ("Direct", card.transport_mode.lower(), card.service_number.lower())
        else:
            pattern_key = (card.route_category.lower(), card.transport_mode.lower())
        if pattern_key in seen_patterns:
            continue
        seen_patterns.add(pattern_key)
        candidates.append(card)

    ranked = rank_routes(candidates, journey, disruption)
    modes_str = ", ".join(journey.selected_modes)

    subject_label = (
        f"Train {journey.train_number}"
        if journey.train_number
        else f"Booked journey {journey.from_station} -> {journey.to_station}"
    )

    if ranked:
        direct, connecting, multimodal = split_route_categories(ranked)
        geo_note = (
            f" Indian corridor distance: {corridor_info.road_distance_km} km road."
            if corridor_info
            else ""
        )
        agent_summary = (
            f"Analyzed {subject_label} ({disruption.detected_status}) on "
            f"{journey.from_station} -> {journey.to_station} ({journey.journey_date}).{geo_note} "
            f"Displayed {len(ranked)} live web-searched Indian result(s) across [{modes_str}] "
            f"({len(direct)} Direct, {len(connecting)} Connecting, {len(multimodal)} Multi-Modal) with zero dummy data."
        )
        no_results_suggestion = None
    else:
        agent_summary = (
            f"Analyzed {subject_label} ({disruption.detected_status}) on "
            f"{journey.from_station} -> {journey.to_station}, but no live web search results matched "
            f"your filters within [{modes_str}]."
        )
        no_results_suggestion = (
            "No live web search results matched your selected Indian transport modes or optional filters. "
            "Ensure internet access is available, or relax your Max Budget / Max Duration filters and try Search Again."
        )

    return disruption, ranked, agent_summary, no_results_suggestion, corridor_info, web_results
