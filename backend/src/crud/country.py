from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from crud.names import reject_duplicate, renamed
from models.country import Country
from schemas.country import CountryCreate


def get(db: Session, country_id: int) -> Country:
    country = db.query(Country).filter(Country.id == country_id).first()
    if not country:
        raise HTTPException(status_code=404, detail=f"Pays {country_id} introuvable.")
    return country


def get_all(db: Session) -> list[Country]:
    return db.query(Country).order_by(Country.name).all()


def _reject_duplicate(db: Session, country: CountryCreate, current: Country | None = None) -> None:
    reject_duplicate(
        db, (Country.name,), (country.name,), f"Le pays « {country.name} » existe déjà.", current
    )


def create(db: Session, country: CountryCreate) -> Country:
    _reject_duplicate(db, country)
    try:
        new_country = Country(name=country.name)
        db.add(new_country)
        db.commit()
        db.refresh(new_country)
        return new_country
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Le pays « {country.name} » existe déjà.")


def update(db: Session, country_id: int, country: CountryCreate) -> Country:
    updated = get(db, country_id)
    _reject_duplicate(db, country, updated)
    try:
        updated.name = renamed(updated.name, country.name)
        db.commit()
        db.refresh(updated)
        return updated
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Le pays « {country.name} » existe déjà.")


def delete(db: Session, country_id: int) -> dict:
    country = db.query(Country).filter(Country.id == country_id).first()
    if not country:
        raise HTTPException(status_code=404, detail=f"Pays {country_id} introuvable.")
    if country.cities or country.artists:
        raise HTTPException(
            status_code=400,
            detail=f"Le pays « {country.name} » a encore des villes ou des artistes.",
        )
    try:
        db.delete(country)
        db.commit()
        return {"message": f"Pays « {country.name} » supprimé."}
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Le pays « {country.name} » est encore utilisé.")
