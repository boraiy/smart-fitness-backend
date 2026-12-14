import logging
from typing import Optional

from fastapi import APIRouter, Body
from pydantic import BaseModel, Field

from app.core.database import is_supabase_configured
from app.models.schemas import StandardResponse, UserProfileOnboarding
from app.services.ai_engine import calculate_bmr, calculate_tdee
from app.services.persistence import fetch_profile, save_profile

logger = logging.getLogger("auth")
router = APIRouter()


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=6, max_length=200)
    full_name: Optional[str] = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=1, max_length=200)


@router.post("/signup", response_model=StandardResponse[dict])
async def signup(payload: Optional[SignupRequest] = Body(default=None)):
    """Create a Supabase Auth user.

    A client may also use the Supabase SDK directly.  This endpoint never
    returns a fabricated dummy user when no credentials are supplied.
    """
    if payload is None:
        return StandardResponse(
            success=False,
            message=(
                "Email and password are required. Clients can alternatively use "
                "Supabase Auth directly."
            ),
            error="missing_credentials",
        )
    if "@" not in payload.email or "." not in payload.email.split("@")[-1]:
        return StandardResponse(
            success=False, message="A valid email address is required.", error="invalid_email"
        )
    if not is_supabase_configured():
        return StandardResponse(
            success=False, message="Supabase is not configured.", error="not_configured"
        )

    try:
        from app.core.database import get_supabase_client

        response = get_supabase_client().auth.sign_up(
            {
                "email": payload.email,
                "password": payload.password,
                "options": {
                    "data": {"full_name": payload.full_name or payload.email.split("@")[0]}
                },
            }
        )
        user = getattr(response, "user", None)
        session = getattr(response, "session", None)
        return StandardResponse(
            success=True,
            message=(
                "Signup successful. Confirm the email if confirmation is enabled."
            ),
            data={
                "user_id": getattr(user, "id", None),
                "email": getattr(user, "email", payload.email),
                "access_token": getattr(session, "access_token", None),
                "refresh_token": getattr(session, "refresh_token", None),
            },
        )
    except Exception as error:
        logger.exception("Supabase signup failed")
        return StandardResponse(
            success=False, message="Signup failed.", error=str(error)
        )


@router.post("/login", response_model=StandardResponse[dict])
async def login(payload: LoginRequest):
    """Sign in an existing user with Supabase Auth email & password."""
    if not is_supabase_configured():
        return StandardResponse(
            success=False, message="Supabase is not configured.", error="not_configured"
        )

    try:
        from app.core.database import get_supabase_client

        response = get_supabase_client().auth.sign_in_with_password(
            {"email": payload.email, "password": payload.password}
        )
        user = getattr(response, "user", None)
        session = getattr(response, "session", None)
        user_id = getattr(user, "id", None)

        profile_res = fetch_profile(user_id) if user_id else {"found": False, "row": None}
        profile_row = profile_res.get("row") or {}
        user_meta = getattr(user, "user_metadata", None) or {}
        full_name = profile_row.get("full_name") or user_meta.get("full_name") or payload.email.split("@")[0]

        return StandardResponse(
            success=True,
            message="Login successful.",
            data={
                "user_id": user_id,
                "email": getattr(user, "email", payload.email),
                "full_name": full_name,
                "access_token": getattr(session, "access_token", None),
                "refresh_token": getattr(session, "refresh_token", None),
                "needs_onboarding": not bool(profile_res.get("found")),
            },
        )
    except Exception as error:
        logger.warning("Supabase login failed: %s", error)
        return StandardResponse(
            success=False,
            message="Invalid email or password.",
            error=str(error),
        )


@router.post("/onboarding", response_model=StandardResponse[dict])
async def complete_onboarding(profile: UserProfileOnboarding):
    """Persist onboarding metrics and goals to the profiles table."""
    if not is_supabase_configured():
        return StandardResponse(
            success=False, message="Supabase is not configured.", error="not_configured"
        )

    try:
        height_m = profile.height_cm / 100.0
        bmi = profile.weight_kg / (height_m * height_m)
        bmr = calculate_bmr(
            profile.weight_kg, profile.height_cm, profile.age, profile.gender
        )
        tdee = calculate_tdee(bmr, profile.activity_level)
        health_issues = ", ".join(profile.medical_conditions or [])

        saved = save_profile(
            profile_id=profile.user_id,
            full_name=profile.full_name or "",
            age=profile.age,
            weight_kg=profile.weight_kg,
            height_cm=profile.height_cm,
            activity_level=profile.activity_level,
            goal=profile.fitness_goal,
            health_issues=health_issues,
            bmr=bmr,
            bmi=bmi,
            daily_calories=tdee,
            training_location=profile.training_location,
            training_days=profile.training_days,
        )

        data = {
            **profile.model_dump(),
            "profile_id": saved.get("id"),
            "bmr": round(bmr, 2),
            "tdee": round(tdee, 2),
            "bmi": round(bmi, 2),
            "persisted": bool(saved.get("saved")),
        }
        if not saved.get("saved"):
            return StandardResponse(
                success=False,
                message="Onboarding data could not be saved to Supabase.",
                error=saved.get("warning"),
                data=data,
            )

        return StandardResponse(
            success=True,
            message="Onboarding complete and saved to Supabase.",
            data=data,
        )
    except Exception as error:
        logger.exception("Onboarding failed")
        return StandardResponse(
            success=False, message="Onboarding failed.", error=str(error)
        )


@router.get("/profile/{profile_id}", response_model=StandardResponse[dict])
async def get_profile(profile_id: str):
    if not is_supabase_configured():
        return StandardResponse(
            success=False, message="Supabase is not configured.", error="not_configured"
        )
    result = fetch_profile(profile_id)
    if not result.get("found"):
        return StandardResponse(
            success=False,
            message="Profile not found or invalid id.",
            error=result.get("warning") or "not_found",
        )
    return StandardResponse(
        success=True, message="Profile retrieved.", data=result.get("row")
    )
