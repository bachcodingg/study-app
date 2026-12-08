import pytest

from rehearse.errors import RehearseError
from rehearse.marker import Marked
from rehearse.plan import Planned
from rehearse.questions import load_questions
from rehearse.report import (
    Evidence,
    ModelOutcome,
    choose_marker,
    decide,
    load_interviews,
    write_report,
)
from rehearse.runner import Result
from rehearse.stats import compare, summarise

QUESTIONS = load_questions()
QUESTION = QUESTIONS["calc-03"]  # four steps of one mark
PLAN = [Planned(f"A{i:03}", QUESTION.id, "me", "honest") for i in range(1, 101)]
RIGHT = dict.fromkeys("abcd", "yes")
SLIGHTLY_OFF = RIGHT | {"d": "no"}  # 25%
BADLY_OFF = RIGHT | {"c": "no", "d": "no"}  # 50%
GOOD_INTERVIEWS = [True] * 5 + [False] * 3


def model(name="haiku", slightly=0, badly=0, n=100, refused=0, cost=0.01):
    """A model that marks n answers: some slightly wrong, some badly, the rest right."""
    verdicts = [SLIGHTLY_OFF] * slightly + [BADLY_OFF] * badly
    verdicts += [RIGHT] * (n - len(verdicts))
    results = {}
    for i, (planned, given) in enumerate(zip(PLAN, verdicts, strict=False)):
        steps = {
            s: {"quote": "", "reason": "a | b", "verdict": v, "error": "other"}
            for s, v in given.items()
        }
        ok = i < n - refused
        results[planned.answer_id] = Result(
            answer_id=planned.answer_id,
            question_id=QUESTION.id,
            model=name,
            effort="medium",
            key="k",
            status="ok" if ok else "refusal",
            marked=Marked.model_validate({"steps": steps, "final_answer": ["2"]}) if ok else None,
            cost=cost,
        )
    marks = {a: r.marked.verdicts for a, r in results.items() if r.marked}
    outcome = ModelOutcome(name, results, compare(reference(), marks, PLAN, QUESTIONS), stale=0)
    outcome.summary = summarise(outcome.compared) if outcome.compared else None
    return outcome


def reference(n=100):
    return {p.answer_id: RIGHT for p in PLAN[:n]}


def evidence(*models, interviews=GOOD_INTERVIEWS, n=100):
    return Evidence(PLAN, QUESTIONS, "kim", reference(n), [], {}, list(models), interviews)


def test_go_picks_the_cheapest_model_that_passes():
    decision = decide(
        evidence(
            model("haiku", badly=10, cost=0.001),
            model("sonnet", slightly=20, cost=0.02),
            model("opus", cost=0.05),
        )
    )
    assert (decision.verdict, decision.model) == ("GO", "sonnet")


@pytest.mark.parametrize(
    ("slightly", "badly", "verdict"),
    [
        (32, 0, "GO"),  # 8.0% average error, exactly at the limit
        (33, 0, "CHANGE COURSE"),
        (0, 3, "GO"),  # 3% badly wrong, exactly at the limit
        (0, 4, "CHANGE COURSE"),
    ],
)
def test_limits(slightly, badly, verdict):
    assert decide(evidence(model(slightly=slightly, badly=badly))).verdict == verdict


def test_stops_if_students_do_not_use_past_papers():
    few = [True] * 4 + [False] * 4
    assert decide(evidence(model(), interviews=few)).verdict == "STOP AND RECONSIDER"


def test_waits_for_missing_evidence():
    assert decide(evidence(model(), interviews=[True] * 7)).verdict == "NOT YET"
    assert decide(evidence(model(), n=50)).verdict == "NOT YET"
    assert decide(evidence()).verdict == "NOT YET"


def test_an_unfinished_model_matters_only_if_no_other_passes():
    unfinished = model("opus", n=10)
    assert decide(evidence(model("haiku", badly=10), unfinished)).verdict == "NOT YET"
    assert decide(evidence(model("haiku"), unfinished)).verdict == "GO"


def test_a_model_that_often_refuses_fails():
    assert decide(evidence(model(refused=10))).verdict == "CHANGE COURSE"


def test_report_is_complete_and_its_tables_are_not_broken_by_model_text():
    found = evidence(model(slightly=20, badly=2), model("opus", n=0))
    report = write_report(found, decide(found))
    assert "Gate 1: GO" in report and "SIMULATED" not in report
    assert "6.0% (haiku)" in report
    assert r"a \| b" in report
    assert len(found.models) == 2  # writing the report changes nothing


def test_report_before_any_model_has_run():
    found = evidence()
    assert "no marks yet" in write_report(found, decide(found))


def test_interviews(tmp_path):
    path = tmp_path / "interviews.csv"
    assert load_interviews(path) == []
    path.write_text("student,uses_past_papers,note\n1,Yes,\n2,no,busy\n", encoding="utf-8")
    assert load_interviews(path) == [True, False]
    path.write_text("student,uses_past_papers,note\n1,sometimes,\n", encoding="utf-8")
    with pytest.raises(RehearseError, match="yes or no"):
        load_interviews(path)


def test_the_main_marker_must_be_clear(tmp_path):
    folder = tmp_path / "marks"
    folder.mkdir()
    with pytest.raises(RehearseError, match="no human marks"):
        choose_marker(tmp_path, None)
    (folder / "kim.csv").touch()
    assert choose_marker(tmp_path, None) == ("kim", [])
    (folder / "lee.csv").touch()
    with pytest.raises(RehearseError, match="--marker"):
        choose_marker(tmp_path, None)
    assert choose_marker(tmp_path, "lee") == ("lee", ["kim"])
