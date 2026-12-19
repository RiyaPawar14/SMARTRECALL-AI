"""
Screen 1: Public Landing Page for SmartRecall AI.
Features a commercial EdTech SaaS layout, live verified database/dataset metrics,
6 core capabilities, the closed-loop workflow, interactive navigation, and footer.
"""
from __future__ import annotations

import json
from typing import Any, Dict

import streamlit as st

import config
from components.ui import esc
from database import db


def _load_verified_ml_stats() -> Dict[str, Any]:
    """Load verified ASSISTments dataset & model evaluation metrics from local JSON artifacts."""
    stats: Dict[str, Any] = {
        "total_samples": 0,
        "total_students": 0,
        "rf_accuracy": None,
        "rf_roc_auc": None,
        "cleaned_rows": 0,
        "raw_rows": 0,
    }
    if config.MODEL_METADATA_PATH.exists():
        try:
            meta = json.loads(config.MODEL_METADATA_PATH.read_text(encoding="utf-8"))
            stats["total_samples"] = int(meta.get("total_samples", 0))
            stats["total_students"] = int(meta.get("total_students", 0))
            rf = meta.get("metrics", {}).get("random_forest_chronological", {})
            if rf:
                stats["rf_accuracy"] = float(rf.get("accuracy", 0.0)) * 100.0
                stats["rf_roc_auc"] = float(rf.get("roc_auc", 0.0))
        except (ValueError, OSError):
            pass
    eda_path = config.PROCESSED_DIR / "eda_summary.json"
    if eda_path.exists():
        try:
            eda = json.loads(eda_path.read_text(encoding="utf-8"))
            stats["raw_rows"] = int(eda.get("raw_info", {}).get("rows", 0))
            stats["cleaned_rows"] = int(eda.get("clean_stats", {}).get("cleaned_rows", 0))
        except (ValueError, OSError):
            pass
    return stats


def _render_dashboard_preview_svg() -> str:
    """Original crisp inline SVG/HTML dashboard preview card for the hero right column."""
    return """
    <div style="background:#FFFFFF;border-radius:18px;padding:1.2rem 1.3rem;box-shadow:0 22px 45px rgba(15,23,42,0.28);border:1px solid rgba(255,255,255,0.25);">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.85rem;">
            <div style="display:flex;align-items:center;gap:6px;">
                <span style="width:10px;height:10px;border-radius:50%;background:#DC2626;display:inline-block;"></span>
                <span style="width:10px;height:10px;border-radius:50%;background:#F59E0B;display:inline-block;"></span>
                <span style="width:10px;height:10px;border-radius:50%;background:#16A34A;display:inline-block;"></span>
                <span style="font-size:0.78rem;font-weight:700;color:#172554;margin-left:8px;">SmartRecall AI · Live Preview</span>
            </div>
            <span style="font-size:0.7rem;background:#EDE9FE;color:#6D28D9;font-weight:700;padding:2px 8px;border-radius:999px;">RF Model Active</span>
        </div>
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:0.9rem;">
            <div style="background:#F5F7FC;border-radius:10px;padding:8px 10px;border-top:3px solid #2563EB;">
                <div style="font-size:0.62rem;font-weight:700;color:#64748B;text-transform:uppercase;">Predicted</div>
                <div style="font-size:1.15rem;font-weight:800;color:#172033;">82.4%</div>
                <div style="font-size:0.62rem;color:#16A34A;font-weight:600;">LOW RISK</div>
            </div>
            <div style="background:#F5F7FC;border-radius:10px;padding:8px 10px;border-top:3px solid #8B5CF6;">
                <div style="font-size:0.62rem;font-weight:700;color:#64748B;text-transform:uppercase;">Graph Nodes</div>
                <div style="font-size:1.15rem;font-weight:800;color:#172033;">DAG</div>
                <div style="font-size:0.62rem;color:#6D28D9;font-weight:600;">Prerequisite Map</div>
            </div>
            <div style="background:#F5F7FC;border-radius:10px;padding:8px 10px;border-top:3px solid #DC2626;">
                <div style="font-size:0.62rem;font-weight:700;color:#64748B;text-transform:uppercase;">Recovery</div>
                <div style="font-size:1.15rem;font-weight:800;color:#172033;">Action</div>
                <div style="font-size:0.62rem;color:#DC2626;font-weight:600;">Revise First</div>
            </div>
        </div>
        <svg viewBox="0 0 360 130" width="100%" height="130" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Learning trajectory and prerequisite graph illustration">
            <rect x="0" y="0" width="360" height="130" rx="10" fill="#F8FAFC" stroke="#E2E8F0"/>
            <line x1="25" y1="100" x2="335" y2="100" stroke="#CBD5E1" stroke-width="1"/>
            <line x1="25" y1="68" x2="335" y2="68" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="4 4"/>
            <line x1="25" y1="36" x2="335" y2="36" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="4 4"/>
            <defs>
                <linearGradient id="srArea" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stop-color="#2563EB" stop-opacity="0.28"/>
                    <stop offset="100%" stop-color="#8B5CF6" stop-opacity="0.02"/>
                </linearGradient>
            </defs>
            <path d="M 30 92 L 85 84 L 140 72 L 195 79 L 250 50 L 305 32 L 330 24 L 330 100 L 30 100 Z" fill="url(#srArea)"/>
            <polyline points="30,92 85,84 140,72 195,79 250,50 305,32 330,24" fill="none" stroke="#2563EB" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
            <circle cx="30" cy="92" r="4" fill="#2563EB"/>
            <circle cx="140" cy="72" r="4" fill="#2563EB"/>
            <circle cx="195" cy="79" r="5" fill="#F59E0B" stroke="#FFFFFF" stroke-width="1.5"/>
            <circle cx="250" cy="50" r="4.5" fill="#8B5CF6" stroke="#FFFFFF" stroke-width="1.5"/>
            <circle cx="330" cy="24" r="5" fill="#16A34A" stroke="#FFFFFF" stroke-width="1.5"/>
            <rect x="200" y="106" width="132" height="16" rx="8" fill="#DCFCE7"/>
            <text x="266" y="117" text-anchor="middle" font-size="8.5" font-weight="700" fill="#16A34A" font-family="Inter, sans-serif">Concept Recovery Loop Active</text>
            <text x="30" y="117" font-size="8.5" fill="#64748B" font-family="Inter, sans-serif">Conceptual illustration</text>
        </svg>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:0.7rem;padding-top:0.6rem;border-top:1px solid #E2E8F0;font-size:0.73rem;color:#475569;">
            <span><b>Workflow:</b> Predict → Revise → Retest</span>
            <span style="color:#2563EB;font-weight:700;">SQLite Persisted</span>
        </div>
    </div>
    """


def render_landing_page() -> None:
    user = st.session_state.get("user")
    section = st.session_state.get("landing_section", "home")
    platform_stats = db.get_platform_stats()
    ml_stats = _load_verified_ml_stats()

    # 1. Deep Navy SaaS Navigation Bar (explicit white text on #172554)
    with st.container(key="sr_landing_navbar"):
        nav_cols = st.columns([2.1, 0.78, 0.88, 1.15, 0.78, 0.85, 1.05])
        with nav_cols[0]:
            st.markdown(
                """
                <div style="display:flex;align-items:center;gap:9px;padding:0.15rem 0;">
                    <span style="display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:10px;background:rgba(255,255,255,0.16);border:1px solid rgba(255,255,255,0.28);color:#FFFFFF;font-size:1.15rem;">🧠</span>
                    <div>
                        <div style="font-size:1.05rem;font-weight:800;color:#FFFFFF;line-height:1.1;">SmartRecall AI</div>
                        <div style="font-size:0.68rem;color:#BFDBFE;">Learn Smarter. Remember Longer.</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        if nav_cols[1].button(
            "Home",
            key="lnav_home",
            type=("primary" if section == "home" else "secondary"),
            use_container_width=True,
        ):
            st.session_state["landing_section"] = "home"
            st.rerun()
        if nav_cols[2].button(
            "Features",
            key="lnav_feat",
            type=("primary" if section == "features" else "secondary"),
            use_container_width=True,
        ):
            st.session_state["landing_section"] = "features"
            st.rerun()
        if nav_cols[3].button(
            "How It Works",
            key="lnav_how",
            type=("primary" if section == "how" else "secondary"),
            use_container_width=True,
        ):
            st.session_state["landing_section"] = "how"
            st.rerun()
        if nav_cols[4].button(
            "About",
            key="lnav_about",
            type=("primary" if section == "about" else "secondary"),
            use_container_width=True,
        ):
            st.session_state["landing_section"] = "about"
            st.rerun()
        if user:
            if nav_cols[5].button("My Profile", key="lnav_prof", use_container_width=True):
                st.session_state["nav_page"] = "My Profile"
                st.rerun()
            if nav_cols[6].button("Dashboard →", key="lnav_dash", type="primary", use_container_width=True):
                st.session_state["nav_page"] = "Student Dashboard"
                st.rerun()
        else:
            if nav_cols[5].button("Login", key="lnav_login", use_container_width=True):
                st.session_state["nav_page"] = "Login"
                st.rerun()
            if nav_cols[6].button("Register", key="lnav_reg", type="primary", use_container_width=True):
                st.session_state["nav_page"] = "Register"
                st.rerun()

    st.write("")

    # 2. Hero Section
    if section in ("home", "features", "how"):
        h_left, h_right = st.columns([1.22, 1], gap="large")
        with h_left:
            st.markdown(
                """
                <div class="sr-landing-hero">
                    <span class="sr-cycle-pill" style="margin-top:0;margin-bottom:0.75rem;">
                        AI-POWERED EDUCATIONAL INTELLIGENCE PLATFORM
                    </span>
                    <h1>Your Learning Journey. Powered by Intelligence.</h1>
                    <p>
                        Understand what you know, discover what you forget, and receive personalized
                        learning recommendations powered by AI.
                    </p>
                    <div style="display:flex;flex-wrap:wrap;gap:14px;font-size:0.84rem;color:#DBEAFE;margin-top:0.5rem;">
                        <span>✓ ASSISTments Random Forest Model</span>
                        <span>✓ NetworkX Prerequisite Graph</span>
                        <span>✓ Persistent SQLite Tracking</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.write("")
            cta1, cta2, _ = st.columns([1.15, 1.2, 0.8])
            if user:
                if cta1.button("Open My Dashboard", key="hero_dash", type="primary", use_container_width=True):
                    st.session_state["nav_page"] = "Student Dashboard"
                    st.rerun()
            else:
                if cta1.button("Get Started Free", key="hero_start", type="primary", use_container_width=True):
                    st.session_state["nav_page"] = "Register"
                    st.rerun()
            if cta2.button("Explore Features", key="hero_feat", use_container_width=True):
                st.session_state["landing_section"] = "features"
                st.rerun()

        with h_right:
            st.markdown(_render_dashboard_preview_svg(), unsafe_allow_html=True)

        st.write("")

    # 3. Features Section
    if section in ("home", "features"):
        st.markdown(
            """
            <div style="text-align:center;margin:1.6rem 0 1rem 0;">
                <span class="badge-neutral">PLATFORM CAPABILITIES</span>
                <h2 style="color:#172554;font-weight:800;margin:0.45rem 0 0.25rem 0;">Everything Required for Smarter Mastery</h2>
                <p style="color:#64748B;max-width:680px;margin:0 auto;">
                    Built end-to-end with real machine learning inference, graph-based prerequisite diagnostics,
                    and database-backed revision workflows.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        features = [
            ("🎯", "AI Performance Prediction", "Random Forest model predicts future quiz correctness probability from strictly causal historical features—never random numbers.", "#2563EB"),
            ("🗓️", "Smart Revision Planner", "Prioritized revision queues with overdue tracking, rescheduling, due-date calendar views, and one-click task completion.", "#8B5CF6"),
            ("🕸️", "Concept Dependency Analysis", "Directed NetworkX knowledge graphs trace struggles in advanced topics back to weak foundational prerequisites.", "#172554"),
            ("🛠️", "Personalized Learning Recovery", "Focused explanations, concept-specific practice items, and follow-up mini-quizzes that measure real pre/post improvement.", "#16A34A"),
            ("📊", "Learning Analytics", "Interactive student dashboard showing mastery trends, risk tiers, daily tasks, and weekly progress.", "#F59E0B"),
            ("📝", "Interactive Assessments", "One-question-at-a-time quiz engine with difficulty filters, optional timer, duplicate-safe submission, and rich explanations.", "#DC2626"),
        ]
        for row_start in range(0, len(features), 3):
            cols = st.columns(3)
            for col, (icon, title, desc, color) in zip(cols, features[row_start:row_start + 3]):
                col.markdown(
                    f"""
                    <div class="sr-feature-card" style="border-top:3px solid {color};margin-bottom:0.9rem;">
                        <div style="font-size:1.5rem;margin-bottom:0.45rem;">{icon}</div>
                        <h4 style="color:#172554;margin:0 0 0.35rem 0;font-weight:700;">{esc(title)}</h4>
                        <p style="color:#64748B;font-size:0.9rem;line-height:1.52;margin:0;">{esc(desc)}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    # 4. How It Works
    if section in ("home", "how"):
        st.markdown(
            """
            <div style="text-align:center;margin:1.8rem 0 1rem 0;">
                <span class="badge-neutral">CLOSED-LOOP METHODOLOGY</span>
                <h2 style="color:#172554;font-weight:800;margin:0.45rem 0 0.25rem 0;">How SmartRecall AI Works</h2>
                <p style="color:#64748B;margin:0;">Predict → Identify → Recommend → Revise → Test → Improve</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        steps = [
            ("1", "Predict", "Estimate next-quiz correctness probability using your causal interaction history."),
            ("2", "Identify", "Classify concepts into High, Medium, or Low risk and flag weak prerequisites."),
            ("3", "Recommend", "Prioritize what to revise today based on risk, time elapsed, and dependencies."),
            ("4", "Revise", "Study focused concept notes and targeted recovery explanations."),
            ("5", "Test", "Take interactive follow-up quizzes with atomic, duplicate-safe scoring."),
            ("6", "Improve", "Track measured pre- vs. post-revision accuracy gains in SQLite."),
        ]
        s_cols = st.columns(6)
        for col, (num, title, desc) in zip(s_cols, steps):
            col.markdown(
                f"""
                <div class="sr-step-card">
                    <div class="sr-step-num">{num}</div>
                    <div style="font-weight:800;color:#172554;font-size:0.95rem;margin-bottom:0.25rem;">{esc(title)}</div>
                    <div style="font-size:0.78rem;color:#64748B;line-height:1.4;">{esc(desc)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # 5. Verified Project Statistics (live SQLite + verified ML metadata)
    if section in ("home", "features", "how", "about"):
        st.markdown(
            """
            <div style="text-align:center;margin:2rem 0 0.9rem 0;">
                <span class="badge-low">VERIFIED APPLICATION &amp; DATASET METRICS</span>
                <h2 style="color:#172554;font-weight:800;margin:0.4rem 0 0.15rem 0;">Grounded in Real Data</h2>
                <p style="color:#64748B;font-size:0.9rem;margin:0;">
                    All figures below are read live from the SQLite database and verified ASSISTments training metadata.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        m1, m2, m3, m4, m5, m6 = st.columns(6)
        rf_acc_txt = f"{ml_stats['rf_accuracy']:.2f}%" if ml_stats["rf_accuracy"] is not None else "N/A"
        rf_auc_txt = f"ROC-AUC {ml_stats['rf_roc_auc']:.4f}" if ml_stats["rf_roc_auc"] is not None else "Run training"
        verified_cards = [
            (m1, "Subjects", str(platform_stats["subjects_count"]), "Configured in SQLite", "#172554"),
            (m2, "Concepts", str(platform_stats["concepts_count"]), f"{platform_stats['dependencies_count']} prerequisite links", "#2563EB"),
            (m3, "Question Bank", str(platform_stats["questions_count"]), "Standard & recovery MCQs", "#8B5CF6"),
            (m4, "Active Students", str(platform_stats["students_count"]), "Registered SQLite accounts", "#16A34A"),
            (m5, "ASSISTments Samples", f"{ml_stats['total_samples']:,}", "Causal sequential pairs", "#2563EB"),
            (m6, "RF Test Accuracy", rf_acc_txt, rf_auc_txt, "#16A34A"),
        ]
        for col, lbl, val, sub, color in verified_cards:
            col.markdown(
                f"""
                <div class="sr-kpi-card" style="border-top-color:{color};text-align:center;">
                    <div class="sr-kpi-label">{esc(lbl)}</div>
                    <div class="sr-kpi-value" style="font-size:1.45rem;">{esc(val)}</div>
                    <div class="sr-kpi-sub">{esc(sub)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # About section
    if section == "about":
        st.markdown("---")
        a1, a2 = st.columns(2)
        with a1:
            st.markdown(
                """
                <div class="sr-card">
                    <h3 style="margin-top:0;color:#172554;">About SmartRecall AI</h3>
                    <p style="color:#475569;font-size:0.93rem;line-height:1.6;">
                        SmartRecall AI combines supervised machine learning trained on the
                        <b>ASSISTments Skill Builder 2009–2010</b> dataset with a configurable NetworkX
                        prerequisite graph and a SQLite-backed learning workflow.
                    </p>
                    <p style="color:#475569;font-size:0.93rem;line-height:1.6;margin-bottom:0;">
                        <b>Transparency Notice:</b> Predicted probabilities estimate future quiz correctness
                        from historical learning interactions. They are not direct biological measurements
                        of human memory.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with a2:
            st.markdown(
                f"""
                <div class="sr-card">
                    <h3 style="margin-top:0;color:#172554;">Verified Dataset &amp; Stack</h3>
                    <ul style="color:#475569;font-size:0.92rem;line-height:1.65;margin:0;padding-left:1.2rem;">
                        <li><b>Raw CSV Rows:</b> {ml_stats['raw_rows']:,} (ASSISTments Skill Builder)</li>
                        <li><b>Cleaned Interactions:</b> {ml_stats['cleaned_rows']:,}</li>
                        <li><b>Models:</b> Random Forest (Primary) &amp; Logistic Regression (Baseline)</li>
                        <li><b>Stack:</b> Python, Streamlit, Scikit-learn, NetworkX, Plotly, SQLite</li>
                        <li><b>Security:</b> PBKDF2-HMAC-SHA256 hashing &amp; student-level data isolation</li>
                    </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # 6. Footer
    st.markdown(
        """
        <div class="sr-footer">
            <div class="sr-footer-grid">
                <div>
                    <h4 style="margin:0 0 0.4rem 0;">🧠 SmartRecall AI</h4>
                    <p style="font-size:0.86rem;color:#CBD5E1;margin:0;line-height:1.5;">
                        Learn Smarter. Remember Longer. A transparent, data-grounded educational
                        intelligence platform powered by Random Forest predictions and prerequisite graphs.
                    </p>
                </div>
                <div>
                    <h4 style="margin:0 0 0.4rem 0;font-size:0.92rem;">Platform</h4>
                    <div style="font-size:0.83rem;line-height:1.8;">About · Features<br>Knowledge Graph · Quizzes<br>Revision Planner</div>
                </div>
                <div>
                    <h4 style="margin:0 0 0.4rem 0;font-size:0.92rem;">Learning Tools</h4>
                    <div style="font-size:0.83rem;line-height:1.8;">Performance Prediction<br>Revision Planner<br>Learning Recovery</div>
                </div>
                <div>
                    <h4 style="margin:0 0 0.4rem 0;font-size:0.92rem;">Contact</h4>
                    <div style="font-size:0.83rem;line-height:1.8;">support@smartrecall.edu<br>Student Learning Platform<br>© 2026 SmartRecall AI</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if not user:
        f1, f2, _ = st.columns([1.1, 1.2, 3.5])
        if f1.button("Login", key="foot_login", use_container_width=True):
            st.session_state["nav_page"] = "Login"
            st.rerun()
        if f2.button("Create Account", key="foot_reg", type="primary", use_container_width=True):
            st.session_state["nav_page"] = "Register"
            st.rerun()
