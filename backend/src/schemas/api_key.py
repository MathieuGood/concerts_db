from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict

from schemas.name import Name


class ApiKeyCreate(BaseModel):
    name: Name
    scope: Literal["read", "write", "delete"] = "write"


class ApiKeyResponse(BaseModel):
    id: int
    name: str
    scope: str
    created_at: datetime
    last_used_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ApiKeyCreated(ApiKeyResponse):
    key: str


class ApiLogResponse(BaseModel):
    id: int
    key_name: str
    event_id: int
    changes: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
