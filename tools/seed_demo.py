"""Create a demo learner with realistic history, for testing the dashboard
and taking screenshots for the report/poster.

Run from the project folder:  python -m tools.seed_demo
"""

from src import learner_profile as lp
from src.classifier import classify, classify_mcq
from src.content import get_problem
from src.evaluator import evaluate_submission
from src.progression import points_for, score_diagnostic
from tests.reference_solutions import solution_for

NAME = "Demo Learner"

WRONG = {
    "R-1.4": "def sum_of_squares(n):\n    total = 0\n    for k in range(n + 1):\n        total += k * k\n    return total\n",
    "R-1.6": "def sum_of_odd_squares(n):\n    total = 0\n    for k in range(1, n + 1, 2):\n        total += k * k\n    return total\n",
    "R-1.3": "def minmax(data):\n    lo, hi = 0, 0\n    for x in data:\n        if x < lo:\n            lo = x\n        if x > hi:\n            hi = x\n    return lo, hi\n",
    "C-1.13": "def reverse_list(data):\n    data.reverse()\n    return data\n",
    "C-1.15": "def all_distinct(data):\n    for i in range(len(data)):\n        for j in range(i, len(data)):\n            if data[i] == data[j]:\n                return False\n    return True\n",
    "R-1.1": "def is_multiple(n, m):\n    print(n % m == 0)\n",
    "C-1.24": "def count_vowels(text):\n    count = 0\n    for i in range(1, len(text)):\n        if text[i].lower() in 'aeiou':\n            count += 1\n    return count\n",
    "R-2.4": "class Flower:\n    def __init__(self, name, petals, price):\n        self._name = name\n        self._petals = petals\n        self._price = price\n    def get_name():\n        return self._name\n",
}


def attempt(prof, eid, code, hints=0):
    ex = get_problem(eid)
    for level in range(1, hints + 1):
        lp.record_hint(prof, eid, level)
    result = evaluate_submission(ex, code)
    rec = lp.exercise_record(prof, eid)
    pts = points_for(ex, {**rec, "attempts": rec["attempts"] + 1}) if result["passed"] and not rec["solved"] else 0
    lp.record_attempt(prof, ex, code, result, classify(ex, code, result), points_awarded=pts)


def answer(prof, eid, choice):
    ex = get_problem(eid)
    correct = choice == ex["answer"]
    rec = lp.exercise_record(prof, eid)
    pts = points_for(ex, {**rec, "attempts": rec["attempts"] + 1}) if correct and not rec["solved"] else 0
    lp.record_mcq(prof, ex, choice, correct, [] if correct else classify_mcq(ex, choice), points_awarded=pts)


def main():
    prof = lp.reset_profile(NAME)
    from src.content import load_diagnostic
    answers = {}
    for q in load_diagnostic()["questions"]:     # wrong on D1, D5 and D9, right elsewhere
        answers[q["id"]] = (q["answer"] + 1) % len(q["options"]) if q["id"] in ("D1", "D5", "D9") else q["answer"]
    scores, pats = score_diagnostic(answers)
    lp.record_diagnostic(prof, answers, scores, pats)
    attempt(prof, "R-1.1", WRONG["R-1.1"])
    attempt(prof, "R-1.1", solution_for("R-1.1"))
    attempt(prof, "R-1.2", solution_for("R-1.2"))
    attempt(prof, "R-1.3", WRONG["R-1.3"])
    attempt(prof, "R-1.3", solution_for("R-1.3"), hints=1)
    attempt(prof, "R-1.4", WRONG["R-1.4"])
    attempt(prof, "R-1.4", solution_for("R-1.4"), hints=2)
    attempt(prof, "R-1.6", WRONG["R-1.6"])
    attempt(prof, "R-1.6", solution_for("R-1.6"))
    attempt(prof, "R-1.11", solution_for("R-1.11"))
    attempt(prof, "R-1.12", solution_for("R-1.12"))
    attempt(prof, "C-1.13", WRONG["C-1.13"])
    attempt(prof, "C-1.13", solution_for("C-1.13"), hints=1)
    attempt(prof, "C-1.14", solution_for("C-1.14"))
    mcq = get_problem("C-1.17")
    answer(prof, "C-1.17", (mcq["answer"] + 1) % len(mcq["options"]))
    answer(prof, "C-1.17", mcq["answer"])
    attempt(prof, "C-1.15", WRONG["C-1.15"])
    attempt(prof, "C-1.15", solution_for("C-1.15"))
    attempt(prof, "C-1.24", WRONG["C-1.24"])
    attempt(prof, "C-1.24", solution_for("C-1.24"))
    attempt(prof, "C-1.23", solution_for("C-1.23"))
    attempt(prof, "R-2.4", WRONG["R-2.4"])
    attempt(prof, "R-2.4", solution_for("R-2.4"))
    starter = get_problem("R-2.6")["starter_code"]
    attempt(prof, "R-2.6", starter.replace(
        "        self._balance -= amount", "        if amount < 0:\n            return\n        self._balance -= amount"))
    print(f"Demo profile ready: {prof['points']} points, {len(prof['history'])} attempts.")


if __name__ == "__main__":
    main()
