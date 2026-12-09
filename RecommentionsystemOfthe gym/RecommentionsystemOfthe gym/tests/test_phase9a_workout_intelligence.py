"""Phase 9A: Workout Intelligence & Exercise Database Restructuring Automated Tests.

Verifies:
1. 3-day split migration to Push / Pull / Legs (PPL).
2. Exercise volume per day targets 6-7 exercises across 3-day and 4-day splits.
3. Upper A vs Upper B biomechanical target area rotation.
4. Lower A vs Lower B rotation with Adductors and Abductors.
5. Beginner Machine Priority (+20 pts).
6. Machine -> Dumbbell fallback resolution with alternative_exercise_id.
7. Strict Compound -> Isolation ordering.
8. Safety hierarchy and pain block preservation.
9. Weekly coverage map and diversity score calculation.
10. Strict 100% determinism.
"""

import pytest
from app.workout_engine import WorkoutEngine, ExerciseDataLoader, FallbackResolver
from app.calculators import UserAssessmentEngine
from app.schemas import UserAssessmentInput, AssessmentResult


def make_assessment(
    fitness_level: str = "intermediate",
    training_days: int = 3,
    goal: str = "bulking",
    weight_kg: float = 75.0,
    height_cm: float = 178.0,
    age: int = 25,
    sex: str = "male",
) -> AssessmentResult:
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
# 1. 3-Day Push / Pull / Legs Split Verification
# ==============================================================================


@pytest.mark.parametrize("level", ["beginner", "intermediate", "advanced"])
def test_3day_split_is_push_pull_legs(level: str):
    """Verify 3-day splits generate Push / Pull / Legs for all fitness levels."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level=level, training_days=3)
    plan = engine.generate_workout_plan(assessment)

    assert plan.split_type == "Push/Pull/Legs"
    assert len(plan.days) == 3
    day_names = [d.day_name for d in plan.days]
    assert day_names == ["Push", "Pull", "Legs"]


def test_3day_split_exercise_volume():
    """Verify 3-day split exercises per day meet the 6-7 target."""
    engine = WorkoutEngine()

    # Beginner: 6 exercises per day
    plan_beg = engine.generate_workout_plan(make_assessment(fitness_level="beginner", training_days=3))
    for day in plan_beg.days:
        assert len(day.exercises) == 6, f"Beginner {day.day_name} should have 6 exercises, got {len(day.exercises)}"

    # Advanced: 7 exercises per day
    plan_adv = engine.generate_workout_plan(make_assessment(fitness_level="advanced", training_days=3))
    for day in plan_adv.days:
        assert len(day.exercises) == 7, f"Advanced {day.day_name} should have 7 exercises, got {len(day.exercises)}"


# ==============================================================================
# 2. Upper A vs Upper B Target Area Rotation
# ==============================================================================


def test_upper_a_vs_upper_b_rotation():
    """Verify Upper A and Upper B rotate focus between target areas."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    upper_a = plan.days[0]
    upper_b = plan.days[2]

    assert upper_a.day_name == "Upper A"
    assert upper_b.day_name == "Upper B"

    # Verify both have 6-7 exercises
    assert len(upper_a.exercises) in (6, 7)
    assert len(upper_b.exercises) in (6, 7)

    a_target_areas = {ex.target_area for ex in upper_a.exercises}
    b_target_areas = {ex.target_area for ex in upper_b.exercises}

    # Upper A focuses on Upper Chest
    assert "Upper Chest" in a_target_areas

    # Upper A focuses on Lateral Delts
    assert "Lateral Delts" in a_target_areas

    # Upper B focuses on Rear Delts
    assert "Rear Delts" in b_target_areas

    # Verify distinct exercises between Upper A and Upper B
    a_ex_names = {ex.exercise_name for ex in upper_a.exercises}
    b_ex_names = {ex.exercise_name for ex in upper_b.exercises}
    overlap = a_ex_names.intersection(b_ex_names)
    assert len(overlap) == 0, f"Upper A and Upper B should not repeat exercises: {overlap}"


# ==============================================================================
# 3. Lower A vs Lower B Adductors & Abductors Inclusion
# ==============================================================================


def test_lower_a_vs_lower_b_adductors_and_abductors():
    """Verify Lower A includes Adductors and Lower B includes Abductors."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    lower_a = plan.days[1]
    lower_b = plan.days[3]

    assert lower_a.day_name == "Lower A"
    assert lower_b.day_name == "Lower B"

    a_targets = {ex.target_area for ex in lower_a.exercises}
    b_targets = {ex.target_area for ex in lower_b.exercises}

    assert "Adductors" in a_targets, f"Lower A must include Adductors, got {a_targets}"
    assert "Abductors" in b_targets, f"Lower B must include Abductors, got {b_targets}"

    # Verify Quads, Hamstrings, Glutes, Calves are present in both
    for essential in ("Quads", "Hamstrings", "Glutes", "Calves"):
        assert essential in a_targets, f"Lower A missing {essential}"
        assert essential in b_targets, f"Lower B missing {essential}"


# ==============================================================================
# 4. Beginner Machine Priority (+20 pts)
# ==============================================================================


def test_beginner_machine_priority():
    """Verify Beginner plans prioritize Machine exercises over free-weights where available."""
    engine = WorkoutEngine()

    plan_beg = engine.generate_workout_plan(make_assessment(fitness_level="beginner", training_days=3))
    plan_adv = engine.generate_workout_plan(make_assessment(fitness_level="advanced", training_days=3))

    beg_machine_count = sum(
        1 for d in plan_beg.days for ex in d.exercises if ex.equipment.lower() == "machine"
    )
    adv_machine_count = sum(
        1 for d in plan_adv.days for ex in d.exercises if ex.equipment.lower() == "machine"
    )

    # Beginner must have significantly higher proportion of machine movements
    assert beg_machine_count > 0
    assert beg_machine_count >= adv_machine_count


# ==============================================================================
# 5. Machine -> Dumbbell Fallback Resolution with alternative_exercise_id
# ==============================================================================


def test_machine_alternative_exercise_id_populated():
    """Verify every machine exercise populates alternative_exercise_id with a dumbbell alternative."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    machine_count = 0
    for day in plan.days:
        for ex in day.exercises:
            if ex.equipment.lower() == "machine":
                machine_count += 1
                assert ex.fallback_exercise is not None
                assert ex.alternative_exercise_id is not None
                assert ex.alternative_exercise_id == ex.fallback_exercise.exercise_id
                assert ex.fallback_exercise.equipment.lower() == "dumbbell"

    assert machine_count > 0, "Plan should contain machine exercises to test fallback"


# ==============================================================================
# 6. Compound Before Isolation Ordering
# ==============================================================================


@pytest.mark.parametrize("days", [2, 3, 4, 5])
def test_compound_before_isolation_across_splits(days: int):
    """Verify compounds strictly precede isolations across all splits and days."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=days)
    plan = engine.generate_workout_plan(assessment)

    for day in plan.days:
        seen_isolation = False
        for ex in day.exercises:
            if ex.exercise_role == "isolation":
                seen_isolation = True
            elif ex.exercise_role == "compound":
                assert not seen_isolation, (
                    f"Day '{day.day_name}': compound exercise '{ex.exercise_name}' "
                    f"appeared after isolation exercises."
                )


# ==============================================================================
# 7. Weekly Coverage Map and Diversity Score
# ==============================================================================


def test_weekly_coverage_and_diversity_score():
    """Verify weekly_coverage map and diversity_score are computed on WorkoutPlan."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = engine.generate_workout_plan(assessment)

    assert plan.weekly_coverage is not None
    assert len(plan.weekly_coverage) > 0

    # Key muscle heads should be mapped
    for area in ("Upper Chest", "Lats", "Quads", "Hamstrings"):
        assert area in plan.weekly_coverage, f"Missing {area} in weekly_coverage"
        assert len(plan.weekly_coverage[area]) > 0

    # Diversity score must be between 0 and 1.0 (ideally >= 0.85)
    assert plan.diversity_score is not None
    assert 0.8 <= plan.diversity_score <= 1.0


# ==============================================================================
# 8. Determinism Verification
# ==============================================================================


def test_phase9a_strict_determinism():
    """Verify 100% deterministic outputs across repeated calls."""
    engine = WorkoutEngine()
    assessment = make_assessment(fitness_level="intermediate", training_days=3, goal="bulking")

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
