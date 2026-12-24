import hmac
from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError
from sqlalchemy.orm import Session
from database.database import get_db
from models.user import User
from auth.jwt import decode_token, password_fingerprint

bearer = HTTPBearer(auto_error=False)


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if not credentials:
        return None
    try:
        user_id, fingerprint = decode_token(credentials.credentials)
    except JWTError:
        return None
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not hmac.compare_digest(fingerprint.encode(), password_fingerprint(user).encode()):
        return None
    return user


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    user: Optional[User] = Depends(get_optional_user),
) -> User:
    if not user:
        detail = "Session invalide ou expirée." if credentials else "Connexion requise."
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès réservé aux administrateurs.")
    return current_user
