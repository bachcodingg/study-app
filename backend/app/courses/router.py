"""Courses and their skills. Signed-in users only, as is everything that is not sign-in."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.accounts.deps import current_user
from app.core.db import get_db
from app.courses.models import Course

router = APIRouter(prefix="/api/v1", tags=["courses"], dependencies=[Depends(current_user)])


class CourseOut(BaseModel):
    code: str
    name: str
    description: str


class SkillOut(BaseModel):
    code: str
    name: str
    description: str


class CourseDetail(CourseOut):
    skills: list[SkillOut]


def course_by_code(db: DbSession, code: str) -> Course:
    course = db.scalars(select(Course).where(Course.code == code)).first()
    if course is None:
        raise HTTPException(404, "No such course")
    return course


@router.get("/courses")
def list_courses(db: DbSession = Depends(get_db)) -> list[CourseOut]:
    courses = db.scalars(select(Course).order_by(Course.name))
    return [CourseOut(code=c.code, name=c.name, description=c.description) for c in courses]


@router.get("/courses/{code}")
def get_course(code: str, db: DbSession = Depends(get_db)) -> CourseDetail:
    course = course_by_code(db, code)
    return CourseDetail(
        code=course.code,
        name=course.name,
        description=course.description,
        skills=[
            SkillOut(code=s.code, name=s.name, description=s.description)
            for s in course.skills
            if s.active
        ],
    )
