"""Domain-specific exceptions for the fitness assessment engine."""


class AssessmentCalculationError(Exception):
    """Base exception for errors during assessment calculations."""

    pass


class InvalidMacroDistributionError(AssessmentCalculationError):
    """Raised when macro calculation produces an invalid distribution, such as negative carbohydrates."""

    pass


class MacroBalanceToleranceError(AssessmentCalculationError):
    """Raised when the sum of macronutrient calories deviates from target calories beyond tolerance."""

    pass


class NutritionPlanningError(Exception):
    """Base exception for errors during nutrition planning and recommendation."""

    pass


class DatasetLoadError(NutritionPlanningError):
    """Raised when the food dataset CSV cannot be located or parsed."""

    pass


class DatasetValidationError(NutritionPlanningError):
    """Raised when the food dataset is missing required columns or has invalid data."""

    pass


class InfeasibleNutritionPlanError(NutritionPlanningError):
    """Raised when a nutritionally feasible plan cannot be formulated."""

    pass


class FoodNotFoundError(NutritionPlanningError):
    """Raised when a requested food item cannot be found in the authoritative food database."""

    pass



class WorkoutEngineError(Exception):
    """Base exception for workout recommendation engine errors."""

    pass


class WorkoutDatasetLoadError(WorkoutEngineError):
    """Raised when workout datasets cannot be located or loaded."""

    pass


class WorkoutDatasetValidationError(WorkoutEngineError):
    """Raised when workout datasets are corrupted or missing required columns."""

    pass


class WorkoutSplitNotFoundError(WorkoutEngineError):
    """Raised when no matching split is found for the given training days and fitness level."""

    pass


class ExerciseNotFoundError(WorkoutEngineError):
    """Raised when no compatible exercise can be found in the dataset."""

    pass


class FeedbackSystemError(Exception):
    """Base exception for feedback and preference learning engine errors."""

    pass


class FeedbackValidationError(FeedbackSystemError):
    """Raised when feedback input fails domain validation."""

    pass


class UserNotFoundError(FeedbackSystemError):
    """Raised when requesting data for an unknown user profile."""

    pass


class ExerciseBlockedError(FeedbackSystemError):
    """Raised when attempting an operation with a safety-blocked exercise."""

    pass


class SubstitutionNotFoundError(FeedbackSystemError):
    """Raised when no compatible substitution can be found for a blocked exercise."""

    pass


class MLProgressionError(Exception):
    """Base exception for Phase 5 machine learning progression engine errors."""

    pass


class ModelNotLoadedError(MLProgressionError):
    """Raised when a prediction is attempted but the ML model is not loaded."""

    pass


class InvalidFeatureDataError(MLProgressionError):
    """Raised when input features for ML progression prediction or training are invalid."""

    pass


class SyntheticDataValidationError(MLProgressionError):
    """Raised when synthetic dataset validation fails on integrity checks or range bounds."""

    pass


class SyntheticDataGenerationError(MLProgressionError):
    """Raised when synthetic dataset generation encounters an unrecoverable failure."""

    pass


class RecommendationSystemError(Exception):
    """Base exception for Phase 6 integrated recommendation system errors."""

    pass


