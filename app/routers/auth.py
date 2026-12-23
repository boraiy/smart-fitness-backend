"""Signup / login / profile endpoints.

Key-configuration behaviour (deployed env may have only SUPABASE_URL +
SUPABASE_KEY, the server/secret key, and no publishable/anon key):

- ``SUPABASE_ANON_KEY`` set  -> public Auth endpoints on a fresh
  publishable-key client (``sign_up`` / ``sign_in_with_password``). If the
  project requires email confirmation, signup returns a clear
  ``email_not_confirmed`` error instead of a tokenless "success".
- Only the server key set    -> signup uses ``auth.admin.create_user``
  with ``email_confirm=True`` (no confirmation email, no captcha, works
  with a secret key), then obtains a REAL session for the new user:
  first a password grant (``sign_in_with_password`` on a fresh server-key
  client), and if the token endpoint rejects that key, an admin
  magic-link exchange (``auth.admin.generate_link`` -> ``verify_otp``
  with the returned ``hashed_token``). The magic-link exchange is only
  ever used immediately after creating the account in the same request,
  i.e. after the caller proved ownership by choosing its password.
- Login always verifies the password via ``sign_in_with_password``
  (publishable key when set, otherwise the server key). It NEVER mints a
  session from a generated link: that would let anyone who knows an
  email address log in as that user.

Every auth call uses a fresh client (see app.core.database): signing in
on the shared server-key client would rewrite its Authorization header
to that user's JWT and break/downgrade all later server-side queries.
"""

import logging
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel, Field

from app.core.database import (
    get_supabase_admin_client,
    get_supabase_auth_client,
    has_supabase_anon_key,
    is_supabase_auth_configured,
    is_supabase_configured,
)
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


# Bilingual (English / Arabic) user-facing messages, keyed by stable error
# code so clients can branch on `error` and display `message` as-is.
_MESSAGES: dict[str, str] = {
    "missing_credentials": (
        "Email and password are required. / "
        "البريد الإلكتروني وكلمة المرور مطلوبان."
    ),
    "invalid_email": (
        "A valid email address is required. / "
        "من فضلك أدخل بريدًا إلكترونيًا صحيحًا."
    ),
    "not_configured": (
        "Authentication is not configured on the server. / "
        "تسجيل الدخول غير مُهيأ على الخادم حاليًا."
    ),
    "email_already_registered": (
        "This email is already registered. Please log in instead. / "
        "هذا البريد الإلكتروني مسجل بالفعل. من فضلك سجّل الدخول بدلًا من إنشاء حساب جديد."
    ),
    "weak_password": (
        "Password is too weak. Use a longer password with letters and numbers. / "
        "كلمة المرور ضعيفة. استخدم كلمة مرور أطول تحتوي على حروف وأرقام."
    ),
    "email_not_confirmed": (
        "Please confirm your email first, then log in. / "
        "من فضلك أكّد بريدك الإلكتروني أولًا، ثم سجّل الدخول."
    ),
    "invalid_credentials": (
        "Invalid email or password. / "
        "البريد الإلكتروني أو كلمة المرور غير صحيحة."
    ),
    "rate_limited": (
        "Too many attempts. Please wait a little and try again. / "
        "محاولات كثيرة جدًا. انتظر قليلًا ثم حاول مرة أخرى."
    ),
    "signup_disabled": (
        "Sign-up is currently disabled. / "
        "إنشاء حسابات جديدة متوقف حاليًا."
    ),
    "server_auth_misconfigured": (
        "Server authentication configuration error. Please contact support. / "
        "يوجد خطأ في إعدادات تسجيل الدخول على الخادم. تواصل مع الدعم."
    ),
    "signup_failed": (
        "Signup failed. Please try again. / "
        "فشل إنشاء الحساب. حاول مرة أخرى."
    ),
    "login_failed": (
        "Login failed. Please try again. / "
        "فشل تسجيل الدخول. حاول مرة أخرى."
    ),
}


def _failure(code: str, data: Optional[dict] = None) -> StandardResponse:
    return StandardResponse(
        success=False, message=_MESSAGES.get(code, _MESSAGES["signup_failed"]),
        error=code, data=data)


def _error_code(exc: Exception, default: str) -> str:
    """Map a Supabase Auth error to a stable, user-facing error code."""
    code = str(getattr(exc, "code", "") or "").lower()
    message = str(getattr(exc, "message", "") or exc).lower()
    haystack = f"{code} {message}"
    if code in ("email_exists", "user_already_exists") or (
            "already" in haystack and "regist" in haystack) or (
            "already been registered" in haystack) or "email_exists" in haystack:
        return "email_already_registered"
    if code == "weak_password" or "weak" in haystack or (
            "password" in haystack and ("at least" in haystack
                                        or "should be" in haystack
                                        or "too short" in haystack)):
        return "weak_password"
    if code == "email_not_confirmed" or "email not confirmed" in haystack:
        return "email_not_confirmed"
    if code == "invalid_credentials" or "invalid login credentials" in haystack:
        return "invalid_credentials"
    if code == "email_address_invalid" or "invalid email" in haystack:
        return "invalid_email"
    if "rate_limit" in code or "rate limit" in haystack or "too many" in haystack:
        return "rate_limited"
    if code in ("signup_disabled", "email_provider_disabled",
                "provider_disabled") or "signups not allowed" in haystack:
        return "signup_disabled"
    if code in ("not_admin", "no_authorization") or "invalid api key" in haystack \
            or "no api key" in haystack or "user not allowed" in haystack:
        return "server_auth_misconfigured"
    return default


def _log_auth_error(action: str, exc: Exception, code: str) -> None:
    # Never log credentials; Supabase error code/status is enough to debug
    # a deployed failure (e.g. distinguishing already-registered from a
    # rejected API key) without exposing secrets.
    logger.warning("%s failed: code=%s supabase_code=%s status=%s type=%s",
                   action, code, getattr(exc, "code", None),
                   getattr(exc, "status", None), type(exc).__name__)


def _get(obj: Any, key: str) -> Any:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def _profile_flags(profile_res: dict) -> tuple[bool, bool]:
    """(needs_onboarding, onboarding_complete) from a fetch_profile result."""
    if not profile_res.get("found"):
        return True, False
    row = profile_res.get("row") or {}
    # Legacy rows predate onboarding_completed: an existing profile counts
    # as complete unless the column explicitly says false.
    complete = row.get("onboarding_completed", True) is not False
    return (not complete), complete


def _safe_fetch_profile(user_id: Optional[str]) -> dict:
    """Profile lookup that can never break a successful login/signup."""
    if not user_id:
        return {"found": False, "row": None}
    try:
        return fetch_profile(user_id)
    except Exception:
        logger.warning("Profile fetch failed during auth; continuing without it")
        return {"found": False, "row": None}


def _auth_data(user: Any, session: Any, *, email: str, full_name: str,
               profile_res: Optional[dict] = None) -> dict:
    profile_row = (profile_res or {}).get("row") or {}
    needs_onboarding, onboarding_complete = _profile_flags(profile_res or {})
    return {
        "user_id": _get(user, "id"),
        "email": _get(user, "email") or email,
        "full_name": profile_row.get("full_name") or full_name,
        "access_token": _get(session, "access_token"),
        "refresh_token": _get(session, "refresh_token"),
        "token_type": _get(session, "token_type") or "bearer",
        "expires_at": _get(session, "expires_at"),
        "expires_in": _get(session, "expires_in"),
        "needs_onboarding": needs_onboarding,
        "onboarding_complete": onboarding_complete,
        "needs_email_confirmation": False,
        "training_location": profile_row.get("training_location") or "gym",
        "training_days": profile_row.get("training_days") or 4,
        "profile": profile_row or None,
    }


def _password_grant(email: str, password: str) -> tuple[Any, Any]:
    """Real session via password grant on a fresh auth client."""
    response = get_supabase_auth_client().auth.sign_in_with_password(
        {"email": email, "password": password})
    return _get(response, "user"), _get(response, "session")


def _session_after_admin_create(email: str, password: str) -> tuple[Any, Any]:
    """Obtain a real session for a just-created, confirmed user.

    Password grant first; if the token endpoint rejects the server key,
    exchange an admin-generated magic-link token for a session. Safe here
    only because the account was created in this same request.
    """
    try:
        user, session = _password_grant(email, password)
        if session and _get(session, "access_token"):
            return user, session
        raise RuntimeError("Password grant returned no session")
    except Exception as grant_error:
        logger.warning("Password grant after admin create failed (%s); "
                       "trying magic-link exchange", type(grant_error).__name__)
    link = get_supabase_admin_client().auth.admin.generate_link(
        {"type": "magiclink", "email": email})
    properties = _get(link, "properties")
    hashed_token = _get(properties, "hashed_token")
    if not hashed_token:
        raise RuntimeError("generate_link returned no hashed_token")
    verify_type = _get(properties, "verification_type") or "magiclink"
    response = get_supabase_auth_client().auth.verify_otp(
        {"token_hash": hashed_token, "type": verify_type})
    user, session = _get(response, "user"), _get(response, "session")
    if not session or not _get(session, "access_token"):
        raise RuntimeError("Magic-link exchange returned no session")
    return user, session


def _valid_email(email: str) -> bool:
    return "@" in email and "." in email.split("@")[-1] \
        and not email.startswith("@") and " " not in email


@router.post("/signup", response_model=StandardResponse[dict])
async def signup(payload: Optional[SignupRequest] = Body(default=None)):
    """Create a Supabase Auth user and return a real session when possible.

    Never fabricates a dummy user or token.
    """
    if payload is None:
        return _failure("missing_credentials")
    email = payload.email.strip().lower()
    if not _valid_email(email):
        return _failure("invalid_email")
    if not is_supabase_auth_configured():
        return _failure("not_configured")

    full_name = payload.full_name or payload.username or email.split("@")[0]
    metadata = {"full_name": full_name, "username": payload.username,
                "phone": payload.phone}

    if has_supabase_anon_key():
        # Preferred path: public sign_up on a fresh publishable-key client.
        try:
            response = get_supabase_auth_client().auth.sign_up({
                "email": email,
                "password": payload.password,
                "options": {"data": metadata},
            })
        except Exception as exc:
            code = _error_code(exc, "signup_failed")
            _log_auth_error("Signup", exc, code)
            return _failure(code)
        user, session = _get(response, "user"), _get(response, "session")
        # With email confirmation enabled Supabase obfuscates an existing
        # confirmed account as a fake user with no identities.
        if user is not None and _get(user, "identities") == []:
            return _failure("email_already_registered")
        if session and _get(session, "access_token"):
            data = _auth_data(user, session, email=email, full_name=full_name,
                              profile_res=_safe_fetch_profile(_get(user, "id")))
            return StandardResponse(
                success=True,
                message="Signup successful. / تم إنشاء الحساب بنجاح.",
                data=data)
        # No session: confirmation is likely required. Try signing in once
        # (covers confirmation-disabled projects), else say so clearly.
        try:
            user, session = _password_grant(email, payload.password)
        except Exception as exc:
            code = _error_code(exc, "email_not_confirmed")
            if code == "invalid_credentials":
                code = "email_not_confirmed"
            _log_auth_error("Signup sign-in", exc, code)
            return _failure(code, data={
                "user_id": _get(user, "id"), "email": email,
                "full_name": full_name, "access_token": None,
                "refresh_token": None, "needs_email_confirmation": True,
                "needs_onboarding": True, "onboarding_complete": False})
        data = _auth_data(user, session, email=email, full_name=full_name,
                          profile_res=_safe_fetch_profile(_get(user, "id")))
        return StandardResponse(
            success=True, message="Signup successful. / تم إنشاء الحساب بنجاح.",
            data=data)

    # Server-key-only path (current deployed configuration): create an
    # already-confirmed user via the Admin API, then get a real session.
    if not is_supabase_configured():
        return _failure("not_configured")
    try:
        created = get_supabase_admin_client().auth.admin.create_user({
            "email": email,
            "password": payload.password,
            "email_confirm": True,
            "user_metadata": metadata,
        })
    except Exception as exc:
        code = _error_code(exc, "signup_failed")
        _log_auth_error("Admin signup", exc, code)
        return _failure(code)
    user = _get(created, "user") or created
    try:
        session_user, session = _session_after_admin_create(email, payload.password)
        if session_user is not None:
            user = session_user
    except Exception as exc:
        # The confirmed account exists; do not claim failure (a retry would
        # hit "already registered"). Tell the client to log in.
        _log_auth_error("Signup session", exc, "session_unavailable")
        data = _auth_data(user, None, email=email, full_name=full_name)
        data["session_unavailable"] = True
        data["needs_login"] = True
        return StandardResponse(
            success=True,
            message=("Account created. Please log in. / "
                     "تم إنشاء الحساب. من فضلك سجّل الدخول."),
            data=data)
    data = _auth_data(user, session, email=email, full_name=full_name,
                      profile_res=_safe_fetch_profile(_get(user, "id")))
    return StandardResponse(
        success=True, message="Signup successful. / تم إنشاء الحساب بنجاح.",
        data=data)


@router.post("/login", response_model=StandardResponse[dict])
async def login(payload: LoginRequest):
    """Sign in an existing user; the password is always verified."""
    email = payload.email.strip().lower()
    if not _valid_email(email):
        return _failure("invalid_email")
    if not is_supabase_auth_configured():
        return _failure("not_configured")
    try:
        user, session = _password_grant(email, payload.password)
    except Exception as exc:
        code = _error_code(exc, "invalid_credentials")
        _log_auth_error("Login", exc, code)
        return _failure(code)
    if not user or not session or not _get(session, "access_token"):
        return _failure("invalid_credentials")
    profile_res = _safe_fetch_profile(_get(user, "id"))
    user_meta = _get(user, "user_metadata") or {}
    full_name = user_meta.get("full_name") or email.split("@")[0]
    data = _auth_data(user, session, email=email, full_name=full_name,
                      profile_res=profile_res)
    return StandardResponse(
        success=True, message="Login successful. / تم تسجيل الدخول بنجاح.",
        data=data)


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
