import hashlib
from datetime import date
from typing import Iterable, List, Optional

import media_files
from crud import media as media_crud
from models.artist import Artist
from models.city import City
from models.concert import Concert
from models.festival import Festival
from models.attendee import Attendee
from models.event import Event
from models.venue import Venue
from models.user import User
from schemas.concert import ConcertCreate
from schemas.event import EventCreate
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload


def _base_query(db: Session):
    """Full query for single event detail — includes artist.country."""
    return db.query(Event).options(
        joinedload(Event.venue).joinedload(Venue.city).joinedload(City.country),
        joinedload(Event.festival),
        selectinload(Event.attendees),
        selectinload(Event.concerts).joinedload(Concert.artist).joinedload(Artist.country),
        selectinload(Event.media_items),
    )


def _list_query(db: Session):
    """Lighter query for list — omits artist.country."""
    return db.query(Event).options(
        joinedload(Event.venue).joinedload(Venue.city).joinedload(City.country),
        joinedload(Event.festival),
        selectinload(Event.attendees),
        selectinload(Event.concerts).joinedload(Concert.artist),
        selectinload(Event.media_items),  # for the poster
    )


def get(db: Session, event_id: int, user_id: Optional[int] = None) -> Event:
    q = _base_query(db).filter(Event.id == event_id)
    if user_id is not None:
        q = q.filter(Event.user_id == user_id)
    event = q.first()
    if not event:
        raise HTTPException(status_code=404, detail=f"Concert {event_id} introuvable.")
    return event


def get_all(db: Session, user_id: Optional[int] = None) -> List[Event]:
    q = _list_query(db)
    if user_id is not None:
        q = q.filter(Event.user_id == user_id)
    return q.order_by(Event.event_date.desc(), Event.id.desc()).all()


def get_editable(db: Session, event_id: int, user: User) -> Event:
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail=f"Concert {event_id} introuvable.")
    if not can_access(event, user):
        raise HTTPException(status_code=403, detail="Ce concert appartient à un autre utilisateur.")
    return event


def can_access(event: Event, user: Optional[User]) -> bool:
    """Whether the user may edit the event and see its private fields."""
    return user is not None and (user.is_admin or event.user_id == user.id)


def version_of(event: Event) -> str:
    """Changes with everything the edit form sends back, and nothing else."""
    content = (
        event.name, event.event_date, event.comments, event.venue_id, event.festival_id,
        sorted(a.id for a in event.attendees),
        [(c.id, c.artist_id, c.comments, c.setlist, c.i_played) for c in sorted(event.concerts, key=lambda c: c.id)],
    )
    return hashlib.sha256(repr(content).encode()).hexdigest()[:16]


def _load_attendees(
    db: Session, event: EventCreate, owner_id: int, linked: Iterable[Attendee] = ()
) -> List[Attendee]:
    """Check that everything the payload refers to exists, and return its attendees.

    Attendees must belong to `owner_id`, except those already `linked` to the event: old imports
    created some without an owner.
    """
    if not db.get(Venue, event.venue_id):
        raise HTTPException(status_code=404, detail=f"Salle {event.venue_id} introuvable.")
    if event.festival_id is not None and not db.get(Festival, event.festival_id):
        raise HTTPException(status_code=404, detail=f"Festival {event.festival_id} introuvable.")

    artist_ids = {c.artist_id for c in event.concerts}
    known = {row.id for row in db.query(Artist.id).filter(Artist.id.in_(artist_ids))}
    if artist_ids - known:
        raise HTTPException(status_code=404, detail=f"Artiste {min(artist_ids - known)} introuvable.")

    attendee_ids = set(event.attendees_ids or [])
    kept = [a for a in linked if a.id in attendee_ids]
    new_ids = attendee_ids - {a.id for a in kept}
    added = db.query(Attendee).filter(Attendee.id.in_(new_ids), Attendee.user_id == owner_id).all()
    if len(added) != len(new_ids):
        raise HTTPException(
            status_code=403, detail="Une personne n'existe pas ou n'appartient pas au propriétaire du concert."
        )
    return kept + added


def _commit(db: Session, event_date: date) -> None:
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        if "UNIQUE" in str(e.orig):
            raise HTTPException(
                status_code=409, detail=f"Un concert existe déjà dans cette salle le {event_date:%d/%m/%Y}."
            )
        raise HTTPException(status_code=400, detail="Une donnée du concert est encore utilisée ailleurs.")


def _set_concert(concert: Concert, data: ConcertCreate) -> Concert:
    concert.artist_id = data.artist_id
    concert.comments = data.comments
    concert.setlist = data.setlist
    concert.i_played = data.i_played
    return concert


def create(db: Session, event: EventCreate, user_id: int) -> Event:
    attendees = _load_attendees(db, event, user_id)
    new_event = Event(
        name=event.name,
        event_date=event.event_date,
        comments=event.comments,
        venue_id=event.venue_id,
        festival_id=event.festival_id,
        user_id=user_id,
        attendees=attendees,
        concerts=[_set_concert(Concert(), c) for c in event.concerts],
    )
    db.add(new_event)
    _commit(db, event.event_date)
    return get(db, new_event.id)


def update(db: Session, event_id: int, event: EventCreate, user: User) -> Event:
    updated_event = get_editable(db, event_id, user)
    if event.version is not None and event.version != version_of(updated_event):
        raise HTTPException(status_code=412, detail="Ce concert a été modifié ailleurs entre-temps.")
    # An event without an owner can only be edited by an admin, who then adds their own people.
    owner_id = user.id if updated_event.user_id is None else updated_event.user_id
    attendees = _load_attendees(db, event, owner_id, updated_event.attendees)

    updated_event.name = event.name
    updated_event.event_date = event.event_date
    updated_event.comments = event.comments
    updated_event.venue_id = event.venue_id
    updated_event.festival_id = event.festival_id
    updated_event.attendees = attendees

    # Only this event's own concerts are reused: an id from another event gives a new concert.
    existing = {c.id: c for c in updated_event.concerts}
    updated_event.concerts = [
        _set_concert(existing.pop(c.id, None) or Concert(), c) for c in event.concerts
    ]
    _commit(db, event.event_date)
    return get(db, event_id)


def delete(db: Session, event_id: int, user: User) -> dict:
    event = get_editable(db, event_id, user)
    files = media_crud.tokens(event)
    try:
        db.delete(event)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Le concert {event_id} est encore utilisé ailleurs.")
    media_files.remove(files)
    return {"message": f"Concert {event_id} supprimé."}
