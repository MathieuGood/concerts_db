#!/usr/bin/env python3
"""Files of the concerts, from this computer, through the /v1 API. Standard library only.

    python3 tools/media.py add EVENT_ID FILE... [--kind poster|photo|video|ticket|other] [--caption TEXT]
                                                [--private | --public]
    python3 tools/media.py pull DIRECTORY       # backup: downloads the originals that are not there yet

The API key is read from ~/.config/concerts/api_key, or CONCERTS_API_KEY.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SITE = os.environ.get("CONCERTS_URL", "https://concerts.mathieubon.com")
CHUNK = 900 * 1024  # below the 1 MB limit of the server's nginx


def key() -> str:
    return os.environ.get("CONCERTS_API_KEY") or (Path.home() / ".config/concerts/api_key").read_text().strip()


def call(method: str, path: str, body=None):
    """Send a request to /v1, again if the network or the server fails for a moment."""
    headers = {"Authorization": f"Bearer {key()}", "User-Agent": "concerts-media"}
    if isinstance(body, bytes):
        headers["Content-Type"] = "application/octet-stream"
    elif body is not None:
        body, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    for delay in (1, 3, 10, 30, None):
        try:
            request = urllib.request.Request(f"{SITE}/api/v1{path}", body, headers, method=method)
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.load(response)
        except urllib.error.HTTPError as e:
            if e.code < 502 or e.code > 504 or delay is None:
                text = e.read().decode(errors="replace")
                try:
                    text = json.loads(text)["message"]
                except (ValueError, KeyError):
                    text = text[:200]
                sys.exit(f"Erreur {e.code} : {text}")
        except (urllib.error.URLError, TimeoutError) as e:
            if delay is None:
                sys.exit(f"Connexion impossible : {e}")
        time.sleep(delay)


def digest(path: Path) -> str:
    result = hashlib.sha256()  # hashlib.file_digest needs Python 3.11
    with path.open("rb") as f:
        while block := f.read(1 << 20):
            result.update(block)
    return result.hexdigest()


def add(event_id: int, path: Path, kind: str, caption: str, is_private) -> None:
    sha256, size = digest(path), path.stat().st_size
    if any(m["sha256"] == sha256 for m in call("GET", f"/events/{event_id}/media")["data"]):
        print(f"{path.name} : déjà dans le concert {event_id}")
        return
    body = {"filename": path.name, "size": size, "kind": kind, "caption": caption, "is_private": is_private}
    media_id = call("POST", f"/events/{event_id}/media", body)["data"]["id"]
    with path.open("rb") as f:
        while (offset := f.tell()) < size:
            chunk = f.read(CHUNK)
            # Not through call(): a chunk whose answer got lost must not be sent twice.
            call_chunk(media_id, offset, chunk)
    media = call("POST", f"/media/{media_id}/complete", {})["data"]
    if media["sha256"] != sha256:
        sys.exit(f"{path.name} : le fichier reçu est différent de l'original (n° {media_id})")
    print(f"{path.name} : ajouté, n° {media['id']}, {media['type']}, {'privé' if media['is_private'] else 'public'}")


def call_chunk(media_id: int, offset: int, chunk: bytes) -> None:
    url = f"{SITE}/api/v1/media/{media_id}/content?offset={offset}"
    headers = {"Authorization": f"Bearer {key()}", "Content-Type": "application/octet-stream", "User-Agent": "concerts-media"}
    for delay in (1, 3, 10, 30, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, chunk, headers, method="PUT"), timeout=120):
                return
        except (urllib.error.URLError, TimeoutError) as e:
            received = call("GET", f"/media/{media_id}")["data"]["received"]
            if received == offset + len(chunk):
                return
            if received != offset or (isinstance(e, urllib.error.HTTPError) and not 502 <= e.code <= 504):
                sys.exit(f"Envoi interrompu à {received} octets : {e}")
            time.sleep(delay)
    sys.exit("Envoi impossible.")


def pull(directory: Path) -> None:
    offset, new, known = 0, 0, 0
    while True:
        page = call("GET", f"/events?limit=100&offset={offset}")["data"]
        for event in page["events"]:
            for m in event["media"]:
                if m["status"] != "ready":
                    continue
                name = re.sub(r"[^\w.() -]", "_", m["filename"])[-150:]
                target = directory / f"{event['date']}_{event['id']}" / f"{m['id']}_{name}"
                if target.exists() and target.stat().st_size == m["size"]:
                    known += 1
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                partial = target.with_name(target.name + ".partial")
                with urllib.request.urlopen(SITE + m["original_url"], timeout=120) as source, partial.open("wb") as f:
                    while block := source.read(1 << 20):
                        f.write(block)
                if digest(partial) != m["sha256"]:
                    sys.exit(f"{target} : copie abîmée, recommencer")
                partial.rename(target)
                new += 1
        offset += 100
        if offset >= page["total"]:
            break
    print(f"{new} fichier(s) copié(s), {known} déjà là : {directory}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("add")
    p.add_argument("event_id", type=int)
    p.add_argument("files", type=Path, nargs="+")
    p.add_argument("--kind", choices=["poster", "photo", "video", "ticket", "other"], default="other")
    p.add_argument("--caption", default="")
    privacy = p.add_mutually_exclusive_group()
    privacy.add_argument("--private", dest="is_private", action="store_true", default=None)
    privacy.add_argument("--public", dest="is_private", action="store_false")
    p = commands.add_parser("pull")
    p.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "add":
        for file in args.files:
            add(args.event_id, file, args.kind, args.caption, args.is_private)
    else:
        pull(args.directory)
