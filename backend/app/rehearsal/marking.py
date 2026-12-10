"""Marking an attempt by model, with the Phase 0 marker itself.

The request, the rules, the output schema and the final-answer check all come from
src/rehearse, so the app marks exactly as the Phase 0 test measured. The model returns a
verdict per step; code adds up the marks. Marking by model is off until a model is chosen
(REHEARSE_MARKING_MODEL); then students mark against the scheme.
"""

from __future__ import annotations

import hashlib

from rehearse import marker as phase0
from rehearse.marks import RULES
from rehearse.questions import Question as Phase0Question
from sqlalchemy.orm import Session as DbSession

from app.core.db import now
from app.core.settings import settings
from app.courses.models import Course
from app.llm import gateway
from app.rehearsal.models import Attempt, Mark, Question

KIND = "mark_answer"
# Changes whenever the instructions do, so marks from an older prompt can be found.
PROMPT_VERSION = hashlib.sha256(
    (phase0.SYSTEM + phase0.FINAL_ANSWER + "\n".join(RULES)).encode()
).hexdigest()[:12]
TOKENS_PER_PAGE = 1_600  # a page is scaled to about 1.15 megapixels by the API
TOKENS_OF_TEXT = 3_000  # system prompt, question, solution and scheme, generously


class MarkingFailed(Exception):
    """The model's answer cannot be used. The text is for the log, not the student."""


def enabled_model() -> phase0.Model | None:
    return phase0.MODELS.get(settings.marking_model) if settings.marking_model else None


def price(model: phase0.Model) -> gateway.Price:
    return gateway.Price(model.id, model.input_price, model.output_price)


def worst_cost(model: phase0.Model, pages: int) -> float:
    return model.cost(TOKENS_OF_TEXT + pages * TOKENS_PER_PAGE, phase0.MAX_TOKENS)


def phase0_question(db: DbSession, question: Question) -> Phase0Question:
    course = db.get(Course, question.course_id)
    return Phase0Question.model_validate(
        {
            "id": question.slug,
            "course": course.code,
            "title": question.title,
            "minutes": question.minutes,
            "prompt": question.body_md,
            "solution": question.solution_md,
            "steps": [
                {
                    "id": c.key,
                    "marks": c.points,
                    "criterion": c.text,
                    "accept": c.alternatives,
                    "final": c.final,
                }
                for c in question.criteria
            ],
            "answer": question.answer,
        }
    )


def mark_once(db: DbSession, attempt: Attempt, model: phase0.Model) -> None:
    """One request. Saves the marks and the score, or raises without saving anything."""
    question = db.get(Question, attempt.question_id)
    asked = phase0_question(db, question)
    pages = [photo.jpeg for photo in attempt.photos]
    request = phase0.build_request(asked, pages, model, settings.marking_effort)
    message = gateway.create(
        db,
        user_id=attempt.user_id,
        kind=KIND,
        price=price(model),
        request=request,
        worst_cost=worst_cost(model, len(pages)),
    )
    if message.stop_reason != "end_turn":
        raise MarkingFailed(f"stop_reason: {message.stop_reason}")
    text = "".join(block.text for block in message.content if block.type == "text")
    try:
        marked = phase0.parse(text, asked)
    except phase0.InvalidMarking as error:
        raise MarkingFailed(f"invalid: {error}"[:300]) from error

    score = 0
    for criterion in question.criteria:
        step = marked.steps[criterion.key]
        attempt.marks.append(
            Mark(
                criterion_id=criterion.id,
                verdict=step.verdict,
                quote=step.quote,
                reason=step.reason,
                error_type=None if step.error == "none" else step.error,
                marker="model",
                model=model.id,
                prompt_version=PROMPT_VERSION,
            )
        )
        score += criterion.points if step.verdict == "yes" else 0
    attempt.score = score
    attempt.final_answer = marked.final_answer or None
    attempt.please_check = bool(phase0.needs_checking(asked, marked))
    attempt.marker = "model"
    attempt.status = "marked"
    attempt.marked_at = now()
    attempt.marking_error = None
