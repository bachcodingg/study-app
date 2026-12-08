"""The whole test from plan to decision, on invented data."""

from rehearse.cli import build_parser
from rehearse.demo import simulate
from rehearse.questions import load_questions

QUESTIONS = load_questions()


def test_accurate_models_lead_to_go(tmp_path):
    wrong = {"haiku": 0.15, "sonnet": 0.01, "opus": 0.01}
    decision, report = simulate(tmp_path, QUESTIONS, wrong)
    assert (decision.verdict, decision.model) == ("GO", "sonnet")
    assert "SIMULATED" in report
    assert "How far do two humans differ?" in report


def test_inaccurate_models_do_not(tmp_path):
    wrong = {"haiku": 0.3, "sonnet": 0.3, "opus": 0.3}
    assert simulate(tmp_path, QUESTIONS, wrong)[0].verdict == "CHANGE COURSE"


def test_every_command_is_available():
    help_text = build_parser().format_help()
    for command in ("questions", "plan", "photos", "marking-page", "mark", "report", "demo"):
        assert command in help_text
