"""
Export every event to CSV on stdout (format: see csv_transfer.py). SQL_ECHO must stay off.

Usage (run from repo root on VPS):
    docker exec concerts_db-backend-1 uv run python src/scripts/export_csv.py > backups/concerts_$(date +%Y%m%d).csv

The CSV does not say who owns an event. For a full backup, use backup_db.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from csv_transfer import export_events
from database.database import SessionLocal


def export_csv() -> None:
    with SessionLocal() as db:
        content = export_events(db)
    sys.stdout.reconfigure(encoding="utf-8", newline="")
    sys.stdout.write(content)


if __name__ == "__main__":
    export_csv()
