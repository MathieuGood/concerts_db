from dotenv import load_dotenv
import os
from pathlib import Path

from sqlalchemy.engine import make_url

load_dotenv()


class Config:
    DATABASE_URI: str = os.getenv("DATABASE_URI")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "change-me-in-production")
    # Next to the database by default, so that both live on the same volume.
    MEDIA_DIR: Path = Path(os.getenv("MEDIA_DIR") or Path(make_url(DATABASE_URI or "sqlite://").database or ".").parent / "media")
    SQL_ECHO: bool = os.getenv("SQL_ECHO", "").lower() == "true"
