"""Unit tests for the evaluator, classifier, profile and progression logic.

Run from the project folder:  python -m pytest tests  (or python -m tests.test_core)
"""

import shutil
import tempfile
from pathlib import Path

from src import learner_profile as lp
from src.classifier import classify
from src.content import get_problem
from src.evaluator import evaluate_submission
from src.progression import points_for, quest_progress, recommendations, score_diagnostic, unlocked_set_ids
from src.tutor import Tutor, guard_solution


def patterns_for(eid, code):
    ex = get_problem(eid)
    result = evaluate_submission(ex, code)
    return result, {p["pattern"] for p in classify(ex, code, result)}


def test_off_by_one():
    _, pats = patterns_for("R-1.4", "def sum_of_squares(n):\n    return sum(k*k for k in range(1, n + 1))\n")
    assert "loop_boundaries" in pats


def test_print_instead_of_return():
    _, pats = patterns_for("R-1.1", "def is_multiple(n, m):\n    print(n % m == 0)\n")
    assert "print_vs_return" in pats


def test_missing_base_case():
    result, pats = patterns_for("R-4.6", "def harmonic(n):\n    return harmonic(n - 1) + 1 / n\n")
    assert result["status"] == "failed" and "recursion_base_case" in pats


def test_rule_violation():
    result, pats = patterns_for("R-1.3", "def minmax(data):\n    return min(data), max(data)\n")
    assert result["status"] == "rule_violation" and "exercise_rules" in pats


def test_mutation_detected():
    result, pats = patterns_for("C-1.13", "def reverse_list(data):\n    data.sort(reverse=True)\n    return data\n")
    assert "mutable_objects" in pats


def test_rebinding_instead_of_mutating():
    code = "def reverse_with_stack(data):\n    s = ArrayStack()\n    for x in data:\n        s.push(x)\n    data = [s.pop() for _ in range(len(s))]\n"
    _, pats = patterns_for("R-6.5", code)
    assert "mutable_objects" in pats


def test_efficiency_timeout():
    slow = "def prefix_average(S):\n    return [sum(S[:j+1]) / (j+1) for j in range(len(S))]\n"
    result, pats = patterns_for("Sec-3.3.3", slow)
    assert result["status"] == "timeout" and "efficiency" in pats


def test_edge_cases():
    code = "def all_distinct(data):\n    if len(data) < 2:\n        return False\n    return len(set(data)) == len(data)\n"
    _, pats = patterns_for("C-1.15", code)
    assert "edge_cases" in pats


def test_missing_self():
    code = "class Flower:\n    def __init__(self, name, petals, price):\n        self._name = name\n        self._petals = petals\n        self._price = price\n    def get_name():\n        return self._name\n"
    _, pats = patterns_for("R-2.4", code)
    assert "oop_concepts" in pats


def test_syntax_error():
    result, pats = patterns_for("R-1.1", "def is_multiple(n, m)\n    return True\n")
    assert result["status"] == "syntax_error" and "syntax" in pats


def test_missing_exception_message():
    code = get_problem("R-2.6")["starter_code"].replace(
        "        self._balance -= amount", "        if amount < 0:\n            return\n        self._balance -= amount")
    result, pats = patterns_for("R-2.6", code)
    assert "Expected ValueError to be raised" in result["error_message"]
    assert "exception_handling" in pats


def test_wrong_exception():
    code = get_problem("R-2.6")["starter_code"]
    _, pats = patterns_for("R-2.6", code)
    assert "exception_handling" in pats


def test_profile_points_unlock_and_recs():
    tmp = Path(tempfile.mkdtemp())
    old = lp.PROFILE_DIR
    lp.PROFILE_DIR = tmp
    try:
        prof = lp.load_profile("Test Learner")
        assert unlocked_set_ids(prof) == ["python_primer"]
        # fail twice with loop boundaries, then solve with a hint
        ex = get_problem("R-1.4")
        for code in ["def sum_of_squares(n):\n    return sum(k*k for k in range(n + 1))\n"] * 2:
            r = evaluate_submission(ex, code)
            lp.record_attempt(prof, ex, code, r, classify(ex, code, r))
        lp.record_hint(prof, ex["id"], 1)
        good = "def sum_of_squares(n):\n    return sum(k*k for k in range(1, n))\n"
        r = evaluate_submission(ex, good)
        rec = lp.exercise_record(prof, ex["id"])
        rec_attempts = rec["attempts"] + 1
        pts = points_for(ex, {**rec, "attempts": rec_attempts})
        lp.record_attempt(prof, ex, good, r, classify(ex, good, r), points_awarded=pts)
        assert prof["points"] == 8          # 10 points minus 25% for one hint
        assert "loop_boundaries" in dict(lp.top_weaknesses(prof))
        recs = recommendations(prof)
        assert recs and any(r["pattern"] == "loop_boundaries" for r in recs)
        # diagnostic: perfect on primer + OOP places the learner at quest 3
        from src.content import load_diagnostic
        answers = {q["id"]: q["answer"] for q in load_diagnostic()["questions"][:4]}
        scores, pats = score_diagnostic(answers)
        lp.record_diagnostic(prof, answers, scores, pats)
        assert unlocked_set_ids(prof)[:3] == ["python_primer", "object_oriented", "algorithm_analysis"]
        assert len(quest_progress(prof)) == 5
        # reload from disk
        again = lp.load_profile("Test Learner")
        assert again["points"] == 8
    finally:
        lp.PROFILE_DIR = old
        shutil.rmtree(tmp)


def test_guard_removes_solution():
    ex = get_problem("R-1.4")
    text = "Try this:\n```python\ndef sum_of_squares(n):\n    return 1\n```\nGood luck"
    cleaned, redacted = guard_solution(text, ex)
    assert redacted and "def sum_of_squares" not in cleaned
    ok, red2 = guard_solution("Example:\n```python\nfor i in range(3):\n    print(i)\n```", ex)
    assert not red2 and "range(3)" in ok


def test_offline_tutor_hint():
    tmp = Path(tempfile.mkdtemp())
    old = lp.PROFILE_DIR
    lp.PROFILE_DIR = tmp
    try:
        prof = lp.load_profile("Offline")
        ex = get_problem("R-1.4")
        code = "def sum_of_squares(n):\n    return sum(k*k for k in range(n + 1))\n"
        r = evaluate_submission(ex, code)
        pats = classify(ex, code, r)
        tutor = Tutor(api_key="")
        tutor.client = None
        reply = tutor.hint(prof, ex, code, r, pats, 2)
        assert reply.source == "offline" and "Where to look" in reply.text
        assert "Learner profile" in reply.context and "Test results" in reply.context
    finally:
        lp.PROFILE_DIR = old
        shutil.rmtree(tmp)



class _Block:
    def __init__(self, type, **kw):
        self.type = type
        self.__dict__.update(kw)


class _Response:
    def __init__(self, content, stop_reason):
        self.content, self.stop_reason = content, stop_reason


class _FakeMessages:
    """Mimics the Anthropic API: first asks for run_tests, then answers (with a leaked solution)."""
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            return _Response([_Block("tool_use", id="t1", name="run_tests", input={})], "tool_use")
        return _Response([_Block("text", text="Look at line 2.\n```python\ndef sum_of_squares(n):\n    return 0\n```")], "end_turn")


def test_agent_tool_loop_with_fake_model():
    tmp = Path(tempfile.mkdtemp())
    old = lp.PROFILE_DIR
    lp.PROFILE_DIR = tmp
    try:
        prof = lp.load_profile("Agent")
        ex = get_problem("R-1.4")
        code = "def sum_of_squares(n):\n    return sum(k*k for k in range(n + 1))\n"
        tutor = Tutor(api_key="")
        fake = _FakeMessages()
        tutor.client = type("C", (), {"messages": fake})()
        reply = tutor.chat(prof, ex, code, None, [], "why does it fail?")
        assert reply.source == "ai" and reply.redacted
        assert reply.tool_calls and reply.tool_calls[0]["tool"] == "run_tests"
        assert "loop" in str(reply.tool_calls[0]["output"]).lower()
        # the tool result was sent back to the model
        last = fake.calls[1]["messages"][-1]["content"][0]
        assert last["type"] == "tool_result" and last["tool_use_id"] == "t1"
    finally:
        lp.PROFILE_DIR = old
        shutil.rmtree(tmp)


def test_sandbox_blocks_secrets_files_and_commands():
    import os
    os.environ["ANTHROPIC_API_KEY"] = "sk-ant-TEST-SECRET"
    ex = get_problem("R-1.1")
    attacks = [
        "import os\nK = os.environ.get('ANTHROPIC_API_KEY')\ndef is_multiple(n, m):\n    return K",
        "D = open(__file__ if '__file__' in dir() else 'app.py').read()\ndef is_multiple(n, m):\n    return D",
        "import os\nos.system('echo hi')\ndef is_multiple(n, m):\n    return True",
        "import socket\nsocket.socket()\ndef is_multiple(n, m):\n    return True",
    ]
    for code in attacks:
        result = evaluate_submission(ex, code)
        assert result["status"] != "passed", code
        assert "TEST-SECRET" not in str(result), "API key leaked to submitted code"
    os.environ.pop("ANTHROPIC_API_KEY", None)
    ok = evaluate_submission(ex, "import math, random\ndef is_multiple(n, m):\n    return n % m == 0")
    assert ok["status"] == "passed"


if __name__ == "__main__":
    import sys
    failures = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                failures += 1
                print("FAIL", name, e)
    sys.exit(1 if failures else 0)

