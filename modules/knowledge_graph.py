"""
Screen 10: Interactive Knowledge Dependency Graph Explorer.
Uses NetworkX DAG logic and Plotly interactive pan/zoom visualization with
searchable concepts (including aliases), weak prerequisite highlighting,
dependent concept highlighting, and interactive node details.
"""
from __future__ import annotations

from typing import Any, Dict, Set

import streamlit as st

from components.ui import esc, render_empty_state, render_page_header
from database import db
from modules.search_utils import normalize_query, parse_aliases, search_concepts
from recommendations.revision_engine import RevisionEngine


def render_knowledge_graph(user: Dict[str, Any], engine: RevisionEngine) -> None:
    render_page_header(
        "Concept Dependency Graph",
        "Explore prerequisite relationships across subjects, trace weak foundations, and inspect dependent topics.",
        badge_text="NETWORKX DIRECTED ACYCLIC GRAPH",
    )

    st.info(
        "**Curriculum vs. Dataset Distinction:** The prerequisite relationships visualized here are "
        "**configurable engineering curriculum dependencies** stored in SQLite (DBMS, Data Structures, AI). "
        "They are distinct from raw **ASSISTments dataset skill identifiers** used to train the Random Forest model."
    )

    subjects = db.get_subjects()
    all_concepts = db.get_concepts()
    if not all_concepts:
        render_empty_state(
            "No Concepts Configured",
            "Add subjects and concepts in the Subject & Concept Explorer to build your knowledge graph.",
            action_label="Open Concept Explorer",
            target_page="Subject & Concept Explorer",
            key="kg_empty_btn",
        )
        return

    eval_out = engine.evaluate_and_recommend(user["student_id"], persist=False)
    perf_map = eval_out["concept_performance"]

    # Controls bar
    c1, c2, c3, c4 = st.columns([1.2, 1.3, 1.0, 0.7])
    subj_options = ["All Subjects"] + [s["subject_name"] for s in subjects]
    selected_subject = c1.selectbox("Subject Scope", subj_options, key="kg_subject_scope")
    search_q = c2.text_input(
        "Search Concepts (name or alias)",
        placeholder="e.g., BST, ACID, 3NF, BFS...",
        key="kg_search_query",
    )
    layout_mode = c3.selectbox(
        "Graph Layout",
        ["Hierarchical DAG", "Force-Directed"],
        key="kg_layout_mode",
    )
    if c4.button("Clear", key="kg_clear_btn", use_container_width=True):
        st.session_state.pop("kg_search_query", None)
        st.session_state.pop("kg_selected_cid", None)
        st.rerun()

    scoped_concepts = (
        all_concepts if selected_subject == "All Subjects"
        else [c for c in all_concepts if c["subject_name"] == selected_subject]
    )
    matched = search_concepts(scoped_concepts, search_q)
    norm_q = normalize_query(search_q)
    highlight_ids: Set[int] = {c["concept_id"] for c in matched} if norm_q else set()

    if norm_q and not matched:
        st.warning(f"No concepts matched '{search_q}'. Try another keyword or clear the search filter.")

    # Node selector synced with session state
    c_by_id = {c["concept_id"]: c for c in scoped_concepts}
    c_ids = [c["concept_id"] for c in scoped_concepts]
    default_cid = st.session_state.get("kg_selected_cid")
    if default_cid not in c_by_id:
        default_cid = matched[0]["concept_id"] if (norm_q and matched) else (c_ids[0] if c_ids else None)

    selected_cid = st.selectbox(
        "Inspect Concept Node (highlights weak prerequisites in red & dependents in purple)",
        options=c_ids,
        index=c_ids.index(default_cid) if default_cid in c_ids else 0,
        format_func=lambda cid: f"{c_by_id[cid]['concept_name']} ({c_by_id[cid]['subject_name']})",
        key="kg_node_dropdown",
    )
    st.session_state["kg_selected_cid"] = selected_cid

    # Render interactive Plotly graph with pan/zoom modebar
    fig = engine.dep_engine.build_subject_graph_figure(
        subject_name=selected_subject,
        concept_performance=perf_map,
        selected_concept_id=selected_cid,
        highlight_ids=highlight_ids,
        layout_mode=layout_mode,
    )
    chart_event = st.plotly_chart(
        fig,
        use_container_width=True,
        config={"scrollZoom": True, "displayModeBar": True},
        on_select="rerun",
        key=f"kg_plot_{selected_subject}_{layout_mode}",
    )

    # Sync clicked node back to selected concept if supported by Streamlit event
    if chart_event and hasattr(chart_event, "selection"):
        pts = getattr(chart_event.selection, "points", None) or []
        if pts:
            custom = pts[0].get("customdata")
            if isinstance(custom, int) and custom in c_by_id and custom != st.session_state.get("kg_selected_cid"):
                st.session_state["kg_selected_cid"] = custom
                st.rerun()

    st.caption(
        "Node fill: 🟢 Low Risk (≥75%) · 🟡 Medium Risk (55–74%) · 🔴 High Risk (<55%) · 🟣 Not yet attempted | "
        "Border highlight: **Navy** = Selected · **Red** = Weak/Unpracticed Prerequisite · **Purple** = Dependent Concept"
    )

    # Node Detail Panel
    if selected_cid is not None and selected_cid in c_by_id:
        c = c_by_id[selected_cid]
        c_perf = perf_map.get(selected_cid, {})
        attempts = int(c_perf.get("attempts", 0))
        acc = c_perf.get("historical_accuracy")
        prob = c_perf.get("predicted_probability")
        risk = c_perf.get("risk_level", "MEDIUM RISK")
        badge_cls = "badge-high" if risk == "HIGH RISK" else "badge-medium" if risk == "MEDIUM RISK" else "badge-low"
        acc_str = f"{acc*100:.1f}%" if acc is not None else "No attempts yet"
        prob_str = f"{prob*100:.1f}%" if prob is not None else "Insufficient data"
        aliases = parse_aliases(c.get("aliases"))
        alias_html = (
            f"<p style='font-size:0.82rem;color:#64748B;'><b>Aliases:</b> {esc(', '.join(aliases))}</p>"
            if aliases else ""
        )

        col_info, col_links = st.columns([1.4, 1])
        with col_info:
            st.markdown(
                f"""
                <div class="sr-card">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <h3 style="margin:0;color:#172554;">{esc(c['concept_name'])}</h3>
                        <span class="{badge_cls}">{esc(risk)}</span>
                    </div>
                    <p style="font-size:0.84rem;color:#64748B;margin:0.2rem 0 0.5rem 0;">Subject: {esc(c['subject_name'])} · Est. {int(c['estimated_minutes'])} mins</p>
                    <p style="font-size:0.93rem;color:#172033;margin-bottom:0.45rem;">{esc(c['description'])}</p>
                    {alias_html}
                    <div style="display:flex;gap:18px;font-size:0.88rem;padding-top:0.5rem;border-top:1px solid #E2E8F0;">
                        <span><b>Attempts:</b> {attempts}</span>
                        <span><b>Accuracy:</b> {esc(acc_str)}</span>
                        <span><b>Predicted:</b> {esc(prob_str)}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            a1, a2, a3 = st.columns(3)
            if a1.button("📖 Open in Explorer", key=f"kg_exp_{selected_cid}", use_container_width=True):
                st.session_state["explorer_subject_name"] = c["subject_name"]
                st.session_state["explorer_concept_name"] = c["concept_name"]
                st.session_state["nav_page"] = "Subject & Concept Explorer"
                st.rerun()
            if a2.button("📝 Start Quiz", key=f"kg_quiz_{selected_cid}", type="primary", use_container_width=True):
                st.session_state["quiz_subject_id"] = c["subject_id"]
                st.session_state["quiz_concept_id"] = selected_cid
                st.session_state["nav_page"] = "Quiz"
                st.rerun()
            if a3.button("🛠️ Open Recovery", key=f"kg_rec_{selected_cid}", use_container_width=True):
                st.session_state["selected_recovery_concept_id"] = selected_cid
                st.session_state["nav_page"] = "Learning Recovery"
                st.rerun()

        with col_links:
            weak_prereqs = engine.dep_engine.find_weak_prerequisites(selected_cid, perf_map)
            direct_prereqs = engine.dep_engine.get_direct_prerequisites(selected_cid)
            dependents = engine.dep_engine.get_dependent_concepts(selected_cid)
            with st.container(border=True):
                st.markdown("**Direct Prerequisites**")
                if not direct_prereqs:
                    st.caption("None — Foundational concept.")
                else:
                    for p in direct_prereqs:
                        is_weak = any(w["concept_id"] == p["concept_id"] for w in weak_prereqs)
                        tag = "🔴 Weak/Unpracticed" if is_weak else "🟢 Ready"
                        st.markdown(f"- **{p['concept_name']}** ({tag})")

                st.markdown("**Dependent Concepts Unlocked**")
                if not dependents:
                    st.caption("Capstone concept (no downstream dependents).")
                else:
                    for d in dependents:
                        st.markdown(f"- **{d['concept_name']}**")

                if weak_prereqs:
                    st.warning(
                        f"**Recommended Focus:** Review **{weak_prereqs[0]['concept_name']}** before advancing."
                    )
