import asyncio
import logging

from time import time
from app.schemas.bus import BusPosition
from app.services.pmpml import get_live_buses
from app.services.trips import get_vehicle_routes
from app.services.gtfs import get_route
from app.services.eta import process_upcoming_stops

logger = logging.getLogger(__name__)

bus_cache: dict[str, BusPosition] = {}


async def refresh_cache():
    global bus_cache

    buses, routes = await asyncio.gather(
        get_live_buses(),
        get_vehicle_routes(),
        return_exceptions=True
    )

    if isinstance(buses, BaseException):
        raise buses

    if isinstance(routes, BaseException):
        logger.warning("Trip API unavailable: %s", routes)
        routes = {}

    updated_cache = {}
    mapped_count = 0
    now = int(time())

    for bus in buses:

        route = routes.get(bus.bus_id)

        if route:
            try:
                trip_timestamp = int(route["timestamp"])
                trip_age = now - trip_timestamp

                if 0 <= trip_age <= 300:
                    bus.route_id = route.get("route_id")
                    bus.trip_id = route.get("trip_id")
                    bus.trip_timestamp = trip_timestamp

                    bus.upcoming_stops = process_upcoming_stops(
                        route.get("upcoming_stops", [])
                    )

                    if bus.route_id:
                        static_route = get_route(bus.route_id)

                        if static_route:
                            bus.route_number = static_route["route_number"]
                            bus.route_name = static_route["route_name"]

                    mapped_count += 1

            except (ValueError, TypeError, KeyError):
                logger.warning(
                    "Invalid trip timestamp for %s",
                    bus.bus_id
                )

        updated_cache[bus.bus_id] = bus

    bus_cache = updated_cache

    logger.info(
        "Cache updated: %s buses, %s route mappings",
        len(bus_cache),
        mapped_count
    )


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