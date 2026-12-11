from pydantic import BaseModel, Field, computed_field
from datetime import datetime, timezone
from typing import Literal



class BusPosition(BaseModel):
    bus_id: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    bearing: float | None = Field(
        default=None, ge=0 , lt=360
    )
    timestamp: int = Field(gt=0)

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