
const REFRESH_INTERVAL = 30000;

const busId = decodeURIComponent(
    window.location.pathname.split("/").filter(Boolean).pop()
);

let isFetching = false;

let hasLoaded = false;

let lastGpsTimestamp = null;

let isSimulatedBus = false;

// DOM helper

function getElement(id) {
    return document.getElementById(id);
}

function setText(id, value) {
    getElement(id).textContent = value;
}

// Format distance

function formatDistance(meters) {

    if (meters === null || meters === undefined) {
        return "--";
    }

    if (Math.abs(meters) < 1000) {
        return `${Math.round(meters)} m`;
    }

    return `${(meters / 1000).toFixed(2)} km`;
}

// Format ETA

function formatETA(minutes) {

    if (minutes === null || minutes === undefined) {
        return "Unavailable";
    }

    if (minutes < 1) {
        return "Less than 1 min";
    }

    return `${Math.ceil(minutes)} min`;
}

// Format GPS update age

function formatAge(seconds) {

    if (seconds === null || seconds === undefined) {
        return "Update time unavailable";
    }

    if (seconds < 0) {
        return "Invalid GPS timestamp";
    }

    if (seconds < 60) {
        return `Updated ${seconds}s ago`;
    }

    if (seconds < 3600) {
        return `Updated ${Math.floor(seconds / 60)}m ago`;
    }

    return `Updated ${Math.floor(seconds / 3600)}h ago`;
}



function updateGpsAge() {

    if (lastGpsTimestamp === null) {
        return;
    }

    const ageSeconds = Math.floor(
        (Date.now() - lastGpsTimestamp) / 1000
    );

    setText(
        "last-updated",
        formatAge(ageSeconds)
    );

    let status;
    let label;

    if (ageSeconds < 0) {

        status = "invalid";
        label = "● Invalid GPS";

    } else if (ageSeconds <= 120) {

        status = "live";
        label = "● Live";

    } else if (ageSeconds <= 300) {

        status = "delayed";
        label = "● Delayed";

    } else {

        status = "stale";
        label = "● GPS Stale";
    }

    const statusElement = getElement("gps-status");

    if(isSimulatedBus && status === "live") {

        statusElement.className = "gps-status simulated";

        statusElement.textContent = "\u25CF Simulated GPS";
    } else {

        statusElement.className = `gps-status ${status}`;

        statusElement.textContent = label;
    }

}


// Loading state

function showLoading() {

    getElement("loading-state").hidden = false;
    getElement("error-state").hidden = true;
    getElement("tracking-content").hidden = true;
}

// Error state

function showError(message) {

    getElement("loading-state").hidden = true;
    getElement("error-state").hidden = false;
    getElement("tracking-content").hidden = true;

    setText("error-message", message);
}

// Display tracking content

function showTrackingContent() {

    getElement("loading-state").hidden = true;
    getElement("error-state").hidden = true;
    getElement("tracking-content").hidden = false;
}

// Render bus information

function renderBusInformation(data) {

    setText("route-number", data.route_number || "--");

    setText(
        "route-name",
        data.route_name || "Route unavailable"
    );

    setText("bus-id", data.bus_id);

    const gpsStatus = data.gps.tracking_status;

    const statusElement = getElement("gps-status");

    statusElement.className = "gps-status";

    statusElement.classList.add(gpsStatus);

    const statusLabels = {
        live: "● Live",
        delayed: "● Delayed",
        stale: "● GPS Stale",
        invalid: "● Invalid GPS"
    };

    statusElement.textContent =
        statusLabels[gpsStatus] || "Unknown";


    const timestamp = Date.parse(data.gps.last_updated);

lastGpsTimestamp = Number.isFinite(timestamp)
    ? timestamp
    : null;

setText(
    "last-updated",
    formatAge(data.gps.age_seconds)
);

updateGpsAge();
}


// Render simulation mode warning

function renderSimulationWarning(data) {

    isSimulatedBus = data.simulated === true;

    const warning = getElement("simulation-warning");

    warning.hidden = !isSimulatedBus;
}


// Render tracking warnings

function renderTrackingWarning(data) {

    const warning = getElement("tracking-warning");

    let message = "";

    if (data.gps.tracking_status === "stale") {

        message =
            "GPS data is outdated. Current bus position cannot be reliably determined.";

    } else if (data.gps.tracking_status === "invalid") {

        message =
            "The GPS timestamp is invalid.";

    } else if (!data.route_geometry_available) {

        message =
            "Route geometry is currently unavailable.";

    } else if (data.progress?.route_status === "off_route") {

        message =
            "The bus appears to be outside its expected route.";

    } else if (!data.stop_mapping_valid) {

        message =
            "Stop positions could not be reliably matched to this route.";

    } else if (!data.progress) {

        message =
            "Journey progress is currently unavailable.";

    } else if (data.gps.tracking_status === "delayed") {

        message =
            "GPS updates are delayed. The bus may have moved ahead.";
    }

    warning.textContent = message;

    warning.hidden = !message;
}

// Render next stop

function renderNextStop(data) {

    const currentStop = data.current_stop;
    const nextStop = data.next_stop;

    if (currentStop) {

        setText("next-stop-label", "Near Stop");

        setText(
            "next-stop-name",
            currentStop.stop_name
        );

        setText(
            "next-stop-distance",
            formatDistance(
                Math.abs(currentStop.distance_from_bus_meters)
            )
        );

        setText(
            "next-stop-eta",
            formatETA(currentStop.eta_minutes)
        );

        return;
    }

    setText("next-stop-label", "Next Stop");

    if (!nextStop) {

        const allStopsPassed =
            data.total_stops > 0 &&
            data.crossed_stops === data.total_stops &&
            data.stop_mapping_valid &&
            data.progress?.is_on_route;

        setText(
            "next-stop-name",
            allStopsPassed
                ? "All stops passed"
                : "Unavailable"
        );

        setText("next-stop-distance", "--");

        setText("next-stop-eta", "--");

        return;
    }

    setText("next-stop-name", nextStop.stop_name);

    setText(
        "next-stop-distance",
        formatDistance(
            nextStop.distance_from_bus_meters
        )
    );

    setText(
        "next-stop-eta",
        formatETA(nextStop.eta_minutes)
    );
}

// Render journey progress

function renderProgress(data) {

    const progress = data.progress;

    const progressFill = getElement("progress-fill");

    const progressTrack = getElement("progress-track");

    const validProgress =
        progress?.is_on_route &&
        progress.progress_percentage != null;

    if (!validProgress) {

        setText("progress-percentage", "--");

        setText("distance-travelled", "--");

        setText("distance-remaining", "--");

        setText("stops-crossed", "--");

        progressFill.style.width = "0%";

        progressTrack.removeAttribute("aria-valuenow");

        return;
    }

    const percentage = Math.min(
        100,
        Math.max(0, progress.progress_percentage)
    );

    setText(
        "progress-percentage",
        `${percentage.toFixed(1)}%`
    );

    progressFill.style.width = `${percentage}%`;

    progressTrack.setAttribute(
        "aria-valuenow",
        percentage
    );

    setText(
        "distance-travelled",
        formatDistance(
            progress.travelled_distance_meters
        )
    );

    setText(
        "distance-remaining",
        formatDistance(
            progress.remaining_distance_meters
        )
    );

    setText(
        "stops-crossed",
        data.stop_mapping_valid
            ? `${data.crossed_stops}/${data.total_stops}`
            : "--"
    );
}

// Create individual stop element

function createStopElement(stop) {

    const item = document.createElement("div");

    item.className = `stop-item ${stop.status}`;
    item.dataset.stopId = stop.stop_id;

    const marker = document.createElement("span");
    marker.className = "stop-marker";

    const information = document.createElement("div");
    information.className = "stop-information";

    const name = document.createElement("div");
    name.className = "stop-name";
    name.textContent = stop.stop_name;

    const meta = document.createElement("div");
    meta.className = "stop-meta";

    const eta = document.createElement("div");
    eta.className = "stop-eta";

    switch (stop.status) {

        case "crossed":
            meta.textContent = "Estimated passed";
            eta.textContent = "✓ Crossed";
            break;

        case "at_stop":
            meta.textContent = "Bus is near this stop";
            eta.textContent= "Current";

        case "next":
            meta.textContent =
                "Next stop · " +
                formatDistance(stop.distance_from_bus_meters) +
                " away";

            eta.textContent = formatETA(stop.eta_minutes);
            break;

        case "upcoming":
            meta.textContent =
                formatDistance(stop.distance_from_bus_meters) +
                " away";

            eta.textContent = formatETA(stop.eta_minutes);
            break;

        default:
            meta.textContent = "Postion unavailabe";
            eta.textContent = "--";

    }

    information.append(name, meta);
    item.append(marker, information, eta);

    return item;
}

// Calculate proportional bus position

function calculateBusPosition(data) {

    if (
        !data.progress?.is_on_route ||
        !data.stop_mapping_valid
    ) {

        return null;
    }

    const travelled =
        data.progress.travelled_distance_meters;

    const timeline = data.timeline || [];

    if (!Number.isFinite(travelled)) {
        return null;
    }

    for (let i = 0; i < timeline.length - 1; i++) {

        const previousStop = timeline[i];
        const nextStop = timeline[i + 1];

        const start =
           previousStop.distance_from_bus_meters;

        const end =
           nextStop.distance_from_bus_meters;

        if (
            travelled >= start &&
            travelled <= end &&
            end > start
        ) {

            const fraction =
               (travelled - start) / (end - start);

            return {
                previousStop,
                nextStop,
                fraction,
                percentage: fraction * 100,
                distanceFromPrevious: travelled - start,
                distanceToNext: end - travelled


            };
        }
    }

    return null;
}


// Create proportional bus position indicator

function createProportionalBusIndicator(position) {

    const segment = document.createElement("div");
    segment.className = "bus-movement-segment";

    const track = document.createElement("div");
    track.className = "bus-movement-track";

    const marker = document.createElement("div");
    marker.className = "moving-bus-marker";
    marker.style.top = `${position.percentage}%`;
    marker.textContent = "🚌";

    const information = document.createElement("div");
    information.className = "moving-bus-information";
    information.style.top = `${position.percentage}%`;

    const label = document.createElement("strong");
    label.textContent = "Estimated bus position";

    const distance = document.createElement("span");

    distance.textContent =
        `${formatDistance(position.distanceToNext)} to next stop`;

    information.append(label, distance);

    segment.append(track, marker, information);

    return segment;
}

function createBusPositionIndicator() {

    const indicator = document.createElement("div");
    indicator.className = "bus-position-indicator";

    const icon = document.createElement("span");
    icon.className = "bus-position-icon";
    icon.textContent = "🚌";

    const label = document.createElement("span");
    label.textContent = "Estimated bus position";

    indicator.append(icon, label);

    return indicator;
}

// Render complete journey timeline

function renderTimeline(data) {

    const container = getElement("stop-timeline");

    const timeline = data.timeline || [];

    if (timeline.length === 0) {

        container.textContent =
            "Stop information is currently unavailable.";

        return;
    }

    const position = calculateBusPosition(data);

    const fragment = document.createDocumentFragment();

    const validPosition =
        data.progress?.is_on_route &&
        data.stop_mapping_valid;

    for (const stop of timeline) {

        if (
            validPosition &&
            !data.current_stop &&
            stop.status === "next"
        ) {

            if (
                position &&
                position.nextStop.stop_sequence ===
                    stop.stop_sequence
            ) {

                fragment.appendChild(
                    createProportionalBusIndicator(position)
                );

            } else {

                fragment.appendChild(
                    createBusPositionIndicator()
                );
            }
        }

        fragment.appendChild(
            createStopElement(stop)
        );
    }

    if (
        validPosition &&
        !data.current_stop &&
        !data.next_stop &&
        data.crossed_stops === data.total_stops &&
        data.total_stops > 0
    ) {

        fragment.appendChild(
            createBusPositionIndicator()
        );
    }

    container.replaceChildren(fragment);
}


// Main render function


function renderTracking(data) {

    renderSimulationWarning(data);

    renderBusInformation(data);

    renderTrackingWarning(data);

    renderNextStop(data);

    renderProgress(data);

    setText(
        "total-stops",
        `${data.total_stops} stops`
    );

    renderTimeline(data);

    showTrackingContent();
}


// Fetch tracking API

async function fetchTracking(trigger = "manual") {

    if (isFetching) {
        return;
    }

    isFetching = true;

    console.log("[PuneLive] Refresh triggered:", new Date().toLocaleTimeString());

    getElement("refresh-button").disabled = true;

    if (!hasLoaded) {
        showLoading();
    }

    const controller = new AbortController();

    const timeout = setTimeout(
        () => controller.abort(),
        10000
    );

    try {

        const response = await fetch(
            `/api/v1/buses/${encodeURIComponent(busId)}/tracking`,
            {
                cache: "no-store",
                signal: controller.signal
            }
        );

        if (response.status === 404) {

            throw new Error(
                "This bus is currently unavailable in the tracking feed."
            );
        }

        if (!response.ok) {

            throw new Error(
                `Tracking request failed (${response.status})`
            );
        }

        const data = await response.json();

        console.table({
            Bus: data.bus_id,
            Route: data.route_number,
            Latitude: data.gps.latitude,
            Longitude: data.gps.longitude,
            GPSUpdated: data.gps.last_updated,
            GPSAge: data.gps.age_seconds,
            Progress: data.progress?.progress_percentage,
            CrossedStops: data.crossed_stops,
            NextStop: data.next_stop?.stop_name

        });

        console.log("Live tracking response:", data);

        renderTracking(data);

        hasLoaded = true;

    }  catch (error) {

    console.error("Tracking error:", error);

    const message =
        error.name === "AbortError"
            ? "Tracking request timed out."
            : error.message;

    if (hasLoaded) {

        showTrackingContent();

        const warning = getElement("tracking-warning");

        warning.textContent =
            "Unable to refresh tracking. " +
            "Showing last known information. " +
            "Retrying automatically.";

        warning.hidden = false;

        console.warn(
            "[PuneLive] Retaining last known tracking data:",
            message
        );

    } else {

        showError(message);
    }

} finally {

    clearTimeout(timeout);

    isFetching = false;

    getElement("refresh-button").disabled = false;
}
}


// Manual refresh

getElement("refresh-button").addEventListener(
    "click",
    () => fetchTracking("manual")
);

// Retry button

getElement("retry-button").addEventListener(
    "click",
    () => fetchTracking("retry")
);

// Initial tracking request

fetchTracking("initial");

// Automatic refresh

setInterval(
    () => fetchTracking("automatic"),
    REFRESH_INTERVAL
);

// Live GPS age counter

setInterval(updateGpsAge, 1000);
