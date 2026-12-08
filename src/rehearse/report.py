"""Turn the marks into the Phase 0 report and the decision at Gate 1."""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from statistics import mean, median

from rehearse.errors import RehearseError
from rehearse.marker import EFFORTS, MODELS, needs_checking
from rehearse.marks import Marks, load_marks, score
from rehearse.photos import prepared_pages
from rehearse.plan import DATA, STYLES, Planned, load_plan
from rehearse.questions import Question, load_questions
from rehearse.runner import Result, make_jobs, result_path, saved_result
from rehearse.stats import Compared, Summary, compare, summarise

# Gate 1. Agreed before any data was collected: do not adjust them to fit the result.
MAX_ERROR = 0.08
MAX_BAD_RATE = 0.03
MIN_ANSWERS = 90
MIN_COVERAGE = 0.95  # of the human-marked answers, a model must mark this share
MIN_INTERVIEWS = 8
MIN_PAST_PAPER_SHARE = 5 / 8


@dataclass
class ModelOutcome:
    name: str
    results: dict[str, Result]
    compared: list[Compared]
    stale: int
    summary: Summary | None = None

    @property
    def failed(self) -> int:
        return sum(r.status != "ok" for r in self.results.values())

    @property
    def cost_per_answer(self) -> float:
        return mean(r.cost for r in self.results.values())


@dataclass
class Evidence:
    plan: list[Planned]
    questions: dict[str, Question]
    marker: str
    reference: Marks
    unfinished: list[str]
    second_markers: dict[str, Summary]
    models: list[ModelOutcome]
    interviews: list[bool] = field(default_factory=list)  # did the student use past papers?


@dataclass(frozen=True)
class Decision:
    verdict: str
    reasons: list[str]
    model: str | None = None


def marking_passes(model: ModelOutcome, reference: Marks) -> bool:
    s = model.summary
    return (
        s is not None
        and s.answers >= MIN_COVERAGE * len(reference)
        and s.error <= MAX_ERROR
        and s.bad_rate <= MAX_BAD_RATE
    )


def decide(evidence: Evidence) -> Decision:
    waiting = []
    if len(evidence.reference) < MIN_ANSWERS:
        waiting.append(
            f"{len(evidence.reference)} answers marked by a human, {MIN_ANSWERS} are needed"
        )
    passing = [m for m in evidence.models if marking_passes(m, evidence.reference)]
    best = min(passing, key=lambda m: m.cost_per_answer, default=None)
    if best is None:  # a model that has not finished might still pass
        for model in evidence.models:
            tried = len(evidence.reference.keys() & model.results.keys())
            if tried < MIN_COVERAGE * len(evidence.reference):
                waiting.append(f"{model.name} has tried {tried} of {len(evidence.reference)}")
    if not evidence.models:
        waiting.append("no model has marked anything")

    asked, said_yes = len(evidence.interviews), sum(evidence.interviews)
    if asked < MIN_INTERVIEWS:
        waiting.append(f"{asked} interviews recorded, {MIN_INTERVIEWS} are needed")

    if waiting:
        return Decision("NOT YET", waiting, best.name if best else None)
    if said_yes < MIN_PAST_PAPER_SHARE * asked:
        reason = f"Only {said_yes} of {asked} students already use mocks or past papers."
        return Decision("STOP AND RECONSIDER", [reason])
    if best is None:
        return Decision(
            "CHANGE COURSE",
            ["No model marks closely enough. Try typed answers, or self-marking with the scheme."],
        )
    return Decision(
        "GO",
        [
            f"{best.name} is the cheapest model that passes.",
            f"{said_yes} of {asked} students already use mocks or past papers.",
        ],
        best.name,
    )


# ---------------------------------------------------------------- reading the evidence


def load_interviews(path: Path) -> list[bool]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    answers = [(row.get("uses_past_papers") or "").strip().lower() for row in rows]
    if not set(answers) <= {"yes", "no"}:
        raise RehearseError(f"{path}: uses_past_papers must be yes or no in every row")
    return [answer == "yes" for answer in answers]


def choose_marker(data: Path, wanted: str | None) -> tuple[str, list[str]]:
    names = sorted(path.stem for path in (data / "marks").glob("*.csv"))
    if not names:
        raise RehearseError(f"no human marks in {data / 'marks'}. See 'rehearse marking-page'.")
    if wanted is None and len(names) > 1:
        raise RehearseError(f"choose the main marker with --marker: {', '.join(names)}")
    marker = wanted or names[0]
    if marker not in names:
        raise RehearseError(f"no marks by '{marker}'. There are marks by {', '.join(names)}.")
    return marker, [name for name in names if name != marker]


def gather(data: Path, marker: str | None, effort: str, questions: dict[str, Question]) -> Evidence:
    plan, pages = load_plan(data), prepared_pages(data)
    marker, others = choose_marker(data, marker)
    reference, unfinished = load_marks(data / "marks" / f"{marker}.csv", plan, questions)
    if not reference:
        raise RehearseError(f"{marker} has not finished marking any answer")

    second = {}
    for name in others:
        marks, _ = load_marks(data / "marks" / f"{name}.csv", plan, questions)
        if compared := compare(reference, marks, plan, questions):
            second[name] = summarise(compared)

    models = []
    for name in MODELS:
        results, stale = {}, 0
        for job in make_jobs(plan, questions, pages, [name], effort):
            if result := saved_result(data, job):
                results[job.answer_id] = result
            elif result_path(data, name, job.answer_id).exists():
                stale += 1
        if results or stale:
            marks = {a: r.marked.verdicts for a, r in results.items() if r.marked}
            outcome = ModelOutcome(name, results, compare(reference, marks, plan, questions), stale)
            outcome.summary = summarise(outcome.compared) if outcome.compared else None
            models.append(outcome)
    interviews = load_interviews(data / "interviews.csv")
    return Evidence(plan, questions, marker, reference, unfinished, second, models, interviews)


# ---------------------------------------------------------------- writing the report


def percent(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f}%"


def between(interval: tuple[float, float]) -> str:
    return f"{100 * interval[0]:.1f} to {percent(interval[1])}"


def table(header: list[str], rows: list[list[str]]) -> str:
    def line(cells: list[str]) -> str:
        return "| " + " | ".join(c.replace("|", r"\|").replace("\n", " ") for c in cells) + " |"

    return "\n".join([line(header), "|---" * len(header) + "|", *map(line, rows)])


def _accuracy(models: list[ModelOutcome], reference: Marks) -> str:
    rows = []
    for m in models:
        s = m.summary
        rows.append(
            [
                m.name,
                str(s.answers),
                f"**{percent(s.error)}** ({between(s.error_interval)})",
                f"**{percent(s.bad_rate)}** ({between(s.bad_interval)})",
                f"{100 * s.bias:+.1f}%",
                f"${m.cost_per_answer:.4f}",
                f"{median(r.seconds for r in m.results.values()):.0f} s",
                "yes" if marking_passes(m, reference) else "no",
            ]
        )
    header = ["Model", "Answers", "Average error", "Badly wrong", "Bias", "Cost each", "Time"]
    return table([*header, "Passes"], rows)


def _steps(models: list[ModelOutcome]) -> str:
    rows = []
    for m in models:
        s = m.summary
        rows.append(
            [m.name, percent(s.agreement), f"{s.kappa:.2f}", percent(s.too_generous),
             percent(s.too_strict), percent(s.unreadable), str(m.failed)]
        )  # fmt: skip
    header = ["Model", "Same verdict", "Kappa", "Given but not earned", "Earned but refused"]
    return table([*header, "Unreadable", "Not marked"], rows)


def _by_style(models: list[ModelOutcome]) -> str:
    rows = []
    for style in STYLES:
        cells = [style]
        for m in models:
            errors = [abs(c.difference) for c in m.compared if c.planned.style == style]
            cells.append(percent(mean(errors)) if errors else "–")
        rows.append(cells)
    return table(["Kind of answer", *(m.name for m in models)], rows)


def _cross_check(models: list[ModelOutcome]) -> str:
    rows = []
    for m in models:
        groups: dict[bool, list[float]] = defaultdict(list)
        for c in m.compared:
            marked = m.results[c.planned.answer_id].marked
            if marked and (flag := needs_checking(c.question, marked)) is not None:
                groups[flag].append(abs(c.difference))
        flagged, clear = groups[True], groups[False]
        rows.append(
            [m.name, f"{len(flagged)} of {len(flagged) + len(clear)}",
             percent(mean(flagged)) if flagged else "–", percent(mean(clear)) if clear else "–"]
        )  # fmt: skip
    return table(["Model", "Sent to 'please check'", "Error when sent", "Error otherwise"], rows)


def _hardest(models: list[ModelOutcome], questions: dict[str, Question]) -> str:
    errors: dict[str, list[float]] = defaultdict(list)
    for m in models:
        for c in m.compared:
            errors[c.question.id].append(abs(c.difference))
    worst = sorted(errors, key=lambda q: -mean(errors[q]))[:5]
    rows = [[q, questions[q].title, percent(mean(errors[q]))] for q in worst]
    return table(["Question", "Title", "Average error, all models"], rows)


def _worst_answers(model: ModelOutcome) -> str:
    worst = sorted(model.compared, key=lambda c: -abs(c.difference))[:10]
    rows = []
    for c in worst:
        marked = model.results[c.planned.answer_id].marked
        if not c.difference or not marked:
            continue
        step = next(s for s in c.question.steps if c.reference[s.id] != c.given[s.id])
        rows.append(
            [c.planned.answer_id, c.question.id, f"{score(c.question, c.reference)}",
             f"{score(c.question, c.given)}", str(c.question.total),
             f"{step.id}: {marked.steps[step.id].reason}"]
        )  # fmt: skip
    if not rows:
        return "None: every mark agreed."
    return table(["Answer", "Question", "Human", "Model", "Out of", "First disputed step"], rows)


def _error_types(model: ModelOutcome) -> str:
    counts = Counter(
        step.error
        for r in model.results.values()
        if r.marked
        for step in r.marked.steps.values()
        if step.verdict == "no"
    )
    return table(["Mistake", "Steps"], [[name, str(n)] for name, n in counts.most_common()])


def write_report(evidence: Evidence, decision: Decision, simulated: bool = False) -> str:
    asked, said_yes = len(evidence.interviews), sum(evidence.interviews)
    models = [m for m in evidence.models if m.summary]
    detailed = next((m for m in models if m.name == decision.model), None) or min(
        models, key=lambda m: m.summary.error, default=None
    )
    error = bad = "no marks yet"
    if detailed:
        error = f"{percent(detailed.summary.error)} ({detailed.name})"
        bad = f"{percent(detailed.summary.bad_rate)} ({detailed.name})"
    parts = ["# Phase 0: can a model mark handwritten maths?", date.today().isoformat()]
    if simulated:
        parts.append("> **SIMULATED. These numbers are invented to show the report's layout.**")
    parts += [
        f"## Gate 1: {decision.verdict}",
        "\n".join(f"- {reason}" for reason in decision.reasons),
        table(
            ["Criterion", "Needed", "Result"],
            [
                ["Average error", f"at most {percent(MAX_ERROR, 0)}", error],
                ["Badly wrong (off by over 30%)", f"at most {percent(MAX_BAD_RATE, 0)}", bad],
                ["Students who use past papers", "5 of 8", f"{said_yes} of {asked}"],
            ],
        ),
    ]
    if detailed:
        parts += [
            "## Accuracy",
            f"Compared with the marks of {evidence.marker}. 95% intervals in brackets. "
            "Bias is positive when the model is more generous.",
            _accuracy(models, evidence.reference),
            "With about 100 answers the intervals are wide: enough to decide, not to advertise.",
            "### Step by step",
            _steps(models),
            "### By kind of answer",
            _by_style(models),
            "### Does the check in code help?",
            "Code compares the final answer with the right one. If that contradicts the model, "
            "the student would be asked to check.",
            _cross_check(models),
        ]
        if evidence.second_markers:
            rows = [
                [name, str(s.answers), percent(s.error), percent(s.bad_rate), f"{s.kappa:.2f}"]
                for name, s in evidence.second_markers.items()
            ]
            parts += [
                "### How far do two humans differ?",
                "A model cannot be expected to do better than this.",
                table(["Second marker", "Answers", "Average error", "Badly wrong", "Kappa"], rows),
            ]
        parts += [
            "## What to look at",
            "### Questions with the most disagreement",
            "Check these marking schemes first: an unclear scheme looks like a bad model.",
            _hardest(models, evidence.questions),
            f"### Largest disagreements: {detailed.name}",
            _worst_answers(detailed),
            f"### Mistakes found in the answers: {detailed.name}",
            _error_types(detailed),
        ]
    notes = []
    if evidence.unfinished:
        notes.append(f"Not fully marked by {evidence.marker}: {', '.join(evidence.unfinished)}.")
    for m in evidence.models:
        if m.stale:
            notes.append(f"{m.stale} outdated results of {m.name} were ignored. Run it again.")
    if notes:
        parts += ["## Notes", "\n".join(f"- {note}" for note in notes)]
    return "\n\n".join(parts) + "\n"


def register(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser("report", help="compare the marks and decide at Gate 1")
    parser.add_argument("--marker", help="whose marks count as right, if several people marked")
    parser.add_argument("--effort", choices=EFFORTS, default="medium")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> None:
    evidence = gather(DATA, args.marker, args.effort, load_questions())
    decision = decide(evidence)
    out = DATA / "report.md"
    out.write_text(write_report(evidence, decision), encoding="utf-8")
    print(f"Gate 1: {decision.verdict}")
    for reason in decision.reasons:
        print(f"  - {reason}")
    print(f"Report: {out}")
