from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.api_key import _now
from models.base import Base


class Media(Base):
    """A file attached to an event. The files themselves are in Config.MEDIA_DIR, see media_files.py."""

    __tablename__ = "media"
    __table_args__ = (UniqueConstraint("event_id", "sha256", name="_event_sha256_uc"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), nullable=False)
    kind: Mapped[str] = mapped_column(nullable=False)  # what it is for the user: poster, ticket…
    caption: Mapped[str] = mapped_column(default="", nullable=False)
    is_private: Mapped[bool] = mapped_column(nullable=False)

    # Random names of the files. Knowing one is enough to read the file, so they are only given to those who may.
    token: Mapped[str] = mapped_column(unique=True, nullable=False)  # display copies
    original_token: Mapped[str] = mapped_column(unique=True, nullable=False)

    # The original, kept byte for byte.
    filename: Mapped[str] = mapped_column(nullable=False)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[Optional[str]] = mapped_column(nullable=True)  # known once received

    status: Mapped[str] = mapped_column(default="uploading", nullable=False)  # uploading, processing, ready
    type: Mapped[str] = mapped_column(default="file", nullable=False)  # image, video, audio, pdf, file
    display: Mapped[str] = mapped_column(default="", nullable=False)  # extension of the display copy, if any
    has_thumb: Mapped[bool] = mapped_column(default=False, nullable=False)
    width: Mapped[Optional[int]] = mapped_column(nullable=True)
    height: Mapped[Optional[int]] = mapped_column(nullable=True)
    duration: Mapped[Optional[float]] = mapped_column(nullable=True)  # seconds
    created_at: Mapped[datetime] = mapped_column(default=_now, nullable=False)

    event: Mapped["Event"] = relationship("Event", back_populates="media_items")


from models.event import Event
