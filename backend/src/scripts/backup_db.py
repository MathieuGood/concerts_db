"""
Copy the SQLite database to a timestamped file, safely even while the app is writing to it.
Prints the path of the copy. Old copies are never deleted.

Usage (on VPS; /data is the ./data volume, so copies land in ~/apps/concerts_db/data/backups):
    docker exec concerts_db-backend-1 uv run python src/scripts/backup_db.py
    docker exec concerts_db-backend-1 uv run python src/scripts/backup_db.py --dir /data/other

Daily backup via cron (add with: crontab -e):
    30 3 * * * docker exec concerts_db-backend-1 uv run python src/scripts/backup_db.py >> /home/ubuntu/apps/concerts_db/backups/backup_db.log 2>&1

To restore: stop the backend, then copy the file back over /data/concerts_db.sqlite.
"""
import argparse
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.engine import make_url

from config import Config

DEFAULT_BACKUP_DIR = Path("/data/backups")


def backup_db(directory: Path = DEFAULT_BACKUP_DIR) -> Path:
    url = make_url(Config.DATABASE_URI)
    if url.get_backend_name() != "sqlite" or not url.database or not Path(url.database).is_file():
        sys.exit(f"ERROR: no SQLite file to back up at {url.database}")
    source = Path(url.database)

    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{source.stem}_{datetime.now():%Y%m%d_%H%M%S_%f}.sqlite"
    # Renamed once complete, so a failed copy never looks like a valid backup.
    partial = target.with_suffix(".partial")
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(partial)) as dst:
        src.backup(dst)
    return partial.rename(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", type=Path, default=DEFAULT_BACKUP_DIR, help="Directory that receives the copy")
    print(backup_db(parser.parse_args().dir))
