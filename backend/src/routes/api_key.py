"""Management of one's own API keys: needs a normal session, a key cannot manage keys."""
from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from auth.dependencies import get_current_user
from crud import api_key as crud
from database.database import get_db
from models.user import User
from schemas.api_key import ApiKeyCreate, ApiKeyCreated, ApiKeyResponse, ApiLogResponse
from schemas.response import ApiResponse

router = APIRouter(prefix="/auth/keys")


@router.get("", response_model=ApiResponse[List[ApiKeyResponse]])
def list_keys(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return ApiResponse(success=True, data=crud.get_all(db, user.id))


@router.post("", response_model=ApiResponse[ApiKeyCreated])
def create_key(body: ApiKeyCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row, key = crud.create(db, body, user.id)
    return ApiResponse(
        success=True, data=ApiKeyCreated(**ApiKeyResponse.model_validate(row).model_dump(), key=key)
    )


@router.get("/log", response_model=ApiResponse[List[ApiLogResponse]])
def list_log(
    limit: int = Query(50, ge=1, le=500), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return ApiResponse(success=True, data=crud.get_log(db, user.id, limit))


@router.delete("/{key_id}")
def delete_key(key_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    crud.delete(db, key_id, user.id)
    return ApiResponse(success=True, data=None, message="Clé révoquée.")
