"""Recompute every answer in the bank from the question itself, with SymPy."""

import pytest
import sympy as sp
from sympy import stats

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


def density():
    shape = x * (2 - x)
    c = 1 / sp.integrate(shape, (x, 0, 2))
    mean = sp.integrate(x * c * shape, (x, 0, 2))
    return [c, mean, sp.integrate((x - mean) ** 2 * c * shape, (x, 0, 2))]


def normal_packets():
    weight = stats.Normal("W", 500, 4)
    lower_tail = stats.cdf(weight)(494).evalf()
    return [lower_tail, sp.nsolve(stats.cdf(weight)(x) - 0.95, x, 505)]


def t_interval():
    t_15 = student_t_quantile(15, 0.975)
    return [52.3 - t_15 * 1.2, 52.3 + t_15 * 1.2]


def student_t_quantile(df, probability):
    density = sp.gamma(sp.Rational(df + 1, 2)) / (
        sp.sqrt(df * sp.pi) * sp.gamma(sp.Rational(df, 2))
    )

    def tail(q):
        return float(sp.Integral(density * (1 + x**2 / df) ** (-sp.Rational(df + 1, 2)), (x, 0, q)))

    low, high = 0.0, 10.0
    for _ in range(30):
        middle = (low + high) / 2
        low, high = (middle, high) if tail(middle) < probability - 0.5 else (low, middle)
    return low


def chi_squared():
    observed = sp.Matrix([[45, 15], [25, 15]])
    total = sum(observed)
    return sum(
        (observed[i, j] - sum(observed[i, :]) * sum(observed[:, j]) / total) ** 2
        / (sum(observed[i, :]) * sum(observed[:, j]) / total)
        for i in range(2)
        for j in range(2)
    )


def least_squares():
    b0, b1 = sp.symbols("b0 b1")
    points = [(1, 2), (2, 3), (3, 5), (4, 4), (5, 6)]
    error = sum((b0 + b1 * px - py) ** 2 for px, py in points)
    line = sp.solve([sp.diff(error, b0), sp.diff(error, b1)], [b0, b1])
    return [line[b1], line[b0], line[b0] + 6 * line[b1]]


def maximum_likelihood():
    rate = sp.Symbol("rate", positive=True)
    log_likelihood = sum(sp.log(rate) - rate * value for value in (2, 3, 7))
    return sp.solve(sp.diff(log_likelihood, rate), rate)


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
    "stat-01": lambda: sp.Rational(2 * 95, 2 * 95 + 98 * 10),
    "stat-02": lambda: stats.P(stats.Binomial("X", 8, sp.Rational(1, 4)) >= 2),
    "stat-03": lambda: sum(sp.exp(-6) * 6**k / sp.factorial(k) for k in range(3)),
    "stat-04": density,
    "stat-05": normal_packets,
    "stat-06": t_interval,
    "stat-07": lambda: (sp.Rational(192, 10) - 20) / (2 / sp.sqrt(25)),
    "stat-08": chi_squared,
    "stat-09": least_squares,
    "stat-10": maximum_likelihood,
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
