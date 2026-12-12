from time import time

from app.schemas.bus import UpcomingStop
from app.services.gtfs import get_stop

def process_upcoming_stops(raw_stops: list):

    upcoming_stops = []
    now = int(time())

    for raw_stop in raw_stops:

        stop_id = raw_stop.get("stopId")

        relationship = raw_stop.get(
            "scheduleRelationship", "SCHEDULED"
        )

        if relationship in ("SKIPPED", "NO_DATA"):
            continue

        arrival = raw_stop.get("arrival") or {}

        try:
            arrival_timestamp = int(arrival["time"])

        except (KeyError, ValueError, TypeError):
            continue

        if not stop_id:
            continue
        
        if arrival_timestamp <= now:
            continue

        stop_id = str(stop_id)

        stop = get_stop(stop_id)

        upcoming_stops.append(
            UpcomingStop(
                stop_id=stop_id,
                stop_name=stop["stop_name"] if stop else None,
                arrival_timestamp=arrival_timestamp
            )
        )

    upcoming_stops.sort(
        key=lambda stop: stop.arrival_timestamp
    )

    return upcoming_stops