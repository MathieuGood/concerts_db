from crud.names import reject_duplicate, renamed
from models.festival import Festival
from fastapi import HTTPException
from schemas.festival import FestivalCreate
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def get(db: Session, festival_id: int):
    festival = db.query(Festival).filter(Festival.id == festival_id).first()
    if not festival:
        raise HTTPException(
            status_code=404, detail=f"Festival {festival_id} introuvable."
        )
    return festival


def get_all(db: Session):
    return db.query(Festival).all()


def _reject_duplicate(db: Session, festival: FestivalCreate, current: Festival | None = None) -> None:
    reject_duplicate(
        db,
        (Festival.name, Festival.year),
        (festival.name, festival.year),
        f"Le festival « {festival.name} » ({festival.year or 'sans année'}) existe déjà.",
        current,
    )


def create(db: Session, festival: FestivalCreate) -> Festival:
    _reject_duplicate(db, festival)
    try:
        new_festival = Festival(name=festival.name, year=festival.year)
        db.add(new_festival)
        db.commit()
        db.refresh(new_festival)
        return new_festival
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400, detail=f"Le festival « {festival.name} » existe déjà."
        )


def update(db: Session, festival_id: int, festival: FestivalCreate) -> Festival:
    updated_festival = get(db, festival_id)
    _reject_duplicate(db, festival, updated_festival)
    try:
        updated_festival.name = renamed(updated_festival.name, festival.name)
        updated_festival.year = festival.year
        db.commit()
        db.refresh(updated_festival)
        return updated_festival
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400, detail=f"Le festival « {festival.name} » existe déjà."
        )


def delete(db: Session, festival_id: int):
    deleted_festival: Festival = (
        db.query(Festival).filter(Festival.id == festival_id).first()
    )
    if not deleted_festival:
        raise HTTPException(status_code=404, detail=f"Festival {festival_id} introuvable.")
    festival_name = deleted_festival.name

    if deleted_festival.events:
        raise HTTPException(
            status_code=400,
            detail=f"Le festival « {festival_name} » est encore lié à des concerts.",
        )

    try:
        db.delete(deleted_festival)
        db.commit()
        return {"message": f"Festival « {festival_name} » supprimé."}
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"Le festival « {festival_name} » est encore lié à des concerts.",
        )
