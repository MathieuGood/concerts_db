from pydantic import BaseModel, ConfigDict, Field
from typing import Optional
from schemas.name import Name

MIN_YEAR, MAX_YEAR = 1, 9999


class FestivalBase(BaseModel):
    name: str
    year: Optional[int] = None


class FestivalCreate(FestivalBase):
    name: Name
    year: Optional[int] = Field(default=None, ge=MIN_YEAR, le=MAX_YEAR)


class FestivalResponse(FestivalBase):
    id: int

    model_config = ConfigDict(from_attributes=True)
