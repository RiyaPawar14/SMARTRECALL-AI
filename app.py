"""
SmartRecall AI — Student-Only Adaptive Learning Platform Entry Point.
Connects all 9 authenticated student workspace pages + Logout, plus public
Landing, Login, and Registration screens with persistent DB-backed sessions.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Tuple

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config
from components.ui import apply_user_theme_css, esc, render_top_navbar
from database import db
from database.seed_data import seed_database
from ml.predict import RetentionPredictor
from modules.authentication import render_login_page, render_registration_page
from modules.dashboard import render_student_dashboard
from modules.knowledge_graph import render_knowledge_graph
from modules.landing import render_landing_page
from modules.profile import render_my_profile, render_settings
from modules.quiz import render_quiz_module, render_subject_concept_explorer
from modules.recovery import render_learning_recovery
from modules.retention import render_ai_prediction_dashboard
from modules.revision import render_revision_planner
from recommendations.dependency_engine import DependencyEngine
from recommendations.revision_engine import RevisionEngine


st.set_page_config(
    page_title="SmartRecall AI — Learn Smarter. Remember Longer.",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def bootstrap_resources() -> Tuple[RetentionPredictor, DependencyEngine, RevisionEngine]:
    """Initialize SQLite schema/seed once and cache ML & graph objects."""
    seed_database()
    predictor = RetentionPredictor()
    dep_engine = DependencyEngine()
    rev_engine = RevisionEngine(predictor=predictor, dependency_engine=dep_engine)
    return predictor, dep_engine, rev_engine


def inject_css() -> None:
    if config.STYLE_CSS_PATH.exists():
        css = config.STYLE_CSS_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def hide_sidebar_on_public() -> None:
    """Keep public Landing/Login/Register screens full-bleed."""
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] { display: none !important; }
        [data-testid="collapsedControl"] { display: none !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def restore_persistent_session() -> None:
    """Restore authenticated student session across reruns and refreshes."""
    if st.session_state.get("user"):
        uid = st.session_state["user"].get("student_id")
        if uid is not None:
            fresh = db.get_student_by_id(int(uid))
            if fresh is None or int(fresh.get("is_active", 1)) != 1 or fresh.get("role") != "student":
                st.session_state.pop("user", None)
                st.session_state.pop("remember_token", None)
                st.query_params.pop("session", None)
            else:
                st.session_state["user"] = fresh
        return

    token = st.query_params.get("session")
    if isinstance(token, list):
        token = token[0] if token else None
    if token:
        validated = db.validate_session_token(str(token))
        if validated:
            st.session_state["user"] = validated
            st.session_state["remember_token"] = str(token)
            prefs = db.get_user_preferences(validated["student_id"])
            st.session_state["user_theme"] = prefs.get("theme", "light")
        else:
            st.query_params.pop("session", None)


def render_sidebar(user: Dict[str, object], current_page: str) -> None:
    """
    Exact 10-item Student-Only Sidebar:
    1. Student Dashboard
    2. Subject & Concept Explorer
    3. Quiz
    4. Performance Prediction
    5. Revision Planner
    6. Learning Recovery
    7. Concept Dependency Graph
    8. My Profile
    9. Settings
    10. Logout
    """
    nav_items: List[Tuple[str, str, str]] = [
        ("Student Dashboard", "📊", "Your mastery KPIs, trends, and daily tasks"),
        ("Subject & Concept Explorer", "📚", "Browse subjects, aliases, and concept details"),
        ("Quiz", "📝", "Take interactive concept or subject quizzes"),
        ("Performance Prediction", "🧠", "Random Forest risk tiers and performance forecasts"),
        ("Revision Planner", "🗓️", "Upcoming, overdue, and completed revisions"),
        ("Learning Recovery", "🛠️", "Targeted concept remediation and follow-up quiz"),
        ("Concept Dependency Graph", "🕸️", "Interactive NetworkX prerequisite explorer"),
        ("My Profile", "👤", "View account info and edit personal details"),
        ("Settings", "⚙️", "Change password, alerts, goal, and theme"),
    ]

    with st.sidebar:
        st.markdown(
            '<div class="sr-sidebar-brand">'
            '<div class="sr-sidebar-logo">🧠 SmartRecall AI</div>'
            '<div class="sr-sidebar-tag">Learn Smarter. Remember Longer.</div>'
            '</div>',
            unsafe_allow_html=True,
        )

        st.markdown(
            f'<div style="background:rgba(255,255,255,0.08);border-radius:10px;padding:0.6rem 0.75rem;margin-bottom:0.85rem;">'
            f'<div style="font-size:0.88rem;font-weight:700;color:#FFFFFF;">{esc(user.get("full_name"))}</div>'
            f'<div style="font-size:0.74rem;color:#93C5FD;">@{esc(user.get("username"))} · Student</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        for page_name, icon, tip in nav_items:
            is_active = current_page == page_name
            if st.button(
                f"{icon}  {page_name}",
                key=f"snav_{page_name}",
                help=tip,
                type=("primary" if is_active else "secondary"),
                use_container_width=True,
            ):
                st.session_state["nav_page"] = page_name
                st.rerun()

        st.markdown("---")
        if st.button("🚪  Logout", key="sidebar_logout_btn", help="Sign out of SmartRecall AI", use_container_width=True):
            token = st.session_state.pop("remember_token", None)
            if token:
                db.revoke_session_token(token)
            st.query_params.clear()
            for k in list(st.session_state.keys()):
                st.session_state.pop(k, None)
            st.session_state["nav_page"] = "Landing"
            st.rerun()


def main() -> None:
    inject_css()
    _, _, rev_engine = bootstrap_resources()
    restore_persistent_session()

    user = st.session_state.get("user")
    if user:
        theme = st.session_state.get("user_theme")
        if not theme:
            prefs = db.get_user_preferences(user["student_id"])
            theme = prefs.get("theme", "light")
            st.session_state["user_theme"] = theme
        apply_user_theme_css(theme)

    alias_map = {
        "Home": "Landing",
        "Authentication": "Login",
        "Quiz Module": "Quiz",
        "AI Prediction Center": "Performance Prediction",
        "AI Prediction Dashboard": "Performance Prediction",
        "Smart Revision Planner": "Revision Planner",
        "Knowledge Dependency Graph": "Concept Dependency Graph",
        "Profile & Settings": "My Profile",
    }
    raw_page = st.session_state.get("nav_page", "Landing")
    page = alias_map.get(raw_page, raw_page)

    public_pages = {"Landing", "Login", "Register"}
    student_pages = {
        "Student Dashboard",
        "Subject & Concept Explorer",
        "Quiz",
        "Performance Prediction",
        "Revision Planner",
        "Learning Recovery",
        "Concept Dependency Graph",
        "My Profile",
        "Settings",
    }

    # Unknown or removed routes redirect cleanly
    if page not in public_pages and page not in student_pages:
        page = "Student Dashboard" if user else "Landing"
    st.session_state["nav_page"] = page

    if page in student_pages and not user:
        hide_sidebar_on_public()
        st.warning("Please log in to access your SmartRecall AI student workspace.")
        render_login_page()
        return

    if page in public_pages:
        hide_sidebar_on_public()
        if page == "Landing":
            render_landing_page()
        elif page == "Login":
            if user:
                st.session_state["nav_page"] = "Student Dashboard"
                st.rerun()
            render_login_page()
        elif page == "Register":
            if user:
                st.session_state["nav_page"] = "Student Dashboard"
                st.rerun()
            render_registration_page()
        return

    assert user is not None
    render_sidebar(user, page)
    render_top_navbar(user, page)

    if page == "Student Dashboard":
        render_student_dashboard(user, rev_engine)
    elif page == "Subject & Concept Explorer":
        render_subject_concept_explorer(user, rev_engine)
    elif page == "Quiz":
        render_quiz_module(user, rev_engine)
    elif page == "Performance Prediction":
        render_ai_prediction_dashboard(user, rev_engine)
    elif page == "Revision Planner":
        render_revision_planner(user, rev_engine)
    elif page == "Learning Recovery":
        render_learning_recovery(user, rev_engine)
    elif page == "Concept Dependency Graph":
        render_knowledge_graph(user, rev_engine)
    elif page == "My Profile":
        render_my_profile(user)
    elif page == "Settings":
        render_settings(user)


if __name__ == "__main__":
    main()
