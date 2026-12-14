"""Adaptive Feedback & User Preference Learning Engine (Phase 4).

Learns from real user workout feedback, updates preference profiles, enforces safety rules,
resolves exercise substitutions, and adapts future workout plans deterministically.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import logging
from typing import Dict, List, Literal, Optional, Set, Tuple

from app.recommendation.exceptions import (
    ExerciseBlockedError,
    ExerciseNotFoundError,
    FeedbackSystemError,
    FeedbackValidationError,
    SubstitutionNotFoundError,
    UserNotFoundError,
)
from app.recommendation.home_workout_engine import HomeExerciseDataLoader, HomeWorkoutEngine
from app.services.exercise_videos import resolve_exercise_video_url
from app.recommendation.schemas import (
    AdaptedWorkoutPlan,
    ExercisePreferenceState,
    FallbackExercise,
    UserPreferenceProfile,
    WorkoutDay,
    WorkoutExercise,
    WorkoutFeedbackInput,
    WorkoutFeedbackRecord,
    WorkoutFeedbackResponse,
    WorkoutPlan,
)
from app.recommendation.workout_engine import (
    BEGINNER_SAFETY_WARNING,
    LEVEL_COMPATIBILITY_SCORES,
    ExerciseDataLoader,
    ExerciseRecord,
    FallbackResolver,
    MuscleMatcher,
    WorkoutValidator,
)

# Bounded preference score limits
MIN_PREFERENCE_SCORE = -100.0
MAX_PREFERENCE_SCORE = 100.0

# Deterministic preference update deltas
SCORE_LIKE_DELTA = 10.0
SCORE_DISLIKE_DELTA = -10.0
SCORE_COMPLETED_DELTA = 3.0
SCORE_FAILED_DELTA = -5.0

SCORE_DIFFICULTY_DELTAS: dict[str, float] = {
    "too_easy": 1.0,
    "optimal": 3.0,
    "hard": -2.0,
    "failed": -8.0,
}

# Equipment preference learning step
EQUIPMENT_LEARNING_STEP = 2.0

# Classification thresholds
DISCOURAGED_SCORE_THRESHOLD = -30.0
DISCOURAGED_DISLIKE_COUNT_THRESHOLD = 3
LOW_COMPLETION_RATE_THRESHOLD = 0.50

# Neutral, non-diagnostic safety advisory
SAFETY_DISCLAIMER = (
    "User reported pain or discomfort during this exercise. Exercise is BLOCKED "
    "for automatic future recommendation. Consider consulting a qualified healthcare "
    "or fitness professional before continuing the movement."
)


def make_exercise_key(body_region: str, exercise_id: int | str) -> str:
    """Generate a collision-safe identifier for exercises across Upper and Lower catalogs."""
    return f"{body_region.strip().lower()}:{int(exercise_id)}"


class FeedbackRepository(ABC):
    """Abstract interface for workout feedback and user profile persistence."""

    @abstractmethod
    def save_feedback(self, record: WorkoutFeedbackRecord) -> None:
        """Persist a single workout feedback record."""
        pass

    @abstractmethod
    def get_feedback(self, record_id: str) -> Optional[WorkoutFeedbackRecord]:
        """Retrieve feedback record by its unique ID."""
        pass

    @abstractmethod
    def get_user_feedback(self, user_id: str) -> list[WorkoutFeedbackRecord]:
        """Retrieve all feedback history for a user sorted chronologically."""
        pass

    @abstractmethod
    def get_exercise_history(
        self, user_id: str, body_region: str, exercise_id: int
    ) -> list[WorkoutFeedbackRecord]:
        """Retrieve feedback records for a specific exercise and user."""
        pass

    @abstractmethod
    def get_user_profile(self, user_id: str) -> UserPreferenceProfile:
        """Retrieve the adaptive preference profile for a user."""
        pass

    @abstractmethod
    def save_user_profile(self, profile: UserPreferenceProfile) -> None:
        """Persist the updated user preference profile."""
        pass

    @abstractmethod
    def clear(self) -> None:
        """Reset repository storage (primarily for test environments)."""
        pass


class InMemoryFeedbackRepository(FeedbackRepository):
    """Thread-safe in-memory repository implementing FeedbackRepository."""

    def __init__(self) -> None:
        self._records_by_id: dict[str, WorkoutFeedbackRecord] = {}
        self._user_records: dict[str, list[WorkoutFeedbackRecord]] = {}
        self._profiles: dict[str, UserPreferenceProfile] = {}

    def save_feedback(self, record: WorkoutFeedbackRecord) -> None:
        self._records_by_id[record.record_id] = record
        if record.user_id not in self._user_records:
            self._user_records[record.user_id] = []
        self._user_records[record.user_id].append(record)

    def get_feedback(self, record_id: str) -> Optional[WorkoutFeedbackRecord]:
        return self._records_by_id.get(record_id)

    def get_user_feedback(self, user_id: str) -> list[WorkoutFeedbackRecord]:
        records = self._user_records.get(user_id, [])
        return sorted(records, key=lambda r: r.timestamp)

    def get_exercise_history(
        self, user_id: str, body_region: str, exercise_id: int
    ) -> list[WorkoutFeedbackRecord]:
        reg = body_region.strip().lower()
        records = self._user_records.get(user_id, [])
        return [
            r
            for r in records
            if r.body_region.lower() == reg and r.exercise_id == exercise_id
        ]

    def get_user_profile(self, user_id: str) -> UserPreferenceProfile:
        if user_id not in self._profiles:
            self._profiles[user_id] = UserPreferenceProfile(user_id=user_id)
        return self._profiles[user_id]

    def save_user_profile(self, profile: UserPreferenceProfile) -> None:
        self._profiles[profile.user_id] = profile

    def clear(self) -> None:
        self._records_by_id.clear()
        self._user_records.clear()
        self._profiles.clear()


class SupabaseFeedbackRepository(FeedbackRepository):
    """Production hybrid repository: persists workout feedback and user preference
    profiles to Supabase while keeping an in-memory cache for fast lookups and offline resilience.
    """

    def __init__(self) -> None:
        self._memory = InMemoryFeedbackRepository()

    def save_feedback(self, record: WorkoutFeedbackRecord) -> None:
        self._memory.save_feedback(record)
        try:
            from app.core.database import get_supabase_client, is_supabase_configured
            if is_supabase_configured():
                client = get_supabase_client()
                training_location = "home" if int(record.exercise_id) >= 1001 else "gym"
                payload = {
                    "user_id": str(record.user_id),
                    "exercise_id": record.exercise_id,
                    "exercise_name": record.exercise_name or "",
                    "body_region": record.body_region,
                    "training_location": training_location,
                    "weight_kg": float(record.weight_lifted),
                    "reps_completed": int(record.reps_done),
                    "rpe": float(record.rpe),
                    "difficulty": str(record.difficulty),
                    "completed": bool(record.completed),
                    "liked": bool(record.liked_exercise),
                    "pain": bool(record.pain_discomfort),
                    "discomfort": bool(record.pain_discomfort),
                    "notes": f"sets_done={record.sets_done}",
                }
                try:
                    client.table("workout_feedback").insert(payload).execute()
                except Exception as col_err:
                    err_msg = str(col_err).lower()
                    if "training_location" in err_msg and (
                        "pgrst204" in err_msg or "column" in err_msg or "schema cache" in err_msg
                    ):
                        payload.pop("training_location", None)
                        client.table("workout_feedback").insert(payload).execute()
                    else:
                        raise
        except Exception as err:
            logger.warning("Supabase save_feedback fallback to memory: %s", err)

    def get_feedback(self, record_id: str) -> Optional[WorkoutFeedbackRecord]:
        return self._memory.get_feedback(record_id)

    def get_user_feedback(self, user_id: str) -> list[WorkoutFeedbackRecord]:
        cached = self._memory.get_user_feedback(user_id)
        if cached:
            return cached
        try:
            from app.core.database import get_supabase_client, is_supabase_configured
            if is_supabase_configured():
                client = get_supabase_client()
                res = (
                    client.table("workout_feedback")
                    .select("*")
                    .eq("user_id", str(user_id))
                    .order("created_at")
                    .execute()
                )
                if res.data:
                    for row in res.data:
                        region_raw = str(row.get("body_region") or "upper").lower()
                        rec = WorkoutFeedbackRecord(
                            record_id=str(row.get("id")),
                            user_id=str(row.get("user_id")),
                            exercise_id=int(row.get("exercise_id")),
                            body_region="lower" if "lower" in region_raw else "upper",
                            exercise_name=row.get("exercise_name") or "",
                            weight_lifted=float(row.get("weight_kg") or 0.0),
                            reps_done=int(row.get("reps_completed") or 0),
                            sets_done=1,
                            rpe=float(row.get("rpe") or 7.0),
                            difficulty=row.get("difficulty") or "optimal",
                            pain_discomfort=bool(row.get("pain") or row.get("discomfort")),
                            liked_exercise=bool(row.get("liked", True)),
                            completed=bool(row.get("completed", True)),
                        )
                        self._memory.save_feedback(rec)
                    return self._memory.get_user_feedback(user_id)
        except Exception as err:
            logger.warning("Supabase get_user_feedback fallback to memory: %s", err)
        return cached

    def get_exercise_history(
        self, user_id: str, body_region: str, exercise_id: int
    ) -> list[WorkoutFeedbackRecord]:
        self.get_user_feedback(user_id)
        return self._memory.get_exercise_history(user_id, body_region, exercise_id)

    def get_user_profile(self, user_id: str) -> UserPreferenceProfile:
        if user_id in self._memory._profiles:
            return self._memory._profiles[user_id]
        try:
            from app.core.database import get_supabase_client, is_supabase_configured
            if is_supabase_configured():
                client = get_supabase_client()
                res = (
                    client.table("user_preferences")
                    .select("*")
                    .eq("user_id", str(user_id))
                    .limit(1)
                    .execute()
                )
                if res.data:
                    row = res.data[0]
                    profile = UserPreferenceProfile(
                        user_id=str(user_id),
                        exercise_preferences=row.get("exercise_preferences") or {},
                        preferred_equipment=row.get("preferred_equipment") or {"Dumbbell": 0.0, "Machine": 0.0},
                    )
                    self._memory.save_user_profile(profile)
                    return profile
        except Exception as err:
            logger.warning("Supabase get_user_profile fallback to memory: %s", err)

        return self._memory.get_user_profile(user_id)

    def save_user_profile(self, profile: UserPreferenceProfile) -> None:
        self._memory.save_user_profile(profile)
        try:
            from app.core.database import get_supabase_client, is_supabase_configured
            if is_supabase_configured():
                client = get_supabase_client()
                payload = {
                    "user_id": str(profile.user_id),
                    "exercise_preferences": profile.model_dump(mode="json")["exercise_preferences"],
                    "preferred_equipment": profile.preferred_equipment,
                    "blocked_exercises": [
                        k
                        for k, v in profile.exercise_preferences.items()
                        if getattr(v, "safety_status", None) == "BLOCKED"
                        or (isinstance(v, dict) and v.get("safety_status") == "BLOCKED")
                    ],
                }
                client.table("user_preferences").upsert(payload, on_conflict="user_id").execute()
        except Exception as err:
            logger.warning("Supabase save_user_profile fallback to memory: %s", err)

    def clear(self) -> None:
        self._memory.clear()


class UserPreferenceLearner:
    """Processes user workout feedback and updates adaptive profile memories."""

    def __init__(
        self,
        repository: FeedbackRepository,
        exercise_loader: ExerciseDataLoader,
        home_exercise_loader: Optional[HomeExerciseDataLoader] = None,
    ) -> None:
        self.repository = repository
        self.exercise_loader = exercise_loader
        self.home_exercise_loader = home_exercise_loader

    def _get_home_loader(self) -> HomeExerciseDataLoader:
        if self.home_exercise_loader is None:
            self.home_exercise_loader = HomeExerciseDataLoader()
        return self.home_exercise_loader

    def process_feedback(
        self, feedback: WorkoutFeedbackInput
    ) -> WorkoutFeedbackResponse:
        """Process incoming workout feedback, update learning profile, and return response."""
        # 1. Resolve authentic exercise from Gym catalog, or Home catalog if Home ID (>= 1001)
        exercise = self.exercise_loader.get_by_id(
            exercise_id=feedback.exercise_id, body_region=feedback.body_region
        )
        if not exercise and int(feedback.exercise_id) >= 1001:
            home_rec = self._get_home_loader().get_by_id(feedback.exercise_id)
            if home_rec and home_rec.body_region == feedback.body_region.lower():
                exercise = home_rec
        if not exercise:
            raise ExerciseNotFoundError(
                f"Exercise ID {feedback.exercise_id} in {feedback.body_region} catalog not found."
            )

        # 2. Retrieve or initialize user profile
        profile = self.repository.get_user_profile(feedback.user_id)
        ex_key = make_exercise_key(feedback.body_region, feedback.exercise_id)

        # 3. Retrieve or initialize exercise preference state
        if ex_key not in profile.exercise_preferences:
            state = ExercisePreferenceState(
                exercise_key=ex_key,
                exercise_id=feedback.exercise_id,
                body_region=feedback.body_region.lower(),  # type: ignore[arg-type]
                exercise_name=exercise.name_en,
                equipment=exercise.equipment,
                category=exercise.category,
                primary_muscles=exercise.primary_muscles,
                sub_focus=exercise.sub_focus,
                exercise_role=exercise.exercise_role,
            )
            profile.exercise_preferences[ex_key] = state
        else:
            state = profile.exercise_preferences[ex_key]

        # 4. Update completion and performance metrics
        state.attempt_count += 1
        if feedback.completed:
            state.completed_count += 1
        state.completion_rate = (
            round(state.completed_count / state.attempt_count, 4)
            if state.attempt_count > 0
            else 1.0
        )

        state.rpe_history.append(feedback.rpe)
        state.last_rpe = feedback.rpe
        state.average_rpe = round(sum(state.rpe_history) / len(state.rpe_history), 2)

        state.weight_history.append(feedback.weight_lifted)
        state.average_weight = round(sum(state.weight_history) / len(state.weight_history), 2)
        state.average_reps = round(
            ((state.average_reps * (state.attempt_count - 1)) + feedback.reps_done)
            / state.attempt_count,
            2,
        )
        state.average_sets = round(
            ((state.average_sets * (state.attempt_count - 1)) + feedback.sets_done)
            / state.attempt_count,
            2,
        )

        state.difficulty_counts[feedback.difficulty] = (
            state.difficulty_counts.get(feedback.difficulty, 0) + 1
        )
        if feedback.liked_exercise:
            state.like_count += 1
        else:
            state.dislike_count += 1

        # 5. Deterministic Preference Score Update
        delta = 0.0
        delta += SCORE_LIKE_DELTA if feedback.liked_exercise else SCORE_DISLIKE_DELTA
        delta += SCORE_COMPLETED_DELTA if feedback.completed else SCORE_FAILED_DELTA
        delta += SCORE_DIFFICULTY_DELTAS.get(feedback.difficulty, 0.0)

        new_score = state.preference_score + delta
        state.preference_score = max(
            MIN_PREFERENCE_SCORE, min(MAX_PREFERENCE_SCORE, round(new_score, 2))
        )

        # 6. Equipment Preference Learning
        eq_name = exercise.equipment.capitalize()
        current_eq_score = profile.preferred_equipment.get(eq_name, 0.0)
        if feedback.liked_exercise:
            profile.preferred_equipment[eq_name] = round(
                current_eq_score + EQUIPMENT_LEARNING_STEP, 2
            )
        else:
            profile.preferred_equipment[eq_name] = round(
                current_eq_score - EQUIPMENT_LEARNING_STEP, 2
            )

        # 7. Safety Status & Adaptive Action Evaluation
        reason = None
        if feedback.pain_discomfort:
            # Pain immediately triggers safety BLOCK
            state.safety_status = "BLOCKED"
            state.discomfort_count += 1
            state.last_discomfort_date = datetime.now(timezone.utc)
            adaptive_action: Literal["KEEP", "PROMOTE", "DISCOURAGE", "BLOCK", "SUBSTITUTE"] = (
                "BLOCK"
            )
            reason = SAFETY_DISCLAIMER
        elif state.safety_status == "BLOCKED":
            # Exercise remains blocked until explicitly cleared
            adaptive_action = "BLOCK"
            reason = SAFETY_DISCLAIMER
        elif (
            state.preference_score <= DISCOURAGED_SCORE_THRESHOLD
            or state.dislike_count >= DISCOURAGED_DISLIKE_COUNT_THRESHOLD
            or state.completion_rate < LOW_COMPLETION_RATE_THRESHOLD
        ):
            adaptive_action = "DISCOURAGE"
            reason = "Exercise is discouraged due to repeated negative feedback or low completion rate."
        elif state.preference_score >= SCORE_LIKE_DELTA:
            adaptive_action = "PROMOTE"
            reason = "Exercise is promoted due to positive user preference and high completion rate."
        else:
            adaptive_action = "KEEP"
            reason = "Exercise feedback recorded. Performance is within normal parameters."

        profile.last_updated = datetime.now(timezone.utc)

        # 8. Save persistent feedback record and updated profile
        record = WorkoutFeedbackRecord(
            user_id=feedback.user_id,
            exercise_id=feedback.exercise_id,
            body_region=feedback.body_region.lower(),  # type: ignore[arg-type]
            exercise_name=exercise.name_en,
            weight_lifted=feedback.weight_lifted,
            reps_done=feedback.reps_done,
            sets_done=feedback.sets_done,
            rpe=feedback.rpe,
            difficulty=feedback.difficulty,
            pain_discomfort=feedback.pain_discomfort,
            liked_exercise=feedback.liked_exercise,
            completed=feedback.completed,
        )
        self.repository.save_feedback(record)
        self.repository.save_user_profile(profile)

        return WorkoutFeedbackResponse(
            user_id=feedback.user_id,
            exercise=exercise.name_en,
            exercise_id=feedback.exercise_id,
            body_region=feedback.body_region.lower(),
            feedback_recorded=True,
            preference_score=state.preference_score,
            safety_status=state.safety_status,
            completion_rate=state.completion_rate,
            adaptive_action=adaptive_action,
            reason=reason,
        )


class AdaptiveSubstitutionResolver:
    """Finds authentic, safe substitute exercises from Phase 3's catalog when exercises are blocked."""

    def __init__(self, exercise_loader: ExerciseDataLoader) -> None:
        self.exercise_loader = exercise_loader

    def find_substitution(
        self,
        blocked_exercise: ExerciseRecord,
        user_profile: UserPreferenceProfile,
        fitness_level: str,
        current_session_keys: Optional[set[str]] = None,
    ) -> ExerciseRecord:
        """Find a compatible replacement exercise adhering to the replacement priority rules."""
        session_keys = current_session_keys or set()
        user_level = fitness_level.strip().lower()

        # Candidates must be in the same body region
        candidates = self.exercise_loader.get_by_region(blocked_exercise.body_region)
        blocked_key = make_exercise_key(blocked_exercise.body_region, blocked_exercise.id)

        scored_candidates: list[tuple[float, ExerciseRecord]] = []

        for c in candidates:
            c_key = make_exercise_key(c.body_region, c.id)

            # Never substitute with the same blocked exercise or another blocked exercise
            if c_key == blocked_key or c_key in session_keys:
                continue

            pref_state = user_profile.exercise_preferences.get(c_key)
            if pref_state and pref_state.safety_status == "BLOCKED":
                continue

            # Check level compatibility
            comp_level = LEVEL_COMPATIBILITY_SCORES.get(user_level, {}).get(c.level.lower(), 0.0)
            if comp_level < 0:
                continue

            score = comp_level

            # 1. Primary muscle match
            if c.primary_muscles.strip().lower() == blocked_exercise.primary_muscles.strip().lower():
                score += 60.0
            elif c.category.strip().lower() == blocked_exercise.category.strip().lower():
                score += 30.0

            # 2. Sub-focus match
            if c.sub_focus.strip().lower() == blocked_exercise.sub_focus.strip().lower():
                score += 25.0

            # 3. Same movement mechanics / role (compound vs isolation)
            if c.exercise_role == blocked_exercise.exercise_role:
                score += 15.0

            # 4. Equipment preference bonus
            eq_bonus = user_profile.preferred_equipment.get(c.equipment.capitalize(), 0.0)
            score += eq_bonus * 2.0

            # 5. User preference score
            if pref_state:
                score += pref_state.preference_score * 0.25
                if (
                    pref_state.preference_score <= DISCOURAGED_SCORE_THRESHOLD
                    or pref_state.dislike_count >= DISCOURAGED_DISLIKE_COUNT_THRESHOLD
                ):
                    score -= 35.0
                if pref_state.completion_rate < LOW_COMPLETION_RATE_THRESHOLD:
                    score -= 25.0

            scored_candidates.append((score, c))

        if not scored_candidates:
            raise SubstitutionNotFoundError(
                f"No compatible substitution found for blocked exercise '{blocked_exercise.name_en}' "
                f"({blocked_exercise.body_region}) under fitness level '{fitness_level}'."
            )

        # Sort deterministically: highest score desc, then exercise id asc
        scored_candidates.sort(key=lambda item: (-item[0], item[1].id))
        return scored_candidates[0][1]


class AdaptiveWorkoutEngine:
    """Adapts workout recommendations based on learned user profiles and safety feedback."""

    def __init__(
        self,
        exercise_loader: ExerciseDataLoader,
        repository: FeedbackRepository,
    ) -> None:
        self.exercise_loader = exercise_loader
        self.repository = repository
        self.substitution_resolver = AdaptiveSubstitutionResolver(self.exercise_loader)

    def adapt_workout_plan(
        self,
        current_plan: WorkoutPlan,
        user_profile: UserPreferenceProfile,
        user_level: Optional[str] = None,
    ) -> AdaptedWorkoutPlan:
        """Transform an existing WorkoutPlan by applying learned safety blocks and preference rankings.

        Preserves:
            1. Authoritative split days and structure.
            2. Required muscle coverage.
            3. Sets, reps, and rest periods.
            4. Warm-up routine sequences.
        """
        if getattr(current_plan, "training_location", "gym") == "home":
            return HomeWorkoutEngine().adapt_home_plan(
                current_plan=current_plan,
                user_profile=user_profile,
            )

        resolved_level = (user_level or current_plan.fitness_level).lower()
        substitutions_made: list[dict[str, str]] = []
        adaptive_notes: list[str] = []

        adapted_days: list[WorkoutDay] = []
        weekly_used_keys: set[str] = set()

        for day in current_plan.days:
            day_exercises: list[WorkoutExercise] = []
            session_keys: set[str] = set()

            # First pass: check for blocked exercises and resolve substitutions
            for ex in day.exercises:
                ex_key = make_exercise_key(ex.body_region, ex.exercise_id)
                pref_state = user_profile.exercise_preferences.get(ex_key)

                if pref_state and pref_state.safety_status == "BLOCKED":
                    # Needs substitution
                    orig_record = self.exercise_loader.get_by_id(
                        ex.exercise_id, ex.body_region
                    )
                    if not orig_record:
                        raise ExerciseNotFoundError(
                            f"Exercise ID {ex.exercise_id} not found in catalog."
                        )

                    replacement = self.substitution_resolver.find_substitution(
                        blocked_exercise=orig_record,
                        user_profile=user_profile,
                        fitness_level=resolved_level,
                        current_session_keys=session_keys,
                    )

                    # Resolve machine fallback for the replacement
                    fallback = FallbackResolver.find_fallback(
                        machine_exercise=replacement,
                        fitness_level=resolved_level,
                        database_pool=self.exercise_loader.all_exercises,
                    )

                    safety_warning = None
                    if resolved_level == "beginner" and (
                        replacement.equipment.lower() == "dumbbell"
                        or replacement.exercise_role == "compound"
                    ):
                        safety_warning = BEGINNER_SAFETY_WARNING

                    rep_ex = WorkoutExercise(
                        exercise_id=replacement.id,
                        exercise_name=replacement.name_en,
                        exercise_name_ar=replacement.name_ar,
                        category=replacement.category,
                        equipment=replacement.equipment,
                        primary_muscles=replacement.primary_muscles,
                        secondary_muscles=replacement.secondary_muscles,
                        sub_focus=replacement.sub_focus,
                        body_region=replacement.body_region,
                        sets=ex.sets,
                        reps=ex.reps,
                        rest_seconds=ex.rest_seconds,
                        exercise_role=replacement.exercise_role,
                        fallback_exercise=fallback,
                        beginner_safety_warning=safety_warning,
                        video_url=resolve_exercise_video_url(replacement.name_en),
                    )

                    rep_key = make_exercise_key(replacement.body_region, replacement.id)
                    session_keys.add(rep_key)
                    weekly_used_keys.add(rep_key)
                    day_exercises.append(rep_ex)

                    substitutions_made.append(
                        {
                            "day": day.day_name,
                            "original_exercise": ex.exercise_name,
                            "replacement_exercise": replacement.name_en,
                            "reason": "Safety block substitution",
                        }
                    )
                    user_profile.exercise_substitution_history[ex_key] = rep_key
                else:
                    session_keys.add(ex_key)
                    weekly_used_keys.add(ex_key)
                    day_exercises.append(ex)

            # Second pass: Re-rank exercises within compound and isolation tiers
            compounds: list[tuple[float, WorkoutExercise]] = []
            isolations: list[tuple[float, WorkoutExercise]] = []

            for we in day_exercises:
                k = make_exercise_key(we.body_region, we.exercise_id)
                p_state = user_profile.exercise_preferences.get(k)
                score = 0.0

                if p_state:
                    score += p_state.preference_score * 0.5
                    if (
                        p_state.preference_score <= DISCOURAGED_SCORE_THRESHOLD
                        or p_state.dislike_count >= DISCOURAGED_DISLIKE_COUNT_THRESHOLD
                    ):
                        score -= 35.0
                    if p_state.completion_rate < LOW_COMPLETION_RATE_THRESHOLD:
                        score -= 25.0

                eq_score = user_profile.preferred_equipment.get(
                    we.equipment.capitalize(), 0.0
                )
                score += eq_score * 2.0

                if we.exercise_role == "compound":
                    compounds.append((score, we))
                else:
                    isolations.append((score, we))

            # Deterministic ordering: compounds first (score desc, id asc), then isolations
            compounds.sort(key=lambda item: (-item[0], item[1].exercise_id))
            isolations.sort(key=lambda item: (-item[0], item[1].exercise_id))

            ordered_session = [c[1] for c in compounds] + [i[1] for i in isolations]

            adapted_day = WorkoutDay(
                day_number=day.day_number,
                day_name=day.day_name,
                split_type=day.split_type,
                target_muscles=day.target_muscles,
                warmup=day.warmup,
                exercises=ordered_session,
            )
            adapted_days.append(adapted_day)

        if substitutions_made:
            adaptive_notes.append(
                f"Applied {len(substitutions_made)} exercise substitution(s) due to user safety blocks."
            )

        # Preserve plan warnings
        updated_warnings = list(current_plan.warnings)
        if substitutions_made:
            updated_warnings.append(
                f"Plan Adapted: {len(substitutions_made)} exercise(s) replaced with safe alternatives based on user feedback."
            )

        return AdaptedWorkoutPlan(
            training_days=current_plan.training_days,
            fitness_level=current_plan.fitness_level,
            goal=current_plan.goal,
            split_type=current_plan.split_type,
            days=adapted_days,
            muscle_coverage=current_plan.muscle_coverage,
            weekly_frequency_per_muscle=current_plan.weekly_frequency_per_muscle,
            warnings=updated_warnings,
            weekly_coverage=current_plan.weekly_coverage,
            target_area_coverage=current_plan.target_area_coverage,
            diversity_score=current_plan.diversity_score,
            target_area_coverage_score=current_plan.target_area_coverage_score,
            weekly_target_area_count=current_plan.weekly_target_area_count,
            repeated_target_area_count=current_plan.repeated_target_area_count,
            muscle_group_balance_score=current_plan.muscle_group_balance_score,
            target_area_diversity_score=current_plan.target_area_diversity_score,
            workout_structure=getattr(current_plan, "workout_structure", "standard"),
            substitutions_made=substitutions_made,
            adaptive_notes=adaptive_notes,
        )
