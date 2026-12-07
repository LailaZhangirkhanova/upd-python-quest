"""Run a learner's code against an exercise's tests.

This is the main "tool" of Python Quest: it is deterministic, it never
involves the language model, and its output is what the mistake classifier
and the AI tutor reason about.

Student code runs in a separate Python process (isolated mode, with a time
limit), so an infinite loop or a crash cannot take down the app.

Supported test formats (see data/study_sets/*.json):

* {"args": [...], "expected": ...}           call the exercise's function
* {"args_expr": "...", "expected_expr": ...} build large inputs with Python
* {"setup": "...", "expr": "...", "expected": ...}
                                             run setup code, evaluate expr
                                             (used for classes)
* {"setup": "...", "raises": "ValueError"}   expect an exception
* {"...", "check": "python boolean expr"}    custom validation; the names
                                             result, args and original
                                             (input before the call) exist
* "tolerance": 1e-9                          compare floats approximately
* "expected_args": [...]                     check in-place mutation of args

Exercise-level options: "comparison" ("exact", "unordered",
"unordered_nested"), "no_mutation", "timeout", "preamble" (helper code such as
ArrayStack that is available to the learner), and "rules" (static checks).
"""

import json
import os
import subprocess
import sys

from .content import get_problem
from .rules import check_rules

DEFAULT_TIMEOUT = 4

_RUNNER = r'''
import contextlib
import copy
import io
import json
import math
import sys
import traceback


def normalize(value):
    if isinstance(value, (tuple, list)):
        return [normalize(item) for item in value]
    if isinstance(value, dict):
        return {key: normalize(item) for key, item in value.items()}
    return value


def deep_sorted(value):
    if isinstance(value, (list, tuple)):
        items = [deep_sorted(v) for v in value]
        try:
            return sorted(items, key=lambda x: (str(type(x)), repr(x)))
        except Exception:
            return items
    return value


def approx_equal(a, b, tol):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) \
            and not isinstance(a, bool) and not isinstance(b, bool):
        return math.isclose(a, b, rel_tol=tol, abs_tol=tol)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(approx_equal(x, y, tol) for x, y in zip(a, b))
    return a == b


def same(actual, expected, mode, tol):
    a, e = normalize(actual), normalize(expected)
    if mode == "unordered":
        try:
            a, e = sorted(a, key=repr), sorted(e, key=repr)
        except TypeError:
            return False
    elif mode == "unordered_nested":
        a, e = deep_sorted(a), deep_sorted(e)
    if isinstance(e, bool) != isinstance(a, bool):
        return False          # 1 is not an acceptable answer for True
    if isinstance(e, str) != isinstance(a, str):
        return False
    if tol is not None:
        return approx_equal(a, e, tol)
    return a == e


def short_repr(value, limit=300):
    text = repr(value)
    return text if len(text) <= limit else text[:limit] + " ..."


def exc_name_matches(error, wanted):
    return any(cls.__name__ == wanted for cls in type(error).__mro__)


payload = json.loads(sys.stdin.read())


def _install_guard():
    """Block files, commands and the network for submitted code.

    Reading Python's own library (needed for imports) is still allowed.
    """
    roots = tuple({p for p in (sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix) if p})
    blocked = ("subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork",
               "os.kill", "os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.chmod", "os.putenv",
               "os.unsetenv", "os.listdir", "os.scandir", "os.chdir", "shutil.", "glob.", "socket.",
               "ctypes.", "urllib.", "http.client", "ftplib.", "smtplib.", "webbrowser.", "winreg.")

    def guard(event, args):
        if event == "open":
            path, mode, flags = (list(args) + [None, None, 0])[:3]
            if mode is None:
                writing = bool((flags or 0) & 3)
            else:
                writing = any(c in str(mode) for c in "wax+")
            if isinstance(path, int) or writing or not str(path).startswith(roots):
                raise PermissionError("Python Quest exercises can't open or write files.")
        elif event.startswith(blocked):
            raise PermissionError("Python Quest exercises can't use " + event.split(".")[0] + ".")

    sys.addaudithook(guard)


_install_guard()
results = []
base = {"__builtins__": __builtins__, "__name__": "student_submission"}
load_output = io.StringIO()

try:
    with contextlib.redirect_stdout(load_output):
        if payload.get("preamble"):
            exec(compile(payload["preamble"], "<provided_code>", "exec"), base)
        exec(compile(payload["student_code"], "<your_code>", "exec"), base)

    fn_name = payload.get("function_name")
    needs_fn = any(("args" in t or "args_expr" in t) for t in payload["tests"])
    if needs_fn and (fn_name not in base or not callable(base[fn_name])):
        raise NameError(f"Your code must define a function named {fn_name}.")

    for index, test in enumerate(payload["tests"], start=1):
        ns = dict(base)
        printed = io.StringIO()
        record = {"test_number": index, "passed": False, "actual": None,
                  "expected": None, "error": None, "error_type": None,
                  "mutated_input": False, "printed": "",
                  "description": test.get("description"),
                  "edge": bool(test.get("edge", False)),
                  "kind": "call" if ("args" in test or "args_expr" in test) else "expr"}
        call_args = original = None
        try:
            with contextlib.redirect_stdout(printed):
                if test.get("setup"):
                    exec(test["setup"], ns)
                if "args" in test or "args_expr" in test:
                    raw = test["args"] if "args" in test else eval(test["args_expr"], ns)
                    original = copy.deepcopy(raw)
                    call_args = copy.deepcopy(raw)
                    actual = ns[fn_name](*call_args)
                    record["mutated_input"] = normalize(call_args) != normalize(original)
                elif "expr" in test:
                    actual = eval(test["expr"], ns)
                else:
                    actual = None         # setup-only test (e.g. expecting an exception)

            if "raises" in test:
                record["expected"] = f"raises {test['raises']}"
                record["actual"] = "no exception raised" if actual is None else short_repr(actual) + " (no exception raised)"
                record["error_type"] = "MissingException"
                record["error"] = f"Expected {test['raises']} to be raised, but nothing was raised."
            else:
                if "expected_expr" in test:
                    expected = eval(test["expected_expr"], ns)
                else:
                    expected = test.get("expected")
                record["actual"] = short_repr(actual)
                tol = test.get("tolerance")
                if "check" in test:
                    env = dict(ns)
                    env.update({"result": actual, "args": call_args, "original": original})
                    ok = bool(eval(test["check"], env))
                    record["expected"] = test.get("check_description", "a valid answer")
                else:
                    record["expected"] = short_repr(expected)
                    ok = same(actual, expected, payload.get("comparison", "exact"), tol)
                if ok and "expected_args" in test:
                    ok = normalize(call_args) == normalize(test["expected_args"])
                    if not ok:
                        record["expected"] = "input changed to " + short_repr(test["expected_args"])
                        record["actual"] = "input became " + short_repr(call_args)
                if ok and payload.get("no_mutation") and record["mutated_input"]:
                    ok = False
                    record["error_type"] = "MutatedInput"
                    record["error"] = "Your function changed the list it was given; return a new value instead."
                record["passed"] = ok
        except Exception as error:
            if "raises" in test and exc_name_matches(error, test["raises"]):
                wanted = test.get("message_contains")
                record["expected"] = f"raises {test['raises']}" + \
                    (f" mentioning '{wanted}'" if wanted else "")
                record["actual"] = f"raised {type(error).__name__}: {error}"
                record["passed"] = not wanted or wanted.lower() in str(error).lower()
                if not record["passed"]:
                    record["error_type"] = "WrongMessage"
                    record["error"] = (f"{test['raises']} was raised, but its message should "
                                       f"mention '{wanted}'. Raise it yourself with a clear message.")
            else:
                record["error_type"] = type(error).__name__
                record["error"] = f"{type(error).__name__}: {error}"
                if "raises" in test:
                    record["expected"] = f"raises {test['raises']}"
                else:
                    record["expected"] = short_repr(test.get("expected")) if "expected" in test else None
                tb = traceback.extract_tb(error.__traceback__)
                lines = [f.lineno for f in tb if f.filename == "<your_code>"]
                record["line"] = lines[-1] if lines else None
        record["printed"] = printed.getvalue()[:500]
        results.append(record)

except Exception as error:
    line = None
    if isinstance(error, SyntaxError):
        line = error.lineno
    else:
        tb = traceback.extract_tb(error.__traceback__)
        lines = [f.lineno for f in tb if f.filename == "<your_code>"]
        line = lines[-1] if lines else None
    results = [{"test_number": None, "passed": False, "actual": None,
                "expected": None, "error_type": type(error).__name__,
                "error": f"{type(error).__name__}: {error}", "line": line,
                "printed": load_output.getvalue()[:500], "mutated_input": False,
                "description": "Loading your code", "edge": False, "kind": "load"}]

print(json.dumps(results))
'''


def _summary(problem, status, results, message, violations, total):
    passed_count = sum(1 for r in results if r.get("passed"))
    return {
        "problem_id": problem["id"],
        "passed": status == "passed",
        "status": status,
        "tests_passed": passed_count,
        "total_tests": total,
        "test_results": results,
        "rule_violations": violations,
        "error_message": message,
    }


def _clean_env():
    """Only what Python needs to start, so secrets such as API keys never reach submitted code."""
    keep = ("PATH", "SYSTEMROOT", "SystemRoot", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def evaluate_submission(problem_id, student_code, timeout=None):
    """Execute student code against an exercise's tests.

    problem_id may be an exercise ID or an exercise dictionary.
    Returns a dictionary describing the overall outcome and each test.
    """
    problem = get_problem(problem_id) if isinstance(problem_id, str) else problem_id
    if problem.get("type", "code") != "code":
        raise ValueError(f"{problem['id']} is not a coding exercise.")

    tests = problem["tests"]
    total = len(tests)
    violations = check_rules(student_code, problem)

    payload = {
        "student_code": student_code,
        "preamble": problem.get("preamble", ""),
        "function_name": problem.get("function_name"),
        "tests": tests,
        "comparison": problem.get("comparison", "exact"),
        "no_mutation": problem.get("no_mutation", False),
    }

    try:
        process = subprocess.run(
            [sys.executable, "-I", "-c", _RUNNER],
            input=json.dumps(payload),
            env=_clean_env(),
            capture_output=True,
            text=True,
            timeout=timeout or problem.get("timeout", DEFAULT_TIMEOUT),
        )
    except subprocess.TimeoutExpired:
        results = [{"test_number": None, "passed": False, "actual": None, "expected": None,
                    "error_type": "Timeout", "error": "Execution timed out.",
                    "printed": "", "mutated_input": False, "edge": False,
                    "description": "Running all tests", "kind": "timeout"}]
        message = ("Execution timed out. Check for an infinite loop or an "
                   "algorithm that is too slow for large inputs.")
        return _summary(problem, "timeout", results, message, violations, total)

    if process.returncode != 0 or not process.stdout.strip():
        err = (process.stderr or "").strip().splitlines()
        detail = err[-1] if err else "unknown error"
        results = [{"test_number": None, "passed": False, "actual": None, "expected": None,
                    "error_type": "Crash", "error": detail, "printed": "",
                    "mutated_input": False, "edge": False,
                    "description": "Running all tests", "kind": "crash"}]
        return _summary(problem, "crash", results,
                        f"Your code crashed the test runner ({detail}).", violations, total)

    try:
        results = json.loads(process.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        return _summary(problem, "crash", [], "The evaluator could not process the submission.",
                        violations, total)

    if results and results[0]["test_number"] is None:
        status = "syntax_error" if results[0]["error_type"] in ("SyntaxError", "IndentationError") \
            else "load_error"
        line = results[0].get("line")
        where = f" (line {line})" if line else ""
        return _summary(problem, status, results, results[0]["error"] + where, violations, total)

    failed = [r for r in results if not r["passed"]]
    if failed:
        first = failed[0]
        message = first["error"] or (
            f"Test {first['test_number']} failed: expected {first['expected']}, "
            f"but got {first['actual']}.")
        status = "failed"
    elif violations:
        message = "All tests pass, but the solution breaks an exercise rule: " + \
            "; ".join(v["message"] for v in violations)
        status = "rule_violation"
    else:
        message = None
        status = "passed"

    return _summary(problem, status, results, message, violations, total)
