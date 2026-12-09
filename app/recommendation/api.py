"""FastAPI Web Endpoints for Phase 4 Adaptive Feedback and Preference Learning."""

from typing import List, Optional
from fastapi import APIRouter, FastAPI, HTTPException, status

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
    UserPreferenceLearner,
)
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
from app.recommendation.workout_engine import ExerciseDataLoader

# Shared default repository and loaders for the API service
default_repository: FeedbackRepository = InMemoryFeedbackRepository()
default_exercise_loader = ExerciseDataLoader()
learner = UserPreferenceLearner(default_repository, default_exercise_loader)
adaptive_engine = AdaptiveWorkoutEngine(default_exercise_loader, default_repository)
default_ml_service = MLProgressionService()
default_replacement_service = FoodReplacementService()
default_set_progression_engine = IntraSetProgressionEngine()
default_recommendation_system = RecommendationSystem(
    feedback_repository=default_repository,
    adaptive_workout_engine=adaptive_engine,
    ml_service=default_ml_service,
    user_preference_learner=learner,
    exercise_loader=default_exercise_loader,
)


# API Router
api_v1_router = APIRouter(prefix="/api/v1", tags=["Adaptive Feedback & Preferences"])


@api_v1_router.post(
    "/feedback/workout",
    response_model=WorkoutFeedbackResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit workout exercise performance feedback",
)
def submit_workout_feedback(feedback: WorkoutFeedbackInput) -> WorkoutFeedbackResponse:
    """Record workout exercise feedback, update user preference memory, and return adaptive action."""
    try:
        response = learner.process_feedback(feedback)
        return response
    except ExerciseNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(err)
        ) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)
        ) from err


@api_v1_router.get(
    "/feedback/user/{user_id}",
    response_model=List[WorkoutFeedbackRecord],
    status_code=status.HTTP_200_OK,
    summary="Retrieve user workout feedback history",
)
def get_user_feedback_history(user_id: str) -> list[WorkoutFeedbackRecord]:
    """Retrieve all historical feedback submissions for a specific user ID."""
    return default_repository.get_user_feedback(user_id)


@api_v1_router.get(
    "/preferences/user/{user_id}",
    response_model=UserPreferenceProfile,
    status_code=status.HTTP_200_OK,
    summary="Retrieve user adaptive preference profile",
)
def get_user_preference_profile(user_id: str) -> UserPreferenceProfile:
    """Retrieve the learned preference profile, equipment weights, and blocked exercises for a user."""
    return default_repository.get_user_profile(user_id)


@api_v1_router.post(
    "/workout/adapt",
    response_model=AdaptedWorkoutPlan,
    status_code=status.HTTP_200_OK,
    summary="Generate an adapted workout plan based on learned user preferences",
)
def adapt_workout_plan(request: AdaptWorkoutRequest) -> AdaptedWorkoutPlan:
    """Adapt a provided WorkoutPlan by applying learned user preferences and safety substitutions."""
    try:
        user_profile = default_repository.get_user_profile(request.user_id)
        adapted_plan = adaptive_engine.adapt_workout_plan(
            current_plan=request.workout_plan,
            user_profile=user_profile,
            user_level=request.workout_plan.fitness_level,
        )
        return adapted_plan
    except SubstitutionNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(err)
        ) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)
        ) from err


# ============================================================================
# Phase 5: Machine Learning Progression Endpoints
# ============================================================================


@api_v1_router.post(
    "/ml/progression/train",
    response_model=MLTrainingResponse,
    status_code=status.HTTP_200_OK,
    summary="Train or retrain the machine learning progression model",
    tags=["Machine Learning Progression"],
)
def train_progression_model() -> MLTrainingResponse:
    """Train the Random Forest progression classifier on synthetic training data."""
    try:
        response = default_ml_service.train_model()
        return response
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Model training failed: {err}",
        ) from err


@api_v1_router.get(
    "/ml/progression/status",
    response_model=MLModelStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve ML progression model status and metadata",
    tags=["Machine Learning Progression"],
)
def get_progression_model_status() -> MLModelStatusResponse:
    """Check availability, version, trained timestamp, and metadata of the progression model."""
    return default_ml_service.get_model_status()


@api_v1_router.post(
    "/ml/progression/predict",
    response_model=ProgressionPrediction,
    status_code=status.HTTP_200_OK,
    summary="Predict progression action for an exercise session",
    tags=["Machine Learning Progression"],
)
def predict_progression(input_data: MLProgressionInput) -> ProgressionPrediction:
    """Predict progression action (INCREASE_LOAD, INCREASE_REPS, MAINTAIN, DELOAD)

    Includes Phase 4 safety override and deterministic rule fallback if model is unavailable.
    """
    return default_ml_service.predict(input_data)


@api_v1_router.get(
    "/ml/progression/metrics",
    response_model=MLMetricsResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve test evaluation metrics and confusion matrix",
    tags=["Machine Learning Progression"],
)
def get_progression_metrics() -> MLMetricsResponse:
    """Retrieve test set accuracy, weighted precision/recall/F1, and confusion matrix."""
    try:
        return default_ml_service.get_metrics()
    except ModelNotLoadedError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        ) from err


@api_v1_router.get(
    "/ml/progression/features",
    response_model=FeatureImportanceResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve feature importance ranking",
    tags=["Machine Learning Progression"],
)
def get_progression_features(top_n: int = 20) -> FeatureImportanceResponse:
    """Retrieve top features ranked by Random Forest Gini importance."""
    try:
        return default_ml_service.get_feature_importances(top_n=top_n)
    except ModelNotLoadedError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        ) from err


# ============================================================================
# Phase 6: Unified Recommendation Endpoint
# ============================================================================


@api_v1_router.post(
    "/recommendation",
    response_model=RecommendationResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate unified end-to-end fitness and nutrition recommendation",
    tags=["Integrated Recommendation Pipeline"],
)
def get_recommendation(request: RecommendationRequest) -> RecommendationResponse:
    """Run full orchestration pipeline across Assessment, Nutrition, Workout, Adaptation, and ML Progression."""
    try:
        response = default_recommendation_system.generate_recommendation(request)
        return response
    except RecommendationSystemError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Recommendation orchestration failed: {err}",
        ) from err


# ============================================================================
# Phase 9: Smart Food Replacement Endpoints
# ============================================================================


@api_v1_router.post(
    "/nutrition/replace",
    response_model=FoodReplacementResponse,
    status_code=status.HTTP_200_OK,
    summary="Query smart food replacement candidates for an existing meal item",
    tags=["Smart Food Replacement"],
)
def replace_food(
    request: FoodReplacementRequest,
) -> FoodReplacementResponse:
    """Calculate nutritionally compatible food replacements using multi-objective distance optimization.

    Searches the authoritative Egyptian food database, scales candidate quantities dynamically,
    applies category and food group compatibility heuristics, and returns ranked alternatives.
    """
    try:
        return default_replacement_service.find_replacements(request)
    except FoodNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        ) from err
    except (ValueError, NutritionPlanningError) as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Food replacement calculation failed: {err}",
        ) from err


@api_v1_router.post(
    "/nutrition/replace/apply",
    response_model=ApplyReplacementResponse,
    status_code=status.HTTP_200_OK,
    summary="Apply a chosen food replacement into a nutrition plan and recalculate all totals",
    tags=["Smart Food Replacement"],
)
def apply_food_replacement(
    request: ApplyReplacementRequest,
) -> ApplyReplacementResponse:
    """Apply replacement candidate into meal, recalculating meal and daily macro/budget totals."""
    try:
        return default_replacement_service.apply_replacement(request)
    except FoodNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        ) from err
    except (ValueError, NutritionPlanningError) as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Applying food replacement failed: {err}",
        ) from err


@api_v1_router.post(
    "/nutrition/food-replacements",
    response_model=FoodReplacementResponse,
    status_code=status.HTTP_200_OK,
    summary="Query smart food replacement candidates (compatibility endpoint)",
    tags=["Smart Food Replacement"],
)
def get_food_replacements(
    request: FoodReplacementRequest,
) -> FoodReplacementResponse:
    """Calculate nutritionally compatible food replacements (legacy endpoint compatibility)."""
    try:
        return default_replacement_service.find_replacements(request)
    except FoodNotFoundError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(err),
        ) from err
    except (ValueError, NutritionPlanningError) as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Food replacement calculation failed: {err}",
        ) from err


# ============================================================================
# Phase 10: Dynamic Intra-Workout Set Auto-Regulation Endpoints
# ============================================================================


@api_v1_router.post(
    "/workout/set-progression",
    response_model=NextSetRecommendation,
    status_code=status.HTTP_200_OK,
    summary="Evaluate live set performance and recommend load and reps for next set",
    tags=["Intra-Workout Set Progression"],
)
def evaluate_set_progression(payload: SetPerformanceInput) -> NextSetRecommendation:
    """Evaluate completed set and strain feedback, returning dynamically calibrated load and reps targeting muscle failure."""
    try:
        return default_set_progression_engine.evaluate_set(payload)
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Set progression evaluation failed: {err}",
        ) from err



from pathlib import Path
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Application Factory
def create_app() -> FastAPI:
    """Construct and configure the FastAPI recommendation application."""
    application = FastAPI(
        title="Smart Adaptive Gym & Nutrition Recommendation System",
        description="Scientific biometrics, authentic nutrition planning, adaptive feedback, supervised ML progression, and end-to-end orchestration.",
        version="6.0.0",
    )

    # Configure CORS for local development and web UI interaction
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1:5500",
            "http://localhost:5500",
            "http://127.0.0.1:3000",
            "http://localhost:3000",
            "http://127.0.0.1:8080",
            "http://localhost:8080",
            "null",
        ],
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_v1_router)

    # Mount frontend static files if directory exists
    frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
    if frontend_dir.is_dir():
        application.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    return application


app = create_app()


