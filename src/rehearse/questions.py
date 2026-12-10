"""Exam questions and their marking schemes, one YAML file per question."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from rehearse.errors import RehearseError

QUESTIONS_DIR = Path("questions")
Text = Annotated[str, Field(min_length=1)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Step(Strict):
    """One yes/no decision of the marking scheme."""

    id: str = Field(pattern=r"^[a-h]$")
    marks: Literal[1, 2]
    criterion: Text
    accept: list[Text] = []  # other ways to earn the step
    final: bool = False  # needs the right value, so errors are not carried forward
    skill: str | None = None  # for the web app; the marking test ignores it


class Answer(Strict):
    """The final answer, so that code can check it independently of the model."""

    what: Text  # tells the model what to copy from the page
    values: list[Text] = Field(min_length=1, max_length=4)  # in any order
    tolerance: float = Field(default=0.01, gt=0, lt=0.2)  # relative


class Question(Strict):
    id: str = Field(pattern=r"^[a-z]+-\d\d$")
    course: str = Field(pattern=r"^[a-z][a-z0-9-]*$")  # a file in courses/
    title: Text
    skill: str | None = None  # for the web app; the marking test ignores it
    minutes: int = Field(ge=2, le=40)
    prompt: Text
    solution: Text
    steps: list[Step] = Field(min_length=3, max_length=8)
    answer: Answer | None = None  # proofs have none

    @property
    def total(self) -> int:
        return sum(step.marks for step in self.steps)

    @model_validator(mode="after")
    def _consistent(self) -> Question:
        ids = [step.id for step in self.steps]
        if ids != sorted(set(ids)):
            raise ValueError("step ids must be unique and in order")
        if (self.answer is not None) != any(step.final for step in self.steps):
            raise ValueError("a question has an answer exactly when it has a final step")
        return self


def load_question(path: Path) -> Question:
    try:
        question = Question.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (yaml.YAMLError, ValidationError) as error:
        raise RehearseError(f"{path}: {error}") from error
    if path.stem != question.id:
        raise RehearseError(f"{path}: the file name must match the id '{question.id}'")
    return question


def load_questions(directory: Path = QUESTIONS_DIR) -> dict[str, Question]:
    paths = sorted(directory.glob("*.yaml"))
    if not paths:
        raise RehearseError(f"no questions in '{directory}'. Run this from the project folder.")
    return {question.id: question for question in map(load_question, paths)}


def register(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser("questions", help="check and list the question bank")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> None:
    questions = load_questions()
    for question in questions.values():
        steps = len(question.steps)
        print(f"{question.id:9} {question.total:2} marks  {steps} steps  {question.title}")
    marks = sum(question.total for question in questions.values())
    print(f"\n{len(questions)} questions, {marks} marks")
