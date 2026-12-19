# SmartRecall AI
**Learn Smarter. Remember Longer.**

SmartRecall AI is a **student-only** adaptive educational technology platform built with Python, Streamlit, Scikit-learn, Pandas, Plotly, NetworkX, and SQLite. It implements the closed-loop learning cycle:

`Predict → Identify → Recommend → Revise → Test → Improve`

---

## Student Workspace (10 Sidebar Items)

1. **Student Dashboard** — Personalized greeting, 6 dynamic KPI cards, date/subject filters, 5 interactive Plotly charts, daily tasks, recommended concepts, activity timeline, improvement tracker, and searchable quiz history.
2. **Subject & Concept Explorer** — Subject cards, topic/difficulty filters, alias-aware concept search (e.g., `3NF`, `ACID`, `LIFO`, `BST`, `BFS`), concept details, and study guides.
3. **Quiz** — Configurable assessment setup, one-question-at-a-time navigation, optional timer, hints, submit confirmation, atomic duplicate-safe persistence, and explanations.
4. **Performance Prediction** — Random Forest future quiz correctness forecasts, ensemble confidence scores, deterministic baseline fallbacks for new concepts, risk distribution, feature importances, and prediction history.
5. **Revision Planner** — 7-day calendar view, Upcoming / Overdue / Completed tabs, search & priority filters, and SQLite-persisted actions (*Start*, *Mark Complete*, *Reschedule*, *View Concept*, *Follow-Up Quiz*).
6. **Learning Recovery** — Concept-scoped 7-step remediation with weak prerequisite root-cause alerts, explanations, practice items, duplicate-safe follow-up quiz, and pre/post accuracy tracking.
7. **Concept Dependency Graph** — Interactive NetworkX DAG explorer with pan/zoom, Hierarchical/Force-Directed layouts, alias search, and weak prerequisite/dependent highlighting.
8. **My Profile** — Account summary, learning KPIs, and persistent Full Name / Email editing.
9. **Settings** — Secure password change (with independent Show Password checkboxes), notification preferences, daily question goal, and workspace theme selector.
10. **Logout** — Revokes persistent remember-me token and returns to the public homepage.

---

## Verified Dataset & ML Pipeline (ASSISTments Skill Builder 2009–2010)
- **Raw Dataset:** `525,534` rows × `30` columns (`data/raw/skill_builder_data.csv`, no wall-clock timestamps; ordered by `order_id`).
- **Cleaned Dataset:** `338,001` rows (`4,163` students, `123` skills, `65.33%` accuracy).
- **Random Forest (Primary, 18 strictly causal features, zero target leakage):**
  - Chronological Test (`56,300` rows): Accuracy **`73.13%`**, F1 **`0.8158`**, ROC-AUC **`0.7553`**.
  - Unseen-Student Test (`56,876` rows): Accuracy **`73.18%`**, F1 **`0.8172`**, ROC-AUC **`0.7477`**.

---

## Setup & Execution

```bash
cd SmartRecall_AI
pip install -r requirements.txt

# Run automated pytest suite
pytest -v

# Launch SmartRecall AI
streamlit run app.py
```

### Demo Student Account (Evaluation Only)
- **Email:** `aarav.demo@smartrecall.edu` (or username `demo_student`)
- **Password:** `Student@123`
