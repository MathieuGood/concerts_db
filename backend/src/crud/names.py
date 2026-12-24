"""Name comparison shared by the CRUD modules and the CSV import."""
import unicodedata

from fastapi import HTTPException
from sqlalchemy.orm import Session


def name_key(name: str | None) -> str:
    """Case-insensitive comparison key. Done in Python: SQLite's lower() only handles ASCII."""
    return unicodedata.normalize("NFC", (name or "").strip()).casefold()


def _row_key(values) -> tuple:
    return tuple(name_key(v) if isinstance(v, str) else v or "" for v in values)


def reject_duplicate(db: Session, columns: tuple, values: tuple, message: str, current=None) -> None:
    """Raise a 400 if a row already has these values, ignoring case.

    `current` is the row being updated: nothing is checked while its own key stays the same,
    so a row that already has a duplicate can still be edited.
    """
    key = _row_key(values)
    if current is not None and _row_key(getattr(current, c.key) for c in columns) == key:
        return
    if any(_row_key(row) == key for row in db.query(*columns)):
        raise HTTPException(status_code=400, detail=message)


def renamed(old: str | None, new: str) -> str | None:
    """The new name, or the stored one if only surrounding spaces (or null / empty) differ.

    Avoids hitting a unique constraint when editing something else on a legacy row.
    """
    return old if (old or "").strip() == new else new
