"""
Screen 9: Learning Recovery Center.
Structured 7-step targeted recovery strictly scoped to the selected concept:
1. Why it needs attention, 2. Previous performance, 3. Related prerequisites,
4. Recommended revision activity, 5. Educational explanation, 6. Scoped practice
questions, 7. Atomic duplicate-safe follow-up quiz with post-revision tracking.
"""
from __future__ import annotations

import time
import uuid
from typing import Any, Dict

import pandas as pd
import streamlit as st

from components.ui import esc, render_empty_state, render_kpi_card, render_page_header
from database import db
from recommendations.revision_engine import RevisionEngine


def render_learning_recovery(user: Dict[str, Any], engine: RevisionEngine) -> None:
    render_page_header(
        "Learning Recovery Center",
        "Targeted remediation for weak concepts: diagnose root prerequisites, review notes, practice, and retest.",
        badge_text="CLOSED-LOOP CONCEPT RECOVERY",
    )

    eval_out = engine.evaluate_and_recommend(user["student_id"], persist=False)
    perf_map = eval_out["concept_performance"]
    all_concepts = db.get_concepts()
    if not all_concepts:
        render_empty_state("No Concepts Found", "No curriculum concepts are available.")
        return
    c_by_id = {c["concept_id"]: c for c in all_concepts}

    weak_concepts = [
        p for p in eval_out["predictions"]
        if p["attempts"] > 0 and (p["risk_level"] in ("HIGH RISK", "MEDIUM RISK") or (p["historical_accuracy"] or 1.0) < 0.75)
    ]
    weak_concepts.sort(key=lambda x: x["predicted_probability"])

    if weak_concepts:
        st.warning(f"Detected **{len(weak_concepts)}** concept(s) needing recovery or reinforcement.")
    else:
        st.success("All attempted concepts look healthy! Pick any concept below to review notes or take a practice check.")

    weak_ids = [w["concept_id"] for w in weak_concepts]
    ordered_ids = weak_ids + [c["concept_id"] for c in all_concepts if c["concept_id"] not in weak_ids]

    preselected = st.session_state.get("selected_recovery_concept_id", ordered_ids[0])
    if preselected not in ordered_ids:
        preselected = ordered_ids[0]

    def _fmt(cid: int) -> str:
        p = perf_map.get(cid, {})
        c = c_by_id[cid]
        if p.get("attempts", 0) > 0:
            return f"{c['concept_name']} ({c['subject_name']}) — {p['risk_level']} | Pred: {p['predicted_probability']*100:.0f}%"
        return f"{c['concept_name']} ({c['subject_name']}) — Not yet attempted"

    selected_cid = st.selectbox(
        "Select Concept for Learning Recovery",
        ordered_ids,
        index=ordered_ids.index(preselected),
        format_func=_fmt,
        key="recovery_concept_select",
    )
    st.session_state["selected_recovery_concept_id"] = selected_cid
    concept = c_by_id[selected_cid]
    c_perf = perf_map.get(selected_cid, {})

    # 1. Why it needs attention & 2. Previous performance
    attempts_n = int(c_perf.get("attempts", 0))
    hist_acc = c_perf.get("historical_accuracy")
    pred_prob = c_perf.get("predicted_probability", 0.70)
    risk = c_perf.get("risk_level", "MEDIUM RISK")
    matching_recs = [
        r for r in db.get_recommendations(user["student_id"], statuses=["pending", "in_progress"])
        if r["concept_id"] == selected_cid
    ]
    active_rec = matching_recs[0] if matching_recs else None

    reason_text = (
        active_rec["reason"]
        if active_rec
        else (
            f"Predicted correctness is {pred_prob*100:.1f}% ({risk})."
            if attempts_n > 0
            else "No attempts recorded yet — starting here builds your baseline profile."
        )
    )
    action_text = (
        active_rec["recommended_action"]
        if active_rec
        else f"Read the recovery explanation for {concept['concept_name']}, solve the practice items, and complete the follow-up quiz."
    )

    k1, k2, k3, k4 = st.columns(4)
    render_kpi_card(k1, "Previous Accuracy", f"{hist_acc*100:.1f}%" if hist_acc is not None else "No data", f"{attempts_n} attempts", "#2563EB")
    render_kpi_card(k2, "Predicted Next Score", f"{pred_prob*100:.1f}%", c_perf.get("confidence_label", "Baseline"), "#8B5CF6")
    render_kpi_card(k3, "Risk Classification", risk, "Target ≥ 75% (Low Risk)", "#DC2626" if risk == "HIGH RISK" else "#F59E0B" if risk == "MEDIUM RISK" else "#16A34A")
    render_kpi_card(k4, "Est. Recovery Time", f"{int(concept['estimated_minutes'])} mins", "Focused review", "#172554")

    st.markdown(
        f"""
        <div class="sr-card">
            <h4 style="margin-top:0;color:#172554;">1. Why {esc(concept['concept_name'])} Needs Attention</h4>
            <p style="margin:0 0 0.45rem 0;color:#334155;">{esc(reason_text)}</p>
            <p style="margin:0;color:#2563EB;font-size:0.92rem;"><b>Recommended Revision Activity:</b> {esc(action_text)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 3. Related prerequisite concepts
    weak_prereqs = engine.dep_engine.find_weak_prerequisites(selected_cid, perf_map)
    direct_prereqs = engine.dep_engine.get_direct_prerequisites(selected_cid)
    if weak_prereqs:
        st.error(
            "**Prerequisite Root-Cause Detected:** Foundational gap(s) linked to this concept: "
            + ", ".join(f"**{wp['concept_name']}** ({wp['reason']})" for wp in weak_prereqs)
        )
        wp0 = weak_prereqs[0]
        if st.button(f"← Recover Prerequisite '{wp0['concept_name']}' First", key=f"rec_jump_wp_{selected_cid}"):
            st.session_state["selected_recovery_concept_id"] = wp0["concept_id"]
            st.rerun()
    elif direct_prereqs:
        st.caption("**Prerequisites:** " + ", ".join(p["concept_name"] for p in direct_prereqs) + " (all healthy)")

    # 5. Educational Explanation
    st.markdown(
        f"""
        <div class="sr-card">
            <h4 style="margin-top:0;color:#172554;">📖 Educational Explanation — {esc(concept['concept_name'])}</h4>
            <p style="color:#64748B;font-size:0.88rem;"><i>{esc(concept['description'])}</i></p>
            <p style="font-size:0.96rem;line-height:1.65;color:#1E293B;margin-bottom:0;">{esc(concept['learning_explanation'])}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Strictly concept-scoped questions
    recovery_qs = db.get_questions_for_concept(selected_cid, only_recovery=True)
    standard_qs = db.get_questions_for_concept(selected_cid, include_recovery=False)
    practice_pool = recovery_qs if recovery_qs else standard_qs
    followup_pool = (recovery_qs + standard_qs)[:3]

    tab_prac, tab_fq, tab_imp = st.tabs([
        f"🧩 Practice Questions ({len(practice_pool)})",
        f"🎯 Follow-Up Quiz ({len(followup_pool)})",
        "📈 Improvement History",
    ])

    with tab_prac:
        if not practice_pool:
            st.info(f"No practice questions configured specifically for {concept['concept_name']} yet.")
        else:
            st.caption(f"Practice items strictly scoped to **{concept['concept_name']}** with instant feedback.")
            for idx, q in enumerate(practice_pool, start=1):
                st.markdown(f"**Practice Q{idx}. {q['question_text']}** `[{q['difficulty']}]`")
                opts = {"A": q["option_a"], "B": q["option_b"], "C": q["option_c"], "D": q["option_d"]}
                pick = st.radio(
                    f"Practice answer {idx}",
                    list(opts.keys()),
                    format_func=lambda k, o=opts: f"{k}. {o[k]}",
                    key=f"rec_prac_{selected_cid}_{q['question_id']}",
                    label_visibility="collapsed",
                )
                if st.button(f"Check Answer {idx}", key=f"rec_chk_{selected_cid}_{q['question_id']}"):
                    if pick == q["correct_option"]:
                        st.success(f"✅ Correct! {q['explanation']}")
                    else:
                        st.error(f"❌ Incorrect. Correct answer is **{q['correct_option']}**. {q['explanation']}")
                st.divider()

    with tab_fq:
        if not followup_pool:
            st.info(f"No follow-up quiz questions available for {concept['concept_name']} yet.")
        else:
            rec_key = f"rec_quiz_{selected_cid}"
            if st.session_state.get("active_rec_key") != rec_key:
                st.session_state["active_rec_key"] = rec_key
                st.session_state["rec_session_id"] = str(uuid.uuid4())
                st.session_state["rec_start_time"] = time.time()
                st.session_state["rec_submitted_result"] = None

            rec_sess_id = st.session_state["rec_session_id"]
            st.caption(
                f"Submitting this **{concept['concept_name']}** follow-up quiz logs the revision, saves results atomically, "
                "updates concept performance, and recalculates recommendations."
            )

            rec_answers: Dict[int, str] = {}
            for idx, q in enumerate(followup_pool, start=1):
                st.markdown(f"**Q{idx}. {q['question_text']}**")
                opts = {"A": q["option_a"], "B": q["option_b"], "C": q["option_c"], "D": q["option_d"]}
                rec_answers[q["question_id"]] = st.radio(
                    f"Follow-up {idx}",
                    list(opts.keys()),
                    format_func=lambda k, o=opts: f"{k}. {o[k]}",
                    key=f"rec_fq_{rec_sess_id}_{q['question_id']}",
                    label_visibility="collapsed",
                )
                st.write("")

            if st.button("Submit Follow-Up Recovery Quiz", type="primary", use_container_width=True, key=f"rec_sub_{rec_sess_id}"):
                pre_acc = c_perf.get("historical_accuracy")
                elapsed_sec = max(1.0, time.time() - st.session_state.get("rec_start_time", time.time()))
                per_q_ms = max(1000, int((elapsed_sec * 1000) / len(followup_pool)))

                attempt_items = []
                for q in followup_pool:
                    sel = rec_answers[q["question_id"]]
                    is_c = 1 if sel == q["correct_option"] else 0
                    attempt_items.append({
                        "concept_id": selected_cid,
                        "question_id": q["question_id"],
                        "selected_option": sel,
                        "is_correct": is_c,
                        "attempt_number": 1,
                        "hint_count": 0,
                        "response_time_ms": per_q_ms,
                    })

                inserted_new, sess_rec = db.submit_quiz_session(
                    quiz_session_id=rec_sess_id,
                    student_id=user["student_id"],
                    subject_id=concept["subject_id"],
                    concept_id=selected_cid,
                    quiz_type="recovery",
                    duration_sec=elapsed_sec,
                    attempt_items=attempt_items,
                )
                post_acc = float(sess_rec["correct_count"]) / float(sess_rec["total_questions"])
                if inserted_new:
                    rec_id = active_rec["recommendation_id"] if active_rec else None
                    db.log_revision_activity(
                        student_id=user["student_id"],
                        concept_id=selected_cid,
                        activity_type="follow_up_quiz",
                        notes=f"Recovery mini-quiz: {sess_rec['correct_count']}/{sess_rec['total_questions']} ({post_acc*100:.0f}%)",
                        pre_accuracy=pre_acc,
                        post_accuracy=post_acc,
                        recommendation_id=rec_id,
                    )
                    new_eval = engine.evaluate_and_recommend(user["student_id"], persist=True)
                else:
                    new_eval = engine.evaluate_and_recommend(user["student_id"], persist=False)

                new_pred = new_eval["concept_performance"][selected_cid]
                st.session_state["rec_submitted_result"] = {
                    "concept_id": selected_cid,
                    "inserted_new": inserted_new,
                    "correct": int(sess_rec["correct_count"]),
                    "total": int(sess_rec["total_questions"]),
                    "pct": post_acc * 100.0,
                    "pre_acc": pre_acc,
                    "new_prob": new_pred["predicted_probability"],
                    "new_risk": new_pred["risk_level"],
                }

            res = st.session_state.get("rec_submitted_result")
            if res and res.get("concept_id") == selected_cid:
                pre_txt = f"{res['pre_acc']*100:.1f}%" if res["pre_acc"] is not None else "N/A"
                st.success(
                    f"Recovery Quiz Saved: **{res['correct']}/{res['total']} ({res['pct']:.1f}%)** "
                    f"(Pre-accuracy: {pre_txt}) → Updated AI Forecast: **{res['new_prob']*100:.1f}% ({res['new_risk']})**."
                )
                if st.button("Start Fresh Follow-Up Attempt", key=f"rec_reset_{selected_cid}"):
                    st.session_state.pop("active_rec_key", None)
                    st.session_state.pop("rec_submitted_result", None)
                    st.rerun()

    with tab_imp:
        imp_rows = engine.calculate_improvement_tracker(user["student_id"])
        if not imp_rows:
            st.info("Complete a recovery quiz or mark a revision complete to track pre- vs. post-revision gains.")
        else:
            df_imp = pd.DataFrame(imp_rows)
            df_imp["Pre-Revision Acc"] = df_imp["pre_accuracy"].apply(lambda v: f"{v*100:.1f}%" if pd.notna(v) else "—")
            df_imp["Post-Revision Acc"] = df_imp["post_accuracy"].apply(lambda v: f"{v*100:.1f}%" if pd.notna(v) else "—")
            df_imp["Net Improvement"] = df_imp["improvement_delta"].apply(lambda v: f"{v*100:+.1f}%" if pd.notna(v) else "Pending")
            st.dataframe(
                df_imp[["subject_name", "concept_name", "revisions_completed", "Pre-Revision Acc", "Post-Revision Acc", "Net Improvement"]].rename(
                    columns={"subject_name": "Subject", "concept_name": "Concept", "revisions_completed": "Revisions"}
                ),
                use_container_width=True,
                hide_index=True,
            )
