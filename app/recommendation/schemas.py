from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class UserAssessmentInput(BaseModel):
    """Validated input model representing user fitness and biometric data."""

    model_config = ConfigDict(extra="forbid")

    weight_kg: float = Field(
        ...,
        gt=0,
        description="Body weight in kilograms. Must be greater than 0.",
    )
    height_cm: float = Field(
        ...,
        gt=0,
        description="Height in centimeters. Must be greater than 0.",
    )
    age: int = Field(
        ...,
        gt=0,
        description="Age in years. Must be a positive integer greater than 0.",
    )
    sex: Literal["male", "female"] = Field(
        ...,
        description="Biological sex, either 'male' or 'female'.",
    )
    fitness_level: Literal["beginner", "intermediate", "advanced"] = Field(
        ...,
        description="Fitness experience level.",
    )
    goal: Literal["bulking", "maintenance", "cutting"] = Field(
        ...,
        description="Primary goal: bulking (+12%), maintenance (0%), or cutting (-20%).",
    )
    meal_frequency: int = Field(
        ...,
        ge=3,
        le=6,
        description="Daily meal frequency. Allowed range: 3 to 6.",
    )
    training_days: int = Field(
        ...,
        ge=2,
        le=6,
        description="Resistance training days per week (Gym: 2 to 5, Home: 2 to 6).",
    )
    training_location: Literal["gym", "home"] = Field(
        default="gym",
        description="Training environment: 'gym' (2-5 days) or 'home' (2-6 days).",
    )

    @model_validator(mode="after")
    def validate_training_days_for_location(self) -> "UserAssessmentInput":
        if self.training_location == "gym" and not (2 <= self.training_days <= 5):
            raise ValueError(
                f"Gym training supports 2 to 5 training days per week; got {self.training_days}."
            )
        if self.training_location == "home" and not (2 <= self.training_days <= 6):
            raise ValueError(
                f"Home training supports 2 to 6 training days per week; got {self.training_days}."
            )
        return self


class AssessmentResult(BaseModel):
    """Calculated biometric, energy expenditure, and macronutrient profile."""

    model_config = ConfigDict(extra="forbid")

    bmi: float = Field(..., description="Body Mass Index rounded to 2 decimal places.")
    bmi_category: Literal["Underweight", "Normal", "Overweight", "Obese"] = Field(
        ..., description="Standard BMI category."
    )
    bmr_kcal: float = Field(
        ..., description="Basal Metabolic Rate in kcal/day via Mifflin-St Jeor formula."
    )
    tdee_kcal: float = Field(
        ..., description="Total Daily Energy Expenditure in kcal/day."
    )
    activity_multiplier: float = Field(
        ..., description="Activity multiplier derived from weekly training days."
    )
    goal: Literal["bulking", "maintenance", "cutting"] = Field(
        ..., description="Selected fitness goal."
    )
    target_calories: float = Field(
        ..., description="Target calorie intake adjusted for fitness goal in kcal/day."
    )
    protein_g: float = Field(
        ..., description="Target daily protein intake in grams."
    )
    protein_calories: float = Field(
        ..., description="Daily calories allocated to protein (4 kcal/g)."
    )
    fat_g: float = Field(
        ..., description="Target daily fat intake in grams."
    )
    fat_calories: float = Field(
        ..., description="Daily calories allocated to fat (25% of target calories, 9 kcal/g)."
    )
    carbs_g: float = Field(
        ..., description="Target daily carbohydrate intake in grams."
    )
    carbs_calories: float = Field(
        ..., description="Daily calories allocated to carbohydrates (remaining calories, 4 kcal/g)."
    )
    fitness_level: Optional[Literal["beginner", "intermediate", "advanced"]] = Field(
        default=None, description="Fitness experience level from user input."
    )
    training_days: Optional[int] = Field(
        default=None, description="Resistance training days per week from user input."
    )
    training_location: Literal["gym", "home"] = Field(
        default="gym", description="Training location ('gym' or 'home')."
    )


class NutritionInput(BaseModel):
    """Input model for personalized daily nutrition planning."""

    model_config = ConfigDict(extra="forbid")

    meal_frequency: int = Field(
        ...,
        ge=3,
        le=6,
        description="Daily meal frequency (allowed range: 3 to 6).",
    )
    minimum_budget: float = Field(
        ...,
        ge=0,
        description="Minimum daily budget in EGP.",
    )
    maximum_budget: float = Field(
        ...,
        ge=0,
        description="Maximum daily budget in EGP.",
    )
    currency: str = Field(
        default="EGP",
        description="Currency code for budgeting. Defaults to EGP.",
    )

    @field_validator("maximum_budget")
    @classmethod
    def validate_budget_range(cls, v: float, info) -> float:
        if "minimum_budget" in info.data and v < info.data["minimum_budget"]:
            raise ValueError(
                f"maximum_budget ({v}) cannot be less than minimum_budget ({info.data['minimum_budget']})."
            )
        return v


class FoodItem(BaseModel):
    """Internal model representing an authentic food item from the database."""

    model_config = ConfigDict(extra="ignore")

    id: int
    arabic_name: str
    english_name: str
    category: str
    arabic_category: str
    food_group: str
    serving: str
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    healthy_fat_g: float = 0.0
    fiber_g: float = 0.0
    protein_pct_kcal: float = 0.0
    carbs_pct_kcal: float = 0.0
    diet_tag: str = ""
    price: float = 0.0
    canonical_id: str = ""


class FoodPlanItem(BaseModel):
    """A food item portion allocated to a specific meal."""

    model_config = ConfigDict(extra="forbid")

    food_id: int
    food_name: str
    food_name_arabic: str = ""
    canonical_id: str = ""
    quantity: float
    serving_unit: str
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    cost: float
    serving_weight_g: Optional[float] = None
    replace_available: bool = True
    cost_available: bool = False


class MealPlan(BaseModel):
    """A single scheduled meal within the daily plan."""

    model_config = ConfigDict(extra="forbid")

    meal_name: str
    foods: list[FoodPlanItem]
    meal_calories: float
    meal_protein_g: float
    meal_carbs_g: float
    meal_fat_g: float
    meal_cost: float


class NutritionPlan(BaseModel):
    """Complete personalized daily nutrition recommendation plan."""

    model_config = ConfigDict(extra="forbid")

    meal_frequency: int
    goal: Literal["bulking", "maintenance", "cutting"]
    target_calories: float
    target_protein_g: float
    target_carbs_g: float
    target_fat_g: float

    actual_calories: float
    actual_protein_g: float
    actual_carbs_g: float
    actual_fat_g: float

    minimum_budget: float
    maximum_budget: float
    actual_daily_cost: float
    budget_feasible: bool

    calorie_deviation_percent: float
    protein_deviation_percent: float
    carbs_deviation_percent: float
    fat_deviation_percent: float

    meals: list[MealPlan]
    warnings: list[str] = Field(default_factory=list)
    repetition_metadata: list[dict[str, Any]] = Field(default_factory=list)
    diversity_score: Optional[float] = None


class WarmupExercise(BaseModel):
    """Structured warm-up movement loaded directly from warmup dataset."""

    model_config = ConfigDict(extra="ignore")

    id: int
    name: str
    name_ar: str = ""
    body_region: str = ""
    phase: str
    target_area: str
    sets_reps_duration: str
    level: str
    importance_focus: str = ""


class FallbackExercise(BaseModel):
    """Structured dumbbell or alternative replacement for machine exercises."""

    model_config = ConfigDict(extra="ignore")

    exercise_id: int
    exercise_name: str
    exercise_name_ar: str = ""
    equipment: str
    primary_muscles: str
    sub_focus: str = ""
    body_region: str = ""
    notes: str = ""


class WorkoutExercise(BaseModel):
    """Personalized exercise selection allocated to a workout session."""

    model_config = ConfigDict(extra="ignore")

    exercise_id: int
    exercise_name: str
    exercise_name_ar: str = ""
    category: str = ""
    equipment: str
    primary_muscles: str
    secondary_muscles: str = ""
    sub_focus: str = ""
    body_region: str = ""
    sets: str
    reps: str
    rest_seconds: str
    exercise_role: Literal["compound", "isolation"]
    fallback_exercise: Optional[FallbackExercise] = None
    beginner_safety_warning: Optional[str] = None
    target_area: str = ""
    exercise_type: str = ""
    alternative_exercise_id: Optional[int] = None
    default_sets: Optional[int] = None
    default_reps: Optional[str] = None
    rest_seconds_num: Optional[int] = None
    video_url: Optional[str] = None
    notes: str = ""
    is_anchor: bool = False
    angle_focus: Optional[str] = None


class WorkoutDay(BaseModel):
    """A scheduled daily workout session within the weekly routine."""

    model_config = ConfigDict(extra="ignore")

    day_number: int
    day_name: str
    split_type: str
    target_muscles: list[str]
    warmup: list[WarmupExercise]
    exercises: list[WorkoutExercise]


class WorkoutPlan(BaseModel):
    """Complete personalized weekly workout recommendation plan."""

    model_config = ConfigDict(extra="ignore")

    training_days: int
    fitness_level: Literal["beginner", "intermediate", "advanced"]
    goal: Literal["bulking", "maintenance", "cutting"]
    split_type: str
    days: list[WorkoutDay]
    muscle_coverage: dict[str, int] = Field(default_factory=dict)
    weekly_frequency_per_muscle: str = ""
    warnings: list[str] = Field(default_factory=list)
    weekly_coverage: dict[str, list[str]] = Field(default_factory=dict)
    target_area_coverage: dict[str, list[str]] = Field(default_factory=dict)
    diversity_score: Optional[float] = None
    target_area_coverage_score: Optional[float] = None
    weekly_target_area_count: Optional[int] = None
    repeated_target_area_count: Optional[int] = None
    muscle_group_balance_score: Optional[float] = None
    target_area_diversity_score: Optional[float] = None
    workout_structure: str = "standard"
    training_location: Literal["gym", "home"] = "gym"


class WorkoutFeedbackInput(BaseModel):
    """User workout feedback input model representing a single exercise session performance."""

    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(..., min_length=1, description="Unique user identifier.")
    exercise_id: int = Field(..., ge=1, description="Database exercise ID.")
    body_region: Literal["upper", "lower", "Upper", "Lower"] = Field(
        ..., description="Body region to eliminate overlapping exercise ID collisions ('upper' or 'lower')."
    )
    weight_lifted: float = Field(..., ge=0.0, description="Working weight lifted in kg. Must be >= 0.")
    reps_done: int = Field(..., gt=0, description="Reps completed per set. Must be > 0.")
    sets_done: int = Field(..., gt=0, description="Sets completed. Must be > 0.")
    rpe: float = Field(
        ...,
        ge=1.0,
        le=10.0,
        description="Rating of Perceived Exertion (RPE) on Borg CR10 scale (1.0 to 10.0).",
    )
    difficulty: Literal["too_easy", "optimal", "hard", "failed"] = Field(
        ..., description="Subjective perceived workout difficulty."
    )
    pain_discomfort: bool = Field(
        ..., description="Whether pain or joint/muscle discomfort was experienced."
    )
    liked_exercise: bool = Field(
        ..., description="Whether user enjoys performing this exercise."
    )
    completed: bool = Field(
        ..., description="Whether user completed the prescribed sets and reps."
    )

    @field_validator("body_region", mode="before")
    @classmethod
    def normalize_body_region(cls, v: Any) -> str:
        if isinstance(v, str):
            v_clean = v.strip().lower()
            if v_clean in ("upper", "lower"):
                return v_clean
        return v

    @field_validator("exercise_id", mode="before")
    @classmethod
    def parse_exercise_id(cls, v: Any) -> int:
        try:
            val = int(v)
            if val < 1:
                raise ValueError("exercise_id must be a positive integer greater than 0.")
            return val
        except (ValueError, TypeError) as err:
            raise ValueError(f"Invalid exercise_id: {v}. Must be an integer >= 1.") from err


class WorkoutFeedbackRecord(BaseModel):
    """Immutable persistent record of submitted workout feedback."""

    model_config = ConfigDict(extra="ignore")

    record_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    user_id: str
    exercise_id: int
    body_region: Literal["upper", "lower"]
    exercise_name: str = ""
    weight_lifted: float
    reps_done: int
    sets_done: int
    rpe: float
    difficulty: Literal["too_easy", "optimal", "hard", "failed"]
    pain_discomfort: bool
    liked_exercise: bool
    completed: bool


class ExercisePreferenceState(BaseModel):
    """Adaptive learning profile state for a specific exercise and user."""

    model_config = ConfigDict(extra="ignore")

    exercise_key: str
    exercise_id: int
    body_region: Literal["upper", "lower"]
    exercise_name: str
    equipment: str = ""
    category: str = ""
    primary_muscles: str = ""
    sub_focus: str = ""
    exercise_role: str = ""

    preference_score: float = 0.0
    safety_status: Literal["SAFE", "CAUTION", "BLOCKED"] = "SAFE"
    discomfort_count: int = 0
    last_discomfort_date: Optional[datetime] = None

    attempt_count: int = 0
    completed_count: int = 0
    completion_rate: float = 1.0

    rpe_history: list[float] = Field(default_factory=list)
    average_rpe: float = 0.0
    last_rpe: float = 0.0

    weight_history: list[float] = Field(default_factory=list)
    average_weight: float = 0.0
    average_reps: float = 0.0
    average_sets: float = 0.0

    difficulty_counts: dict[str, int] = Field(
        default_factory=lambda: {"too_easy": 0, "optimal": 0, "hard": 0, "failed": 0}
    )
    like_count: int = 0
    dislike_count: int = 0


class UserPreferenceProfile(BaseModel):
    """User-level adaptive memory profile tracking learned preferences and constraints."""

    model_config = ConfigDict(extra="ignore")

    user_id: str
    exercise_preferences: dict[str, ExercisePreferenceState] = Field(default_factory=dict)
    preferred_equipment: dict[str, float] = Field(
        default_factory=lambda: {"Dumbbell": 0.0, "Machine": 0.0}
    )
    exercise_substitution_history: dict[str, str] = Field(default_factory=dict)
    last_updated: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class WorkoutFeedbackResponse(BaseModel):
    """Response model summarizing the outcome of a workout feedback submission."""

    model_config = ConfigDict(extra="ignore")

    user_id: str
    exercise: str
    exercise_id: int
    body_region: str
    feedback_recorded: bool = True
    preference_score: float
    safety_status: Literal["SAFE", "CAUTION", "BLOCKED"]
    completion_rate: float
    adaptive_action: Literal["KEEP", "PROMOTE", "DISCOURAGE", "BLOCK", "SUBSTITUTE"]
    reason: Optional[str] = None


class AdaptedWorkoutPlan(WorkoutPlan):
    """Weekly workout recommendation plan modified by user feedback and adaptive preferences."""

    substitutions_made: list[dict[str, str]] = Field(default_factory=list)
    adaptive_notes: list[str] = Field(default_factory=list)


class AdaptWorkoutRequest(BaseModel):
    """Request payload to adapt an existing workout plan with learned user preferences."""

    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(..., min_length=1, description="Unique user identifier.")
    workout_plan: WorkoutPlan


# ============================================================================
# Phase 5: Machine Learning Progression Schemas
# ============================================================================

ProgressionAction = Literal["INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD"]


class MLProgressionInput(BaseModel):
    """Input payload for ML progression prediction for an individual exercise session."""

    model_config = ConfigDict(extra="ignore")

    # User features
    user_id: Optional[str] = Field(default="USER_ANON", description="User identifier (excluded from ML features).")
    age: int = Field(..., ge=18, le=55, description="Age between 18 and 55.")
    sex: Literal["male", "female"] = Field(..., description="Biological sex.")
    fitness_level: Literal["beginner", "intermediate", "advanced"] = Field(
        ..., description="Fitness experience level."
    )
    training_days: int = Field(..., ge=2, le=5, description="Training days per week (2-5).")
    goal: Literal["bulking", "maintenance", "cutting"] = Field(..., description="Primary fitness goal.")
    BMI: float = Field(..., gt=0, le=60, description="Body Mass Index.")

    # Exercise features
    exercise_id: int = Field(..., gt=0, description="Authentic exercise ID from catalog.")
    body_region: Literal["upper", "lower"] = Field(..., description="Exercise catalog region.")
    muscle_group: str = Field(..., min_length=1, description="Target muscle group.")
    equipment: str = Field(..., min_length=1, description="Equipment type.")
    exercise_type: str = Field(..., min_length=1, description="Exercise category/movement type.")
    is_compound: int = Field(..., ge=0, le=1, description="1 if compound, 0 if isolation.")
    is_isolation: int = Field(..., ge=0, le=1, description="1 if isolation, 0 if compound.")

    # Current performance
    weight_kg: float = Field(..., gt=0, description="Weight lifted in kilograms.")
    reps_completed: int = Field(..., gt=0, description="Repetitions completed.")
    target_reps: int = Field(..., gt=0, description="Prescribed target repetitions.")
    sets_completed: int = Field(..., gt=0, description="Sets completed.")
    target_sets: int = Field(..., gt=0, description="Prescribed target sets.")
    rpe: float = Field(..., ge=1.0, le=10.0, description="Rate of Perceived Exertion (1.0 to 10.0).")
    difficulty: Literal["too_easy", "optimal", "hard", "failed"] = Field(
        ..., description="Perceived difficulty tier."
    )
    completed: bool = Field(..., description="Whether the exercise session was completed.")
    liked: bool = Field(default=True, description="Whether the user liked the exercise.")
    pain: bool = Field(default=False, description="Whether pain was experienced (triggers safety override).")
    discomfort: bool = Field(default=False, description="Whether discomfort was experienced.")

    # Historical performance (optional, defaults provided if missing)
    previous_weight_kg: Optional[float] = Field(default=None, description="Prior session weight in kg.")
    previous_reps: Optional[int] = Field(default=None, description="Prior session repetitions.")
    previous_rpe: Optional[float] = Field(default=None, description="Prior session RPE.")
    previous_volume: Optional[float] = Field(default=None, description="Prior session total volume.")
    rolling_4_week_volume: Optional[float] = Field(default=None, description="4-week rolling volume sum.")
    rolling_avg_rpe: Optional[float] = Field(default=None, description="Rolling average RPE.")
    rolling_avg_weight: Optional[float] = Field(default=None, description="Rolling average weight in kg.")
    rolling_avg_reps: Optional[float] = Field(default=None, description="Rolling average repetitions.")
    completion_rate: Optional[float] = Field(default=None, ge=0.0, le=1.0, description="Historical completion rate.")
    consecutive_successes: Optional[int] = Field(default=None, ge=0, description="Consecutive successful sessions.")
    consecutive_failures: Optional[int] = Field(default=None, ge=0, description="Consecutive failed sessions.")

    # Preference features (optional, defaults provided if missing)
    preference_score: Optional[float] = Field(default=None, ge=-100.0, le=100.0, description="Learned preference score.")
    equipment_preference_score: Optional[float] = Field(default=None, description="Equipment preference score.")
    exercise_like_count: Optional[int] = Field(default=None, ge=0, description="Exercise like count.")
    exercise_dislike_count: Optional[int] = Field(default=None, ge=0, description="Exercise dislike count.")

    # Calculated features (optional, automatically calculated if omitted)
    estimated_1rm: Optional[float] = Field(default=None, description="Epley estimated 1RM.")
    previous_estimated_1rm: Optional[float] = Field(default=None, description="Previous Epley estimated 1RM.")
    volume: Optional[float] = Field(default=None, description="Current total volume in kg.")
    volume_change_percent: Optional[float] = Field(default=None, description="Volume percentage delta.")
    weight_change_percent: Optional[float] = Field(default=None, description="Weight percentage delta.")
    reps_change_percent: Optional[float] = Field(default=None, description="Reps percentage delta.")
    fatigue_score: Optional[float] = Field(default=None, ge=0.0, le=10.0, description="Estimated fatigue score (0-10).")

    # Safety constraint flag
    is_blocked: Optional[bool] = Field(
        default=False,
        description="Whether this exercise is currently blocked by Phase 4 safety rules."
    )


class ProgressionPrediction(BaseModel):
    """Output schema for progression recommendation predictions."""

    model_config = ConfigDict(extra="ignore")

    action: ProgressionAction = Field(..., description="Recommended progression action.")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score from predict_proba().")
    probabilities: dict[str, float] = Field(
        ..., description="Predicted class probability distribution across all 4 classes."
    )
    model_version: str = Field(..., description="Version of the model or fallback rule used.")
    safety_override: bool = Field(..., description="True if Phase 4 safety rules overrode ML prediction.")
    explanation: str = Field(..., description="Clinical and physiological justification for recommendation.")


class MLTrainingResponse(BaseModel):
    """Response returned upon training or retraining the progression model."""

    model_config = ConfigDict(extra="ignore")

    status: str
    dataset_size: int
    users: int
    train_users: int
    test_users: int
    metrics: dict[str, Any]
    baseline_metrics: dict[str, Any]
    model_path: str


class MLModelStatusResponse(BaseModel):
    """Response reporting current ML model availability, metadata, and status."""

    model_config = ConfigDict(extra="ignore")

    model_available: bool
    model_version: Optional[str] = None
    trained_at: Optional[str] = None
    dataset_size: Optional[int] = None
    feature_count: Optional[int] = None
    classes: list[str] = Field(default_factory=list)
    metrics: Optional[dict[str, Any]] = None


class MLMetricsResponse(BaseModel):
    """Response detailing test evaluation metrics, confusion matrix, and class performance."""

    model_config = ConfigDict(extra="ignore")

    accuracy: float
    precision: float
    recall: float
    f1: float
    confusion_matrix: list[list[int]]
    baseline_metrics: dict[str, Any]
    per_class_metrics: dict[str, Any]
    cross_validation: Optional[dict[str, Any]] = None


class FeatureImportanceItem(BaseModel):
    """Individual feature importance score entry."""

    model_config = ConfigDict(extra="ignore")

    feature: str
    importance: float


class FeatureImportanceResponse(BaseModel):
    """Response ranking features by Gini importance."""

    model_config = ConfigDict(extra="ignore")

    total_features: int
    features: list[FeatureImportanceItem]


# ============================================================================
# Phase 6: Recommendation System Integration Schemas
# ============================================================================


class RecommendationRequest(BaseModel):
    """Unified user request model for end-to-end fitness and nutrition recommendation."""

    model_config = ConfigDict(extra="ignore")

    user_id: str = Field(default="demo_user", min_length=1, description="Unique user identifier.")
    height: float = Field(
        ...,
        gt=0,
        le=300,
        description="Height in centimeters (allowed range: 1 to 300).",
    )
    weight: float = Field(
        ...,
        gt=0,
        le=500,
        description="Body weight in kilograms (allowed range: 1 to 500).",
    )
    sex: Literal["male", "female"] = Field(
        ...,
        description="Biological sex ('male' or 'female').",
    )
    age: int = Field(
        ...,
        gt=0,
        le=120,
        description="Age in years (allowed range: 1 to 120).",
    )
    fitness_level: Literal["beginner", "intermediate", "advanced"] = Field(
        ...,
        description="Fitness experience level.",
    )
    goal: Literal["bulking", "maintenance", "cutting"] = Field(
        ...,
        description="Primary fitness goal ('bulking', 'maintenance', or 'cutting').",
    )
    meals_per_day: int = Field(
        default=4,
        ge=3,
        le=6,
        description="Daily meal frequency (allowed range: 3 to 6).",
    )
    training_days: int = Field(
        ...,
        ge=2,
        le=6,
        description="Resistance training days per week (Gym: 2 to 5, Home: 2 to 6).",
    )
    training_location: Literal["gym", "home"] = Field(
        default="gym",
        description="Training location: 'gym' (2-5 days) or 'home' (2-6 days).",
    )
    minimum_budget: float = Field(
        default=0.0,
        ge=0.0,
        description="Minimum daily nutrition budget in EGP.",
    )
    maximum_budget: float = Field(
        default=200.0,
        ge=0.0,
        description="Maximum daily nutrition budget in EGP.",
    )
    currency: str = Field(
        default="EGP",
        description="Currency code for budgeting. Defaults to EGP.",
    )
    feedback_history: Optional[list[WorkoutFeedbackInput]] = Field(
        default=None,
        description="Optional workout feedback records to record or evaluate.",
    )
    progression_input: Optional[MLProgressionInput] = Field(
        default=None,
        description="Optional exercise session performance to evaluate for ML progression.",
    )
    workout_structure: Literal["standard", "anchored_7_8"] = Field(
        default="standard",
        description="Workout structure mode: 'standard' (6-7 exercises) or 'anchored_7_8' (7-8 exercises with anchored foundational movements, dual-angle major muscle targeting, and lower back integration).",
    )

    @model_validator(mode="before")
    @classmethod
    def handle_aliases(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # Support height_cm as alias for height
            if "height" not in data and "height_cm" in data:
                data["height"] = data["height_cm"]
            # Support weight_kg as alias for weight
            if "weight" not in data and "weight_kg" in data:
                data["weight"] = data["weight_kg"]
            # Support meal_frequency as alias for meals_per_day
            if "meals_per_day" not in data and "meal_frequency" in data:
                data["meals_per_day"] = data["meal_frequency"]
            # Support distribution_mode as alias for workout_structure
            if "workout_structure" not in data and "distribution_mode" in data:
                data["workout_structure"] = data["distribution_mode"]
            # Support location alias for training_location
            if "training_location" not in data and "location" in data:
                data["training_location"] = data["location"]
        return data

    @model_validator(mode="after")
    def validate_training_days_for_location(self) -> "RecommendationRequest":
        if self.training_location == "gym" and not (2 <= self.training_days <= 5):
            raise ValueError(
                f"Gym training supports 2 to 5 training days per week; got {self.training_days}."
            )
        if self.training_location == "home" and not (2 <= self.training_days <= 6):
            raise ValueError(
                f"Home training supports 2 to 6 training days per week; got {self.training_days}."
            )
        return self

    @field_validator("maximum_budget")
    @classmethod
    def validate_budget_range(cls, v: float, info) -> float:
        if "minimum_budget" in info.data and v < info.data["minimum_budget"]:
            raise ValueError(
                f"maximum_budget ({v}) cannot be less than minimum_budget ({info.data['minimum_budget']})."
            )
        return v


class AdaptationSummary(BaseModel):
    """Structured summary of Phase 4 preference adaptation and safety blocks applied."""

    model_config = ConfigDict(extra="ignore")

    user_id: str
    adapted: bool = False
    substitutions_made: list[dict[str, str]] = Field(default_factory=list)
    adaptive_notes: list[str] = Field(default_factory=list)
    blocked_exercises: list[str] = Field(default_factory=list)
    discouraged_exercises: list[str] = Field(default_factory=list)
    preferred_equipment: dict[str, float] = Field(default_factory=dict)


class RecommendationMetadata(BaseModel):
    """System and trace metadata describing pipeline execution."""

    model_config = ConfigDict(extra="ignore")

    pipeline: list[str] = Field(
        default_factory=lambda: [
            "assessment",
            "nutrition",
            "workout",
            "adaptation",
            "progression",
        ]
    )
    phase_versions: dict[str, str] = Field(
        default_factory=lambda: {
            "phase_1": "1.0.0 (Biometrics & Energy Expenditure)",
            "phase_2": "2.0.0 (Egyptian Food Nutrition Planning)",
            "phase_3": "3.0.0 (Adaptive Resistance Workout)",
            "phase_4": "4.0.0 (Adaptive Feedback & Preferences)",
            "phase_5": "5.0.0 (Supervised ML Progression)",
            "phase_6": "6.0.0 (End-to-End Orchestration)",
        }
    )
    model_used: bool = True
    model_type: str = "Random Forest Classifier"
    fallback_used: bool = False
    safety_override: bool = False
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RecommendationResponse(BaseModel):
    """Unified response containing complete integrated recommendations across all phases."""

    model_config = ConfigDict(extra="ignore")

    assessment: AssessmentResult
    nutrition: NutritionPlan
    workout: AdaptedWorkoutPlan
    adaptation: AdaptationSummary
    progression: ProgressionPrediction
    warnings: list[str] = Field(default_factory=list)
    metadata: RecommendationMetadata


# ============================================================================
# Phase 9: Smart Food Replacement Schemas
# ============================================================================


class OriginalFoodSummary(BaseModel):
    """Authoritative baseline information for the food item being replaced."""

    model_config = ConfigDict(extra="ignore")

    food_id: int
    name: str
    name_arabic: str = ""
    category: str = ""
    food_group: str = ""
    quantity_g: float
    serving_quantity: float = 1.0
    serving_unit: str = "serving"
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    cost: float = 0.0


class TargetNutritionSummary(BaseModel):
    """Target nutritional contribution to match during candidate search."""

    model_config = ConfigDict(extra="ignore")

    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float


class FoodReplacementCandidate(BaseModel):
    """Nutritionally compatible alternative food candidate from authoritative database."""

    model_config = ConfigDict(extra="ignore")

    food_id: int
    name: str
    name_arabic: str = ""
    category: str = ""
    food_group: str = ""
    quantity_g: float
    serving_quantity: float
    serving_unit: str
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    cost: float = 0.0
    price_available: bool = False
    budget_impact: str = "Price information unavailable for this food."
    calorie_deviation_percent: float
    protein_deviation_percent: float
    carbs_deviation_percent: float
    fat_deviation_percent: float
    similarity_score: float = Field(..., ge=0.0, le=1.0)
    nutrition_distance: float = 0.0


class FoodReplacementRequest(BaseModel):
    """Request payload to query smart food replacement candidates."""

    model_config = ConfigDict(extra="ignore")

    user_id: str = Field(default="demo_user", min_length=1, description="Unique user identifier.")
    food_id: int = Field(..., ge=1, description="Database food ID of the original food to replace.")
    quantity_g: Optional[float] = Field(default=None, gt=0, description="Quantity in grams of the original food.")
    quantity: Optional[float] = Field(default=None, gt=0, description="Serving multiplier / quantity if grams not specified.")
    meal_name: Optional[str] = Field(default=None, description="Name of the meal (e.g. Breakfast, Lunch, Dinner, Snack).")
    current_meal_foods: list[int] = Field(default_factory=list, description="IDs of other foods already present in this meal.")
    daily_foods_used: list[int] = Field(default_factory=list, description="IDs of foods used across the day.")
    maximum_budget: Optional[float] = Field(default=None, ge=0, description="Optional maximum daily budget in EGP.")
    limit: int = Field(default=5, ge=1, le=20, description="Number of top replacement candidates to return (default 5).")


class FoodReplacementResponse(BaseModel):
    """Response containing original food context, target nutrition, and ranked alternatives."""

    model_config = ConfigDict(extra="ignore")

    original_food: OriginalFoodSummary
    target_nutrition: TargetNutritionSummary
    alternatives: list[FoodReplacementCandidate] = Field(default_factory=list)


# Type aliases for API specification compatibility
ReplaceFoodRequest = FoodReplacementRequest
ReplaceFoodResponse = FoodReplacementResponse


class ApplyReplacementRequest(BaseModel):
    """Request payload to apply a food replacement into an existing meal plan."""

    model_config = ConfigDict(extra="ignore")

    nutrition_plan: NutritionPlan
    meal_name: str
    original_food_id: int = Field(..., ge=1, description="ID of original food to remove.")
    replacement_food_id: int = Field(..., ge=1, description="ID of candidate food to insert.")
    replacement_quantity: Optional[float] = Field(default=None, gt=0, description="Serving multiplier.")
    replacement_quantity_g: Optional[float] = Field(default=None, gt=0, description="Grams portion.")


class ApplyReplacementResponse(BaseModel):
    """Response containing updated nutrition plan after applying replacement."""

    model_config = ConfigDict(extra="ignore")

    success: bool = True
    updated_plan: NutritionPlan
    message: str = "Food replacement applied successfully."


# ============================================================================
# Phase 10: Intra-Workout Set Auto-Regulation & Live Progression Schemas
# ============================================================================


class SetPerformanceInput(BaseModel):
    """Input payload representing live performance and strain feedback for a completed set."""

    model_config = ConfigDict(extra="ignore")

    user_id: str = Field(default="demo_user", min_length=1, description="Unique user identifier.")
    exercise_id: int = Field(..., ge=1, description="Database exercise ID.")
    exercise_name: str = Field(default="", description="Name of the exercise.")
    body_region: Literal["upper", "lower", "Upper", "Lower"] = Field(
        default="upper", description="Exercise region ('upper' or 'lower')."
    )
    current_set: int = Field(..., ge=1, le=10, description="The set number just completed (e.g., 1, 2, 3).")
    total_sets: int = Field(default=3, ge=1, le=10, description="Total prescribed sets for this exercise (e.g., 3).")
    weight_lifted_kg: float = Field(..., ge=0.0, description="Actual working weight lifted in kilograms (e.g., 12.0).")
    reps_completed: int = Field(..., ge=1, le=100, description="Actual repetitions completed in this set (e.g., 15).")
    target_reps: Optional[int] = Field(default=12, ge=1, le=100, description="Prescribed target repetitions.")
    felt_strain_last_two_reps: bool = Field(
        ...,
        description=(
            "Client feedback: Did you feel any strain or struggle during the last two repetitions? "
            "False = No strain (too easy, high reserve capacity / RIR >= 3). "
            "True = Felt strain (optimal challenge / RIR 1-2)."
        ),
    )
    reached_failure: bool = Field(
        default=False,
        description="Whether the client reached complete technical/muscular failure on this set (RIR = 0).",
    )
    equipment: Optional[str] = Field(
        default="dumbbell",
        description="Equipment type (e.g., 'dumbbell', 'barbell', 'machine', 'cable'). Dictates micro-loading increments.",
    )
    exercise_role: Optional[Literal["compound", "isolation"]] = Field(
        default="compound",
        description="Biomechanical role: compound (multi-joint) or isolation (single-joint).",
    )

    @field_validator("body_region", mode="before")
    @classmethod
    def normalize_region(cls, v: Any) -> str:
        if isinstance(v, str):
            v_clean = v.strip().lower()
            if v_clean in ("upper", "lower"):
                return v_clean
        return "upper"


class NextSetRecommendation(BaseModel):
    """Output recommendation for the subsequent set, dynamically calibrated for progressive overload toward final-set failure."""

    model_config = ConfigDict(extra="ignore")

    current_set: int = Field(..., description="Set number just evaluated.")
    total_sets: int = Field(..., description="Total target sets.")
    next_set_number: Optional[int] = Field(
        default=None, description="Set number to perform next (None if exercise session is complete)."
    )
    is_final_set: bool = Field(..., description="Whether the next set is the final set of the exercise.")
    exercise_completed: bool = Field(..., description="True if all prescribed sets for this exercise have been completed.")
    recommended_weight_kg: float = Field(..., description="Target load in kilograms for the next set.")
    weight_change_kg: float = Field(..., description="Weight delta relative to the set just completed (+/- kg).")
    recommended_reps: int = Field(..., description="Target repetitions for the next set.")
    recommended_rep_range: str = Field(..., description="Display rep bracket (e.g. '10-12 reps' or 'AMRAP to failure').")
    target_rir: int = Field(..., ge=0, le=5, description="Target Reps in Reserve for the next set (0 = failure).")
    target_intensity_label: str = Field(
        ..., description="Descriptive stimulus tier (e.g. 'Calibration Set', 'Potentiation Set', 'Muscle Failure Target')."
    )
    adjusted_due_to_low_strain: bool = Field(
        ..., description="True if load was elevated because user reported NO strain on the final 2 reps."
    )
    estimated_1rm_kg: float = Field(..., description="Epley estimated 1-Rep Max based on current performance.")
    coaching_cue: str = Field(..., description="Direct coaching instruction for the client during the next set.")
    explanation: str = Field(..., description="Biomechanical explanation of how this recommendation was derived.")


# ============================================================================
# Phase 11: Conversational Fitness & Nutrition Chatbot Schemas
# ============================================================================


class ChatMessageRequest(BaseModel):
    """Payload for conversational interaction with the gym & nutrition assistant."""

    model_config = ConfigDict(extra="ignore")

    message: str = Field(..., min_length=1, description="User's natural language input.")
    session_id: Optional[str] = Field(
        default=None, description="Optional conversational session UUID for multi-turn context."
    )


class ChatMessageResponse(BaseModel):
    """Response payload returned by the conversational fitness assistant."""

    model_config = ConfigDict(extra="ignore")

    session_id: str = Field(..., description="Conversational session UUID.")
    response: str = Field(..., description="Assistant's formatted response in Arabic.")
    engine_used: str = Field(..., description="Identifier of the internal agent or model engine used.")
    extracted_state: Dict[str, Any] = Field(
        default_factory=dict, description="Current accumulated user biometric and goal state."
    )
    data: Optional[Any] = Field(
        default=None, description="Optional structured data payload (calculations, exercises, foods)."
    )


class ChatHistoryMessage(BaseModel):
    role: str = Field(..., description="'user' or 'assistant'")
    content: str = Field(..., description="Message text content")


class ChatHistoryResponse(BaseModel):
    session_id: str = Field(...)
    messages: List[ChatHistoryMessage] = Field(default_factory=list)


class ChatbotStatusResponse(BaseModel):
    status: str = Field(...)
    groq_active: bool = Field(default=False)
    gemini_active: bool = Field(...)
    rag_knowledge_loaded: bool = Field(...)
    foods_count: int = Field(...)
    exercises_count: int = Field(...)
    splits_count: int = Field(...)
