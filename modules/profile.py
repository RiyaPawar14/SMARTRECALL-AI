"""
Student Profile & Settings screens for SmartRecall AI.
Provides dedicated `My Profile` and `Settings` pages backed by persistent SQLite storage.
"""
from __future__ import annotations

import sqlite3
from typing import Any, Dict

import streamlit as st

from components.ui import esc, render_kpi_card, render_page_header
from database import db
from modules.auth_service import evaluate_password_strength, is_valid_email


def render_my_profile(user: Dict[str, Any]) -> None:
    """Sidebar Page: My Profile — view account summary, learning counts, and edit personal details."""
    render_page_header(
        "My Profile",
        "View your student account details, learning activity summary, and update your name or email.",
        badge_text="STUDENT ACCOUNT",
    )

    fresh_user = db.get_student_by_id(user["student_id"]) or user
    attempts = db.get_student_attempts(fresh_user["student_id"])
    revisions = db.get_revision_history(fresh_user["student_id"])
    active_sessions = db.count_active_sessions(fresh_user["student_id"])

    concepts_studied = len({a["concept_id"] for a in attempts})
    avg_acc = (sum(a["is_correct"] for a in attempts) / len(attempts) * 100.0) if attempts else 0.0

    k1, k2, k3, k4 = st.columns(4)
    render_kpi_card(k1, "Concepts Studied", str(concepts_studied), "Across active subjects", "#172554")
    render_kpi_card(k2, "Quiz Attempts", str(len(attempts)), "Saved in SQLite", "#2563EB")
    render_kpi_card(k3, "Average Accuracy", f"{avg_acc:.1f}%", "Overall correctness", "#15803D" if avg_acc >= 70 else "#B45309")
    render_kpi_card(k4, "Revisions Done", str(len(revisions)), f"{active_sessions} active session(s)", "#8B5CF6")

    st.write("")
    col_summary, col_edit = st.columns([1, 1.8], gap="large")

    with col_summary:
        initials = "".join(part[0].upper() for part in (fresh_user.get("full_name") or "S").split()[:2])
        st.markdown(
            f'<div class="sr-card" style="text-align:center;">'
            f'<div style="width:68px;height:68px;border-radius:999px;background:linear-gradient(135deg,#172554,#2563EB,#8B5CF6);color:#FFFFFF;font-size:1.55rem;font-weight:800;display:flex;align-items:center;justify-content:center;margin:0 auto 0.7rem auto;">{esc(initials)}</div>'
            f'<h3 style="margin:0;color:#172554;">{esc(fresh_user["full_name"])}</h3>'
            f'<p style="margin:0.15rem 0 0.5rem 0;color:#64748B;font-size:0.88rem;">@{esc(fresh_user["username"])}</p>'
            f'<span class="badge-low">STUDENT</span>'
            f'<hr style="border:none;border-top:1px solid #E2E8F0;margin:0.95rem 0;">'
            f'<div style="text-align:left;font-size:0.85rem;color:#475569;line-height:1.85;">'
            f'<b>Email:</b> {esc(fresh_user["email"])}<br>'
            f'<b>Member Since:</b> {esc(fresh_user.get("created_at") or "—")}<br>'
            f'<b>Last Login (UTC):</b> {esc(fresh_user.get("last_login_at") or "—")}'
            f'</div></div>',
            unsafe_allow_html=True,
        )

    with col_edit:
        with st.container(border=True):
            st.markdown("### Edit Personal Information")
            with st.form("edit_profile_form"):
                new_name = st.text_input("Full Name", value=fresh_user["full_name"])
                new_email = st.text_input("Email Address", value=fresh_user["email"])
                st.text_input("Username", value=fresh_user["username"], disabled=True)
                if st.form_submit_button("Save Profile Changes", type="primary"):
                    if not new_name.strip() or len(new_name.strip()) < 2:
                        st.error("Full name must be at least 2 characters.")
                    elif not is_valid_email(new_email):
                        st.error("Please enter a valid email address.")
                    else:
                        try:
                            updated = db.update_user_profile(
                                student_id=fresh_user["student_id"],
                                full_name=new_name,
                                email=new_email,
                            )
                            st.session_state["user"] = updated
                            st.success("Profile updated and saved to SQLite!")
                            st.rerun()
                        except sqlite3.IntegrityError:
                            st.error("That email address is already registered to another student account.")
                        except Exception as exc:
                            st.error(f"Could not update profile: {exc}")


def render_settings(user: Dict[str, Any]) -> None:
    """Sidebar Page: Settings — password change, notifications, daily goal, and display theme."""
    render_page_header(
        "Settings",
        "Manage your account security, notification alerts, daily practice goal, and display theme.",
        badge_text="PERSISTENT PREFERENCES",
    )

    fresh_user = db.get_student_by_id(user["student_id"]) or user
    prefs = db.get_user_preferences(fresh_user["student_id"])

    tab_pw, tab_prefs = st.tabs(["🔒 Change Password", "🎛️ Notifications & Theme"])

    with tab_pw:
        with st.container(border=True):
            st.markdown("### Update Password")
            cpw_show_curr = bool(st.session_state.get("set_show_curr_pw", False))
            curr_pw = st.text_input(
                "Current Password",
                type=("default" if cpw_show_curr else "password"),
                key="set_curr_pw",
            )
            st.checkbox("Show Current Password", value=False, key="set_show_curr_pw")

            cpw_show_new = bool(st.session_state.get("set_show_new_pw", False))
            new_pw1 = st.text_input(
                "New Password",
                type=("default" if cpw_show_new else "password"),
                key="set_new_pw1",
            )
            st.checkbox("Show New Password", value=False, key="set_show_new_pw")

            cpw_show_conf = bool(st.session_state.get("set_show_conf_pw", False))
            new_pw2 = st.text_input(
                "Confirm New Password",
                type=("default" if cpw_show_conf else "password"),
                key="set_new_pw2",
            )
            st.checkbox("Show Confirm Password", value=False, key="set_show_conf_pw")

            if st.button("Update Password", type="primary", key="set_pw_submit"):
                if not curr_pw or not new_pw1 or not new_pw2:
                    st.error("All password fields are required.")
                else:
                    pw_info = evaluate_password_strength(new_pw1)
                    if not pw_info["is_acceptable"]:
                        st.error("New password is too weak. Missing: " + ", ".join(pw_info["missing"]) + ".")
                    elif new_pw1 != new_pw2:
                        st.error("New password and confirmation do not match.")
                    elif curr_pw == new_pw1:
                        st.warning("New password must be different from your current password.")
                    else:
                        ok = db.change_user_password(fresh_user["student_id"], curr_pw, new_pw1)
                        if ok:
                            for k in ("set_curr_pw", "set_new_pw1", "set_new_pw2", "set_show_curr_pw", "set_show_new_pw", "set_show_conf_pw"):
                                st.session_state.pop(k, None)
                            st.success("Password updated securely using PBKDF2-HMAC-SHA256!")
                        else:
                            st.error("Current password is incorrect.")

    with tab_prefs:
        theme_choices = ["light", "slate", "compact"]
        theme_labels = {
            "light": "Light SaaS (Crisp White & Navy)",
            "slate": "Soft Slate (Muted Cool Surfaces)",
            "compact": "Compact Density (More Data Above Fold)",
        }
        current_theme = prefs.get("theme", "light")
        if current_theme not in theme_choices:
            current_theme = "light"

        with st.form("preferences_form"):
            theme_pick = st.selectbox(
                "Workspace Theme",
                options=theme_choices,
                index=theme_choices.index(current_theme),
                format_func=lambda k: theme_labels[k],
            )
            email_notif = st.checkbox(
                "Email summary notifications (preference flag)",
                value=bool(prefs.get("email_notifications", 1)),
            )
            hr_alerts = st.checkbox(
                "High-risk concept alerts in top navigation bar",
                value=bool(prefs.get("high_risk_alerts", 1)),
            )
            rev_rem = st.checkbox(
                "Daily revision reminder badges",
                value=bool(prefs.get("revision_reminders", 1)),
            )
            daily_goal = st.slider(
                "Daily Practice Question Goal",
                min_value=3,
                max_value=50,
                value=int(prefs.get("daily_goal_questions", 10)),
            )
            if st.form_submit_button("Save Preferences", type="primary"):
                saved_prefs = db.update_user_preferences(
                    student_id=fresh_user["student_id"],
                    theme=theme_pick,
                    email_notifications=email_notif,
                    high_risk_alerts=hr_alerts,
                    revision_reminders=rev_rem,
                    daily_goal_questions=daily_goal,
                )
                st.session_state["user_theme"] = saved_prefs["theme"]
                st.success("Notification and theme preferences saved!")
                st.rerun()
