from crud import city as city_crud
from crud.names import reject_duplicate, renamed
from models.venue import Venue
from models.city import City
from fastapi import HTTPException
from schemas.position import apply
from schemas.venue import VenueCreate
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload


def get(db: Session, venue_id: int):
    venue = (
        db.query(Venue)
        .options(joinedload(Venue.city).joinedload(City.country))
        .filter(Venue.id == venue_id)
        .first()
    )
    if not venue:
        raise HTTPException(status_code=404, detail=f"Salle {venue_id} introuvable.")
    return venue


def get_all(db: Session):
    return db.query(Venue).options(joinedload(Venue.city).joinedload(City.country)).all()


def _validate(db: Session, venue: VenueCreate, current: Venue | None = None) -> None:
    city_crud.get(db, venue.city_id)
    reject_duplicate(
        db,
        (Venue.name, Venue.city_id),
        (venue.name, venue.city_id),
        f"La salle « {venue.name} » existe déjà dans cette ville.",
        current,
    )


def _apply_place(row: Venue, venue: VenueCreate) -> None:
    apply(row, venue, "address", "latitude", "longitude")
    row.address = (row.address or "").strip() or None


def create(db: Session, venue: VenueCreate) -> Venue:
    _validate(db, venue)
    try:
        new_venue = Venue(name=venue.name, city_id=venue.city_id)
        _apply_place(new_venue, venue)
        db.add(new_venue)
        db.commit()
        return get(db, new_venue.id)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400, detail=f"La salle « {venue.name} » existe déjà dans cette ville."
        )


def update(db: Session, venue_id: int, venue: VenueCreate) -> Venue:
    updated_venue = get(db, venue_id)
    _validate(db, venue, updated_venue)
    try:
        updated_venue.name = renamed(updated_venue.name, venue.name)
        updated_venue.city_id = venue.city_id
        _apply_place(updated_venue, venue)
        db.commit()
        return get(db, venue_id)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400, detail=f"La salle « {venue.name} » existe déjà dans cette ville."
        )


def delete(db: Session, venue_id: int):
    deleted_venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if not deleted_venue:
        raise HTTPException(status_code=404, detail=f"Salle {venue_id} introuvable.")
    if deleted_venue.events:
        raise HTTPException(
            status_code=400,
            detail=f"La salle « {deleted_venue.name} » est encore liée à des concerts.",
        )
    try:
        db.delete(deleted_venue)
        db.commit()
        return {"message": f"Salle « {deleted_venue.name} » supprimée."}
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400, detail=f"La salle « {deleted_venue.name} » est encore utilisée."
        )
