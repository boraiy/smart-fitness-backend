"""Supabase persistence helpers with schema-aware fallbacks.

The backend talks to Supabase with the server key, so RLS does not block these
writes.  Client-side access remains governed by the policies in the SQL files.
Every helper returns a structured result instead of pretending a failed write
succeeded.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Optional

from app.core.database import get_supabase_client


def _today(value: Optional[str] = None) -> str:
    return value or date.today().isoformat()


def _as_uuid(value: Any) -> Optional[str]:
    if value is None or value == "":
        return None
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return None


def _as_int(value: Any) -> Optional[int]:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def _is_missing_column(error: Exception) -> bool:
    message = str(error).lower()
    return (
        "pgrst204" in message
        or "schema cache" in message
        or ("column" in message and "does not exist" in message)
        or ("could not find" in message and "column" in message)
    )


def _is_fk_violation(error: Exception) -> bool:
    message = str(error).lower()
    return (
        "23503" in message
        or "foreign key constraint" in message
        or "violates foreign key" in message
    )


def _insert(table: str, payload: dict) -> dict:
    """Insert one row and return a normalised result dict."""
    response = get_supabase_client().table(table).insert(payload).execute()
    rows = response.data or []
    row = rows[0] if rows else None
    return {
        "saved": True,
        "table": table,
        "id": (row or {}).get("id"),
        "row": row,
        "warning": None,
    }


def _failed(table: str, error: Exception) -> dict:
    return {
        "saved": False,
        "table": table,
        "id": None,
        "row": None,
        "warning": str(error),
    }


def save_pose_analysis(
    *,
    exercise_name: str,
    score: float,
    feedback: str,
    landmarks: Optional[list] = None,
    connections: Optional[list] = None,
    angles: Optional[dict] = None,
    evaluations: Optional[list] = None,
    orientation: Optional[str] = None,
    active_side: Optional[str] = None,
    reps: int = 0,
    duration_seconds: int = 0,
    source: str = "live_camera",
    source_filename: Optional[str] = None,
    user_id: Optional[Any] = None,
    session_id: Optional[str] = None,
    analysis_date: Optional[str] = None,
    hold_seconds: float = 0.0,
    left_angles: Optional[dict] = None,
    right_angles: Optional[dict] = None,
    mistakes: Optional[dict] = None,
    coach_summary: Optional[dict] = None,
    lang: str = "en",
) -> dict:
    """Persist an analysis summary plus the raw landmarks/coordinates and v4.5 CV metrics."""
    safe_score = int(round(max(0.0, min(100.0, float(score or 0.0)))))
    base = {
        "exercise_name": exercise_name,
        "score": safe_score,
        "feedback": feedback or "",
        "date": _today(analysis_date),
    }
    integer_user = _as_int(user_id)
    if integer_user is not None:
        base["user_id"] = integer_user
    uuid_user = _as_uuid(user_id)
    if uuid_user:
        base["user_uuid"] = uuid_user

    extended_v1 = dict(base)
    extended_v1.update(
        {
            "session_id": _as_uuid(session_id) or str(uuid.uuid4()),
            "source": source,
            "source_filename": source_filename,
            "landmarks": landmarks or [],
            "connections": connections or [],
            "angles": angles or {},
            "evaluations": evaluations or [],
            "orientation": orientation,
            "active_side": active_side,
            "reps": int(reps or 0),
            "form_score": round(float(score or 0.0), 2),
            "duration_seconds": int(duration_seconds or 0),
        }
    )

    extended_v2 = dict(extended_v1)
    extended_v2.update(
        {
            "hold_seconds": round(float(hold_seconds or 0.0), 2),
            "left_angles": left_angles or {},
            "right_angles": right_angles or {},
            "mistakes": mistakes or {},
            "coach_summary": coach_summary,
            "lang": lang if lang in ("ar", "en") else "en",
        }
    )

    try:
        return _insert("pose_analysis", extended_v2)
    except Exception as extended_error:
        if not _is_missing_column(extended_error):
            return _failed("pose_analysis", extended_error)

        err_msg = str(extended_error).lower()
        v2_cols = (
            "hold_seconds",
            "left_angles",
            "right_angles",
            "mistakes",
            "coach_summary",
            "lang",
        )
        if any(col in err_msg for col in v2_cols):
            try:
                result = _insert("pose_analysis", extended_v1)
                result["warning"] = (
                    "pose_analysis v2 columns are missing; run "
                    "supabase_v2_rec_cv_migration.sql to persist hold_seconds/"
                    "left_angles/right_angles/mistakes/coach_summary."
                )
                return result
            except Exception as v1_error:
                if not _is_missing_column(v1_error):
                    return _failed("pose_analysis", v1_error)

    # The deployment may not have run the latest migration yet.  Preserve the
    # core analysis instead of losing the whole session, and report the warning.
    try:
        result = _insert("pose_analysis", base)
        result["warning"] = (
            "pose_analysis extended columns are missing; run supabase_schema.sql "
            "to persist landmarks/connections. Summary was saved."
        )
        return result
    except Exception as base_error:
        return _failed("pose_analysis", base_error)


def save_workout(
    *,
    name: str,
    description: str,
    duration_minutes: int,
    workout_date: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    payload = {
        "name": name,
        "description": description,
        "duration_minutes": max(1, int(duration_minutes or 1)),
        "date": _today(workout_date),
    }
    profile_id = _as_uuid(user_id)
    if profile_id:
        payload["user_id"] = profile_id
    try:
        return _insert("workouts", payload)
    except Exception as error:
        if "user_id" in payload and _is_fk_violation(error):
            fallback_payload = dict(payload)
            fallback_payload.pop("user_id", None)
            try:
                result = _insert("workouts", fallback_payload)
                result["warning"] = "Guest/unregistered user_id omitted due to profiles FK."
                return result
            except Exception as second_error:
                return _failed("workouts", second_error)
        return _failed("workouts", error)


def _lookup_exercise_id(exercise_name: Optional[str]) -> Optional[int]:
    if not exercise_name:
        return None
    try:
        client = get_supabase_client()
        human_name = exercise_name.replace("_", " ")
        response = (
            client.table("exercises")
            .select("id,name")
            .ilike("name", human_name)
            .limit(1)
            .execute()
        )
        if response.data:
            return _as_int(response.data[0].get("id"))
    except Exception:
        return None
    return None


def save_workout_log(
    *,
    sets_done: int,
    reps_done: int,
    notes: str,
    exercise_name: Optional[str] = None,
    exercise_id: Optional[int] = None,
    log_date: Optional[str] = None,
    user_id: Optional[Any] = None,
) -> dict:
    payload = {
        "date": _today(log_date),
        "sets_done": max(1, int(sets_done or 1)),
        "reps_done": max(0, int(reps_done or 0)),
        "notes": notes or "",
    }
    integer_user = _as_int(user_id)
    if integer_user is not None:
        payload["user_id"] = integer_user
    uuid_user = _as_uuid(user_id)
    if uuid_user:
        payload["user_uuid"] = uuid_user
    resolved_exercise = _as_int(exercise_id)
    if resolved_exercise is None:
        resolved_exercise = _lookup_exercise_id(exercise_name)
    if resolved_exercise is not None:
        payload["exercise_id"] = resolved_exercise

    try:
        return _insert("workout_logs", payload)
    except Exception as error:
        if "user_uuid" in payload and _is_missing_column(error):
            stripped = {k: v for k, v in payload.items() if k != "user_uuid"}
            try:
                return _insert("workout_logs", stripped)
            except Exception as stripped_error:
                return _failed("workout_logs", stripped_error)
        return _failed("workout_logs", error)


def save_nutrition_plan(
    *,
    daily_calories: int,
    protein_target: int,
    carbs_target: int,
    fat_target: int,
    user_id: Optional[Any] = None,
) -> dict:
    payload = {
        "daily_calories": int(daily_calories),
        "protein_target": int(protein_target),
        "carbs_target": int(carbs_target),
        "fat_target": int(fat_target),
    }
    integer_user = _as_int(user_id)
    if integer_user is not None:
        payload["user_id"] = integer_user
    uuid_user = _as_uuid(user_id)
    if uuid_user:
        payload["user_uuid"] = uuid_user
    try:
        return _insert("nutrition_plans", payload)
    except Exception as error:
        if "user_uuid" in payload and _is_missing_column(error):
            stripped = {k: v for k, v in payload.items() if k != "user_uuid"}
            try:
                return _insert("nutrition_plans", stripped)
            except Exception as stripped_error:
                return _failed("nutrition_plans", stripped_error)
        return _failed("nutrition_plans", error)


def save_generated_plan(
    *,
    plan_type: str,
    model_used: str,
    response_json: dict,
    version: int = 1,
    user_id: Optional[str] = None,
    training_location: Optional[str] = None,
) -> dict:
    payload: dict[str, Any] = {
        "plan_type": plan_type,
        "model_used": model_used,
        "response_json": response_json,
        "version": int(version),
    }
    if training_location in ("gym", "home"):
        payload["training_location"] = training_location
    profile_id = _as_uuid(user_id)
    if profile_id:
        payload["user_id"] = profile_id
    try:
        return _insert("generated_plans", payload)
    except Exception as error:
        if "user_id" in payload and _is_fk_violation(error):
            fallback_payload = dict(payload)
            fallback_payload.pop("user_id", None)
            try:
                result = _insert("generated_plans", fallback_payload)
                result["warning"] = "Guest/unregistered user_id omitted due to profiles FK."
                return result
            except Exception as fk_second_error:
                if "training_location" in fallback_payload and _is_missing_column(fk_second_error):
                    fallback_payload.pop("training_location", None)
                    try:
                        return _insert("generated_plans", fallback_payload)
                    except Exception as third_error:
                        return _failed("generated_plans", third_error)
                return _failed("generated_plans", fk_second_error)
        if "training_location" in payload and _is_missing_column(error):
            fallback_payload = dict(payload)
            fallback_payload.pop("training_location", None)
            try:
                result = _insert("generated_plans", fallback_payload)
                result["warning"] = (
                    "generated_plans.training_location column missing; run "
                    "supabase_v2_rec_cv_migration.sql."
                )
                return result
            except Exception as second_error:
                return _failed("generated_plans", second_error)
        return _failed("generated_plans", error)


def save_ai_interaction(
    *,
    question: str,
    response: str,
    interaction_type: str = "fitness_coaching",
    user_id: Optional[Any] = None,
) -> dict:
    payload = {
        "question": question,
        "response": response,
        "type": interaction_type,
    }
    # Accept both integer user ids and UUID/string user ids
    integer_user = _as_int(user_id)
    if integer_user is not None:
        payload["user_id"] = integer_user
    elif user_id is not None:
        uuid_val = _as_uuid(user_id)
        if uuid_val:
            payload["user_uuid"] = uuid_val

    try:
        return _insert("ai_interactions", payload)
    except Exception as error:
        # If user_uuid or user_id failed (column missing, uuid syntax, or FK constraint),
        # retry without them so the interaction is still safely recorded.
        cleaned = {"question": question, "response": response, "type": interaction_type}
        if payload != cleaned:
            try:
                return _insert("ai_interactions", cleaned)
            except Exception as second_err:
                return _failed("ai_interactions", second_err)
        return _failed("ai_interactions", error)


def save_profile(
    *,
    profile_id: Optional[str],
    full_name: str,
    age: int,
    weight_kg: float,
    height_cm: float,
    activity_level: str,
    goal: str,
    health_issues: str = "",
    bmr: float = 0.0,
    bmi: float = 0.0,
    daily_calories: float = 0.0,
    training_location: Optional[str] = None,
    training_days: Optional[int] = None,
) -> dict:
    resolved_profile_id = _as_uuid(profile_id)
    if not resolved_profile_id:
        return {
            "saved": False,
            "table": "profiles",
            "id": None,
            "row": None,
            "warning": (
                "A valid Supabase Auth user id is required to save a profile; "
                "sign in before completing onboarding."
            ),
        }
    base_payload: dict[str, Any] = {
        "id": resolved_profile_id,
        "full_name": full_name,
        "age": int(age),
        "weight_kg": float(weight_kg),
        "height_cm": float(height_cm),
        "activity_level": activity_level,
        "goal": goal,
        "health_issues": health_issues,
        "bmr": round(float(bmr), 2),
        "bmi": round(float(bmi), 2),
        "daily_calories": round(float(daily_calories), 2),
    }
    payload = dict(base_payload)
    payload["onboarding_completed"] = True
    if training_location in ("gym", "home"):
        payload["training_location"] = training_location
    if isinstance(training_days, int) and 2 <= training_days <= 6:
        payload["training_days"] = training_days

    try:
        response = (
            get_supabase_client()
            .table("profiles")
            .upsert(payload, on_conflict="id")
            .execute()
        )
        rows = response.data or []
        row = rows[0] if rows else payload
        return {
            "saved": True,
            "table": "profiles",
            "id": row.get("id"),
            "row": row,
            "warning": None,
        }
    except Exception as error:
        if payload != base_payload and _is_missing_column(error):
            try:
                response = (
                    get_supabase_client()
                    .table("profiles")
                    .upsert(base_payload, on_conflict="id")
                    .execute()
                )
                rows = response.data or []
                row = rows[0] if rows else base_payload
                return {
                    "saved": True,
                    "table": "profiles",
                    "id": row.get("id"),
                    "row": row,
                    "warning": (
                        "profiles training/onboarding columns missing; run "
                        "run supabase_v2_rec_cv_migration.sql."
                    ),
                }
            except Exception as second_error:
                return _failed("profiles", second_error)
        return _failed("profiles", error)


def fetch_profile(profile_id: str) -> dict:
    try:
        response = (
            get_supabase_client()
            .table("profiles")
            .select("*")
            .eq("id", str(uuid.UUID(profile_id)))
            .limit(1)
            .execute()
        )
        row = response.data[0] if response.data else None
        return {"found": row is not None, "row": row, "warning": None}
    except Exception as error:
        return {"found": False, "row": None, "warning": str(error)}


_PROFILE_FIELDS = {
    "full_name", "age", "weight_kg", "height_cm", "activity_level", "goal",
    "health_issues", "bmr", "bmi", "daily_calories", "training_location",
    "training_days", "onboarding_completed",
}


def update_profile_fields(profile_id: str, fields: dict) -> dict:
    """Partial profile update for the authenticated owner only (caller checks)."""
    resolved = _as_uuid(profile_id)
    if not resolved:
        return {"saved": False, "table": "profiles", "id": None, "row": None,
                "warning": "Invalid profile id."}
    payload = {k: v for k, v in fields.items() if k in _PROFILE_FIELDS and v is not None}
    if not payload:
        return {"saved": False, "table": "profiles", "id": resolved, "row": None,
                "warning": "No updatable fields supplied."}
    if payload.get("training_location") not in (None, "gym", "home"):
        return {"saved": False, "table": "profiles", "id": resolved, "row": None,
                "warning": "training_location must be 'gym' or 'home'."}
    try:
        response = (
            get_supabase_client().table("profiles")
            .update(payload).eq("id", resolved).execute()
        )
        rows = response.data or []
        if not rows:
            return {"saved": False, "table": "profiles", "id": resolved, "row": None,
                    "warning": "Profile not found; complete onboarding first."}
        return {"saved": True, "table": "profiles", "id": resolved,
                "row": rows[0], "warning": None}
    except Exception as error:
        if _is_missing_column(error):
            stripped = {k: v for k, v in payload.items()
                        if k not in ("training_location", "training_days",
                                     "onboarding_completed")}
            if stripped:
                try:
                    response = (
                        get_supabase_client().table("profiles")
                        .update(stripped).eq("id", resolved).execute()
                    )
                    rows = response.data or []
                    return {"saved": bool(rows), "table": "profiles", "id": resolved,
                            "row": rows[0] if rows else None,
                            "warning": "profiles training/onboarding columns missing; "
                                       "run supabase_v3_security_profile_migration.sql."}
                except Exception as second_error:
                    return _failed("profiles", second_error)
        return _failed("profiles", error)
