"""
Model evaluation utilities: metrics calculation, confusion matrix, ROC curves,
feature importance charts, and formatted text evaluation report.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Any, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)


def evaluate_classifier(
    model: Any,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    label: str,
) -> Dict[str, Any]:
    """Compute standard binary classification metrics on a test split."""
    y_pred = model.predict(X_test)
    y_prob = model.predict_proba(X_test)[:, 1]
    cm = confusion_matrix(y_test, y_pred)

    return {
        "label": label,
        "n_samples": int(len(y_test)),
        "positive_rate": float(np.mean(y_test)),
        "accuracy": float(accuracy_score(y_test, y_pred)),
        "precision": float(precision_score(y_test, y_pred, zero_division=0)),
        "recall": float(recall_score(y_test, y_pred, zero_division=0)),
        "f1_score": float(f1_score(y_test, y_pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_test, y_prob)),
        "confusion_matrix": cm.tolist(),
    }


def save_evaluation_plots(
    rf_model: Any,
    lr_model: Any,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    feature_importances: List[Tuple[str, float]],
    figures_dir: Path,
) -> Dict[str, str]:
    """Generate confusion matrix, ROC curve comparison, and feature importance charts."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    saved: Dict[str, str] = {}

    rf_pred = rf_model.predict(X_test)
    rf_prob = rf_model.predict_proba(X_test)[:, 1]
    lr_prob = lr_model.predict_proba(X_test)[:, 1]

    # 1. Confusion Matrix for Random Forest
    cm = confusion_matrix(y_test, rf_pred)
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["Pred Incorrect (0)", "Pred Correct (1)"])
    ax.set_yticklabels(["True Incorrect (0)", "True Correct (1)"])
    ax.set_title("Random Forest Confusion Matrix (Chronological Test)")
    for i in range(2):
        for j in range(2):
            color = "white" if cm[i, j] > cm.max() / 2 else "#0F172A"
            ax.text(j, i, f"{cm[i, j]:,}", ha="center", va="center", color=color, fontweight="bold", fontsize=12)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    p_cm = figures_dir / "model_confusion_matrix.png"
    fig.tight_layout()
    fig.savefig(p_cm, dpi=150)
    plt.close(fig)
    saved["confusion_matrix"] = str(p_cm)

    # 2. ROC Curve Comparison
    fpr_rf, tpr_rf, _ = roc_curve(y_test, rf_prob)
    fpr_lr, tpr_lr, _ = roc_curve(y_test, lr_prob)
    auc_rf = roc_auc_score(y_test, rf_prob)
    auc_lr = roc_auc_score(y_test, lr_prob)

    fig, ax = plt.subplots(figsize=(6.5, 5))
    ax.plot(fpr_rf, tpr_rf, color="#2563EB", linewidth=2.4, label=f"Random Forest (AUC = {auc_rf:.4f})")
    ax.plot(fpr_lr, tpr_lr, color="#8B5CF6", linewidth=2.0, linestyle="--", label=f"Logistic Regression (AUC = {auc_lr:.4f})")
    ax.plot([0, 1], [0, 1], color="#94A3B8", linestyle=":", label="Random Chance (AUC = 0.5000)")
    ax.set_title("ROC Curve Comparison (Chronological Test Split)")
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.legend(loc="lower right")
    ax.grid(alpha=0.3)
    p_roc = figures_dir / "model_roc_curve.png"
    fig.tight_layout()
    fig.savefig(p_roc, dpi=150)
    plt.close(fig)
    saved["roc_curve"] = str(p_roc)

    # 3. Feature Importances
    top_feats = feature_importances[:15][::-1]
    names = [f for f, _ in top_feats]
    vals = [v for _, v in top_feats]
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.barh(names, vals, color="#4F46E5")
    ax.set_title("Top Predictive Features (Random Forest Feature Importance)")
    ax.set_xlabel("Gini Importance")
    ax.grid(axis="x", alpha=0.3)
    p_fi = figures_dir / "model_feature_importance.png"
    fig.tight_layout()
    fig.savefig(p_fi, dpi=150)
    plt.close(fig)
    saved["feature_importance"] = str(p_fi)

    return saved


def format_evaluation_report(
    total_samples: int,
    total_students: int,
    chrono_train_size: int,
    chrono_test_size: int,
    unseen_train_size: int,
    unseen_test_size: int,
    lr_chrono: Dict[str, Any],
    rf_chrono: Dict[str, Any],
    lr_unseen: Dict[str, Any],
    rf_unseen: Dict[str, Any],
    feature_importances: List[Tuple[str, float]],
) -> str:
    """Create a comprehensive human-readable evaluation report."""
    def _block(m: Dict[str, Any]) -> List[str]:
        cm = m["confusion_matrix"]
        return [
            f"   Model / Split : {m['label']}",
            f"   Test Samples  : {m['n_samples']:,} (Positive Rate: {m['positive_rate']*100:.2f}%)",
            f"   Accuracy      : {m['accuracy']:.4f} ({m['accuracy']*100:.2f}%)",
            f"   Precision     : {m['precision']:.4f}",
            f"   Recall        : {m['recall']:.4f}",
            f"   F1-Score      : {m['f1_score']:.4f}",
            f"   ROC-AUC       : {m['roc_auc']:.4f}",
            f"   Confusion Mat : [[TN={cm[0][0]:,}, FP={cm[0][1]:,}], [FN={cm[1][0]:,}, TP={cm[1][1]:,}]]",
            "",
        ]

    lines = [
        "=" * 80,
        "SMARTRECALL AI - MODEL TRAINING & EVALUATION REPORT",
        "=" * 80,
        "",
        "1. DATASET & LEAKAGE-FREE CAUSAL SETUP",
        f"   Total Sequential Prediction Samples : {total_samples:,}",
        f"   Total Students Covered              : {total_students:,}",
        "   Target Variable (y)                 : Next chronological interaction correctness (0/1)",
        "   Feature Policy                      : Strictly causal features computed from interactions 1..k-1",
        "                                         only; concept baseline accuracy fit strictly on train split.",
        "",
        "2. EVALUATION STRATEGY 1: CHRONOLOGICAL WITHIN-STUDENT SPLIT",
        f"   Train Samples (earlier 80% + short) : {chrono_train_size:,}",
        f"   Test Samples (future 20% per user)  : {chrono_test_size:,}",
        "",
        *_block(lr_chrono),
        *_block(rf_chrono),
        "3. EVALUATION STRATEGY 2: UNSEEN-STUDENT GENERALIZATION SPLIT (20% HELD-OUT USERS)",
        f"   Train Samples (80% of students)     : {unseen_train_size:,}",
        f"   Test Samples (20% unseen students)  : {unseen_test_size:,}",
        "",
        *_block(lr_unseen),
        *_block(rf_unseen),
        "4. RANDOM FOREST FEATURE IMPORTANCES",
    ]
    for feat, imp in feature_importances:
        lines.append(f"   - {feat:<30s}: {imp:.5f}")
    lines.append("=" * 80)
    return "\n".join(lines)
