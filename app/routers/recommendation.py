"""Recommendation System Router — integrates the full adaptive fitness & nutrition
recommendation engine into the Smart Fitness Backend.

All endpoints are mounted under /api/v1/rec/ and mirror the recommendation
system's original API surface with the backend's StandardResponse wrapper.
"""

from __future__ import annotations

import logging
from typing import Any, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.security import AuthUser, get_current_user, get_optional_user, require_owner, resolve_owner_id

from app.recommendation.exceptions import (
    ExerciseNotFoundError,
    FoodNotFoundError,
    ModelNotLoadedError,
    NutritionPlanningError,
    RecommendationSystemError,
    SubstitutionNotFoundError,
)
from app.services.exercise_videos import resolve_exercise_video_url
from app.services.persistence import save_generated_plan, save_workout, save_workout_log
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
from app.models.schemas import StandardResponse

logger = logging.getLogger("recommendation")

# ============================================================================
# Shared singletons (lazy: built on first use so /health and /live/exercises
# stay light on 512 MB free-tier instances; the ML artifact is not loaded
# until a prediction is actually requested)
# ============================================================================

from functools import lru_cache


@lru_cache(maxsize=1)
def _get_feedback_repository():
    from app.recommendation.feedback_system import SupabaseFeedbackRepository
    return SupabaseFeedbackRepository()


@lru_cache(maxsize=1)
def _get_exercise_loader():
    from app.recommendation.workout_engine import ExerciseDataLoader
    return ExerciseDataLoader()


@lru_cache(maxsize=1)
def _get_home_exercise_loader():
    from app.recommendation.home_workout_engine import HomeExerciseDataLoader
    return HomeExerciseDataLoader()


@lru_cache(maxsize=1)
def _get_home_split_loader():
    from app.recommendation.home_workout_engine import HomeSplitDataLoader
    return HomeSplitDataLoader()


@lru_cache(maxsize=1)
def _get_learner():
    from app.recommendation.feedback_system import UserPreferenceLearner
    return UserPreferenceLearner(_get_feedback_repository(), _get_exercise_loader(),
                                 _get_home_exercise_loader())


@lru_cache(maxsize=1)
def _get_adaptive_engine():
    from app.recommendation.feedback_system import AdaptiveWorkoutEngine
    return AdaptiveWorkoutEngine(_get_exercise_loader(), _get_feedback_repository())


@lru_cache(maxsize=1)
def _get_ml_service():
    from app.recommendation.ml_progression import MLProgressionService
    return MLProgressionService(auto_load=False)


@lru_cache(maxsize=1)
def _get_replacement_service():
    from app.recommendation.food_replacement_service import FoodReplacementService
    return FoodReplacementService()


@lru_cache(maxsize=1)
def _get_set_progression_engine():
    from app.recommendation.set_progression import IntraSetProgressionEngine
    return IntraSetProgressionEngine()


@lru_cache(maxsize=1)
def _get_recommendation_system():
    from app.recommendation.recommendation_system import RecommendationSystem
    return RecommendationSystem(
        feedback_repository=_get_feedback_repository(),
        adaptive_workout_engine=_get_adaptive_engine(),
        ml_service=_get_ml_service(),
        user_preference_learner=_get_learner(),
        exercise_loader=_get_exercise_loader(),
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
        data={"status": "healthy",
              "ml_ready": __import__("pathlib").Path("models/progression_model.joblib").is_file()
              or __import__("pathlib").Path(__file__).resolve().parents[2].joinpath(
                  "models/progression_model.joblib").is_file()},
    )


# ---------------------------------------------------------------------------
# Full end-to-end recommendation
# ---------------------------------------------------------------------------

@router.post(
    "/recommend",
    response_model=StandardResponse[RecommendationResponse],
    summary="Generate a full personalised workout + nutrition recommendation",
)
def generate_recommendation(request: RecommendationRequest, user: Optional[AuthUser] = Depends(get_optional_user)):
    """Run the complete Phase 1-6 pipeline:
    biometrics → nutrition → workout → adaptive preferences → ML progression.
    Automatically saves the resulting plan to Supabase generated_plans.
    """
    owner_id = resolve_owner_id(user, request.user_id)
    request.user_id = owner_id or "guest"
    try:
        result = _get_recommendation_system().generate_recommendation(request)

        # Persist full recommendation plan to Supabase generated_plans
        plan_save = save_generated_plan(
            plan_type=f"adaptive_{request.training_location}_recommendation",
            model_used="RandomForest_v1.0_MifflinStJeor",
            response_json=result.model_dump(mode="json"),
            version=1,
            user_id=owner_id,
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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Internal server error.") from err


# ---------------------------------------------------------------------------
# Feedback endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/feedback/workout",
    response_model=StandardResponse[WorkoutFeedbackResponse],
    summary="Submit workout exercise performance feedback",
)
def submit_workout_feedback(feedback: WorkoutFeedbackInput, user: Optional[AuthUser] = Depends(get_optional_user)):
    """Record workout feedback, update user preference memory, return adaptive action."""
    feedback.user_id = resolve_owner_id(user, feedback.user_id) or "guest"
    try:
        response = _get_learner().process_feedback(feedback)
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
def get_user_feedback_history(user_id: str, user: AuthUser = Depends(get_current_user)):
    require_owner(user, user_id)
    """Return all historical feedback submissions for a given user."""
    records = _get_feedback_repository().get_user_feedback(user_id)
    return StandardResponse(success=True, message="Feedback history retrieved.", data=records)


@router.get(
    "/preferences/user/{user_id}",
    response_model=StandardResponse[UserPreferenceProfile],
    summary="Retrieve user adaptive preference profile",
)
def get_user_preference_profile(user_id: str, user: AuthUser = Depends(get_current_user)):
    require_owner(user, user_id)
    """Return the learned preference profile for a user."""
    profile = _get_feedback_repository().get_user_profile(user_id)
    return StandardResponse(success=True, message="Preference profile retrieved.", data=profile)


# ---------------------------------------------------------------------------
# Workout adaptation
# ---------------------------------------------------------------------------

@router.post(
    "/workout/adapt",
    response_model=StandardResponse[AdaptedWorkoutPlan],
    summary="Adapt a workout plan based on user preferences",
)
def adapt_workout_plan(request: AdaptWorkoutRequest, user: Optional[AuthUser] = Depends(get_optional_user)):
    """Apply learned user preferences and safety substitutions to a workout plan."""
    request.user_id = resolve_owner_id(user, request.user_id) or "guest"
    try:
        user_profile = _get_feedback_repository().get_user_profile(request.user_id)
        adapted_plan = _get_adaptive_engine().adapt_workout_plan(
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
def evaluate_set_progression(payload: SetPerformanceInput, user: Optional[AuthUser] = Depends(get_optional_user)):
    """Evaluate completed set strain feedback, return calibrated load/reps,
    and persist set progression log to Supabase.
    """
    owner_id = resolve_owner_id(user, payload.user_id)
    payload.user_id = owner_id or "guest"
    try:
        result = _get_set_progression_engine().evaluate_set(payload)

        # Persist set progression log to Supabase set_progression_logs
        try:
            from app.core.database import get_supabase_client, is_supabase_configured
            if owner_id and is_supabase_configured():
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
    for ex in _get_home_exercise_loader().exercises:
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
            "video_url": getattr(ex, "video_url", "") or resolve_exercise_video_url(ex.name_en, cv_key),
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
        _get_home_split_loader().get_split_days(days_per_week)
        if days_per_week is not None
        else _get_home_split_loader().splits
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
def get_user_saved_plans(user_id: str, limit: int = Query(10, ge=1, le=50),
                         user: AuthUser = Depends(get_current_user)):
    """Fetch the signed-in user's own saved recommendation plans."""
    require_owner(user, user_id)
    try:
        from app.core.database import get_supabase_client, is_supabase_configured
        if not is_supabase_configured():
            return StandardResponse(success=False, message="Supabase is not configured.", data=[])
        client = get_supabase_client()
        res = (
            client.table("generated_plans")
            .select("id,user_id,plan_type,model_used,response_json,version,created_at")
            .eq("user_id", user.id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        plans = res.data or []
        return StandardResponse(success=True, message=f"Found {len(plans)} saved plans.", data=plans)
    except Exception as err:
        logger.warning("Failed to fetch saved plans: %s", err)
        return StandardResponse(success=False, message="Failed to fetch saved plans.", data=[])


# ---------------------------------------------------------------------------
# ML Progression endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/ml/predict",
    response_model=StandardResponse[ProgressionPrediction],
    summary="Predict workout progression using the ML model",
)
def ml_predict(payload: MLProgressionInput, user: Optional[AuthUser] = Depends(get_optional_user)):
    """Run a single ML progression prediction for the provided session data."""
    resolve_owner_id(user, payload.user_id)
    try:
        prediction = _get_ml_service().predict(payload.model_dump())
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
        result = _get_ml_service().get_model_status()
        return StandardResponse(success=True, message="Model status retrieved.", data=result)
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Internal server error.") from err


@router.post(
    "/ml/train",
    response_model=StandardResponse[MLTrainingResponse],
    summary="Train or retrain the ML progression model",
)
def ml_train(user: AuthUser = Depends(get_current_user)):
    """Retrain the ML model. Disabled unless ENABLE_ML_TRAINING=true."""
    if not get_settings().ENABLE_ML_TRAINING:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="ML training is disabled on this deployment.")
    try:
        result = _get_ml_service().train()
        return StandardResponse(success=True, message="Model trained successfully.", data=result)
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Internal server error.") from err


@router.get(
    "/ml/metrics",
    response_model=StandardResponse[MLMetricsResponse],
    summary="Retrieve ML model evaluation metrics",
)
def ml_metrics():
    """Return cross-validation accuracy, F1, and classification metrics for the model."""
    try:
        result = _get_ml_service().get_metrics()
        return StandardResponse(success=True, message="Metrics retrieved.", data=result)
    except ModelNotLoadedError as err:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Internal server error.") from err


@router.get(
    "/ml/feature-importance",
    response_model=StandardResponse[FeatureImportanceResponse],
    summary="Retrieve ML model feature importance scores",
)
def ml_feature_importance():
    """Return feature importance scores from the trained Random Forest model."""
    try:
        result = _get_ml_service().get_feature_importance()
        return StandardResponse(success=True, message="Feature importance retrieved.", data=result)
    except ModelNotLoadedError as err:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Internal server error.") from err


# ---------------------------------------------------------------------------
# Smart food replacement
# ---------------------------------------------------------------------------

@router.post(
    "/nutrition/replace",
    response_model=StandardResponse[FoodReplacementResponse],
    summary="Find smart nutritional food replacement candidates",
)
def find_food_replacements(request: FoodReplacementRequest, user: Optional[AuthUser] = Depends(get_optional_user)):
    """Calculate nutritionally compatible food replacements for a given food item."""
    resolve_owner_id(user, request.user_id)
    try:
        result = _get_replacement_service().find_replacements(request)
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
def apply_food_replacement(request: ApplyReplacementRequest, user: Optional[AuthUser] = Depends(get_optional_user)):
    """Apply a replacement food into the meal plan and recalculate all macro/budget totals."""
    resolve_owner_id(user, getattr(request, 'user_id', None))
    try:
        result = _get_replacement_service().apply_replacement(request)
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


# ---------------------------------------------------------------------------
# Unified workout report + history (Home Vision and Gym paths)
# ---------------------------------------------------------------------------

class WorkoutReportRequest(BaseModel):
    """Post-workout report for either path.

    Home: reps/form_score/mistakes from the Vision session.
    Gym: completed/rpe/feedback from the generated schedule.
    Optional ml_input (MLProgressionInput fields) adds an ML progression
    prediction; without it a safety-first rule gives the next-session step.
    """

    user_id: Optional[str] = None
    training_location: Literal["home", "gym"] = "home"
    exercise_name: str = Field(default="workout", min_length=1, max_length=160)
    exercise_id: Optional[int] = Field(default=None, ge=1)
    body_region: Literal["upper", "lower"] = "upper"
    sets_done: int = Field(default=1, ge=0, le=100)
    reps_done: int = Field(default=0, ge=0, le=5000)
    hold_seconds: float = Field(default=0, ge=0, le=86400)
    form_score: Optional[float] = Field(default=None, ge=0, le=100)
    mistakes: dict[str, Any] = Field(default_factory=dict)
    coach_summary: Optional[dict[str, Any]] = None
    completed: bool = True
    rpe: Optional[float] = Field(default=None, ge=1, le=10)
    weight_lifted_kg: float = Field(default=0, ge=0, le=1000)
    difficulty: Literal["too_easy", "optimal", "hard", "failed"] = "optimal"
    pain_discomfort: bool = False
    liked_exercise: bool = True
    duration_minutes: int = Field(default=15, ge=1, le=1440)
    notes: Optional[str] = Field(default=None, max_length=2000)
    ml_input: Optional[dict[str, Any]] = None
    lang: Literal["ar", "en"] = "en"


def _next_session_step(payload: WorkoutReportRequest) -> dict:
    """Safety-first next-session adaptation (ML overrides when supplied)."""
    if payload.pain_discomfort:
        action, en, ar = "DELOAD", "Pain reported: deload and avoid this movement next session.", "تم الإبلاغ عن ألم: خفف الحمل وتجنب الحركة في الجلسة القادمة."
    elif not payload.completed or (payload.rpe or 0) >= 9:
        action, en, ar = "MAINTAIN", "Keep the same load and reps next session.", "حافظ على نفس الحمل والتكرارات في الجلسة القادمة."
    elif (payload.form_score is not None and payload.form_score < 70):
        action, en, ar = "MAINTAIN", "Keep the load and focus on form corrections.", "حافظ على الحمل وركز على تصحيح الأداء."
    elif (payload.rpe or 7) <= 7:
        action, en, ar = "INCREASE_REPS", "Add 1-2 reps per set next session.", "زود تكرار أو اتنين في كل مجموعة الجلسة القادمة."
    else:
        action, en, ar = "MAINTAIN", "Repeat this session to consolidate progress.", "كرر نفس الجلسة لتثبيت التقدم."
    return {"action": action, "guidance_en": en, "guidance_ar": ar, "source": "safety_rules"}


@router.post("/workout-report", response_model=StandardResponse[dict],
             summary="Persist a Home Vision or Gym workout report and return a simple summary")
def create_workout_report(payload: WorkoutReportRequest,
                          user: Optional[AuthUser] = Depends(get_optional_user)):
    owner_id = resolve_owner_id(user, payload.user_id)
    label = payload.exercise_name.replace("_", " ").title()
    metric = (f"{int(payload.hold_seconds)}s hold" if payload.hold_seconds
              else f"{payload.sets_done} sets x {payload.reps_done} reps")
    notes = payload.notes or (
        f"{payload.training_location.title()} report: {metric}"
        + (f" | Form Score: {payload.form_score:.1f}%" if payload.form_score is not None else "")
        + (f" | RPE: {payload.rpe}" if payload.rpe is not None else "")
    )
    workout_result = save_workout(
        name=f"{label} - {payload.training_location.title()}",
        description=notes, duration_minutes=payload.duration_minutes, user_id=owner_id)
    log_result = save_workout_log(
        sets_done=max(1, payload.sets_done),
        reps_done=payload.reps_done or int(payload.hold_seconds),
        notes=notes, exercise_name=payload.exercise_name, user_id=owner_id)

    feedback_result = None
    if payload.training_location == "gym" and payload.exercise_id:
        try:
            feedback_result = _get_learner().process_feedback(WorkoutFeedbackInput(
                user_id=owner_id or "guest", exercise_id=payload.exercise_id,
                body_region=payload.body_region, weight_lifted=payload.weight_lifted_kg,
                reps_done=max(1, payload.reps_done), sets_done=max(1, payload.sets_done),
                rpe=payload.rpe or 7.0, difficulty=payload.difficulty,
                pain_discomfort=payload.pain_discomfort,
                liked_exercise=payload.liked_exercise, completed=payload.completed,
            )).model_dump(mode="json")
        except Exception as err:
            logger.warning("Workout report feedback failed: %s", err)

    next_session = _next_session_step(payload)
    ml_prediction = None
    if payload.ml_input:
        try:
            ml_prediction = _get_ml_service().predict(payload.ml_input).model_dump(mode="json")
            if not payload.pain_discomfort:
                next_session = {"action": ml_prediction.get("action"),
                                "guidance_en": ml_prediction.get("explanation"),
                                "guidance_ar": next_session["guidance_ar"],
                                "source": "ml_progression"}
        except Exception as err:
            logger.warning("Workout report ML prediction failed: %s", err)

    report = {
        "training_location": payload.training_location,
        "exercise_name": payload.exercise_name,
        "metric": metric,
        "form_score": payload.form_score,
        "mistakes": payload.mistakes,
        "coach_summary": payload.coach_summary,
        "completed": payload.completed,
        "rpe": payload.rpe,
        "feedback": feedback_result,
        "ml_prediction": ml_prediction,
        "next_session": next_session,
        "summary_en": f"{label}: {metric}." + (f" Form {payload.form_score:.0f}%." if payload.form_score is not None else ""),
        "summary_ar": f"{label}: {metric}.",
    }
    plan_result = save_generated_plan(
        plan_type=f"workout_report_{payload.training_location}",
        model_used="FormaAI_WorkoutReport_v1",
        response_json=report, version=1, user_id=owner_id,
        training_location=payload.training_location)
    report["persistence"] = {"workout": workout_result, "workout_log": log_result,
                             "report": plan_result}
    saved = bool(workout_result.get("saved") or log_result.get("saved") or plan_result.get("saved"))
    return StandardResponse(success=saved, message="Workout report saved." if saved else "Workout report could not be saved.",
                            data=report, error=None if saved else "persistence_failed")


@router.get("/workout-history", response_model=StandardResponse[list[dict]],
            summary="Own workout history across Home Vision and Gym paths")
def workout_history(limit: int = Query(50, ge=1, le=200),
                    user: AuthUser = Depends(get_current_user)):
    """Merge own workouts, pose analyses, feedback and saved reports."""
    from app.core.database import get_supabase_client, is_supabase_configured
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", data=[])
    client = get_supabase_client()
    items: list[dict] = []

    def _rows(table: str, column: str, value: str) -> list[dict]:
        try:
            return (client.table(table).select("*").eq(column, value)
                    .order("created_at", desc=True).limit(limit).execute().data or [])
        except Exception as err:
            logger.warning("History %s failed: %s", table, err)
            return []

    for row in _rows("workouts", "user_id", user.id):
        items.append({"source": "workout", **row})
    for row in _rows("pose_analysis", "user_uuid", user.id):
        items.append({"source": "home_vision", **row})
    for row in _rows("workout_feedback", "user_id", user.id):
        items.append({"source": "gym_feedback", **row})
    for row in _rows("generated_plans", "user_id", user.id):
        if str(row.get("plan_type") or "").startswith("workout_report"):
            items.append({"source": "workout_report", **row})
    items.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return StandardResponse(success=True, message=f"Found {len(items[:limit])} history items.",
                            data=items[:limit])
