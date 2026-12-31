import io
import json
import urllib.request

import pytest
from sqlalchemy import text

from database.database import add_missing_columns, engine
from models.base import Base
from routes import geocode
from test_v1 import EVENING, Api

PLACE = {"address": "13 rue du Hohwald, 67000 Strasbourg", "latitude": 48.57595, "longitude": 7.72907}


def place_of(row):
    return {k: row[k] for k in PLACE}


def test_place_of_a_venue(alice, venue, payload, guest):
    path, base = f"/venue/{venue['id']}", {"name": venue["name"], "city_id": venue["city_id"]}
    assert place_of(venue) == dict.fromkeys(PLACE)
    assert place_of(alice.put(path, {**base, **PLACE})) == PLACE
    # Renaming a venue does not lose its place.
    assert place_of(alice.put(path, base)) == PLACE
    alice.post("/event/", payload)
    assert place_of(guest.get("/event/")[0]["venue"]) == PLACE
    assert place_of(alice.put(path, {**base, **dict.fromkeys(PLACE)})) == dict.fromkeys(PLACE)


@pytest.mark.parametrize("bad", [{"latitude": 48.5}, {"latitude": 91, "longitude": 0}, {"latitude": 48.5, "longitude": None}])
def test_bad_positions_are_refused(alice, venue, bad):
    alice.put(f"/venue/{venue['id']}", {"name": "x", "city_id": venue["city_id"], **bad}, 422)


def test_position_of_a_city(alice, venue):
    city = venue["city"]
    body = {"name": city["name"], "country_id": city["country_id"], "latitude": 48.58, "longitude": 7.75}
    assert alice.put(f"/city/{city['id']}", body)["latitude"] == 48.58


def test_v1_places(alice):
    api = Api(alice)
    venue_id = api.save(**EVENING)["event"]["venue_id"]
    path = f"/v1/names/venues/{venue_id}"
    after = api("PATCH", path, json=PLACE)
    assert place_of(after) == PLACE and after["name"] == "La Laiterie"
    assert place_of(api("PATCH", path, json={"name": "La Laiterie Artefact"})) == PLACE
    assert api("GET", "/v1/names/venues")[0]["address"] == PLACE["address"]
    log = alice.get("/auth/keys/log")
    assert "13 rue du Hohwald" in log[1]["changes"] and "avant : None" in log[1]["changes"]
    artist = api("GET", "/v1/names/artists")[0]
    api("PATCH", f"/v1/names/artists/{artist['id']}", 422, json=PLACE)
    city = api("GET", "/v1/names/cities")[0]
    api("PATCH", f"/v1/names/cities/{city['id']}", 422, json={"address": "x"})
    assert api("PATCH", f"/v1/names/cities/{city['id']}", json={"latitude": 1, "longitude": 2})["longitude"] == 2


def test_columns_are_added_to_an_existing_database(alice, venue):
    with engine.begin() as connection:
        for column in PLACE:
            connection.execute(text(f"ALTER TABLE venues DROP COLUMN {column}"))
    add_missing_columns(Base.metadata)
    add_missing_columns(Base.metadata)
    assert alice.get("/venue/") == [venue]


def test_geocode(alice, guest, monkeypatch):
    found = [{"display_name": "La Laiterie, Strasbourg, France", "lat": "48.5759512", "lon": "7.7290701", "address": {
        "house_number": "13", "road": "Rue du Hohwald", "postcode": "67000", "city": "Strasbourg"}}]
    calls = []

    def urlopen(request, timeout):
        calls.append(request.full_url)
        return io.BytesIO(json.dumps(found).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(geocode.time, "sleep", lambda _: None)
    geocode.search.cache_clear()
    guest.get("/geocode?q=laiterie", 401)
    for q in ("La Laiterie, Strasbourg", "La  Laiterie, Strasbourg"):
        [result] = alice.get(f"/geocode?q={q}")
        assert result["address"] == "13 Rue du Hohwald, 67000 Strasbourg" and result["latitude"] == 48.575951
    assert len(calls) == 1

    def down(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(urllib.request, "urlopen", down)
    alice.get("/geocode?q=ailleurs", 502)
