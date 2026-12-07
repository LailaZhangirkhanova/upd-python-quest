"""Rule-based mistake classification.

The classifier turns raw evaluator output (and the learner's code) into a
small vocabulary of recurring mistake patterns, such as loop boundaries,
mutable objects or a missing recursion base case. These pattern labels are
what the learner profile stores between sessions, and what is later handed to
the language model as compact context. Classification is deterministic so it
is cheap, explainable and testable; the model only explains it.
"""

import re

from .rules import find_mutable_defaults, uses_print_without_return

PATTERNS = {
    "syntax": {
        "label": "Syntax & indentation",
        "tip": "Read the error line and the line above it: look for a missing colon, bracket, or inconsistent indentation.",
        "concepts": ["functions"],
    },
    "undefined_name": {
        "label": "Undefined names & typos",
        "tip": "Check spelling and capitalization, and make sure a variable is assigned before it is used.",
        "concepts": ["functions"],
    },
    "missing_return": {
        "label": "Missing return value",
        "tip": "A function that ends without return gives back None. Make sure every path returns the answer.",
        "concepts": ["functions"],
    },
    "print_vs_return": {
        "label": "Printing instead of returning",
        "tip": "print() only shows a value; the caller (and the tests) need it returned with return.",
        "concepts": ["functions"],
    },
    "loop_boundaries": {
        "label": "Loop boundaries & off-by-one",
        "tip": "Write out the first and last values your loop visits. range(a, b) stops before b; the last index is len(x) - 1.",
        "concepts": ["loops", "range", "indexing", "iteration", "lists"],
    },
    "edge_cases": {
        "label": "Edge cases (empty, single, zero)",
        "tip": "Before submitting, run your function in your head on an empty input, a single element, and the smallest number allowed.",
        "concepts": ["sequences", "lists", "base case"],
    },
    "mutable_objects": {
        "label": "Mutable objects & aliasing",
        "tip": "Two names can refer to the same list. Changing it through one name changes it for all; rebinding a name changes nothing else.",
        "concepts": ["lists", "mutable objects", "in-place mutation", "aliasing"],
    },
    "recursion_base_case": {
        "label": "Recursion base case",
        "tip": "Every recursive call must move toward a base case that returns without recursing.",
        "concepts": ["recursion", "base case"],
    },
    "recursion_tracing": {
        "label": "Tracing recursive calls",
        "tip": "Draw the recursion trace: one box per call, with its argument and what it returns.",
        "concepts": ["recursion", "recursion trace"],
    },
    "efficiency": {
        "label": "Efficiency (too slow)",
        "tip": "Look for work repeated inside a loop: recomputing sums, calling .count(), or nested loops over the same data.",
        "concepts": ["big-O", "accumulators"],
    },
    "loop_termination": {
        "label": "Loops that never end",
        "tip": "Check that the loop variable changes on every iteration and that the condition eventually becomes False.",
        "concepts": ["loops", "iteration"],
    },
    "complexity_reasoning": {
        "label": "Big-O reasoning",
        "tip": "Count how many times the innermost statement runs as a function of n; drop constants and lower-order terms.",
        "concepts": ["big-O", "nested loops", "summations"],
    },
    "types": {
        "label": "Types & conversions",
        "tip": "Check the type of each value at the failing line: str vs int, list vs tuple, int vs float division.",
        "concepts": ["types", "type checking", "floats"],
    },
    "oop_concepts": {
        "label": "Classes, self & special methods",
        "tip": "Methods receive the object as self; data lives in self.attribute; operators call special methods like __add__.",
        "concepts": ["classes", "special methods", "inheritance", "constructors", "operator overloading"],
    },
    "exception_handling": {
        "label": "Raising & handling exceptions",
        "tip": "Raise the exact exception type the specification asks for, before any state changes, with a clear message.",
        "concepts": ["exceptions", "validation", "try-except"],
    },
    "empty_container": {
        "label": "Empty-container checks",
        "tip": "Before pop(), top() or first(), check is_empty(); decide what an empty stack or queue should do.",
        "concepts": ["stacks", "queues"],
    },
    "adt_semantics": {
        "label": "Stack vs queue behavior (LIFO/FIFO)",
        "tip": "A stack returns the newest element (LIFO); a queue returns the oldest (FIFO). Trace operations on paper.",
        "concepts": ["stacks", "queues", "LIFO", "FIFO"],
    },
    "exercise_rules": {
        "label": "Following exercise restrictions",
        "tip": "Re-read the constraints: the restriction is the point of the exercise (e.g. no loops, no built-in max).",
        "concepts": [],
    },
    "logic_error": {
        "label": "Logic errors",
        "tip": "Pick the smallest failing test and trace your code line by line with those exact inputs.",
        "concepts": [],
    },
}

# Misconception tags used in multiple-choice options -> pattern keys
MISCONCEPTION_TO_PATTERN = {
    "mutable_objects": "mutable_objects", "types": "types",
    "inheritance": "oop_concepts", "self_and_attributes": "oop_concepts",
    "operator_overloading": "oop_concepts",
    "big_o_analysis": "complexity_reasoning", "nested_loops": "complexity_reasoning",
    "best_vs_worst_case": "complexity_reasoning", "summations": "complexity_reasoning",
    "off_by_one": "loop_boundaries", "range_semantics": "loop_boundaries",
    "recursion_trace": "recursion_tracing", "recursion_limit": "recursion_tracing",
    "missing_base_case": "recursion_base_case",
    "lifo_vs_fifo": "adt_semantics", "stack_tracing": "adt_semantics",
    "queue_tracing": "adt_semantics", "failed_operations": "adt_semantics",
}


def _num(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _looks_like_list(text):
    return isinstance(text, str) and text.startswith("[") and text.endswith("]")


def _list_len(text):
    try:
        import ast
        return len(ast.literal_eval(text))
    except Exception:
        return None


def classify(exercise, code, result):
    """Return a list of detected patterns: [{"pattern", "label", "evidence"}]."""
    found = {}

    def add(key, evidence):
        if key not in found:
            found[key] = {"pattern": key, "label": PATTERNS[key]["label"], "evidence": evidence}

    status = result["status"]
    tests = result["test_results"]
    concepts = set(exercise.get("concepts", []))

    if status == "passed":
        if find_mutable_defaults(code):
            add("mutable_objects", "A function uses a list/dict as a default argument; it is shared between calls.")
        return list(found.values())

    if status == "syntax_error":
        add("syntax", result["error_message"])
        return list(found.values())

    if status == "timeout":
        perf = any("Performance" in (t.get("description") or "") for t in exercise.get("tests", []))
        if perf or "big-O" in concepts:
            add("efficiency", "The tests timed out; large inputs need a faster algorithm.")
        elif "recursion" in concepts:
            add("recursion_base_case", "The run timed out; a recursive call may not be getting smaller.")
        else:
            add("loop_termination", "The tests timed out, which usually means a loop never ends.")
        return list(found.values())

    if status == "rule_violation":
        for v in result["rule_violations"]:
            add("exercise_rules", v["message"])
        return list(found.values())

    for v in result.get("rule_violations", []):
        add("exercise_rules", v["message"])

    failed = [t for t in tests if not t["passed"]]
    passed = [t for t in tests if t["passed"]]
    fn = exercise.get("function_name")

    if fn and uses_print_without_return(code, fn):
        add("print_vs_return", f"{fn} prints its result but never returns a value.")

    for t in failed:
        etype = t.get("error_type") or ""
        error = t.get("error") or ""
        line = f" (line {t['line']})" if t.get("line") else ""
        wanted = t.get("expected") or ""
        if wanted.startswith("raises") and etype and etype not in ("MissingException", "WrongMessage"):
            add("exception_handling", f"Expected the code to {wanted}, but it raised {error}{line}.")
            continue
        if etype == "NameError":
            if "must define a function" in error:
                add("undefined_name", error)
            else:
                add("undefined_name", error + line)
        elif etype == "IndexError":
            if "pop from empty" in error:
                add("empty_container", error + line)
            else:
                add("loop_boundaries", error + line)
        elif etype == "RecursionError":
            add("recursion_base_case", "RecursionError: the recursion never reached a base case" + line)
        elif etype == "MutatedInput":
            add("mutable_objects", error)
        elif etype in ("MissingException", "WrongMessage"):
            add("exception_handling", error)
        elif etype == "Empty":
            add("empty_container", f"Empty was raised unexpectedly{line}: check is_empty() before pop/top/dequeue.")
        elif etype == "AttributeError":
            add("oop_concepts", error + line)
        elif etype == "TypeError":
            if re.search(r"positional argument|takes \d+|missing \d+ required", error) and \
                    ("classes" in concepts or "self" in error or "__init__" in error or exercise.get("function_name") is None):
                add("oop_concepts", error + line)
            elif "NoneType" in error:
                add("missing_return", error + line)
            else:
                add("types", error + line)
        elif etype:
            add("logic_error", error + line)
        elif not etype:
            actual, expected = t.get("actual"), t.get("expected") or ""
            if actual == "None" and expected not in ("None", "") and "raises" not in expected:
                add("missing_return", f"Test {t['test_number']} got None; is a return missing?")
            elif expected.startswith("input changed to"):
                add("mutable_objects", "The list given to your function should have been changed in place, "
                                       "but it was not (rebinding a name does not change the caller's list).")
            elif _looks_like_list(actual) and _looks_like_list(expected):
                la, le = _list_len(actual), _list_len(expected)
                if la is not None and le is not None and abs(la - le) == 1:
                    add("loop_boundaries", f"Your list has {la} items but {le} were expected.")
            else:
                a, e = _num(actual), _num(expected)
                if a is not None and e is not None and "range(" in code and \
                        concepts & {"loops", "range", "iteration"}:
                    add("loop_boundaries", f"Got {actual} instead of {expected}; check where the loop starts and stops.")
                if (actual or "").startswith("'") != expected.startswith("'") and a is None and e is not None:
                    add("types", f"Expected the number {expected} but got {actual}.")

    if failed and passed and all(t.get("edge") for t in failed):
        add("edge_cases", "Only the edge-case tests fail: " +
            ", ".join(f"test {t['test_number']}" for t in failed))

    if find_mutable_defaults(code):
        add("mutable_objects", "A function uses a list/dict as a default argument; it is shared between calls.")

    if "print_vs_return" in found:
        found.pop("missing_return", None)     # same root cause, report it once
    if failed and not found:
        add("logic_error", "The code runs but produces wrong answers on some tests.")
    return list(found.values())


def classify_mcq(exercise, choice):
    """Pattern for a wrong multiple-choice answer, using the option's misconception tag."""
    tag = exercise["options"][choice].get("misconception")
    key = MISCONCEPTION_TO_PATTERN.get(tag)
    if not key:
        return []
    return [{"pattern": key, "label": PATTERNS[key]["label"],
             "evidence": f"Chose: {exercise['options'][choice]['text']}"}]
