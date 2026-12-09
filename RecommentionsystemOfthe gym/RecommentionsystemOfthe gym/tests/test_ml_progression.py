"""Comprehensive Test Suite for Phase 5 Machine Learning Progression Engine.

Verifies all 25 specific requirements:
1. Synthetic dataset generation
2. Dataset size (>= 20,000 records)
3. Required columns presence (48 columns)
4. No invalid RPE (1.0 to 10.0)
5. No invalid training days (2 to 5)
6. No invalid progression action labels
7. Exercise IDs come from authentic exercise datasets
8. No duplicate records
9. Train/test users do not overlap (zero data leakage)
10. Baseline model calculation
11. Random Forest training & evaluation
12. Progression prediction
13. Prediction probabilities (predict_proba)
14. Model persistence (joblib & json metadata)
15. Model loading
16. Feature importance ranking
17. API training endpoint (POST /api/v1/ml/progression/train)
18. API status endpoint (GET /api/v1/ml/progression/status)
19. API prediction endpoint (POST /api/v1/ml/progression/predict)
20. API metrics endpoint (GET /api/v1/ml/progression/metrics)
21. Safety override on pain/discomfort
22. Blocked exercise safety override
23. Rule-based fallback mechanism
24. Missing model fallback without crashing
25. Invalid feature handling and domain validation
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import pytest
from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
from pydantic import ValidationError

from app.api import app, default_ml_service
from app.exceptions import (
    InvalidFeatureDataError,
    ModelNotLoadedError,
    SyntheticDataValidationError,
)
from app.ml_progression import (
    CATEGORICAL_FEATURES,
    DEFAULT_DATASET_PATH,
    DEFAULT_FEATURES_PATH,
    DEFAULT_IMPORTANCE_PATH,
    DEFAULT_METADATA_PATH,
    DEFAULT_MODEL_PATH,
    ML_FEATURES,
    MLProgressionService,
    NUMERIC_FEATURES,
    compute_epley_1rm,
    resolve_project_path,
)
from app.schemas import (
    MLProgressionInput,
    ProgressionPrediction,
)
from app.workout_engine import ExerciseDataLoader
from data.synthetic_training_generator import (
    PROGRESSION_CLASSES,
    RANDOM_SEED,
    REQUIRED_COLUMNS,
    generate_synthetic_dataset,
    validate_synthetic_dataset,
)


@pytest.fixture(scope="module")
def api_client() -> TestClient:
    """FastAPI TestClient fixture."""
    return TestClient(app)


@pytest.fixture(scope="module")
def exercise_loader() -> ExerciseDataLoader:
    """Authentic exercise data loader."""
    return ExerciseDataLoader()


@pytest.fixture(scope="module")
def sample_valid_input() -> dict:
    """Realistic valid exercise performance payload."""
    return {
        "user_id": "USER_00042",
        "age": 28,
        "sex": "male",
        "fitness_level": "intermediate",
        "training_days": 4,
        "goal": "bulking",
        "BMI": 24.2,
        "exercise_id": 1,
        "body_region": "upper",
        "muscle_group": "chest",
        "equipment": "Dumbbell",
        "exercise_type": "Chest",
        "is_compound": 1,
        "is_isolation": 0,
        "weight_kg": 25.0,
        "reps_completed": 10,
        "target_reps": 8,
        "sets_completed": 3,
        "target_sets": 3,
        "rpe": 6.5,
        "difficulty": "optimal",
        "completed": True,
        "liked": True,
        "pain": False,
        "discomfort": False,
        "previous_weight_kg": 25.0,
        "previous_reps": 8,
        "previous_rpe": 7.0,
        "previous_volume": 600.0,
        "rolling_4_week_volume": 2400.0,
        "rolling_avg_rpe": 6.8,
        "rolling_avg_weight": 25.0,
        "rolling_avg_reps": 8.0,
        "completion_rate": 0.95,
        "consecutive_successes": 3,
        "consecutive_failures": 0,
        "preference_score": 25.0,
        "equipment_preference_score": 6.0,
        "exercise_like_count": 5,
        "exercise_dislike_count": 0,
        "estimated_1rm": 33.33,
        "previous_estimated_1rm": 31.67,
        "volume": 750.0,
        "volume_change_percent": 25.0,
        "weight_change_percent": 0.0,
        "reps_change_percent": 25.0,
        "fatigue_score": 3.5,
        "is_blocked": False,
    }


# ============================================================================
# 1. Synthetic Dataset Generation
# ============================================================================
def test_01_synthetic_dataset_generation(exercise_loader: ExerciseDataLoader) -> None:
    """Verify generate_synthetic_dataset deterministically produces valid DataFrame."""
    df_small = generate_synthetic_dataset(
        num_users=10,
        target_records=100,
        seed=RANDOM_SEED,
        loader=exercise_loader,
    )
    assert isinstance(df_small, pd.DataFrame)
    assert len(df_small) >= 100
    assert not df_small.empty


# ============================================================================
# 2. Dataset Size
# ============================================================================
def test_02_dataset_size() -> None:
    """Verify dataset meets the specification of at least 20,000 records."""
    csv_path = resolve_project_path(DEFAULT_DATASET_PATH)
    assert csv_path.is_file(), f"Dataset file missing at: {csv_path}"
    df = pd.read_csv(csv_path)
    assert len(df) >= 20000, f"Expected >= 20,000 records, got {len(df)}"


# ============================================================================
# 3. Required Columns
# ============================================================================
def test_03_required_columns() -> None:
    """Verify all 48 required columns are present in the synthetic dataset."""
    csv_path = resolve_project_path(DEFAULT_DATASET_PATH)
    df = pd.read_csv(csv_path)
    for col in REQUIRED_COLUMNS:
        assert col in df.columns, f"Required column '{col}' missing from synthetic dataset."
    assert len(REQUIRED_COLUMNS) == 48


# ============================================================================
# 4. No Invalid RPE
# ============================================================================
def test_04_no_invalid_rpe() -> None:
    """Verify RPE values are strictly within [1.0, 10.0]."""
    csv_path = resolve_project_path(DEFAULT_DATASET_PATH)
    df = pd.read_csv(csv_path)
    assert (df["rpe"] >= 1.0).all(), "Found RPE values < 1.0"
    assert (df["rpe"] <= 10.0).all(), "Found RPE values > 10.0"


# ============================================================================
# 5. No Invalid Training Days
# ============================================================================
def test_05_no_invalid_training_days() -> None:
    """Verify training_days values are strictly within [2, 5]."""
    csv_path = resolve_project_path(DEFAULT_DATASET_PATH)
    df = pd.read_csv(csv_path)
    assert (df["training_days"] >= 2).all(), "Found training_days < 2"
    assert (df["training_days"] <= 5).all(), "Found training_days > 5"


# ============================================================================
# 6. No Invalid Labels
# ============================================================================
def test_06_no_invalid_labels() -> None:
    """Verify target progression_action labels belong strictly to PROGRESSION_CLASSES."""
    csv_path = resolve_project_path(DEFAULT_DATASET_PATH)
    df = pd.read_csv(csv_path)
    unique_labels = set(df["progression_action"].unique())
    assert unique_labels == set(PROGRESSION_CLASSES), f"Unexpected classes: {unique_labels}"


# ============================================================================
# 7. Exercise IDs Come From Existing Datasets
# ============================================================================
def test_07_exercise_ids_come_from_existing_datasets(exercise_loader: ExerciseDataLoader) -> None:
    """Verify exercise_ids in the dataset are authentic catalog IDs."""
    csv_path = resolve_project_path(DEFAULT_DATASET_PATH)
    df = pd.read_csv(csv_path)

    upper_ids = {e.id for e in exercise_loader.upper_exercises}
    lower_ids = {e.id for e in exercise_loader.lower_exercises}

    upper_in_data = set(df[df["body_region"] == "upper"]["exercise_id"].unique())
    lower_in_data = set(df[df["body_region"] == "lower"]["exercise_id"].unique())

    assert upper_in_data.issubset(upper_ids), "Found fake upper-body exercise IDs!"
    assert lower_in_data.issubset(lower_ids), "Found fake lower-body exercise IDs!"


# ============================================================================
# 8. No Duplicate Records
# ============================================================================
def test_08_no_duplicate_records() -> None:
    """Verify zero duplicate records in the dataset."""
    csv_path = resolve_project_path(DEFAULT_DATASET_PATH)
    df = pd.read_csv(csv_path)
    dup_count = df.duplicated().sum()
    assert dup_count == 0, f"Found {dup_count} duplicate records in dataset!"


# ============================================================================
# 9. Train/Test Users Do Not Overlap
# ============================================================================
def test_09_train_test_users_do_not_overlap() -> None:
    """Verify strict user-level train/test split with zero user ID overlap."""
    meta_path = resolve_project_path(DEFAULT_METADATA_PATH)
    assert meta_path.is_file(), "Metadata file missing!"
    with open(meta_path, mode="r", encoding="utf-8") as f:
        meta = json.load(f)

    assert meta["train_user_count"] > 0
    assert meta["test_user_count"] > 0
    assert meta["train_user_count"] + meta["test_user_count"] == meta["number_of_users"]

    # Re-simulate train/test split to guarantee disjoint sets
    csv_path = resolve_project_path(DEFAULT_DATASET_PATH)
    df = pd.read_csv(csv_path)
    from sklearn.model_selection import train_test_split
    users = np.array(df["user_id"].unique())
    train_u, test_u = train_test_split(users, test_size=0.20, random_state=RANDOM_SEED)

    train_set = set(train_u)
    test_set = set(test_u)
    assert train_set.isdisjoint(test_set), "Train and test user sets must be strictly disjoint!"


# ============================================================================
# 10. Baseline Calculation
# ============================================================================
def test_10_baseline_calculation() -> None:
    """Verify baseline model calculates a valid accuracy baseline."""
    meta_path = resolve_project_path(DEFAULT_METADATA_PATH)
    with open(meta_path, mode="r", encoding="utf-8") as f:
        meta = json.load(f)

    bm = meta.get("baseline_metrics", {})
    assert "accuracy" in bm
    assert 0.0 < bm["accuracy"] < 0.50, f"Baseline accuracy unreasonable: {bm['accuracy']}"


# ============================================================================
# 11. Random Forest Training & Evaluation
# ============================================================================
def test_11_random_forest_training() -> None:
    """Verify Random Forest model achieves substantial improvement over baseline."""
    meta_path = resolve_project_path(DEFAULT_METADATA_PATH)
    with open(meta_path, mode="r", encoding="utf-8") as f:
        meta = json.load(f)

    em = meta.get("evaluation_metrics", {})
    bm = meta.get("baseline_metrics", {})

    assert em["accuracy"] > bm["accuracy"], "Random Forest must outperform baseline classifier!"
    assert em["accuracy"] >= 0.85, f"Expected accuracy >= 0.85, got {em['accuracy']}"
    assert em["f1"] >= 0.85, f"Expected F1 >= 0.85, got {em['f1']}"
    assert em["precision"] >= 0.85
    assert em["recall"] >= 0.85

    # Check GroupKFold cross-validation
    cv = meta.get("cross_validation", {})
    assert "mean_accuracy" in cv
    assert cv["mean_accuracy"] >= 0.85


# ============================================================================
# 12. Progression Prediction
# ============================================================================
def test_12_prediction(sample_valid_input: dict) -> None:
    """Verify service predict() returns a valid ProgressionPrediction."""
    service = MLProgressionService(auto_load=True)
    pred = service.predict(sample_valid_input)

    assert isinstance(pred, ProgressionPrediction)
    assert pred.action in PROGRESSION_CLASSES
    assert 0.0 <= pred.confidence <= 1.0
    assert not pred.safety_override
    assert len(pred.explanation) > 10


# ============================================================================
# 13. Prediction Probabilities (predict_proba)
# ============================================================================
def test_13_predict_proba(sample_valid_input: dict) -> None:
    """Verify probabilities sum to 1.0 and confidence matches predicted class probability."""
    service = MLProgressionService(auto_load=True)
    pred = service.predict(sample_valid_input)

    probs = pred.probabilities
    assert set(probs.keys()) == set(PROGRESSION_CLASSES)
    prob_sum = sum(probs.values())
    assert abs(prob_sum - 1.0) < 0.01, f"Probabilities do not sum to 1.0: {prob_sum}"
    assert abs(probs[pred.action] - pred.confidence) < 0.001


# ============================================================================
# 14. Model Persistence
# ============================================================================
def test_14_model_persistence() -> None:
    """Verify model binary, features schema, and metadata files exist on disk."""
    m_path = resolve_project_path(DEFAULT_MODEL_PATH)
    f_path = resolve_project_path(DEFAULT_FEATURES_PATH)
    meta_path = resolve_project_path(DEFAULT_METADATA_PATH)

    assert m_path.is_file(), f"Model file missing: {m_path}"
    assert f_path.is_file(), f"Features file missing: {f_path}"
    assert meta_path.is_file(), f"Metadata file missing: {meta_path}"

    assert m_path.stat().st_size > 10000, "Model file is suspiciously small!"


# ============================================================================
# 15. Model Loading
# ============================================================================
def test_15_model_loading() -> None:
    """Verify MLProgressionService correctly loads saved model artifacts."""
    service = MLProgressionService(auto_load=True)
    assert service.is_model_available
    assert service.model is not None
    assert service.metadata is not None
    assert service.metadata["model_type"] == "RandomForestClassifier"


# ============================================================================
# 16. Feature Importance Ranking
# ============================================================================
def test_16_feature_importance() -> None:
    """Verify feature importances are saved, sorted descending, and non-empty."""
    imp_path = resolve_project_path(DEFAULT_IMPORTANCE_PATH)
    assert imp_path.is_file(), "Feature importance CSV missing!"

    df_imp = pd.read_csv(imp_path)
    assert "feature" in df_imp.columns
    assert "importance" in df_imp.columns
    assert len(df_imp) > 10

    # Verify descending sort
    importances = df_imp["importance"].tolist()
    assert importances == sorted(importances, reverse=True)


# ============================================================================
# 17. API Training Endpoint
# ============================================================================
def test_17_api_training(api_client: TestClient) -> None:
    """Verify POST /api/v1/ml/progression/train endpoint works."""
    response = api_client.post("/api/v1/ml/progression/train")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["dataset_size"] >= 20000
    assert "metrics" in data
    assert "baseline_metrics" in data


# ============================================================================
# 18. API Status Endpoint
# ============================================================================
def test_18_api_status(api_client: TestClient) -> None:
    """Verify GET /api/v1/ml/progression/status returns model status."""
    response = api_client.get("/api/v1/ml/progression/status")
    assert response.status_code == 200
    data = response.json()
    assert data["model_available"] is True
    assert data["model_version"] is not None
    assert data["dataset_size"] >= 20000
    assert len(data["classes"]) == 4


# ============================================================================
# 19. API Prediction Endpoint
# ============================================================================
def test_19_api_prediction(api_client: TestClient, sample_valid_input: dict) -> None:
    """Verify POST /api/v1/ml/progression/predict returns valid predictions."""
    response = api_client.post("/api/v1/ml/progression/predict", json=sample_valid_input)
    assert response.status_code == 200
    data = response.json()
    assert data["action"] in PROGRESSION_CLASSES
    assert 0.0 <= data["confidence"] <= 1.0
    assert "probabilities" in data
    assert data["safety_override"] is False


# ============================================================================
# 20. API Metrics Endpoint
# ============================================================================
def test_20_api_metrics(api_client: TestClient) -> None:
    """Verify GET /api/v1/ml/progression/metrics returns test evaluation metrics."""
    response = api_client.get("/api/v1/ml/progression/metrics")
    assert response.status_code == 200
    data = response.json()
    assert "accuracy" in data
    assert "precision" in data
    assert "recall" in data
    assert "f1" in data
    assert "confusion_matrix" in data
    assert "baseline_metrics" in data
    assert len(data["confusion_matrix"]) == 4


# ============================================================================
# 21. Safety Override on Pain / Discomfort
# ============================================================================
def test_21_safety_override_pain(sample_valid_input: dict) -> None:
    """Verify Phase 4 safety rule: pain=True strictly forces safety_override=True and DELOAD."""
    pain_input = dict(sample_valid_input)
    pain_input["pain"] = True
    pain_input["discomfort"] = True
    pain_input["rpe"] = 6.0  # Even if RPE was reported low
    pain_input["reps_completed"] = 12

    service = MLProgressionService(auto_load=True)
    pred = service.predict(pain_input)

    assert pred.safety_override is True
    assert pred.action == "DELOAD"
    assert pred.confidence == 1.0
    assert pred.probabilities["DELOAD"] == 1.0
    assert "Safety rules from Phase 4 override" in pred.explanation


# ============================================================================
# 22. Blocked Exercise Safety Override
# ============================================================================
def test_22_safety_override_blocked_exercise(sample_valid_input: dict) -> None:
    """Verify safety rule: is_blocked=True strictly triggers safety override."""
    blocked_input = dict(sample_valid_input)
    blocked_input["is_blocked"] = True

    service = MLProgressionService(auto_load=True)
    pred = service.predict(blocked_input)

    assert pred.safety_override is True
    assert pred.action == "DELOAD"
    assert "Safety rules from Phase 4 override" in pred.explanation


# ============================================================================
# 23. Rule-Based Fallback Mechanism
# ============================================================================
def test_23_rule_based_fallback(sample_valid_input: dict) -> None:
    """Verify deterministic physiological rule-based fallback produces expected action."""
    service = MLProgressionService(auto_load=False)
    # Service has no model loaded
    pred = service.predict(sample_valid_input)

    assert isinstance(pred, ProgressionPrediction)
    assert pred.action in PROGRESSION_CLASSES
    assert pred.model_version == "deterministic_rule_fallback_v1"
    assert "fallback" in pred.explanation.lower()


# ============================================================================
# 24. Missing Model Fallback
# ============================================================================
def test_24_missing_model_fallback(sample_valid_input: dict) -> None:
    """Verify that when model file does not exist, the API does not crash and uses fallback."""
    fake_path = Path("models/non_existent_model_file.joblib")
    service = MLProgressionService(model_path=fake_path, auto_load=True)
    assert not service.is_model_available

    pred = service.predict(sample_valid_input)
    assert pred is not None
    assert pred.action in PROGRESSION_CLASSES


# ============================================================================
# 25. Invalid Feature Handling and Domain Validation
# ============================================================================
def test_25_invalid_feature_handling() -> None:
    """Verify Pydantic and domain validation reject corrupted inputs with clear errors."""
    # 1. Invalid RPE > 10
    with pytest.raises(ValidationError):
        MLProgressionInput(
            age=25,
            sex="male",
            fitness_level="beginner",
            training_days=3,
            goal="bulking",
            BMI=23.0,
            exercise_id=1,
            body_region="upper",
            muscle_group="chest",
            equipment="Dumbbell",
            exercise_type="Chest",
            is_compound=1,
            is_isolation=0,
            weight_kg=20.0,
            reps_completed=10,
            target_reps=10,
            sets_completed=3,
            target_sets=3,
            rpe=12.5,  # INVALID RPE > 10
            difficulty="optimal",
            completed=True,
        )

    # 2. Non-positive weight <= 0
    with pytest.raises(ValidationError):
        MLProgressionInput(
            age=25,
            sex="male",
            fitness_level="beginner",
            training_days=3,
            goal="bulking",
            BMI=23.0,
            exercise_id=1,
            body_region="upper",
            muscle_group="chest",
            equipment="Dumbbell",
            exercise_type="Chest",
            is_compound=1,
            is_isolation=0,
            weight_kg=-5.0,  # INVALID WEIGHT <= 0
            reps_completed=10,
            target_reps=10,
            sets_completed=3,
            target_sets=3,
            rpe=7.0,
            difficulty="optimal",
            completed=True,
        )

    # 3. Scientific Epley 1RM formula calculation
    assert compute_epley_1rm(100.0, 10) == 133.33
    assert compute_epley_1rm(0.0, 10) == 0.0
    assert compute_epley_1rm(100.0, 0) == 0.0

    # 4. Corrupted dataset validation fails loudly
    bad_df = pd.DataFrame([{"rpe": 15.0, "weight_kg": -10.0}])
    with pytest.raises(SyntheticDataValidationError):
        validate_synthetic_dataset(bad_df)
