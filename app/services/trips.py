import os
import httpx
from dotenv import load_dotenv

load_dotenv()

PMPML_TRIP_API_URL = os.environ["PMPML_TRIP_API_URL"]

async def fetch_trip_updates():
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(PMPML_TRIP_API_URL)
        response.raise_for_status()


        return response.json()

async def get_vehicle_routes():
    data = await fetch_trip_updates()

    vehicle_routes = {}

    for entity in data.get("entity", []):
        update = entity.get("tripUpdate", {})
        vehicle = update.get("vehicle", {})
        trip = update.get("trip", {})

        vehicle_id = vehicle.get("id")
        route_id = trip.get("routeId")


        if vehicle_id and route_id:
            vehicle_routes[vehicle_id] = {
                "route_id": route_id,
                "trip_id": trip.get("tripId"),
                "timestamp": update.get("timestamp"),
                "upcoming_stops": update.get(
                    "stopTimeUpdate", []
                )
            }

    return vehicle_routes
