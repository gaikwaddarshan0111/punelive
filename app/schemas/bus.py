
from pydantic import BaseModel, Field, computed_field, field_serializer
from datetime import datetime, timezone
from typing import Literal


class UpcomingStop(BaseModel):

    stop_id: str
    stop_name: str | None = None
    arrival_timestamp: int = Field(gt=0)

    @computed_field
    @property
    def arrival_time(self) -> datetime:

        return datetime.fromtimestamp(
            self.arrival_timestamp,
            tz=timezone.utc
        )

    @computed_field
    @property
    def eta_seconds(self) -> int:

        return (
            self.arrival_timestamp
            - int(datetime.now(timezone.utc).timestamp())
        )

    @computed_field
    @property
    def eta_minutes(self) -> float:

        return round(self.eta_seconds / 60, 1)


class BusPosition(BaseModel):

    bus_id: str

    latitude: float = Field(
        ge=-90,
        le=90
    )

    longitude: float = Field(
        ge=-180,
        le=180
    )

    bearing: float | None = Field(
        default=None,
        ge=0,
        lt=360
    )

    timestamp: int = Field(gt=0)

    # Simulation identification

    simulated: bool = False

    # Upcoming stop predictions

    upcoming_stops: list[UpcomingStop] = Field(
        default_factory=list
    )

    # Trip information

    route_number: str | None = None
    route_name: str | None = None
    route_id: str | None = None
    trip_id: str | None = None
    trip_timestamp: int | None = None


    @field_serializer("upcoming_stops")
    def serialize_upcoming_stops(
        self,
        stops: list[UpcomingStop]
    ) -> list[UpcomingStop]:

        now = int(
            datetime.now(timezone.utc).timestamp()
        )

        return [
            stop for stop in stops
            if stop.arrival_timestamp > now
        ]


    @computed_field
    @property
    def last_updated(self) -> datetime:

        return datetime.fromtimestamp(
            self.timestamp,
            tz=timezone.utc
        )

    @computed_field
    @property
    def age_seconds(self) -> int:

        return int(
            datetime.now(timezone.utc).timestamp()
        ) - self.timestamp

    @computed_field
    @property
    def tracking_status(self) -> Literal[
        "live", "delayed", "stale", "invalid"
    ]:

        age = self.age_seconds

        if age < 0:
            return "invalid"

        if age <= 120:
            return "live"

        if age <= 300:
            return "delayed"

        return "stale"
