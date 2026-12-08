import pytest

from rehearse.answers import matches


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (["2*x*exp(3*x) + 3*x**2*exp(3*x)"], ["x*(2+3*x)*exp(3*x)"]),
        (["2 - 0.5x"], ["2 - x/2"]),
        (["-(2/3)", "0"], ["0", "-2/3"]),  # any order
        (["0.162"], ["19/117"]),  # rounded
        (["(e^2+1)/4"], ["(exp(2)+1)/4"]),
        (["3√(4)"], ["6"]),
        (["x^2/2 + C"], ["x**2/2"]),
        (["-1/a^2"], ["-1/a**2"]),
        (["ln(x)"], ["log(x)"]),  # undefined at the negative points
    ],
)
def test_equal_answers(given, expected):
    assert matches(given, expected, 0.01) is True


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (["x*(2+3*x)"], ["x*(2+3*x)*exp(3*x)"]),
        (["2 + x/2"], ["2 - x/2"]),
        (["0"], ["0", "-2/3"]),  # one root missing
        (["0.18"], ["19/117"]),
        (["x"], ["5"]),
        (["1/0"], ["5"]),
        (["9**9**9**9"], ["5"]),  # overflows instead of hanging
    ],
)
def test_different_answers(given, expected):
    assert matches(given, expected, 0.01) is False


@pytest.mark.parametrize(
    "text",
    [
        "",
        "the limit does not exist",
        "__import__('os').system('echo hacked')",
        "(1).__class__",
        "open('x')",
        "[1, 2]",
        "True",
        "sin(1, 2)",
        "1+" * 150 + "1",
    ],
)
def test_anything_else_is_not_evaluated(text):
    assert matches([text], ["5"], 0.01) is None


def test_no_answer_gives_no_verdict():
    assert matches([], ["5"], 0.01) is None
