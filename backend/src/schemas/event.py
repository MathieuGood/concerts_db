from pydantic import BaseModel, ConfigDict
from typing import Optional, List
from datetime import date
from schemas.venue import VenueResponse
from schemas.festival import FestivalResponse
from schemas.concert import ConcertCreate, ConcertResponse, ConcertListResponse
from schemas.attendee import AttendeeResponse
from schemas.media import MediaResponse


class EventBase(BaseModel):
    name: Optional[str] = None
    event_date: date
    comments: str


class EventCreate(EventBase):
    venue_id: int
    festival_id: Optional[int] = None
    attendees_ids: Optional[List[int]] = []
    concerts: List[ConcertCreate] = []
    # The version that was edited: refused if the event has changed since. Left out: no check.
    version: Optional[str] = None


class EventResponse(EventBase):
    id: int
    user_id: Optional[int] = None  # rows imported before events had an owner
    venue_id: int
    festival_id: Optional[int] = None
    venue: Optional[VenueResponse] = None
    festival: Optional[FestivalResponse] = None
    concerts: Optional[List[ConcertResponse]] = None
    attendees: Optional[List[AttendeeResponse]] = None
    media: List[MediaResponse] = []  # filled by the route, which knows who asks
    version: Optional[str] = None  # the same, and only for those who can edit

    model_config = ConfigDict(from_attributes=True)


class EventListResponse(EventBase):
    """Lightweight event for list — omits artist.country."""
    id: int
    user_id: Optional[int] = None  # rows imported before events had an owner
    venue_id: int
    festival_id: Optional[int] = None
    venue: Optional[VenueResponse] = None
    festival: Optional[FestivalResponse] = None
    concerts: Optional[List[ConcertListResponse]] = None
    poster_url: Optional[str] = None  # small copy of the first poster; filled by the route
    attendees: Optional[List[AttendeeResponse]] = None

    model_config = ConfigDict(from_attributes=True)
