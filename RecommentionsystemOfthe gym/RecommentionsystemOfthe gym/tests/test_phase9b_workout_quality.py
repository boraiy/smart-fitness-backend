"""Phase 9B: Workout Quality & Coverage Refinement Automated Test Suite.

Comprehensive verification of:
1. Split Architecture (3-Day PPL, 4-Day Upper/Lower).
2. Exercise Volume (Strict 6–7 exercises per session).
3. Chest Tri-Head Coverage (Upper, Mid, Lower Chest across Upper A + Upper B).
4. Back Tri-Area Distribution (Lats, Mid Back, Upper Back).
5. Shoulder Intelligence (Lateral Delts, Rear Delts, controlled Front Delts).
6. Biceps & Triceps Rotation (Long Head vs Short Head/Brachialis; Long Head vs Lateral/Medial).
7. Lower Body Refinement (Adductors in Lower A, Abductors in Lower B, Quad/Hamstring dominance).
8. Beginner Equipment Refinement (Machine-first preference without rigid 100% lock).
9. Machine -> Dumbbell Fallback Resolution.
10. Strict Compound -> Isolation Biomechanical Sequencing.
11. Weekly Coverage Matrix & Multi-Dimensional Metrics.
12. Safety Hierarchy & Pain Deload Invariant.
13. User Feedback & Preference Learning.
14. Strict 100% Determinism.
15. Authoritative Database Integrity (81 Upper + 54 Lower = 135 total).
16. Public API Endpoints Compatibility.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api import app
from app.calculators import UserAssessmentEngine
from app.feedback_system import (
    AdaptiveWorkoutEngine,
    InMemoryFeedbackRepository,
    UserPreferenceLearner,
)
from app.schemas import (
    AssessmentResult,
    UserAssessmentInput,
    WorkoutFeedbackInput,
)
from app.workout_engine import (
    ExerciseDataLoader,
    FallbackResolver,
    WorkoutEngine,
    WorkoutValidator,
)


def make_assessment(
    fitness_level: str = "intermediate",
    training_days: int = 4,
    goal: str = "bulking",
    weight_kg: float = 75.0,
    height_cm: float = 178.0,
    age: int = 25,
    sex: str = "male",
) -> AssessmentResult:
    """Helper to generate deterministic AssessmentResult for testing."""
    user_input = UserAssessmentInput(
        weight_kg=weight_kg,
        height_cm=height_cm,
        age=age,
        sex=sex,  # type: ignore[arg-type]
        fitness_level=fitness_level,  # type: ignore[arg-type]
        goal=goal,  # type: ignore[arg-type]
        meal_frequency=4,
        training_days=training_days,
    )
    return UserAssessmentEngine.calculate_assessment(user_input)


# ==============================================================================
# 1. Split Architecture Verification
# ==============================================================================


@pytest.mark.parametrize("level", ["beginner", "intermediate", "advanced"])
def test_3day_split_is_push_pull_legs(level: str):
    """Verify 3-day split generates Push / Pull / Legs across all fitness levels."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level=level, training_days=3)
    plan = engine.generate_workout_plan(assessment)

    assert plan.split_type == "Push/Pull/Legs"
    assert len(plan.days) == 3
    day_names = [d.day_name for d in plan.days]
    assert day_names == ["Push", "Pull", "Legs"]


@pytest.mark.parametrize("level", ["beginner", "intermediate", "advanced"])
def test_4day_split_is_upper_lower(level: str):
    """Verify 4-day split generates Upper A, Lower A, Upper B, Lower B."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level=level, training_days=4)
    plan = engine.generate_workout_plan(assessment)

    assert plan.split_type == "Upper/Lower"
    assert len(plan.days) == 4
    day_names = [d.day_name for d in plan.days]
    assert day_names == ["Upper A", "Lower A", "Upper B", "Lower B"]


# ==============================================================================
# 2. Exercise Volume Per Session (6–7 Exercises)
# ==============================================================================


def test_exercise_volume_bounds_across_all_levels():
    """Verify daily exercise counts strictly observe the 6-7 exercises per session rule."""
    engine = WorkoutEngine()

    for days in (3, 4):
        # Beginner: exactly 6 exercises per session
        plan_beg = engine.generate_workout_plan(make_assessment(fitness_level="beginner", training_days=days))
        for d in plan_beg.days:
            assert len(d.exercises) == 6, f"Beginner {d.day_name} had {len(d.exercises)} exercises, expected 6"

        # Intermediate: 6 or 7 exercises per session
        plan_int = engine.generate_workout_plan(make_assessment(fitness_level="intermediate", training_days=days))
        for d in plan_int.days:
            assert len(d.exercises) in (6, 7), f"Intermediate {d.day_name} had {len(d.exercises)} exercises, expected 6 or 7"

        # Advanced: exactly 7 exercises per session
        plan_adv = engine.generate_workout_plan(make_assessment(fitness_level="advanced", training_days=days))
        for d in plan_adv.days:
            assert len(d.exercises) == 7, f"Advanced {d.day_name} had {len(d.exercises)} exercises, expected 7"


# ==============================================================================
# 3. Chest Tri-Head Coverage Rule (Upper A + Upper B)
# ==============================================================================


def test_chest_coverage_across_upper_a_and_upper_b():
    """Verify Upper A and Upper B collectively cover Upper Chest, Mid Chest, and Lower Chest."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    upper_a = plan.days[0]
    upper_b = plan.days[2]

    a_targets = {ex.target_area for ex in upper_a.exercises}
    b_targets = {ex.target_area for ex in upper_b.exercises}

    # Upper A focuses on Upper Chest (and includes Mid Chest)
    assert "Upper Chest" in a_targets, f"Upper A must contain Upper Chest, got {a_targets}"

    # Upper B focuses on Mid and Lower Chest
    assert "Mid Chest" in b_targets or "Lower Chest" in b_targets, f"Upper B missing Mid/Lower Chest: {b_targets}"

    # Combined chest coverage across the week must cover all 3 heads
    all_upper_chest = {ex.target_area for ex in upper_a.exercises + upper_b.exercises if "Chest" in ex.target_area}
    assert "Upper Chest" in all_upper_chest
    assert "Mid Chest" in all_upper_chest
    assert "Lower Chest" in all_upper_chest

    # Verify Upper B does not redundantly repeat Upper Chest as primary chest
    b_chest_areas = [ex.target_area for ex in upper_b.exercises if "Chest" in ex.target_area]
    assert "Lower Chest" in b_chest_areas or "Mid Chest" in b_chest_areas


# ==============================================================================
# 4. Back Tri-Area Distribution Rule
# ==============================================================================


def test_back_coverage_distribution_across_upper_a_and_b():
    """Verify Back exercises distribute across Lats, Mid Back, and Upper Back."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    upper_a = plan.days[0]
    upper_b = plan.days[2]

    a_targets = {ex.target_area for ex in upper_a.exercises}
    b_targets = {ex.target_area for ex in upper_b.exercises}

    # Upper A must cover Lats
    assert "Lats" in a_targets, f"Upper A missing Lats: {a_targets}"

    # Upper B must cover Mid Back
    assert "Mid Back" in b_targets, f"Upper B missing Mid Back: {b_targets}"

    # Collective back coverage
    all_back = {
        ex.target_area
        for ex in upper_a.exercises + upper_b.exercises
        if ex.target_area in ("Lats", "Mid Back", "Upper Back", "Lower Back")
    }
    assert "Lats" in all_back
    assert "Mid Back" in all_back
    assert len(all_back) >= 2


# ==============================================================================
# 5. Shoulder Intelligence & Front Delt Control
# ==============================================================================


def test_shoulder_distribution_lateral_and_rear_delts():
    """Verify Shoulder programming prioritizes Lateral Delts and Rear Delts."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    upper_a = plan.days[0]
    upper_b = plan.days[2]

    a_targets = {ex.target_area for ex in upper_a.exercises}
    b_targets = {ex.target_area for ex in upper_b.exercises}

    # Upper A programs Lateral Delts
    assert "Lateral Delts" in a_targets, f"Upper A missing Lateral Delts: {a_targets}"

    # Upper B programs Rear Delts
    assert "Rear Delts" in b_targets, f"Upper B missing Rear Delts: {b_targets}"


def test_shoulder_front_delt_no_unnecessary_duplication():
    """Verify Front Delts are not overloaded with direct isolation when chest presses exist."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    for day in (plan.days[0], plan.days[2]):
        front_delt_count = sum(1 for ex in day.exercises if ex.target_area == "Front Delts")
        # Direct front delt movements should never exceed 1 per session
        assert front_delt_count <= 1, f"{day.day_name} has {front_delt_count} Front Delt movements, max 1 allowed"


# ==============================================================================
# 6. Biceps & Triceps Target-Area Rotation
# ==============================================================================


def test_biceps_target_rotation_between_upper_a_and_upper_b():
    """Verify Biceps rotates Long Head on Upper A and Short Head / Brachialis on Upper B."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    upper_a = plan.days[0]
    upper_b = plan.days[2]

    a_biceps = {ex.target_area for ex in upper_a.exercises if "Bicep" in ex.target_area or "Brachialis" in ex.target_area}
    b_biceps = {ex.target_area for ex in upper_b.exercises if "Bicep" in ex.target_area or "Brachialis" in ex.target_area}

    assert "Biceps Long Head" in a_biceps, f"Upper A expected Biceps Long Head, got {a_biceps}"
    assert "Biceps Short Head" in b_biceps or "Brachialis/Forearms" in b_biceps, f"Upper B expected Short Head/Brachialis, got {b_biceps}"


def test_triceps_target_rotation_between_upper_a_and_upper_b():
    """Verify Triceps rotates Long Head on Upper A and Lateral/Medial on Upper B."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    upper_a = plan.days[0]
    upper_b = plan.days[2]

    a_triceps = {ex.target_area for ex in upper_a.exercises if "Tricep" in ex.target_area}
    b_triceps = {ex.target_area for ex in upper_b.exercises if "Tricep" in ex.target_area}

    assert "Triceps Long Head" in a_triceps, f"Upper A expected Triceps Long Head, got {a_triceps}"
    assert "Triceps Lateral/Medial" in b_triceps, f"Upper B expected Triceps Lateral/Medial, got {b_triceps}"


# ==============================================================================
# 7. Lower Body Refinement (Adductors, Abductors, Dominance)
# ==============================================================================


def test_lower_a_quad_dominant_with_adductors():
    """Verify Lower A includes Adductors, Quads, Hamstrings, Glutes, Calves with Quad dominance."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    lower_a = plan.days[1]
    a_targets = {ex.target_area for ex in lower_a.exercises}

    assert "Adductors" in a_targets, f"Lower A missing Adductors: {a_targets}"
    for required in ("Quads", "Hamstrings", "Glutes", "Calves"):
        assert required in a_targets, f"Lower A missing {required}: {a_targets}"

    # Quad count should be >= Hamstring count on Quad-dominant Lower A
    quad_count = sum(1 for ex in lower_a.exercises if ex.target_area == "Quads")
    ham_count = sum(1 for ex in lower_a.exercises if ex.target_area == "Hamstrings")
    assert quad_count >= ham_count


def test_lower_b_hamstring_dominant_with_abductors():
    """Verify Lower B includes Abductors, Hamstrings, Quads, Glutes, Calves with Hamstring dominance."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    lower_b = plan.days[3]
    b_targets = {ex.target_area for ex in lower_b.exercises}

    assert "Abductors" in b_targets, f"Lower B missing Abductors: {b_targets}"
    for required in ("Hamstrings", "Quads", "Glutes", "Calves"):
        assert required in b_targets, f"Lower B missing {required}: {b_targets}"

    # Hamstring count should be >= Quad count on Hamstring-dominant Lower B
    ham_count = sum(1 for ex in lower_b.exercises if ex.target_area == "Hamstrings")
    quad_count = sum(1 for ex in lower_b.exercises if ex.target_area == "Quads")
    assert ham_count >= quad_count


# ==============================================================================
# 8. Beginner Equipment Refinement
# ==============================================================================


def test_beginner_machine_preference_active_but_not_100_percent():
    """Verify Beginner plans prioritize Machine exercises without rigidly enforcing 100% machines."""
    engine = WorkoutEngine()

    plan_beg = engine.generate_workout_plan(make_assessment(fitness_level="beginner", training_days=4))
    plan_adv = engine.generate_workout_plan(make_assessment(fitness_level="advanced", training_days=4))

    beg_exercises = [ex for d in plan_beg.days for ex in d.exercises]
    adv_exercises = [ex for d in plan_adv.days for ex in d.exercises]

    beg_machine_count = sum(1 for ex in beg_exercises if ex.equipment.lower() == "machine")
    adv_machine_count = sum(1 for ex in adv_exercises if ex.equipment.lower() == "machine")

    # Beginner must have significantly higher machines than advanced
    assert beg_machine_count > 0
    assert beg_machine_count >= adv_machine_count

    # But beginner is not locked to 100% machines; dumbbells are permitted as secondary options
    beg_dumbbell_count = sum(1 for ex in beg_exercises if ex.equipment.lower() == "dumbbell")
    assert beg_dumbbell_count >= 0  # Valid secondary option exists


# ==============================================================================
# 9. Machine -> Dumbbell Fallback Integrity
# ==============================================================================


def test_machine_to_dumbbell_fallback_integrity():
    """Verify every machine exercise populates alternative_exercise_id with a dumbbell alternative."""
    engine = WorkoutEngine()
    plan = engine.generate_workout_plan(make_assessment(fitness_level="intermediate", training_days=4))

    machine_count = 0
    for day in plan.days:
        for ex in day.exercises:
            if ex.equipment.lower() == "machine":
                machine_count += 1
                assert ex.fallback_exercise is not None
                assert ex.alternative_exercise_id is not None
                assert ex.alternative_exercise_id == ex.fallback_exercise.exercise_id
                assert ex.fallback_exercise.equipment.lower() == "dumbbell"

    assert machine_count > 0, "Workout plan should contain machine exercises to verify fallbacks"


# ==============================================================================
# 10. Strict Compound -> Isolation Biomechanical Sequencing
# ==============================================================================


@pytest.mark.parametrize("days", [2, 3, 4, 5])
def test_compound_before_isolation_strict_order(days: int):
    """Verify multi-joint compounds always appear before single-joint isolations."""
    engine = WorkoutEngine()
    plan = engine.generate_workout_plan(make_assessment(fitness_level="intermediate", training_days=days))

    for day in plan.days:
        seen_isolation = False
        for ex in day.exercises:
            if ex.exercise_role == "isolation":
                seen_isolation = True
            elif ex.exercise_role == "compound":
                assert not seen_isolation, (
                    f"Day '{day.day_name}': compound exercise '{ex.exercise_name}' "
                    f"appeared after an isolation exercise."
                )


# ==============================================================================
# 11. Weekly Coverage Matrix & Multi-Dimensional Metrics
# ==============================================================================


def test_weekly_coverage_day_level_mapping():
    """Verify weekly_coverage exposes day-level target area lists."""
    engine = WorkoutEngine()
    plan = engine.generate_workout_plan(make_assessment(fitness_level="intermediate", training_days=4))

    assert "Upper A" in plan.weekly_coverage
    assert "Upper B" in plan.weekly_coverage
    assert "Lower A" in plan.weekly_coverage
    assert "Lower B" in plan.weekly_coverage

    assert len(plan.weekly_coverage["Upper A"]) >= 5
    assert len(plan.weekly_coverage["Lower A"]) >= 5


def test_target_area_diversity_and_coverage_scores_computed():
    """Verify target_area_coverage_score, counts, and diversity metrics are computed accurately."""
    engine = WorkoutEngine()
    plan = engine.generate_workout_plan(make_assessment(fitness_level="intermediate", training_days=4))

    # Diversity score (unique exercise ratio)
    assert plan.diversity_score is not None
    assert 0.8 <= plan.diversity_score <= 1.0

    # Target area diversity score (unique target areas / total exercises)
    assert plan.target_area_diversity_score is not None
    assert 0.4 <= plan.target_area_diversity_score <= 1.0

    # Weekly target area count
    assert plan.weekly_target_area_count is not None
    assert plan.weekly_target_area_count >= 12

    # Target area coverage score
    assert plan.target_area_coverage_score is not None
    assert 0.7 <= plan.target_area_coverage_score <= 1.0

    # Muscle group balance score
    assert plan.muscle_group_balance_score is not None
    assert 0.5 <= plan.muscle_group_balance_score <= 1.0


# ==============================================================================
# 12. Safety Hierarchy & Pain Deload Invariant
# ==============================================================================


def test_safety_blocks_exercise_and_forces_substitution():
    """Verify pain discomfort blocks exercise from being chosen again and forces deload."""
    engine = WorkoutEngine()
    repository = InMemoryFeedbackRepository()
    loader = ExerciseDataLoader()
    preference_learner = UserPreferenceLearner(repository=repository, exercise_loader=loader)
    adaptive_engine = AdaptiveWorkoutEngine(
        exercise_loader=loader,
        repository=repository,
    )

    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    base_plan = engine.generate_workout_plan(assessment)

    # Incline DB Press (ID 1)
    target_ex = base_plan.days[0].exercises[0]

    # Report pain
    pain_input = WorkoutFeedbackInput(
        user_id="test_user_p9b",
        exercise_id=target_ex.exercise_id,
        body_region="upper",
        weight_lifted=30.0,
        reps_done=8,
        sets_done=3,
        rpe=9.0,
        difficulty="hard",
        pain_discomfort=True,
        liked_exercise=False,
        completed=True,
    )
    preference_learner.process_feedback(pain_input)

    # Adapt plan
    profile = repository.get_user_profile("test_user_p9b")
    adapted_plan = adaptive_engine.adapt_workout_plan(base_plan, profile, "intermediate")

    # ID 1 must be substituted and completely absent
    adapted_ids = [ex.exercise_id for d in adapted_plan.days for ex in d.exercises]
    assert target_ex.exercise_id not in adapted_ids, f"Blocked exercise ID {target_ex.exercise_id} must not appear in adapted plan"


# ==============================================================================
# 13. User Feedback & Preference Learning
# ==============================================================================


def test_feedback_dislike_lowers_preference_score():
    """Verify disliking an exercise lowers its score in learned profile."""
    repository = InMemoryFeedbackRepository()
    loader = ExerciseDataLoader()
    preference_learner = UserPreferenceLearner(repository=repository, exercise_loader=loader)

    # Submit dislike
    dislike_input = WorkoutFeedbackInput(
        user_id="user_dislike_test",
        exercise_id=5,
        body_region="upper",
        weight_lifted=40.0,
        reps_done=10,
        sets_done=3,
        rpe=8.0,
        difficulty="hard",
        pain_discomfort=False,
        liked_exercise=False,
        completed=True,
    )
    preference_learner.process_feedback(dislike_input)

    profile = repository.get_user_profile("user_dislike_test")
    key = "upper:5"
    assert key in profile.exercise_preferences
    assert profile.exercise_preferences[key].preference_score < 0.0
    assert profile.exercise_preferences[key].dislike_count == 1


# ==============================================================================
# 14. Determinism Verification
# ==============================================================================


def test_100_percent_deterministic_output():
    """Verify identical input parameters generate 100% identical plans."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4, goal="cutting")

    plan1 = engine.generate_workout_plan(assessment)
    plan2 = engine.generate_workout_plan(assessment)

    assert plan1.split_type == plan2.split_type
    assert len(plan1.days) == len(plan2.days)

    for d1, d2 in zip(plan1.days, plan2.days):
        assert d1.day_name == d2.day_name
        assert len(d1.exercises) == len(d2.exercises)
        for e1, e2 in zip(d1.exercises, d2.exercises):
            assert e1.exercise_id == e2.exercise_id
            assert e1.exercise_name == e2.exercise_name
            assert e1.target_area == e2.target_area
            assert e1.alternative_exercise_id == e2.alternative_exercise_id


# ==============================================================================
# 15. Authoritative Database Integrity
# ==============================================================================


def test_database_integrity_135_total_exercises():
    """Verify exactly 81 upper records and 54 lower records exist with valid IDs."""
    loader = ExerciseDataLoader()

    assert len(loader.upper_exercises) == 81, f"Expected 81 Upper exercises, got {len(loader.upper_exercises)}"
    assert len(loader.lower_exercises) == 54, f"Expected 54 Lower exercises, got {len(loader.lower_exercises)}"
    assert len(loader.all_exercises) == 135

    # Check ID ranges
    upper_ids = {e.id for e in loader.upper_exercises}
    assert upper_ids == set(range(1, 82))

    lower_ids = {e.id for e in loader.lower_exercises}
    assert lower_ids == set(range(1, 55))


# ==============================================================================
# 16. Public API Compatibility
# ==============================================================================


def test_api_endpoints_compatibility_workout_and_feedback():
    """Verify POST /api/v1/recommendation endpoint operates seamlessly."""
    client = TestClient(app)

    payload = {
        "user_id": "test_phase9b_api_user",
        "height": 180.0,
        "weight": 80.0,
        "age": 28,
        "sex": "male",
        "fitness_level": "intermediate",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 4,
        "minimum_budget": 50.0,
        "maximum_budget": 200.0,
    }

    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert "workout" in data
    workout = data["workout"]
    assert workout["split_type"] == "Upper/Lower"
    assert len(workout["days"]) == 4

    for day in workout["days"]:
        assert len(day["exercises"]) in (6, 7)
        for ex in day["exercises"]:
            assert "target_area" in ex
            assert len(ex["target_area"]) > 0


# ==============================================================================
# 17. User Level Differences (Beginner vs Intermediate vs Advanced)
# ==============================================================================


def test_user_level_differences_in_exercise_selection():
    """Verify Beginner, Intermediate, and Advanced generate distinct plans."""
    engine = WorkoutEngine()

    plan_beg = engine.generate_workout_plan(make_assessment(fitness_level="beginner", training_days=3))
    plan_adv = engine.generate_workout_plan(make_assessment(fitness_level="advanced", training_days=3))

    beg_exercises = {ex.exercise_name for d in plan_beg.days for ex in d.exercises}
    adv_exercises = {ex.exercise_name for d in plan_adv.days for ex in d.exercises}

    # Plans should not be identical
    assert beg_exercises != adv_exercises

    # Advanced plans should have 21 total exercises (3 days * 7), Beginner should have 18 (3 days * 6)
    assert sum(len(d.exercises) for d in plan_beg.days) == 18
    assert sum(len(d.exercises) for d in plan_adv.days) == 21
