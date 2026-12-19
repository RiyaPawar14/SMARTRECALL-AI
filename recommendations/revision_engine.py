"""
Personalized Revision Recommendation Engine for SmartRecall AI.
Combines ML predicted future performance, historical accuracy, attempts,
time since last learning activity, revision history, and prerequisite performance
to generate dynamic, actionable revision schedules.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config
from database import db
from ml.predict import RetentionPredictor
from recommendations.dependency_engine import DependencyEngine


def _days_since(iso_ts: Optional[str]) -> Optional[float]:
    if not iso_ts:
        return None
    try:
        dt = datetime.strptime(iso_ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - dt
        return max(0.0, delta.total_seconds() / 86400.0)
    except ValueError:
        return None


class RevisionEngine:
    """Evaluates student concept state and produces personalized revision plans."""

    def __init__(
        self,
        predictor: Optional[RetentionPredictor] = None,
        dependency_engine: Optional[DependencyEngine] = None,
        db_path: Optional[Path] = None,
    ) -> None:
        self.db_path = db_path
        self.predictor = predictor or RetentionPredictor()
        self.dep_engine = dependency_engine or DependencyEngine(db_path=db_path)

    def evaluate_and_recommend(
        self,
        student_id: int,
        persist: bool = True,
    ) -> Dict[str, Any]:
        """
        Compute ML predictions across all concepts for `student_id`, inspect
        prerequisite dependencies and revision history, and generate personalized
        recommendations.
        """
        self.dep_engine.reload()
        all_attempts = db.get_student_attempts(student_id, db_path=self.db_path)
        concept_stats = db.get_student_concept_stats(student_id, db_path=self.db_path)
        revisions = db.get_revision_history(student_id, db_path=self.db_path)

        # Group attempts & recent revisions by concept
        attempts_by_concept: Dict[int, List[Dict[str, Any]]] = {}
        for att in all_attempts:
            attempts_by_concept.setdefault(att["concept_id"], []).append(att)

        latest_revision_by_concept: Dict[int, str] = {}
        for rev in revisions:
            cid = rev["concept_id"]
            if cid not in latest_revision_by_concept:
                latest_revision_by_concept[cid] = rev["completed_at"]

        concept_performance: Dict[int, Dict[str, Any]] = {}
        predictions_list: List[Dict[str, Any]] = []

        # Step 1: Run ML model for each concept
        for row in concept_stats:
            cid = row["concept_id"]
            c_attempts = attempts_by_concept.get(cid, [])
            pred = self.predictor.predict_concept_performance(
                student_attempts=all_attempts,
                concept_attempts=c_attempts,
                concept_difficulty=row["difficulty_level"],
            )
            days_ago = _days_since(row["last_attempted_at"])
            rev_days_ago = _days_since(latest_revision_by_concept.get(cid))

            # Subtle decay adjustment only for scheduling urgency (transparently tracked)
            prob = pred["predicted_probability"]
            risk = pred["risk_level"]

            entry = {
                **row,
                "predicted_probability": prob,
                "risk_level": risk,
                "confidence_score": pred.get("confidence_score", 0.5),
                "confidence_label": pred.get("confidence_label", "Moderate"),
                "history_status": pred.get("history_status", "insufficient"),
                "is_fallback": pred.get("is_fallback", False),
                "prediction_method": pred.get("prediction_method", "Random Forest Ensemble"),
                "model_source": pred["model_source"],
                "features_used": pred["features_used"],
                "days_since_attempt": days_ago,
                "days_since_revision": rev_days_ago,
            }
            concept_performance[cid] = entry
            predictions_list.append(entry)

            if persist and row["attempts"] > 0:
                db.save_prediction(
                    student_id=student_id,
                    concept_id=cid,
                    predicted_probability=prob,
                    risk_level=risk,
                    historical_accuracy=row["historical_accuracy"],
                    attempt_count=row["attempts"],
                    model_source=pred["model_source"],
                    db_path=self.db_path,
                )

        # Step 2: Generate recommendations across attempted concepts (and key next concepts)
        today = datetime.now(timezone.utc).date()
        recommendations_to_save: List[Dict[str, Any]] = []

        for cid, perf in concept_performance.items():
            attempts = int(perf["attempts"])
            if attempts == 0:
                continue

            prob = perf["predicted_probability"]
            acc = perf["historical_accuracy"] if perf["historical_accuracy"] is not None else 0.0
            days_ago = perf["days_since_attempt"] or 0.0
            rev_days_ago = perf["days_since_revision"]
            recently_revised = rev_days_ago is not None and rev_days_ago < 1.0

            # Check weak prerequisites if struggling
            weak_prereqs = []
            if prob < config.RISK_THRESHOLDS["MEDIUM_MAX"] or acc < 0.70:
                weak_prereqs = self.dep_engine.find_weak_prerequisites(
                    concept_id=cid,
                    concept_performance=concept_performance,
                )

            prereq_id = None
            if weak_prereqs:
                top_prereq = weak_prereqs[0]
                prereq_id = top_prereq["concept_id"]
                rec_type = "revise_prerequisite"
                priority = "HIGH"
                due = today.isoformat()
                reason = (
                    f"Struggling on {perf['concept_name']} (accuracy {acc*100:.0f}%, predicted {prob*100:.0f}%) "
                    f"while prerequisite '{top_prereq['concept_name']}' is weak ({top_prereq['reason']})."
                )
                action = f"Revise prerequisite '{top_prereq['concept_name']}' first, then retake a {perf['concept_name']} quiz."
            elif prob < config.RISK_THRESHOLDS["HIGH_MAX"] or acc < 0.55:
                rec_type = "revise_today"
                priority = "HIGH"
                due = today.isoformat()
                reason = f"High retention risk: predicted correctness {prob*100:.0f}% (historical accuracy {acc*100:.0f}%)."
                action = f"Review learning notes & practice recovery questions for {perf['concept_name']} today."
            elif prob < config.RISK_THRESHOLDS["MEDIUM_MAX"] or days_ago >= 3.0:
                if recently_revised:
                    rec_type = "follow_up_quiz"
                    priority = "MEDIUM"
                    due = (today + timedelta(days=1)).isoformat()
                    reason = f"Recently revised {perf['concept_name']}; verify improvement with a follow-up check."
                    action = f"Attempt a 3-question follow-up quiz on {perf['concept_name']}."
                else:
                    rec_type = "practice_more"
                    priority = "MEDIUM"
                    due = (today + timedelta(days=1)).isoformat()
                    reason = f"Moderate predicted performance ({prob*100:.0f}%) or {days_ago:.0f} days since last practice."
                    action = f"Practice additional questions on {perf['concept_name']} within 24 hours."
            else:
                # Low risk — check if follow-up spaced check is due (>= 7 days)
                if days_ago >= 7.0:
                    rec_type = "follow_up_quiz"
                    priority = "LOW"
                    due = (today + timedelta(days=2)).isoformat()
                    reason = f"Strong performance ({prob*100:.0f}%), but {days_ago:.0f} days elapsed since last review."
                    action = f"Complete a quick spaced check-in quiz on {perf['concept_name']}."
                else:
                    rec_type = "continue_learning"
                    priority = "LOW"
                    due = (today + timedelta(days=5)).isoformat()
                    reason = f"Low risk ({prob*100:.0f}% predicted correctness, {acc*100:.0f}% accuracy)."
                    action = f"Continue to next dependent concepts beyond {perf['concept_name']}."

            recommendations_to_save.append({
                "concept_id": cid,
                "concept_name": perf["concept_name"],
                "subject_name": perf["subject_name"],
                "recommendation_type": rec_type,
                "priority": priority,
                "reason": reason,
                "recommended_action": action,
                "prerequisite_concept_id": prereq_id,
                "due_date": due,
            })

        # Sort HIGH -> MEDIUM -> LOW then lowest probability
        priority_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        recommendations_to_save.sort(
            key=lambda r: (
                priority_rank.get(r["priority"], 3),
                concept_performance[r["concept_id"]]["predicted_probability"],
            )
        )

        if persist:
            db.replace_pending_recommendations(
                student_id=student_id,
                recs=recommendations_to_save,
                db_path=self.db_path,
            )

        # Recommend what to study next (unattempted concept whose prerequisites are satisfied, or highest priority revision)
        next_study_suggestions = self._suggest_next_concepts(concept_performance)

        return {
            "predictions": predictions_list,
            "concept_performance": concept_performance,
            "recommendations": recommendations_to_save,
            "next_study_suggestions": next_study_suggestions,
        }

    def _suggest_next_concepts(
        self,
        concept_performance: Dict[int, Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Identify unattempted concepts whose prerequisites are mastered (>= 65%), or foundational starters."""
        suggestions: List[Dict[str, Any]] = []
        for cid, perf in concept_performance.items():
            if perf["attempts"] > 0:
                continue
            prereqs = self.dep_engine.get_direct_prerequisites(cid)
            if not prereqs:
                suggestions.append({
                    "concept_id": cid,
                    "concept_name": perf["concept_name"],
                    "subject_name": perf["subject_name"],
                    "reason": "Foundational concept with no prerequisites — ready to start.",
                })
            else:
                all_ready = True
                for pr in prereqs:
                    pr_perf = concept_performance.get(pr["concept_id"], {})
                    if pr_perf.get("attempts", 0) == 0 or (pr_perf.get("historical_accuracy") or 0.0) < 0.65:
                        all_ready = False
                        break
                if all_ready:
                    prereq_names = ", ".join(p["concept_name"] for p in prereqs)
                    suggestions.append({
                        "concept_id": cid,
                        "concept_name": perf["concept_name"],
                        "subject_name": perf["subject_name"],
                        "reason": f"Prerequisites mastered ({prereq_names}) — ready to advance!",
                    })
        return suggestions[:5]

    def calculate_improvement_tracker(self, student_id: int) -> List[Dict[str, Any]]:
        """
        Compare accuracy before vs after the earliest completed revision per concept
        to answer: 'Has the student's performance improved after revision?'
        """
        revisions = db.get_revision_history(student_id, db_path=self.db_path)
        attempts = db.get_student_attempts(student_id, db_path=self.db_path)
        if not revisions:
            return []

        by_concept_rev: Dict[int, List[Dict[str, Any]]] = {}
        for r in revisions:
            by_concept_rev.setdefault(r["concept_id"], []).append(r)

        by_concept_att: Dict[int, List[Dict[str, Any]]] = {}
        for a in attempts:
            by_concept_att.setdefault(a["concept_id"], []).append(a)

        results: List[Dict[str, Any]] = []
        for cid, revs in by_concept_rev.items():
            # Use the earliest revision timestamp as the split point
            revs_sorted = sorted(revs, key=lambda x: x["completed_at"])
            split_ts = revs_sorted[0]["completed_at"]
            atts = by_concept_att.get(cid, [])

            pre = [a["is_correct"] for a in atts if a["attempted_at"] <= split_ts]
            post = [a["is_correct"] for a in atts if a["attempted_at"] > split_ts]

            pre_acc = (sum(pre) / len(pre)) if pre else revs_sorted[0].get("pre_accuracy")
            post_acc = (sum(post) / len(post)) if post else revs_sorted[-1].get("post_accuracy")

            delta = None
            if pre_acc is not None and post_acc is not None:
                delta = post_acc - pre_acc

            results.append({
                "concept_id": cid,
                "concept_name": revs_sorted[0]["concept_name"],
                "subject_name": revs_sorted[0]["subject_name"],
                "revisions_completed": len(revs),
                "last_revised_at": revs_sorted[-1]["completed_at"],
                "pre_accuracy": pre_acc,
                "post_accuracy": post_acc,
                "improvement_delta": delta,
                "post_attempts": len(post),
            })
        return results
