"""The real Anthropic SDK is used here, on a fake network: no request leaves the machine."""

import json

import anthropic
import httpx2
import pytest
from PIL import Image

from rehearse.plan import Planned
from rehearse.questions import load_questions
from rehearse.runner import Budget, make_jobs, run, saved_result

QUESTIONS = load_questions()
PLAN = [Planned(f"A00{i}", "calc-01", "me", "honest") for i in range(1, 5)]


def marking(question_id="calc-01"):
    step = {"quote": "x", "reason": "y", "verdict": "yes", "error": "none"}
    steps = {s.id: step for s in QUESTIONS[question_id].steps}
    return json.dumps({"steps": steps, "final_answer": ["0", "-2/3"]})


class FakeApi:
    """Answers with the given texts in turn, repeating the last one."""

    def __init__(self, *texts, stop_reason="end_turn", status=200, usage=(5000, 1000)):
        self.texts, self.stop_reason, self.status, self.usage = texts, stop_reason, status, usage
        self.requests = []

    def __call__(self, request):
        self.requests.append(json.loads(request.content))
        if self.status != 200:
            error = {"type": "invalid_request_error", "message": "no"}
            return httpx2.Response(self.status, json={"type": "error", "error": error})
        text = self.texts[min(len(self.requests), len(self.texts)) - 1]
        return httpx2.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": self.requests[-1]["model"],
                "content": [
                    {"type": "thinking", "thinking": "", "signature": "s"},
                    {"type": "text", "text": text},
                ],
                "stop_reason": self.stop_reason,
                "stop_sequence": None,
                "usage": dict(zip(("input_tokens", "output_tokens"), self.usage, strict=True)),
            },
        )

    def client(self):
        transport = httpx2.MockTransport(self)
        return anthropic.Anthropic(
            api_key="test",
            max_retries=0,
            http_client=anthropic.DefaultHttpxClient(transport=transport),
        )


@pytest.fixture
def jobs(tmp_path):
    pages = {}
    for planned in PLAN:
        path = tmp_path / f"{planned.answer_id}-1.jpg"
        Image.new("RGB", (300, 400), "white").save(path)
        pages[planned.answer_id] = [path]
    return make_jobs(PLAN, QUESTIONS, pages, ["haiku", "opus"], "medium")


@pytest.fixture
def ledger(tmp_path):
    return tmp_path / "results/ledger.jsonl"


def test_marks_everything_once_and_records_the_cost(jobs, tmp_path, ledger):
    api = FakeApi(marking())
    assert run(jobs, tmp_path, api.client(), Budget(25, ledger)) == 0
    assert len(api.requests) == 8
    results = [saved_result(tmp_path, job) for job in jobs]
    assert all(r.status == "ok" and r.marked.verdicts["a"] == "yes" for r in results)
    by_model = {r.model: r.cost for r in results}
    assert by_model == pytest.approx({"haiku": 0.001, "opus": 0.04})
    # A later run starts from what has been spent.
    assert Budget(25, ledger).spent == pytest.approx(4 * 0.041)


def test_sends_a_request_in_the_shape_the_api_expects(jobs, tmp_path, ledger):
    api = FakeApi(marking())
    run(jobs[:1], tmp_path, api.client(), Budget(25, ledger))
    body = api.requests[0]
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["messages"][0]["content"][0]["source"]["media_type"] == "image/jpeg"


def test_a_changed_photo_is_marked_again(jobs, tmp_path, ledger):
    run(jobs[:1], tmp_path, FakeApi(marking()).client(), Budget(25, ledger))
    assert saved_result(tmp_path, jobs[0])
    Image.new("RGB", (300, 400), "black").save(jobs[0].pages[0])
    assert saved_result(tmp_path, jobs[0]) is None


def test_stops_before_the_budget_is_exceeded(jobs, tmp_path, ledger):
    opus = [job for job in jobs if job.model == "opus"]
    api = FakeApi(marking(), usage=(5000, 16_000))  # every call costs the worst case
    budget = Budget(0.80, ledger)
    left = run(opus, tmp_path, api.client(), budget)
    assert left == 2
    assert budget.spent <= 0.80


def test_retries_once_when_the_output_is_incomplete(jobs, tmp_path, ledger):
    api = FakeApi("{}", marking())
    assert run(jobs[:1], tmp_path, api.client(), Budget(25, ledger)) == 0
    result = saved_result(tmp_path, jobs[0])
    assert (result.status, len(api.requests)) == ("ok", 2)
    assert result.cost == pytest.approx(0.002)  # both calls


@pytest.mark.parametrize(
    ("stop_reason", "status", "calls"), [("refusal", "refusal", 1), ("max_tokens", "invalid", 2)]
)
def test_records_answers_it_could_not_mark(jobs, tmp_path, ledger, stop_reason, status, calls):
    api = FakeApi(marking(), stop_reason=stop_reason)
    run(jobs[:1], tmp_path, api.client(), Budget(25, ledger))
    result = saved_result(tmp_path, jobs[0])
    assert (result.status, result.marked, len(api.requests)) == (status, None, calls)


def test_a_bad_key_stops_the_run(jobs, tmp_path, ledger, capsys):
    api = FakeApi(status=401)
    assert run(jobs, tmp_path, api.client(), Budget(25, ledger)) == len(jobs)
    assert "refused access" in capsys.readouterr().out
    assert Budget(25, ledger).spent == 0


def test_temporary_errors_are_tried_again_on_the_next_run(jobs, tmp_path, ledger):
    assert run(jobs[:1], tmp_path, FakeApi(status=529).client(), Budget(25, ledger)) == 1
    assert saved_result(tmp_path, jobs[0]) is None
    assert run(jobs[:1], tmp_path, FakeApi(marking()).client(), Budget(25, ledger)) == 0
