
import os

from dotenv import load_dotenv


load_dotenv()


# Application configuration

APP_ENV = os.getenv(
    "APP_ENV",
    "production"
).strip().lower()


GPS_MODE = os.getenv(
    "GPS_MODE",
    "live"
).strip().lower()


# Supported configuration values

VALID_ENVIRONMENTS = {
    "development",
    "production"
}

VALID_GPS_MODES = {
    "live",
    "simulator"
}


# Validate application environment

if APP_ENV not in VALID_ENVIRONMENTS:

    raise ValueError(
        f"Invalid APP_ENV: {APP_ENV}"
    )


# Validate GPS mode

if GPS_MODE not in VALID_GPS_MODES:

    raise ValueError(
        f"Invalid GPS_MODE: {GPS_MODE}"
    )


# Prevent simulation outside development

if GPS_MODE == "simulator" and APP_ENV != "development":

    raise RuntimeError(
        "GPS simulator is only allowed "
        "in the development environment."
    )


def is_simulator_enabled() -> bool:

    return (
        APP_ENV == "development"
        and GPS_MODE == "simulator"
    )
