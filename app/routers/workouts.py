from __future__ import annotations

import logging
import os
import uuid
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile

from app.core.config import get_settings
from app.core.security import AuthUser, get_current_user, get_optional_user, resolve_owner_id
from app.core.database import get_supabase_client, is_supabase_configured
from app.models.schemas import StandardResponse, WorkoutLog
from app.services.cv_engine import parse_exercise_name
from app.services.cv_module import process_video_background
from app.services.persistence import save_workout, save_workout_log

logger = logging.getLogger("workouts")
router = APIRouter()

ALLOWED_VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".3gp", ".mpeg", ".mpg"
}


def _db_failure(message: str, error: object) -> StandardResponse:
    logger.error("%s: %s", message, error)
    return StandardResponse(success=False, message=message, error="database_error")


@router.post("/analyze-video", response_model=StandardResponse[dict])
async def upload_and_analyze_video(
    background_tasks: BackgroundTasks,
    video: UploadFile = File(...),
    exercise_type: str = Form("BICEP_CURL"),
    user_id: Optional[str] = Form(None),
    lang: str = Form("en"),
    user: Optional[AuthUser] = Depends(get_optional_user),
):
    """Receive a video and process it in the background.

    The stored filename is generated server-side (never the client filename),
    which prevents path traversal and accidental overwrites.
    """
    settings = get_settings()
    exercise = parse_exercise_name(exercise_type)
    if exercise is None:
        return StandardResponse(
            success=False,
            message=f"Unsupported exercise '{exercise_type}'.",
            error="unsupported_exercise",
        )

    original_name = os.path.basename(video.filename or "")
    extension = os.path.splitext(original_name)[1].lower()
    if extension not in ALLOWED_VIDEO_EXTENSIONS:
        return StandardResponse(
            success=False,
            message=(
                f"Unsupported video extension '{extension or '(none)'}'. "
                f"Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}"
            ),
            error="unsupported_video_type",
        )

    os.makedirs(settings.TEMP_VIDEO_DIR, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{extension}"
    file_location = os.path.join(settings.TEMP_VIDEO_DIR, stored_name)
    analysis_id = str(uuid.uuid4())

    max_bytes = max(1, settings.MAX_UPLOAD_MB) * 1024 * 1024
    written = 0
    try:
        with open(file_location, "wb") as target:
            while True:
                chunk = await video.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise ValueError(
                        f"Upload exceeds the {settings.MAX_UPLOAD_MB} MB limit."
                    )
                target.write(chunk)
    except Exception as error:
        try:
            if os.path.exists(file_location):
                os.remove(file_location)
        except OSError:
            pass
        return _db_failure("Failed to store uploaded video.", error)
    finally:
        await video.close()

    if written == 0:
        try:
            os.remove(file_location)
        except OSError:
            pass
        return StandardResponse(
            success=False, message="Uploaded video is empty.", error="empty_video"
        )

    background_tasks.add_task(
        process_video_background,
        stored_name,
        exercise.name,
        resolve_owner_id(user, user_id),
        analysis_id,
        lang,
    )

    return StandardResponse(
        success=True,
        message="Video received and is being analyzed.",
        data={
            "status": "Analyzing...",
            "analysis_id": analysis_id,
            "filename": original_name,
            "stored_filename": stored_name,
            "exercise_type": exercise.name,
            "size_bytes": written,
        },
    )


@router.post("/log", response_model=StandardResponse[dict])
async def log_workout(log: WorkoutLog, user: Optional[AuthUser] = Depends(get_optional_user)):
    """Persist a manual workout into workout_logs and workouts."""
    notes = log.notes or (
        f"Manual log: {log.completed_sets} sets x {log.completed_reps} reps"
    )
    owner_id = resolve_owner_id(user, log.user_id)
    log_result = save_workout_log(
        sets_done=log.completed_sets,
        reps_done=log.completed_reps,
        notes=notes,
        exercise_name=log.workout_id,
        user_id=owner_id,
    )
    workout_result = save_workout(
        name=log.workout_id.replace("_", " ").title(),
        description=notes,
        duration_minutes=log.duration_minutes or 15,
        user_id=owner_id,
    )

    data = {
        **log.model_dump(),
        "log_id": log_result.get("id"),
        "workout_id": workout_result.get("id"),
        "persistence": {
            "workout_log": log_result,
            "workout": workout_result,
        },
    }

    if not log_result.get("saved"):
        return StandardResponse(
            success=False,
            message="Failed to save the workout log to Supabase.",
            error=log_result.get("warning"),
            data=data,
        )

    message = "Workout logged and saved to Supabase successfully!"
    if not workout_result.get("saved"):
        message = (
            "Workout log saved, but the matching workout summary could not be "
            "written. Check the response details."
        )

    return StandardResponse(success=True, message=message, data=data)


@router.get("", response_model=StandardResponse[list[dict]])
async def list_workouts(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_id: Optional[str] = Query(None, description="Must match the access token"),
    user: AuthUser = Depends(get_current_user),
):
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    try:
        query = (
            get_supabase_client()
            .table("workouts")
            .select("*")
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
        )
        query = query.eq("user_id", resolve_owner_id(user, user_id))
        rows = query.execute().data or []
        return StandardResponse(success=True, message="Workouts retrieved.", data=rows)
    except Exception as error:
        return _db_failure("Failed to retrieve workouts.", error)


@router.get("/logs", response_model=StandardResponse[list[dict]])
async def list_workout_logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_id: Optional[str] = Query(None),
    user: AuthUser = Depends(get_current_user),
):
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    try:
        query = (
            get_supabase_client()
            .table("workout_logs")
            .select("*")
            .order("id", desc=True)
            .range(offset, offset + limit - 1)
        )
        query = query.eq("user_uuid", resolve_owner_id(user, user_id))
        rows = query.execute().data or []
        return StandardResponse(success=True, message="Workout logs retrieved.", data=rows)
    except Exception as error:
        return _db_failure("Failed to retrieve workout logs.", error)


@router.get("/pose-analysis", response_model=StandardResponse[list[dict]])
async def list_pose_analysis(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    exercise_name: Optional[str] = Query(None),
    source_filename: Optional[str] = Query(None),
    analysis_id: Optional[str] = Query(None),
    user: AuthUser = Depends(get_current_user),
):
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    try:
        query = (
            get_supabase_client()
            .table("pose_analysis")
            .select("*")
            .order("id", desc=True)
            .range(offset, offset + limit - 1)
        ).eq("user_uuid", user.id)
        if exercise_name:
            query = query.eq("exercise_name", exercise_name)
        if source_filename:
            query = query.eq("source_filename", source_filename)
        if analysis_id:
            query = query.eq("session_id", analysis_id)
        rows = query.execute().data or []
        return StandardResponse(success=True, message="Pose analyses retrieved.", data=rows)
    except Exception as error:
        return _db_failure(
            "Failed to retrieve pose analyses. If filtering by analysis_id, run the latest schema migration.",
            error,
        )


@router.get("/pose-analysis/latest", response_model=StandardResponse[dict])
async def latest_pose_analysis(user: AuthUser = Depends(get_current_user)):
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    try:
        rows = (
            get_supabase_client()
            .table("pose_analysis")
            .select("*")
            .eq("user_uuid", user.id)
            .order("id", desc=True)
            .limit(1)
            .execute()
            .data
            or []
        )
        return StandardResponse(
            success=True,
            message="Latest pose analysis retrieved.",
            data=rows[0] if rows else {},
        )
    except Exception as error:
        return _db_failure("Failed to retrieve the latest pose analysis.", error)


@router.get("/pose-analysis/{analysis_id}", response_model=StandardResponse[dict])
async def get_pose_analysis(analysis_id: int, user: AuthUser = Depends(get_current_user)):
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    try:
        rows = (
            get_supabase_client()
            .table("pose_analysis")
            .select("*")
            .eq("id", analysis_id)
            .eq("user_uuid", user.id)
            .limit(1)
            .execute()
            .data
            or []
        )
        if not rows:
            return StandardResponse(
                success=False,
                message=f"Pose analysis {analysis_id} was not found.",
                error="not_found",
            )
        return StandardResponse(success=True, message="Pose analysis retrieved.", data=rows[0])
    except Exception as error:
        return _db_failure("Failed to retrieve the pose analysis.", error)


@router.get("/{workout_id}", response_model=StandardResponse[dict])
async def get_workout(workout_id: str, user: AuthUser = Depends(get_current_user)):
    if not is_supabase_configured():
        return StandardResponse(success=False, message="Supabase is not configured.", error="not_configured")
    try:
        uuid.UUID(workout_id)
    except (ValueError, TypeError):
        return StandardResponse(
            success=False, message="Invalid workout id (expected UUID).", error="invalid_id"
        )
    try:
        rows = (
            get_supabase_client()
            .table("workouts")
            .select("*")
            .eq("id", workout_id)
            .eq("user_id", user.id)
            .limit(1)
            .execute()
            .data
            or []
        )
        if not rows:
            return StandardResponse(
                success=False,
                message=f"Workout {workout_id} was not found.",
                error="not_found",
            )
        return StandardResponse(success=True, message="Workout retrieved.", data=rows[0])
    except Exception as error:
        return _db_failure("Failed to retrieve the workout.", error)
