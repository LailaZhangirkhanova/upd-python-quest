"""Python Quest: an AI study companion for Data Structures in Python.

Run with:   streamlit run app.py
"""

import os
import time

import pandas as pd
import streamlit as st

from src import learner_profile as lp
from src.classifier import PATTERNS, classify, classify_mcq
from src.content import exercise_points, get_problem, get_study_set, load_diagnostic, load_study_sets
from src.evaluator import evaluate_submission
from src.progression import (MASTERY_THRESHOLD, badges, level_info, next_exercise, points_for,
                             quest_progress, recommendations, score_diagnostic, unlocked_set_ids)
from src.tutor import DEFAULT_MODEL, Tutor

try:
    from streamlit_ace import st_ace
except ImportError:
    st_ace = None

st.set_page_config(page_title="Python Quest", page_icon="🐍", layout="wide")

CSS = """
<style>
.block-container {padding-top: 1.6rem; max-width: 1400px;}
.pq-card {border: 1px solid rgba(120,120,140,.25); border-radius: 14px; padding: 16px 18px; min-height: 245px;
          background: rgba(108,92,231,.04); height: 100%;}
.pq-card.locked {opacity: .55; background: rgba(120,120,140,.06);}
.pq-card.mastered {border-color: #00b894; background: rgba(0,184,148,.07);}
.pq-card h3 {margin: 0 0 4px 0; font-size: 1.15rem;}
.pq-sub {color: #7a7a8c; font-size: .85rem;}
.pq-chip {display:inline-block; padding: 2px 9px; margin: 2px 4px 2px 0; border-radius: 999px;
          font-size: .78rem; background: rgba(108,92,231,.12); color: #5a4bd1;}
.pq-chip.easy {background: rgba(0,184,148,.15); color:#00866c;}
.pq-chip.medium {background: rgba(253,203,110,.3); color:#9a6b00;}
.pq-chip.hard {background: rgba(225,112,85,.18); color:#c0392b;}
.pq-chip.pattern {background: rgba(225,112,85,.13); color:#b2412a;}
.pq-badge {display:inline-block; border:1px solid rgba(120,120,140,.3); border-radius: 10px;
           padding: 6px 10px; margin: 0 6px 6px 0; font-size: .85rem;}
.pq-hint {border-left: 4px solid #6c5ce7; background: rgba(108,92,231,.06); padding: 10px 14px;
          border-radius: 6px; margin-bottom: 10px;}
.pq-big {font-size: 2rem; font-weight: 700; line-height: 1.1;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

ss = st.session_state
ss.setdefault("page", "Quest Map")
ss.setdefault("quest", "python_primer")
ss.setdefault("exercise_id", None)
ss.setdefault("results", {})        # exercise id -> last evaluator result
ss.setdefault("patterns", {})       # exercise id -> last detected patterns
ss.setdefault("hints", {})          # exercise id -> list of (level, TutorReply)
ss.setdefault("chats", {})          # exercise id -> list of {"role", "content", "reply"}
ss.setdefault("editor_version", {})  # exercise id -> int (bumped on reset)
ss.setdefault("mcq_feedback", {})
# A key set on the server (environment variable or hosting secret) is shared by every
# visitor. It is never put into a page, and its use is capped per visitor and per day.
SERVER_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
SERVER_MODEL = os.environ.get("PYQUEST_MODEL", DEFAULT_MODEL)
AI_SESSION_LIMIT = int(os.environ.get("PYQUEST_AI_SESSION_LIMIT", "25"))
AI_DAILY_LIMIT = int(os.environ.get("PYQUEST_AI_DAILY_LIMIT", "300"))

ss.setdefault("api_key", "")        # a visitor's own key, typed on the Settings page
ss.setdefault("model", SERVER_MODEL)
ss.setdefault("ai_calls", 0)
ss.setdefault("flash", None)


@st.cache_resource
def _shared_usage():
    """Counts AI tutor calls made with the server key, across all visitors, per day."""
    return {"day": None, "calls": 0}


def _using_server_key():
    return bool(SERVER_KEY) and not ss.api_key


def _server_quota_left():
    usage = _shared_usage()
    today = time.strftime("%Y-%m-%d")
    if usage["day"] != today:
        usage["day"], usage["calls"] = today, 0
    return ss.ai_calls < AI_SESSION_LIMIT and usage["calls"] < AI_DAILY_LIMIT


def count_ai(reply):
    """Record one AI call made with the server key."""
    if reply is not None and getattr(reply, "source", "") == "ai" and _using_server_key():
        ss.ai_calls += 1
        _shared_usage()["calls"] += 1
    return reply


def chip(text, cls=""):
    return f'<span class="pq-chip {cls}">{text}</span>'


def get_tutor():
    if ss.api_key:                                   # the visitor's own key and model choice
        key, model = ss.api_key, ss.model
    elif SERVER_KEY and _server_quota_left():        # shared key, fixed model, capped use
        key, model = SERVER_KEY, SERVER_MODEL
    else:                                            # offline hints
        key, model = "", SERVER_MODEL
    sig = (hash(key), model)
    if ss.get("tutor_sig") != sig:
        ss.tutor = Tutor(api_key=key, model=model)
        if not key:
            ss.tutor.client = None
        ss.tutor_sig = sig
    return ss.tutor


def go(page, quest=None, exercise_id=None):
    ss.page = page
    if quest:
        ss.quest = quest
    if exercise_id:
        ss.exercise_id = exercise_id
        ss.quest = get_problem(exercise_id)["study_set_id"]


# ------------------------------------------------------------------ sign-in
def sign_in():
    st.markdown("# 🐍 Python Quest")
    st.markdown("#### An AI study companion for *Data Structures and Algorithms in Python*")
    st.write("Solve textbook exercises, earn points, unlock quests and get hints from a tutor "
             "that remembers what you tend to get wrong.")
    left, right = st.columns([1, 1])
    with left:
        existing = lp.list_profiles()
        with st.form("signin"):
            choice = st.selectbox("Continue as", ["(new learner)"] + existing) if existing else "(new learner)"
            new_name = st.text_input("Or enter a new name", placeholder="e.g. Laila")
            if st.form_submit_button("Start questing ➜", type="primary"):
                name = new_name.strip() or (choice if choice != "(new learner)" else "")
                if not name:
                    st.error("Please enter a name.")
                else:
                    ss.profile_name = name
                    prof = lp.load_profile(name)
                    if not prof["diagnostic"].get("taken") and not prof["history"]:
                        ss.page = "Diagnostic"
                    st.rerun()
    with right:
        st.info("**How it works**\n\n"
                "1. 🧭 A short diagnostic finds your starting quest.\n"
                "2. ⚔️ Solve exercises from chapters 1–4 and 6; tests run instantly.\n"
                "3. 💡 Ask for hints: concept → pointer → debugging strategy. No spoilers.\n"
                f"4. 🔓 Solve {int(MASTERY_THRESHOLD * 100)}% of a quest to unlock the next.\n"
                "5. 📊 Your dashboard tracks recurring mistakes and recommends practice.")


if "profile_name" not in ss:
    sign_in()
    st.stop()

profile = lp.load_profile(ss.profile_name)
tutor = get_tutor()

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    info = level_info(profile)
    st.markdown(f"### 👤 {profile['name']}")
    st.markdown(f"**Level {info['level']}** · {info['title']}")
    st.progress(info["into_level"] / 100, text=f"{profile['points']} pts · {100 - info['into_level']} to next level")
    pages = ["Quest Map", "Practice", "Diagnostic", "Dashboard", "Settings"]
    icons = {"Quest Map": "🗺️", "Practice": "⚔️", "Diagnostic": "🧭", "Dashboard": "📊", "Settings": "⚙️"}
    choice = st.radio("Go to", pages, index=pages.index(ss.page), format_func=lambda p: f"{icons[p]} {p}",
                      label_visibility="collapsed")
    if choice != ss.page:
        ss.page = choice
        st.rerun()
    st.divider()
    if tutor.online:
        st.success(f"AI tutor online · `{tutor.model}`", icon="🤖")
    else:
        st.warning("AI tutor offline: using authored hints. Add an API key in Settings.", icon="📴")
    if tutor.error:
        st.caption(f"Last AI error: {tutor.error[:140]}")
    if st.button("Switch learner"):
        for key in list(ss.keys()):
            del ss[key]
        st.rerun()

if ss.flash:
    kind, msg = ss.flash
    getattr(st, kind)(msg)
    ss.flash = None


# ------------------------------------------------------------------ quest map
def page_quest_map():
    st.markdown("# 🗺️ Quest Map")
    if not profile["diagnostic"].get("taken"):
        c1, c2 = st.columns([4, 1])
        c1.info("New here? Take the 2-minute diagnostic so Python Quest can place you at the right quest.")
        if c2.button("Take diagnostic", type="primary"):
            go("Diagnostic")
            st.rerun()
    progress = quest_progress(profile)
    cols = st.columns(len(progress))
    for col, q in zip(cols, progress):
        with col:
            cls = "mastered" if q["mastered"] else ("" if q["unlocked"] else "locked")
            status = ("🏆 Mastered" if q["mastered"] else "🔓 Open" if q["unlocked"] else "🔒 Locked")
            st.markdown(
                f'<div class="pq-card {cls}"><div class="pq-big">{q["emoji"]}</div>'
                f'<h3>{q["title"]}</h3><div class="pq-sub">Chapter {q["chapter"]} · {status}</div>'
                f'<p style="font-size:.88rem;margin-top:8px">{q["summary"]}</p></div>',
                unsafe_allow_html=True)
            st.progress(q["mastery"], text=f"{q['solved']}/{q['total']} solved")
            if q["unlocked"]:
                if st.button("Enter quest", key=f"enter_{q['study_set_id']}", width="stretch",
                             type="primary" if not q["mastered"] else "secondary"):
                    go("Practice", quest=q["study_set_id"],
                       exercise_id=next_exercise(profile, q["study_set_id"]) or
                       get_study_set(q["study_set_id"])["exercises"][0]["id"])
                    st.rerun()
            else:
                st.caption("Solve more of the previous quest to unlock.")

    st.markdown("### 🎯 Recommended for you")
    recs = recommendations(profile)
    if not recs:
        st.caption("Solve a few exercises and recommendations will appear here.")
    for r in recs:
        ex = get_problem(r["exercise_id"])
        c1, c2 = st.columns([5, 1])
        tag = chip(PATTERNS[r["pattern"]]["label"], "pattern") if r["pattern"] else ""
        c1.markdown(f"**{ex['id']} · {ex['title']}** {tag}<br><span class='pq-sub'>{r['reason']}</span>",
                    unsafe_allow_html=True)
        if c2.button("Go", key=f"rec_{r['exercise_id']}"):
            go("Practice", exercise_id=r["exercise_id"])
            st.rerun()


# ------------------------------------------------------------------ practice
def render_results(ex, result, patterns):
    if result["passed"]:
        st.success(f"All {result['total_tests']} tests passed!", icon="✅")
    elif result["status"] == "rule_violation":
        st.warning(result["error_message"], icon="📏")
    else:
        st.error(f"{result['tests_passed']}/{result['total_tests']} tests passed. {result['error_message'] or ''}",
                 icon="❌")
    rows = []
    for t in result["test_results"]:
        rows.append({
            "": "✅" if t["passed"] else "❌",
            "Test": t["test_number"] if t["test_number"] else "-",
            "What": t.get("description") or ("edge case" if t.get("edge") else ""),
            "Expected": t.get("expected"),
            "Got": t.get("error") if t.get("error") else t.get("actual"),
        })
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    printed = "".join(t.get("printed") or "" for t in result["test_results"])
    if printed.strip():
        with st.expander("Output printed by your code"):
            st.code(printed[:1500])
    if patterns:
        st.markdown("**Detected mistake patterns:** " + " ".join(chip(p["label"], "pattern") for p in patterns),
                    unsafe_allow_html=True)
        for p in patterns:
            st.caption(f"• {p['label']}: {p['evidence']}")


def run_code(ex, code):
    if code.strip() == ex["starter_code"].strip():
        ss.flash = ("info", "That is still the starter code. Write your solution first, then run the tests.")
        return
    result = evaluate_submission(ex, code)
    patterns = classify(ex, code, result)
    rec = lp.exercise_record(profile, ex["id"])
    pts = 0
    if result["passed"] and not rec["solved"]:
        pts = points_for(ex, {**rec, "attempts": rec["attempts"] + 1})
    was_unlocked = set(unlocked_set_ids(profile))
    newly = lp.record_attempt(profile, ex, code, result, patterns, points_awarded=pts)
    ss.results[ex["id"]] = result
    ss.patterns[ex["id"]] = patterns
    if newly:
        msg = f"🎉 Solved! +{pts} points."
        unlocked_now = set(unlocked_set_ids(profile)) - was_unlocked
        for sid in unlocked_now:
            msg += f" 🔓 New quest unlocked: {get_study_set(sid)['title']}!"
        ss.flash = ("success", msg)
        ss.celebrate = True


def tutor_panel(ex, code):
    eid = ex["id"]
    result = ss.results.get(eid)
    patterns = ss.patterns.get(eid, [])
    rec = lp.exercise_record(profile, eid)
    st.markdown("### 🤖 Tutor")
    hints = ss.hints.setdefault(eid, [])
    next_level = min(3, max([lvl for lvl, _ in hints], default=rec["hints_used"]) + 1)
    if ex["type"] == "code":
        labels = {1: "💡 Hint 1 · concept", 2: "🔎 Hint 2 · where to look", 3: "🛠️ Hint 3 · debug strategy"}
        cost = int(exercise_points(ex) * 0.25)
        if st.button(labels[next_level], width="stretch"):
            if code.strip() == ex["starter_code"].strip():
                result, patterns = None, []  # nothing written yet: hint from the exercise alone
            elif result is None:         # give the tutor fresh test results without counting an attempt
                result = evaluate_submission(ex, code)
                patterns = classify(ex, code, result)
            lp.record_hint(profile, eid, next_level)
            with st.spinner("Thinking..."):
                reply = count_ai(tutor.hint(profile, ex, code, result, patterns, next_level))
            lp.record_tutor(profile, eid, f"hint{next_level}", f"hint level {next_level}", reply.text, reply.source)
            hints.append((next_level, reply))
            st.rerun()
        if not rec["solved"]:
            st.caption(f"Each hint level costs {cost} of this exercise's {exercise_points(ex)} points.")
    for lvl, reply in hints:
        src = "AI" if reply.source == "ai" else "offline"
        st.markdown(f'<div class="pq-hint"><b>Hint {lvl}</b> <span class="pq-sub">({src})</span></div>',
                    unsafe_allow_html=True)
        st.markdown(reply.text)
        if reply.redacted:
            st.caption("🛡️ The solution guard removed a code block from this reply.")

    st.markdown("#### 💬 Ask the tutor")
    chat = ss.chats.setdefault(eid, [])
    for msg in chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("tools"):
                with st.expander(f"🔧 Tools the tutor used ({len(msg['tools'])})"):
                    for call in msg["tools"]:
                        st.markdown(f"**{call['tool']}**")
                        st.json(call["output"], expanded=False)
    with st.form(f"chat_{eid}", clear_on_submit=True):
        question = st.text_area("Your question", height=80, label_visibility="collapsed",
                                placeholder="e.g. Why does test 3 fail? / What is a base case? / What should I practice next?")
        if st.form_submit_button("Ask", width="stretch") and question.strip():
            history = [{"role": m["role"], "content": m["content"]} for m in chat]
            with st.spinner("The tutor is looking at your code..."):
                reply = count_ai(tutor.chat(profile, ex, code, result, patterns, question.strip(), history))
            lp.record_tutor(profile, eid, "chat", question, reply.text, reply.source)
            chat.append({"role": "user", "content": question.strip()})
            chat.append({"role": "assistant", "content": reply.text, "tools": reply.tool_calls})
            ss.last_context = reply.context
            st.rerun()

    with st.expander("🔍 What the tutor sees (context window)"):
        from src.tutor import build_context
        st.caption("This is the context assembled from the persistent profile, the exercise, your code and "
                   "the tool outputs. The model sees this, not your whole history.")
        st.code(build_context(profile, ex, code, result, patterns), language="markdown")


def practice_mcq(ex):
    eid = ex["id"]
    rec = profile["exercises"].get(eid, {})
    st.markdown(f"**{ex['question']}**")
    if ex.get("code"):
        st.code(ex["code"], language="python")
    options = [o["text"] for o in ex["options"]]
    choice = st.radio("Your answer", range(len(options)), format_func=lambda i: options[i], index=None,
                      key=f"mcq_{eid}")
    if st.button("Submit answer", type="primary", disabled=choice is None):
        correct = choice == ex["answer"]
        patterns = [] if correct else classify_mcq(ex, choice)
        pts = 0
        if correct and not rec.get("solved"):
            r = lp.exercise_record(profile, eid)
            pts = points_for(ex, {**r, "attempts": r["attempts"] + 1})
        was = set(unlocked_set_ids(profile))
        newly = lp.record_mcq(profile, ex, choice, correct, patterns, points_awarded=pts)
        ss.mcq_feedback[eid] = (correct, choice, patterns)
        if newly:
            msg = f"🎉 Correct! +{pts} points."
            for sid in set(unlocked_set_ids(profile)) - was:
                msg += f" 🔓 New quest unlocked: {get_study_set(sid)['title']}!"
            ss.flash = ("success", msg)
            ss.celebrate = True
        st.rerun()
    fb = ss.mcq_feedback.get(eid)
    if fb:
        correct, chosen, patterns = fb
        if correct:
            st.success("Correct! " + ex["explanation"], icon="✅")
        else:
            st.error(f"Not quite. You chose: *{options[chosen]}*", icon="❌")
            if patterns:
                st.markdown("Likely misconception: " + chip(patterns[0]["label"], "pattern"), unsafe_allow_html=True)
            with st.expander("Show explanation"):
                st.write(ex["explanation"])
    elif rec.get("solved"):
        st.success("You already answered this correctly.", icon="✅")


def page_practice():
    unlocked = unlocked_set_ids(profile)
    if ss.quest not in unlocked:
        ss.quest = unlocked[-1]
    study_set = get_study_set(ss.quest)
    exercises = study_set["exercises"]
    ids = [e["id"] for e in exercises]
    if ss.exercise_id not in ids:
        ss.exercise_id = next_exercise(profile, ss.quest) or ids[0]

    top1, top2 = st.columns([3, 2])
    with top1:
        quests = [s for s in load_study_sets() if s["study_set_id"] in unlocked]
        qi = [s["study_set_id"] for s in quests].index(ss.quest)
        picked = st.selectbox("Quest", quests, index=qi, format_func=lambda s: f"{s['emoji']} {s['title']} (Ch. {s['chapter']})")
        if picked["study_set_id"] != ss.quest:
            go("Practice", quest=picked["study_set_id"])
            ss.exercise_id = next_exercise(profile, picked["study_set_id"]) or picked["exercises"][0]["id"]
            st.rerun()
    with top2:
        solved, total = sum(1 for e in exercises if profile["exercises"].get(e["id"], {}).get("solved")), len(exercises)
        st.progress(solved / total, text=f"Quest mastery {solved}/{total} · unlock next at "
                                         f"{int(MASTERY_THRESHOLD * 100)}%")

    nav, main, side = st.columns([1.15, 3.2, 2.1], gap="medium")
    with nav:
        st.markdown("##### Exercises")
        for e in exercises:
            r = profile["exercises"].get(e["id"], {})
            mark = "✅" if r.get("solved") else ("🟠" if r.get("attempts") else "⚪")
            kind = "❓" if e["type"] == "mcq" else ""
            if st.button(f"{mark} {e['id']} {kind}", key=f"nav_{e['id']}", width="stretch",
                         type="primary" if e["id"] == ss.exercise_id else "secondary", help=e["title"]):
                ss.exercise_id = e["id"]
                st.rerun()

    ex = get_problem(ss.exercise_id)
    eid = ex["id"]
    rec = profile["exercises"].get(eid, {})
    with main:
        diff = ex.get("difficulty", "easy")
        st.markdown(f"## {ex['title']}")
        st.markdown(chip(eid) + chip(diff, diff) + chip(f"{exercise_points(ex)} pts") +
                    "".join(chip(c) for c in ex.get("concepts", [])[:4]) +
                    (chip("✅ solved", "easy") if rec.get("solved") else ""), unsafe_allow_html=True)
        if ex["type"] == "mcq":
            practice_mcq(ex)
            code = ""
        else:
            st.markdown(ex["description"])
            for c in ex.get("constraints", []):
                st.markdown(f"- 📏 {c}")
            if ex.get("provided"):
                with st.expander(f"📦 Provided code: {ex['provided']}"):
                    st.code(ex.get("preamble", ""), language="python")

            version = ss.editor_version.get(eid, 0)
            initial = rec.get("last_code") or ex["starter_code"]
            if st_ace is not None:
                code = st_ace(value=initial, language="python", theme="tomorrow", font_size=14, tab_size=4,
                              min_lines=14, auto_update=True, key=f"ace_{eid}_{version}")
                code = code if code is not None else initial
            else:
                code = st.text_area("Your code", value=initial, height=340, key=f"ta_{eid}_{version}")

            b1, b2, b3 = st.columns([1.3, 1, 1])
            if b1.button("▶ Run tests", type="primary", width="stretch"):
                with st.spinner("Running tests..."):
                    run_code(ex, code)
                st.rerun()

            def reset():
                ss.editor_version[eid] = ss.editor_version.get(eid, 0) + 1
                r = lp.exercise_record(profile, eid)
                r["last_code"] = None
                lp.save_profile(profile)
                ss.results.pop(eid, None)
            b2.button("↺ Reset code", on_click=reset, width="stretch")
            nxt = next_exercise(profile, ss.quest)
            if nxt and nxt != eid and b3.button("Next ➜", width="stretch"):
                ss.exercise_id = nxt
                st.rerun()

            if eid in ss.results:
                render_results(ex, ss.results[eid], ss.patterns.get(eid, []))
            st.caption(f"Attempts: {rec.get('attempts', 0)} · Source: {study_set['source']['book']}, "
                       f"§{study_set['source']['section']}. Exercise text is paraphrased.")
    with side:
        tutor_panel(ex, code if ex["type"] == "code" else "")

    if ss.pop("celebrate", False):
        st.balloons()


# ------------------------------------------------------------------ diagnostic
def page_diagnostic():
    diag = load_diagnostic()
    st.markdown("# 🧭 Starting Diagnostic")
    st.write(diag["description"])
    if profile["diagnostic"].get("taken"):
        d = profile["diagnostic"]
        st.success("You have completed the diagnostic. You can retake it at any time.")
        sets = {s["study_set_id"]: s for s in load_study_sets()}
        cols = st.columns(len(d["scores"]))
        for col, (sid, sc) in zip(cols, d["scores"].items()):
            col.metric(f"{sets[sid]['emoji']} {sets[sid]['title']}", f"{int(sc * 100)}%")
    with st.form("diagnostic"):
        answers = {}
        for i, q in enumerate(diag["questions"], start=1):
            st.markdown(f"**{i}. {q['question']}**")
            if q.get("code"):
                st.code(q["code"], language="python")
            opts = [o["text"] for o in q["options"]]
            answers[q["id"]] = st.radio(q["id"], range(len(opts)), format_func=lambda k, o=opts: o[k],
                                        index=None, key=f"diag_{q['id']}", label_visibility="collapsed")
        if st.form_submit_button("Submit diagnostic", type="primary"):
            given = {k: v for k, v in answers.items() if v is not None}
            scores, patterns = score_diagnostic(given)
            lp.record_diagnostic(profile, given, scores, patterns)
            unlocked = unlocked_set_ids(profile)
            last = get_study_set(unlocked[-1])
            ss.flash = ("success", f"Diagnostic saved: {len([1 for q in diag['questions'] if given.get(q['id']) == q['answer']])}"
                                   f"/{len(diag['questions'])} correct. Recommended starting quest: "
                                   f"{last['emoji']} {last['title']}.")
            go("Quest Map")
            st.rerun()


# ------------------------------------------------------------------ dashboard
def page_dashboard():
    st.markdown("# 📊 Learning Dashboard")
    ex_records = profile["exercises"]
    solved = sum(1 for r in ex_records.values() if r["solved"])
    attempts = len(profile["history"])
    passes = sum(1 for h in profile["history"] if h["status"] == "passed")
    hinted = sum(1 for r in ex_records.values() if r["hints_used"])
    m = st.columns(5)
    m[0].metric("Points", profile["points"])
    m[1].metric("Level", level_info(profile)["level"])
    m[2].metric("Exercises solved", f"{solved}/{sum(len(s['exercises']) for s in load_study_sets())}")
    m[3].metric("Submission success", f"{int(100 * passes / attempts) if attempts else 0}%", help=f"{passes} of {attempts} submissions passed")
    m[4].metric("Exercises with hints", hinted)

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("### Recurring mistake patterns")
        scores = lp.weakness_scores(profile)
        if scores:
            df = pd.DataFrame([{"Pattern": PATTERNS[k]["label"], "Weakness score": round(v, 2),
                                "Times seen": profile["patterns"].get(k, {}).get("count", 0)}
                               for k, v in scores.items()])
            st.bar_chart(df.set_index("Pattern")["Weakness score"], horizontal=True, color="#e17055", sort=False)
            st.caption("Score = occurrences weighted by recency (each later attempt multiplies an old mistake by "
                       f"{lp.DECAY}); mistakes on exercises you later solved count half.")
            for k, v in list(scores.items())[:4]:
                e = profile["patterns"].get(k, {})
                seen = f"seen {e['count']}x" if e.get("count") else "flagged by the diagnostic"
                with st.expander(f"{PATTERNS[k]['label']} · {seen}"):
                    st.write("**Tip:** " + PATTERNS[k]["tip"])
                    if e.get("exercises"):
                        st.write("Seen in: " + ", ".join(e["exercises"]))
                    if e.get("last_evidence"):
                        st.caption("Last evidence: " + e["last_evidence"])
        else:
            st.caption("No mistakes recorded yet. Go break something! 😉")

        st.markdown("### Quest progress")
        for q in quest_progress(profile):
            st.progress(q["mastery"], text=f"{q['emoji']} {q['title']}: {q['solved']}/{q['total']}"
                                          f"{'  🏆' if q['mastered'] else '  🔒' if not q['unlocked'] else ''}")

    with right:
        st.markdown("### 🧑‍🏫 Coach's study plan")
        if st.button("Generate my study plan", type="primary"):
            with st.spinner("Planning..."):
                ss.plan = count_ai(tutor.study_plan(profile))
        if ss.get("plan"):
            st.markdown(ss.plan.text)
            st.caption("Generated by the AI tutor" if ss.plan.source == "ai" else "Offline plan from the progression engine")
        st.markdown("### 🏅 Badges")
        earned = badges(profile)
        if earned:
            st.markdown("".join(f'<span class="pq-badge" title="{d}">{i} {n}</span>' for i, n, d in earned),
                        unsafe_allow_html=True)
        else:
            st.caption("Solve exercises to earn badges.")

    st.markdown("### Recent activity")
    if profile["history"]:
        hist = pd.DataFrame(profile["history"][-25:][::-1])
        hist["time"] = pd.to_datetime(hist["time"]).dt.strftime("%b %d %H:%M")
        hist["patterns"] = hist["patterns"].apply(lambda ps: ", ".join(PATTERNS[p]["label"] for p in ps))
        cols = [c for c in ["time", "exercise", "type", "status", "tests_passed", "total_tests", "patterns"] if c in hist]
        st.dataframe(hist[cols], hide_index=True, width="stretch")
    else:
        st.caption("Nothing yet.")
    with st.expander("Tutor conversation log"):
        for t in profile["tutor_log"][-20:][::-1]:
            st.markdown(f"**{t['exercise']}** · {t['kind']} · {t['source']} · {t['time'][:16]}")
            st.caption(t["response"][:400])


# ------------------------------------------------------------------ settings
def page_settings():
    st.markdown("# ⚙️ Settings")
    st.markdown("### AI tutor")
    if SERVER_KEY:
        left = max(0, AI_SESSION_LIMIT - ss.ai_calls)
        st.write(f"The AI tutor is switched on for everyone. You have **{left}** AI replies left in this "
                 "session; after that, hints come from the built-in hint ladder. You can also add your own "
                 "Anthropic API key below for unlimited use.")
    else:
        st.write("Python Quest works fully offline with authored hints. Add an Anthropic API key to enable "
                 "the AI tutor (hints, chat with tool use, study plans), or set the `ANTHROPIC_API_KEY` "
                 "environment variable before launching.")
    with st.form("ai"):
        key = st.text_input("Your own Anthropic API key (optional)", value="", type="password",
                            placeholder="Saved" if ss.api_key else "sk-ant-...")
        model = st.text_input("Model (used with your own key)", value=ss.model)
        if st.form_submit_button("Save"):
            if key.strip():
                ss.api_key = key.strip()
            ss.model = model.strip() or DEFAULT_MODEL
            st.rerun()
    if ss.api_key and st.button("Forget my key"):
        ss.api_key = ""
        st.rerun()
    st.markdown("### Progress")
    st.write(f"Your profile is stored in `profiles/` as JSON ({lp.profile_path(profile['name']).name}).")
    if st.checkbox("I want to reset all my progress"):
        if st.button("Reset progress", type="primary"):
            lp.reset_profile(profile["name"])
            for k in ("results", "patterns", "hints", "chats", "mcq_feedback"):
                ss[k] = {}
            st.rerun()
    st.markdown("### About")
    st.write("Exercises are paraphrased from *Data Structures and Algorithms in Python* by Goodrich, Tamassia "
             "and Goldwasser (Wiley, 2013), chapters 1–4 and 6, and keep the book's exercise IDs.")


{"Quest Map": page_quest_map, "Practice": page_practice, "Diagnostic": page_diagnostic,
 "Dashboard": page_dashboard, "Settings": page_settings}[ss.page]()
