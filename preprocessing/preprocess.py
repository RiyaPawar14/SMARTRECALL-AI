"""
Data inspection, preprocessing, and exploratory data analysis (EDA) pipeline
for the ASSISTments Skill Builder 2009-2010 dataset.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config


def inspect_raw_dataset(df: pd.DataFrame) -> Dict[str, Any]:
    """Inspect raw CSV structure without mutating it."""
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    categorical_cols = df.select_dtypes(exclude=[np.number]).columns.tolist()
    missing = df.isna().sum()
    missing_pct = (missing / len(df) * 100).round(2)

    non_null_skill = df[df["skill_id"].notna()]
    dup_user_order_skill = int(
        non_null_skill.duplicated(subset=["user_id", "order_id", "skill_id"]).sum()
    )
    dup_user_order = int(df.duplicated(subset=["user_id", "order_id"]).sum())

    return {
        "rows": int(df.shape[0]),
        "cols": int(df.shape[1]),
        "columns": list(df.columns),
        "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
        "numeric_cols": numeric_cols,
        "categorical_cols": categorical_cols,
        "missing_counts": {col: int(v) for col, v in missing.items() if v > 0},
        "missing_pct": {col: float(v) for col, v in missing_pct.items() if v > 0},
        "exact_duplicate_rows": int(df.duplicated().sum()),
        "duplicate_user_order": dup_user_order,
        "duplicate_user_order_skill_non_null": dup_user_order_skill,
        "unique_students": int(df["user_id"].nunique()),
        "unique_skill_ids": int(df["skill_id"].nunique(dropna=True)),
        "unique_skill_names": int(df["skill_name"].nunique(dropna=True)),
        "unique_problems": int(df["problem_id"].nunique()),
        "unique_order_ids": int(df["order_id"].nunique()),
        "correct_distribution": df["correct"].value_counts(dropna=False).to_dict(),
        "negative_response_times": int((df["ms_first_response"] < 0).sum()),
        "zero_response_times": int((df["ms_first_response"] == 0).sum()),
    }


def preprocess_dataset(df: pd.DataFrame) -> tuple[pd.DataFrame, Dict[str, Any]]:
    """Clean, deduplicate, type-convert, encode, and sort the dataset chronologically."""
    stats: Dict[str, Any] = {"raw_rows": int(len(df))}

    # 1. Keep only rows with valid correctness label (0 or 1) and non-null skill_id
    df_clean = df.copy()
    df_clean = df_clean[df_clean["correct"].isin([0, 1])].copy()
    df_clean["correct"] = df_clean["correct"].astype(int)

    rows_missing_skill = int(df_clean["skill_id"].isna().sum())
    df_clean = df_clean[df_clean["skill_id"].notna()].copy()
    df_clean["skill_id"] = df_clean["skill_id"].astype(int)
    stats["dropped_missing_skill_rows"] = rows_missing_skill

    # 2. Fill missing skill_name using known skill_id -> skill_name lookup, fallback to Skill_<id>
    skill_lookup = (
        df_clean.dropna(subset=["skill_name"])
        .drop_duplicates(subset=["skill_id"])
        .set_index("skill_id")["skill_name"]
        .to_dict()
    )
    df_clean["skill_name"] = df_clean.apply(
        lambda r: r["skill_name"]
        if pd.notna(r["skill_name"])
        else skill_lookup.get(r["skill_id"], f"Skill_{r['skill_id']}"),
        axis=1,
    )

    # 3. Sort so earliest opportunity comes first, then remove duplicate (user_id, order_id, skill_id)
    df_clean = df_clean.sort_values(
        by=["user_id", "order_id", "skill_id", "opportunity"],
        kind="mergesort",
    )
    before_dedup = len(df_clean)
    df_clean = df_clean.drop_duplicates(
        subset=["user_id", "order_id", "skill_id"],
        keep="first",
    ).copy()
    stats["removed_duplicate_skill_order_rows"] = int(before_dedup - len(df_clean))

    # 4. Clean numerical fields & handle negative/outlier response times and attempts
    for col in ["ms_first_response", "overlap_time", "attempt_count", "hint_count", "hint_total", "opportunity"]:
        df_clean[col] = pd.to_numeric(df_clean[col], errors="coerce")

    # Negative response times are logging artifacts; treat as NaN then impute with positive median
    neg_rt = df_clean["ms_first_response"] < 0
    df_clean.loc[neg_rt, "ms_first_response"] = np.nan
    median_rt = float(df_clean["ms_first_response"].median())
    df_clean["ms_first_response"] = df_clean["ms_first_response"].fillna(median_rt)
    df_clean["response_time_ms"] = df_clean["ms_first_response"].clip(
        lower=0, upper=config.MAX_RESPONSE_TIME_MS
    )

    neg_ov = df_clean["overlap_time"] < 0
    df_clean.loc[neg_ov, "overlap_time"] = np.nan
    median_ov = float(df_clean["overlap_time"].median())
    df_clean["overlap_time"] = df_clean["overlap_time"].fillna(median_ov).clip(
        lower=0, upper=config.MAX_RESPONSE_TIME_MS
    )

    df_clean["attempt_count"] = df_clean["attempt_count"].fillna(1).clip(lower=0, upper=config.MAX_ATTEMPT_CAP).astype(int)
    df_clean["hint_count"] = df_clean["hint_count"].fillna(0).clip(lower=0).astype(int)
    df_clean["hint_total"] = df_clean["hint_total"].fillna(0).clip(lower=0).astype(int)
    df_clean["bottom_hint"] = df_clean["bottom_hint"].fillna(0).astype(int)
    df_clean["opportunity_original"] = df_clean["opportunity_original"].fillna(df_clean["opportunity"])

    # 5. Encode categorical features cleanly
    df_clean["tutor_mode"] = df_clean["tutor_mode"].fillna("unknown").astype(str)
    df_clean["answer_type"] = df_clean["answer_type"].fillna("unknown").astype(str)
    df_clean["tutor_mode_code"] = df_clean["tutor_mode"].astype("category").cat.codes
    df_clean["answer_type_code"] = df_clean["answer_type"].astype("category").cat.codes
    df_clean["first_action_is_hint"] = (df_clean["first_action"] == 1).astype(int)
    df_clean["hint_ratio"] = np.where(
        df_clean["hint_total"] > 0,
        (df_clean["hint_count"] / df_clean["hint_total"]).clip(0.0, 1.0),
        0.0,
    )

    # 6. Recompute clean chronological sequence rank per student (1, 2, 3, ...)
    df_clean = df_clean.sort_values(by=["user_id", "order_id", "skill_id"], kind="mergesort").reset_index(drop=True)
    df_clean["student_seq_index"] = df_clean.groupby("user_id").cumcount() + 1
    df_clean["skill_opportunity_clean"] = df_clean.groupby(["user_id", "skill_id"]).cumcount() + 1

    # 7. Select clean columns to persist
    keep_cols = [
        "order_id",
        "assignment_id",
        "user_id",
        "assistment_id",
        "problem_id",
        "original",
        "correct",
        "attempt_count",
        "ms_first_response",
        "response_time_ms",
        "overlap_time",
        "tutor_mode",
        "tutor_mode_code",
        "answer_type",
        "answer_type_code",
        "skill_id",
        "skill_name",
        "hint_count",
        "hint_total",
        "hint_ratio",
        "first_action",
        "first_action_is_hint",
        "bottom_hint",
        "opportunity",
        "opportunity_original",
        "student_seq_index",
        "skill_opportunity_clean",
    ]
    df_clean = df_clean[keep_cols]

    stats["cleaned_rows"] = int(len(df_clean))
    stats["cleaned_unique_students"] = int(df_clean["user_id"].nunique())
    stats["cleaned_unique_skills"] = int(df_clean["skill_id"].nunique())
    stats["cleaned_unique_orders"] = int(df_clean["order_id"].nunique())
    stats["cleaned_accuracy"] = float(df_clean["correct"].mean())
    return df_clean, stats


def generate_eda_figures(df_clean: pd.DataFrame, figures_dir: Path) -> Dict[str, str]:
    """Generate and save all required EDA visualizations."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "#F8FAFC",
        "axes.edgecolor": "#CBD5E1",
        "axes.grid": True,
        "grid.alpha": 0.35,
        "font.size": 10,
    })

    saved: Dict[str, str] = {}

    # 1. Correct vs Incorrect answers
    fig, ax = plt.subplots(figsize=(7, 4.5))
    counts = df_clean["correct"].value_counts().sort_index()
    bars = ax.bar(["Incorrect (0)", "Correct (1)"], [counts.get(0, 0), counts.get(1, 0)], color=["#EF4444", "#2563EB"], width=0.55)
    for b in bars:
        h = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, h + len(df_clean) * 0.01, f"{h:,}\n({h/len(df_clean)*100:.1f}%)", ha="center", va="bottom", fontweight="bold")
    ax.set_title("Correct vs. Incorrect Responses (Cleaned Dataset)")
    ax.set_ylabel("Number of Interactions")
    ax.set_ylim(0, counts.max() * 1.18)
    p1 = figures_dir / "eda_correctness.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    saved["correctness"] = str(p1)

    # 2. Student performance distribution
    student_acc = df_clean.groupby("user_id").agg(acc=("correct", "mean"), count=("correct", "size"))
    student_acc_filt = student_acc[student_acc["count"] >= 5]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.hist(student_acc_filt["acc"] * 100, bins=25, color="#4F46E5", edgecolor="white", alpha=0.88)
    ax.axvline(student_acc_filt["acc"].mean() * 100, color="#EF4444", linestyle="--", linewidth=1.8, label=f"Mean: {student_acc_filt['acc'].mean()*100:.1f}%")
    ax.set_title("Student Accuracy Distribution (Students with >= 5 Interactions)")
    ax.set_xlabel("Accuracy (%)")
    ax.set_ylabel("Number of Students")
    ax.legend()
    p2 = figures_dir / "eda_student_performance.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    saved["student_performance"] = str(p2)

    # 3. Concept-wise performance (Top 10 lowest & Top 10 highest among >= 200 interactions)
    skill_stats = df_clean.groupby("skill_name").agg(acc=("correct", "mean"), count=("correct", "size"))
    skill_stats = skill_stats[skill_stats["count"] >= 200].sort_values("acc")
    selected_skills = pd.concat([skill_stats.head(8), skill_stats.tail(8)])
    fig, ax = plt.subplots(figsize=(9, 6))
    colors = ["#EF4444" if v < 0.6 else "#F59E0B" if v < 0.75 else "#10B981" for v in selected_skills["acc"]]
    ax.barh(selected_skills.index, selected_skills["acc"] * 100, color=colors)
    ax.set_title("Concept-Wise Performance (Lowest 8 & Highest 8 Concepts, n >= 200)")
    ax.set_xlabel("Accuracy (%)")
    ax.set_xlim(0, 105)
    p3 = figures_dir / "eda_concept_performance.png"
    fig.tight_layout()
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    saved["concept_performance"] = str(p3)

    # 4. Attempt distribution
    fig, ax = plt.subplots(figsize=(8, 4.5))
    att_counts = df_clean["attempt_count"].clip(upper=10).value_counts().sort_index()
    ax.bar([str(int(k)) if k < 10 else "10+" for k in att_counts.index], att_counts.values, color="#0EA5E9")
    ax.set_title("Attempt Count Distribution per Interaction")
    ax.set_xlabel("Number of Attempts")
    ax.set_ylabel("Interaction Count")
    p4 = figures_dir / "eda_attempt_distribution.png"
    fig.tight_layout()
    fig.savefig(p4, dpi=150)
    plt.close(fig)
    saved["attempt_distribution"] = str(p4)

    # 5. Hint usage vs correctness
    hint_acc = df_clean.assign(hint_bucket=df_clean["hint_count"].clip(upper=5)).groupby("hint_bucket")["correct"].agg(["mean", "count"])
    fig, ax1 = plt.subplots(figsize=(8, 4.5))
    x_labels = [str(int(i)) if i < 5 else "5+" for i in hint_acc.index]
    ax1.bar(x_labels, hint_acc["count"], color="#CBD5E1", label="Interaction Count")
    ax1.set_ylabel("Interaction Count", color="#475569")
    ax1.set_xlabel("Hints Used")
    ax2 = ax1.twinx()
    ax2.plot(x_labels, hint_acc["mean"] * 100, color="#6366F1", marker="o", linewidth=2.5, label="Accuracy (%)")
    ax2.set_ylabel("Accuracy (%)", color="#6366F1")
    ax2.set_ylim(0, 105)
    ax1.set_title("Hint Usage Volume & Associated First-Attempt Accuracy")
    p5 = figures_dir / "eda_hint_usage.png"
    fig.tight_layout()
    fig.savefig(p5, dpi=150)
    plt.close(fig)
    saved["hint_usage"] = str(p5)

    # 6. Response time distribution (seconds, capped at 120s for visual clarity)
    rt_sec = (df_clean["response_time_ms"] / 1000.0).clip(upper=120)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.hist(rt_sec, bins=40, color="#8B5CF6", edgecolor="white", alpha=0.88)
    ax.axvline(rt_sec.median(), color="#EF4444", linestyle="--", linewidth=1.8, label=f"Median: {rt_sec.median():.1f}s")
    ax.set_title("First-Response Time Distribution (Capped at 120s for Visualization)")
    ax.set_xlabel("Response Time (seconds)")
    ax.set_ylabel("Interaction Count")
    ax.legend()
    p6 = figures_dir / "eda_response_time.png"
    fig.tight_layout()
    fig.savefig(p6, dpi=150)
    plt.close(fig)
    saved["response_time"] = str(p6)

    # 7. Learning interaction patterns (accuracy across practice opportunity 1..15)
    opp_df = df_clean[df_clean["skill_opportunity_clean"] <= 15].groupby("skill_opportunity_clean")["correct"].agg(["mean", "count"])
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(opp_df.index, opp_df["mean"] * 100, marker="o", color="#2563EB", linewidth=2.5)
    ax.fill_between(opp_df.index, opp_df["mean"] * 100 - 2, opp_df["mean"] * 100 + 2, alpha=0.12, color="#2563EB")
    ax.set_title("Learning Curve: Accuracy Across Practice Opportunities on a Concept")
    ax.set_xlabel("Practice Opportunity Number on Skill")
    ax.set_ylabel("Accuracy (%)")
    ax.set_xticks(range(1, 16))
    p7 = figures_dir / "eda_learning_patterns.png"
    fig.tight_layout()
    fig.savefig(p7, dpi=150)
    plt.close(fig)
    saved["learning_patterns"] = str(p7)

    return saved


def build_report(raw_info: Dict[str, Any], clean_stats: Dict[str, Any], df_clean: pd.DataFrame, fig_paths: Dict[str, str]) -> str:
    """Create a comprehensive plain-text dataset analysis & EDA report."""
    student_summary = df_clean.groupby("user_id")["correct"].agg(["count", "mean"])
    skill_summary = df_clean.groupby("skill_name")["correct"].agg(["count", "mean"]).sort_values("mean")

    lines = [
        "=" * 80,
        "SMARTRECALL AI - DATASET INSPECTION & EXPLORATORY DATA ANALYSIS REPORT",
        "=" * 80,
        "",
        "1. RAW DATASET SUMMARY (ASSISTments Skill Builder 2009-2010)",
        f"   File Path               : {config.RAW_DATA_PATH}",
        f"   Total Rows              : {raw_info['rows']:,}",
        f"   Total Columns           : {raw_info['cols']}",
        f"   Exact Duplicate Rows    : {raw_info['exact_duplicate_rows']:,}",
        f"   Duplicate (user, order) : {raw_info['duplicate_user_order']:,} (multi-skill & repeated records)",
        f"   Duplicate (user, order, skill_id) w/ non-null skill: {raw_info['duplicate_user_order_skill_non_null']:,}",
        f"   Unique Students (user_id): {raw_info['unique_students']:,}",
        f"   Unique Skill IDs        : {raw_info['unique_skill_ids']:,}",
        f"   Unique Skill Names      : {raw_info['unique_skill_names']:,}",
        f"   Unique Problems         : {raw_info['unique_problems']:,}",
        f"   Unique Order IDs        : {raw_info['unique_order_ids']:,}",
        f"   Raw Correctness Dist.   : {raw_info['correct_distribution']}",
        f"   Negative Response Times : {raw_info['negative_response_times']:,}",
        f"   Zero Response Times     : {raw_info['zero_response_times']:,}",
        "",
        "2. COLUMN SCHEMA & DATA TYPES",
    ]
    for col in raw_info["columns"]:
        miss_n = raw_info["missing_counts"].get(col, 0)
        miss_p = raw_info["missing_pct"].get(col, 0.0)
        lines.append(f"   - {col:<24s} | dtype={raw_info['dtypes'][col]:<10s} | missing={miss_n:>7,} ({miss_p:>5.2f}%)")

    lines.extend([
        "",
        "3. IDENTIFIER & MODELING SUITABILITY ASSESSMENT",
        "   - Student Identifier    : user_id",
        "   - Concept Identifier    : skill_id, skill_name",
        "   - Correctness Label     : correct (binary: 1 = correct on first attempt, 0 = incorrect)",
        "   - Attempt Features      : attempt_count, hint_count, hint_total, bottom_hint, first_action, opportunity",
        "   - Ordering Information  : order_id (monotonically increasing interaction sequence ID per user)",
        "   - Timestamps            : NOT PRESENT in this CSV. Chronological order uses order_id; wall-clock",
        "                             time-since-learning is tracked at the application database level.",
        "   - Suitability           : HIGHLY SUITABLE for next-interaction correctness prediction using strictly",
        "                             prior historical student/concept features ordered by order_id.",
        "",
        "4. PREPROCESSING SUMMARY",
        f"   Raw Rows                             : {clean_stats['raw_rows']:,}",
        f"   Dropped (Missing skill_id)           : {clean_stats['dropped_missing_skill_rows']:,}",
        f"   Removed Duplicate (user, order, skill): {clean_stats['removed_duplicate_skill_order_rows']:,}",
        f"   Final Cleaned Rows                   : {clean_stats['cleaned_rows']:,}",
        f"   Cleaned Unique Students              : {clean_stats['cleaned_unique_students']:,}",
        f"   Cleaned Unique Skills                : {clean_stats['cleaned_unique_skills']:,}",
        f"   Cleaned Unique Order IDs             : {clean_stats['cleaned_unique_orders']:,}",
        f"   Cleaned Overall Accuracy             : {clean_stats['cleaned_accuracy']*100:.2f}%",
        "",
        "5. EXPLORATORY DATA ANALYSIS FINDINGS",
        f"   Student Interactions (median / mean / max): {student_summary['count'].median():.0f} / {student_summary['count'].mean():.1f} / {student_summary['count'].max():,}",
        f"   Student Accuracy (mean / std / median)    : {student_summary['mean'].mean()*100:.2f}% / {student_summary['mean'].std()*100:.2f}% / {student_summary['mean'].median()*100:.2f}%",
        f"   Response Time ms (median / mean)          : {df_clean['response_time_ms'].median():.0f} ms / {df_clean['response_time_ms'].mean():.0f} ms",
        f"   Attempt Count (mean / 95th pct)           : {df_clean['attempt_count'].mean():.2f} / {df_clean['attempt_count'].quantile(0.95):.0f}",
        f"   Hint Used Rate (hint_count > 0)           : {(df_clean['hint_count'] > 0).mean()*100:.2f}%",
        "",
        "   Lowest Accuracy Concepts (min 100 interactions):",
    ])
    for name, row in skill_summary[skill_summary["count"] >= 100].head(5).iterrows():
        lines.append(f"     * {name:<45s}: {row['mean']*100:5.2f}% (n={int(row['count']):,})")

    lines.append("   Highest Accuracy Concepts (min 100 interactions):")
    for name, row in skill_summary[skill_summary["count"] >= 100].tail(5).iterrows():
        lines.append(f"     * {name:<45s}: {row['mean']*100:5.2f}% (n={int(row['count']):,})")

    lines.extend(["", "6. GENERATED EDA FIGURES"])
    for key, path in fig_paths.items():
        lines.append(f"   - {key}: {path}")
    lines.append("=" * 80)

    return "\n".join(lines)


def run_preprocessing() -> tuple[pd.DataFrame, Dict[str, Any]]:
    """Run full inspection, preprocessing, EDA plotting, and report generation."""
    if not config.RAW_DATA_PATH.exists():
        raise FileNotFoundError(f"Raw dataset not found at {config.RAW_DATA_PATH}")

    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Loading raw dataset from {config.RAW_DATA_PATH}...")
    df_raw = pd.read_csv(config.RAW_DATA_PATH, low_memory=False)
    raw_info = inspect_raw_dataset(df_raw)

    print("Preprocessing dataset...")
    df_clean, clean_stats = preprocess_dataset(df_raw)

    print(f"Saving cleaned dataset to {config.CLEANED_DATA_PATH}...")
    df_clean.to_csv(config.CLEANED_DATA_PATH, index=False)

    print("Generating EDA visualizations...")
    fig_paths = generate_eda_figures(df_clean, config.FIGURES_DIR)

    report_text = build_report(raw_info, clean_stats, df_clean, fig_paths)
    config.DATASET_ANALYSIS_REPORT.write_text(report_text, encoding="utf-8")
    print(f"Saved report to {config.DATASET_ANALYSIS_REPORT}")

    summary = {"raw_info": raw_info, "clean_stats": clean_stats, "figures": fig_paths}
    (config.PROCESSED_DIR / "eda_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return df_clean, summary


if __name__ == "__main__":
    run_preprocessing()
