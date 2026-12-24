import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def _parent(alice, entity):
    """Extra fields needed to create an entity."""
    if entity not in ("city", "venue"):
        return {}
    country = alice.post("/country/", {"name": "Parent"})
    if entity == "city":
        return {"country_id": country["id"]}
    return {"city_id": alice.post("/city/", {"name": "Parent", "country_id": country["id"]})["id"]}


ENTITIES = ["artist", "country", "city", "venue", "festival"]


@pytest.mark.parametrize("entity", ENTITIES)
def test_names(alice, entity):
    extra = _parent(alice, entity)
    row = alice.post(f"/{entity}/", {"name": "  Émile_100% ", **extra})
    assert row["name"] == "Émile_100%"
    alice.post(f"/{entity}/", {"name": "   ", **extra}, 422)
    assert "existe déjà" in alice.post(f"/{entity}/", {"name": "éMILE_100%", **extra}, 400)

    other = alice.post(f"/{entity}/", {"name": "ÉmileX1005", **extra})  # not a wildcard match
    alice.put(f"/{entity}/{other['id']}", {"name": "émile_100%", **extra}, 400)
    alice.put(f"/{entity}/{other['id']}", {"name": " ", **extra}, 422)
    assert alice.put(f"/{entity}/{row['id']}", {"name": "ÉMILE_100%", **extra})["name"] == "ÉMILE_100%"


@pytest.mark.parametrize("entity", ENTITIES + ["attendee", "event"])
def test_delete(alice, entity, request):
    alice.delete(f"/{entity}/999", 404)
    if entity == "event":
        row = alice.post("/event/", request.getfixturevalue("payload"))
    elif entity == "attendee":
        row = alice.post("/attendee/", {"firstname": "Ann"})
    else:
        row = alice.post(f"/{entity}/", {"name": "Gone", **_parent(alice, entity)})
    alice.delete(f"/{entity}/{row['id']}")
    alice.get(f"/{entity}/{row['id']}", 404)


def test_delete_in_use_is_refused(alice, payload, venue, artist):
    festival = alice.post("/festival/", {"name": "Ohm"})
    attendee = alice.post("/attendee/", {"firstname": "Ann"})
    event = alice.post(
        "/event/", payload | {"festival_id": festival["id"], "attendees_ids": [attendee["id"]]}
    )
    paths = [
        f"/artist/{artist['id']}", f"/venue/{venue['id']}", f"/city/{venue['city_id']}",
        f"/country/{venue['city']['country_id']}", f"/festival/{festival['id']}", f"/attendee/{attendee['id']}",
    ]
    for path in paths:
        alice.delete(path, 400)
    assert len(alice.get(f"/event/{event['id']}")["concerts"]) == 1
    alice.delete(f"/event/{event['id']}")
    for path in paths:
        alice.delete(path)


def test_unknown_parent_is_404(alice):
    alice.post("/artist/", {"name": "A", "country_id": 999}, 404)
    alice.post("/city/", {"name": "A", "country_id": 999}, 404)
    alice.post("/venue/", {"name": "A", "city_id": 999}, 404)


def test_festival_years(alice):
    alice.post("/festival/", {"name": "Hellfest"})
    alice.post("/festival/", {"name": "HELLFEST", "year": None}, 400)
    f2006 = alice.post("/festival/", {"name": "Hellfest", "year": 2006})
    alice.post("/festival/", {"name": "hellfest", "year": 2006}, 400)
    alice.put(f"/festival/{f2006['id']}", {"name": "Hellfest", "year": None}, 400)
    for year in (0, 10_000, 10**30):
        alice.post("/festival/", {"name": "Hellfest", "year": year}, 422)


def test_attendee_names(alice, bob):
    ann = alice.post("/attendee/", {"firstname": " Ann ", "lastname": None})
    assert (ann["firstname"], ann["lastname"]) == ("Ann", "")
    alice.post("/attendee/", {"firstname": "ann", "lastname": " "}, 400)
    alice.post("/attendee/", {"firstname": " "}, 422)
    bob.post("/attendee/", {"firstname": "Ann"})
    alice.put(f"/attendee/{ann['id']}", {"firstname": "Ann", "lastname": "Lee"})


def test_already_duplicated_rows_stay_editable(alice, db):
    db.execute(text("INSERT INTO artists (id, name) VALUES (1, 'Foo'), (2, 'FOO'), (3, 'Foo ')"))
    db.execute(
        text("INSERT INTO attendees (id, firstname, lastname, user_id) VALUES (1, 'Bo', NULL, :u), (2, 'Bo', '', :u)"),
        {"u": alice.id},
    )
    db.commit()
    country = alice.post("/country/", {"name": "France"})["id"]
    for i, name in ((1, "Foo"), (2, "FOO"), (3, "Foo ")):
        assert alice.put(f"/artist/{i}", {"name": name, "country_id": country})["country_id"] == country
    for i in (1, 2):
        alice.put(f"/attendee/{i}", {"firstname": "Bo", "lastname": ""})


def test_foreign_keys_are_enforced(db):
    with pytest.raises(IntegrityError):
        db.execute(text("INSERT INTO cities (name, country_id) VALUES ('x', 999)"))


def test_validation_error_envelope(alice):
    assert alice.post("/artist/", {"name": " "}, 422) == "nom : ne peut pas être vide"
    assert "event_date" in alice.post("/event/", {}, 422)
