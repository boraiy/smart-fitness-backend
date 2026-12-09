"""Phase 7 Final Validation, Real-World Testing & Production Readiness Test Suite.

Comprehensive validation covering:
- End-to-end user scenarios across goals, fitness levels, meal & training frequencies
- Physiological edge cases (boundary weights, heights, ages, sexes)
- Input validation & HTTP error handling
- Food & Exercise database integrity checks
- Safety hierarchy verification (Safety > Blocked > Preference > ML > Normal)
- ML model prediction, probabilities, safety override, and deterministic fallback
- Deterministic reproducibility
- Latency & performance benchmarks
"""

from __future__ import annotations

import copy
from pathlib import Path
import time
from typing import Any
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import app, default_repository
from app.calculators import UserAssessmentEngine
from app.exceptions import (
    AssessmentCalculationError,
    DatasetValidationError,
    ExerciseBlockedError,
    FeedbackSystemError,
    InvalidMacroDistributionError,
    MLProgressionError,
    ModelNotLoadedError,
    NutritionPlanningError,
    RecommendationSystemError,
    WorkoutEngineError,
)
from app.feedback_system import (
    AdaptiveWorkoutEngine,
    FeedbackRepository,
    InMemoryFeedbackRepository,
    UserPreferenceLearner,
    make_exercise_key,
)
from app.ml_progression import (
    CATEGORICAL_FEATURES,
    ML_FEATURES,
    NUMERIC_FEATURES,
    MLProgressionService,
)
from app.nutrition_engine import CALORIE_TOLERANCE_PERCENT, FoodDataLoader, NutritionEngine
from app.recommendation_system import NEUTRAL_SAFETY_ADVISORY, RecommendationSystem
from app.schemas import (
    AdaptationSummary,
    AdaptedWorkoutPlan,
    AssessmentResult,
    MLProgressionInput,
    NutritionInput,
    NutritionPlan,
    ProgressionPrediction,
    RecommendationMetadata,
    RecommendationRequest,
    RecommendationResponse,
    WorkoutFeedbackInput,
)
from app.workout_engine import (
    ExerciseDataLoader,
    SplitDataLoader,
    WarmupDataLoader,
    WorkoutEngine,
)


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def clean_system() -> RecommendationSystem:
    """Isolated RecommendationSystem with fresh in-memory feedback repository."""
    repo = InMemoryFeedbackRepository()
    loader = ExerciseDataLoader()
    learner = UserPreferenceLearner(repo, loader)
    return RecommendationSystem(
        feedback_repository=repo,
        exercise_loader=loader,
        user_preference_learner=learner,
    )


@pytest.fixture
def client() -> TestClient:
    """FastAPI TestClient for HTTP API validation."""
    return TestClient(app)


# ==============================================================================
# 1. End-to-End Scenarios Matrix
# ==============================================================================


def test_scenario_1_beginner_bulking(clean_system: RecommendationSystem) -> None:
    """Scenario 1: Beginner Bulking (Male, 22yo, 179cm, 65kg, 4 days, 3 meals)."""
    request = RecommendationRequest(
        user_id="e2e_beginner_bulking",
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

    # 1. Assessment
    assert response.assessment.bmi == round(65.0 / ((1.79) ** 2), 2)
    assert response.assessment.bmr_kcal > 1500.0
    assert response.assessment.tdee_kcal > response.assessment.bmr_kcal
    assert response.assessment.target_calories == round(response.assessment.tdee_kcal * 1.12, 2)
    assert response.assessment.protein_g == round(65.0 * 1.8, 2)
    assert response.assessment.fat_g > 0.0
    assert response.assessment.carbs_g > 0.0

    # 2. Nutrition
    assert response.nutrition.meal_frequency == 3
    assert len(response.nutrition.meals) == 3
    assert response.nutrition.actual_calories > 0.0
    assert abs(response.nutrition.calorie_deviation_percent) <= CALORIE_TOLERANCE_PERCENT

    # 3. Workout
    assert response.workout.training_days == 4
    assert response.workout.fitness_level == "beginner"
    assert len(response.workout.days) == 4
    for day in response.workout.days:
        assert len(day.exercises) >= 4
        assert len(day.warmup) >= 3

    # 4. Progression
    assert response.progression.action in ["INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD"]
    assert response.metadata.model_used is True
    assert response.metadata.safety_override is False


def test_scenario_2_beginner_cutting(clean_system: RecommendationSystem) -> None:
    """Scenario 2: Beginner Cutting (Female, 30yo, 165cm, 70kg, 3 days, 4 meals)."""
    request = RecommendationRequest(
        user_id="e2e_beginner_cutting",
        height=165.0,
        weight=70.0,
        sex="female",
        age=30,
        fitness_level="beginner",
        goal="cutting",
        meals_per_day=4,
        training_days=3,
    )

    response = clean_system.generate_recommendation(request)

    # Caloric deficit check (0.80 multiplier)
    assert response.assessment.target_calories == round(response.assessment.tdee_kcal * 0.80, 2)
    # Higher protein factor for cutting (2.2 g/kg)
    assert response.assessment.protein_g == round(70.0 * 2.2, 2)
    assert len(response.nutrition.meals) == 4
    assert len(response.workout.days) == 3
    assert response.workout.goal == "cutting"


def test_scenario_3_maintenance(clean_system: RecommendationSystem) -> None:
    """Scenario 3: Maintenance (Male, 25yo, 175cm, 75kg, 3 days, 4 meals)."""
    request = RecommendationRequest(
        user_id="e2e_maintenance",
        height=175.0,
        weight=75.0,
        sex="male",
        age=25,
        fitness_level="intermediate",
        goal="maintenance",
        meals_per_day=4,
        training_days=3,
    )

    response = clean_system.generate_recommendation(request)

    assert response.assessment.target_calories == response.assessment.tdee_kcal
    assert response.nutrition.actual_calories > 0.0
    assert len(response.workout.days) == 3


def test_scenario_4_intermediate_user(clean_system: RecommendationSystem) -> None:
    """Scenario 4: Intermediate User (Male, 28yo, 180cm, 80kg, 4 days, 4 meals)."""
    request = RecommendationRequest(
        user_id="e2e_intermediate",
        height=180.0,
        weight=80.0,
        sex="male",
        age=28,
        fitness_level="intermediate",
        goal="bulking",
        meals_per_day=4,
        training_days=4,
    )

    response = clean_system.generate_recommendation(request)

    assert response.workout.fitness_level == "intermediate"
    assert response.workout.split_type == "Upper/Lower"
    assert len(response.workout.days) == 4
    assert response.progression.action in ["INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD"]


def test_scenario_5_advanced_user(clean_system: RecommendationSystem) -> None:
    """Scenario 5: Advanced User (Male, 30yo, 182cm, 85kg, 5 days, 5 meals)."""
    request = RecommendationRequest(
        user_id="e2e_advanced",
        height=182.0,
        weight=85.0,
        sex="male",
        age=30,
        fitness_level="advanced",
        goal="maintenance",
        meals_per_day=5,
        training_days=5,
    )

    response = clean_system.generate_recommendation(request)

    assert response.workout.fitness_level == "advanced"
    assert len(response.workout.days) == 5
    assert len(response.nutrition.meals) == 5
    assert response.progression is not None


@pytest.mark.parametrize("meals", [3, 4, 5, 6])
def test_scenario_6_different_meal_frequencies(
    clean_system: RecommendationSystem, meals: int
) -> None:
    """Scenario 6: Test all supported meal frequencies (3, 4, 5, 6 meals/day)."""
    request = RecommendationRequest(
        user_id=f"e2e_meal_freq_{meals}",
        height=175.0,
        weight=70.0,
        sex="male",
        age=25,
        fitness_level="intermediate",
        goal="maintenance",
        meals_per_day=meals,
        training_days=3,
    )

    response = clean_system.generate_recommendation(request)

    assert response.nutrition.meal_frequency == meals
    assert len(response.nutrition.meals) == meals
    for meal in response.nutrition.meals:
        assert len(meal.foods) > 0
        assert meal.meal_calories > 0.0


@pytest.mark.parametrize("days", [2, 3, 4, 5])
def test_scenario_7_different_training_frequencies(
    clean_system: RecommendationSystem, days: int
) -> None:
    """Scenario 7: Test all supported resistance training frequencies (2, 3, 4, 5 days/week)."""
    request = RecommendationRequest(
        user_id=f"e2e_train_freq_{days}",
        height=178.0,
        weight=75.0,
        sex="female",
        age=27,
        fitness_level="intermediate",
        goal="bulking",
        meals_per_day=4,
        training_days=days,
    )

    response = clean_system.generate_recommendation(request)

    assert response.workout.training_days == days
    assert len(response.workout.days) == days
    assert response.assessment.training_days == days


# ==============================================================================
# 2. Input Validation & Boundary Checks
# ==============================================================================


def test_input_validation_boundary_conditions() -> None:
    """Verify validation boundaries reject invalid inputs with ValidationError."""
    base_data = {
        "user_id": "val_bound_user",
        "height": 175.0,
        "weight": 70.0,
        "sex": "male",
        "age": 25,
        "fitness_level": "intermediate",
        "goal": "bulking",
        "meals_per_day": 4,
        "training_days": 4,
    }

    # Zero & negative height
    for bad_h in [0.0, -10.0, -0.001]:
        d = copy.deepcopy(base_data)
        d["height"] = bad_h
        with pytest.raises(ValidationError):
            RecommendationRequest(**d)

    # Excessive height (> 300 cm)
    d = copy.deepcopy(base_data)
    d["height"] = 301.0
    with pytest.raises(ValidationError):
        RecommendationRequest(**d)

    # Zero & negative weight
    for bad_w in [0.0, -5.0, -0.1]:
        d = copy.deepcopy(base_data)
        d["weight"] = bad_w
        with pytest.raises(ValidationError):
            RecommendationRequest(**d)

    # Excessive weight (> 500 kg)
    d = copy.deepcopy(base_data)
    d["weight"] = 501.0
    with pytest.raises(ValidationError):
        RecommendationRequest(**d)

    # Zero & negative age
    for bad_a in [0, -1, -25]:
        d = copy.deepcopy(base_data)
        d["age"] = bad_a
        with pytest.raises(ValidationError):
            RecommendationRequest(**d)

    # Excessive age (> 120)
    d = copy.deepcopy(base_data)
    d["age"] = 121
    with pytest.raises(ValidationError):
        RecommendationRequest(**d)

    # Invalid categorical fields
    for field, bad_val in [
        ("sex", "other"),
        ("fitness_level", "god"),
        ("goal", "hypertrophy_custom"),
    ]:
        d = copy.deepcopy(base_data)
        d[field] = bad_val
        with pytest.raises(ValidationError):
            RecommendationRequest(**d)

    # Budget range contradiction
    d = copy.deepcopy(base_data)
    d["minimum_budget"] = 200.0
    d["maximum_budget"] = 100.0
    with pytest.raises(ValidationError):
        RecommendationRequest(**d)


# ==============================================================================
# 3. Physiological Edge Cases
# ==============================================================================


def test_physiological_edge_cases(clean_system: RecommendationSystem) -> None:
    """Verify stability across extreme physiological ranges without NaN/inf or crashes."""
    test_cases = [
        {"desc": "Low bodyweight", "weight": 40.0, "height": 160.0, "age": 20, "sex": "female", "goal": "bulking"},
        {"desc": "High bodyweight", "weight": 140.0, "height": 185.0, "age": 35, "sex": "male", "goal": "cutting"},
        {"desc": "Short stature", "weight": 48.0, "height": 145.0, "age": 22, "sex": "female", "goal": "maintenance"},
        {"desc": "Tall stature", "weight": 95.0, "height": 205.0, "age": 24, "sex": "male", "goal": "bulking"},
        {"desc": "Senior adult", "weight": 68.0, "height": 170.0, "age": 70, "sex": "male", "goal": "maintenance"},
        {"desc": "Young adult", "weight": 55.0, "height": 168.0, "age": 18, "sex": "female", "goal": "bulking"},
    ]

    for tc in test_cases:
        req = RecommendationRequest(
            user_id=f"edge_{tc['desc'].replace(' ', '_').lower()}",
            height=tc["height"],
            weight=tc["weight"],
            sex=tc["sex"],  # type: ignore[arg-type]
            age=tc["age"],
            fitness_level="beginner",
            goal=tc["goal"],  # type: ignore[arg-type]
            meals_per_day=3,
            training_days=3,
        )

        resp = clean_system.generate_recommendation(req)

        # Mathematical sanity checks
        assert resp.assessment.bmi > 0.0
        assert not (resp.assessment.bmi != resp.assessment.bmi)  # Not NaN
        assert resp.assessment.bmr_kcal > 0.0
        assert resp.assessment.tdee_kcal > 0.0
        assert resp.assessment.target_calories > 0.0
        assert resp.assessment.protein_g > 0.0
        assert resp.assessment.fat_g > 0.0
        assert resp.assessment.carbs_g >= 0.0

        # Nutrition sanity
        assert resp.nutrition.actual_calories > 0.0
        assert len(resp.nutrition.meals) == 3

        # Workout sanity
        assert len(resp.workout.days) == 3
        for d in resp.workout.days:
            assert len(d.exercises) > 0


# ==============================================================================
# 4. Nutrition Validation & Authoritative Database Integrity
# ==============================================================================


def test_food_database_integrity() -> None:
    """Verify nutration_data/food_database_100_per_serving.csv is intact and uncorrupted."""
    db_path = Path("nutration_data") / "food_database_100_per_serving.csv"
    assert db_path.is_file(), f"Food database missing at {db_path}"

    foods = FoodDataLoader.load_dataset(db_path)
    assert len(foods) == 100, f"Expected exactly 100 authentic food items, found {len(foods)}"

    seen_ids: set[int] = set()
    for f in foods:
        assert f.id > 0, f"Invalid food ID {f.id}"
        assert f.id not in seen_ids, f"Duplicate food ID {f.id} found"
        seen_ids.add(f.id)
        assert len(f.english_name.strip()) > 0
        assert len(f.arabic_name.strip()) > 0
        assert f.calories >= 0.0
        assert f.protein_g >= 0.0
        assert f.carbs_g >= 0.0
        assert f.fat_g >= 0.0


def test_nutrition_plan_compliance_with_phase2_tolerance(
    clean_system: RecommendationSystem,
) -> None:
    """Verify generated nutrition plans respect Phase 2 calorie tolerances and food databases."""
    req = RecommendationRequest(
        user_id="nutr_tolerance_user",
        height=175.0,
        weight=70.0,
        sex="male",
        age=24,
        fitness_level="intermediate",
        goal="bulking",
        meals_per_day=4,
        training_days=4,
    )

    resp = clean_system.generate_recommendation(req)
    cal_dev = abs(resp.nutrition.calorie_deviation_percent)
    assert cal_dev <= CALORIE_TOLERANCE_PERCENT, (
        f"Calorie deviation {cal_dev}% exceeded Phase 2 tolerance {CALORIE_TOLERANCE_PERCENT}%"
    )

    # Verify all foods in plan originate from database
    food_loader = FoodDataLoader()
    db_foods = {f.id for f in food_loader.load_dataset()}

    for meal in resp.nutrition.meals:
        for item in meal.foods:
            assert item.food_id in db_foods, f"Fabricated food ID {item.food_id} found in plan!"
            assert item.quantity > 0.0
            assert item.calories > 0.0


# ==============================================================================
# 5. Workout Validation & Authoritative Exercise Datasets Integrity
# ==============================================================================


def test_exercise_databases_integrity() -> None:
    """Verify all exercise and warm-up CSV databases are valid, present, and unmodified."""
    ex_loader = ExerciseDataLoader()
    assert len(ex_loader.upper_exercises) == 81, f"Expected 81 upper exercises, got {len(ex_loader.upper_exercises)}"
    assert len(ex_loader.lower_exercises) == 54, f"Expected 54 lower exercises, got {len(ex_loader.lower_exercises)}"
    assert len(ex_loader.all_exercises) == 135

    warmup_loader = WarmupDataLoader()
    assert len(warmup_loader.records) == 14, f"Expected 14 warmup movements, got {len(warmup_loader.records)}"

    split_loader = SplitDataLoader()
    assert len(split_loader.records) == 42, f"Expected 42 split records, got {len(split_loader.records)}"


def test_workout_plan_exercise_validity(clean_system: RecommendationSystem) -> None:
    """Verify that every exercise in the generated plan matches catalog records and sequencing."""
    req = RecommendationRequest(
        user_id="workout_valid_user",
        height=180.0,
        weight=80.0,
        sex="male",
        age=26,
        fitness_level="beginner",
        goal="bulking",
        meals_per_day=3,
        training_days=4,
    )

    resp = clean_system.generate_recommendation(req)

    for day in resp.workout.days:
        compounds_finished = False
        for ex in day.exercises:
            assert ex.exercise_id > 0
            assert ex.body_region in ("Upper", "Lower")

            # Check compound sequencing: compounds must precede isolations
            if ex.exercise_role == "compound":
                assert not compounds_finished, (
                    f"Compound exercise '{ex.exercise_name}' found after isolation in '{day.day_name}'!"
                )
            elif ex.exercise_role == "isolation":
                compounds_finished = True

            # Beginner safety warning check
            if ex.equipment.lower() == "dumbbell" or ex.exercise_role == "compound":
                assert ex.beginner_safety_warning is not None


# ==============================================================================
# 6. Phase 4 Adaptation & Safety Blocking
# ==============================================================================


def test_phase4_normal_feedback_updates_scores(clean_system: RecommendationSystem) -> None:
    """Verify positive feedback increases exercise preference score."""
    user_id = "fb_positive_user"
    feedback = WorkoutFeedbackInput(
        user_id=user_id,
        exercise_id=5,
        body_region="upper",
        weight_lifted=30.0,
        reps_done=10,
        sets_done=3,
        rpe=7.0,
        difficulty="optimal",
        pain_discomfort=False,
        liked_exercise=True,
        completed=True,
    )

    clean_system.learner.process_feedback(feedback)
    profile = clean_system.feedback_repository.get_user_profile(user_id)
    pref = profile.exercise_preferences.get("upper:5")
    assert pref is not None
    assert pref.preference_score > 0.0
    assert pref.like_count == 1
    assert pref.safety_status == "SAFE"


def test_phase4_dislike_feedback_decreases_scores(clean_system: RecommendationSystem) -> None:
    """Verify dislike feedback decreases exercise preference score."""
    user_id = "fb_dislike_user"
    feedback = WorkoutFeedbackInput(
        user_id=user_id,
        exercise_id=6,
        body_region="upper",
        weight_lifted=30.0,
        reps_done=8,
        sets_done=3,
        rpe=9.0,
        difficulty="hard",
        pain_discomfort=False,
        liked_exercise=False,
        completed=False,
    )

    clean_system.learner.process_feedback(feedback)
    profile = clean_system.feedback_repository.get_user_profile(user_id)
    pref = profile.exercise_preferences.get("upper:6")
    assert pref is not None
    assert pref.preference_score < 0.0
    assert pref.dislike_count == 1


def test_phase4_pain_permanently_blocks_exercise(clean_system: RecommendationSystem) -> None:
    """Verify reporting pain permanently sets safety_status to BLOCKED and persists."""
    user_id = "fb_pain_user"
    pain_feedback = WorkoutFeedbackInput(
        user_id=user_id,
        exercise_id=3,
        body_region="upper",
        weight_lifted=50.0,
        reps_done=5,
        sets_done=1,
        rpe=10.0,
        difficulty="failed",
        pain_discomfort=True,
        liked_exercise=True,  # Even if user claims they like it, pain MUST block it
        completed=False,
    )

    clean_system.learner.process_feedback(pain_feedback)
    profile = clean_system.feedback_repository.get_user_profile(user_id)
    pref = profile.exercise_preferences.get("upper:3")
    assert pref is not None
    assert pref.safety_status == "BLOCKED"
    assert pref.discomfort_count == 1

    # Request recommendation: upper:3 must be excluded from plan
    req = RecommendationRequest(
        user_id=user_id,
        height=175.0,
        weight=70.0,
        sex="male",
        age=25,
        fitness_level="intermediate",
        goal="bulking",
        meals_per_day=4,
        training_days=4,
    )
    resp = clean_system.generate_recommendation(req)

    for day in resp.workout.days:
        for ex in day.exercises:
            assert not (ex.exercise_id == 3 and ex.body_region.lower() == "upper"), (
                "Safety violation: Blocked exercise (upper:3) was included in recommendation!"
            )


# ==============================================================================
# 7. Phase 5 ML Progression & Safety Override
# ==============================================================================


def test_ml_model_artifacts_load_and_predict() -> None:
    """Verify ML model artifacts load cleanly and produce valid probability distributions."""
    ml_service = MLProgressionService()
    assert ml_service.is_model_available is True
    assert ml_service.model is not None
    assert len(ML_FEATURES) == 46

    sample_input = {
        "user_id": "test_user_ml",
        "age": 25,
        "sex": "male",
        "fitness_level": "intermediate",
        "training_days": 4,
        "goal": "bulking",
        "BMI": 22.5,
        "exercise_id": 1,
        "body_region": "upper",
        "muscle_group": "Chest",
        "equipment": "Barbell",
        "exercise_type": "Strength",
        "is_compound": 1,
        "is_isolation": 0,
        "weight_kg": 60.0,
        "reps_completed": 10,
        "target_reps": 10,
        "sets_completed": 3,
        "target_sets": 3,
        "rpe": 7.5,
        "difficulty": "optimal",
        "completed": True,
        "liked": True,
        "pain": False,
        "discomfort": False,
    }

    pred = ml_service.predict(sample_input)
    assert pred.action in ["INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD"]
    assert 0.0 <= pred.confidence <= 1.0
    total_prob = sum(pred.probabilities.values())
    assert abs(total_prob - 1.0) < 0.05, f"Probabilities do not sum to 1.0: {total_prob}"


def test_ml_safety_override_gate() -> None:
    """Verify that pain/discomfort unconditionally halts ML progression and forces DELOAD."""
    ml_service = MLProgressionService()

    for flag in ["pain", "discomfort", "is_blocked"]:
        input_data = {
            "user_id": "test_user_ml",
            "age": 25,
            "sex": "male",
            "fitness_level": "advanced",
            "training_days": 5,
            "goal": "bulking",
            "BMI": 23.0,
            "exercise_id": 1,
            "body_region": "upper",
            "muscle_group": "Chest",
            "equipment": "Barbell",
            "exercise_type": "Strength",
            "is_compound": 1,
            "is_isolation": 0,
            "weight_kg": 100.0,
            "reps_completed": 15,
            "target_reps": 10,
            "sets_completed": 4,
            "target_sets": 4,
            "rpe": 5.0,  # Super light RPE would normally indicate INCREASE_LOAD
            "difficulty": "too_easy",
            "completed": True,
            "liked": True,
            "pain": False,
            "discomfort": False,
            "is_blocked": False,
        }
        input_data[flag] = True

        pred = ml_service.predict(input_data)
        assert pred.safety_override is True, f"Failed to override safety for flag '{flag}'"
        assert pred.action == "DELOAD"
        assert pred.probabilities["DELOAD"] == 1.0


def test_ml_graceful_fallback_when_model_corrupted() -> None:
    """Verify deterministic physiological rules execute when ML model is unavailable."""
    ml_service = MLProgressionService(auto_load=False)
    assert ml_service.is_model_available is False

    input_data = {
        "user_id": "test_fallback_user",
        "age": 25,
        "sex": "male",
        "fitness_level": "intermediate",
        "training_days": 4,
        "goal": "bulking",
        "BMI": 22.0,
        "exercise_id": 2,
        "body_region": "upper",
        "muscle_group": "Back",
        "equipment": "Dumbbell",
        "exercise_type": "Strength",
        "is_compound": 1,
        "is_isolation": 0,
        "weight_kg": 25.0,
        "reps_completed": 10,
        "target_reps": 10,
        "sets_completed": 3,
        "target_sets": 3,
        "rpe": 7.0,
        "difficulty": "optimal",
        "completed": True,
        "consecutive_successes": 2,
    }

    pred = ml_service.predict(input_data)
    assert pred.safety_override is False
    assert "fallback" in pred.model_version.lower()
    assert pred.action in ["INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD"]


# ==============================================================================
# 8. Safety Hierarchy Test
# ==============================================================================


def test_safety_hierarchy_unconditional_priority(clean_system: RecommendationSystem) -> None:
    """Verify Safety strictly overrides Preferences and ML Progression:
    SAFETY -> BLOCKED -> PREFERENCES -> ML PROGRESSION -> NORMAL.
    """
    user_id = "safety_hierarchy_user"

    # User strongly likes exercise 1, but experienced joint discomfort/pain
    conflict_feedback = WorkoutFeedbackInput(
        user_id=user_id,
        exercise_id=1,
        body_region="upper",
        weight_lifted=70.0,
        reps_done=10,
        sets_done=3,
        rpe=9.5,
        difficulty="hard",
        pain_discomfort=True,  # Safety flag
        liked_exercise=True,    # User preference flag
        completed=True,
    )

    clean_system.learner.process_feedback(conflict_feedback)
    profile = clean_system.feedback_repository.get_user_profile(user_id)

    # 1. Safety must override like preference
    assert profile.exercise_preferences["upper:1"].safety_status == "BLOCKED"

    # 2. Recommendation request must exclude upper:1
    req = RecommendationRequest(
        user_id=user_id,
        height=178.0,
        weight=74.0,
        sex="male",
        age=25,
        fitness_level="intermediate",
        goal="bulking",
        meals_per_day=4,
        training_days=4,
    )
    resp = clean_system.generate_recommendation(req)

    # Blocked exercise absent
    all_ex_keys = [
        f"{ex.body_region.lower()}:{ex.exercise_id}"
        for d in resp.workout.days
        for ex in d.exercises
    ]
    assert "upper:1" not in all_ex_keys

    # ML progression must show safety override active
    assert resp.metadata.safety_override is True
    assert resp.progression.safety_override is True
    assert resp.progression.action == "DELOAD"

    # Safety advisory must be at top of warnings
    assert resp.warnings[0] == NEUTRAL_SAFETY_ADVISORY


# ==============================================================================
# 9. Determinism Validation
# ==============================================================================


def test_pipeline_determinism(clean_system: RecommendationSystem) -> None:
    """Verify that multiple consecutive runs with identical inputs produce identical outputs."""
    req = RecommendationRequest(
        user_id="determ_validation_user",
        height=179.0,
        weight=65.0,
        sex="male",
        age=22,
        fitness_level="beginner",
        goal="bulking",
        meals_per_day=3,
        training_days=4,
    )

    res_1 = clean_system.generate_recommendation(req)
    res_2 = clean_system.generate_recommendation(req)
    res_3 = clean_system.generate_recommendation(req)

    # Assessment
    assert res_1.assessment.target_calories == res_2.assessment.target_calories == res_3.assessment.target_calories
    assert res_1.assessment.protein_g == res_2.assessment.protein_g == res_3.assessment.protein_g

    # Nutrition
    assert res_1.nutrition.actual_calories == res_2.nutrition.actual_calories == res_3.nutrition.actual_calories
    assert res_1.nutrition.actual_protein_g == res_2.nutrition.actual_protein_g == res_3.nutrition.actual_protein_g

    # Workout
    assert len(res_1.workout.days) == len(res_2.workout.days) == len(res_3.workout.days)
    for d1, d2 in zip(res_1.workout.days, res_2.workout.days):
        assert [e.exercise_id for e in d1.exercises] == [e.exercise_id for e in d2.exercises]

    # Progression
    assert res_1.progression.action == res_2.progression.action == res_3.progression.action
    assert res_1.progression.confidence == res_2.progression.confidence == res_3.progression.confidence


# ==============================================================================
# 10. API Validation
# ==============================================================================


def test_api_recommendation_and_support_endpoints(client: TestClient) -> None:
    """Verify all FastAPI v1 endpoints respond accurately according to schema."""
    # 1. Main Recommendation Endpoint
    payload = {
        "user_id": "api_client_user",
        "height": 180.0,
        "weight": 75.0,
        "sex": "male",
        "age": 25,
        "fitness_level": "intermediate",
        "goal": "bulking",
        "meals_per_day": 4,
        "training_days": 4,
    }
    r = client.post("/api/v1/recommendation", json=payload)
    assert r.status_code == 200
    res = r.json()
    assert "assessment" in res
    assert "nutrition" in res
    assert "workout" in res
    assert "adaptation" in res
    assert "progression" in res
    assert "warnings" in res
    assert "metadata" in res

    # 2. Phase 5 Status Endpoint
    r_status = client.get("/api/v1/ml/progression/status")
    assert r_status.status_code == 200
    assert r_status.json()["model_available"] is True

    # 3. Phase 5 Features Endpoint
    r_feat = client.get("/api/v1/ml/progression/features?top_n=5")
    assert r_feat.status_code == 200
    assert len(r_feat.json()["features"]) <= 5

    # 4. Phase 4 Feedback & Preference Endpoints
    fb_payload = {
        "user_id": "api_client_user",
        "exercise_id": 1,
        "body_region": "upper",
        "weight_lifted": 50.0,
        "reps_done": 10,
        "sets_done": 3,
        "rpe": 7.5,
        "difficulty": "optimal",
        "pain_discomfort": False,
        "liked_exercise": True,
        "completed": True,
    }
    r_fb = client.post("/api/v1/feedback/workout", json=fb_payload)
    assert r_fb.status_code == 200

    r_pref = client.get("/api/v1/preferences/user/api_client_user")
    assert r_pref.status_code == 200
    assert "upper:1" in r_pref.json()["exercise_preferences"]


def test_api_malformed_requests_handling(client: TestClient) -> None:
    """Verify malformed JSON, missing fields, and type mismatches return HTTP 422."""
    # Missing required field 'height'
    r1 = client.post(
        "/api/v1/recommendation",
        json={
            "user_id": "bad_user",
            "weight": 70.0,
            "sex": "male",
            "age": 25,
            "fitness_level": "beginner",
            "goal": "bulking",
            "training_days": 3,
            "meals_per_day": 3,
        },
    )
    assert r1.status_code == 422

    # String passed for numeric weight
    r2 = client.post(
        "/api/v1/recommendation",
        json={
            "user_id": "bad_user",
            "height": 175.0,
            "weight": "not_a_number",
            "sex": "male",
            "age": 25,
            "fitness_level": "beginner",
            "goal": "bulking",
            "training_days": 3,
            "meals_per_day": 3,
        },
    )
    assert r2.status_code == 422


# ==============================================================================
# 11. Performance Measurement Benchmark
# ==============================================================================


def test_recommendation_latency_benchmark(client: TestClient) -> None:
    """Measure latency across multiple representative requests and verify performance SLA."""
    payloads = [
        {"user_id": "perf_1", "height": 179.0, "weight": 65.0, "sex": "male", "age": 22, "fitness_level": "beginner", "goal": "bulking", "meals_per_day": 3, "training_days": 4},
        {"user_id": "perf_2", "height": 165.0, "weight": 70.0, "sex": "female", "age": 28, "fitness_level": "intermediate", "goal": "cutting", "meals_per_day": 4, "training_days": 4},
        {"user_id": "perf_3", "height": 182.0, "weight": 85.0, "sex": "male", "age": 30, "fitness_level": "advanced", "goal": "maintenance", "meals_per_day": 5, "training_days": 5},
    ]

    latencies: list[float] = []

    # Warm-up request
    client.post("/api/v1/recommendation", json=payloads[0])

    for p in payloads:
        start_time = time.perf_counter()
        res = client.post("/api/v1/recommendation", json=p)
        elapsed = time.perf_counter() - start_time
        assert res.status_code == 200
        latencies.append(elapsed)

    avg_latency = sum(latencies) / len(latencies)
    max_latency = max(latencies)

    # Performance SLA: full recommendation orchestration should complete well under 2.5s locally
    assert max_latency < 2.5, f"Max latency exceeded threshold: {max_latency:.3f}s"
    assert avg_latency < 2.0, f"Average latency exceeded threshold: {avg_latency:.3f}s"
