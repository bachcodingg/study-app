"""Recompute every answer in the bank from the question itself, with SymPy."""

import pytest
import sympy as sp

from rehearse.answers import matches
from rehearse.questions import load_questions

x, y, a, h, t, u = sp.symbols("x y a h t u")
QUESTIONS = load_questions()


def roots(expression, variable=x):
    return sp.solve(expression, variable)


def tangent(curve, at):
    return curve.subs(x, at) + sp.diff(curve, x).subs(x, at) * (x - at)


def implicit_tangent():
    curve = x**2 + x * y + y**2 - 7
    point = {x: 1, y: 2}
    assert curve.subs(point) == 0
    slope = (-sp.diff(curve, x) / sp.diff(curve, y)).subs(point)
    return 2 + slope * (x - 1)


def best_box():
    side = sp.Symbol("side", positive=True)
    area = side**2 + 4 * side * (32 / side**2)
    [best] = sp.solve(sp.diff(area, side), side)
    assert sp.diff(area, side, 2).subs(side, best) > 0
    return [best, 32 / best**2]


def ladder():
    distance = 3 + sp.Rational(6, 10) * t
    return -sp.diff(sp.sqrt(25 - distance**2), t).subs(t, 0)


def cubic():
    f = x**3 - 6 * x**2 + 9 * x + 1
    return [*roots(sp.diff(f, x)), *roots(sp.diff(f, x, 2))]


def area_between():
    low, high = sorted(roots(x**2 - x - 2))
    return sp.integrate(x + 2 - x**2, (x, low, high))


def critical_point():
    f = x**2 + x * y + y**2 - 3 * x
    solution = sp.solve([sp.diff(f, x), sp.diff(f, y)], [x, y])
    return [solution[x], solution[y]]


EXPECTED = {
    "calc-01": lambda: sp.solveset(sp.diff(x**2 * sp.exp(3 * x), x), x, sp.S.Reals),
    "calc-02": lambda: tangent((2 * x + 1) / (x**2 + 1), 1),
    "calc-03": lambda: sp.limit((1 - sp.cos(2 * x)) / (x * sp.sin(x)), x, 0),
    "calc-04": lambda: sp.limit(sp.sqrt(x**2 + 6 * x) - x, x, sp.oo),
    "calc-05": implicit_tangent,
    "calc-06": best_box,
    "calc-07": ladder,
    "calc-08": cubic,
    "calc-10": lambda: sp.limit((1 / (a + h) - 1 / a) / h, h, 0),
    "calc-11": lambda: sp.series(sp.log(1 + x), x, 0, 3).removeO().subs(x, sp.Rational(1, 10)),
    "calc-12": lambda: sp.integrate(sp.Rational(1, 4) / sp.sqrt(u), (u, 1, 9)),
    "calc-13": lambda: sp.integrate(x * sp.exp(2 * x), (x, 0, 1)),
    "calc-14": area_between,
    "calc-15": critical_point,
}


def test_every_question_with_an_answer_is_recomputed():
    assert EXPECTED.keys() == {q.id for q in QUESTIONS.values() if q.answer}


@pytest.mark.parametrize("question_id", EXPECTED)
def test_answer_is_right(question_id):
    computed = EXPECTED[question_id]()
    if not isinstance(computed, list | sp.FiniteSet):
        computed = [computed]
    answer = QUESTIONS[question_id].answer
    strings = [sp.sstr(sp.simplify(value)) for value in computed]
    # One tenth of the tolerance: rounding in the bank must be far finer than in an answer.
    assert matches(strings, answer.values, answer.tolerance / 10) is True, strings


@pytest.mark.parametrize("question", QUESTIONS.values(), ids=lambda q: q.id)
def test_scheme_is_usable(question):
    assert 4 <= question.total <= 8
    for text in [question.prompt, question.solution, *(s.criterion for s in question.steps)]:
        assert text.count("$") % 2 == 0, f"unbalanced $ in: {text}"
        assert not any(c in text for c in "\t\f\b\r"), "a backslash was read as an escape"
