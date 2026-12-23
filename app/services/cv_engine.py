"""
cv_engine.py — Real-Time Fitness Tracking CV Module  (v4)
=========================================================
- Auto-detects which body side is visible & tracks only that side
- Uses 2D angles (x,y) for side-view accuracy (z from MediaPipe is noisy)
- Rich contextual voice coaching (specific form corrections)
- Automatic rep counting with real-time feedback

Dependencies:
    pip install mediapipe opencv-python numpy fastdtw scipy pyttsx3
"""

from __future__ import annotations

import logging
import os
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["GLOG_minloglevel"] = "2"
os.environ["MEDIAPIPE_DISABLE_GPU"] = "1"
import queue
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np

# MediaPipe / FastDTW / SciPy are imported lazily on first inference so that
# importing this module (health, exercise catalog) stays light on 512 MB
# free-tier instances. They are only needed when a frame is analyzed.
_mp = None


def _load_mediapipe():
    global _mp
    if _mp is None:
        import mediapipe as mp
        _mp = mp
    return _mp

# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("cv_engine")

# TTS
try:
    import pyttsx3
    _HAS_TTS = True
except ImportError:
    _HAS_TTS = False

# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------
_MODEL_DIR = Path(__file__).parent / "models"
_MODEL_VARIANTS = ("lite", "full")


def pose_model_variant() -> str:
    variant = os.environ.get("POSE_MODEL_VARIANT", "lite").strip().lower()
    return variant if variant in _MODEL_VARIANTS else "lite"


def _model_path(variant: str | None = None) -> Path:
    return _MODEL_DIR / f"pose_landmarker_{variant or pose_model_variant()}.task"


_MODEL_PATH = _model_path("full")

# ---------------------------------------------------------------------------
# Landmark indices
# ---------------------------------------------------------------------------
LM = {
    "NOSE":        0,
    "L_EAR":       7,  "R_EAR":       8,
    "L_SHOULDER": 11, "R_SHOULDER": 12,
    "L_ELBOW":    13, "R_ELBOW":    14,
    "L_WRIST":    15, "R_WRIST":    16,
    "L_HIP":      23, "R_HIP":      24,
    "L_KNEE":     25, "R_KNEE":     26,
    "L_ANKLE":    27, "R_ANKLE":    28,
    "L_HEEL":     29, "R_HEEL":     30,
    "L_FOOT":     31, "R_FOOT":     32,
}

# Canonical MediaPipe BlazePose landmark names (33 points).
POSE_LANDMARK_NAMES = [
    "nose", "left_eye_inner", "left_eye", "left_eye_outer",
    "right_eye_inner", "right_eye", "right_eye_outer",
    "left_ear", "right_ear", "mouth_left", "mouth_right",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_pinky", "right_pinky",
    "left_index", "right_index", "left_thumb", "right_thumb",
    "left_hip", "right_hip", "left_knee", "right_knee",
    "left_ankle", "right_ankle", "left_heel", "right_heel",
    "left_foot_index", "right_foot_index",
]

# Full canonical skeleton: face, torso, arms (including hands) and legs.
POSE_CONNECTIONS = [
    # face
    (0, 1), (1, 2), (2, 3), (3, 7),
    (0, 4), (4, 5), (5, 6), (6, 8),
    (9, 10),
    # arms / hands
    (11, 12), (11, 13), (13, 15), (15, 17), (15, 19), (15, 21),
    (17, 19),
    (12, 14), (14, 16), (16, 18), (16, 20), (16, 22),
    (18, 20),
    # torso
    (11, 23), (12, 24), (23, 24),
    # legs / feet
    (23, 25), (25, 27), (27, 29), (29, 31), (27, 31),
    (24, 26), (26, 28), (28, 30), (30, 32), (28, 32),
]

# Backwards-compatible private alias used by the rest of the codebase.
_POSE_CONNECTIONS = POSE_CONNECTIONS


def _ensure_model(variant: str | None = None) -> str:
    variant = variant if variant in _MODEL_VARIANTS else pose_model_variant()
    path = _model_path(variant)
    if path.exists():
        return str(path)
    _MODEL_DIR.mkdir(parents=True, exist_ok=True)
    url = (
        "https://storage.googleapis.com/mediapipe-models/"
        f"pose_landmarker/pose_landmarker_{variant}/float16/latest/"
        f"pose_landmarker_{variant}.task"
    )
    try:
        # Download the requested variant first. In particular, do not let
        # the bundled full model shadow lite on Railway: that silently
        # negated the lite speedup. Full is only an offline fallback.
        tmp_path = path.with_suffix(".task.tmp")
        urllib.request.urlretrieve(url, str(tmp_path))
        tmp_path.replace(path)
    except Exception as e:
        if variant == "lite" and _model_path("full").exists():
            logger.warning("Lite pose model download failed; using full fallback")
            return str(_model_path("full"))
        raise RuntimeError(f"Pose landmarker model unavailable: {e}") from e
    return str(path)


def _safe_vis(p, default: float = 1.0) -> float:
    """Safely extract landmark visibility as float, falling back to presence or 1.0."""
    if p is None:
        return default
    v = getattr(p, "visibility", None)
    if v is None:
        v = getattr(p, "presence", None)
    if v is None:
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def serialize_landmarks(landmarks, frame_shape=None) -> list[dict]:
    """Convert MediaPipe landmarks into JSON-safe dicts.

    Normalized coordinates (x/y/z) are always returned exactly as produced by
    MediaPipe.  When the source frame size is known, pixel coordinates are
    added so a client can draw without guessing the aspect ratio.
    """
    if not landmarks:
        return []

    height = width = None
    if frame_shape is not None and len(frame_shape) >= 2:
        height, width = int(frame_shape[0]), int(frame_shape[1])

    serialized = []
    for index, landmark in enumerate(landmarks):
        vis = _safe_vis(landmark, 1.0)
        item = {
            "index": index,
            "name": (
                POSE_LANDMARK_NAMES[index]
                if index < len(POSE_LANDMARK_NAMES)
                else f"landmark_{index}"
            ),
            "x": round(float(landmark.x), 6),
            "y": round(float(landmark.y), 6),
            "z": round(float(getattr(landmark, "z", 0.0)), 6),
            "visibility": round(vis, 4),
        }
        if width and height:
            item["x_px"] = round(float(landmark.x) * width, 2)
            item["y_px"] = round(float(landmark.y) * height, 2)
        serialized.append(item)
    return serialized


def serialize_landmarks_compact(landmarks) -> list[dict]:
    """Only fields the mobile skeleton needs (about 1/3 the JSON bytes)."""
    if not landmarks:
        return []
    return [
        {
            "index": index,
            "x": round(float(landmark.x), 4),
            "y": round(float(landmark.y), 4),
            "visibility": round(_safe_vis(landmark, 1.0), 3),
        }
        for index, landmark in enumerate(landmarks)
    ]


# Body-only landmarks the skeleton is drawn from: shoulders/elbows/wrists
# (11-16) and hips/knees/ankles/heels/feet (23-32). Face and hand points
# are never drawn by the client, so compact=2 does not send them.
BODY_LANDMARK_INDICES = tuple(range(11, 17)) + tuple(range(23, 33))


def serialize_landmarks_compact2(landmarks) -> list[list]:
    """compact=2 landmarks: ``[index, x, y]`` arrays, body-only, 3 decimals.

    The client owns the static body connections for these indices, so no
    connection list is sent per frame. Coordinates stay normalized (0-1),
    exactly as MediaPipe produced them, rounded to 3 decimals (sub-pixel
    at any phone resolution).
    """
    if not landmarks:
        return []
    return [
        [index, round(float(landmarks[index].x), 3),
         round(float(landmarks[index].y), 3)]
        for index in BODY_LANDMARK_INDICES
        if index < len(landmarks)
    ]


def visible_connections(landmarks, visibility_threshold: float = 0.15) -> list[list[int]]:
    """Return canonical connections whose two endpoints are actually visible."""
    if not landmarks:
        return []
    connections = []
    for start, end in POSE_CONNECTIONS:
        if start >= len(landmarks) or end >= len(landmarks):
            continue
        if (
            _safe_vis(landmarks[start], 1.0) >= visibility_threshold
            and _safe_vis(landmarks[end], 1.0) >= visibility_threshold
        ):
            connections.append([start, end])
    return connections


# ===================================================================
# Audio Feedback
# ===================================================================
VOICE_PHRASES = {
    # Natural, realistic male human gym coach counts every 2 reps (2, 4, 6, 8, 10...)
    "rep_2": {"ar": "عاش يا بطل! عدتين بمستوى ممتاز، كمّل بنفس الثبات.", "en": "Two solid reps! Great rhythm, keep it tight."},
    "rep_4": {"ar": "أربع عدات حديد! تنفّس بانتظام وظبط الإيقاع، ولا توقف.", "en": "Four clean reps, strong power! Breathe and maintain form."},
    "rep_6": {"ar": "ست عدات نار! قوة وتركيز عالي، المدى الحركي كامل كدا.", "en": "Six reps down! Excellent depth and control, keep pushing!"},
    "rep_8": {"ar": "تمان عدات أبطال! وحش.. كمل لآخر نفس ولا تستسلم!", "en": "Eight reps! Heroic stamina, don't let up now!"},
    "rep_10": {"ar": "عشرة كاملين عاش يا وحش! فورمة وبطولة، إنهاء قوي!", "en": "Ten complete reps! Championship form, finish strong!"},
    "rep_even": {"ar": "{num} عدات احترافية! أداء أسطوري، واصل يا كابتن!", "en": "{num} reps! Professional execution, stay locked in!"},
    "rep_mistake": {"ar": "انتبه! العدة اللي فاتت مداها الحركي ناقص، ركّز على العمق المطلوب.", "en": "Watch out! Last rep had incomplete range, focus on hitting full depth."},

    # Welcome / Setup
    "welcome_front": {
        "ar": "أهلاً بك يا بطل! اقف في مواجهة الكاميرا مباشرة، وابدأ أول ما تكون جاهز.",
        "en": "Welcome coach! Please face the camera directly, and start when you are ready."
    },
    "welcome_side": {
        "ar": "أهلاً بك يا بطل! اقف بالجنب للكاميرا عشان نتابع الحركة بدقة، وابدأ لما تكون جاهز.",
        "en": "Welcome coach! Please stand sideways to the camera, and start when you are ready."
    },

    # Plank
    "plank_start": {"ar": "وضعية ممتازة! بدأ عد الثواني، اثبت يا بطل!", "en": "Locked in! Plank timer started, stay solid!"},
    "plank_pause": {"ar": "انتبه! الضهر رخي والعداد وقف، شد بطنك وافرد جسمك لاستئناف الثبات!", "en": "Posture lost! Timer paused, tighten your core and straighten up!"},
    "plank_10": {"ar": "عشر ثواني ممتازة، ثبات حديد!", "en": "Ten seconds down, rock solid!"},
    "plank_20": {"ar": "عشرين ثانية، عاش يا بطل!", "en": "Twenty seconds, holding strong!"},
    "plank_30": {"ar": "تلاتين ثانية! نص دقيقة عظمة، كمل!", "en": "Thirty seconds! Half a minute down, keep holding!"},
    "plank_45": {"ar": "خمسة وأربعين ثانية، قرّبت من الدقيقة!", "en": "Forty five seconds, almost at the minute mark!"},
    "plank_60": {"ar": "دقيقة كاملة! بطل أسطوري، عاش!", "en": "Full minute! Outstanding champion hold!"},

    # Session completion
    "session_done_reps": {
        "ar": "عاش يا وحش! انتهت الجلسة، أنجزت {total} تكرار بأداء قوي!",
        "en": "Session complete! You crushed a total of {total} reps. Great workout!"
    },
    "session_done_plank": {
        "ar": "عاش يا بطل! انتهت الجلسة بثبات لمدة {total} ثانية، مجهود محترفين!",
        "en": "Session complete! You held that plank for {total} seconds. Powerful hold!"
    }
}

COACH_TIPS_I18N = {
    # Bicep Curl & Hammer Curl
    "curl_higher": {
        "ar": "ارفع يدك للأعلى أكتر واقفل عضلة الباي بالكامل!",
        "en": "Curl higher! Squeeze that bicep all the way at the top!"
    },
    "extend": {
        "ar": "افرد دراعك للآخر يا كابتن، محتاجين مدى حركي كامل.",
        "en": "Lower all the way down! Get that full arm extension."
    },
    "lean": {
        "ar": "افرد ضهرك وشد بطنك، ما ترجعش بجسمك لورا!",
        "en": "Stand tall and brace your core, don't lean back!"
    },
    "elbow_swing": {
        "ar": "ثبّت كوعك جنب ضلوعك، بلاش مرجحة في الدراع!",
        "en": "Pin your elbow to your side, stop swinging the arm!"
    },
    "swing": {
        "ar": "ثبّت كوعك جنب ضلوعك، بلاش مرجحة في الدراع!",
        "en": "Pin your elbow to your side, stop swinging the arm!"
    },
    "elbow_pin": {
        "ar": "ثبت كوعك بمحاذاة أضلاعك ولا تدعه يتحرك.",
        "en": "Pin your elbow to your ribs and keep it stable."
    },
    "momentum": {
        "ar": "تحكم بالوزن وتجنب استخدام قوة الاندفاع، بالراحة.",
        "en": "Control the weight! Slow down and stop using momentum."
    },
    "neutral_grip": {
        "ar": "حافظ على قبضة المطرقة عمودية وثبت كوعك جانب أضلاعك.",
        "en": "Keep a vertical neutral grip and pin your elbows to your sides."
    },
    "hammer_higher": {
        "ar": "ارفع الوزن للأعلى واعتصر عضلة الساعد والبايسبس!",
        "en": "Curl higher! Squeeze brachialis and forearm at the peak."
    },

    # Squat & Wall Sit
    "depth": {
        "ar": "انزل لتحت أكتر يا كابتن! خلّي فخذيك يوازوا الأرض.",
        "en": "Go deeper! Get those thighs parallel to the floor."
    },
    "chest_up": {
        "ar": "ارفع صدرك للأمام وعينك مستقيمة، ما تنحنيش بضهرك!",
        "en": "Chest up! Keep your spine tall, don't collapse forward."
    },
    "knee_travel": {
        "ar": "ركبتك بتعدي مشط رجلك بكتير، ارجع بحوضك لورا كأنك بتقعد على كرسي.",
        "en": "Knees traveling too far forward, sit back on your heels."
    },
    "stand_full": {
        "ar": "اقف وافرد ركبتك واعتصر عضلات الفخذ والمؤخرة في الصعود.",
        "en": "Stand up completely and lock out hips and glutes at the top."
    },
    "wall_sit_depth": {
        "ar": "انزل بحوضك لزاوية تسعين درجة لتوازي فخذيك الأرض تماماً.",
        "en": "Lower hips to 90 degrees until thighs are parallel to the floor."
    },
    "wall_sit_back": {
        "ar": "ثبت ظهرك بالكامل مستقيماً على الحائط مع شد عضلات البطن.",
        "en": "Keep your back firmly flat against the wall, brace your core."
    },
    "wall_sit_knees": {
        "ar": "حافظ على اتساع الركبتين بمحاذاة الكتفين ولا تضمهما للداخل.",
        "en": "Keep knees stacked over ankles, don't let knees cave in."
    },
    "chest_up": {
        "ar": "ارفع صدرك لفوق، وافرد ضهرك ما تميلش لقدام!",
        "en": "Chest up, keep your back flat! Don't fold forward."
    },
    "knee_travel": {
        "ar": "حمّل وزنك على كعوب رجليك، ركبتك ما تعديش صوابعك!",
        "en": "Drive through your heels, don't let knees shoot past toes!"
    },
    "stand_full": {
        "ar": "اطلع وافرد ركبتك للآخر واقفل الحركة فوق.",
        "en": "Stand up tall and lock it out at the top!"
    },

    # Shoulder Press
    "shoulder_press_elbow": {
        "ar": "نزّل أوزانك لمستوى ودانك واثبت بزاوية قايمة.",
        "en": "Lower to ear level, keep elbows at ninety degrees."
    },
    "elbow_drop": {
        "ar": "نزّل أوزانك لمستوى ودانك واثبت بزاوية قايمة.",
        "en": "Lower to ear level, keep elbows at ninety degrees."
    },
    "shoulder_press_up": {
        "ar": "ادفع لفوق بقوة وافرد دراعاتك فوق راسك!",
        "en": "Drive it up! Lock out overhead with control."
    },
    "press_up": {
        "ar": "ادفع لفوق بقوة وافرد دراعاتك فوق راسك!",
        "en": "Drive it up! Lock out overhead with control."
    },
    "shoulder_press_sym": {
        "ar": "ادفع الدراعين مع بعض بنفس القوة والسرعة!",
        "en": "Press both arms together, keep the motion symmetrical!"
    },
    "asymmetry": {
        "ar": "ادفع الدراعين مع بعض بنفس القوة والسرعة!",
        "en": "Press both arms together, keep the motion symmetrical!"
    },

    # Plank
    "hip_sag": {
        "ar": "ارفع حوضك لفوق شوية، ما تسيبش أسفل ضهرك يرخي!",
        "en": "Lift your hips up, don't let your lower back sag!"
    },
    "hip_pike": {
        "ar": "نزّل حوضك شوية، خلّي جسمك مسطرة واحدة!",
        "en": "Lower your hips, keep your body in a straight line!"
    },
    "hip_arch": {
        "ar": "افرد جسمك وشد عضلات بطنك كويس!",
        "en": "Brace your core, maintain a solid neutral spine!"
    },
    "knee_bend": {
        "ar": "افرد ركبتك وشد عضلات رجلك كويس!",
        "en": "Lock your knees and squeeze your quads!"
    },
    "plank_posture": {
        "ar": "اتخذ وضعية البلانك الأفقية على الأرض.",
        "en": "Get into a horizontal plank position on the floor."
    },

    # Lunge & Glute Bridge
    "knee_forward": {
        "ar": "ما ترميش ركبتك لقدام، خلّيها فوق كعب رجلك.",
        "en": "Don't push your knee past your ankle! Keep it stacked."
    },
    "lunge_depth": {
        "ar": "انزل بركبتك اللي ورا أكتر ناحية الأرض.",
        "en": "Drop that back knee lower, hit proper depth!"
    },
    "bridge_height": {
        "ar": "ادفع حوضك للأعلى بقوة حتى يستقيم جذعك مع فخذيك!",
        "en": "Drive hips up high! Align torso with thighs in a straight line."
    },
    "glute_squeeze": {
        "ar": "اعتصر عضلات المؤخرة لثانية كاملة في أعلى نقطة.",
        "en": "Squeeze your glutes tightly for a second at the peak of the bridge."
    },
    "bridge_overarch": {
        "ar": "لا تقوس أسفل ضهرك بشكل مفرط، اعتمد على دفع الكعبين.",
        "en": "Avoid hyperextending your lower back, drive through your heels."
    },

    # Push-up & Chest Fly
    "pushup_depth": {
        "ar": "انزل بصدرك قريب من الأرض، وافرد كوعك للآخر في الطلوع!",
        "en": "Chest to the floor! Get full depth on that press."
    },
    "fly_squeeze": {
        "ar": "ضم ذراعيك للأمام واعتصر عضلات الصدر بقوة!",
        "en": "Bring arms together in front and squeeze your chest hard!"
    },
    "fly_stretch": {
        "ar": "افتح ذراعيك بحذر للجانبين مع انحناء خفيف في الكوع.",
        "en": "Open arms wide with a slight elbow bend, feel the chest stretch."
    },
    "fly_elbow_bend": {
        "ar": "لا تفرد كوعك بالكامل ولا تثنه بشدة، حافظ على زاوية ثابتة.",
        "en": "Maintain a soft, fixed elbow bend throughout the fly."
    },

    # Superman & Bent-Over Row
    "lift": {
        "ar": "ارفع صدرك ورجليك أعلى عن الأرض واقفل ضهرك!",
        "en": "Lift your chest and thighs higher, squeeze the posterior chain!"
    },
    "row_pull": {
        "ar": "اسحب كوعك للخلف واعتصر عضلات أعلى الظهر واللوحين!",
        "en": "Pull elbows back high and squeeze your shoulder blades together!"
    },
    "row_back_straight": {
        "ar": "حافظ على استقامة الظهر وانحناء الجذع، تجنب تقوس العمود الفقري.",
        "en": "Keep your spine flat and neutral, do not round your back!"
    },
    "row_extend": {
        "ar": "انزل بالوزن للأسفل مع التحكم في الهبوط لمدى حركي كامل.",
        "en": "Lower the weight with control for a complete stretch."
    },

    # Lateral Raise & Shoulder Press
    "lateral_height": {
        "ar": "ارفع ذراعيك لمستوى الكتف فقط، لا تتجاوز الخط الأفقي لتجنب إجهاد الأوتار.",
        "en": "Raise arms to shoulder height only, do not go above parallel."
    },
    "lateral_wrists_high": {
        "ar": "قد الحركة بكوعك! لا ترفع سواعدك وكفوف يديك أعلى من كوعك.",
        "en": "Lead with your elbows! Keep your wrists below or level with your elbows."
    },
    "lateral_elbow_bend": {
        "ar": "حافظ على انحناء طفيف وثابت في الكوعين، لا تثنِ ذراعيك بشدة كالسحب.",
        "en": "Maintain a slight, fixed bend in your elbows, do not turn it into a row."
    },
    "lateral_shrug": {
        "ar": "أنزل كتفيك واسترخِ برقبتك، لا ترفع عضلات الترابيس لأعلى!",
        "en": "Keep your shoulders down, do not shrug with your neck or traps."
    },
    "lateral_momentum": {
        "ar": "تجنب مرجحة الجذع واستخدام الاندفاع، ارفع بالتحكم العضلي للكتف الجانبي.",
        "en": "Stop using body momentum, control the lift with your side delts."
    },
    "lateral_elbow": {
        "ar": "قد الحركة بكوعك للأعلى مع انحناء خفيف جداً في الذراع.",
        "en": "Lead with your elbows, keeping a slight comfortable bend."
    },
    "lateral_good": {
        "ar": "أداء ممتاز! كوعك يقود الحركة والكتف الجانبي معزول تماماً.",
        "en": "Great form! Elbows leading and side delts fully isolated."
    },

    # Dips & Overhead Tricep
    "dips_depth": {
        "ar": "انزل لتحت واثنِ كوعك لتسعين درجة كاملة.",
        "en": "Dip all the way down, bend your elbows to ninety degrees!"
    },
    "bench_dist": {
        "ar": "خلّي ضهرك قريب من الدكة عشان تحمي كتفك.",
        "en": "Keep your back close to the bench to protect your shoulders."
    },
    "tricep_lockout": {
        "ar": "افرد ذراعيك للأعلى واعتصر عضلة الترايسبس بالكامل!",
        "en": "Extend arms fully overhead and squeeze your triceps!"
    },
    "tricep_elbow_flare": {
        "ar": "ضم كوعيك للداخل بالقرب من رأسك، بلاش فتح الكوع للخارج.",
        "en": "Keep elbows tucked close to your head, avoid flaring out."
    },
    "tricep_depth": {
        "ar": "انزل بالوزن خلف رأسك لمدى كامل لشد ألياف الترايسبس الطويلة.",
        "en": "Lower weight deeper behind head for a full tricep stretch."
    },
    "tricep_arm_vertical": {
        "ar": "ثبت عضدك رأسياً بجانب رأسك، الحركة من مفصل الكوع فقط!",
        "en": "Keep upper arms locked vertically by your ears, move only from the elbows!"
    },
    "tricep_back_arch": {
        "ar": "شد عضلات بطنك، لا تقوس أسفل ظهرك أثناء الرفع.",
        "en": "Engage your core, avoid arching your lower back."
    },

    # Squat & Wall Sit Additional Keys
    "squat_depth": {
        "ar": "انزل لعمق كامل! انزل حتى يوازي فخذاك الأرض بزاوية 90 درجة.",
        "en": "Squat deeper! Bring thighs parallel to the floor (90-degree knee bend)."
    },
    "squat_good": {
        "ar": "عمق نزول ممتاز واستقامة رائعة! استمر.",
        "en": "Excellent squat depth and posture! Keep it up."
    },
    "wall_sit_hands": {
        "ar": "ارفع يديك عن فخذيك، لا تسند بوزنك على يديك!",
        "en": "Keep hands off your thighs, let your quads hold your weight!"
    },

    # Bent-Over Row Additional Keys
    "row_torso_angle": {
        "ar": "اثنِ حوضك وانحنِ بجذعك للأمام بزاوية 45 درجة لاستهداف عضلات الظهر.",
        "en": "Hinge at the hips and lean torso forward 45 degrees, don't stand upright."
    },
    "row_momentum": {
        "ar": "ثبت جذعك تماماً ولا تمرجح ظهرك، اسحب بعضلات الظهر دون اهتزاز.",
        "en": "Keep your torso completely stable, stop using body momentum."
    },
    "row_good": {
        "ar": "سحب ممتاز واعتصار رائع للوحين! استمر.",
        "en": "Great row! Elbows back and shoulder blades fully squeezed."
    },

    # Core: Leg Raise
    "leg_raise_up": {
        "ar": "ارفع ساقيك للأعلى بزاوية تسعين درجة مع شد البطن السفلية!",
        "en": "Raise legs up to 90 degrees, contract your lower abs!"
    },
    "leg_raise_down": {
        "ar": "انزل بساقيك ببطء دون لمس الأرض ودون تقويس أسفل ظهرك.",
        "en": "Lower legs slowly without touching the floor or arching lower back."
    },
    "leg_raise_knees": {
        "ar": "حافظ على استقامة ساقيك قدر الإمكان أثناء الصعود والهبوط.",
        "en": "Keep legs as straight as possible throughout the movement."
    },
    "leg_raise_past_vertical": {
        "ar": "توقف بساقيك عند زاوية تسعين درجة عمودية، لا تتجاوزها لتظل عضلات البطن مشدودة.",
        "en": "Stop legs at vertical 90 degrees, do not swing past to keep tension on abs."
    },
    "leg_raise_bottom": {
        "ar": "لا تلمس الأرض بقدميك في الأسفل، حافظ على الشد المستمر في عضلات البطن.",
        "en": "Do not rest feet on the floor at the bottom, maintain continuous core tension."
    },
    "leg_raise_back_arch": {
        "ar": "الصق أسفل ظهرك بالأرض واضغط عضلات بطنك للداخل أثناء الهبوط!",
        "en": "Keep lower back glued to the floor, brace core tightly during descent!"
    },

    # Additional Biomechanical Keys for All Exercises
    "hammer_momentum": {
        "ar": "تحكم بالوزن وثبت جذعك، لا تؤرجح ظهرك لرفع الوزن!",
        "en": "Control the weight! Keep your torso steady, don't use back swing."
    },
    "fly_lockout": {
        "ar": "لا تفرد كوعك بالكامل بزاوية مستقيمة، حافظ على انحناء طفيف لحماية المفاصل.",
        "en": "Do not lock out your elbows completely, keep a soft bend to protect joints."
    },
    "fly_overstretch": {
        "ar": "لا تنزل بذراعيك أسفل مستوى الصدر لتجنب إجهاد أوتار الكتف.",
        "en": "Do not drop arms below chest level to prevent anterior shoulder strain."
    },
    "superman_neck": {
        "ar": "انظر للأسفل نحو الأرض، لا ترفع رقبتك للخلف لتجنب إجهاد الفقرات العنقية!",
        "en": "Keep your gaze down at the floor, do not crane your neck backwards."
    },
    "superman_knees": {
        "ar": "افرد ركبتيك بالكامل وارفع ساقيك من عضلات المؤخرة والحوض!",
        "en": "Keep knees straight and lift whole legs from hips and glutes!"
    },
    "superman_lift": {
        "ar": "ارفع صدرك وفخذيك أعلى عن الأرض لشد عضلات الظهر والمؤخرة!",
        "en": "Lift your chest and thighs higher off the ground to engage your posterior chain!"
    },
    "bridge_feet": {
        "ar": "اضبط موضع قدميك لتكون الركبتان بزاوية قائمة تقريباً عند الصعود.",
        "en": "Adjust feet so knees are at approximately 90 degrees at the top of the bridge."
    },
    "pushup_lockout": {
        "ar": "ادفع للأعلى وافرد ذراعيك بالكامل في نهاية كل عدة.",
        "en": "Press up completely and lock out your arms at the top of each rep."
    },
    "press_back_arch": {
        "ar": "شد عضلات بطنك وقف مستقيماً، لا تقوس ظهرك للخلف أثناء الدفع!",
        "en": "Brace your core and stand tall, do not arch your lower back during the press."
    },
    "dips_overstretch": {
        "ar": "لا تنزل بكتفيك لأسفل زيادة عن اللزوم لحماية مفصل وأوتار الكتف.",
        "en": "Do not dip excessively low past 90 degrees to protect your shoulder joints."
    },
    "dips_lockout": {
        "ar": "ادفع للأعلى وافرد ذراعيك بالكامل واعتصر الترايسبس في القمة!",
        "en": "Drive up to full arm extension and squeeze your triceps at the top!"
    },
    "lunge_torso": {
        "ar": "حافظ على استقامة جذعك وصدرك مرفوعاً، لا تنحنِ بجسمك للأمام!",
        "en": "Keep your torso tall and chest proud, do not collapse forward."
    },

    # Orientation
    "orientation": {
        "ar": "يرجى تعديل وقفتك أمام الكاميرا حسب الإرشادات.",
        "en": "Please adjust your stance facing the camera as instructed."
    },
    "orientation_front": {
        "ar": "يرجى مواجهة الكاميرا مباشرة ليظهر جسمك بوضوح.",
        "en": "Please face the camera directly so that both sides can be tracked."
    },
    "orientation_side": {
        "ar": "يرجى الوقوف بالجنب للكاميرا لظهور تفاصيل الحركة.",
        "en": "Please stand sideways to the camera so that your joints are visible from the side."
    }
}

POSITIVE_PHRASES = {
    "ar": [
        "وضعية ممتازة! واصل.",
        "تحكم رائع، استمر بثبات.",
        "عاش! أداء احترافي.",
        "استقامة ممتازة، كمل!",
        "تنفيذ مثالي للحركة!"
    ],
    "en": [
        "Perfect posture! Keep going.",
        "Excellent control. Stay steady.",
        "Great form! Keep pushing.",
        "Looking solid. Nice alignment.",
        "Perfect execution!"
    ]
}

class AudioFeedback:
    """Non-blocking voice coach running in a background thread with bilingual support."""

    def __init__(self, enabled: bool = True, lang: str = "ar"):
        self._enabled = enabled
        self.lang = lang
        self._stopped = False
        self._queue: queue.Queue = queue.Queue()
        self._cooldowns: dict[str, float] = {}
        self._engine = None
        self._lock = threading.Lock()
        if enabled:
            t = threading.Thread(target=self._worker, daemon=True)
            t.start()

    def set_language(self, lang: str):
        """Switch audio coach language dynamically."""
        if lang in ("ar", "en"):
            self.lang = lang
            self.stop()
            self.resume()
            with self._lock:
                try:
                    if self._engine:
                        del self._engine
                except Exception:
                    pass
                self._engine = self._create_engine()

    def resume(self) -> None:
        """Allow audio speech again."""
        self._stopped = False

    def say(self, text: str, cooldown: float = 3.0, key: str = "") -> None:
        """Speak raw text with a per-key cooldown."""
        if not self._enabled or self._stopped:
            return
        k = key or text
        now = time.time()
        if now - self._cooldowns.get(k, 0) < cooldown:
            return
        self._cooldowns[k] = now
        while self._queue.qsize() > 2:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        self._queue.put(text)

    def say_phrase(self, phrase_key: str, cooldown: float = 3.0, key: str = "", **kwargs) -> None:
        """Speak a localized phrase from VOICE_PHRASES based on current language."""
        if not self._enabled or self._stopped:
            return
        phrase_data = VOICE_PHRASES.get(phrase_key, {})
        text = phrase_data.get(self.lang) or phrase_data.get("en") or phrase_key
        if kwargs:
            try:
                text = text.format(**kwargs)
            except Exception:
                pass
        self.say(text, cooldown=cooldown, key=key or phrase_key)

    def stop(self) -> None:
        """Stop any current speech and clear queue immediately."""
        self._stopped = True
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass
        if not self._enabled:
            return
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        with self._lock:
            if self._engine is not None:
                try:
                    self._engine.stop()
                except Exception:
                    pass

    def shutdown(self):
        self.stop()
        self._queue.put(None)

    def _play_neural_male_audio(self, text: str) -> bool:
        """Play ultra-realistic neural male voice via sounddevice."""
        try:
            import sounddevice as sd
            import soundfile as sf
            from app.tts_helper import get_cache_path, synthesize_speech_async
            import asyncio

            cache_file = get_cache_path(text, self.lang)
            if not os.path.exists(cache_file):
                asyncio.run(synthesize_speech_async(text, self.lang))

            if os.path.exists(cache_file):
                data, fs = sf.read(cache_file)
                sd.play(data, fs)
                while sd.get_stream().active:
                    if self._stopped:
                        sd.stop()
                        break
                    time.sleep(0.04)
                return True
        except Exception as e:
            logger.debug("Neural audio playback fallback: %s", e)
        return False

    def _create_engine(self):
        try:
            eng = pyttsx3.init()
            eng.setProperty("rate", 155)
            eng.setProperty("volume", 1.0)
            voices = eng.getProperty("voices")
            
            chosen = None
            # Strictly prioritize MALE voices (David, Mark, George, Guy) over female voices (Zira, Hazel)
            male_keywords = ("david", "mark", "george", "guy", "male", "richard", "paul", "naayf", "maged", "tarik")
            for v in voices:
                v_name = v.name.lower()
                if any(m in v_name for m in male_keywords) and not any(f in v_name for f in ("female", "zira", "hazel", "hoda")):
                    chosen = v.id
                    break

            if not chosen and voices:
                chosen = voices[0].id

            if chosen:
                eng.setProperty("voice", chosen)
            return eng
        except Exception:
            return None

    def _worker(self):
        try:
            pythoncom.CoInitialize()
        except Exception:
            pass

        with self._lock:
            if self.lang != "ar":
                self._engine = self._create_engine()

        try:
            while True:
                try:
                    text = self._queue.get(timeout=0.2)
                    if text is None:
                        break
                    if self._stopped:
                        continue
                    
                    # 1. Primary: High-fidelity Neural Male Coach (Shakir for Arabic, Christopher for English)
                    if self._play_neural_male_audio(text):
                        continue

                    # 2. Secondary fallback: pyttsx3 with male David (ONLY for English, NEVER Arabic!)
                    if self.lang != "ar" and _HAS_TTS and self._engine is not None:
                        try:
                            self._engine.say(text)
                            self._engine.runAndWait()
                        except Exception:
                            pass
                except queue.Empty:
                    pass
                except Exception:
                    pass
        finally:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass

    def _worker_beep(self):
        try:
            import winsound
        except ImportError:
            return
        while True:
            try:
                text = self._queue.get(timeout=1)
                if text is None:
                    break
                winsound.Beep(800, 150)
            except queue.Empty:
                pass


# ===================================================================
# Data
# ===================================================================
class ExerciseType(Enum):
    BICEP_CURL = "bicep_curl"
    HAMMER_CURL = "hammer_curl"
    SQUAT = "squat"
    WALL_SIT = "wall_sit"
    LUNGE = "lunge"
    GLUTE_BRIDGE = "glute_bridge"
    PUSH_UP = "push_up"
    CHEST_FLY = "chest_fly"
    SUPERMAN = "superman"
    BENT_OVER_ROW = "bent_over_row"
    SHOULDER_PRESS = "shoulder_press"
    LATERAL_RAISE = "lateral_raise"
    DIPS = "dips"
    OVERHEAD_TRICEP = "overhead_tricep"
    PLANK = "plank"
    LEG_RAISE = "leg_raise"
    # Aliases kept for older clients / API documentation.
    CHAIR_DIPS = "dips"
    PUSHUP = "push_up"


FRONT_VIEW_EXERCISES = {
    ExerciseType.SHOULDER_PRESS,
    ExerciseType.LATERAL_RAISE,
    ExerciseType.CHEST_FLY,
}

HOLD_EXERCISES = {
    ExerciseType.PLANK,
    ExerciseType.WALL_SIT,
}

EXERCISE_CATALOG: list[dict[str, str]] = [
    {"id": "bicep_curl", "name": "Bicep Curl", "name_ar": "بايسبس كيرل (عضلات الذراع)", "type": "reps", "view": "side", "muscle": "Biceps", "muscle_ar": "البايسبس"},
    {"id": "hammer_curl", "name": "Hammer Curl", "name_ar": "هامر كيرل (قبضة المطرقة)", "type": "reps", "view": "side", "muscle": "Biceps", "muscle_ar": "البايسبس"},
    {"id": "push_up", "name": "Push Up", "name_ar": "تمرين الضغط الكلاسيكي", "type": "reps", "view": "side", "muscle": "Chest", "muscle_ar": "عضلات الصدر"},
    {"id": "chest_fly", "name": "Chest Fly", "name_ar": "تفتيح الصدر (فلاي)", "type": "reps", "view": "front", "muscle": "Chest", "muscle_ar": "عضلات الصدر"},
    {"id": "shoulder_press", "name": "Shoulder Press", "name_ar": "دفع الكتف العلوي", "type": "reps", "view": "front", "muscle": "Shoulders", "muscle_ar": "عضلات الأكتاف"},
    {"id": "lateral_raise", "name": "Lateral Raise", "name_ar": "رفرفة جانبية للأكتاف", "type": "reps", "view": "front", "muscle": "Shoulders", "muscle_ar": "عضلات الأكتاف"},
    {"id": "dips", "name": "Chair Dips", "name_ar": "غطس المقعد (ديبس)", "type": "reps", "view": "side", "muscle": "Triceps", "muscle_ar": "عضلة الترايسبس"},
    {"id": "overhead_tricep", "name": "Overhead Tricep", "name_ar": "ترايسبس خلف الرأس", "type": "reps", "view": "side", "muscle": "Triceps", "muscle_ar": "عضلة الترايسبس"},
    {"id": "superman", "name": "Superman", "name_ar": "تمرين سوبرمان للظهر", "type": "reps", "view": "side", "muscle": "Back", "muscle_ar": "عضلات الظهر"},
    {"id": "bent_over_row", "name": "Bent-Over Row", "name_ar": "سحب الظهر منحنياً (رو)", "type": "reps", "view": "side", "muscle": "Back", "muscle_ar": "عضلات الظهر"},
    {"id": "squat", "name": "Squat", "name_ar": "سكوات (القرفصاء)", "type": "reps", "view": "side", "muscle": "Quads", "muscle_ar": "الفخذ الأمامي"},
    {"id": "wall_sit", "name": "Wall Sit", "name_ar": "ثبات الحائط (وول سيت)", "type": "hold", "view": "side", "muscle": "Quads", "muscle_ar": "الفخذ الأمامي"},
    {"id": "lunge", "name": "Lunge", "name_ar": "طعنات الساق (لونجز)", "type": "reps", "view": "side", "muscle": "Glutes & Hamstrings", "muscle_ar": "المؤخرة والفخذ الخلفي"},
    {"id": "glute_bridge", "name": "Glute Bridge", "name_ar": "جسر الألوية (جلوت بريدج)", "type": "reps", "view": "side", "muscle": "Glutes & Hamstrings", "muscle_ar": "المؤخرة والفخذ الخلفي"},
    {"id": "plank", "name": "Plank", "name_ar": "تمرين البلانك (ثبات)", "type": "hold", "view": "side", "muscle": "Core", "muscle_ar": "عضلات البطن والجذع"},
    {"id": "leg_raise", "name": "Leg Raise", "name_ar": "رفع الساقين (ليج ريز)", "type": "reps", "view": "side", "muscle": "Core", "muscle_ar": "عضلات البطن والجذع"},
]


def get_exercise_metadata() -> list[dict[str, str]]:
    """Return bilingual metadata and YouTube demo URLs for all 16 supported CV exercises."""
    from app.services.exercise_videos import resolve_exercise_video_url

    items: list[dict[str, str]] = []
    for item in EXERCISE_CATALOG:
        entry = dict(item)
        entry["video_url"] = resolve_exercise_video_url(
            exercise_name=entry.get("name"),
            cv_key=entry.get("id"),
        )
        # Vision tracking is Home-only; Gym mode is schedule/plan only.
        entry["training_location"] = "home"
        entry["vision_scope"] = "home_only"
        items.append(entry)
    return items


def parse_exercise_name(name: str) -> Optional[ExerciseType]:
    """Resolve an API exercise name across all 16 CV exercises without guessing."""
    if not name or not str(name).strip():
        return None
    key = str(name).strip().upper().replace("-", "_").replace(" ", "_")
    aliases = {
        "CHAIR_DIPS": "DIPS",
        "DIP": "DIPS",
        "PUSHUP": "PUSH_UP",
        "PUSH_UPS": "PUSH_UP",
        "PUSHUPS": "PUSH_UP",
        "BICEP_CURLS": "BICEP_CURL",
        "HAMMER_CURLS": "HAMMER_CURL",
        "SQUATS": "SQUAT",
        "WALL_SITS": "WALL_SIT",
        "WALLSIT": "WALL_SIT",
        "LUNGES": "LUNGE",
        "GLUTE_BRIDGES": "GLUTE_BRIDGE",
        "CHEST_FLIES": "CHEST_FLY",
        "CHEST_FLYS": "CHEST_FLY",
        "SUPERMANS": "SUPERMAN",
        "BENT_OVER_ROWS": "BENT_OVER_ROW",
        "SHOULDER_PRESSES": "SHOULDER_PRESS",
        "LATERAL_RAISES": "LATERAL_RAISE",
        "OVERHEAD_TRICEPS": "OVERHEAD_TRICEP",
        "PLANKS": "PLANK",
        "LEG_RAISES": "LEG_RAISE",
    }
    key = aliases.get(key, key)
    return ExerciseType.__members__.get(key)


@dataclass
class FormEvaluation:
    dtw_distance: float
    form_score: float
    is_correct: bool
    threshold: float
    feedback: str


@dataclass
class RepetitionState:
    angle_sequence: list = field(default_factory=list)
    rep_count: int = 0
    phase: str = "idle"
    prev_angle: float = 0.0
    min_angle: float = 180.0
    max_angle: float = 0.0
    shoulder_angles: list = field(default_factory=list)  # Track shoulder stability
    hold_seconds: float = 0.0                            # For Plank/Wall Sit: seconds held with verified form
    is_holding: bool = False                             # For Plank/Wall Sit: currently in correct posture
    progress_pct: float = 0.0                            # 0 to 100% progress for current rep / hold


def generate_coach_summary(
    exercise_type: ExerciseType,
    rep_state: RepetitionState,
    evals: list[FormEvaluation],
    mistake_counts: dict[str, int],
    lang: str = "ar"
) -> dict[str, Any]:
    """Generates an aesthetic, comprehensive coach evaluation report with tailored next-step advice."""
    is_hold = exercise_type in (ExerciseType.PLANK, ExerciseType.WALL_SIT)
    is_ar = (lang == "ar")

    muscle_map = {
        ExerciseType.BICEP_CURL: ("عضلة الذراع الأمامية (Biceps)", "Biceps"),
        ExerciseType.HAMMER_CURL: ("عضلة الذراع العضدية والساعد (Brachialis)", "Brachialis & Forearm"),
        ExerciseType.PUSH_UP: ("عضلات الصدر والجذع (Chest & Core)", "Chest & Core"),
        ExerciseType.CHEST_FLY: ("عضلات الصدر الأكبر (Pectoralis Major)", "Pectoralis Major"),
        ExerciseType.SHOULDER_PRESS: ("عضلات الأكتاف العلوية (Deltoids)", "Deltoids"),
        ExerciseType.LATERAL_RAISE: ("عضلة الكتف الجانبية (Lateral Deltoid)", "Lateral Deltoid"),
        ExerciseType.DIPS: ("عضلة الذراع الخلفية (Triceps)", "Triceps"),
        ExerciseType.OVERHEAD_TRICEP: ("عضلة الترايسبس - الرأس الطويل (Triceps Long Head)", "Triceps Long Head"),
        ExerciseType.SUPERMAN: ("عضلات أسفل الظهر والألوية (Erector Spinae & Glutes)", "Lower Back & Glutes"),
        ExerciseType.BENT_OVER_ROW: ("عضلات الظهر العريض واللوحين (Lats & Rhomboids)", "Lats & Rhomboids"),
        ExerciseType.SQUAT: ("عضلات الفخذ الأمامية والمؤخرة (Quads & Glutes)", "Quads & Glutes"),
        ExerciseType.WALL_SIT: ("عضلات الفخذ الأمامية ثبات (Quads Isometric)", "Quads Isometric"),
        ExerciseType.LUNGE: ("عضلات الفخذ الخلفي والمؤخرة (Hamstrings & Glutes)", "Hamstrings & Glutes"),
        ExerciseType.GLUTE_BRIDGE: ("عضلات المؤخرة والحوض (Gluteus Maximus)", "Gluteus Maximus"),
        ExerciseType.PLANK: ("عضلات البطن العميقة والجذع (Core & Transverse Abdominis)", "Core & Abs"),
        ExerciseType.LEG_RAISE: ("عضلات البطن السفلية (Lower Abs)", "Lower Abs"),
    }

    target_muscle = muscle_map.get(exercise_type, ("عضلات الجسم", "Body"))[0 if is_ar else 1]
    ex_name = exercise_type.value.replace("_", " ").title()

    if is_hold:
        hold_sec = round(rep_state.hold_seconds, 1)
        metric_label = "مدة الثبات" if is_ar else "Hold Duration"
        metric_val = f"{int(hold_sec)} ثانية" if is_ar else f"{int(hold_sec)}s"
        if hold_sec >= 45:
            avg_score = 95.0
            grade = "OPTIMAL"
            grade_ar = "أداء بطولي وثبات واستقرار ممتاز!"
            grade_en = "Outstanding isometric stability!"
        elif hold_sec >= 25:
            avg_score = 82.0
            grade = "GOOD"
            grade_ar = "أداء جيد وثبات مشجع!"
            grade_en = "Good steady hold!"
        else:
            avg_score = 65.0
            grade = "NEEDS_IMPROVEMENT"
            grade_ar = "تحتاج لزيادة وقت الثبات تدريجياً"
            grade_en = "Work on increasing hold endurance"
    else:
        reps = rep_state.rep_count
        metric_label = "التكرارات المكتملة" if is_ar else "Completed Reps"
        metric_val = f"{reps} عدات" if is_ar else f"{reps} reps"
        if evals:
            avg_score = float(np.mean([e.form_score for e in evals]))
        else:
            avg_score = 0.0

        if avg_score >= 85:
            grade = "OPTIMAL"
            grade_ar = "أداء ممتاز مطابق لمعايير الكوتش!"
            grade_en = "Championship form, excellent kinematics!"
        elif avg_score >= 65:
            grade = "GOOD"
            grade_ar = "أداء جيد، مع بعض الملاحظات البسيطة"
            grade_en = "Good workout, minor adjustments needed"
        else:
            grade = "NEEDS_IMPROVEMENT"
            grade_ar = "يحتاج تركيزاً أكبر على تكنيك الحركة"
            grade_en = "Needs more focus on technical form"

    # Actionable coach cues based on mistake frequency
    coach_advice: list[str] = []
    # Filter out camera orientation setup cues from biomechanical fitness mistakes
    valid_mistakes = {
        k: c for k, c in mistake_counts.items()
        if k not in ("orientation", "orientation_front", "orientation_side") and c > 0
    }
    sorted_mistakes = sorted(valid_mistakes.items(), key=lambda x: x[1], reverse=True)

    advice_bank_ar = {
        "lateral_wrists_high": "💡 الرفرفة الجانبية: لاحظ الكوتش أنك ترفع سواعدك وكفوف يديك أعلى من كوعك. ركز في الجلسة القادمة أن تقود الحركة بكوعك وأن تكون اليدان في مستوى الكوع أو أسفله قليلاً لعزل الكتف الجانبي وتفادي إجهاد الأوتار.",
        "lateral_height": "💡 الرفرفة الجانبية: احرص على التوقف عند مستوى الكتف (موازياً للأرض) دون رفع الأوزان أعلى لتجنب إشراك عضلات الرقبة والترابيس.",
        "lateral_elbow_bend": "💡 الرفرفة الجانبية: حافظ على ثبات زاوية الكوعين بانحناء طفيف وثابت، ولا تثنِ ذراعيك بشدة كأنك تسحب الوزن.",
        "lateral_shrug": "💡 الرفرفة الجانبية: أنزل كتفيك واسترخِ برقبتك تماماً، اجعل التركيز ينصب على دفع الوزن للخارج بالكتف الجانبي.",
        "squat_depth": "💡 تمرين السكوات: عمق النزول لم يصل لزاوية 90 درجة في بعض التكرارات. حاول النزول حتى يوازي الفخذان الأرض لتفعيل عضلات الفخذ والمؤخرة بشكل كامل.",
        "depth": "💡 عمق الحركة: لم تنزل لعمق كافٍ في بعض العدات. احرص على مدى حركي كامل للاستفادة العضلية القصوى.",
        "chest_up": "💡 السكوات / تمارين الأرجل: هناك ميلان ملحوظ بالجذع للأمام أثناء الهبوط. حافظ على صدرك مرفوعاً وعينيك للأمام لتفادي إجهاد أسفل الظهر.",
        "knee_travel": "💡 تمرين السكوات: الركبتان تتقدمان كثيراً للأمام. ادفع حوضك للخلف وثبت وزنك على كعبيك لتخفيف الضغط على أوتار الركبة.",
        "stand_full": "💡 السكوات: احرص على استقامة الجذع والركبتين تماماً في أعلى الحركة وعصر عضلات المؤخرة لإنهاء التكرار بنجاح.",
        "wall_sit_depth": "💡 ثبات الحائط (Wall Sit): احرص على النزول لزاوية 90 درجة تامة حتى يكون فخذاك موازيين للأرض تماماً.",
        "wall_sit_back": "💡 ثبات الحائط (Wall Sit): ثبت كامل ظهرك وكتفيك على الحائط دون ميلان الجذع للأمام.",
        "wall_sit_hands": "💡 ثبات الحائط: ارفع يديك عن فخذيك واعتمد على عضلات الفخذ الأمامية وحدها لحمل وزنك.",
        "tricep_arm_vertical": "💡 ترايسبس خلف الرأس: ثبت عضدك رأسياً بجانب رأسك ولا تدع كوعيك ينزلقان للأمام أثناء الدفع.",
        "tricep_elbow_flare": "💡 ترايسبس خلف الرأس: ضم كوعيك للداخل باتجاه رأسك وتجنب فتحهما للخارج لتركيز الضغط على الرأس الطويل.",
        "tricep_depth": "💡 ترايسبس خلف الرأس: انزل بالوزن خلف رأسك لمدى كامل لشد ألياف الترايسبس بالكامل قبل الدفع للأعلى.",
        "tricep_back_arch": "💡 ترايسبس خلف الرأس: شد عضلات بطنك وتجنب تقوس أسفل الظهر أثناء رفع الوزن للأعلى.",
        "row_torso_angle": "💡 سحب الظهر (Row): حافظ على انحناء الجذع للأمام بزاوية 45 درجة ولا تقف مستقيماً لتضمن استهداف عضلات الظهر العريضة.",
        "row_back_straight": "💡 سحب الظهر (Row): انتبه لعدم تقوس أسفل الظهر، حافظ على استقامة العمود الفقري لحماية فقراتك.",
        "row_pull": "💡 سحب الظهر (Row): اسحب بكوعيك خلف جذعك واعتصر لوحي الكتف في القمة لتحقيق أقصى انقباض.",
        "row_momentum": "💡 سحب الظهر (Row): ثبت جذعك وتجنب مرجحة الجسم للرفع، اجعل القوة نابعة من عضلات الظهر فقط.",
        "elbow_pin": "💡 تمارين البايسبس: ثبّت كوعيك بمحاذاة أضلاعك ولا تدعهما يتحركان للأمام، العزل هو مفتاح الضخامة العضلية.",
        "elbow_swing": "💡 تمارين البايسبس: تجنب مرجحة الذراع، حافظ على ثبات الكوع لعزل البايسبس وتجنب إشراك الكتف الأمامي.",
        "curl_higher": "💡 تمارين البايسبس: ارفع الوزن لأعلى نقطة ممكنة واعتصر العضلة بقوة لمدة ثانية في القمة.",
        "extend": "💡 تمارين الذراع: افرد ذراعك للأسفل بالكامل في نهاية كل عدة للحصول على أقصى استطالة عضلية.",
        "pushup_depth": "💡 تمرين الضغط: انزل بصدرك قريباً من الأرض لزاوية 90 درجة كاملة قبل الدفع لأعلى.",
        "hip_sag": "💡 استقامة الجذع: انتبه لعدم ارتخاء الحوض لأسفل، حافظ على شد عضلات البطن ليكون جسمك كالمسطرة.",
        "hip_pike": "💡 استقامة الجذع: لا ترفع حوضك لأعلى بشكل مثلث، حافظ على خط مستقيم من الكتف حتى الكعب.",
        "knee_bend": "💡 تمرين البلانك: افرد ركبتيك تماماً وشد عضلات الفخذ لتوزيع الجهد بالتساوي على عضلات الجذع.",
        "leg_raise_knees": "💡 رفع الأرجل: حافظ على استقامة ساقيك قدر الإمكان ولا تثنِ ركبتيك أثناء الرفع.",
        "leg_raise_up": "💡 رفع الأرجل: ارفع ساقيك حتى زاوية 90 درجة مع الأرض واعتصر عضلات البطن السفلية.",
        "leg_raise_past_vertical": "💡 رفع الأرجل: توقف بساقيك عند زاوية 90 درجة ولا تتجاوزها للأمام لتبقي الشد مستمراً على عضلات البطن.",
        "leg_raise_bottom": "💡 رفع الأرجل: لا تلمس الأرض بكعبيك في الأسفل، توقف قبل الأرض بمسافة بسيطة للحفاظ على توتر البطن.",
        "leg_raise_back_arch": "💡 رفع الأرجل: الصق أسفل ظهرك بالأرض تماماً لمنع آلام فقرات القطنية وضمان تفعيل البطن السفلية.",
        "bench_dist": "💡 غطس المقعد (Dips): حافظ على ظهرك قريباً من المقعد أثناء الهبوط والصعود لحماية مفصل الكتف.",
        "dips_depth": "💡 غطس المقعد (Dips): اثنِ كوعيك بزاوية 90 درجة كاملة لتحقيق التفعيل الأمثل للترايسبس.",
        "dips_overstretch": "💡 غطس المقعد (Dips): لا تنزل بكتفيك لأسفل زيادة عن اللزوم لحماية أوتار ومفصل الكتف.",
        "dips_lockout": "💡 غطس المقعد (Dips): افرد ذراعيك بالكامل واعتصر عضلات الترايسبس في قمة الحركة.",
        "hammer_higher": "💡 المطرقة (Hammer Curl): ارفع الوزن لأعلى نقطة ممكنة واعتصر الساعد والبايسبس بقوة.",
        "hammer_momentum": "💡 المطرقة (Hammer Curl): ثبت جذعك ولا تؤرجح ظهرك لرفع الوزن، اجعل الحركة صافية من مفصل الكوع.",
        "fly_elbow_bend": "💡 تفتيح الصدر (Chest Fly): لا تثنِ كوعيك بشدة فتحول الحركة لضغط، حافظ على انحناء طفيف وثابت.",
        "fly_lockout": "💡 تفتيح الصدر (Chest Fly): تجنب فرد الكوعين بزاوية مستقيمة تماماً لتفادي إجهاد أوتار البايسبس والكتف.",
        "fly_overstretch": "💡 تفتيح الصدر (Chest Fly): لا تنزل بذراعيك أسفل مستوى الصدر، توقف عند الشعور باستطالة معتدلة لحماية أوتار الكتف.",
        "fly_squeeze": "💡 تفتيح الصدر (Chest Fly): ضم يديك معاً للأمام واعتصر عضلات الصدر لثانية في قمة الحركة.",
        "superman_neck": "💡 تمرين سوبرمان: انظر للأسفل نحو الأرض ولا ترفع رقبتك للخلف لحماية فقرات العنق.",
        "superman_knees": "💡 تمرين سوبرمان: افرد ركبتيك تماماً وارفع ساقيك من عضلات المؤخرة لا بثني الركبة.",
        "superman_lift": "💡 تمرين سوبرمان: ارفع صدرك وفخذيك أعلى عن الأرض لشد وتفعيل عضلات الظهر والألوية.",
        "bridge_height": "💡 كوبري المؤخرة (Glute Bridge): ادفع حوضك للأعلى حتى يستقيم فخذاك مع جذعك في خط واحد واعتصر المؤخرة.",
        "bridge_overarch": "💡 كوبري المؤخرة (Glute Bridge): لا تقوس أسفل ظهرك زيادة عن اللزوم، ادفع من كعبيك واقفل حوضك بالضغط على المؤخرة.",
        "bridge_feet": "💡 كوبري المؤخرة (Glute Bridge): اضبط بعد قدميك لتكون الركبتان بزاوية 90 درجة تقريباً عند الصعود.",
        "pushup_lockout": "💡 تمرين الضغط: افرد ذراعيك بالكامل في نهاية كل عدة واقفل الحركة فوق.",
        "press_back_arch": "💡 دفع الأكتاف (Shoulder Press): شد عضلات بطنك وقف مستقيماً، وتجنب تقوس ظهرك للخلف أثناء الدفع.",
        "asymmetry": "💡 دفع الأكتاف: ادفع الذراعين بالتساوي معاً ولا تجعل ذراعاً تسبق الأخرى.",
        "lunge_depth": "💡 تمرين الطعن (Lunge): انزل بركبتك الخلفية قريباً من الأرض حتى يوازي الفخذ الأمامي الأرض.",
        "knee_forward": "💡 تمرين الطعن (Lunge): ركبتك الأمامية تندفع كثيراً أمام مشط قدمك، حافظ عليها فوق كعبك.",
        "lunge_torso": "💡 تمرين الطعن (Lunge): حافظ على صدرك مرفوعاً وجذعك مستقيماً دون الانحناء للأمام.",
    }

    advice_bank_en = {
        "lateral_wrists_high": "💡 Lateral Raise: Your wrists were rising higher than elbows. Lead with elbows to isolate side delts and prevent impingement.",
        "lateral_height": "💡 Lateral Raise: Stop at shoulder height (parallel to ground) to avoid excessive trap recruitment.",
        "lateral_elbow_bend": "💡 Lateral Raise: Keep a slight fixed elbow bend, don't bend arms into an upright row cheat.",
        "squat_depth": "💡 Squat: Depth didn't reach 90 degrees. Sink hips until thighs are parallel to ground to activate quads fully.",
        "chest_up": "💡 Squat: Chest was folding forward. Keep your chest proud and spine neutral to protect your back.",
        "knee_travel": "💡 Squat: Knees shot forward past toes. Sit back through your heels and hinge at hips first.",
        "wall_sit_depth": "💡 Wall Sit: Lower hips to 90 degrees until thighs are parallel to the ground.",
        "wall_sit_back": "💡 Wall Sit: Keep your upper and lower back firmly against the wall.",
        "tricep_arm_vertical": "💡 Overhead Tricep: Keep upper arms vertical next to ears; move strictly from the elbow joint.",
        "tricep_elbow_flare": "💡 Overhead Tricep: Keep elbows tucked close to your head, avoid flaring out.",
        "row_back_straight": "💡 Bent-Over Row: Keep your spine neutral and flat, avoid rounding your lower back.",
        "row_pull": "💡 Bent-Over Row: Drive elbows high past your torso and squeeze your shoulder blades together.",
        "elbow_pin": "💡 Bicep Curl: Keep elbows pinned to your ribs to fully isolate biceps and eliminate momentum.",
        "extend": "💡 Arm Training: Lower all the way down for a full eccentric stretch on every rep.",
        "hammer_higher": "💡 Hammer Curl: Curl to full peak contraction and squeeze forearms and brachialis.",
        "hammer_momentum": "💡 Hammer Curl: Keep torso stable, avoid rocking body backwards to swing weight.",
        "fly_elbow_bend": "💡 Chest Fly: Maintain a soft fixed bend, do not turn the exercise into a bench press.",
        "fly_lockout": "💡 Chest Fly: Avoid full elbow lockout to protect biceps tendons and shoulder joint.",
        "fly_overstretch": "💡 Chest Fly: Do not lower dumbbells below chest level to avoid anterior capsule strain.",
        "superman_neck": "💡 Superman: Keep gaze down at the floor, do not crane neck backwards.",
        "superman_knees": "💡 Superman: Keep knees straight and lift whole legs from hips and glutes.",
        "superman_lift": "💡 Superman: Lift chest and thighs higher to fully engage posterior chain.",
        "bridge_height": "💡 Glute Bridge: Drive hips up until thighs and torso align straight.",
        "bridge_overarch": "💡 Glute Bridge: Avoid lumbar overarching, squeeze glutes and push through heels.",
        "leg_raise_knees": "💡 Leg Raise: Keep legs straight, do not bend knees to shorten the lever.",
        "leg_raise_past_vertical": "💡 Leg Raise: Stop at vertical 90 degrees to maintain continuous abdominal tension.",
        "leg_raise_bottom": "💡 Leg Raise: Do not touch heels to floor at bottom, keep abs under tension.",
        "pushup_depth": "💡 Push-up: Lower chest close to the floor for a full 90-degree elbow bend.",
        "pushup_lockout": "💡 Push-up: Fully extend arms and lock out at the top of each repetition.",
        "dips_depth": "💡 Dips: Bend elbows to full 90 degrees to properly target triceps.",
        "dips_overstretch": "💡 Dips: Do not dip excessively deep to prevent anterior shoulder strain.",
        "lunge_depth": "💡 Lunge: Lower back knee close to the floor for full quad and glute engagement.",
        "lunge_torso": "💡 Lunge: Keep torso upright and chest proud, avoid leaning forward.",
        "asymmetry": "💡 Shoulder Press: Press both weights symmetrically with equal power and speed.",
        "press_back_arch": "💡 Shoulder Press: Brace core and stand tall, avoid arching your lower back.",
    }

    spoken_cues_map_ar = {
        "lateral_wrists_high": "قود الحركة بكوعك وما ترفعش سواعدك فوق الكوع",
        "lateral_height": "توقف عند مستوى الكتف وما ترفعش الأوزان أعلى",
        "lateral_elbow_bend": "حافظ على ثبات كوعك وما تحولش الرفرفة لسحب",
        "squat_depth": "انزل لعمق متوازي تسعين درجة كاملة",
        "depth": "انزل لعمق كافي لتحقيق المدى الحركي الكامل",
        "chest_up": "افرد ضهرك وما تميلش بجسمك لقدام",
        "knee_travel": "ارجع بحوضك لورا وما تخليش ركبتك تسبق مشط رجلك",
        "tricep_arm_vertical": "ثبت عضدك رأسياً جنب ودانك",
        "tricep_elbow_flare": "ضم كوعك للداخل وتجنب فتحه للخارج",
        "tricep_back_arch": "افرد ضهرك وشد بطنك وما تقوسش ضهرك",
        "row_torso_angle": "انحنِ بجذعك 45 درجة وما تقفش مستقيم",
        "row_back_straight": "افرد ضهرك وحافظ على استقامة العمود الفقري",
        "row_momentum": "اتمرن بشكل أبطأ وثبت جسمك وبلاش مرجحة",
        "elbow_pin": "ثبت كوعك جنب ضلوعك واعزل الباي",
        "elbow_swing": "بلاش مرجحة في كوعك وثبته جنب ضلوعك",
        "curl_higher": "ارفع الوزن لأعلى نقطة واقفل الباي بالكامل",
        "extend": "افرد دراعك للآخر لتحقيق استطالة كاملة",
        "pushup_depth": "انزل بصدرك قريب من الأرض بزاوية 90 درجة",
        "hip_sag": "ارفع حوضك وافرد ضهرك كالمسطرة",
        "hip_pike": "انزل بحوضك ليكون جسمك في خط مستقيم",
        "leg_raise_knees": "افرد ركبتك واستقيم برجلك",
        "leg_raise_back_arch": "الصق أسفل ضهرك بالأرض واضغط عضلات بطنك",
        "superman_neck": "بص في الأرض وما ترفعش رقبتك لورا",
        "bridge_overarch": "ما تقوسش أسفل ضهرك واضغط على عضلات المؤخرة",
        "momentum": "اتمرن بشكل أبطأ وتحكم في الوزن",
        "hammer_momentum": "اتمرن بشكل أبطأ وثبت ضهرك وبلاش مرجحة",
    }

    spoken_cues_map_en = {
        "lateral_wrists_high": "lead with your elbows and keep wrists lower than elbows",
        "lateral_height": "stop at shoulder height to avoid trap strain",
        "lateral_elbow_bend": "keep a fixed elbow bend, avoid turning it into a row",
        "squat_depth": "squat deeper to parallel 90 degrees",
        "depth": "hit full range of motion depth",
        "chest_up": "keep your back straight and chest proud, don't collapse forward",
        "knee_travel": "sit back into your hips, don't let knees shoot past toes",
        "tricep_arm_vertical": "keep your upper arms vertical next to your ears",
        "tricep_elbow_flare": "keep elbows tucked in close to your head",
        "tricep_back_arch": "keep your back straight and core braced, don't arch",
        "row_torso_angle": "hinge forward 45 degrees, don't stand upright",
        "row_back_straight": "keep your spine neutral and flat, do not round your back",
        "row_momentum": "slow down and control the weight, stop using momentum",
        "elbow_pin": "pin your elbows to your ribs to isolate biceps",
        "elbow_swing": "stop swinging your elbows, keep them locked to your sides",
        "curl_higher": "curl all the way up for full peak contraction",
        "extend": "lower all the way down for a full arm stretch",
        "pushup_depth": "lower your chest to 90 degrees",
        "hip_sag": "keep your back straight and lift your hips like a plank",
        "hip_pike": "lower your hips into a straight neutral line",
        "leg_raise_knees": "keep your legs straight, don't bend knees",
        "leg_raise_back_arch": "keep your lower back glued to the floor",
        "superman_neck": "keep your gaze on the floor, don't crane your neck",
        "bridge_overarch": "avoid arching your lower back, squeeze your glutes",
        "momentum": "train slower and control the weight with steady tempo",
        "hammer_momentum": "slow down, control the tempo and avoid swinging",
    }

    bank = advice_bank_ar if is_ar else advice_bank_en

    for k, count in sorted_mistakes:
        if k in bank and len(coach_advice) < 3:
            coach_advice.append(bank[k])

    # Synthesize spoken voice advice for workout closing announcement
    spoken_points_ar = [spoken_cues_map_ar[k] for k, _ in sorted_mistakes if k in spoken_cues_map_ar][:2]
    spoken_points_en = [spoken_cues_map_en[k] for k, _ in sorted_mistakes if k in spoken_cues_map_en][:2]

    if spoken_points_ar:
        bullet_ar = "، و".join(spoken_points_ar)
        if "أبطأ" not in bullet_ar:
            spoken_summary_ar = f"عاش يا بطل! أنهيت تمرينك. ملاحظة الكوتش للجلسة الجاية: خلي بالك {bullet_ar}، واتمرن بشكل أبطأ للتحكم بالوزن."
        else:
            spoken_summary_ar = f"عاش يا بطل! أنهيت تمرينك. ملاحظة الكوتش للجلسة الجاية: خلي بالك {bullet_ar}."
    else:
        spoken_summary_ar = "عاش يا بطل! أنهيت تمرينك بأداء ممتاز وفورمة حديد بدون أي أخطاء، استمر على نفس المستوى!"

    if spoken_points_en:
        bullet_en = ", and ".join(spoken_points_en)
        if "slower" not in bullet_en:
            spoken_summary_en = f"Great workout! Key coach notes for next time: watch out to {bullet_en}, and train slower to control the tempo."
        else:
            spoken_summary_en = f"Great workout! Key coach notes for next time: watch out to {bullet_en}."
    else:
        spoken_summary_en = "Outstanding execution! You completed the workout with championship form and zero mistakes. Keep it up!"

    if not coach_advice:
        if avg_score >= 85:
            coach_advice.append(
                "🌟 أداء احترافي ممتاز! حركتك متطابقة مع المعايير البيوميكانيكية النموذجية. استمر على هذا الثبات، ويمكنك زيادة الوزن أو مدة الثبات تدريجياً في الجلسة القادمة."
                if is_ar else
                "🌟 Outstanding execution! Your form matches clinical biomechanical standards. Keep this momentum and gradually advance intensity!"
            )
        else:
            coach_advice.append(
                "💪 تمرين رائع ومجهود محترم! حافظ على وتيرة تدريب منتظمة مع التركيز على المدى الحركي الكامل في كل عدة."
                if is_ar else
                "💪 Solid effort! Maintain regular training cadence while focusing on full range of motion on each repetition."
            )

    return {
        "exercise_name": ex_name,
        "target_muscle": target_muscle,
        "is_hold": is_hold,
        "metric_label": metric_label,
        "metric_value": metric_val,
        "avg_score": round(avg_score, 1),
        "grade": grade,
        "grade_text": grade_ar if is_ar else grade_en,
        "coach_advice": coach_advice,
        "mistake_counts": valid_mistakes,
        "spoken_summary": spoken_summary_ar if is_ar else spoken_summary_en,
        "spoken_summary_ar": spoken_summary_ar,
        "spoken_summary_en": spoken_summary_en,
    }


# ===================================================================
# PoseAnalyzer
# ===================================================================
_SHARED_LANDMARKER = None
_SHARED_LANDMARKER_KEY = None
_SHARED_LANDMARKER_LOCK = threading.Lock()

# The landmarker above is process-wide and runs in MediaPipe VIDEO mode,
# which requires strictly increasing timestamps across *every* call on that
# instance. Per-session timestamps restart near zero, so after a long
# session a new session's frames carried timestamps below the previous
# session's last one and MediaPipe silently dropped/rejected them
# (person_detected=false, ~1ms server time, on a clearly visible pose).
# Timestamps therefore come from one global monotonic source, assigned
# inside _SHARED_LANDMARKER_LOCK: elapsed monotonic time since import,
# never below last+1, regardless of which analyzer/session asks.
_VIDEO_TS_EPOCH_MONOTONIC = time.monotonic()
_LAST_VIDEO_TS_MS = 0

# Internal pose-engine health, exposed (sanitized) via pose_engine_status()
# for /ready. Distinguishes "inference error" from "ran fine, no person",
# which both surface to clients as person_detected=false. No exception
# messages, paths or user data are stored here.
_POSE_ENGINE_STATE: dict[str, Any] = {
    "loaded": False,
    "loaded_variant": None,
    "model_file": None,
    "warmup": "not_started",  # not_started | running | ok | failed
    "last_outcome": "not_run",  # not_run | person | no_person | error
    "inference_count": 0,
    "person_count": 0,
    "error_count": 0,
    "last_error_type": None,
    "last_timestamp_ms": None,
    "last_inference_ms": None,
}


def _next_video_timestamp_ms() -> int:
    """Next global VIDEO-mode timestamp. Caller must hold the shared lock."""
    global _LAST_VIDEO_TS_MS
    candidate = int((time.monotonic() - _VIDEO_TS_EPOCH_MONOTONIC) * 1000)
    ts_ms = max(candidate, _LAST_VIDEO_TS_MS + 1)
    _LAST_VIDEO_TS_MS = ts_ms
    _POSE_ENGINE_STATE["last_timestamp_ms"] = ts_ms
    return ts_ms


def pose_engine_status() -> dict:
    """Sanitized, JSON-safe pose-engine state for /ready (no secrets)."""
    status = dict(_POSE_ENGINE_STATE)
    status["configured_variant"] = pose_model_variant()
    return status


def warmup_pose_model() -> bool:
    """Load MediaPipe + model once at startup so first camera frame is fast."""
    _POSE_ENGINE_STATE["warmup"] = "running"
    analyzer = PoseAnalyzer(enable_audio=False, lang="en")
    try:
        # A blank frame must run inference and find nobody; an inference
        # error (model/MediaPipe broken) is a failed warmup, not a pass.
        analyzer.extract_landmarks(np.zeros((256, 256, 3), dtype=np.uint8), 1)
        ok = analyzer.last_inference_status in ("person", "no_person")
    except Exception:
        logger.warning("Pose model warmup failed", exc_info=True)
        ok = False
    finally:
        analyzer.release()
    _POSE_ENGINE_STATE["warmup"] = "ok" if ok else "failed"
    return ok


class PoseAnalyzer:
    """
    Main class: auto side-detection, 2D angles, contextual coaching.
    """

    # ---------- Per-side joint definitions ----------
    _JOINTS = {
        ExerciseType.BICEP_CURL: {
            "left": {
                "elbow":    (LM["L_SHOULDER"], LM["L_ELBOW"], LM["L_WRIST"]),
                "shoulder": (LM["L_HIP"],      LM["L_SHOULDER"], LM["L_ELBOW"]),
            },
            "right": {
                "elbow":    (LM["R_SHOULDER"], LM["R_ELBOW"], LM["R_WRIST"]),
                "shoulder": (LM["R_HIP"],      LM["R_SHOULDER"], LM["R_ELBOW"]),
            },
        },
        ExerciseType.HAMMER_CURL: {
            "left": {
                "elbow":    (LM["L_SHOULDER"], LM["L_ELBOW"], LM["L_WRIST"]),
                "shoulder": (LM["L_HIP"],      LM["L_SHOULDER"], LM["L_ELBOW"]),
            },
            "right": {
                "elbow":    (LM["R_SHOULDER"], LM["R_ELBOW"], LM["R_WRIST"]),
                "shoulder": (LM["R_HIP"],      LM["R_SHOULDER"], LM["R_ELBOW"]),
            },
        },
        ExerciseType.SQUAT: {
            "left": {
                "hip":   (LM["L_SHOULDER"], LM["L_HIP"],  LM["L_KNEE"]),
                "knee":  (LM["L_HIP"],      LM["L_KNEE"], LM["L_ANKLE"]),
                "ankle": (LM["L_KNEE"],     LM["L_ANKLE"], LM["L_FOOT"]),
            },
            "right": {
                "hip":   (LM["R_SHOULDER"], LM["R_HIP"],  LM["R_KNEE"]),
                "knee":  (LM["R_HIP"],      LM["R_KNEE"], LM["R_ANKLE"]),
                "ankle": (LM["R_KNEE"],     LM["R_ANKLE"], LM["R_FOOT"]),
            },
        },
        ExerciseType.WALL_SIT: {
            "left": {
                "hip":   (LM["L_SHOULDER"], LM["L_HIP"],  LM["L_KNEE"]),
                "knee":  (LM["L_HIP"],      LM["L_KNEE"], LM["L_ANKLE"]),
                "ankle": (LM["L_KNEE"],     LM["L_ANKLE"], LM["L_FOOT"]),
            },
            "right": {
                "hip":   (LM["R_SHOULDER"], LM["R_HIP"],  LM["R_KNEE"]),
                "knee":  (LM["R_HIP"],      LM["R_KNEE"], LM["R_ANKLE"]),
                "ankle": (LM["R_KNEE"],     LM["R_ANKLE"], LM["R_FOOT"]),
            },
        },
        ExerciseType.LUNGE: {
            "left": {
                "hip":   (LM["L_SHOULDER"], LM["L_HIP"],  LM["L_KNEE"]),
                "knee":  (LM["L_HIP"],      LM["L_KNEE"], LM["L_ANKLE"]),
                "ankle": (LM["L_KNEE"],     LM["L_ANKLE"], LM["L_FOOT"]),
            },
            "right": {
                "hip":   (LM["R_SHOULDER"], LM["R_HIP"],  LM["R_KNEE"]),
                "knee":  (LM["R_HIP"],      LM["R_KNEE"], LM["R_ANKLE"]),
                "ankle": (LM["R_KNEE"],     LM["R_ANKLE"], LM["R_FOOT"]),
            },
        },
        ExerciseType.GLUTE_BRIDGE: {
            "left": {
                "hip":   (LM["L_SHOULDER"], LM["L_HIP"],  LM["L_KNEE"]),
                "knee":  (LM["L_HIP"],      LM["L_KNEE"], LM["L_ANKLE"]),
            },
            "right": {
                "hip":   (LM["R_SHOULDER"], LM["R_HIP"],  LM["R_KNEE"]),
                "knee":  (LM["R_HIP"],      LM["R_KNEE"], LM["R_ANKLE"]),
            },
        },
        ExerciseType.PUSH_UP: {
            "left": {
                "elbow":    (LM["L_SHOULDER"], LM["L_ELBOW"], LM["L_WRIST"]),
                "shoulder": (LM["L_HIP"],      LM["L_SHOULDER"], LM["L_ELBOW"]),
                "hip":      (LM["L_SHOULDER"], LM["L_HIP"],  LM["L_KNEE"]),
            },
            "right": {
                "elbow":    (LM["R_SHOULDER"], LM["R_ELBOW"], LM["R_WRIST"]),
                "shoulder": (LM["R_HIP"],      LM["R_SHOULDER"], LM["R_ELBOW"]),
                "hip":      (LM["R_SHOULDER"], LM["R_HIP"],  LM["R_KNEE"]),
            },
        },
        ExerciseType.CHEST_FLY: {
            "left": {
                "shoulder": (LM["L_HIP"],      LM["L_SHOULDER"], LM["L_ELBOW"]),
                "elbow":    (LM["L_SHOULDER"], LM["L_ELBOW"],    LM["L_WRIST"]),
            },
            "right": {
                "shoulder": (LM["R_HIP"],      LM["R_SHOULDER"], LM["R_ELBOW"]),
                "elbow":    (LM["R_SHOULDER"], LM["R_ELBOW"],    LM["R_WRIST"]),
            },
        },
        ExerciseType.SUPERMAN: {
            "left": {
                "hip":      (LM["L_SHOULDER"], LM["L_HIP"],  LM["L_KNEE"]),
                "shoulder": (LM["L_ELBOW"],    LM["L_SHOULDER"], LM["L_HIP"]),
            },
            "right": {
                "hip":      (LM["R_SHOULDER"], LM["R_HIP"],  LM["R_KNEE"]),
                "shoulder": (LM["R_ELBOW"],    LM["R_SHOULDER"], LM["R_HIP"]),
            },
        },
        ExerciseType.BENT_OVER_ROW: {
            "left": {
                "elbow":    (LM["L_SHOULDER"], LM["L_ELBOW"], LM["L_WRIST"]),
                "shoulder": (LM["L_HIP"],      LM["L_SHOULDER"], LM["L_ELBOW"]),
                "hip":      (LM["L_SHOULDER"], LM["L_HIP"],  LM["L_KNEE"]),
            },
            "right": {
                "elbow":    (LM["R_SHOULDER"], LM["R_ELBOW"], LM["R_WRIST"]),
                "shoulder": (LM["R_HIP"],      LM["R_SHOULDER"], LM["R_ELBOW"]),
                "hip":      (LM["R_SHOULDER"], LM["R_HIP"],  LM["R_KNEE"]),
            },
        },
        ExerciseType.SHOULDER_PRESS: {
            "left": {
                "elbow":    (LM["L_SHOULDER"], LM["L_ELBOW"], LM["L_WRIST"]),
                "shoulder": (LM["L_HIP"],      LM["L_SHOULDER"], LM["L_ELBOW"]),
            },
            "right": {
                "elbow":    (LM["R_SHOULDER"], LM["R_ELBOW"], LM["R_WRIST"]),
                "shoulder": (LM["R_HIP"],      LM["R_SHOULDER"], LM["R_ELBOW"]),
            },
        },
        ExerciseType.LATERAL_RAISE: {
            "left": {
                "shoulder": (LM["L_HIP"],      LM["L_SHOULDER"], LM["L_ELBOW"]),
                "elbow":    (LM["L_SHOULDER"], LM["L_ELBOW"],    LM["L_WRIST"]),
            },
            "right": {
                "shoulder": (LM["R_HIP"],      LM["R_SHOULDER"], LM["R_ELBOW"]),
                "elbow":    (LM["R_SHOULDER"], LM["R_ELBOW"],    LM["R_WRIST"]),
            },
        },
        ExerciseType.DIPS: {
            "left": {
                "elbow":    (LM["L_SHOULDER"], LM["L_ELBOW"], LM["L_WRIST"]),
                "shoulder": (LM["L_HIP"],      LM["L_SHOULDER"], LM["L_ELBOW"]),
                "hip":      (LM["L_SHOULDER"], LM["L_HIP"],  LM["L_KNEE"]),
            },
            "right": {
                "elbow":    (LM["R_SHOULDER"], LM["R_ELBOW"], LM["R_WRIST"]),
                "shoulder": (LM["R_HIP"],      LM["R_SHOULDER"], LM["R_ELBOW"]),
                "hip":      (LM["R_SHOULDER"], LM["R_HIP"],  LM["R_KNEE"]),
            },
        },
        ExerciseType.OVERHEAD_TRICEP: {
            "left": {
                "elbow":    (LM["L_SHOULDER"], LM["L_ELBOW"], LM["L_WRIST"]),
                "shoulder": (LM["L_HIP"],      LM["L_SHOULDER"], LM["L_ELBOW"]),
            },
            "right": {
                "elbow":    (LM["R_SHOULDER"], LM["R_ELBOW"], LM["R_WRIST"]),
                "shoulder": (LM["R_HIP"],      LM["R_SHOULDER"], LM["R_ELBOW"]),
            },
        },
        ExerciseType.PLANK: {
            "left": {
                "hip":      (LM["L_SHOULDER"], LM["L_HIP"],  LM["L_KNEE"]),
                "shoulder": (LM["L_HIP"],      LM["L_SHOULDER"], LM["L_ELBOW"]),
                "knee":     (LM["L_HIP"],      LM["L_KNEE"], LM["L_ANKLE"]),
            },
            "right": {
                "hip":      (LM["R_SHOULDER"], LM["R_HIP"],  LM["R_KNEE"]),
                "shoulder": (LM["R_HIP"],      LM["R_SHOULDER"], LM["R_ELBOW"]),
                "knee":     (LM["R_HIP"],      LM["R_KNEE"], LM["R_ANKLE"]),
            },
        },
        ExerciseType.LEG_RAISE: {
            "left": {
                "hip":  (LM["L_SHOULDER"], LM["L_HIP"], LM["L_ANKLE"]),
                "knee": (LM["L_HIP"],      LM["L_KNEE"], LM["L_ANKLE"]),
            },
            "right": {
                "hip":  (LM["R_SHOULDER"], LM["R_HIP"], LM["R_ANKLE"]),
                "knee": (LM["R_HIP"],      LM["R_KNEE"], LM["R_ANKLE"]),
            },
        },
    }

    _REP_CONFIG = {
        ExerciseType.BICEP_CURL: {
            "primary": "elbow",
            "start": 140,
            "bottom": 60,
        },
        ExerciseType.HAMMER_CURL: {
            "primary": "elbow",
            "start": 140,
            "bottom": 65,
        },
        ExerciseType.SQUAT: {
            "primary": "knee",
            "start": 155,
            "bottom": 110,
        },
        ExerciseType.WALL_SIT: {
            "primary": "knee",
            "start": 140,
            "bottom": 95,
        },
        ExerciseType.LUNGE: {
            "primary": "knee",
            "start": 155,
            "bottom": 110,
        },
        ExerciseType.GLUTE_BRIDGE: {
            "primary": "hip",
            "start": 110,
            "bottom": 165,
        },
        ExerciseType.PUSH_UP: {
            "primary": "elbow",
            "start": 150,
            "bottom": 95,
        },
        ExerciseType.CHEST_FLY: {
            "primary": "shoulder",
            "start": 80,
            "bottom": 35,
        },
        ExerciseType.SUPERMAN: {
            "primary": "hip",
            "start": 175,
            "bottom": 166,
        },
        ExerciseType.BENT_OVER_ROW: {
            "primary": "elbow",
            "start": 150,
            "bottom": 85,
        },
        ExerciseType.SHOULDER_PRESS: {
            "primary": "elbow",
            "start": 100,
            "bottom": 160,
        },
        ExerciseType.LATERAL_RAISE: {
            "primary": "shoulder",
            "start": 30,
            "bottom": 85,
        },
        ExerciseType.DIPS: {
            "primary": "elbow",
            "start": 150,
            "bottom": 95,
        },
        ExerciseType.OVERHEAD_TRICEP: {
            "primary": "elbow",
            "start": 80,
            "bottom": 150,
        },
        ExerciseType.PLANK: {
            "primary": "hip",
            "start": 165,
            "bottom": 150,
        },
        ExerciseType.LEG_RAISE: {
            "primary": "hip",
            "start": 160,
            "bottom": 100,
        },
    }

    def __init__(
        self,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
        dtw_threshold: float = 25.0,
        enable_audio: bool = True,
        lang: str = "ar",
    ):
        self._det_conf = min_detection_confidence
        self._trk_conf = min_tracking_confidence
        self.dtw_threshold = dtw_threshold
        self.lang = lang
        self._last_ts_ms = -1
        # not_run | person | no_person | error | empty_frame. Internal
        # only: lets callers/logs tell an inference failure apart from a
        # frame that genuinely contains nobody (both return None).
        self.last_inference_status = "not_run"
        self._landmarker = None
        self.audio = AudioFeedback(enabled=enable_audio, lang=lang)

    def set_language(self, lang: str):
        """Update language for both analyzer and its audio engine."""
        if lang in ("ar", "en"):
            self.lang = lang
            self.audio.set_language(lang)

    def get_tip_text(self, tip: tuple[str, str], lang: Optional[str] = None) -> str:
        """Translate tip tuple (text, key) according to given or default language."""
        target_lang = lang or self.lang
        raw_text, key = tip
        if key in COACH_TIPS_I18N:
            return COACH_TIPS_I18N[key].get(target_lang) or COACH_TIPS_I18N[key].get("en") or raw_text
        return raw_text

    def get_coaching_dict(self, tip: tuple[str, str]) -> dict[str, str]:
        """Return dict with both Arabic and English coaching tips."""
        raw_text, key = tip
        info = COACH_TIPS_I18N.get(key, {})
        return {
            "key": key,
            "ar": info.get("ar", raw_text),
            "en": info.get("en", raw_text),
        }

    # ------------------------------------------------------------------
    def _get_landmarker(self):
        # One process-wide landmarker: creating it per WebSocket session
        # reloads the .task model and makes the first seconds feel frozen.
        # detect_for_video is serialized in extract_landmarks (VIDEO mode
        # is stateful), which also caps CPU on the 1-vCPU instance.
        global _SHARED_LANDMARKER, _SHARED_LANDMARKER_KEY
        key = (pose_model_variant(), self._det_conf, self._trk_conf)
        if _SHARED_LANDMARKER is None or _SHARED_LANDMARKER_KEY != key:
            from mediapipe.tasks.python import BaseOptions
            from mediapipe.tasks.python.vision import (
                PoseLandmarker,
                PoseLandmarkerOptions,
                RunningMode,
            )
            model_path = _ensure_model()
            opts = PoseLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=model_path),
                running_mode=RunningMode.VIDEO,
                num_poses=1,
                min_pose_detection_confidence=self._det_conf,
                min_tracking_confidence=self._trk_conf,
                output_segmentation_masks=False,
            )
            new_landmarker = PoseLandmarker.create_from_options(opts)
            old_landmarker = _SHARED_LANDMARKER
            _SHARED_LANDMARKER = new_landmarker
            _SHARED_LANDMARKER_KEY = key
            _POSE_ENGINE_STATE["loaded"] = True
            _POSE_ENGINE_STATE["loaded_variant"] = key[0]
            # Basename only (e.g. lite requested but full bundled fallback
            # actually loaded) — never a filesystem path.
            _POSE_ENGINE_STATE["model_file"] = Path(model_path).name
            if old_landmarker is not None and old_landmarker is not new_landmarker:
                try:
                    old_landmarker.close()
                except Exception:
                    logger.debug("Closing replaced pose landmarker failed",
                                 exc_info=True)
        self._landmarker = _SHARED_LANDMARKER
        return self._landmarker

    def release(self):
        # Shared landmarker intentionally stays warm for the next session.
        self._landmarker = None
        self.audio.shutdown()

    # ------------------------------------------------------------------
    # Landmark extraction
    # ------------------------------------------------------------------
    def extract_landmarks(
        self, frame: np.ndarray, ts_ms: Optional[int] = None
    ) -> Optional[list]:
        """Run pose inference; return landmarks or None.

        ``ts_ms`` is accepted for call-site compatibility but ignored: the
        shared VIDEO-mode landmarker needs timestamps that increase across
        all sessions, so the timestamp is assigned from the global
        monotonic source inside the shared lock (see _next_video_timestamp_ms).
        A per-session value restarting near zero is exactly what made new
        sessions silently lose detections after a previous long session.

        None means either no person or an inference error; check
        ``self.last_inference_status`` (internal) to tell them apart.
        """
        if frame is None or frame.size == 0:
            self.last_inference_status = "empty_frame"
            return None

        started = time.perf_counter()
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp = _load_mediapipe()
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            with _SHARED_LANDMARKER_LOCK:
                video_ts_ms = _next_video_timestamp_ms()
                self._last_ts_ms = video_ts_ms
                result = self._get_landmarker().detect_for_video(
                    image, video_ts_ms
                )
            landmarks = result.pose_landmarks[0] if result.pose_landmarks else None
            if landmarks is not None:
                for p in landmarks:
                    if getattr(p, "visibility", None) is None:
                        p.visibility = getattr(p, "presence", 1.0) or 1.0
        except Exception as e:
            self.last_inference_status = "error"
            _POSE_ENGINE_STATE["last_outcome"] = "error"
            _POSE_ENGINE_STATE["error_count"] += 1
            _POSE_ENGINE_STATE["last_error_type"] = type(e).__name__
            _POSE_ENGINE_STATE["last_inference_ms"] = round(
                (time.perf_counter() - started) * 1000, 1)
            logger.warning("MediaPipe inference error (%s): %s",
                           type(e).__name__, e)
            return None

        _POSE_ENGINE_STATE["inference_count"] += 1
        _POSE_ENGINE_STATE["last_error_type"] = None
        _POSE_ENGINE_STATE["last_inference_ms"] = round(
            (time.perf_counter() - started) * 1000, 1)
        if landmarks is None:
            self.last_inference_status = "no_person"
            _POSE_ENGINE_STATE["last_outcome"] = "no_person"
            return None
        self.last_inference_status = "person"
        _POSE_ENGINE_STATE["last_outcome"] = "person"
        _POSE_ENGINE_STATE["person_count"] += 1
        return landmarks

    # ------------------------------------------------------------------
    # 2D angle (more accurate from side view)
    # ------------------------------------------------------------------
    @staticmethod
    def calc_angle_2d(a, b, c) -> float:
        """
        Angle at vertex b using ONLY x,y coordinates.

        Why 2D instead of 3D?
        MediaPipe's z-coordinate is an ESTIMATE based on the 2D image.
        It's noisy and unreliable. When standing sideways (which we
        instruct the user to do), all the movement happens in the
        camera's x-y plane, so x,y gives the MOST accurate angle.

        Formula: cos(theta) = (BA . BC) / (|BA| * |BC|)
        """
        ba = np.array([a[0] - b[0], a[1] - b[1]])
        bc = np.array([c[0] - b[0], c[1] - b[1]])
        n1 = np.linalg.norm(ba)
        n2 = np.linalg.norm(bc)
        if n1 < 1e-9 or n2 < 1e-9:
            return 0.0
        cos = np.clip(np.dot(ba, bc) / (n1 * n2), -1.0, 1.0)
        return float(np.degrees(np.arccos(cos)))

    @staticmethod
    def calculate_3d_angle(a, b, c) -> float:
        """
        Calculate 3D angle at vertex b using x, y, z coordinates.
        Formula: cos(theta) = (BA . BC) / (|BA| * |BC|)
        """
        ba = a - b
        bc = c - b
        n1 = np.linalg.norm(ba)
        n2 = np.linalg.norm(bc)
        if n1 < 1e-9 or n2 < 1e-9:
            return 0.0
        cos = np.clip(np.dot(ba, bc) / (n1 * n2), -1.0, 1.0)
        return float(np.degrees(np.arccos(cos)))

    # ------------------------------------------------------------------
    # Side detection
    # ------------------------------------------------------------------
    def detect_active_side(
        self, landmarks: list, exercise: ExerciseType
    ) -> str:
        """
        Determine which side is facing the camera using key shoulder, elbow, hip, and knee landmarks.
        Uses a scale-normalized combination of landmark visibility and Z depth (closer/more negative is better),
        with hysteresis to eliminate side-flickering and guarantee rock-solid tracking.
        """
        l_sh = landmarks[LM["L_SHOULDER"]]
        r_sh = landmarks[LM["R_SHOULDER"]]
        l_hip = landmarks[LM["L_HIP"]]
        r_hip = landmarks[LM["R_HIP"]]
        l_elb = landmarks[LM["L_ELBOW"]]
        r_elb = landmarks[LM["R_ELBOW"]]
        l_knee = landmarks[LM["L_KNEE"]]
        r_knee = landmarks[LM["R_KNEE"]]

        # Visibility score (higher is better) across upper and lower body
        l_vis = (_safe_vis(l_sh) + _safe_vis(l_hip) + _safe_vis(l_elb) + _safe_vis(l_knee)) / 4.0
        r_vis = (_safe_vis(r_sh) + _safe_vis(r_hip) + _safe_vis(r_elb) + _safe_vis(r_knee)) / 4.0

        # Depth score (smaller/more negative is closer to camera)
        l_depth = (getattr(l_sh, "z", 0.0) + getattr(l_hip, "z", 0.0)) / 2.0
        r_depth = (getattr(r_sh, "z", 0.0) + getattr(r_hip, "z", 0.0)) / 2.0

        # Combined score: Vis - Depth
        l_score = l_vis - (l_depth * 1.5)
        r_score = r_vis - (r_depth * 1.5)

        # Apply hysteresis to prevent rapid flickering between left and right side
        current = getattr(self, "_last_detected_side", "left")
        threshold = 0.12  # Must beat current side by 12% to switch
        if current == "left":
            chosen = "right" if r_score > (l_score + threshold) else "left"
        else:
            chosen = "left" if l_score > (r_score + threshold) else "right"

        self._last_detected_side = chosen
        return chosen

    # ------------------------------------------------------------------
    # Feature extraction
    # ------------------------------------------------------------------
    def extract_features(
        self, landmarks: list, exercise: ExerciseType, side: str
    ) -> Optional[dict[str, float]]:
        """Extract 2D angles for the given side."""
        jmap = self._JOINTS.get(exercise, {}).get(side)
        if not jmap:
            return None

        features = {}
        for name, (ia, ib, ic) in jmap.items():
            la, lb, lc = landmarks[ia], landmarks[ib], landmarks[ic]
            # Accept lower visibility since we're only using x,y
            if min(_safe_vis(la), _safe_vis(lb), _safe_vis(lc)) < 0.15:
                return None
            a = [la.x, la.y]
            b = [lb.x, lb.y]
            c = [lc.x, lc.y]
            features[name] = self.calc_angle_2d(a, b, c)

        return features

    def extract_side_features_3d(
        self, landmarks: list, exercise_type: ExerciseType, side: str
    ) -> Optional[dict[str, float]]:
        """Extract 3D angles for a specific exercise and side."""
        jmap = self._JOINTS[exercise_type].get(side)
        if not jmap:
            return None

        features = {}
        for name, (ia, ib, ic) in jmap.items():
            la, lb, lc = landmarks[ia], landmarks[ib], landmarks[ic]
            if min(_safe_vis(la), _safe_vis(lb), _safe_vis(lc)) < 0.15:
                return None
            a = np.array([la.x, la.y, la.z])
            b = np.array([lb.x, lb.y, lb.z])
            c = np.array([lc.x, lc.y, lc.z])
            features[name] = self.calculate_3d_angle(a, b, c)

        return features

    # ------------------------------------------------------------------
    # Orientation
    # ------------------------------------------------------------------
    @staticmethod
    def detect_orientation(landmarks: list) -> str:
        """
        Scale-invariant, 3D-aware orientation detection (front vs side profile).
        Evaluates horizontal shoulder and hip spread normalized by torso height,
        combined with Z-depth disparity between left and right sides.
        """
        l_sh = landmarks[LM["L_SHOULDER"]]
        r_sh = landmarks[LM["R_SHOULDER"]]
        l_hip = landmarks[LM["L_HIP"]]
        r_hip = landmarks[LM["R_HIP"]]

        # Scale-invariant torso height
        sh_mid_y = (l_sh.y + r_sh.y) / 2.0
        hip_mid_y = (l_hip.y + r_hip.y) / 2.0
        torso_h = max(0.18, abs(hip_mid_y - sh_mid_y))

        # Normalized horizontal spreads
        sh_ratio = abs(l_sh.x - r_sh.x) / torso_h
        hip_ratio = abs(l_hip.x - r_hip.x) / torso_h
        body_spread = (sh_ratio * 0.65) + (hip_ratio * 0.35)

        # 3D Depth disparity between shoulders
        z_disparity = abs(getattr(l_sh, "z", 0.0) - getattr(r_sh, "z", 0.0))

        # In true side view: shoulders overlap or one is far in front (high z_disparity, small body_spread)
        if body_spread < 0.48 or z_disparity > 0.18:
            return "side"
        elif body_spread > 0.62 and z_disparity < 0.12:
            return "front"
        else:
            # Transition zone (e.g. 45 degrees): comfortable default to side for profile exercises
            return "side" if z_disparity >= 0.10 else "front"

    # ------------------------------------------------------------------
    # FORM COACHING — the interactive feedback brain
    # ------------------------------------------------------------------
    def coach_bicep_curl(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[str]:
        """
        Analyse current form and return specific correction messages.
        """
        tips: list[str] = []

        elbow_angle = angles.get("elbow", 90)
        shoulder_angle = angles.get("shoulder", 20)

        # --- 1. Shoulder stability (upper arm should stay still) ---
        if shoulder_angle > 45:
            tips.append(("You are swinging your upper arm. Try to keep your elbow pinned to your side to isolate the bicep.", "swing"))
        elif shoulder_angle > 35:
            tips.append(("Pin your elbow to your ribs and keep it stable.", "elbow_pin"))

        # --- 2. Track shoulder angle over the rep to detect momentum ---
        if rep_state.phase in ("descending", "ascending"):
            rep_state.shoulder_angles.append(shoulder_angle)
            if len(rep_state.shoulder_angles) > 10:
                sh_range = max(rep_state.shoulder_angles) - min(rep_state.shoulder_angles)
                if sh_range > 20:
                    tips.append(("You are using momentum. Slow down and control the movement.", "momentum"))

        # --- 3. Range of motion at the TOP (full curl) ---
        if rep_state.phase == "ascending" and rep_state.min_angle > 75:
            tips.append(("Curl higher! Bring your hand closer to your shoulder to fully contract the bicep.", "curl_higher"))

        # --- 4. Range of motion at BOTTOM (full extension) ---
        if rep_state.phase == "idle" and rep_state.max_angle < 130 and rep_state.rep_count > 0:
            tips.append(("Lower the weight all the way down for a full stretch in your arm.", "extend"))

        # --- 5. Body lean check (scale-invariant normalized by torso height) ---
        if side == "left":
            sh = landmarks[LM["L_SHOULDER"]]
            hp = landmarks[LM["L_HIP"]]
        else:
            sh = landmarks[LM["R_SHOULDER"]]
            hp = landmarks[LM["R_HIP"]]

        torso_h = max(0.15, abs(sh.y - hp.y))
        lean_ratio = abs(sh.x - hp.x) / torso_h
        if lean_ratio > 0.25:
            tips.append(("Stand up straight and engage your core. Don't lean back.", "lean"))

        return tips

    def coach_squat(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse squat form from side view with rigorous biomechanical checks."""
        tips: list[tuple[str, str]] = []

        knee_angle = angles.get("knee", 160)
        hip_angle = angles.get("hip", 170)

        # --- 1. Depth check (thighs must reach parallel, knee <= 100°) ---
        if rep_state.phase == "ascending" and rep_state.min_angle > 105:
            tips.append(("Squat deeper! Bring thighs parallel to the floor (90-degree knee bend).", "squat_depth"))

        # --- 2. Back / Torso angle (avoid folding forward / Good Morning squat) ---
        if hip_angle < 80 and knee_angle > 90:
            tips.append(("Keep your chest proud, avoid folding your torso forward.", "chest_up"))

        # --- 3. Forward knee travel (knees shooting too far past toes) ---
        if side == "left":
            kn = landmarks[LM["L_KNEE"]]
            an = landmarks[LM["L_ANKLE"]]
            sh = landmarks[LM["L_SHOULDER"]]
            hp = landmarks[LM["L_HIP"]]
        else:
            kn = landmarks[LM["R_KNEE"]]
            an = landmarks[LM["R_ANKLE"]]
            sh = landmarks[LM["R_SHOULDER"]]
            hp = landmarks[LM["R_HIP"]]
            
        torso_height = abs(sh.y - hp.y) or 0.3
        max_knee_forward = torso_height * 0.40  # Max horizontal offset allowed is 40% of torso length
        
        knee_travel = kn.x - an.x
        if abs(knee_travel) > max_knee_forward:
            tips.append(("Sit back through your heels, don't let knees shoot excessively forward.", "knee_travel"))

        # --- 4. Standing up fully & lockout ---
        if rep_state.phase == "idle" and rep_state.max_angle < 155 and rep_state.rep_count > 0:
            tips.append(("Stand up completely, locking out hips and glutes at the top.", "stand_full"))

        return tips

    def coach_shoulder_press(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse shoulder press form from front view with bilateral symmetry and spinal posture."""
        tips: list[tuple[str, str]] = []
        elbow_angle = angles.get("elbow", 160)
        shoulder_angle = angles.get("shoulder", 90)
        hip_angle = angles.get("hip", 175)

        # --- 1. Symmetry check ---
        left_press = self.extract_side_features_3d(landmarks, ExerciseType.SHOULDER_PRESS, "left")
        right_press = self.extract_side_features_3d(landmarks, ExerciseType.SHOULDER_PRESS, "right")
        if left_press and right_press:
            asym = abs(left_press["elbow"] - right_press["elbow"])
            if asym > 22:
                tips.append(("Keep your arms symmetrical. Press both weights together.", "asymmetry"))

        # --- 2. Depth check (elbows dropping too low) ---
        if shoulder_angle < 45 and rep_state.phase == "descending":
            tips.append(("Do not drop your elbows too low. Keep them at 90 degrees.", "elbow_drop"))

        # --- 3. Full range of motion at top ---
        if rep_state.phase == "ascending" and rep_state.min_angle > 115:
            tips.append(("Press all the way up! Extend your arms overhead.", "press_up"))

        # --- 4. Back arching (incline cheat) ---
        if hip_angle > 185:
            tips.append(("Brace your core and stand tall, do not arch your lower back during the press.", "press_back_arch"))

        return tips

    def coach_push_up(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse push-up form from side view: chest depth, spinal neutrality, and lockout."""
        tips: list[tuple[str, str]] = []
        elbow_angle = angles.get("elbow", 150)
        hip_angle = angles.get("hip", 175)

        # --- 1. Hip sag / Pike (body straight alignment) ---
        if hip_angle > 185:
            tips.append(("Keep your body straight. Do not sag your hips.", "hip_sag"))
        elif hip_angle < 155:
            tips.append(("Keep your body straight. Do not spike your hips.", "hip_pike"))

        # --- 2. Push depth (chest close to floor, elbow <= 95°) ---
        if rep_state.phase == "ascending" and rep_state.min_angle > 98:
            tips.append(("Go lower! Try to bring your chest closer to the floor.", "pushup_depth"))

        # --- 3. Full lockout at top ---
        if rep_state.phase == "idle" and rep_state.max_angle < 152 and rep_state.rep_count > 0:
            tips.append(("Press up completely and lock out your arms at the top of each rep.", "pushup_lockout"))

        return tips

    def coach_lunge(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse lunge form from side view: front knee travel, depth, and upright torso."""
        tips: list[tuple[str, str]] = []
        knee_angle = angles.get("knee", 160)
        hip_angle = angles.get("hip", 170)

        # --- 1. Knee forward position ---
        if side == "left":
            kn = landmarks[LM["L_KNEE"]]
            an = landmarks[LM["L_ANKLE"]]
            sh = landmarks[LM["L_SHOULDER"]]
            hp = landmarks[LM["L_HIP"]]
        else:
            kn = landmarks[LM["R_KNEE"]]
            an = landmarks[LM["R_ANKLE"]]
            sh = landmarks[LM["R_SHOULDER"]]
            hp = landmarks[LM["R_HIP"]]
        
        # Scale-invariant normalization using vertical torso height
        torso_height = abs(sh.y - hp.y) or 0.3
        max_knee_over = torso_height * 0.35  # Max horizontal offset allowed is 35% of torso length
        
        knee_over = kn.x - an.x
        if abs(knee_over) > max_knee_over:
            tips.append(("Do not push your front knee too far forward. Keep it above your ankle.", "knee_forward"))

        # --- 2. Lunge depth ---
        if rep_state.phase == "ascending" and rep_state.min_angle > 105:
            tips.append(("Step deeper into the lunge. Lower your back knee.", "lunge_depth"))

        # --- 3. Torso upright posture ---
        if hip_angle < 145:
            tips.append(("Keep your torso tall and chest proud, do not collapse forward.", "lunge_torso"))

        return tips

    def coach_superman(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse superman lift form from side view: neck neutrality, knee extension, and posterior lift."""
        tips: list[tuple[str, str]] = []
        hip_angle = angles.get("hip", 180)
        knee_angle = angles.get("knee", 175)

        # --- 1. Neck hyperextension (scale-invariant normalized by horizontal torso length) ---
        ear = landmarks[LM["L_EAR"]] if side == "left" else landmarks[LM["R_EAR"]]
        sh = landmarks[LM["L_SHOULDER"]] if side == "left" else landmarks[LM["R_SHOULDER"]]
        hp = landmarks[LM["L_HIP"]] if side == "left" else landmarks[LM["R_HIP"]]
        torso_len = max(0.15, abs(sh.x - hp.x))
        if ear.y < sh.y - (0.35 * torso_len):
            tips.append(("Keep your gaze down at the floor, do not crane your neck backwards.", "superman_neck"))

        # --- 2. Knee bending cheat ---
        if knee_angle < 145:
            tips.append(("Keep knees straight and lift whole legs from hips and glutes!", "superman_knees"))

        # --- 3. Insufficient chest / thigh lift ---
        if rep_state.phase == "ascending" and rep_state.min_angle > 172:
            tips.append(("Lift your chest and thighs higher off the ground to engage your posterior chain!", "superman_lift"))

        return tips

    def coach_dips(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse dips form from side view: 90-degree depth, bench proximity, and joint safety."""
        tips: list[tuple[str, str]] = []
        elbow_angle = angles.get("elbow", 150)
        shoulder_angle = angles.get("shoulder", 90)

        # --- 1. Dip depth (must reach 90°) ---
        if rep_state.phase == "ascending" and rep_state.min_angle > 98:
            tips.append(("Dip lower! Try to flex your elbows to 90 degrees.", "dips_depth"))

        # --- 2. Excessive dip (overstretching shoulder capsule < 65°) ---
        if elbow_angle < 65:
            tips.append(("Do not dip excessively low past 90 degrees to protect your shoulder joints.", "dips_overstretch"))

        # --- 3. Body proximity to chair (scale-invariant normalized by torso height) ---
        if side == "left":
            sh = landmarks[LM["L_SHOULDER"]]
            hp = landmarks[LM["L_HIP"]]
            wr = landmarks[LM["L_WRIST"]]
        else:
            sh = landmarks[LM["R_SHOULDER"]]
            hp = landmarks[LM["R_HIP"]]
            wr = landmarks[LM["R_WRIST"]]

        torso_h = max(0.15, abs(sh.y - hp.y))
        hip_wrist_drift = abs(hp.x - wr.x) / torso_h
        torso_lean_ratio = abs(sh.x - hp.x) / torso_h
        if hip_wrist_drift > 0.85 or torso_lean_ratio > 0.58:
            tips.append(("Keep your back close to the bench or chair.", "bench_dist"))

        # --- 4. Lockout at top ---
        if rep_state.phase == "idle" and rep_state.max_angle < 145 and rep_state.rep_count > 0:
            tips.append(("Drive up to full arm extension and squeeze your triceps at the top!", "dips_lockout"))

        return tips

    def coach_plank(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse plank form from side view and verify posture."""
        tips: list[tuple[str, str]] = []
        hip_angle = angles.get("hip", 175)
        knee_angle = angles.get("knee", 175)

        if side == "left":
            sh = landmarks[LM["L_SHOULDER"]]
            hp = landmarks[LM["L_HIP"]]
            kn = landmarks[LM["L_KNEE"]]
            an = landmarks[LM["L_ANKLE"]]
        else:
            sh = landmarks[LM["R_SHOULDER"]]
            hp = landmarks[LM["R_HIP"]]
            kn = landmarks[LM["R_KNEE"]]
            an = landmarks[LM["R_ANKLE"]]

        # Check if user is horizontal on the floor
        vertical_span = abs(sh.y - an.y)
        if vertical_span > 0.40:
            tips.append(("Get into a horizontal plank position on the floor.", "plank_posture"))
            rep_state.is_holding = False
            return tips

        is_sagging = False
        is_piked = False

        if hip_angle < 155:
            mid_y = (sh.y + kn.y) / 2.0
            if hp.y > mid_y:
                tips.append(("Lift your hips slightly! Don't let your lower back sag.", "hip_sag"))
                is_sagging = True
            else:
                tips.append(("Lower your hips! Keep your body in a straight line.", "hip_pike"))
                is_piked = True
        elif hip_angle > 185:
            tips.append(("Straighten your core. Don't arch your back.", "hip_arch"))
            is_sagging = True

        is_knee_bent = False
        if knee_angle < 145:
            tips.append(("Keep your knees straight and engage your thighs.", "knee_bend"))
            is_knee_bent = True

        # Valid hold only when posture is clean
        rep_state.is_holding = not (is_sagging or is_piked or is_knee_bent)
        return tips

    def coach_hammer_curl(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse hammer curl: elbow stability, peak brachialis squeeze, and momentum control."""
        tips: list[tuple[str, str]] = []
        elbow_angle = angles.get("elbow", 90)
        shoulder_angle = angles.get("shoulder", 20)

        # 1. Elbow pin / swing forward
        if shoulder_angle > 35:
            tips.append(("Keep your elbow pinned to your side, stop swinging.", "elbow_swing"))

        # 2. Torso momentum
        if rep_state.phase in ("descending", "ascending"):
            rep_state.shoulder_angles.append(shoulder_angle)
            if len(rep_state.shoulder_angles) > 10:
                sh_range = max(rep_state.shoulder_angles) - min(rep_state.shoulder_angles)
                if sh_range > 18:
                    tips.append(("Control the weight! Keep your torso steady, don't use back swing.", "hammer_momentum"))

        # 3. Peak contraction
        if rep_state.phase == "ascending" and rep_state.min_angle > 70:
            tips.append(("Curl higher! Squeeze brachialis and forearm at the peak.", "hammer_higher"))

        # 4. Full eccentric extension
        if rep_state.phase == "idle" and rep_state.max_angle < 140 and rep_state.rep_count > 0:
            tips.append(("Lower all the way down for full extension.", "extend"))

        return tips

    def coach_wall_sit(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse wall sit hold posture with strict isometric validation."""
        tips: list[tuple[str, str]] = []
        knee_angle = angles.get("knee", 90)
        hip_angle = angles.get("hip", 90)

        if side == "left":
            sh = landmarks[LM["L_SHOULDER"]]
            hp = landmarks[LM["L_HIP"]]
            wr = landmarks[LM["L_WRIST"]]
            kn = landmarks[LM["L_KNEE"]]
        else:
            sh = landmarks[LM["R_SHOULDER"]]
            hp = landmarks[LM["R_HIP"]]
            wr = landmarks[LM["R_WRIST"]]
            kn = landmarks[LM["R_KNEE"]]

        is_good = True
        # Depth check: knees should be at 85°-95°
        if knee_angle > 105:
            tips.append(("Lower hips to 90 degrees until thighs are parallel to the floor.", "wall_sit_depth"))
            is_good = False
        elif knee_angle < 75:
            tips.append(("Don't squat too deep, maintain a 90-degree knee bend.", "wall_sit_depth"))
            is_good = False

        torso_h = max(0.15, abs(sh.y - hp.y))

        # Back flat on wall check (scale-invariant)
        torso_tilt_ratio = abs(sh.x - hp.x) / torso_h
        if torso_tilt_ratio > 0.30:
            tips.append(("Keep your back firmly flat against the wall, brace your core.", "wall_sit_back"))
            is_good = False

        # Resting hands on thighs check (scale-invariant)
        if abs(wr.x - kn.x) < (0.25 * torso_h) and abs(wr.y - kn.y) < (0.30 * torso_h):
            tips.append(("Keep hands off your thighs, let your quads hold your weight!", "wall_sit_hands"))
            is_good = False

        rep_state.is_holding = is_good
        return tips

    def coach_glute_bridge(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse glute bridge: full hip lockout, avoiding lumbar hyperextension, and foot placement."""
        tips: list[tuple[str, str]] = []
        hip_angle = angles.get("hip", 150)
        knee_angle = angles.get("knee", 90)

        # 1. Incomplete hip drive at peak
        if rep_state.phase in ("descending", "idle") and rep_state.max_angle < 162 and rep_state.rep_count > 0:
            tips.append(("Drive hips up high! Align torso with thighs in a straight line.", "bridge_height"))

        # 2. Lumbar hyperextension
        if hip_angle > 185:
            tips.append(("Avoid hyperextending your lower back, drive through your heels.", "bridge_overarch"))

        # 3. Foot / shin alignment
        if (rep_state.phase == "descending" or hip_angle > 155) and (knee_angle < 75 or knee_angle > 115):
            tips.append(("Adjust feet so knees are at approximately 90 degrees at the top of the bridge.", "bridge_feet"))

        return tips

    def coach_chest_fly(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse chest fly: soft elbow angle, avoiding press/lockout cheats, and safe stretch depth."""
        tips: list[tuple[str, str]] = []
        el_angle = angles.get("elbow", 145)
        sh_angle = angles.get("shoulder", 50)

        # 1. Pressing cheat (bending elbows too sharp < 118°)
        if el_angle < 118:
            tips.append(("Maintain a soft, fixed elbow bend throughout the fly.", "fly_elbow_bend"))

        # 2. Lockout cheat (arms completely straight > 165°)
        if el_angle > 165:
            tips.append(("Do not lock out your elbows completely, keep a soft bend to protect joints.", "fly_lockout"))

        # 3. Overstretching shoulders
        if sh_angle > 115:
            tips.append(("Do not drop arms below chest level to prevent anterior shoulder strain.", "fly_overstretch"))

        # 4. Squeeze at top
        if rep_state.phase == "ascending" and rep_state.min_angle > 45:
            tips.append(("Bring arms together in front and squeeze your chest hard!", "fly_squeeze"))

        return tips

    def coach_bent_over_row(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse bent-over row form: spinal neutrality, 45-deg torso hinge, and elbow drive."""
        tips: list[tuple[str, str]] = []
        hip_angle = angles.get("hip", 110)
        elbow_angle = angles.get("elbow", 140)

        # 1. Torso hinge angle (should be hinged ~45°: hip angle 95°-135°)
        if hip_angle > 138:
            tips.append(("Hinge at the hips and lean torso forward 45 degrees, don't stand upright.", "row_torso_angle"))
        elif hip_angle < 75:
            tips.append(("Keep your spine flat and neutral, do not round your back!", "row_back_straight"))

        # 2. Torso momentum / jerking check
        if rep_state.phase in ("descending", "ascending"):
            rep_state.shoulder_angles.append(hip_angle)
            if len(rep_state.shoulder_angles) > 10:
                hip_range = max(rep_state.shoulder_angles) - min(rep_state.shoulder_angles)
                if hip_range > 18:
                    tips.append(("Keep your torso completely stable, stop using body momentum.", "row_momentum"))

        # 3. Pull height (elbows must pull high past torso)
        if rep_state.phase == "ascending" and rep_state.min_angle > 105:
            tips.append(("Pull elbows back high and squeeze your shoulder blades together!", "row_pull"))

        # 4. Full extension at bottom
        if rep_state.phase == "idle" and rep_state.max_angle < 135 and rep_state.rep_count > 0:
            tips.append(("Lower the weight with control for a complete stretch.", "row_extend"))

        return tips

    def coach_lateral_raise(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """
        Analyse lateral raise from front view:
        - Elbows must lead the movement (wrists/hands must NOT be higher than elbows).
        - Raise only to shoulder plane (not above 95°).
        - Maintain slight fixed elbow bend (not bending into an upright row).
        - No shoulder shrugging or body momentum.
        """
        tips: list[tuple[str, str]] = []
        sh_angle = angles.get("shoulder", 40)
        el_angle = angles.get("elbow", 160)

        l_wrist = landmarks[LM["L_WRIST"]]
        l_elbow = landmarks[LM["L_ELBOW"]]
        l_sh = landmarks[LM["L_SHOULDER"]]
        r_wrist = landmarks[LM["R_WRIST"]]
        r_elbow = landmarks[LM["R_ELBOW"]]
        r_sh = landmarks[LM["R_SHOULDER"]]
        l_hip = landmarks[LM["L_HIP"]]
        r_hip = landmarks[LM["R_HIP"]]

        torso_h = max(0.15, abs(((l_sh.y + r_sh.y) / 2.0) - ((l_hip.y + r_hip.y) / 2.0)))

        # 1. Wrists higher than elbows (Hands flipping up / anterior delt takeover)
        # In image coords, smaller y means higher on screen.
        wrist_margin = 0.10 * torso_h
        left_wrist_high = (l_wrist.y < l_elbow.y - wrist_margin) and (sh_angle > 45)
        right_wrist_high = (r_wrist.y < r_elbow.y - wrist_margin) and (sh_angle > 45)
        if left_wrist_high or right_wrist_high:
            tips.append(("Lead with your elbows! Keep your wrists below or level with your elbows.", "lateral_wrists_high"))

        # 2. Over-elevation (raising above shoulder height / impingement risk)
        sh_margin = 0.14 * torso_h
        if sh_angle > 102 or (l_elbow.y < l_sh.y - sh_margin and r_elbow.y < r_sh.y - sh_margin):
            tips.append(("Raise arms to shoulder height only, do not go above parallel.", "lateral_height"))

        # 3. Excessive elbow bending (turning into a row / chicken wing cheat)
        if el_angle < 125:
            tips.append(("Maintain a slight, fixed bend in your elbows, do not turn it into a row.", "lateral_elbow_bend"))

        # 4. Shoulder shrugging (scale-invariant: shoulder practically touching ear)
        l_ear = landmarks[LM["L_EAR"]]
        r_ear = landmarks[LM["R_EAR"]]
        shrug_thresh = 0.22 * torso_h
        if abs(l_sh.y - l_ear.y) < shrug_thresh or abs(r_sh.y - r_ear.y) < shrug_thresh:
            tips.append(("Keep your shoulders down, do not shrug with your neck or traps.", "lateral_shrug"))

        # 5. Incomplete elevation at peak
        if rep_state.phase == "descending" and rep_state.max_angle < 70:
            tips.append(("Raise dumbbells up to shoulder level.", "lateral_height"))

        return tips

    def coach_overhead_tricep(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """
        Analyse overhead tricep extension:
        - Upper arm vertical next to ears (shoulder angle ~155-180°).
        - Deep elbow flexion behind head for full long-head stretch.
        - Full extension lockout overhead without arching the lower back.
        """
        tips: list[tuple[str, str]] = []
        sh_angle = angles.get("shoulder", 160)
        el_angle = angles.get("elbow", 90)
        hip_angle = angles.get("hip", 175)

        # 1. Upper arm dropping forward away from head
        if sh_angle < 140:
            tips.append(("Keep upper arms locked vertically by your ears, move only from the elbows!", "tricep_arm_vertical"))

        # 2. Arching lower back (compensating for tight shoulders)
        if hip_angle > 185:
            tips.append(("Engage your core, avoid arching your lower back.", "tricep_back_arch"))

        # 3. Shallow stretch (not lowering weight behind head)
        if rep_state.phase == "ascending" and rep_state.min_angle > 100:
            tips.append(("Lower weight deeper behind head for a full tricep stretch.", "tricep_depth"))

        # 4. Full lockout at the top
        if rep_state.phase in ("descending", "idle") and rep_state.max_angle < 145 and rep_state.rep_count > 0:
            tips.append(("Extend arms fully overhead and squeeze your triceps!", "tricep_lockout"))

        return tips

    def coach_leg_raise(
        self, landmarks: list, angles: dict[str, float],
        side: str, rep_state: RepetitionState,
    ) -> list[tuple[str, str]]:
        """Analyse lying leg raise: straight knees, 90-deg vertical ceiling, continuous tension, and lower back contact."""
        tips: list[tuple[str, str]] = []
        knee_angle = angles.get("knee", 170)
        hip_angle = angles.get("hip", 120)

        # 1. Knee flexion cheat
        if knee_angle < 145:
            tips.append(("Keep legs as straight as possible throughout the movement.", "leg_raise_knees"))

        # 2. Swinging past 90 degrees / losing abdominal tension
        if hip_angle < 80:
            tips.append(("Stop legs at vertical 90 degrees, do not swing past to keep tension on abs.", "leg_raise_past_vertical"))

        # 3. Full 90-degree elevation
        if rep_state.phase == "ascending" and rep_state.min_angle > 110:
            tips.append(("Raise legs up to 90 degrees, contract your lower abs!", "leg_raise_up"))

        # 4. Touching floor at bottom / losing core tension
        if rep_state.phase == "idle" and rep_state.max_angle > 175 and rep_state.rep_count > 0:
            tips.append(("Do not rest feet on the floor at the bottom, maintain continuous core tension.", "leg_raise_bottom"))

        return tips

    # ------------------------------------------------------------------
    # 5-STAGE FORM SCORING FROM MOTION SIMILARITY (FAST-DTW PIPELINE)
    # Step 1: Capture (Reference motion and user motion)
    # Step 2: Normalize Starting Point (u - u[0], r - r[0])
    # Step 3: Align (DTW temporal alignment via FastDTW)
    # Step 4: Compare (Normalized trajectory distance & ROM amplitude)
    # Step 5: Output (Composite Form Score 0-100% & Feedback)
    # ------------------------------------------------------------------
    @staticmethod
    def evaluate_form(
        user_seq: np.ndarray, ref_seq: np.ndarray, threshold: float = 25.0, lang: str = "ar",
    ) -> FormEvaluation:
        # Step 1: Capture validation
        user = np.atleast_2d(np.asarray(user_seq, dtype=np.float64))
        ref = np.atleast_2d(np.asarray(ref_seq, dtype=np.float64))
        if user.shape[0] < 2 or ref.shape[0] < 2:
            msg = "Not enough movement frames captured." if lang == "en" else "لم يتم التقاط كادرات كافية للحركة."
            return FormEvaluation(float("inf"), 0.0, False, threshold, msg)

        # Ensure identical feature dimensionality between user and reference sequences
        if user.shape[1] != ref.shape[1]:
            min_dim = min(user.shape[1], ref.shape[1])
            user = user[:, :min_dim]
            ref = ref[:, :min_dim]

        # Step 2: Normalize Starting Point (Baseline offset compensation)
        # Zero-reference joint trajectories relative to initial starting posture to eliminate
        # natural anthropometric variations and monocular perspective offsets.
        u_rel = user - user[0]
        r_rel = ref - ref[0]

        # Step 3: Align (FastDTW dynamic time warping)
        from fastdtw import fastdtw
        from scipy.spatial.distance import euclidean
        dist, path = fastdtw(u_rel, r_rel, dist=euclidean)
        path_len = max(len(path), 1)

        # Step 4: Compare (Motion similarity computation)
        norm = dist / (path_len * np.sqrt(user.shape[1]))

        # Dynamic trajectory fidelity score:
        # 0-3 deg average error -> 95-98% (Optimal execution)
        # 4-7 deg error -> 88-94% (Very good execution)
        # 8-12 deg error -> 80-87% (Good execution)
        # 15-20 deg error -> 68-78% (Minor correction needed)
        # > 25 deg error -> < 60% (Significant deviation)
        shape_score = float(np.clip(100.0 - 1.2 * norm, 15.0, 100.0))

        # Range of motion amplitude evaluation on primary joint (feature index 0)
        u_amp = float(np.ptp(user[:, 0]))
        r_amp = float(np.ptp(ref[:, 0]))
        if r_amp < 1e-6:
            # Isometric hold templates have zero angular amplitude.
            rom_factor = 1.0
        else:
            target_amp = max(r_amp * 0.82, 1.0)  # 82% of reference amplitude considered full range
            if u_amp >= target_amp:
                rom_factor = 1.0
            else:
                rom_factor = float(np.clip(u_amp / target_amp, 0.45, 1.0))

        # Step 5: Output (Composite biomechanical score: 70% dynamic shape + 30% range of motion)
        score = float(np.clip(shape_score * (0.70 + 0.30 * rom_factor), 10.0, 100.0))
        ok = score >= 60.0

        if score >= 85:
            fb_ar = f"أداء متقن وممتاز! توافق حركي عالي بدرجة {score:.0f}%."
            fb_en = f"Optimal form! Score {score:.0f}%. High kinematic alignment."
        elif score >= 65:
            fb_ar = f"أداء جيد جداً بدرجة {score:.0f}%، حافظ على ثبات المفصل والتحكم في السرعة."
            fb_en = f"Good form, score {score:.0f}%, keep joints stabilized."
        else:
            fb_ar = f"يحتاج لتصحيح المسار، الدرجة {score:.0f}%. ركز على المدى الحركي الكامل وتثبيت الجذع."
            fb_en = f"Form needs correction, score {score:.0f}%. Focus on full range of motion."

        fb = fb_ar if lang == "ar" else fb_en
        return FormEvaluation(norm, score, ok, threshold, fb)

    @staticmethod
    def is_hold_exercise(exercise_type: ExerciseType) -> bool:
        """Returns True if the exercise is an isometric hold (timed) rather than rep-based."""
        return exercise_type in (ExerciseType.PLANK, ExerciseType.WALL_SIT)

    # ------------------------------------------------------------------
    # Rep state machine
    # ------------------------------------------------------------------
    def _update_rep(
        self, state: RepetitionState, angle: float,
        angles: dict, config: dict, ref_seq, evals: list,
        exercise_type: ExerciseType, dt_sec: float = 0.033,
    ) -> bool:
        """Returns True if a new rep was just completed."""
        if self.is_hold_exercise(exercise_type):
            state.rep_count = 0  # Hold exercises NEVER count reps, strictly timed!
            if state.is_holding:
                was_holding = (state.phase == "HOLDING")
                state.phase = "HOLDING"
                state.hold_seconds += dt_sec
                # Smooth progress percentage based on 60-second target
                state.progress_pct = float(np.clip((state.hold_seconds / 60.0) * 100.0, 0.0, 100.0))

                sec = int(state.hold_seconds)
                if sec > 0 and sec % 10 == 0 and not getattr(state, f"_ann_{sec}", False):
                    setattr(state, f"_ann_{sec}", True)
                    if f"plank_{sec}" in VOICE_PHRASES:
                        self.audio.say_phrase(f"plank_{sec}", cooldown=3.0, key=f"plank_{sec}")
                    else:
                        self.audio.say_phrase("plank_10", cooldown=3.0, key="plank_time", sec=sec)
                elif not was_holding and state.hold_seconds < 1.0:
                    self.audio.say_phrase("plank_start", cooldown=4.0, key="plank_start")
            else:
                if state.phase == "HOLDING":
                    self.audio.say_phrase("plank_pause", cooldown=3.5, key="plank_pause")
                state.phase = "PAUSED"
            return False

        start = config["start"]
        bottom = config["bottom"]
        vec = list(angles.values())
        range_deg = abs(start - bottom) or 1.0
        is_increasing = (bottom > start)

        state.max_angle = max(state.max_angle, angle)
        state.min_angle = min(state.min_angle, angle)

        # Smooth, continuous Range of Motion depth
        if not is_increasing:
            target_rom = float(np.clip(((start - angle) / range_deg) * 100.0, 0.0, 100.0))
        else:
            target_rom = float(np.clip(((angle - start) / range_deg) * 100.0, 0.0, 100.0))
            
        state.progress_pct = float(np.clip(0.60 * state.progress_pct + 0.40 * target_rom, 0.0, 100.0))

        if not is_increasing:
            if state.phase == "idle":
                if angle < start - 5:
                    state.phase = "descending"
                    state.angle_sequence = [vec]
                    state.min_angle = angle
                    state.max_angle = angle
                    state.shoulder_angles = []

            elif state.phase == "descending":
                state.angle_sequence.append(vec)
                state.min_angle = min(state.min_angle, angle)
                if angle <= bottom:
                    state.phase = "ascending"

            elif state.phase == "ascending":
                state.angle_sequence.append(vec)
                if angle >= start - 4:
                    state.rep_count += 1
                    state.phase = "idle"

                    if ref_seq is not None and len(state.angle_sequence) > 3:
                        try:
                            first_len = len(state.angle_sequence[0])
                            if all(len(v) == first_len for v in state.angle_sequence):
                                ev = self.evaluate_form(
                                    np.array(state.angle_sequence, dtype=np.float32), ref_seq, self.dtw_threshold, lang=self.lang,
                                )
                                evals.append(ev)
                        except Exception as dtw_err:
                            logger.warning(f"DTW evaluation error: {dtw_err}")

                    state.angle_sequence = []
                    state.shoulder_angles = []
                    return True
        else:
            if state.phase == "idle":
                if angle > start + 5:
                    state.phase = "ascending"
                    state.angle_sequence = [vec]
                    state.min_angle = angle
                    state.max_angle = angle
                    state.shoulder_angles = []

            elif state.phase == "ascending":
                state.angle_sequence.append(vec)
                state.max_angle = max(state.max_angle, angle)
                if angle >= bottom:
                    state.phase = "descending"

            elif state.phase == "descending":
                state.angle_sequence.append(vec)
                if angle <= start + 4:
                    state.rep_count += 1
                    state.phase = "idle"

                    if ref_seq is not None and len(state.angle_sequence) > 3:
                        try:
                            first_len = len(state.angle_sequence[0])
                            if all(len(v) == first_len for v in state.angle_sequence):
                                ev = self.evaluate_form(
                                    np.array(state.angle_sequence, dtype=np.float32), ref_seq, self.dtw_threshold, lang=self.lang,
                                )
                                evals.append(ev)
                        except Exception as dtw_err:
                            logger.warning(f"DTW evaluation error: {dtw_err}")

                    state.angle_sequence = []
                    state.shoulder_angles = []
                    return True

        state.prev_angle = angle
        return False

    # ------------------------------------------------------------------
    # Main pipeline
    # ------------------------------------------------------------------
    def process_stream(
        self,
        source: str | int = 0,
        exercise_type: ExerciseType = ExerciseType.BICEP_CURL,
        reference_sequence: Optional[np.ndarray] = None,
        show_preview: bool = True,
        output_path: Optional[str] = None,
    ) -> dict:
        cap = cv2.VideoCapture(source)
        if not cap.isOpened():
            raise IOError(f"Cannot open: {source}")

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        writer = None
        if output_path:
            writer = cv2.VideoWriter(output_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

        if reference_sequence is None:
            reference_sequence = get_exercise_reference(exercise_type)

        if show_preview:
            self._show_instructions(cap, exercise_type)

        rep_state = RepetitionState()
        config = self._REP_CONFIG[exercise_type]
        evals: list[FormEvaluation] = []
        latest_eval: Optional[FormEvaluation] = None
        active_side = "left"
        orientation = "unknown"
        current_tips: list[str] = []  # Currently displayed coaching tips
        tip_display_text = ""
        mistake_counts: dict[str, int] = {}
        last_landmarks = None
        last_connections: list[list[int]] = []
        last_angles: Optional[dict[str, float]] = None
        last_left_angles: Optional[dict[str, float]] = None
        last_right_angles: Optional[dict[str, float]] = None

        ts = 0
        dt = int(1000 / fps)
        frame_n = 0
        coach_interval = 15  # Check form every N frames
        last_coach_frame = 0

        self.audio.resume()
        is_front = exercise_type in (ExerciseType.SHOULDER_PRESS, ExerciseType.LATERAL_RAISE, ExerciseType.CHEST_FLY)
        if is_front:
            self.audio.say_phrase("welcome_front", cooldown=0)
        else:
            self.audio.say_phrase("welcome_side", cooldown=0)

        try:
            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    break
                frame_n += 1
                ts += dt

                lm = self.extract_landmarks(frame, ts)
                angles: Optional[dict[str, float]] = None
                left_angles: Optional[dict[str, float]] = None
                right_angles: Optional[dict[str, float]] = None

                if lm is not None:
                    orientation = self.detect_orientation(lm)
                    last_landmarks = serialize_landmarks(lm, frame.shape)
                    last_connections = visible_connections(lm)

                    if exercise_type in (ExerciseType.SHOULDER_PRESS, ExerciseType.LATERAL_RAISE, ExerciseType.CHEST_FLY):
                        active_side = "both"
                        left_angles = self.extract_features(lm, exercise_type, "left")
                        right_angles = self.extract_features(lm, exercise_type, "right")

                        if left_angles is not None and right_angles is not None:
                            angles = {
                                k: (left_angles[k] + right_angles[k]) / 2.0
                                for k in left_angles if k in right_angles
                            }
                        else:
                            angles = None
                    else:
                        # Auto-detect active side for side-view exercises
                        detected_side = self.detect_active_side(lm, exercise_type)
                        active_side = detected_side
                        angles = self.extract_features(lm, exercise_type, active_side)

                    if angles is not None:
                        primary = config["primary"]
                        p_angle = angles.get(primary, 180.0)

                        # For Plank & Wall Sit: evaluate posture on every frame so is_holding is real-time
                        if exercise_type == ExerciseType.PLANK:
                            tips = self.coach_plank(lm, angles, active_side, rep_state)
                            if tips:
                                tip_text = self.get_tip_text(tips[0])
                                tip_display_text = tip_text
                                self.audio.say(tip_text, cooldown=4.0, key=tips[0][1])
                            else:
                                tip_display_text = ""
                        elif exercise_type == ExerciseType.WALL_SIT:
                            tips = self.coach_wall_sit(lm, angles, active_side, rep_state)
                            if tips:
                                tip_text = self.get_tip_text(tips[0])
                                tip_display_text = tip_text
                                self.audio.say(tip_text, cooldown=4.0, key=tips[0][1])
                            else:
                                tip_display_text = ""

                        # Update rep counter / hold seconds
                        new_rep = self._update_rep(
                            rep_state, p_angle, angles,
                            config, reference_sequence, evals, exercise_type,
                            dt_sec=1.0 / fps
                        )

                        if new_rep:
                            rep_num = rep_state.rep_count
                            latest_eval = evals[-1] if evals else None
                            
                            # Speak realistic encouraging count only after every 2 reps (2, 4, 6, 8, 10...)
                            if rep_num % 2 == 0:
                                if rep_num in (2, 4, 6, 8, 10):
                                    self.audio.say_phrase(f"rep_{rep_num}", cooldown=0.1, key="count")
                                else:
                                    self.audio.say_phrase("rep_even", cooldown=0.1, key="count", num=rep_num)
                            elif latest_eval and latest_eval.form_score < 55:
                                # Speak immediate correction if odd rep had flawed execution
                                self.audio.say_phrase("rep_mistake", cooldown=2.0, key="mistake_rep")

                        # --- Contextual coaching (every N frames) ---
                        if frame_n - last_coach_frame >= coach_interval:
                            last_coach_frame = frame_n

                            if exercise_type == ExerciseType.BICEP_CURL:
                                tips = self.coach_bicep_curl(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.HAMMER_CURL:
                                tips = self.coach_hammer_curl(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.SQUAT:
                                tips = self.coach_squat(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.WALL_SIT:
                                pass  # Continuous hold evaluation
                            elif exercise_type == ExerciseType.LUNGE:
                                tips = self.coach_lunge(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.GLUTE_BRIDGE:
                                tips = self.coach_glute_bridge(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.PUSH_UP:
                                tips = self.coach_push_up(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.CHEST_FLY:
                                tips = self.coach_chest_fly(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.SUPERMAN:
                                tips = self.coach_superman(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.BENT_OVER_ROW:
                                tips = self.coach_bent_over_row(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.SHOULDER_PRESS:
                                tips = self.coach_shoulder_press(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.LATERAL_RAISE:
                                tips = self.coach_lateral_raise(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.DIPS:
                                tips = self.coach_dips(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.OVERHEAD_TRICEP:
                                tips = self.coach_overhead_tricep(lm, angles, active_side, rep_state)
                            elif exercise_type == ExerciseType.PLANK:
                                pass  # Continuous hold evaluation
                            elif exercise_type == ExerciseType.LEG_RAISE:
                                tips = self.coach_leg_raise(lm, angles, active_side, rep_state)

                            # Orientation warning
                            if exercise_type in (ExerciseType.SHOULDER_PRESS, ExerciseType.LATERAL_RAISE, ExerciseType.CHEST_FLY):
                                if orientation == "side":
                                    tips.append(("Please face the camera directly.", "orientation_front"))
                            else:
                                if orientation == "front":
                                    tips.append(("Please stand sideways to the camera.", "orientation_side"))

                            if tips:
                                current_tips = tips
                                msg, key = tips[0]
                                tip_text = self.get_tip_text((msg, key))
                                tip_display_text = tip_text
                                mistake_counts[key] = mistake_counts.get(key, 0) + 1
                                self.audio.say(tip_text, cooldown=3.5, key=key)
                            else:
                                current_tips = []
                                tip_display_text = ""
                                if rep_state.phase in ("descending", "ascending"):
                                    self.audio.say_positive(cooldown=8.0)
                                    pos_list = POSITIVE_PHRASES.get(self.lang, POSITIVE_PHRASES["en"])
                                    pos_msg = pos_list[frame_n % len(pos_list)]
                                    self.audio.say(pos_msg, cooldown=7.0, key="positive_reinforcement")

                    # Draw skeleton
                    self._draw_skeleton(frame, lm)
                    
                    # Draw angles on joints
                    if exercise_type in (ExerciseType.SHOULDER_PRESS,):
                        if left_angles and right_angles:
                            # Draw left side 3D angles
                            jmap_l = self._JOINTS[exercise_type]["left"]
                            for jname, (_, jidx, _) in jmap_l.items():
                                if jname in left_angles:
                                    self._draw_angle_on_joint(frame, lm, jidx, left_angles[jname])
                            
                            # Draw right side 3D angles
                            jmap_r = self._JOINTS[exercise_type]["right"]
                            for jname, (_, jidx, _) in jmap_r.items():
                                if jname in right_angles:
                                    self._draw_angle_on_joint(frame, lm, jidx, right_angles[jname])
                    else:
                        if angles:
                            jmap = self._JOINTS[exercise_type][active_side]
                            for jname, (_, jidx, _) in jmap.items():
                                if jname in angles:
                                    self._draw_angle_on_joint(frame, lm, jidx, angles[jname])

                if angles is not None:
                    last_angles = {k: round(float(v), 2) for k, v in angles.items()}
                if left_angles is not None:
                    last_left_angles = {k: round(float(v), 2) for k, v in left_angles.items()}
                if right_angles is not None:
                    last_right_angles = {k: round(float(v), 2) for k, v in right_angles.items()}

                # HUD
                self._draw_hud(
                    frame, angles, rep_state, latest_eval,
                    exercise_type, active_side, orientation, tip_display_text,
                )

                if writer:
                    writer.write(frame)
                if show_preview:
                    cv2.imshow("CV for Fit", frame)
                    k = cv2.waitKey(1) & 0xFF
                    if k == ord("q") or k == 27:
                        self.audio.stop()
                        break
        finally:
            self.audio.stop()
            coach_summary = generate_coach_summary(exercise_type, rep_state, evals, mistake_counts, lang=self.lang)
            if show_preview and 'frame' in locals() and frame is not None:
                self._show_summary_screen(frame, exercise_type, rep_state, evals, active_side, coach_summary=coach_summary)
            self._print_terminal_summary(coach_summary)
            cap.release()
            if writer:
                writer.release()
            if show_preview:
                cv2.destroyAllWindows()
            self.release()

        average_score = (
            float(np.mean([ev.form_score for ev in evals])) if evals else 0.0
        )
        return {
            "reps": rep_state.rep_count,
            "total_reps": rep_state.rep_count,
            "hold_seconds": round(float(rep_state.hold_seconds), 2),
            "evaluations": evals,
            "average_score": round(average_score, 2),
            "side": active_side,
            "orientation": orientation,
            "angles": last_angles or {},
            "left_angles": last_left_angles or {},
            "right_angles": last_right_angles or {},
            "landmarks": last_landmarks or [],
            "connections": last_connections,
            "mistake_counts": mistake_counts,
            "coach_summary": coach_summary,
        }

    # ==================================================================
    # Drawing helpers
    # ==================================================================
    def _print_terminal_summary(self, summary: dict[str, Any]):
        """Prints a rich, aesthetic terminal summary for CLI/batch sessions."""
        try:
            print("\n" + "=" * 74)
            print("                CV FOR FIT — WORKOUT COACH REPORT")
            print("=" * 74)
            print(f"  Exercise / التمرين      : {summary['exercise_name']} ({summary['target_muscle']})")
            print(f"  Volume / المنجز          : {summary['metric_value']} ({summary['metric_label']})")
            print(f"  Form Score / درجة الأداء : {summary['avg_score']}% — {summary['grade_text']}")
            print("-" * 74)
            print("  📋 COACH'S ADVICE & KEY FOCUS / توجيهات الكوتش للجلسة القادمة:")
            for adv in summary.get("coach_advice", []):
                print(f"    • {adv}")
            print("=" * 74 + "\n")
        except Exception:
            pass

    def _show_summary_screen(
        self, last_frame: Optional[np.ndarray],
        exercise_type: ExerciseType, rep_state: RepetitionState,
        evals: list, active_side: str,
        coach_summary: Optional[dict] = None,
    ):
        """Displays an aesthetic, comprehensive post-workout summary in English directly on the camera window."""
        if last_frame is not None and last_frame.size > 0:
            frame = last_frame.copy()
        else:
            frame = np.zeros((480, 640, 3), dtype=np.uint8)

        h, w = frame.shape[:2]

        # Stop audio immediately when workout finishes as requested
        self.audio.stop()

        # Semi-transparent dark background card overlay
        ov = frame.copy()
        cv2.rectangle(ov, (0, 0), (w, h), (14, 16, 20), -1)
        cv2.addWeighted(ov, 0.88, frame, 0.12, 0, frame)

        # Palette
        cyan = (255, 210, 0)
        green = (0, 230, 130)
        yellow = (0, 220, 255)
        white = (245, 245, 245)
        gray = (170, 170, 170)
        red = (60, 60, 255)
        font = cv2.FONT_HERSHEY_SIMPLEX

        # Outer border & header card
        cv2.rectangle(frame, (20, 20), (w - 20, h - 20), (50, 55, 65), 2)
        cv2.rectangle(frame, (22, 22), (w - 22, 65), (25, 30, 38), -1)
        cv2.putText(frame, "CV FOR FIT - WORKOUT SUMMARY", (35, 52), font, 0.75, green, 2, cv2.LINE_AA)

        y = 96
        ex_name = exercise_type.value.replace("_", " ").upper()
        cv2.putText(frame, f"Exercise: {ex_name}", (40, y), font, 0.65, white, 2, cv2.LINE_AA)

        is_front = exercise_type in (ExerciseType.SHOULDER_PRESS, ExerciseType.LATERAL_RAISE, ExerciseType.CHEST_FLY)
        view_str = "Front View" if is_front else f"{active_side.capitalize()} Side View"
        cv2.putText(frame, f"Profile: {view_str}", (w - 240, y), font, 0.55, yellow, 1, cv2.LINE_AA)

        y += 34
        if self.is_hold_exercise(exercise_type):
            cv2.putText(frame, f"Hold Duration: {int(rep_state.hold_seconds)} seconds", (40, y), font, 0.65, green, 2, cv2.LINE_AA)
        else:
            cv2.putText(frame, f"Completed Reps: {rep_state.rep_count} reps", (40, y), font, 0.65, green, 2, cv2.LINE_AA)

        y += 34
        if evals:
            avg_score = float(np.mean([e.form_score for e in evals]))
            verdict = "OPTIMAL FORM" if avg_score >= 82 else "GOOD FORM" if avg_score >= 60 else "NEEDS CORRECTION"
            score_color = green if avg_score >= 82 else yellow if avg_score >= 60 else red
            cv2.putText(frame, f"Average Form Score: {avg_score:.0f}% ({verdict})", (40, y), font, 0.65, score_color, 2, cv2.LINE_AA)
        else:
            if self.is_hold_exercise(exercise_type):
                h_sec = int(rep_state.hold_seconds)
                verdict = "EXCELLENT STABILITY" if h_sec >= 45 else "GOOD HOLD" if h_sec >= 20 else "KEEP PRACTICING"
                score_color = green if h_sec >= 45 else yellow if h_sec >= 20 else cyan
                cv2.putText(frame, f"Core Stability: {verdict}", (40, y), font, 0.60, score_color, 2, cv2.LINE_AA)
            else:
                cv2.putText(frame, "Form Score: No full reps detected", (40, y), font, 0.55, gray, 1, cv2.LINE_AA)

        y += 30
        cv2.line(frame, (40, y), (w - 40, y), (50, 55, 65), 1)
        y += 22

        # Coach advice section on summary screen
        cv2.putText(frame, "COACH'S ADVICE & NEXT STEPS:", (40, y), font, 0.52, yellow, 1, cv2.LINE_AA)
        y += 24

        if coach_summary and coach_summary.get("coach_advice"):
            for adv in coach_summary["coach_advice"][:2]:
                # Clip text to fit display width
                clean_adv = adv.replace("💡", "").replace("🌟", "").replace("💪", "").strip()
                cv2.putText(frame, f"* {clean_adv[:65]}", (45, y), font, 0.45, white, 1, cv2.LINE_AA)
                y += 22
        else:
            cv2.putText(frame, "* Maintain smooth control and full range of motion.", (45, y), font, 0.45, white, 1, cv2.LINE_AA)
            y += 22

        y += 10
        cv2.putText(frame, "REPETITION BREAKDOWN:", (40, y), font, 0.5, gray, 1, cv2.LINE_AA)
        y += 22

        if evals:
            display_evals = evals[:3] if len(evals) <= 3 else evals[-3:]
            for idx, ev in enumerate(display_evals, 1):
                rep_num = idx if len(evals) <= 3 else (len(evals) - len(display_evals) + idx)
                tag = "PASS" if ev.is_correct else "WARN"
                tag_c = green if ev.is_correct else yellow
                line_str = f"Rep #{rep_num:02d} [{tag}] - Score: {ev.form_score:.0f}%"
                cv2.putText(frame, line_str, (50, y), font, 0.50, tag_c, 1, cv2.LINE_AA)
                y += 20
        else:
            cv2.putText(frame, "  Consistent isometric alignment tracked.", (50, y), font, 0.45, gray, 1, cv2.LINE_AA)
            y += 20

        foot_y = h - 35
        cv2.putText(frame, "Press SPACE, ENTER or 'Q' to close and return", (40, foot_y), font, 0.55, cyan, 1, cv2.LINE_AA)

        start_time = time.time()
        while time.time() - start_time < 9.0:
            cv2.imshow("CV for Fit", frame)
            k = cv2.waitKey(40) & 0xFF
            if k in (ord(" "), ord("q"), 27, 13):
                break
    def _show_instructions(self, cap, exercise_type):
        title_text = exercise_type.value.replace("_", " ").upper()
        is_front = exercise_type in (ExerciseType.SQUAT, ExerciseType.SHOULDER_PRESS)

        if is_front:
            lines = [
                (f"{title_text} SETUP", True),
                ("", False),
                ("1. Stand FACING the camera", False),
                ("   (front view setup)", False),
                ("2. Keep your FULL BODY visible", False),
                ("3. Stand with feet shoulder-width apart", False),
                ("", False),
                ("The system will track both sides in 3D", False),
                ("and coach your posture in real time.", False),
                ("", False),
                ("Press SPACE to start", True),
            ]
            self.audio.say_phrase("welcome_front", cooldown=0)
        else:
            lines = [
                (f"{title_text} SETUP", True),
                ("", False),
                ("1. Stand SIDEWAYS to the camera", False),
                ("   (your side profile facing the camera)", False),
                ("2. Keep your FULL BODY visible", False),
                ("3. Keep your joints in clear view", False),
                ("", False),
                ("The system will auto-detect your active side", False),
                ("and coach your form in real time.", False),
                ("", False),
                ("Press SPACE to start", True),
            ]
            self.audio.say_phrase("welcome_side", cooldown=0)

        while True:
            ret, frame = cap.read()
            if not ret:
                break
            h, w = frame.shape[:2]
            ov = frame.copy()
            cv2.rectangle(ov, (0, 0), (w, h), (15, 15, 15), -1)
            cv2.addWeighted(ov, 0.8, frame, 0.2, 0, frame)

            y = 70
            font = cv2.FONT_HERSHEY_SIMPLEX
            for text, highlight in lines:
                if not text:
                    y += 15
                    continue
                color = (0, 220, 255) if highlight else (200, 200, 200)
                size = 0.85 if highlight else 0.6
                thick = 2 if highlight else 1
                cv2.putText(frame, text, (40, y), font, size, color, thick, cv2.LINE_AA)
                y += 38

            cv2.imshow("CV for Fit", frame)
            k = cv2.waitKey(1) & 0xFF
            if k == ord(" "):
                self.audio.stop()
                break
            if k == ord("q") or k == 27:
                self.audio.stop()
                raise KeyboardInterrupt()

    # ------------------------------------------------------------------
    @staticmethod
    def _draw_skeleton(frame, lm):
        h, w = frame.shape[:2]
        for s, e in _POSE_CONNECTIONS:
            if s >= len(lm) or e >= len(lm):
                continue
            if _safe_vis(lm[s]) < 0.15 or _safe_vis(lm[e]) < 0.15:
                continue
            p1 = (int(lm[s].x * w), int(lm[s].y * h))
            p2 = (int(lm[e].x * w), int(lm[e].y * h))
            cv2.line(frame, p1, p2, (0, 220, 120), 2, cv2.LINE_AA)
        for m in lm:
            if _safe_vis(m) < 0.15:
                continue
            c = (int(m.x * w), int(m.y * h))
            cv2.circle(frame, c, 4, (0, 140, 255), -1, cv2.LINE_AA)

    @staticmethod
    def _draw_angle_on_joint(frame, lm, idx, val):
        h, w = frame.shape[:2]
        cx, cy = int(lm[idx].x * w), int(lm[idx].y * h)
        color = (0, 230, 120) if val > 140 else (0, 140, 255) if val < 70 else (0, 220, 255)
        txt = f"{int(val)}"
        (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
        cv2.rectangle(frame, (cx + 6, cy - th - 4), (cx + 12 + tw, cy + 4), (0, 0, 0), -1)
        cv2.putText(frame, txt, (cx + 8, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2, cv2.LINE_AA)

    @staticmethod
    def _draw_hud(
        frame, angles, rep_state, latest_eval,
        exercise_type, active_side, orientation, tip_text,
    ):
        h, w = frame.shape[:2]
        font = cv2.FONT_HERSHEY_SIMPLEX
        white = (255, 255, 255)
        green = (0, 230, 120)
        yellow = (0, 220, 255)
        red = (60, 60, 255)
        cyan = (255, 200, 0)
        gray = (130, 130, 130)

        # Panel
        ov = frame.copy()
        panel_h = 240 if tip_text else 195
        cv2.rectangle(ov, (8, 8), (420, 8 + panel_h), (15, 15, 15), -1)
        cv2.addWeighted(ov, 0.72, frame, 0.28, 0, frame)

        y = 32

        # Title + side
        is_front = exercise_type in (ExerciseType.SHOULDER_PRESS, ExerciseType.LATERAL_RAISE, ExerciseType.CHEST_FLY)
        if is_front:
            title = f"{exercise_type.value.replace('_',' ').title()} (Front View)"
        else:
            side_label = active_side.upper()
            title = f"{exercise_type.value.replace('_',' ').title()} ({side_label} side)"
        cv2.putText(frame, title, (16, y), font, 0.6, yellow, 2, cv2.LINE_AA)
        y += 30

        # Angles
        if angles:
            for name, val in angles.items():
                if name in ("elbow", "knee"):
                    c = green if val > 140 else cyan if val > 80 else yellow if val > 50 else red
                else:
                    c = white
                cv2.putText(frame, f"{name}: {val:.0f} deg", (16, y), font, 0.55, c, 1, cv2.LINE_AA)
                y += 24
        else:
            cv2.putText(frame, "Waiting for pose...", (16, y), font, 0.5, gray, 1, cv2.LINE_AA)
            y += 24

        y += 4

        # Rep / Hold counter (large)
        if is_hold_exercise(exercise_type):
            mins = int(rep_state.hold_seconds) // 60
            secs = int(rep_state.hold_seconds) % 60
            counter_str = f"Hold: {mins:02d}:{secs:02d}"
            counter_color = green if rep_state.is_holding else yellow
        else:
            counter_str = f"Reps: {rep_state.rep_count}"
            counter_color = green

        cv2.putText(
            frame, counter_str,
            (16, y), font, 0.85, counter_color, 2, cv2.LINE_AA,
        )

        # Phase / Status
        phase = rep_state.phase
        if is_hold_exercise(exercise_type):
            if rep_state.is_holding:
                pcolor, plabel = green, "HOLDING"
            else:
                pcolor, plabel = yellow, "PAUSED"
        elif phase == "descending":
            pcolor, plabel = yellow, "WORKING"
        elif phase == "ascending":
            pcolor, plabel = cyan, "RETURNING"
        else:
            pcolor, plabel = gray, "READY"
        cv2.putText(frame, plabel, (230, y), font, 0.6, pcolor, 1, cv2.LINE_AA)
        y += 24

        # Workout Progress Bar ("زي بار للتمرينه والعدات")
        bar_w = 340
        bar_h = 10
        cv2.rectangle(frame, (16, y), (16 + bar_w, y + bar_h), (45, 45, 45), -1)
        fill_w = int(bar_w * (np.clip(rep_state.progress_pct, 0.0, 100.0) / 100.0))
        bar_c = green if (is_hold_exercise(exercise_type) and rep_state.is_holding) or rep_state.progress_pct >= 95 else cyan
        if fill_w > 0:
            cv2.rectangle(frame, (16, y), (16 + fill_w, y + bar_h), bar_c, -1)
        cv2.rectangle(frame, (16, y), (16 + bar_w, y + bar_h), (80, 80, 80), 1)
        # Percentage text
        pct_text = f"{int(rep_state.progress_pct)}%"
        cv2.putText(frame, pct_text, (16 + bar_w + 8, y + 9), font, 0.4, (200, 200, 200), 1, cv2.LINE_AA)
        y += 22

        # Orientation check
        if is_front:
            if orientation == "side":
                cv2.putText(frame, "! FACE THE CAMERA", (16, y), font, 0.5, red, 2, cv2.LINE_AA)
            else:
                cv2.putText(frame, "Front view OK", (16, y), font, 0.45, green, 1, cv2.LINE_AA)
        else:
            if orientation == "front":
                cv2.putText(frame, "! TURN SIDEWAYS", (16, y), font, 0.5, red, 2, cv2.LINE_AA)
            else:
                cv2.putText(frame, "Side view OK", (16, y), font, 0.45, green, 1, cv2.LINE_AA)
        y += 24

        # Coaching tip
        if tip_text:
            cv2.putText(frame, tip_text[:52], (16, y), font, 0.48, (100, 180, 255), 1, cv2.LINE_AA)
            y += 22

        # DTW score (bottom-left)
        if latest_eval:
            sc = latest_eval.form_score
            sc_c = green if latest_eval.is_correct else red
            cv2.putText(
                frame, f"Form: {sc:.0f}/100",
                (16, y), font, 0.5, sc_c, 1, cv2.LINE_AA,
            )

        # Big rep / hold counter bottom-right
        if exercise_type in (ExerciseType.PLANK, ExerciseType.WALL_SIT):
            total_txt = f"{int(rep_state.hold_seconds)}s"
        else:
            total_txt = str(rep_state.rep_count)
        (tw, th), _ = cv2.getTextSize(total_txt, font, 2.5, 4)
        tx = w - tw - 30
        ty = h - 30
        cv2.putText(frame, total_txt, (tx, ty), font, 2.5, (40, 40, 40), 8, cv2.LINE_AA)
        cv2.putText(frame, total_txt, (tx, ty), font, 2.5, green, 3, cv2.LINE_AA)


# ===================================================================
# Synthetic reference
# ===================================================================
def generate_synthetic_reference(ex: ExerciseType, n: int = 60) -> np.ndarray:
    """
    Generate an anatomically accurate biomechanical reference trajectory for DTW comparison.
    Cosine bell curve represents a smooth, controlled repetition (concentric + eccentric).
    t ranges from 0 to 2*pi so that bell starts at 1, drops to 0 at mid-rep (depth), and returns to 1.
    """
    t = np.linspace(0, 2 * np.pi, n)
    bell = 0.5 + 0.5 * np.cos(t)  # 1.0 at start, 0.0 at peak contraction/bottom, 1.0 at finish
    inv_bell = 0.5 - 0.5 * np.cos(t)  # 0.0 at start, 1.0 at peak elevation, 0.0 at finish

    if ex == ExerciseType.BICEP_CURL:
        # Features: [elbow, shoulder]
        elbow = 55.0 + 95.0 * bell
        shoulder = np.full(n, 15.0)
        return np.column_stack([elbow, shoulder])

    elif ex == ExerciseType.HAMMER_CURL:
        # Features: [elbow, shoulder]
        elbow = 60.0 + 85.0 * bell
        shoulder = np.full(n, 15.0)
        return np.column_stack([elbow, shoulder])

    elif ex == ExerciseType.SQUAT:
        # Features: [hip, knee, ankle]
        hip = 90.0 + 80.0 * bell
        knee = 100.0 + 65.0 * bell
        ankle = 75.0 + 10.0 * bell
        return np.column_stack([hip, knee, ankle])

    elif ex == ExerciseType.WALL_SIT:
        # Features: [hip, knee, ankle] (Isometric hold)
        hip = np.full(n, 95.0)
        knee = np.full(n, 95.0)
        ankle = np.full(n, 85.0)
        return np.column_stack([hip, knee, ankle])

    elif ex == ExerciseType.LUNGE:
        # Features: [hip, knee, ankle]
        hip = 100.0 + 65.0 * bell
        knee = 95.0 + 70.0 * bell
        ankle = 75.0 + 10.0 * bell
        return np.column_stack([hip, knee, ankle])

    elif ex == ExerciseType.GLUTE_BRIDGE:
        # Features: [hip, knee]
        hip = 110.0 + 55.0 * inv_bell
        knee = 90.0 + 15.0 * inv_bell
        return np.column_stack([hip, knee])

    elif ex == ExerciseType.PUSH_UP:
        # Features: [elbow, shoulder, hip]
        elbow = 85.0 + 75.0 * bell
        shoulder = 45.0 + 30.0 * bell
        hip = np.full(n, 172.0)
        return np.column_stack([elbow, shoulder, hip])

    elif ex == ExerciseType.CHEST_FLY:
        # Features: [shoulder, elbow]
        shoulder = 35.0 + 50.0 * inv_bell
        elbow = np.full(n, 155.0)
        return np.column_stack([shoulder, elbow])

    elif ex == ExerciseType.SUPERMAN:
        # Features: [hip, shoulder]
        hip = 162.0 + 16.0 * bell
        shoulder = 155.0 + 20.0 * bell
        return np.column_stack([hip, shoulder])

    elif ex == ExerciseType.BENT_OVER_ROW:
        # Features: [elbow, shoulder, hip]
        elbow = 85.0 + 70.0 * bell
        shoulder = 35.0 + 30.0 * (1.0 - bell)
        hip = np.full(n, 110.0)
        return np.column_stack([elbow, shoulder, hip])

    elif ex == ExerciseType.SHOULDER_PRESS:
        # Features: [elbow, shoulder]
        elbow = 95.0 + 70.0 * inv_bell
        shoulder = 90.0 + 65.0 * inv_bell
        return np.column_stack([elbow, shoulder])

    elif ex == ExerciseType.LATERAL_RAISE:
        # Features: [shoulder, elbow]
        shoulder = 25.0 + 65.0 * inv_bell
        elbow = np.full(n, 160.0)
        return np.column_stack([shoulder, elbow])

    elif ex == ExerciseType.DIPS:
        # Features: [elbow, shoulder, hip]
        elbow = 90.0 + 65.0 * bell
        shoulder = 30.0 + 30.0 * (1.0 - bell)
        hip = np.full(n, 95.0)
        return np.column_stack([elbow, shoulder, hip])

    elif ex == ExerciseType.OVERHEAD_TRICEP:
        # Features: [elbow, shoulder]
        elbow = 75.0 + 80.0 * inv_bell
        shoulder = np.full(n, 165.0)
        return np.column_stack([elbow, shoulder])

    elif ex == ExerciseType.PLANK:
        # Features: [hip, shoulder, knee]
        hip = np.full(n, 175.0)
        shoulder = np.full(n, 90.0)
        knee = np.full(n, 175.0)
        return np.column_stack([hip, shoulder, knee])

    elif ex == ExerciseType.LEG_RAISE:
        # Features: [hip, knee]
        hip = 95.0 + 70.0 * bell
        knee = np.full(n, 170.0)
        return np.column_stack([hip, knee])

    else:
        return np.column_stack([60.0 + 90.0 * bell, np.full(n, 20.0)])


_REFERENCES_DIR = Path(__file__).parent / "references"


_REFERENCE_CACHE: dict = {}


def get_exercise_reference(exercise_type: ExerciseType) -> np.ndarray:
    cached = _REFERENCE_CACHE.get(exercise_type)
    if cached is not None:
        return cached
    result = _load_exercise_reference(exercise_type)
    _REFERENCE_CACHE[exercise_type] = result
    return result


def _load_exercise_reference(exercise_type: ExerciseType) -> np.ndarray:
    """Retrieve DTW reference template from .npy file or generate synthetic fallback."""
    synth = generate_synthetic_reference(exercise_type)
    expected_dim = synth.shape[1]
    ref_path = _REFERENCES_DIR / f"{exercise_type.value}_reference.npy"
    if ref_path.is_file():
        try:
            ref_seq = np.load(str(ref_path))
            if len(ref_seq.shape) == 2 and ref_seq.shape[1] == expected_dim:
                return ref_seq
            logger.warning(
                "Reference %s shape %s != (*, %s); using synthetic reference.",
                ref_path.name, ref_seq.shape, expected_dim,
            )
        except Exception as err:
            logger.warning("Failed loading %s (%s); using synthetic reference.", ref_path.name, err)
    return synth


# ===================================================================
# CLI
# ===================================================================
def main():
    import argparse
    all_ex_keys = [e.value for e in ExerciseType]
    p = argparse.ArgumentParser(description="CV for Fit")
    p.add_argument("--source", default="0")
    p.add_argument(
        "--exercise", 
        choices=all_ex_keys, 
        default="bicep_curl"
    )
    p.add_argument("--threshold", type=float, default=25.0)
    p.add_argument("--lang", choices=["ar", "en"], default="ar", help="Voice coach language (ar or en)")
    p.add_argument("--output", default=None)
    p.add_argument("--no-preview", action="store_true")
    p.add_argument("--no-audio", action="store_true")
    args = p.parse_args()

    try:
        src: int | str = int(args.source)
    except ValueError:
        src = args.source

    ex = ExerciseType(args.exercise)
    ref = generate_synthetic_reference(ex)
    analyzer = PoseAnalyzer(dtw_threshold=args.threshold, enable_audio=not args.no_audio, lang=args.lang)

    try:
        result = analyzer.process_stream(
            source=src, exercise_type=ex,
            reference_sequence=ref,
            show_preview=not args.no_preview,
            output_path=args.output,
        )
    except (IOError, KeyboardInterrupt) as e:
        logger.info("Stopped: %s", e)
        sys.exit(0)

    print("\n" + "=" * 60)
    print(f"  {ex.value.replace('_',' ').title()} - Workout Session Summary")
    print("=" * 60)
    if ex in (ExerciseType.SHOULDER_PRESS, ExerciseType.LATERAL_RAISE, ExerciseType.CHEST_FLY):
        print("  Tracking view  : Front Profile (Bilateral)")
    else:
        print(f"  Side tracked   : {result['side'].capitalize()} Side Profile")
    if ex in (ExerciseType.PLANK, ExerciseType.WALL_SIT):
        hold_sec = int(result.get("hold_seconds", 0))
        print(f"  Hold duration  : {hold_sec} seconds (Isometric Hold)")
    else:
        print(f"  Total reps     : {result.get('reps', 0)} reps")
    evs = result.get("evaluations", [])
    if evs:
        avg = np.mean([e.form_score for e in evs])
        verdict = "OPTIMAL FORM" if avg >= 82 else "GOOD FORM" if avg >= 60 else "NEEDS CORRECTION"
        print(f"  Avg form score : {avg:.0f}/100 ({verdict})")
        print("\n  Repetition Breakdown:")
        for i, e in enumerate(evs, 1):
            tag = "PASS" if e.is_correct else "WARN"
            print(f"    Rep #{i:>2d} [{tag}]  Score: {e.form_score:5.1f}%  -  {e.feedback}")
    else:
        if ex not in (ExerciseType.PLANK, ExerciseType.WALL_SIT):
            print("  Repetitions    : No complete repetitions recorded.")

    summary = result.get("coach_summary")
    if summary and summary.get("coach_advice"):
        print("\n  📋 تقرير وتوجيهات الكوتش للجلسة القادمة (أشياء تركز عليها):")
        for adv in summary["coach_advice"]:
            print(f"    {adv}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
