"""Files attached to the events, on disk.

    originals/<original_token>       what was received, byte for byte; never modified
    display/<token>.webp|.mp4|.m4a   what the app shows, playable everywhere and without metadata
    display/<token>_thumb.webp

The metadata of a phone photo or video says where it was taken. It stays in the original, which only
the owner can read; the display copies do not have it. They can always be made again from the original.
"""
import hashlib
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import imageio_ffmpeg
import pillow_heif
import pypdfium2
from PIL import Image, ImageOps

from config import Config

pillow_heif.register_heif_opener()

MAX_SIZE = 4 * 1024**3
FREE_SPACE_KEPT = 1024**3
FULL, THUMB = 2000, 480  # longest side of the images, in pixels
VIDEO_SIDE = 1920
MAX_COPIED_BITRATE = 8000  # kb/s: above, a video is encoded again so that it can be played on a phone network
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "HEIF", "AVIF", "TIFF", "BMP")
# Formats that only read the file itself: a playlist disguised as a video could make ffmpeg open other files.
FFMPEG_INPUT = ["-protocol_whitelist", "file", "-format_whitelist",
                "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,asf,flv,mpeg,mpegts,mpegvideo,mp3,wav,flac,ogg,aac,amr,aiff,caf"]

HDR_TO_SDR = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
              "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv")


@dataclass
class Display:
    """What could be made out of an original."""

    type: str = "file"
    display: str = ""
    has_thumb: bool = False
    width: Optional[int] = None
    height: Optional[int] = None
    duration: Optional[float] = None


def new_token() -> str:
    return secrets.token_hex(16)


def original_path(token: str) -> Path:
    return Config.MEDIA_DIR / "originals" / token


def display_path(name: str) -> Path:
    return Config.MEDIA_DIR / "display" / name


# ── Receiving ─────────────────────────────────────────────────────────────────
def has_room(size: int) -> bool:
    Config.MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    # Twice: the display copy of a video can be about as large as the original.
    return shutil.disk_usage(Config.MEDIA_DIR).free > 2 * size + FREE_SPACE_KEPT


def received(original_token: str) -> int:
    path = original_path(original_token)
    return path.stat().st_size if path.exists() else 0


def append(original_token: str, chunk: bytes) -> None:
    path = original_path(original_token)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as f:
        f.write(chunk)


def sha256(original_token: str) -> str:
    path = original_path(original_token)
    if not path.exists():  # an empty file
        append(original_token, b"")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


# ── Names ─────────────────────────────────────────────────────────────────────
def add_names(token: str, original_token: str) -> tuple[str, str]:
    """Give the files a second name. Removing the first one makes the links given so far stop working."""
    token_2, original_token_2 = new_token(), new_token()
    os.link(original_path(original_token), original_path(original_token_2))
    for path in display_path("").glob(f"{token}*"):
        os.link(path, path.with_name(path.name.replace(token, token_2)))
    return token_2, original_token_2


def remove(tokens: list[tuple[str, str]]) -> None:
    """Delete the files of (token, original_token) pairs."""
    for token, original_token in tokens:
        original_path(original_token).unlink(missing_ok=True)
        for path in display_path("").glob(f"{token}*"):
            path.unlink(missing_ok=True)


# ── Recognising what could not be read ────────────────────────────────────────
MEDIA_EXTENSIONS = (".heic", ".heif", ".avif", ".dng", ".cr2", ".cr3", ".nef", ".arw", ".raf", ".orf", ".rw2", ".insp", ".insv")
MEDIA_STARTS = (b"\xff\xd8\xff", b"\x89PNG", b"GIF8", b"RIFF", b"II*\0", b"MM\0*", b"\x1a\x45\xdf\xa3", b"ID3", b"OggS", b"fLaC")


def looks_like_media(original_token: str, filename: str) -> bool:
    """An image, video or sound, going by its name or its first bytes, even damaged."""
    guess = mimetypes.guess_type(filename)[0] or ""
    if guess.startswith(("image/", "video/", "audio/")) or filename.lower().endswith(MEDIA_EXTENSIONS):
        return True
    path = original_path(original_token)
    if not path.is_file():
        return False
    with path.open("rb") as f:
        start = f.read(12)
    return start.startswith(MEDIA_STARTS) or start[4:8] == b"ftyp"


# PDFium crashes the whole server when used by two threads at once.
_pdf_lock = threading.Lock()


# ── Display copies ────────────────────────────────────────────────────────────
def _save_images(source: Image.Image, token: str, full: bool = True) -> tuple[int, int]:
    """Write the thumbnail, and the large version if asked. Return the size of the large one."""
    image = ImageOps.exif_transpose(source)
    image = image.convert("RGBA" if image.has_transparency_data else "RGB")
    profile = image.info.get("icc_profile")
    image.thumbnail((FULL, FULL))
    size = image.size
    # exif / xmp: Pillow would otherwise copy those of the original.
    if full:
        image.save(display_path(f"{token}.webp"), "WEBP", quality=85, exif=b"", xmp=b"", icc_profile=profile)
    image.thumbnail((THUMB, THUMB))
    image.save(display_path(f"{token}_thumb.webp"), "WEBP", quality=80, exif=b"", xmp=b"", icc_profile=profile)
    return size


def _image(path: Path, token: str) -> Optional[Display]:
    try:
        with Image.open(path, formats=IMAGE_FORMATS) as source:
            width, height = _save_images(source, token)
    except Exception:  # Pillow raises almost anything on a damaged file
        return None
    return Display("image", "webp", True, width, height)


def is_pdf(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as f:
        return f.read(1024).lstrip().startswith(b"%PDF-")


def _pdf(path: Path, token: str) -> Optional[Display]:
    if not is_pdf(path):
        return None
    try:
        with _pdf_lock, pypdfium2.PdfDocument(path) as document:
            page = document[0]
            scale = min(FULL / max(page.get_size()), 4)
            width, height = _save_images(page.render(scale=scale).to_pil(), token)
    except Exception:  # still a PDF, only without a preview
        return Display("pdf")
    return Display("pdf", "webp", True, width, height)


def _ffmpeg(*args) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["nice", "-n", "15", imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-y", *map(str, args)],
        capture_output=True, text=True, errors="replace",
    )


def _duration(text: str) -> Optional[float]:
    found = re.search(r"^\s*Duration: (\d+):(\d+):([\d.]+)", text, re.MULTILINE)
    return int(found[1]) * 3600 + int(found[2]) * 60 + float(found[3]) if found else None


def _av(path: Path, token: str) -> Optional[Display]:
    """Video or sound."""
    source = [*FFMPEG_INPUT, "-i", path]
    info = _ffmpeg(*source).stderr
    # A cover picture inside a music file is announced as a video stream.
    # Only the lines about the streams: a title can contain "Video:" too.
    streams = [line for line in info.splitlines() if re.match(r"\s*Stream #", line)]
    video = next((line for line in streams if " Video: " in line and "attached pic" not in line), None)
    if not video and not any(" Audio: " in line for line in streams):
        return None

    kind, extension = ("video", "mp4") if video else ("audio", "m4a")
    output = display_path(f"{token}.{extension}")
    partial = output.with_suffix(f".partial.{extension}")
    # Only the first picture and sound streams: phones add others, with the position among them.
    clean = ["-map_metadata", "-1", "-map_metadata:s:v", "-1", "-map_metadata:s:a", "-1", "-map_chapters", "-1",
             "-fflags", "+bitexact", "-movflags", "+faststart"]
    sound = ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "160k", "-ac", "2"]
    ok = False
    if video:
        sides = re.search(r"(\d{2,5})x(\d{2,5})", video)
        bitrate = re.search(r"bitrate: (\d+) kb/s", info)
        playable = (
            "h264" in video and "yuv420p" in video and "yuv420p10" not in video
            and sides and max(int(sides[1]), int(sides[2])) <= VIDEO_SIDE
            and bitrate and int(bitrate[1]) <= MAX_COPIED_BITRATE
        )
        if playable:
            ok = _ffmpeg(*source, "-map", "0:v:0", "-c:v", "copy", *sound, *clean, partial).returncode == 0
        if not ok:
            scale = (f"scale='if(gte(iw,ih),min({VIDEO_SIDE},iw),-2)':'if(gte(iw,ih),-2,min({VIDEO_SIDE},ih))',"
                     "scale='trunc(iw/2)*2':'trunc(ih/2)*2',format=yuv420p")
            # Recent phones film in HDR: shown as is on a normal screen, the colours would be washed out.
            is_hdr = "arib-std-b67" in video or "smpte2084" in video
            for filters in ([f"{HDR_TO_SDR},{scale}"] if is_hdr else []) + [scale]:
                ok = _ffmpeg(*source, "-map", "0:v:0", "-vf", filters, "-c:v", "libx264", "-preset", "veryfast",
                             "-crf", "23", "-threads", "2", *sound, *clean, partial).returncode == 0
                if ok:
                    break
    else:
        ok = _ffmpeg(*source, "-vn", *sound, *clean, partial).returncode == 0
    result = Display(kind, duration=_duration(info))
    if not ok or not partial.exists():
        partial.unlink(missing_ok=True)
        return result  # kept and downloadable, but not playable here
    partial.rename(output)
    result.display = extension
    if video:
        start = min(1.0, (result.duration or 0) / 2)
        shot = display_path(f"{token}_shot.png")
        if _ffmpeg("-ss", start, "-i", output, "-frames:v", "1", shot).returncode == 0 and shot.exists():
            with Image.open(shot) as frame:
                result.width, result.height = frame.size
                _save_images(frame, token, full=False)
            result.has_thumb = True
        shot.unlink(missing_ok=True)
    return result


def is_slow(original_token: str) -> bool:
    """Whether making the display copy can take minutes: anything that is neither an image nor a PDF."""
    path = original_path(original_token)
    if is_pdf(path):
        return False
    try:
        with Image.open(path, formats=IMAGE_FORMATS):
            return False
    except Exception:
        return True


def make_display(token: str, original_token: str) -> Display:
    """Recognise a file from its content, not its name, and write its display copies."""
    display_path("").mkdir(parents=True, exist_ok=True)
    path = original_path(original_token)
    return _pdf(path, token) or _image(path, token) or _av(path, token) or Display()
