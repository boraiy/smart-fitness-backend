"""Recommendation System Router — integrates the full adaptive fitness & nutrition
recommendation engine into the Smart Fitness Backend.

All endpoints are mounted under /api/v1/rec/ and mirror the recommendation
system's original API surface with the backend's StandardResponse wrapper.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, status

from app.recommendation.exceptions import (
    ExerciseNotFoundError,
    FoodNotFoundError,
    ModelNotLoadedError,
    NutritionPlanningError,
    RecommendationSystemError,
    SubstitutionNotFoundError,
)
from app.recommendation.feedback_system import (
    AdaptiveWorkoutEngine,
    FeedbackRepository,
    InMemoryFeedbackRepository,
    SupabaseFeedbackRepository,
    UserPreferenceLearner,
)
from app.services.exercise_videos import resolve_exercise_video_url
from app.services.persistence import save_generated_plan
from app.recommendation.food_replacement_service import FoodReplacementService
from app.recommendation.ml_progression import MLProgressionService
from app.recommendation.recommendation_system import RecommendationSystem
from app.recommendation.schemas import (
    AdaptedWorkoutPlan,
    AdaptWorkoutRequest,
    ApplyReplacementRequest,
    ApplyReplacementResponse,
    FeatureImportanceResponse,
    FoodReplacementRequest,
    FoodReplacementResponse,
    MLMetricsResponse,
    MLModelStatusResponse,
    MLProgressionInput,
    MLTrainingResponse,
    NextSetRecommendation,
    ProgressionPrediction,
    RecommendationRequest,
    RecommendationResponse,
    SetPerformanceInput,
    UserPreferenceProfile,
    WorkoutFeedbackInput,
    WorkoutFeedbackRecord,
    WorkoutFeedbackResponse,
)
from app.recommendation.set_progression import IntraSetProgressionEngine
from app.recommendation.home_workout_engine import (
    HomeExerciseDataLoader,
    HomeSplitDataLoader,
)
from app.recommendation.workout_engine import ExerciseDataLoader
from app.models.schemas import StandardResponse

logger = logging.getLogger("recommendation")

# ============================================================================
# Shared singletons (module-level, initialised once at import time)
# ============================================================================

_feedback_repository: FeedbackRepository = SupabaseFeedbackRepository()
_exercise_loader = ExerciseDataLoader()
_home_exercise_loader = HomeExerciseDataLoader()
_home_split_loader = HomeSplitDataLoader()
_learner = UserPreferenceLearner(_feedback_repository, _exercise_loader, _home_exercise_loader)
_adaptive_engine = AdaptiveWorkoutEngine(_exercise_loader, _feedback_repository)
_ml_service = MLProgressionService()
_replacement_service = FoodReplacementService()
_set_progression_engine = IntraSetProgressionEngine()
_recommendation_system = RecommendationSystem(
    feedback_repository=_feedback_repository,
    adaptive_workout_engine=_adaptive_engine,
    ml_service=_ml_service,
    user_preference_learner=_learner,
    exercise_loader=_exercise_loader,
)

# ============================================================================
# Router
# ============================================================================

router = APIRouter(tags=["Recommendation System"])


@router.get("/health", summary="Recommendation system health check")
def rec_health():
    """Verify recommendation system services are loaded and healthy."""
    return StandardResponse(
        success=True,
        message="Recommendation system is operational.",
        data={"status": "healthy", "ml_ready": _ml_service.is_model_available},
    )


# ---------------------------------------------------------------------------
# Full end-to-end recommendation
# ---------------------------------------------------------------------------

@router.post(
    "/recommend",
    response_model=StandardResponse[RecommendationResponse],
    summary="Generate a full personalised workout + nutrition recommendation",
)
def generate_recommendation(request: RecommendationRequest):
    """Run the complete Phase 1-6 pipeline:
    biometrics → nutrition → workout → adaptive preferences → ML progression.
    Automatically saves the resulting plan to Supabase generated_plans.
    """
    try:
        result = _recommendation_system.generate_recommendation(request)

        # Persist full recommendation plan to Supabase generated_plans
        plan_save = save_generated_plan(
            plan_type=f"adaptive_{request.training_location}_recommendation",
            model_used="RandomForest_v1.0_MifflinStJeor",
            response_json=result.model_dump(mode="json"),
            version=1,
            user_id=request.user_id,
            training_location=request.training_location,
        )

        plan_id = plan_save.get("id")
        msg = (
            f"Recommendation generated and saved to Supabase (plan_id: {plan_id})."
            if plan_save.get("saved")
            else "Recommendation generated successfully."
        )

        return StandardResponse(
            success=True,
            message=msg,
            data=result,
            error=plan_save.get("warning") if not plan_save.get("saved") else None,
        )
    except RecommendationSystemError as err:
        logger.warning("Recommendation system error: %s", err)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(err)) from err
    except Exception as err:
        logger.exception("Unexpected error in recommendation pipeline")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(err)) from err


# ---------------------------------------------------------------------------
# Feedback endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/feedback/workout",
    response_model=StandardResponse[WorkoutFeedbackResponse],
    summary="Submit workout exercise performance feedback",
)
def submit_workout_feedback(feedback: WorkoutFeedbackInput):
    """Record workout feedback, update user preference memory, return adaptive action."""
    try:
        response = _learner.process_feedback(feedback)
        return StandardResponse(success=True, message="Feedback recorded.", data=response)
    except ExerciseNotFoundError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err


@router.get(
    "/feedback/user/{user_id}",
    response_model=StandardResponse[List[WorkoutFeedbackRecord]],
    summary="Retrieve user workout feedback history",
)
def get_user_feedback_history(user_id: str):
    """Return all historical feedback submissions for a given user."""
    records = _feedback_repository.get_user_feedback(user_id)
    return StandardResponse(success=True, message="Feedback history retrieved.", data=records)


@router.get(
    "/preferences/user/{user_id}",
    response_model=StandardResponse[UserPreferenceProfile],
    summary="Retrieve user adaptive preference profile",
)
def get_user_preference_profile(user_id: str):
    """Return the learned preference profile for a user."""
    profile = _feedback_repository.get_user_profile(user_id)
    return StandardResponse(success=True, message="Preference profile retrieved.", data=profile)


# ---------------------------------------------------------------------------
# Workout adaptation
# ---------------------------------------------------------------------------

@router.post(
    "/workout/adapt",
    response_model=StandardResponse[AdaptedWorkoutPlan],
    summary="Adapt a workout plan based on user preferences",
)
def adapt_workout_plan(request: AdaptWorkoutRequest):
    """Apply learned user preferences and safety substitutions to a workout plan."""
    try:
        user_profile = _feedback_repository.get_user_profile(request.user_id)
        adapted_plan = _adaptive_engine.adapt_workout_plan(
            current_plan=request.workout_plan,
            user_profile=user_profile,
            user_level=request.workout_plan.fitness_level,
        )
        return StandardResponse(success=True, message="Workout plan adapted.", data=adapted_plan)
    except SubstitutionNotFoundError as err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err


# ---------------------------------------------------------------------------
# Intra-workout set progression
# ---------------------------------------------------------------------------

@router.post(
    "/workout/set-progression",
    response_model=StandardResponse[NextSetRecommendation],
    summary="Evaluate live set performance and recommend next set",
)
def evaluate_set_progression(payload: SetPerformanceInput):
    """Evaluate completed set strain feedback, return calibrated load/reps,
    and persist set progression log to Supabase.
    """
    try:
        result = _set_progression_engine.evaluate_set(payload)

        # Persist set progression log to Supabase set_progression_logs
        try:
            from app.core.database import get_supabase_client, is_supabase_configured
            if is_supabase_configured():
                client = get_supabase_client()
                reg = str(payload.body_region or "upper").lower()
                client.table("set_progression_logs").insert({
                    "user_id": str(payload.user_id),
                    "exercise_id": payload.exercise_id,
                    "exercise_name": payload.exercise_name or "",
                    "body_region": "lower" if "lower" in reg else "upper",
                    "current_set": payload.current_set,
                    "total_sets": payload.total_sets,
                    "weight_lifted_kg": float(payload.weight_lifted_kg),
                    "reps_completed": int(payload.reps_completed),
                    "target_reps": payload.target_reps,
                    "felt_strain_last_two_reps": bool(payload.felt_strain_last_two_reps),
                    "reached_failure": bool(payload.reached_failure),
                    "recommended_weight_kg": float(result.recommended_weight_kg),
                    "recommended_reps": int(result.recommended_reps),
                    "target_rir": int(result.target_rir),
                    "coaching_cue": str(result.coaching_cue),
                }).execute()
        except Exception as log_err:
            logger.warning("Supabase set_progression_logs insert fallback: %s", log_err)

        return StandardResponse(success=True, message="Set progression evaluated.", data=result)
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err


_HOME_TO_CV_KEY = {
    "bicep curl": "bicep_curl",
    "hammer curl": "hammer_curl",
    "squat": "squat",
    "wall sit": "wall_sit",
    "lunge": "lunge",
    "glute bridge": "glute_bridge",
    "push-up": "push_up",
    "chest fly": "chest_fly",
    "superman": "superman",
    "bent-over row": "bent_over_row",
    "shoulder press": "shoulder_press",
    "lateral raise": "lateral_raise",
    "dips": "dips",
    "overhead tricep": "overhead_tricep",
    "plank": "plank",
    "leg raise": "leg_raise",
}


@router.get(
    "/home/exercises",
    response_model=StandardResponse[list[dict]],
    summary="List the isolated 16 Home exercises with CV mapping keys",
)
def list_home_exercises():
    """Return all exercises from the dedicated Home catalog mapped to Vision keys."""
    items = []
    for ex in _home_exercise_loader.exercises:
        cv_key = _HOME_TO_CV_KEY.get(ex.name_en.strip().lower(), ex.name_en.strip().lower().replace(" ", "_").replace("-", "_"))
        items.append({
            "id": ex.id,
            "name_en": ex.name_en,
            "name_ar": ex.name_ar,
            "category": ex.category,
            "sub_focus": ex.sub_focus,
            "muscle_ar": ex.muscle_ar,
            "body_region": ex.body_region,
            "equipment": ex.equipment,
            "exercise_role": ex.exercise_role,
            "primary_muscles": ex.primary_muscles,
            "secondary_muscles": ex.secondary_muscles,
            "level": ex.level,
            "importance_focus": ex.importance_focus,
            "cv_exercise_key": cv_key,
            "video_url": resolve_exercise_video_url(ex.name_en, cv_key),
        })
    return StandardResponse(
        success=True,
        message=f"Retrieved {len(items)} home exercises.",
        data=items,
    )


@router.get(
    "/home/splits",
    response_model=StandardResponse[list[dict]],
    summary="List Home training split templates (2 to 6 days/week)",
)
def list_home_splits(days_per_week: Optional[int] = Query(default=None, ge=2, le=6)):
    """Return Home training splits, optionally filtered by training days per week."""
    splits = (
        _home_split_loader.get_split_days(days_per_week)
        if days_per_week is not None
        else _home_split_loader.splits
    )
    data = [
        {
            "id": s.id,
            "days_per_week": s.days_per_week,
            "split_type": s.split_type,
            "day_number": s.day_number,
            "day_name": s.day_name,
            "target_muscles": list(s.muscle_groups_targeted),
            "exercises": list(s.exercises),
        }
        for s in splits
    ]
    return StandardResponse(
        success=True,
        message=f"Retrieved {len(data)} home split day templates.",
        data=data,
    )


# ---------------------------------------------------------------------------
# Saved recommendation plans history (Supabase)
# ---------------------------------------------------------------------------

@router.get(
    "/plans/user/{user_id}",
    response_model=StandardResponse[list[dict]],
    summary="Retrieve saved recommendation plans for a user",
)
def get_user_saved_plans(user_id: str, limit: int = 10):
    """Fetch the latest saved recommendation plans for a user from Supabase."""
    try:
        from app.core.database import get_supabase_client, is_supabase_configured
        if not is_supabase_configured():
            return StandardResponse(success=False, message="Supabase is not configured.", data=[])
        client = get_supabase_client()
        res = (
            client.table("generated_plans")
            .select("id,user_id,plan_type,model_used,response_json,version,created_at")
            .order("created_at", desc=True)
            .limit(limit * 3)
            .execute()
        )
        plans = []
        for row in res.data or []:
            rj = row.get("response_json") or {}
            row_user = str(row.get("user_id") or "")
            meta = rj.get("metadata") if isinstance(rj.get("metadata"), dict) else {}
            assess = rj.get("assessment") if isinstance(rj.get("assessment"), dict) else {}
            json_user = str(rj.get("user_id") or meta.get("user_id") or assess.get("user_id") or "")

            if user_id in (row_user, json_user) or user_id == "all" or str(user_id) in str(rj):
                plans.append(row)
                if len(plans) >= limit:
                    break
        return StandardResponse(success=True, message=f"Found {len(plans)} saved plans.", data=plans)
    except Exception as err:
        logger.warning("Failed to fetch saved plans: %s", err)
        return StandardResponse(success=False, message=str(err), data=[])


# ---------------------------------------------------------------------------
# ML Progression endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/ml/predict",
    response_model=StandardResponse[ProgressionPrediction],
    summary="Predict workout progression using the ML model",
)
def ml_predict(payload: MLProgressionInput):
    """Run a single ML progression prediction for the provided session data."""
    try:
        prediction = _ml_service.predict(payload.model_dump())
        return StandardResponse(success=True, message="Prediction generated.", data=prediction)
    except ModelNotLoadedError as err:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err


@router.get(
    "/ml/status",
    response_model=StandardResponse[MLModelStatusResponse],
    summary="Check ML progression model status",
)
def ml_model_status():
    """Return whether the ML progression model is loaded and its metadata."""
    try:
        result = _ml_service.get_model_status()
        return StandardResponse(success=True, message="Model status retrieved.", data=result)
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(err)) from err


@router.post(
    "/ml/train",
    response_model=StandardResponse[MLTrainingResponse],
    summary="Train or retrain the ML progression model",
)
def ml_train():
    """Trigger training of the Random Forest progression model on the synthetic dataset."""
    try:
        result = _ml_service.train()
        return StandardResponse(success=True, message="Model trained successfully.", data=result)
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(err)) from err


@router.get(
    "/ml/metrics",
    response_model=StandardResponse[MLMetricsResponse],
    summary="Retrieve ML model evaluation metrics",
)
def ml_metrics():
    """Return cross-validation accuracy, F1, and classification metrics for the model."""
    try:
        result = _ml_service.get_metrics()
        return StandardResponse(success=True, message="Metrics retrieved.", data=result)
    except ModelNotLoadedError as err:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(err)) from err


@router.get(
    "/ml/feature-importance",
    response_model=StandardResponse[FeatureImportanceResponse],
    summary="Retrieve ML model feature importance scores",
)
def ml_feature_importance():
    """Return feature importance scores from the trained Random Forest model."""
    try:
        result = _ml_service.get_feature_importance()
        return StandardResponse(success=True, message="Feature importance retrieved.", data=result)
    except ModelNotLoadedError as err:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(err)) from err


# ---------------------------------------------------------------------------
# Smart food replacement
# ---------------------------------------------------------------------------

@router.post(
    "/nutrition/replace",
    response_model=StandardResponse[FoodReplacementResponse],
    summary="Find smart nutritional food replacement candidates",
)
def find_food_replacements(request: FoodReplacementRequest):
    """Calculate nutritionally compatible food replacements for a given food item."""
    try:
        result = _replacement_service.find_replacements(request)
        return StandardResponse(success=True, message="Replacement candidates found.", data=result)
    except FoodNotFoundError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err)) from err
    except (ValueError, NutritionPlanningError) as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Food replacement calculation failed: {err}",
        ) from err


@router.post(
    "/nutrition/replace/apply",
    response_model=StandardResponse[ApplyReplacementResponse],
    summary="Apply a chosen food replacement into a nutrition plan",
)
def apply_food_replacement(request: ApplyReplacementRequest):
    """Apply a replacement food into the meal plan and recalculate all macro/budget totals."""
    try:
        result = _replacement_service.apply_replacement(request)
        return StandardResponse(success=True, message="Food replacement applied.", data=result)
    except FoodNotFoundError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err)) from err
    except (ValueError, NutritionPlanningError) as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Applying food replacement failed: {err}",
        ) from err
