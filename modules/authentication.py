"""
Student-only Login and Registration pages for SmartRecall AI.
Clean vertical form layouts where each Show Password checkbox sits directly
below its corresponding Password input and toggles visibility live without
resetting or overlapping any other field.
"""
from __future__ import annotations

import streamlit as st

from components.ui import esc
from database import db
from modules.auth_service import evaluate_password_strength, login_account, register_account


def _render_auth_navbar(active_page: str) -> None:
    """Deep Navy public navigation bar with crisp white links."""
    with st.container(key="sr_landing_navbar"):
        nav_cols = st.columns([2.2, 0.9, 0.95, 1.15, 0.85, 0.9, 1.05])
        with nav_cols[0]:
            st.markdown(
                '<div style="display:flex;align-items:center;gap:9px;padding:0.15rem 0;">'
                '<span style="display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:10px;background:rgba(255,255,255,0.16);border:1px solid rgba(255,255,255,0.28);color:#FFFFFF;font-size:1.15rem;">🧠</span>'
                '<div>'
                '<div style="font-size:1.05rem;font-weight:800;color:#FFFFFF;line-height:1.1;">SmartRecall AI</div>'
                '<div style="font-size:0.68rem;color:#BFDBFE;">Learn Smarter. Remember Longer.</div>'
                '</div></div>',
                unsafe_allow_html=True,
            )
        if nav_cols[1].button("Home", key=f"anav_home_{active_page}", use_container_width=True):
            st.session_state["landing_section"] = "home"
            st.session_state["nav_page"] = "Landing"
            st.rerun()
        if nav_cols[2].button("Features", key=f"anav_feat_{active_page}", use_container_width=True):
            st.session_state["landing_section"] = "features"
            st.session_state["nav_page"] = "Landing"
            st.rerun()
        if nav_cols[3].button("How It Works", key=f"anav_how_{active_page}", use_container_width=True):
            st.session_state["landing_section"] = "how"
            st.session_state["nav_page"] = "Landing"
            st.rerun()
        if nav_cols[4].button("About", key=f"anav_about_{active_page}", use_container_width=True):
            st.session_state["landing_section"] = "about"
            st.session_state["nav_page"] = "Landing"
            st.rerun()
        if nav_cols[5].button(
            "Login",
            key=f"anav_login_{active_page}",
            type=("primary" if active_page == "Login" else "secondary"),
            use_container_width=True,
        ):
            st.session_state.pop("reg_errors", None)
            st.session_state["nav_page"] = "Login"
            st.rerun()
        if nav_cols[6].button(
            "Register",
            key=f"anav_reg_{active_page}",
            type=("primary" if active_page == "Register" else "secondary"),
            use_container_width=True,
        ):
            st.session_state["nav_page"] = "Register"
            st.rerun()


def _render_brand_panel(mode: str) -> None:
    headline = (
        "Build Stronger Recall, Every Single Day."
        if mode == "register"
        else "Welcome Back to Smarter Learning."
    )
    subtitle = (
        "Create your free student account to track concept mastery, receive AI performance forecasts, "
        "and follow personalized prerequisite recovery plans."
        if mode == "register"
        else "Sign in to continue your personalized learning journey with AI predictions, "
        "smart revisions, and interactive quizzes."
    )
    st.markdown(
        f'<div class="sr-landing-hero" style="padding:2rem 1.85rem;height:100%;">'
        f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:1.1rem;">'
        f'<span style="display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:12px;background:rgba(255,255,255,0.18);font-size:1.3rem;">🧠</span>'
        f'<div><div style="font-size:1.15rem;font-weight:800;color:#FFFFFF;">SmartRecall AI</div>'
        f'<div style="font-size:0.75rem;color:#BFDBFE;">Learn Smarter. Remember Longer.</div></div></div>'
        f'<h1 style="font-size:1.72rem;line-height:1.22;margin-bottom:0.65rem;">{esc(headline)}</h1>'
        f'<p style="font-size:0.95rem;color:#DBEAFE;margin-bottom:1.15rem;">{esc(subtitle)}</p>'
        f'<div style="background:rgba(255,255,255,0.12);border:1px solid rgba(255,255,255,0.22);border-radius:14px;padding:0.95rem 1rem;font-size:0.86rem;color:#FFFFFF;line-height:1.85;">'
        f'✓ AI Performance Prediction<br>'
        f'✓ Concept Dependency Graph<br>'
        f'✓ Smart Revision Planner<br>'
        f'✓ Learning Recovery &amp; Practice Quizzes<br>'
        f'✓ Persistent Student Progress History'
        f'</div></div>',
        unsafe_allow_html=True,
    )


def _render_password_strength(password: str) -> None:
    if not password:
        return
    info = evaluate_password_strength(password)
    pct = int(info["score"] / info["max_score"] * 100)
    st.markdown(
        f'<div style="margin:0.15rem 0 0.55rem 0;background:#FFFFFF;border:1px solid #E2E8F0;border-radius:10px;padding:0.55rem 0.75rem;">'
        f'<div style="display:flex;justify-content:space-between;font-size:0.79rem;margin-bottom:4px;">'
        f'<span style="color:#475569;font-weight:600;">Password Strength</span>'
        f'<span style="color:{info["color"]};font-weight:700;">{esc(info["label"])} ({info["score"]}/{info["max_score"]})</span>'
        f'</div>'
        f'<div style="width:100%;height:7px;background:#E2E8F0;border-radius:999px;overflow:hidden;">'
        f'<div style="width:{pct}%;height:100%;background:{info["color"]};transition:width 0.2s ease;"></div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )
    if info["missing"]:
        st.caption("Still needs: " + ", ".join(info["missing"]))


def _render_field_error(errors: dict, key: str) -> None:
    msg = errors.get(key)
    if msg:
        st.markdown(
            f'<div style="color:#DC2626;background:#FEF2F2;border:1px solid #FECACA;border-radius:8px;padding:0.32rem 0.65rem;font-size:0.81rem;font-weight:600;margin:0.1rem 0 0.45rem 0;">⚠ {esc(msg)}</div>',
            unsafe_allow_html=True,
        )


def render_login_page() -> None:
    """
    Student Login Page — exact vertical field order:
    1. Email Address (also accepts existing student username)
    2. Password
    3. Show Password checkbox (directly below Password)
    4. Login button
    """
    _render_auth_navbar("Login")

    col_left, col_right = st.columns([1.0, 1.3], gap="large")
    with col_left:
        _render_brand_panel("login")

    with col_right:
        with st.container(border=True):
            st.markdown(
                '<div style="margin-bottom:0.85rem;">'
                '<h2 style="margin:0;color:#172554;font-weight:800;">Student Login</h2>'
                '<p style="margin:0.2rem 0 0 0;color:#64748B;font-size:0.92rem;">'
                'Sign in with your email address and password to open your Student Dashboard.'
                '</p></div>',
                unsafe_allow_html=True,
            )

            flash = st.session_state.pop("auth_flash_success", None)
            if flash:
                st.success(flash)

            prefill = st.session_state.pop("prefill_login_ident", None)
            if prefill is not None:
                st.session_state["login_email_input"] = prefill

            # 1. Email Address
            email_ident = st.text_input(
                "Email Address",
                placeholder="e.g., student@university.edu",
                key="login_email_input",
            )

            # 2. Password (controlled by Show Password checkbox directly below)
            pw_visible = bool(st.session_state.get("login_show_pw", False))
            password = st.text_input(
                "Password",
                type=("default" if pw_visible else "password"),
                placeholder="Enter your password",
                key="login_password_input",
            )

            # 3. Show Password checkbox directly below Password
            st.checkbox("Show Password", value=False, key="login_show_pw")

            remember_me = st.checkbox(
                "Remember me for 7 days",
                value=True,
                key="login_remember_input",
            )

            login_err = st.session_state.pop("login_error_msg", None)
            if login_err:
                st.error(login_err)

            # 4. Login button
            if st.button("Login", type="primary", use_container_width=True, key="login_submit_btn"):
                with st.spinner("Verifying credentials..."):
                    ok, err_msg, auth_user, token = login_account(
                        email_or_username=email_ident,
                        password=password,
                        remember_me=remember_me,
                    )
                if ok and auth_user:
                    st.session_state.pop("login_password_input", None)
                    st.session_state.pop("login_show_pw", None)
                    st.session_state["user"] = auth_user
                    prefs = db.get_user_preferences(auth_user["student_id"])
                    st.session_state["user_theme"] = prefs.get("theme", "light")
                    if token:
                        st.session_state["remember_token"] = token
                        st.query_params["session"] = token
                    else:
                        st.session_state.pop("remember_token", None)
                        st.query_params.pop("session", None)
                    st.session_state["nav_page"] = "Student Dashboard"
                    st.rerun()
                else:
                    st.session_state["login_error_msg"] = err_msg
                    st.rerun()

            st.write("")
            f_col, r_col = st.columns([1, 1.35])
            with f_col:
                with st.popover("Forgot password?", use_container_width=True):
                    st.markdown("**Password Recovery**")
                    st.caption(
                        "For security, SmartRecall AI never reveals whether an email is registered "
                        "and never displays plaintext passwords."
                    )
                    reset_email = st.text_input(
                        "Account Email",
                        placeholder="you@university.edu",
                        key="forgot_pw_email",
                    )
                    if st.button("Request Reset", key="forgot_pw_submit"):
                        if not reset_email.strip():
                            st.error("Please enter your email address.")
                        else:
                            st.info(
                                "If an active student account matches that address, contact your administrator "
                                "for a reset. (Local SMTP email delivery is not configured.)"
                            )
            with r_col:
                if st.button("New student? Create an Account →", key="login_to_reg", use_container_width=True):
                    st.session_state.pop("reg_errors", None)
                    st.session_state["nav_page"] = "Register"
                    st.rerun()

            with st.expander("Demo Student Account (Evaluation Only)"):
                st.markdown("- **Email:** `aarav.demo@smartrecall.edu` (or `demo_student`)\n- **Password:** `Student@123`")


def render_registration_page() -> None:
    """
    Student-only Registration Page — exact vertical field order:
    1. Full Name
    2. Email Address
    3. Password
    4. Show Password checkbox (directly below Password)
    5. Confirm Password
    6. Show Confirm Password checkbox (directly below Confirm Password)
    7. Create Account button
    """
    _render_auth_navbar("Register")
    field_errors: dict = st.session_state.get("reg_errors", {})

    col_left, col_right = st.columns([0.95, 1.4], gap="large")
    with col_left:
        _render_brand_panel("register")

    with col_right:
        with st.container(border=True):
            st.markdown(
                '<div style="margin-bottom:0.85rem;">'
                '<h2 style="margin:0;color:#172554;font-weight:800;">Create Student Account</h2>'
                '<p style="margin:0.2rem 0 0 0;color:#64748B;font-size:0.92rem;">'
                'Register to access personalized predictions, quizzes, revision plans, and learning recovery.'
                '</p></div>',
                unsafe_allow_html=True,
            )

            # 1. Full Name
            full_name = st.text_input(
                "Full Name *",
                placeholder="e.g., Priya Nair",
                key="reg_full_name",
            )
            _render_field_error(field_errors, "full_name")

            # 2. Email Address
            email = st.text_input(
                "Email Address *",
                placeholder="e.g., priya@university.edu",
                key="reg_email",
            )
            _render_field_error(field_errors, "email")

            # 3. Password (visibility controlled independently by reg_show_pw)
            pw_visible = bool(st.session_state.get("reg_show_pw", False))
            pw1 = st.text_input(
                "Password *",
                type=("default" if pw_visible else "password"),
                placeholder="Min 8 chars, uppercase, lowercase & number",
                key="reg_pw1",
            )
            _render_field_error(field_errors, "password")

            # 4. Show Password checkbox directly below Password
            st.checkbox("Show Password", value=False, key="reg_show_pw")
            _render_password_strength(pw1)

            # 5. Confirm Password (visibility controlled independently by reg_show_cpw)
            cpw_visible = bool(st.session_state.get("reg_show_cpw", False))
            pw2 = st.text_input(
                "Confirm Password *",
                type=("default" if cpw_visible else "password"),
                placeholder="Re-enter your password",
                key="reg_pw2",
            )
            _render_field_error(field_errors, "confirm_password")

            # 6. Show Confirm Password checkbox directly below Confirm Password
            st.checkbox("Show Confirm Password", value=False, key="reg_show_cpw")

            if field_errors.get("username"):
                _render_field_error(field_errors, "username")
            if field_errors.get("general"):
                st.error(field_errors["general"])

            # 7. Create Account button
            if st.button("Create Account", type="primary", use_container_width=True, key="reg_submit_btn"):
                with st.spinner("Creating your student account..."):
                    ok, errors, created = register_account(
                        full_name=full_name,
                        email=email,
                        password=pw1,
                        confirm_password=pw2,
                        accept_terms=True,
                    )
                if ok and created:
                    st.session_state.pop("reg_errors", None)
                    for k in ("reg_full_name", "reg_email", "reg_pw1", "reg_pw2", "reg_show_pw", "reg_show_cpw"):
                        st.session_state.pop(k, None)
                    st.session_state["prefill_login_ident"] = created["email"]
                    st.session_state["auth_flash_success"] = (
                        f"Student account created successfully for {created['full_name']}! Please log in below."
                    )
                    st.session_state["nav_page"] = "Login"
                    st.rerun()
                else:
                    st.session_state["reg_errors"] = errors
                    st.rerun()

            st.write("")
            if st.button("Already have an account? Login →", key="reg_to_login", use_container_width=True):
                st.session_state.pop("reg_errors", None)
                st.session_state["nav_page"] = "Login"
                st.rerun()
