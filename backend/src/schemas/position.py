from typing import Optional

from pydantic import BaseModel, Field, model_validator


class Position(BaseModel):
    """Place on the map. Fields left out of an update keep their value; null empties them."""

    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)

    @model_validator(mode="after")
    def _both_or_none(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude et longitude vont ensemble")
        if ("latitude" in self.model_fields_set) != ("longitude" in self.model_fields_set):
            raise ValueError("latitude et longitude vont ensemble")
        return self


def apply(row, data: BaseModel, *fields: str) -> None:
    """Copy to a database row the fields that were given."""
    for field in fields:
        if field in data.model_fields_set:
            setattr(row, field, getattr(data, field))


class GeocodeResult(BaseModel):
    label: str
    address: str
    latitude: float
    longitude: float
