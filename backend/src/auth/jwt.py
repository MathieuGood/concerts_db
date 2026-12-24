import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from config import Config
from models.user import User

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_DAYS = 7


def password_fingerprint(user: User) -> str:
    """Changes with the password hash, so a token dies with the password it was issued for."""
    return hmac.new(Config.SECRET_KEY.encode(), user.hashed_password.encode(), hashlib.sha256).hexdigest()[:32]


def create_access_token(user: User) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
    payload = {"sub": str(user.id), "pwd": password_fingerprint(user), "exp": expire}
    return jwt.encode(payload, Config.SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> tuple[int, str]:
    """Return the user id and the password fingerprint; raise JWTError if anything is wrong."""
    payload = jwt.decode(token, Config.SECRET_KEY, algorithms=[ALGORITHM])
    try:
        return int(payload["sub"]), str(payload["pwd"])
    except (KeyError, ValueError):
        raise JWTError("Missing or malformed claim")
