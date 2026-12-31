"""Files attached to events. The same routes serve the app (session) and /v1 (API key).

Sending a file: POST its description, PUT its content in chunks, then POST complete. Chunks keep each
request below the size limit of the proxies, and allow resuming after a cut.
"""
import mimetypes
from dataclasses import dataclass
from typing import Callable, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

import event_api
import media_files
from auth.dependencies import get_current_user
from crud import media as media_crud
from crud.event import get_editable
from database.database import get_db
from models.api_key import ApiKey, ApiLog
from models.event import Event
from models.media import Media
from models.user import User
from routes.v1 import require_key
from schemas.media import MediaCreate, MediaResponse, MediaUpdate
from schemas.response import ApiResponse

router = APIRouter()

MAX_CHUNK = 16 * 1024 * 1024


# ── The files themselves ──────────────────────────────────────────────────────
# No session: an <img> or <video> cannot send one, and the random name is the secret.
def _serve(path, **options) -> FileResponse:
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Fichier introuvable.")
    headers = {
        "Cache-Control": "private, max-age=31536000, immutable",
        "X-Robots-Tag": "noindex",
        "X-Content-Type-Options": "nosniff",
    }
    return FileResponse(path, headers=headers, **options)


@router.get("/files/{name}")
def get_display_copy(name: str = Path(pattern=r"^[0-9a-f]{32}(_thumb\.webp|\.webp|\.mp4|\.m4a)$")):
    types = {"webp": "image/webp", "mp4": "video/mp4", "m4a": "audio/mp4"}
    return _serve(media_files.display_path(name), media_type=types[name.rsplit(".")[-1]])


@router.get("/files/original/{token}/{filename}")
def get_original(filename: str, token: str = Path(pattern=r"^[0-9a-f]{32}$")):
    path = media_files.original_path(token)
    is_pdf = media_files.is_pdf(path)
    # Always a download, PDF excepted: an HTML or SVG file opened here could act as the app.
    if is_pdf:
        return _serve(path, media_type="application/pdf", filename=filename, content_disposition_type="inline")
    return _serve(
        path, media_type=mimetypes.guess_type(filename)[0] or "application/octet-stream", filename=filename
    )


# ── Managing them ─────────────────────────────────────────────────────────────
@dataclass
class Actor:
    """Who sends the request, and what they may touch."""

    event: Callable[[Session, int], Event]  # raises if it is not theirs
    key_name: Optional[str] = None
    user_id: Optional[int] = None

    def media(self, db: Session, media_id: int) -> Media:
        media = media_crud.get(db, media_id)
        self.event(db, media.event_id)
        return media

    def log(self, db: Session, event_id: int, changes: str) -> None:
        """Changes made with a key are kept in its log."""
        if self.key_name:
            db.add(ApiLog(key_name=self.key_name, user_id=self.user_id, event_id=event_id, changes=changes))
            db.commit()


def _session_actor(scope: str):
    def dependency(user: User = Depends(get_current_user)) -> Actor:
        return Actor(event=lambda db, event_id: get_editable(db, event_id, user))

    return dependency


def _key_actor(scope: str):
    def dependency(key: ApiKey = Depends(require_key(scope))) -> Actor:
        user_id = key.user_id
        return Actor(lambda db, event_id: event_api.get_own(db, event_id, user_id), key.name, user_id)

    return dependency


async def _read_chunk(request: Request) -> bytes:
    """The raw body, whatever its declared type."""
    chunk = bytearray()
    async for part in request.stream():
        chunk += part
        if len(chunk) > MAX_CHUNK:
            raise HTTPException(status_code=413, detail="Morceau trop gros.")
    return bytes(chunk)


def _describe(m: Media) -> str:
    return f"n° {m.id}, {m.filename}, {m.kind}, {'privé' if m.is_private else 'public'}, « {m.caption} »"


def _add_routes(prefix: str, event_path: str, actor: Callable[[str], Callable], tags: list[str]):
    routes = APIRouter(prefix=prefix, tags=tags)
    files_path = f"{event_path}/{{event_id}}/media"
    one = ApiResponse[MediaResponse]

    def answer(media: Media, message: Optional[str] = None):
        return ApiResponse(success=True, data=media_crud.to_response(media, full=True), message=message)

    @routes.get(files_path, response_model=ApiResponse[List[MediaResponse]])
    def list_media(event_id: int, who: Actor = Depends(actor("read")), db: Session = Depends(get_db)):
        return ApiResponse(success=True, data=media_crud.visible(who.event(db, event_id), full=True))

    @routes.post(files_path, response_model=one)
    def begin_upload(
        event_id: int, data: MediaCreate, who: Actor = Depends(actor("write")), db: Session = Depends(get_db)
    ):
        """Announce a file; its content follows with PUT /media/{id}/content."""
        return answer(media_crud.begin(db, who.event(db, event_id), data))

    @routes.get("/media/{media_id}", response_model=one)
    def get_media(media_id: int, who: Actor = Depends(actor("read")), db: Session = Depends(get_db)):
        """While uploading, `received` says where to resume."""
        return answer(who.media(db, media_id))

    @routes.put("/media/{media_id}/content", response_model=ApiResponse[int])
    def add_chunk(
        media_id: int,
        offset: int,
        chunk: bytes = Depends(_read_chunk),
        who: Actor = Depends(actor("write")),
        db: Session = Depends(get_db),
    ):
        """Add the chunk that starts at `offset`; returns the number of bytes received so far."""
        return ApiResponse(success=True, data=media_crud.append(who.media(db, media_id), offset, chunk))

    @routes.post("/media/{media_id}/complete", response_model=one)
    def complete_upload(media_id: int, who: Actor = Depends(actor("write")), db: Session = Depends(get_db)):
        """Everything was sent. If the event already has this very file, that one is returned."""
        media, is_new = media_crud.complete(db, who.media(db, media_id))
        if is_new:
            who.log(db, media.event_id, f"fichier ajouté : {_describe(media)}")
        return answer(media, None if is_new else "Ce fichier était déjà dans ce concert.")

    @routes.patch("/media/{media_id}", response_model=one)
    def update_media(
        media_id: int, data: MediaUpdate, who: Actor = Depends(actor("write")), db: Session = Depends(get_db)
    ):
        media = who.media(db, media_id)
        before = _describe(media)
        media = media_crud.update(db, media, data)
        if _describe(media) != before:
            who.log(db, media.event_id, f"fichier modifié : {_describe(media)} (avant : {before})")
        return answer(media)

    @routes.delete("/media/{media_id}", response_model=ApiResponse[None])
    def delete_media(media_id: int, who: Actor = Depends(actor("delete")), db: Session = Depends(get_db)):
        """Delete a file for good, original included."""
        media = who.media(db, media_id)
        event_id, description = media.event_id, _describe(media)
        media_crud.delete(db, media)
        who.log(db, event_id, f"fichier supprimé : {description}")
        return ApiResponse(success=True, data=None, message="Fichier supprimé.")

    router.include_router(routes)


_add_routes("", "/event", _session_actor, [])
_add_routes("/v1", "/events", _key_actor, ["v1"])
