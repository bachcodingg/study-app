"""Decide who writes which answer, and give each writer a sheet of instructions.

Every question is answered four times: twice by its owner, who never sees the solution, and
twice by others, who do see it and make a mistake on purpose. Answer ids are shuffled, so
that an id says nothing about how good the answer is.
"""

from __future__ import annotations

import argparse
import csv
import random
from dataclasses import asdict, dataclass
from itertools import cycle
from pathlib import Path

from rehearse.errors import RehearseError
from rehearse.html import HEAD, escape, paragraphs
from rehearse.questions import Question, load_questions

DATA = Path("data")
SEED = 2027

STYLES = {
    "honest": "Solve it yourself, as in an exam. Do not look anything up. A wrong or unfinished "
    "answer is useful too.",
    "untidy": "Write your answer to this question once more, the way it looks when time is "
    "running out: cross something out, skip a line, leave the last step unfinished.",
    "slip": "Follow the solution in your own words, but make one small slip early on (a sign, a "
    "number, a factor). Carry the wrong value through to the end.",
    "method": "Make a mistake of method that a student might really make: a wrong rule, or a "
    "missing idea. Carry on as if it were right.",
}
OWNER_STYLES = ("honest", "untidy")
SHOWS_SOLUTION = ("slip", "method")


@dataclass(frozen=True)
class Planned:
    answer_id: str
    question_id: str
    writer: str
    style: str


def make_plan(question_ids: list[str], writers: list[str]) -> list[Planned]:
    if len(set(writers)) < 2 or len(set(writers)) != len(writers):
        raise RehearseError("give at least two different writers")
    rows = []
    for i, question_id in enumerate(question_ids):
        owner = writers[i % len(writers)]
        others = cycle(writers[(i + k) % len(writers)] for k in range(1, len(writers)))
        for style in STYLES:
            rows.append((question_id, owner if style in OWNER_STYLES else next(others), style))
    numbers = list(range(1, len(rows) + 1))
    random.Random(SEED).shuffle(numbers)
    planned = [Planned(f"A{n:03}", *row) for n, row in zip(numbers, rows, strict=True)]
    return sorted(planned, key=lambda p: p.answer_id)


def save_plan(plan: list[Planned], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(Planned.__dataclass_fields__))
        writer.writeheader()
        writer.writerows(asdict(row) for row in plan)


def load_plan(data: Path = DATA) -> list[Planned]:
    path = data / "plan.csv"
    if not path.exists():
        raise RehearseError(f"{path} is missing. Run 'rehearse plan' first.")
    with path.open(newline="", encoding="utf-8") as file:
        return [Planned(**row) for row in csv.DictReader(file)]


def sheet(writer: str, plan: list[Planned], questions: dict[str, Question]) -> str:
    """The page one writer works from: their questions, in an order that keeps them honest."""
    order = list(STYLES)
    mine = sorted(
        (p for p in plan if p.writer == writer),
        key=lambda p: (order.index(p.style), p.question_id),
    )
    minutes = sum(questions[p.question_id].minutes for p in mine)
    cards = []
    for planned in mine:
        question = questions[planned.question_id]
        solution = ""
        if planned.style in SHOWS_SOLUTION:
            solution = (
                f"<details><summary>Solution</summary>{paragraphs(question.solution)}</details>"
            )
        cards.append(
            f'<article><h2><span class="id">{planned.answer_id}</span> '
            f"{escape(question.title)}</h2>{paragraphs(question.prompt)}"
            f'<p class="how">{escape(STYLES[planned.style])}</p>{solution}</article>'
        )
    return f"""<!doctype html>
<html lang="en">
<head>
{HEAD}
<title>Answers to write: {escape(writer)}</title>
<style>
  body {{ font: 17px/1.55 system-ui, sans-serif; max-width: 42rem; margin: 2rem auto;
    padding: 0 1rem; color: #1d2329; background: #fff; }}
  article {{ border-top: 1px solid #cfd6dc; padding: 1rem 0; break-inside: avoid; }}
  h2 {{ font-size: 1.1rem; margin: 0; }}
  .id {{ font-family: ui-monospace, monospace; background: #1d2329; color: #fff;
    padding: .1rem .5rem; border-radius: 4px; margin-right: .4rem; }}
  .how {{ background: #eef4f1; padding: .6rem .8rem; border-radius: 6px; }}
</style>
</head>
<body>
<h1>Answers to write: {escape(writer)}</h1>
<p>{len(mine)} answers. In an exam they would take about {minutes} minutes in all; spread them
over several days.</p>
<ol>
  <li>Use a new sheet of white paper for each answer and a dark pen.</li>
  <li>Write the answer number (such as {mine[0].answer_id}) at the top right. Do not write your
  name.</li>
  <li>Do not write the question, or anything about the instructions in the green box.</li>
  <li>Photograph each page from above in good light, the whole sheet in the picture.</li>
  <li>Name the photo after the answer: <code>{mine[0].answer_id}.jpg</code>. For a second page add
  -2: <code>{mine[0].answer_id}-2.jpg</code>.</li>
</ol>
{"".join(cards)}
</body>
</html>
"""


def register(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser("plan", help="assign the answers and make the writers' sheets")
    parser.add_argument("writers", nargs="+", help="nicknames of at least two people, not names")
    parser.add_argument("--replace", action="store_true", help="discard the existing plan")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> None:
    path = DATA / "plan.csv"
    if path.exists() and not args.replace:
        raise RehearseError(
            f"{path} exists, and changing it would mix up photos already taken. "
            "Add --replace to start again."
        )
    for writer in args.writers:
        if not writer.isalnum():
            raise RehearseError(f"use only letters and digits in a nickname: '{writer}'")
    questions = load_questions()
    plan = make_plan(list(questions), args.writers)
    save_plan(plan, path)
    print(f"{len(plan)} answers planned in {path}")
    for writer in args.writers:
        page = DATA / "sheets" / f"{writer}.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(sheet(writer, plan, questions), encoding="utf-8")
        print(f"  {sum(p.writer == writer for p in plan):3} for {writer}: {page}")
