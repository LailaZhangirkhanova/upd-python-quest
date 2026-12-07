# 🐍 Python Quest

**An AI study companion for learning Data Structures in Python**
Laila Zhangirkhanova · Sondor Tserendendev, AI Thinking course project

Python Quest turns the exercises of *Data Structures and Algorithms in Python* (Goodrich, Tamassia & Goldwasser) into a game with quests, points and levels. Learners solve exercises that are graded instantly, and an AI tutor helps them find their own mistakes. The tutor keeps a persistent profile of each learner's recurring mistake patterns and uses it to personalize hints and recommend practice.

The language model is one part of the system, not all of it. Python code grades the work, classifies mistakes and runs the game rules. The model explains results and coaches the learner.

---

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501. Enter a name to create a learner profile.

**AI tutor (optional).** Without an API key the app runs in *offline mode*. Hints then come from the authored three-level hint ladder plus the mistake classifier. To turn on the language-model tutor, do either of these:

```bash
export ANTHROPIC_API_KEY=sk-ant-...      # Windows PowerShell: $env:ANTHROPIC_API_KEY="sk-ant-..."
export PYQUEST_MODEL=claude-sonnet-5-5   # optional, this is the default
```

You can also paste the key on the **⚙️ Settings** page. It is kept for the browser session only.

Screenshots of every page are in `docs/screenshots/`.

**Demo data.** `python -m tools.seed_demo` creates a "Demo Learner" with a realistic history, so the dashboard has data to show (useful for screenshots).

---

## Deploying (Streamlit Community Cloud)

1. Put this folder in a GitHub repository.
2. At [share.streamlit.io](https://share.streamlit.io), choose **Create app**, pick the repository, branch `main` and main file `app.py`.
3. Under **Advanced settings**, choose Python 3.12 and add this secret:
   ```toml
   ANTHROPIC_API_KEY = "sk-ant-..."
   ```
4. Click **Deploy**.

With a server key, the AI tutor is on for every visitor. The key is never sent to the browser or to submitted code. AI replies are capped at 25 per visitor session and 300 per day across all visitors; change this with the `PYQUEST_AI_SESSION_LIMIT` and `PYQUEST_AI_DAILY_LIMIT` secrets. Visitors can still add their own key on the Settings page. Also set a monthly spending limit in the Anthropic Console.

Learner profiles are saved on the server's disk, so they reset when the app restarts, and anyone who types the same name sees the same profile.

---

## Features (mapped to the proposal)

| Proposal | Implementation |
|---|---|
| Curated study sets | **5 quests, 76 exercises** (59 coding, 17 multiple-choice) from Ch. 1 Python Primer, Ch. 2 OOP, Ch. 3 Algorithm Analysis, Ch. 4 Recursion, Ch. 6 Stacks/Queues/Deques. Textbook IDs are kept (R-1.1, C-4.16…) and the text is paraphrased. |
| Diagnostic assessment | 10 questions, 2 per quest. They decide the starting quest and seed the profile with misconceptions. |
| Game-like progression | Points by difficulty (10/20/30), a first-try bonus, a 25% penalty per hint level, 8 levels, badges. **Mastery-based unlocking:** solve 70% of a quest to open the next one. |
| Tutor without spoilers | A 3-level hint ladder: **concept nudge → where to look → debugging strategy**. A system prompt forbids solutions, and a **solution guard** removes any code block that defines the exercise's function or class. |
| Persistent learner profile | `profiles/<name>.json` stores attempts, solved exercises, hints, points, mistake patterns, history and the tutor log. It lives **outside the model's context window**. |
| Mistake classification | 19 patterns (loop boundaries, mutable objects/aliasing, recursion base case, edge cases, efficiency, print vs return, `self`/special methods, exception handling, empty-container checks, LIFO vs FIFO, …). They come from test results, error types, and static checks on the syntax tree (AST). |
| Targeted practice | Recency-weighted weakness scores drive recommendations: retry, a fresh exercise on the same concepts, the next quest step, and review. |
| Review dashboard | Metrics, a recurring-patterns chart, quest progress, badges, an AI or offline study plan, activity history, the tutor log. |
| Agents & tool use | In "Ask the tutor" chat, the model can call tools: `run_tests`, `get_learner_profile`, `get_exercise`, `recommend_practice`. The UI shows which tools were used. |
| Context windows | The *"What the tutor sees"* panel shows the exact context assembled for the model: profile summary, exercise, numbered code, test results, detected patterns. |

---

## Architecture

```
            ┌──────────────────────────── Streamlit UI (app.py) ────────────────────────────┐
            │ Quest Map · Practice (editor, tests, hints, chat) · Diagnostic · Dashboard     │
            └──────┬──────────────┬───────────────┬───────────────────┬─────────────────────┘
                   │              │               │                   │
          ┌────────▼───────┐ ┌────▼─────────┐ ┌───▼──────────┐ ┌──────▼──────────────────┐
          │ evaluator.py   │ │ classifier.py│ │progression.py│ │ tutor.py                │
          │ sandboxed run  │ │ mistake      │ │ points,      │ │ context builder         │
          │ of tests       │ │ patterns     │ │ mastery,     │ │ LLM hints / chat+tools  │
          │ + rules.py AST │ │              │ │ unlocks, recs│ │ solution guard, offline │
          └────────┬───────┘ └────┬─────────┘ └───┬──────────┘ └──────┬──────────────────┘
                   │              │               │                   │
                   └──────────────┴──────┬────────┴───────────────────┘
                                         │
                 ┌───────────────────────▼──────────────────┐   ┌────────────────────────┐
                 │ learner_profile.py → profiles/*.json      │   │ content.py → data/*.json│
                 │ (persistent memory OUTSIDE the model)     │   │ study sets, diagnostic  │
                 └───────────────────────────────────────────┘   └────────────────────────┘
```

**Flow of one submission:** code → `evaluator` (runs in a separate Python process with a time limit) → `rules` (AST checks such as "no loops", "must be recursive", "no `min()`") → `classifier` (mistake patterns) → `learner_profile` (recorded) → `progression` (points, unlocks). When the learner asks for help, `tutor.build_context` combines a short profile summary with the current exercise, code and results, and the model writes the hint.

### Project layout

```
app.py                       Streamlit interface
src/
  content.py                 loads quests, exercises and the diagnostic
  evaluator.py               runs tests in a subprocess (function, class, exception, custom-check tests)
  rules.py                   AST checks for exercise restrictions + code smells
  classifier.py              mistake-pattern vocabulary and classification
  learner_profile.py         persistent profile, weakness scores, summary for the model
  progression.py             points, levels, mastery unlocks, badges, recommendations
  tutor.py                   context building, LLM hints/chat with tools, guard, offline mode
data/
  study_sets/01_…05_*.json   the 5 quests (one per chapter)
  diagnostic.json            starting diagnostic
tests/
  check_content.py           every exercise: reference passes, starter fails, data well formed
  reference_solutions.py     hidden reference solutions (never shown to learners or the model)
  test_core.py               unit tests for evaluator, classifier, profile, progression, tutor
tools/seed_demo.py           creates a demo learner
profiles/                    learner profiles (JSON, created at runtime)
```

---

## Testing

```bash
python -m tests.check_content   # 76 exercises: references pass, starters fail, MCQs valid
python -m tests.test_core       # 17 unit tests (also runs under pytest)
python test_evaluator.py        # tiny evaluator + classifier demo
```

`test_core.py` includes a **fake language model** that asks for the `run_tests` tool and then tries to leak a solution. This checks the agent loop and the solution guard without an API key.

---

## Adding an exercise

Add an object to a study-set file in `data/study_sets/`:

```json
{
  "id": "R-4.6", "title": "Harmonic Numbers", "type": "code", "difficulty": "easy",
  "concepts": ["recursion", "base case"],
  "function_name": "harmonic", "parameters": ["n"],
  "description": "Return H(n) = 1 + 1/2 + ... + 1/n recursively.",
  "constraints": ["Use recursion, not loops."],
  "rules": {"require_recursion": true, "forbid_loops": true},
  "starter_code": "def harmonic(n):\n    pass\n",
  "hints": ["concept nudge", "where to look", "debugging strategy"],
  "tests": [{"args": [4], "expected": 2.0833333333333335, "tolerance": 1e-9}]
}
```

Supported test types: `args`/`expected`; `args_expr`/`expected_expr` (build large inputs, for performance tests); `setup` + `expr` (classes); `raises` (+ `message_contains`); `check` (a custom boolean expression using `result`, `args`, `original`); `expected_args` (in-place mutation); `edge: true` (marks edge cases for the classifier). Exercise options: `comparison` (`exact`, `unordered`, `unordered_nested`), `no_mutation`, `timeout`, `preamble` (code provided to the learner, such as `ArrayStack`). Supported `rules`: `forbid_calls`, `forbid_methods`, `forbid_operators`, `forbid_loops`, `require_recursion`, `forbid_recursion`, `require_comprehension`, `forbid_imports`, `forbid_slicing`, `forbid_reverse_slice`, `require_names`.

After adding exercises, add a reference solution to `tests/reference_solutions.py` and run `python -m tests.check_content`.

---

## Ideas for the evaluation section of the report

* **Classifier accuracy:** write buggy solutions with a known mistake (off-by-one, missing base case, mutating the input…) and measure how often the right pattern is detected. `tests/test_core.py` and `tools/seed_demo.py` have examples to start from.
* **Hint quality:** for the same buggy code, compare offline hints with AI hints on whether they are correct, specific, and free of spoilers. Count how often the solution guard had to step in.
* **Personalization:** compare AI hints with and without the profile summary in the context.
* **Progress tracking:** check that points, unlocks and weakness scores change as expected over a scripted learning session.

## Limitations & future work

* Submitted code runs in a separate process with a time limit, no environment secrets, and a runtime guard that blocks file access, commands and the network. This is strong hardening for a class demo, but it is **not a full security sandbox**: for a large public service, run submissions in an isolated container.
* The classifier is heuristic. Unusual bugs fall back to "logic error", and some patterns overlap.
* Rule checks are syntactic. For example, "only uses randint" is checked by name, not by meaning.
* Some textbook exercises are conceptual (proofs, diagrams). These appear as multiple-choice questions or are left out.
* Possible next steps: linked lists (Ch. 7), spaced repetition, letting the LLM generate fresh exercise variants, classroom analytics.

---

*Exercise IDs refer to Goodrich, Tamassia & Goldwasser, *Data Structures and Algorithms in Python* (Wiley, 2013). Descriptions, starter classes and tests were written for this project and are paraphrases, not textbook text.*
