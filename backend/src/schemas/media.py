from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from media_files import MAX_SIZE
from schemas.name import Name

Kind = Literal["poster", "ticket", "photo", "video", "other"]


class MediaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: Name
    size: int = Field(ge=0, le=MAX_SIZE)
    kind: Kind = "other"
    caption: str = ""
    is_private: Optional[bool] = Field(None, description="By default, only tickets are private")


class MediaUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Optional[Kind] = None
    caption: Optional[str] = None
    is_private: Optional[bool] = None


class MediaResponse(BaseModel):
    id: int
    kind: str
    caption: str
    is_private: bool
    type: str = Field(description="image, video, audio, pdf or file")
    status: str = Field(description="uploading, processing (its display copy is being made) or ready")
    url: Optional[str] = Field(description="Copy to show; null if the file cannot be shown")
    thumb_url: Optional[str]
    width: Optional[int]
    height: Optional[int]
    duration: Optional[float]
    # Null for visitors when the original says more than its display copy: photos, videos and sounds.
    original_url: Optional[str]
    filename: Optional[str]
    size: Optional[int]
    # Only for those who can edit the event
    sha256: Optional[str] = None
    received: Optional[int] = Field(None, description="Bytes received so far, while uploading")
