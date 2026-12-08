"""Verdicts on answers: the rules for giving them, and the files human markers produce."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Literal, get_args

from rehearse.errors import RehearseError
from rehearse.plan import Planned
from rehearse.questions import Question

Verdict = Literal["yes", "no", "unreadable"]
VERDICTS: tuple[str, ...] = get_args(Verdict)
Marks = dict[str, dict[str, str]]  # answer id -> step id -> verdict

# The human markers and the models get exactly the same rules, or the comparison is unfair.
RULES = [
    "Decide each step on its own: yes if the page earns it, no if it does not. There are no half "
    "marks.",
    "Carry errors forward. If an earlier value is wrong but this step is done correctly from it, "
    "the answer is yes. The exception is a step labelled FINAL, which needs the right value.",
    "Accept any valid method, not only the one in the solution or the listed alternatives.",
    "A step that is not written out is still earned when later lines show that it was done "
    "correctly. Do not give the benefit of the doubt beyond that: missing work is no.",
    "Ignore crossed-out work. If two different answers are left standing, the step is no.",
    "Ignore untidiness, spelling, language, missing units, and rounding that does not change the "
    "result.",
    "Use unreadable only when the part that decides the step cannot be read. It earns no marks.",
]


def score(question: Question, verdicts: dict[str, str]) -> int:
    """Marks are always added up by code, never by a model."""
    return sum(step.marks for step in question.steps if verdicts[step.id] == "yes")


def load_marks(
    path: Path, plan: list[Planned], questions: dict[str, Question]
) -> tuple[Marks, list[str]]:
    """Marks from one CSV file, and the ids of answers left out because they are unfinished."""
    steps = {p.answer_id: {s.id for s in questions[p.question_id].steps} for p in plan}
    marks: Marks = {}
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != ["answer_id", "step_id", "verdict"]:
            raise RehearseError(f"{path}: the columns must be answer_id,step_id,verdict")
        for row in reader:
            answer_id, step_id, verdict = row["answer_id"], row["step_id"], row["verdict"]
            where = f"{path}, line {reader.line_num}"
            if step_id not in steps.get(answer_id, ()) or verdict not in VERDICTS:
                raise RehearseError(f"{where}: '{answer_id},{step_id},{verdict}' is not valid")
            if step_id in marks.setdefault(answer_id, {}):
                raise RehearseError(f"{where}: {answer_id} step {step_id} appears twice")
            marks[answer_id][step_id] = verdict
    unfinished = sorted(a for a, verdicts in marks.items() if verdicts.keys() != steps[a])
    return {a: verdicts for a, verdicts in marks.items() if a not in unfinished}, unfinished
