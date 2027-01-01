from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from crud.media import resume_processing
from database.database import add_missing_columns, engine
from dev_seed import seed_if_requested
from models.base import Base

from routes.root import router as root_router
from routes.country import router as country_router
from routes.city import router as city_router
from routes.artist import router as artist_router
from routes.geocode import router as geocode_router
from routes.festival import router as festival_router
from routes.attendee import router as attendee_router
from routes.event import router as event_router
from routes.media import router as media_router
from routes.venue import router as venue_router
from routes.auth import router as auth_router
from routes.admin import router as admin_router
from routes.api_key import router as api_key_router
from routes.v1 import router as v1_router
from routes.transfer import router as transfer_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    add_missing_columns(Base.metadata)
    seed_if_requested()
    resume_processing()
    yield
    print("Application shutdown")


app = FastAPI(lifespan=lifespan, root_path="/api")


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "data": None, "message": exc.detail},
    )


@app.exception_handler(OverflowError)
async def overflow_handler(request: Request, exc: OverflowError):
    """A number too large for SQLite: nothing has such an id."""
    return JSONResponse(status_code=404, content={"success": False, "data": None, "message": "Introuvable."})


# Fields people type in the app; the others keep their technical name.
FIELD_LABELS = {
    "name": "nom", "firstname": "prénom", "lastname": "nom", "year": "année", "email": "e-mail",
    "password": "mot de passe", "current_password": "mot de passe actuel", "new_password": "nouveau mot de passe",
}


ERROR_TEXTS = {
    "extra_forbidden": "champ inconnu",
    "date_from_datetime_parsing": "date invalide (AAAA-MM-JJ attendu)",
    "date_parsing": "date invalide (AAAA-MM-JJ attendu)",
    "int_parsing": "nombre entier attendu",
    "json_invalid": "JSON invalide",
    "float_parsing": "nombre attendu",
    "float_type": "nombre attendu",
    "literal_error": "valeur inconnue",
}


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    def describe(error) -> str:
        field = ".".join(FIELD_LABELS.get(part, str(part)) for part in error["loc"][1:])
        context = error.get("ctx", {})
        if error["type"] == "missing":
            text = "champ obligatoire"
        elif isinstance(context.get("error"), ValueError):  # raised by our own validators
            text = str(context["error"])
        elif error["type"] == "value_error":  # EmailStr
            text = "adresse e-mail invalide"
        else:
            limits = [f"{word} {context[key]}" for key, word in (("ge", "minimum"), ("le", "maximum")) if key in context]
            text = f"valeur invalide ({', '.join(limits)})" if limits else ERROR_TEXTS.get(error["type"], "valeur invalide")
        return f"{field} : {text}" if field else text

    return JSONResponse(
        status_code=422,
        content={"success": False, "data": None, "message": "; ".join(describe(e) for e in exc.errors())},
    )


class GZipExceptFiles(GZipMiddleware):
    """Files are already compressed, and compressing part of a video would break playback."""

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].removeprefix("/api").startswith("/files/"):
            await self.app(scope, receive, send)
        else:
            await super().__call__(scope, receive, send)


app.add_middleware(GZipExceptFiles, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "https://concerts.mathieubon.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(root_router)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(api_key_router)
app.include_router(v1_router)
app.include_router(transfer_router)
app.include_router(country_router)
app.include_router(city_router)
app.include_router(artist_router)
app.include_router(festival_router)
app.include_router(attendee_router)
app.include_router(event_router)
app.include_router(media_router)
app.include_router(venue_router)
app.include_router(geocode_router)
