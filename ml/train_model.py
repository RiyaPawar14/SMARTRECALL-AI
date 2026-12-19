"""
Feature engineering and model training pipeline for SmartRecall AI.
Trains Logistic Regression (baseline) and Random Forest Classifier (primary)
on strictly causal historical student learning features to predict next-interaction correctness.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, Any, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config
from ml.evaluate_model import evaluate_classifier, save_evaluation_plots, format_evaluation_report

FEATURE_COLUMNS = [
    "prev_correct",
    "hist_student_accuracy",
    "hist_student_interactions",
    "recent_accuracy_5",
    "recent_streak",
    "hist_concept_accuracy",
    "has_seen_concept",
    "prev_concept_opportunities",
    "prev_attempts",
    "hist_avg_attempts",
    "prev_hint_count",
    "hist_avg_hints",
    "prev_hint_ratio",
    "hist_avg_hint_ratio",
    "prev_response_time_ms",
    "hist_avg_response_time_ms",
    "hist_first_action_hint_rate",
    "concept_baseline_accuracy",
]


def build_causal_interaction_features(df_clean: pd.DataFrame) -> pd.DataFrame:
    """
    Construct strictly causal historical learning features per unique (user_id, order_id).
    Every feature for interaction k uses ONLY interactions 1 .. k-1 for that student.
    Target y = correctness of interaction k.
    """
    # Collapse multi-skill rows on the same (user_id, order_id) into one interaction event
    # while preserving the primary skill_id for per-concept history tracking.
    df_sorted = df_clean.sort_values(
        by=["user_id", "order_id", "skill_id"], kind="mergesort"
    )
    interactions = (
        df_sorted.groupby(["user_id", "order_id"], sort=False, as_index=False)
        .agg(
            skill_id=("skill_id", "first"),
            skill_name=("skill_name", "first"),
            correct=("correct", "first"),
            attempt_count=("attempt_count", "first"),
            hint_count=("hint_count", "first"),
            hint_ratio=("hint_ratio", "first"),
            response_time_ms=("response_time_ms", "first"),
            first_action_is_hint=("first_action_is_hint", "first"),
        )
        .sort_values(by=["user_id", "order_id"], kind="mergesort")
        .reset_index(drop=True)
    )

    n = len(interactions)
    user_ids = interactions["user_id"].to_numpy()
    skill_ids = interactions["skill_id"].to_numpy()
    corrects = interactions["correct"].to_numpy(dtype=np.float64)
    attempts = interactions["attempt_count"].to_numpy(dtype=np.float64)
    hints = interactions["hint_count"].to_numpy(dtype=np.float64)
    hint_ratios = interactions["hint_ratio"].to_numpy(dtype=np.float64)
    rts = interactions["response_time_ms"].to_numpy(dtype=np.float64)
    first_hints = interactions["first_action_is_hint"].to_numpy(dtype=np.float64)

    # Pre-allocate feature arrays
    feat_arrays: Dict[str, np.ndarray] = {
        col: np.zeros(n, dtype=np.float64)
        for col in FEATURE_COLUMNS
        if col != "concept_baseline_accuracy"
    }
    valid_mask = np.zeros(n, dtype=bool)
    student_step_idx = np.zeros(n, dtype=np.int64)
    student_total_steps = np.zeros(n, dtype=np.int64)

    # Count total steps per user for chronological train/test split
    _, counts = np.unique(user_ids, return_counts=True)
    user_counts_map = dict(zip(np.unique(user_ids), counts))

    curr_user = -1
    s_count = 0
    s_corr_sum = 0.0
    s_att_sum = 0.0
    s_hint_sum = 0.0
    s_hr_sum = 0.0
    s_rt_sum = 0.0
    s_fh_sum = 0.0
    streak = 0
    recent_window: list[float] = []
    skill_stats: Dict[int, list[float]] = {}  # skill_id -> [correct_sum, count]

    for i in range(n):
        uid = int(user_ids[i])
        sid = int(skill_ids[i])

        if uid != curr_user:
            curr_user = uid
            s_count = 0
            s_corr_sum = 0.0
            s_att_sum = 0.0
            s_hint_sum = 0.0
            s_hr_sum = 0.0
            s_rt_sum = 0.0
            s_fh_sum = 0.0
            streak = 0
            recent_window = []
            skill_stats = {}

        student_step_idx[i] = s_count + 1
        student_total_steps[i] = user_counts_map[uid]

        # Only build a prediction sample when at least 1 prior interaction exists (k >= 2)
        if s_count >= 1:
            valid_mask[i] = True
            s_acc = s_corr_sum / s_count
            feat_arrays["prev_correct"][i] = corrects[i - 1]
            feat_arrays["hist_student_accuracy"][i] = s_acc
            feat_arrays["hist_student_interactions"][i] = float(s_count)
            feat_arrays["recent_accuracy_5"][i] = sum(recent_window) / len(recent_window)
            feat_arrays["recent_streak"][i] = float(streak)

            sk_info = skill_stats.get(sid)
            if sk_info is not None and sk_info[1] > 0:
                feat_arrays["hist_concept_accuracy"][i] = sk_info[0] / sk_info[1]
                feat_arrays["has_seen_concept"][i] = 1.0
                feat_arrays["prev_concept_opportunities"][i] = sk_info[1]
            else:
                feat_arrays["hist_concept_accuracy"][i] = s_acc
                feat_arrays["has_seen_concept"][i] = 0.0
                feat_arrays["prev_concept_opportunities"][i] = 0.0

            feat_arrays["prev_attempts"][i] = attempts[i - 1]
            feat_arrays["hist_avg_attempts"][i] = s_att_sum / s_count
            feat_arrays["prev_hint_count"][i] = hints[i - 1]
            feat_arrays["hist_avg_hints"][i] = s_hint_sum / s_count
            feat_arrays["prev_hint_ratio"][i] = hint_ratios[i - 1]
            feat_arrays["hist_avg_hint_ratio"][i] = s_hr_sum / s_count
            feat_arrays["prev_response_time_ms"][i] = rts[i - 1]
            feat_arrays["hist_avg_response_time_ms"][i] = s_rt_sum / s_count
            feat_arrays["hist_first_action_hint_rate"][i] = s_fh_sum / s_count

        # Update running history AFTER extracting features for step i
        c_val = corrects[i]
        s_count += 1
        s_corr_sum += c_val
        s_att_sum += attempts[i]
        s_hint_sum += hints[i]
        s_hr_sum += hint_ratios[i]
        s_rt_sum += rts[i]
        s_fh_sum += first_hints[i]

        recent_window.append(c_val)
        if len(recent_window) > 5:
            recent_window.pop(0)

        if c_val == 1.0:
            streak = streak + 1 if streak > 0 else 1
        else:
            streak = streak - 1 if streak < 0 else -1

        if sid not in skill_stats:
            skill_stats[sid] = [c_val, 1.0]
        else:
            skill_stats[sid][0] += c_val
            skill_stats[sid][1] += 1.0

    # Assemble dataframe for valid prediction samples
    result = pd.DataFrame({
        "user_id": user_ids[valid_mask],
        "order_id": interactions["order_id"].to_numpy()[valid_mask],
        "skill_id": skill_ids[valid_mask],
        "skill_name": interactions["skill_name"].to_numpy()[valid_mask],
        "student_step_idx": student_step_idx[valid_mask],
        "student_total_steps": student_total_steps[valid_mask],
        "target_correct": corrects[valid_mask].astype(int),
    })
    for col, arr in feat_arrays.items():
        result[col] = arr[valid_mask]

    return result


def add_concept_baseline_from_train(
    train_df: pd.DataFrame,
    other_dfs: list[pd.DataFrame],
    smoothing: float = 20.0,
) -> Tuple[pd.DataFrame, list[pd.DataFrame], Dict[str, float], float]:
    """
    Compute smoothed concept baseline accuracy strictly from training fold
    to eliminate target leakage into validation/test splits.
    """
    global_mean = float(train_df["target_correct"].mean())
    skill_agg = train_df.groupby("skill_id")["target_correct"].agg(["sum", "count"])
    skill_agg["smoothed"] = (skill_agg["sum"] + smoothing * global_mean) / (skill_agg["count"] + smoothing)
    baseline_map = {str(int(k)): float(v) for k, v in skill_agg["smoothed"].items()}

    train_out = train_df.copy()
    train_out["concept_baseline_accuracy"] = (
        train_out["skill_id"].astype(str).map(baseline_map).fillna(global_mean)
    )

    others_out = []
    for df_other in other_dfs:
        d = df_other.copy()
        d["concept_baseline_accuracy"] = (
            d["skill_id"].astype(str).map(baseline_map).fillna(global_mean)
        )
        others_out.append(d)

    return train_out, others_out, baseline_map, global_mean


def train_and_evaluate() -> Dict[str, Any]:
    """Execute full ML training, chronological & unseen-student evaluation, and model export."""
    if not config.CLEANED_DATA_PATH.exists():
        raise FileNotFoundError(
            f"Cleaned dataset not found at {config.CLEANED_DATA_PATH}. Run preprocessing first."
        )

    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Loading cleaned dataset from {config.CLEANED_DATA_PATH}...")
    df_clean = pd.read_csv(config.CLEANED_DATA_PATH, low_memory=False)

    print("Engineering strictly causal historical features...")
    feat_df = build_causal_interaction_features(df_clean)
    if len(feat_df) < 1000:
        raise ValueError(f"Insufficient prediction samples ({len(feat_df)}) to train a valid model.")

    # Save sample/full engineered feature table metadata
    print(f"Engineered {len(feat_df):,} causal interaction samples across {feat_df['user_id'].nunique():,} students.")

    # ------------------------------------------------------------------
    # EVALUATION 1: Chronological Within-Student Split (first 80% vs last 20% of steps)
    # Only include students with >= 5 total steps so both train & test have chronological history
    # ------------------------------------------------------------------
    multi_step = feat_df[feat_df["student_total_steps"] >= 5].copy()
    cutoff = (multi_step["student_total_steps"] * 0.80).round().astype(int)
    chrono_train_raw = multi_step[multi_step["student_step_idx"] <= cutoff].copy()
    chrono_test_raw = multi_step[multi_step["student_step_idx"] > cutoff].copy()

    # Include single-short-history students (2-4 steps) in chronological training only
    short_hist = feat_df[feat_df["student_total_steps"] < 5].copy()
    chrono_train_raw = pd.concat([chrono_train_raw, short_hist], ignore_index=True)

    chrono_train, [chrono_test], baseline_map, global_mean = add_concept_baseline_from_train(
        chrono_train_raw, [chrono_test_raw]
    )

    X_train_c = chrono_train[FEATURE_COLUMNS]
    y_train_c = chrono_train["target_correct"]
    X_test_c = chrono_test[FEATURE_COLUMNS]
    y_test_c = chrono_test["target_correct"]

    print(f"Chronological split -> Train: {len(X_train_c):,} | Test: {len(X_test_c):,}")

    # Baseline: Logistic Regression (with StandardScaler)
    lr_model = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(max_iter=1000, random_state=config.RANDOM_STATE)),
    ])
    lr_model.fit(X_train_c, y_train_c)
    lr_chrono_metrics = evaluate_classifier(lr_model, X_test_c, y_test_c, "Logistic Regression (Chronological Test)")

    # Primary: Random Forest Classifier
    rf_model = RandomForestClassifier(
        n_estimators=150,
        max_depth=14,
        min_samples_leaf=15,
        max_features="sqrt",
        n_jobs=-1,
        random_state=config.RANDOM_STATE,
    )
    rf_model.fit(X_train_c, y_train_c)
    rf_chrono_metrics = evaluate_classifier(rf_model, X_test_c, y_test_c, "Random Forest (Chronological Test)")

    # ------------------------------------------------------------------
    # EVALUATION 2: Unseen-Student Generalization Split (GroupShuffleSplit on user_id)
    # ------------------------------------------------------------------
    gss = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=config.RANDOM_STATE)
    train_idx, test_idx = next(gss.split(feat_df, feat_df["target_correct"], groups=feat_df["user_id"]))
    grp_train_raw = feat_df.iloc[train_idx].copy()
    grp_test_raw = feat_df.iloc[test_idx].copy()

    grp_train, [grp_test], _, _ = add_concept_baseline_from_train(grp_train_raw, [grp_test_raw])

    rf_unseen = RandomForestClassifier(
        n_estimators=150,
        max_depth=14,
        min_samples_leaf=15,
        max_features="sqrt",
        n_jobs=-1,
        random_state=config.RANDOM_STATE,
    )
    rf_unseen.fit(grp_train[FEATURE_COLUMNS], grp_train["target_correct"])
    rf_unseen_metrics = evaluate_classifier(
        rf_unseen,
        grp_test[FEATURE_COLUMNS],
        grp_test["target_correct"],
        "Random Forest (Unseen-Student Test)",
    )

    lr_unseen = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(max_iter=1000, random_state=config.RANDOM_STATE)),
    ])
    lr_unseen.fit(grp_train[FEATURE_COLUMNS], grp_train["target_correct"])
    lr_unseen_metrics = evaluate_classifier(
        lr_unseen,
        grp_test[FEATURE_COLUMNS],
        grp_test["target_correct"],
        "Logistic Regression (Unseen-Student Test)",
    )

    # Feature importances from primary Random Forest
    importances = sorted(
        zip(FEATURE_COLUMNS, rf_model.feature_importances_.tolist()),
        key=lambda x: x[1],
        reverse=True,
    )

    # Save plots and evaluation report
    plot_paths = save_evaluation_plots(
        rf_model=rf_model,
        lr_model=lr_model,
        X_test=X_test_c,
        y_test=y_test_c,
        feature_importances=importances,
        figures_dir=config.FIGURES_DIR,
    )

    eval_report = format_evaluation_report(
        total_samples=len(feat_df),
        total_students=int(feat_df["user_id"].nunique()),
        chrono_train_size=len(X_train_c),
        chrono_test_size=len(X_test_c),
        unseen_train_size=len(grp_train),
        unseen_test_size=len(grp_test),
        lr_chrono=lr_chrono_metrics,
        rf_chrono=rf_chrono_metrics,
        lr_unseen=lr_unseen_metrics,
        rf_unseen=rf_unseen_metrics,
        feature_importances=importances,
    )
    config.MODEL_EVALUATION_REPORT.write_text(eval_report, encoding="utf-8")
    print(f"Saved model evaluation report to {config.MODEL_EVALUATION_REPORT}")

    # Save trained models & metadata
    joblib.dump(rf_model, config.RF_MODEL_PATH, compress=3)
    joblib.dump(lr_model, config.LR_MODEL_PATH, compress=3)
    config.FEATURE_COLUMNS_PATH.write_text(json.dumps(FEATURE_COLUMNS, indent=2), encoding="utf-8")

    # Save skill_name -> baseline accuracy map too for app lookup
    skill_name_map = (
        feat_df[["skill_id", "skill_name"]]
        .drop_duplicates("skill_id")
        .set_index("skill_id")["skill_name"]
        .to_dict()
    )
    skill_name_baseline = {
        skill_name_map[int(sid)]: acc
        for sid, acc in baseline_map.items()
        if int(sid) in skill_name_map
    }

    metadata = {
        "total_samples": int(len(feat_df)),
        "total_students": int(feat_df["user_id"].nunique()),
        "global_train_accuracy": global_mean,
        "feature_columns": FEATURE_COLUMNS,
        "feature_importances": [{"feature": f, "importance": round(float(imp), 6)} for f, imp in importances],
        "metrics": {
            "logistic_regression_chronological": lr_chrono_metrics,
            "random_forest_chronological": rf_chrono_metrics,
            "logistic_regression_unseen_students": lr_unseen_metrics,
            "random_forest_unseen_students": rf_unseen_metrics,
        },
        "concept_baseline_by_skill_id": baseline_map,
        "concept_baseline_by_skill_name": skill_name_baseline,
        "plots": plot_paths,
    }
    config.MODEL_METADATA_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Saved Random Forest model to {config.RF_MODEL_PATH}")

    return metadata


if __name__ == "__main__":
    train_and_evaluate()
