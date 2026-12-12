from time import time
from datetime import datetime, timezone

from app.services.cache import get_cached_buses

def get_stop_arrivals(stop_id: str):

    now = int(time())
    arrivals = []

    for bus in get_cached_buses():

        if bus.tracking_status not in ("live", "delayed"):
            continue

        if not bus.trip_timestamp:
            continue

        trip_age = now - bus.trip_timestamp

        if not 0 <= trip_age <=300:
            continue

        for stop in bus.upcoming_stops:

            if stop.stop_id != stop_id:
                continue

            eta_seconds = stop.arrival_timestamp - now

            if eta_seconds <= 0:
                continue

            arrivals.append({
                "bus_id": bus.bus_id,
                "route_id": bus.route_id,
                "route_number": bus.route_number,
                "route_name": bus.route_name,
                "trip_id": bus.trip_id,
                "latitude": bus.latitude,
                "longitude": bus.longitude,
                "tracking_status": bus.tracking_status,
                "arrival_timestamp": stop.arrival_timestamp,
                "arrival_time": datetime.fromtimestamp(
                    stop.arrival_timestamp,
                    tz=timezone.utc
                ),
                "eta_seconds": eta_seconds,
                "eta_minutes": round(eta_seconds / 60, 1)
            })
            
            break
        
    arrivals.sort(
        key=lambda arrival: arrival["eta_seconds"]
    )

    return arrivals