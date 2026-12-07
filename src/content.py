"""Loading study sets (quests), exercises and the diagnostic assessment.

All exercise content lives in JSON files under data/. Each study set file
describes one quest built from a textbook chapter. Exercise descriptions are
paraphrases written for this project; the IDs (R-1.1, C-4.16, ...) point back
to the textbook so learners can look up the original exercise.
"""

import json
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
STUDY_SET_DIR = DATA_DIR / "study_sets"
DIAGNOSTIC_PATH = DATA_DIR / "diagnostic.json"

DIFFICULTY_POINTS = {"easy": 10, "medium": 20, "hard": 30}


@lru_cache(maxsize=1)
def load_study_sets():
    """Return the study sets in quest order (sorted by their 'order' field)."""
    sets = []
    for path in sorted(STUDY_SET_DIR.glob("*.json")):
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
        for exercise in data["exercises"]:
            exercise.setdefault("type", "code")
            exercise["study_set_id"] = data["study_set_id"]
        sets.append(data)
    sets.sort(key=lambda s: s.get("order", 99))
    return sets


def get_study_set(study_set_id):
    for study_set in load_study_sets():
        if study_set["study_set_id"] == study_set_id:
            return study_set
    raise ValueError(f"Study set {study_set_id} was not found.")


@lru_cache(maxsize=1)
def _exercise_index():
    index = {}
    for study_set in load_study_sets():
        for exercise in study_set["exercises"]:
            index[exercise["id"]] = exercise
    return index


def get_problem(problem_id):
    """Find an exercise by its unique ID (for example 'R-1.1')."""
    try:
        return _exercise_index()[problem_id]
    except KeyError:
        raise ValueError(f"Exercise {problem_id} was not found.") from None


def all_exercises():
    return list(_exercise_index().values())


def exercise_points(exercise):
    return exercise.get("points", DIFFICULTY_POINTS.get(exercise.get("difficulty"), 10))


@lru_cache(maxsize=1)
def load_diagnostic():
    with open(DIAGNOSTIC_PATH, "r", encoding="utf-8") as file:
        return json.load(file)


def load_problems():
    """Backward-compatible helper used by the original evaluator."""
    return {"exercises": all_exercises()}
