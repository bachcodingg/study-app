"""Compare a student's final answer with the right one, without asking a model.

The student's answer is untrusted text copied from a photo, so it is never executed. It is
parsed into a syntax tree, and only arithmetic and a few functions are evaluated. Two
expressions count as equal when they agree at several points.
"""

from __future__ import annotations

import ast
import math
import operator
import re
from collections.abc import Callable
from itertools import permutations

MAX_LENGTH = 200
POINTS = [0.37, 1.13, 2.41, 0.83, -0.71, -1.59]
MIN_POINTS = 3  # an expression must be defined at this many of them

CONSTANTS = {"pi": math.pi, "e": math.e, "E": math.e, "C": 0.0}  # C: constant of integration
FUNCTIONS: dict[str, Callable[[float], float]] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "exp": math.exp,
    "ln": math.log,
    "log": math.log,
    "sqrt": math.sqrt,
    "abs": abs,
}
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
ALLOWED = (
    ast.Constant, ast.Name, ast.Load, ast.UnaryOp, ast.USub, ast.UAdd, ast.BinOp, ast.Call,
    *OPERATORS,
)  # fmt: skip


class Unparseable(ValueError):
    """The text is not an expression this module understands."""


def parse(text: str) -> ast.expr:
    if len(text) > MAX_LENGTH:
        raise Unparseable("too long")
    cleaned = text.strip().replace("^", "**").replace("−", "-").replace("·", "*")
    cleaned = cleaned.replace("π", "pi").replace("√", "sqrt")
    cleaned = re.sub(r"(?<![A-Za-z])(\d+(?:\.\d+)?)\s*(?=[A-Za-z(])", r"\1*", cleaned)  # 2x -> 2*x
    cleaned = re.sub(r"\)\s*(?=[A-Za-z0-9(])", ")*", cleaned)  # (a)(b) -> (a)*(b)
    try:
        node = ast.parse(cleaned, mode="eval").body
    except (SyntaxError, ValueError, MemoryError, RecursionError) as error:
        raise Unparseable(text) from error
    for part in ast.walk(node):
        if not isinstance(part, ALLOWED):
            raise Unparseable(text)
        if isinstance(part, ast.Call) and getattr(part.func, "id", None) not in FUNCTIONS:
            raise Unparseable(text)
    return node


def variables(node: ast.expr) -> set[str]:
    names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
    return names - CONSTANTS.keys() - FUNCTIONS.keys()


def evaluate(node: ast.expr, env: dict[str, float]) -> float:
    match node:
        case ast.Constant(value=bool()):
            raise Unparseable("not a number")
        case ast.Constant(value=int() | float() as number):
            return float(number)  # floats overflow quickly, where integers would hang
        case ast.Name(id=name) if name in CONSTANTS or name in env:
            return env[name] if name in env else CONSTANTS[name]
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            return -evaluate(operand, env)
        case ast.UnaryOp(op=ast.UAdd(), operand=operand):
            return evaluate(operand, env)
        case ast.BinOp(left=left, op=op, right=right) if type(op) in OPERATORS:
            value = OPERATORS[type(op)](evaluate(left, env), evaluate(right, env))
            if isinstance(value, complex):
                raise ValueError("complex number")
            return value
        case ast.Call(func=ast.Name(id=name), args=[argument], keywords=[]) if name in FUNCTIONS:
            return FUNCTIONS[name](evaluate(argument, env))
    raise Unparseable(ast.dump(node)[:80])


def _value(node: ast.expr, env: dict[str, float]) -> float | None:
    """The value at a point, or None where the expression is undefined."""
    try:
        value = evaluate(node, env)
    except Unparseable:
        raise
    except (ArithmeticError, ValueError):
        return None
    return value if math.isfinite(value) else None


def same(given: ast.expr, expected: ast.expr, tolerance: float) -> bool:
    names = sorted(variables(expected))
    if not variables(given) <= set(names):
        return False
    agreed = 0
    for start in range(len(POINTS) if names else 1):
        env = {name: POINTS[(start + 2 * i) % len(POINTS)] for i, name in enumerate(names)}
        a, b = _value(given, env), _value(expected, env)
        if a is None or b is None:
            continue
        if abs(a - b) > max(tolerance * abs(b), 1e-9):
            return False
        agreed += 1
    return agreed >= (MIN_POINTS if names else 1)


def matches(given: list[str], expected: list[str], tolerance: float) -> bool | None:
    """True or False, or None when the student's answer is missing or cannot be read."""
    if not given:
        return None
    try:
        got = [parse(text) for text in given]
        want = [parse(text) for text in expected]
        if len(got) != len(want):
            return False
        return any(
            all(same(a, b, tolerance) for a, b in zip(order, want, strict=True))
            for order in permutations(got)
        )
    except (Unparseable, RecursionError):
        return None
