"""Browsing courses and opening questions."""

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.settings import REPO_ROOT
from app.courses.models import Skill
from app.rehearsal import importer
from app.rehearsal.content import load_bank
from app.rehearsal.models import Question


@pytest.fixture(autouse=True)
def bank():
    with SessionLocal() as db:
        importer.import_bank(db, load_bank(REPO_ROOT))


@pytest.mark.parametrize(
    "path", ["/courses", "/courses/calculus", "/courses/calculus/questions", "/questions/calc-01"]
)
def test_signed_out_sees_nothing(client, path):
    assert client.get(f"/api/v1{path}").status_code == 401


def test_courses(signed_in):
    courses = signed_in.get("/api/v1/courses").json()
    assert [c["code"] for c in courses] == ["calculus", "statistics"]
    detail = signed_in.get("/api/v1/courses/statistics").json()
    assert detail["name"] == "Statistics"
    assert detail["skills"][0] == {
        "code": "conditional-probability",
        "name": "Conditional probability and Bayes",
        "description": "Total probability and Bayes' theorem, the right way round.",
    }
    assert signed_in.get("/api/v1/courses/algebra").status_code == 404


def test_questions_follow_the_order_of_the_skills(signed_in):
    skills = [s["code"] for s in signed_in.get("/api/v1/courses/calculus").json()["skills"]]
    questions = signed_in.get("/api/v1/courses/calculus/questions").json()
    assert len(questions) == 15
    order = [skills.index(q["skill"]["code"]) for q in questions]
    assert order == sorted(order)
    limits = [q["slug"] for q in questions if q["skill"]["code"] == "limits"]
    assert limits == ["calc-03", "calc-04"]
    assert questions[0].keys() == {"slug", "title", "points", "minutes", "skill"}


def test_a_question_comes_without_its_solution(signed_in):
    r = signed_in.get("/api/v1/questions/calc-13")
    assert r.status_code == 200
    question = r.json()
    assert question["title"] == "Integration by parts"
    assert question["course"] == {"code": "calculus", "name": "Calculus"}
    assert question["skill"]["name"] == "Integration by parts"
    assert question["steps"] == 5 and question["points"] >= 5
    assert "e^{2x}" in question["body_md"]
    assert "solution" not in str(question.keys()) and "criteria" not in question


def test_the_scheme(signed_in):
    question = signed_in.get("/api/v1/questions/stat-07").json()
    scheme = signed_in.get("/api/v1/questions/stat-07/scheme").json()
    assert scheme["solution_md"]
    assert [c["key"] for c in scheme["criteria"]] == list("abcdef")
    assert sum(c["points"] for c in scheme["criteria"]) == question["points"]
    first = scheme["criteria"][0]
    assert first["skill"] == {"code": "test-logic", "name": "Hypotheses and decisions"}
    assert scheme["criteria"][-1]["final"] is True


def test_only_verified_questions_are_served(signed_in):
    with SessionLocal() as db:
        db.scalars(select(Question).where(Question.slug == "calc-01")).one().status = "retired"
        db.commit()
    assert signed_in.get("/api/v1/questions/calc-01").status_code == 404
    assert signed_in.get("/api/v1/questions/calc-01/scheme").status_code == 404
    slugs = [q["slug"] for q in signed_in.get("/api/v1/courses/calculus/questions").json()]
    assert "calc-01" not in slugs and len(slugs) == 14
    assert signed_in.get("/api/v1/questions/nope-01").status_code == 404


def test_hidden_skills_are_not_listed(signed_in):
    with SessionLocal() as db:
        db.scalars(select(Skill).where(Skill.code == "regression")).one().active = False
        db.commit()
    skills = [s["code"] for s in signed_in.get("/api/v1/courses/statistics").json()["skills"]]
    assert "regression" not in skills
