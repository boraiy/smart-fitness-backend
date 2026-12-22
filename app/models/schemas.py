from typing import Any, Generic, List, Literal, Optional, TypeVar

from pydantic import BaseModel, Field, model_validator

T = TypeVar("T")


class StandardResponse(BaseModel, Generic[T]):
    """
    Standardized API response model for consistent JSON parsing on the frontend.
    """
    success: bool
    data: Optional[T] = None
    error: Optional[str] = None
    message: Optional[str] = None


class UserProfileOnboarding(BaseModel):
    """
    Schema for user onboarding data collection.
    """
    user_id: Optional[str] = Field(
        default=None,
        description="Authenticated Supabase profile UUID, when available.",
    )
    full_name: Optional[str] = Field(default=None, max_length=200)
    age: int = Field(..., ge=1, le=120, description="Age of the user")
    gender: str = Field(..., min_length=1, max_length=40, description="Gender of the user")
    weight_kg: float = Field(..., gt=0, le=500, description="Weight in kilograms")
    height_cm: float = Field(..., gt=0, le=300, description="Height in centimeters")
    activity_level: str = Field(
        ..., min_length=1, max_length=50,
        description="E.g., sedentary, lightly active, active, very active",
    )
    fitness_goal: str = Field(
        ..., min_length=1, max_length=100,
        description="E.g., lose weight, build muscle, maintenance",
    )
    medical_conditions: Optional[List[str]] = Field(
        default_factory=list, description="Any pre-existing medical conditions"
    )
    equipment_available: Optional[List[str]] = Field(
        default_factory=lambda: ["None"],
        description="Available fitness equipment",
    )
    training_location: Literal["gym", "home"] = Field(
        default="gym",
        description="Preferred training environment: 'gym' (2-5 days) or 'home' (2-6 days).",
    )
    training_days: int = Field(
        default=4,
        ge=2,
        le=6,
        description="Preferred weekly training days (Gym: 2-5, Home: 2-6).",
    )

    @model_validator(mode="after")
    def validate_training_days_for_location(self) -> "UserProfileOnboarding":
        if self.training_location == "gym" and not (2 <= self.training_days <= 5):
            raise ValueError(
                f"Gym training supports 2 to 5 training days per week; got {self.training_days}."
            )
        if self.training_location == "home" and not (2 <= self.training_days <= 6):
            raise ValueError(
                f"Home training supports 2 to 6 training days per week; got {self.training_days}."
            )
        return self


class PhysicalDataInput(BaseModel):
    """
    Schema for sending physical data to the recommendation engine.
    """
    weight_kg: float = Field(..., gt=0, le=500)
    height_cm: float = Field(..., gt=0, le=300)
    age: int = Field(..., ge=1, le=120)
    gender: str = Field(..., min_length=1, max_length=40)
    activity_level: str = Field(..., min_length=1, max_length=50)
    user_id: Optional[str] = None
    training_location: Optional[Literal["gym", "home"]] = None


class PlanResponse(BaseModel):
    """
    Schema for the generated workout and nutrition plan.
    """
    bmr: float
    tdee: float
    workout_plan: dict
    nutrition_plan: dict
    persistence: Optional[dict] = None


class ProfileUpdate(BaseModel):
    """Partial profile update (PUT/PATCH /auth/profile/me). All optional."""

    full_name: Optional[str] = Field(default=None, max_length=200)
    age: Optional[int] = Field(default=None, ge=1, le=120)
    gender: Optional[str] = Field(default=None, max_length=40)
    weight_kg: Optional[float] = Field(default=None, gt=0, le=500)
    height_cm: Optional[float] = Field(default=None, gt=0, le=300)
    activity_level: Optional[str] = Field(default=None, max_length=50)
    fitness_goal: Optional[str] = Field(default=None, max_length=100)
    goal: Optional[str] = Field(default=None, max_length=100)
    health_issues: Optional[str] = Field(default=None, max_length=2000)
    training_location: Optional[Literal["gym", "home"]] = None
    training_days: Optional[int] = Field(default=None, ge=2, le=6)
    onboarding_completed: Optional[bool] = None

    @model_validator(mode="after")
    def validate_days_for_location(self) -> "ProfileUpdate":
        if self.training_location == "gym" and self.training_days is not None \
                and not (2 <= self.training_days <= 5):
            raise ValueError("Gym training supports 2 to 5 training days per week.")
        return self


class WorkoutLog(BaseModel):
    """
    Schema for logging a completed workout.
    """
    workout_id: str = Field(
        default="BICEP_CURL",
        min_length=1,
        max_length=120,
        description="Workout or Exercise Name",
    )
    completed_sets: int = Field(
        default=3, ge=1, le=100, description="Number of sets completed"
    )
    completed_reps: int = Field(
        default=12, ge=1, le=5000, description="Number of reps completed"
    )
    notes: Optional[str] = Field(
        default="Manual log from Swagger UI | Form Score: 95%",
        max_length=2000,
        description="Optional notes or form evaluation",
    )
    user_id: Optional[str] = Field(default=None, description="Claimed owner; must match the access token when signed in.")
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
