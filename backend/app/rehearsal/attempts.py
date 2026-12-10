"""An attempt from start to marks.

    open --submit--> marking --model marks it--> marked
                       \\--fails twice, or over budget--> self --student marks it--> marked
    open --submit, no model or no photo---------> self

Only the student who made an attempt can see or change it.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session as DbSession

from app.core.db import now
from app.core.settings import settings
from app.llm import gateway
from app.rehearsal import marking
from app.rehearsal.models import Attempt, Mark, Photo, Question
from app.rehearsal.photos import Prepared

MAX_PHOTOS = 4


class AttemptError(Exception):
    """Shown to the student as it is."""

    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def start(db: DbSession, user_id: uuid.UUID, question: Question) -> Attempt:
    """The open attempt at this question, or a new one. Opening twice does not make two."""
    open_one = db.scalars(
        select(Attempt).where(
            Attempt.user_id == user_id,
            Attempt.question_id == question.id,
            Attempt.status == "open",
        )
    ).first()
    if open_one is not None:
        return open_one
    seen = db.scalar(
        select(
            exists().where(
                Attempt.user_id == user_id,
                Attempt.question_id == question.id,
                Attempt.submitted_at.is_not(None),
            )
        )
    )
    attempt = Attempt(
        user_id=user_id, question_id=question.id, max_score=question.points, seen_before=seen
    )
    db.add(attempt)
    db.commit()
    return attempt


def owned(db: DbSession, user_id: uuid.UUID, attempt_id: uuid.UUID) -> Attempt:
    attempt = db.get(Attempt, attempt_id)
    if attempt is None or attempt.user_id != user_id:
        raise AttemptError("No such attempt", 404)  # the same answer for someone else's
    return attempt


def _must_be(attempt: Attempt, status: str, message: str) -> None:
    if attempt.status != status:
        raise AttemptError(message)


def add_photo(db: DbSession, attempt: Attempt, prepared: Prepared) -> Photo:
    _must_be(attempt, "open", "This answer has been handed in, so its photos are final.")
    if len(attempt.photos) >= MAX_PHOTOS:
        raise AttemptError(f"An answer can have at most {MAX_PHOTOS} pages.")
    position = max((p.position for p in attempt.photos), default=-1) + 1
    photo = Photo(
        attempt_id=attempt.id,
        position=position,
        jpeg=prepared.jpeg,
        width=prepared.width,
        height=prepared.height,
        warnings=prepared.warnings,
    )
    attempt.photos.append(photo)
    db.commit()
    return photo


def remove_photo(db: DbSession, attempt: Attempt, photo_id: uuid.UUID) -> None:
    _must_be(attempt, "open", "This answer has been handed in, so its photos are final.")
    photo = next((p for p in attempt.photos if p.id == photo_id), None)
    if photo is None:
        raise AttemptError("No such photo", 404)
    attempt.photos.remove(photo)
    db.commit()


def submit(db: DbSession, attempt: Attempt, mark_myself: bool = False) -> Attempt:
    """Hand the answer in: to the model if there is one and a photo, else to the student."""
    _must_be(attempt, "open", "This answer has already been handed in.")
    attempt.submitted_at = now()
    model = marking.enabled_model()
    if mark_myself:
        reason = None
    elif model is None:
        reason = "off"
    elif not attempt.photos:
        reason = "no-photo"
    elif not gateway.can_spend(db, attempt.user_id, marking.worst_cost(model, len(attempt.photos))):
        reason = "budget"
    else:
        attempt.status = "marking"
        db.commit()
        return attempt
    attempt.status = "self"
    attempt.self_reason = reason
    db.commit()
    return attempt


def self_mark(db: DbSession, attempt: Attempt, verdicts: dict[str, str]) -> Attempt:
    """The student's yes or no for every step. Code adds up."""
    _must_be(attempt, "self", "This answer is not waiting for your marks.")
    question = db.get(Question, attempt.question_id)
    keys = [c.key for c in question.criteria]
    if sorted(verdicts) != sorted(keys):
        raise AttemptError("Mark every step, yes or no.", 422)
    if any(v not in ("yes", "no") for v in verdicts.values()):
        raise AttemptError("Each step is yes or no.", 422)
    for criterion in question.criteria:
        attempt.marks.append(
            Mark(criterion_id=criterion.id, verdict=verdicts[criterion.key], marker="self")
        )
    attempt.score = sum(c.points for c in question.criteria if verdicts[c.key] == "yes")
    attempt.marker = "self"
    attempt.status = "marked"
    attempt.marked_at = now()
    db.commit()
    return attempt


def purge_old_photos(db: DbSession) -> int:
    """Photos go after `photo_days`; the marks stay."""
    cutoff = now() - timedelta(days=settings.photo_days)
    result = db.execute(delete(Photo).where(Photo.created_at < cutoff))
    db.commit()
    return result.rowcount or 0
