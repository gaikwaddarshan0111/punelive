from time import time
from datetime import datetime, timezone
from app.services.gtfs import (
    routes_cache,
    get_route_stops
)
from app.services.cache import get_cached_buses


def find_direct_routes(source: str, destination: str):

    source_query = source.strip().casefold()
    destination_query = destination.strip().casefold()

    results = []

    for route_id, route in routes_cache.items():

        stops = get_route_stops(route_id)

        source_matches = [
            stop for stop in stops
            if source_query in stop["stop_name"].casefold()
        ]

        destination_matches = [
            stop for stop in stops
            if destination_query in stop["stop_name"].casefold()
        ]

        for source_stop in source_matches:

            for destination_stop in destination_matches:

                source_sequence = source_stop["stop_sequence"]
                destination_sequence = destination_stop["stop_sequence"]

                if source_sequence >= destination_sequence:
                    continue

                results.append({
                    "route_id": route_id,
                    "route_number": route["route_number"],
                    "route_name": route["route_name"],
                    "boarding_stop": source_stop,
                    "destination_stop": destination_stop,
                    "stops_between": (
                        destination_sequence - source_sequence - 1
                    )
                })

    results.sort(
        key=lambda route: (
            route["boarding_stop"]["stop_name"].casefold()
            != source_query,

            route["destination_stop"]["stop_name"].casefold()
            != destination_query,

            route["stops_between"]
    )
)

    return results



def find_live_journeys(
    source: str = "",
    destination: str = "",
    source_stop_id: str | None = None,
    destination_stop_id: str | None = None
):

    if source_stop_id and destination_stop_id:

        journeys = find_direct_routes_by_stop_ids(
            source_stop_id,
            destination_stop_id
        )

    else:

        journeys = find_direct_routes(
            source,
            destination
        )

    buses = get_cached_buses()

    active_buses = {}

    for bus in buses:

        if not bus.route_id:
            continue

        if bus.tracking_status not in ("live", "delayed"):
            continue

        active_buses.setdefault(
            bus.route_id,
            []
        ).append(bus)

    for journey in journeys:

        matching_buses = active_buses.get(
            journey["route_id"],
            []
        )

        journey["active_buses"] = len(matching_buses)

        journey["live_buses"] = matching_buses

    return journeys


def recommend_journeys(
    source: str = "",
    destination: str = "",
    source_stop_id: str | None = None,
    destination_stop_id: str | None = None
):

    journeys = find_live_journeys(
        source=source,
        destination=destination,
        source_stop_id=source_stop_id,
        destination_stop_id=destination_stop_id
    )

    recommendations = []
    seen = set()
    now = int(time())

    for journey in journeys:

        boarding_id = journey["boarding_stop"]["stop_id"]

        destination_id = journey["destination_stop"]["stop_id"]

        for bus in journey["live_buses"]:

            if not bus.trip_timestamp:
                continue

            if not 0 <= now - bus.trip_timestamp <= 300:
                continue

            boarding_stop = next(
                (
                    stop for stop in bus.upcoming_stops
                    if stop.stop_id == boarding_id
                    and stop.arrival_timestamp > now
                ),
                None
            )

            if boarding_stop is None:
                continue

            destination_stop = next(
                (
                    stop for stop in bus.upcoming_stops
                    if stop.stop_id == destination_id
                    and stop.arrival_timestamp >
                    boarding_stop.arrival_timestamp
                ),
                None
            )

            if destination_stop is None:
                continue

            key = (
                bus.bus_id,
                bus.trip_id,
                boarding_id,
                destination_id
            )

            if key in seen:
                continue

            seen.add(key)

            waiting_seconds = (
                boarding_stop.arrival_timestamp - now
            )

            travel_seconds = (
                destination_stop.arrival_timestamp
                - boarding_stop.arrival_timestamp
            )

            recommendations.append({
                "bus_id": bus.bus_id,
                "trip_id": bus.trip_id,
                "route_id": bus.route_id,
                "route_number": bus.route_number,
                "route_name": bus.route_name,

                "boarding_stop": journey["boarding_stop"],
                "destination_stop": journey["destination_stop"],

                "waiting_minutes": round(
                    waiting_seconds / 60, 1
                ),

                "travel_minutes": round(
                    travel_seconds / 60, 1
                ),

                "total_journey_minutes": round(
                    (waiting_seconds + travel_seconds) / 60,
                    1
                ),

                "boarding_time": datetime.fromtimestamp(
                    boarding_stop.arrival_timestamp,
                    tz=timezone.utc
                ),

                "destination_time": datetime.fromtimestamp(
                    destination_stop.arrival_timestamp,
                    tz=timezone.utc
                ),

                "latitude": bus.latitude,
                "longitude": bus.longitude,

                "intermediate_stops": journey["stops_between"]
            })

    recommendations.sort(
        key=lambda item: (
            item["boarding_stop"]["stop_name"].casefold()
            != source.strip().casefold(),

            item["destination_stop"]["stop_name"].casefold()
            != destination.strip().casefold(),

            item["boarding_time"]
        )
    )

    return recommendations

def find_direct_routes_by_stop_ids(
        source_stop_id: str,
        destination_stop_id: str
):

    results = []

    for route_id, route in routes_cache.items():

        stops = get_route_stops(route_id)

        source_matches = [
            stop for stop in stops
            if stop["stop_id"] == source_stop_id
        ]

        destination_matches = [
            stop for stop in stops
            if stop["stop_id"] == destination_stop_id
        ]

        for source_stop in source_matches:

            for destination_stop in destination_matches:

                source_sequence = source_stop["stop_sequence"]
                destination_sequence = destination_stop["stop_sequence"]

                if source_sequence >= destination_sequence:
                    continue

                results.append({
                    "route_id": route_id,
                    "route_number": route["route_number"],
                    "route_name": route["route_name"],
                    "boarding_stop": source_stop,
                    "destination_stop": destination_stop,
                    "stops_between": (
                        destination_sequence - source_sequence - 1
                    )
                })

    results.sort(
        key=lambda route: route["stops_between"]
    )

    return results
