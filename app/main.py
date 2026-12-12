import asyncio
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, HTTPException, Query
from app.schemas.bus import BusPosition
from app.services.gtfs import load_routes, load_stops, search_stops, get_route, get_route_stops, load_route_stops, get_stop
from app.services.journeys import find_live_journeys, recommend_journeys
from app.services.arrivals import get_stop_arrivals
from app.services.shapes import (
    load_shapes,
    load_route_shapes,
    get_route_shape
)


from app.services.cache import (
    background_sync,
    refresh_cache,
    get_cached_bus,
    get_cached_buses
)

from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

@asynccontextmanager
async def lifespan(app: FastAPI):

    load_routes()
    load_stops()
    load_route_stops()
    load_shapes()
    load_route_shapes()

    # Load initial bus positions
    await refresh_cache()

    # start background synchronization
    task = asyncio.create_task(background_sync())

    yield

    # stop background synchronization
    task.cancel()

    with suppress(asyncio.CancelledError):
        await task

app = FastAPI(
    title = "PuneLive [BUS]",
    description = "PuneLive [Bus] is a FastAPI application that provides real-time bus tracking in pune",
    version = "1.0.0",
    lifespan=lifespan
)

STATIC_DIR = Path(__file__).resolve().parent / "static"

app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static"
)

@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "PuneLive API",
        "cached_buses": len(get_cached_buses())
    }

@app.get("/api/v1/buses/live")
async def live_buses():
    buses = get_cached_buses()

    return {
        "total": len(buses),
        "source": "Reclaim City - PMPML",
        "buses": buses
    }

@app.get("/api/v1/buses/search")
async def search_buses(number: str):
    search_number = number.upper().replace(" ","")

    if len(search_number) < 2:
        raise HTTPException(
            status_code=400,
            detail="Enter at least two characters"
        )
    buses = get_cached_buses()

    matches = [
        bus for bus in buses
        if search_number in bus.bus_id.upper().replace(" ","")

    ]

    return {
        "search": search_number,
        "total": len(matches),
        "buses": matches
    }

@app.get(
    "/api/v1/buses/{bus_id}",
    response_model=BusPosition
)
async def get_bus(bus_id: str):
    bus = get_cached_bus(bus_id)

    if bus is None:
        raise HTTPException(
            status_code=404,
            detail="Bus not found"
        )

    return bus

@app.get("/api/v1/routes/active")
async def active_routes():
    buses = get_cached_buses()

    routes = {}

    for bus in buses:
        if not bus.route_id:
            continue

        if bus.tracking_status not in ("live", "delayed"):
            continue

        if bus.route_id not in routes:
            routes[bus.route_id] = 0

        routes[bus.route_id] += 1

    return {
        "total_routes": len(routes),
        "routes": [
            {
                "route_id": route_id,
                "total_buses": count
            }
            for route_id, count in sorted(routes.items())
        ]
    }

@app.get("/api/v1/routes/{route_id}/buses")
async def buses_by_route(route_id: str):
    buses = get_cached_buses()

    matches = [
        bus for bus in buses
        if bus.route_id == route_id
        and bus.tracking_status in ("live", "delayed")
    ]

    return {
        "route_id": route_id,
        "total_buses": len(matches),
        "buses": matches
    }

@app.get("/api/v1/routes/search")
async def search_routes(number: str):

    search_number = number.strip().upper()

    if not search_number:
        raise HTTPException(
            status_code=400,
            detail="Bus number is required"
        )

    buses = get_cached_buses()

    matches = [
        bus for bus in buses
        if bus.route_number
        and bus.route_number.upper() == search_number
        and bus.tracking_status in ("live", "delayed")
    ]

    routes = {}

    for bus in matches:

        if bus.route_id not in routes:
            routes[bus.route_id] = {
                "route_id": bus.route_id,
                "route_name": bus.route_name,
                "total_buses": 0,
                "buses": []
            }

        routes[bus.route_id]["buses"].append(bus)
        routes[bus.route_id]["total_buses"] += 1

    return {
        "route_number": search_number,
        "total_buses": len(matches),
        "total_directions": len(routes),
        "routes": list(routes.values())
    }

@app.get("/api/v1/stops/search")
async def find_stops(
    name: str,
    limit: int = Query(default=20, ge=1, le=100)
):

    search_name = name.strip()

    if len(search_name) < 2:
        raise HTTPException(
            status_code=400,
            detail="Enter at least two characters"
        )

    matches = search_stops(search_name, limit)

    return {
        "search": search_name,
        "total": len(matches),
        "stops": matches
    }

@app.get("/api/v1/routes/{route_id}/stops")
async def route_stops(route_id: str):

    route = get_route(route_id)

    if route is None:
        raise HTTPException(
            status_code=404,
            detail="Route not found"
        )

    stops = get_route_stops(route_id)

    return {
        "route_id": route_id,
        "route_number": route["route_number"],
        "route_name": route["route_name"],
        "total_stops": len(stops),
        "stops": stops
    }

@app.get("/api/v1/journeys/search")
async def search_journeys(
    source: str,
    destination: str,
    limit: int = Query(default=20, ge=1, le=100)
):

    source = source.strip()
    destination = destination.strip()

    if len(source) < 2 or len(destination) < 2:
        raise HTTPException(
            status_code=400,
            detail="Enter valid source and destination"
        )

    if source.casefold() == destination.casefold():
        raise HTTPException(
            status_code=400,
            detail="Source and destination cannot be the same"
        )

    journeys = find_live_journeys(source, destination)

    return {
        "source": source,
        "destination": destination,
        "total_matches": len(journeys),
        "unique_routes": len({
            journey["route_id"]
            for journey in journeys
        }),
        "returned_matches": len(journeys[:limit]),
        "journeys": journeys[:limit]
    }

@app.get("/api/v1/stops/{stop_id}/arrivals")
async def stop_arrivals(
    stop_id: str,
    limit: int = Query(default=20, ge=1, le=100)
):

    stop = get_stop(stop_id)

    if stop is None:
        raise HTTPException(
            status_code=404,
            detail="Bus stop not found"
        )

    arrivals = get_stop_arrivals(stop_id)

    return {
        "stop": stop,
        "total_arrivals": len(arrivals),
        "returned_arrivals": len(arrivals[:limit]),
        "arrivals": arrivals[:limit]
    }

@app.get("/api/v1/journeys/recommend")
async def journey_recommendations(
    source: str,
    destination: str,
    limit: int = Query(default=10, ge=1, le=100)
):

    source = source.strip()
    destination = destination.strip()

    if len(source) < 2 or len(destination) < 2:
        raise HTTPException(
            status_code=400,
            detail="Enter valid source and destination"
        )

    if source.casefold() == destination.casefold():
        raise HTTPException(
            status_code=400,
            detail="Source and destination cannot be the same"
        )

    recommendations = recommend_journeys(
        source,
        destination
    )

    return {
        "source": source,
        "destination": destination,
        "total_recommendations": len(recommendations),
        "returned_recommendations": len(
            recommendations[:limit]
        ),
        "recommendations": recommendations[:limit]
    }

@app.get("/api/v1/routes/{route_id}/shape")
async def route_shape(route_id: str):

    route = get_route(route_id)

    if route is None:
        raise HTTPException(
            status_code=404,
            detail="Route not found"
        )

    shape = get_route_shape(route_id)

    if shape is None:
        raise HTTPException(
            status_code=404,
            detail="Route geometry not available"
        )

    return {
        "route_number": route["route_number"],
        "route_name": route["route_name"],
        **shape
    }

@app.get("/", include_in_schema=False)
async def frontend():
    return FileResponse(STATIC_DIR / "index.html")