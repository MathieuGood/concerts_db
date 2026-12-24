from sqlalchemy.orm import Session
from fastapi import HTTPException
from crud.names import name_key
from models.api_key import ApiKey, ApiLog
from models.attendee import Attendee
from models.event import Event
from models.user import User
from schemas.user import UserCreate
from auth.password import hash_password, verify_password


def get_all(db: Session):
    return db.query(User).order_by(User.created_at).all()


def get_by_email(db: Session, email: str) -> User | None:
    """Case-insensitive; an exact match wins if case variants already exist."""
    matches = [u for u in db.query(User).order_by(User.id) if name_key(u.email) == name_key(email)]
    return next((u for u in matches if u.email == email), matches[0] if matches else None)


def create(db: Session, user_in: UserCreate) -> User:
    if get_by_email(db, user_in.email):
        raise HTTPException(status_code=400, detail=f"Un compte existe déjà pour « {user_in.email} ».")
    user = User(
        email=user_in.email,
        hashed_password=hash_password(user_in.password),
        name=user_in.name,
        is_admin=user_in.is_admin,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = get_by_email(db, email)
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(status_code=401, detail="E-mail ou mot de passe incorrect.")
    return user


def change_password(db: Session, user: User, current_password: str, new_password: str) -> User:
    if not verify_password(current_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Le mot de passe actuel est incorrect.")
    user.hashed_password = hash_password(new_password)
    db.commit()
    db.refresh(user)
    return user


def reset_password(db: Session, user_id: int, new_password: str) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"Utilisateur {user_id} introuvable.")
    user.hashed_password = hash_password(new_password)
    db.commit()
    db.refresh(user)
    return user


def delete(db: Session, user_id: int) -> dict:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"Utilisateur {user_id} introuvable.")
    if db.query(Event).filter(Event.user_id == user_id).count():
        raise HTTPException(status_code=400, detail=f"« {user.email} » a encore des concerts.")
    attendees = db.query(Attendee).filter(Attendee.user_id == user_id)
    if attendees.filter(Attendee.events.any()).count():
        raise HTTPException(
            status_code=400, detail=f"Des personnes ajoutées par « {user.email} » sont encore liées à des concerts."
        )
    # Private to the user: nobody else could see or delete what is left.
    attendees.delete(synchronize_session=False)
    db.query(ApiKey).filter(ApiKey.user_id == user_id).delete(synchronize_session=False)
    db.query(ApiLog).filter(ApiLog.user_id == user_id).delete(synchronize_session=False)
    db.delete(user)
    db.commit()
    return {"message": f"Compte « {user.email} » supprimé."}
