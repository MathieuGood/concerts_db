import pytest
from fastapi.testclient import TestClient

from main import app
from models.api_key import ApiKey
from models.event import Event

EVENING = {
    "date": "2006-05-18", "venue": "La Laiterie", "city": "Strasbourg", "country": "France",
    "artists": [{"name": "La Phaze"}, {"name": "Zion Train", "comment": "dub"}],
}


class Api:
    def __init__(self, client, scope="write"):
        self.key = client.post("/auth/keys", {"name": "Claude", "scope": scope})["key"]
        self.http = TestClient(app, headers={"Authorization": f"Bearer {self.key}"}, raise_server_exceptions=False)

    def __call__(self, method, path, status=200, **kwargs):
        r = self.http.request(method, path, **kwargs)
        assert r.status_code == status, r.text
        return r.json()["data"] if status in (200, 409) else r.json()["message"]

    def save(self, status=200, **body):
        return self("POST", "/v1/events", status, json=body)


@pytest.fixture
def api(alice):
    return Api(alice)


def issues(data):
    return [(i["field"], i["reason"]) for i in data["issues"]]


def test_one_call_creates_everything_and_is_idempotent(api):
    first = api.save(**EVENING)
    assert first["status"] == "created"
    assert first["event"]["city"] == "Strasbourg"
    again = api.save(**EVENING)
    assert (again["status"], again["changes"]) == ("unchanged", [])
    assert again["event"] == first["event"]


def test_adding_an_artist_keeps_the_rest(api):
    before = api.save(**EVENING)["event"]
    r = api.save(date="2006-05-18", venue="la laiterie", artists=[{"name": "Justice", "comment": "DJ set"}])
    assert r["status"] == "updated"
    assert r["event"]["artists"][:2] == before["artists"]
    assert r["event"]["artists"][2]["comment"] == "DJ set"
    assert api("GET", f"/v1/events/{before['id']}") == r["event"]


def test_similar_name_writes_nothing_until_confirmed(api, db):
    api.save(**EVENING)
    body = dict(date="2007-01-01", venue="La Laiterie", artists=[{"name": "Zion Trains"}, {"name": "Nouveau"}])
    r = api.save(409, **body)
    assert issues(r) == [("artist", "similar")]
    assert r["issues"][0]["candidates"][0]["name"] == "Zion Train"
    assert db.query(Event).count() == 1
    assert "Nouveau" not in [a["name"] for a in api.http.get("/artist/").json()["data"]]
    assert api.save(**body, confirm_new=["Zion Trains"])["status"] == "created"


def test_accent_variant_is_offered_not_duplicated(api):
    api.save(**{**EVENING, "artists": [{"name": "Bénabar"}]})
    r = api.save(409, date="2006-05-18", venue="La Laiterie", artists=[{"name": "Benabar"}])
    assert issues(r) == [("artist", "similar")]


def test_same_venue_name_in_two_cities_is_ambiguous(api):
    api.save(**EVENING)
    api.save(**{**EVENING, "city": "Lyon"})
    r = api.save(409, date="2010-01-01", venue="La Laiterie", artists=[{"name": "La Phaze"}])
    assert issues(r) == [("venue", "ambiguous")]
    venue_id = r["issues"][0]["candidates"][1]["id"]
    ok = api.save(date="2010-01-01", venue_id=venue_id, artists=[{"name": "La Phaze"}])
    assert ok["event"]["city"] == "Lyon"


def test_new_places_need_their_parents(api):
    base = dict(date="2010-01-01", venue="Olympia", artists=[{"name": "X"}])
    assert issues(api.save(409, **base)) == [("city", "missing")]
    assert issues(api.save(409, **base, city="Paris")) == [("country", "missing")]


def test_filled_values_need_overwrite(api):
    api.save(**EVENING)
    change = dict(date="2006-05-18", venue="La Laiterie", artists=[{"name": "Zion Train", "comment": "live"}])
    assert issues(api.save(409, **change)) == [("commentaire de Zion Train", "conflict")]
    r = api.save(**change, overwrite=True)
    assert r["event"]["artists"][1]["comment"] == "live"


def test_dry_run_writes_nothing(api, db):
    r = api.save(**EVENING, dry_run=True, festival={"name": "Artefacts"}, attendees=["Jean Bon"])
    assert r["status"] == "created" and r["event"]["id"] is None
    assert db.query(Event).count() == 0
    assert api.http.get("/artist/").json()["data"] == []
    real = api.save(**EVENING, festival={"name": "Artefacts"}, attendees=["Jean Bon"])
    assert real["changes"] == r["changes"]
    assert real["event"]["festival"] == "Artefacts 2006"
    assert real["event"]["attendees"] == ["Jean Bon"]


def test_setlist_and_missing_setlist_filter(api):
    api.save(**EVENING)
    assert api("GET", "/v1/events?missing_setlist=true")["total"] == 1
    r = api.save(date="2006-05-18", venue="La Laiterie", artists=[
        {"name": "La Phaze", "setlist": ["Un", " Deux\n", ""]}, {"name": "Zion Train", "setlist": ["Trois"]}])
    assert r["event"]["artists"][0]["setlist"] == ["Un", "Deux"]
    assert api("GET", "/v1/events?missing_setlist=true")["total"] == 0


def test_search(api):
    api.save(**EVENING)
    api.save(**{**EVENING, "date": "2008-01-01", "artists": [{"name": "Bénabar"}]})
    def found(q):
        return [e["date"] for e in api("GET", f"/v1/events?{q}")["events"]]
    assert found("") == ["2008-01-01", "2006-05-18"]
    assert found("artist=benabar") == ["2008-01-01"]
    assert found("date=2006-05-18") == ["2006-05-18"]
    assert found("date_from=2007-01-01&venue=laiterie") == ["2008-01-01"]
    assert found("city=paris") == []


def test_another_event_the_same_day_is_reported(api):
    api.save(**EVENING)
    r = api.save(**{**EVENING, "venue": "Molodoï"})
    assert len(r["warnings"]) == 1


def test_unknown_fields_are_refused(api):
    assert "champ inconnu" in api.save(422, **EVENING, artist="Justice")


def test_scopes(alice, admin):
    read, write, full = Api(alice, "read"), Api(alice), Api(alice, "delete")
    read.save(403, **EVENING)
    event = write.save(**EVENING)["event"]
    path = f"/v1/events/{event['id']}"
    assert read("GET", path) == event
    write("DELETE", path, 403)
    # An admin's key stays limited to the admin's own events.
    Api(admin, "delete")("GET", path, 404)
    Api(admin, "delete")("DELETE", path, 404)
    left = full("DELETE", f"{path}/concerts/{event['artists'][0]['concert_id']}")
    assert [a["name"] for a in left["artists"]] == ["Zion Train"]
    full("DELETE", f"{path}/concerts/{left['artists'][0]['concert_id']}", 400)
    full("DELETE", path)
    full("GET", path, 404)
    assert len(alice.get("/auth/keys/log")) == 3


def test_keys_are_hashed_private_and_revocable(api, alice, bob, guest, admin, db):
    row = db.query(ApiKey).one()
    assert api.key not in (row.key_hash, row.name)
    listed = alice.get("/auth/keys")
    assert "key" not in listed[0] and "key_hash" not in listed[0]
    assert bob.get("/auth/keys") == []
    bob.delete(f"/auth/keys/{row.id}", 404)
    guest.get("/auth/keys", 401)
    guest.get("/v1/events", 401)
    # A key opens nothing but /v1, and a session token does not open /v1.
    for path in ("/auth/me", "/auth/keys", "/attendee/", "/admin/users"):
        assert api.http.get(path).status_code == 401
    alice.get("/v1/events", 401)
    alice.delete(f"/auth/keys/{row.id}")
    api("GET", "/v1/events", 401)


def test_deleting_a_user_deletes_their_keys(admin, bob):
    key = Api(bob)
    admin.delete(f"/admin/users/{bob.id}")
    key("GET", "/v1/events", 401)


def test_patch_replaces_only_what_is_given(api, alice):
    before = api.save(**EVENING, attendees=["Jean Bon", "Ann Onym"], festival={"name": "Artefacts"})["event"]
    path = f"/v1/events/{before['id']}"
    body = {"date": "2007-02-10", "remove_attendees": ["jean bon"], "artists": [{"name": "Zion Train", "comment": "live"}]}
    dry = api("PATCH", path, json={**body, "dry_run": True})
    assert api("GET", path) == before
    r = api("PATCH", path, json=body)
    assert (r["status"], r["changes"]) == ("updated", dry["changes"])
    after = api("GET", path)
    assert after["date"] == "2007-02-10" and after["attendees"] == ["Ann Onym"]
    assert after["artists"][1]["comment"] == "live"
    for field in ("venue", "festival", "comment", "name"):
        assert after[field] == before[field]
    # The replaced values can be found again in the log.
    log = alice.get("/auth/keys/log")[0]["changes"]
    assert "2006-05-18" in log and "dub" in log


def test_patch_venue_and_nulls(api):
    event = api.save(**EVENING, name="Soirée", festival={"name": "Artefacts"})["event"]
    path = f"/v1/events/{event['id']}"
    assert issues(api("PATCH", path, 409, json={"venue": "Molodoï"})) == [("city", "missing")]
    api("PATCH", path, 422, json={"city": "Strasbourg"})
    r = api("PATCH", path, json={"venue": "Molodoï", "city": "Strasbourg", "name": None, "festival": None})
    assert (r["event"]["venue"], r["event"]["name"], r["event"]["festival"]) == ("Molodoï", None, None)
    assert api("PATCH", path, json={"venue": "molodoï"})["status"] == "unchanged"
    assert api("GET", path) == r["event"]


def test_patch_refusals_write_nothing(api, bob):
    first = api.save(**EVENING)["event"]
    second = api.save(**{**EVENING, "date": "2008-01-01"})["event"]
    path = f"/v1/events/{second['id']}"
    assert "n° " in api("PATCH", path, 400, json={"date": first["date"]})
    r = api("PATCH", path, 409, json={"date": "2009-01-01", "remove_attendees": ["Personne"]})
    assert issues(r) == [("remove_attendees", "missing")]
    assert api("GET", path) == second
    Api(bob)("PATCH", path, 404, json={"date": "2009-01-01"})
    Api(bob, "read")("PATCH", path, 403, json={"date": "2009-01-01"})


def test_names(api, alice, bob):
    event = api.save(**EVENING, attendees=["Jean Bon"], festival={"name": "Artefacts"})["event"]
    for kind in ("artists", "venues", "cities", "countries", "festivals", "attendees"):
        assert all(n["used"] == 1 for n in api("GET", f"/v1/names/{kind}"))
    phaze = api("GET", "/v1/names/artists?q=phaze")[0]
    path = f"/v1/names/artists/{phaze['id']}"
    assert api("PATCH", path, json={"name": "La Phâze"})["name"] == "La Phâze"
    assert api("GET", f"/v1/events/{event['id']}")["artists"][0]["name"] == "La Phâze"
    assert "existe déjà" in api("PATCH", path, 400, json={"name": "zion train"})
    api("PATCH", path, 422, json={"year": 2006})
    api("PATCH", path, 422, json={})
    assert len(alice.get("/auth/keys/log")) == 2  # refusals are not logged
    festival = api("GET", "/v1/names/festivals")[0]
    r = api("PATCH", f"/v1/names/festivals/{festival['id']}", json={"year": 2007})
    assert (r["name"], r["detail"]) == ("Artefacts", "2007")
    # People stay private.
    jean = api("GET", "/v1/names/attendees")[0]
    assert Api(bob)("GET", "/v1/names/attendees") == []
    Api(bob)("PATCH", f"/v1/names/attendees/{jean['id']}", 404, json={"name": "X"})
    assert api("PATCH", f"/v1/names/attendees/{jean['id']}", json={"name": "Jean Bonneau"})["name"] == "Jean Bonneau"


def test_only_unused_names_can_be_deleted(alice, artist):
    full = Api(alice, "delete")
    full.save(**EVENING)
    used = full("GET", "/v1/names/artists?q=phaze")[0]
    assert "encore utilisé" in full("DELETE", f"/v1/names/artists/{used['id']}", 400)
    Api(alice)("DELETE", f"/v1/names/artists/{artist['id']}", 403)
    assert full("DELETE", f"/v1/names/artists/{artist['id']}")["name"] == "Justice"
    assert full("GET", "/v1/names/artists?q=justice") == []
