"""Requests that arrive twice or at the same time, and files that cannot be read."""
import sqlite3
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import pypdfium2
import pytest
from PIL import Image
from sqlalchemy.engine import make_url

import media_files
from config import Config
from crud import media as media_crud
from models.attendee import Attendee
from models.event import Event
from test_media import event, fetch, files, no_files, picture, record, send  # noqa: F401
from test_v1 import EVENING, Api


def begin(alice, event, content, name="x"):
    media = alice.post(f"/event/{event['id']}/media", {"filename": name, "size": len(content)})
    alice.call("PUT", f"/media/{media['id']}/content?offset=0", content=content)
    return media


def together(*actions):
    threads = [threading.Thread(target=a) for a in actions]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)


def test_completing_twice_at_once_keeps_the_file(alice, event, monkeypatch):
    media = begin(alice, event, picture())
    both = threading.Barrier(2, timeout=10)
    real = media_files.sha256

    first_done = threading.Event()

    def together_sha256(token):
        # Both requests are past the first check; the second one goes on once the first has ended.
        if both.wait() == 1:
            first_done.wait(10)
        return real(token)

    monkeypatch.setattr(media_files, "sha256", together_sha256)
    answers = []

    def complete():
        answers.append(alice.http.post(f"/media/{media['id']}/complete").status_code)
        first_done.set()

    together(complete, complete)
    assert answers == [200, 200]
    [kept] = alice.get(f"/event/{event['id']}")["media"]
    assert fetch(alice, kept["original_url"]).content == picture()


def test_making_private_twice_at_once_keeps_the_file(alice, event):
    for i in range(10):
        media = send(alice.call, f"/event/{event['id']}", picture(size=(50 + i, 50)))
        hide = lambda: alice.http.patch(f"/media/{media['id']}", json={"is_private": True})  # noqa: E731, B023
        together(hide, hide)
        now = alice.get(f"/media/{media['id']}")
        assert now["is_private"]
        assert [fetch(alice, now[k]).status_code for k in ("original_url", "url", "thumb_url")] == [200] * 3
        assert fetch(alice, media["original_url"]).status_code == 404
    assert len(files()) == 30


def test_a_locked_database_does_not_lose_the_file(alice, event):
    media = send(alice.call, f"/event/{event['id']}")
    before = files()
    other = sqlite3.connect(make_url(Config.DATABASE_URI).database, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    try:
        assert alice.http.patch(f"/media/{media['id']}", json={"is_private": True}).status_code == 500
    finally:
        other.execute("ROLLBACK")
        other.close()
    assert files() == before and alice.get(f"/media/{media['id']}") == media


@pytest.mark.parametrize("finished", [True, False])
def test_a_deleted_conversion_leaves_the_next_file_alone(alice, event, monkeypatch, tmp_path, finished):
    codec = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    wrong = record(tmp_path / "a.mp4", *codec)
    right = record(tmp_path / "b.mp4", *codec, size="320x240")
    real, started, go_on = media_files.make_display, threading.Event(), threading.Event()

    def slow(token, original_token):
        made = real(token, original_token)
        if not started.is_set():
            started.set()
            go_on.wait(10)
        return made

    monkeypatch.setattr(media_files, "make_display", slow)
    first = begin(alice, event, wrong)
    alice.post(f"/media/{first['id']}/complete", {})
    started.wait(10)
    alice.delete(f"/media/{first['id']}")

    second = alice.post(f"/event/{event['id']}/media", {"filename": "b.mp4", "size": len(right)})
    assert second["id"] == first["id"]  # SQLite gives the same id again
    path = f"/media/{second['id']}"
    alice.call("PUT", f"{path}/content?offset=0", content=right[:1000])
    if not finished:
        go_on.set()
        media_crud.wait()
    alice.call("PUT", f"{path}/content?offset=1000", content=right[1000:])
    alice.post(f"{path}/complete", {})
    go_on.set()
    media_crud.wait()
    now = alice.get(path)
    assert (now["status"], now["width"], now["height"]) == ("ready", 320, 240)
    assert fetch(alice, now["original_url"]).content == right
    assert fetch(alice, now["url"]).status_code == fetch(alice, now["thumb_url"]).status_code == 200
    assert len(files()) == 3


def test_pdfs_at_the_same_time():
    """In a process of its own: without the lock, PDFium kills it."""
    font = b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"
    text = b"BT /F1 24 Tf 50 700 Td (Concert ce soir) Tj ET " * 50
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(text), text), font,
    ]
    pdf = b"%PDF-1.4\n" + b"".join(b"%d 0 obj%s endobj\n" % (i, o) for i, o in enumerate(objects, 1)) + b"trailer<</Root 1 0 R>>"
    assert len(pypdfium2.PdfDocument(pdf)) == 1
    code = textwrap.dedent("""
        import sys, threading
        import media_files as m
        m.original_path("").mkdir(parents=True, exist_ok=True)
        m.original_path("a").write_bytes(sys.stdin.buffer.read())
        def work(name):
            for _ in range(25):
                assert m.make_display(name, "a").has_thumb
        threads = [threading.Thread(target=work, args=(str(i),)) for i in range(4)]
        [t.start() for t in threads]; [t.join() for t in threads]
    """)
    done = subprocess.run([sys.executable, "-c", code], input=pdf, capture_output=True, cwd=Path(media_files.__file__).parent)
    assert done.returncode == 0, done.stderr.decode()


def test_an_unreadable_photo_does_not_tell_where_it_was_taken(alice, event, guest):
    exif = Image.Exif()
    exif.get_ifd(0x8825)[1] = "N"
    cut = picture(exif=exif, size=(600, 400))[:-300]
    url = f"/event/{event['id']}"
    for content, name, kind in ((cut, "x.jpg", "photo"), (cut, "x", "other"), (b"raw", "x.DNG", "other"), (b"?", "x", "video")):
        media = send(alice.call, url, content, name, kind=kind)
        assert media["type"] == "file" and media["original_url"]
        [seen] = guest.get(url)["media"]
        assert (seen["original_url"], seen["filename"]) == (None, None)
        alice.delete(f"/media/{media['id']}")


def test_a_title_does_not_make_a_video(alice, event, tmp_path):
    content = record(tmp_path / "x.mp3", "-map", "1:a", "-metadata", "title=Official Video: Live")
    media = send(alice.call, f"/event/{event['id']}", content, "x.mp3")
    assert (media["type"], media["url"][-4:]) == ("audio", ".m4a")


def test_an_edit_does_not_undo_what_was_added_meanwhile(alice, guest, payload):
    created = alice.post("/event/", payload)
    url = f"/event/{created['id']}"
    opened = alice.get(url)
    assert opened["version"] and guest.get(url)["version"] is None
    Api(alice)("PATCH", f"/v1/events/{created['id']}", json={"artists": [{"name": "La Phaze"}]})
    assert "ailleurs" in alice.put(url, {**payload, "version": opened["version"]}, 412)
    current = alice.get(url)
    assert len(current["concerts"]) == 2
    concerts = [{"id": c["id"], "artist_id": c["artist_id"], "comments": c["comments"], "setlist": c["setlist"]} for c in current["concerts"]]
    saved = alice.put(url, {**payload, "concerts": concerts, "name": "Soirée", "version": current["version"]})
    assert saved["version"] != current["version"] and alice.get(url)["version"] == saved["version"]
    alice.put(url, payload)  # without a version: as before


def test_names_through_v1(alice, db):
    api = Api(alice, "delete")
    evening = api.save(**EVENING)["event"]
    assert api("GET", "/v1/events?artist=!!!")["total"] == 0
    assert api("GET", "/v1/names/artists?q=!!!") == []
    api.save(date="2007-01-01", venue="La Laiterie", artists=[{"name": "!!!"}])
    assert api("GET", "/v1/events?artist=!!!")["total"] == 1

    person = alice.post("/attendee/", {"firstname": "Jean Paul", "lastname": "Dupond"})
    for full, first, last in (("Jean Paul Dupont", "Jean Paul", "Dupont"), ("Anne Marie Dupont", "Anne Marie", "Dupont")):
        api("PATCH", f"/v1/names/attendees/{person['id']}", json={"name": full})
        now = alice.get(f"/attendee/{person['id']}")
        assert (now["firstname"], now["lastname"]) == (first, last)

    stored = db.get(Event, evening["id"])
    stored.attendees.append(Attendee(firstname="Paul", lastname="Martin", user_id=None))
    db.commit()
    again = api.save(date=EVENING["date"], venue=EVENING["venue"], attendees=["Paul Martin"])
    assert (again["status"], again["event"]["attendees"]) == ("unchanged", ["Paul Martin"])


def test_an_enormous_id_is_not_found(alice):
    for path in ("/event/99999999999999999999", "/venue/99999999999999999999"):
        alice.get(path, 404)
