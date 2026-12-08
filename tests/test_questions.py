import pytest
import yaml

from rehearse.errors import RehearseError
from rehearse.questions import load_questions

VALID = {
    "id": "calc-90",
    "course": "calculus",
    "title": "Power rule",
    "minutes": 3,
    "prompt": "Differentiate $x^3$.",
    "solution": "$3x^2$",
    "steps": [
        {"id": "a", "marks": 1, "criterion": "Uses the power rule"},
        {"id": "b", "marks": 1, "criterion": "Coefficient is 3"},
        {"id": "c", "marks": 2, "criterion": "Answer is $3x^2$", "final": True},
    ],
    "answer": {"what": "the derivative", "values": ["3*x**2"]},
}


def write(folder, name="calc-90", **changes):
    (folder / f"{name}.yaml").write_text(yaml.safe_dump(VALID | changes), encoding="utf-8")


def test_loads_a_question_and_adds_up_its_marks(tmp_path):
    write(tmp_path)
    assert load_questions(tmp_path)["calc-90"].total == 4


@pytest.mark.parametrize(
    "changes",
    [
        {"unknown_field": 1},
        {"steps": VALID["steps"][:2]},  # too few
        {"steps": [*VALID["steps"], VALID["steps"][0]]},  # repeated id
        {"answer": None},  # a final step with nothing to compare it to
        {"steps": [{**step, "marks": 3} for step in VALID["steps"]]},  # steps must stay small
    ],
)
def test_rejects_a_broken_question(tmp_path, changes):
    write(tmp_path, **changes)
    with pytest.raises(RehearseError, match=r"calc-90\.yaml"):
        load_questions(tmp_path)


def test_file_name_must_match_the_id(tmp_path):
    write(tmp_path, name="calc-91")
    with pytest.raises(RehearseError, match="file name"):
        load_questions(tmp_path)


def test_an_empty_folder_is_an_error(tmp_path):
    with pytest.raises(RehearseError, match="no questions"):
        load_questions(tmp_path)
