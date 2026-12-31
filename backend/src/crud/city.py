from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from crud import country as country_crud
from crud.names import reject_duplicate, renamed
from models.city import City
from schemas.city import CityCreate
from schemas.position import apply


def _with_country(db: Session, city_id: int) -> City:
    return db.query(City).options(joinedload(City.country)).filter(City.id == city_id).first()


def get(db: Session, city_id: int) -> City:
    city = _with_country(db, city_id)
    if not city:
        raise HTTPException(status_code=404, detail=f"Ville {city_id} introuvable.")
    return city


def get_all(db: Session, country_id: int | None = None) -> list[City]:
    q = db.query(City).options(joinedload(City.country))
    if country_id is not None:
        q = q.filter(City.country_id == country_id)
    return q.order_by(City.name).all()


def _validate(db: Session, city: CityCreate, current: City | None = None) -> None:
    country_crud.get(db, city.country_id)
    reject_duplicate(
        db,
        (City.name, City.country_id),
        (city.name, city.country_id),
        f"La ville « {city.name} » existe déjà dans ce pays.",
        current,
    )


def create(db: Session, city: CityCreate) -> City:
    _validate(db, city)
    try:
        new_city = City(name=city.name, country_id=city.country_id)
        apply(new_city, city, "latitude", "longitude")
        db.add(new_city)
        db.commit()
        return _with_country(db, new_city.id)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400, detail=f"La ville « {city.name} » existe déjà dans ce pays."
        )


def update(db: Session, city_id: int, city: CityCreate) -> City:
    updated = get(db, city_id)
    _validate(db, city, updated)
    try:
        updated.name = renamed(updated.name, city.name)
        updated.country_id = city.country_id
        apply(updated, city, "latitude", "longitude")
        db.commit()
        return _with_country(db, updated.id)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400, detail=f"La ville « {city.name} » existe déjà dans ce pays."
        )


def delete(db: Session, city_id: int) -> dict:
    city = db.query(City).filter(City.id == city_id).first()
    if not city:
        raise HTTPException(status_code=404, detail=f"Ville {city_id} introuvable.")
    if city.venues:
        raise HTTPException(
            status_code=400,
            detail=f"La ville « {city.name} » a encore des salles.",
        )
    try:
        db.delete(city)
        db.commit()
        return {"message": f"Ville « {city.name} » supprimée."}
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"La ville « {city.name} » est encore utilisée.")
