from collections import Counter

import pytest

from rehearse.cli import main
from rehearse.errors import RehearseError
from rehearse.html import inline
from rehearse.plan import SHOWS_SOLUTION, STYLES, load_plan, make_plan, sheet
from rehearse.questions import load_questions

QUESTIONS = load_questions()


@pytest.mark.parametrize("writers", [["me", "sam"], ["me", "sam", "kim"], ["a", "b", "c", "d"]])
def test_plan_is_complete_balanced_and_fair(writers):
    plan = make_plan(list(QUESTIONS), writers)
    assert len(plan) == len({p.answer_id for p in plan}) == 100
    assert Counter(p.style for p in plan) == dict.fromkeys(STYLES, 25)
    load = Counter(p.writer for p in plan).values()
    assert max(load) - min(load) <= 3
    # Nobody solves a question honestly after seeing its solution.
    saw = {(p.writer, p.question_id) for p in plan if p.style in SHOWS_SOLUTION}
    assert not saw & {(p.writer, p.question_id) for p in plan if p.style not in SHOWS_SOLUTION}


def test_plan_is_the_same_every_time():
    assert make_plan(list(QUESTIONS), ["a", "b"]) == make_plan(list(QUESTIONS), ["a", "b"])


def test_one_writer_is_not_enough():
    with pytest.raises(RehearseError):
        make_plan(list(QUESTIONS), ["me"])


def test_sheet_hides_solutions_from_honest_answers():
    plan = [p for p in make_plan(list(QUESTIONS), ["a", "b"]) if p.style == "honest"]
    page = sheet("a", plan, QUESTIONS)
    assert "<summary>Solution" not in page
    assert plan[0].answer_id in page or plan[1].answer_id in page


def test_command_writes_the_plan_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("rehearse.plan.load_questions", lambda: QUESTIONS)
    monkeypatch.chdir(tmp_path)
    assert main(["plan", "me", "sam", "kim"]) == 0
    assert len(load_plan()) == 100
    assert (tmp_path / "data/sheets/kim.html").exists()
    assert main(["plan", "me", "sam"]) == 1
    assert "--replace" in capsys.readouterr().err
    assert main(["plan", "../me", "sam", "--replace"]) == 1


def test_formatting_leaves_maths_alone():
    assert inline("**no** $a < b * c * d$") == "<strong>no</strong> $a &lt; b * c * d$"
