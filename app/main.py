import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException
from app.services.pmpml import get_live_buses
from app.schemas.bus import BusPosition

from app.services.cache import (
    background_sync,
    refresh_cache,
    get_cached_bus,
    get_cached_buses
)

@asynccontextmanager
async def lifespan(app: FastAPI):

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

@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "PuneLive API",
        "cached_buses": len(get_cached_buses())
    }

@app.get("/api/v1/buses/live")
async def live_buses():
    buses = await get_live_buses()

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
