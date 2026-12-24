from math import radians, sin, cos, sqrt, atan2, degrees
from time import time
from datetime import datetime, timezone

from app.schemas.bus import BusPosition
from app.services.gtfs import get_route_stops
from app.services.shapes import get_route_shape

EARTH_RADIUS_METERS = 6371000

MAX_ROUTE_DEVIATION_METERS = 150.0

STOP_PROXIMITY_METERS = 50.0

def haversine_distance(
        lat1: float,
        lon1: float,
        lat2: float,
        lon2: float
) -> float:

    lat1 = radians(lat1)
    lon1 = radians(lon1)
    lat2 = radians(lat2)
    lon2 = radians(lon2)


    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    a = (
        sin(delta_lat / 2) ** 2
        + cos(lat1)
        * cos(lat2)
        * sin(delta_lon / 2) ** 2
    )

    a = min(1.0, max(0.0, a))

    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return EARTH_RADIUS_METERS * c


def calculate_cumulative_distances(
        coordinates: list[list[float]]
) -> list[float]:

    if not coordinates:
        return []

    cumulative_distances = [0.0]

    total_distance = 0.0

    for index in range(1, len(coordinates)):

        previous_point = coordinates[index - 1]
        current_point = coordinates[index]

        segement_distance = haversine_distance(
            previous_point[0],
            previous_point[1],
            current_point[0],
            current_point[1]
        )

        total_distance += segement_distance

        cumulative_distances.append(total_distance)

    return cumulative_distances


def project_point_to_segment(
    latitude: float,
    longitude: float,
    start: list[float],
    end: list[float]
) -> dict:

    reference_latitude = radians(latitude)

    # Convert coordinates into local meters

    def to_xy(lat, lon):

        x = (
            radians(lon - longitude)
            * EARTH_RADIUS_METERS
            * cos(reference_latitude)
        )

        y = (
            radians(lat - latitude)
            * EARTH_RADIUS_METERS
        )

        return x, y

    ax, ay = to_xy(start[0], start[1])
    bx, by = to_xy(end[0], end[1])

    dx = bx - ax
    dy = by - ay

    segment_length_squared = dx * dx + dy * dy

    if segment_length_squared == 0:

        fraction = 0.0

    else:

        fraction = (
            -ax * dx - ay * dy
        ) / segment_length_squared

        fraction = max(0.0, min(1.0, fraction))

    projected_latitude = (
        start[0] + fraction * (end[0] - start[0])
    )

    projected_longitude = (
        start[1] + fraction * (end[1] - start[1])
    )

    distance = haversine_distance(
        latitude,
        longitude,
        projected_latitude,
        projected_longitude
    )

    return {
        "latitude": projected_latitude,
        "longitude": projected_longitude,
        "fraction": fraction,
        "distance_meters": distance
    }


def match_position_to_route(
    latitude: float,
    longitude: float,
    coordinates: list[list[float]]
) -> dict | None:

    if len(coordinates) < 2:
        return None

    best_match = None

    for index in range(len(coordinates) - 1):

        start = coordinates[index]
        end = coordinates[index + 1]

        match = project_point_to_segment(
            latitude,
            longitude,
            start,
            end
        )

        match["segment_index"] = index

        if (
            best_match is None
            or match["distance_meters"]
            < best_match["distance_meters"]
        ):

            best_match = match

    return best_match


def calculate_route_progress(
    latitude: float,
    longitude: float,
    coordinates: list[list[float]]
) -> dict | None:

    if len(coordinates) < 2:
        return None

    cumulative_distances = calculate_cumulative_distances(
        coordinates
    )

    total_distance = cumulative_distances[-1]

    if total_distance <= 0:
        return None

    match = match_position_to_route(
        latitude,
        longitude,
        coordinates
    )

    if match is None:
        return None

    segment_index = match["segment_index"]

    fraction = match["fraction"]

    segment_start_distance = cumulative_distances[
        segment_index
    ]

    segment_end_distance = cumulative_distances[
        segment_index + 1
    ]

    segment_distance = (
        segment_end_distance - segment_start_distance
    )

    travelled_distance = (
        segment_start_distance
        + fraction * segment_distance
    )

    remaining_distance = max(
        0.0,
        total_distance - travelled_distance
    )

    progress_percentage = (
        travelled_distance / total_distance
    ) * 100

    is_on_route = (
        match["distance_meters"]
        <= MAX_ROUTE_DEVIATION_METERS
    )

    return {
        "total_distance_meters": round(total_distance, 2),

        "travelled_distance_meters": (
            round(travelled_distance, 2)
            if is_on_route else None
        ),

        "remaining_distance_meters": (
            round(remaining_distance, 2)
            if is_on_route else None
        ),

        "progress_percentage": (
            round(progress_percentage, 2)
            if is_on_route else None
        ),

        "gps_deviation_meters": round(
            match["distance_meters"], 2
        ),

        "segment_index": segment_index,

        "segment_fraction": fraction,

        "matched_latitude": match["latitude"],

        "matched_longitude": match["longitude"],

        "is_on_route": is_on_route,

        "route_status": (
            "on_route" if is_on_route else "off_route"
        )
    }


def calculate_stop_positions(
    stops: list[dict],
    coordinates: list[list[float]]
) -> list[dict]:

    if len(coordinates) < 2:
        return []

    cumulative_distances = calculate_cumulative_distances(
        coordinates
    )

    stop_positions = []

    for stop in stops:

        match = match_position_to_route(
            stop["latitude"],
            stop["longitude"],
            coordinates
        )

        if match is None:
            continue

        segment_index = match["segment_index"]

        segment_start = cumulative_distances[
            segment_index
        ]

        segment_end = cumulative_distances[
            segment_index + 1
        ]

        segment_distance = segment_end - segment_start

        distance_from_start = (
            segment_start
            + match["fraction"] * segment_distance
        )

        stop_positions.append({
            **stop,

            "distance_from_start_meters": round(
                distance_from_start, 2
            ),

            "route_deviation_meters": round(
                match["distance_meters"], 2
            ),

            "segment_index": segment_index,

            "segment_fraction": match["fraction"],

            "matched_latitude": match["latitude"],

            "matched_longitude": match["longitude"]
        })

    return stop_positions


def calculate_stop_statuses(
    stop_positions: list[dict],
    progress: dict | None
) -> dict:

    timeline = []

    current_stop = None
    next_stop = None

    crossed_count = 0

    valid_progress = (
        progress is not None
        and progress.get("is_on_route", False)
        and progress.get("travelled_distance_meters")
        is not None
    )

    if not valid_progress:

        return {
            "current_stop": None,
            "next_stop": None,
            "crossed_stops": 0,
            "total_stops": len(stop_positions),
            "timeline": [
                {
                    **stop,
                    "status": "unknown",
                    "distance_from_bus_meters": None
                }
                for stop in stop_positions
            ]
        }

    bus_distance = progress[
        "travelled_distance_meters"
    ]

    # Identify the closest stop within the threshold

    nearby_stops = [
        stop for stop in stop_positions
        if abs(
            stop["distance_from_start_meters"]
            - bus_distance
        ) <= STOP_PROXIMITY_METERS
    ]

    if nearby_stops:

        current_stop = min(
            nearby_stops,
            key=lambda stop: abs(
                stop["distance_from_start_meters"]
                - bus_distance
            )
        )

    for stop in stop_positions:

        stop_distance = stop[
            "distance_from_start_meters"
        ]

        distance_from_bus = (
            stop_distance - bus_distance
        )

        if current_stop is not None:

            if (
                stop["stop_sequence"]
                < current_stop["stop_sequence"]
            ):

                status = "crossed"

            elif (
                stop["stop_sequence"]
                == current_stop["stop_sequence"]
            ):

                status = "at_stop"

            elif next_stop is None:

                status = "next"

            else:

                status = "upcoming"

        else:

            if distance_from_bus < 0:

                status = "crossed"

            elif next_stop is None:

                status = "next"

            else:

                status = "upcoming"

        stop_data = {
            **stop,
            "status": status,
            "distance_from_bus_meters": round(
                distance_from_bus, 2
            )
        }

        if status == "crossed":
            crossed_count += 1

        elif status == "at_stop":
            current_stop = stop_data

        elif status == "next":
            next_stop = stop_data

        timeline.append(stop_data)

    return {
        "current_stop": current_stop,
        "next_stop": next_stop,
        "crossed_stops": crossed_count,
        "total_stops": len(stop_positions),
        "timeline": timeline
    }


def get_bus_tracking_details(
    bus: BusPosition
) -> dict:

    now = int(time())

    shape = (
        get_route_shape(bus.route_id)
        if bus.route_id else None
    )

    stops = (
        get_route_stops(bus.route_id)
        if bus.route_id else []
    )

    progress = None
    stop_positions = stops

    gps_is_fresh = bus.tracking_status in (
        "live",
        "delayed"
    )

    if shape:

        coordinates = shape["coordinates"]

        stop_positions = calculate_stop_positions(
            stops,
            coordinates
        )

        if gps_is_fresh:

            progress = calculate_route_progress(
                bus.latitude,
                bus.longitude,
                coordinates
            )

    # Validate stop sequence consistency

    sequence_valid = all(
        current["distance_from_start_meters"]
        >= previous["distance_from_start_meters"]

        for previous, current in zip(
            stop_positions,
            stop_positions[1:]
        )
    ) if shape else False

    stop_mapping_valid = (
        shape is not None
        and len(stop_positions) == len(stops)
        and len(stops) > 0
        and sequence_valid
        and all(
            stop["route_deviation_meters"]
            <= MAX_ROUTE_DEVIATION_METERS
            for stop in stop_positions
        )
    )

    stop_statuses = calculate_stop_statuses(
        stop_positions,
        progress if stop_mapping_valid else None
    )

    # Validate trip update freshness

    trip_is_fresh = (
        bus.trip_timestamp is not None
        and 0 <= now - bus.trip_timestamp <= 300
    )

    arrival_predictions = {}

    if trip_is_fresh:

        for stop in bus.upcoming_stops:

            if stop.arrival_timestamp <= now:
                continue

            arrival_predictions.setdefault(
                stop.stop_id,
                stop.arrival_timestamp
            )

    # Attach ETA information to upcoming stops

    for stop in stop_statuses["timeline"]:

        stop["eta_minutes"] = None
        stop["estimated_arrival"] = None

        if stop["status"] not in (
            "at_stop",
            "next",
            "upcoming"
        ):
            continue

        arrival_timestamp = arrival_predictions.get(
            stop["stop_id"]
        )

        if arrival_timestamp is not None:

            stop["eta_minutes"] = round(
                (arrival_timestamp - now) / 60,
                1
            )

            stop["estimated_arrival"] = (
                datetime.fromtimestamp(
                    arrival_timestamp,
                    tz=timezone.utc
                ).isoformat()
            )


    return {
        "bus_id": bus.bus_id,

        # Data source identification

        "simulated": bus.simulated,

        "data_source": (
            "simulator" if bus.simulated else "pmpml"
        ),

        "trip_id": bus.trip_id,
        "route_id": bus.route_id,
        "route_number": bus.route_number,
        "route_name": bus.route_name,

        "gps": {
            "latitude": bus.latitude,
            "longitude": bus.longitude,
            "bearing": bus.bearing,
            "tracking_status": bus.tracking_status,
            "age_seconds": bus.age_seconds,
            "last_updated": bus.last_updated
        },

        "route_geometry_available": shape is not None,

        "stop_mapping_valid": stop_mapping_valid,

        "trip_predictions_available": (
            trip_is_fresh
            and bool(arrival_predictions)
        ),

        "progress": progress,

        **stop_statuses
    }
