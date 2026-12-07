"""The AI tutor.

Design (see the project proposal):
* The language model never decides correctness. Python tools (the evaluator,
  the classifier, the progression rules) do; the model explains and coaches.
* Context engineering: the learner profile is stored outside the model. For
  each request we assemble a compact context: profile summary, the exercise,
  the learner's code with line numbers, test results and detected patterns.
* Tool use: in the "Ask the tutor" chat, the model can call tools to run the
  tests on the learner's current code, read the profile, read the exercise and
  get practice recommendations.
* Guardrails: the system prompt forbids full solutions, and a post-filter
  removes any code block that defines the exercise's function or class.
* Offline mode: without an API key, the tutor falls back to authored hints and
  pattern tips, so the app is fully usable without a model.
"""

import json
import os
import re
from dataclasses import dataclass, field

from .classifier import PATTERNS
from .evaluator import evaluate_submission
from .classifier import classify
from .learner_profile import summarize_for_model, top_weaknesses, weakness_scores
from .progression import recommendations
from .content import get_problem

try:
    import anthropic
except ImportError:          # the app still works offline
    anthropic = None

DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_TOOL_ROUNDS = 5

HINT_LEVELS = {
    1: "Concept nudge: name the idea or misconception involved, without pointing at specific code.",
    2: "Pointer: direct attention to the specific line(s) or part of the code that is wrong, and why, without writing the fix.",
    3: "Debugging strategy: give a concrete way to find and fix the bug (a trace to do by hand, a value to print, a tiny analogous example), still without the solution.",
}

SYSTEM_PROMPT = """You are the tutor inside Python Quest, a game-like study companion for a university Data Structures course in Python (Goodrich, Tamassia & Goldwasser, "Data Structures and Algorithms in Python").

Your job is to help the learner find and fix their own mistakes. Rules:
1. Never give a complete solution, and never write the exercise's function or class (or a corrected version of the learner's code). Short snippets of at most 3 lines that illustrate a general idea on a DIFFERENT example are fine.
2. Base your feedback on the test results and detected mistake patterns you are given. Those come from deterministic tools and are reliable; do not contradict them.
3. Use the learner profile: if a mistake matches a recurring pattern, say so briefly and connect it to what they keep doing (e.g. "this is the loop-boundary issue again").
4. Be concise: at most about 120 words unless the learner asks for more. Use Markdown, refer to line numbers, and end with one concrete next step or question.
5. Be encouraging but honest. If the code is correct, say so and suggest what to try next.
6. If asked for the answer, politely decline and give the next most useful hint instead."""

TOOLS = [
    {"name": "run_tests",
     "description": "Run the exercise's test suite on the learner's CURRENT code in the editor. Returns pass/fail per test, errors, rule violations and the mistake patterns detected by the classifier.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "get_learner_profile",
     "description": "Get the learner's long-term profile: level, quest progress, recurring mistake patterns with recency-weighted scores, and recent attempts.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "get_exercise",
     "description": "Get the full exercise: description, constraints, the authored hint ladder, and the concepts it practices. Use an exercise id like 'R-1.3', or omit it for the current exercise.",
     "input_schema": {"type": "object", "properties": {"exercise_id": {"type": "string"}}, "required": []}},
    {"name": "recommend_practice",
     "description": "Get targeted practice recommendations computed from the learner's weaknesses and unlocked quests.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
]


@dataclass
class TutorReply:
    text: str
    source: str                     # "ai" or "offline"
    context: str = ""
    tool_calls: list = field(default_factory=list)
    redacted: bool = False


def numbered(code, limit=120):
    lines = code.splitlines()[:limit]
    return "\n".join(f"{i:>3} | {line}" for i, line in enumerate(lines, start=1))


def describe_results(result, max_failures=3):
    if result is None:
        return "The learner has not run the tests yet."
    out = [f"Status: {result['status']} ({result['tests_passed']}/{result['total_tests']} tests passed)."]
    if result.get("error_message"):
        out.append(f"First problem: {result['error_message']}")
    shown = 0
    for t in result["test_results"]:
        if t["passed"] or shown >= max_failures:
            continue
        shown += 1
        bits = [f"Test {t['test_number']}" if t["test_number"] else "Loading code"]
        if t.get("description"):
            bits.append(f"[{t['description']}]")
        if t.get("error"):
            bits.append(f"error: {t['error']}" + (f" at line {t['line']}" if t.get("line") else ""))
        else:
            bits.append(f"expected {t['expected']}, got {t['actual']}")
        if t.get("edge"):
            bits.append("(edge case)")
        if t.get("printed"):
            bits.append(f"printed: {t['printed'][:80]!r}")
        out.append(" - " + " ".join(bits))
    for v in result.get("rule_violations", []):
        out.append(f" - Rule broken: {v['message']}" + (f" (line {v['line']})" if v.get("line") else ""))
    return "\n".join(out)


def exercise_brief(exercise):
    parts = [f"{exercise['id']}: {exercise['title']} ({exercise.get('difficulty', '')}). "
             f"Concepts: {', '.join(exercise.get('concepts', []))}.",
             exercise.get("description") or exercise.get("question", "")]
    for c in exercise.get("constraints", []):
        parts.append(f"Constraint: {c}")
    if exercise.get("provided"):
        parts.append(f"Provided: {exercise['provided']}")
    return "\n".join(parts)


def build_context(profile, exercise, code, result, patterns, hint_level=None):
    sections = [
        "## Learner profile (from persistent storage)\n" + summarize_for_model(profile, exercise["id"]),
        "## Exercise\n" + exercise_brief(exercise),
        "## Learner's current code\n```python\n" + numbered(code) + "\n```",
        "## Test results (from the evaluator tool)\n" + describe_results(result),
    ]
    if patterns:
        sections.append("## Mistake patterns detected now (from the classifier)\n" + "\n".join(
            f"- {p['label']}: {p['evidence']}" for p in patterns))
    if hint_level:
        sections.append(f"## Request\nGive a level-{hint_level} hint. {HINT_LEVELS[hint_level]}")
    return "\n\n".join(sections)


def protected_names(exercise):
    names = set()
    if exercise.get("function_name"):
        names.add(exercise["function_name"])
    for match in re.finditer(r"^class (\w+)", exercise.get("starter_code", ""), re.M):
        names.add(match.group(1))
    for match in re.finditer(r"^\s*def (\w+)", exercise.get("starter_code", ""), re.M):
        if match.group(1) != "__init__":
            names.add(match.group(1))
    return names


def guard_solution(text, exercise):
    """Remove code blocks that would hand over the solution."""
    names = protected_names(exercise)
    redacted = False

    def repl(match):
        nonlocal redacted
        body = match.group(2)
        defines = any(re.search(rf"\b(def|class)\s+{re.escape(n)}\b", body) for n in names)
        too_long = len([l for l in body.splitlines() if l.strip()]) > 6
        if defines or too_long:
            redacted = True
            return "*(A code block was removed here: the tutor does not show solutions. Try writing this part yourself!)*"
        return match.group(0)

    cleaned = re.sub(r"```(\w*)\n(.*?)```", repl, text, flags=re.S)
    return cleaned, redacted


# ---------------------------------------------------------------- offline mode

PATTERN_STRATEGIES = {
    "loop_boundaries": "Add a temporary print of the loop variable on each iteration and compare the first and last values with what you expected.",
    "edge_cases": "Call your function by hand with the edge-case input from the failing test and follow each line.",
    "missing_return": "Find every path through the function (each if/else branch) and check that each one ends in a return.",
    "print_vs_return": "Replace the print(...) of the answer with return ..., then remove any leftover prints.",
    "mutable_objects": "Draw boxes for the objects and arrows for the names. Which names point at the caller's list?",
    "recursion_base_case": "Write the arguments of the first three recursive calls. Are they getting closer to the base case?",
    "efficiency": "Count how many times the innermost line runs for n = 1000. Can a running total or a single pass replace the inner work?",
    "loop_termination": "Print the loop variable inside the loop for a small input: does it ever make the condition False?",
    "types": "Print type(x) for the values on the failing line.",
    "oop_concepts": "Check that every method has self as its first parameter, and that data is stored and read as self.something.",
    "exception_handling": "Put the check at the very top of the method and use raise TypeOfError('message').",
    "empty_container": "Ask: what should happen on an empty stack/queue? Check is_empty() before pop(), top() or first().",
    "undefined_name": "Compare the name in the error with the names you defined: spelling, capitalization, and where it is assigned.",
    "syntax": "Look at the reported line and the line just before it.",
    "exercise_rules": "Re-read the constraints and rewrite only the forbidden part.",
    "logic_error": "Take the smallest failing test and trace your code line by line with those exact inputs.",
}


def offline_hint(profile, exercise, code, result, patterns, level):
    hints = exercise.get("hints", [])
    authored = hints[min(level, len(hints)) - 1] if hints else ""
    weak = dict(top_weaknesses(profile, limit=5))
    parts = []
    if result and result["passed"]:
        return "✅ Your code already passes every test. Try the next exercise, or solve this one again in a different way!"
    if level == 1:
        parts.append(f"**Concept nudge:** {authored}")
        for p in patterns[:1]:
            parts.append(f"This looks like **{p['label']}**. {PATTERNS[p['pattern']]['tip']}")
    elif level == 2:
        parts.append(f"**Where to look:** {authored}")
        if result:
            failing = next((t for t in result["test_results"] if not t["passed"]), None)
            if failing:
                if failing.get("line"):
                    src = code.splitlines()[failing["line"] - 1].strip() if failing["line"] <= len(code.splitlines()) else ""
                    parts.append(f"The error happens on **line {failing['line']}**: `{src}`")
                elif failing.get("error"):
                    parts.append(f"First failure: {failing['error']}")
                else:
                    parts.append(f"Test {failing['test_number']} expected `{failing['expected']}` but got `{failing['actual']}`.")
            for v in result.get("rule_violations", [])[:1]:
                parts.append(f"Rule check: {v['message']}" + (f" (line {v['line']})" if v.get("line") else ""))
    else:
        parts.append(f"**Debugging strategy:** {authored}")
        for p in patterns[:2]:
            parts.append(f"- {PATTERN_STRATEGIES.get(p['pattern'], PATTERN_STRATEGIES['logic_error'])}")
    for p in patterns if level == 1 else []:      # mention the recurring pattern once, with the first hint
        if p["pattern"] in weak:
            count = profile["patterns"].get(p["pattern"], {}).get("count", 0)
            if count >= 2:
                parts.append(f"📌 You have run into *{p['label']}* {count} times now. "
                             f"Worth a mental checklist item: {PATTERNS[p['pattern']]['tip']}")
            break
    return "\n\n".join(parts)


class Tutor:
    def __init__(self, api_key=None, model=None):
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self.model = model or os.environ.get("PYQUEST_MODEL", DEFAULT_MODEL)
        self.client = None
        self.error = None
        if key and anthropic is not None:
            self.client = anthropic.Anthropic(api_key=key)

    @property
    def online(self):
        return self.client is not None

    # -------------------------------------------------------------- hints
    def hint(self, profile, exercise, code, result, patterns, level):
        context = build_context(profile, exercise, code, result, patterns, hint_level=level)
        if self.online:
            try:
                response = self.client.messages.create(
                    model=self.model, max_tokens=600, system=SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": context}])
                text = "".join(b.text for b in response.content if b.type == "text")
                text, redacted = guard_solution(text, exercise)
                return TutorReply(text, "ai", context, redacted=redacted)
            except Exception as error:      # network, auth, rate limit...
                self.error = str(error)
        text = offline_hint(profile, exercise, code, result, patterns, level)
        return TutorReply(text, "offline", context)

    # -------------------------------------------------------------- chat
    def _run_tool(self, name, args, profile, exercise, code):
        if name == "run_tests":
            if exercise.get("type") != "code":
                return {"note": "This is a multiple-choice question; there are no tests."}
            result = evaluate_submission(exercise, code)
            pats = classify(exercise, code, result)
            return {"summary": describe_results(result), "patterns": [p["label"] for p in pats]}
        if name == "get_learner_profile":
            return {"summary": summarize_for_model(profile, exercise["id"]),
                    "weakness_scores": {PATTERNS[k]["label"]: round(v, 2)
                                        for k, v in list(weakness_scores(profile).items())[:6]}}
        if name == "get_exercise":
            target = get_problem(args["exercise_id"]) if args.get("exercise_id") else exercise
            data = {"brief": exercise_brief(target), "concepts": target.get("concepts", [])}
            if target.get("type") == "code":
                data["hint_ladder"] = target.get("hints", [])
            else:
                data["options"] = [o["text"] for o in target["options"]]
            return data
        if name == "recommend_practice":
            return [{"exercise": r["exercise_id"], "title": get_problem(r["exercise_id"])["title"],
                     "reason": r["reason"]} for r in recommendations(profile)]
        return {"error": f"unknown tool {name}"}

    def chat(self, profile, exercise, code, result, patterns, question, history=()):
        """history: list of {"role": "user"|"assistant", "content": str} from earlier turns."""
        context = build_context(profile, exercise, code, result, patterns)
        if not self.online:
            return TutorReply(self._offline_chat(profile, exercise, code, result, patterns, question),
                              "offline", context)
        messages = [{"role": m["role"], "content": m["content"]} for m in history[-8:]]
        messages.append({"role": "user", "content":
                         f"{context}\n\n## Learner's question\n{question}\n\n"
                         "You may call tools (for example run_tests) if you need fresh information."})
        tool_calls = []
        try:
            for _ in range(MAX_TOOL_ROUNDS + 1):
                response = self.client.messages.create(
                    model=self.model, max_tokens=900, system=SYSTEM_PROMPT,
                    tools=TOOLS, messages=messages)
                if response.stop_reason != "tool_use":
                    break
                messages.append({"role": "assistant", "content": response.content})
                results = []
                for block in response.content:
                    if block.type == "tool_use":
                        output = self._run_tool(block.name, block.input or {}, profile, exercise, code)
                        tool_calls.append({"tool": block.name, "input": block.input, "output": output})
                        results.append({"type": "tool_result", "tool_use_id": block.id,
                                        "content": json.dumps(output, default=str)[:6000]})
                messages.append({"role": "user", "content": results})
            text = "".join(b.text for b in response.content if b.type == "text")
            text, redacted = guard_solution(text, exercise)
            return TutorReply(text or "(no answer)", "ai", context, tool_calls, redacted)
        except Exception as error:
            self.error = str(error)
            return TutorReply(self._offline_chat(profile, exercise, code, result, patterns, question)
                              + f"\n\n_(AI tutor unavailable: {self.error[:120]})_", "offline", context, tool_calls)

    def _offline_chat(self, profile, exercise, code, result, patterns, question):
        q = question.lower()
        if any(w in q for w in ("answer", "solution", "solve it for me", "full code")):
            return ("I can't hand over the solution, but I can get you unstuck. "
                    "Use the hint ladder (💡 buttons) for progressively more specific help, "
                    "or tell me which line confuses you.")
        if any(w in q for w in ("next", "practice", "recommend", "what should")):
            recs = recommendations(profile, limit=3)
            return "Here is what I would practice next:\n" + "\n".join(
                f"- **{r['exercise_id']} {get_problem(r['exercise_id'])['title']}**: {r['reason']}" for r in recs)
        level = 2 if result and not result["passed"] else 1
        reply = offline_hint(profile, exercise, code, result, patterns, level)
        return reply + ("\n\n_Offline mode: set an ANTHROPIC_API_KEY to chat with the AI tutor. "
                        "Hints above come from the authored hint ladder and the mistake classifier._")

    # -------------------------------------------------------------- study plan
    def study_plan(self, profile):
        recs = recommendations(profile, limit=4)
        rec_text = "\n".join(f"- {r['exercise_id']} {get_problem(r['exercise_id'])['title']}: {r['reason']}"
                             for r in recs)
        context = ("## Learner profile\n" + summarize_for_model(profile) +
                   "\n\n## Recommended exercises (computed by the progression engine)\n" + (rec_text or "none") +
                   "\n\n## Request\nWrite a short, friendly study plan for the next session (max 120 words): "
                   "what to focus on, why (refer to the recurring patterns), and the order to do the recommended exercises.")
        if self.online:
            try:
                response = self.client.messages.create(
                    model=self.model, max_tokens=500, system=SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": context}])
                return TutorReply("".join(b.text for b in response.content if b.type == "text"), "ai", context)
            except Exception as error:
                self.error = str(error)
        weak = top_weaknesses(profile)
        if not weak and not profile["history"]:
            text = "Start with the diagnostic or the first quest. Your plan will adapt as you practice."
        else:
            focus = ", ".join(PATTERNS[k]["label"] for k, _ in weak) or "keeping your momentum"
            text = f"**Focus for this session:** {focus}.\n\n" + (rec_text or "Continue your current quest.")
            if weak:
                text += f"\n\n**Habit to build:** {PATTERNS[weak[0][0]]['tip']}"
        return TutorReply(text, "offline", context)
