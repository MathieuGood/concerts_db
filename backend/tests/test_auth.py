import bcrypt
import pytest
from jose import jwt
from sqlalchemy import text

from conftest import PASSWORD, Client
from models.attendee import Attendee
from models.user import User


def _with_token(token):
    client = Client()
    client.http.headers["Authorization"] = f"Bearer {token}"
    return client


def _login(guest, email, password, status=200):
    return guest.post("/auth/login", {"email": email, "password": password}, status)


def test_missing_or_bad_token_is_401(alice, guest):
    guest.get("/auth/me", 401)
    _with_token("garbage").get("/auth/me", 401)
    old_style = jwt.encode({"sub": str(alice.id), "exp": 4102444800}, "test", algorithm="HS256")
    _with_token(old_style).get("/auth/me", 401)
    assert _with_token(old_style).get("/event/") == []  # public pages still work, as a guest


def test_token_dies_with_the_password(alice, admin):
    fresh = alice.put("/auth/change-password", {"current_password": PASSWORD, "new_password": "new"})
    alice.get("/auth/me", 401)
    alice = _with_token(fresh["access_token"])
    alice.get("/auth/me")
    admin.put(f"/admin/users/{fresh['id']}/password", {"new_password": "other"})
    alice.get("/auth/me", 401)


def test_token_does_not_survive_id_reuse(admin, alice):
    admin.delete(f"/admin/users/{alice.id}")
    new = admin.post("/admin/users", {"email": "new@example.com", "password": PASSWORD})
    assert new["id"] == alice.id
    alice.get("/auth/me", 401)


def test_long_passwords(admin, guest, db):
    for too_long in ("x" * 73, "é" * 37):
        admin.post("/admin/users", {"email": "l@example.com", "password": too_long}, 422)
        admin.put(f"/admin/users/{admin.id}/password", {"new_password": too_long}, 422)
        admin.put("/auth/change-password", {"current_password": PASSWORD, "new_password": too_long}, 422)
        _login(guest, "admin@example.com", too_long, 401)
    admin.post("/admin/users", {"email": "l@example.com", "password": "x" * 72})
    _login(guest, "l@example.com", "x" * 72)
    # Set by an older bcrypt, which silently truncated.
    legacy = "é" * 50
    db.query(User).filter(User.email == "l@example.com").one().hashed_password = bcrypt.hashpw(
        legacy.encode()[:72], bcrypt.gensalt(4)
    ).decode()
    db.commit()
    _login(guest, "l@example.com", legacy)


def test_email_is_case_insensitive(admin, guest):
    admin.post("/admin/users", {"email": "Some.One@Example.com", "password": PASSWORD})
    _login(guest, "some.one@example.COM", PASSWORD)
    admin.post("/admin/users", {"email": "SOME.ONE@example.com", "password": PASSWORD}, 400)


def test_user_with_events_cannot_be_deleted(alice, admin, payload):
    event = alice.post("/event/", payload)
    assert "a encore des concerts" in admin.delete(f"/admin/users/{alice.id}", 400)
    alice.get("/auth/me")
    alice.delete(f"/event/{event['id']}")
    admin.delete(f"/admin/users/{alice.id}")


def test_unused_attendees_go_with_their_user(alice, bob, admin, payload, db):
    ann = alice.post("/attendee/", {"firstname": "Ann"})
    bob.post("/attendee/", {"firstname": "Ann"})
    event = alice.post("/event/", payload | {"attendees_ids": [ann["id"]]})
    db.execute(text("UPDATE events SET user_id = NULL"))  # someone else's event now refers to Ann
    db.commit()
    assert "encore liées" in admin.delete(f"/admin/users/{alice.id}", 400)
    admin.delete(f"/event/{event['id']}")
    admin.delete(f"/admin/users/{alice.id}")
    assert [a.user_id for a in db.query(Attendee)] == [bob.id]


def test_validation_messages(admin):
    user = {"email": "x", "password": PASSWORD}
    assert admin.post("/admin/users", user, 422) == "e-mail : adresse e-mail invalide"
    user = {"email": "l@example.com", "password": "x" * 73}
    assert admin.post("/admin/users", user, 422) == "mot de passe : 72 octets au maximum"
