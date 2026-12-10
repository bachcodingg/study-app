"""Reads the question bank from YAML: courses/<code>.yaml and questions/<id>.yaml.

The question format is the one the Phase 0 marking test uses (src/rehearse/questions.py),
plus `skill`. Everything is checked before anything is written, so a mistake in one file
stops the import instead of leaving half a bank.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

Text = Annotated[str, Field(min_length=1)]
Code = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]*$", max_length=40)]


class ContentError(Exception):
    pass


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class SkillFile(Strict):
    id: Code
    name: Text
    description: str = ""


class CourseFile(Strict):
    code: Code
    name: Text
    description: str = ""
    skills: list[SkillFile] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique(self) -> CourseFile:
        ids = [skill.id for skill in self.skills]
        if len(ids) != len(set(ids)):
            raise ValueError("skill ids must be unique")
        return self


class StepFile(Strict):
    id: str = Field(pattern=r"^[a-h]$")
    marks: Literal[1, 2]
    criterion: Text
    accept: list[Text] = []
    final: bool = False
    skill: Code | None = None  # when the step tests something other than the question's skill


class AnswerFile(Strict):
    what: Text
    values: list[Text] = Field(min_length=1, max_length=4)
    tolerance: float = Field(default=0.01, gt=0, lt=0.2)


class QuestionFile(Strict):
    id: str = Field(pattern=r"^[a-z]+-\d\d$")
    course: Code
    title: Text
    skill: Code
    minutes: int = Field(ge=2, le=40)
    prompt: Text
    solution: Text
    steps: list[StepFile] = Field(min_length=3, max_length=8)
    answer: AnswerFile | None = None

    @property
    def points(self) -> int:
        return sum(step.marks for step in self.steps)

    @model_validator(mode="after")
    def _consistent(self) -> QuestionFile:
        ids = [step.id for step in self.steps]
        if ids != sorted(set(ids)):
            raise ValueError("step ids must be unique and in order")
        if (self.answer is not None) != any(step.final for step in self.steps):
            raise ValueError("a question has an answer exactly when it has a final step")
        return self


@dataclass(frozen=True)
class Bank:
    courses: list[CourseFile]
    questions: list[QuestionFile]


def _load[T: BaseModel](path: Path, model: type[T]) -> T:
    try:
        return model.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise ContentError(f"{path.name}: {error}") from error


def load_bank(root: Path) -> Bank:
    """Every course and question under `root`, checked against each other."""
    course_paths = sorted((root / "courses").glob("*.yaml"))
    question_paths = sorted((root / "questions").glob("*.yaml"))
    if not course_paths:
        raise ContentError(f"no course files in {root / 'courses'}")

    courses = [_load(path, CourseFile) for path in course_paths]
    for path, course in zip(course_paths, courses, strict=True):
        if path.stem != course.code:
            raise ContentError(f"{path.name}: the file name must match the code '{course.code}'")
    skills = {course.code: {skill.id for skill in course.skills} for course in courses}

    questions = [_load(path, QuestionFile) for path in question_paths]
    for path, question in zip(question_paths, questions, strict=True):
        where = path.name
        if path.stem != question.id:
            raise ContentError(f"{where}: the file name must match the id '{question.id}'")
        if question.course not in skills:
            raise ContentError(f"{where}: no course file for '{question.course}'")
        named = {question.skill} | {step.skill for step in question.steps if step.skill}
        unknown = sorted(named - skills[question.course])
        if unknown:
            raise ContentError(f"{where}: {question.course} has no skill {', '.join(unknown)}")
    return Bank(courses, questions)
