// ==========================================
// 1. Initialize Leaflet Map
// ==========================================

const map = L.map("map").setView(
    [18.5204, 73.8567],
    12
);

L.tileLayer(
    "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        maxZoom: 19
    }
).addTo(map);

console.log("PuneLive map initialized");


// ==========================================
// 2. Global Variables and Map Layers
// ==========================================

let currentRouteId = "10";
let isRefreshing = false;
let trackedBusId = null;
let isSwitching = false;

let routeLayer = null;

const stopsLayer = L.layerGroup().addTo(map);
const busesLayer = L.layerGroup().addTo(map);


// ==========================================
// 3. Load Route Geometry
// ==========================================

async function loadRoute(routeId) {

    try {

        const response = await fetch(
            `/api/v1/routes/${routeId}/shape`,
            { signal: AbortSignal.timeout(10000) }
        );

        if (!response.ok) {
            throw new Error("Failed to fetch route geometry");
        }

        const data = await response.json();

        if (routeLayer) {
            map.removeLayer(routeLayer);
        }

        routeLayer = L.polyline(
            data.coordinates,
            {
                color: "#2563eb",
                weight: 5,
                opacity: 0.85
            }
        ).addTo(map);

        map.fitBounds(
            routeLayer.getBounds(),
            {
                padding: [30, 30]
            }
        );

        const popup = document.createElement("div");

        popup.textContent =
            `Bus ${data.route_number} - ${data.route_name}`;

        routeLayer.bindPopup(popup);

        console.log("Route loaded:", data.route_name);
        console.log("Geometry points:", data.total_points);

    } catch (error) {

        console.error("Route loading failed:", error);

    }
}


// ==========================================
// 4. Load Bus Stops
// ==========================================

async function loadStops(routeId) {

    try {

        const response = await fetch(
            `/api/v1/routes/${routeId}/stops`,
            { signal: AbortSignal.timeout(10000) }
        );

        if (!response.ok) {
            throw new Error("Failed to fetch bus stops");
        }

        const data = await response.json();

        stopsLayer.clearLayers();

        data.stops.forEach(stop => {

            const marker = L.circleMarker(
                [stop.latitude, stop.longitude],
                {
                    radius: 5,
                    color: "#2563eb",
                    weight: 2,
                    fillColor: "#ffffff",
                    fillOpacity: 1
                }
            );

            const popup = document.createElement("div");

            const name = document.createElement("strong");
            name.textContent = stop.stop_name;

            const details = document.createElement("p");

            details.textContent =
                `Stop ${stop.stop_sequence} | ID: ${stop.stop_id}`;

            const heading = document.createElement("h4");
            heading.textContent = "Upcoming buses";

            const arrivals = document.createElement("div");
            arrivals.className = "arrivals-container";

            popup.append(name, details, heading, arrivals);

            marker.bindPopup(popup, {
                minWidth: 280,
                maxWidth: 350
            });

            marker.on("popupopen", () => {

                loadStopArrivals(stop, arrivals);
            });

            marker.addTo(stopsLayer);

        });

        console.log("Bus stops loaded:", data.total_stops);

    } catch (error) {

        console.error("Stop loading failed:", error);

    }
}


// ==========================================
// 5. Update Tracking Status
// ==========================================

function updateTrackingStatus(message, color) {

    const trackingStatus =
        document.getElementById("tracking-status");

    if (trackingStatus) {

        trackingStatus.textContent = message;
        trackingStatus.style.color = color;

    }
}


// ==========================================
// 6. Load Live Bus Locations
// ==========================================

async function loadBuses(routeId) {

    try {

        const response = await fetch(
            `/api/v1/routes/${routeId}/buses`,
            {
                cache: "no-store",
                signal: AbortSignal.timeout(10000)
            }
        );

        if (!response.ok) {
            throw new Error("Failed to fetch live buses");
        }

        const data = await response.json();

        busesLayer.clearLayers();

        data.buses.forEach(bus => {

            const isTracked = bus.bus_id === trackedBusId;
            const icon = L.divIcon({
                className: ["bus-marker",
                    bus.tracking_status === "delayed" ? "bus-marker-delayed" : "",
                    isTracked ? "bus-marker-tracked" : ""
                ].filter(Boolean).join(" "),

                html: String(bus.route_number || "")
                    .replace(/[^a-zA-Z0-9/-]/g, ""),

                iconSize: isTracked ? [46, 36] : [36, 28],
                iconAnchor: isTracked ? [23, 18] : [18, 14]

            });

            const marker = L.marker(
                [bus.latitude, bus.longitude],
                {
                    icon: icon
                }
            );

            const popup = document.createElement("div");

            const title = document.createElement("strong");

            title.textContent = `Bus ${bus.route_number}`;

            popup.appendChild(title);

            const details = [

                `Vehicle: ${bus.bus_id}`,
                `Route: ${bus.route_name}`,
                `Status: ${bus.tracking_status}`,
                `GPS age: ${bus.age_seconds} seconds`

            ];

            details.forEach(detail => {

                const p = document.createElement("p");

                p.textContent = detail;

                popup.appendChild(p);

            });

            const nextStop = (bus.upcoming_stops || [])
                .find(stop => stop.eta_seconds > 0);

            if (nextStop) {

                const p = document.createElement("p");

                p.textContent =
                    `Next predicted stop: ${
                        nextStop.stop_name || nextStop.stop_id
                    } (${nextStop.eta_minutes} min)`;

                popup.appendChild(p);

            }

            marker.bindPopup(popup);

            marker.addTo(busesLayer);
            marker.busId = bus.bus_id;
            if (isTracked) marker.setZIndexOffset(1000);

        });

        console.log("Live buses loaded:", data.total_buses);

        const refreshTime = new Date().toLocaleTimeString(
            "en-IN",
            {
                timeZone: "Asia/Kolkata"
            }
        );

        if (data.total_buses === 0) {

            updateTrackingStatus(
                `No tracked buses available | Refreshed: ${refreshTime}`,
                "#fbbf24"
            );

        } else {

            updateTrackingStatus(
                `${data.total_buses} tracked buses | Refreshed: ${refreshTime}`,
                "#4ade80"
            );

        }

    } catch (error) {

        console.error("Bus loading failed:", error);

        busesLayer.clearLayers();

        updateTrackingStatus(
            "Tracking refresh failed. Retrying...",
            "#f87171"
        );

    }
}


// ==========================================
// 7. Automatic GPS Refresh
// ==========================================

async function refreshBuses() {

    if (isRefreshing || isSwitching) {
        return;
    }

    isRefreshing = true;

    try {

        await loadBuses(currentRouteId);

    } finally {

        isRefreshing = false;

    }
}


// ==========================================
// 8. Initialize PuneLive
// ==========================================

async function initializeApp() {

    updateTrackingStatus(
        "Connecting to live tracking...",
        "#fbbf24"
    );

    searchButton.disabled = true;
    await Promise.all([

        loadRoute(currentRouteId),
        loadStops(currentRouteId),
        refreshBuses()

    ]);

    searchButton.disabled = false;
    console.log("PuneLive initialization completed");

    // Refresh bus positions every 30 seconds
    setInterval(refreshBuses, 30000);

}



const busNumberInput = document.getElementById("bus-number");
const searchButton = document.getElementById("search-btn");
const routeSelect = document.getElementById("route-select");
const searchStatus = document.getElementById("search-status");

async function searchRoutes() {

    if (searchButton.disabled) {
    return;
    }

    const busNumber = busNumberInput.value.trim().toUpperCase();

    if (!busNumber) {
        searchStatus.textContent = "Please enter a bus number.";
        return;
    }

    searchButton.disabled = true;
    routeSelect.disabled = true;

    searchStatus.textContent = "Searching for routes...";

    routeSelect.replaceChildren(
        new Option("Select route direction", "")
    );

    try {

        const response = await fetch(
            `/api/v1/routes/search?number=${encodeURIComponent(busNumber)}`,
            {
                cache: "no-store",
                signal: AbortSignal.timeout(10000)
            }
        );

        if (!response.ok) {
            throw new Error("Route search failed");
        }

        const data = await response.json();

        if (data.routes.length === 0) {

            searchStatus.textContent =
                `No tracked routes found for bus ${busNumber}.`;

            return;
        }

        data.routes.forEach(route => {

            const option = new Option(
                `${route.route_name} (${route.total_buses} buses)`,
                route.route_id
            );

            routeSelect.add(option);

        });

        routeSelect.disabled = false;

        searchStatus.textContent =
            `Found ${data.total_directions} directions and ` +
            `${data.total_buses} tracked buses.`;

        console.log("Route search results:", data);

    } catch (error) {

        console.error("Route search failed:", error);

        searchStatus.textContent =
            "Unable to search routes. Please try again.";

    } finally {

        searchButton.disabled = false;

    }
}

searchButton.addEventListener("click", searchRoutes);

busNumberInput.addEventListener("keydown", event => {

    if (event.key === "Enter" && !searchButton.disabled) {
        searchRoutes();
    }

});

async function switchRoute(routeId) {

    if (!routeId || isSwitching || searchButton.disabled) {
        return false;
    }
    isSwitching = true;

    routeSelect.disabled = true;
    searchButton.disabled = true;

    try {

        // Wait for any existing GPS refresh to finish
        while (isRefreshing) {
            await new Promise(resolve =>
                setTimeout(resolve, 100)
            );
        }

        isRefreshing = true;

        currentRouteId = routeId;

        updateTrackingStatus(
            "Loading selected route...",
            "#fbbf24"
        );

        // Remove previous route geometry
        if (routeLayer) {
            map.removeLayer(routeLayer);
            routeLayer = null;
        }

        // Remove previous stops and buses
        stopsLayer.clearLayers();
        busesLayer.clearLayers();

        // Load selected route data
        await Promise.all([

            loadRoute(currentRouteId),
            loadStops(currentRouteId),
            loadBuses(currentRouteId)

        ]);

        console.log(
            "Route switch completed:",
            currentRouteId
        );

    } catch (error) {

        console.error("Route switching failed:", error);

        updateTrackingStatus(
            "Unable to load selected route.",
            "#f87171"
        );

    } finally {

        isRefreshing = false;
        isSwitching = false;
        routeSelect.disabled = routeSelect.options.length <= 1;
        searchButton.disabled = false;

    }
}

routeSelect.addEventListener("change", async event => {

    if (!event.target.value || isSwitching) return;
    trackedBusId = null;
    await switchRoute(event.target.value);

});

async function loadStopArrivals(stop, container) {

    container.textContent = "Loading upcoming buses...";

    try {

        const response = await fetch(
            `/api/v1/stops/${stop.stop_id}/arrivals`,
            {
                cache: "no-store",
                signal: AbortSignal.timeout(10000)
            }
        );

        if (!response.ok) {
            throw new Error("Failed to fetch arrivals");
        }

        const data = await response.json();

        container.replaceChildren();

        if (data.arrivals.length === 0) {

            container.textContent =
                "No upcoming bus predictions available.";

            return;
        }

        data.arrivals.slice(0, 5).forEach(bus => {

            const row = document.createElement("div");
            row.className = "arrival-row";

            const number = document.createElement("span");
            number.className = "arrival-number";
            number.textContent = bus.route_number || "?";

            const details = document.createElement("div");
            details.className = "arrival-details";

            const route = document.createElement("strong");
            route.textContent = bus.route_name || "Unknown route";

            const vehicle = document.createElement("small");
            vehicle.textContent = bus.bus_id;

            details.append(route, vehicle);

            const eta = document.createElement("span");
            eta.className = "arrival-eta";

            eta.textContent = bus.eta_minutes < 1
                ? "< 1 min"
                : `${Math.ceil(bus.eta_minutes)} min`;

            row.append(number, details, eta);

            container.appendChild(row);

        });

    } catch (error) {

        console.error("Arrival loading failed:", error);

        container.textContent =
            "Unable to load arrival predictions.";

    }
}

// ==========================================
// Journey Planner
// ==========================================

const journeySource = document.getElementById("journey-source");
const journeyDestination = document.getElementById("journey-destination");
const journeySearchButton = document.getElementById("journey-search-btn");
const journeyStatus = document.getElementById("journey-status");
const journeyResults = document.getElementById("journey-results");

async function searchJourneys() {

    if (journeySearchButton.disabled) {
        return;
    }

    const source = journeySource.value.trim();
    const destination = journeyDestination.value.trim();

    journeyResults.replaceChildren();

    if (source.length < 2 || destination.length < 2) {

        journeyStatus.textContent =
            "Please enter a valid source and destination.";

        return;
    }

    if (source.toLowerCase() === destination.toLowerCase()) {

        journeyStatus.textContent =
            "Source and destination cannot be the same.";

        return;
    }

    journeySearchButton.disabled = true;

    journeyStatus.textContent =
        "Finding suitable buses...";

    try {


const sourceStopId = document.getElementById(
    "journey-source"
).dataset.stopId;

const destinationStopId = document.getElementById(
    "journey-destination"
).dataset.stopId;

if (!sourceStopId || !destinationStopId) {
    alert("Please select both stops from the suggestions.");
    return;
}

const params = new URLSearchParams({
    source_stop_id: sourceStopId,
    destination_stop_id: destinationStopId,
    limit: "10"
});

console.log("Journey search parameters:", {
    source_stop_id: sourceStopId,
    destination_stop_id: destinationStopId
});


        const response = await fetch(
            `/api/v1/journeys/recommend?${params}`,
            {
                cache: "no-store",
                signal: AbortSignal.timeout(10000)
            }
        );

        if (!response.ok) {
            throw new Error("Journey search failed");
        }

        const data = await response.json();

        if (data.recommendations.length === 0) {

            journeyStatus.textContent =
                "No direct journeys with live arrival predictions found.";

            return;
        }

        journeyStatus.textContent =
            `Found ${data.total_recommendations} journey options. ` +
            `Showing ${data.recommendations.length}.`;

        data.recommendations.forEach(journey => {

            renderJourneyCard(journey);

        });

        console.log("Journey recommendations:", data);

    } catch (error) {

        console.error("Journey search failed:", error);

        journeyStatus.textContent =
            "Unable to find journeys. Please try again.";

    } finally {

        journeySearchButton.disabled = false;

    }
}

function renderJourneyCard(journey) {

    const card = document.createElement("div");
    card.className = "journey-card";

    const number = document.createElement("span");
    number.className = "journey-bus-number";
    number.textContent = journey.route_number || "?";

    const route = document.createElement("h4");
    route.textContent = journey.route_name;

    const stops = document.createElement("p");
    stops.textContent =
        `${journey.boarding_stop.stop_name} → ` +
        `${journey.destination_stop.stop_name}`;

    const timings = document.createElement("div");
    timings.className = "journey-timings";

    const metrics = [
        ["Waiting", journey.waiting_minutes],
        ["Travel", journey.travel_minutes],
        ["Total", journey.total_journey_minutes]
    ];

    metrics.forEach(([label, value]) => {

        const metric = document.createElement("div");

        const caption = document.createElement("small");
        caption.textContent = label;

        const time = document.createElement("strong");
        time.textContent = `${Math.ceil(value)} min`;

        metric.append(caption, time);
        timings.appendChild(metric);

    });

    const details = document.createElement("p");
    details.className = "journey-details";

    details.textContent =
        `${journey.intermediate_stops} intermediate stops | Direct journey`;

    const vehicle = document.createElement("small");
    vehicle.textContent = `Vehicle: ${journey.bus_id}`;

    const trackButton = document.createElement("button");
    trackButton.className = "track-bus-btn";
    trackButton.textContent = "Track This Bus";
    trackButton.addEventListener("click", async () => {
        trackButton.disabled = true;
        try { await trackRecommendedBus(journey); }
        finally { trackButton.disabled = false; }
    });

    card.append(
        number,
        route,
        stops,
        timings,
        details,
        vehicle,
        trackButton
    );

    journeyResults.appendChild(card);
}

journeySearchButton.addEventListener(
    "click",
    searchJourneys
);

[journeySource, journeyDestination].forEach(input => {

    input.addEventListener("keydown", event => {

        if (event.key === "Enter") {
            searchJourneys();
        }

    });

});
// Track a recommended vehicle
async function trackRecommendedBus(journey) {
    if (searchButton.disabled || isSwitching) return;
    trackedBusId = journey.bus_id;
    journeyStatus.textContent = `Locating bus ${journey.route_number} (${journey.bus_id})...`;
    await switchRoute(journey.route_id);
    const marker = busesLayer.getLayers().find(item => item.busId === trackedBusId);
    if (!marker) {
        journeyStatus.textContent = "Selected bus is currently unavailable for tracking.";
        return;
    }
    routeSelect.value = String(journey.route_id);
    map.flyTo(marker.getLatLng(), 16, { duration: 1.5 });
    marker.openPopup();
    journeyStatus.textContent = `Tracking bus ${journey.route_number} | ${journey.bus_id}`;
    console.log("Tracking vehicle:", trackedBusId);
}

initializeApp();


// ==========================================
// Bus Stop Autocomplete
// ==========================================

function setupAutocomplete(inputId, suggestionsId) {

    const input = document.getElementById(inputId);
    const suggestions = document.getElementById(suggestionsId);

    let debounceTimer = null;
    let controller = null;
    let requestId = 0;

    function closeSuggestions() {

        clearTimeout(debounceTimer);

        requestId++;

        if (controller) {
            controller.abort();
        }

        suggestions.hidden = true;
        suggestions.replaceChildren();
    }

    input.addEventListener("input", () => {

        closeSuggestions();

        delete input.dataset.stopId;

        const query = input.value.trim();

        if (query.length < 2) {
            return;
        }

        debounceTimer = setTimeout(() => {
            fetchSuggestions(query);
        }, 300);

    });

    async function fetchSuggestions(query) {

        const currentRequest = ++requestId;

        controller = new AbortController();

        try {

            const params = new URLSearchParams({
                name: query,
                limit: "8"
            });

            const response = await fetch(
                `/api/v1/stops/search?${params}`,
                {
                    cache: "no-store",
                    signal: controller.signal
                }
            );

            if (!response.ok) {
                throw new Error("Stop search failed");
            }

            const data = await response.json();

            if (currentRequest !== requestId) {
                return;
            }

            suggestions.replaceChildren();

            if (data.stops.length === 0) {

                const message = document.createElement("div");

                message.className = "stop-suggestion";
                message.textContent = "No matching stops found.";

                suggestions.appendChild(message);
                suggestions.hidden = false;

                return;
            }

            data.stops.forEach(stop => {

                const option = document.createElement("button");

                option.type = "button";
                option.className = "stop-suggestion";

                const name = document.createElement("strong");

                name.textContent = stop.stop_name;

                const details = document.createElement("small");

                details.textContent = `Stop ID: ${stop.stop_id}`;

                option.append(name, details);

                option.addEventListener("click", () => {

                    input.value = stop.stop_name;

                    input.dataset.stopId = stop.stop_id;

                    closeSuggestions();

                    console.log("Selected stop:", {
                        name: stop.stop_name,
                        id: stop.stop_id
                    });

                });

                suggestions.appendChild(option);

            });

            suggestions.hidden = false;

        } catch (error) {

            if (
                error.name === "AbortError" ||
                currentRequest !== requestId
            ) {
                return;
            }

            console.error("Stop autocomplete failed:", error);

            suggestions.replaceChildren();

            const message = document.createElement("div");

            message.className = "stop-suggestion";
            message.textContent = "Unable to load stops.";

            suggestions.appendChild(message);
            suggestions.hidden = false;

        }
    }

    document.addEventListener("click", event => {

        if (
            !input.contains(event.target) &&
            !suggestions.contains(event.target)
        ) {
            closeSuggestions();
        }

    });

    input.addEventListener("keydown", event => {

        if (event.key === "Escape") {
            closeSuggestions();
        }

    });

}


// Initialize Boarding Stop Autocomplete

setupAutocomplete(
    "journey-source",
    "source-suggestions"
);


// Initialize Destination Stop Autocomplete

setupAutocomplete(
    "journey-destination",
    "destination-suggestions"
);
