import bcrypt

# bcrypt only uses the first 72 bytes and bcrypt>=5 raises on anything longer.
MAX_PASSWORD_BYTES = 72


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    # Truncated so that long passwords set with an older bcrypt still work.
    return bcrypt.checkpw(plain.encode()[:MAX_PASSWORD_BYTES], hashed.encode())
