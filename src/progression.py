"""Game mechanics: points, levels, mastery-based unlocking, badges and
recommendations. All of this is plain Python, no language model involved."""

import math

from .classifier import PATTERNS, classify_mcq
from .content import load_study_sets, load_diagnostic, exercise_points, get_problem

MASTERY_THRESHOLD = 0.7          # share of a quest's exercises to solve to unlock the next
HINT_PENALTY = 0.25              # each hint level removes 25% of an exercise's points
FIRST_TRY_BONUS = 5

LEVEL_TITLES = ["Novice Pythonista", "Apprentice Coder", "Loop Tamer", "Class Crafter",
                "Recursion Ranger", "Stack Sage", "Algorithm Adept", "Data Structures Hero"]


def points_for(exercise, record):
    """Points earned when an exercise is solved, given its profile record."""
    base = exercise_points(exercise)
    if exercise.get("type") == "mcq":
        return base if record["attempts"] <= 1 else base // 2
    penalty = min(0.75, HINT_PENALTY * record.get("hints_used", 0))
    pts = round(base * (1 - penalty))
    if record["attempts"] <= 1 and record.get("hints_used", 0) == 0:
        pts += FIRST_TRY_BONUS
    return pts


def level_info(profile):
    pts = profile["points"]
    level = pts // 100 + 1
    title = LEVEL_TITLES[min(level - 1, len(LEVEL_TITLES) - 1)]
    return {"level": level, "title": title, "into_level": pts % 100, "next_at": level * 100}


def set_mastery(profile, study_set):
    total = len(study_set["exercises"])
    solved = sum(1 for e in study_set["exercises"]
                 if profile["exercises"].get(e["id"], {}).get("solved"))
    return solved, total


def diagnostic_placement(profile):
    """Index of the first quest the diagnostic did not show as mastered."""
    diag = profile.get("diagnostic", {})
    if not diag.get("taken"):
        return 0
    sets = load_study_sets()
    for i, s in enumerate(sets):
        if diag["scores"].get(s["study_set_id"], 0) < 1:
            return i
    return len(sets) - 1


def unlocked_set_ids(profile):
    sets = load_study_sets()
    placement = diagnostic_placement(profile)
    unlocked = []
    for i, s in enumerate(sets):
        if i == 0 or i <= placement:
            unlocked.append(s["study_set_id"])
            continue
        prev_solved, prev_total = set_mastery(profile, sets[i - 1])
        started = any(e["id"] in profile["exercises"] for e in s["exercises"])
        if (prev_total and prev_solved / prev_total >= MASTERY_THRESHOLD) or started:
            unlocked.append(s["study_set_id"])
        else:
            break
    return unlocked


def quest_progress(profile):
    unlocked = set(unlocked_set_ids(profile))
    out = []
    for s in load_study_sets():
        solved, total = set_mastery(profile, s)
        out.append({
            "study_set_id": s["study_set_id"], "title": s["title"], "emoji": s.get("emoji", ""),
            "chapter": s.get("chapter"), "summary": s.get("summary", ""),
            "solved": solved, "total": total, "mastery": solved / total if total else 0,
            "unlocked": s["study_set_id"] in unlocked,
            "mastered": total and solved / total >= MASTERY_THRESHOLD,
            "needed": max(0, math.ceil(MASTERY_THRESHOLD * total) - solved),
        })
    return out


def badges(profile):
    ex = profile["exercises"]
    solved = [k for k, v in ex.items() if v["solved"]]
    no_hint = [k for k, v in ex.items() if v["solved"] and v["hints_used"] == 0]
    first_try = [k for k, v in ex.items() if v["solved"] and v.get("first_try")]
    earned = []
    if solved:
        earned.append(("🎯", "First Solve", "Solved your first exercise"))
    if len(no_hint) >= 5:
        earned.append(("🧠", "Independent Thinker", "5 exercises solved without hints"))
    if len(first_try) >= 3:
        earned.append(("⚡", "First-Try Streak", "3 exercises solved on the first attempt"))
    if profile.get("diagnostic", {}).get("taken"):
        earned.append(("🧭", "Pathfinder", "Completed the starting diagnostic"))
    for q in quest_progress(profile):
        if q["mastered"]:
            earned.append((q["emoji"] or "🏆", f"{q['title']} Mastered", "Reached mastery in this quest"))
    # a recurring weakness that has gone quiet after practice
    for key, entry in profile["patterns"].items():
        if entry["count"] >= 3:
            recent = [p for h in profile["history"][-8:] for p in h.get("patterns", [])]
            if key not in recent and len(profile["history"]) >= 8:
                earned.append(("🛠️", f"Fixed: {PATTERNS[key]['label']}", "A recurring mistake you have stopped making"))
    return earned


def score_diagnostic(answers):
    """answers: {question_id: chosen index}. Returns (per-set scores, patterns)."""
    diag = load_diagnostic()
    per_set, totals, patterns = {}, {}, []
    for q in diag["questions"]:
        sid = q["study_set_id"]
        totals[sid] = totals.get(sid, 0) + 1
        choice = answers.get(q["id"])
        if choice == q["answer"]:
            per_set[sid] = per_set.get(sid, 0) + 1
        elif choice is not None:
            patterns += [p["pattern"] for p in classify_mcq(q, choice)]
    scores = {sid: per_set.get(sid, 0) / n for sid, n in totals.items()}
    return scores, patterns


def recommendations(profile, limit=5):
    """Targeted practice: exercises that train the learner's weakest patterns."""
    from .learner_profile import top_weaknesses
    unlocked = set(unlocked_set_ids(profile))
    candidates = [e for s in load_study_sets() if s["study_set_id"] in unlocked for e in s["exercises"]]
    recs, used = [], set()

    for key, score in top_weaknesses(profile, limit=3):
        related = set(PATTERNS[key]["concepts"])
        # 1) unsolved exercises where this pattern already appeared
        for e in candidates:
            rec = profile["exercises"].get(e["id"], {})
            if e["id"] not in used and not rec.get("solved") and key in rec.get("patterns", []):
                recs.append({"exercise_id": e["id"], "pattern": key,
                             "reason": f"Retry: you hit '{PATTERNS[key]['label']}' here before."})
                used.add(e["id"])
                break
        # 2) a fresh exercise that practices the same concepts
        for e in candidates:
            rec = profile["exercises"].get(e["id"], {})
            if e["id"] in used or rec.get("solved"):
                continue
            if related & set(e.get("concepts", [])):
                recs.append({"exercise_id": e["id"], "pattern": key,
                             "reason": f"Practice for '{PATTERNS[key]['label']}' "
                                       f"({', '.join(sorted(related & set(e['concepts'])))})."})
                used.add(e["id"])
                break

    # 3) continue the current quest
    for e in candidates:
        if len(recs) >= limit:
            break
        if e["id"] not in used and not profile["exercises"].get(e["id"], {}).get("solved"):
            recs.append({"exercise_id": e["id"], "pattern": None, "reason": "Next step in your current quest."})
            used.add(e["id"])
            break

    # 4) spaced review of something solved after struggling
    for eid, rec in profile["exercises"].items():
        if len(recs) >= limit:
            break
        if rec["solved"] and rec["patterns"] and eid not in used:
            recs.append({"exercise_id": eid, "pattern": rec["patterns"][0],
                         "reason": "Review: solved, but only after some mistakes. Try it again from memory."})
            used.add(eid)
    return recs[:limit]


def next_exercise(profile, study_set_id):
    from .content import get_study_set
    for e in get_study_set(study_set_id)["exercises"]:
        if not profile["exercises"].get(e["id"], {}).get("solved"):
            return e["id"]
    return None


__all__ = ["points_for", "level_info", "quest_progress", "unlocked_set_ids", "badges",
           "score_diagnostic", "recommendations", "next_exercise", "MASTERY_THRESHOLD", "get_problem"]
