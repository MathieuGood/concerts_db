"""
Export and import routes for the concerts database.

Both routes require an admin Bearer token (same auth as /admin/*).

Export:  GET  /transfer/export
Import:  POST /transfer/import?dry_run=true|false
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import Response
from sqlalchemy.orm import Session

from auth.dependencies import require_admin
from csv_transfer import decode, export_events, import_events
from database.database import get_db
from models.user import User

router = APIRouter(prefix="/transfer", tags=["transfer"])


@router.get("/export")
def export_csv(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    filename = f"concerts_{date.today().strftime('%Y%m%d')}.csv"
    return Response(
        content=export_events(db, current_user.id),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/import")
def import_csv(
    file: UploadFile = File(...),
    dry_run: bool = True,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        report = import_events(db, decode(file.file.read()), current_user.id, dry_run)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True, "data": report}
