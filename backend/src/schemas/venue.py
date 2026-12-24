from pydantic import BaseModel, ConfigDict
from typing import Optional
from schemas.city import CityResponse
from schemas.name import Name


class VenueBase(BaseModel):
    name: str
    city_id: int


class VenueCreate(VenueBase):
    name: Name


class VenueResponse(BaseModel):
    id: int
    name: str
    city_id: int
    city: Optional[CityResponse] = None

    model_config = ConfigDict(from_attributes=True)
