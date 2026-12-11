import asyncio
import logging

from app.schemas.bus import BusPosition
from app.services.pmpml import get_live_buses

logger = logging.getLogger(__name__)

bus_cache: dict[str, BusPosition] = {}

async def refresh_cache():
    global bus_cache

    buses = await get_live_buses()

    bus_cache = {
        bus.bus_id: bus
        for bus in buses
    }

    logger.info("Cache updated: %s buses", len(bus_cache))

async def background_sync():
    while True:
        await asyncio.sleep(30)

        try:
            await refresh_cache()

        except Exception:
            logger.exception("Cache refresh failed")

            
def get_cached_buses() -> list[BusPosition]:
    return list(bus_cache.values())

def get_cached_bus(bus_id: str) -> BusPosition | None:
    return bus_cache.get(bus_id.upper())