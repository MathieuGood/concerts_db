"""Name-based API for scripts and agents, authenticated with a personal API key.

A key only sees and changes its owner's events and people, even if the owner is an admin. Artists,
places and festivals are shared, as in the app. See event_api.py and name_api.py.
"""
from datetime import date
from typing import Callable, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

import event_api
import name_api
from auth.dependencies import bearer
from crud import api_key as api_key_crud
from database.database import get_db
from models.api_key import ApiKey
from schemas.response import ApiResponse
from schemas.v1 import EventInput, EventOutput, EventPage, EventPatch, NameOutput, NamePatch, SaveResult

router = APIRouter(prefix="/v1", tags=["v1"])


def require_key(scope: str):
    def dependency(
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer), db: Session = Depends(get_db)
    ) -> ApiKey:
        if not credentials:
            raise HTTPException(status_code=401, detail="Clé API requise (Authorization: Bearer cdb_…).")
        return api_key_crud.authenticate(db, credentials.credentials, scope)

    return dependency


def _or_issues(write: Callable[[], SaveResult]):
    """409 with `data.issues` means nothing was written and a choice is needed."""
    try:
        return ApiResponse(success=True, data=write())
    except event_api.NeedsDecision as e:
        message = "Rien n'a été écrit : " + " ".join(f"[{i['field']}] {i['message']}" for i in e.issues)
        return JSONResponse(
            status_code=409, content={"success": False, "data": {"issues": e.issues}, "message": message}
        )


@router.get("/events", response_model=ApiResponse[EventPage])
def search_events(
    on: Optional[date] = Query(None, alias="date"),
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    artist: Optional[str] = None,
    venue: Optional[str] = None,
    city: Optional[str] = None,
    missing_setlist: bool = False,
    limit: int = Query(20, ge=1, le=500),
    offset: int = Query(0, ge=0),
    key: ApiKey = Depends(require_key("read")),
    db: Session = Depends(get_db),
):
    """Own events, newest first. Text filters ignore case and accents and match part of the name."""
    found = event_api.search(
        db, key.user_id, date_from=on or date_from, date_to=on or date_to,
        artist=artist, venue=venue, city=city, missing_setlist=missing_setlist,
    )
    page = [event_api.to_output(e) for e in found[offset:offset + limit]]
    return ApiResponse(success=True, data=EventPage(total=len(found), events=page))


@router.get("/events/{event_id}", response_model=ApiResponse[EventOutput])
def get_event(event_id: int, key: ApiKey = Depends(require_key("read")), db: Session = Depends(get_db)):
    return ApiResponse(success=True, data=event_api.to_output(event_api.get_own(db, event_id, key.user_id)))


@router.post("/events", response_model=ApiResponse[SaveResult])
def save_event(body: EventInput, key: ApiKey = Depends(require_key("write")), db: Session = Depends(get_db)):
    """Create the event of that date and venue, or complete it. Never removes anything.

    409 with `data.issues` means nothing was written and a choice is needed.
    """
    return _or_issues(lambda: event_api.save(db, body, key))


@router.patch("/events/{event_id}", response_model=ApiResponse[SaveResult])
def patch_event(
    event_id: int, body: EventPatch, key: ApiKey = Depends(require_key("write")), db: Session = Depends(get_db)
):
    """Correct an event: the values given replace the stored ones. Same 409 as the creation."""
    return _or_issues(lambda: event_api.patch(db, event_id, body, key))


@router.delete("/events/{event_id}", response_model=ApiResponse[EventOutput])
def delete_event(event_id: int, key: ApiKey = Depends(require_key("delete")), db: Session = Depends(get_db)):
    """Delete an event; returns what was deleted."""
    return ApiResponse(success=True, data=event_api.delete_event(db, event_id, key))


@router.delete("/events/{event_id}/concerts/{concert_id}", response_model=ApiResponse[EventOutput])
def delete_concert(
    event_id: int, concert_id: int, key: ApiKey = Depends(require_key("delete")), db: Session = Depends(get_db)
):
    """Remove one artist from an event; returns what is left."""
    return ApiResponse(success=True, data=event_api.delete_concert(db, event_id, concert_id, key))


@router.get("/names/{kind}", response_model=ApiResponse[List[NameOutput]])
def search_names(
    kind: name_api.Kind,
    q: Optional[str] = None,
    limit: int = Query(50, ge=1, le=2000),
    key: ApiKey = Depends(require_key("read")),
    db: Session = Depends(get_db),
):
    """Existing names, alphabetically. `q` ignores case and accents and matches part of the name."""
    return ApiResponse(success=True, data=name_api.search(db, kind, q, limit, key.user_id))


@router.patch("/names/{kind}/{row_id}", response_model=ApiResponse[NameOutput])
def update_name(
    kind: name_api.Kind,
    row_id: int,
    body: NamePatch,
    key: ApiKey = Depends(require_key("write")),
    db: Session = Depends(get_db),
):
    """Correct a name everywhere it is used."""
    return ApiResponse(success=True, data=name_api.update(db, kind, row_id, body, key))


@router.delete("/names/{kind}/{row_id}", response_model=ApiResponse[NameOutput])
def delete_name(
    kind: name_api.Kind, row_id: int, key: ApiKey = Depends(require_key("delete")), db: Session = Depends(get_db)
):
    """Delete a name that nothing uses any more."""
    return ApiResponse(success=True, data=name_api.delete(db, kind, row_id, key))
