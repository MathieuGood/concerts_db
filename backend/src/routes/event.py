from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from auth.dependencies import get_current_user, get_optional_user
from crud import media as media_crud
from crud.event import can_access, create, delete, get, get_all, update, version_of
from database.database import get_db
from models.event import Event
from models.user import User
from schemas.event import EventCreate, EventResponse, EventListResponse
from schemas.response import ApiResponse

router = APIRouter()


def _visible(event: Event, schema: type[BaseModel], user: Optional[User]) -> BaseModel:
    """Only the owner and admins see free-text comments, private files and who attended.

    Works on the response object, never on the ORM one, so nothing can be written back.
    """
    response = schema.model_validate(event)
    full = can_access(event, user)
    if isinstance(response, EventResponse):
        response.media = media_crud.visible(event, full)
        response.version = version_of(event) if full else None
    else:
        response.poster_url = media_crud.poster(event, full)
    if not full:
        response.comments = ""
        response.attendees = []
        for concert in response.concerts or []:
            concert.comments = ""
    return response


@router.get("/event/", response_model=ApiResponse[List[EventListResponse]])
def get_all_events(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    return ApiResponse(
        success=True, data=[_visible(e, EventListResponse, current_user) for e in get_all(db)]
    )


@router.get("/event/{event_id}", response_model=ApiResponse[EventResponse])
def get_event(
    event_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    return ApiResponse(success=True, data=_visible(get(db, event_id), EventResponse, current_user))


@router.post("/event/", response_model=ApiResponse[EventResponse])
def create_event(
    event: EventCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(success=True, data=_visible(create(db, event, current_user.id), EventResponse, current_user))


@router.put("/event/{event_id}", response_model=ApiResponse[EventResponse])
def update_event(
    event_id: int,
    event: EventCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(success=True, data=_visible(update(db, event_id, event, current_user), EventResponse, current_user))


@router.delete("/event/{event_id}")
def delete_event(
    event_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = delete(db, event_id, current_user)
    return ApiResponse(success=True, data=None, message=result["message"])
