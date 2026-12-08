import json
import re

import pytest
from PIL import Image

from rehearse.errors import RehearseError
from rehearse.marking_page import marking_page
from rehearse.marks import load_marks, score
from rehearse.plan import make_plan
from rehearse.questions import load_questions

QUESTIONS = load_questions()
PLAN = make_plan(list(QUESTIONS), ["me", "sam", "kim"])
FIRST = PLAN[0]
STEPS = [step.id for step in QUESTIONS[FIRST.question_id].steps]


def write(path, rows, header="answer_id,step_id,verdict"):
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


def test_code_adds_up_the_marks():
    question = QUESTIONS["calc-01"]
    assert score(question, {"a": "yes", "b": "no", "c": "unreadable", "d": "yes"}) == 3


def test_reads_marks_and_sets_unfinished_answers_aside(tmp_path):
    rows = [f"{FIRST.answer_id},{step},yes" for step in STEPS]
    other = PLAN[1].answer_id
    marks, unfinished = load_marks(
        write(tmp_path / "kim.csv", [*rows, f"{other},a,no"]), PLAN, QUESTIONS
    )
    assert marks == {FIRST.answer_id: dict.fromkeys(STEPS, "yes")}
    assert unfinished == [other]


@pytest.mark.parametrize(
    "rows", [["A001,z,yes"], ["A999,a,yes"], ["A001,a,maybe"], ["A001,a,yes", "A001,a,no"]]
)
def test_rejects_bad_marks(tmp_path, rows):
    with pytest.raises(RehearseError, match="line"):
        load_marks(write(tmp_path / "kim.csv", rows), PLAN, QUESTIONS)


def test_rejects_the_wrong_columns(tmp_path):
    with pytest.raises(RehearseError, match="columns"):
        load_marks(write(tmp_path / "kim.csv", [], header="a;b;c"), PLAN, QUESTIONS)


def test_marking_page_is_blind_and_complete(tmp_path):
    pages = {}
    for planned in PLAN[:8]:
        path = tmp_path / f"{planned.answer_id}-1.jpg"
        Image.new("RGB", (300, 400), "white").save(path)
        pages[planned.answer_id] = [path]
    page = marking_page("lee", PLAN, QUESTIONS, pages)
    assert "@@" not in page
    data = json.loads(re.search(r'id="data">(.*?)</script>', page, re.DOTALL)[1])
    assert {a["id"] for a in data["answers"]} == set(pages)
    assert data["answers"][0].keys() == {"id", "question", "images"}  # no writer, no style
    for name in ("sam", "kim", "honest", "untidy"):
        assert f'"{name}"' not in page
