"""
Screen 4: Advanced Student Dashboard for SmartRecall AI.
Every metric, chart, task list, timeline, and progress tracker is dynamically
computed from live SQLite records with date/subject filtering and refresh control.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from components.ui import (
    collect_user_notifications,
    esc,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)
from database import db
from modules.search_utils import search_records
from recommendations.revision_engine import RevisionEngine


def _parse_dt(ts: str) -> datetime:
    try:
        return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return datetime.now(timezone.utc)


def render_student_dashboard(user: Dict[str, Any], engine: RevisionEngine) -> None:
    today_dt = datetime.now(timezone.utc)
    today_str = today_dt.strftime("%A, %d %B %Y")
    first_name = (user.get("full_name") or user.get("username") or "Learner").split()[0]
    notifications = collect_user_notifications(user)

    render_page_header(
        f"Good day, {first_name}!",
        f"{today_str} · {len(notifications)} active learning alert(s) · Personalized mastery overview.",
        badge_text="PREDICT → IDENTIFY → RECOMMEND → REVISE → TEST → IMPROVE",
    )

    # Filter & Refresh toolbar
    subjects = db.get_subjects()
    subj_options = ["All Subjects"] + [s["subject_name"] for s in subjects]
    f1, f2, f3 = st.columns([1.4, 1.4, 0.8])
    date_window = f1.selectbox(
        "Date Range Filter",
        ["All Time", "Last 7 Days", "Last 30 Days", "Last 90 Days"],
        key="dash_date_filter",
    )
    selected_subject = f2.selectbox(
        "Subject Filter",
        subj_options,
        key="dash_subject_filter",
    )
    if f3.button("🔄 Refresh Data", key="dash_refresh_btn", use_container_width=True):
        engine.evaluate_and_recommend(user["student_id"], persist=True)
        st.rerun()

    # Load live SQLite data
    eval_out = engine.evaluate_and_recommend(user["student_id"], persist=False)
    all_attempts = db.get_student_attempts(user["student_id"])
    pending_recs = db.get_recommendations(user["student_id"], statuses=["pending", "in_progress"])
    if not pending_recs and all_attempts:
        eval_out = engine.evaluate_and_recommend(user["student_id"], persist=True)
        pending_recs = db.get_recommendations(user["student_id"], statuses=["pending", "in_progress"])
    revisions_hist = db.get_revision_history(user["student_id"])

    # Apply Date & Subject filters
    cutoff_days = {"Last 7 Days": 7, "Last 30 Days": 30, "Last 90 Days": 90}.get(date_window)
    cutoff_dt = (today_dt - timedelta(days=cutoff_days)) if cutoff_days else None

    attempts = [
        a for a in all_attempts
        if (selected_subject == "All Subjects" or a["subject_name"] == selected_subject)
        and (cutoff_dt is None or _parse_dt(a["attempted_at"]) >= cutoff_dt)
    ]

    all_preds = eval_out["predictions"]
    scoped_preds = [
        p for p in all_preds
        if selected_subject == "All Subjects" or p["subject_name"] == selected_subject
    ]
    studied_preds = [p for p in scoped_preds if p["attempts"] > 0]
    high_risk = [p for p in studied_preds if p["risk_level"] == "HIGH RISK"]
    scoped_recs = [
        r for r in pending_recs
        if selected_subject == "All Subjects" or r["subject_name"] == selected_subject
    ]

    avg_acc = (sum(a["is_correct"] for a in attempts) / len(attempts) * 100.0) if attempts else 0.0
    learning_progress = (len(studied_preds) / len(scoped_preds) * 100.0) if scoped_preds else 0.0

    # 6 Dynamic KPI Cards
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    render_kpi_card(c1, "Concepts Studied", f"{len(studied_preds)} / {len(scoped_preds)}", f"{learning_progress:.0f}% coverage", "#172554")
    render_kpi_card(c2, "Quiz Attempts", f"{len(attempts)}", date_window, "#2563EB")
    render_kpi_card(c3, "Average Accuracy", f"{avg_acc:.1f}%", "Correct answers ratio", "#16A34A" if avg_acc >= 75 else "#F59E0B" if avg_acc >= 55 else "#DC2626")
    render_kpi_card(c4, "High-Risk Concepts", f"{len(high_risk)}", "Predicted prob < 55%", "#DC2626")
    render_kpi_card(c5, "Pending Revisions", f"{len(scoped_recs)}", "Due & upcoming tasks", "#8B5CF6")
    render_kpi_card(c6, "Learning Progress", f"{learning_progress:.0f}%", f"{len(revisions_hist)} revisions done", "#16A34A")

    st.write("")

    if not attempts:
        render_empty_state(
            "No Quiz Activity Found for This Filter",
            "Take your first interactive quiz or adjust the date/subject filters to see analytics, "
            "AI predictions, and personalized revision tasks.",
            action_label="Start a Quiz Now",
            target_page="Quiz",
            key="dash_empty_quiz",
        )
        return

    df_att = pd.DataFrame(attempts)
    df_att["dt"] = pd.to_datetime(df_att["attempted_at"], errors="coerce")
    df_att["date"] = df_att["dt"].dt.date

    # Row 1 Visualizations: Performance over time + Subject-wise performance
    ch1, ch2 = st.columns([1.3, 1])
    with ch1:
        df_sorted = df_att.sort_values("dt").reset_index(drop=True)
        df_sorted["Interaction #"] = df_sorted.index + 1
        df_sorted["Cumulative Accuracy (%)"] = (df_sorted["is_correct"].expanding().mean() * 100.0).round(1)
        fig_time = px.area(
            df_sorted,
            x="Interaction #",
            y="Cumulative Accuracy (%)",
            title="Learning Performance Over Time (Cumulative Accuracy)",
            color_discrete_sequence=["#2563EB"],
        )
        fig_time.update_layout(
            yaxis=dict(range=[0, 105]),
            height=330,
            margin=dict(l=20, r=20, t=48, b=30),
            plot_bgcolor="#F8FAFC",
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_time, use_container_width=True)

    with ch2:
        subj_agg = (
            df_att.groupby("subject_name", as_index=False)
            .agg(accuracy=("is_correct", "mean"), attempts=("attempt_id", "count"))
        )
        subj_agg["Accuracy (%)"] = (subj_agg["accuracy"] * 100.0).round(1)
        fig_subj = px.bar(
            subj_agg,
            x="subject_name",
            y="Accuracy (%)",
            color="subject_name",
            text="Accuracy (%)",
            hover_data=["attempts"],
            title="Subject-Wise Performance",
            color_discrete_sequence=["#172554", "#2563EB", "#8B5CF6", "#16A34A"],
        )
        fig_subj.update_traces(texttemplate="%{text:.0f}%", textposition="outside")
        fig_subj.update_layout(
            showlegend=False,
            yaxis=dict(range=[0, 112]),
            xaxis_title="",
            height=330,
            margin=dict(l=20, r=20, t=48, b=30),
            plot_bgcolor="#F8FAFC",
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_subj, use_container_width=True)

    # Row 2 Visualizations: Correct vs Incorrect + Risk Distribution + Weekly Progress
    ch3, ch4, ch5 = st.columns(3)
    with ch3:
        corr_cnt = int(df_att["is_correct"].sum())
        inc_cnt = int(len(df_att) - corr_cnt)
        fig_pie = go.Figure(
            data=[
                go.Pie(
                    labels=["Correct", "Incorrect"],
                    values=[corr_cnt, inc_cnt],
                    hole=0.58,
                    marker_colors=["#16A34A", "#DC2626"],
                    textinfo="label+percent",
                )
            ]
        )
        fig_pie.update_layout(
            title="Correct vs. Incorrect Answers",
            showlegend=False,
            height=290,
            margin=dict(l=15, r=15, t=46, b=15),
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_pie, use_container_width=True)

    with ch4:
        risk_counts = {"LOW RISK": 0, "MEDIUM RISK": 0, "HIGH RISK": 0}
        for p in studied_preds:
            risk_counts[p["risk_level"]] = risk_counts.get(p["risk_level"], 0) + 1
        fig_risk = px.bar(
            x=list(risk_counts.keys()),
            y=list(risk_counts.values()),
            color=list(risk_counts.keys()),
            color_discrete_map={"LOW RISK": "#16A34A", "MEDIUM RISK": "#F59E0B", "HIGH RISK": "#DC2626"},
            title="Studied Concept Risk Distribution",
            labels={"x": "", "y": "Concepts"},
        )
        fig_risk.update_layout(
            showlegend=False,
            height=290,
            margin=dict(l=15, r=15, t=46, b=20),
            plot_bgcolor="#F8FAFC",
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_risk, use_container_width=True)

    with ch5:
        df_week = df_att.dropna(subset=["dt"]).copy()
        if not df_week.empty:
            df_week["week_start"] = df_week["dt"].dt.to_period("W").apply(lambda p: p.start_time.strftime("%b %d"))
            wk_agg = df_week.groupby("week_start", as_index=False).agg(attempts=("attempt_id", "count"))
            fig_wk = px.bar(
                wk_agg,
                x="week_start",
                y="attempts",
                title="Weekly Learning Progress (Attempts)",
                labels={"week_start": "Week Of", "attempts": "Attempts"},
                color_discrete_sequence=["#8B5CF6"],
            )
            fig_wk.update_layout(
                height=290,
                margin=dict(l=15, r=15, t=46, b=20),
                plot_bgcolor="#F8FAFC",
                paper_bgcolor="#FFFFFF",
            )
            st.plotly_chart(fig_wk, use_container_width=True)

    # Row 3: Today's Tasks & Recommended Concepts
    col_tasks, col_recs = st.columns(2)
    with col_tasks:
        st.markdown('<div class="sr-card"><h4 style="margin-top:0;color:#172554;">✅ Today\'s Learning Tasks</h4>', unsafe_allow_html=True)
        today_iso = today_dt.date().isoformat()
        due_tasks = [r for r in scoped_recs if r["due_date"] <= today_iso]
        if not due_tasks:
            st.caption("No revisions due today! Explore a new concept or practice a quiz to keep momentum.")
        else:
            for r in due_tasks[:5]:
                b_cls = "badge-high" if r["priority"] == "HIGH" else "badge-medium" if r["priority"] == "MEDIUM" else "badge-low"
                status_tag = "Overdue" if r["due_date"] < today_iso else "Due Today"
                st.markdown(
                    f"<div style='padding:0.45rem 0;border-bottom:1px solid #F1F5F9;'>"
                    f"<span class='{b_cls}'>{esc(r['priority'])}</span> "
                    f"<b>{esc(r['concept_name'])}</b> <span style='color:#64748B;font-size:0.82rem;'>({esc(status_tag)})</span><br>"
                    f"<span style='font-size:0.83rem;color:#475569;'>{esc(r['recommended_action'])}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        st.markdown("</div>", unsafe_allow_html=True)
        if st.button("Open Revision Planner →", key="dash_open_rev", use_container_width=True):
            st.session_state["nav_page"] = "Revision Planner"
            st.rerun()

    with col_recs:
        st.markdown('<div class="sr-card"><h4 style="margin-top:0;color:#172554;">🧭 Recommended Concepts & Recovery</h4>', unsafe_allow_html=True)
        if high_risk:
            top_hr = sorted(high_risk, key=lambda x: x["predicted_probability"])[0]
            st.warning(
                f"**Priority Recovery:** {top_hr['concept_name']} ({top_hr['subject_name']}) — "
                f"Predicted next accuracy: **{top_hr['predicted_probability']*100:.1f}%**"
            )
            if st.button(f"Recover {top_hr['concept_name']}", key="dash_rec_top_hr", type="primary"):
                st.session_state["selected_recovery_concept_id"] = top_hr["concept_id"]
                st.session_state["nav_page"] = "Learning Recovery"
                st.rerun()
        suggestions = [
            s for s in eval_out["next_study_suggestions"]
            if selected_subject == "All Subjects" or s["subject_name"] == selected_subject
        ]
        if suggestions:
            for s in suggestions[:4]:
                st.markdown(f"- **{s['concept_name']}** (*{s['subject_name']}*) — {s['reason']}")
        elif not high_risk:
            st.caption("All concepts in this scope have been started. Review your predictions for mastery checks.")
        st.markdown("</div>", unsafe_allow_html=True)

    # Row 4: Activity Timeline + Post-Revision Tracker
    col_tl, col_imp = st.columns([1.2, 1])
    with col_tl:
        st.markdown('<div class="sr-card"><h4 style="margin-top:0;color:#172554;">🕒 Learning Activity Timeline</h4>', unsafe_allow_html=True)
        events = []
        for a in attempts[-6:]:
            events.append((a["attempted_at"], "Quiz", f"{'✅' if a['is_correct'] else '❌'} {a['concept_name']} ({a['quiz_type']})"))
        for rh in revisions_hist[:6]:
            events.append((rh["completed_at"], "Revision", f"📘 Completed {rh['activity_type'].replace('_', ' ')} on {rh['concept_name']}"))
        events.sort(key=lambda x: x[0], reverse=True)
        for ts, kind, desc in events[:7]:
            st.markdown(
                f"<div style='font-size:0.85rem;padding:0.3rem 0;border-bottom:1px solid #F1F5F9;'>"
                f"<span style='color:#64748B;'>{esc(ts)}</span> · <b>{esc(kind)}:</b> {esc(desc)}</div>",
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    with col_imp:
        st.markdown('<div class="sr-card"><h4 style="margin-top:0;color:#172554;">📈 Post-Revision Improvement</h4>', unsafe_allow_html=True)
        imp_rows = engine.calculate_improvement_tracker(user["student_id"])
        if not imp_rows:
            st.caption("Complete a revision or recovery mini-quiz to track measured pre- vs. post-revision accuracy.")
        else:
            for row in imp_rows[:5]:
                pre_s = f"{row['pre_accuracy']*100:.0f}%" if row["pre_accuracy"] is not None else "—"
                post_s = f"{row['post_accuracy']*100:.0f}%" if row["post_accuracy"] is not None else "Pending quiz"
                delta = row["improvement_delta"]
                delta_s = f" ({delta*100:+.0f}%)" if delta is not None else ""
                st.markdown(f"- **{row['concept_name']}**: {pre_s} → {post_s}{delta_s}")
        st.markdown("</div>", unsafe_allow_html=True)

    # Row 5: Searchable Recent Quiz Attempts table
    st.markdown("#### Recent Quiz Attempts")
    qs_col, qc_col = st.columns([3, 1])
    hist_search = qs_col.text_input("Search quiz history (concept, subject, or mode)", key="dash_hist_search")
    if qc_col.button("Clear Search", key="dash_hist_clear", use_container_width=True):
        st.session_state.pop("dash_hist_search", None)
        st.rerun()

    filtered_hist = search_records(attempts[::-1], hist_search, ["concept_name", "subject_name", "quiz_type"])
    if not filtered_hist:
        st.info("No quiz attempts match your search query.")
    else:
        recent_df = pd.DataFrame(filtered_hist[:25])[
            ["attempted_at", "subject_name", "concept_name", "quiz_type", "is_correct", "response_time_ms"]
        ].rename(
            columns={
                "attempted_at": "Timestamp (UTC)",
                "subject_name": "Subject",
                "concept_name": "Concept",
                "quiz_type": "Mode",
                "is_correct": "Result",
                "response_time_ms": "Response Time (ms)",
            }
        )
        recent_df["Result"] = recent_df["Result"].map({1: "✅ Correct", 0: "❌ Incorrect"})
        st.dataframe(recent_df, use_container_width=True, hide_index=True)
