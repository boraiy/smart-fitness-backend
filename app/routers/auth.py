import logging
from typing import Optional

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel, Field

from app.core.database import is_supabase_configured
from app.core.security import AuthUser, get_current_user, require_owner, resolve_owner_id
from app.models.schemas import ProfileUpdate, StandardResponse, UserProfileOnboarding
from app.services.ai_engine import calculate_bmr, calculate_tdee
from app.services.persistence import fetch_profile, save_profile, update_profile_fields

logger = logging.getLogger("auth")
router = APIRouter()


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=6, max_length=200)
    full_name: Optional[str] = Field(default=None, max_length=200)
    username: Optional[str] = Field(default=None, max_length=200)
    phone: Optional[str] = Field(default=None, max_length=40)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=1, max_length=200)


def _profile_flags(profile_res: dict) -> tuple[bool, bool]:
    """(needs_onboarding, onboarding_complete) from a fetch_profile result."""
    if not profile_res.get("found"):
        return True, False
    row = profile_res.get("row") or {}
    # Legacy rows predate onboarding_completed: an existing profile counts
    # as complete unless the column explicitly says false.
    complete = row.get("onboarding_completed", True) is not False
    return (not complete), complete


@router.post("/signup", response_model=StandardResponse[dict])
async def signup(payload: Optional[SignupRequest] = Body(default=None)):
    """Create a Supabase Auth user. Never fabricates a dummy user."""
    if payload is None:
        return StandardResponse(
            success=False,
            message="Email and password are required. Clients can alternatively use Supabase Auth directly.",
            error="missing_credentials",
        )
    if "@" not in payload.email or "." not in payload.email.split("@")[-1]:
        return StandardResponse(success=False, message="A valid email address is required.", error="invalid_email")
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    try:
        from app.core.database import get_supabase_client

        full_name = payload.full_name or payload.username or payload.email.split("@")[0]
        response = get_supabase_client().auth.sign_up({
            "email": payload.email,
            "password": payload.password,
            "options": {"data": {"full_name": full_name, "username": payload.username,
                                 "phone": payload.phone}},
        })
        user = getattr(response, "user", None)
        session = getattr(response, "session", None)
        return StandardResponse(
            success=True,
            message="Signup successful. Confirm the email if confirmation is enabled.",
            data={
                "user_id": getattr(user, "id", None),
                "email": getattr(user, "email", payload.email),
                "full_name": full_name,
                "access_token": getattr(session, "access_token", None),
                "refresh_token": getattr(session, "refresh_token", None),
                "needs_onboarding": True,
                "onboarding_complete": False,
            },
        )
    except Exception:
        logger.exception("Supabase signup failed")
        return StandardResponse(success=False, message="Signup failed. The email may already be registered.", error="signup_failed")


@router.post("/login", response_model=StandardResponse[dict])
async def login(payload: LoginRequest):
    """Sign in an existing user with Supabase Auth email & password."""
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    try:
        from app.core.database import get_supabase_client

        response = get_supabase_client().auth.sign_in_with_password(
            {"email": payload.email, "password": payload.password})
        user = getattr(response, "user", None)
        session = getattr(response, "session", None)
        user_id = getattr(user, "id", None)
        profile_res = fetch_profile(user_id) if user_id else {"found": False, "row": None}
        profile_row = profile_res.get("row") or {}
        user_meta = getattr(user, "user_metadata", None) or {}
        full_name = profile_row.get("full_name") or user_meta.get("full_name") or payload.email.split("@")[0]
        needs_onboarding, onboarding_complete = _profile_flags(profile_res)
        return StandardResponse(
            success=True,
            message="Login successful.",
            data={
                "user_id": user_id,
                "email": getattr(user, "email", payload.email),
                "full_name": full_name,
                "access_token": getattr(session, "access_token", None),
                "refresh_token": getattr(session, "refresh_token", None),
                "needs_onboarding": needs_onboarding,
                "onboarding_complete": onboarding_complete,
                "training_location": profile_row.get("training_location") or "gym",
                "training_days": profile_row.get("training_days") or 4,
                "profile": profile_row or None,
            },
        )
    except Exception:
        logger.warning("Supabase login failed")
        return StandardResponse(success=False, message="Invalid email or password.", error="invalid_credentials")


@router.post("/onboarding", response_model=StandardResponse[dict])
async def complete_onboarding(
    profile: UserProfileOnboarding,
    user: AuthUser = Depends(get_current_user),
):
    """Persist onboarding metrics to the signed-in user's own profile."""
    owner_id = resolve_owner_id(user, profile.user_id)
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    try:
        height_m = profile.height_cm / 100.0
        bmi = profile.weight_kg / (height_m * height_m)
        bmr = calculate_bmr(profile.weight_kg, profile.height_cm, profile.age, profile.gender)
        tdee = calculate_tdee(bmr, profile.activity_level)
        saved = save_profile(
            profile_id=owner_id,
            full_name=profile.full_name or "",
            age=profile.age,
            weight_kg=profile.weight_kg,
            height_cm=profile.height_cm,
            activity_level=profile.activity_level,
            goal=profile.fitness_goal,
            health_issues=", ".join(profile.medical_conditions or []),
            bmr=bmr, bmi=bmi, daily_calories=tdee,
            training_location=profile.training_location,
            training_days=profile.training_days,
        )
        data = {
            **profile.model_dump(),
            "user_id": owner_id,
            "profile_id": saved.get("id"),
            "bmr": round(bmr, 2), "tdee": round(tdee, 2), "bmi": round(bmi, 2),
            "persisted": bool(saved.get("saved")),
            "onboarding_complete": bool(saved.get("saved")),
            "needs_onboarding": not bool(saved.get("saved")),
        }
        if not saved.get("saved"):
            return StandardResponse(success=False, message="Onboarding data could not be saved to Supabase.",
                                    error="persistence_failed", data=data)
        return StandardResponse(success=True, message="Onboarding complete and saved to Supabase.", data=data)
    except Exception:
        logger.exception("Onboarding failed")
        return StandardResponse(success=False, message="Onboarding failed.", error="onboarding_failed")


def _profile_response(profile_id: str) -> StandardResponse:
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    result = fetch_profile(profile_id)
    if not result.get("found"):
        return StandardResponse(success=False, message="Profile not found. Complete onboarding first.",
                                error="not_found",
                                data={"user_id": profile_id, "needs_onboarding": True,
                                      "onboarding_complete": False})
    row = dict(result.get("row") or {})
    needs, complete = _profile_flags(result)
    row.setdefault("training_location", "gym")
    row["needs_onboarding"] = needs
    row["onboarding_complete"] = complete
    return StandardResponse(success=True, message="Profile retrieved.", data=row)


@router.get("/profile/me", response_model=StandardResponse[dict])
async def get_my_profile(user: AuthUser = Depends(get_current_user)):
    return _profile_response(user.id)


@router.put("/profile/me", response_model=StandardResponse[dict])
@router.patch("/profile/me", response_model=StandardResponse[dict])
async def update_my_profile(payload: ProfileUpdate, user: AuthUser = Depends(get_current_user)):
    """Update own profile, incl. home/gym training_location preference."""
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    fields = payload.model_dump(exclude_unset=True, exclude_none=True)
    if "fitness_goal" in fields:
        fields["goal"] = fields.pop("fitness_goal")
    fields.pop("gender", None)  # not a profiles column; accepted for client compat
    result = update_profile_fields(user.id, fields)
    if not result.get("saved"):
        return StandardResponse(success=False, message="Profile could not be updated.",
                                error="persistence_failed", data={"warning": result.get("warning")})
    row = dict(result.get("row") or {})
    row["onboarding_complete"] = row.get("onboarding_completed", True) is not False
    row["needs_onboarding"] = not row["onboarding_complete"]
    return StandardResponse(success=True, message="Profile updated.", data=row)


@router.get("/profile/{profile_id}", response_model=StandardResponse[dict])
async def get_profile(profile_id: str, user: AuthUser = Depends(get_current_user)):
    require_owner(user, profile_id)
    return _profile_response(profile_id)


@router.put("/profile/{profile_id}", response_model=StandardResponse[dict])
@router.patch("/profile/{profile_id}", response_model=StandardResponse[dict])
async def update_profile(profile_id: str, payload: ProfileUpdate,
                         user: AuthUser = Depends(get_current_user)):
    require_owner(user, profile_id)
    return await update_my_profile(payload, user)
