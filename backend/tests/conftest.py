import os
import tempfile

# Set before the app is imported: environment variables win over backend/.env,
# whose DEV=true would reset the real development database.
_tmp = tempfile.TemporaryDirectory(prefix="concerts_db_tests_")
os.environ["DATABASE_URI"] = f"sqlite+pysqlite:///{_tmp.name}/test.sqlite"
os.environ["SECRET_KEY"] = "test"
os.environ["MEDIA_DIR"] = f"{_tmp.name}/media"
os.environ["DEV"] = "false"
os.environ["SQL_ECHO"] = "false"

import pytest
from fastapi.testclient import TestClient

from auth.jwt import create_access_token
from auth.password import hash_password
from database.database import SessionLocal, engine
from main import app
from models.base import Base
from models.user import User

PASSWORD = "secret"
PASSWORD_HASH = hash_password(PASSWORD)


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


class Client:
    """TestClient acting as one user (or as a guest)."""

    def __init__(self, user: User | None = None):
        self.id = user.id if user else None
        headers = {"Authorization": f"Bearer {create_access_token(user)}"} if user else {}
        self.http = TestClient(app, headers=headers, raise_server_exceptions=False)

    def call(self, method: str, path: str, status: int = 200, **kwargs):
        """Send a request, check its status, return `data` (or the message of an error)."""
        response = self.http.request(method, path, **kwargs)
        assert response.status_code == status, response.text
        body = response.json()
        assert body["success"] is (status == 200)
        return body["data"] if status == 200 else body["message"]

    def get(self, path, status=200):
        return self.call("GET", path, status)

    def post(self, path, json, status=200):
        return self.call("POST", path, status, json=json)

    def put(self, path, json, status=200):
        return self.call("PUT", path, status, json=json)

    def delete(self, path, status=200):
        return self.call("DELETE", path, status)


@pytest.fixture
def make_user(db):
    def make(email: str, is_admin: bool = False) -> Client:
        user = User(email=email, hashed_password=PASSWORD_HASH, is_admin=is_admin)
        db.add(user)
        db.commit()
        return Client(user)

    return make


@pytest.fixture
def admin(make_user):
    return make_user("admin@example.com", is_admin=True)


@pytest.fixture
def alice(make_user):
    return make_user("alice@example.com")


@pytest.fixture
def bob(make_user):
    return make_user("bob@example.com")


@pytest.fixture
def guest():
    return Client()


@pytest.fixture
def venue(alice):
    country = alice.post("/country/", {"name": "France"})
    city = alice.post("/city/", {"name": "Strasbourg", "country_id": country["id"]})
    return alice.post("/venue/", {"name": "La Laiterie", "city_id": city["id"]})


@pytest.fixture
def artist(alice):
    return alice.post("/artist/", {"name": "Justice"})


@pytest.fixture
def payload(venue, artist):
    """Minimal valid event."""
    return {
        "event_date": "2006-05-18",
        "comments": "private note",
        "venue_id": venue["id"],
        "concerts": [{"artist_id": artist["id"], "comments": "private concert note", "setlist": "D.A.N.C.E."}],
    }
