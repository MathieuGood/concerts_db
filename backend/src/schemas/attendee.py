from pydantic import BaseModel, ConfigDict, field_validator
from typing import Optional
from schemas.name import Name


class AttendeeBase(BaseModel):
    firstname: str
    lastname: Optional[str] = ""


class AttendeeCreate(AttendeeBase):
    firstname: Name

    @field_validator("lastname")
    @classmethod
    def _strip_lastname(cls, value: Optional[str]) -> str:
        return (value or "").strip()


class AttendeeResponse(AttendeeBase):
    id: int

    model_config = ConfigDict(from_attributes=True)
