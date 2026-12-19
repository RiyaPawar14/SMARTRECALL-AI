"""
Reusable SaaS UI components for SmartRecall AI:
sanitized HTML helpers, top navigation bar, breadcrumbs, notification panel,
user profile menu, KPI cards, empty states, and dynamic theme styling.
"""
from __future__ import annotations

import html
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import streamlit as st

from database import db


def esc(value: Any) -> str:
    """Escape dynamic text before inserting into HTML fragments."""
    return html.escape(str(value if value is not None else ""))


def apply_user_theme_css(theme: str = "light") -> None:
    """Apply subtle theme overrides while preserving explicit high-contrast colors."""
    if theme == "slate":
        st.markdown(
            """
            <style>
            .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] { background-color: #EEF2F8 !important; color: #172033 !important; }
            .sr-card, .sr-kpi-card { background: #F8FAFC !important; border-color: #CBD5E1 !important; color: #172033 !important; }
            </style>
            """,
            unsafe_allow_html=True,
        )
    elif theme == "compact":
        st.markdown(
            """
            <style>
            .block-container { padding-top: 1.0rem !important; padding-bottom: 1.5rem !important; }
            .sr-card { padding: 0.9rem 1.05rem !important; margin-bottom: 0.7rem !important; }
            .sr-kpi-card { padding: 0.75rem 0.9rem !important; }
            </style>
            """,
            unsafe_allow_html=True,
        )


def collect_user_notifications(user: Dict[str, Any]) -> List[Dict[str, str]]:
    """Build real student notifications from SQLite recommendations & latest predictions."""
    notes: List[Dict[str, str]] = []
    today_str = datetime.now(timezone.utc).date().isoformat()
    pending = db.get_recommendations(user["student_id"], statuses=["pending", "in_progress"])
    overdue = [r for r in pending if r["due_date"] < today_str]
    due_today = [r for r in pending if r["due_date"] == today_str]
    for r in overdue[:3]:
        notes.append({
            "level": "danger",
            "title": f"Overdue Revision: {r['concept_name']}",
            "body": f"Due {r['due_date']} ({r['subject_name']}) — {r['priority']} priority.",
            "target": "Revision Planner",
        })
    for r in due_today[:3]:
        notes.append({
            "level": "warning" if r["priority"] != "HIGH" else "danger",
            "title": f"Revision Due Today: {r['concept_name']}",
            "body": r["recommended_action"],
            "target": "Revision Planner",
        })
    preds = db.get_latest_predictions(user["student_id"])
    high_risk = [p for p in preds if p["risk_level"] == "HIGH RISK" and p["attempt_count"] > 0]
    if high_risk:
        names = ", ".join(p["concept_name"] for p in high_risk[:3])
        notes.append({
            "level": "danger",
            "title": f"{len(high_risk)} High-Risk Concept(s) Detected",
            "body": f"Focus recovery on: {names}.",
            "target": "Learning Recovery",
        })
    return notes


def render_top_navbar(user: Dict[str, Any], current_page: str) -> None:
    """Render top SaaS bar with breadcrumb, notification popover, and student profile popover."""
    notifications = collect_user_notifications(user)

    col_crumb, col_notif, col_profile = st.columns([5.5, 1.4, 1.6])
    with col_crumb:
        st.markdown(
            f'<div class="sr-topbar-crumb">'
            f'<span class="sr-crumb-root">SmartRecall AI</span>'
            f'<span class="sr-crumb-sep">/</span>'
            f'<span class="sr-crumb-role">Student</span>'
            f'<span class="sr-crumb-sep">/</span>'
            f'<span class="sr-crumb-active">{esc(current_page)}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    with col_notif:
        badge = f" ({len(notifications)})" if notifications else ""
        with st.popover(f"🔔 Alerts{badge}", use_container_width=True):
            st.markdown("**Notifications & Alerts**")
            if not notifications:
                st.caption("You are all caught up! No urgent alerts right now.")
            else:
                for idx, n in enumerate(notifications):
                    icon = "🔴" if n["level"] == "danger" else "🟡"
                    st.markdown(f"{icon} **{n['title']}**")
                    st.caption(n["body"])
                    if st.button("Open", key=f"notif_go_{idx}_{current_page}", use_container_width=True):
                        st.session_state["nav_page"] = n["target"]
                        st.rerun()
                    st.divider()

    with col_profile:
        first_name = (user.get("full_name") or user.get("username") or "Student").split()[0]
        with st.popover(f"👤 {first_name}", use_container_width=True):
            st.markdown(f"**{user.get('full_name', '')}**")
            st.caption(f"@{user.get('username', '')} · Student")
            st.caption(user.get("email", ""))
            st.divider()
            if st.button("👤 My Profile", key=f"top_prof_{current_page}", use_container_width=True):
                st.session_state["nav_page"] = "My Profile"
                st.rerun()
            if st.button("⚙️ Settings", key=f"top_set_{current_page}", use_container_width=True):
                st.session_state["nav_page"] = "Settings"
                st.rerun()
            if st.button("🚪 Logout", key=f"top_logout_{current_page}", use_container_width=True):
                token = st.session_state.pop("remember_token", None)
                if token:
                    db.revoke_session_token(token)
                st.query_params.clear()
                for key in list(st.session_state.keys()):
                    st.session_state.pop(key, None)
                st.session_state["nav_page"] = "Landing"
                st.rerun()


def render_page_header(
    title: str,
    subtitle: str,
    badge_text: Optional[str] = None,
) -> None:
    """Render standardized SaaS hero header with sanitized text."""
    pill = f'<span class="sr-cycle-pill">{esc(badge_text)}</span>' if badge_text else ""
    st.markdown(
        f"""
        <div class="sr-hero">
            <h1>{esc(title)}</h1>
            <p>{esc(subtitle)}</p>
            {pill}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    col: Any,
    label: str,
    value: str,
    sub: str,
    accent_color: str = "#2563EB",
) -> None:
    col.markdown(
        f"""
        <div class="sr-kpi-card" style="border-top-color:{esc(accent_color)};">
            <div class="sr-kpi-label">{esc(label)}</div>
            <div class="sr-kpi-value">{esc(value)}</div>
            <div class="sr-kpi-sub">{esc(sub)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(
    title: str,
    message: str,
    action_label: Optional[str] = None,
    target_page: Optional[str] = None,
    key: str = "empty_action",
) -> None:
    st.markdown(
        f"""
        <div class="sr-empty-state">
            <h4>{esc(title)}</h4>
            <p>{esc(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if action_label and target_page:
        if st.button(action_label, key=key, type="primary"):
            st.session_state["nav_page"] = target_page
            st.rerun()
