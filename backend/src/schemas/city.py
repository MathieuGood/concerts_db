from pydantic import BaseModel, ConfigDict
from schemas.country import CountryResponse
from schemas.name import Name


class CityBase(BaseModel):
    name: str
    country_id: int


class CityCreate(CityBase):
    name: Name


class CityResponse(BaseModel):
    id: int
    name: str
    country_id: int
    country: CountryResponse

    model_config = ConfigDict(from_attributes=True)
