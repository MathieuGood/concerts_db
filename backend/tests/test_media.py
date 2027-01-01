import hashlib
import io
import subprocess
from datetime import timedelta

import imageio_ffmpeg
import pypdfium2
import pytest
from PIL import Image

import media_files
from config import Config
from crud import media as media_crud
from models.media import Media
from test_v1 import EVENING, Api


def picture(color="red", size=(3000, 1500), format="JPEG", **options) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format, **options)
    return out.getvalue()


def record(path, *codec, size="640x360") -> bytes:
    """One second of video with sound, located in Strasbourg."""
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-f", "lavfi", "-i", f"testsrc=duration=1:size={size}:rate=10",
         "-f", "lavfi", "-i", "sine=duration=1", *codec, "-metadata", "location=+48.5734+007.7521/", str(path)],
        check=True, capture_output=True,
    )
    return path.read_bytes()


def probe(path) -> str:
    return subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(path)], capture_output=True, text=True).stderr


def files() -> list:
    return sorted(p for p in Config.MEDIA_DIR.rglob("*") if p.is_file())


@pytest.fixture(autouse=True)
def no_files():
    yield
    media_crud.wait()
    for f in files():
        f.unlink()


@pytest.fixture
def event(alice, payload):
    return alice.post("/event/", payload)


def send(call, base, content=None, filename="x.jpg", chunk=50_000, **data):
    """Whole sending. `base` is the path of the event; `call` is like Client.call."""
    content = picture() if content is None else content
    media = call("POST", f"{base}/media", json={"filename": filename, "size": len(content), **data})
    path = f"{'/v1' if base.startswith('/v1') else ''}/media/{media['id']}"
    for offset in range(0, len(content), chunk):
        part = content[offset:offset + chunk]
        headers = {"Content-Type": "application/octet-stream"}
        assert call("PUT", f"{path}/content?offset={offset}", content=part, headers=headers) == offset + len(part)
    media = call("POST", f"{path}/complete")
    if media["status"] == "processing":
        media_crud.wait()
        media = call("GET", path)
    assert media["status"] == "ready"
    return media


def fetch(client, url, **headers):
    return client.http.get(url.removeprefix("/api"), headers=headers)


def test_the_original_is_kept_and_the_copies_are_clean(alice, event, guest):
    exif = Image.Exif()
    exif[0x0112] = 6  # turned by the phone
    exif.get_ifd(0x8825)[1] = "N"  # position
    content = picture(exif=exif)
    media = send(alice.call, f"/event/{event['id']}", content, "IMG 1é.jpg", kind="photo", caption=" Scène ")
    assert (media["type"], media["width"], media["height"], media["caption"]) == ("image", 1000, 2000, "Scène")
    assert (media["filename"], media["size"], media["sha256"]) == (
        "IMG 1é.jpg", len(content), hashlib.sha256(content).hexdigest())
    original = fetch(alice, media["original_url"])
    assert original.content == content
    assert original.headers["content-disposition"].startswith("attachment")
    for url, longest in ((media["url"], 2000), (media["thumb_url"], 480)):
        r = fetch(guest, url, **{"Accept-Encoding": "gzip"})
        assert r.headers["content-type"] == "image/webp" and "content-encoding" not in r.headers
        image = Image.open(io.BytesIO(r.content))
        assert max(image.size) == longest and not image.getexif()


def test_visitors_never_get_what_is_private(alice, bob, admin, guest, event):
    url = f"/event/{event['id']}"
    ticket = send(alice.call, url, kind="ticket")
    poster = send(alice.call, url, picture("blue"), kind="poster")
    assert ticket["is_private"] and not poster["is_private"]
    for client in (alice, admin):
        assert client.get(url)["media"] == [ticket, poster]
    for client in (bob, guest):
        [seen] = client.get(url)["media"]
        assert seen["url"] == poster["url"]
        # The original may say where a photo was taken.
        assert [seen[k] for k in ("original_url", "filename", "size", "sha256")] == [None] * 4
    assert "media" not in guest.get("/event/")[0]
    hidden = alice.call("PATCH", f"/media/{poster['id']}", json={"is_private": True})
    for key in ("url", "thumb_url", "original_url"):
        assert fetch(guest, poster[key]).status_code == 404
        assert fetch(guest, hidden[key]).status_code == 200
    assert guest.get(url)["media"] == []


@pytest.mark.parametrize("name, codec, size, shown", [
    ("a.mp4", ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"], "640x360", (640, 360)),
    ("b.mov", ["-c:v", "libx264", "-pix_fmt", "yuv422p10le", "-c:a", "pcm_s16le"], "2160x3840", (1080, 1920)),
    ("c.mov", ["-c:v", "libx264", "-pix_fmt", "yuv420p10le", "-color_trc", "arib-std-b67", "-color_primaries",
               "bt2020", "-colorspace", "bt2020nc", "-c:a", "aac"], "642x362", (642, 362)),
    ("d.avi", ["-c:v", "mpeg4", "-c:a", "mp3"], "320x240", (320, 240)),
])
def test_videos_can_be_played(alice, event, guest, tmp_path, name, codec, size, shown):
    content = record(tmp_path / name, *codec, size=size)
    media = send(alice.call, f"/event/{event['id']}", content, name, kind="video")
    assert (media["type"], media["width"], media["height"]) == ("video", *shown)
    assert 0.9 < media["duration"] < 1.3 and media["thumb_url"]
    assert fetch(alice, media["original_url"]).content == content
    copy = media_files.display_path(media["url"].rsplit("/")[-1])
    info = probe(copy)
    assert "h264" in info and "yuv420p" in info and "yuv420p10" not in info and "aac" in info
    assert "48.57" not in info and b"48.57" not in copy.read_bytes()
    # Browsers play a video by asking for parts of it.
    part = fetch(guest, media["url"], Range="bytes=100-199", **{"Accept-Encoding": "gzip"})
    assert (part.status_code, len(part.content), part.headers["content-type"]) == (206, 100, "video/mp4")


def test_other_files(alice, event, guest, tmp_path):
    url = f"/event/{event['id']}"
    sound = record(tmp_path / "x.wav", "-map", "1:a")
    audio = send(alice.call, url, sound, "x.wav")
    assert (audio["type"], audio["url"][-4:]) == ("audio", ".m4a")

    document = pypdfium2.PdfDocument.new()
    document.new_page(595, 842)
    out = io.BytesIO()
    document.save(out)
    pdf = send(alice.call, url, out.getvalue(), "affiche.pdf")
    assert pdf["type"] == "pdf" and pdf["thumb_url"]

    page = send(alice.call, url, b"<script>alert(1)</script>", "x.html")
    empty = send(alice.call, url, b"", "vide.txt")
    assert (page["type"], page["url"], empty["type"], empty["size"]) == ("file", None, "file", 0)

    # Visitors can download those: there is nothing else to show.
    seen = {m["id"]: m for m in guest.get(url)["media"]}
    assert seen[audio["id"]]["original_url"] is None
    assert fetch(guest, seen[pdf["id"]]["original_url"]).headers["content-disposition"].startswith("inline")
    r = fetch(guest, seen[page["id"]]["original_url"])
    assert r.headers["content-disposition"].startswith("attachment") and r.headers["x-content-type-options"] == "nosniff"


def test_damaged_or_lying_files_are_kept_as_plain_files(alice, event, tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("secret")
    playlist = f"#EXTM3U\n#EXT-X-MEDIA-SEQUENCE:0\n#EXTINF:10.0,\nfile://{secret}\n#EXT-X-ENDLIST".encode()
    for content, name in ((picture()[:2000], "cut.jpg"), (playlist, "x.mp4"), (b"%PDF-1.4 broken", "x.pdf")):
        media = send(alice.call, f"/event/{event['id']}", content, name)
        assert media["url"] is None and fetch(alice, media["original_url"]).content == content


def test_sending_can_be_resumed(alice, bob, event):
    content = picture()
    url = f"/event/{event['id']}"
    media = alice.post(f"{url}/media", {"filename": "C:\\photos\\x.jpg", "size": len(content)})
    assert media["filename"] == "x.jpg"
    path = f"/media/{media['id']}"

    def put(client, offset, part, status=200):
        return client.call("PUT", f"{path}/content?offset={offset}", status, content=part)

    put(alice, 0, content[:1000])
    put(alice, 0, content[:1000], 409)  # sent twice
    put(alice, 5000, content[5000:], 409)  # a hole
    put(bob, 1000, content[1000:], 403)
    assert alice.get(path)["received"] == 1000
    alice.call("POST", f"{path}/complete", 409)
    assert alice.get(url)["media"] == []
    put(alice, 1000, content[1000:] + b"x", 422)
    put(alice, 1000, content[1000:])
    assert alice.post(f"{path}/complete", {})["sha256"] == hashlib.sha256(content).hexdigest()
    put(alice, len(content), b"x", 409)


def test_abandoned_uploads_are_cleaned(alice, event, db):
    url = f"/event/{event['id']}"
    old = alice.post(f"{url}/media", {"filename": "a", "size": 10})
    alice.call("PUT", f"/media/{old['id']}/content?offset=0", content=b"12345")
    row = db.get(Media, old["id"])
    row.created_at -= timedelta(days=3)
    db.commit()
    send(alice.call, url)
    assert db.query(Media).count() == 1 and len(files()) == 3


def test_limits(alice, event, monkeypatch):
    url = f"/event/{event['id']}/media"
    alice.post(url, {"filename": "x", "size": media_files.MAX_SIZE + 1}, 422)
    alice.post(url, {"filename": "x", "size": 1, "kind": "nope"}, 422)
    monkeypatch.setattr(media_files, "FREE_SPACE_KEPT", 10**18)
    assert "place" in alice.post(url, {"filename": "x", "size": 1}, 507)


def test_only_the_owner_or_an_admin_manages_files(alice, bob, admin, guest, event):
    url = f"/event/{event['id']}"
    body = {"filename": "x", "size": 1}
    guest.post(f"{url}/media", body, 401)
    bob.post(f"{url}/media", body, 403)
    alice.post("/event/999/media", body, 404)
    media = send(alice.call, url)
    path = f"/media/{media['id']}"
    bob.get(path, 403)
    bob.get(f"{url}/media", 403)
    bob.call("PATCH", path, 403, json={"caption": "x"})
    bob.delete(path, 403)
    assert admin.call("PATCH", path, json={"caption": "ok"})["caption"] == "ok"
    alice.delete(path)
    assert files() == [] and alice.get(url)["media"] == []


def test_files_follow_the_event(alice, event, payload):
    url = f"/event/{event['id']}"
    media = send(alice.call, url)
    assert alice.put(url, {**payload, "name": "Soirée"})["media"] == [media]
    assert send(alice.call, url)["id"] == media["id"]  # the same file is not kept twice
    assert len(files()) == 3
    alice.delete(url)
    assert files() == []


def test_an_interrupted_conversion_is_resumed(alice, event, db):
    media = send(alice.call, f"/event/{event['id']}")
    for path in files():
        if path.parent.name == "display":
            path.unlink()
    row = db.get(Media, media["id"])
    row.status, row.display, row.has_thumb = "processing", "", False
    db.commit()
    media_crud.resume_processing()
    media_crud.wait()
    assert alice.get(f"/media/{media['id']}") == media and len(files()) == 3


def test_v1(alice, bob):
    api, full = Api(alice), Api(alice, "delete")
    event = api.save(**EVENING)["event"]
    url = f"/v1/events/{event['id']}"
    media = send(api, url, kind="ticket")
    assert media["is_private"]
    assert api("GET", url)["media"] == api("GET", "/v1/events")["events"][0]["media"] == [media]
    body = {"filename": "x", "size": 1}
    Api(alice, "read")("POST", f"{url}/media", 403, json=body)
    Api(bob)("POST", f"{url}/media", 404, json=body)
    path = f"/v1/media/{media['id']}"
    Api(bob)("GET", path, 404)
    assert api("PATCH", path, json={"caption": "Billet"})["caption"] == "Billet"
    api("DELETE", path, 403)
    full("DELETE", path)
    log = [line["changes"] for line in alice.get("/auth/keys/log")]
    assert [c.split(" :")[0] for c in log[:3]] == ["fichier supprimé", "fichier modifié", "fichier ajouté"]
    send(api, url)
    full("DELETE", url)
    assert files() == []


def test_the_list_shows_the_poster(alice, event, guest):
    url = f"/event/{event['id']}"
    send(alice.call, url, picture(size=(60, 40)), kind="photo")
    poster = send(alice.call, url, picture(size=(40, 60)), kind="poster")

    def listed(who):
        return next(e for e in who.get("/event/") if e["id"] == event["id"])["poster_url"]

    assert listed(alice) == listed(guest) == poster["thumb_url"]
    hidden = alice.call("PATCH", f"/media/{poster['id']}", json={"is_private": True})
    assert listed(guest) is None and listed(alice) == hidden["thumb_url"]
