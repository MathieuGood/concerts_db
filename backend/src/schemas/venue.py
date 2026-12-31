from pydantic import BaseModel, ConfigDict
from typing import Optional
from schemas.city import CityResponse
from schemas.name import Name
from schemas.position import Position


class VenueBase(BaseModel):
    name: str
    city_id: int


class VenueCreate(VenueBase, Position):
    name: Name
    address: Optional[str] = None


class VenueResponse(BaseModel):
    id: int
    name: str
    city_id: int
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    city: Optional[CityResponse] = None

    model_config = ConfigDict(from_attributes=True)
