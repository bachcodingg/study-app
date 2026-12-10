"""Browsing and opening questions.

A question and its marking scheme are two requests on purpose: the question screen never
holds the solution, so it cannot show it by accident. Only verified questions are served.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.accounts.deps import current_user
from app.core.db import get_db
from app.courses.models import Course, Skill
from app.courses.router import course_by_code
from app.rehearsal.models import Question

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


class QuestionOut(QuestionSummary):
    course: CourseRef
    body_md: str
    steps: int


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


@router.get("/questions/{slug}")
def get_question(slug: str, db: DbSession = Depends(get_db)) -> QuestionOut:
    question = _verified(db, slug)
    course = db.get(Course, question.course_id)
    skill = db.get(Skill, question.skill_id)
    return QuestionOut(
        slug=question.slug,
        title=question.title,
        points=question.points,
        minutes=question.minutes,
        skill=SkillRef.of(skill),
        course=CourseRef(code=course.code, name=course.name),
        body_md=question.body_md,
        steps=len(question.criteria),
    )


@router.get("/questions/{slug}/scheme")
def get_scheme(slug: str, db: DbSession = Depends(get_db)) -> SchemeOut:
    question = _verified(db, slug)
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
