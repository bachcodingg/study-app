"""Questions, and attempts at them: photos, handing in, marks.

A question and its marking scheme are separate on purpose: the question screen never holds
the solution, so it cannot show it by accident. An attempt carries the scheme only once it
is handed in. Only verified questions are served, and only to their owner are attempts.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.accounts.deps import current_user
from app.core.db import get_db
from app.courses.models import Course, Skill
from app.courses.router import course_by_code
from app.rehearsal import attempts, marking, photos, worker
from app.rehearsal.models import Attempt, Photo, Question

router = APIRouter(prefix="/api/v1", tags=["rehearsal"], dependencies=[Depends(current_user)])


class SkillRef(BaseModel):
    code: str
    name: str

    @classmethod
    def of(cls, skill: Skill) -> SkillRef:
        return cls(code=skill.code, name=skill.name)


class QuestionSummary(BaseModel):
    slug: str
    title: str
    points: int
    minutes: int
    skill: SkillRef


class CourseRef(BaseModel):
    code: str
    name: str


class AttemptSummary(BaseModel):
    id: uuid.UUID
    status: str
    score: int | None
    max_score: int
    started_at: datetime


class QuestionOut(QuestionSummary):
    course: CourseRef
    body_md: str
    steps: int
    attempts: list[AttemptSummary] = []  # yours, newest first


class CriterionOut(BaseModel):
    key: str
    text: str
    points: int
    final: bool
    alternatives: list[str]
    skill: SkillRef


class SchemeOut(BaseModel):
    solution_md: str
    criteria: list[CriterionOut]


def _skills(db: DbSession, ids) -> dict:
    return {s.id: s for s in db.scalars(select(Skill).where(Skill.id.in_(set(ids))))}


def _verified(db: DbSession, slug: str) -> Question:
    question = db.scalars(
        select(Question).where(Question.slug == slug, Question.status == "verified")
    ).first()
    if question is None:
        raise HTTPException(404, "No such question")
    return question


@router.get("/courses/{code}/questions")
def list_questions(code: str, db: DbSession = Depends(get_db)) -> list[QuestionSummary]:
    """In the order of the course's skills, so the list reads like the course."""
    course = course_by_code(db, code)
    rows = db.execute(
        select(Question, Skill)
        .join(Skill, Question.skill_id == Skill.id)
        .where(Question.course_id == course.id, Question.status == "verified")
        .order_by(Skill.position, Question.slug)
    )
    return [
        QuestionSummary(
            slug=q.slug, title=q.title, points=q.points, minutes=q.minutes, skill=SkillRef.of(s)
        )
        for q, s in rows
    ]


def _question_out(db: DbSession, question: Question, user_id=None) -> QuestionOut:
    course = db.get(Course, question.course_id)
    skill = db.get(Skill, question.skill_id)
    mine = []
    if user_id is not None:
        mine = db.scalars(
            select(Attempt)
            .where(Attempt.user_id == user_id, Attempt.question_id == question.id)
            .order_by(Attempt.started_at.desc())
            .limit(5)
        )
    return QuestionOut(
        slug=question.slug,
        title=question.title,
        points=question.points,
        minutes=question.minutes,
        skill=SkillRef.of(skill),
        course=CourseRef(code=course.code, name=course.name),
        body_md=question.body_md,
        steps=len(question.criteria),
        attempts=[
            AttemptSummary(
                id=a.id,
                status=a.status,
                score=a.score,
                max_score=a.max_score,
                started_at=a.started_at,
            )
            for a in mine
        ],
    )


@router.get("/questions/{slug}")
def get_question(
    slug: str, user=Depends(current_user), db: DbSession = Depends(get_db)
) -> QuestionOut:
    return _question_out(db, _verified(db, slug), user.id)


def _scheme(db: DbSession, question: Question) -> SchemeOut:
    skills = _skills(db, (c.skill_id for c in question.criteria))
    return SchemeOut(
        solution_md=question.solution_md,
        criteria=[
            CriterionOut(
                key=c.key,
                text=c.text,
                points=c.points,
                final=c.final,
                alternatives=c.alternatives,
                skill=SkillRef.of(skills[c.skill_id]),
            )
            for c in question.criteria
        ],
    )


@router.get("/questions/{slug}/scheme")
def get_scheme(slug: str, db: DbSession = Depends(get_db)) -> SchemeOut:
    return _scheme(db, _verified(db, slug))


# --------------------------------------------------------------------------- attempts


class PhotoOut(BaseModel):
    id: uuid.UUID
    warnings: list[str]


class MarkOut(BaseModel):
    key: str
    verdict: str
    points: int
    earned: int
    quote: str
    reason: str
    error_type: str | None


class AttemptOut(BaseModel):
    id: uuid.UUID
    status: Literal["open", "marking", "self", "marked"]
    question: QuestionOut
    started_at: datetime
    submitted_at: datetime | None
    marked_at: datetime | None
    seen_before: bool
    photos: list[PhotoOut]
    max_score: int
    score: int | None
    marker: str | None
    please_check: bool
    final_answer: list[str] | None
    # Why the student marks it: off, no-photo, failed or budget. None if they chose to.
    self_reason: str | None
    # Handing in sends the photos to the model (otherwise the student marks it).
    model_marks: bool
    scheme: SchemeOut | None  # once handed in
    marks: list[MarkOut] | None  # once marked


def _attempt_out(db: DbSession, attempt: Attempt) -> AttemptOut:
    question = db.get(Question, attempt.question_id)
    handed_in = attempt.status in ("self", "marked")
    marks = None
    if attempt.status == "marked":
        by_criterion = {m.criterion_id: m for m in attempt.marks}
        marks = []
        for c in question.criteria:
            m = by_criterion[c.id]
            marks.append(
                MarkOut(
                    key=c.key,
                    verdict=m.verdict,
                    points=c.points,
                    earned=c.points if m.verdict == "yes" else 0,
                    quote=m.quote,
                    reason=m.reason,
                    error_type=m.error_type,
                )
            )
    return AttemptOut(
        id=attempt.id,
        status=attempt.status,
        question=_question_out(db, question),
        started_at=attempt.started_at,
        submitted_at=attempt.submitted_at,
        marked_at=attempt.marked_at,
        seen_before=attempt.seen_before,
        photos=[PhotoOut(id=p.id, warnings=p.warnings) for p in attempt.photos],
        max_score=attempt.max_score,
        score=attempt.score,
        marker=attempt.marker,
        please_check=attempt.please_check,
        final_answer=attempt.final_answer,
        self_reason=attempt.self_reason,
        model_marks=marking.enabled_model() is not None,
        scheme=_scheme(db, question) if handed_in else None,
        marks=marks,
    )


def _owned(db: DbSession, user, attempt_id: uuid.UUID) -> Attempt:
    try:
        return attempts.owned(db, user.id, attempt_id)
    except attempts.AttemptError as e:
        raise HTTPException(e.status, str(e)) from e


def _do(action, *args):
    try:
        return action(*args)
    except attempts.AttemptError as e:
        raise HTTPException(e.status, str(e)) from e


class StartIn(BaseModel):
    question: str = Field(max_length=40)


@router.post("/attempts")
def start_attempt(
    body: StartIn, user=Depends(current_user), db: DbSession = Depends(get_db)
) -> AttemptOut:
    """Start a question, or return the attempt at it that is still open."""
    return _attempt_out(db, attempts.start(db, user.id, _verified(db, body.question)))


@router.get("/attempts/{attempt_id}")
def get_attempt(
    attempt_id: uuid.UUID, user=Depends(current_user), db: DbSession = Depends(get_db)
) -> AttemptOut:
    return _attempt_out(db, _owned(db, user, attempt_id))


@router.post("/attempts/{attempt_id}/photos")
async def add_photo(
    attempt_id: uuid.UUID,
    request: Request,
    user=Depends(current_user),
    db: DbSession = Depends(get_db),
) -> AttemptOut:
    """The body is the image itself (image/jpeg, image/png or image/webp)."""
    attempt = _owned(db, user, attempt_id)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > photos.MAX_BYTES:
            raise HTTPException(413, "The photo is larger than 15 MB.")
    try:
        prepared = await run_in_threadpool(photos.prepare, bytes(data))
    except photos.PhotoError as e:
        raise HTTPException(422, str(e)) from e
    _do(attempts.add_photo, db, attempt, prepared)
    return _attempt_out(db, attempt)


@router.delete("/attempts/{attempt_id}/photos/{photo_id}")
def remove_photo(
    attempt_id: uuid.UUID,
    photo_id: uuid.UUID,
    user=Depends(current_user),
    db: DbSession = Depends(get_db),
) -> AttemptOut:
    attempt = _owned(db, user, attempt_id)
    _do(attempts.remove_photo, db, attempt, photo_id)
    return _attempt_out(db, attempt)


@router.get("/attempts/{attempt_id}/photos/{photo_id}")
def get_photo(
    attempt_id: uuid.UUID,
    photo_id: uuid.UUID,
    user=Depends(current_user),
    db: DbSession = Depends(get_db),
) -> Response:
    _owned(db, user, attempt_id)
    photo = db.get(Photo, photo_id)
    if photo is None or photo.attempt_id != attempt_id:
        raise HTTPException(404, "No such photo")
    # A photo never changes, but it is personal: the browser may keep it, nothing else.
    headers = {"Cache-Control": "private, max-age=86400"}
    return Response(photo.jpeg, media_type="image/jpeg", headers=headers)


class SubmitIn(BaseModel):
    mark_myself: bool = False


@router.post("/attempts/{attempt_id}/submit")
def submit(
    attempt_id: uuid.UUID,
    response: Response,
    body: SubmitIn | None = None,
    user=Depends(current_user),
    db: DbSession = Depends(get_db),
) -> AttemptOut:
    """202 while the model marks it; poll the attempt until its status is marked or self."""
    attempt = _owned(db, user, attempt_id)
    _do(attempts.submit, db, attempt, bool(body and body.mark_myself))
    if attempt.status == "marking":
        response.status_code = 202
        worker.wake()
    return _attempt_out(db, attempt)


class SelfMarksIn(BaseModel):
    verdicts: dict[str, Literal["yes", "no"]] = Field(max_length=8)


@router.post("/attempts/{attempt_id}/self-marks")
def self_mark(
    attempt_id: uuid.UUID,
    body: SelfMarksIn,
    user=Depends(current_user),
    db: DbSession = Depends(get_db),
) -> AttemptOut:
    attempt = _owned(db, user, attempt_id)
    _do(attempts.self_mark, db, attempt, body.verdicts)
    return _attempt_out(db, attempt)
