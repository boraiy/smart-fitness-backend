"""Comprehensive Unit and Integration Tests for Phase 3 Adaptive Workout Recommendation Engine."""

from pathlib import Path
import pytest
from pydantic import ValidationError

from app.calculators import UserAssessmentEngine
from app.exceptions import (
    WorkoutDatasetLoadError,
    WorkoutDatasetValidationError,
    WorkoutEngineError,
    WorkoutSplitNotFoundError,
)
from app.nutrition_engine import NutritionEngine
from app.schemas import (
    AssessmentResult,
    FallbackExercise,
    NutritionInput,
    UserAssessmentInput,
    WarmupExercise,
    WorkoutDay,
    WorkoutExercise,
    WorkoutPlan,
)
from app.workout_engine import (
    BEGINNER_PLAN_ADVISORY,
    BEGINNER_SAFETY_WARNING,
    DEFAULT_LOWER_DATASET_REL_PATH,
    DEFAULT_SPLIT_DATASET_REL_PATH,
    DEFAULT_UPPER_DATASET_REL_PATH,
    DEFAULT_WARMUP_DATASET_REL_PATH,
    MEDICAL_DISCLAIMER,
    ExerciseDataLoader,
    FallbackResolver,
    MuscleMatcher,
    SplitDataLoader,
    WarmupDataLoader,
    WarmupSelector,
    WorkoutEngine,
    WorkoutValidator,
)


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def default_engine() -> WorkoutEngine:
    return WorkoutEngine()


@pytest.fixture
def split_loader() -> SplitDataLoader:
    return SplitDataLoader()


@pytest.fixture
def exercise_loader() -> ExerciseDataLoader:
    return ExerciseDataLoader()


@pytest.fixture
def warmup_loader() -> WarmupDataLoader:
    return WarmupDataLoader()


def make_assessment(
    fitness_level: str = "intermediate",
    training_days: int = 4,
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
# 1. Dataset Loading and Schema Validation Tests
# ==============================================================================


def test_split_dataset_loads_all_records(split_loader: SplitDataLoader):
    """Verify all 42 split records are dynamically loaded."""
    assert len(split_loader.records) == 42


def test_exercise_dataset_loads_all_records(exercise_loader: ExerciseDataLoader):
    """Verify Upper (81) and Lower (54) body exercises are loaded (total 135)."""
    assert len(exercise_loader.upper_exercises) == 81
    assert len(exercise_loader.lower_exercises) == 54
    assert len(exercise_loader.all_exercises) == 135


def test_warmup_dataset_loads_all_records(warmup_loader: WarmupDataLoader):
    """Verify all 14 warm-up exercises are loaded."""
    assert len(warmup_loader.records) == 14


def test_missing_dataset_file_raises_load_error():
    """Verify attempting to load a non-existent file raises WorkoutDatasetLoadError."""
    with pytest.raises(WorkoutDatasetLoadError):
        SplitDataLoader("non_existent_splits.csv")

    with pytest.raises(WorkoutDatasetLoadError):
        ExerciseDataLoader(upper_path="non_existent_upper.csv")

    with pytest.raises(WorkoutDatasetLoadError):
        WarmupDataLoader("non_existent_warmup.csv")


def test_missing_columns_raises_validation_error(tmp_path: Path):
    """Verify CSV with missing columns raises WorkoutDatasetValidationError."""
    bad_csv = tmp_path / "bad_splits.csv"
    bad_csv.write_text("id,days_per_week\n1,2\n", encoding="utf-8")
    with pytest.raises(WorkoutDatasetValidationError):
        SplitDataLoader(bad_csv)


# ==============================================================================
# 2. Split Selection Tests (All 12 Combinations)
# ==============================================================================


@pytest.mark.parametrize("days", [2, 3, 4, 5])
@pytest.mark.parametrize("level", ["beginner", "intermediate", "advanced"])
def test_all_twelve_split_combinations(default_engine: WorkoutEngine, days: int, level: str):
    """Verify all 12 combinations of training days and fitness level produce valid plans."""
    assessment = make_assessment(fitness_level=level, training_days=days)
    plan = default_engine.generate_workout_plan(assessment)

    assert plan.training_days == days
    assert plan.fitness_level == level
    assert len(plan.days) == days

    # Verify split type matches expectation
    if days == 2:
        assert "Full Body" in plan.split_type
    elif days == 3:
        assert "Push/Pull/Legs" in plan.split_type
    elif days == 4:
        assert "Upper/Lower" in plan.split_type
    elif days == 5:
        assert "Push/Pull/Legs" in plan.split_type or "PPLUL" in plan.split_type


def test_invalid_days_or_level_raises_error(default_engine: WorkoutEngine):
    """Verify invalid training days or fitness levels raise WorkoutEngineError."""
    assessment = make_assessment()
    with pytest.raises(WorkoutEngineError):
        default_engine.generate_workout_plan(assessment, training_days=1)

    with pytest.raises(WorkoutEngineError):
        default_engine.generate_workout_plan(assessment, training_days=6)

    with pytest.raises(WorkoutEngineError):
        default_engine.generate_workout_plan(assessment, fitness_level="expert")  # type: ignore[arg-type]


# ==============================================================================
# 3. Exercise Count Tests (Respecting exercises_per_day range)
# ==============================================================================


@pytest.mark.parametrize("days", [2, 3, 4, 5])
@pytest.mark.parametrize("level", ["beginner", "intermediate", "advanced"])
def test_exercise_count_within_split_range(
    default_engine: WorkoutEngine, split_loader: SplitDataLoader, days: int, level: str
):
    """Verify each day's exercise count is strictly within the split dataset's exercises_per_day range."""
    assessment = make_assessment(fitness_level=level, training_days=days)
    plan = default_engine.generate_workout_plan(assessment)

    split_records = split_loader.get_splits(days, level.capitalize())
    record_map = {r.day_number: r for r in split_records}

    for d in plan.days:
        s_record = record_map[d.day_number]
        parts = s_record.exercises_per_day.split("-")
        min_ex = int(parts[0].strip())
        max_ex = int(parts[1].strip()) if len(parts) > 1 else min_ex

        assert min_ex <= len(d.exercises) <= max_ex, (
            f"Day {d.day_number} ({d.day_name}) has {len(d.exercises)} exercises, "
            f"expected between {min_ex} and {max_ex}."
        )


# ==============================================================================
# 4. Sets / Reps / Rest Preservation Tests
# ==============================================================================


@pytest.mark.parametrize(
    "level, expected_sets, expected_reps, expected_rest",
    [
        ("beginner", "2-3", "10-15", "60-90"),
        ("intermediate", "3-4", "8-12", "60-120"),
        ("advanced", "4-5", "6-12", "90-180"),
    ],
)
def test_sets_reps_rest_preservation(
    default_engine: WorkoutEngine,
    level: str,
    expected_sets: str,
    expected_reps: str,
    expected_rest: str,
):
    """Verify every exercise in the generated plan exactly preserves the split's sets, reps, and rest."""
    assessment = make_assessment(fitness_level=level, training_days=3)
    plan = default_engine.generate_workout_plan(assessment)

    for day in plan.days:
        for ex in day.exercises:
            assert ex.sets == expected_sets
            assert ex.reps == expected_reps
            assert ex.rest_seconds == expected_rest


# ==============================================================================
# 5. Compound / Isolation Balance & Ordering Tests
# ==============================================================================


def test_compounds_precede_isolations(default_engine: WorkoutEngine):
    """Verify that compound movements are programmed before isolation movements in workout sessions."""
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = default_engine.generate_workout_plan(assessment)

    for day in plan.days:
        seen_isolation = False
        for ex in day.exercises:
            if ex.exercise_role == "isolation":
                seen_isolation = True
            elif ex.exercise_role == "compound":
                # A compound must not appear after an isolation movement has begun
                assert not seen_isolation, (
                    f"In day '{day.day_name}', compound exercise '{ex.exercise_name}' "
                    f"appeared after isolation exercises."
                )


# ==============================================================================
# 6. Level Compatibility Tests
# ==============================================================================


def test_beginner_plan_never_contains_advanced_exercises(default_engine: WorkoutEngine):
    """Verify Beginner plans never select Advanced or Intermediate-Advanced exercises."""
    assessment = make_assessment(fitness_level="beginner", training_days=4)
    plan = default_engine.generate_workout_plan(assessment)

    for day in plan.days:
        for ex in day.exercises:
            rec = default_engine.exercise_loader.get_by_id(ex.exercise_id, ex.body_region)
            assert rec is not None
            assert rec.level.lower() not in ("advanced", "intermediate-advanced"), (
                f"Beginner received advanced exercise: {rec.name_en} ({rec.level})"
            )


# ==============================================================================
# 7. Warm-up Routine Tests
# ==============================================================================


def test_warmup_structure_and_source_authenticity(default_engine: WorkoutEngine):
    """Verify all warm-up exercises exist in the authentic 14-record warm-up dataset."""
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = default_engine.generate_workout_plan(assessment)

    valid_warmup_ids = {r.id for r in default_engine.warmup_loader.records}

    for day in plan.days:
        assert len(day.warmup) >= 3, f"Day {day.day_name} has insufficient warm-up."

        # First warm-up must be General Warm-up
        assert day.warmup[0].id == 1
        assert "General Cardio" in day.warmup[0].name
        assert day.warmup[0].sets_reps_duration == "3-5 دقائق شدة خفيفة"

        # All warm-up IDs must be authentic
        for w in day.warmup:
            assert w.id in valid_warmup_ids

        # If specific warm-up is included, verify authenticity
        specific_warmups = [w for w in day.warmup if w.phase == "Specific Warm-up"]
        for sw in specific_warmups:
            assert sw.id in (13, 14)


# ==============================================================================
# 8. Machine -> Dumbbell Fallback Tests
# ==============================================================================


def test_machine_exercises_have_valid_dumbbell_fallbacks(default_engine: WorkoutEngine):
    """Verify that every machine-based exercise has an authentic dumbbell alternative."""
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = default_engine.generate_workout_plan(assessment)

    for day in plan.days:
        for ex in day.exercises:
            if ex.equipment.lower() == "machine":
                assert ex.fallback_exercise is not None, (
                    f"Machine exercise '{ex.exercise_name}' has no fallback."
                )
                assert ex.fallback_exercise.equipment.lower() == "dumbbell"

                # Verify fallback exists in dataset
                fallback_rec = default_engine.exercise_loader.get_by_id(
                    ex.fallback_exercise.exercise_id, ex.fallback_exercise.body_region
                )
                assert fallback_rec is not None
                assert fallback_rec.name_en == ex.fallback_exercise.exercise_name
            elif ex.equipment.lower() == "dumbbell":
                assert ex.fallback_exercise is None


def test_fallback_resolver_standalone(default_engine: WorkoutEngine):
    """Verify FallbackResolver correctly pairs machines with dumbbells."""
    for machine in default_engine.exercise_loader.all_exercises:
        if machine.equipment.lower() == "machine":
            fb = FallbackResolver.find_fallback(
                machine_exercise=machine,
                fitness_level="intermediate",
                database_pool=default_engine.exercise_loader.all_exercises,
            )
            assert fb is not None, f"Could not find fallback for {machine.name_en}"
            assert fb.equipment.lower() == "dumbbell"


# ==============================================================================
# 9. Beginner Safety Guidance Tests
# ==============================================================================


def test_beginner_safety_warnings_present(default_engine: WorkoutEngine):
    """Verify safety guidance is attached to Beginner plans and free-weight/compound movements."""
    assessment = make_assessment(fitness_level="beginner", training_days=3)
    plan = default_engine.generate_workout_plan(assessment)

    assert any(BEGINNER_PLAN_ADVISORY in w for w in plan.warnings)
    assert any(MEDICAL_DISCLAIMER in w for w in plan.warnings)

    for day in plan.days:
        for ex in day.exercises:
            if ex.equipment.lower() == "dumbbell" or ex.exercise_role == "compound":
                assert ex.beginner_safety_warning == BEGINNER_SAFETY_WARNING


def test_advanced_plan_omits_beginner_advisory(default_engine: WorkoutEngine):
    """Verify Advanced plans do not attach beginner advisories."""
    assessment = make_assessment(fitness_level="advanced", training_days=4)
    plan = default_engine.generate_workout_plan(assessment)

    assert not any(BEGINNER_PLAN_ADVISORY in w for w in plan.warnings)
    # Medical disclaimer is always present
    assert any(MEDICAL_DISCLAIMER in w for w in plan.warnings)


# ==============================================================================
# 10. Weekly Muscle Coverage Tests
# ==============================================================================


def test_weekly_muscle_coverage_validation(default_engine: WorkoutEngine):
    """Verify weekly muscle coverage dictionary is computed and non-empty."""
    assessment = make_assessment(fitness_level="intermediate", training_days=4)
    plan = default_engine.generate_workout_plan(assessment)

    assert len(plan.muscle_coverage) > 0
    assert plan.weekly_frequency_per_muscle != ""


# ==============================================================================
# 11. Determinism Tests
# ==============================================================================


def test_plan_generation_is_strictly_deterministic(default_engine: WorkoutEngine):
    """Verify generating plan twice with identical inputs yields 100% identical outputs."""
    assessment = make_assessment(fitness_level="intermediate", training_days=4, goal="bulking")
    plan1 = default_engine.generate_workout_plan(assessment)
    plan2 = default_engine.generate_workout_plan(assessment)

    assert plan1.model_dump() == plan2.model_dump()


# ==============================================================================
# 12. Exercise Authenticity (No Fabricated Exercises)
# ==============================================================================


def test_no_fabricated_exercises_or_warmups(default_engine: WorkoutEngine):
    """Verify every single exercise and warm-up in all generated plans exists in authoritative CSVs."""
    valid_exercise_ids = {e.id for e in default_engine.exercise_loader.all_exercises}
    valid_warmup_ids = {w.id for w in default_engine.warmup_loader.records}

    for days in [2, 3, 4, 5]:
        assessment = make_assessment(training_days=days)
        plan = default_engine.generate_workout_plan(assessment)
        for day in plan.days:
            for ex in day.exercises:
                assert ex.exercise_id in valid_exercise_ids
                if ex.fallback_exercise:
                    assert ex.fallback_exercise.exercise_id in valid_exercise_ids
            for w in day.warmup:
                assert w.id in valid_warmup_ids


# ==============================================================================
# 13. Goal Integration Tests
# ==============================================================================


def test_goals_influence_plans_validly(default_engine: WorkoutEngine):
    """Verify bulking, maintenance, and cutting all generate valid plans."""
    for g in ["bulking", "maintenance", "cutting"]:
        assessment = make_assessment(goal=g, training_days=4)
        plan = default_engine.generate_workout_plan(assessment)
        assert plan.goal == g
        assert len(plan.days) == 4


# ==============================================================================
# 14. Full End-to-End Integration (Phase 1 + Phase 2 + Phase 3)
# ==============================================================================


def test_full_three_phase_integration():
    """Verify the exact same AssessmentResult feeds NutritionEngine and WorkoutEngine."""
    user_input = UserAssessmentInput(
        weight_kg=78.0,
        height_cm=180.0,
        age=26,
        sex="male",
        fitness_level="intermediate",
        goal="cutting",
        meal_frequency=4,
        training_days=4,
    )

    # Phase 1: Assessment
    assessment = UserAssessmentEngine.calculate_assessment(user_input)
    assert assessment.target_calories > 0
    assert assessment.protein_g > 0

    # Phase 2: Nutrition Plan
    nut_engine = NutritionEngine()
    nut_input = NutritionInput(meal_frequency=4, minimum_budget=0.0, maximum_budget=1000.0)
    nut_plan = nut_engine.generate_plan(assessment, nut_input)
    assert nut_plan.goal == assessment.goal
    assert len(nut_plan.meals) == 4

    # Phase 3: Workout Plan
    workout_engine = WorkoutEngine()
    workout_plan = workout_engine.generate_workout_plan(assessment)
    assert workout_plan.goal == assessment.goal
    assert workout_plan.training_days == 4
    assert workout_plan.fitness_level == "intermediate"
    assert len(workout_plan.days) == 4
