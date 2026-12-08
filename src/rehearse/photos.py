"""Prepare photos of handwritten answers: upright, resized, no metadata, quality checked."""

from __future__ import annotations

import argparse
import contextlib
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from rehearse.errors import RehearseError
from rehearse.plan import DATA, load_plan

with contextlib.suppress(ImportError):  # optional, for iPhone photos
    from pillow_heif import register_heif_opener

    register_heif_opener()

MAX_EDGE = 2000  # pixels; about 170 dots per inch on A4
MIN_EDGE = 1000
MIN_SHARPNESS = 20.0  # variance of the Laplacian; a first guess, adjust to real photos
MIN_BRIGHTNESS = 90.0  # of 255
NAME = re.compile(r"^(A\d{3})(?:-([1-9]))?$", re.IGNORECASE)
SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


@dataclass
class Intake:
    pages: dict[str, list[Path]] = field(default_factory=dict)  # answer id -> prepared pages
    warnings: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def sharpness(image: Image.Image) -> float:
    small = image.convert("L")
    small.thumbnail((1000, 1000))
    p = np.asarray(small, dtype=np.float64)
    laplacian = p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] - 4 * p[1:-1, 1:-1]
    return float(laplacian.var())


def quality_warnings(image: Image.Image) -> list[str]:
    warnings = []
    if max(image.size) < MIN_EDGE:
        warnings.append(f"small ({image.width} x {image.height} pixels)")
    if np.asarray(image.convert("L")).mean() < MIN_BRIGHTNESS:
        warnings.append("dark")
    if sharpness(image) < MIN_SHARPNESS:
        warnings.append("may be blurred")
    return warnings


def prepare(data: Path, answer_ids: list[str]) -> Intake:
    source, target = data / "photos", data / "prepared"
    source.mkdir(parents=True, exist_ok=True)
    target.mkdir(parents=True, exist_ok=True)
    for old in target.glob("*.jpg"):
        old.unlink()

    intake = Intake()
    found: dict[str, dict[int, Path]] = defaultdict(dict)
    for path in sorted(p for p in source.iterdir() if p.is_file() and not p.name.startswith(".")):
        match = NAME.match(path.stem)
        answer_id = match[1].upper() if match else ""
        page = int(match[2] or 1) if match else 0
        if path.suffix.lower() not in SUFFIXES:
            intake.problems.append(f"{path.name}: not a photo")
        elif answer_id not in answer_ids:
            intake.problems.append(f"{path.name}: no such answer in the plan")
        elif page in found[answer_id]:
            other = found[answer_id][page].name
            intake.problems.append(f"{path.name}: the same page as {other}")
        else:
            found[answer_id][page] = path

    for answer_id, pages in found.items():
        prepared = []
        for page, path in sorted(pages.items()):
            try:
                with Image.open(path) as opened:
                    image = ImageOps.exif_transpose(opened).convert("RGB")
            except (UnidentifiedImageError, OSError):
                hint = " (pip install pillow-heif)" if path.suffix.lower() == ".heic" else ""
                intake.problems.append(f"{path.name}: cannot be opened{hint}")
                continue
            for warning in quality_warnings(image):
                intake.warnings.append(f"{path.name}: {warning}")
            image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
            clean = Image.new("RGB", image.size)  # a new image carries no location or camera data
            clean.paste(image)
            out = target / f"{answer_id}-{page}.jpg"
            clean.save(out, quality=85)
            prepared.append(out)
        if len(prepared) == len(pages):  # never mark an answer with a page missing
            intake.pages[answer_id] = prepared
        else:
            for out in prepared:
                out.unlink()
    intake.missing = [a for a in answer_ids if a not in intake.pages]
    return intake


def prepared_pages(data: Path = DATA) -> dict[str, list[Path]]:
    pages: dict[str, list[Path]] = defaultdict(list)
    for path in sorted((data / "prepared").glob("A*.jpg")):
        pages[path.stem.split("-")[0]].append(path)
    if not pages:
        raise RehearseError("no prepared photos. Run 'rehearse photos' first.")
    return dict(pages)


def register(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser("photos", help="check and prepare the photos in data/photos")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    answer_ids = [p.answer_id for p in load_plan()]
    intake = prepare(DATA, answer_ids)
    for problem in intake.problems:
        print(f"PROBLEM  {problem}")
    for warning in intake.warnings:
        print(f"check    {warning}")
    print(f"{len(intake.pages)} of {len(answer_ids)} answers ready")
    if intake.missing:
        shown = ", ".join(intake.missing[:12])
        print(f"missing: {shown}{' ...' if len(intake.missing) > 12 else ''}")
    return 1 if intake.problems else 0
