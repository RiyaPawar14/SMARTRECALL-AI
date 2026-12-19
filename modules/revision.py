"""
Screen 8: Smart Revision Planner.
Provides Calendar/Schedule view, Overdue, Upcoming, and Completed tabs,
search & priority filters, and full SQLite actions: Start Revision,
Mark Complete, Reschedule, View Concept, and Attempt Follow-Up Quiz.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from components.ui import esc, render_empty_state, render_kpi_card, render_page_header
from database import db
from modules.search_utils import search_records
from recommendations.revision_engine import RevisionEngine


def _render_revision_card(
    rec: Dict[str, Any],
    user: Dict[str, Any],
    perf_map: Dict[int, Dict[str, Any]],
    engine: RevisionEngine,
    today_iso: str,
    prefix: str,
) -> None:
    prio = rec["priority"]
    badge = "badge-high" if prio == "HIGH" else "badge-medium" if prio == "MEDIUM" else "badge-low"
    status_label = rec["status"].replace("_", " ").title()
    is_overdue = rec["due_date"] < today_iso and rec["status"] != "completed"
    due_color = "#DC2626" if is_overdue else "#475569"
    due_tag = "OVERDUE · " if is_overdue else ""
    prereq_html = (
        f"<p style='color:#DC2626;font-size:0.86rem;margin:0.3rem 0;'>"
        f"⚠️ <b>Weak Prerequisite:</b> Review <b>{esc(rec['prerequisite_name'])}</b> first.</p>"
        if rec.get("prerequisite_name") else ""
    )

    st.markdown(
        f"""
        <div class="sr-card" style="border-left:4px solid {'#DC2626' if is_overdue else '#2563EB' if prio == 'MEDIUM' else '#16A34A' if prio == 'LOW' else '#DC2626'};">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
                <div>
                    <h4 style="margin:0;color:#172554;">{esc(rec['concept_name'])}
                        <span style="font-weight:500;color:#64748B;font-size:0.88rem;">· {esc(rec['subject_name'])}</span>
                    </h4>
                </div>
                <div style="display:flex;align-items:center;gap:8px;">
                    <span class="{badge}">{esc(prio)} PRIORITY</span>
                    <span class="badge-neutral">{esc(status_label)}</span>
                    <span style="font-size:0.8rem;font-weight:700;color:{due_color};">{due_tag}Due: {esc(rec['due_date'])}</span>
                </div>
            </div>
            <p style="margin:0.48rem 0 0.2rem 0;font-size:0.9rem;color:#334155;"><b>Reason:</b> {esc(rec['reason'])}</p>
            {prereq_html}
            <p style="margin:0.2rem 0 0 0;font-size:0.9rem;color:#2563EB;"><b>Recommended Activity:</b> {esc(rec['recommended_action'])}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    rid = rec["recommendation_id"]
    b1, b2, b3, b4, b5 = st.columns([1.05, 1.05, 1.25, 0.95, 1.2])

    if rec["status"] == "pending":
        if b1.button("▶ Start Revision", key=f"{prefix}_start_{rid}", use_container_width=True):
            db.start_recommendation(user["student_id"], rid)
            st.toast(f"Started revision for {rec['concept_name']}.")
            st.rerun()
    else:
        b1.button("In Progress", key=f"{prefix}_inprog_{rid}", disabled=True, use_container_width=True)

    if b2.button("✅ Mark Complete", key=f"{prefix}_done_{rid}", use_container_width=True):
        pre_acc = perf_map.get(rec["concept_id"], {}).get("historical_accuracy")
        db.mark_recommendation_completed(
            student_id=user["student_id"],
            recommendation_id=rid,
            activity_type=rec["recommendation_type"],
            notes=f"Completed planned revision: {rec['recommended_action']}",
            pre_accuracy=pre_acc,
        )
        engine.evaluate_and_recommend(user["student_id"], persist=True)
        st.success(f"Completed revision for '{rec['concept_name']}'!")
        st.rerun()

    with b3.popover("📅 Reschedule", use_container_width=True):
        try:
            curr_due = date.fromisoformat(rec["due_date"])
        except ValueError:
            curr_due = datetime.now(timezone.utc).date()
        new_date = st.date_input(
            "New Due Date",
            value=max(curr_due, datetime.now(timezone.utc).date()),
            key=f"{prefix}_dt_{rid}",
        )
        if st.button("Save Date", key=f"{prefix}_savedt_{rid}", type="primary"):
            db.reschedule_recommendation(user["student_id"], rid, new_date.isoformat())
            st.success(f"Rescheduled to {new_date.isoformat()}.")
            st.rerun()

    if b4.button("📖 View Concept", key=f"{prefix}_view_{rid}", use_container_width=True):
        st.session_state["explorer_subject_name"] = rec["subject_name"]
        st.session_state["explorer_concept_name"] = rec["concept_name"]
        st.session_state["nav_page"] = "Subject & Concept Explorer"
        st.rerun()

    target_cid = rec.get("prerequisite_concept_id") or rec["concept_id"]
    if b5.button("🎯 Follow-Up Quiz", key=f"{prefix}_quiz_{rid}", type="primary", use_container_width=True):
        st.session_state["selected_recovery_concept_id"] = target_cid
        st.session_state["nav_page"] = "Learning Recovery"
        st.rerun()


def render_revision_planner(user: Dict[str, Any], engine: RevisionEngine) -> None:
    render_page_header(
        "Revision Planner",
        "Manage upcoming, overdue, and completed revisions dynamically prioritized by AI risk and prerequisites.",
        badge_text="SPACED & RISK-DRIVEN SCHEDULE",
    )

    today = datetime.now(timezone.utc).date()
    today_iso = today.isoformat()

    pending_all = db.get_recommendations(user["student_id"], statuses=["pending", "in_progress"])
    if not pending_all:
        attempts = db.get_student_attempts(user["student_id"])
        if attempts:
            engine.evaluate_and_recommend(user["student_id"], persist=True)
            pending_all = db.get_recommendations(user["student_id"], statuses=["pending", "in_progress"])

    completed_hist = db.get_revision_history(user["student_id"])
    perf_out = engine.evaluate_and_recommend(user["student_id"], persist=False)
    perf_map = perf_out["concept_performance"]

    overdue = [r for r in pending_all if r["due_date"] < today_iso]
    upcoming = [r for r in pending_all if r["due_date"] >= today_iso]

    k1, k2, k3, k4 = st.columns(4)
    render_kpi_card(k1, "Upcoming Revisions", str(len(upcoming)), "Due today or later", "#2563EB")
    render_kpi_card(k2, "Overdue Revisions", str(len(overdue)), "Needs immediate focus", "#DC2626")
    render_kpi_card(k3, "In Progress", str(sum(1 for r in pending_all if r["status"] == "in_progress")), "Active sessions", "#8B5CF6")
    render_kpi_card(k4, "Completed Revisions", str(len(completed_hist)), "Logged in SQLite", "#16A34A")

    st.write("")

    # Controls: Refresh, Search, Priority filter
    c1, c2, c3, c4 = st.columns([1.25, 1.5, 1.0, 0.7])
    if c1.button("🔄 Recalculate Plan", type="primary", key="rev_recalc_btn", use_container_width=True):
        engine.evaluate_and_recommend(user["student_id"], persist=True)
        st.success("Revision plan refreshed from latest quiz & revision history!")
        st.rerun()
    search_q = c2.text_input("Search revisions", placeholder="Concept, subject, or reason...", key="rev_search")
    prio_filter = c3.selectbox("Priority", ["All", "HIGH", "MEDIUM", "LOW"], key="rev_prio_filter")
    if c4.button("Clear", key="rev_clear_btn", use_container_width=True):
        st.session_state.pop("rev_search", None)
        st.session_state.pop("rev_prio_filter", None)
        st.rerun()

    def _filter(items: List[Dict[str, Any]], keys: List[str]) -> List[Dict[str, Any]]:
        out = search_records(items, search_q, keys)
        if prio_filter != "All" and items and "priority" in items[0]:
            out = [r for r in out if r.get("priority") == prio_filter]
        return out

    tab_cal, tab_up, tab_ov, tab_done = st.tabs([
        "📅 Calendar View",
        f"⏳ Upcoming ({len(upcoming)})",
        f"⚠️ Overdue ({len(overdue)})",
        f"✅ Completed ({len(completed_hist)})",
    ])

    with tab_cal:
        st.caption("7-day rolling schedule grouped by due date (plus overdue items).")
        if not pending_all:
            render_empty_state(
                "Your Revision Calendar Is Clear",
                "Complete a quiz so SmartRecall AI can schedule personalized revisions.",
                action_label="Take a Quiz",
                target_page="Quiz",
                key="rev_cal_empty",
            )
        else:
            date_cols = st.columns(7)
            for offset in range(7):
                day_d = today + timedelta(days=offset)
                day_iso = day_d.isoformat()
                day_tasks = [r for r in pending_all if r["due_date"] == day_iso]
                day_label = "Today" if offset == 0 else day_d.strftime("%a %d")
                with date_cols[offset]:
                    st.markdown(
                        f"<div class='sr-card' style='padding:0.65rem;min-height:130px;border-top:3px solid {'#2563EB' if offset == 0 else '#CBD5E1'};'>"
                        f"<div style='font-size:0.78rem;font-weight:800;color:#172554;margin-bottom:0.35rem;'>{esc(day_label)}</div>",
                        unsafe_allow_html=True,
                    )
                    if not day_tasks:
                        st.caption("—")
                    else:
                        for t in day_tasks[:3]:
                            color = "#DC2626" if t["priority"] == "HIGH" else "#B45309" if t["priority"] == "MEDIUM" else "#16A34A"
                            st.markdown(
                                f"<div style='font-size:0.74rem;padding:3px 5px;background:#F8FAFC;border-left:3px solid {color};margin-bottom:4px;border-radius:4px;'>"
                                f"<b>{esc(t['concept_name'])}</b></div>",
                                unsafe_allow_html=True,
                            )
                        if len(day_tasks) > 3:
                            st.caption(f"+{len(day_tasks)-3} more")
                    st.markdown("</div>", unsafe_allow_html=True)

            # Full flat schedule table
            sched_df = pd.DataFrame(_filter(pending_all, ["concept_name", "subject_name", "reason"]))
            if not sched_df.empty:
                st.dataframe(
                    sched_df[["due_date", "priority", "status", "subject_name", "concept_name", "recommended_action"]].rename(
                        columns={
                            "due_date": "Scheduled Date",
                            "priority": "Priority",
                            "status": "Status",
                            "subject_name": "Subject",
                            "concept_name": "Concept",
                            "recommended_action": "Recommended Activity",
                        }
                    ),
                    use_container_width=True,
                    hide_index=True,
                )

    with tab_up:
        up_filt = _filter(upcoming, ["concept_name", "subject_name", "reason"])
        if not up_filt:
            render_empty_state("No Upcoming Revisions", "No upcoming tasks match your filter.")
        else:
            for rec in up_filt:
                _render_revision_card(rec, user, perf_map, engine, today_iso, "up")

    with tab_ov:
        ov_filt = _filter(overdue, ["concept_name", "subject_name", "reason"])
        if not ov_filt:
            st.success("Great job — you have zero overdue revision tasks!")
        else:
            for rec in ov_filt:
                _render_revision_card(rec, user, perf_map, engine, today_iso, "ov")

    with tab_done:
        done_filt = search_records(completed_hist, search_q, ["concept_name", "subject_name", "notes", "activity_type"])
        if not done_filt:
            render_empty_state("No Completed Revisions Logged", "Complete a task or recovery quiz to see your revision history.")
        else:
            df_hist = pd.DataFrame(done_filt)[
                ["completed_at", "subject_name", "concept_name", "activity_type", "pre_accuracy", "post_accuracy", "notes"]
            ]
            df_hist["pre_accuracy"] = df_hist["pre_accuracy"].apply(lambda v: f"{v*100:.1f}%" if pd.notna(v) else "—")
            df_hist["post_accuracy"] = df_hist["post_accuracy"].apply(lambda v: f"{v*100:.1f}%" if pd.notna(v) else "—")
            df_hist.columns = ["Completed At (UTC)", "Subject", "Concept", "Activity", "Pre-Accuracy", "Post-Accuracy", "Notes"]
            st.dataframe(df_hist, use_container_width=True, hide_index=True)
