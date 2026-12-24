
import asyncio
import logging

from time import time
from datetime import datetime, timezone

from app.config import GPS_MODE, is_simulator_enabled

from app.schemas.bus import BusPosition

from app.services.pmpml import get_live_buses
from app.services.trips import get_vehicle_routes
from app.services.gtfs import get_route
from app.services.eta import process_upcoming_stops

from app.services.simulator import (
    get_simulated_bus_position,
    get_simulated_trip_predictions
)


logger = logging.getLogger(__name__)


# In-memory bus cache

bus_cache: dict[str, BusPosition] = {}


# Synchronization configuration

REFRESH_INTERVAL = 30
MAX_RETRY_INTERVAL = 300


# Cache health monitoring

cache_health = {
    "gps_feed_available": False,
    "last_attempt": None,
    "last_success": None,
    "consecutive_failures": 0,
    "last_error": None,
    "trip_feed_available": False,
    "trip_feed_error": None
}


def get_simulated_provider_data():

    # Generate a single GPS snapshot

    position = get_simulated_bus_position()

    # Generate trip predictions using the same snapshot

    trip = get_simulated_trip_predictions(position)

    # Convert simulated GPS into standard BusPosition

    bus = BusPosition(
        bus_id=position["bus_id"],
        latitude=position["latitude"],
        longitude=position["longitude"],
        timestamp=position["timestamp"],
        simulated=True
    )

    # Match existing GPS provider response structure

    buses = [bus]

    # Match existing trip provider response structure

    routes = {
        bus.bus_id: trip
    }

    return buses, routes


async def fetch_provider_data():

    # Development-only simulator mode

    if is_simulator_enabled():

        logger.debug(
            "Fetching simulated GPS and trip data"
        )

        try:

            return get_simulated_provider_data()

        except Exception as error:

            return error, error

    # Actual GPS provider mode

    return await asyncio.gather(
        get_live_buses(),
        get_vehicle_routes(),
        return_exceptions=True
    )


async def refresh_cache():

    global bus_cache

    # Record synchronization attempt

    cache_health["last_attempt"] = datetime.now(
        timezone.utc
    ).isoformat()

    # Retrieve data from the configured provider

    buses, routes = await fetch_provider_data()

    # Preserve task cancellation behaviour

    if isinstance(buses, asyncio.CancelledError):
        raise buses

    if isinstance(routes, asyncio.CancelledError):
        raise routes

    # Check Trip API health first

    if isinstance(routes, BaseException):

        cache_health["trip_feed_available"] = False
        cache_health["trip_feed_error"] = str(routes)

        logger.warning(
            "Trip provider unavailable: %s",
            routes
        )

        routes = {}

    else:

        cache_health["trip_feed_available"] = True
        cache_health["trip_feed_error"] = None

    # Check GPS provider health

    if isinstance(buses, BaseException):

        cache_health["gps_feed_available"] = False
        cache_health["consecutive_failures"] += 1
        cache_health["last_error"] = str(buses)

        # Preserve existing cache on GPS failure

        raise buses

    # Prepare updated cache

    updated_cache = {}
    mapped_count = 0
    now = int(time())

    for bus in buses:

        route = routes.get(bus.bus_id)

        if route:

            try:

                trip_timestamp = int(route["timestamp"])
                trip_age = now - trip_timestamp

                # Only use fresh trip information

                if 0 <= trip_age <= 300:

                    bus.route_id = route.get("route_id")
                    bus.trip_id = route.get("trip_id")
                    bus.trip_timestamp = trip_timestamp

                    bus.upcoming_stops = process_upcoming_stops(
                        route.get("upcoming_stops", [])
                    )

                    # Map static GTFS route information

                    if bus.route_id:

                        static_route = get_route(bus.route_id)

                        if static_route:

                            bus.route_number = static_route[
                                "route_number"
                            ]

                            bus.route_name = static_route[
                                "route_name"
                            ]

                    mapped_count += 1

            except (ValueError, TypeError, KeyError):

                logger.warning(
                    "Invalid trip information for %s",
                    bus.bus_id
                )

        updated_cache[bus.bus_id] = bus

    # Replace cache after successful processing

    bus_cache = updated_cache

    # Record successful synchronization

    cache_health["gps_feed_available"] = True

    cache_health["last_success"] = datetime.now(
        timezone.utc
    ).isoformat()

    cache_health["consecutive_failures"] = 0
    cache_health["last_error"] = None

    logger.info(
        "Cache updated | Mode: %s | "
        "Buses: %s | Route mappings: %s",
        GPS_MODE,
        len(bus_cache),
        mapped_count
    )


async def background_sync():

    retry_interval = REFRESH_INTERVAL
    consecutive_failures = 0

    while True:

        await asyncio.sleep(retry_interval)

        try:

            await refresh_cache()

            # Log recovery after previous failures

            if consecutive_failures > 0:

                logger.info(
                    "GPS provider recovered after %s failures",
                    consecutive_failures
                )

            # Reset retry configuration

            consecutive_failures = 0
            retry_interval = REFRESH_INTERVAL

        except Exception as error:

            consecutive_failures += 1

            # Exponential backoff with maximum limit

            retry_interval = min(
                retry_interval * 2,
                MAX_RETRY_INTERVAL
            )

            logger.warning(
                "Cache refresh failed | "
                "Consecutive failures: %s | "
                "Next retry: %s seconds | "
                "Cached buses: %s | "
                "Error: %s",
                consecutive_failures,
                retry_interval,
                len(bus_cache),
                error
            )


def get_cached_buses() -> list[BusPosition]:

    return list(bus_cache.values())


def get_cached_bus(bus_id: str) -> BusPosition | None:

    return bus_cache.get(bus_id.upper())


def get_cache_health() -> dict:

    buses = get_cached_buses()

    counts = {
        "live": 0,
        "delayed": 0,
        "stale": 0,
        "invalid": 0
    }

    simulated_buses = 0
    real_buses = 0

    # Calculate current GPS tracking statistics

    for bus in buses:

        tracking_status = bus.tracking_status

        if tracking_status in counts:

            counts[tracking_status] += 1

        if bus.simulated:

            simulated_buses += 1

        else:

            real_buses += 1


    simulator_enabled = is_simulator_enabled()

    return {
        **cache_health,

        "gps_mode": GPS_MODE,
        "simulator_enabled": simulator_enabled,

        "gps_provider_available": cache_health[
            "gps_feed_available"
        ],

        "trip_provider_available": cache_health[
            "trip_feed_available"
        ],

        "gps_feed_available": (
            None if simulator_enabled
            else cache_health["gps_feed_available"]
        ),

        "trip_feed_available": (
            None if simulator_enabled
            else cache_health["trip_feed_available"]
        ),

        "simulator_available": (
            cache_health["gps_feed_available"]
            and cache_health["trip_feed_available"]
            if simulator_enabled else None
        ),

        "cached_buses": len(buses),
        "simulated_buses": simulated_buses,
        "real_buses": real_buses,

        "live_buses": counts["live"],
        "delayed_buses": counts["delayed"],
        "stale_buses": counts["stale"],
        "invalid_buses": counts["invalid"]
    }
