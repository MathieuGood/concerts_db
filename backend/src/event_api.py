"""Name-based event operations behind the /v1 API, meant to be driven by an agent such as Claude.

`save` describes an evening and only ever adds: nothing is removed, and a value already filled in
is replaced only with `overwrite`. `patch` corrects one event and replaces the values it is given.
Either way, if a name is ambiguous or close to an existing one, nothing is written and the
candidates are returned.
"""
import re
import unicodedata
from datetime import date
from difflib import SequenceMatcher
from typing import Callable, Iterable, Optional

import media_files
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from crud import media as media_crud
from crud.event import _list_query
from crud.names import name_key
from models.api_key import ApiKey, ApiLog
from models.artist import Artist
from models.attendee import Attendee
from models.city import City
from models.concert import Concert
from models.country import Country
from models.event import Event
from models.festival import Festival
from models.venue import Venue
from schemas.v1 import ArtistInput, EventInput, EventOutput, EventPatch, SaveResult

SIMILAR = 0.85


class NeedsDecision(Exception):
    """The request cannot be applied without a choice from the caller."""

    def __init__(self, issues: list[dict]):
        self.issues = issues


def _words(name: str) -> str:
    """Looser than name_key: no accents, no punctuation."""
    plain = "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", plain.casefold().replace("_", " ")))


def contains(needle: str, name: str) -> bool:
    """Search inside a name. A band called "!!!" has no words left: it is compared as it is."""
    words = _words(needle)
    return words in _words(name) if words else name_key(needle) in name_key(name)


def _is_similar(a: str, b: str) -> bool:
    a, b = _words(a), _words(b)
    if not a or not b:
        return False
    if a.replace(" ", "") == b.replace(" ", ""):
        return True
    short, long = sorted((a, b), key=len)
    if len(short) >= 4 and f" {short} " in f" {long} ":  # "Justice" / "Justice DJ set"
        return True
    return SequenceMatcher(None, a, b).ratio() >= SIMILAR


def _full_name(a: Attendee) -> str:
    return f"{a.firstname} {a.lastname or ''}".strip()


def _venue_label(v: Venue) -> str:
    return f"{v.name}, {v.city.name}"


def _festival_label(f: Festival) -> str:
    return f"{f.name} {f.year}" if f.year else f.name


def to_output(event: Event) -> EventOutput:
    return EventOutput(
        id=event.id,
        date=event.event_date,
        name=event.name,
        venue_id=event.venue.id,
        venue=event.venue.name,
        city=event.venue.city.name,
        country=event.venue.city.country.name,
        festival=_festival_label(event.festival) if event.festival else None,
        comment=event.comments or "",
        artists=[
            {
                "concert_id": c.id,
                "artist_id": c.artist.id,
                "name": c.artist.name,
                "comment": c.comments or "",
                "setlist": [s for s in (c.setlist or "").splitlines() if s.strip()],
                "i_played": c.i_played,
            }
            for c in event.concerts
        ],
        attendees=[_full_name(a) for a in event.attendees],
        media=media_crud.visible(event, full=True),
    )


def search(
    db: Session,
    user_id: int,
    *,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    artist: Optional[str] = None,
    venue: Optional[str] = None,
    city: Optional[str] = None,
    missing_setlist: bool = False,
) -> list[Event]:
    q = _list_query(db).options(selectinload(Event.media_items)).filter(Event.user_id == user_id)
    if date_from:
        q = q.filter(Event.event_date >= date_from)
    if date_to:
        q = q.filter(Event.event_date <= date_to)

    def has(needle: Optional[str], *names: str) -> bool:
        return needle is None or any(contains(needle, n) for n in names)

    return [
        e
        for e in q.order_by(Event.event_date.desc(), Event.id.desc())
        if has(artist, *(c.artist.name for c in e.concerts))
        and has(venue, e.venue.name)
        and has(city, e.venue.city.name)
        and (
            not missing_setlist
            or any(not (c.setlist or "").strip() and has(artist, c.artist.name) for c in e.concerts)
        )
    ]


def get_own(db: Session, event_id: int, user_id: int) -> Event:
    event = db.query(Event).filter(Event.id == event_id, Event.user_id == user_id).first()
    if not event:
        raise HTTPException(status_code=404, detail=f"Concert {event_id} introuvable parmi les vôtres.")
    return event


class _Saver:
    def __init__(self, db: Session, data: EventInput | EventPatch, user_id: int):
        self.db = db
        self.data = data
        self.user_id = user_id
        self.overwrite = isinstance(data, EventPatch) or data.overwrite
        self.confirmed = {name_key(n) for n in data.confirm_new}
        self.changes: list[str] = []
        self.warnings: list[str] = []
        self.issues: list[dict] = []

    def _issue(self, field: str, value: str, reason: str, message: str, candidates: Iterable[dict] = ()):
        self.issues.append(
            {"field": field, "value": value, "reason": reason, "message": message, "candidates": list(candidates)}
        )

    def _pick(self, field: str, name: str, rows: list, get_name, label):
        """Find a row by name. Return (row, may_create)."""

        def candidates(found):
            return [{"id": r.id, "name": label(r)} for r in found[:10]]

        exact = [r for r in rows if name_key(get_name(r)) == name_key(name)]
        if len(exact) == 1:
            return exact[0], False
        if exact:
            self._issue(field, name, "ambiguous", "Plusieurs correspondances exactes.", candidates(exact))
            return None, False
        if name_key(name) not in self.confirmed:
            similar = [r for r in rows if _is_similar(get_name(r), name)]
            if similar:
                self._issue(
                    field, name, "similar",
                    "Nom proche d'un existant : reprendre ce nom, ou ajouter le nouveau à confirm_new.",
                    candidates(similar),
                )
                return None, False
        return None, True

    def _country(self) -> Optional[Country]:
        name = self.data.country
        row, may_create = self._pick("country", name, self.db.query(Country).all(), lambda c: c.name, lambda c: c.name)
        if may_create:
            row = Country(name=name)
            self.db.add(row)
            self.changes.append(f"pays créé : {name}")
        return row

    def _city(self) -> Optional[City]:
        name, rows = self.data.city, self.db.query(City).all()
        if self.data.country:
            rows = [c for c in rows if name_key(c.country.name) == name_key(self.data.country)]
        row, may_create = self._pick("city", name, rows, lambda c: c.name, lambda c: f"{c.name}, {c.country.name}")
        if not may_create:
            return row
        if not self.data.country:
            self._issue("country", "", "missing", f"« {name} » est une nouvelle ville : indiquer son pays.")
            return None
        country = self._country()
        if not country:
            return None
        row = City(name=name, country=country)
        self.db.add(row)
        self.changes.append(f"ville créée : {name}")
        return row

    def _venue(self) -> Optional[Venue]:
        if self.data.venue_id is not None:
            row = self.db.get(Venue, self.data.venue_id)
            if not row:
                raise HTTPException(status_code=404, detail=f"Salle {self.data.venue_id} introuvable.")
            return row
        name, rows = self.data.venue, self.db.query(Venue).all()
        if self.data.city:
            rows = [v for v in rows if name_key(v.city.name) == name_key(self.data.city)]
        if self.data.country:
            rows = [v for v in rows if name_key(v.city.country.name) == name_key(self.data.country)]
        row, may_create = self._pick("venue", name, rows, lambda v: v.name, _venue_label)
        if not may_create:
            return row
        if not self.data.city:
            self._issue("city", "", "missing", f"« {name} » est une nouvelle salle : indiquer sa ville.")
            return None
        city = self._city()
        if not city:
            return None
        row = Venue(name=name, city=city)
        self.db.add(row)
        self.changes.append(f"salle créée : {name}, {city.name}")
        return row

    def _artist(self, item: ArtistInput, rows: list[Artist]) -> Optional[Artist]:
        if item.id is not None:
            row = next((a for a in rows if a.id == item.id), None)
            if not row:
                raise HTTPException(status_code=404, detail=f"Artiste {item.id} introuvable.")
            return row
        row, may_create = self._pick("artist", item.name, rows, lambda a: a.name, lambda a: a.name)
        if may_create:
            row = Artist(name=item.name)
            self.db.add(row)
            rows.append(row)  # the same new name twice in one request is one artist
            self.changes.append(f"artiste créé : {item.name}")
        return row

    def _festival(self, event: Event) -> Optional[Festival]:
        name, year = self.data.festival.name, self.data.festival.year or event.event_date.year
        rows = self.db.query(Festival).all()
        editions = [f for f in rows if name_key(f.name) == name_key(name)]
        # An edition stored without a year is only used if the caller did not ask for a given one.
        accepted = [year] if self.data.festival.year else [year, None]
        for wanted in accepted:
            found = next((f for f in editions if f.year == wanted), None)
            if found:
                return found
        if not editions:
            row, may_create = self._pick("festival", name, rows, lambda f: f.name, _festival_label)
            if not may_create:
                return row
        row = Festival(name=editions[0].name if editions else name, year=year)
        self.db.add(row)
        self.changes.append(f"festival créé : {_festival_label(row)}")
        return row

    def _attendee(self, name: str, rows: list[Attendee]) -> Optional[Attendee]:
        row, may_create = self._pick("attendee", name, rows, _full_name, _full_name)
        if may_create:
            first, _, last = name.partition(" ")
            row = Attendee(firstname=first, lastname=last.strip(), user_id=self.user_id)
            self.db.add(row)
            rows.append(row)
            self.changes.append(f"personne créée : {name}")
        return row

    def _set(self, target, attribute: str, value, label: str, show=lambda v: v, show_old=None):
        """Fill in a value; one that is already there needs `overwrite`, and is kept in the log."""
        current = getattr(target, attribute)
        if value is None or value == current or (not value and not current):
            return
        if current and not self.overwrite:
            self._issue(
                label, str(show(value)), "conflict",
                f"Déjà renseigné : « {show(current)} ». Utiliser overwrite pour le remplacer.",
            )
            return
        setattr(target, attribute, value)
        before = f" (avant : « {(show_old or show)(current)} »)" if current else ""
        self.changes.append(f"{label} : {show(value)}{before}")

    def _concert(self, event: Event, item: ArtistInput, artist: Artist):
        found = [c for c in event.concerts if c.artist is artist]
        if len(found) > 1:
            self._issue("artist", artist.name, "ambiguous", "Cet artiste figure plusieurs fois dans ce concert.")
            return
        if found:
            concert = found[0]
        else:
            concert = Concert(artist=artist, comments="", i_played=False)
            event.concerts.append(concert)
            self.changes.append(f"artiste ajouté : {artist.name}")
        self._set(concert, "comments", item.comment, f"commentaire de {artist.name}")
        if item.setlist is not None:
            songs = [" ".join(s.split()) for s in item.setlist]
            self._set(
                concert, "setlist", "\n".join(s for s in songs if s), f"setlist de {artist.name}",
                lambda v: f"{len(v.splitlines())} morceau(x)",
                lambda v: " | ".join(v.splitlines()),
            )
        self._set(concert, "i_played", item.i_played, f"j'ai joué avec {artist.name}", lambda v: "oui" if v else "non")

    def _fill(self, event: Event):
        """Apply everything but the date and the venue."""
        data = self.data
        if data.name:
            self._set(event, "name", data.name, "nom")
        self._set(event, "comments", data.comment, "commentaire")
        if data.festival:
            festival = self._festival(event)
            if festival is not None:
                self._set(event, "festival", festival, "festival", _festival_label)

        artists = self.db.query(Artist).all() if data.artists else []
        for item in data.artists:
            artist = self._artist(item, artists)
            if artist is not None:
                self._concert(event, item, artist)

        people = (
            self.db.query(Attendee).filter(Attendee.user_id == self.user_id).all() if data.attendees else []
        )
        # Old imports left people without an owner: those already there must not be created again.
        present = {name_key(_full_name(a)) for a in event.attendees}
        for name in data.attendees:
            if name_key(name) in present:
                continue
            person = self._attendee(name, people)
            if person is not None and person not in event.attendees:
                event.attendees.append(person)
                self.changes.append(f"personne ajoutée : {name}")

    def _warn_same_day(self, day: date, event_id: Optional[int] = None):
        others = self.db.query(Event).filter(Event.event_date == day, Event.user_id == self.user_id)
        self.warnings += [
            f"Un autre concert existe déjà ce jour-là : n° {e.id}, {_venue_label(e.venue)}."
            for e in others if e.id != event_id
        ]

    def _at(self, day: date, venue: Venue) -> Optional[Event]:
        if venue.id is None:
            return None
        return (
            self.db.query(Event)
            .filter(Event.event_date == day, Event.venue_id == venue.id, Event.user_id == self.user_id)
            .first()
        )

    def patch(self, event: Event) -> tuple[Event, str]:
        data = self.data
        day = data.date or event.event_date
        venue = self._venue() if data.venue or data.venue_id is not None else event.venue
        if venue is not None:
            taken = self._at(day, venue)
            if taken is not None and taken is not event:
                raise HTTPException(
                    status_code=400, detail=f"Le concert n° {taken.id} occupe déjà cette date et cette salle."
                )
        if day != event.event_date:
            self._warn_same_day(day, event.id)
            self._set(event, "event_date", day, "date")
        if venue is not None:
            self._set(event, "venue", venue, "salle", _venue_label)

        # An explicit null empties the field.
        for field, label, show in (("name", "nom", str), ("festival", "festival", _festival_label)):
            current = getattr(event, field)
            if field in data.model_fields_set and getattr(data, field) is None and current:
                setattr(event, field, None)
                self.changes.append(f"{label} effacé (avant : « {show(current)} »)")
        for name in data.remove_attendees:
            found = [a for a in event.attendees if name_key(_full_name(a)) == name_key(name)]
            if not found:
                self._issue(
                    "remove_attendees", name, "missing", "Cette personne ne figure pas dans ce concert.",
                    [{"id": a.id, "name": _full_name(a)} for a in event.attendees],
                )
            for person in found:
                event.attendees.remove(person)
                self.changes.append(f"personne retirée : {name}")
        self._fill(event)
        if self.issues:
            raise NeedsDecision(self.issues)
        return event, "updated" if self.changes else "unchanged"

    def save(self) -> tuple[Event, str]:
        data = self.data
        venue = self._venue()
        event = self._at(data.date, venue) if venue is not None else None
        created = event is None
        if created:
            self._warn_same_day(data.date)
            # Not attached to the session yet, so that a refused request leaves nothing behind.
            event = Event(event_date=data.date, comments="", user_id=self.user_id)
            self.changes.append("concert créé")
        self._fill(event)

        if created and not data.artists:
            self._issue("artists", "", "missing", "Un nouveau concert a besoin d'au moins un artiste.")
        if self.issues:
            raise NeedsDecision(self.issues)
        if created:
            event.venue = venue
            self.db.add(event)
        return event, "created" if created else "updated" if self.changes else "unchanged"


def save(db: Session, data: EventInput, key: ApiKey) -> SaveResult:
    """Create the event of that date and venue, or complete it. Sending it twice changes nothing."""
    return _apply(db, data, key, lambda saver: saver.save())


def patch(db: Session, event_id: int, data: EventPatch, key: ApiKey) -> SaveResult:
    """Correct one event: the values given replace the stored ones, the others are untouched."""
    event = get_own(db, event_id, key.user_id)
    return _apply(db, data, key, lambda saver: saver.patch(event))


def _apply(
    db: Session, data: EventInput | EventPatch, key: ApiKey, action: Callable[[_Saver], tuple[Event, str]]
) -> SaveResult:
    key_name, user_id = key.name, key.user_id
    saver = _Saver(db, data, user_id)
    try:
        event, status = action(saver)
        # Read before writing: with dry_run, new rows then have no id yet.
        if data.dry_run:
            output = to_output(event)
            db.rollback()
        else:
            db.flush()
            if status != "unchanged":
                db.add(ApiLog(key_name=key_name, user_id=user_id, event_id=event.id, changes="; ".join(saver.changes)))
            output = to_output(event)
            db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Une autre écriture a eu lieu en même temps : réessayer.")
    except Exception:
        db.rollback()
        raise
    return SaveResult(
        status=status, dry_run=data.dry_run, changes=saver.changes, warnings=saver.warnings, event=output
    )


def delete_event(db: Session, event_id: int, key: ApiKey) -> EventOutput:
    event = get_own(db, event_id, key.user_id)
    output = to_output(event)
    db.add(ApiLog(key_name=key.name, user_id=key.user_id, event_id=event_id, changes=f"concert supprimé : {output.model_dump_json()}"))
    files = media_crud.tokens(event)
    db.delete(event)
    db.commit()
    media_files.remove(files)
    return output


def delete_concert(db: Session, event_id: int, concert_id: int, key: ApiKey) -> EventOutput:
    event = get_own(db, event_id, key.user_id)
    concert = next((c for c in event.concerts if c.id == concert_id), None)
    if not concert:
        raise HTTPException(status_code=404, detail=f"Le concert {event_id} n'a pas de passage {concert_id}.")
    if len(event.concerts) == 1:
        raise HTTPException(status_code=400, detail="C'est le seul artiste : supprimer plutôt le concert entier.")
    db.add(ApiLog(
        key_name=key.name, user_id=key.user_id, event_id=event_id,
        changes=f"artiste retiré : {concert.artist.name}; commentaire : {concert.comments}; setlist : {concert.setlist or ''}",
    ))
    event.concerts.remove(concert)
    db.commit()
    return to_output(event)
