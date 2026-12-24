"""
CSV export and import, shared by the web routes, the scripts and the dev seed.

One row per event. `artists`, `concert_comments`, `setlist` (one entry per concert), `i_played`
(names of the played artists) and `attendees` are lists separated by ";". Setlist lines are
separated by "|". Inside a list, a backslash escapes these separators and itself; it also escapes
the spaces of a multi-word firstname, so that "Jean\\ Paul Dupont" keeps its firstname.

Older layouts are still accepted (no escaping, `comments` instead of `event_comments`).
"""
import csv
import io
import re
from collections.abc import Callable
from datetime import date

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from crud.names import name_key
from models.artist import Artist
from models.attendee import Attendee
from models.city import City
from models.concert import Concert
from models.country import Country
from models.event import Event
from models.festival import Festival
from models.user import User  # noqa: F401 — needed for SQLAlchemy FK resolution
from models.venue import Venue
from schemas.festival import MAX_YEAR, MIN_YEAR

HEADERS = [
    "event_date", "event_name", "venue", "city", "country",
    "festival", "artists", "concert_comments", "setlist",
    "attendees", "event_comments", "festival_year", "i_played",
]

# ── Lists inside a cell ───────────────────────────────────────────────────────

def _escape(value: str, separators: str = ";") -> str:
    return re.sub(f"([\\\\{separators}])", r"\\\1", value)


def _unescape(value: str) -> str:
    return re.sub(r"\\([\\;| ])", r"\1", value)


def _split(cell: str, separator: str) -> list[str]:
    """Split on unescaped separators. The parts are still escaped."""
    parts, escaped = [""], False
    for char in cell:
        if char == separator and not escaped:
            parts.append("")
        else:
            parts[-1] += char
        escaped = char == "\\" and not escaped
    return parts


def _split_per_concert(cell: str, count: int) -> list[str]:
    """Exactly `count` parts. Surplus text (unescaped ";" in an old file) stays with the last concert."""
    parts = _split(cell, ";")
    while len(parts) > count and not parts[-1].strip():
        parts.pop()
    if len(parts) > count > 0:
        parts[count - 1:] = [";".join(parts[count - 1:])]
    return parts + [""] * (count - len(parts))

# ── Export ────────────────────────────────────────────────────────────────────

def _played_cell(concerts: list[Concert]) -> str:
    played = [_escape(c.artist.name.strip()) if c.i_played else "" for c in concerts]
    flags: dict[str, set[bool]] = {}
    for concert in concerts:
        flags.setdefault(name_key(concert.artist.name), set()).add(bool(concert.i_played))
    if any(len(values) > 1 for values in flags.values()):
        return ";".join(played)  # same artist twice, played once: keep the positions
    return ";".join(name for name in played if name)


def _attendee_cell(attendee: Attendee) -> str:
    firstname = _escape(attendee.firstname.strip(), "; ")
    return f"{firstname} {_escape((attendee.lastname or '').strip())}".strip()


def _event_row(event: Event) -> list:
    festival = event.festival
    return [
        event.event_date,
        event.name or "",
        event.venue.name,
        event.venue.city.name,
        event.venue.city.country.name,
        festival.name if festival else "",
        ";".join(_escape(c.artist.name.strip()) for c in event.concerts),
        ";".join(_escape(c.comments or "") for c in event.concerts),
        ";".join(
            "|".join(_escape(line, ";|") for line in (c.setlist or "").split("\n"))
            for c in event.concerts
        ),
        ";".join(sorted((_attendee_cell(a) for a in event.attendees), key=lambda n: (name_key(n), n))),
        event.comments or "",
        festival.year if festival and festival.year is not None else "",
        _played_cell(event.concerts),
    ]


def export_events(db: Session, user_id: int | None = None) -> str:
    """CSV of one user's events, or of everybody's."""
    query = db.query(Event).options(
        joinedload(Event.venue).joinedload(Venue.city).joinedload(City.country),
        joinedload(Event.festival),
        selectinload(Event.concerts).joinedload(Concert.artist),
        selectinload(Event.attendees),
    )
    if user_id is not None:
        query = query.filter(Event.user_id == user_id)

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(HEADERS)
    writer.writerows(_event_row(event) for event in query.order_by(Event.event_date, Event.id))
    return out.getvalue()

# ── Import ────────────────────────────────────────────────────────────────────

def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _parse(text: str) -> list[dict[str, str]]:
    """Rows as {column: cell}. Raises ValueError if this is not a concerts CSV."""
    reader = csv.DictReader(io.StringIO(text, newline=""), restval="")
    try:
        columns = set(reader.fieldnames or [])
        rows = [{k: v for k, v in row.items() if k is not None} for row in reader]
    except csv.Error as e:
        raise ValueError(f"CSV illisible : {e}")
    missing = {"event_date", "venue"} - columns
    if missing:
        raise ValueError(f"Ce fichier n'est pas un export de concerts : colonnes manquantes : {', '.join(sorted(missing))}")

    if not ({"concert_comments", "event_comments"} & columns and {"festival_year", "i_played"} & columns):
        # Older layout, written without escaping: backslashes are plain text and blanks are noise.
        for row in rows:
            for column in ("artists", "concert_comments", "setlist", "attendees", "i_played"):
                row[column] = row.get(column, "").replace("\\", "\\\\").strip()
            for column in ("concert_comments", "setlist"):
                row[column] = ";".join(part.strip() for part in row[column].split(";"))
            row["event_comments"] = (row.get("event_comments") or row.get("comments") or "").strip()
    return rows


class _Index:
    """Rows of a table by name (and scope): exact match first, then ignoring case."""

    def __init__(self):
        self._exact, self._folded = {}, {}

    def add(self, row, name: str, *scope) -> None:
        self._exact.setdefault((name, *scope), row)
        self._folded.setdefault((name_key(name), *scope), row)

    def find(self, name: str, *scope):
        return self._exact.get((name, *scope)) or self._folded.get((name_key(name), *scope))


class _Importer:
    """Imports rows for one owner. Existing rows are loaded once, not looked up for each CSV row."""

    def __init__(self, db: Session, user_id: int):
        self.db, self.user_id = db, user_id
        self.lines: dict[tuple, int] = {}  # event key → line of this file it came from
        self.load()

    def load(self) -> None:
        self.created = False
        self.countries, self.cities, self.venues = _Index(), _Index(), _Index()
        self.artists, self.attendees = _Index(), _Index()
        self.festivals: list[Festival] = []
        for country in self._all(Country):
            self.countries.add(country, country.name)
        for city in self._all(City):
            self.cities.add(city, city.name, city.country_id)
        for venue in self._all(Venue):
            self.venues.add(venue, venue.name, venue.city_id)
        for artist in self._all(Artist):
            self.artists.add(artist, artist.name)
        self.festivals.extend(self._all(Festival))
        for attendee in self._all(Attendee).filter(Attendee.user_id == self.user_id):
            self._index_attendee(attendee)
        # Events without an owner (older imports) count too, or importing the same file again would duplicate them.
        mine = or_(Event.user_id == self.user_id, Event.user_id.is_(None))
        self.events = {
            (row.event_date, row.venue_id) for row in self.db.query(Event.event_date, Event.venue_id).filter(mine)
        }

    def _all(self, model):
        return self.db.query(model).order_by(model.id)

    def _index_attendee(self, attendee: Attendee) -> None:
        firstname, lastname = attendee.firstname.strip(), (attendee.lastname or "").strip()
        self.attendees.add(attendee, f"{firstname} {lastname}".strip())
        self.attendees.add(attendee, firstname, lastname)

    def _create(self, row):
        self.created = True
        self.db.add(row)
        self.db.flush()
        return row

    def _named(self, index: _Index, build: Callable, name: str, *scope):
        row = index.find(name, *scope)
        if row is None:
            row = self._create(build())
            index.add(row, name, *scope)
        return row

    def _venue(self, name: str, city_name: str, country_name: str) -> Venue:
        country = self._named(self.countries, lambda: Country(name=country_name), country_name)
        city = self._named(
            self.cities, lambda: City(name=city_name, country_id=country.id), city_name, country.id
        )
        return self._named(self.venues, lambda: Venue(name=name, city_id=city.id), name, city.id)

    def _festival(self, row: dict[str, str], event_date: date) -> Festival | None:
        name = row.get("festival", "").strip()
        if not name:
            return None
        raw_year = row.get("festival_year", "").strip()
        try:
            year = int(raw_year) if raw_year else None
        except ValueError:
            year = 0
        if year is not None and not MIN_YEAR <= year <= MAX_YEAR:
            raise ValueError(f"festival_year invalide : « {raw_year} »")

        same_name = [f for f in self.festivals if name_key(f.name) == name_key(name)]
        same_name.sort(key=lambda f: f.name != name)  # exact spelling first
        candidates = [f for f in same_name if f.year == year]
        if not candidates and "festival_year" not in row:
            # The layout does not know about years: any edition beats creating a new festival.
            candidates = [f for f in same_name if f.year == event_date.year] or same_name
        if candidates:
            return candidates[0]
        festival = self._create(Festival(name=name, year=year))
        self.festivals.append(festival)
        return festival

    def _concerts(self, row: dict[str, str]) -> list[Concert]:
        names = [_unescape(part).strip() for part in _split(row.get("artists", ""), ";")]
        comments = _split_per_concert(row.get("concert_comments", ""), len(names))
        setlists = _split_per_concert(row.get("setlist", ""), len(names))

        played = [name_key(_unescape(part)) for part in _split(row.get("i_played", ""), ";")]
        positional = len(played) == len(names) and all(
            p in ("", name_key(name)) for p, name in zip(played, names)
        )

        concerts = []
        for i, name in enumerate(names):
            if not name:
                continue
            artist = self._named(self.artists, lambda: Artist(name=name), name)
            concerts.append(Concert(
                artist_id=artist.id,
                comments=_unescape(comments[i]),
                setlist="\n".join(_unescape(line) for line in _split(setlists[i], "|")) or None,
                i_played=bool(played[i]) if positional else name_key(name) in played,
            ))
        return concerts

    def _attendees(self, cell: str) -> list[Attendee]:
        attendees = []
        for part in _split(cell, ";"):
            if not part.strip():
                continue
            firstname, *rest = (_unescape(word) for word in _split(part.strip(), " "))
            lastname = " ".join(rest).strip()
            attendee = (
                self.attendees.find(firstname, lastname)
                # The file may not say where the firstname ends: compare the full names.
                or self.attendees.find(f"{firstname} {lastname}".strip())
            )
            if attendee is None:
                attendee = self._create(
                    Attendee(firstname=firstname, lastname=lastname, user_id=self.user_id)
                )
                self._index_attendee(attendee)
            if attendee not in attendees:
                attendees.append(attendee)
        return attendees

    def import_row(self, line: int, row: dict[str, str]) -> str | None:
        """Import a row. Returns the reason if it is skipped, raises ValueError if it is invalid."""
        self.created = False
        cells = {k: row.get(k, "").strip() for k in ("event_date", "venue", "city", "country")}
        # An export has every column, and may hold a nameless city or country that has to be restored as is.
        required = ("event_date", "venue") if row.keys() >= set(HEADERS) else tuple(cells)
        missing = [column for column in required if not cells[column]]
        if missing:
            raise ValueError(f"Colonnes vides : {', '.join(missing)}")
        try:
            event_date = date.fromisoformat(cells["event_date"])
        except ValueError:
            raise ValueError(f"event_date invalide : « {cells['event_date']} » (format attendu : AAAA-MM-JJ)")

        venue = self._venue(cells["venue"], cells["city"], cells["country"])
        key = (event_date, venue.id)
        if key in self.lines:
            return f"Doublon de la ligne {self.lines[key]}"
        if key in self.events:
            return "Déjà présent"

        festival = self._festival(row, event_date)
        self._create(Event(
            event_date=event_date,
            name=row.get("event_name", "").strip() or None,
            comments=row.get("event_comments", ""),
            venue_id=venue.id,
            festival_id=festival.id if festival else None,
            user_id=self.user_id,
            concerts=self._concerts(row),
            attendees=self._attendees(row.get("attendees", "")),
        ))
        self.lines[key] = line
        return None


def _begin_write(db: Session) -> None:
    """Open the SQLite transaction explicitly.

    sqlite3 does not open one before a SAVEPOINT, so releasing the first savepoint would commit it.
    """
    connection = db.connection()
    if connection.dialect.name == "sqlite" and not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")


def import_events(db: Session, text: str, user_id: int, dry_run: bool = False) -> dict:
    """Import a CSV as events of `user_id` and return a report.

    Each row is applied entirely or not at all. A dry run does the same work, then rolls it back.
    Raises ValueError if the file is not a concerts CSV.
    """
    rows = _parse(text)
    _begin_write(db)
    importer = _Importer(db, user_id)
    results = []
    for line, row in enumerate(rows, start=2):
        entry = {
            "row": line,
            "event_date": row["event_date"].strip(),
            "venue": f"{row['venue'].strip()}, {row.get('city', '').strip()}",
            "artists": row.get("artists", "").strip(),
        }
        try:
            with db.begin_nested():
                skipped = importer.import_row(line, row)
            entry |= {"status": "skip", "reason": skipped} if skipped else {"status": "import"}
        except (ValueError, IntegrityError) as e:
            entry |= {"status": "error", "reason": str(e.orig if isinstance(e, IntegrityError) else e)}
            if importer.created:
                importer.load()  # forget what the savepoint rolled back
        results.append(entry)

    if dry_run:
        db.rollback()
    else:
        db.commit()

    def count(status: str) -> int:
        return sum(1 for r in results if r["status"] == status)

    return {
        "dry_run": dry_run,
        "total": len(results),
        "imported": count("import"),
        "skipped": count("skip"),
        "errors": count("error"),
        "rows": results,
    }
