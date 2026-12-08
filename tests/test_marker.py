import json

import pytest

from rehearse.marker import (
    MODELS,
    SYSTEM,
    InvalidMarking,
    Marked,
    build_request,
    needs_checking,
    output_schema,
    parse,
    request_key,
)
from rehearse.marks import RULES
from rehearse.questions import load_questions

QUESTIONS = load_questions()
QUESTION = QUESTIONS["calc-01"]
PROOF = QUESTIONS["calc-09"]


def marking(question=QUESTION, verdict="yes", **changes):
    step = {"quote": "", "reason": "because", "verdict": verdict, "error": "none"}
    body = {"steps": {s.id: step for s in question.steps}, "final_answer": ["0", "-2/3"]}
    return body | changes


def test_request_has_the_photo_the_scheme_and_the_rules():
    request = build_request(QUESTION, [b"one", b"two"], MODELS["haiku"], "medium")
    *images, text = request["messages"][0]["content"]
    assert [image["type"] for image in images] == ["image", "image"]
    assert QUESTION.steps[0].criterion in text["text"]
    assert "Step d FINAL" in text["text"]
    assert request["model"] == "claude-haiku-5-5"
    assert all(rule in SYSTEM for rule in RULES)
    assert not {"temperature", "top_p", "tools", "thinking"} & request.keys()


def test_the_model_is_not_told_what_the_steps_are_worth():
    request = build_request(QUESTION, [b"one"], MODELS["haiku"], "medium")
    assert "marks:" not in request["messages"][0]["content"][-1]["text"]


def test_schema_requires_every_step():
    steps = output_schema(QUESTION)["properties"]["steps"]
    assert steps["required"] == ["a", "b", "c", "d"]
    assert "final_answer" not in output_schema(PROOF)["properties"]


def test_key_changes_with_anything_that_changes_the_result():
    base = build_request(QUESTION, [b"one"], MODELS["haiku"], "medium")
    others = [
        build_request(QUESTION, [b"two"], MODELS["haiku"], "medium"),
        build_request(QUESTION, [b"one"], MODELS["opus"], "medium"),
        build_request(QUESTION, [b"one"], MODELS["haiku"], "high"),
        build_request(PROOF, [b"one"], MODELS["haiku"], "medium"),
        base | {"system": "different"},
    ]
    assert len({request_key(r) for r in [base, *others]}) == 6


def test_parses_a_complete_marking():
    assert parse(json.dumps(marking()), QUESTION).verdicts == dict.fromkeys("abcd", "yes")


@pytest.mark.parametrize(
    "text",
    [
        "I think this is good",
        json.dumps(marking(verdict="partly")),
        json.dumps(marking(question=PROOF)),
        json.dumps(marking(score=5)),
    ],
)
def test_rejects_anything_else(text):
    with pytest.raises(InvalidMarking):
        parse(text, QUESTION)


@pytest.mark.parametrize(
    ("verdict", "final_answer", "expected"),
    [
        ("yes", ["0", "-2/3"], False),
        ("yes", ["0", "2/3"], True),  # the model gave the mark, the value is wrong
        ("no", ["-2/3", "0"], True),  # the model refused it, the value is right
        ("no", ["0"], False),
        ("yes", [], None),
        ("yes", ["x is zero"], None),
    ],
)
def test_code_cross_checks_the_final_answer(verdict, final_answer, expected):
    marked = Marked.model_validate(marking(verdict=verdict, final_answer=final_answer))
    assert needs_checking(QUESTION, marked) is expected


def test_proofs_have_no_cross_check():
    marked = Marked.model_validate(marking(question=PROOF, final_answer=[]))
    assert needs_checking(PROOF, marked) is None
