"""Files attached to events: sending in chunks, display copies, visibility."""
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import PurePosixPath, PureWindowsPath
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import media_files
from database.database import SessionLocal
from models.api_key import _now
from models.event import Event
from models.media import Media
from schemas.media import MediaCreate, MediaResponse, MediaUpdate

ABANDONED_AFTER = timedelta(days=2)
# One conversion at a time: they use a lot of processor, on a server shared with other sites.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="media")
_append_lock = threading.Lock()


# ── Reading ───────────────────────────────────────────────────────────────────
def to_response(media: Media, full: bool) -> MediaResponse:
    """`full`: for someone who can edit the event."""
    ready = media.status == "ready"
    show_original = ready and (full or media.type in ("pdf", "file"))
    return MediaResponse(
        id=media.id, kind=media.kind, caption=media.caption, is_private=media.is_private,
        type=media.type, status=media.status,
        url=f"/api/files/{media.token}.{media.display}" if media.display else None,
        thumb_url=f"/api/files/{media.token}_thumb.webp" if media.has_thumb else None,
        width=media.width, height=media.height, duration=media.duration,
        original_url=f"/api/files/original/{media.original_token}/{quote(media.filename)}" if show_original else None,
        filename=media.filename if full or show_original else None,
        size=media.size if full or show_original else None,
        sha256=media.sha256 if full else None,
        received=media_files.received(media.original_token) if media.status == "uploading" else None,
    )


def visible(event: Event, full: bool) -> list[MediaResponse]:
    """What may be shown of the files of an event. Unfinished uploads are for nobody."""
    return [
        to_response(m, full)
        for m in event.media_items
        if (m.status == "ready" and not m.is_private) or (full and m.status != "uploading")
    ]


def get(db: Session, media_id: int) -> Media:
    media = db.get(Media, media_id)
    if not media:
        raise HTTPException(status_code=404, detail=f"Fichier {media_id} introuvable.")
    return media


def tokens(event: Event) -> list[tuple[str, str]]:
    return [(m.token, m.original_token) for m in event.media_items]


# ── Sending ───────────────────────────────────────────────────────────────────
def begin(db: Session, event: Event, data: MediaCreate) -> Media:
    """Announce a file. Its content follows in chunks, so that a cut does not lose everything."""
    remove_abandoned(db)
    if not media_files.has_room(data.size):
        raise HTTPException(status_code=507, detail="Plus assez de place sur le serveur pour ce fichier.")
    media = Media(
        event_id=event.id, kind=data.kind, caption=data.caption.strip(),
        is_private=data.kind == "ticket" if data.is_private is None else data.is_private,
        token=media_files.new_token(), original_token=media_files.new_token(),
        filename=PurePosixPath(PureWindowsPath(data.filename).name).name or "fichier", size=data.size,
    )
    db.add(media)
    db.commit()
    return media


def append(media: Media, offset: int, chunk: bytes) -> int:
    """Add a chunk; return the number of bytes received so far."""
    if media.status != "uploading":
        raise HTTPException(status_code=409, detail="Ce fichier est déjà complet.")
    with _append_lock:
        received = media_files.received(media.original_token)
        if offset != received:
            # Also when the same chunk is sent again because its answer got lost.
            raise HTTPException(status_code=409, detail=f"Morceau inattendu : le serveur a déjà {received} octets.")
        if received + len(chunk) > media.size:
            raise HTTPException(status_code=422, detail="Le fichier est plus long que prévu.")
        media_files.append(media.original_token, chunk)
        return received + len(chunk)


def complete(db: Session, media: Media) -> tuple[Media, bool]:
    """End of the sending. Return the file, and whether it is new to this event."""
    if media.status != "uploading":
        return media, False
    received = media_files.received(media.original_token)
    if received != media.size:
        raise HTTPException(status_code=409, detail=f"Fichier incomplet : {received} octets sur {media.size}.")
    sha256 = media_files.sha256(media.original_token)
    event_id = media.event_id
    same = db.query(Media).filter(Media.event_id == event_id, Media.sha256 == sha256).first()
    if same:
        delete(db, media)
        return same, False
    media.sha256 = sha256
    media.status = "processing"
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ce fichier vient d'être ajouté.")
    if media_files.is_slow(media.original_token):
        _worker.submit(_process, media.id)
    else:
        _process(media.id)
        db.refresh(media)
    return media, True


def _process(media_id: int) -> None:
    """Make the display copies. Runs in its own session: it can take minutes."""
    with SessionLocal() as db:
        media = db.get(Media, media_id)
        if not media or media.status != "processing":
            return
        # Work under a name of its own: the file can be renamed or deleted meanwhile.
        token, original_token = media.token, media.original_token
        db.rollback()
        try:
            made = media_files.make_display(token, original_token)
        except Exception as e:
            print(f"media {media_id}: {e!r}")
            made = media_files.Display()
        media = db.get(Media, media_id)
        if not media:
            media_files.remove([(token, original_token)])
            return
        for field, value in vars(made).items():
            setattr(media, field, value)
        media.status = "ready"
        db.commit()


def resume_processing() -> None:
    """At startup: conversions interrupted by a restart."""
    with SessionLocal() as db:
        for (media_id,) in db.query(Media.id).filter(Media.status == "processing").all():
            _worker.submit(_process, media_id)


def wait() -> None:
    """Until the conversions already asked for are done (tests)."""
    _worker.submit(lambda: None).result()


# ── Changing ──────────────────────────────────────────────────────────────────
def update(db: Session, media: Media, data: MediaUpdate) -> Media:
    if data.kind is not None:
        media.kind = data.kind
    if data.caption is not None:
        media.caption = data.caption.strip()
    if data.is_private is not None and data.is_private != media.is_private:
        # Nobody else has the links yet while it is being processed.
        if data.is_private and media.status == "ready":
            media.token, media.original_token = media_files.rename(media.token, media.original_token)
        media.is_private = data.is_private
    db.commit()
    return media


def delete(db: Session, media: Media) -> None:
    files = [(media.token, media.original_token)]
    db.delete(media)
    db.commit()
    media_files.remove(files)


def remove_abandoned(db: Session) -> None:
    for media in db.query(Media).filter(Media.status == "uploading", Media.created_at < _now() - ABANDONED_AFTER):
        delete(db, media)
