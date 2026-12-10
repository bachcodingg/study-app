"""Brings the database in line with the YAML bank. Runs on every deploy, before the app.

    python -m app.rehearsal.importer           # from backend/, reads REHEARSE_CONTENT_DIR

Rows are matched by code and slug, so running it twice changes nothing. Questions and
skills that leave the files are retired or hidden, never deleted. The whole import is one
transaction: if any file is wrong, nothing changes and the command fails.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.core.db import SessionLocal, now
from app.core.settings import settings
from app.courses.models import Course, Skill
from app.rehearsal.content import Bank, ContentError, QuestionFile, load_bank
from app.rehearsal.models import Criterion, Mark, Question

ORIGIN = "written"  # the bank in the repository


@dataclass
class Summary:
    courses: int = 0
    skills: int = 0
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    retired: list[str] = field(default_factory=list)
    verified: int = 0

    def __str__(self) -> str:
        lines = [
            f"{self.courses} courses, {self.skills} skills, {self.verified} questions to practise"
        ]
        for label, slugs in (
            ("added", self.added),
            ("changed", self.changed),
            ("retired", self.retired),
        ):
            if slugs:
                lines.append(f"{label}: {', '.join(slugs)}")
        return "\n".join(lines)


def _assign(row: Any, **values: Any) -> bool:
    """Set attributes that differ. True if any did."""
    changed = False
    for name, value in values.items():
        if getattr(row, name) != value:
            setattr(row, name, value)
            changed = True
    return changed


def import_bank(db: DbSession, bank: Bank) -> Summary:
    summary = Summary()
    skill_ids: dict[tuple[str, str], Any] = {}
    course_ids: dict[str, Any] = {}

    for file in bank.courses:
        course = db.scalars(select(Course).where(Course.code == file.code)).first()
        if course is None:
            course = Course(code=file.code)
            db.add(course)
        _assign(course, name=file.name, description=file.description)
        db.flush()
        course_ids[file.code] = course.id

        existing = {skill.code: skill for skill in course.skills}
        for position, skill_file in enumerate(file.skills):
            skill = existing.pop(skill_file.id, None)
            if skill is None:
                skill = Skill(course_id=course.id, code=skill_file.id)
                db.add(skill)
            _assign(
                skill,
                name=skill_file.name,
                description=skill_file.description,
                position=position,
                active=True,
            )
            db.flush()
            skill_ids[file.code, skill_file.id] = skill.id
        for gone in existing.values():
            gone.active = False
        summary.courses += 1
        summary.skills += len(file.skills)

    seen = set()
    for file in bank.questions:
        seen.add(file.id)
        _import_question(db, file, course_ids[file.course], skill_ids, summary)

    for question in db.scalars(
        select(Question).where(Question.origin == ORIGIN, Question.status != "retired")
    ):
        if question.slug not in seen:
            question.status = "retired"
            question.updated_at = now()
            summary.retired.append(question.slug)

    db.commit()
    summary.verified = len(seen)
    return summary


def _import_question(
    db: DbSession,
    file: QuestionFile,
    course_id: Any,
    skill_ids: dict[tuple[str, str], Any],
    summary: Summary,
) -> None:
    question = db.scalars(select(Question).where(Question.slug == file.id)).first()
    is_new = question is None
    if question is None:
        question = Question(slug=file.id, origin=ORIGIN)
        db.add(question)
    changed = _assign(
        question,
        course_id=course_id,
        title=file.title,
        skill_id=skill_ids[file.course, file.skill],
        body_md=file.prompt,
        solution_md=file.solution,
        points=file.points,
        minutes=file.minutes,
        answer=file.answer.model_dump() if file.answer else None,
        status="verified",
    )

    existing = {criterion.key: criterion for criterion in question.criteria}
    criteria = []
    for position, step in enumerate(file.steps):
        criterion = existing.pop(step.id, None) or Criterion(key=step.id)
        changed |= criterion.id is None
        changed |= _assign(
            criterion,
            position=position,
            text=step.criterion,
            points=step.marks,
            skill_id=skill_ids[file.course, step.skill or file.skill],
            alternatives=list(step.accept),
            final=step.final,
        )
        criteria.append(criterion)
    # Steps that left the file are deleted with the orphan cascade, unless they have marks:
    # marks are never changed, so a scheme that has been used keeps its steps.
    if existing:
        ids = [c.id for c in existing.values()]
        used = db.scalar(select(func.count()).select_from(Mark).where(Mark.criterion_id.in_(ids)))
        if used:
            keys = ", ".join(sorted(existing))
            raise ContentError(
                f"{file.id}.yaml: step {keys} already has marks, so it cannot be removed. "
                "Keep the step, or give the new scheme a new question id."
            )
        changed = True
    question.criteria = criteria

    if is_new:
        summary.added.append(file.id)
    elif changed:
        summary.changed.append(file.id)
    if changed:
        question.updated_at = now()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0] if args else settings.content_dir)
    try:
        bank = load_bank(root)
    except ContentError as error:
        print(f"Question bank not imported: {error}", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        try:
            print(import_bank(db, bank))
        except ContentError as error:
            db.rollback()
            print(f"Question bank not imported: {error}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
