"""The YAML bank: the real files load, and importing them is safe to repeat."""

import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.core.settings import REPO_ROOT
from app.courses.models import Skill
from app.rehearsal import importer
from app.rehearsal.content import ContentError, load_bank
from app.rehearsal.models import Criterion, Question


@pytest.fixture
def bank(tmp_path) -> Path:
    """A copy of the repository's bank, safe to edit."""
    for part in ("courses", "questions"):
        shutil.copytree(REPO_ROOT / part, tmp_path / part)
    return tmp_path


def run(root: Path) -> importer.Summary:
    with SessionLocal() as db:
        return importer.import_bank(db, load_bank(root))


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {path.name}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_the_real_bank_is_valid():
    bank = load_bank(REPO_ROOT)
    assert {c.code for c in bank.courses} == {"calculus", "statistics"}
    assert len(bank.questions) >= 25
    for course in bank.courses:
        used = {q.skill for q in bank.questions if q.course == course.code}
        assert used, f"{course.code} has no questions"


def test_import_creates_everything(bank):
    summary = run(bank)
    assert summary.courses == 2
    assert summary.verified == len(summary.added) == len(list((bank / "questions").iterdir()))
    with SessionLocal() as db:
        question = db.scalars(select(Question).where(Question.slug == "calc-01")).one()
        assert question.points == sum(c.points for c in question.criteria) == 5
        assert [c.key for c in question.criteria] == ["a", "b", "c", "d"]
        assert question.criteria[0].alternatives  # calc-01 step a has an `accept`
        assert question.criteria[-1].final
        assert question.answer["values"] == ["0", "-2/3"]


def test_a_step_can_show_another_skill(bank):
    run(bank)
    with SessionLocal() as db:
        question = db.scalars(select(Question).where(Question.slug == "stat-07")).one()
        skills = {c.key: db.get(Skill, c.skill_id).code for c in question.criteria}
    assert skills["a"] == "test-logic" and skills["b"] == "t-test"


def test_importing_twice_changes_nothing(bank):
    run(bank)
    again = run(bank)
    assert again.added == again.changed == again.retired == []
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Question)) == again.verified


def test_an_edit_updates_the_question_in_place(bank):
    run(bank)
    with SessionLocal() as db:
        before = db.scalars(select(Question).where(Question.slug == "calc-02")).one().id
    edit(bank / "questions/calc-02.yaml", "Finds the point of tangency", "Finds the point")
    summary = run(bank)
    assert summary.changed == ["calc-02"]
    with SessionLocal() as db:
        question = db.scalars(select(Question).where(Question.slug == "calc-02")).one()
        assert question.id == before
        assert question.criteria[0].text.startswith("Finds the point,")


def test_a_removed_step_goes(bank):
    run(bank)
    path = bank / "questions/calc-01.yaml"
    edit(
        path,
        "  - id: c\n    marks: 1\n    criterion: Sets $f'(x) = 0$ and says or shows that"
        " $e^{3x}$ is never zero, or divides it out.\n",
        "",
    )
    edit(path, "  - id: d", "  - id: c")
    assert run(bank).changed == ["calc-01"]
    with SessionLocal() as db:
        question = db.scalars(select(Question).where(Question.slug == "calc-01")).one()
        assert [c.key for c in question.criteria] == ["a", "b", "c"]
        assert question.points == 4
        rows = (
            select(func.count()).select_from(Criterion).where(Criterion.question_id == question.id)
        )
        assert db.scalar(rows) == 3


def test_a_removed_question_is_retired_and_comes_back(bank):
    run(bank)
    saved = (bank / "questions/stat-10.yaml").read_text(encoding="utf-8")
    (bank / "questions/stat-10.yaml").unlink()
    assert run(bank).retired == ["stat-10"]
    with SessionLocal() as db:
        assert db.scalars(select(Question.status).where(Question.slug == "stat-10")).one() == (
            "retired"
        )
    (bank / "questions/stat-10.yaml").write_text(saved, encoding="utf-8")
    assert run(bank).changed == ["stat-10"]
    with SessionLocal() as db:
        assert db.scalars(select(Question.status).where(Question.slug == "stat-10")).one() == (
            "verified"
        )


def test_a_removed_skill_is_hidden(bank):
    spare = "  - id: unused\n    name: Unused\n"
    edit(bank / "courses/calculus.yaml", "  - id: area\n", spare + "  - id: area\n")
    run(bank)
    edit(bank / "courses/calculus.yaml", spare, "")
    run(bank)
    with SessionLocal() as db:
        unused = db.scalars(select(Skill).where(Skill.code == "unused")).one()
        assert not unused.active


@pytest.mark.parametrize(
    ("path", "old", "new", "message"),
    [
        ("questions/calc-03.yaml", "skill: limits", "skill: limitz", "has no skill limitz"),
        ("questions/calc-03.yaml", "id: calc-03", "id: calc-99", "must match the id"),
        ("questions/calc-03.yaml", "course: calculus", "course: algebra", "no course file"),
        ("questions/calc-03.yaml", "  - id: b", "  - id: a", "unique and in order"),
        ("courses/statistics.yaml", "code: statistics", "code: stats", "must match the code"),
    ],
)
def test_a_wrong_file_stops_the_import(bank, path, old, new, message, capsys):
    run(bank)
    edit(bank / "questions/calc-01.yaml", "title: Product and chain rule", "title: Changed")
    edit(bank / path, old, new)
    with pytest.raises(ContentError, match=message):
        load_bank(bank)
    assert importer.main([str(bank)]) == 1
    assert message in capsys.readouterr().err
    with SessionLocal() as db:  # nothing was written, not even the valid edit
        title = db.scalars(select(Question.title).where(Question.slug == "calc-01")).one()
    assert title == "Product and chain rule"


def test_the_command_imports(bank, capsys):
    assert importer.main([str(bank)]) == 0
    assert "2 courses" in capsys.readouterr().out
