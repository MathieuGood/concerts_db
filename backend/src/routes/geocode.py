"""Finding the position of an address, with OpenStreetMap's Nominatim.

Goes through the server to respect its usage policy: identified client, one request per second,
answers kept. It forbids searching at each key press.
"""
import json
import threading
import time
import urllib.parse
import urllib.request
from functools import lru_cache
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query

from auth.dependencies import get_current_user
from schemas.position import GeocodeResult
from schemas.response import ApiResponse

router = APIRouter()

URL = "https://nominatim.openstreetmap.org/search?"
_lock = threading.Lock()


def _address(place: dict) -> str:
    """13 Rue du Hohwald, 67000 Strasbourg"""
    a = place.get("address", {})
    street = " ".join(filter(None, [a.get("house_number"), a.get("road") or a.get("pedestrian") or a.get("square")]))
    town = a.get("city") or a.get("town") or a.get("village") or a.get("municipality") or ""
    return ", ".join(filter(None, [street, " ".join(filter(None, [a.get("postcode"), town]))]))


@lru_cache(maxsize=500)
def search(q: str) -> tuple[GeocodeResult, ...]:
    query = urllib.parse.urlencode({"q": q, "format": "jsonv2", "addressdetails": 1, "limit": 5, "accept-language": "fr"})
    request = urllib.request.Request(URL + query, headers={"User-Agent": "concerts-db/1.0"})
    with _lock:
        with urllib.request.urlopen(request, timeout=10) as response:
            places = json.load(response)
        time.sleep(1)
    return tuple(
        GeocodeResult(
            label=place["display_name"], address=_address(place),
            latitude=round(float(place["lat"]), 6), longitude=round(float(place["lon"]), 6),
        )
        for place in places
    )


@router.get("/geocode", response_model=ApiResponse[List[GeocodeResult]], dependencies=[Depends(get_current_user)])
def geocode(q: str = Query(min_length=2, max_length=300)):
    try:
        return ApiResponse(success=True, data=list(search(" ".join(q.split()))))
    except (OSError, ValueError, KeyError):
        raise HTTPException(status_code=502, detail="La recherche d'adresses ne répond pas. Réessayez plus tard.")
