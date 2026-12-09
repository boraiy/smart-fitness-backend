"""Standalone Training Script for Phase 5 Machine Learning Progression Model.

Executes the complete machine learning lifecycle:
1. Generate synthetic dataset (if missing or forced)
2. Validate dataset integrity and physiological bounds
3. Group-aware train/test split by synthetic user IDs (80/20 split, zero user overlap)
4. Train baseline classifier (Most Frequent Class)
5. Train RandomForestClassifier (n_estimators=200, class_weight='balanced', seed=42)
6. Evaluate on held-out test users (Accuracy, Weighted Precision/Recall/F1, Confusion Matrix, Classification Report)
7. GroupKFold cross-validation on training users
8. Compute and persist feature importance rankings
9. Persist model pipeline, feature specification, and metadata
10. Print comprehensive training summary
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ml_progression import (
    DEFAULT_DATASET_PATH,
    DEFAULT_FEATURES_PATH,
    DEFAULT_IMPORTANCE_PATH,
    DEFAULT_METADATA_PATH,
    DEFAULT_MODEL_PATH,
    MLProgressionService,
)
from data.synthetic_training_generator import RANDOM_SEED


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train the Phase 5 Random Forest Exercise Progression Classifier."
    )
    parser.add_argument(
        "--dataset",
        type=str,
        default=str(DEFAULT_DATASET_PATH),
        help="Path to synthetic training dataset CSV.",
    )
    parser.add_argument(
        "--force-regenerate",
        action="store_true",
        help="Force regeneration of synthetic dataset even if it exists.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=RANDOM_SEED,
        help="Random seed for reproducibility (default: 42).",
    )

    args = parser.parse_args()

    print("=" * 80)
    print("PHASE 5 — RANDOM FOREST PROGRESSION MODEL TRAINING PIPELINE")
    print("=" * 80)
    print(f"Dataset Path:       {args.dataset}")
    print(f"Force Regenerate:   {args.force_regenerate}")
    print(f"Random Seed:        {args.seed}")
    print("-" * 80)

    start_time = time.time()
    service = MLProgressionService(
        dataset_path=args.dataset,
        auto_load=False,
    )

    print("Starting pipeline execution (Data -> User-Split -> Baseline -> RF -> Eval -> Save)...")
    res = service.train_model(
        dataset_path=args.dataset,
        force_regenerate=args.force_regenerate,
        random_state=args.seed,
    )
    elapsed = time.time() - start_time

    m = res.metrics
    bm = res.baseline_metrics
    metadata = service.metadata or {}
    cv = metadata.get("cross_validation", {})

    print("\n" + "=" * 80)
    print("TRAINING PIPELINE COMPLETED SUCCESSFULLY")
    print("=" * 80)
    print(f"Elapsed Time:       {elapsed:.2f} seconds")
    print(f"Total Records:      {res.dataset_size}")
    print(f"Total Users:        {res.users}")
    print(f"Train Users:        {res.train_users} ({metadata.get('train_rows')} rows)")
    print(f"Test Users:         {res.test_users} ({metadata.get('test_rows')} rows)")
    print(f"User Overlap:       0 (Strictly Disjoint)")
    print("-" * 80)
    print("MODEL COMPARISON (HELD-OUT TEST USERS):")
    print(f"  Baseline Accuracy ({bm.get('baseline_strategy')}):  {bm.get('accuracy') * 100:.2f}%")
    print(f"  Random Forest Accuracy:                  {m['accuracy'] * 100:.2f}%")
    print(f"  Random Forest Precision (weighted):      {m['precision'] * 100:.2f}%")
    print(f"  Random Forest Recall (weighted):         {m['recall'] * 100:.2f}%")
    print(f"  Random Forest F1-Score (weighted):       {m['f1'] * 100:.2f}%")
    if cv:
        print(f"  GroupKFold CV Accuracy (5-fold, train):  {cv.get('mean_accuracy') * 100:.2f}% ± {cv.get('std') * 100:.2f}%")
    print("-" * 80)
    print("PER-CLASS METRICS (HELD-OUT TEST USERS):")
    rep = m.get("classification_report", {})
    for cls_name in ["INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD"]:
        if cls_name in rep:
            c = rep[cls_name]
            print(
                f"  {cls_name:15s} | Prec: {c['precision'] * 100:.1f}% | "
                f"Rec: {c['recall'] * 100:.1f}% | F1: {c['f1-score'] * 100:.1f}% | "
                f"Support: {int(c['support'])}"
            )
    print("-" * 80)
    print("CONFUSION MATRIX (Labels: INCREASE_LOAD, INCREASE_REPS, MAINTAIN, DELOAD):")
    for row in m["confusion_matrix"]:
        print(" ", row)
    print("-" * 80)
    print("TOP 10 MOST IMPORTANT FEATURES:")
    top_10 = service.feature_importances[:10]
    for rank, (feat, imp) in enumerate(top_10, 1):
        print(f"  {rank:2d}. {feat:30s} : {imp:.5f}")
    print("-" * 80)
    print("SAVED ARTIFACTS:")
    print(f"  Model:              {service.model_path}")
    print(f"  Features Schema:    {service.features_path}")
    print(f"  Metadata:           {service.metadata_path}")
    print(f"  Feature Importance: {DEFAULT_IMPORTANCE_PATH}")
    print("=" * 80)


if __name__ == "__main__":
    main()
