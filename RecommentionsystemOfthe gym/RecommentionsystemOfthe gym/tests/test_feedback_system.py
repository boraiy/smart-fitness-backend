"""Comprehensive Unit and Integration Tests for Phase 4 Adaptive Feedback Engine."""

from datetime import datetime, timezone
# pyrefly: ignore [missing-import]
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import app, default_repository
from app.calculators import UserAssessmentEngine
from app.exceptions import (
    ExerciseNotFoundError,
    FeedbackSystemError,
    SubstitutionNotFoundError,
)
from app.feedback_system import (
    DISCOURAGED_DISLIKE_COUNT_THRESHOLD,
    DISCOURAGED_SCORE_THRESHOLD,
    MAX_PREFERENCE_SCORE,
    MIN_PREFERENCE_SCORE,
    SAFETY_DISCLAIMER,
    SCORE_COMPLETED_DELTA,
    SCORE_DIFFICULTY_DELTAS,
    SCORE_DISLIKE_DELTA,
    SCORE_FAILED_DELTA,
    SCORE_LIKE_DELTA,
    AdaptiveSubstitutionResolver,
    AdaptiveWorkoutEngine,
    FeedbackRepository,
    InMemoryFeedbackRepository,
    UserPreferenceLearner,
    make_exercise_key,
)
from app.schemas import (
    AdaptWorkoutRequest,
    ExercisePreferenceState,
    UserAssessmentInput,
    UserPreferenceProfile,
    WorkoutDay,
    WorkoutExercise,
    WorkoutFeedbackInput,
    WorkoutFeedbackRecord,
    WorkoutFeedbackResponse,
    WorkoutPlan,
)
from app.workout_engine import ExerciseDataLoader, WorkoutEngine


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def repository() -> InMemoryFeedbackRepository:
    return InMemoryFeedbackRepository()


@pytest.fixture
def exercise_loader() -> ExerciseDataLoader:
    return ExerciseDataLoader()


@pytest.fixture
def learner(
    repository: InMemoryFeedbackRepository, exercise_loader: ExerciseDataLoader
) -> UserPreferenceLearner:
    return UserPreferenceLearner(repository, exercise_loader)


@pytest.fixture
def adaptive_engine(
    repository: InMemoryFeedbackRepository, exercise_loader: ExerciseDataLoader
) -> AdaptiveWorkoutEngine:
    return AdaptiveWorkoutEngine(exercise_loader, repository)


@pytest.fixture
def workout_engine() -> WorkoutEngine:
    return WorkoutEngine()


@pytest.fixture
def client() -> TestClient:
    default_repository.clear()
    return TestClient(app)


def make_assessment_and_plan(
    fitness_level: str = "intermediate", training_days: int = 4
) -> WorkoutPlan:
    user_input = UserAssessmentInput(
        weight_kg=76.0,
        height_cm=178.0,
        age=25,
        sex="male",
        fitness_level=fitness_level,  # type: ignore[arg-type]
        goal="bulking",
        meal_frequency=4,
        training_days=training_days,
    )
    assessment = UserAssessmentEngine.calculate_assessment(user_input)
    engine = WorkoutEngine()
    return engine.generate_workout_plan(assessment)


# ==============================================================================
# 1. Feedback Validation Tests
# ==============================================================================


def test_valid_feedback_input():
    """Verify well-formed feedback input is accepted without errors."""
    fb = WorkoutFeedbackInput(
        user_id="user_101",
        exercise_id=7,  # Seated Chest Press Machine (Upper)
        body_region="upper",
        weight_lifted=45.0,
        reps_done=10,
        sets_done=3,
        rpe=7.5,
        difficulty="optimal",
        pain_discomfort=False,
        liked_exercise=True,
        completed=True,
    )
    assert fb.user_id == "user_101"
    assert fb.exercise_id == 7
    assert fb.body_region == "upper"
    assert fb.weight_lifted == 45.0
    assert fb.rpe == 7.5


@pytest.mark.parametrize("invalid_rpe", [0.0, 0.9, 10.1, 12.0, -1.0])
def test_invalid_rpe_rejected(invalid_rpe: float):
    """Verify RPE values outside [1.0, 10.0] are rejected."""
    with pytest.raises(ValidationError):
        WorkoutFeedbackInput(
            user_id="user_101",
            exercise_id=1,
            body_region="upper",
            weight_lifted=30.0,
            reps_done=10,
            sets_done=3,
            rpe=invalid_rpe,
            difficulty="optimal",
            pain_discomfort=False,
            liked_exercise=True,
            completed=True,
        )


@pytest.mark.parametrize("invalid_diff", ["easy", "extreme", "super_hard", ""])
def test_invalid_difficulty_rejected(invalid_diff: str):
    """Verify difficulty values outside the defined literal are rejected."""
    with pytest.raises(ValidationError):
        WorkoutFeedbackInput(
            user_id="user_101",
            exercise_id=1,
            body_region="upper",
            weight_lifted=30.0,
            reps_done=10,
            sets_done=3,
            rpe=7.0,
            difficulty=invalid_diff,  # type: ignore[arg-type]
            pain_discomfort=False,
            liked_exercise=True,
            completed=True,
        )


def test_negative_weight_rejected():
    """Verify negative weight lifted values are rejected."""
    with pytest.raises(ValidationError):
        WorkoutFeedbackInput(
            user_id="user_101",
            exercise_id=1,
            body_region="upper",
            weight_lifted=-10.0,
            reps_done=10,
            sets_done=3,
            rpe=7.0,
            difficulty="optimal",
            pain_discomfort=False,
            liked_exercise=True,
            completed=True,
        )


@pytest.mark.parametrize("bad_count", [0, -1, -5])
def test_zero_or_negative_reps_and_sets_rejected(bad_count: int):
    """Verify reps and sets must be positive integers > 0."""
    with pytest.raises(ValidationError):
        WorkoutFeedbackInput(
            user_id="user_101",
            exercise_id=1,
            body_region="upper",
            weight_lifted=20.0,
            reps_done=bad_count,
            sets_done=3,
            rpe=7.0,
            difficulty="optimal",
            pain_discomfort=False,
            liked_exercise=True,
            completed=True,
        )

    with pytest.raises(ValidationError):
        WorkoutFeedbackInput(
            user_id="user_101",
            exercise_id=1,
            body_region="upper",
            weight_lifted=20.0,
            reps_done=10,
            sets_done=bad_count,
            rpe=7.0,
            difficulty="optimal",
            pain_discomfort=False,
            liked_exercise=True,
            completed=True,
        )


def test_extra_fields_forbidden():
    """Verify extra arbitrary fields on feedback input are forbidden."""
    with pytest.raises(ValidationError):
        WorkoutFeedbackInput(
            user_id="user_101",
            exercise_id=1,
            body_region="upper",
            weight_lifted=20.0,
            reps_done=10,
            sets_done=3,
            rpe=7.0,
            difficulty="optimal",
            pain_discomfort=False,
            liked_exercise=True,
            completed=True,
            unauthorized_field="malicious_payload",  # type: ignore[call-arg]
        )


def test_collision_safe_exercise_key():
    """Verify make_exercise_key creates distinct keys for overlapping IDs."""
    upper_key = make_exercise_key("upper", 13)
    lower_key = make_exercise_key("lower", 13)
    assert upper_key == "upper:13"
    assert lower_key == "lower:13"
    assert upper_key != lower_key


# ==============================================================================
# 2. Preference Learning Tests
# ==============================================================================


def test_like_increases_preference_score(learner: UserPreferenceLearner):
    """Verify liking an exercise increases score by SCORE_LIKE_DELTA (+10)."""
    fb = WorkoutFeedbackInput(
        user_id="user_A",
        exercise_id=7,  # Seated Chest Press Machine (Upper)
        body_region="upper",
        weight_lifted=50.0,
        reps_done=10,
        sets_done=3,
        rpe=7.0,
        difficulty="optimal",  # +3
        pain_discomfort=False,
        liked_exercise=True,  # +10
        completed=True,  # +3
    )
    res = learner.process_feedback(fb)
    # 0 + 10 + 3 + 3 = 16.0
    assert res.preference_score == 16.0
    assert res.adaptive_action == "PROMOTE"


def test_dislike_decreases_preference_score(learner: UserPreferenceLearner):
    """Verify disliking an exercise decreases score."""
    fb = WorkoutFeedbackInput(
        user_id="user_A",
        exercise_id=7,
        body_region="upper",
        weight_lifted=50.0,
        reps_done=10,
        sets_done=3,
        rpe=9.0,
        difficulty="hard",  # -2
        pain_discomfort=False,
        liked_exercise=False,  # -10
        completed=False,  # -5
    )
    res = learner.process_feedback(fb)
    # 0 - 10 - 5 - 2 = -17.0
    assert res.preference_score == -17.0


def test_score_bounded_between_minus_100_and_plus_100(learner: UserPreferenceLearner):
    """Verify preference score is strictly clamped between -100.0 and +100.0."""
    # Submit 15 consecutive positive feedbacks
    for _ in range(15):
        learner.process_feedback(
            WorkoutFeedbackInput(
                user_id="user_clamped",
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
        )
    profile = learner.repository.get_user_profile("user_clamped")
    assert profile.exercise_preferences["upper:5"].preference_score == MAX_PREFERENCE_SCORE

    # Submit 20 consecutive negative feedbacks on a different exercise
    for _ in range(20):
        learner.process_feedback(
            WorkoutFeedbackInput(
                user_id="user_clamped",
                exercise_id=1,
                body_region="lower",
                weight_lifted=20.0,
                reps_done=5,
                sets_done=2,
                rpe=9.5,
                difficulty="failed",
                pain_discomfort=False,
                liked_exercise=False,
                completed=False,
            )
        )
    assert profile.exercise_preferences["lower:1"].preference_score == MIN_PREFERENCE_SCORE


def test_repeated_dislike_produces_discouraged_status(learner: UserPreferenceLearner):
    """Verify multiple dislikes flag the exercise as DISCOURAGE."""
    for _ in range(3):
        res = learner.process_feedback(
            WorkoutFeedbackInput(
                user_id="user_dislike",
                exercise_id=6,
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
        )
    assert res.adaptive_action == "DISCOURAGE"
    profile = learner.repository.get_user_profile("user_dislike")
    assert profile.exercise_preferences["upper:6"].dislike_count >= 3

    # An additional negative event pushes score <= DISCOURAGED_SCORE_THRESHOLD (-30.0)
    res_4 = learner.process_feedback(
        WorkoutFeedbackInput(
            user_id="user_dislike",
            exercise_id=6,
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
    )
    assert res_4.preference_score <= DISCOURAGED_SCORE_THRESHOLD
    assert res_4.adaptive_action == "DISCOURAGE"


def test_equipment_preference_learning(learner: UserPreferenceLearner):
    """Verify user preference for dumbbells vs machines shifts dynamically."""
    profile = learner.repository.get_user_profile("user_eq")
    assert profile.preferred_equipment["Dumbbell"] == 0.0
    assert profile.preferred_equipment["Machine"] == 0.0

    # User likes dumbbell exercise (Upper ID 5: Flat Dumbbell Bench Press)
    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id="user_eq",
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
    )

    # User dislikes machine exercise (Upper ID 7: Seated Chest Press Machine)
    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id="user_eq",
            exercise_id=7,
            body_region="upper",
            weight_lifted=40.0,
            reps_done=8,
            sets_done=3,
            rpe=8.5,
            difficulty="hard",
            pain_discomfort=False,
            liked_exercise=False,
            completed=True,
        )
    )

    updated_profile = learner.repository.get_user_profile("user_eq")
    assert updated_profile.preferred_equipment["Dumbbell"] > 0.0
    assert updated_profile.preferred_equipment["Machine"] < 0.0


# ==============================================================================
# 3. Pain / Discomfort Safety Rule Tests
# ==============================================================================


def test_pain_immediately_blocks_exercise(learner: UserPreferenceLearner):
    """Verify that reporting pain immediately sets safety_status to BLOCKED."""
    res = learner.process_feedback(
        WorkoutFeedbackInput(
            user_id="user_pain",
            exercise_id=7,  # Seated Chest Press Machine
            body_region="upper",
            weight_lifted=40.0,
            reps_done=8,
            sets_done=3,
            rpe=8.0,
            difficulty="optimal",
            pain_discomfort=True,
            liked_exercise=True,  # Even if liked!
            completed=True,
        )
    )
    assert res.safety_status == "BLOCKED"
    assert res.adaptive_action == "BLOCK"
    assert SAFETY_DISCLAIMER in (res.reason or "")

    profile = learner.repository.get_user_profile("user_pain")
    state = profile.exercise_preferences["upper:7"]
    assert state.safety_status == "BLOCKED"
    assert state.discomfort_count == 1
    assert state.last_discomfort_date is not None


def test_safety_strictly_overrides_user_like(learner: UserPreferenceLearner):
    """Verify safety BLOCKED takes precedence over positive like rating."""
    res = learner.process_feedback(
        WorkoutFeedbackInput(
            user_id="user_safe_override",
            exercise_id=5,
            body_region="lower",  # Leg Extension Machine
            weight_lifted=35.0,
            reps_done=12,
            sets_done=3,
            rpe=7.0,
            difficulty="optimal",
            pain_discomfort=True,
            liked_exercise=True,
            completed=True,
        )
    )
    assert res.safety_status == "BLOCKED"
    assert res.adaptive_action == "BLOCK"


# ==============================================================================
# 4. Completion Rate and Difficulty Stats Tests
# ==============================================================================


def test_completion_rate_calculation(learner: UserPreferenceLearner):
    """Verify completion rate updates accurately over multiple sessions."""
    user = "user_comp"
    # Session 1: completed
    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id=user,
            exercise_id=1,
            body_region="upper",
            weight_lifted=20.0,
            reps_done=10,
            sets_done=3,
            rpe=7.0,
            difficulty="optimal",
            pain_discomfort=False,
            liked_exercise=True,
            completed=True,
        )
    )
    profile = learner.repository.get_user_profile(user)
    assert profile.exercise_preferences["upper:1"].completion_rate == 1.0

    # Session 2: failed
    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id=user,
            exercise_id=1,
            body_region="upper",
            weight_lifted=25.0,
            reps_done=4,
            sets_done=1,
            rpe=9.5,
            difficulty="failed",
            pain_discomfort=False,
            liked_exercise=True,
            completed=False,
        )
    )
    profile = learner.repository.get_user_profile(user)
    assert profile.exercise_preferences["upper:1"].attempt_count == 2
    assert profile.exercise_preferences["upper:1"].completed_count == 1
    assert profile.exercise_preferences["upper:1"].completion_rate == 0.5


def test_difficulty_and_rpe_rolling_statistics(learner: UserPreferenceLearner):
    """Verify average RPE, last RPE, and average weight are tracked."""
    user = "user_stats"
    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id=user,
            exercise_id=13,
            body_region="upper",
            weight_lifted=20.0,
            reps_done=10,
            sets_done=3,
            rpe=6.0,
            difficulty="too_easy",
            pain_discomfort=False,
            liked_exercise=True,
            completed=True,
        )
    )
    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id=user,
            exercise_id=13,
            body_region="upper",
            weight_lifted=24.0,
            reps_done=10,
            sets_done=3,
            rpe=8.0,
            difficulty="optimal",
            pain_discomfort=False,
            liked_exercise=True,
            completed=True,
        )
    )
    profile = learner.repository.get_user_profile(user)
    state = profile.exercise_preferences["upper:13"]
    assert state.last_rpe == 8.0
    assert state.average_rpe == 7.0
    assert state.average_weight == 22.0
    assert state.difficulty_counts["too_easy"] == 1
    assert state.difficulty_counts["optimal"] == 1


# ==============================================================================
# 5. Substitution Resolver Tests
# ==============================================================================


def test_blocked_exercise_substitution_resolver(
    exercise_loader: ExerciseDataLoader, repository: InMemoryFeedbackRepository
):
    """Verify AdaptiveSubstitutionResolver selects a valid, authentic replacement."""
    resolver = AdaptiveSubstitutionResolver(exercise_loader)
    profile = UserPreferenceProfile(user_id="user_sub")

    # Block Incline Chest Press Machine (Upper ID 3)
    orig_exercise = exercise_loader.get_by_id(3, "upper")
    assert orig_exercise is not None

    replacement = resolver.find_substitution(
        blocked_exercise=orig_exercise,
        user_profile=profile,
        fitness_level="intermediate",
    )
    assert replacement is not None
    assert replacement.id != orig_exercise.id
    assert replacement.body_region == "Upper"
    assert "Chest" in replacement.category or "Pectoralis" in replacement.primary_muscles


def test_substitution_never_selects_another_blocked_exercise(
    exercise_loader: ExerciseDataLoader, repository: InMemoryFeedbackRepository
):
    """Verify that an exercise also marked BLOCKED is not picked as a substitution."""
    resolver = AdaptiveSubstitutionResolver(exercise_loader)
    profile = UserPreferenceProfile(user_id="user_sub_multi")

    # Block exercise Upper ID 7 (Seated Chest Press Machine)
    blocked_orig = exercise_loader.get_by_id(7, "upper")
    assert blocked_orig is not None

    # Also block Flat Dumbbell Bench Press (Upper ID 5) in user profile
    profile.exercise_preferences["upper:5"] = ExercisePreferenceState(
        exercise_key="upper:5",
        exercise_id=5,
        body_region="upper",
        exercise_name="Flat Dumbbell Bench Press",
        safety_status="BLOCKED",
    )

    replacement = resolver.find_substitution(
        blocked_exercise=blocked_orig,
        user_profile=profile,
        fitness_level="intermediate",
    )
    assert replacement.id != 7
    assert replacement.id != 5  # Must not pick the blocked replacement!


# ==============================================================================
# 6. Adaptive Workout Plan Generation Tests
# ==============================================================================


def test_adapt_workout_plan_replaces_blocked_exercises(
    learner: UserPreferenceLearner, adaptive_engine: AdaptiveWorkoutEngine
):
    """Verify adapting a workout plan substitutes blocked exercises while preserving structure."""
    initial_plan = make_assessment_and_plan(fitness_level="intermediate", training_days=4)

    # Identify the first exercise in Day 1
    day1_ex = initial_plan.days[0].exercises[0]
    target_id = day1_ex.exercise_id
    target_region = day1_ex.body_region
    target_name = day1_ex.exercise_name

    # Submit feedback with pain for this exercise
    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id="user_plan_adapt",
            exercise_id=target_id,
            body_region=target_region,  # type: ignore[arg-type]
            weight_lifted=40.0,
            reps_done=8,
            sets_done=3,
            rpe=8.5,
            difficulty="hard",
            pain_discomfort=True,
            liked_exercise=False,
            completed=True,
        )
    )

    profile = learner.repository.get_user_profile("user_plan_adapt")
    adapted_plan = adaptive_engine.adapt_workout_plan(initial_plan, profile)

    # 1. Authoritative split days must be preserved
    assert len(adapted_plan.days) == len(initial_plan.days)
    for orig_d, adapt_d in zip(initial_plan.days, adapted_plan.days):
        assert orig_d.day_name == adapt_d.day_name
        assert orig_d.split_type == adapt_d.split_type
        assert len(orig_d.warmup) == len(adapt_d.warmup)
        assert len(orig_d.exercises) == len(adapt_d.exercises)

    # 2. Blocked exercise must NOT appear anywhere in the adapted plan
    for day in adapted_plan.days:
        for ex in day.exercises:
            assert not (
                ex.exercise_id == target_id and ex.body_region.lower() == target_region.lower()
            ), f"Blocked exercise {target_name} still found in adapted plan!"

    # 3. Substitutions list must record the change
    assert len(adapted_plan.substitutions_made) >= 1
    assert any(
        s["original_exercise"] == target_name for s in adapted_plan.substitutions_made
    )


def test_adapt_workout_plan_preserves_sets_reps_rest(
    learner: UserPreferenceLearner, adaptive_engine: AdaptiveWorkoutEngine
):
    """Verify that substituted exercises inherit the split prescription sets, reps, and rest."""
    initial_plan = make_assessment_and_plan(fitness_level="beginner", training_days=3)
    first_ex = initial_plan.days[0].exercises[0]

    # Block first exercise
    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id="user_preserv",
            exercise_id=first_ex.exercise_id,
            body_region=first_ex.body_region,  # type: ignore[arg-type]
            weight_lifted=20.0,
            reps_done=10,
            sets_done=2,
            rpe=8.0,
            difficulty="hard",
            pain_discomfort=True,
            liked_exercise=False,
            completed=True,
        )
    )

    profile = learner.repository.get_user_profile("user_preserv")
    adapted_plan = adaptive_engine.adapt_workout_plan(initial_plan, profile)
    rep_ex = adapted_plan.days[0].exercises[0]

    # Prescriptions must match split dataset for Beginner
    assert rep_ex.sets == "2-3"
    assert rep_ex.reps == "10-15"
    assert rep_ex.rest_seconds == "60-90"


# ==============================================================================
# 7. Persistence and User Isolation Tests
# ==============================================================================


def test_persistence_user_isolation(learner: UserPreferenceLearner):
    """Verify feedback and profiles of different users remain completely isolated."""
    # User 1 reports pain on Upper ID 1
    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id="user_alpha",
            exercise_id=1,
            body_region="upper",
            weight_lifted=30.0,
            reps_done=10,
            sets_done=3,
            rpe=8.0,
            difficulty="hard",
            pain_discomfort=True,
            liked_exercise=False,
            completed=True,
        )
    )

    # User 2 enjoys Upper ID 1
    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id="user_beta",
            exercise_id=1,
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
    )

    profile_alpha = learner.repository.get_user_profile("user_alpha")
    profile_beta = learner.repository.get_user_profile("user_beta")

    assert profile_alpha.exercise_preferences["upper:1"].safety_status == "BLOCKED"
    assert profile_beta.exercise_preferences["upper:1"].safety_status == "SAFE"
    assert profile_beta.exercise_preferences["upper:1"].preference_score > 0


# ==============================================================================
# 8. Determinism Tests
# ==============================================================================


def test_adaptation_is_strictly_deterministic(
    learner: UserPreferenceLearner, adaptive_engine: AdaptiveWorkoutEngine
):
    """Verify running adaptation twice on identical inputs produces identical output plans."""
    initial_plan = make_assessment_and_plan(fitness_level="intermediate", training_days=4)
    target_ex = initial_plan.days[0].exercises[0]

    learner.process_feedback(
        WorkoutFeedbackInput(
            user_id="user_determ",
            exercise_id=target_ex.exercise_id,
            body_region=target_ex.body_region,  # type: ignore[arg-type]
            weight_lifted=40.0,
            reps_done=10,
            sets_done=3,
            rpe=8.0,
            difficulty="hard",
            pain_discomfort=True,
            liked_exercise=False,
            completed=True,
        )
    )

    profile = learner.repository.get_user_profile("user_determ")
    adapted_1 = adaptive_engine.adapt_workout_plan(initial_plan, profile)
    adapted_2 = adaptive_engine.adapt_workout_plan(initial_plan, profile)

    assert adapted_1.model_dump() == adapted_2.model_dump()


# ==============================================================================
# 9. FastAPI API Endpoint Tests
# ==============================================================================


def test_api_submit_feedback_endpoint(client: TestClient):
    """Verify POST /api/v1/feedback/workout records feedback and returns response."""
    payload = {
        "user_id": "api_user_1",
        "exercise_id": 7,
        "body_region": "upper",
        "weight_lifted": 50.0,
        "reps_done": 10,
        "sets_done": 3,
        "rpe": 7.0,
        "difficulty": "optimal",
        "pain_discomfort": False,
        "liked_exercise": True,
        "completed": True,
    }
    response = client.post("/api/v1/feedback/workout", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == "api_user_1"
    assert data["exercise_id"] == 7
    assert data["safety_status"] == "SAFE"
    assert data["preference_score"] > 0
    assert data["adaptive_action"] == "PROMOTE"


def test_api_submit_feedback_pain_blocks_exercise(client: TestClient):
    """Verify POST /api/v1/feedback/workout with pain blocks exercise via API."""
    payload = {
        "user_id": "api_user_pain",
        "exercise_id": 7,
        "body_region": "upper",
        "weight_lifted": 50.0,
        "reps_done": 6,
        "sets_done": 2,
        "rpe": 9.0,
        "difficulty": "hard",
        "pain_discomfort": True,
        "liked_exercise": False,
        "completed": False,
    }
    response = client.post("/api/v1/feedback/workout", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["safety_status"] == "BLOCKED"
    assert data["adaptive_action"] == "BLOCK"


def test_api_get_user_feedback_history(client: TestClient):
    """Verify GET /api/v1/feedback/user/{user_id} retrieves history."""
    user = "api_user_hist"
    payload = {
        "user_id": user,
        "exercise_id": 5,
        "body_region": "upper",
        "weight_lifted": 30.0,
        "reps_done": 10,
        "sets_done": 3,
        "rpe": 7.0,
        "difficulty": "optimal",
        "pain_discomfort": False,
        "liked_exercise": True,
        "completed": True,
    }
    client.post("/api/v1/feedback/workout", json=payload)

    response = client.get(f"/api/v1/feedback/user/{user}")
    assert response.status_code == 200
    records = response.json()
    assert len(records) == 1
    assert records[0]["user_id"] == user
    assert records[0]["exercise_id"] == 5


def test_api_get_user_preference_profile(client: TestClient):
    """Verify GET /api/v1/preferences/user/{user_id} returns learned preferences."""
    user = "api_user_pref"
    payload = {
        "user_id": user,
        "exercise_id": 13,
        "body_region": "upper",
        "weight_lifted": 22.0,
        "reps_done": 10,
        "sets_done": 3,
        "rpe": 7.0,
        "difficulty": "optimal",
        "pain_discomfort": False,
        "liked_exercise": True,
        "completed": True,
    }
    client.post("/api/v1/feedback/workout", json=payload)

    response = client.get(f"/api/v1/preferences/user/{user}")
    assert response.status_code == 200
    profile = response.json()
    assert profile["user_id"] == user
    assert "upper:13" in profile["exercise_preferences"]


def test_api_adapt_workout_plan(client: TestClient):
    """Verify POST /api/v1/workout/adapt returns an adapted workout plan."""
    user = "api_user_adapt"
    initial_plan = make_assessment_and_plan(fitness_level="intermediate", training_days=4)
    target_ex = initial_plan.days[0].exercises[0]

    # Submit pain feedback for target exercise
    client.post(
        "/api/v1/feedback/workout",
        json={
            "user_id": user,
            "exercise_id": target_ex.exercise_id,
            "body_region": target_ex.body_region,
            "weight_lifted": 40.0,
            "reps_done": 8,
            "sets_done": 3,
            "rpe": 9.0,
            "difficulty": "hard",
            "pain_discomfort": True,
            "liked_exercise": False,
            "completed": True,
        },
    )

    adapt_payload = {
        "user_id": user,
        "workout_plan": initial_plan.model_dump(),
    }
    response = client.post("/api/v1/workout/adapt", json=adapt_payload)
    assert response.status_code == 200
    adapted_data = response.json()
    assert len(adapted_data["substitutions_made"]) >= 1
    assert any(
        s["original_exercise"] == target_ex.exercise_name
        for s in adapted_data["substitutions_made"]
    )


def test_api_invalid_feedback_returns_422(client: TestClient):
    """Verify submitting invalid feedback payload returns HTTP 422 Unprocessable Entity."""
    bad_payload = {
        "user_id": "bad_user",
        "exercise_id": 1,
        "body_region": "upper",
        "weight_lifted": -10.0,  # Invalid negative weight
        "reps_done": 10,
        "sets_done": 3,
        "rpe": 15.0,  # Invalid RPE > 10
        "difficulty": "invalid_difficulty",
        "pain_discomfort": False,
        "liked_exercise": True,
        "completed": True,
    }
    response = client.post("/api/v1/feedback/workout", json=bad_payload)
    assert response.status_code == 422
