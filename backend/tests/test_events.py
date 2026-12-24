import pytest
from sqlalchemy import text

from models.concert import Concert
from models.event import Event


def _attendee(client, firstname):
    return client.post("/attendee/", {"firstname": firstname, "lastname": "X"})["id"]


@pytest.mark.parametrize(
    "change, status",
    [
        ({"venue_id": 999}, 404),
        ({"festival_id": 999}, 404),
        ({"concerts": [{"artist_id": 999, "comments": ""}]}, 404),
        ({"attendees_ids": [999]}, 403),
    ],
)
def test_invalid_reference_writes_nothing(alice, payload, db, change, status):
    alice.post("/event/", payload | change, status)
    assert db.query(Event).count() == 0

    event = alice.post("/event/", payload)
    alice.put(f"/event/{event['id']}", payload | {"name": "changed"} | change, status)
    assert alice.get(f"/event/{event['id']}") == event


def test_attendee_ids_are_deduplicated(alice, payload):
    a = _attendee(alice, "Ann")
    event = alice.post("/event/", payload | {"attendees_ids": [a, a]})
    assert [x["id"] for x in event["attendees"]] == [a]
    event = alice.put(f"/event/{event['id']}", payload | {"attendees_ids": [a, a]})
    assert [x["id"] for x in event["attendees"]] == [a]


def test_same_date_and_venue_is_a_conflict(alice, bob, payload):
    alice.post("/event/", payload)
    assert alice.post("/event/", payload, 409) == "Un concert existe déjà dans cette salle le 18/05/2006."
    bob.post("/event/", payload)
    other = alice.post("/event/", payload | {"event_date": "2007-01-01"})
    alice.put(f"/event/{other['id']}", payload, 409)


def test_update_keeps_concert_ids_and_cannot_hijack(alice, payload, artist, db):
    first = alice.post("/event/", payload)
    second = alice.post("/event/", payload | {"event_date": "2007-01-01"})
    kept, foreign = second["concerts"][0]["id"], first["concerts"][0]["id"]
    concerts = [{"id": i, "artist_id": artist["id"], "comments": str(i)} for i in (kept, foreign)]
    updated = alice.put(f"/event/{second['id']}", payload | {"event_date": "2007-01-01", "concerts": concerts})
    ids = [c["id"] for c in updated["concerts"]]
    assert ids[0] == kept and foreign not in ids and ids == sorted(ids)
    assert alice.get(f"/event/{first['id']}") == first
    alice.put(f"/event/{second['id']}", payload | {"event_date": "2007-01-01", "concerts": []})
    assert db.query(Concert).count() == 1


def test_admin_edits_and_deletes_for_the_owner(alice, admin, payload):
    mine, theirs = _attendee(admin, "Admin friend"), _attendee(alice, "Alice friend")
    event = alice.post("/event/", payload)
    path = f"/event/{event['id']}"
    admin.put(path, payload | {"attendees_ids": [mine]}, 403)
    updated = admin.put(path, payload | {"name": "fixed", "attendees_ids": [theirs]})
    assert updated["name"] == "fixed" and updated["user_id"] == alice.id
    assert [a["id"] for a in updated["attendees"]] == [theirs]
    admin.delete(path)
    alice.get(path, 404)


def test_others_cannot_edit_or_delete(alice, bob, guest, payload):
    path = f"/event/{alice.post('/event/', payload)['id']}"
    bob.put(path, payload, 403)
    bob.delete(path, 403)
    guest.delete(path, 401)
    bob.delete("/event/999", 404)
    bob.put("/event/999", payload, 404)
    alice.get(path)


def test_private_fields(alice, bob, admin, guest, payload):
    event = alice.post("/event/", payload | {"attendees_ids": [_attendee(alice, "Ann")]})
    path = f"/event/{event['id']}"
    for reader in (bob, guest):
        for seen in (reader.get(path), reader.get("/event/")[0]):
            assert seen["comments"] == "" and seen["attendees"] == []
            assert seen["concerts"][0]["comments"] == ""
            assert seen["concerts"][0]["setlist"] == "D.A.N.C.E."
    for reader in (alice, admin):  # read after the others: stripping was not persisted
        for seen in (reader.get(path), reader.get("/event/")[0]):
            assert seen["comments"] == "private note" and len(seen["attendees"]) == 1
            assert seen["concerts"][0]["comments"] == "private concert note"


def test_ownerless_event_is_listed_and_editable_by_admin_only(alice, admin, guest, payload, db):
    event = alice.post("/event/", payload)
    db.execute(text("UPDATE events SET user_id = NULL"))
    db.commit()
    path = f"/event/{event['id']}"
    assert guest.get("/event/")[0]["user_id"] is None
    assert alice.get(path)["comments"] == ""
    alice.put(path, payload, 403)
    assert admin.put(path, payload | {"name": "x"})["user_id"] is None


def test_attendees_without_owner(alice, admin, payload, db):
    """Left by old imports: they can stay on their event, or be removed, but not be added to another one."""
    ann, bo = _attendee(alice, "Ann"), _attendee(alice, "Bo")
    path = f"/event/{alice.post('/event/', payload | {'attendees_ids': [ann]})['id']}"
    db.execute(text("UPDATE attendees SET user_id = NULL WHERE id = :id"), {"id": ann})
    db.commit()
    for editor in (alice, admin):
        saved = editor.put(path, payload | {"attendees_ids": [ann, bo]})
        assert {a["id"] for a in saved["attendees"]} == {ann, bo}
    alice.post("/event/", payload | {"event_date": "2007-01-01", "attendees_ids": [ann]}, 403)
    alice.put(path, payload)
    alice.put(path, payload | {"attendees_ids": [ann]}, 403)


def test_admin_adds_own_people_to_an_ownerless_event(alice, admin, payload, db):
    ann, mine = _attendee(alice, "Ann"), _attendee(admin, "Bo")
    path = f"/event/{alice.post('/event/', payload | {'attendees_ids': [ann]})['id']}"
    db.execute(text("UPDATE events SET user_id = NULL"))
    db.commit()
    saved = admin.put(path, payload | {"attendees_ids": [ann, mine]})
    assert {a["id"] for a in saved["attendees"]} == {ann, mine}


def test_leftover_table_does_not_look_like_a_conflict(alice, payload, db):
    event = alice.post("/event/", payload)
    db.execute(text("CREATE TABLE photos (id INTEGER PRIMARY KEY, concert_id INTEGER REFERENCES concerts (id))"))
    db.execute(text("INSERT INTO photos SELECT 1, id FROM concerts"))
    db.commit()
    try:
        assert "encore utilisée" in alice.put(f"/event/{event['id']}", payload | {"concerts": []}, 400)
        alice.delete(f"/event/{event['id']}", 400)
    finally:
        db.execute(text("DROP TABLE photos"))
        db.commit()


def test_concerts_listed_by_id(alice, payload, artist):
    concerts = [{"artist_id": artist["id"], "comments": str(i)} for i in range(5)]
    alice.post("/event/", payload | {"concerts": concerts})
    assert [c["comments"] for c in alice.get("/event/")[0]["concerts"]] == list("01234")
