import hashlib
import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from models.api_key import ApiKey, ApiLog, _now
from schemas.api_key import ApiKeyCreate

PREFIX = "cdb_"
# Each scope includes the previous ones.
SCOPES = ("read", "write", "delete")


def _hash(key: str) -> str:
    # A fast hash is enough: the key is 256 random bits, not a password.
    return hashlib.sha256(key.encode()).hexdigest()


def get_all(db: Session, user_id: int) -> list[ApiKey]:
    return db.query(ApiKey).filter(ApiKey.user_id == user_id).order_by(ApiKey.id).all()


def create(db: Session, data: ApiKeyCreate, user_id: int) -> tuple[ApiKey, str]:
    """Return the row and the key itself, which cannot be read again later."""
    key = PREFIX + secrets.token_urlsafe(32)
    row = ApiKey(name=data.name, scope=data.scope, key_hash=_hash(key), user_id=user_id)
    db.add(row)
    db.commit()
    return row, key


def delete(db: Session, key_id: int, user_id: int) -> None:
    row = db.query(ApiKey).filter(ApiKey.id == key_id, ApiKey.user_id == user_id).first()
    if not row:
        raise HTTPException(status_code=404, detail=f"Clé API {key_id} introuvable.")
    db.delete(row)
    db.commit()


def authenticate(db: Session, key: str, scope: str) -> ApiKey:
    row = db.query(ApiKey).filter(ApiKey.key_hash == _hash(key)).first()
    if not row:
        raise HTTPException(status_code=401, detail="Clé API invalide ou révoquée.")
    if SCOPES.index(row.scope) < SCOPES.index(scope):
        raise HTTPException(
            status_code=403, detail=f"Cette clé a le droit « {row.scope} », il faut « {scope} »."
        )
    now = _now()
    if row.last_used_at is None or now - row.last_used_at > timedelta(hours=1):
        row.last_used_at = now
        db.commit()
    return row


def get_log(db: Session, user_id: int, limit: int) -> list[ApiLog]:
    return db.query(ApiLog).filter(ApiLog.user_id == user_id).order_by(ApiLog.id.desc()).limit(limit).all()
