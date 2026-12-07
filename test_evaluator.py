"""Quick manual demo of the evaluator + classifier (run: python test_evaluator.py)."""

from src.classifier import classify
from src.content import get_problem
from src.evaluator import evaluate_submission

exercise = get_problem("R-1.1")

correct_code = """
def is_multiple(n, m):
    return n % m == 0
"""

incorrect_code = """
def is_multiple(n, m):
    print(n % m == 0)
"""

for label, code in [("CORRECT", correct_code), ("INCORRECT", incorrect_code)]:
    result = evaluate_submission(exercise, code)
    print(f"{label} SUBMISSION: {result['status']} "
          f"({result['tests_passed']}/{result['total_tests']} tests)")
    if result["error_message"]:
        print("  first problem:", result["error_message"])
    for p in classify(exercise, code, result):
        print(f"  pattern: {p['label']} - {p['evidence']}")
