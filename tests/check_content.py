"""Validate every exercise: reference solutions must pass all tests and rules,
the starter code must NOT pass, and multiple-choice data must be well formed.

Run from the project folder:  python -m tests.check_content
"""

import sys

from src.content import load_study_sets, load_diagnostic
from src.evaluator import evaluate_submission
from tests.reference_solutions import SOLUTIONS, solution_for


def main():
    problems = 0
    failures = []
    for study_set in load_study_sets():
        for ex in study_set["exercises"]:
            problems += 1
            if ex["type"] == "mcq":
                if not 0 <= ex["answer"] < len(ex["options"]):
                    failures.append(f"{ex['id']}: answer index out of range")
                if ex["options"][ex["answer"]]["misconception"] is not None:
                    failures.append(f"{ex['id']}: correct option has a misconception tag")
                continue
            for field in ("hints", "starter_code", "tests", "description"):
                if not ex.get(field):
                    failures.append(f"{ex['id']}: missing {field}")
            if ex["id"] not in SOLUTIONS:
                failures.append(f"{ex['id']}: no reference solution")
                continue
            result = evaluate_submission(ex["id"], solution_for(ex["id"]))
            if not result["passed"]:
                failures.append(f"{ex['id']}: reference fails -> {result['status']}: "
                                f"{result['error_message']} {result['rule_violations']}")
            starter = evaluate_submission(ex["id"], ex["starter_code"])
            if starter["passed"]:
                failures.append(f"{ex['id']}: the starter code already passes")
            print(f"  {ex['id']:<10} reference {result['status']:<15} starter {starter['status']}")

    diag = load_diagnostic()
    for q in diag["questions"]:
        if not 0 <= q["answer"] < len(q["options"]):
            failures.append(f"diagnostic {q['id']}: bad answer index")

    print(f"\nChecked {problems} exercises and {len(diag['questions'])} diagnostic questions.")
    if failures:
        print("PROBLEMS:")
        for f in failures:
            print("  -", f)
        sys.exit(1)
    print("All content checks passed.")


if __name__ == "__main__":
    main()
