"""Comprehensive End-to-End Tests for Phase 6 Recommendation Orchestration.

Tests the full recommendation pipeline connecting Phase 1 (Assessment),
Phase 2 (Nutrition), Phase 3 (Workout), Phase 4 (Feedback Adaptation),
and Phase 5 (Supervised ML Progression).
"""

from __future__ import annotations

import copy
from typing import Any
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import app
from app.calculators import UserAssessmentEngine
from app.exceptions import RecommendationSystemError
from app.feedback_system import InMemoryFeedbackRepository, UserPreferenceLearner, make_exercise_key
from app.ml_progression import MLProgressionService
from app.nutrition_engine import NutritionEngine
from app.recommendation_system import NEUTRAL_SAFETY_ADVISORY, RecommendationSystem
from app.schemas import (
    AdaptationSummary,
    AdaptedWorkoutPlan,
    AssessmentResult,
    MLProgressionInput,
    NutritionPlan,
    ProgressionPrediction,
    RecommendationMetadata,
    RecommendationRequest,
    RecommendationResponse,
    WorkoutFeedbackInput,
)
from app.workout_engine import ExerciseDataLoader, WorkoutEngine


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def clean_system() -> RecommendationSystem:
    """Provide a fresh RecommendationSystem with isolated in-memory repository."""
    repo = InMemoryFeedbackRepository()
    loader = ExerciseDataLoader()
    learner = UserPreferenceLearner(repo, loader)
    return RecommendationSystem(
        feedback_repository=repo,
        exercise_loader=loader,
        user_preference_learner=learner,
    )


@pytest.fixture
def test_client() -> TestClient:
    """FastAPI TestClient for the recommendation API."""
    return TestClient(app)


# ==============================================================================
# Test 1 — Beginner Bulking
# ==============================================================================


def test_beginner_bulking_pipeline(clean_system: RecommendationSystem) -> None:
    """Test 1: Beginner Bulking pipeline execution and section generation.

    User profile:
        male, age 22, height 179 cm, weight 65 kg, beginner, bulking, 3 meals, 4 training days.
    """
    request = RecommendationRequest(
        user_id="user_beginner_bulking",
        height=179.0,
        weight=65.0,
        sex="male",
        age=22,
        fitness_level="beginner",
        goal="bulking",
        meals_per_day=3,
        training_days=4,
    )

    response = clean_system.generate_recommendation(request)

    # 1. Verify structure and type compliance
    assert isinstance(response, RecommendationResponse)
    assert isinstance(response.assessment, AssessmentResult)
    assert isinstance(response.nutrition, NutritionPlan)
    assert isinstance(response.workout, AdaptedWorkoutPlan)
    assert isinstance(response.adaptation, AdaptationSummary)
    assert isinstance(response.progression, ProgressionPrediction)
    assert isinstance(response.metadata, RecommendationMetadata)
    assert isinstance(response.warnings, list)

    # 2. Verify Assessment values
    assert response.assessment.bmi > 0
    assert response.assessment.goal == "bulking"
    assert response.assessment.target_calories > response.assessment.tdee_kcal  # +12% surplus
    assert response.assessment.protein_g > 0
    assert response.assessment.carbs_g > 0
    assert response.assessment.fat_g > 0

    # 3. Verify Nutrition Plan
    assert response.nutrition.meal_frequency == 3
    assert response.nutrition.goal == "bulking"
    assert len(response.nutrition.meals) == 3
    assert response.nutrition.actual_calories > 0
    for meal in response.nutrition.meals:
        assert len(meal.foods) > 0
        assert meal.meal_calories > 0

    # 4. Verify Workout Plan
    assert response.workout.training_days == 4
    assert response.workout.fitness_level == "beginner"
    assert response.workout.goal == "bulking"
    assert len(response.workout.days) == 4
    for day in response.workout.days:
        assert len(day.exercises) > 0
        assert len(day.warmup) > 0
        # Beginner exercises should include fallback for machines and safety warnings
        for ex in day.exercises:
            assert ex.exercise_id > 0
            assert ex.body_region in ("Upper", "Lower")

    # 5. Verify Progression section
    assert response.progression.action in [
        "INCREASE_LOAD",
        "INCREASE_REPS",
        "MAINTAIN",
        "DELOAD",
    ]
    assert 0.0 <= response.progression.confidence <= 1.0
    assert "DELOAD" in response.progression.probabilities

    # 6. Verify Metadata & Warnings
    assert response.metadata.pipeline == [
        "assessment",
        "nutrition",
        "workout",
        "adaptation",
        "progression",
    ]
    assert response.metadata.phase_versions["phase_6"] == "6.0.0 (End-to-End Orchestration)"
    assert any("Beginner Safety Advisory" in w for w in response.warnings)


# ==============================================================================
# Test 2 — Intermediate Cutting
# ==============================================================================


def test_intermediate_cutting_pipeline(clean_system: RecommendationSystem) -> None:
    """Test 2: Intermediate Cutting pipeline execution across all sections."""
    request = RecommendationRequest(
        user_id="user_intermediate_cutting",
        height=175.0,
        weight=80.0,
        sex="female",
        age=28,
        fitness_level="intermediate",
        goal="cutting",
        meals_per_day=4,
        training_days=4,
    )

    response = clean_system.generate_recommendation(request)

    # Assessment
    assert response.assessment.goal == "cutting"
    assert response.assessment.target_calories < response.assessment.tdee_kcal  # -20% deficit
    assert response.assessment.protein_g == round(80.0 * 2.2, 2)  # 2.2 g/kg for cutting

    # Nutrition
    assert response.nutrition.meal_frequency == 4
    assert len(response.nutrition.meals) == 4

    # Workout
    assert response.workout.fitness_level == "intermediate"
    assert response.workout.training_days == 4
    assert len(response.workout.days) == 4

    # Progression
    assert response.progression.action in [
        "INCREASE_LOAD",
        "INCREASE_REPS",
        "MAINTAIN",
        "DELOAD",
    ]
    assert response.metadata.fallback_used is False or response.metadata.model_used is True


# ==============================================================================
# Test 3 — Advanced Maintenance
# ==============================================================================


def test_advanced_maintenance_pipeline(clean_system: RecommendationSystem) -> None:
    """Test 3: Advanced Maintenance pipeline execution across all sections."""
    request = RecommendationRequest(
        user_id="user_advanced_maint",
        height=185.0,
        weight=90.0,
        sex="male",
        age=32,
        fitness_level="advanced",
        goal="maintenance",
        meals_per_day=5,
        training_days=5,
    )

    response = clean_system.generate_recommendation(request)

    # Assessment
    assert response.assessment.goal == "maintenance"
    assert response.assessment.target_calories == response.assessment.tdee_kcal

    # Nutrition
    assert response.nutrition.meal_frequency == 5
    assert len(response.nutrition.meals) == 5

    # Workout
    assert response.workout.fitness_level == "advanced"
    assert response.workout.training_days == 5
    assert len(response.workout.days) == 5

    # Progression
    assert response.progression.action in [
        "INCREASE_LOAD",
        "INCREASE_REPS",
        "MAINTAIN",
        "DELOAD",
    ]


# ==============================================================================
# Test 4 — Invalid Input Validation
# ==============================================================================


def test_invalid_input_validation() -> None:
    """Test 4: Verify proper validation errors for physically impossible or invalid parameters."""
    valid_base = {
        "user_id": "val_user",
        "height": 175.0,
        "weight": 70.0,
        "sex": "male",
        "age": 25,
        "fitness_level": "intermediate",
        "goal": "bulking",
        "meals_per_day": 4,
        "training_days": 4,
    }

    # 1. Impossible height (<= 0 or > 300)
    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["height"] = -5.0
        RecommendationRequest(**payload)

    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["height"] = 400.0
        RecommendationRequest(**payload)

    # 2. Impossible weight (<= 0 or > 500)
    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["weight"] = 0.0
        RecommendationRequest(**payload)

    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["weight"] = 650.0
        RecommendationRequest(**payload)

    # 3. Invalid age (<= 0 or > 120)
    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["age"] = 0
        RecommendationRequest(**payload)

    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["age"] = 150
        RecommendationRequest(**payload)

    # 4. Invalid goal
    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["goal"] = "lean_bulk_custom"
        RecommendationRequest(**payload)

    # 5. Invalid fitness level
    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["fitness_level"] = "olympian"
        RecommendationRequest(**payload)

    # 6. Invalid training days (< 2 or > 5)
    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["training_days"] = 1
        RecommendationRequest(**payload)

    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["training_days"] = 7
        RecommendationRequest(**payload)

    # 7. Invalid meals per day (< 3 or > 6)
    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["meals_per_day"] = 2
        RecommendationRequest(**payload)

    with pytest.raises(ValidationError):
        payload = copy.deepcopy(valid_base)
        payload["meals_per_day"] = 8
        RecommendationRequest(**payload)


# ==============================================================================
# Test 5 — ML Available
# ==============================================================================


def test_ml_model_available(clean_system: RecommendationSystem) -> None:
    """Test 5: Verify model_used == True when model artifact is present and valid."""
    assert clean_system.ml_service.is_model_available is True

    request = RecommendationRequest(
        user_id="user_ml_available",
        height=180.0,
        weight=75.0,
        sex="male",
        age=24,
        fitness_level="intermediate",
        goal="bulking",
        meals_per_day=4,
        training_days=4,
    )

    response = clean_system.generate_recommendation(request)

    assert response.metadata.model_used is True
    assert response.metadata.fallback_used is False
    assert response.metadata.safety_override is False
    assert response.progression.confidence > 0.0
    assert len(response.progression.probabilities) == 4


# ==============================================================================
# Test 6 — ML Unavailable (Fallback Graceful Degradation)
# ==============================================================================


def test_ml_unavailable_fallback(clean_system: RecommendationSystem) -> None:
    """Test 6: Simulate missing ML artifact and verify deterministic fallback succeeds."""
    # Temporarily simulate unavailable model
    original_model = clean_system.ml_service.model
    clean_system.ml_service.model = None

    try:
        assert clean_system.ml_service.is_model_available is False

        request = RecommendationRequest(
            user_id="user_ml_fallback",
            height=180.0,
            weight=75.0,
            sex="male",
            age=24,
            fitness_level="intermediate",
            goal="bulking",
            meals_per_day=4,
            training_days=4,
        )

        response = clean_system.generate_recommendation(request)

        # Pipeline must not crash
        assert response is not None
        assert response.metadata.fallback_used is True
        assert response.metadata.model_used is False
        assert "fallback" in response.progression.model_version.lower()
        assert response.progression.action in [
            "INCREASE_LOAD",
            "INCREASE_REPS",
            "MAINTAIN",
            "DELOAD",
        ]
        # Verify advisory warning is exposed
        assert any("fallback was applied" in w for w in response.warnings)
    finally:
        # Restore model
        clean_system.ml_service.model = original_model


# ==============================================================================
# Test 7 — Safety Override Priority
# ==============================================================================


def test_safety_override_with_pain(clean_system: RecommendationSystem) -> None:
    """Test 7: Pain/discomfort feedback triggers safety override, halts progression, and excludes blocked exercise."""
    user_id = "user_safety_priority"

    # User reports pain during exercise ID 1 (Upper catalog)
    pain_feedback = WorkoutFeedbackInput(
        user_id=user_id,
        exercise_id=1,
        body_region="upper",
        weight_lifted=60.0,
        reps_done=8,
        sets_done=3,
        rpe=9.5,
        difficulty="hard",
        pain_discomfort=True,
        liked_exercise=False,
        completed=False,
    )

    request = RecommendationRequest(
        user_id=user_id,
        height=178.0,
        weight=72.0,
        sex="male",
        age=26,
        fitness_level="intermediate",
        goal="bulking",
        meals_per_day=4,
        training_days=4,
        feedback_history=[pain_feedback],
    )

    response = clean_system.generate_recommendation(request)

    # 1. Progression safety override
    assert response.progression.safety_override is True
    assert response.progression.action == "DELOAD"
    assert response.metadata.safety_override is True

    # 2. Blocked exercise must NOT appear anywhere in the recommended plan
    for day in response.workout.days:
        for ex in day.exercises:
            assert not (ex.exercise_id == 1 and ex.body_region.lower() == "upper"), (
                f"Blocked exercise (upper:1) was found in recommended workout day '{day.day_name}'!"
            )

    # 3. Adaptation summary tracks blocked exercise
    assert "upper:1" in response.adaptation.blocked_exercises
    assert response.adaptation.adapted is True

    # 4. Neutral non-diagnostic safety warning is attached
    assert NEUTRAL_SAFETY_ADVISORY in response.warnings


# ==============================================================================
# Test 8 — Preference Adaptation
# ==============================================================================


def test_preference_adaptation_influence(clean_system: RecommendationSystem) -> None:
    """Test 8: Strongly disliked exercise influences recommendation ranking without violating safety or split."""
    user_id = "user_dislike_test"

    # Dislike feedback repeated for an exercise (without pain)
    dislike_feedback_1 = WorkoutFeedbackInput(
        user_id=user_id,
        exercise_id=2,
        body_region="upper",
        weight_lifted=20.0,
        reps_done=10,
        sets_done=3,
        rpe=8.5,
        difficulty="hard",
        pain_discomfort=False,
        liked_exercise=False,
        completed=True,
    )
    dislike_feedback_2 = WorkoutFeedbackInput(
        user_id=user_id,
        exercise_id=2,
        body_region="upper",
        weight_lifted=20.0,
        reps_done=10,
        sets_done=3,
        rpe=8.5,
        difficulty="hard",
        pain_discomfort=False,
        liked_exercise=False,
        completed=True,
    )

    request = RecommendationRequest(
        user_id=user_id,
        height=180.0,
        weight=75.0,
        sex="male",
        age=24,
        fitness_level="intermediate",
        goal="bulking",
        meals_per_day=4,
        training_days=4,
        feedback_history=[dislike_feedback_1, dislike_feedback_2],
    )

    response = clean_system.generate_recommendation(request)

    # Exercise should be recorded as discouraged or scored down
    profile = clean_system.feedback_repository.get_user_profile(user_id)
    pref_state = profile.exercise_preferences.get("upper:2")
    assert pref_state is not None
    assert pref_state.dislike_count >= 2
    assert pref_state.preference_score < 0.0

    # Workout structure preserved
    assert len(response.workout.days) == 4
    for day in response.workout.days:
        assert len(day.exercises) > 0


# ==============================================================================
# Test 9 — Fast API Endpoint (POST /api/v1/recommendation)
# ==============================================================================


def test_api_recommendation_endpoint(test_client: TestClient) -> None:
    """Test API endpoint POST /api/v1/recommendation integration."""
    payload = {
        "user_id": "api_test_user",
        "height": 179.0,
        "weight": 65.0,
        "sex": "male",
        "age": 22,
        "fitness_level": "beginner",
        "goal": "bulking",
        "meals_per_day": 3,
        "training_days": 4,
    }

    res = test_client.post("/api/v1/recommendation", json=payload)
    assert res.status_code == 200
    data = res.json()

    assert "assessment" in data
    assert "nutrition" in data
    assert "workout" in data
    assert "adaptation" in data
    assert "progression" in data
    assert "warnings" in data
    assert "metadata" in data

    assert data["assessment"]["goal"] == "bulking"
    assert data["nutrition"]["meal_frequency"] == 3
    assert data["workout"]["training_days"] == 4
    assert data["metadata"]["model_used"] in (True, False)


def test_api_recommendation_invalid_input(test_client: TestClient) -> None:
    """Test API endpoint returns 422 Unprocessable Entity for invalid parameters."""
    invalid_payload = {
        "user_id": "api_invalid_user",
        "height": -100.0,  # Invalid
        "weight": 65.0,
        "sex": "male",
        "age": 22,
        "fitness_level": "beginner",
        "goal": "bulking",
        "meals_per_day": 3,
        "training_days": 4,
    }

    res = test_client.post("/api/v1/recommendation", json=invalid_payload)
    assert res.status_code == 422


# ==============================================================================
# Test 10 — Aliases & Determinism
# ==============================================================================


def test_aliases_and_determinism(clean_system: RecommendationSystem) -> None:
    """Verify that aliases (height_cm, weight_kg, meal_frequency) produce identical deterministic outputs."""
    req_canonical = RecommendationRequest(
        user_id="determ_user",
        height=175.0,
        weight=70.0,
        sex="male",
        age=25,
        fitness_level="intermediate",
        goal="maintenance",
        meals_per_day=4,
        training_days=3,
    )

    req_aliased = RecommendationRequest(
        user_id="determ_user",
        height_cm=175.0,  # type: ignore[call-arg]
        weight_kg=70.0,  # type: ignore[call-arg]
        sex="male",
        age=25,
        fitness_level="intermediate",
        goal="maintenance",
        meal_frequency=4,  # type: ignore[call-arg]
        training_days=3,
    )

    assert req_canonical.height == req_aliased.height
    assert req_canonical.weight == req_aliased.weight
    assert req_canonical.meals_per_day == req_aliased.meals_per_day

    res_1 = clean_system.generate_recommendation(req_canonical)
    res_2 = clean_system.generate_recommendation(req_aliased)

    assert res_1.assessment.target_calories == res_2.assessment.target_calories
    assert res_1.nutrition.actual_calories == res_2.nutrition.actual_calories
    assert len(res_1.workout.days) == len(res_2.workout.days)
    assert res_1.progression.action == res_2.progression.action


# ==============================================================================
# Test 11 — Explicit ML Progression Input
# ==============================================================================


def test_explicit_progression_input(clean_system: RecommendationSystem) -> None:
    """Verify that passing explicit progression_input evaluates the specified exercise."""
    prog_input = MLProgressionInput(
        user_id="custom_ml_user",
        age=26,
        sex="female",
        fitness_level="intermediate",
        training_days=4,
        goal="cutting",
        BMI=22.5,
        exercise_id=10,
        body_region="lower",
        muscle_group="Quadriceps",
        equipment="Barbell",
        exercise_type="Strength",
        is_compound=1,
        is_isolation=0,
        weight_kg=70.0,
        reps_completed=12,
        target_reps=10,
        sets_completed=4,
        target_sets=4,
        rpe=6.5,
        difficulty="optimal",
        completed=True,
        liked=True,
        pain=False,
        discomfort=False,
    )

    request = RecommendationRequest(
        user_id="custom_ml_user",
        height=168.0,
        weight=60.0,
        sex="female",
        age=26,
        fitness_level="intermediate",
        goal="cutting",
        meals_per_day=4,
        training_days=4,
        progression_input=prog_input,
    )

    response = clean_system.generate_recommendation(request)

    assert response.progression is not None
    assert response.progression.action in [
        "INCREASE_LOAD",
        "INCREASE_REPS",
        "MAINTAIN",
        "DELOAD",
    ]
    # Comfortable completion at low RPE (6.5) should typically yield INCREASE_LOAD or INCREASE_REPS
    assert response.progression.action in ["INCREASE_LOAD", "INCREASE_REPS"]
