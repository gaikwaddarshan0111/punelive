import os
import httpx
from dotenv import load_dotenv
from pydantic import ValidationError
from app.schemas.bus import BusPosition

load_dotenv()

PMPML_API_URL = os.environ["PMPML_API_URL"]

async def fetch_bus_positions():
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(PMPML_API_URL)
        response.raise_for_status()

        return response.json()

async def get_live_buses() -> list[BusPosition]:
    data = await fetch_bus_positions()

    buses = []

    for entity in data["entity"]:
        vehicle = entity.get("vehicle", {})
        position = vehicle.get("position", {})

        try:
            bus = BusPosition(
                bus_id=entity.get("id", ""),
                latitude=position.get("latitude", 0.0),
                longitude=position.get("longitude", 0.0),
                bearing=position.get("bearing"),
                timestamp=vehicle.get("timestamp", 0)
            )

            buses.append(bus)

        except ValidationError:
            continue  # Skip invalid bus positions

    return buses