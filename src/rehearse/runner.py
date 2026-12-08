"""Run the models over all answers: resumable, in parallel, and never over the budget.

Every result is saved as soon as it arrives. A repeated run only sends requests that are new or
changed. Every paid call goes into a ledger, so the budget holds across runs.
"""

from __future__ import annotations

import argparse
import json
import math
import threading
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import anthropic
from PIL import Image
from pydantic import BaseModel

from rehearse.errors import RehearseError
from rehearse.marker import (
    EFFORTS,
    MAX_TOKENS,
    MODELS,
    InvalidMarking,
    Marked,
    build_request,
    parse,
    read_pages,
    request_key,
)
from rehearse.photos import prepared_pages
from rehearse.plan import DATA, Planned, load_plan
from rehearse.questions import Question, load_questions

TYPICAL_OUTPUT = 2_500  # tokens per answer including thinking; a guess until measured
WORKERS = 4
MAX_FAILURES = 5  # in a row, before the run gives up


class BudgetReached(Exception):
    pass


class Result(BaseModel):
    answer_id: str
    question_id: str
    model: str  # short name
    effort: str
    key: str
    status: Literal["ok", "refusal", "invalid"]
    marked: Marked | None = None
    detail: str = ""
    cost: float = 0.0  # dollars, including a retry
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class Job:
    answer_id: str
    question: Question
    pages: tuple[Path, ...]
    model: str
    effort: str

    def request(self) -> dict[str, Any]:
        pages = read_pages(list(self.pages))
        return build_request(self.question, pages, MODELS[self.model], self.effort)

    def input_tokens(self) -> int:
        """A rough estimate, on the high side."""
        images = 0
        for path in self.pages:
            with Image.open(path) as image:
                images += math.ceil(image.width / 28) * math.ceil(image.height / 28)
        request = build_request(self.question, [], MODELS[self.model], self.effort)
        return images + len(json.dumps(request)) // 3

    def likely_cost(self) -> float:
        return MODELS[self.model].cost(self.input_tokens(), TYPICAL_OUTPUT)

    def worst_cost(self) -> float:
        return MODELS[self.model].cost(self.input_tokens(), MAX_TOKENS)


class Budget:
    """Spending so far, from a ledger on disk. Reserves the worst case before each call."""

    def __init__(self, limit: float, ledger: Path):
        self.limit, self.ledger = limit, ledger
        self._lock = threading.Lock()
        self._reserved = 0.0
        self.spent = 0.0
        if ledger.exists():
            lines = ledger.read_text(encoding="utf-8").splitlines()
            self.spent = sum(json.loads(line)["cost"] for line in lines)

    def reserve(self, amount: float) -> None:
        with self._lock:
            if self.spent + self._reserved + amount > self.limit:
                raise BudgetReached
            self._reserved += amount

    def settle(self, reserved: float, entry: dict[str, Any] | None) -> None:
        """Replace a reservation by the real cost, or by nothing if the call failed."""
        with self._lock:
            self._reserved -= reserved
            if entry:
                self.spent += entry["cost"]
                self.ledger.parent.mkdir(parents=True, exist_ok=True)
                with self.ledger.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(entry) + "\n")


def make_jobs(
    plan: list[Planned],
    questions: dict[str, Question],
    pages: dict[str, list[Path]],
    models: Iterable[str],
    effort: str,
) -> list[Job]:
    return [
        Job(p.answer_id, questions[p.question_id], tuple(pages[p.answer_id]), model, effort)
        for model in models
        for p in plan
        if p.answer_id in pages
    ]


def result_path(data: Path, model: str, answer_id: str) -> Path:
    return data / "results" / model / f"{answer_id}.json"


def saved_result(data: Path, job: Job) -> Result | None:
    """The stored result, unless the photo, question, prompt or settings have changed since."""
    path = result_path(data, job.model, job.answer_id)
    if not path.exists():
        return None
    result = Result.model_validate_json(path.read_text(encoding="utf-8"))
    return result if result.key == request_key(job.request()) else None


def mark(job: Job, client: anthropic.Anthropic, budget: Budget) -> Result:
    """Mark one answer, with one retry if the output is cut off or incomplete."""
    request = job.request()
    model = MODELS[job.model]
    result = Result(
        answer_id=job.answer_id,
        question_id=job.question.id,
        model=job.model,
        effort=job.effort,
        key=request_key(request),
        status="invalid",
    )
    for _ in range(2):
        worst, entry = job.worst_cost(), None
        budget.reserve(worst)
        try:
            started = time.monotonic()
            message = client.messages.create(**request)
            result.seconds += time.monotonic() - started
            usage = message.usage
            cost = model.cost(usage.input_tokens, usage.output_tokens)
            entry = {
                "time": datetime.now(UTC).isoformat(timespec="seconds"),
                "model": model.id,
                "answer_id": job.answer_id,
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cost": cost,
            }
        finally:
            budget.settle(worst, entry)
        result.cost += cost
        result.input_tokens += usage.input_tokens
        result.output_tokens += usage.output_tokens

        if message.stop_reason == "refusal":
            result.status, result.detail = "refusal", "the model declined"
            return result
        if message.stop_reason != "end_turn":
            result.detail = f"stopped early: {message.stop_reason}"
            continue
        text = "".join(block.text for block in message.content if block.type == "text")
        try:
            result.marked = parse(text, job.question)
        except InvalidMarking as error:
            result.detail = str(error)[:300]
            continue
        result.status, result.detail = "ok", ""
        return result
    return result


def run(jobs: list[Job], data: Path, client: anthropic.Anthropic, budget: Budget) -> int:
    """Mark everything. Returns how many jobs are still to do."""
    stop = threading.Event()

    def work(job: Job) -> Result | None:
        return None if stop.is_set() else mark(job, client, budget)

    left = len(jobs)
    failures = 0
    stopped_because = ""
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(work, job): job for job in jobs}
        for future in as_completed(futures):
            job = futures[future]
            try:
                result = future.result()
            except BudgetReached:
                stop.set()
                stopped_because = f"the budget of ${budget.limit:.2f} does not cover another call"
                continue
            except (
                anthropic.AuthenticationError,
                anthropic.PermissionDeniedError,
                anthropic.NotFoundError,
            ) as error:
                stop.set()
                stopped_because = f"the API refused access: {error}"
                continue
            except anthropic.APIError as error:
                failures += 1
                print(f"failed   {job.model:7} {job.answer_id}: {error}")
                if failures >= MAX_FAILURES:
                    stop.set()
                    stopped_because = f"{failures} failures in a row"
                continue
            if result is None:
                continue
            failures = 0
            left -= 1
            path = result_path(data, job.model, job.answer_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(result.model_dump_json(indent=1), encoding="utf-8")
            note = f" {result.detail}" if result.detail else ""
            print(
                f"{result.status:8} {job.model:7} {job.answer_id}  "
                f"{result.seconds:5.1f} s  ${result.cost:.4f}{note}"
            )
    if stopped_because:
        print(f"\nStopped early: {stopped_because}.")
    return left


def register(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser("mark", help="mark all answers with the models (costs money)")
    parser.add_argument("--models", nargs="+", choices=MODELS, default=list(MODELS))
    parser.add_argument("--effort", choices=EFFORTS, default="medium")
    parser.add_argument("--budget", type=float, default=25.0, help="dollars in all, default 25")
    parser.add_argument("--limit", type=int, help="only the first N answers, to try it out")
    parser.add_argument("--yes", action="store_true", help="send the requests and pay for them")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    plan, questions, pages = load_plan(), load_questions(), prepared_pages()
    if args.limit is not None:
        pages = dict(list(sorted(pages.items()))[: args.limit])
    models = list(dict.fromkeys(args.models))
    jobs = make_jobs(plan, questions, pages, models, args.effort)
    todo = [job for job in jobs if saved_result(DATA, job) is None]
    budget = Budget(args.budget, DATA / "results" / "ledger.jsonl")

    print(f"{len(jobs) - len(todo)} of {len(jobs)} requests done, ${budget.spent:.2f} spent so far")
    for model in models:
        mine = [job for job in todo if job.model == model]
        estimate = sum(job.likely_cost() for job in mine)
        print(f"  {model:7} {len(mine):4} to do, about ${estimate:.2f}")
    if not todo:
        return 0
    if not args.yes:
        print(f"\nNothing sent. Add --yes to run it, up to ${args.budget:.2f} in all.")
        return 0
    try:
        client = anthropic.Anthropic(max_retries=4, timeout=300.0)
        left = run(todo, DATA, client, budget)
    except (anthropic.AnthropicError, TypeError) as error:  # no credentials
        raise RehearseError(f"cannot use the Claude API: {error}") from error
    print(f"\n{len(todo) - left} marked, {left} left, ${budget.spent:.2f} spent in all")
    return 1 if left else 0
