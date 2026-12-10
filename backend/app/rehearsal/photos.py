"""A photographed page, made safe to keep and send: upright, at most 2000 pixels, JPEG, and
with no metadata, so no location or camera data. The checks are the Phase 0 ones."""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError
from rehearse.photos import MAX_EDGE, quality_warnings

MAX_BYTES = 15 * 1024 * 1024
FORMATS = {"JPEG", "MPO", "PNG", "WEBP"}  # MPO: some phone cameras' JPEG
# A 48-megapixel phone photo is about 49 million pixels. Pillow refuses anything over twice
# this, which stops a small file that expands into gigabytes.
Image.MAX_IMAGE_PIXELS = 64_000_000

# Phase 0's short notes, said to a student.
WARNINGS = {
    "dark": "The photo is dark. More light makes the writing easier to read.",
    "may be blurred": "The photo may be blurred. Retake it if the writing is hard to read.",
    "small": "The photo is small, so the writing may be hard to read.",
}


class PhotoError(Exception):
    """Shown to the student as it is."""


@dataclass(frozen=True)
class Prepared:
    jpeg: bytes
    width: int
    height: int
    warnings: list[str]


def _say(note: str) -> str:
    for start, text in WARNINGS.items():
        if note.startswith(start):
            return text
    return note


def prepare(data: bytes) -> Prepared:
    if len(data) > MAX_BYTES:
        raise PhotoError("The photo is larger than 15 MB.")
    try:
        with Image.open(io.BytesIO(data)) as opened:
            if opened.format not in FORMATS:
                raise PhotoError("Send a photo as JPEG, PNG or WebP.")
            image = ImageOps.exif_transpose(opened).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise PhotoError("This file is not a photo that can be read.") from error

    warnings = [_say(note) for note in quality_warnings(image)]
    image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
    clean = Image.new("RGB", image.size)  # a new image carries no metadata
    clean.paste(image)
    out = io.BytesIO()
    clean.save(out, format="JPEG", quality=85)
    return Prepared(out.getvalue(), clean.width, clean.height, warnings)
