"""Adaptive Workout Recommendation Engine for Phase 3.

Generates complete, deterministic, personalized weekly resistance training plans
strictly adhering to the split, exercise, and warm-up databases.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Set, Tuple

from app.recommendation.exceptions import (
    ExerciseNotFoundError,
    WorkoutDatasetLoadError,
    WorkoutDatasetValidationError,
    WorkoutEngineError,
    WorkoutSplitNotFoundError,
)
from app.recommendation.schemas import (
    AssessmentResult,
    FallbackExercise,
    UserAssessmentInput,
    WarmupExercise,
    WorkoutDay,
    WorkoutExercise,
    WorkoutPlan,
)
from app.services.exercise_videos import resolve_exercise_video_url

# Relative default paths to authoritative datasets in the workspace
DEFAULT_SPLIT_DATASET_REL_PATH = Path("exercice_data") / "training_splits_dataset.csv"
FALLBACK_SPLIT_DATASET_REL_PATH = Path("exercice_data") / "split_database.csv"
DEFAULT_UPPER_DATASET_REL_PATH = Path("exercice_data") / "upper_body_exercises_database.csv"
DEFAULT_LOWER_DATASET_REL_PATH = Path("exercice_data") / "lower_body_exercises_database.csv"
DEFAULT_WARMUP_DATASET_REL_PATH = Path("exercice_data") / "warmup_exercises_database.csv"

# Beginner Safety Warnings
BEGINNER_SAFETY_WARNING = (
    "Start with light weight and prioritize correct form. "
    "If you are not familiar with this movement, ask a qualified gym coach/trainer "
    "to demonstrate and check your form before increasing the load."
)

BEGINNER_PLAN_ADVISORY = (
    "Beginner Safety Advisory: Always start with light weights to master movement technique "
    "before progressing load. If unfamiliar with any free-weight or compound exercise, "
    "consult a certified gym instructor or personal trainer to verify your execution."
)

MEDICAL_DISCLAIMER = (
    "Medical Disclaimer: This workout recommendation system is an educational and fitness planning "
    "tool, not a medical diagnostic system. Always consult a healthcare professional before "
    "initiating a new exercise program, especially if you have pre-existing health conditions or past injuries."
)

# Configurable level compatibility weights
LEVEL_COMPATIBILITY_SCORES: dict[str, dict[str, float]] = {
    "beginner": {
        "beginner": 30.0,
        "all levels": 30.0,
        "beginner-intermediate": 25.0,
        "beginner-advanced": 25.0,
        "intermediate": 5.0,
        "intermediate-advanced": -1000.0,
        "advanced": -1000.0,
    },
    "intermediate": {
        "intermediate": 30.0,
        "beginner-intermediate": 28.0,
        "intermediate-advanced": 28.0,
        "beginner-advanced": 25.0,
        "all levels": 25.0,
        "beginner": 20.0,
        "advanced": 10.0,
    },
    "advanced": {
        "advanced": 30.0,
        "intermediate-advanced": 28.0,
        "intermediate": 22.0,
        "beginner-advanced": 22.0,
        "all levels": 18.0,
        "beginner-intermediate": 15.0,
        "beginner": 10.0,
    },
}

# Muscle Taxonomy Normalization Mapping
MUSCLE_SYNONYMS: dict[str, list[str]] = {
    "chest": [
        "chest",
        "pectoralis",
        "pectorals",
        "pecs",
        "pec",
        "mid chest",
        "upper chest",
        "lower chest",
        "pectoralis major",
        "clavicular head",
        "sternal head",
        "lower fibers",
    ],
    "back": [
        "back",
        "lats",
        "latissimus dorsi",
        "lat",
        "rhomboids",
        "middle trapezius",
        "mid back",
        "upper back",
        "lower back",
        "erector spinae",
        "trapezius",
        "traps",
    ],
    "shoulders": [
        "shoulders",
        "shoulder",
        "deltoid",
        "delts",
        "delt",
        "anterior deltoid",
        "front delts",
        "medial deltoid",
        "lateral deltoid",
        "side delts",
        "rear delts",
        "rear deltoid",
        "posterior deltoid",
        "traps",
        "upper trapezius",
    ],
    "front_delts": [
        "front delts",
        "anterior deltoid",
        "anterior & medial deltoid",
    ],
    "side_delts": [
        "side delts",
        "medial deltoid",
        "lateral raise",
        "anterior & medial deltoid",
    ],
    "rear_delts": [
        "rear delts",
        "rear deltoid",
        "posterior deltoid",
        "rhomboids",
    ],
    "biceps": [
        "biceps",
        "bicep",
        "biceps brachii",
        "brachialis",
        "brachioradialis",
        "arms",
    ],
    "triceps": [
        "triceps",
        "tricep",
        "triceps brachii",
        "arms",
    ],
    "forearms": [
        "forearms",
        "forearm",
        "forearm flexors",
        "forearm extensors",
        "grip",
        "brachioradialis",
    ],
    "quads": [
        "quads",
        "quad",
        "quadriceps",
        "vastus lateralis",
        "vastus medialis",
        "rectus femoris",
    ],
    "hamstrings": [
        "hamstrings",
        "hamstring",
        "biceps femoris",
        "semitendinosus",
        "semimembranosus",
    ],
    "glutes": [
        "glutes",
        "glute",
        "gluteus",
        "gluteus maximus",
        "gluteus medius",
        "gluteus minimus",
        "hip",
    ],
    "calves": [
        "calves",
        "calf",
        "gastrocnemius",
        "soleus",
    ],
    "adductors": [
        "adductors",
        "adductor",
        "inner thigh",
        "hip adduction",
    ],
    "abductors": [
        "abductors",
        "abductor",
        "outer thigh",
        "hip abduction",
        "gluteus medius",
        "gluteus minimus",
        "tensor fasciae latae",
    ],
    "abs_core": [
        "abs",
        "core",
        "abs & core",
        "rectus abdominis",
        "obliques",
        "transverse abdominis",
    ],
}

# Compound exercise pattern indicators
COMPOUND_NAME_KEYWORDS = [
    "press",
    "squat",
    "lunge",
    "deadlift",
    "row",
    "pulldown",
    "step-up",
    "good morning",
    "hip thrust",
    "glute drive",
    "pullover",
    "glute-ham raise",
]

ISOLATION_NAME_KEYWORDS = [
    "fly",
    "flye",
    "raise",
    "curl",
    "extension",
    "pushdown",
    "shrug",
    "crunch",
    "twist",
    "side bend",
    "kickback",
    "abduction",
    "adduction",
    "pec deck",
    "walkout",
]


@dataclass(frozen=True)
class SplitRecord:
    """Represents a validated daily split definition loaded dynamically from CSV."""

    id: int
    days_per_week: int
    level: str
    day_number: int
    day_name: str
    split_type: str
    muscle_groups_targeted: str
    exercises_per_day: str
    sets_per_exercise: str
    reps_range: str
    rest_seconds: str
    weekly_frequency_per_muscle: str
    source_org: str
    notes: str


@dataclass(frozen=True)
class ExerciseRecord:
    """Authoritative exercise entry from Upper or Lower body CSV."""

    id: int
    name_en: str
    name_ar: str
    category: str
    sub_focus: str
    equipment: str
    primary_muscles: str
    secondary_muscles: str
    level: str
    age_range: str
    source_org: str
    importance_focus: str
    body_region: Literal["Upper", "Lower"]
    exercise_role: Literal["compound", "isolation"]
    target_area: str = ""
    alternative_exercise_id: Optional[int] = None
    notes: str = ""


@dataclass(frozen=True)
class WarmupRecord:
    """Authoritative warm-up movement from warmup CSV."""

    id: int
    name_en: str
    name_ar: str
    body_region: str
    phase: str
    target_area: str
    sets_reps_duration: str
    level: str
    age_range: str
    source_org: str
    importance_focus: str


def classify_exercise_role(
    name_en: str,
    category: str,
    sub_focus: str,
    primary_muscles: str,
    secondary_muscles: str,
) -> Literal["compound", "isolation"]:
    """Deterministically classify an exercise as compound or isolation based on movement mechanics."""
    name_lower = name_en.lower()

    # Explicit isolation indicators have precedence for isolation machines
    for iso_kw in ISOLATION_NAME_KEYWORDS:
        if iso_kw in name_lower:
            return "isolation"

    # Multi-joint compound movement indicators
    for comp_kw in COMPOUND_NAME_KEYWORDS:
        if comp_kw in name_lower:
            return "compound"

    # Secondary muscles presence and multi-joint synergy
    sec_lower = secondary_muscles.lower().strip()
    if sec_lower and sec_lower != "-":
        return "compound"

    return "isolation"


PUSH_TARGET_AREAS: set[str] = {
    "Upper Chest",
    "Mid Chest",
    "Lower Chest",
    "Front Delts",
    "Lateral Delts",
    "Triceps Long Head",
    "Triceps Lateral/Medial",
}

PULL_TARGET_AREAS: set[str] = {
    "Lats",
    "Mid Back",
    "Upper Back",
    "Lower Back",
    "Rear Delts",
    "Traps",
    "Biceps Long Head",
    "Biceps Short Head",
    "Brachialis/Forearms",
    "Forearms",
}

LEGS_TARGET_AREAS: set[str] = {
    "Quads",
    "Hamstrings",
    "Glutes",
    "Calves",
    "Adductors",
    "Abductors",
}

DESIRED_SECONDARY_AREAS: dict[str, list[str]] = {
    "upper a": ["Mid Chest", "Upper Back", "Lats", "Lateral Delts"],
    "upper b": ["Lower Chest", "Lateral Delts", "Lats", "Brachialis/Forearms"],
    "lower a": ["Quads", "Glutes", "Adductors"],
    "lower b": ["Hamstrings", "Glutes", "Abductors"],
    "push": ["Mid Chest", "Lower Chest", "Lateral Delts", "Triceps Lateral/Medial"],
    "pull": ["Mid Back", "Upper Back", "Traps", "Brachialis/Forearms"],
    "legs": ["Quads", "Hamstrings", "Adductors", "Abductors", "Calves"],
}


def classify_exercise_target_area(
    exercise_id: int,
    body_region: str,
    name_en: str,
    category: str,
    sub_focus: str,
    primary_muscles: str,
) -> str:
    """Deterministically classify an exercise into a specific biomechanical target area."""
    name_lower = name_en.lower()
    cat_lower = category.lower()
    prim_lower = primary_muscles.lower()
    reg = body_region.capitalize()

    if reg == "Upper":
        # Chest (IDs 1-12)
        if "chest" in cat_lower or "chest" in prim_lower or exercise_id in range(1, 13):
            if exercise_id in (1, 2, 3, 4) or "incline" in name_lower:
                return "Upper Chest"
            if exercise_id in (9, 10, 11, 12) or "decline" in name_lower or "dip" in name_lower:
                return "Lower Chest"
            return "Mid Chest"

        # Back (IDs 13-30)
        if "back" in cat_lower or "lats" in prim_lower or "back" in prim_lower or exercise_id in range(13, 31):
            if (
                exercise_id in (13, 14, 15, 16, 17)
                or "pulldown" in name_lower
                or "pull-up" in name_lower
                or "chin-up" in name_lower
                or "straight-arm" in name_lower
            ):
                return "Lats"
            if (
                exercise_id in (28, 29, 30)
                or "hyperextension" in name_lower
                or "back extension" in name_lower
                or "rack pull" in name_lower
            ):
                return "Lower Back"
            if exercise_id in (24, 25) or "reverse pec deck" in name_lower or "rear delt" in name_lower:
                return "Rear Delts"
            if exercise_id in (23, 26, 27) or "face pull" in name_lower or "shrug" in name_lower:
                return "Upper Back"
            return "Mid Back"

        # Shoulders (IDs 57-77)
        if "shoulder" in cat_lower or "deltoid" in prim_lower or exercise_id in range(57, 78):
            if exercise_id in (65, 66, 67, 68, 69, 70) or "lateral raise" in name_lower or "side delt" in name_lower:
                return "Lateral Delts"
            if exercise_id in (71, 72, 73, 74) or "rear delt" in name_lower:
                return "Rear Delts"
            if exercise_id in (75, 76, 77) or "shrug" in name_lower or "upright row" in name_lower or "trapezius" in prim_lower:
                return "Traps"
            return "Front Delts"

        # Arms (IDs 31-56)
        if "arm" in cat_lower or "bicep" in prim_lower or "tricep" in prim_lower or exercise_id in range(31, 57):
            if exercise_id == 33 or ("incline" in name_lower and "curl" in name_lower):
                return "Biceps Long Head"
            if exercise_id in (34, 36, 37) or "hammer curl" in name_lower or "reverse curl" in name_lower:
                return "Brachialis/Forearms"
            if exercise_id in (31, 32, 35, 38, 39, 40) or ("curl" in name_lower and "tricep" not in name_lower):
                return "Biceps Short Head"
            if exercise_id in (41, 45) or ("overhead" in name_lower and "tricep" in name_lower) or "close-grip bench" in name_lower:
                return "Triceps Long Head"
            if exercise_id in (42, 43, 44, 46, 47, 48) or "pushdown" in name_lower or "kickback" in name_lower or "skull crusher" in name_lower:
                return "Triceps Lateral/Medial"
            return "Forearms"

        # Abs & Core (IDs 78-81)
        if "abs" in cat_lower or "core" in cat_lower or exercise_id in range(78, 82):
            return "Abs & Core"

        return "Upper Body General"

    else:
        # Lower Body (IDs 1-54)
        if (
            exercise_id in (25, 43, 44, 45, 46, 47, 48, 49)
            or "adduct" in name_lower
            or "adductor" in prim_lower
            or "cossack" in name_lower
            or "copenhagen" in name_lower
        ):
            return "Adductors"
        if (
            exercise_id in (29, 50, 51, 52, 53, 54)
            or "abduct" in name_lower
            or "abductor" in prim_lower
            or "clamshell" in name_lower
            or "monster walk" in name_lower
        ):
            return "Abductors"
        if exercise_id in (31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42) or "calf" in name_lower or "calf" in prim_lower:
            return "Calves"
        if (
            exercise_id in (15, 16, 17, 18, 19, 20, 21, 22, 23)
            or "hamstring" in prim_lower
            or "leg curl" in name_lower
            or ("deadlift" in name_lower and exercise_id != 25)
            or "good morning" in name_lower
        ):
            return "Hamstrings"
        if exercise_id in (24, 26, 27, 28, 30) or "glute" in prim_lower or "hip thrust" in name_lower or "glute drive" in name_lower:
            return "Glutes"
        if (
            exercise_id in range(1, 15)
            or "quad" in prim_lower
            or "squat" in name_lower
            or "leg extension" in name_lower
            or "leg press" in name_lower
            or "lunge" in name_lower
        ):
            return "Quads"

        return "Glutes"


class SplitDataLoader:
    """Loads and validates weekly training splits dynamically from the CSV dataset."""

    REQUIRED_COLUMNS = [
        "id",
        "days_per_week",
        "level",
        "day_number",
        "day_name",
        "split_type",
        "muscle_groups_targeted",
        "exercises_per_day",
        "sets_per_exercise",
        "reps_range",
        "rest_seconds",
    ]

    def __init__(self, explicit_path: Optional[str | Path] = None) -> None:
        self.dataset_path = self.resolve_split_file(explicit_path)
        self.records: list[SplitRecord] = self._load_dataset()

    @classmethod
    def resolve_split_file(cls, explicit_path: Optional[str | Path] = None) -> Path:
        """Locate authoritative split CSV across expected locations."""
        if explicit_path:
            p = Path(explicit_path)
            if p.is_file():
                return p
            raise WorkoutDatasetLoadError(f"Provided split dataset path does not exist: {explicit_path}")

        candidates = [
            Path.cwd() / DEFAULT_SPLIT_DATASET_REL_PATH,
            Path.cwd() / FALLBACK_SPLIT_DATASET_REL_PATH,
            Path(__file__).resolve().parent.parent.parent / DEFAULT_SPLIT_DATASET_REL_PATH,
            Path(__file__).resolve().parent.parent.parent / FALLBACK_SPLIT_DATASET_REL_PATH,
        ]
        for c in candidates:
            if c.is_file():
                return c

        raise WorkoutDatasetLoadError(
            f"Split dataset CSV not found. Checked: {[str(c) for c in candidates]}"
        )

    def _load_dataset(self) -> list[SplitRecord]:
        records: list[SplitRecord] = []
        try:
            with open(self.dataset_path, mode="r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                fieldnames = reader.fieldnames or []
                missing = [col for col in self.REQUIRED_COLUMNS if col not in fieldnames]
                if missing:
                    raise WorkoutDatasetValidationError(
                        f"Split dataset missing required columns: {missing}"
                    )

                for row_idx, row in enumerate(reader, start=2):
                    try:
                        record = SplitRecord(
                            id=int(row["id"].strip()),
                            days_per_week=int(row["days_per_week"].strip()),
                            level=row["level"].strip(),
                            day_number=int(row["day_number"].strip()),
                            day_name=row["day_name"].strip(),
                            split_type=row["split_type"].strip(),
                            muscle_groups_targeted=row["muscle_groups_targeted"].strip(),
                            exercises_per_day=row["exercises_per_day"].strip(),
                            sets_per_exercise=row["sets_per_exercise"].strip(),
                            reps_range=row["reps_range"].strip(),
                            rest_seconds=row["rest_seconds"].strip(),
                            weekly_frequency_per_muscle=row.get("weekly_frequency_per_muscle", "").strip(),
                            source_org=row.get("source_org", "").strip(),
                            notes=row.get("notes", "").strip(),
                        )
                        records.append(record)
                    except (ValueError, KeyError) as err:
                        raise WorkoutDatasetValidationError(
                            f"Malformed record in split dataset at line {row_idx}: {err}"
                        ) from err
        except OSError as err:
            raise WorkoutDatasetLoadError(f"Failed to read split dataset at {self.dataset_path}: {err}") from err

        if not records:
            raise WorkoutDatasetValidationError("Split dataset is empty.")
        return records

    def get_splits(self, days_per_week: int, level: str) -> list[SplitRecord]:
        """Query matching split records for training days and fitness level."""
        target_level = level.strip().lower()
        matched = [
            r
            for r in self.records
            if r.days_per_week == days_per_week and r.level.strip().lower() == target_level
        ]
        if not matched:
            raise WorkoutSplitNotFoundError(
                f"No split configuration found for {days_per_week} days/week and level '{level}'."
            )
        matched.sort(key=lambda r: r.day_number)
        return matched


class ExerciseDataLoader:
    """Loads, validates, and indexes Upper and Lower body exercise databases."""

    REQUIRED_COLUMNS = [
        "id",
        "name_en",
        "category",
        "sub_focus",
        "equipment",
        "primary_muscles",
        "secondary_muscles",
        "level",
    ]

    def __init__(
        self,
        upper_path: Optional[str | Path] = None,
        lower_path: Optional[str | Path] = None,
    ) -> None:
        self.upper_path = self._resolve_file(upper_path, DEFAULT_UPPER_DATASET_REL_PATH)
        self.lower_path = self._resolve_file(lower_path, DEFAULT_LOWER_DATASET_REL_PATH)

        self.upper_exercises = self._load_file(self.upper_path, "Upper")
        self.lower_exercises = self._load_file(self.lower_path, "Lower")
        self.all_exercises: list[ExerciseRecord] = self.upper_exercises + self.lower_exercises
        self._upper_by_id: dict[int, ExerciseRecord] = {e.id: e for e in self.upper_exercises}
        self._lower_by_id: dict[int, ExerciseRecord] = {e.id: e for e in self.lower_exercises}
        self._by_name: dict[str, ExerciseRecord] = {e.name_en.strip().lower(): e for e in self.all_exercises}

    @staticmethod
    def _resolve_file(explicit_path: Optional[str | Path], default_rel: Path) -> Path:
        if explicit_path:
            p = Path(explicit_path)
            if p.is_file():
                return p
            raise WorkoutDatasetLoadError(f"Exercise dataset file not found: {explicit_path}")

        candidates = [
            Path.cwd() / default_rel,
            Path(__file__).resolve().parent.parent / default_rel,
        ]
        for c in candidates:
            if c.is_file():
                return c

        raise WorkoutDatasetLoadError(f"Exercise dataset not found. Checked: {[str(c) for c in candidates]}")

    def _load_file(self, file_path: Path, region: Literal["Upper", "Lower"]) -> list[ExerciseRecord]:
        exercises: list[ExerciseRecord] = []
        try:
            with open(file_path, mode="r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                fieldnames = reader.fieldnames or []
                missing = [c for c in self.REQUIRED_COLUMNS if c not in fieldnames]
                if missing:
                    raise WorkoutDatasetValidationError(
                        f"Exercise dataset {file_path.name} missing columns: {missing}"
                    )

                for row_idx, row in enumerate(reader, start=2):
                    try:
                        role = classify_exercise_role(
                            name_en=row["name_en"].strip(),
                            category=row["category"].strip(),
                            sub_focus=row["sub_focus"].strip(),
                            primary_muscles=row["primary_muscles"].strip(),
                            secondary_muscles=row["secondary_muscles"].strip(),
                        )
                        ex_id = int(row["id"].strip())
                        t_area = classify_exercise_target_area(
                            exercise_id=ex_id,
                            body_region=region,
                            name_en=row["name_en"].strip(),
                            category=row["category"].strip(),
                            sub_focus=row["sub_focus"].strip(),
                            primary_muscles=row["primary_muscles"].strip(),
                        )
                        record = ExerciseRecord(
                            id=ex_id,
                            name_en=row["name_en"].strip(),
                            name_ar=row.get("name_ar", "").strip(),
                            category=row["category"].strip(),
                            sub_focus=row["sub_focus"].strip(),
                            equipment=row["equipment"].strip(),
                            primary_muscles=row["primary_muscles"].strip(),
                            secondary_muscles=row["secondary_muscles"].strip(),
                            level=row["level"].strip(),
                            age_range=row.get("age_range", "").strip(),
                            source_org=row.get("source_org", "").strip(),
                            importance_focus=row.get("importance_focus", "").strip(),
                            body_region=region,
                            exercise_role=role,
                            target_area=t_area,
                            notes=f"{t_area} movement ({role})",
                        )
                        exercises.append(record)
                    except (ValueError, KeyError) as err:
                        raise WorkoutDatasetValidationError(
                            f"Malformed row in {file_path.name} at line {row_idx}: {err}"
                        ) from err
        except OSError as err:
            raise WorkoutDatasetLoadError(f"Failed to read exercise dataset {file_path}: {err}") from err

        if not exercises:
            raise WorkoutDatasetValidationError(f"Exercise dataset {file_path.name} is empty.")
        return exercises

    def get_by_id(self, exercise_id: int, body_region: Optional[str] = None) -> Optional[ExerciseRecord]:
        if body_region:
            reg = body_region.lower()
            if "upper" in reg:
                return self._upper_by_id.get(exercise_id)
            if "lower" in reg:
                return self._lower_by_id.get(exercise_id)
        return self._upper_by_id.get(exercise_id) or self._lower_by_id.get(exercise_id)

    def get_by_name(self, name_en: str) -> Optional[ExerciseRecord]:
        return self._by_name.get(name_en.strip().lower())

    def get_by_region(self, region: Literal["Upper", "Lower"]) -> list[ExerciseRecord]:
        return self.upper_exercises if region == "Upper" else self.lower_exercises


class WarmupDataLoader:
    """Loads and validates the authoritative 14 warm-up exercises."""

    REQUIRED_COLUMNS = [
        "id",
        "name_en",
        "body_region",
        "phase",
        "target_area",
        "sets_reps_duration",
        "level",
    ]

    def __init__(self, explicit_path: Optional[str | Path] = None) -> None:
        self.dataset_path = self._resolve_file(explicit_path)
        self.records: list[WarmupRecord] = self._load_file()

    @classmethod
    def _resolve_file(cls, explicit_path: Optional[str | Path]) -> Path:
        if explicit_path:
            p = Path(explicit_path)
            if p.is_file():
                return p
            raise WorkoutDatasetLoadError(f"Warm-up dataset file not found: {explicit_path}")

        candidates = [
            Path.cwd() / DEFAULT_WARMUP_DATASET_REL_PATH,
            Path(__file__).resolve().parent.parent.parent / DEFAULT_WARMUP_DATASET_REL_PATH,
        ]
        for c in candidates:
            if c.is_file():
                return c

        raise WorkoutDatasetLoadError(f"Warm-up dataset not found. Checked: {[str(c) for c in candidates]}")

    def _load_file(self) -> list[WarmupRecord]:
        records: list[WarmupRecord] = []
        try:
            with open(self.dataset_path, mode="r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                fieldnames = reader.fieldnames or []
                missing = [c for c in self.REQUIRED_COLUMNS if c not in fieldnames]
                if missing:
                    raise WorkoutDatasetValidationError(
                        f"Warm-up dataset missing columns: {missing}"
                    )

                for row_idx, row in enumerate(reader, start=2):
                    try:
                        record = WarmupRecord(
                            id=int(row["id"].strip()),
                            name_en=row["name_en"].strip(),
                            name_ar=row.get("name_ar", "").strip(),
                            body_region=row["body_region"].strip(),
                            phase=row["phase"].strip(),
                            target_area=row["target_area"].strip(),
                            sets_reps_duration=row["sets_reps_duration"].strip(),
                            level=row["level"].strip(),
                            age_range=row.get("age_range", "").strip(),
                            source_org=row.get("source_org", "").strip(),
                            importance_focus=row.get("importance_focus", "").strip(),
                        )
                        records.append(record)
                    except (ValueError, KeyError) as err:
                        raise WorkoutDatasetValidationError(
                            f"Malformed row in warm-up dataset at line {row_idx}: {err}"
                        ) from err
        except OSError as err:
            raise WorkoutDatasetLoadError(f"Failed to read warm-up dataset: {err}") from err

        if not records:
            raise WorkoutDatasetValidationError("Warm-up dataset is empty.")
        return records

    def get_general_cardio(self) -> Optional[WarmupRecord]:
        for r in self.records:
            if "general" in r.phase.lower() or "cardio" in r.name_en.lower():
                return r
        return self.records[0] if self.records else None

    def get_mobility_candidates(self, region: str) -> list[WarmupRecord]:
        target_region = region.lower()
        candidates: list[WarmupRecord] = []
        for r in self.records:
            if "mobility" in r.phase.lower():
                if "upper" in target_region and "upper" in r.body_region.lower():
                    candidates.append(r)
                elif "lower" in target_region and "lower" in r.body_region.lower():
                    candidates.append(r)
                elif "full" in target_region:
                    candidates.append(r)
        return candidates

    def get_specific_warmup(self, region: Literal["Upper", "Lower"]) -> Optional[WarmupRecord]:
        target = "upper" if region == "Upper" else "lower"
        for r in self.records:
            if "specific" in r.phase.lower() and target in r.body_region.lower():
                return r
        return None


class MuscleMatcher:
    """Translates split target muscle strings into normalized tokens and scores exercises."""

    @staticmethod
    def parse_split_targets(target_string: str) -> list[str]:
        """Decompose split muscle string into normalized canonical muscle tokens."""
        raw_parts = [p.strip() for p in target_string.split(",") if p.strip()]
        tokens: list[str] = []

        for part in raw_parts:
            # Strip parenthetical annotations like "(Rear Delts)" or "(تمارين ثانوية/عزل)"
            clean_part = part.split("(")[0].strip().lower()

            if "chest" in clean_part:
                tokens.append("chest")
            if "back" in clean_part:
                tokens.append("back")
            if "quads" in clean_part:
                tokens.append("quads")
            if "hamstrings" in clean_part:
                tokens.append("hamstrings")
            if "glutes" in clean_part and "hamstrings" not in clean_part:
                tokens.append("glutes")
            elif "hamstrings & glutes" in clean_part or ("hamstring" in clean_part and "glute" in clean_part):
                tokens.append("hamstrings")
                tokens.append("glutes")
            if "shoulders" in clean_part:
                if "rear delts" in part.lower():
                    tokens.append("rear_delts")
                else:
                    tokens.append("shoulders")
            if "biceps" in clean_part:
                tokens.append("biceps")
            if "triceps" in clean_part:
                tokens.append("triceps")
            if "arms" in clean_part and "biceps" not in clean_part and "triceps" not in clean_part:
                tokens.append("biceps")
                tokens.append("triceps")
            if "calves" in clean_part:
                tokens.append("calves")
            if "adductors" in clean_part:
                tokens.append("adductors")
            if "abductors" in clean_part:
                tokens.append("abductors")
            if "abs" in clean_part or "core" in clean_part:
                tokens.append("abs_core")

        # Deduplicate while preserving order
        seen: set[str] = set()
        deduped: list[str] = []
        for t in tokens:
            if t not in seen:
                seen.add(t)
                deduped.append(t)
        return deduped

    @classmethod
    def score_exercise_for_target(
        cls, exercise: ExerciseRecord, target_muscle_token: str
    ) -> float:
        """Calculate match score of an exercise against a normalized target muscle token."""
        synonyms = MUSCLE_SYNONYMS.get(target_muscle_token, [target_muscle_token])
        prim = exercise.primary_muscles.lower()
        sub = exercise.sub_focus.lower()
        cat = exercise.category.lower()
        sec = exercise.secondary_muscles.lower()

        score = 0.0

        # Exact / direct primary muscle match
        for s in synonyms:
            if s in prim:
                score += 60.0
                break

        # Sub-focus match
        for s in synonyms:
            if s in sub:
                score += 25.0
                break

        # Category match
        for s in synonyms:
            if s in cat:
                score += 15.0
                break

        # Secondary muscles match
        if sec and sec != "-":
            for s in synonyms:
                if s in sec:
                    score += 10.0
                    break

        # Target area match bonus
        if hasattr(exercise, "target_area") and exercise.target_area:
            t_area_lower = exercise.target_area.lower()
            for s in synonyms:
                if s in t_area_lower:
                    score += 25.0
                    break

        return score


class FallbackResolver:
    """Finds authentic, safe dumbbell replacements for machine exercises."""

    @staticmethod
    def find_fallback(
        machine_exercise: ExerciseRecord,
        fitness_level: str,
        database_pool: list[ExerciseRecord],
    ) -> Optional[FallbackExercise]:
        """Resolve a machine exercise to an authoritative dumbbell alternative from the dataset."""
        if machine_exercise.equipment.lower() != "machine":
            return None

        # Pool must be in the same body region and use Dumbbells
        dumbbell_candidates = [
            e
            for e in database_pool
            if e.body_region == machine_exercise.body_region
            and e.equipment.lower() == "dumbbell"
            and e.id != machine_exercise.id
        ]

        scored_candidates: list[tuple[float, ExerciseRecord]] = []
        user_level = fitness_level.lower()

        for d in dumbbell_candidates:
            # Check level compatibility
            comp_score = LEVEL_COMPATIBILITY_SCORES.get(user_level, {}).get(d.level.lower(), 0.0)
            if comp_score < 0:
                continue

            score = comp_score

            # Match primary muscles
            if d.primary_muscles.strip().lower() == machine_exercise.primary_muscles.strip().lower():
                score += 60.0
            elif (
                d.category.strip().lower() == machine_exercise.category.strip().lower()
            ):
                score += 30.0

            # Match sub-focus
            if d.sub_focus.strip().lower() == machine_exercise.sub_focus.strip().lower():
                score += 25.0

            # Match exercise role (compound with compound, isolation with isolation)
            if d.exercise_role == machine_exercise.exercise_role:
                score += 15.0

            scored_candidates.append((score, d))

        if not scored_candidates:
            return None

        # Sort deterministically by score desc, then exercise id asc
        scored_candidates.sort(key=lambda item: (-item[0], item[1].id))
        best_match = scored_candidates[0][1]

        return FallbackExercise(
            exercise_id=best_match.id,
            exercise_name=best_match.name_en,
            exercise_name_ar=best_match.name_ar,
            equipment=best_match.equipment,
            primary_muscles=best_match.primary_muscles,
            sub_focus=best_match.sub_focus,
            body_region=best_match.body_region,
            notes=f"Dumbbell alternative for {machine_exercise.name_en}",
        )


class WarmupSelector:
    """Builds structured warm-up routines adhering strictly to the warm-up dataset."""

    def __init__(self, warmup_loader: WarmupDataLoader) -> None:
        self.loader = warmup_loader

    def build_warmup_routine(
        self,
        session_region: str,
        target_tokens: list[str],
        first_exercise: Optional[ExerciseRecord],
    ) -> list[WarmupExercise]:
        """Construct deterministic 3-phase warm-up: General -> Mobility -> Specific."""
        warmups: list[WarmupExercise] = []

        # 1. General Warm-up (Always present)
        gen = self.loader.get_general_cardio()
        if gen:
            warmups.append(
                WarmupExercise(
                    id=gen.id,
                    name=gen.name_en,
                    name_ar=gen.name_ar,
                    body_region=gen.body_region,
                    phase=gen.phase,
                    target_area=gen.target_area,
                    sets_reps_duration=gen.sets_reps_duration,
                    level=gen.level,
                    importance_focus=gen.importance_focus,
                )
            )

        # 2. Mobility Warm-up (Select 2-3 appropriate mobility exercises)
        mobility_candidates = self.loader.get_mobility_candidates(session_region)
        selected_mobility: list[WarmupRecord] = []

        if "upper" in session_region.lower():
            # Prioritize shoulder/chest mobility for push, upper back/rear delt for pull
            scored: list[tuple[float, WarmupRecord]] = []
            for m in mobility_candidates:
                score = 10.0
                t_area = m.target_area.lower()
                if "chest" in target_tokens and ("chest" in t_area or "scapular" in t_area):
                    score += 20.0
                if "shoulders" in target_tokens and "shoulder" in t_area:
                    score += 20.0
                if "back" in target_tokens and ("upper back" in t_area or "rear deltoid" in t_area):
                    score += 20.0
                scored.append((score, m))
            scored.sort(key=lambda x: (-x[0], x[1].id))
            selected_mobility = [item[1] for item in scored[:3]]

        elif "lower" in session_region.lower():
            # Prioritize squat/hip mobility
            scored = []
            for m in mobility_candidates:
                score = 10.0
                t_area = m.target_area.lower()
                if "quads" in target_tokens and "quadriceps" in t_area:
                    score += 20.0
                if "glutes" in target_tokens and "glute" in t_area:
                    score += 20.0
                if "hamstrings" in target_tokens and "hamstring" in t_area:
                    score += 20.0
                if "hip" in t_area or "ankle" in t_area:
                    score += 15.0
                scored.append((score, m))
            scored.sort(key=lambda x: (-x[0], x[1].id))
            selected_mobility = [item[1] for item in scored[:3]]

        else:
            # Full Body: take 1-2 upper and 1-2 lower mobility movements
            upper_mobs = [m for m in mobility_candidates if "upper" in m.body_region.lower()]
            lower_mobs = [m for m in mobility_candidates if "lower" in m.body_region.lower()]
            upper_mobs.sort(key=lambda m: m.id)
            lower_mobs.sort(key=lambda m: m.id)
            selected_mobility = upper_mobs[:1] + lower_mobs[:2]

        for m in selected_mobility:
            warmups.append(
                WarmupExercise(
                    id=m.id,
                    name=m.name_en,
                    name_ar=m.name_ar,
                    body_region=m.body_region,
                    phase=m.phase,
                    target_area=m.target_area,
                    sets_reps_duration=m.sets_reps_duration,
                    level=m.level,
                    importance_focus=m.importance_focus,
                )
            )

        # 3. Specific Warm-up (Associated with the first major compound exercise)
        if first_exercise and first_exercise.exercise_role == "compound":
            spec = self.loader.get_specific_warmup(first_exercise.body_region)
            if spec:
                warmups.append(
                    WarmupExercise(
                        id=spec.id,
                        name=spec.name_en,
                        name_ar=spec.name_ar,
                        body_region=spec.body_region,
                        phase=spec.phase,
                        target_area=f"{first_exercise.name_en} ({spec.target_area})",
                        sets_reps_duration=spec.sets_reps_duration,
                        level=spec.level,
                        importance_focus=spec.importance_focus,
                    )
                )

        return warmups


class ExerciseSelector:
    """Deterministically selects and balances exercises for each scheduled session."""

    def __init__(self, exercise_loader: ExerciseDataLoader) -> None:
        self.loader = exercise_loader

    @classmethod
    def compute_rotation_bonus(
        cls,
        exercise: ExerciseRecord,
        target_muscle: str,
        day_name: str,
        selected_exercises: Optional[list[ExerciseRecord]] = None,
    ) -> float:
        """Compute targeted biomechanical rotation bonus based on split day and muscle head focus."""
        bonus = 0.0
        d_lower = day_name.lower()
        t_area = exercise.target_area

        if "upper a" in d_lower:
            # Chest: Upper Chest primary, Mid Chest secondary
            if target_muscle == "chest":
                if t_area == "Upper Chest":
                    bonus += 35.0
                elif t_area == "Mid Chest":
                    bonus += 25.0
            # Back: Lats primary, Upper Back secondary
            elif target_muscle == "back":
                if t_area == "Lats":
                    bonus += 35.0
                elif t_area in ("Upper Back", "Mid Back"):
                    bonus += 20.0
            # Shoulders: Prioritize Lateral Delts (avoid overloading Front Delts)
            elif target_muscle in ("shoulders", "side_delts", "front_delts"):
                if t_area == "Lateral Delts":
                    bonus += 45.0
                elif t_area == "Front Delts":
                    bonus += 5.0
            elif target_muscle == "triceps":
                if t_area == "Triceps Long Head":
                    bonus += 35.0
            elif target_muscle == "biceps":
                if t_area == "Biceps Long Head":
                    bonus += 35.0

        elif "upper b" in d_lower:
            # Chest: Mid Chest and Lower Chest (avoid repeating Upper Chest)
            if target_muscle == "chest":
                if t_area == "Mid Chest":
                    bonus += 35.0
                elif t_area == "Lower Chest":
                    bonus += 35.0
                elif t_area == "Upper Chest":
                    bonus -= 40.0
            # Back: Mid Back primary, Lats/Upper Back secondary
            elif target_muscle == "back":
                if t_area == "Mid Back":
                    bonus += 35.0
                elif t_area in ("Lats", "Upper Back"):
                    bonus += 20.0
            # Shoulders: Rear Delts and Lateral Delts
            elif target_muscle in ("shoulders", "rear_delts", "side_delts"):
                if t_area == "Rear Delts":
                    bonus += 40.0
                elif t_area == "Lateral Delts":
                    bonus += 30.0
                elif t_area == "Front Delts":
                    bonus -= 30.0
            elif target_muscle == "triceps":
                if t_area == "Triceps Lateral/Medial":
                    bonus += 35.0
            elif target_muscle == "biceps":
                if t_area in ("Biceps Short Head", "Brachialis/Forearms"):
                    bonus += 35.0

        elif "lower a" in d_lower:
            # Lower A: Quad-dominant with Adductors
            if target_muscle == "adductors" and t_area == "Adductors":
                bonus += 35.0
            elif target_muscle == "quads" and t_area == "Quads":
                bonus += 25.0
            elif target_muscle in ("glutes", "hamstrings", "calves"):
                bonus += 15.0

        elif "lower b" in d_lower:
            # Lower B: Hamstring-dominant with Abductors
            if target_muscle == "abductors" and t_area == "Abductors":
                bonus += 35.0
            elif target_muscle == "hamstrings" and t_area == "Hamstrings":
                bonus += 25.0
            elif target_muscle in ("glutes", "quads", "calves"):
                bonus += 15.0

        elif "push" in d_lower and "pull" not in d_lower:
            if target_muscle == "chest":
                if t_area in ("Upper Chest", "Mid Chest"):
                    bonus += 25.0
                elif t_area == "Lower Chest":
                    bonus += 20.0
            elif target_muscle in ("shoulders", "side_delts", "front_delts"):
                if t_area == "Lateral Delts":
                    bonus += 35.0
                elif t_area == "Front Delts":
                    bonus += 15.0
            elif target_muscle == "triceps":
                if t_area in ("Triceps Long Head", "Triceps Lateral/Medial"):
                    bonus += 25.0

        elif "pull" in d_lower and "push" not in d_lower:
            if target_muscle == "back":
                if t_area in ("Lats", "Mid Back", "Upper Back"):
                    bonus += 25.0
            elif target_muscle in ("rear_delts", "shoulders"):
                if t_area == "Rear Delts":
                    bonus += 35.0
                elif t_area == "Traps":
                    bonus += 20.0
            elif target_muscle in ("biceps", "arms"):
                if t_area in ("Biceps Long Head", "Biceps Short Head"):
                    bonus += 25.0
                elif t_area == "Brachialis/Forearms":
                    bonus += 20.0

        elif "leg" in d_lower:
            if target_muscle == "adductors" and t_area == "Adductors":
                bonus += 30.0
            elif target_muscle == "abductors" and t_area == "Abductors":
                bonus += 30.0
            elif target_muscle == "quads" and t_area == "Quads":
                bonus += 20.0
            elif target_muscle == "hamstrings" and t_area == "Hamstrings":
                bonus += 20.0

        return bonus

    def _select_anchored_7_8_exercises(
        self,
        split_record: SplitRecord,
        fitness_level: str,
        goal: str,
        weekly_used_keys: set[tuple[str, int]],
        anchored_state: dict[str, Any],
    ) -> list[WorkoutExercise]:
        """Select 7 to 8 exercises per session with dual-angle major muscle targeting and anchored foundational movements."""
        day_name = split_record.day_name.lower()
        user_level = fitness_level.lower()
        prefer_machine = (user_level == "beginner")

        upper_pool = self.loader.get_by_region("Upper")
        lower_pool = self.loader.get_by_region("Lower")

        selected_items: list[tuple[ExerciseRecord, bool, str]] = []  # (exercise, is_anchor, angle_desc)
        selected_ids: set[tuple[str, int]] = set()

        def pick(
            pool: list[ExerciseRecord],
            target_area: Optional[str] = None,
            angle_desc: str = "",
            is_anchor: bool = False,
            role_pref: Optional[str] = None,
            category: Optional[str] = None,
        ) -> Optional[ExerciseRecord]:
            cands = [
                c for c in pool
                if (c.body_region, c.id) not in selected_ids
                and LEVEL_COMPATIBILITY_SCORES.get(user_level, {}).get(c.level.lower(), 0.0) >= 0
            ]
            if target_area:
                matching = [c for c in cands if c.target_area == target_area]
                if matching:
                    cands = matching
            if category:
                matching_cat = [c for c in cands if c.category.lower() == category.lower()]
                if matching_cat:
                    cands = matching_cat

            if not cands:
                cands = [
                    c for c in pool
                    if (c.body_region, c.id) not in selected_ids
                    and LEVEL_COMPATIBILITY_SCORES.get(user_level, {}).get(c.level.lower(), 0.0) >= 0
                ]
            if not cands:
                return None

            def score_cand(c: ExerciseRecord) -> float:
                score = 100.0
                if target_area and c.target_area == target_area:
                    score += 40.0
                if prefer_machine and c.equipment.lower() == "machine":
                    score += 25.0
                elif not prefer_machine and c.equipment.lower() in ("barbell", "dumbbell", "cable"):
                    score += 10.0
                if role_pref and c.exercise_role == role_pref:
                    score += 20.0
                score += LEVEL_COMPATIBILITY_SCORES.get(user_level, {}).get(c.level.lower(), 0.0)
                if not is_anchor and (c.body_region, c.id) in weekly_used_keys:
                    score -= 30.0
                return score

            cands.sort(key=lambda c: (-score_cand(c), c.id))
            chosen = cands[0]
            selected_ids.add((chosen.body_region, chosen.id))
            selected_items.append((chosen, is_anchor, angle_desc))
            return chosen

        # Case 1: Upper A (Upper Chest + Mid Chest, Lats + Mid Back Anchor, Lower Back, Lateral Delts, Biceps, Triceps)
        if "upper a" in day_name:
            pick(upper_pool, "Upper Chest", "Upper Chest Incline (زاوية علوية مائلة)", False, "compound")
            pick(upper_pool, "Mid Chest", "Mid Chest Neutral (زاوية متوسطة مسطحة)", False, None)
            pick(upper_pool, "Lats", "Lats Vertical Pull (سحب رأسي لعرض الظهر)", False, "compound")
            back_anchor = pick(upper_pool, "Mid Back", "Mid Back Row (سحب أفقي - تمرين أساسي مثبت)", True, "compound")
            if back_anchor:
                anchored_state["upper_midback"] = back_anchor
            pick(upper_pool, "Lower Back", "Lower Back & Spinal Erectors (عضلات أسفل الظهر)", False, None)
            pick(upper_pool, "Lateral Delts", "Lateral Delts (عزل الكتف الجانبي)", False, "isolation")
            pick(upper_pool, "Biceps Long Head", "Biceps Stretch Position (استطالة البايسبس)", False, "isolation")
            pick(upper_pool, "Triceps Long Head", "Triceps Overhead Extension (استطالة الترايسبس)", False, "isolation")

        # Case 2: Upper B (Mid Chest + Lower Chest, Mid Back Anchor + Upper Back/Lats, Lower Back, Rear Delts, Biceps, Triceps)
        elif "upper b" in day_name:
            pick(upper_pool, "Mid Chest", "Mid Chest Flat Angle (زاوية متوسطة)", False, "compound")
            pick(upper_pool, "Lower Chest", "Lower Chest / Dips Angle (زاوية سفلية للصدر)", False, None)
            if "upper_midback" in anchored_state:
                anchor_ex = anchored_state["upper_midback"]
                selected_ids.add((anchor_ex.body_region, anchor_ex.id))
                selected_items.append((anchor_ex, True, "Mid Back Row (سحب أفقي - تمرين أساسي مثبت)"))
            else:
                pick(upper_pool, "Mid Back", "Mid Back Row (سحب أفقي - تمرين أساسي مثبت)", True, "compound")
            pick(upper_pool, "Upper Back", "Upper Back / Scapular Focus (سمك أعلى الظهر)", False, None)
            pick(upper_pool, "Lower Back", "Lower Back & Core (عضلات أسفل الظهر)", False, None)
            pick(upper_pool, "Rear Delts", "Rear Delts (عضلات الكتف الخلفي)", False, "isolation")
            pick(upper_pool, "Brachialis/Forearms", "Brachialis & Short Head (بايسبس وساعد)", False, "isolation")
            pick(upper_pool, "Triceps Lateral/Medial", "Triceps Lateral Head Pushdown (الرأس الجانبية)", False, "isolation")

        # Case 3: Lower A (Quads Anchor + Extension, Hamstrings Hinge + Flexion, Calves, Adductors, Glutes/Core)
        elif "lower a" in day_name:
            quad_anchor = pick(lower_pool, "Quads", "Primary Quad Foundation (تمرين مركب أساسي مثبت)", True, "compound")
            if quad_anchor:
                anchored_state["lower_quad"] = quad_anchor
            pick(lower_pool, "Quads", "Quad Knee Extension (عزل الفخذ الأمامي)", False, "isolation")
            pick(lower_pool, "Hamstrings", "Hamstrings Hip Hinge (إطالة أوتار الركبة)", False, "compound")
            pick(lower_pool, "Hamstrings", "Hamstrings Knee Flexion (ثني أوتار الركبة)", False, "isolation")
            pick(lower_pool, "Calves", "Gastrocnemius (عضلة السمانة - وقوف)", False, "isolation")
            pick(lower_pool, "Adductors", "Adductors (عضلات الفخذ الضامّة)", False, "isolation")
            pick(lower_pool, "Glutes", "Glutes / Core (الحوض وعضلات الجذع)", False, None)

        # Case 4: Lower B (Quads Anchor REUSED + Angle variation, Hamstrings Hinge + Flexion, Calves, Abductors, Core)
        elif "lower b" in day_name:
            if "lower_quad" in anchored_state:
                anchor_quad = anchored_state["lower_quad"]
                selected_ids.add((anchor_quad.body_region, anchor_quad.id))
                selected_items.append((anchor_quad, True, "Primary Quad Foundation (تمرين مركب أساسي مثبت)"))
            else:
                pick(lower_pool, "Quads", "Primary Quad Foundation (تمرين مركب أساسي مثبت)", True, "compound")
            pick(lower_pool, "Quads", "Quad Angle Variation (تنويع زاوية الأرجل)", False, None)
            pick(lower_pool, "Hamstrings", "Hamstrings Stretch Focus (استطالة أوتار الركبة)", False, None)
            pick(lower_pool, "Hamstrings", "Hamstrings Isolation (عزل خلفيات الأرجل)", False, "isolation")
            pick(lower_pool, "Calves", "Soleus Focus (عضلة السمانة العميقة - جلوس)", False, "isolation")
            pick(lower_pool, "Abductors", "Abductors (عضلات الفخذ الخاطفة)", False, "isolation")
            pick(upper_pool, "Abs & Core", "Core & Abdominals (عضلات البطن)", False, "isolation")

        # Case 5: Push Day (Upper Chest + Mid Chest Anchor, Front Delts + Lateral Delts, Triceps x2, Finisher)
        elif "push" in day_name and "pull" not in day_name:
            pick(upper_pool, "Upper Chest", "Upper Chest Incline (زاوية علوية مائلة)", False, "compound")
            push_anchor = pick(upper_pool, "Mid Chest", "Mid Chest Foundation (تمرين أساسي مثبت)", True, "compound")
            if push_anchor:
                anchored_state["push_chest"] = push_anchor
            pick(upper_pool, "Front Delts", "Vertical Overhead Push (دفع علوي للكتف)", False, "compound")
            pick(upper_pool, "Lateral Delts", "Lateral Delts Isolation (عزل الكتف الجانبي)", False, "isolation")
            pick(upper_pool, "Triceps Long Head", "Triceps Overhead Extension (استطالة الترايسبس)", False, "isolation")
            pick(upper_pool, "Triceps Lateral/Medial", "Triceps Lateral Head Pushdown (الرأس الجانبية)", False, "isolation")
            pick(upper_pool, "Lower Chest", "Chest Isolation Fly / Dips (عزل الصدر)", False, None)

        # Case 6: Pull Day (Lats + Mid Back Anchor + Rear Delts + Lower Back + Biceps x2 + Core)
        elif "pull" in day_name and "push" not in day_name:
            pick(upper_pool, "Lats", "Lats Vertical Pull (سحب رأسي لعرض الظهر)", False, "compound")
            pull_anchor = pick(upper_pool, "Mid Back", "Mid Back Horizontal Row (سحب أفقي - تمرين أساسي مثبت)", True, "compound")
            if pull_anchor:
                anchored_state["pull_back"] = pull_anchor
            pick(upper_pool, "Rear Delts", "Rear Delts & Upper Back (الكتف الخلفي وأعلى الظهر)", False, "isolation")
            pick(upper_pool, "Lower Back", "Lower Back & Spinal Erectors (عضلات أسفل الظهر)", False, None)
            pick(upper_pool, "Biceps Long Head", "Biceps Stretch Position (استطالة البايسبس)", False, "isolation")
            pick(upper_pool, "Brachialis/Forearms", "Brachialis & Forearms (البايسبس والساعد)", False, "isolation")
            pick(upper_pool, "Abs & Core", "Core & Grip (عضلات البطن والقبضة)", False, "isolation")

        # Case 7: Legs Day (Quads Anchor + Extension, Hamstrings Hinge + Curl, Glutes, Calves, Adductors/Abductors)
        elif "leg" in day_name:
            leg_anchor = pick(lower_pool, "Quads", "Primary Quad Foundation (تمرين مركب أساسي مثبت)", True, "compound")
            if leg_anchor:
                anchored_state["leg_quad"] = leg_anchor
            pick(lower_pool, "Quads", "Quad Knee Extension (عزل الفخذ الأمامي)", False, "isolation")
            pick(lower_pool, "Hamstrings", "Hamstring Hip Hinge (إطالة أوتار الركبة)", False, "compound")
            pick(lower_pool, "Hamstrings", "Hamstring Knee Flexion (ثني أوتار الركبة)", False, "isolation")
            pick(lower_pool, "Glutes", "Glutes / Hip Thrust (الحوض والمؤخرة)", False, None)
            pick(lower_pool, "Calves", "Calves (عضلة السمانة)", False, "isolation")
            pick(lower_pool, "Adductors", "Adductors / Abductors (عضلات الفخذ الضامّة)", False, "isolation")

        # Fallback for generic full body or accessory
        else:
            tokens = MuscleMatcher.parse_split_targets(split_record.muscle_groups_targeted)
            for t in tokens:
                target_area = t.replace("_", " ").title()
                pool = upper_pool if any(m in t for m in ["chest", "back", "shoulder", "bicep", "tricep", "arm", "core"]) else lower_pool
                pick(pool, target_area, f"{target_area} Movement", False, None)
            while len(selected_items) < 7:
                pool = upper_pool if len(selected_items) % 2 == 0 else lower_pool
                for c in pool:
                    if (c.body_region, c.id) not in selected_ids:
                        pick(pool, c.target_area, f"{c.target_area} Supplemental", False, None)
                        break

        # Compound exercises first, then isolation exercises
        compounds = [item for item in selected_items if item[0].exercise_role == "compound"]
        isolations = [item for item in selected_items if item[0].exercise_role == "isolation"]
        compounds.sort(key=lambda item: (0 if item[1] else 1, item[0].id))
        ordered_items = compounds + isolations

        # Construct WorkoutExercise objects
        workout_exercises: list[WorkoutExercise] = []
        for e, is_anchor, angle_desc in ordered_items:
            fallback = FallbackResolver.find_fallback(
                machine_exercise=e,
                fitness_level=fitness_level,
                database_pool=self.loader.all_exercises,
            )
            safety_warning = None
            if user_level == "beginner" and (
                e.equipment.lower() == "dumbbell" or e.exercise_role == "compound"
            ):
                safety_warning = BEGINNER_SAFETY_WARNING

            alt_id = fallback.exercise_id if fallback else None
            anchor_tag = " [⚓ تمرين أساسي مثبت]" if is_anchor else ""
            full_notes = f"{angle_desc}{anchor_tag} ({e.exercise_role})"

            we = WorkoutExercise(
                exercise_id=e.id,
                exercise_name=e.name_en,
                exercise_name_ar=e.name_ar,
                category=e.category,
                equipment=e.equipment,
                primary_muscles=e.primary_muscles,
                secondary_muscles=e.secondary_muscles,
                sub_focus=e.sub_focus,
                body_region=e.body_region,
                sets=split_record.sets_per_exercise,
                reps=split_record.reps_range,
                rest_seconds=split_record.rest_seconds,
                exercise_role=e.exercise_role,
                fallback_exercise=fallback,
                beginner_safety_warning=safety_warning,
                target_area=e.target_area,
                exercise_type=e.exercise_role,
                alternative_exercise_id=alt_id,
                notes=full_notes,
                is_anchor=is_anchor,
                angle_focus=angle_desc,
                video_url=resolve_exercise_video_url(e.name_en),
            )
            workout_exercises.append(we)

        return workout_exercises

    def select_day_exercises(
        self,
        split_record: SplitRecord,
        fitness_level: str,
        goal: str,
        weekly_used_keys: set[tuple[str, int]],
        workout_structure: str = "standard",
        anchored_state: Optional[dict[str, Any]] = None,
    ) -> list[WorkoutExercise]:
        """Select, score, rank, order, and format exercises for one workout session."""
        if workout_structure == "anchored_7_8":
            return self._select_anchored_7_8_exercises(
                split_record=split_record,
                fitness_level=fitness_level,
                goal=goal,
                weekly_used_keys=weekly_used_keys,
                anchored_state=anchored_state if anchored_state is not None else {},
            )

        day_name = split_record.day_name.lower()
        split_type = split_record.split_type.lower()

        # Determine eligible candidate pool based on split day
        if "upper" in day_name:
            candidates = self.loader.get_by_region("Upper")
        elif "push" in day_name and "pull" not in day_name:
            candidates = [e for e in self.loader.get_by_region("Upper") if e.target_area in PUSH_TARGET_AREAS]
        elif "pull" in day_name and "push" not in day_name:
            candidates = [e for e in self.loader.get_by_region("Upper") if e.target_area in PULL_TARGET_AREAS]
        elif "lower" in day_name or "leg" in day_name:
            candidates = self.loader.get_by_region("Lower")
        else:
            # Full Body day uses both Upper and Lower
            candidates = self.loader.all_exercises

        # Parse target muscle tokens
        target_tokens = MuscleMatcher.parse_split_targets(split_record.muscle_groups_targeted)

        # Parse exercises_per_day range (e.g., "5-6", "6-7", "7-8", "4-5")
        parts = split_record.exercises_per_day.split("-")
        min_ex = int(parts[0].strip())
        max_ex = int(parts[1].strip()) if len(parts) > 1 else min_ex

        # Target exercise count determination adhering to Section 26
        user_level = fitness_level.lower()
        if user_level == "beginner":
            target_count = min_ex
        elif user_level == "intermediate":
            target_count = min_ex if goal == "cutting" else max_ex
        else:
            target_count = max_ex

        # Bounded by split definition
        target_count = max(min_ex, min(target_count, max_ex))
        # Ensure target_count can cover target muscles if required, without exceeding max_ex
        target_count = max(target_count, min(len(target_tokens), max_ex))

        # Filter candidate pool by strict level safety
        valid_candidates: list[ExerciseRecord] = []
        for c in candidates:
            score = LEVEL_COMPATIBILITY_SCORES.get(user_level, {}).get(c.level.lower(), 0.0)
            if score >= 0:
                valid_candidates.append(c)

        selected_exercises: list[ExerciseRecord] = []
        selected_keys: set[tuple[str, int]] = set()

        # Phase A: Ensure coverage of each target muscle group
        for target_muscle in target_tokens:
            if len(selected_exercises) >= target_count:
                break

            scored: list[tuple[float, ExerciseRecord]] = []
            for c in valid_candidates:
                cand_key = (c.body_region, c.id)
                if cand_key in selected_keys:
                    continue

                muscle_score = MuscleMatcher.score_exercise_for_target(c, target_muscle)
                if muscle_score <= 0:
                    continue

                comp_level = LEVEL_COMPATIBILITY_SCORES.get(user_level, {}).get(c.level.lower(), 0.0)
                score = muscle_score + comp_level

                # Beginner equipment preference: strong machine preference (+14.0 pts)
                # with dumbbell allowed as valid secondary option
                if user_level == "beginner":
                    if c.equipment.lower() == "machine":
                        score += 14.0
                    elif c.equipment.lower() == "dumbbell":
                        if c.target_area not in [se.target_area for se in selected_exercises]:
                            score += 10.0

                # Target area rotation bonus
                score += self.compute_rotation_bonus(c, target_muscle, split_record.day_name, selected_exercises)

                # Shoulder Intelligence: check indirect front delt workload from chest pressing
                has_chest_press = any(
                    "press" in se.name_en.lower() and se.category.lower() == "chest"
                    for se in selected_exercises
                )
                if has_chest_press and c.target_area == "Front Delts":
                    if c.exercise_role == "isolation":
                        score -= 30.0  # Avoid direct front delt isolation when pressing exists
                    has_front_delt = any(se.target_area == "Front Delts" for se in selected_exercises)
                    if has_front_delt:
                        score -= 35.0  # Do not overload with multiple front delt movements

                # Compound vs Isolation preference (Accessory days prefer isolation)
                is_accessory = "accessory" in day_name or "عزل" in split_record.muscle_groups_targeted
                if is_accessory:
                    if c.exercise_role == "isolation":
                        score += 15.0
                else:
                    if c.exercise_role == "compound":
                        score += 15.0

                # Goal suitability factor
                if goal == "bulking" and c.exercise_role == "compound":
                    score += 10.0
                elif goal == "cutting" and c.equipment.lower() == "machine":
                    score += 5.0

                # Variation penalty across the week (strongly prefer unused movements)
                if cand_key in weekly_used_keys:
                    score -= 40.0

                scored.append((score, c))

            if scored:
                # Deterministic sort: score desc, then exercise id asc
                scored.sort(key=lambda item: (-item[0], item[1].id))
                chosen = scored[0][1]
                selected_exercises.append(chosen)
                selected_keys.add((chosen.body_region, chosen.id))

        # Phase B: Fill remaining slots up to target_count with best matching exercises
        if len(selected_exercises) < target_count:
            cat_counts: dict[str, int] = {}
            area_counts: dict[str, int] = {}
            for se in selected_exercises:
                cat_counts[se.category.lower()] = cat_counts.get(se.category.lower(), 0) + 1
                area_counts[se.target_area] = area_counts.get(se.target_area, 0) + 1

            # Determine desired secondary areas for this day
            day_key = next((k for k in DESIRED_SECONDARY_AREAS if k in day_name), "")
            desired_secondary = DESIRED_SECONDARY_AREAS.get(day_key, [])

            remaining_scored: list[tuple[float, ExerciseRecord]] = []
            for c in valid_candidates:
                cand_key = (c.body_region, c.id)
                if cand_key in selected_keys:
                    continue

                # Must match at least one of the day's target muscles
                max_match = max(
                    (MuscleMatcher.score_exercise_for_target(c, t) for t in target_tokens),
                    default=0.0,
                )
                if max_match <= 0:
                    continue

                comp_level = LEVEL_COMPATIBILITY_SCORES.get(user_level, {}).get(c.level.lower(), 0.0)
                score = max_match + comp_level

                # Beginner equipment preference
                if user_level == "beginner":
                    if c.equipment.lower() == "machine":
                        score += 14.0
                    elif c.equipment.lower() == "dumbbell":
                        if area_counts.get(c.target_area, 0) == 0:
                            score += 10.0

                # Find best matching target token for rotation bonus
                best_token = max(target_tokens, key=lambda t: MuscleMatcher.score_exercise_for_target(c, t))
                score += self.compute_rotation_bonus(c, best_token, split_record.day_name, selected_exercises)

                # Secondary anatomical target area coverage bonus
                if c.target_area in desired_secondary and area_counts.get(c.target_area, 0) == 0:
                    score += 40.0

                # Specific anatomical coverage completion bonuses across Upper days
                if "upper a" in day_name:
                    if c.target_area == "Mid Chest" and area_counts.get("Mid Chest", 0) == 0:
                        score += 35.0
                    elif c.target_area == "Upper Back" and area_counts.get("Upper Back", 0) == 0:
                        score += 25.0
                elif "upper b" in day_name:
                    if c.target_area == "Lower Chest" and area_counts.get("Lower Chest", 0) == 0:
                        score += 40.0
                    elif c.target_area == "Mid Chest" and area_counts.get("Mid Chest", 0) == 0:
                        score += 35.0
                    elif c.target_area == "Lateral Delts" and area_counts.get("Lateral Delts", 0) == 0:
                        score += 25.0

                # Shoulder Intelligence for Phase B:
                has_chest_press = any(
                    "press" in se.name_en.lower() and se.category.lower() == "chest"
                    for se in selected_exercises
                )
                if has_chest_press and c.target_area == "Front Delts":
                    if c.exercise_role == "isolation":
                        score -= 30.0
                    if area_counts.get("Front Delts", 0) >= 1:
                        score -= 35.0
                if c.target_area in ("Lateral Delts", "Rear Delts"):
                    score += 15.0

                # Diversity and balance penalty if category is already saturated
                c_cat = c.category.lower()
                if cat_counts.get(c_cat, 0) >= 2:
                    score -= 30.0

                # Repeated target area penalty (Section 18)
                if area_counts.get(c.target_area, 0) >= 1:
                    score -= 20.0 * area_counts[c.target_area]

                # Section 5: Upper B should avoid Upper Chest when Mid/Lower alternatives exist
                if "upper b" in day_name and c.target_area == "Upper Chest":
                    score -= 30.0

                # Section 6: Distribute Back target areas rather than repeating
                if c.category.lower() == "back" and area_counts.get(c.target_area, 0) >= 1:
                    score -= 25.0

                if cand_key in weekly_used_keys:
                    score -= 40.0

                remaining_scored.append((score, c))

            remaining_scored.sort(key=lambda item: (-item[0], item[1].id))
            for _, c in remaining_scored:
                if len(selected_exercises) >= target_count:
                    break
                selected_exercises.append(c)
                selected_keys.add((c.body_region, c.id))
                cat_counts[c.category.lower()] = cat_counts.get(c.category.lower(), 0) + 1
                area_counts[c.target_area] = area_counts.get(c.target_area, 0) + 1

        # Phase C: Order exercises (Compounds first, then Isolations)
        compounds = [e for e in selected_exercises if e.exercise_role == "compound"]
        isolations = [e for e in selected_exercises if e.exercise_role == "isolation"]
        ordered_exercises = compounds + isolations

        # Phase D: Construct WorkoutExercise objects with fallbacks and safety warnings
        workout_exercises: list[WorkoutExercise] = []
        for e in ordered_exercises:
            fallback = FallbackResolver.find_fallback(
                machine_exercise=e,
                fitness_level=fitness_level,
                database_pool=self.loader.all_exercises,
            )

            safety_warning = None
            if user_level == "beginner" and (
                e.equipment.lower() == "dumbbell" or e.exercise_role == "compound"
            ):
                safety_warning = BEGINNER_SAFETY_WARNING

            alt_id = fallback.exercise_id if fallback else None

            we = WorkoutExercise(
                exercise_id=e.id,
                exercise_name=e.name_en,
                exercise_name_ar=e.name_ar,
                category=e.category,
                equipment=e.equipment,
                primary_muscles=e.primary_muscles,
                secondary_muscles=e.secondary_muscles,
                sub_focus=e.sub_focus,
                body_region=e.body_region,
                sets=split_record.sets_per_exercise,
                reps=split_record.reps_range,
                rest_seconds=split_record.rest_seconds,
                exercise_role=e.exercise_role,
                fallback_exercise=fallback,
                beginner_safety_warning=safety_warning,
                target_area=e.target_area,
                exercise_type=e.exercise_role,
                alternative_exercise_id=alt_id,
                notes=f"{e.target_area} movement ({e.exercise_role})",
                video_url=resolve_exercise_video_url(e.name_en),
            )
            workout_exercises.append(we)

        return workout_exercises


class WorkoutValidator:
    """Validates muscle coverage and frequency consistency across the generated weekly plan."""

    MAJOR_MUSCLES = [
        "chest",
        "back",
        "shoulders",
        "biceps",
        "triceps",
        "quads",
        "hamstrings",
        "glutes",
        "calves",
    ]

    CANONICAL_TARGET_AREAS = [
        "Upper Chest",
        "Mid Chest",
        "Lower Chest",
        "Lats",
        "Mid Back",
        "Upper Back",
        "Lateral Delts",
        "Rear Delts",
        "Biceps Long Head",
        "Biceps Short Head",
        "Brachialis/Forearms",
        "Triceps Long Head",
        "Triceps Lateral/Medial",
        "Quads",
        "Hamstrings",
        "Glutes",
        "Calves",
        "Adductors",
        "Abductors",
    ]

    @classmethod
    def validate_plan(
        cls,
        days: list[WorkoutDay],
        split_records: list[SplitRecord],
    ) -> tuple[dict[str, int], list[str]]:
        """Compute weekly muscle coverage and generate diagnostic warnings if gaps exist."""
        coverage: dict[str, int] = {}
        warnings: list[str] = []

        all_target_tokens: set[str] = set()
        for r in split_records:
            all_target_tokens.update(MuscleMatcher.parse_split_targets(r.muscle_groups_targeted))

        for d in days:
            for ex in d.exercises:
                # Find matching target muscle tokens
                for t in all_target_tokens:
                    synonyms = MUSCLE_SYNONYMS.get(t, [t])
                    prim = ex.primary_muscles.lower()
                    cat = ex.category.lower()
                    if any(s in prim or s in cat for s in synonyms):
                        coverage[t] = coverage.get(t, 0) + 1

        # Check if any requested target muscle has 0 coverage
        for t in all_target_tokens:
            count = coverage.get(t, 0)
            if count == 0:
                warnings.append(
                    f"Warning: Target muscle group '{t}' requested by weekly split "
                    "could not be allocated an exercise from available dataset candidates."
                )

        return coverage, warnings

    @classmethod
    def compute_weekly_coverage(cls, days: list[WorkoutDay]) -> dict[str, list[str]]:
        """Map each day name to the unique target areas covered, while also supporting area lookups."""
        coverage: dict[str, list[str]] = {}

        # 1. Day-level mapping (Section 15 requirement: day -> list of target areas)
        for d in days:
            day_areas: list[str] = []
            for ex in d.exercises:
                area = ex.target_area if ex.target_area else ex.primary_muscles
                if area and area not in day_areas:
                    day_areas.append(area)
            coverage[d.day_name] = day_areas

        # 2. Area-level mapping for backward-compatibility with Phase 9A assertions
        for d in days:
            for ex in d.exercises:
                area = ex.target_area if ex.target_area else ex.primary_muscles
                if area:
                    if area not in coverage:
                        coverage[area] = []
                    if ex.exercise_name not in coverage[area]:
                        coverage[area].append(ex.exercise_name)

        return coverage

    @classmethod
    def compute_target_area_coverage(cls, days: list[WorkoutDay]) -> dict[str, list[str]]:
        """Map each biomechanical target area to the list of unique exercises covering it."""
        target_coverage: dict[str, list[str]] = {}
        for d in days:
            for ex in d.exercises:
                area = ex.target_area if ex.target_area else ex.primary_muscles
                if area not in target_coverage:
                    target_coverage[area] = []
                if ex.exercise_name not in target_coverage[area]:
                    target_coverage[area].append(ex.exercise_name)
        return target_coverage

    @classmethod
    def compute_diversity_score(cls, days: list[WorkoutDay]) -> float:
        """Calculate the exercise diversity ratio across the full training week."""
        all_names = [ex.exercise_name for d in days for ex in d.exercises]
        if not all_names:
            return 1.0
        return round(len(set(all_names)) / len(all_names), 3)

    @classmethod
    def compute_target_area_diversity_score(cls, days: list[WorkoutDay]) -> float:
        """Calculate the target area diversity ratio (unique target areas / total exercises)."""
        all_areas = [ex.target_area for d in days for ex in d.exercises if ex.target_area]
        total_ex = sum(len(d.exercises) for d in days)
        if not total_ex or not all_areas:
            return 1.0
        return round(len(set(all_areas)) / total_ex, 3)

    @classmethod
    def compute_weekly_target_area_count(cls, days: list[WorkoutDay]) -> int:
        """Count distinct anatomical target areas trained across the week."""
        all_areas = {ex.target_area for d in days for ex in d.exercises if ex.target_area}
        return len(all_areas)

    @classmethod
    def compute_repeated_target_area_count(cls, days: list[WorkoutDay]) -> int:
        """Count target areas programmed in more than one session."""
        area_counts: dict[str, int] = {}
        for d in days:
            session_areas = {ex.target_area for ex in d.exercises if ex.target_area}
            for area in session_areas:
                area_counts[area] = area_counts.get(area, 0) + 1
        return sum(1 for count in area_counts.values() if count > 1)

    @classmethod
    def compute_target_area_coverage_score(
        cls, days: list[WorkoutDay], split_records: list[SplitRecord]
    ) -> float:
        """Compute coverage completeness of canonical target areas relevant to the split."""
        all_target_tokens: set[str] = set()
        for r in split_records:
            all_target_tokens.update(MuscleMatcher.parse_split_targets(r.muscle_groups_targeted))

        # Expected canonical target areas for these tokens
        expected_areas: set[str] = set()
        for token in all_target_tokens:
            for canonical in cls.CANONICAL_TARGET_AREAS:
                synonyms = MUSCLE_SYNONYMS.get(token, [token])
                if any(s in canonical.lower() for s in synonyms):
                    expected_areas.add(canonical)

        if not expected_areas:
            return 1.0

        covered_areas = {ex.target_area for d in days for ex in d.exercises if ex.target_area}
        covered_expected = expected_areas.intersection(covered_areas)
        return round(len(covered_expected) / len(expected_areas), 3)

    @classmethod
    def compute_muscle_group_balance_score(cls, days: list[WorkoutDay]) -> float:
        """Calculate push / pull / leg volume distribution balance score (0.0 to 1.0)."""
        counts = {"push": 0, "pull": 0, "legs": 0}
        for d in days:
            for ex in d.exercises:
                cat = ex.category.lower()
                area = ex.target_area
                if area in PUSH_TARGET_AREAS or cat in ("chest", "shoulders", "triceps"):
                    counts["push"] += 1
                elif area in PULL_TARGET_AREAS or cat in ("back", "biceps", "forearms"):
                    counts["pull"] += 1
                elif area in LEGS_TARGET_AREAS or cat in ("quads", "hamstrings", "glutes", "calves", "adductors", "abductors"):
                    counts["legs"] += 1

        active = [c for c in counts.values() if c > 0]
        if not active or len(active) <= 1:
            return 1.0
        avg = sum(active) / len(active)
        max_dev = max(abs(c - avg) for c in active)
        balance = 1.0 - (max_dev / (avg * len(active)))
        return round(max(0.0, min(balance, 1.0)), 3)


class WorkoutEngine:
    """Main facade for the Adaptive Workout Recommendation Engine."""

    def __init__(
        self,
        split_dataset_path: Optional[str | Path] = None,
        upper_dataset_path: Optional[str | Path] = None,
        lower_dataset_path: Optional[str | Path] = None,
        warmup_dataset_path: Optional[str | Path] = None,
    ) -> None:
        self.split_loader = SplitDataLoader(split_dataset_path)
        self.exercise_loader = ExerciseDataLoader(upper_dataset_path, lower_dataset_path)
        self.warmup_loader = WarmupDataLoader(warmup_dataset_path)

        self.exercise_selector = ExerciseSelector(self.exercise_loader)
        self.warmup_selector = WarmupSelector(self.warmup_loader)

    def generate_workout_plan(
        self,
        assessment: AssessmentResult,
        user_input: Optional[UserAssessmentInput] = None,
        fitness_level: Optional[str] = None,
        training_days: Optional[int] = None,
        goal: Optional[str] = None,
        workout_structure: str = "standard",
    ) -> WorkoutPlan:
        """Create a complete personalized weekly workout plan based on user assessment.

        Args:
            assessment: Calculated biometric profile from Phase 1 AssessmentResult.
            user_input: Optional original UserAssessmentInput instance for direct field access.
            fitness_level: Optional override for fitness level ('beginner', 'intermediate', 'advanced').
            training_days: Optional override for weekly training days (2, 3, 4, 5).
            goal: Optional override for fitness goal ('bulking', 'maintenance', 'cutting').
            workout_structure: Structure mode: 'standard' (6-7 exercises) or 'anchored_7_8' (7-8 exercises with anchors).

        Returns:
            WorkoutPlan containing structured daily sessions, warm-ups, exercises, and fallbacks.
        """
        # Resolve parameters from AssessmentResult or optional overrides
        resolved_level = (
            fitness_level
            or getattr(assessment, "fitness_level", None)
            or (user_input.fitness_level if user_input else "intermediate")
        ).lower()

        resolved_days = (
            training_days
            or getattr(assessment, "training_days", None)
            or (user_input.training_days if user_input else 3)
        )

        resolved_goal = (goal or assessment.goal).lower()

        if resolved_level not in ("beginner", "intermediate", "advanced"):
            raise WorkoutEngineError(
                f"Unsupported fitness level '{resolved_level}'. Must be 'beginner', 'intermediate', or 'advanced'."
            )
        if resolved_days not in (2, 3, 4, 5):
            raise WorkoutEngineError(
                f"Unsupported training days {resolved_days}. Must be between 2 and 5."
            )
        if resolved_goal not in ("bulking", "maintenance", "cutting"):
            raise WorkoutEngineError(
                f"Unsupported fitness goal '{resolved_goal}'. Must be 'bulking', 'maintenance', or 'cutting'."
            )

        # 1. Authoritative Split Selection
        split_records = self.split_loader.get_splits(
            days_per_week=resolved_days, level=resolved_level.capitalize()
        )

        workout_days: list[WorkoutDay] = []
        weekly_used_exercise_keys: set[tuple[str, int]] = set()
        anchored_state: dict[str, Any] = {}

        for s_record in split_records:
            # 2. Exercise Selection for the day
            session_exercises = self.exercise_selector.select_day_exercises(
                split_record=s_record,
                fitness_level=resolved_level,
                goal=resolved_goal,
                weekly_used_keys=weekly_used_exercise_keys,
                workout_structure=workout_structure,
                anchored_state=anchored_state,
            )

            # Record used exercises to promote weekly diversity
            for we in session_exercises:
                weekly_used_exercise_keys.add((we.body_region, we.exercise_id))

            # 3. Warm-up Routine Selection
            target_tokens = MuscleMatcher.parse_split_targets(s_record.muscle_groups_targeted)
            first_ex_record = (
                self.exercise_loader.get_by_id(session_exercises[0].exercise_id, session_exercises[0].body_region)
                if session_exercises
                else None
            )

            session_region = "Upper" if "upper" in s_record.day_name.lower() or "push" in s_record.day_name.lower() or "pull" in s_record.day_name.lower() else (
                "Lower" if "lower" in s_record.day_name.lower() or "leg" in s_record.day_name.lower() else "Full Body"
            )

            warmup_routine = self.warmup_selector.build_warmup_routine(
                session_region=session_region,
                target_tokens=target_tokens,
                first_exercise=first_ex_record,
            )

            # 4. Construct WorkoutDay
            w_day = WorkoutDay(
                day_number=s_record.day_number,
                day_name=s_record.day_name,
                split_type=s_record.split_type,
                target_muscles=[t.replace("_", " ").title() for t in target_tokens],
                warmup=warmup_routine,
                exercises=session_exercises,
            )
            workout_days.append(w_day)

        # 5. Validation Pass and Multi-Dimensional Metrics Computation
        muscle_coverage, validation_warnings = WorkoutValidator.validate_plan(
            days=workout_days, split_records=split_records
        )
        weekly_coverage = WorkoutValidator.compute_weekly_coverage(workout_days)
        target_area_coverage = WorkoutValidator.compute_target_area_coverage(workout_days)
        diversity_score = WorkoutValidator.compute_diversity_score(workout_days)
        target_area_diversity_score = WorkoutValidator.compute_target_area_diversity_score(workout_days)
        weekly_target_area_count = WorkoutValidator.compute_weekly_target_area_count(workout_days)
        repeated_target_area_count = WorkoutValidator.compute_repeated_target_area_count(workout_days)
        target_area_coverage_score = WorkoutValidator.compute_target_area_coverage_score(workout_days, split_records)
        muscle_group_balance_score = WorkoutValidator.compute_muscle_group_balance_score(workout_days)

        all_warnings: list[str] = []
        if resolved_level == "beginner":
            all_warnings.append(BEGINNER_PLAN_ADVISORY)
        all_warnings.append(MEDICAL_DISCLAIMER)
        all_warnings.extend(validation_warnings)

        return WorkoutPlan(
            training_days=resolved_days,
            fitness_level=resolved_level,  # type: ignore[arg-type]
            goal=resolved_goal,  # type: ignore[arg-type]
            split_type=split_records[0].split_type,
            days=workout_days,
            muscle_coverage=muscle_coverage,
            weekly_coverage=weekly_coverage,
            target_area_coverage=target_area_coverage,
            diversity_score=diversity_score,
            target_area_diversity_score=target_area_diversity_score,
            target_area_coverage_score=target_area_coverage_score,
            weekly_target_area_count=weekly_target_area_count,
            repeated_target_area_count=repeated_target_area_count,
            muscle_group_balance_score=muscle_group_balance_score,
            weekly_frequency_per_muscle=split_records[0].weekly_frequency_per_muscle,
            workout_structure=workout_structure,
            warnings=all_warnings,
        )
