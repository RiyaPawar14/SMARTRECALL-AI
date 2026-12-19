"""
Screen 7: AI Prediction Center.
Displays Random Forest future correctness probabilities, model confidence,
explicit insufficient-history fallback labelling, risk distribution chart,
prediction history timeline, feature importances, and validated benchmarks.
"""
from __future__ import annotations

from typing import Any, Dict

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from components.ui import render_kpi_card, render_page_header
from database import db
from modules.search_utils import search_records
from recommendations.revision_engine import RevisionEngine


def render_ai_prediction_dashboard(user: Dict[str, Any], engine: RevisionEngine) -> None:
    render_page_header(
        "Performance Prediction",
        "Inspect concept-level future quiz correctness forecasts, ensemble confidence, risk tiers, and model drivers.",
        badge_text="RANDOM FOREST · ASSISTMENTS 2009–2010",
    )

    # Required transparency disclaimer
    st.info(
        "These predictions estimate future quiz performance based on historical learning interactions. "
        "They are not direct measurements of human memory."
    )

    c_ref, c_note = st.columns([1.2, 3])
    if c_ref.button("🔄 Refresh & Log Predictions", type="primary", key="pred_refresh_btn", use_container_width=True):
        engine.evaluate_and_recommend(user["student_id"], persist=True)
        st.success("Updated predictions saved to prediction history in SQLite!")
        st.rerun()

    eval_out = engine.evaluate_and_recommend(user["student_id"], persist=False)
    preds = eval_out["predictions"]

    low_risk = [p for p in preds if p["risk_level"] == "LOW RISK"]
    med_risk = [p for p in preds if p["risk_level"] == "MEDIUM RISK"]
    high_risk = [p for p in preds if p["risk_level"] == "HIGH RISK"]
    studied_count = sum(1 for p in preds if p["attempts"] > 0)
    fallback_count = sum(1 for p in preds if p.get("is_fallback"))

    if studied_count == 0:
        c_note.warning(
            "Insufficient historical data for personalized ML predictions. "
            "Deterministic curriculum baseline priors are displayed below (never random predictions)."
        )
    elif fallback_count > 0:
        c_note.caption(
            f"{studied_count} concepts have quiz history. {fallback_count} concept(s) use the clearly labelled "
            "deterministic baseline prior fallback due to insufficient history."
        )

    avg_prob = sum(p["predicted_probability"] for p in preds) / len(preds) * 100.0 if preds else 0.0
    avg_conf = sum(p.get("confidence_score", 0.3) for p in preds) / len(preds) * 100.0 if preds else 0.0

    k1, k2, k3, k4, k5 = st.columns(5)
    render_kpi_card(k1, "Low-Risk Concepts", str(len(low_risk)), "Predicted ≥ 75%", "#16A34A")
    render_kpi_card(k2, "Medium-Risk Concepts", str(len(med_risk)), "Predicted 55–74%", "#F59E0B")
    render_kpi_card(k3, "High-Risk Concepts", str(len(high_risk)), "Predicted < 55%", "#DC2626")
    render_kpi_card(k4, "Mean Forecast Prob", f"{avg_prob:.1f}%", f"Across {len(preds)} concepts", "#2563EB")
    render_kpi_card(k5, "Avg Model Confidence", f"{avg_conf:.0f}%", "RF tree agreement", "#8B5CF6")

    st.write("")

    # Filters & Search
    subjects = sorted({p["subject_name"] for p in preds})
    f1, f2, f3, f4 = st.columns([1.2, 1.2, 1.6, 0.7])
    subj_filter = f1.selectbox("Subject", ["All Subjects"] + subjects, key="pred_subj_filter")
    risk_filter = f2.selectbox(
        "Risk / History Filter",
        ["All Concepts", "Attempted Only", "HIGH RISK", "MEDIUM RISK", "LOW RISK", "Fallback Only"],
        key="pred_risk_filter",
    )
    search_q = f3.text_input("Search Concepts", placeholder="Filter by concept or method...", key="pred_search")
    if f4.button("Clear", key="pred_clear_btn", use_container_width=True):
        for k in ("pred_subj_filter", "pred_risk_filter", "pred_search"):
            st.session_state.pop(k, None)
        st.rerun()

    filtered = [
        p for p in preds
        if (subj_filter == "All Subjects" or p["subject_name"] == subj_filter)
        and (
            risk_filter == "All Concepts"
            or (risk_filter == "Attempted Only" and p["attempts"] > 0)
            or (risk_filter == "Fallback Only" and p.get("is_fallback"))
            or (risk_filter in ("HIGH RISK", "MEDIUM RISK", "LOW RISK") and p["risk_level"] == risk_filter)
        )
    ]
    filtered = search_records(filtered, search_q, ["concept_name", "subject_name", "prediction_method"])

    # Charts Row: Probability Bar Chart + Risk Distribution Donut
    ch_left, ch_right = st.columns([1.45, 1])
    with ch_left:
        if not filtered:
            st.info("No concepts match the current filter.")
        else:
            df_view = pd.DataFrame(filtered)
            df_view["Predicted Prob (%)"] = (df_view["predicted_probability"] * 100.0).round(1)
            df_view["Historical Accuracy (%)"] = df_view["historical_accuracy"].apply(
                lambda x: round(x * 100.0, 1) if pd.notna(x) else None
            )
            df_view["Confidence (%)"] = (df_view["confidence_score"] * 100.0).round(0)
            color_map = {"HIGH RISK": "#DC2626", "MEDIUM RISK": "#F59E0B", "LOW RISK": "#16A34A"}
            fig = px.bar(
                df_view.sort_values("Predicted Prob (%)"),
                x="Predicted Prob (%)",
                y="concept_name",
                color="risk_level",
                color_discrete_map=color_map,
                orientation="h",
                hover_data=["subject_name", "attempts", "Historical Accuracy (%)", "Confidence (%)", "prediction_method"],
                title="Concept-Level Predicted Future Quiz Correctness Probability",
            )
            fig.add_vline(x=55, line_dash="dash", line_color="#DC2626", annotation_text="High Risk (55%)")
            fig.add_vline(x=75, line_dash="dash", line_color="#16A34A", annotation_text="Low Risk (75%)")
            fig.update_layout(
                height=max(360, len(df_view) * 25),
                xaxis=dict(range=[0, 105]),
                yaxis_title="",
                plot_bgcolor="#F8FAFC",
                paper_bgcolor="#FFFFFF",
            )
            st.plotly_chart(fig, use_container_width=True)

    with ch_right:
        fig_dist = go.Figure(
            data=[
                go.Pie(
                    labels=["Low Risk", "Medium Risk", "High Risk"],
                    values=[len(low_risk), len(med_risk), len(high_risk)],
                    hole=0.58,
                    marker_colors=["#16A34A", "#F59E0B", "#DC2626"],
                    textinfo="label+value",
                )
            ]
        )
        fig_dist.update_layout(
            title="Overall Risk Distribution",
            height=300,
            showlegend=True,
            margin=dict(l=10, r=10, t=48, b=10),
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_dist, use_container_width=True)

        metrics = engine.predictor.get_model_metrics()
        if metrics:
            rf_c = metrics.get("random_forest_chronological", {})
            lr_c = metrics.get("logistic_regression_chronological", {})
            rf_u = metrics.get("random_forest_unseen_students", {})
            st.markdown(
                f"""
                <div class="sr-card">
                    <h4 style="margin-top:0;color:#172554;">Validated Model Benchmarks</h4>
                    <div style="font-size:0.84rem;color:#334155;line-height:1.65;">
                        <b>Chronological Test (future 20%):</b><br>
                        • Random Forest: Acc <b>{rf_c.get('accuracy',0)*100:.2f}%</b> · AUC <b>{rf_c.get('roc_auc',0):.4f}</b><br>
                        • Logistic Reg.: Acc <b>{lr_c.get('accuracy',0)*100:.2f}%</b> · AUC <b>{lr_c.get('roc_auc',0):.4f}</b><br>
                        <b>Unseen-Student Test (20% held-out users):</b><br>
                        • Random Forest: Acc <b>{rf_u.get('accuracy',0)*100:.2f}%</b> · AUC <b>{rf_u.get('roc_auc',0):.4f}</b>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # Concept Performance Table
    if filtered:
        st.markdown("#### Concept Prediction & Confidence Table")
        df_tbl = pd.DataFrame(filtered)
        df_tbl["Pred. Prob (%)"] = (df_tbl["predicted_probability"] * 100.0).round(1)
        df_tbl["Hist. Accuracy (%)"] = df_tbl["historical_accuracy"].apply(
            lambda x: f"{x*100:.1f}%" if pd.notna(x) else "Insufficient data"
        )
        df_tbl["Confidence"] = df_tbl.apply(
            lambda r: f"{r['confidence_label']} ({r['confidence_score']*100:.0f}%)", axis=1
        )
        st.dataframe(
            df_tbl[[
                "subject_name", "concept_name", "attempts", "Hist. Accuracy (%)",
                "Pred. Prob (%)", "risk_level", "Confidence", "prediction_method",
            ]].rename(
                columns={
                    "subject_name": "Subject",
                    "concept_name": "Concept",
                    "attempts": "Attempts",
                    "risk_level": "Risk Tier",
                    "prediction_method": "Method",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )

    st.markdown("---")
    tab_fi, tab_hist = st.tabs(["📊 Important Prediction Features", "📈 Prediction History"])

    with tab_fi:
        fi = engine.predictor.get_feature_importances()
        if not fi:
            st.info("Feature importances metadata unavailable.")
        else:
            df_fi = pd.DataFrame(fi[:12][::-1])
            fig_fi = px.bar(
                df_fi,
                x="importance",
                y="feature",
                orientation="h",
                title="Top 12 Predictive Features (Random Forest Gini Importance)",
                color_discrete_sequence=["#8B5CF6"],
            )
            fig_fi.update_layout(height=380, yaxis_title="", xaxis_title="Importance", plot_bgcolor="#F8FAFC")
            st.plotly_chart(fig_fi, use_container_width=True)

    with tab_hist:
        hist_rows = db.get_prediction_history(user["student_id"], limit=300)
        if not hist_rows:
            st.info("No historical predictions logged yet. Click **Refresh & Log Predictions** or submit a quiz.")
        else:
            df_h = pd.DataFrame(hist_rows)
            df_h["Predicted Prob (%)"] = (df_h["predicted_probability"] * 100.0).round(1)
            fig_h = px.line(
                df_h,
                x="predicted_at",
                y="Predicted Prob (%)",
                color="concept_name",
                markers=True,
                title="Logged Prediction Trajectory Over Time",
            )
            fig_h.update_layout(height=360, yaxis=dict(range=[0, 105]), xaxis_title="Timestamp (UTC)")
            st.plotly_chart(fig_h, use_container_width=True)
            st.dataframe(
                df_h[["predicted_at", "subject_name", "concept_name", "Predicted Prob (%)", "risk_level", "attempt_count", "model_source"]].tail(30).iloc[::-1].rename(
                    columns={
                        "predicted_at": "Logged At (UTC)",
                        "subject_name": "Subject",
                        "concept_name": "Concept",
                        "risk_level": "Risk",
                        "attempt_count": "Attempts",
                        "model_source": "Source",
                    }
                ),
                use_container_width=True,
                hide_index=True,
            )
