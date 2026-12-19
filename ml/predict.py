"""
Reusable prediction module for SmartRecall AI.
Loads the trained Random Forest classifier and builds feature vectors from
student learning history to predict future quiz correctness probabilities,
ensemble confidence, and retention-risk tiers.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config


class RetentionPredictor:
    """Predicts future quiz performance probability, model confidence, and retention-risk proxy."""

    def __init__(self) -> None:
        self.model = None
        self.feature_columns: List[str] = []
        self.metadata: Dict[str, Any] = {}
        self.loaded = False
        self._load_artifacts()

    def _load_artifacts(self) -> None:
        if config.RF_MODEL_PATH.exists() and config.FEATURE_COLUMNS_PATH.exists():
            self.model = joblib.load(config.RF_MODEL_PATH)
            self.feature_columns = json.loads(
                config.FEATURE_COLUMNS_PATH.read_text(encoding="utf-8")
            )
            if config.MODEL_METADATA_PATH.exists():
                self.metadata = json.loads(
                    config.MODEL_METADATA_PATH.read_text(encoding="utf-8")
                )
            self.loaded = True

    @staticmethod
    def classify_risk(probability: float) -> str:
        """Classify predicted future correctness probability into a risk tier."""
        if probability < config.RISK_THRESHOLDS["HIGH_MAX"]:
            return "HIGH RISK"
        if probability < config.RISK_THRESHOLDS["MEDIUM_MAX"]:
            return "MEDIUM RISK"
        return "LOW RISK"

    def build_feature_dict(
        self,
        student_attempts: List[Dict[str, Any]],
        concept_attempts: List[Dict[str, Any]],
        concept_difficulty: Optional[float] = None,
    ) -> Dict[str, float]:
        """
        Build a single feature dictionary matching feature_columns.json from
        a student's prior quiz attempts stored in SQLite.
        """
        global_prior = float(self.metadata.get("global_train_accuracy", 0.68))
        concept_baseline = float(
            concept_difficulty if concept_difficulty is not None else global_prior
        )

        if not student_attempts:
            return {
                "prev_correct": concept_baseline,
                "hist_student_accuracy": concept_baseline,
                "hist_student_interactions": 0.0,
                "recent_accuracy_5": concept_baseline,
                "recent_streak": 0.0,
                "hist_concept_accuracy": concept_baseline,
                "has_seen_concept": 0.0,
                "prev_concept_opportunities": 0.0,
                "prev_attempts": 1.0,
                "hist_avg_attempts": 1.0,
                "prev_hint_count": 0.0,
                "hist_avg_hints": 0.0,
                "prev_hint_ratio": 0.0,
                "hist_avg_hint_ratio": 0.0,
                "prev_response_time_ms": 20000.0,
                "hist_avg_response_time_ms": 20000.0,
                "hist_first_action_hint_rate": 0.0,
                "concept_baseline_accuracy": concept_baseline,
            }

        n_total = len(student_attempts)
        correct_vals = [float(a.get("is_correct", a.get("correct", 0))) for a in student_attempts]
        attempt_vals = [float(a.get("attempt_number", 1)) for a in student_attempts]
        hint_vals = [float(a.get("hint_count", 0)) for a in student_attempts]
        rt_vals = [
            min(float(a.get("response_time_ms", 20000.0)), float(config.MAX_RESPONSE_TIME_MS))
            for a in student_attempts
        ]

        hist_acc = sum(correct_vals) / n_total
        recent_5 = correct_vals[-5:]
        recent_acc = sum(recent_5) / len(recent_5)

        streak = 0.0
        last_val = correct_vals[-1]
        for val in reversed(correct_vals):
            if val == last_val:
                streak += 1.0 if last_val == 1.0 else -1.0
            else:
                break

        if concept_attempts:
            c_correct = [float(a.get("is_correct", a.get("correct", 0))) for a in concept_attempts]
            hist_concept_acc = sum(c_correct) / len(c_correct)
            has_seen = 1.0
            prev_opps = float(len(c_correct))
        else:
            hist_concept_acc = hist_acc
            has_seen = 0.0
            prev_opps = 0.0

        return {
            "prev_correct": correct_vals[-1],
            "hist_student_accuracy": hist_acc,
            "hist_student_interactions": float(n_total),
            "recent_accuracy_5": recent_acc,
            "recent_streak": streak,
            "hist_concept_accuracy": hist_concept_acc,
            "has_seen_concept": has_seen,
            "prev_concept_opportunities": prev_opps,
            "prev_attempts": attempt_vals[-1],
            "hist_avg_attempts": sum(attempt_vals) / n_total,
            "prev_hint_count": hint_vals[-1],
            "hist_avg_hints": sum(hint_vals) / n_total,
            "prev_hint_ratio": min(hint_vals[-1] / 3.0, 1.0),
            "hist_avg_hint_ratio": min((sum(hint_vals) / n_total) / 3.0, 1.0),
            "prev_response_time_ms": rt_vals[-1],
            "hist_avg_response_time_ms": sum(rt_vals) / n_total,
            "hist_first_action_hint_rate": sum(1.0 for h in hint_vals if h > 0) / n_total,
            "concept_baseline_accuracy": concept_baseline,
        }

    def _compute_rf_confidence(self, row_df: pd.DataFrame) -> float:
        """Compute ensemble agreement across Random Forest trees (1 - 2 * std of tree probs)."""
        if self.model is None or not hasattr(self.model, "estimators_"):
            return 0.65
        arr = row_df.to_numpy(dtype=np.float64)
        tree_probs = np.array(
            [float(est.predict_proba(arr)[0, 1]) for est in self.model.estimators_],
            dtype=np.float64,
        )
        std = float(np.std(tree_probs))
        return max(0.25, min(0.98, 1.0 - 2.0 * std))

    def predict_concept_performance(
        self,
        student_attempts: List[Dict[str, Any]],
        concept_attempts: List[Dict[str, Any]],
        concept_difficulty: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Predict probability of answering a future question correctly on a concept.
        Explicitly handles insufficient historical data with deterministic baseline fallback.
        """
        features = self.build_feature_dict(
            student_attempts=student_attempts,
            concept_attempts=concept_attempts,
            concept_difficulty=concept_difficulty,
        )

        n_student = len(student_attempts)
        n_concept = len(concept_attempts)
        min_hist = config.MIN_HISTORY_FOR_PERSONALIZED_PRED

        # Cold-start / insufficient historical data fallback (deterministic, never random)
        if n_student == 0 or (n_concept == 0 and n_student < min_hist):
            baseline = float(features["concept_baseline_accuracy"])
            prob = max(0.05, min(0.95, baseline))
            risk = self.classify_risk(prob)
            return {
                "predicted_probability": prob,
                "risk_level": risk,
                "confidence_score": 0.30,
                "confidence_label": "Low (Insufficient Historical Data)",
                "history_status": "insufficient",
                "is_fallback": True,
                "prediction_method": "Deterministic Baseline Prior Fallback",
                "features_used": features,
                "model_source": "Baseline Prior Fallback (insufficient historical data)",
            }

        if self.loaded and self.model is not None:
            row_df = pd.DataFrame([[features[c] for c in self.feature_columns]], columns=self.feature_columns)
            prob = float(self.model.predict_proba(row_df)[0, 1])
            conf_score = self._compute_rf_confidence(row_df)
            if n_concept < min_hist:
                history_status = "limited"
                conf_score = min(conf_score, 0.62)
                conf_label = "Moderate (Limited Concept History)"
            else:
                history_status = "sufficient"
                conf_label = (
                    "High" if conf_score >= 0.78 else "Moderate" if conf_score >= 0.58 else "Low"
                )
            source = "RandomForestClassifier (trained on ASSISTments 2009-2010)"
            method = "Random Forest Ensemble"
            is_fallback = False
        else:
            prob = float(0.6 * features["hist_concept_accuracy"] + 0.4 * features["concept_baseline_accuracy"])
            conf_score = 0.40
            conf_label = "Low (Heuristic Fallback)"
            history_status = "insufficient"
            source = "Fallback heuristic (model file missing)"
            method = "Deterministic Heuristic Fallback"
            is_fallback = True

        prob = max(0.01, min(0.99, prob))
        risk = self.classify_risk(prob)

        return {
            "predicted_probability": prob,
            "risk_level": risk,
            "confidence_score": round(float(conf_score), 3),
            "confidence_label": conf_label,
            "history_status": history_status,
            "is_fallback": is_fallback,
            "prediction_method": method,
            "features_used": features,
            "model_source": source,
        }

    def get_feature_importances(self) -> List[Dict[str, Any]]:
        """Return feature importances from model metadata."""
        return list(self.metadata.get("feature_importances", []))

    def get_model_metrics(self) -> Dict[str, Any]:
        """Return evaluation metrics stored during model training."""
        return dict(self.metadata.get("metrics", {}))
