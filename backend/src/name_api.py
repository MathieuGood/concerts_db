"""Names shared by the events (artists, venues, people…) behind the /v1 API: search, correct, delete.

Validation and deletion rules are those of the CRUD modules used by the app itself.
"""
from typing import Literal, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from crud import artist, attendee, city, country, festival, venue
from crud.names import name_key
from event_api import _full_name, _words, contains
from models.api_key import ApiKey, ApiLog
from schemas.artist import ArtistCreate
from schemas.attendee import AttendeeCreate
from schemas.city import CityCreate
from schemas.country import CountryCreate
from schemas.festival import FestivalCreate
from schemas.v1 import NameOutput, NamePatch
from schemas.venue import VenueCreate

Kind = Literal["artists", "venues", "cities", "countries", "festivals", "attendees"]

CRUD = {
    "artists": artist, "venues": venue, "cities": city,
    "countries": country, "festivals": festival, "attendees": attendee,
}


def _get(db: Session, kind: Kind, row_id: int, user_id: int):
    # People are private to their owner; everything else is shared.
    return attendee.get(db, row_id, user_id) if kind == "attendees" else CRUD[kind].get(db, row_id)


def to_output(kind: Kind, row) -> NameOutput:
    detail, linked = {
        "artists": lambda: (row.country.name if row.country else "", {c.event_id for c in row.concerts}),
        "venues": lambda: (row.city.name, row.events),
        "cities": lambda: (row.country.name, row.venues),
        "countries": lambda: ("", row.cities),
        "festivals": lambda: (str(row.year or ""), row.events),
        "attendees": lambda: ("", row.events),
    }[kind]()
    name = _full_name(row) if kind == "attendees" else row.name
    place = {field: getattr(row, field, None) for field in ("address", "latitude", "longitude")}
    return NameOutput(id=row.id, name=name, detail=detail, used=len(linked), **place)


def search(db: Session, kind: Kind, q: Optional[str], limit: int, user_id: int) -> list[NameOutput]:
    rows = attendee.get_all(db, user_id) if kind == "attendees" else CRUD[kind].get_all(db)

    def name(row) -> str:
        return _full_name(row) if kind == "attendees" else row.name

    found = [r for r in rows if not q or contains(q, name(r))]
    return [to_output(kind, r) for r in sorted(found, key=lambda r: _words(name(r)))[:limit]]


def _label(output: NameOutput) -> str:
    return f"{output.name} ({output.detail})" if output.detail else output.name


def _log(db: Session, key: ApiKey, changes: str):
    # Committed with the change itself. 0: not about one event.
    db.add(ApiLog(key_name=key.name, user_id=key.user_id, event_id=0, changes=changes))


def _split(name: str, person) -> tuple[str, str]:
    """First and last names out of a full one. The half that did not change shows where to cut."""
    words = name.split()
    for n in range(1, len(words)):
        first, last = " ".join(words[:n]), " ".join(words[n:])
        if name_key(first) == name_key(person.firstname) or name_key(last) == name_key(person.lastname):
            return first, last
    first, _, last = name.partition(" ")
    return first, last


def update(db: Session, kind: Kind, row_id: int, data: NamePatch, key: ApiKey) -> NameOutput:
    user_id = key.user_id
    row = _get(db, kind, row_id, user_id)
    before = to_output(kind, row)
    if data.year is not None and kind != "festivals":
        raise HTTPException(status_code=422, detail="year ne concerne que les festivals.")
    place = data.model_dump(include={"address", "latitude", "longitude"}, exclude_unset=True)
    if "address" in place and kind != "venues" or place and kind not in ("venues", "cities"):
        raise HTTPException(status_code=422, detail="address ne concerne que les salles, latitude et longitude que les salles et les villes.")
    name = data.name or before.name
    after = f"{name} ({data.year})" if data.year else name
    changes = [] if place and not data.name else [f"« {_label(before)} » devient « {after} »"]
    changes += [f"{field} : {value} (avant : {getattr(before, field)})" for field, value in place.items()]
    _log(db, key, f"{kind} n° {row_id} : {', '.join(changes)}")
    if kind == "attendees":
        first, last = _split(name, row)
        row = attendee.update(db, row_id, AttendeeCreate(firstname=first, lastname=last), user_id)
    else:
        body = {
            "artists": lambda: ArtistCreate(name=name, country_id=row.country_id),
            "venues": lambda: VenueCreate(name=name, city_id=row.city_id, **place),
            "cities": lambda: CityCreate(name=name, country_id=row.country_id, **place),
            "countries": lambda: CountryCreate(name=name),
            "festivals": lambda: FestivalCreate(name=name, year=data.year or row.year),
        }[kind]()
        row = CRUD[kind].update(db, row_id, body)
    return to_output(kind, row)


def delete(db: Session, kind: Kind, row_id: int, key: ApiKey) -> NameOutput:
    """Delete a name that nothing uses any more; returns what was deleted."""
    user_id = key.user_id
    output = to_output(kind, _get(db, kind, row_id, user_id))
    if output.used:
        raise HTTPException(status_code=400, detail=f"« {_label(output)} » est encore utilisé.")
    _log(db, key, f"{kind} n° {row_id} supprimé : « {_label(output)} »")
    if kind == "attendees":
        attendee.delete(db, row_id, user_id)
    else:
        CRUD[kind].delete(db, row_id)
    return output
