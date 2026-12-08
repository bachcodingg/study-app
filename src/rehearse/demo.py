"""A rehearsal of the whole test with invented data, at no cost and with no network.

Everything goes into demo/, never into data/, and the report says that it is simulated.
"""

from __future__ import annotations

import argparse
import csv
import random
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

from rehearse.marker import MODELS, Marked, request_key
from rehearse.photos import prepare, prepared_pages
from rehearse.plan import make_plan, save_plan
from rehearse.questions import Question, load_questions
from rehearse.report import Decision, decide, gather, write_report
from rehearse.runner import Result, make_jobs, result_path

DEMO = Path("demo")
EARNED = {"honest": 0.8, "untidy": 0.65, "slip": 0.75, "method": 0.5}  # chance per step
WRONG = {"haiku": 0.10, "sonnet": 0.05, "opus": 0.03}  # invented: chance of a wrong verdict


def _verdicts(question: Question, chance: float, dice: random.Random) -> dict[str, str]:
    return {step.id: "yes" if dice.random() < chance else "no" for step in question.steps}


def _flip(verdicts: dict[str, str], chance: float, dice: random.Random) -> dict[str, str]:
    other = {"yes": "no", "no": "yes"}
    return {s: other[v] if dice.random() < chance else v for s, v in verdicts.items()}


def _save_marks(path: Path, marks: dict[str, dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["answer_id", "step_id", "verdict"])
        writer.writerows((a, s, v) for a, verdicts in marks.items() for s, v in verdicts.items())


def simulate(
    folder: Path, questions: dict[str, Question], wrong: dict[str, float] = WRONG
) -> tuple[Decision, str]:
    dice = random.Random(7)
    plan = make_plan(list(questions), ["ann", "ben", "cat"])
    save_plan(plan, folder / "plan.csv")

    (folder / "photos").mkdir(parents=True, exist_ok=True)
    for planned in plan:
        photo = Image.new("RGB", (1000, 1400), "white")
        draw = ImageDraw.Draw(photo)
        for y in range(100, 1300, 60):
            draw.text((80, y), f"{planned.answer_id} invented page " * 4, fill="black")
        photo.save(folder / "photos" / f"{planned.answer_id}.jpg")
    prepare(folder, [p.answer_id for p in plan])

    truth = {
        p.answer_id: _verdicts(questions[p.question_id], EARNED[p.style], dice) for p in plan
    }
    _save_marks(folder / "marks" / "dan.csv", truth)
    second = {a: _flip(v, 0.04, dice) for a, v in truth.items()}
    _save_marks(folder / "marks" / "eve.csv", second)
    (folder / "interviews.csv").write_text(
        "student,uses_past_papers,note\n"
        + "".join(f"{i},{'yes' if i <= 6 else 'no'},invented\n" for i in range(1, 9)),
        encoding="utf-8",
    )

    for job in make_jobs(plan, questions, prepared_pages(folder), MODELS, "medium"):
        verdicts = _flip(truth[job.answer_id], wrong[job.model], dice)
        steps = {
            s: {
                "quote": "",
                "reason": "invented for the demo",
                "verdict": v,
                "error": "none" if v == "yes" else dice.choice(["algebra", "set-up", "missing"]),
            }
            for s, v in verdicts.items()
        }
        finals = [s.id for s in job.question.steps if s.final]
        right = bool(finals) and all(truth[job.answer_id][s] == "yes" for s in finals)
        answer = job.question.answer.values if right and job.question.answer else ["99"]
        output = dice.randint(800, 3000)
        result = Result(
            answer_id=job.answer_id,
            question_id=job.question.id,
            model=job.model,
            effort=job.effort,
            key=request_key(job.request()),
            status="ok",
            marked=Marked.model_validate({"steps": steps, "final_answer": answer}),
            cost=MODELS[job.model].cost(4000, output),
            seconds=dice.uniform(4, 25),
            input_tokens=4000,
            output_tokens=output,
        )
        path = result_path(folder, job.model, job.answer_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.model_dump_json(), encoding="utf-8")

    evidence = gather(folder, "dan", "medium", questions)
    decision = decide(evidence)
    return decision, write_report(evidence, decision, simulated=True)


def register(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser("demo", help="try the whole test on invented data, free")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> None:
    questions = load_questions()
    shutil.rmtree(DEMO, ignore_errors=True)
    decision, report = simulate(DEMO, questions)
    out = DEMO / "report.md"
    out.write_text(report, encoding="utf-8")
    print(f"SIMULATED Gate 1: {decision.verdict}. None of these numbers are real.")
    print(f"Example report: {out}")
