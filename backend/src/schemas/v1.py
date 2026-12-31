from datetime import date
from datetime import date as date_type  # for classes where a field named date has a default
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from schemas.media import MediaResponse
from schemas.name import Name
from schemas.position import Position


class _Input(BaseModel):
    # A misspelt field must not be silently ignored.
    model_config = ConfigDict(extra="forbid")


class ArtistInput(_Input):
    name: Optional[Name] = None
    id: Optional[int] = Field(None, description="Existing artist, instead of its name")
    comment: Optional[str] = None
    setlist: Optional[List[str]] = Field(None, description="One song per item")
    i_played: Optional[bool] = None

    @model_validator(mode="after")
    def _name_or_id(self):
        if (self.name is None) == (self.id is None):
            raise ValueError("indiquer soit name, soit id")
        return self


class FestivalInput(_Input):
    name: Name
    year: Optional[int] = Field(None, ge=1, le=9999, description="Defaults to the year of the event")


class EventInput(_Input):
    date: date
    venue: Optional[Name] = None
    venue_id: Optional[int] = Field(None, description="Existing venue, instead of its name")
    city: Optional[Name] = Field(None, description="Required for a new venue")
    country: Optional[Name] = Field(None, description="Required for a new city")
    name: Optional[Name] = None
    comment: Optional[str] = None
    festival: Optional[FestivalInput] = None
    artists: List[ArtistInput] = []
    attendees: List[Name] = Field([], description="Full names: 'Firstname Lastname'")
    confirm_new: List[str] = Field([], description="Names to create even though similar ones exist")
    overwrite: bool = Field(False, description="Replace values that are already filled in")
    dry_run: bool = Field(False, description="Report what would change without writing")

    @model_validator(mode="after")
    def _venue_or_id(self):
        if (self.venue is None) == (self.venue_id is None):
            raise ValueError("indiquer soit venue, soit venue_id")
        return self


class EventPatch(_Input):
    """Values given replace the stored ones; `name` and `festival` can be null to empty them."""

    date: Optional[date_type] = None
    venue: Optional[Name] = None
    venue_id: Optional[int] = Field(None, description="Existing venue, instead of its name")
    city: Optional[Name] = Field(None, description="Of the venue; required for a new one")
    country: Optional[Name] = Field(None, description="Required for a new city")
    name: Optional[Name] = None
    comment: Optional[str] = None
    festival: Optional[FestivalInput] = None
    artists: List[ArtistInput] = Field([], description="Artists to add or correct; the others stay")
    attendees: List[Name] = Field([], description="People to add")
    remove_attendees: List[Name] = Field([], description="People to take off this event")
    confirm_new: List[str] = Field([], description="Names to create even though similar ones exist")
    dry_run: bool = Field(False, description="Report what would change without writing")

    @model_validator(mode="after")
    def _one_venue(self):
        if self.venue is not None and self.venue_id is not None:
            raise ValueError("indiquer soit venue, soit venue_id")
        if (self.city or self.country) and self.venue is None:
            raise ValueError("city et country précisent venue : indiquer aussi venue")
        return self


class NamePatch(_Input, Position):
    name: Optional[Name] = None
    year: Optional[int] = Field(None, ge=1, le=9999, description="Festivals only")
    address: Optional[str] = Field(None, description="Venues only; latitude and longitude: venues and cities")

    @model_validator(mode="after")
    def _something(self):
        if self.name is None and self.year is None and not self.model_fields_set & {"address", "latitude"}:
            raise ValueError("indiquer name, year, address ou latitude et longitude")
        return self


class NameOutput(BaseModel):
    id: int
    name: str
    detail: str = Field(description="City of a venue, country of a city or artist, year of a festival")
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    used: int = Field(description="Number of events (venues for a city, cities for a country)")


class ConcertOutput(BaseModel):
    concert_id: Optional[int]
    artist_id: Optional[int]
    name: str
    comment: str
    setlist: List[str]
    i_played: bool


class EventOutput(BaseModel):
    id: Optional[int]
    date: date
    name: Optional[str]
    venue_id: Optional[int]
    venue: str
    city: str
    country: str
    festival: Optional[str]
    comment: str
    artists: List[ConcertOutput]
    attendees: List[str]
    media: List[MediaResponse]


class EventPage(BaseModel):
    total: int
    events: List[EventOutput]


class SaveResult(BaseModel):
    status: str = Field(description="created, updated or unchanged")
    dry_run: bool
    changes: List[str]
    warnings: List[str]
    event: EventOutput
