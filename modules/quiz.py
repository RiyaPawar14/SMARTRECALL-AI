"""
Subject & Concept Explorer (search w/ aliases, topic/difficulty filters,
progress indicators, concept details).
Quiz Module (setup screen, one-question-at-a-time navigation, optional timer,
submit confirmation, atomic duplicate-safe persistence, rich review).
"""
from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List

import streamlit as st

from components.ui import esc, render_empty_state, render_page_header
from database import db
from modules.search_utils import normalize_query, parse_aliases, search_concepts, search_records
from recommendations.revision_engine import RevisionEngine


def _difficulty_badge(diff_level: float) -> str:
    if diff_level >= 0.72:
        return '<span class="badge-low">Foundational</span>'
    if diff_level >= 0.60:
        return '<span class="badge-medium">Intermediate</span>'
    return '<span class="badge-high">Advanced</span>'


def render_subject_concept_explorer(user: Dict[str, Any], engine: RevisionEngine) -> None:
    render_page_header(
        "Subject & Concept Explorer",
        "Search subjects and concepts (with synonym/alias support), review prerequisites, and launch learning or quizzes.",
        badge_text="CURRICULUM LIBRARY",
    )

    subjects = db.get_subjects()
    if not subjects:
        render_empty_state("No Subjects Found", "No subjects are configured in SQLite yet.")
        return

    eval_out = engine.evaluate_and_recommend(user["student_id"], persist=False)
    perf_map = eval_out["concept_performance"]
    all_concepts = db.get_concepts()
    recs_by_cid = {
        r["concept_id"]: r
        for r in db.get_recommendations(user["student_id"], statuses=["pending", "in_progress"])
    }

    # Subject Search & Cards Grid
    s_search_col, s_clear_col = st.columns([3.5, 0.8])
    subj_q = s_search_col.text_input("Search Subjects", placeholder="e.g., DBMS, Data Structures, AI...", key="exp_subj_search")
    if s_clear_col.button("Clear", key="exp_subj_clear", use_container_width=True):
        st.session_state.pop("exp_subj_search", None)
        st.rerun()

    filtered_subjects = search_records(subjects, subj_q, ["subject_name", "description"])
    if not filtered_subjects:
        st.warning(f"No subjects matched '{subj_q}'. Showing no results.")
    else:
        s_cols = st.columns(min(3, len(filtered_subjects)))
        for idx, s in enumerate(filtered_subjects):
            s_concepts = [c for c in all_concepts if c["subject_id"] == s["subject_id"]]
            studied_n = sum(1 for c in s_concepts if perf_map.get(c["concept_id"], {}).get("attempts", 0) > 0)
            pct = (studied_n / len(s_concepts) * 100.0) if s_concepts else 0.0
            with s_cols[idx % len(s_cols)]:
                st.markdown(
                    f"""
                    <div class="sr-subject-card">
                        <div style="font-size:1.3rem;">{esc(s['icon'])} <b style="color:#172554;">{esc(s['subject_name'])}</b></div>
                        <p style="font-size:0.84rem;color:#64748B;margin:0.35rem 0 0.5rem 0;">{esc(s['description'])}</p>
                        <div style="font-size:0.78rem;color:#475569;margin-bottom:4px;"><b>{studied_n}/{len(s_concepts)}</b> concepts studied ({pct:.0f}%)</div>
                        <div style="height:6px;background:#E2E8F0;border-radius:999px;overflow:hidden;">
                            <div style="width:{pct:.0f}%;height:100%;background:#2563EB;"></div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button(f"Explore {s['subject_name']}", key=f"pick_subj_{s['subject_id']}", use_container_width=True):
                    st.session_state["explorer_subject_name"] = s["subject_name"]
                    st.rerun()

    st.markdown("---")

    # Concept Search & Topic / Difficulty Filters
    f1, f2, f3, f4 = st.columns([1.3, 1.8, 1.1, 0.7])
    subj_names = ["All Subjects"] + [s["subject_name"] for s in subjects]
    default_sn = st.session_state.get("explorer_subject_name", "All Subjects")
    if default_sn not in subj_names:
        default_sn = "All Subjects"
    sel_subj_filter = f1.selectbox("Topic / Subject Filter", subj_names, index=subj_names.index(default_sn), key="exp_topic_filter")
    concept_q = f2.text_input("Search Concepts & Aliases", placeholder="e.g., 3NF, ACID, BST, BFS, bayes...", key="exp_concept_search")
    diff_filter = f3.selectbox("Difficulty Level", ["All", "Foundational", "Intermediate", "Advanced"], key="exp_diff_filter")
    if f4.button("Reset", key="exp_reset_all", use_container_width=True):
        for k in ("exp_concept_search", "exp_diff_filter", "explorer_subject_name", "explorer_concept_name"):
            st.session_state.pop(k, None)
        st.rerun()

    scoped = (
        all_concepts if sel_subj_filter == "All Subjects"
        else [c for c in all_concepts if c["subject_name"] == sel_subj_filter]
    )
    if diff_filter == "Foundational":
        scoped = [c for c in scoped if c["difficulty_level"] >= 0.72]
    elif diff_filter == "Intermediate":
        scoped = [c for c in scoped if 0.60 <= c["difficulty_level"] < 0.72]
    elif diff_filter == "Advanced":
        scoped = [c for c in scoped if c["difficulty_level"] < 0.60]

    matched_concepts = search_concepts(scoped, concept_q)
    if not matched_concepts:
        if normalize_query(concept_q):
            st.warning(f"No concepts matched '{concept_q}'. Try aliases like `rdbms`, `lifo`, `fifo`, `dag`, or `bcnf`.")
        else:
            st.info("No concepts match the current filter combination.")
        return

    c_labels = [f"{c['concept_name']} ({c['subject_name']})" for c in matched_concepts]
    c_by_label = dict(zip(c_labels, matched_concepts))
    pre_cname = st.session_state.get("explorer_concept_name")
    default_idx = 0
    if pre_cname:
        for i, c in enumerate(matched_concepts):
            if c["concept_name"] == pre_cname:
                default_idx = i
                break

    chosen_label = st.selectbox(
        f"Select Concept to Inspect ({len(matched_concepts)} found)",
        options=c_labels,
        index=default_idx,
        key="exp_selected_concept_box",
    )
    c = c_by_label[chosen_label]
    cid = c["concept_id"]
    c_perf = perf_map.get(cid, {})

    col1, col2 = st.columns([1.65, 1])
    with col1:
        aliases = parse_aliases(c.get("aliases"))
        alias_html = (
            f"<p style='font-size:0.82rem;color:#64748B;'><b>Search Aliases:</b> {esc(', '.join(aliases))}</p>"
            if aliases else ""
        )
        custom_tag = '<span class="badge-neutral">Custom Concept</span>' if int(c.get("is_custom", 0)) == 1 else ""
        st.markdown(
            f"""
            <div class="sr-card">
                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
                    <h3 style="margin:0;color:#172554;">{esc(c['concept_name'])}</h3>
                    <div>{_difficulty_badge(c['difficulty_level'])} {custom_tag}</div>
                </div>
                <p style="font-size:0.83rem;color:#64748B;margin:0.2rem 0 0.6rem 0;">{esc(c['subject_icon'])} {esc(c['subject_name'])} · Est. {int(c['estimated_minutes'])} mins</p>
                <p style="color:#334155;font-size:0.94rem;">{esc(c['description'])}</p>
                {alias_html}
                <hr style="border:none;border-top:1px solid #E2E8F0;margin:0.8rem 0;">
                <h5 style="margin:0 0 0.35rem 0;color:#172554;">Concept Study Guide</h5>
                <p style="font-size:0.93rem;line-height:1.6;color:#1E293B;margin:0;">{esc(c['learning_explanation'])}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        prereqs = engine.dep_engine.get_direct_prerequisites(cid)
        deps = engine.dep_engine.get_dependent_concepts(cid)
        st.write("**Prerequisite Concepts:** " + (", ".join(p["concept_name"] for p in prereqs) if prereqs else "None (Foundational)"))
        st.write("**Related / Dependent Concepts:** " + (", ".join(d["concept_name"] for d in deps) if deps else "Capstone concept"))

    with col2:
        attempts = int(c_perf.get("attempts", 0))
        acc = c_perf.get("historical_accuracy")
        prob = c_perf.get("predicted_probability", 0.70)
        risk = c_perf.get("risk_level", "MEDIUM RISK")
        is_fb = bool(c_perf.get("is_fallback", False))
        badge_cls = "badge-high" if risk == "HIGH RISK" else "badge-medium" if risk == "MEDIUM RISK" else "badge-low"
        acc_str = f"{acc*100:.1f}%" if acc is not None else "No attempts yet"
        pred_label = f"{prob*100:.1f}% (Baseline fallback)" if is_fb else f"{prob*100:.1f}% (RF Model)"
        rec = recs_by_cid.get(cid)
        rev_status = f"{rec['status'].replace('_', ' ').title()} — Due {rec['due_date']}" if rec else "No pending revision"

        st.markdown(
            f"""
            <div class="sr-card">
                <h4 style="margin-top:0;color:#172554;">Performance &amp; Status</h4>
                <p style="margin:0.35rem 0;"><b>Quiz Attempts:</b> {attempts}</p>
                <p style="margin:0.35rem 0;"><b>Previous Performance:</b> {esc(acc_str)}</p>
                <p style="margin:0.35rem 0;"><b>Predicted Future Perf:</b> {esc(pred_label)}</p>
                <p style="margin:0.35rem 0;"><b>Risk Tier:</b> <span class="{badge_cls}">{esc(risk)}</span></p>
                <p style="margin:0.35rem 0 0 0;"><b>Revision Status:</b> {esc(rev_status)}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        a1, a2 = st.columns(2)
        if a1.button("📖 Start Learning", key=f"exp_learn_{cid}", use_container_width=True):
            st.session_state["selected_recovery_concept_id"] = cid
            st.session_state["nav_page"] = "Learning Recovery"
            st.rerun()
        qs = db.get_questions_for_concept(cid)
        if qs:
            if a2.button("📝 Start Quiz", key=f"exp_quiz_{cid}", type="primary", use_container_width=True):
                st.session_state["quiz_subject_id"] = c["subject_id"]
                st.session_state["quiz_concept_id"] = cid
                st.session_state["quiz_stage"] = "setup"
                st.session_state["nav_page"] = "Quiz"
                st.rerun()
        else:
            a2.caption("No questions yet.")

        if st.button("🕸️ View in Dependency Graph", key=f"exp_kg_{cid}", use_container_width=True):
            st.session_state["kg_selected_cid"] = cid
            st.session_state["nav_page"] = "Concept Dependency Graph"
            st.rerun()


def render_quiz_module(user: Dict[str, Any], engine: RevisionEngine) -> None:
    render_page_header(
        "Quiz",
        "Focused examination interface with one question at a time, navigation controls, optional timer, and duplicate-safe scoring.",
        badge_text="ATOMIC PERSISTENCE · SQLITE",
    )

    subjects = db.get_subjects()
    if not subjects:
        render_empty_state("No Subjects Available", "No quiz content is configured yet.")
        return

    stage = st.session_state.get("quiz_stage", "setup")

    # --------------------------------------------------------------
    # STAGE 1: Quiz Introduction & Setup
    # --------------------------------------------------------------
    if stage == "setup":
        subj_by_id = {s["subject_id"]: s for s in subjects}
        subj_ids = [s["subject_id"] for s in subjects]
        default_sid = st.session_state.get("quiz_subject_id", subj_ids[0])
        if default_sid not in subj_ids:
            default_sid = subj_ids[0]

        st.markdown(
            """
            <div class="sr-card">
                <h3 style="margin-top:0;color:#172554;">Configure Your Assessment</h3>
                <p style="color:#64748B;font-size:0.92rem;margin:0;">
                    Choose a subject, target concept (or full subject mix), difficulty filter, and question count.
                    Each submission atomically saves your attempt, updates AI risk predictions, and refreshes your revision plan.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        c1, c2 = st.columns(2)
        selected_sid = c1.selectbox(
            "Subject",
            options=subj_ids,
            index=subj_ids.index(default_sid),
            format_func=lambda sid: f"{subj_by_id[sid]['icon']} {subj_by_id[sid]['subject_name']}",
            key="qsetup_subj",
        )
        concepts = db.get_concepts(subject_id=selected_sid)
        c_options = [0] + [c["concept_id"] for c in concepts]
        c_labels = {0: "All Concepts in Subject (Mixed Quiz)"}
        for c in concepts:
            c_labels[c["concept_id"]] = c["concept_name"]

        pre_cid = st.session_state.get("quiz_concept_id", 0)
        if pre_cid not in c_options:
            pre_cid = 0
        selected_cid = c2.selectbox(
            "Concept Focus",
            options=c_options,
            index=c_options.index(pre_cid),
            format_func=lambda cid: c_labels[cid],
            key="qsetup_concept",
        )

        c3, c4, c5 = st.columns(3)
        diff_opt = c3.selectbox("Difficulty", ["All", "Easy", "Medium", "Hard"], key="qsetup_diff")
        pool: List[Dict[str, Any]] = (
            db.get_questions_for_subject(selected_sid, difficulty=(None if diff_opt == "All" else diff_opt))
            if selected_cid == 0
            else db.get_questions_for_concept(
                selected_cid,
                include_recovery=True,
                difficulty=(None if diff_opt == "All" else diff_opt),
            )
        )
        max_q = max(1, len(pool)) if pool else 1
        q_count = c4.slider(
            "Question Count",
            min_value=1,
            max_value=min(15, max_q),
            value=min(3 if selected_cid != 0 else 5, max_q),
            disabled=(len(pool) == 0),
            key="qsetup_count",
        )
        use_timer = c5.checkbox("Enable Countdown Timer (1 min / question)", value=True, key="qsetup_timer")

        if not pool:
            st.warning("No questions match the selected subject/concept and difficulty filter. Try 'All' difficulty.")
            return

        st.caption(f"Ready to launch: **{min(q_count, len(pool))}** question(s) available from pool of {len(pool)}.")
        if st.button("🚀 Start Quiz", type="primary", use_container_width=True, key="qsetup_start_btn"):
            selected_qs = pool[:q_count]
            session_id = str(uuid.uuid4())
            st.session_state["quiz_session_id"] = session_id
            st.session_state["quiz_subject_id"] = selected_sid
            st.session_state["quiz_concept_id"] = selected_cid if selected_cid != 0 else None
            st.session_state["quiz_questions"] = selected_qs
            st.session_state["quiz_answers"] = {}
            st.session_state["quiz_hints"] = set()
            st.session_state["quiz_idx"] = 0
            st.session_state["quiz_start_time"] = time.time()
            st.session_state["quiz_time_limit_sec"] = (len(selected_qs) * 60) if use_timer else None
            st.session_state["quiz_confirm_submit"] = False
            st.session_state["quiz_submitted_result"] = None
            st.session_state["quiz_stage"] = "in_progress"
            st.rerun()
        return

    # --------------------------------------------------------------
    # STAGE 2: Active Quiz (One Question at a Time)
    # --------------------------------------------------------------
    if stage == "in_progress":
        questions: List[Dict[str, Any]] = st.session_state.get("quiz_questions", [])
        if not questions:
            st.session_state["quiz_stage"] = "setup"
            st.rerun()
            return

        idx = int(st.session_state.get("quiz_idx", 0))
        idx = max(0, min(len(questions) - 1, idx))
        q = questions[idx]
        answers: Dict[int, str] = st.session_state.setdefault("quiz_answers", {})
        hints: set = st.session_state.setdefault("quiz_hints", set())
        session_id = st.session_state.get("quiz_session_id", str(uuid.uuid4()))

        # Progress & Timer header
        elapsed = time.time() - st.session_state.get("quiz_start_time", time.time())
        limit_sec = st.session_state.get("quiz_time_limit_sec")
        answered_n = len(answers)

        h1, h2, h3 = st.columns([2, 1, 1])
        h1.markdown(f"**Question {idx + 1} of {len(questions)}** · Answered: {answered_n}/{len(questions)}")
        h2.markdown(f"Difficulty: `{q['difficulty']}`")
        if limit_sec:
            rem = max(0, int(limit_sec - elapsed))
            mins, secs = divmod(rem, 60)
            h3.markdown(f"⏱️ Remaining: **{mins:02d}:{secs:02d}**")
            if rem == 0:
                st.warning("Timer elapsed! Please review and submit your quiz.")
        else:
            mins, secs = divmod(int(elapsed), 60)
            h3.markdown(f"⏱️ Elapsed: **{mins:02d}:{secs:02d}**")

        st.progress((idx + 1) / len(questions))

        # Question Navigation pills
        nav_cols = st.columns(min(len(questions), 10))
        for q_i in range(len(questions)):
            is_curr = q_i == idx
            is_ans = questions[q_i]["question_id"] in answers
            lbl = f"{q_i + 1}{' ✓' if is_ans else ''}"
            if nav_cols[q_i % len(nav_cols)].button(
                lbl,
                key=f"qnav_{session_id}_{q_i}",
                type=("primary" if is_curr else "secondary"),
                use_container_width=True,
            ):
                st.session_state["quiz_idx"] = q_i
                st.session_state["quiz_confirm_submit"] = False
                st.rerun()

        # Question Card
        st.markdown(
            f"""
            <div class="sr-quiz-box">
                <div style="font-size:0.78rem;font-weight:700;color:#2563EB;text-transform:uppercase;margin-bottom:0.35rem;">
                    Question {idx + 1}
                </div>
                <div style="font-size:1.12rem;font-weight:700;color:#172033;line-height:1.45;">
                    {esc(q['question_text'])}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        opts = {
            "A": f"A. {q['option_a']}",
            "B": f"B. {q['option_b']}",
            "C": f"C. {q['option_c']}",
            "D": f"D. {q['option_d']}",
        }
        opt_keys = list(opts.keys())
        prev_choice = answers.get(q["question_id"])
        radio_idx = opt_keys.index(prev_choice) if prev_choice in opt_keys else None

        chosen = st.radio(
            f"Choose answer for Question {idx + 1}",
            options=opt_keys,
            index=radio_idx,
            format_func=lambda k, o=opts: o[k],
            key=f"qradio_{session_id}_{q['question_id']}",
            label_visibility="collapsed",
        )
        if chosen is not None:
            answers[q["question_id"]] = chosen
            st.markdown(
                f"<span class='badge-neutral'>Selected: Option {esc(chosen)}</span>",
                unsafe_allow_html=True,
            )

        # Hint button
        if st.button("💡 Show Hint", key=f"qhint_{session_id}_{q['question_id']}"):
            hints.add(q["question_id"])
        if q["question_id"] in hints:
            c_info = db.get_concept_by_id(q["concept_id"])
            cname = c_info["concept_name"] if c_info else "this concept"
            st.info(f"**Hint:** Focus on the core definition and edge cases of **{cname}**.")

        st.divider()
        b_prev, b_next, b_sub, b_cancel = st.columns([1, 1, 1.3, 0.9])
        if b_prev.button("← Previous", disabled=(idx == 0), key=f"qprev_{session_id}", use_container_width=True):
            st.session_state["quiz_idx"] = idx - 1
            st.rerun()
        if b_next.button("Next →", disabled=(idx == len(questions) - 1), key=f"qnext_{session_id}", use_container_width=True):
            st.session_state["quiz_idx"] = idx + 1
            st.rerun()
        if b_sub.button("Finish & Review Submit", type="primary", key=f"qfin_{session_id}", use_container_width=True):
            st.session_state["quiz_confirm_submit"] = True
            st.rerun()
        if b_cancel.button("Exit Quiz", key=f"qexit_{session_id}", use_container_width=True):
            st.session_state["quiz_stage"] = "setup"
            st.rerun()

        # Submit Confirmation Step
        if st.session_state.get("quiz_confirm_submit"):
            unanswered = [i + 1 for i, qq in enumerate(questions) if qq["question_id"] not in answers]
            if unanswered:
                st.warning(
                    f"You have **{len(unanswered)}** unanswered question(s) (#{', #'.join(map(str, unanswered))}). "
                    "Please answer all questions before submitting."
                )
            else:
                st.info("All questions answered! Click below to atomically submit and grade your quiz.")
                if st.button("✅ Confirm Final Submission", type="primary", use_container_width=True, key=f"qconfirm_{session_id}"):
                    elapsed_sec = max(1.0, time.time() - st.session_state.get("quiz_start_time", time.time()))
                    per_q_ms = max(1000, int((elapsed_sec * 1000) / len(questions)))

                    attempt_items = []
                    details = []
                    by_concept: Dict[int, Dict[str, Any]] = {}

                    for q_i, qq in enumerate(questions, start=1):
                        sel = answers[qq["question_id"]]
                        is_corr = 1 if sel == qq["correct_option"] else 0
                        hint_used = 1 if qq["question_id"] in hints else 0
                        cid = int(qq["concept_id"])
                        c_meta = db.get_concept_by_id(cid)
                        cname = c_meta["concept_name"] if c_meta else f"Concept #{cid}"

                        attempt_items.append({
                            "concept_id": cid,
                            "question_id": qq["question_id"],
                            "selected_option": sel,
                            "is_correct": is_corr,
                            "attempt_number": 1 if is_corr else 2,
                            "hint_count": hint_used,
                            "response_time_ms": per_q_ms,
                        })
                        details.append({
                            "q_num": q_i,
                            "concept_id": cid,
                            "concept_name": cname,
                            "question": qq["question_text"],
                            "selected": sel,
                            "correct": qq["correct_option"],
                            "is_correct": bool(is_corr),
                            "explanation": qq["explanation"],
                        })
                        bucket = by_concept.setdefault(cid, {"concept_name": cname, "correct": 0, "total": 0})
                        bucket["correct"] += is_corr
                        bucket["total"] += 1

                    inserted_new, sess_rec = db.submit_quiz_session(
                        quiz_session_id=session_id,
                        student_id=user["student_id"],
                        subject_id=st.session_state.get("quiz_subject_id"),
                        concept_id=st.session_state.get("quiz_concept_id"),
                        quiz_type="standard",
                        duration_sec=elapsed_sec,
                        attempt_items=attempt_items,
                    )
                    if inserted_new:
                        updated_eval = engine.evaluate_and_recommend(user["student_id"], persist=True)
                    else:
                        updated_eval = engine.evaluate_and_recommend(user["student_id"], persist=False)

                    # Store immutable submitted result snapshot so reruns never alter score
                    st.session_state["quiz_submitted_result"] = {
                        "session_id": session_id,
                        "inserted_new": inserted_new,
                        "correct": int(sess_rec["correct_count"]),
                        "total": int(sess_rec["total_questions"]),
                        "incorrect": int(sess_rec["total_questions"]) - int(sess_rec["correct_count"]),
                        "pct": float(sess_rec["score_pct"]),
                        "elapsed_sec": float(sess_rec["duration_sec"]),
                        "details": details,
                        "by_concept": by_concept,
                        "concept_preds": {
                            cid: {
                                "prob": updated_eval["concept_performance"][cid]["predicted_probability"],
                                "risk": updated_eval["concept_performance"][cid]["risk_level"],
                            }
                            for cid in by_concept
                            if cid in updated_eval["concept_performance"]
                        },
                    }
                    st.session_state["quiz_stage"] = "results"
                    st.session_state["quiz_confirm_submit"] = False
                    st.rerun()
        return

    # --------------------------------------------------------------
    # STAGE 3: Immutable Results Breakdown
    # --------------------------------------------------------------
    res = st.session_state.get("quiz_submitted_result")
    if not res:
        st.session_state["quiz_stage"] = "setup"
        st.rerun()
        return

    if not res.get("inserted_new", True):
        st.info("Duplicate submission prevented: showing your originally saved quiz result.")

    pct = res["pct"]
    if pct >= 75:
        st.success(f"Great work! Score: **{res['correct']}/{res['total']} ({pct:.1f}%)** completed in {res['elapsed_sec']:.1f}s.")
    elif pct >= 55:
        st.warning(f"Solid attempt! Score: **{res['correct']}/{res['total']} ({pct:.1f}%)** in {res['elapsed_sec']:.1f}s. Review missed items below.")
    else:
        st.error(f"Needs attention. Score: **{res['correct']}/{res['total']} ({pct:.1f}%)** in {res['elapsed_sec']:.1f}s. Recommended: launch Learning Recovery.")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Actual Score", f"{res['correct']}/{res['total']}")
    m2.metric("Correct Answers", res["correct"])
    m3.metric("Incorrect Answers", res["incorrect"])
    m4.metric("Accuracy", f"{pct:.1f}%")

    st.markdown("#### Concept-Wise Performance & Recommended Next Action")
    weakest_cid = None
    weakest_acc = 2.0
    for cid, info in res["by_concept"].items():
        c_acc = info["correct"] / info["total"]
        pred = res["concept_preds"].get(cid, {})
        risk = pred.get("risk", "MEDIUM RISK")
        prob = pred.get("prob", c_acc)
        if c_acc < weakest_acc:
            weakest_acc = c_acc
            weakest_cid = cid
        badge = "badge-high" if risk == "HIGH RISK" else "badge-medium" if risk == "MEDIUM RISK" else "badge-low"
        st.markdown(
            f"<div class='sr-card' style='padding:0.85rem 1.1rem;margin-bottom:0.5rem;'>"
            f"<b>{esc(info['concept_name'])}</b> — {info['correct']}/{info['total']} ({c_acc*100:.0f}%) "
            f"· Updated AI Forecast: <b>{prob*100:.1f}%</b> <span class='{badge}'>{esc(risk)}</span></div>",
            unsafe_allow_html=True,
        )

    st.markdown("#### Question Explanations")
    for d in res["details"]:
        icon = "✅" if d["is_correct"] else "❌"
        with st.expander(f"{icon} Q{d['q_num']} ({d['concept_name']}): {d['question']}"):
            st.write(f"**Your Answer:** `{d['selected']}` | **Correct Answer:** `{d['correct']}`")
            st.write(d["explanation"])

    act1, act2, act3 = st.columns(3)
    if act1.button("Take Another Quiz", type="primary", use_container_width=True, key="qres_new"):
        st.session_state["quiz_stage"] = "setup"
        st.rerun()
    if weakest_cid is not None and act2.button("Open Learning Recovery", use_container_width=True, key="qres_rec"):
        st.session_state["selected_recovery_concept_id"] = weakest_cid
        st.session_state["nav_page"] = "Learning Recovery"
        st.rerun()
    if act3.button("Return to Dashboard", use_container_width=True, key="qres_dash"):
        st.session_state["nav_page"] = "Student Dashboard"
        st.rerun()
