import logging
import os
from typing import Optional

from app.core.config import get_settings
from app.services.cv_engine import ExerciseType, PoseAnalyzer, parse_exercise_name
from app.services.persistence import save_pose_analysis, save_workout, save_workout_log

logger = logging.getLogger("cv_module")


def process_video_background(
    video_filename: str,
    exercise_name: str = "BICEP_CURL",
    user_id: Optional[str] = None,
    analysis_id: Optional[str] = None,
    lang: str = "en",
):
    """Analyze an uploaded video headlessly and persist the real results."""
    settings = get_settings()
    file_path = os.path.join(settings.TEMP_VIDEO_DIR, video_filename)
    logger.info("Starting analysis for %s (%s)", video_filename, exercise_name)

    if not os.path.exists(file_path):
        logger.error("Video file not found: %s", file_path)
        return

    try:
        ex_type = parse_exercise_name(exercise_name)
        if ex_type is None:
            logger.error("Invalid exercise type %s", exercise_name)
            return

        resolved_lang = lang if lang in ("ar", "en") else "en"
        analyzer = PoseAnalyzer(enable_audio=False, lang=resolved_lang)
        try:
            result = analyzer.process_stream(
                source=file_path,
                exercise_type=ex_type,
                show_preview=False,
            )
        finally:
            # process_stream releases on normal completion; this also covers
            # exceptions raised while opening/decoding the file.
            try:
                analyzer.release()
            except Exception:
                pass

        total_reps = int(result.get("reps", 0))
        avg_score = float(result.get("average_score", 0.0))
        evaluations = result.get("evaluations", [])
        landmarks = result.get("landmarks", [])
        connections = result.get("connections", [])
        angles = result.get("angles", {})
        left_angles = result.get("left_angles", {})
        right_angles = result.get("right_angles", {})
        orientation = result.get("orientation", "unknown")
        active_side = result.get("side", "left")
        hold_seconds = float(result.get("hold_seconds", 0.0))
        mistake_counts = result.get("mistake_counts", {})
        coach_summary = result.get("coach_summary")

        is_hold = PoseAnalyzer.is_hold_exercise(ex_type)
        if is_hold:
            score = float((coach_summary or {}).get("avg_score", 100.0 if hold_seconds > 0 else 0.0))
            feedback = f"{ex_type.value.replace('_', ' ').title()} held for {int(hold_seconds)} seconds in uploaded video."
            summary_count = f"{int(hold_seconds)} seconds"
            log_reps = max(1, int(round(hold_seconds))) if hold_seconds > 0 else 0
        else:
            score = avg_score
            feedback = (
                evaluations[-1].feedback
                if evaluations
                else f"Video analysis completed with {total_reps} repetitions."
            )
            summary_count = f"{total_reps} reps"
            log_reps = total_reps

        notes = (
            f"Video Analysis ({video_filename}): {summary_count} with average form "
            f"score {score:.1f}%."
        )

        pose_result = save_pose_analysis(
            exercise_name=ex_type.value,
            score=score,
            feedback=feedback,
            landmarks=landmarks,
            connections=connections,
            angles=angles,
            evaluations=[
                {
                    "form_score": round(ev.form_score, 2),
                    "is_correct": ev.is_correct,
                    "feedback": ev.feedback,
                    "dtw_distance": round(ev.dtw_distance, 4)
                    if ev.dtw_distance == ev.dtw_distance  # NaN-safe
                    else None,
                }
                for ev in evaluations
            ],
            orientation=orientation,
            active_side=active_side,
            reps=total_reps,
            duration_seconds=0,
            source="video_upload",
            source_filename=video_filename,
            user_id=user_id,
            session_id=analysis_id,
            hold_seconds=hold_seconds,
            left_angles=left_angles,
            right_angles=right_angles,
            mistakes=mistake_counts,
            coach_summary=coach_summary,
            lang=resolved_lang,
        )

        workout_result = {"saved": False, "reason": "No repetitions recorded"}
        log_result = {"saved": False, "reason": "No repetitions recorded"}
        if log_reps > 0:
            workout_result = save_workout(
                name=f"{ex_type.value.replace('_', ' ').title()} - Video Analysis",
                description=notes,
                duration_minutes=1,
                user_id=user_id,
            )
            log_result = save_workout_log(
                sets_done=1,
                reps_done=log_reps,
                notes=notes,
                exercise_name=ex_type.value,
                user_id=user_id,
            )

        logger.info(
            "Analysis complete for %s. reps=%s score=%.1f pose_saved=%s workout_saved=%s",
            video_filename,
            total_reps,
            avg_score,
            pose_result.get("saved"),
            workout_result.get("saved"),
        )
        if pose_result.get("warning"):
            logger.warning("Pose persistence warning: %s", pose_result["warning"])
        if not pose_result.get("saved"):
            logger.error(
                "Failed to persist pose analysis for %s: %s",
                video_filename,
                pose_result.get("warning"),
            )

    except Exception:
        logger.exception("Error during video analysis for %s", video_filename)
    finally:
        try:
            os.remove(file_path)
            logger.info("Cleaned up temp file %s", file_path)
        except OSError as exc:
            logger.warning("Failed to clean up %s: %s", file_path, exc)
