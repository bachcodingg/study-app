"""Make one self-contained web page on which a person marks the answers blind.

The page shows no names, no styles and no model results, in an order of its own for each
marker. It keeps its state in the browser and saves the marks as a CSV file.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import random
from pathlib import Path

from PIL import Image

from rehearse.errors import RehearseError
from rehearse.html import HEAD, escape, inline, paragraphs
from rehearse.marks import RULES
from rehearse.photos import prepared_pages
from rehearse.plan import DATA, Planned, load_plan
from rehearse.questions import Question, load_questions

TEMPLATE = Path(__file__).with_name("marking_page.html")
PAGE_EDGE = 1400  # keeps 100 photos at a size that can be sent to a friend


def _embed(path: Path) -> str:
    with Image.open(path) as image:
        image.thumbnail((PAGE_EDGE, PAGE_EDGE))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=70)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def _question_data(question: Question) -> dict:
    return {
        "title": inline(question.title),
        "prompt": paragraphs(question.prompt),
        "solution": paragraphs(question.solution),
        "steps": [
            {
                "id": step.id,
                "marks": step.marks,
                "final": step.final,
                "criterion": inline(step.criterion),
                "accept": [inline(text) for text in step.accept],
            }
            for step in question.steps
        ],
    }


def marking_page(
    marker: str,
    plan: list[Planned],
    questions: dict[str, Question],
    pages: dict[str, list[Path]],
) -> str:
    planned = [p for p in plan if p.answer_id in pages]
    # Grouped by question, as examiners do it, with both levels shuffled per marker.
    shuffle = random.Random(f"order for {marker}")
    question_ids = sorted({p.question_id for p in planned})
    shuffle.shuffle(question_ids)
    shuffle.shuffle(planned)
    planned.sort(key=lambda p: question_ids.index(p.question_id))

    data = {
        "marker": marker,
        "key": "rehearse-" + hashlib.sha256(f"{marker}{plan}".encode()).hexdigest()[:12],
        "questions": {q: _question_data(questions[q]) for q in question_ids},
        "answers": [
            {
                "id": p.answer_id,
                "question": p.question_id,
                "images": [_embed(path) for path in pages[p.answer_id]],
            }
            for p in planned
        ],
    }
    replacements = {
        "@@HEAD@@": HEAD,
        "@@MARKER@@": escape(marker),
        "@@RULES@@": "".join(f"<li>{inline(rule)}</li>" for rule in RULES),
        "@@DATA@@": json.dumps(data).replace("<", "\\u003c"),
    }
    page = TEMPLATE.read_text(encoding="utf-8")
    for placeholder, value in replacements.items():
        page = page.replace(placeholder, value)
    return page


def register(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser("marking-page", help="make the page for blind human marking")
    parser.add_argument("marker", help="nickname of the person who will mark")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> None:
    if not args.marker.isalnum():
        raise RehearseError("use only letters and digits in the nickname")
    plan, pages = load_plan(), prepared_pages()
    writers = {p.writer for p in plan}
    if args.marker in writers:
        print(
            f"note: {args.marker} also wrote answers, so these marks are not blind. "
            "Let somebody else mark as well."
        )
    out = DATA / "marking" / f"{args.marker}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(marking_page(args.marker, plan, load_questions(), pages), encoding="utf-8")
    size = out.stat().st_size / 1e6
    print(f"{out} ({size:.1f} MB, {len(pages)} answers)")
    print(f"Open it in a browser, mark, then save the file as data/marks/{args.marker}.csv")
