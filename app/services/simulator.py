
from bisect import bisect_right
from math import isfinite, ceil
from time import monotonic, time
from datetime import datetime, timezone

from app.services.shapes import get_route_shape
from app.services.gtfs import get_route_stops

from app.services.tracking import (
    calculate_cumulative_distances,
    calculate_stop_positions
)


# Simulator configuration

SIMULATED_BUS_ID = "SIM-BUS-001"
SIMULATED_ROUTE_ID = "10"
SIMULATED_SPEED_KMH = 24.0

SIMULATION_START_TIME = None


def get_position_at_distance(
    route_id: str,
    distance_meters: float
) -> dict:

    # Validate input

    if not isfinite(distance_meters):
        raise ValueError("Distance must be finite")

    # Retrieve actual GTFS route geometry

    shape = get_route_shape(route_id)

    if not shape:
        raise ValueError(
            f"Route geometry unavailable: {route_id}"
        )

    coordinates = shape["coordinates"]

    if len(coordinates) < 2:
        raise ValueError("Insufficient route coordinates")

    # Calculate cumulative route distances

    cumulative_distances = calculate_cumulative_distances(
        coordinates
    )

    total_distance = cumulative_distances[-1]

    if total_distance <= 0:
        raise ValueError("Invalid route distance")

    # Keep the bus within route boundaries

    distance_meters = max(
        0.0,
        min(distance_meters, total_distance)
    )

    # Identify the current route segment

    segment_index = min(
        bisect_right(
            cumulative_distances,
            distance_meters
        ) - 1,
        len(coordinates) - 2
    )

    segment_start = cumulative_distances[segment_index]

    segment_end = cumulative_distances[
        segment_index + 1
    ]

    segment_length = segment_end - segment_start

    # Calculate progress within the segment

    if segment_length > 0:

        fraction = (
            distance_meters - segment_start
        ) / segment_length

    else:

        fraction = 1.0

    # Retrieve segment coordinates

    start_latitude, start_longitude = coordinates[
        segment_index
    ]

    end_latitude, end_longitude = coordinates[
        segment_index + 1
    ]

    # Interpolate GPS coordinates

    latitude = start_latitude + (
        end_latitude - start_latitude
    ) * fraction

    longitude = start_longitude + (
        end_longitude - start_longitude
    ) * fraction

    # Return simulated GPS position

    return {
        "simulated": True,
        "route_id": route_id,
        "latitude": round(latitude, 7),
        "longitude": round(longitude, 7),
        "segment_index": segment_index,
        "segment_fraction": round(fraction, 6),
        "distance_travelled_meters": round(
            distance_meters, 2
        ),
        "distance_remaining_meters": round(
            total_distance - distance_meters, 2
        ),
        "total_distance_meters": round(
            total_distance, 2
        ),
        "progress_percentage": round(
            distance_meters / total_distance * 100,
            2
        )
    }


def reset_simulation():

    global SIMULATION_START_TIME

    SIMULATION_START_TIME = monotonic()


def get_simulated_bus_position() -> dict:

    global SIMULATION_START_TIME

    # Initialize simulation on first request

    if SIMULATION_START_TIME is None:

        reset_simulation()

    # Calculate elapsed simulation time

    elapsed_seconds = max(
        0.0,
        monotonic() - SIMULATION_START_TIME
    )

    # Convert speed from km/h to meters/second

    speed_mps = SIMULATED_SPEED_KMH / 3.6

    # Calculate distance travelled

    distance_travelled = (
        elapsed_seconds * speed_mps
    )

    # Retrieve interpolated GPS coordinates

    position = get_position_at_distance(
        SIMULATED_ROUTE_ID,
        distance_travelled
    )

    # Determine journey completion

    journey_completed = (
        position["distance_remaining_meters"] == 0
    )

    timestamp = int(time())

    return {
        **position,
        "bus_id": SIMULATED_BUS_ID,
        "route_number": "103",
        "speed_kmh": (
            0.0 if journey_completed
            else SIMULATED_SPEED_KMH
        ),
        "elapsed_seconds": round(
            elapsed_seconds, 2
        ),
        "timestamp": timestamp,
        "last_updated": datetime.fromtimestamp(
            timestamp,
            tz=timezone.utc
        ).isoformat(),
        "journey_completed": journey_completed,
        "simulation_status": (
            "completed" if journey_completed
            else "moving"
        )
    }


def get_simulated_trip_predictions(
    bus_position: dict | None = None
) -> dict:

    # Retrieve current simulated bus position

    if bus_position is None:
        bus_position = get_simulated_bus_position()

    route_id = bus_position["route_id"]

    # Retrieve route geometry and stops

    shape = get_route_shape(route_id)
    stops = get_route_stops(route_id)

    if not shape or not stops:
        raise ValueError(
            f"Route data unavailable: {route_id}"
        )

    # Map stops onto route geometry

    stop_positions = calculate_stop_positions(
        stops,
        shape["coordinates"]
    )

    travelled_distance = bus_position[
        "distance_travelled_meters"
    ]

    speed_mps = bus_position["speed_kmh"] / 3.6

    timestamp = bus_position["timestamp"]

    upcoming_stops = []

    # Generate predictions for upcoming stops

    if speed_mps > 0:

        for stop in stop_positions:

            stop_distance = stop[
                "distance_from_start_meters"
            ]

            remaining_distance = (
                stop_distance - travelled_distance
            )

            # Ignore stops already crossed

            if remaining_distance <= 0:
                continue

            # Calculate estimated arrival

            eta_seconds = ceil(
                remaining_distance / speed_mps
            )

            arrival_timestamp = (
                timestamp + eta_seconds
            )

            upcoming_stops.append({
                "stopId": str(stop["stop_id"]),
                "stopSequence": stop["stop_sequence"],
                "arrival": {
                    "time": arrival_timestamp
                }
            })

    return {
        "simulated": True,
        "bus_id": SIMULATED_BUS_ID,
        "route_id": route_id,
        "trip_id": "SIM-TRIP-001",
        "timestamp": timestamp,
        "upcoming_stops": upcoming_stops
    }
