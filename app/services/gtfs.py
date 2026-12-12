import csv
from pathlib import Path
from collections import defaultdict, Counter

GTFS_DIR = Path(__file__).resolve().parents[2] / "data" / "gtfs"

routes_cache: dict = {}
stops_cache: dict = {}
route_stops_cache: dict[str, list[str]] = {}

def load_routes():
    with open(
        GTFS_DIR / "routes.txt",
        encoding="utf-8-sig",
        newline=""
    ) as file:
        
        reader = csv.DictReader(file)

        for row in reader:
            routes_cache[row["route_id"]] = {
                "route_id": row["route_id"],
                "route_number": row["route_short_name"],
                "route_name": row["route_long_name"]
            }

    return routes_cache


def load_stops():
    with open(
        GTFS_DIR / "stops.txt",
        encoding="utf-8-sig",
        newline=""
    ) as file:
        
        reader = csv.DictReader(file)

        for row in reader:
            stops_cache[row["stop_id"]] = {
                "stop_id": row["stop_id"],
                "stop_name": row["stop_name"],
                "latitude": float(row["stop_lat"]),
                "longitude": float(row["stop_lon"])
            }

    return stops_cache

def get_route(route_id: str):
    return routes_cache.get(route_id)

def get_stop(stop_id: str):
    return stops_cache.get(stop_id)

def search_stops(query: str, limit: int = 20):

    search_query = query.strip().casefold()

    matches = [
        stop for stop in stops_cache.values()
        if search_query in stop["stop_name"].casefold()
    ]

    matches.sort(
        key=lambda stop: (
            not stop["stop_name"].casefold().startswith(
                search_query
            ),
            stop["stop_name"].casefold()
        )
    )

    return matches[:limit]

def load_route_stops():

    trip_routes = {}
    trip_stops = defaultdict(list)

    # Step 1: Map trip IDs to route IDs
    with open(
        GTFS_DIR / "trips.txt",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        for row in csv.DictReader(file):
            trip_routes[row["trip_id"]] = row["route_id"]

    # Step 2: Collect stops for each trip
    with open(
        GTFS_DIR / "stop_times.txt",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        for row in csv.DictReader(file):

            trip_id = row["trip_id"]

            if trip_id not in trip_routes:
                continue

            trip_stops[trip_id].append(
                (
                    int(row["stop_sequence"]),
                    row["stop_id"]
                )
            )

    # Step 3: Group stop patterns by route
    route_patterns = defaultdict(Counter)

    for trip_id, stops in trip_stops.items():

        route_id = trip_routes[trip_id]

        ordered_stops = tuple(
            stop_id
            for _, stop_id in sorted(stops)
        )

        route_patterns[route_id][ordered_stops] += 1

    # Step 4: Select the most common pattern
    route_stops_cache.clear()

    for route_id, patterns in route_patterns.items():

        most_common_pattern = patterns.most_common(1)[0][0]

        route_stops_cache[route_id] = list(
            most_common_pattern
        )

    return route_stops_cache

def get_route_stops(route_id: str):

    stop_ids = route_stops_cache.get(route_id, [])

    return [
        {
            "stop_sequence": index,
            **stops_cache[stop_id]
        }
        for index, stop_id in enumerate(stop_ids, start=1)
        if stop_id in stops_cache
    ]