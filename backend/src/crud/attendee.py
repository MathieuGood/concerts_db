from typing import Optional
from crud.names import reject_duplicate, renamed
from models.attendee import Attendee
from fastapi import HTTPException
from schemas.attendee import AttendeeCreate
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def full_name(attendee: Attendee | AttendeeCreate) -> str:
    return f"{attendee.firstname} {attendee.lastname or ''}".strip()


def _reject_duplicate(
    db: Session, attendee: AttendeeCreate, user_id: int, current: Attendee | None = None
) -> None:
    reject_duplicate(
        db,
        (Attendee.firstname, Attendee.lastname, Attendee.user_id),
        (attendee.firstname, attendee.lastname, user_id),
        f"« {full_name(attendee)} » existe déjà.",
        current,
    )


def get(db: Session, attendee_id: int, user_id: Optional[int] = None):
    q = db.query(Attendee).filter(Attendee.id == attendee_id)
    if user_id is not None:
        q = q.filter(Attendee.user_id == user_id)
    attendee = q.first()
    if not attendee:
        raise HTTPException(
            status_code=404, detail=f"Personne {attendee_id} introuvable."
        )
    return attendee


def get_all(db: Session, user_id: Optional[int] = None):
    q = db.query(Attendee)
    if user_id is not None:
        q = q.filter(Attendee.user_id == user_id)
    return q.all()


def create(db: Session, attendee: AttendeeCreate, user_id: int) -> Attendee:
    _reject_duplicate(db, attendee, user_id)
    try:
        new_attendee = Attendee(
            firstname=attendee.firstname, lastname=attendee.lastname, user_id=user_id
        )
        db.add(new_attendee)
        db.commit()
        db.refresh(new_attendee)
        return new_attendee
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"« {full_name(attendee)} » existe déjà.",
        )


def update(db: Session, attendee_id: int, attendee: AttendeeCreate, user_id: int) -> Attendee:
    updated_attendee = get(db, attendee_id, user_id)
    _reject_duplicate(db, attendee, user_id, updated_attendee)
    try:
        updated_attendee.firstname = renamed(updated_attendee.firstname, attendee.firstname)
        updated_attendee.lastname = renamed(updated_attendee.lastname, attendee.lastname)
        db.commit()
        db.refresh(updated_attendee)
        return updated_attendee
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"« {full_name(attendee)} » existe déjà.",
        )


def delete(db: Session, attendee_id: int, user_id: int) -> dict[str, str]:
    deleted_attendee: Attendee = (
        db.query(Attendee).filter(Attendee.id == attendee_id, Attendee.user_id == user_id).first()
    )
    if not deleted_attendee:
        raise HTTPException(status_code=404, detail=f"Personne {attendee_id} introuvable.")

    if deleted_attendee.events:
        raise HTTPException(
            status_code=400,
            detail=f"« {full_name(deleted_attendee)} » figure encore dans des concerts.",
        )
    try:
        db.delete(deleted_attendee)
        db.commit()
        return {
            "message": f"« {full_name(deleted_attendee)} » supprimé."
        }
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"« {full_name(deleted_attendee)} » est encore utilisé.",
        )
