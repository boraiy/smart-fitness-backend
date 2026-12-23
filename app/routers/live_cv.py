from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import time
from typing import Optional

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.security import AuthUser, get_optional_user, resolve_owner_id, websocket_user

from app.models.schemas import StandardResponse
from app.services.cv_engine import (
    FRONT_VIEW_EXERCISES,
    HOLD_EXERCISES,
    POSE_CONNECTIONS,
    ExerciseType,
    FormEvaluation,
    PoseAnalyzer,
    RepetitionState,
    generate_coach_summary,
    get_exercise_metadata,
    get_exercise_reference,
    parse_exercise_name,
    serialize_landmarks,
    serialize_landmarks_compact,
    serialize_landmarks_compact2,
    visible_connections,
)
from app.services.exercise_videos import get_cv_video_map
from app.services.persistence import save_pose_analysis, save_workout, save_workout_log

logger = logging.getLogger("live_cv")
router = APIRouter()

# compact levels: 0 = full legacy payload, 1 = compact dict landmarks +
# server connections (current mobile client), 2 = body-only [index,x,y]
# landmark arrays, no connections and no unused/static fields.
_COMPACT2_FIELDS = (
    "person_detected", "body_visible",
    "reps", "hold_seconds", "is_holding",
    "form_score", "average_form_score",
    "phase", "progress",
    "orientation", "orientation_mismatch",
    "coaching_tip", "audio_cue", "audio_priority",
    "tip_key", "faulty_joint", "has_mistake", "new_rep",
    "frame_width", "frame_height",
    "landmarks", "server_ms",
)


def parse_compact_level(value: object) -> int:
    """Normalize a compact flag from query/form/session callers.

    Accepts the legacy boolean spellings (``1``/``true`` -> 1,
    ``0``/``false``/empty -> 0) plus ``2``. Unknown values fall back to
    the full payload (0) rather than failing the session.
    """
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, int):
        return value if value in (0, 1, 2) else 0
    text = str(value or "").strip().lower()
    if text in ("1", "true", "yes", "on"):
        return 1
    if text == "2":
        return 2
    return 0


def downscale_frame(frame: np.ndarray) -> np.ndarray:
    """Cap frame size for inference (memory/CPU on free-tier instances)."""
    max_dim = max(160, get_settings().MAX_FRAME_DIMENSION)
    height, width = frame.shape[:2]
    longest = max(height, width)
    if longest <= max_dim:
        return frame
    scale = max_dim / float(longest)
    return cv2.resize(frame, (max(1, int(width * scale)), max(1, int(height * scale))),
                      interpolation=cv2.INTER_AREA)


class LiveWorkoutSession:
    """Stateful real-time session used by the WebSocket endpoint."""

    def __init__(
        self,
        exercise: ExerciseType | str,
        user_id: Optional[str] = None,
        lang: str = "en",
        compact: bool | int | str = False,
    ):
        if isinstance(exercise, ExerciseType):
            self.exercise_type = exercise
        else:
            resolved = parse_exercise_name(exercise)
            if resolved is None:
                raise ValueError(f"Unsupported exercise: {exercise}")
            self.exercise_type = resolved

        self.lang = lang if lang in ("ar", "en") else "en"
        self.compact_level = parse_compact_level(compact)
        self.compact = self.compact_level > 0  # legacy boolean view
        # Internal only (never sent): person | no_person | error | ...
        self.last_pose_status = "not_run"
        # Audio is played on the mobile device, never on the server.
        self.analyzer = PoseAnalyzer(enable_audio=False, lang=self.lang)
        self.rep_state = RepetitionState()
        self.evals: list[FormEvaluation] = []
        self.ts_ms = 0
        self.config = self.analyzer._REP_CONFIG[self.exercise_type]
        self.reference = get_exercise_reference(self.exercise_type)
        self.active_side = "left"
        self.last_time = time.time()
        self.start_time = time.time()
        self.last_coach_time = 0.0
        self.user_id = user_id

        self.frames_processed = 0
        self.last_frame_shape: Optional[tuple[int, int]] = None
        self.last_lm = None
        self.last_landmarks: list[dict] = []
        self.last_connections: list[list[int]] = []
        self.last_angles: dict[str, float] = {}
        self.last_left_angles: dict[str, float] = {}
        self.last_right_angles: dict[str, float] = {}
        self.last_orientation = "unknown"
        self.mistake_counts: dict[str, int] = {}
        self._last_hold_cue_sec = 0
        self._closed = False

    # ------------------------------------------------------------------
    def _decode_base64(self, base64_str: str) -> Optional[np.ndarray]:
        if not isinstance(base64_str, str) or not base64_str.strip():
            return None
        if "," in base64_str:
            base64_str = base64_str.split(",", 1)[1]
        # Reject oversized frames before allocating decode buffers.
        if len(base64_str) > get_settings().MAX_FRAME_BYTES * 4 // 3 + 1024:
            return None
        try:
            img_data = base64.b64decode(base64_str, validate=False)
            if len(img_data) > get_settings().MAX_FRAME_BYTES:
                return None
            nparr = np.frombuffer(img_data, np.uint8)
            frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            return downscale_frame(frame) if frame is not None else None
        except (binascii.Error, ValueError, TypeError):
            return None

    def process_base64_frame(self, base64_str: str) -> dict:
        frame = self._decode_base64(base64_str)
        if frame is None:
            return {"error": "Invalid or undecodable base64 frame"}
        return self.process_frame(frame)

    def process_bytes_frame(self, raw: bytes) -> dict:
        """Binary WS path: decode JPEG directly (no base64 round-trip)."""
        if not raw or len(raw) > get_settings().MAX_FRAME_BYTES:
            return {"error": "Invalid or undecodable binary frame"}
        frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            return {"error": "Invalid or undecodable binary frame"}
        return self.process_frame(downscale_frame(frame))

    def process_frame(self, frame: np.ndarray) -> dict:
        _t0 = time.perf_counter()
        if frame is None or frame.size == 0:
            return {"error": "Empty frame"}

        self.frames_processed += 1
        self.last_frame_shape = (int(frame.shape[0]), int(frame.shape[1]))

        now = time.time()
        dt_sec = max(now - self.last_time, 1e-6)
        self.last_time = now
        self.ts_ms += max(int(dt_sec * 1000), 1)

        lm = self.analyzer.extract_landmarks(frame, self.ts_ms)
        self.last_pose_status = self.analyzer.last_inference_status
        if lm is None and self.last_pose_status == "error":
            # Internal distinction only: the client still just sees
            # person_detected=false, no inference detail is leaked.
            logger.warning(
                "Pose inference error during %s session (frame %s); "
                "reporting no-person to client",
                self.exercise_type.value, self.frames_processed,
            )

        is_front = self.exercise_type in FRONT_VIEW_EXERCISES
        required_view = "front" if is_front else "side"

        result = {
            "person_detected": False,
            "body_visible": False,
            "reps": self.rep_state.rep_count,
            "hold_seconds": round(float(self.rep_state.hold_seconds), 1),
            "is_holding": self.rep_state.is_holding,
            "form_score": 0.0,
            "average_form_score": self.average_form_score,
            "form_feedback": None,
            "tips": [],
            "angles": {},
            "left_angles": {},
            "right_angles": {},
            "phase": self.rep_state.phase,
            "progress": round(float(self.rep_state.progress_pct), 1),
            "active_side": self.active_side,
            "orientation": "unknown",
            "required_view": required_view,
            "orientation_mismatch": False,
            "coaching_tip": "",
            "coaching_tip_ar": "",
            "coaching_tip_en": "",
            "audio_cue": "",
            "audio_priority": "low",
            "tip_key": "",
            "faulty_joint": "",
            "has_mistake": False,
            "new_rep": False,
            "exercise": self.exercise_type.value,
            "frame_width": int(frame.shape[1]),
            "frame_height": int(frame.shape[0]),
            "landmarks": [],
            "connections": [],
            "landmark_count": 0,
        }
        if self.compact_level == 0:
            # Static list: only the full payload carries it, and only
            # build it then (compact clients own their connections).
            result["pose_connections"] = [list(pair) for pair in POSE_CONNECTIONS]

        if lm is None:
            self.last_lm = None
            self.last_landmarks = []
            self.last_connections = []
            self.last_angles = {}
            self.last_left_angles = {}
            self.last_right_angles = {}
            no_person_tip = (
                "قف أمام الكاميرا لبدء التحليل"
                if self.lang == "ar"
                else "Stand in front of the camera to begin tracking"
            )
            result["tips"].append(no_person_tip)
            return self._finalize(result, _t0)

        result["person_detected"] = True
        orientation = self.analyzer.detect_orientation(lm)
        result["orientation"] = orientation
        self.last_orientation = orientation
        self.last_lm = lm

        if self.compact_level == 2:
            # Body-only [index, x, y] arrays; the client draws its static
            # body connections. Full serialization happens once, at
            # persist time, from last_lm — not on every frame.
            result["landmarks"] = serialize_landmarks_compact2(lm)
            result["landmark_count"] = len(result["landmarks"])
            self.last_landmarks = []
            self.last_connections = []
        elif self.compact_level == 1:
            # Current mobile client: compact dict landmarks plus the
            # server-filtered visible connections it draws from.
            result["landmarks"] = serialize_landmarks_compact(lm)
            result["connections"] = visible_connections(lm)
            result["landmark_count"] = len(result["landmarks"])
            self.last_landmarks = []
            self.last_connections = []
        else:
            # Exact normalized coordinates plus pixel coordinates for the
            # source frame, so any client can render without guessing
            # the aspect ratio.
            serialized = serialize_landmarks(lm, frame.shape)
            connections = visible_connections(lm)
            self.last_landmarks = serialized
            self.last_connections = connections
            result["landmarks"] = serialized
            result["connections"] = connections
            result["landmark_count"] = len(serialized)

        left_angles = right_angles = None
        if is_front:
            self.active_side = "both"
            left_angles = self.analyzer.extract_features(lm, self.exercise_type, "left")
            right_angles = self.analyzer.extract_features(lm, self.exercise_type, "right")
            if left_angles and right_angles:
                angles = {
                    k: (left_angles[k] + right_angles[k]) / 2.0
                    for k in left_angles
                    if k in right_angles
                }
            elif left_angles:
                angles = left_angles
            elif right_angles:
                angles = right_angles
            else:
                detected_side = self.analyzer.detect_active_side(lm, self.exercise_type)
                angles = self.analyzer.extract_features(lm, self.exercise_type, detected_side)
                if angles is not None:
                    self.active_side = detected_side
        else:
            self.active_side = self.analyzer.detect_active_side(lm, self.exercise_type)
            angles = self.analyzer.extract_features(lm, self.exercise_type, self.active_side)
            if angles is None:
                alt_side = "right" if self.active_side == "left" else "left"
                alt_angles = self.analyzer.extract_features(lm, self.exercise_type, alt_side)
                if alt_angles is not None:
                    self.active_side = alt_side
                    angles = alt_angles

        result["active_side"] = self.active_side

        if angles is None:
            result["body_visible"] = False
            if orientation == "front" and not is_front:
                vis_ar = "قف بالجنب وابتعد قليلاً ليظهر جسمك بالكامل"
                vis_en = "Stand sideways & step back so your full body is visible"
            else:
                vis_ar = "ابتعد قليلاً ليظهر الكتف والكوع والحوض بوضوح"
                vis_en = "Step back so shoulder, elbow & hip are clearly visible"
            vis_tip = vis_ar if self.lang == "ar" else vis_en
            result["tips"].append(vis_tip)
            result["coaching_tip_ar"] = vis_ar
            result["coaching_tip_en"] = vis_en
            result["coaching_tip"] = vis_tip
            result["audio_cue"] = vis_tip
            result["audio_priority"] = "normal"
            return self._finalize(result, _t0)

        result["body_visible"] = True
        rounded_angles = {k: round(float(v), 2) for k, v in angles.items()}
        self.last_angles = rounded_angles
        if self.compact_level < 2:
            result["angles"] = rounded_angles
        # left/right angles are kept for persist; only the full payload
        # sends them per frame (compact=1 already stripped them).
        self.last_left_angles = (
            {k: round(float(v), 2) for k, v in left_angles.items()}
            if left_angles else {}
        )
        self.last_right_angles = (
            {k: round(float(v), 2) for k, v in right_angles.items()}
            if right_angles else {}
        )
        if self.compact_level == 0:
            result["left_angles"] = self.last_left_angles
            result["right_angles"] = self.last_right_angles

        primary = self.config["primary"]
        p_angle = angles.get(primary, 180.0)

        orientation_mismatch = False
        if is_front:
            if orientation == "side":
                orientation_mismatch = True
                ori_ar = "يرجى مواجهة الكاميرا مباشرة ليظهر جسمك بوضوح"
                ori_en = "Please face the camera directly (Front View)"
                ori_tip = ori_ar if self.lang == "ar" else ori_en
                result["tips"].append(ori_tip)
                result["coaching_tip_ar"] = ori_ar
                result["coaching_tip_en"] = ori_en
                result["coaching_tip"] = ori_tip
                result["tip_key"] = "orientation_front"
        elif orientation == "front":
            orientation_mismatch = True
            ori_ar = "يرجى الوقوف بالجنب للكاميرا لتتبع الحركة بدقة"
            ori_en = "Stand sideways (Side View) for accurate arm tracking"
            ori_tip = ori_ar if self.lang == "ar" else ori_en
            result["tips"].append(ori_tip)
            result["coaching_tip_ar"] = ori_ar
            result["coaching_tip_en"] = ori_en
            result["coaching_tip"] = ori_tip
            result["tip_key"] = "orientation_side"
        result["orientation_mismatch"] = orientation_mismatch

        live_tips: list[tuple[str, str]] = []
        if self.exercise_type == ExerciseType.PLANK:
            live_tips = self.analyzer.coach_plank(lm, angles, self.active_side, self.rep_state)
        elif self.exercise_type == ExerciseType.WALL_SIT:
            live_tips = self.analyzer.coach_wall_sit(lm, angles, self.active_side, self.rep_state)
        elif now - self.last_coach_time >= 0.5:
            self.last_coach_time = now
            coach_dispatch = {
                ExerciseType.BICEP_CURL: self.analyzer.coach_bicep_curl,
                ExerciseType.HAMMER_CURL: self.analyzer.coach_hammer_curl,
                ExerciseType.SQUAT: self.analyzer.coach_squat,
                ExerciseType.LUNGE: self.analyzer.coach_lunge,
                ExerciseType.GLUTE_BRIDGE: self.analyzer.coach_glute_bridge,
                ExerciseType.PUSH_UP: self.analyzer.coach_push_up,
                ExerciseType.CHEST_FLY: self.analyzer.coach_chest_fly,
                ExerciseType.SUPERMAN: self.analyzer.coach_superman,
                ExerciseType.BENT_OVER_ROW: self.analyzer.coach_bent_over_row,
                ExerciseType.SHOULDER_PRESS: self.analyzer.coach_shoulder_press,
                ExerciseType.LATERAL_RAISE: self.analyzer.coach_lateral_raise,
                ExerciseType.DIPS: self.analyzer.coach_dips,
                ExerciseType.OVERHEAD_TRICEP: self.analyzer.coach_overhead_tricep,
                ExerciseType.LEG_RAISE: self.analyzer.coach_leg_raise,
            }
            coach_fn = coach_dispatch.get(self.exercise_type)
            if coach_fn is not None:
                live_tips = coach_fn(lm, angles, self.active_side, self.rep_state)

        if live_tips:
            tip_info = self.analyzer.get_coaching_dict(live_tips[0])
            tip_key = tip_info["key"]
            result["tip_key"] = tip_key
            result["coaching_tip_ar"] = tip_info["ar"]
            result["coaching_tip_en"] = tip_info["en"]
            result["coaching_tip"] = tip_info["ar"] if self.lang == "ar" else tip_info["en"]

            if tip_key and tip_key not in ("orientation_front", "orientation_side"):
                self.mistake_counts[tip_key] = self.mistake_counts.get(tip_key, 0) + 1
                result["has_mistake"] = True
                if any(x in tip_key for x in ("wrist", "lateral_wrists_high")):
                    result["faulty_joint"] = "wrist"
                elif any(x in tip_key for x in ("knee", "depth", "lunge", "squat", "feet", "knees")):
                    result["faulty_joint"] = "knee"
                elif any(x in tip_key for x in ("hip", "sag", "pike", "arch", "lean", "bridge", "torso", "superman_lift", "bottom", "vertical")):
                    result["faulty_joint"] = "hip"
                elif any(x in tip_key for x in ("elbow", "swing", "curl", "extend", "dips", "fly_elbow", "fly_lockout", "tricep", "arm_vertical")):
                    result["faulty_joint"] = "elbow"
                elif any(x in tip_key for x in ("shoulder", "press", "asym", "lateral", "shrug", "fly_overstretch")):
                    result["faulty_joint"] = "shoulder"
                elif any(x in tip_key for x in ("neck", "head")):
                    result["faulty_joint"] = "neck"
                else:
                    result["faulty_joint"] = "body"

            for tip in live_tips:
                tip_str = (
                    self.analyzer.get_tip_text(tip)
                    if isinstance(tip, tuple)
                    else str(tip)
                )
                if tip_str and tip_str not in result["tips"]:
                    result["tips"].append(tip_str)

        if len(self.evals) > 500:
            self.evals = self.evals[-500:]
        new_rep = self.analyzer._update_rep(
            self.rep_state,
            p_angle,
            angles,
            self.config,
            self.reference,
            self.evals,
            self.exercise_type,
            dt_sec=dt_sec,
        )

        result["new_rep"] = new_rep
        result["reps"] = self.rep_state.rep_count
        result["hold_seconds"] = round(float(self.rep_state.hold_seconds), 1)
        result["is_holding"] = self.rep_state.is_holding
        result["phase"] = self.rep_state.phase
        result["progress"] = round(float(self.rep_state.progress_pct), 1)
        result["average_form_score"] = self.average_form_score

        if self.evals:
            latest = self.evals[-1]
            result["form_score"] = round(latest.form_score, 1)
            result["form_feedback"] = latest.feedback
        else:
            result["form_score"] = 0.0

        if new_rep and result["tips"]:
            # A freshly completed rep is a natural moment for one correction.
            result["tips"] = result["tips"][:1]

        # Build concise voice-ready audio_cue for mobile TTS
        if result["has_mistake"] and result["coaching_tip"]:
            result["audio_cue"] = result["coaching_tip"]
            result["audio_priority"] = "high"
        elif orientation_mismatch and result["coaching_tip"]:
            result["audio_cue"] = result["coaching_tip"]
            result["audio_priority"] = "high"
        elif new_rep:
            rep_n = self.rep_state.rep_count
            if self.lang == "ar":
                result["audio_cue"] = f"عدة {rep_n}، ممتاز" if rep_n % 5 == 0 else f"عدة {rep_n}"
            else:
                result["audio_cue"] = f"Rep {rep_n}, great job!" if rep_n % 5 == 0 else f"Rep {rep_n}"
            result["audio_priority"] = "normal"
        elif self.exercise_type in HOLD_EXERCISES and self.rep_state.is_holding:
            whole_sec = int(self.rep_state.hold_seconds)
            if whole_sec >= 5 and whole_sec % 5 == 0 and whole_sec > self._last_hold_cue_sec:
                self._last_hold_cue_sec = whole_sec
                result["audio_cue"] = (
                    f"{whole_sec} ثواني، استمر"
                    if self.lang == "ar"
                    else f"{whole_sec} seconds, keep holding"
                )
                result["audio_priority"] = "normal"

        return self._finalize(result, _t0)

    def _finalize(self, result: dict, t0: float) -> dict:
        result["server_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        if self.compact_level == 2:
            # Exact compact=2 shape: only fields the current client uses,
            # coaching_tip in the session language only, tips only when
            # there is one. Landmarks are already body-only arrays.
            compact_result = {
                key: result[key] for key in _COMPACT2_FIELDS if key in result
            }
            if result.get("tips"):
                compact_result["tips"] = result["tips"][:1]
            return compact_result
        if self.compact_level == 1:
            for key in ("pose_connections", "left_angles", "right_angles",
                        "form_feedback", "coaching_tip_ar", "coaching_tip_en"):
                result.pop(key, None)
            if result.get("tips"):
                result["tips"] = result["tips"][:1]
        return result

    @property
    def average_form_score(self) -> float:
        if not self.evals:
            return 0.0
        return round(float(np.mean([ev.form_score for ev in self.evals])), 1)

    # ------------------------------------------------------------------
    def persist(self) -> dict:
        """Save the completed session using the real schema.

        Nothing is written when no repetition/hold was recorded.  That avoids
        creating empty workout records just because a client opened the camera.
        """
        is_hold = self.exercise_type in HOLD_EXERCISES
        total = int(self.rep_state.rep_count)
        hold_seconds = round(float(self.rep_state.hold_seconds), 2)
        if (is_hold and hold_seconds <= 0.0) or (not is_hold and total <= 0):
            return {"saved": False, "reason": "No repetitions recorded"}

        duration_seconds = max(1, int(round(time.time() - self.start_time)))
        duration_minutes = max(1, int(np.ceil(duration_seconds / 60.0)))
        exercise_label = self.exercise_type.value.replace("_", " ").title()
        coach_summary = generate_coach_summary(
            self.exercise_type,
            self.rep_state,
            self.evals,
            self.mistake_counts,
            lang=self.lang,
        )

        if is_hold:
            score = float(coach_summary.get("avg_score", 100.0 if hold_seconds > 0 else 0.0))
            feedback = (
                f"{exercise_label} held for {int(hold_seconds)} seconds with "
                f"posture checks at {self.frames_processed} frames."
            )
            count_for_log = max(1, int(round(hold_seconds)))
            summary_metric = f"{int(hold_seconds)} seconds"
        else:
            score = self.average_form_score
            feedback = (
                self.evals[-1].feedback
                if self.evals
                else f"Completed {total} repetitions. Form trajectory was not fully captured."
            )
            count_for_log = total
            summary_metric = f"{total} reps"

        notes = (
            f"Live Camera Session: {summary_metric} "
            f"| Form Score: {score:.1f}% ({exercise_label})"
        )

        # Compact sessions skip full per-frame serialization; build the
        # persisted landmarks/connections once here from the last pose.
        persist_landmarks = self.last_landmarks
        persist_connections = self.last_connections
        if self.last_lm is not None and not persist_landmarks:
            frame_shape = (
                (*self.last_frame_shape, 3) if self.last_frame_shape else None
            )
            persist_landmarks = serialize_landmarks(self.last_lm, frame_shape)
            persist_connections = visible_connections(self.last_lm)

        pose_result = save_pose_analysis(
            exercise_name=self.exercise_type.value,
            score=score,
            feedback=feedback,
            landmarks=persist_landmarks,
            connections=persist_connections,
            angles=self.last_angles,
            evaluations=[
                {
                    "form_score": round(ev.form_score, 2),
                    "is_correct": ev.is_correct,
                    "feedback": ev.feedback,
                    "dtw_distance": round(ev.dtw_distance, 4)
                    if np.isfinite(ev.dtw_distance)
                    else None,
                }
                for ev in self.evals
            ],
            orientation=self.last_orientation,
            active_side=self.active_side,
            reps=total,
            duration_seconds=duration_seconds,
            source="live_camera",
            user_id=self.user_id,
            hold_seconds=hold_seconds,
            left_angles=self.last_left_angles,
            right_angles=self.last_right_angles,
            mistakes=self.mistake_counts,
            coach_summary=coach_summary,
            lang=self.lang,
        )
        workout_result = save_workout(
            name=f"{exercise_label} - Live CV",
            description=(
                f"Completed {summary_metric} with {score:.1f}% form score via AI Camera."
            ),
            duration_minutes=duration_minutes,
            user_id=self.user_id,
        )
        log_result = save_workout_log(
            sets_done=1,
            reps_done=count_for_log,
            notes=notes,
            exercise_name=self.exercise_type.value,
            user_id=self.user_id,
        )

        saved = bool(
            pose_result.get("saved")
            and workout_result.get("saved")
            and log_result.get("saved")
        )
        saved_components = sum(
            1
            for result in (pose_result, workout_result, log_result)
            if result.get("saved")
        )
        warnings = [
            result["warning"]
            for result in (pose_result, workout_result, log_result)
            if result.get("warning")
        ]
        return {
            "saved": saved,
            "partial": 0 < saved_components < 3,
            "saved_components": saved_components,
            "total_components": 3,
            "warnings": warnings,
            "reps": total,
            "hold_seconds": hold_seconds,
            "duration_seconds": duration_seconds,
            "coach_summary": coach_summary,
            "pose_analysis": pose_result,
            "workout": workout_result,
            "workout_log": log_result,
        }

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.analyzer.release()
        except Exception:
            logger.debug("Analyzer release failed", exc_info=True)


class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> bool:
        if len(self.active_connections) >= max(1, get_settings().MAX_WS_CONNECTIONS):
            await websocket.close(code=1013)  # try again later
            return False
        await websocket.accept()
        self.active_connections.append(websocket)
        return True

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)


manager = ConnectionManager()


def _supported_exercises() -> list[str]:
    # Enum aliases are intentionally excluded from the public list.
    return [exercise.name for exercise in ExerciseType]


@router.get("/exercises", response_model=StandardResponse[list[dict]], summary="List all 16 supported CV exercises")
async def get_supported_exercises():
    """Return bilingual metadata for all 16 supported CV exercises."""
    items = get_exercise_metadata()
    return StandardResponse(
        success=True,
        message=f"Retrieved {len(items)} supported CV exercises.",
        data=items,
    )


@router.get("/info", summary="Real-Time WebSocket Guide & Supported Exercises")
async def get_realtime_info(request: Request):
    """Documentation and contract for the real-time tracking WebSocket."""
    settings = get_settings()
    if settings.PUBLIC_BASE_URL:
        base = settings.PUBLIC_BASE_URL.rstrip("/")
    else:
        base = str(request.base_url).rstrip("/")
    ws_base = ("wss://" + base[len("https://"):]) if base.startswith("https://") else \
        ("ws://" + base[len("http://"):]) if base.startswith("http://") else base
    return {
        "success": True,
        "protocol": "WebSocket",
        "websocket_url": f"{ws_base}/api/v1/live/ws/track/{{exercise_name}}",
        "websocket_auth": "Authorization: Bearer <access_token> header, or ?access_token= for clients that cannot set headers. Guest demo allowed unless ALLOW_ANONYMOUS_DEMO=false.",
        "max_frame_bytes": settings.MAX_FRAME_BYTES,
        "max_frame_dimension": settings.MAX_FRAME_DIMENSION,
        "supported_exercises": _supported_exercises(),
        "video_urls": get_cv_video_map(),
        "exercises_endpoint": "/api/v1/live/exercises",
        "image_endpoint": "/api/v1/live/analyze-frame",
        "request": {
            "text": {"frame": "<base64_encoded_jpeg_or_png_string>"},
            "binary": "Raw JPEG/PNG bytes are also accepted.",
        },
        "response_fields": [
            "person_detected",
            "body_visible",
            "reps",
            "hold_seconds",
            "is_holding",
            "form_score",
            "average_form_score",
            "tips",
            "coaching_tip",
            "coaching_tip_ar",
            "coaching_tip_en",
            "audio_cue",
            "audio_priority",
            "tip_key",
            "faulty_joint",
            "has_mistake",
            "new_rep",
            "angles",
            "left_angles",
            "right_angles",
            "phase",
            "progress",
            "active_side",
            "orientation",
            "required_view",
            "orientation_mismatch",
            "landmarks",
            "connections",
            "pose_connections",
            "frame_width",
            "frame_height",
        ],
        "landmark_fields": ["index", "name", "x", "y", "z", "visibility", "x_px", "y_px"],
        "compact_modes": {
            "0": "Full legacy payload (default).",
            "1": "Compact dict landmarks + server visible connections; "
                 "no pose_connections/left_angles/right_angles/form_feedback "
                 "or bilingual coaching tips.",
            "2": "Body-only landmarks as [index, x, y] arrays (indices "
                 "11-16 and 23-32, normalized, 3 decimals), no connections "
                 "or unused fields; tips only when present. The client "
                 "draws its static body connections for those indices.",
        },
        "message": (
            "Send base64 JPEG/PNG frames over WebSocket to receive real-time "
            "biomechanical analysis and draw the skeleton from `landmarks` + "
            "`connections`."
        ),
    }


@router.post("/analyze-frame", response_model=StandardResponse[dict])
async def analyze_frame(
    image: UploadFile = File(...),
    exercise_type: str = Form("BICEP_CURL"),
    include_overlay: bool = Form(False),
    user_id: Optional[str] = Form(None),
    lang: str = Form("en"),
    compact: str = Form("0"),
    user: Optional[AuthUser] = Depends(get_optional_user),
):
    """Analyze a single uploaded image and optionally return an annotated JPEG.

    This endpoint never invents landmarks: if MediaPipe does not find a person,
    `person_detected` is false and the landmark list is empty.
    """
    exercise = parse_exercise_name(exercise_type)
    if exercise is None:
        return StandardResponse(
            success=False,
            message=f"Unsupported exercise '{exercise_type}'.",
            error="unsupported_exercise",
            data={"supported_exercises": _supported_exercises()},
        )

    raw = await image.read(get_settings().MAX_FRAME_BYTES + 1)
    if not raw:
        return StandardResponse(success=False, message="Empty image upload.", error="empty_image")
    if len(raw) > get_settings().MAX_FRAME_BYTES:
        return StandardResponse(success=False, message="Image exceeds the frame size limit.", error="frame_too_large")

    nparr = np.frombuffer(raw, np.uint8)
    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if frame is not None:
        frame = downscale_frame(frame)
    if frame is None:
        return StandardResponse(
            success=False,
            message="Uploaded file is not a decodable image.",
            error="invalid_image",
        )

    session = LiveWorkoutSession(
        exercise, user_id=resolve_owner_id(user, user_id), lang=lang,
        compact=compact,
    )
    try:
        result = await run_in_threadpool(session.process_frame, frame)
        if result.get("error"):
            return StandardResponse(success=False, message=result["error"], error=result["error"])

        if include_overlay:
            annotated = frame.copy()
            if session.last_lm is not None:
                session.analyzer._draw_skeleton(annotated, session.last_lm)
                if session.active_side == "both":
                    for side_name, side_angles in (
                        ("left", session.last_left_angles),
                        ("right", session.last_right_angles),
                    ):
                        if side_angles:
                            jmap = session.analyzer._JOINTS.get(exercise, {}).get(side_name, {})
                            for name, (_, joint_index, _) in jmap.items():
                                if name in side_angles:
                                    session.analyzer._draw_angle_on_joint(
                                        annotated,
                                        session.last_lm,
                                        joint_index,
                                        side_angles[name],
                                    )
                elif session.last_angles:
                    jmap = session.analyzer._JOINTS.get(exercise, {}).get(
                        session.active_side, {}
                    )
                    for name, (_, joint_index, _) in jmap.items():
                        if name in session.last_angles:
                            session.analyzer._draw_angle_on_joint(
                                annotated,
                                session.last_lm,
                                joint_index,
                                session.last_angles[name],
                            )
            ok, buffer = cv2.imencode(
                ".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 85]
            )
            if ok:
                result["annotated_image_base64"] = base64.b64encode(buffer).decode("ascii")
                result["annotated_image_mime"] = "image/jpeg"

        return StandardResponse(
            success=True,
            message=(
                "Pose detected and analyzed."
                if result.get("person_detected")
                else "No person detected in the image."
            ),
            data=result,
        )
    finally:
        session.close()


@router.websocket("/ws/track/{exercise_name}")
async def websocket_tracking(
    websocket: WebSocket,
    exercise_name: str,
    user_id: Optional[str] = Query(default=None),
    lang: str = Query(default="en"),
    # String so legacy compact=1/true and new compact=2 both parse.
    compact: str = Query(default="0"),
):
    """WebSocket endpoint for real-time exercise tracking.

    Auth: Bearer header or ?access_token=. Guests may demo (claimed user_id
    ignored) unless ALLOW_ANONYMOUS_DEMO=false. Inference runs in a thread
    pool; while a frame is processing only the latest pending frame is kept
    (stale frames are dropped instead of queueing up latency).
    """
    exercise = parse_exercise_name(exercise_name)
    try:
        user = await run_in_threadpool(websocket_user, websocket)
        owner_id = resolve_owner_id(user, user_id)
    except HTTPException as exc:
        await websocket.close(code=4401 if exc.status_code == 401 else 4403)
        return

    if not await manager.connect(websocket):
        return

    if exercise is None:
        await websocket.send_json({
            "error": f"Unsupported exercise '{exercise_name}'",
            "supported_exercises": _supported_exercises(),
        })
        await websocket.close(code=1008)
        manager.disconnect(websocket)
        return

    session = LiveWorkoutSession(exercise, user_id=owner_id, lang=lang, compact=compact)
    settings = get_settings()
    deadline = time.monotonic() + max(60, settings.MAX_WS_SESSION_SECONDS)
    latest: dict[str, object] = {"frame": None}
    frame_ready = asyncio.Event()
    disconnected = asyncio.Event()

    async def receiver() -> None:
        try:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    break
                frame_data = None
                if message.get("text") is not None:
                    data = message["text"]
                    if len(data) > settings.MAX_FRAME_BYTES * 2:
                        await websocket.send_json({"error": "Frame too large"})
                        continue
                    try:
                        payload = json.loads(data)
                        if isinstance(payload, dict) and payload.get("type") == "ping":
                            await websocket.send_json({"type": "pong"})
                            continue
                        frame_data = payload.get("frame", "") if isinstance(payload, dict) else data
                    except json.JSONDecodeError:
                        frame_data = data
                elif message.get("bytes"):
                    if len(message["bytes"]) > settings.MAX_FRAME_BYTES:
                        await websocket.send_json({"error": "Frame too large"})
                        continue
                    frame_data = message["bytes"]  # binary: no base64 hop
                if frame_data:
                    latest["frame"] = frame_data  # drop stale pending frame
                    frame_ready.set()
        except Exception:
            pass
        finally:
            disconnected.set()
            frame_ready.set()

    receiver_task = asyncio.create_task(receiver())
    try:
        while not disconnected.is_set():
            if time.monotonic() > deadline or session.frames_processed >= settings.MAX_WS_FRAMES:
                await websocket.send_json({"error": "Session limit reached; please reconnect."})
                break
            try:
                await asyncio.wait_for(frame_ready.wait(), timeout=30)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "ping"})
                continue
            frame_ready.clear()
            frame_data, latest["frame"] = latest["frame"], None
            if not frame_data:
                continue
            try:
                if isinstance(frame_data, (bytes, bytearray)):
                    result = await run_in_threadpool(session.process_bytes_frame, bytes(frame_data))
                else:
                    result = await run_in_threadpool(session.process_base64_frame, frame_data)
            except Exception:
                logger.exception("Frame processing failed")
                result = {"error": "Frame processing failed; the session is still active."}
            if disconnected.is_set():
                break
            await websocket.send_json(result)
    except WebSocketDisconnect:
        logger.info("Client disconnected from %s after %s frames.",
                    exercise.value, session.frames_processed)
    except Exception:
        logger.exception("WebSocket session ended unexpectedly")
    finally:
        receiver_task.cancel()
        manager.disconnect(websocket)
        try:
            persistence = await run_in_threadpool(session.persist)
            if persistence.get("saved"):
                logger.info("Saved live session: %s", persistence.get("pose_analysis", {}).get("id"))
            elif persistence.get("partial"):
                logger.warning("Live session partially saved (%s/3): %s",
                               persistence.get("saved_components"), persistence.get("warnings"))
            else:
                logger.info("Live session not saved: %s", persistence.get("reason"))
        except Exception:
            logger.exception("Failed to persist live session")
        finally:
            session.close()
            try:
                await websocket.close()
            except Exception:
                pass
