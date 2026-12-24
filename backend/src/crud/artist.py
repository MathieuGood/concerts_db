from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from crud import country as country_crud
from crud.names import reject_duplicate, renamed
from models.artist import Artist
from schemas.artist import ArtistCreate


def _validate(db: Session, artist: ArtistCreate, current: Artist | None = None) -> None:
    if artist.country_id is not None:
        country_crud.get(db, artist.country_id)
    reject_duplicate(
        db, (Artist.name,), (artist.name,), f"L'artiste « {artist.name} » existe déjà.", current
    )


def get(db: Session, artist_id: int) -> Artist:
    artist = (
        db.query(Artist)
        .options(joinedload(Artist.country))
        .filter(Artist.id == artist_id)
        .first()
    )
    if not artist:
        raise HTTPException(
            status_code=404, detail=f"Artiste {artist_id} introuvable."
        )
    return artist


def get_all(db: Session) -> list[Artist]:
    return db.query(Artist).options(joinedload(Artist.country)).all()


def create(db: Session, artist: ArtistCreate) -> Artist:
    _validate(db, artist)
    try:
        new_artist = Artist(name=artist.name, country_id=artist.country_id)
        db.add(new_artist)
        db.commit()
        return get(db, new_artist.id)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400, detail=f"L'artiste « {artist.name} » existe déjà."
        )


def update(db: Session, artist_id: int, artist: ArtistCreate) -> Artist:
    updated_artist = get(db, artist_id)
    _validate(db, artist, updated_artist)
    try:
        updated_artist.name = renamed(updated_artist.name, artist.name)
        updated_artist.country_id = artist.country_id
        db.commit()
        return get(db, artist_id)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400, detail=f"L'artiste « {artist.name} » existe déjà."
        )


def delete(db: Session, artist_id: int) -> dict:
    deleted_artist = db.query(Artist).filter(Artist.id == artist_id).first()
    if not deleted_artist:
        raise HTTPException(status_code=404, detail=f"Artiste {artist_id} introuvable.")
    artist_name = deleted_artist.name
    try:
        db.delete(deleted_artist)
        db.commit()
        return {"message": f"Artiste « {artist_name} » supprimé."}
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"L'artiste « {artist_name} » est encore lié à des concerts.",
        )
