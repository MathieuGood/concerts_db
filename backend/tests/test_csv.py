import csv
import io
import os
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import event as sa_event, text

import dev_seed
from csv_transfer import HEADERS, export_events, import_events
from database.database import engine
from models.artist import Artist
from models.attendee import Attendee
from models.base import Base
from models.city import City
from models.concert import Concert
from models.country import Country
from models.event import Event
from models.festival import Festival
from models.user import User
from models.venue import Venue
from scripts.backup_db import backup_db

SRC = Path(__file__).parents[1] / "src"
WEB = "event_date,event_name,venue,city,country,festival,artists,concert_comments,setlist,attendees,event_comments"
SCRIPT = "event_date,venue,city,country,artists,i_played,attendees,festival,festival_year,comments"
TABLES = (Country, City, Venue, Artist, Festival, Attendee, Event, Concert)


def _csv(header, *rows):
    out = io.StringIO()
    csv.writer(out).writerows([header.split(","), *rows])
    return out.getvalue()


def _counts(db):
    return [db.query(model).count() for model in TABLES]


def _upload(client, content, dry_run, status=200):
    content = content if isinstance(content, bytes) else content.encode()
    return client.call(
        "POST", f"/transfer/import?dry_run={str(dry_run).lower()}", status, files={"file": ("c.csv", content)}
    )


def _snapshot(db):
    return [
        (
            e.event_date, e.name, e.venue.name, e.comments,
            e.festival and (e.festival.name, e.festival.year),
            [(c.artist.name, c.comments, c.setlist, c.i_played) for c in e.concerts],
            sorted((a.firstname, a.lastname or "") for a in e.attendees),
        )
        for e in db.query(Event).order_by(Event.event_date)
    ]


def _script(name, *args):
    return subprocess.run(
        [sys.executable, SRC / "scripts" / name, *args], capture_output=True, env=dict(os.environ)
    )


def test_round_trip(db, admin):
    venue = Venue(name="Bar; \"Le, Coin\"", city=City(name="Aÿ", country=Country(name="France")))
    artists = [Artist(name=n) for n in ("A;B", "AC\\DC", "C|D", "MxPx")]
    first, second = (Festival(name="Fest", year=y) for y in (2006, None))
    people = [
        Attendee(firstname=f, lastname=n, user_id=admin.id)
        for f, n in (("Jean Paul", "Dupont"), ("Ann", None), ("Bo;b", "de la Tour\\"), ("Zoé", ""))
    ]
    db.add_all([
        Event(
            event_date=date(2006, 5, 18), name="N;a|me", comments=" line 1\nline 2;|\\ ", venue=venue,
            festival=first, user_id=admin.id, attendees=people,
            concerts=[
                Concert(artist=artists[0], comments="a;b\nc|d\\", setlist="one;1\n\ntwo|2\\\n", i_played=True),
                Concert(artist=artists[1], comments="", setlist=None, i_played=False),
                Concert(artist=artists[2], comments="\\;", setlist="x", i_played=True),
            ],
        ),
        Event(
            event_date=date(2007, 5, 18), comments="", venue=venue, festival=second, user_id=admin.id,
            concerts=[
                Concert(artist=artists[3], comments="", i_played=False),
                Concert(artist=artists[3], comments="acoustic", i_played=True),
            ],
        ),
    ])
    db.commit()
    before, exported = _snapshot(db), export_events(db)
    assert "None" not in exported
    assert set(WEB.split(",")) | {"festival_year", "i_played"} == set(HEADERS)

    for table in reversed(Base.metadata.sorted_tables):
        if table.name != "users":
            db.execute(table.delete())
    db.commit()
    db.expunge_all()

    report = import_events(db, exported, admin.id)
    assert (report["imported"], report["errors"]) == (2, 0)
    assert _snapshot(db) == before
    assert export_events(db) == exported
    assert import_events(db, exported, admin.id)["skipped"] == 2


def test_old_web_layout(db, admin):
    text_ = _csv(
        WEB,
        ["2006-01-01", "Name", "V", "C", "F", "Fest", "AC\\DC;B", ";loud; really", "x|y;", "Ann;Bob Lee", "note"],
        ["2006-01-02", "", "V", "C", "F", "", "AC\\DC", "great; loud", "", "", ""],
    )
    assert import_events(db, text_, admin.id)["imported"] == 2
    first, second = db.query(Event).order_by(Event.event_date)
    assert [(c.artist.name, c.comments, c.setlist) for c in first.concerts] == [
        ("AC\\DC", "", "x\ny"), ("B", "loud;really", None),
    ]
    assert (first.name, first.comments, first.festival.name) == ("Name", "note", "Fest")
    assert second.concerts[0].comments == "great;loud"


def test_old_script_layout(db, admin):
    text_ = _csv(SCRIPT, ["2006-06-23", "V", "C", "F", "V.90;Opeth", "v.90", "Romain", "Hellfest", "2006", "note"])
    assert import_events(db, text_, admin.id)["imported"] == 1
    event = db.query(Event).one()
    assert [c.i_played for c in event.concerts] == [True, False]
    assert (event.festival.year, event.comments, event.user_id) == (2006, "note", admin.id)


def test_minimal_columns(db, admin):
    text_ = _csv("event_date,venue,city,country", ["2006-06-23", "V", "C", "F"])
    assert import_events(db, text_, admin.id)["imported"] == 1


def test_festival_year(db, admin):
    db.add_all([Festival(name="Hellfest", year=2006), Festival(name="Hellfest", year=2007)])
    db.commit()
    years = "event_date,venue,city,country,festival,festival_year"
    report = import_events(db, _csv(
        years,
        ["2008-01-01", "V", "C", "F", "hellfest", "2007"],
        ["2008-01-02", "V", "C", "F", "hellfest", "2008"],
        ["2008-01-03", "V", "C", "F", "hellfest", "soon"],
        ["2008-01-04", "V", "C", "F", "hellfest", "9" * 23],
    ), admin.id)
    assert [r["status"] for r in report["rows"]] == ["import", "import", "error", "error"]
    # Layout without years: the edition of that year, not a new festival
    import_events(db, _csv(WEB, ["2007-02-01", "", "V", "C", "F", "HELLFEST", "", "", "", "", ""]), admin.id)
    found = [e.festival.year for e in db.query(Event).order_by(Event.event_date)]
    assert found == [2007, 2007, 2008]


def test_events_without_owner_are_not_duplicated(db, admin):
    content = _csv(WEB, ["2006-01-01", "", "V", "C", "F", *[""] * 6])
    import_events(db, content, admin.id)
    db.execute(text("UPDATE events SET user_id = NULL"))
    db.commit()
    assert import_events(db, content, admin.id)["skipped"] == 1


def test_nameless_city_is_restored_from_an_export(db, admin, alice):
    db.add(Event(
        event_date=date(2020, 1, 1), comments="", user_id=admin.id,
        venue=Venue(name="Home", city=City(name="", country=Country(name=""))),
    ))
    db.commit()
    exported = export_events(db)
    for model in (Event, Venue, City, Country):
        db.query(model).delete()
    db.commit()
    assert import_events(db, exported, admin.id)["imported"] == 1
    assert export_events(db) == exported


def test_attendees_match_on_full_name(db, admin, alice):
    db.add_all([
        Attendee(firstname="Jean Paul", lastname="Dupont", user_id=admin.id),
        Attendee(firstname="Ann", lastname=None, user_id=admin.id),
        Attendee(firstname="Zoé", lastname="X", user_id=alice.id),
    ])
    db.commit()
    names = "jean paul DUPONT;Jean Paul Dupont;Ann;ZOÉ X"
    import_events(db, _csv(WEB, ["2006-01-01", "", "V", "C", "F", "", "", "", "", names, ""]), admin.id)
    assert len(db.query(Event).one().attendees) == 3
    assert db.query(Attendee).filter(Attendee.user_id == admin.id).count() == 3


def test_names_match_ignoring_case_without_wildcards(db, admin):
    row = ["", "", "", "", ""]
    import_events(db, _csv(
        WEB,
        ["2006-01-01", "", "École_1", "Éze", "Égypte", "", "Émile;100%", *row[:4]],
        ["2006-01-02", "", "éCOLE_1", "éZE", "éGYPTE", "", "éMILE;100 hommes", *row[:4]],
        ["2006-01-03", "", "École%", "Éze", "Égypte", "", "", *row[:4]],
    ), admin.id)
    assert _counts(db)[:4] == [1, 1, 2, 3]


def test_dry_run_reports_like_the_import_and_writes_nothing(db, admin):
    empty = [""] * 6
    content = "\ufeff" + _csv(
        WEB,
        ["2006-01-01", "", "V", "C", "F", *empty],
        ["2006-01-01", "", "v", "c", "f", *empty],
        ["18/05/2006", "", "V", "C", "F", *empty],
        ["2006-01-02", "", "V", "", "F", *empty],
        ["2006-01-02", "", "V", "C", "", *empty],
        ["", "", "V", "C", "F", *empty],
    )
    dry = _upload(admin, content, True)
    assert _counts(db) == [0] * len(TABLES)
    assert [r["status"] for r in dry["rows"]] == ["import", "skip"] + ["error"] * 4
    assert dry["rows"][1]["reason"] == "Doublon de la ligne 2"
    assert "18/05/2006" in dry["rows"][2]["reason"]
    assert dry["rows"][3]["reason"] == "Colonnes vides : city"

    real = _upload(admin, content, False)
    assert real == dry | {"dry_run": False}
    assert db.query(Event).one().user_id == admin.id
    assert _upload(admin, content, True)["rows"][0]["reason"] == "Déjà présent"


def test_failing_row_leaves_nothing_behind(db, admin):
    # Same constraint as the oldest databases: one festival per name, whatever the year.
    db.execute(text("CREATE UNIQUE INDEX old_festival_uc ON festivals (name)"))
    db.add(Festival(name="Fest", year=2006))
    db.commit()
    try:
        report = import_events(db, _csv(
            SCRIPT,
            ["2007-01-01", "New venue", "New city", "New country", "New artist", "", "Ann", "Fest", "2007", ""],
            ["2007-01-02", "New venue", "New city", "New country", "New artist", "", "Ann", "", "", ""],
        ), admin.id)
        assert [r["status"] for r in report["rows"]] == ["error", "import"]
        assert "festivals.name" in report["rows"][0]["reason"]
        assert _counts(db) == [1] * len(TABLES)
    finally:
        db.execute(text("DROP INDEX old_festival_uc"))
        db.commit()


def test_not_a_concerts_csv(admin):
    assert "colonnes manquantes" in _upload(admin, "a,b\n1,2\n", True, 400)
    _upload(admin, "", True, 400)


def test_import_does_not_query_per_row(db, admin):
    rows = [[f"2006-01-{d:02}", "", "V", "C", "F", "Fest", "A;B", "", "", "Ann", ""] for d in range(1, 29)]
    import_events(db, _csv(WEB, *rows), admin.id)
    selects = []
    listener = lambda *args: selects.append(args[2]) if args[2].startswith("SELECT") else None
    sa_event.listen(engine, "before_cursor_execute", listener)
    try:
        rows = [[r[0].replace("2006", "2007"), *r[1:]] for r in rows]
        assert import_events(db, _csv(WEB, *rows), admin.id)["imported"] == 28
    finally:
        sa_event.remove(engine, "before_cursor_execute", listener)
    assert len(selects) < 15


def test_scripts(db, admin, alice, tmp_path):
    path = tmp_path / "c.csv"
    path.write_text(_csv(SCRIPT, ["2006-06-23", "V", "C", "F", "Opeth", "", "Ann", "", "", "note"]))
    assert b"Imported: 1" in _script("import_csv.py", "--file", path).stdout
    assert b"Imported: 1" in _script("import_csv.py", "--file", path, "--user-email", "ALICE@example.com").stdout
    assert b"Skipped: 1" in _script("import_csv.py", "--file", path).stdout
    owners = [{x.user_id for x in db.query(m)} for m in (Event, Attendee)]
    assert owners == [{admin.id, alice.id}] * 2

    exported = _script("export_csv.py").stdout.decode()
    assert exported == export_events(db)
    assert exported.startswith("event_date,")

    db.get(User, alice.id).is_admin = True
    db.commit()
    failed = _script("import_csv.py", "--file", path)
    assert failed.returncode != 0 and b"--user-email" in failed.stderr
    assert _script("import_csv.py", "--file", path, "--user-email", "nobody@x.fr").returncode != 0


@pytest.mark.parametrize("header", [WEB, SCRIPT, ",".join(HEADERS)])
def test_dev_seed(db, admin, alice, payload, tmp_path, monkeypatch, header):
    alice.post("/event/", payload)
    # Tables of the removed photo model still exist in old databases
    db.execute(text("CREATE TABLE photos (id INTEGER PRIMARY KEY, concert_id INTEGER REFERENCES concerts (id))"))
    db.execute(text("INSERT INTO photos SELECT 1, id FROM concerts"))
    db.commit()
    try:
        values = {"event_date": "2006-06-23", "venue": "V", "city": "C", "country": "F", "artists": "Opeth"}
        (tmp_path / "c.csv").write_text(_csv(header, [values.get(c, "") for c in header.split(",")]))
        monkeypatch.setenv("DEV", "true")
        monkeypatch.setattr(dev_seed, "DATASET_DIR", tmp_path)
        dev_seed.seed_if_requested()
        db.expire_all()
        assert db.query(Event).one().user_id == db.query(User).one().id
        assert db.execute(text("PRAGMA foreign_keys")).scalar() == 1
    finally:
        db.rollback()
        db.execute(text("DROP TABLE photos"))
        db.commit()


def test_backup(db, admin, tmp_path):
    first, second = backup_db(tmp_path / "b"), backup_db(tmp_path / "b")
    assert sorted((tmp_path / "b").iterdir()) == [first, second]
    with sqlite3.connect(first) as copy:
        assert copy.execute("SELECT email FROM users").fetchall() == [("admin@example.com",)]
    printed = _script("backup_db.py", "--dir", tmp_path / "c").stdout.decode().strip()
    assert Path(printed).is_file()
