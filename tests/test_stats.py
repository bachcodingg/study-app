import pytest

from rehearse.plan import Planned
from rehearse.questions import load_questions
from rehearse.stats import compare, mean_interval, summarise, wilson

QUESTIONS = load_questions()
# calc-03 has four steps of one mark each.
PLAN = [Planned(f"A00{i}", "calc-03", "me", "honest") for i in range(1, 5)]


def marks(*rows):
    words = {"y": "yes", "n": "no", "u": "unreadable"}
    return {
        p.answer_id: {step: words[c] for step, c in zip("abcd", row, strict=True)}
        for p, row in zip(PLAN, rows, strict=False)
    }


def summary(reference, given):
    return summarise(compare(marks(*reference), marks(*given), PLAN, QUESTIONS))


def test_perfect_agreement():
    rows = ["yyyy", "ynnn", "nnnn", "yynn"]
    s = summary(rows, rows)
    assert (s.answers, s.error, s.bad, s.agreement, s.kappa) == (4, 0, 0, 1, 1)


def test_error_bias_and_bad_marks():
    s = summary(["yyyy", "yyyy", "nnnn", "yynn"], ["yyyy", "yyyn", "yynn", "yynn"])
    assert s.error == pytest.approx((0 + 0.25 + 0.5 + 0) / 4)
    assert s.bias == pytest.approx((0 - 0.25 + 0.5 + 0) / 4)
    assert s.bad == 1  # two marks of four is badly wrong, one of four is not
    assert s.agreement == pytest.approx(13 / 16)
    assert s.too_generous == pytest.approx(2 / 6)
    assert s.too_strict == pytest.approx(1 / 10)


def test_errors_that_cancel_out_still_show_in_the_steps():
    s = summary(["yynn"], ["nnyy"])
    assert (s.error, s.agreement) == (0, 0)
    assert s.kappa == pytest.approx(-1)


def test_unreadable_earns_nothing():
    s = summary(["yyyy"], ["uuuu"])
    assert (s.error, s.unreadable) == (1, 1)


def test_only_answers_marked_by_both_count():
    assert summary(["yyyy", "yyyy"], ["yyyy"]).answers == 1


def test_wilson_interval():
    low, high = wilson(3, 100)
    assert (low, high) == pytest.approx((0.0103, 0.0845), abs=0.0005)
    assert wilson(0, 100)[0] == 0 and wilson(0, 100)[1] > 0.03


def test_interval_is_wider_when_errors_cluster_in_one_question():
    values = [1.0] * 4 + [0.0] * 36
    clustered = [f"q{i // 4}" for i in range(40)]
    spread = [f"q{i % 10}" for i in range(40)]
    width = {
        name: mean_interval(values, groups)[1] - mean_interval(values, groups)[0]
        for name, groups in (("clustered", clustered), ("spread", spread))
    }
    assert width["clustered"] > width["spread"]
