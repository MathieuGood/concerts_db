"""
Import concerts from a CSV file into the database (accepted layouts: see csv_transfer.py).

Usage (on VPS):
    docker exec concerts_db-backend-1 uv run python src/scripts/import_csv.py
    docker exec concerts_db-backend-1 uv run python src/scripts/import_csv.py --file /data/hellfest_2006.csv
    docker exec concerts_db-backend-1 uv run python src/scripts/import_csv.py --user-email someone@example.com

The default CSV is volume-mounted at /data/concerts_import.csv inside the container.
Events belong to --user-email, or to the admin if there is only one.
Events this user already has (same date + venue) are skipped safely.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.orm import Session

from crud.user import get_by_email
from csv_transfer import decode, import_events
from database.database import SessionLocal
from models.user import User

DEFAULT_CSV_PATH = Path("/data/concerts_import.csv")


def find_owner(db: Session, email: str | None) -> User:
    if email:
        user = get_by_email(db, email)
        if not user:
            sys.exit(f"ERROR: no user with email '{email}'")
        return user
    admins = db.query(User).filter(User.is_admin).all()
    if len(admins) != 1:
        sys.exit(f"ERROR: {len(admins)} admin accounts found, choose the owner with --user-email")
    return admins[0]


def import_csv(csv_path: Path = DEFAULT_CSV_PATH, user_email: str | None = None) -> None:
    if not csv_path.exists():
        sys.exit(f"ERROR: CSV not found at {csv_path}")

    with SessionLocal() as db:
        owner = find_owner(db, user_email)
        try:
            report = import_events(db, decode(csv_path.read_bytes()), owner.id)
        except ValueError as e:
            sys.exit(f"ERROR: {csv_path}: {e}")

    labels = {"import": "OK   ", "skip": "SKIP ", "error": "ERROR"}
    for row in report["rows"]:
        detail = row.get("reason") or row["artists"]
        print(f"{labels[row['status']]} {row['event_date']} @ {row['venue']} — {detail}")
    print(f"\n{'='*50}")
    print(f"Imported: {report['imported']} | Skipped: {report['skipped']} | Errors: {report['errors']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=Path, default=DEFAULT_CSV_PATH, help="Path to CSV file inside the container")
    parser.add_argument("--user-email", help="Owner of the imported events (default: the only admin)")
    args = parser.parse_args()
    import_csv(args.file, args.user_email)
