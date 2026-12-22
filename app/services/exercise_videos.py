"""Verified YouTube tutorial URLs for Gym, Home, Warm-up, and CV exercises."""

from __future__ import annotations

import re
from typing import Optional

_YT_BASE = "https://www.youtube.com/watch?v="

# 16 core exercises used by CV tracking, Supabase `public.exercises`, and Home mode.
CORE_VIDEO_IDS: dict[str, str] = {
    "bicep_curl": "MKWBV29S6c0",
    "hammer_curl": "Hy5L3-QJETc",
    "squat": "8uoaYwS6iFM",
    "wall_sit": "cWTZ8Am1Ee0",
    "lunge": "HIM0GrawvAU",
    "glute_bridge": "LORVjN2bg5o",
    "push_up": "pKZ-lkKKMws",
    "chest_fly": "rk8YayRoTRQ",
    "superman": "nuKDHrBlpFs",
    "bent_over_row": "6gvmcqr226U",
    "shoulder_press": "k6tzKisR3NY",
    "lateral_raise": "Kl3LEzQ5Zqs",
    "dips": "4ua3MzaU0QU",
    "overhead_tricep": "b_r_LW4HEcM",
    "plank": "v25dawSzRTM",
    "leg_raise": "3oIpxsn6FxQ",
}

# 38 additional Gym equipment, isolation, and warm-up tutorial families.
FAMILY_VIDEO_IDS: dict[str, str] = {
    "incline_db_press": "8fXfwG4ftaQ",
    "flat_db_press": "mTaiQemkEpU",
    "decline_db_press": "a-UFQE4oxWY",
    "chest_press_machine": "Qu7-ceCvq7w",
    "pec_deck": "a9vQ_hwIksU",
    "one_arm_row": "i9BJwVCK5VQ",
    "db_pullover": "ZhPOEQJRzBU",  # replaced 2026-12-23: previous id returned oEmbed 403
    "lat_pulldown": "bNmvKpJSWKM",
    "seated_cable_row": "vwHG9Jfu4sw",
    "tbar_row": "Nm3M-4fmprk",
    "db_shrugs": "rFsSeClGnNA",
    "rear_delt_fly": "LsT-bR_zxLo",
    "db_rdl": "hu3jRvTc_po",
    "back_extension": "upxW1WlptUE",
    "preacher_curl": "eYrAV7rnol0",
    "concentration_curl": "EjUnEEfTSEY",
    "lying_tricep_ext": "Mq9eoGIiCSU",
    "tricep_kickback": "WhBxKbe1-NU",
    "assisted_dip": "pMarNxAvHPc",
    "wrist_curl": "8E_QAKxdbu0",
    "farmers_hold": "1uOs1hP3u4A",
    "front_raise": "h9xfpTrAvkE",
    "arnold_press": "AjB-UXErljM",
    "ab_crunch": "3zJxX6PvwCc",
    "russian_twist": "MKfv0WiTeEQ",
    "side_bend": "44DazvtgpGE",
    "goblet_squat": "lRYBbchqxtI",
    "leg_press": "EotSw18oR9w",
    "leg_extension": "w72YiHz15CA",
    "hack_squat": "g9i05umL5vc",
    "bulgarian_split_squat": "or1frhkjBDc",
    "step_up": "PzDbmqL6qo8",
    "leg_curl": "xdbEG3xGLI8",
    "hip_thrust": "wYT_Ru0yGD0",
    "sumo_squat": "bRCjBCtBGIo",
    "hip_abduction": "tu4o4quPv2k",
    "calf_raise": "BxfKOyI8sUg",
    "warmup_dynamic": "OcPs3x1vX1A",
}

ALL_VIDEO_IDS: dict[str, str] = {**CORE_VIDEO_IDS, **FAMILY_VIDEO_IDS}

_CV_ALIASES: dict[str, str] = {
    "tricep_extension": "overhead_tricep",
    "overhead_tricep_extension": "overhead_tricep",
    "chair_dips": "dips",
    "bench_dips": "dips",
    "dumbbell_shoulder_press": "shoulder_press",
    "side_lateral_raise": "lateral_raise",
    "forward_lunge": "lunge",
    "reverse_lunge": "lunge",
    "bodyweight_squat": "squat",
    "pushup": "push_up",
    "pushups": "push_up",
    "bent_row": "bent_over_row",
}

# Ordered from most specific multi-word patterns to broader fallbacks.
_KEYWORD_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    # Specific legs & glutes
    (("bulgarian split", "bulgarian squat"), "bulgarian_split_squat"),
    (("goblet squat",), "goblet_squat"),
    (("hack squat",), "hack_squat"),
    (("sumo squat",), "sumo_squat"),
    (("wall sit",), "wall_sit"),
    (("hip thrust",), "hip_thrust"),
    (("glute bridge", "hip bridge"), "glute_bridge"),
    (("abduction", "abductor", "clamshell"), "hip_abduction"),
    (("step up", "step-up", "box step"), "step_up"),
    (("leg press",), "leg_press"),
    (("leg extension", "quad extension"), "leg_extension"),
    (("leg curl", "hamstring curl"), "leg_curl"),
    (("calf raise", "calf press", "donkey calf"), "calf_raise"),
    # Core & abs
    (("leg raise", "knee raise"), "leg_raise"),
    (("russian twist",), "russian_twist"),
    (("side bend",), "side_bend"),
    (("crunch", "sit up", "sit-up"), "ab_crunch"),
    (("plank", "dead bug", "bird dog"), "plank"),
    # Chest
    (("incline", "chest press"), "incline_db_press"),
    (("incline", "press"), "incline_db_press"),
    (("incline", "bench"), "incline_db_press"),
    (("decline", "press"), "decline_db_press"),
    (("decline", "bench"), "decline_db_press"),
    (("pec deck", "machine fly", "butterfly"), "pec_deck"),
    (("chest press machine", "machine chest press", "seated chest press"), "chest_press_machine"),
    (("bench press", "dumbbell chest press", "flat dumbbell press", "floor press", "chest press"), "flat_db_press"),
    (("push up", "push-up", "pushup"), "push_up"),
    (("chest fly", "dumbbell fly", "cable fly", "cable crossover"), "chest_fly"),
    # Back
    (("single arm row", "one arm row", "one-arm row", "single-arm"), "one_arm_row"),
    (("t bar row", "t-bar row", "tbar"), "tbar_row"),
    (("seated cable row", "seated row", "cable row"), "seated_cable_row"),
    (("lat pulldown", "pulldown", "pull up", "pull-up", "pullup", "chin up", "chin-up"), "lat_pulldown"),
    (("pullover",), "db_pullover"),
    (("shrug",), "db_shrugs"),
    (("rear delt", "reverse fly", "face pull"), "rear_delt_fly"),
    (("rdl", "romanian deadlift", "stiff leg deadlift", "deadlift"), "db_rdl"),
    (("back extension", "hyperextension", "good morning"), "back_extension"),
    (("bent over row", "bent-over row", "barbell row", "dumbbell row", "inverted row", "towel row"), "bent_over_row"),
    (("superman", "prone back"), "superman"),
    # Shoulders
    (("arnold press",), "arnold_press"),
    (("front raise",), "front_raise"),
    (("lateral raise", "side raise"), "lateral_raise"),
    (("shoulder press", "overhead press", "military press", "pike push"), "shoulder_press"),
    # Biceps & Forearms
    (("preacher curl",), "preacher_curl"),
    (("concentration curl",), "concentration_curl"),
    (("hammer curl", "cross body curl"), "hammer_curl"),
    (("wrist curl", "reverse curl", "forearm"), "wrist_curl"),
    (("farmer", "carry", "hold"), "farmers_hold"),
    (("bicep", "curl"), "bicep_curl"),
    # Triceps
    (("skull crusher", "lying tricep"), "lying_tricep_ext"),
    (("kickback",), "tricep_kickback"),
    (("assisted dip",), "assisted_dip"),
    (("dip",), "dips"),
    (("tricep", "pushdown"), "overhead_tricep"),
    # Broad lower body & warmups
    (("lunge", "split squat"), "lunge"),
    (("squat",), "squat"),
    (("warm", "mobility", "stretch", "arm circle", "cat cow", "jumping jack", "march", "inchworm", "cardio"), "warmup_dynamic"),
)


def _norm_key(raw: Optional[str]) -> str:
    if not raw:
        return ""
    return re.sub(r"[^a-z0-9]+", "_", raw.strip().lower()).strip("_")


def _norm_text(raw: Optional[str]) -> str:
    if not raw:
        return ""
    cleaned = re.sub(r"[^a-z0-9]+", " ", raw.strip().lower())
    return " ".join(cleaned.split())


def get_cv_video_map() -> dict[str, str]:
    """Return {cv_key: youtube_watch_url} for all 16 supported CV exercises."""
    return {key: f"{_YT_BASE}{vid}" for key, vid in CORE_VIDEO_IDS.items()}


def resolve_exercise_video_url(
    exercise_name: Optional[str] = None,
    cv_key: Optional[str] = None,
) -> Optional[str]:
    """Resolve a verified YouTube tutorial URL, or None when unknown.

    Unknown exercises deliberately return None instead of a misleading
    fallback video (previously every unknown exercise got the squat video).
    """
    norm_cv = _norm_key(cv_key)
    if norm_cv:
        canonical = _CV_ALIASES.get(norm_cv, norm_cv)
        if canonical in ALL_VIDEO_IDS:
            return f"{_YT_BASE}{ALL_VIDEO_IDS[canonical]}"

    norm_name_key = _norm_key(exercise_name)
    if norm_name_key:
        canonical = _CV_ALIASES.get(norm_name_key, norm_name_key)
        if canonical in ALL_VIDEO_IDS:
            return f"{_YT_BASE}{ALL_VIDEO_IDS[canonical]}"

    text = _norm_text(exercise_name)
    if text:
        for tokens, family_key in _KEYWORD_RULES:
            if all(tok in text for tok in tokens):
                return f"{_YT_BASE}{ALL_VIDEO_IDS[family_key]}"
        # Single-word safety checks after multi-token compound rules
        if "fly" in text:
            return f"{_YT_BASE}{ALL_VIDEO_IDS['chest_fly']}"
        if "row" in text:
            return f"{_YT_BASE}{ALL_VIDEO_IDS['bent_over_row']}"
        if "press" in text:
            return f"{_YT_BASE}{ALL_VIDEO_IDS['flat_db_press']}"

    return None
