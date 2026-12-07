"""Persistent learner profile.

The profile lives in a JSON file under profiles/, outside any model context
window. It records what the learner attempted, what they solved, the hints
they used, and the mistake patterns detected over time. Only a short summary
of it (see summarize_for_model) is ever passed to the language model.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .classifier import PATTERNS

PROFILE_DIR = Path(__file__).resolve().parent.parent / "profiles"
HISTORY_LIMIT = 300
TUTOR_LOG_LIMIT = 100
DECAY = 0.93          # weight multiplier per later attempt, for weakness scores


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slug(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "learner"


def new_profile(name):
    return {
        "name": name.strip() or "Learner",
        "created": _now(),
        "updated": _now(),
        "points": 0,
        "diagnostic": {"taken": False},
        "exercises": {},
        "patterns": {},
        "history": [],
        "tutor_log": [],
    }


def profile_path(name):
    return PROFILE_DIR / f"{_slug(name)}.json"


def list_profiles():
    PROFILE_DIR.mkdir(exist_ok=True)
    names = []
    for path in sorted(PROFILE_DIR.glob("*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                names.append(json.load(f)["name"])
        except (OSError, json.JSONDecodeError, KeyError):
            continue
    return names


def load_profile(name):
    path = profile_path(name)
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    profile = new_profile(name)
    save_profile(profile)
    return profile


def save_profile(profile):
    PROFILE_DIR.mkdir(exist_ok=True)
    profile["updated"] = _now()
    path = profile_path(profile["name"])
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)
    tmp.replace(path)


def reset_profile(name):
    profile = new_profile(name)
    save_profile(profile)
    return profile


def exercise_record(profile, exercise_id):
    return profile["exercises"].setdefault(exercise_id, {
        "attempts": 0, "solved": False, "solved_at": None, "first_try": False,
        "hints_used": 0, "points_awarded": 0, "last_code": None,
        "last_status": None, "patterns": [],
    })


def _note_patterns(profile, exercise_id, patterns):
    for p in patterns:
        entry = profile["patterns"].setdefault(p["pattern"], {"count": 0, "last_seen": None, "exercises": []})
        entry["count"] += 1
        entry["last_seen"] = _now()
        entry["last_evidence"] = p.get("evidence")
        if exercise_id not in entry["exercises"]:
            entry["exercises"] = (entry["exercises"] + [exercise_id])[-10:]


def record_attempt(profile, exercise, code, result, patterns, points_awarded=0):
    rec = exercise_record(profile, exercise["id"])
    rec["attempts"] += 1
    rec["last_code"] = code
    rec["last_status"] = result["status"]
    rec["patterns"] = sorted(set(rec["patterns"]) | {p["pattern"] for p in patterns})
    newly_solved = result["passed"] and not rec["solved"]
    if newly_solved:
        rec["solved"] = True
        rec["solved_at"] = _now()
        rec["first_try"] = rec["attempts"] == 1
        rec["points_awarded"] = points_awarded
        profile["points"] += points_awarded
    _note_patterns(profile, exercise["id"], patterns)
    profile["history"].append({
        "time": _now(), "exercise": exercise["id"], "type": "code",
        "status": result["status"], "tests_passed": result["tests_passed"],
        "total_tests": result["total_tests"],
        "patterns": [p["pattern"] for p in patterns],
    })
    profile["history"] = profile["history"][-HISTORY_LIMIT:]
    save_profile(profile)
    return newly_solved


def record_mcq(profile, exercise, choice, correct, patterns, points_awarded=0):
    rec = exercise_record(profile, exercise["id"])
    rec["attempts"] += 1
    rec["last_status"] = "passed" if correct else "failed"
    rec["patterns"] = sorted(set(rec["patterns"]) | {p["pattern"] for p in patterns})
    newly_solved = correct and not rec["solved"]
    if newly_solved:
        rec["solved"] = True
        rec["solved_at"] = _now()
        rec["first_try"] = rec["attempts"] == 1
        rec["points_awarded"] = points_awarded
        profile["points"] += points_awarded
    _note_patterns(profile, exercise["id"], patterns)
    profile["history"].append({
        "time": _now(), "exercise": exercise["id"], "type": "mcq",
        "status": "passed" if correct else "failed", "choice": choice,
        "patterns": [p["pattern"] for p in patterns],
    })
    profile["history"] = profile["history"][-HISTORY_LIMIT:]
    save_profile(profile)
    return newly_solved


def record_hint(profile, exercise_id, level):
    rec = exercise_record(profile, exercise_id)
    if not rec["solved"]:
        rec["hints_used"] = max(rec["hints_used"], level)
    save_profile(profile)


def record_tutor(profile, exercise_id, kind, prompt, response, source):
    profile["tutor_log"].append({"time": _now(), "exercise": exercise_id, "kind": kind,
                                 "prompt": prompt[:500], "response": response[:2000], "source": source})
    profile["tutor_log"] = profile["tutor_log"][-TUTOR_LOG_LIMIT:]
    save_profile(profile)


def record_diagnostic(profile, answers, per_set_scores, patterns):
    profile["diagnostic"] = {"taken": True, "date": _now(), "answers": answers,
                             "scores": per_set_scores, "patterns": sorted(set(patterns))}
    save_profile(profile)


def weakness_scores(profile):
    """Recency-weighted counts of each mistake pattern.

    Each occurrence counts DECAY**k, where k is the number of attempts made
    since then, so old mistakes fade as the learner keeps practicing. A pattern
    seen on an exercise that was later solved counts half.
    """
    scores = {}
    history = profile["history"]
    n = len(history)
    for i, entry in enumerate(history):
        weight = DECAY ** (n - 1 - i)
        rec = profile["exercises"].get(entry["exercise"], {})
        if rec.get("solved"):
            weight *= 0.5
        for key in entry.get("patterns", []):
            scores[key] = scores.get(key, 0.0) + weight
    # diagnostic misconceptions are a weak prior
    for key in profile.get("diagnostic", {}).get("patterns", []):
        scores[key] = scores.get(key, 0.0) + 0.6
    return dict(sorted(scores.items(), key=lambda kv: -kv[1]))


def top_weaknesses(profile, limit=3, threshold=0.5):
    """The strongest specific patterns ('logic_error' is too generic to target)."""
    return [(k, v) for k, v in weakness_scores(profile).items()
            if v >= threshold and k != "logic_error"][:limit]


def summarize_for_model(profile, exercise_id=None):
    """A compact, human-readable profile summary for the tutor's context window."""
    from .progression import level_info, quest_progress
    lines = [f"Learner: {profile['name']}. {level_info(profile)['title']} "
             f"(level {level_info(profile)['level']}, {profile['points']} points)."]
    progress = quest_progress(profile)
    lines.append("Quest progress: " + "; ".join(
        f"{q['title']} {q['solved']}/{q['total']}{' (locked)' if not q['unlocked'] else ''}"
        for q in progress))
    weak = top_weaknesses(profile)
    if weak:
        lines.append("Recurring mistake patterns (recency-weighted): " + "; ".join(
            f"{PATTERNS[k]['label']} (score {v:.1f}, "
            + (f"seen {profile['patterns'][k]['count']}x)" if profile["patterns"].get(k, {}).get("count")
               else "flagged by the diagnostic)")
            for k, v in weak))
    else:
        lines.append("No recurring mistake patterns yet.")
    diag = profile.get("diagnostic", {})
    if diag.get("taken"):
        weak_sets = [s for s, sc in diag.get("scores", {}).items() if sc < 1]
        if weak_sets:
            lines.append("Diagnostic showed gaps in: " + ", ".join(weak_sets) + ".")
    if exercise_id:
        rec = profile["exercises"].get(exercise_id)
        if rec:
            lines.append(f"On this exercise: {rec['attempts']} attempt(s), "
                         f"{'solved' if rec['solved'] else 'not solved yet'}, "
                         f"hint level reached {rec['hints_used']}, "
                         f"patterns seen here: {', '.join(rec['patterns']) or 'none'}.")
    recent = [h for h in profile["history"][-5:]]
    if recent:
        lines.append("Last attempts: " + "; ".join(
            f"{h['exercise']} {h['status']}" for h in recent))
    return "\n".join(lines)
