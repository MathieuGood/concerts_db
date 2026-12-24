from pydantic import BaseModel, ConfigDict
from schemas.name import Name


class CountryBase(BaseModel):
    name: str


class CountryCreate(CountryBase):
    name: Name


class CountryResponse(CountryBase):
    id: int

    model_config = ConfigDict(from_attributes=True)
