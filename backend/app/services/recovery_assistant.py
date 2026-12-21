import json
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models.disruption import Disruption
from app.models.transport_schedule import TransportSchedule
from app.models.trip import Trip
from app.schemas.dashboard import (
    BookingLinkSchema,
    ChatHistoryTurn,
    RecoveryAnalysisResponse,
    RecoveryChatResponse,
    RecoveryOptionSchema,
    RejectedAlternativeSchema,
    RouteLegSchema,
)

DATA_SOURCE_LABEL = "Sample Transport Dataset (SQLite Schedule — Not Live Carrier Feed)"
CORRIDOR_ESTIMATE_LABEL = "Sample Transport Dataset (Corridor Estimate — Not Live Carrier Feed)"
UNVERIFIED_AVAILABILITY = "Unverified — Sample Schedule (Verify availability on official carrier site)"
DATA_DISCLAIMER = (
    "Schedules, fares, and transfer times use your SQLite Sample Transport Dataset and are NOT "
    "live carrier availability feeds. Verify seat/ticket availability on the official transport provider websites before booking."
)


def _parse_hhmm(hhmm: str) -> Optional[int]:
    """Convert HH:MM into minutes since midnight."""
    try:
        parts = hhmm.strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return None


def _combine_trip_date_and_hhmm(base_dt: datetime, hhmm: str, min_dt: datetime) -> datetime:
    """Attach travel date to HH:MM, rolling to next day if earlier than min_dt."""
    parsed = _parse_hhmm(hhmm)
    if parsed is None:
        return min_dt + timedelta(minutes=45)
    hour, minute = divmod(parsed, 60)
    candidate = base_dt.replace(hour=hour % 24, minute=minute, second=0, microsecond=0)
    if candidate < min_dt:
        candidate += timedelta(days=1)
    return candidate


def _schedule_to_leg(
    sched: TransportSchedule, dep_dt: datetime
) -> RouteLegSchema:
    arr_dt = dep_dt + timedelta(minutes=sched.duration_minutes)
    return RouteLegSchema(
        mode=sched.mode,
        operator_name=sched.operator_name,
        service_number=sched.service_number,
        origin_city=sched.origin_city,
        destination_city=sched.destination_city,
        stops=sched.stops,
        departure_time=dep_dt.strftime("%Y-%m-%d %H:%M"),
        arrival_time=arr_dt.strftime("%Y-%m-%d %H:%M"),
        duration_minutes=sched.duration_minutes,
        fare_per_passenger=round(float(sched.fare), 2),
        service_status=sched.service_status,
        booking_url=sched.booking_url,
    )


def _dedupe_booking_links(legs: list[RouteLegSchema]) -> list[BookingLinkSchema]:
    seen: set[tuple[str, str]] = set()
    links: list[BookingLinkSchema] = []
    for leg in legs:
        key = (leg.operator_name, leg.booking_url)
        if key not in seen:
            seen.add(key)
            links.append(
                BookingLinkSchema(
                    provider=leg.operator_name,
                    mode=leg.mode,
                    url=leg.booking_url,
                )
            )
    return links


def _is_disrupted_same_service(
    sched: TransportSchedule, trip: Trip, disruption: Disruption
) -> Optional[str]:
    """Return rejection reason if this schedule is unusable for recovery, else None."""
    status_lower = sched.service_status.lower()
    if status_lower in {"cancelled", "suspended"}:
        return f"Service {sched.service_number} ({sched.operator_name}) is currently {sched.service_status} in Transport Data."

    if (
        disruption.disruption_type in {"Cancellation", "Route Change", "Route suspension"}
        and sched.mode.lower() == trip.transport_type.lower()
        and trip.carrier_name
        and trip.carrier_name.lower() in sched.operator_name.lower()
    ):
        return f"Matches disrupted carrier '{trip.carrier_name}' affected by {disruption.disruption_type}."

    if (
        disruption.disruption_type in {"Cancellation", "Route suspension"}
        and sched.mode.lower() == trip.transport_type.lower()
        and status_lower == "delayed"
    ):
        return f"Same mode ({sched.mode}) is also reporting delays during your {disruption.disruption_type.lower()}."

    return None


def _compute_feasibility_score(
    legs: list[RouteLegSchema],
    total_duration: int,
    total_cost: float,
    comfort_score: int,
    wait_minutes: int,
    trip: Trip,
    disruption: Disruption,
) -> int:
    score = 80
    modes = {leg.mode for leg in legs}
    if trip.transport_type not in modes:
        score += 8
    elif disruption.disruption_type in {"Cancellation", "Route suspension"}:
        score -= 10

    if len(legs) == 1:
        score += 5
    else:
        score -= 4
        if wait_minutes <= 60:
            score += 3
        elif wait_minutes > 150:
            score -= 6

    if total_cost <= trip.budget:
        score += 6
    else:
        score -= min(18, int(((total_cost - trip.budget) / max(trip.budget, 1.0)) * 20))

    if any(leg.service_status == "Delayed" for leg in legs):
        score -= 10
    elif any(leg.service_status == "Route Change" for leg in legs):
        score -= 6

    score += int((comfort_score - 70) / 8)
    if total_duration <= 150:
        score += 4
    elif total_duration >= 600:
        score -= 5

    return max(15, min(98, score))


def _build_option_from_legs(
    legs: list[RouteLegSchema],
    wait_minutes: int,
    transfer_city: Optional[str],
    comfort_score: int,
    trip: Trip,
    disruption: Disruption,
    data_source_label: str,
) -> RecoveryOptionSchema:
    first_leg = legs[0]
    last_leg = legs[-1]
    dep_dt = datetime.strptime(first_leg.departure_time, "%Y-%m-%d %H:%M")
    arr_dt = datetime.strptime(last_leg.arrival_time, "%Y-%m-%d %H:%M")
    total_duration = max(1, int((arr_dt - dep_dt).total_seconds() // 60))

    per_pax = round(sum(leg.fare_per_passenger for leg in legs), 2)
    total_cost = round(per_pax * trip.passenger_count, 2)
    within_budget = total_cost <= trip.budget

    combination = " + ".join(leg.mode for leg in legs)
    recommended_mode = legs[0].mode if len(legs) == 1 else combination
    operators = " -> ".join(f"{leg.operator_name} ({leg.service_number})" for leg in legs)

    if transfer_city:
        route_summary = (
            f"{trip.source} -> {transfer_city} ({legs[0].mode}) -> "
            f"{trip.destination} ({legs[1].mode})"
        )
        transfer_locations = f"{transfer_city} ({wait_minutes} min connection wait)"
    else:
        stops_note = f" via {legs[0].stops}" if legs[0].stops else ""
        route_summary = f"Direct {legs[0].mode}: {trip.source} -> {trip.destination}{stops_note}"
        transfer_locations = "Direct (No transfer)"

    score = _compute_feasibility_score(
        legs=legs,
        total_duration=total_duration,
        total_cost=total_cost,
        comfort_score=comfort_score,
        wait_minutes=wait_minutes,
        trip=trip,
        disruption=disruption,
    )

    budget_phrase = (
        f"within your ${trip.budget:.2f} budget"
        if within_budget
        else f"${total_cost - trip.budget:.2f} above your ${trip.budget:.2f} budget"
    )
    transfer_phrase = (
        f"Includes a {wait_minutes}-minute transfer at {transfer_city}."
        if transfer_city
        else "Direct single-leg service with no transfer needed."
    )
    rationale = (
        f"{combination} option for {trip.passenger_count} passenger(s) at ${total_cost:.2f} total "
        f"({budget_phrase}), arriving {last_leg.arrival_time}. {transfer_phrase}"
    )

    return RecoveryOptionSchema(
        recommended_mode=recommended_mode,
        transport_combination=combination,
        operator_name=operators,
        route_summary=route_summary,
        departure_time=first_leg.departure_time,
        arrival_time=last_leg.arrival_time,
        duration_minutes=total_duration,
        estimated_cost=total_cost,
        per_passenger_cost=per_pax,
        within_budget=within_budget,
        transfer_locations=transfer_locations,
        connection_waiting_minutes=wait_minutes,
        comfort_score=comfort_score,
        feasibility_score=score,
        is_feasible=True,
        ranking_category="Feasible Alternative",
        ranking_tags=[],
        availability_status=UNVERIFIED_AVAILABILITY,
        ai_rationale=rationale,
        data_source_label=data_source_label,
        legs=legs,
        booking_links=_dedupe_booking_links(legs),
    )


def _assign_rankings(options: list[RecoveryOptionSchema]) -> list[RecoveryOptionSchema]:
    if not options:
        return options

    cheapest = min(options, key=lambda o: (o.estimated_cost, o.duration_minutes))
    fastest = min(options, key=lambda o: (o.duration_minutes, o.estimated_cost))
    most_comfortable = max(options, key=lambda o: (o.comfort_score, -o.connection_waiting_minutes))
    best_overall = max(
        options,
        key=lambda o: (o.within_budget, o.feasibility_score, -o.duration_minutes),
    )

    for opt in options:
        tags: list[str] = []
        if opt is best_overall:
            tags.append("Best Overall")
        if opt is fastest:
            tags.append("Fastest")
        if opt is cheapest:
            tags.append("Cheapest")
        if opt is most_comfortable:
            tags.append("Most Comfortable")
        opt.ranking_tags = tags
        opt.ranking_category = tags[0] if tags else "Feasible Alternative"
        if tags:
            opt.ai_rationale = f"Ranked {', '.join(tags)}: {opt.ai_rationale}"

    options.sort(
        key=lambda o: (
            "Best Overall" not in o.ranking_tags,
            not o.within_budget,
            -o.feasibility_score,
            o.duration_minutes,
        )
    )
    return options


def _synthesize_fallback_schedules(trip: Trip) -> list[TransportSchedule]:
    """Generate clearly labeled corridor fallback schedules when custom cities are not in SQLite."""
    factor = ((len(trip.source) + len(trip.destination)) % 4) * 15
    hub_city = f"{trip.source[:3].upper()}-{trip.destination[:3].upper()} Junction"
    base_dep = trip.travel_datetime + timedelta(minutes=40)

    def fmt(dt: datetime) -> str:
        return dt.strftime("%H:%M")

    train_url = "https://www.irctc.co.in/nget/train-search"
    bus_url = "https://www.redbus.in"
    flight_url = "https://www.goindigo.in"

    return [
        TransportSchedule(
            mode="Train",
            operator_name="InterCity Express Rail (Sample Estimate)",
            service_number="EX-101",
            origin_city=trip.source,
            destination_city=trip.destination,
            stops=f"{trip.source} Central; {trip.destination} Terminal",
            departure_time=fmt(base_dep + timedelta(minutes=25)),
            arrival_time=fmt(base_dep + timedelta(minutes=25 + 165 + factor)),
            duration_minutes=165 + factor,
            fare=round(52.0 + factor * 0.4, 2),
            service_status="On Time",
            comfort_score=86,
            availability_note=UNVERIFIED_AVAILABILITY,
            booking_url=train_url,
            data_source=CORRIDOR_ESTIMATE_LABEL,
            is_sample_data=True,
        ),
        TransportSchedule(
            mode="Bus",
            operator_name="MetroCoach Express (Sample Estimate)",
            service_number="MC-204",
            origin_city=trip.source,
            destination_city=trip.destination,
            stops=f"{trip.source} Coach Hub; {trip.destination} Plaza",
            departure_time=fmt(base_dep + timedelta(minutes=15)),
            arrival_time=fmt(base_dep + timedelta(minutes=15 + 225 + factor)),
            duration_minutes=225 + factor,
            fare=round(29.0 + factor * 0.25, 2),
            service_status="On Time",
            comfort_score=70,
            availability_note=UNVERIFIED_AVAILABILITY,
            booking_url=bus_url,
            data_source=CORRIDOR_ESTIMATE_LABEL,
            is_sample_data=True,
        ),
        TransportSchedule(
            mode="Flight",
            operator_name="RegionalSky AirLink (Sample Estimate)",
            service_number="RS-410",
            origin_city=trip.source,
            destination_city=trip.destination,
            stops=f"{trip.source} Airport -> {trip.destination} Airport",
            departure_time=fmt(base_dep + timedelta(minutes=75)),
            arrival_time=fmt(base_dep + timedelta(minutes=75 + 80 + factor // 2)),
            duration_minutes=80 + factor // 2,
            fare=round(142.0 + factor * 0.7, 2),
            service_status="On Time",
            comfort_score=82,
            availability_note=UNVERIFIED_AVAILABILITY,
            booking_url=flight_url,
            data_source=CORRIDOR_ESTIMATE_LABEL,
            is_sample_data=True,
        ),
        TransportSchedule(
            mode="Train",
            operator_name="Regional Rail Link (Sample Estimate)",
            service_number="RL-112",
            origin_city=trip.source,
            destination_city=hub_city,
            stops=f"{trip.source} -> {hub_city}",
            departure_time=fmt(base_dep + timedelta(minutes=20)),
            arrival_time=fmt(base_dep + timedelta(minutes=20 + 95)),
            duration_minutes=95,
            fare=24.0,
            service_status="On Time",
            comfort_score=84,
            availability_note=UNVERIFIED_AVAILABILITY,
            booking_url=train_url,
            data_source=CORRIDOR_ESTIMATE_LABEL,
            is_sample_data=True,
        ),
        TransportSchedule(
            mode="Bus",
            operator_name="ConnectCoach Shuttle (Sample Estimate)",
            service_number="CC-309",
            origin_city=hub_city,
            destination_city=trip.destination,
            stops=f"{hub_city} -> {trip.destination}",
            departure_time=fmt(base_dep + timedelta(minutes=155)),
            arrival_time=fmt(base_dep + timedelta(minutes=155 + 100 + factor)),
            duration_minutes=100 + factor,
            fare=18.0,
            service_status="On Time",
            comfort_score=72,
            availability_note=UNVERIFIED_AVAILABILITY,
            booking_url=bus_url,
            data_source=CORRIDOR_ESTIMATE_LABEL,
            is_sample_data=True,
        ),
    ]


def analyze_disruption(
    trip: Trip,
    disruption: Disruption,
    db: Optional[Session] = None,
) -> RecoveryAnalysisResponse:
    """Search SQLite transport schedules for single- and multi-modal alternatives and rank them."""
    delay_offset = (
        min(disruption.delay_minutes, 120)
        if disruption.delay_minutes and "delay" in disruption.disruption_type.lower()
        else 20
    )
    anchor_dt = trip.travel_datetime + timedelta(minutes=delay_offset)

    all_schedules: list[TransportSchedule] = []
    used_fallback = False
    if db is not None:
        all_schedules = db.query(TransportSchedule).all()

    src_lower = trip.source.strip().lower()
    dst_lower = trip.destination.strip().lower()

    direct_rows = [
        s
        for s in all_schedules
        if s.origin_city.strip().lower() == src_lower
        and s.destination_city.strip().lower() == dst_lower
    ]
    from_src_rows = [s for s in all_schedules if s.origin_city.strip().lower() == src_lower]
    to_dst_rows = [s for s in all_schedules if s.destination_city.strip().lower() == dst_lower]

    has_two_leg_in_db = any(
        l1.destination_city.strip().lower() == l2.origin_city.strip().lower()
        and l1.destination_city.strip().lower() != dst_lower
        for l1 in from_src_rows
        for l2 in to_dst_rows
    )

    if not direct_rows and not has_two_leg_in_db:
        fallback_rows = _synthesize_fallback_schedules(trip)
        used_fallback = True
        direct_rows = [
            s
            for s in fallback_rows
            if s.origin_city.strip().lower() == src_lower
            and s.destination_city.strip().lower() == dst_lower
        ]
        from_src_rows = [s for s in fallback_rows if s.origin_city.strip().lower() == src_lower]
        to_dst_rows = [s for s in fallback_rows if s.destination_city.strip().lower() == dst_lower]

    source_label = CORRIDOR_ESTIMATE_LABEL if used_fallback else DATA_SOURCE_LABEL
    options: list[RecoveryOptionSchema] = []
    rejected: list[RejectedAlternativeSchema] = []

    for sched in direct_rows:
        dep_dt = _combine_trip_date_and_hhmm(trip.travel_datetime, sched.departure_time, anchor_dt)
        rejection_reason = _is_disrupted_same_service(sched, trip, disruption)
        if rejection_reason:
            rejected.append(
                RejectedAlternativeSchema(
                    mode=sched.mode,
                    operator_name=f"{sched.operator_name} ({sched.service_number})",
                    route_summary=f"Direct {sched.mode}: {sched.origin_city} -> {sched.destination_city}",
                    departure_time=dep_dt.strftime("%Y-%m-%d %H:%M"),
                    reason=rejection_reason,
                    data_source_label=source_label,
                )
            )
            continue

        leg = _schedule_to_leg(sched, dep_dt)
        options.append(
            _build_option_from_legs(
                legs=[leg],
                wait_minutes=0,
                transfer_city=None,
                comfort_score=sched.comfort_score,
                trip=trip,
                disruption=disruption,
                data_source_label=source_label,
            )
        )

    seen_pairs: set[tuple[str, str]] = set()
    for l1 in from_src_rows:
        hub_lower = l1.destination_city.strip().lower()
        if hub_lower == dst_lower:
            continue
        for l2 in to_dst_rows:
            if l2.origin_city.strip().lower() != hub_lower:
                continue
            pair_key = (l1.service_number, l2.service_number)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)

            dep1_dt = _combine_trip_date_and_hhmm(trip.travel_datetime, l1.departure_time, anchor_dt)
            arr1_dt = dep1_dt + timedelta(minutes=l1.duration_minutes)

            rej1 = _is_disrupted_same_service(l1, trip, disruption)
            rej2 = _is_disrupted_same_service(l2, trip, disruption)
            if rej1 or rej2:
                rejected.append(
                    RejectedAlternativeSchema(
                        mode=f"{l1.mode} + {l2.mode}",
                        operator_name=f"{l1.operator_name} -> {l2.operator_name}",
                        route_summary=f"{trip.source} -> {l1.destination_city} -> {trip.destination}",
                        departure_time=dep1_dt.strftime("%Y-%m-%d %H:%M"),
                        reason=rej1 or rej2 or "Leg disrupted.",
                        data_source_label=source_label,
                    )
                )
                continue

            dep2_dt = _combine_trip_date_and_hhmm(arr1_dt, l2.departure_time, arr1_dt)
            wait_minutes = int((dep2_dt - arr1_dt).total_seconds() // 60)
            if wait_minutes < 25:
                rejected.append(
                    RejectedAlternativeSchema(
                        mode=f"{l1.mode} + {l2.mode}",
                        operator_name=f"{l1.operator_name} -> {l2.operator_name}",
                        route_summary=f"{trip.source} -> {l1.destination_city} -> {trip.destination}",
                        departure_time=dep1_dt.strftime("%Y-%m-%d %H:%M"),
                        reason=(
                            f"Transfer window at {l1.destination_city} is only {wait_minutes} min "
                            "(minimum 25 min required for safe connection)."
                        ),
                        data_source_label=source_label,
                    )
                )
                continue
            if wait_minutes > 360:
                rejected.append(
                    RejectedAlternativeSchema(
                        mode=f"{l1.mode} + {l2.mode}",
                        operator_name=f"{l1.operator_name} -> {l2.operator_name}",
                        route_summary=f"{trip.source} -> {l1.destination_city} -> {trip.destination}",
                        departure_time=dep1_dt.strftime("%Y-%m-%d %H:%M"),
                        reason=(
                            f"Excessive connection layover at {l1.destination_city} "
                            f"({wait_minutes} min > 6h threshold)."
                        ),
                        data_source_label=source_label,
                    )
                )
                continue

            leg1 = _schedule_to_leg(l1, dep1_dt)
            leg2 = _schedule_to_leg(l2, dep2_dt)
            avg_comfort = max(40, int((l1.comfort_score + l2.comfort_score) / 2) - 5)
            options.append(
                _build_option_from_legs(
                    legs=[leg1, leg2],
                    wait_minutes=wait_minutes,
                    transfer_city=l1.destination_city,
                    comfort_score=avg_comfort,
                    trip=trip,
                    disruption=disruption,
                    data_source_label=source_label,
                )
            )

    options = _assign_rankings(options)

    if options:
        top = options[0]
        summary = (
            f"Evaluated {len(options)} feasible multi-modal recovery option(s) (and {len(rejected)} rejected) "
            f"for your disrupted {trip.transport_type} journey ({trip.source} -> {trip.destination}, "
            f"{trip.passenger_count} passenger(s), ${trip.budget:.2f} budget). "
            f"Best overall: {top.transport_combination} via {top.operator_name} "
            f"(arriving {top.arrival_time}, est. ${top.estimated_cost:.2f})."
        )
    else:
        summary = (
            f"No feasible active schedules found in the current Transport Dataset for "
            f"{trip.source} -> {trip.destination}. Review rejected services below or update schedules in Admin Console."
        )

    return RecoveryAnalysisResponse(
        disruption_id=disruption.id,
        trip_id=trip.id,
        source=trip.source,
        destination=trip.destination,
        original_mode=trip.transport_type,
        passenger_count=trip.passenger_count,
        budget=trip.budget,
        disruption_type=disruption.disruption_type,
        analysis_summary=summary,
        data_disclaimer=DATA_DISCLAIMER,
        options=options,
        rejected_alternatives=rejected,
    )


def chat_with_recovery_assistant(
    db: Session,
    trip: Trip,
    disruption: Disruption,
    message: str,
    history: list[ChatHistoryTurn],
) -> RecoveryChatResponse:
    """Ground AI Recovery Assistant responses strictly in real trip, disruption, and schedule data."""
    analysis = analyze_disruption(trip=trip, disruption=disruption, db=db)
    options = analysis.options
    rejected = analysis.rejected_alternatives
    q = message.strip().lower()
    prev_context = " ".join(turn.content.lower() for turn in history[-4:])

    if not options:
        reply = (
            f"For your {trip.transport_type} trip from {trip.source} to {trip.destination} "
            f"({disruption.disruption_type}), no feasible alternatives are currently active in the "
            "SQLite Transport Schedule dataset."
        )
        if rejected:
            rej_lines = "; ".join(f"{r.mode} ({r.operator_name}): {r.reason}" for r in rejected[:3])
            reply += f" Rejected services: {rej_lines}"
        return RecoveryChatResponse(
            reply=reply,
            disruption_id=disruption.id,
            trip_id=trip.id,
            referenced_options=[],
            data_disclaimer=analysis.data_disclaimer,
        )

    cheapest = min(options, key=lambda o: o.estimated_cost)
    fastest = min(options, key=lambda o: o.duration_minutes)
    most_comfortable = max(options, key=lambda o: o.comfort_score)
    best_overall = options[0]
    multimodal = [o for o in options if "+" in o.transport_combination]

    def fmt_opt(opt: RecoveryOptionSchema) -> str:
        budget_note = "within budget" if opt.within_budget else f"${opt.estimated_cost - trip.budget:.2f} over budget"
        links = ", ".join(f"{b.provider}: {b.url}" for b in opt.booking_links)
        return (
            f"{opt.transport_combination} via {opt.operator_name} | "
            f"Dep {opt.departure_time} -> Arr {opt.arrival_time} ({opt.duration_minutes}m) | "
            f"Est. total ${opt.estimated_cost:.2f} for {trip.passenger_count} pax ({budget_note}) | "
            f"Transfer: {opt.transfer_locations} | Comfort {opt.comfort_score}/100 | "
            f"Booking: {links}"
        )

    referenced: list[str] = []

    if any(k in q for k in ("reject", "excluded", "cancelled", "suspended", "why not", "unavailable")):
        if rejected:
            lines = [f"- {r.mode} ({r.operator_name}, dep {r.departure_time}): {r.reason}" for r in rejected]
            reply = (
                f"Here are the {len(rejected)} alternative(s) excluded for {trip.source} -> {trip.destination}:\n"
                + "\n".join(lines)
            )
        else:
            reply = (
                f"None of the evaluated sample services for {trip.source} -> {trip.destination} were rejected; "
                f"all {len(options)} options are currently feasible."
            )
        referenced = [r.operator_name for r in rejected]

    elif any(k in q for k in ("cheap", "budget", "cost", "price", "affordable", "money")):
        within = [o for o in options if o.within_budget]
        referenced = [cheapest.operator_name]
        reply = (
            f"Cheapest option for {trip.passenger_count} passenger(s) (budget ${trip.budget:.2f}):\n"
            f"- {fmt_opt(cheapest)}\n"
            f"Within your budget: {len(within)} of {len(options)} feasible option(s). "
            "Note: Fares come from the Sample Transport Dataset; verify final pricing on the official carrier site."
        )

    elif any(k in q for k in ("fast", "quick", "earliest", "soon", "duration", "time", "arrive")):
        referenced = [fastest.operator_name]
        reply = (
            f"Fastest recovery option:\n- {fmt_opt(fastest)}\n"
            f"Why recommended: Shortest total duration ({fastest.duration_minutes} mins) to minimize arrival delay."
        )

    elif any(k in q for k in ("comfort", "relax", "spacious", "smooth")):
        referenced = [most_comfortable.operator_name]
        reply = (
            f"Most comfortable option (score {most_comfortable.comfort_score}/100):\n"
            f"- {fmt_opt(most_comfortable)}"
        )

    elif any(k in q for k in ("multi", "combo", "combination", "transfer", "connection", "wait", "train +", "bus +")):
        if multimodal:
            lines = [f"- {fmt_opt(o)}" for o in multimodal[:3]]
            referenced = [o.operator_name for o in multimodal[:3]]
            reply = (
                f"Found {len(multimodal)} multi-modal connection(s) for {trip.source} -> {trip.destination}:\n"
                + "\n".join(lines)
            )
        else:
            referenced = [best_overall.operator_name]
            reply = (
                f"No 2-leg multi-modal combinations were needed or available for {trip.source} -> {trip.destination}; "
                f"direct options are available instead, led by:\n- {fmt_opt(best_overall)}"
            )

    elif any(k in q for k in ("book", "ticket", "seat", "available", "availability", "link", "website")):
        target = cheapest if "cheap" in prev_context else fastest if "fast" in prev_context else best_overall
        referenced = [target.operator_name]
        links = "\n".join(f"- {b.provider} ({b.mode}): {b.url}" for b in target.booking_links)
        reply = (
            f"Ticket availability is NOT live-verified because schedules are currently from our Sample Transport Dataset.\n"
            f"Official booking portals for {target.transport_combination} ({target.operator_name}):\n{links}"
        )

    elif any(k in q for k in ("why", "explain", "recommend", "best", "compare", "summary", "status", "disrupt")):
        referenced = [best_overall.operator_name, fastest.operator_name, cheapest.operator_name]
        reply = (
            f"Journey context: {trip.transport_type} from {trip.source} -> {trip.destination} on "
            f"{trip.travel_datetime.strftime('%Y-%m-%d %H:%M')} for {trip.passenger_count} pax (budget ${trip.budget:.2f}). "
            f"Reported disruption: {disruption.disruption_type} ({disruption.severity} severity).\n\n"
            f"Best Overall: {fmt_opt(best_overall)}\n"
            f"Fastest: {fastest.transport_combination} ({fastest.duration_minutes}m, ${fastest.estimated_cost:.2f})\n"
            f"Cheapest: {cheapest.transport_combination} (${cheapest.estimated_cost:.2f}, {cheapest.duration_minutes}m)\n"
            f"Rejected alternatives: {len(rejected)}."
        )

    else:
        mode_matches = [
            o for o in options
            if any(m in q for m in ("train", "bus", "flight"))
            and any(m in o.transport_combination.lower() for m in ("train", "bus", "flight") if m in q)
        ]
        subset = mode_matches[:3] if mode_matches else options[:3]
        referenced = [o.operator_name for o in subset]
        lines = [f"- [{o.ranking_category}] {fmt_opt(o)}" for o in subset]
        reply = (
            f"Based on your {disruption.disruption_type} on {trip.source} -> {trip.destination} "
            f"({trip.passenger_count} pax, ${trip.budget:.2f} budget), here are the matching options:\n"
            + "\n".join(lines)
            + "\nAsk me about cheapest, fastest, transfers, rejected routes, or official booking links."
        )

    return RecoveryChatResponse(
        reply=reply,
        disruption_id=disruption.id,
        trip_id=trip.id,
        referenced_options=list(dict.fromkeys(referenced)),
        data_disclaimer=analysis.data_disclaimer,
    )


def serialize_plan_json_fields(plan) -> tuple[list[dict], list[dict]]:
    """Safely deserialize booking_links_json and legs_json stored on RecoveryPlan."""
    booking_links = []
    legs = []
    if getattr(plan, "booking_links_json", None):
        try:
            booking_links = json.loads(plan.booking_links_json)
        except Exception:
            booking_links = []
    if getattr(plan, "legs_json", None):
        try:
            legs = json.loads(plan.legs_json)
        except Exception:
            legs = []
    return booking_links, legs
