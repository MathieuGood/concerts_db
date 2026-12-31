from typing import Optional

from pydantic import BaseModel, ConfigDict
from schemas.country import CountryResponse
from schemas.name import Name
from schemas.position import Position


class CityBase(BaseModel):
    name: str
    country_id: int


class CityCreate(CityBase, Position):
    name: Name


class CityResponse(BaseModel):
    id: int
    name: str
    country_id: int
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    country: CountryResponse

    model_config = ConfigDict(from_attributes=True)
