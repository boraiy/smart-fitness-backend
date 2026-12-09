"""Phase 6 End-to-End Recommendation Orchestration Module.

Orchestrates Phase 1 Assessment, Phase 2 Nutrition, Phase 3 Workout,
Phase 4 Preference Learning, and Phase 5 ML Progression into one
unified, production-grade recommendation pipeline.
"""

from __future__ import annotations

from typing import Any, List, Optional
import numpy as np

from app.recommendation.calculators import UserAssessmentEngine
from app.recommendation.exceptions import (
    AssessmentCalculationError,
    FeedbackSystemError,
    MLProgressionError,
    NutritionPlanningError,
    RecommendationSystemError,
    WorkoutEngineError,
)
from app.recommendation.feedback_system import (
    AdaptiveWorkoutEngine,
    FeedbackRepository,
    InMemoryFeedbackRepository,
    UserPreferenceLearner,
    make_exercise_key,
)
from app.recommendation.ml_progression import MLProgressionService
from app.recommendation.home_workout_engine import HomeWorkoutEngine
from app.recommendation.nutrition_engine import NutritionEngine
from app.recommendation.schemas import (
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
    UserAssessmentInput,
    UserPreferenceProfile,
    WorkoutPlan,
)
from app.recommendation.workout_engine import ExerciseDataLoader, WorkoutEngine

# Neutral, non-diagnostic safety advisory
NEUTRAL_SAFETY_ADVISORY = (
    "User-reported pain or discomfort was detected. "
    "The affected exercise is excluded from automatic recommendation. "
    "Consider consulting a qualified healthcare or fitness professional."
)

ML_FALLBACK_ADVISORY = (
    "Machine learning progression model was unavailable; "
    "deterministic physiological rule-based fallback was applied."
)


class RecommendationSystem:
    """Central orchestration service coordinating all recommendation engines (Phases 1-5)."""

    def __init__(
        self,
        assessment_engine: type[UserAssessmentEngine] = UserAssessmentEngine,
        nutrition_engine: Optional[NutritionEngine] = None,
        workout_engine: Optional[WorkoutEngine] = None,
        home_workout_engine: Optional[HomeWorkoutEngine] = None,
        adaptive_workout_engine: Optional[AdaptiveWorkoutEngine] = None,
        feedback_repository: Optional[FeedbackRepository] = None,
        ml_service: Optional[MLProgressionService] = None,
        user_preference_learner: Optional[UserPreferenceLearner] = None,
        exercise_loader: Optional[ExerciseDataLoader] = None,
    ) -> None:
        """Initialize the orchestration layer with existing authoritative domain services.

        Reuses all existing Phase 1-5 loaders, engines, repositories, and models.
        """
        self.assessment_engine = assessment_engine
        self.feedback_repository = (
            feedback_repository
            if feedback_repository is not None
            else InMemoryFeedbackRepository()
        )
        self.exercise_loader = (
            exercise_loader
            if exercise_loader is not None
            else ExerciseDataLoader()
        )
        self.nutrition_engine = (
            nutrition_engine
            if nutrition_engine is not None
            else NutritionEngine()
        )
        self.workout_engine = (
            workout_engine
            if workout_engine is not None
            else WorkoutEngine()
        )
        self.home_workout_engine = (
            home_workout_engine
            if home_workout_engine is not None
            else HomeWorkoutEngine()
        )
        self.learner = (
            user_preference_learner
            if user_preference_learner is not None
            else UserPreferenceLearner(self.feedback_repository, self.exercise_loader)
        )
        self.adaptive_workout_engine = (
            adaptive_workout_engine
            if adaptive_workout_engine is not None
            else AdaptiveWorkoutEngine(self.exercise_loader, self.feedback_repository)
        )
        self.ml_service = (
            ml_service
            if ml_service is not None
            else MLProgressionService()
        )

    def generate_recommendation(
        self, request: RecommendationRequest
    ) -> RecommendationResponse:
        """Execute the complete end-to-end recommendation workflow.

        Workflow:
            1. Ingest any user feedback provided in request -> update Phase 4 profile
            2. Phase 1 -> UserAssessmentEngine (BMI, BMR, TDEE, Calorie/Macro targets)
            3. Phase 2 -> NutritionEngine (Egyptian meal planning, budget verification)
            4. Phase 3 -> WorkoutEngine (Weekly split, compound/isolation sequencing, warmups)
            5. Phase 4 -> AdaptiveWorkoutEngine (Safety overrides, blocked substitutions, ranking)
            6. Phase 5 -> MLProgressionService (Random Forest inference or rule fallback)
            7. Phase 6 -> Unified RecommendationResponse with consolidated warnings & metadata

        Args:
            request: Validated RecommendationRequest payload.

        Returns:
            RecommendationResponse with clearly separated, fully-typed sections.

        Raises:
            RecommendationSystemError: If an unrecoverable domain engine error occurs.
        """
        # --------------------------------------------------------------------
        # Step 0: Ingest user feedback if supplied in request
        # --------------------------------------------------------------------
        had_pain_or_discomfort = False
        if request.feedback_history:
            for fb in request.feedback_history:
                try:
                    self.learner.process_feedback(fb)
                    if fb.pain_discomfort:
                        had_pain_or_discomfort = True
                except Exception as err:
                    raise RecommendationSystemError(
                        f"Failed to process feedback for user '{request.user_id}': {err}"
                    ) from err

        user_profile = self.feedback_repository.get_user_profile(request.user_id)

        # --------------------------------------------------------------------
        # Step 1: Phase 1 Assessment (Deterministic biometrics & energy)
        # --------------------------------------------------------------------
        assessment_input = UserAssessmentInput(
            weight_kg=request.weight,
            height_cm=request.height,
            age=request.age,
            sex=request.sex,
            fitness_level=request.fitness_level,
            goal=request.goal,
            meal_frequency=request.meals_per_day,
            training_days=request.training_days,
            training_location=request.training_location,
        )

        try:
            assessment = self.assessment_engine.calculate_assessment(assessment_input)
        except AssessmentCalculationError as err:
            raise RecommendationSystemError(f"Phase 1 Assessment failed: {err}") from err
        except Exception as err:
            raise RecommendationSystemError(f"Unexpected Phase 1 error: {err}") from err

        # --------------------------------------------------------------------
        # Step 2: Phase 2 Nutrition Recommendation
        # --------------------------------------------------------------------
        nutrition_input = NutritionInput(
            meal_frequency=request.meals_per_day,
            minimum_budget=request.minimum_budget,
            maximum_budget=request.maximum_budget,
            currency=request.currency,
        )

        try:
            nutrition_plan = self.nutrition_engine.generate_plan(
                assessment=assessment,
                nutrition_input=nutrition_input,
            )
        except NutritionPlanningError as err:
            raise RecommendationSystemError(f"Phase 2 Nutrition failed: {err}") from err
        except Exception as err:
            raise RecommendationSystemError(f"Unexpected Phase 2 error: {err}") from err

        # --------------------------------------------------------------------
        # Step 3: Phase 3 Workout Recommendation (Strict Gym vs Home Isolation)
        # --------------------------------------------------------------------
        try:
            if request.training_location == "home":
                base_workout_plan = self.home_workout_engine.generate_workout_plan(
                    assessment=assessment,
                    fitness_level=request.fitness_level,
                    training_days=request.training_days,
                    goal=request.goal,
                )
            else:
                base_workout_plan = self.workout_engine.generate_workout_plan(
                    assessment=assessment,
                    fitness_level=request.fitness_level,
                    training_days=request.training_days,
                    goal=request.goal,
                    workout_structure=request.workout_structure,
                )
        except WorkoutEngineError as err:
            raise RecommendationSystemError(f"Phase 3 Workout failed: {err}") from err
        except Exception as err:
            raise RecommendationSystemError(f"Unexpected Phase 3 error: {err}") from err

        # --------------------------------------------------------------------
        # Step 4: Phase 4 Adaptive Workout & Preference Learning
        # --------------------------------------------------------------------
        try:
            adapted_workout_plan = self.adaptive_workout_engine.adapt_workout_plan(
                current_plan=base_workout_plan,
                user_profile=user_profile,
                user_level=request.fitness_level,
            )
        except FeedbackSystemError as err:
            raise RecommendationSystemError(
                f"Phase 4 Preference Adaptation failed: {err}"
            ) from err
        except Exception as err:
            raise RecommendationSystemError(f"Unexpected Phase 4 error: {err}") from err

        # Extract structured adaptation summary
        blocked_exercise_keys = [
            k
            for k, state in user_profile.exercise_preferences.items()
            if state.safety_status == "BLOCKED"
        ]
        discouraged_exercise_keys = [
            k
            for k, state in user_profile.exercise_preferences.items()
            if state.safety_status != "BLOCKED"
            and (state.preference_score <= -30.0 or state.dislike_count >= 3)
        ]
        has_custom_equipment = any(
            v != 0.0 for v in user_profile.preferred_equipment.values()
        )
        is_adapted = bool(
            adapted_workout_plan.substitutions_made
            or blocked_exercise_keys
            or discouraged_exercise_keys
            or has_custom_equipment
        )

        adaptation_summary = AdaptationSummary(
            user_id=request.user_id,
            adapted=is_adapted,
            substitutions_made=adapted_workout_plan.substitutions_made,
            adaptive_notes=adapted_workout_plan.adaptive_notes,
            blocked_exercises=blocked_exercise_keys,
            discouraged_exercises=discouraged_exercise_keys,
            preferred_equipment=dict(user_profile.preferred_equipment),
        )

        # --------------------------------------------------------------------
        # Step 5: Phase 5 Machine Learning Progression
        # --------------------------------------------------------------------
        progression_prediction = self._evaluate_progression(
            request=request,
            assessment=assessment,
            workout_plan=adapted_workout_plan,
            user_profile=user_profile,
        )

        # --------------------------------------------------------------------
        # Step 6: Metadata & Trace Information
        # --------------------------------------------------------------------
        is_safety_override = bool(progression_prediction.safety_override)
        is_fallback = (
            "fallback" in progression_prediction.model_version.lower()
            or not getattr(self.ml_service, "is_model_available", False)
        )
        model_used = bool(
            getattr(self.ml_service, "is_model_available", False)
            and not is_fallback
        )

        model_type_desc = (
            "Random Forest Classifier"
            if model_used
            else ("Deterministic Rule Fallback" if is_fallback else "Phase 4 Safety Gate Override")
        )

        metadata = RecommendationMetadata(
            model_used=model_used,
            model_type=model_type_desc,
            fallback_used=is_fallback,
            safety_override=is_safety_override,
        )

        # --------------------------------------------------------------------
        # Step 7: Consolidate Warnings with Safety at Highest Priority
        # --------------------------------------------------------------------
        warnings: List[str] = []

        # 1. Safety Warnings First
        if is_safety_override or blocked_exercise_keys or had_pain_or_discomfort:
            warnings.append(NEUTRAL_SAFETY_ADVISORY)

        # 2. Workout Warnings
        for w in adapted_workout_plan.warnings:
            if w not in warnings:
                warnings.append(w)

        # 3. Nutrition Warnings
        for w in nutrition_plan.warnings:
            if w not in warnings:
                warnings.append(w)

        # 4. Progression Fallback Advisory
        if is_fallback and ML_FALLBACK_ADVISORY not in warnings:
            warnings.append(ML_FALLBACK_ADVISORY)

        return RecommendationResponse(
            assessment=assessment,
            nutrition=nutrition_plan,
            workout=adapted_workout_plan,
            adaptation=adaptation_summary,
            progression=progression_prediction,
            warnings=warnings,
            metadata=metadata,
        )

    def _evaluate_progression(
        self,
        request: RecommendationRequest,
        assessment: AssessmentResult,
        workout_plan: AdaptedWorkoutPlan,
        user_profile: UserPreferenceProfile,
    ) -> ProgressionPrediction:
        """Evaluate progression recommendation using ML model with authoritative Phase 4 safety gate."""
        # 1. If explicit progression input was provided, prioritize it
        if request.progression_input is not None:
            input_dict = request.progression_input.model_dump()
            # Enforce safety check against user profile
            ex_key = make_exercise_key(
                input_dict.get("body_region", "upper"),
                input_dict.get("exercise_id", 1),
            )
            pref_state = user_profile.exercise_preferences.get(ex_key)
            if pref_state and pref_state.safety_status == "BLOCKED":
                input_dict["is_blocked"] = True
                input_dict["pain"] = True
            return self.ml_service.predict(input_dict)

        # 2. Check if user has an existing blocked exercise in profile
        # If so, evaluating that exercise triggers the authoritative safety override
        blocked_pref_states = [
            st for st in user_profile.exercise_preferences.values()
            if st.safety_status == "BLOCKED"
        ]

        if blocked_pref_states:
            blocked_target = blocked_pref_states[0]
            blocked_data = {
                "user_id": request.user_id,
                "age": max(18, min(55, request.age)),
                "sex": request.sex,
                "fitness_level": request.fitness_level,
                "training_days": min(5, max(2, request.training_days)),
                "goal": request.goal,
                "BMI": assessment.bmi,
                "exercise_id": blocked_target.exercise_id,
                "body_region": blocked_target.body_region.lower(),
                "muscle_group": blocked_target.primary_muscles.split(",")[0].strip() or "General",
                "equipment": blocked_target.equipment or "Bodyweight",
                "exercise_type": blocked_target.category or "Strength",
                "is_compound": 1 if blocked_target.exercise_role == "compound" else 0,
                "is_isolation": 1 if blocked_target.exercise_role == "isolation" else 0,
                "weight_kg": blocked_target.average_weight or round(max(20.0, request.weight * 0.5), 1),
                "reps_completed": int(blocked_target.average_reps) if blocked_target.average_reps > 0 else 10,
                "target_reps": 10,
                "sets_completed": 3,
                "target_sets": 3,
                "rpe": blocked_target.last_rpe if blocked_target.last_rpe > 0 else 8.0,
                "difficulty": "hard",
                "completed": False,
                "liked": False,
                "pain": True,
                "discomfort": True,
                "is_blocked": True,
            }
            return self.ml_service.predict(blocked_data)

        # 3. Otherwise, synthesize session performance for the primary compound exercise of Day 1
        day_1 = workout_plan.days[0]
        target_exercise = day_1.exercises[0]

        ex_key = make_exercise_key(
            target_exercise.body_region, target_exercise.exercise_id
        )
        pref_state = user_profile.exercise_preferences.get(ex_key)

        # Parse target sets and reps safely
        target_sets = 3
        try:
            target_sets = int(target_exercise.sets.split("-")[0].strip())
        except Exception:
            pass

        target_reps = 10
        try:
            target_reps = int(target_exercise.reps.split("-")[0].strip())
        except Exception:
            pass

        weight_kg = (
            pref_state.average_weight
            if (pref_state and pref_state.average_weight > 0)
            else round(max(20.0, request.weight * 0.5), 1)
        )
        reps_completed = (
            int(pref_state.average_reps)
            if (pref_state and pref_state.average_reps > 0)
            else target_reps
        )
        rpe = (
            pref_state.last_rpe
            if (pref_state and pref_state.last_rpe > 0)
            else 7.5
        )
        completed = True if (not pref_state or pref_state.completion_rate >= 0.5) else False
        liked = True if (not pref_state or pref_state.like_count >= pref_state.dislike_count) else True

        pain = False
        discomfort = False
        is_blocked = False
        if pref_state:
            if pref_state.safety_status == "BLOCKED":
                pain = True
                is_blocked = True
            if pref_state.discomfort_count > 0:
                discomfort = True

        progression_data = {
            "user_id": request.user_id,
            "age": max(18, min(55, request.age)),
            "sex": request.sex,
            "fitness_level": request.fitness_level,
            "training_days": request.training_days,
            "goal": request.goal,
            "BMI": assessment.bmi,
            "exercise_id": target_exercise.exercise_id,
            "body_region": target_exercise.body_region.lower(),
            "muscle_group": target_exercise.primary_muscles.split(",")[0].strip(),
            "equipment": target_exercise.equipment,
            "exercise_type": target_exercise.category or "Strength",
            "is_compound": 1 if target_exercise.exercise_role == "compound" else 0,
            "is_isolation": 1 if target_exercise.exercise_role == "isolation" else 0,
            "weight_kg": weight_kg,
            "reps_completed": reps_completed,
            "target_reps": target_reps,
            "sets_completed": target_sets,
            "target_sets": target_sets,
            "rpe": rpe,
            "difficulty": "optimal",
            "completed": completed,
            "liked": liked,
            "pain": pain,
            "discomfort": discomfort,
            "is_blocked": is_blocked,
        }

        # Add historical and preference metrics if profile exists
        if pref_state:
            progression_data["preference_score"] = pref_state.preference_score
            progression_data["exercise_like_count"] = pref_state.like_count
            progression_data["exercise_dislike_count"] = pref_state.dislike_count
            progression_data["completion_rate"] = pref_state.completion_rate

        return self.ml_service.predict(progression_data)
