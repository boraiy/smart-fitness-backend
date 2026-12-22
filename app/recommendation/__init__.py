"""Recommendation package (lazy exports).

Importing this package must stay light: the ML stack (pandas/scikit-learn)
is only loaded when a name that needs it is actually accessed.
"""
from __future__ import annotations

import importlib

_LAZY = {
    'app': ('app.recommendation.api', 'app'),
    'create_app': ('app.recommendation.api', 'create_app'),
    'UserAssessmentEngine': ('app.recommendation.calculators', 'UserAssessmentEngine'),
    'AssessmentCalculationError': ('app.recommendation.exceptions', 'AssessmentCalculationError'),
    'DatasetLoadError': ('app.recommendation.exceptions', 'DatasetLoadError'),
    'DatasetValidationError': ('app.recommendation.exceptions', 'DatasetValidationError'),
    'ExerciseBlockedError': ('app.recommendation.exceptions', 'ExerciseBlockedError'),
    'ExerciseNotFoundError': ('app.recommendation.exceptions', 'ExerciseNotFoundError'),
    'FeedbackSystemError': ('app.recommendation.exceptions', 'FeedbackSystemError'),
    'FeedbackValidationError': ('app.recommendation.exceptions', 'FeedbackValidationError'),
    'InfeasibleNutritionPlanError': ('app.recommendation.exceptions', 'InfeasibleNutritionPlanError'),
    'InvalidFeatureDataError': ('app.recommendation.exceptions', 'InvalidFeatureDataError'),
    'InvalidMacroDistributionError': ('app.recommendation.exceptions', 'InvalidMacroDistributionError'),
    'MacroBalanceToleranceError': ('app.recommendation.exceptions', 'MacroBalanceToleranceError'),
    'MLProgressionError': ('app.recommendation.exceptions', 'MLProgressionError'),
    'ModelNotLoadedError': ('app.recommendation.exceptions', 'ModelNotLoadedError'),
    'NutritionPlanningError': ('app.recommendation.exceptions', 'NutritionPlanningError'),
    'RecommendationSystemError': ('app.recommendation.exceptions', 'RecommendationSystemError'),
    'SubstitutionNotFoundError': ('app.recommendation.exceptions', 'SubstitutionNotFoundError'),
    'SyntheticDataGenerationError': ('app.recommendation.exceptions', 'SyntheticDataGenerationError'),
    'SyntheticDataValidationError': ('app.recommendation.exceptions', 'SyntheticDataValidationError'),
    'UserNotFoundError': ('app.recommendation.exceptions', 'UserNotFoundError'),
    'WorkoutDatasetLoadError': ('app.recommendation.exceptions', 'WorkoutDatasetLoadError'),
    'WorkoutDatasetValidationError': ('app.recommendation.exceptions', 'WorkoutDatasetValidationError'),
    'WorkoutEngineError': ('app.recommendation.exceptions', 'WorkoutEngineError'),
    'WorkoutSplitNotFoundError': ('app.recommendation.exceptions', 'WorkoutSplitNotFoundError'),
    'AdaptiveSubstitutionResolver': ('app.recommendation.feedback_system', 'AdaptiveSubstitutionResolver'),
    'AdaptiveWorkoutEngine': ('app.recommendation.feedback_system', 'AdaptiveWorkoutEngine'),
    'FeedbackRepository': ('app.recommendation.feedback_system', 'FeedbackRepository'),
    'InMemoryFeedbackRepository': ('app.recommendation.feedback_system', 'InMemoryFeedbackRepository'),
    'UserPreferenceLearner': ('app.recommendation.feedback_system', 'UserPreferenceLearner'),
    'make_exercise_key': ('app.recommendation.feedback_system', 'make_exercise_key'),
    'MLProgressionService': ('app.recommendation.ml_progression', 'MLProgressionService'),
    'compute_epley_1rm': ('app.recommendation.ml_progression', 'compute_epley_1rm'),
    'CALORIE_TOLERANCE_PERCENT': ('app.recommendation.nutrition_engine', 'CALORIE_TOLERANCE_PERCENT'),
    'MEAL_CALORIE_DISTRIBUTIONS': ('app.recommendation.nutrition_engine', 'MEAL_CALORIE_DISTRIBUTIONS'),
    'FoodDataLoader': ('app.recommendation.nutrition_engine', 'FoodDataLoader'),
    'NutritionEngine': ('app.recommendation.nutrition_engine', 'NutritionEngine'),
    'AdaptedWorkoutPlan': ('app.recommendation.schemas', 'AdaptedWorkoutPlan'),
    'AdaptWorkoutRequest': ('app.recommendation.schemas', 'AdaptWorkoutRequest'),
    'AssessmentResult': ('app.recommendation.schemas', 'AssessmentResult'),
    'ExercisePreferenceState': ('app.recommendation.schemas', 'ExercisePreferenceState'),
    'FallbackExercise': ('app.recommendation.schemas', 'FallbackExercise'),
    'FoodItem': ('app.recommendation.schemas', 'FoodItem'),
    'FoodPlanItem': ('app.recommendation.schemas', 'FoodPlanItem'),
    'MealPlan': ('app.recommendation.schemas', 'MealPlan'),
    'NutritionInput': ('app.recommendation.schemas', 'NutritionInput'),
    'NutritionPlan': ('app.recommendation.schemas', 'NutritionPlan'),
    'UserAssessmentInput': ('app.recommendation.schemas', 'UserAssessmentInput'),
    'UserPreferenceProfile': ('app.recommendation.schemas', 'UserPreferenceProfile'),
    'WarmupExercise': ('app.recommendation.schemas', 'WarmupExercise'),
    'WorkoutDay': ('app.recommendation.schemas', 'WorkoutDay'),
    'WorkoutExercise': ('app.recommendation.schemas', 'WorkoutExercise'),
    'WorkoutFeedbackInput': ('app.recommendation.schemas', 'WorkoutFeedbackInput'),
    'WorkoutFeedbackRecord': ('app.recommendation.schemas', 'WorkoutFeedbackRecord'),
    'WorkoutFeedbackResponse': ('app.recommendation.schemas', 'WorkoutFeedbackResponse'),
    'WorkoutPlan': ('app.recommendation.schemas', 'WorkoutPlan'),
    'FeatureImportanceItem': ('app.recommendation.schemas', 'FeatureImportanceItem'),
    'FeatureImportanceResponse': ('app.recommendation.schemas', 'FeatureImportanceResponse'),
    'MLMetricsResponse': ('app.recommendation.schemas', 'MLMetricsResponse'),
    'MLModelStatusResponse': ('app.recommendation.schemas', 'MLModelStatusResponse'),
    'MLProgressionInput': ('app.recommendation.schemas', 'MLProgressionInput'),
    'MLTrainingResponse': ('app.recommendation.schemas', 'MLTrainingResponse'),
    'ProgressionAction': ('app.recommendation.schemas', 'ProgressionAction'),
    'ProgressionPrediction': ('app.recommendation.schemas', 'ProgressionPrediction'),
    'AdaptationSummary': ('app.recommendation.schemas', 'AdaptationSummary'),
    'RecommendationMetadata': ('app.recommendation.schemas', 'RecommendationMetadata'),
    'RecommendationRequest': ('app.recommendation.schemas', 'RecommendationRequest'),
    'RecommendationResponse': ('app.recommendation.schemas', 'RecommendationResponse'),
    'SetPerformanceInput': ('app.recommendation.schemas', 'SetPerformanceInput'),
    'NextSetRecommendation': ('app.recommendation.schemas', 'NextSetRecommendation'),
    'IntraSetProgressionEngine': ('app.recommendation.set_progression', 'IntraSetProgressionEngine'),
    'HomeExerciseDataLoader': ('app.recommendation.home_workout_engine', 'HomeExerciseDataLoader'),
    'HomeSplitDataLoader': ('app.recommendation.home_workout_engine', 'HomeSplitDataLoader'),
    'HomeWorkoutEngine': ('app.recommendation.home_workout_engine', 'HomeWorkoutEngine'),
    'RecommendationSystem': ('app.recommendation.recommendation_system', 'RecommendationSystem'),
    'ExerciseDataLoader': ('app.recommendation.workout_engine', 'ExerciseDataLoader'),
    'ExerciseSelector': ('app.recommendation.workout_engine', 'ExerciseSelector'),
    'FallbackResolver': ('app.recommendation.workout_engine', 'FallbackResolver'),
    'MuscleMatcher': ('app.recommendation.workout_engine', 'MuscleMatcher'),
    'SplitDataLoader': ('app.recommendation.workout_engine', 'SplitDataLoader'),
    'WarmupDataLoader': ('app.recommendation.workout_engine', 'WarmupDataLoader'),
    'WarmupSelector': ('app.recommendation.workout_engine', 'WarmupSelector'),
    'WorkoutEngine': ('app.recommendation.workout_engine', 'WorkoutEngine'),
    'WorkoutValidator': ('app.recommendation.workout_engine', 'WorkoutValidator'),
}

__all__ = sorted(_LAZY)


def __getattr__(name: str):
    if name in _LAZY:
        module_name, attr = _LAZY[name]
        value = getattr(importlib.import_module(module_name), attr)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(__all__)
