"""Isolated Home Workout Recommendation Engine.

Generates personalized 2-to-6 day home workout plans strictly from the dedicated
Home Exercise & Split datasets without mixing any Gym exercises into Home routines.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple

from app.recommendation.exceptions import (
    WorkoutDatasetLoadError,
    WorkoutDatasetValidationError,
    WorkoutSplitNotFoundError,
)
from app.recommendation.schemas import (
    AdaptedWorkoutPlan,
    AssessmentResult,
    UserPreferenceProfile,
    WarmupExercise,
    WorkoutDay,
    WorkoutExercise,
    WorkoutPlan,
)
from app.recommendation.workout_engine import BEGINNER_PLAN_ADVISORY, MEDICAL_DISCLAIMER
from app.services.exercise_videos import resolve_exercise_video_url

DEFAULT_HOME_EXERCISES_REL_PATH = Path("exercice_data") / "home_exercises_database.csv"
DEFAULT_HOME_SPLITS_REL_PATH = Path("exercice_data") / "home_training_splits_dataset.csv"

HOME_BEGINNER_WARNING = (
    "Home Beginner Advisory: Focus on clean form, controlled tempo, and steady breathing. "
    "Use bodyweight or light household resistance before increasing repetitions."
)

HOME_PLAN_DISCLAIMER = (
    "Home Training Mode: All exercises and weekly splits are isolated strictly to the "
    "Home Workout catalog (no gym machines or barbells)."
)

# Home sibling replacement pairs grouped by target muscle (strictly isolated to Home pool)
HOME_SIBLING_PAIR_MAP: dict[str, str] = {
    "Bicep Curl": "Hammer Curl",
    "Hammer Curl": "Bicep Curl",
    "Squat": "Wall Sit",
    "Wall Sit": "Squat",
    "Lunge": "Glute Bridge",
    "Glute Bridge": "Lunge",
    "Push-up": "Chest Fly",
    "Chest Fly": "Push-up",
    "Superman": "Bent-Over Row",
    "Bent-Over Row": "Superman",
    "Shoulder Press": "Lateral Raise",
    "Lateral Raise": "Shoulder Press",
    "Dips": "Overhead Tricep",
    "Overhead Tricep": "Dips",
    "Plank": "Leg Raise",
    "Leg Raise": "Plank",
}

ISOMETRIC_HOME_EXERCISES = {"Plank", "Wall Sit"}


def _resolve_dataset_path(rel_path: Path, explicit_path: Optional[str | Path] = None) -> Path:
    """Resolve a dataset file path from explicit path, cwd, or repo root."""
    if explicit_path:
        p = Path(explicit_path)
        if p.is_file():
            return p
        raise WorkoutDatasetLoadError(f"Home dataset file not found: {explicit_path}")

    cwd_path = Path.cwd() / rel_path
    if cwd_path.is_file():
        return cwd_path

    repo_path = Path(__file__).resolve().parent.parent.parent / rel_path
    if repo_path.is_file():
        return repo_path

    raise WorkoutDatasetLoadError(f"Could not locate Home dataset at {rel_path}.")


@dataclass(frozen=True)
class HomeExerciseRecord:
    """Authoritative Home exercise entry loaded from home_exercises_database.csv."""

    id: int
    name_en: str
    name_ar: str
    category: str
    sub_focus: str
    muscle_ar: str
    body_region: Literal["upper", "lower"]
    equipment: str
    exercise_role: Literal["compound", "isolation"]
    primary_muscles: str
    secondary_muscles: str
    level: str
    source_org: str
    importance_focus: str
    video_url: str = ""


@dataclass(frozen=True)
class HomeSplitRecord:
    """Authoritative Home split day template loaded from home_training_splits_dataset.csv."""

    id: int
    days_per_week: int
    day_number: int
    day_name: str
    split_type: str
    muscle_groups_targeted: list[str]
    exercises: list[str]


class HomeExerciseDataLoader:
    """Loads and indexes the 16 authoritative Home exercises."""

    REQUIRED_COLUMNS = [
        "id",
        "name_en",
        "name_ar",
        "category",
        "sub_focus",
        "muscle_ar",
        "body_region",
        "equipment",
        "exercise_role",
        "primary_muscles",
    ]

    def __init__(self, csv_path: Optional[str | Path] = None) -> None:
        self.csv_path = _resolve_dataset_path(DEFAULT_HOME_EXERCISES_REL_PATH, csv_path)
        self.exercises: list[HomeExerciseRecord] = self._load()
        self.by_id: dict[int, HomeExerciseRecord] = {ex.id: ex for ex in self.exercises}
        self.by_name: dict[str, HomeExerciseRecord] = {
            ex.name_en.strip().lower(): ex for ex in self.exercises
        }

    def _load(self) -> list[HomeExerciseRecord]:
        records: list[HomeExerciseRecord] = []
        with open(self.csv_path, mode="r", encoding="utf-8-sig", errors="replace") as f:
            reader = csv.DictReader(f)
            headers = [h.strip() for h in (reader.fieldnames or [])]
            missing = [col for col in self.REQUIRED_COLUMNS if col not in headers]
            if missing:
                raise WorkoutDatasetValidationError(
                    f"Home exercises CSV missing columns: {missing}"
                )

            for row in reader:
                region = row["body_region"].strip().lower()
                role = row["exercise_role"].strip().lower()
                records.append(
                    HomeExerciseRecord(
                        id=int(row["id"].strip()),
                        name_en=row["name_en"].strip(),
                        name_ar=row["name_ar"].strip(),
                        category=row["category"].strip(),
                        sub_focus=row["sub_focus"].strip(),
                        muscle_ar=row["muscle_ar"].strip(),
                        body_region="lower" if region == "lower" else "upper",
                        equipment=row["equipment"].strip(),
                        exercise_role="compound" if role == "compound" else "isolation",
                        primary_muscles=row["primary_muscles"].strip(),
                        secondary_muscles=row.get("secondary_muscles", "").strip(),
                        level=row.get("level", "All Levels").strip(),
                        source_org=row.get("source_org", "ACE / NASM").strip(),
                        importance_focus=row.get("importance_focus", "").strip(),
                        video_url=(row.get("video_url") or "").strip(),
                    )
                )
        return records

    def get_by_id(self, exercise_id: int) -> Optional[HomeExerciseRecord]:
        return self.by_id.get(int(exercise_id))

    def get_by_name(self, name_en: str) -> Optional[HomeExerciseRecord]:
        return self.by_name.get(name_en.strip().lower())


class HomeSplitDataLoader:
    """Loads Home weekly training splits (2 to 6 days per week)."""

    REQUIRED_COLUMNS = [
        "id",
        "days_per_week",
        "day_number",
        "day_name",
        "split_type",
        "muscle_groups_targeted",
        "exercises",
    ]

    def __init__(self, csv_path: Optional[str | Path] = None) -> None:
        self.csv_path = _resolve_dataset_path(DEFAULT_HOME_SPLITS_REL_PATH, csv_path)
        self.splits: list[HomeSplitRecord] = self._load()

    def _load(self) -> list[HomeSplitRecord]:
        records: list[HomeSplitRecord] = []
        with open(self.csv_path, mode="r", encoding="utf-8-sig", errors="replace") as f:
            reader = csv.DictReader(f)
            headers = [h.strip() for h in (reader.fieldnames or [])]
            missing = [col for col in self.REQUIRED_COLUMNS if col not in headers]
            if missing:
                raise WorkoutDatasetValidationError(
                    f"Home splits CSV missing columns: {missing}"
                )

            for row in reader:
                muscles = [
                    m.strip()
                    for m in row["muscle_groups_targeted"].split(",")
                    if m.strip()
                ]
                exercises = [
                    e.strip() for e in row["exercises"].split(",") if e.strip()
                ]
                records.append(
                    HomeSplitRecord(
                        id=int(row["id"].strip()),
                        days_per_week=int(row["days_per_week"].strip()),
                        day_number=int(row["day_number"].strip()),
                        day_name=row["day_name"].strip(),
                        split_type=row["split_type"].strip(),
                        muscle_groups_targeted=muscles,
                        exercises=exercises,
                    )
                )
        return records

    def get_split_days(self, days_per_week: int) -> list[HomeSplitRecord]:
        days = [s for s in self.splits if s.days_per_week == days_per_week]
        if not days:
            raise WorkoutSplitNotFoundError(
                f"Home workout split not found for {days_per_week} days/week. Supported: 2 to 6 days."
            )
        days.sort(key=lambda s: s.day_number)
        return days


def _build_home_warmup(day_exercises: list[WorkoutExercise]) -> list[WarmupExercise]:
    """Generate a bodyweight, home-only warm-up tailored to the day's body regions."""
    regions = {ex.body_region for ex in day_exercises}
    warmups: list[WarmupExercise] = [
        WarmupExercise(
            id=9001,
            name="Marching in Place / Jumping Jacks",
            name_ar="تسخين منزلي عام (مشي سريع في المكان / جمبنج جاكس)",
            body_region="Upper & Lower (General)",
            phase="General Warm-up",
            target_area="Full Body / Cardiovascular System",
            sets_reps_duration="3-5 دقائق شدة خفيفة",
            level="All Levels",
            importance_focus="يرفع حرارة الجسم ومعدل ضربات القلب تدريجياً في المنزل بدون أي أجهزة.",
        )
    ]

    if "upper" in regions:
        warmups.append(
            WarmupExercise(
                id=9002,
                name="Arm Circles & Scapular Push-Ups",
                name_ar="دوائر بالذراع + بوش أب للوح الكتف",
                body_region="Upper Body",
                phase="Mobility",
                target_area="Shoulders & Upper Back",
                sets_reps_duration="10-15 تكرار لكل حركة",
                level="All Levels",
                importance_focus="يهيئ مفصل الكتف ولوحي الكتف لحركات الضغط والسحب المنزلية.",
            )
        )

    if "lower" in regions:
        warmups.append(
            WarmupExercise(
                id=9003,
                name="Bodyweight Hip Circles & Glute Activation",
                name_ar="دوائر بالورك + سكوات خفيف بوزن الجسم",
                body_region="Lower Body",
                phase="Mobility",
                target_area="Hips, Quads & Glutes",
                sets_reps_duration="10-15 تكرار",
                level="All Levels",
                importance_focus="يحسن مدى حركة الورك والركبة ويفعّل المؤخرة قبل السكوات واللانج.",
            )
        )

    first_compound = next((ex for ex in day_exercises if ex.exercise_role == "compound"), None)
    if first_compound:
        warmups.append(
            WarmupExercise(
                id=9004,
                name=f"Specific Warm-up: {first_compound.exercise_name}",
                name_ar=f"سيت تسخين نوعي: {first_compound.exercise_name_ar}",
                body_region=first_compound.body_region,
                phase="Specific Warm-up",
                target_area=first_compound.sub_focus or first_compound.category,
                sets_reps_duration="1-2 مجموعة × 8-10 تكرارات برتم بطيء بدون إجهاد",
                level="All Levels",
                importance_focus="تهيئة الأعصاب والمفاصل لمسار التمرين الأساسي الأول في الجلسة المنزلية.",
            )
        )

    return warmups


def _get_prescription(
    exercise_name: str, fitness_level: Literal["beginner", "intermediate", "advanced"]
) -> Tuple[str, str, str, str]:
    """Return (sets, reps, rest_seconds, extra_note) tailored to exercise type and level."""
    is_iso = exercise_name in ISOMETRIC_HOME_EXERCISES
    if fitness_level == "beginner":
        if is_iso:
            return "2-3", "20-30", "60", "Isometric Hold: 20-30 seconds per set"
        return "2-3", "10-15", "60-90", ""
    if fitness_level == "intermediate":
        if is_iso:
            return "3-4", "30-45", "60", "Isometric Hold: 30-45 seconds per set"
        return "3-4", "10-15", "60-90", ""
    # advanced
    if is_iso:
        return "4", "45-60", "45-60", "Isometric Hold: 45-60 seconds per set"
    return "4", "12-18", "45-75", ""


class HomeWorkoutEngine:
    """Dedicated workout recommendation engine strictly isolated to Home workouts."""

    def __init__(
        self,
        exercise_loader: Optional[HomeExerciseDataLoader] = None,
        split_loader: Optional[HomeSplitDataLoader] = None,
    ) -> None:
        self.exercise_loader = exercise_loader or HomeExerciseDataLoader()
        self.split_loader = split_loader or HomeSplitDataLoader()

    def _to_workout_exercise(
        self,
        rec: HomeExerciseRecord,
        fitness_level: Literal["beginner", "intermediate", "advanced"],
    ) -> WorkoutExercise:
        sets_str, reps_str, rest_str, hold_note = _get_prescription(rec.name_en, fitness_level)
        notes = f"{hold_note}. {rec.importance_focus}".strip(". ") if hold_note else rec.importance_focus
        safety_warning = HOME_BEGINNER_WARNING if fitness_level == "beginner" else None

        return WorkoutExercise(
            exercise_id=rec.id,
            exercise_name=rec.name_en,
            exercise_name_ar=rec.name_ar,
            category=rec.category,
            equipment=rec.equipment,
            primary_muscles=rec.primary_muscles,
            secondary_muscles=rec.secondary_muscles,
            sub_focus=rec.sub_focus,
            body_region=rec.body_region,
            sets=sets_str,
            reps=reps_str,
            rest_seconds=rest_str,
            exercise_role=rec.exercise_role,
            fallback_exercise=None,
            beginner_safety_warning=safety_warning,
            target_area=f"{rec.sub_focus} ({rec.muscle_ar})",
            exercise_type="Home Resistance / Bodyweight",
            notes=notes,
            video_url=resolve_exercise_video_url(rec.name_en),
        )

    def _compute_metrics(self, days: list[WorkoutDay]) -> Dict[str, object]:
        muscle_coverage: dict[str, int] = {}
        weekly_coverage: dict[str, list[str]] = {}
        target_area_coverage: dict[str, list[str]] = {}
        all_names: list[str] = []
        total_area_slots = 0

        for day in days:
            day_areas: list[str] = []
            for ex in day.exercises:
                all_names.append(ex.exercise_name)
                muscle_coverage[ex.category] = muscle_coverage.get(ex.category, 0) + 1
                area = ex.sub_focus or ex.category
                day_areas.append(area)
                total_area_slots += 1
                target_area_coverage.setdefault(area, [])
                if ex.exercise_name not in target_area_coverage[area]:
                    target_area_coverage[area].append(ex.exercise_name)
            weekly_coverage[day.day_name] = day_areas

        unique_exercises = len(set(all_names))
        diversity_score = round(unique_exercises / max(1, len(all_names)), 3)
        unique_areas = len(target_area_coverage)
        target_area_cov_score = round(min(1.0, unique_areas / 8.0), 3)
        area_div_score = round(unique_areas / max(1, total_area_slots), 3)
        repeated_areas = max(0, total_area_slots - unique_areas)

        return {
            "muscle_coverage": muscle_coverage,
            "weekly_coverage": weekly_coverage,
            "target_area_coverage": target_area_coverage,
            "diversity_score": diversity_score,
            "target_area_coverage_score": target_area_cov_score,
            "weekly_target_area_count": unique_areas,
            "repeated_target_area_count": repeated_areas,
            "muscle_group_balance_score": 1.0,
            "target_area_diversity_score": area_div_score,
        }

    def generate_workout_plan(
        self,
        assessment: AssessmentResult,
        fitness_level: Optional[Literal["beginner", "intermediate", "advanced"]] = None,
        training_days: Optional[int] = None,
        goal: Optional[Literal["bulking", "maintenance", "cutting"]] = None,
        workout_structure: str = "home",
    ) -> WorkoutPlan:
        """Generate a complete Home WorkoutPlan strictly from Home datasets."""
        resolved_level: Literal["beginner", "intermediate", "advanced"] = (
            fitness_level or assessment.fitness_level or "beginner"
        )
        resolved_days = training_days or assessment.training_days or 4
        resolved_goal: Literal["bulking", "maintenance", "cutting"] = goal or assessment.goal

        split_days = self.split_loader.get_split_days(resolved_days)
        workout_days: list[WorkoutDay] = []

        for split_rec in split_days:
            day_exercises: list[WorkoutExercise] = []
            for ex_name in split_rec.exercises:
                ex_rec = self.exercise_loader.get_by_name(ex_name)
                if ex_rec is None:
                    raise WorkoutDatasetValidationError(
                        f"Home exercise '{ex_name}' listed in split is missing from home_exercises_database.csv"
                    )
                day_exercises.append(self._to_workout_exercise(ex_rec, resolved_level))

            warmup = _build_home_warmup(day_exercises)
            workout_days.append(
                WorkoutDay(
                    day_number=split_rec.day_number,
                    day_name=split_rec.day_name,
                    split_type=split_rec.split_type,
                    target_muscles=split_rec.muscle_groups_targeted,
                    warmup=warmup,
                    exercises=day_exercises,
                )
            )

        metrics = self._compute_metrics(workout_days)
        warnings: list[str] = [HOME_PLAN_DISCLAIMER, MEDICAL_DISCLAIMER]
        if resolved_level == "beginner":
            warnings.insert(0, BEGINNER_PLAN_ADVISORY)

        freq_label = "2x/week" if resolved_days in (2, 6) else "1-2x/week"

        return WorkoutPlan(
            training_days=resolved_days,
            fitness_level=resolved_level,
            goal=resolved_goal,
            split_type=split_days[0].split_type,
            days=workout_days,
            muscle_coverage=metrics["muscle_coverage"],  # type: ignore[arg-type]
            weekly_frequency_per_muscle=freq_label,
            warnings=warnings,
            weekly_coverage=metrics["weekly_coverage"],  # type: ignore[arg-type]
            target_area_coverage=metrics["target_area_coverage"],  # type: ignore[arg-type]
            diversity_score=metrics["diversity_score"],  # type: ignore[arg-type]
            target_area_coverage_score=metrics["target_area_coverage_score"],  # type: ignore[arg-type]
            weekly_target_area_count=metrics["weekly_target_area_count"],  # type: ignore[arg-type]
            repeated_target_area_count=metrics["repeated_target_area_count"],  # type: ignore[arg-type]
            muscle_group_balance_score=metrics["muscle_group_balance_score"],  # type: ignore[arg-type]
            target_area_diversity_score=metrics["target_area_diversity_score"],  # type: ignore[arg-type]
            workout_structure="home_balanced",
            training_location="home",
        )

    def adapt_home_plan(
        self,
        current_plan: WorkoutPlan,
        user_profile: UserPreferenceProfile,
    ) -> AdaptedWorkoutPlan:
        """Apply pain-based safety substitutions strictly within the Home exercise catalog."""
        substitutions_made: list[dict[str, str]] = []
        adaptive_notes: list[str] = []
        adapted_days: list[WorkoutDay] = []

        for day in current_plan.days:
            new_exercises: list[WorkoutExercise] = []
            for ex in day.exercises:
                ex_key = f"{ex.body_region.strip().lower()}:{int(ex.exercise_id)}"
                pref_state = user_profile.exercise_preferences.get(ex_key)

                if pref_state and pref_state.safety_status == "BLOCKED":
                    sibling_name = HOME_SIBLING_PAIR_MAP.get(ex.exercise_name)
                    sibling_rec = (
                        self.exercise_loader.get_by_name(sibling_name) if sibling_name else None
                    )
                    if sibling_rec is not None:
                        rep_ex = self._to_workout_exercise(sibling_rec, current_plan.fitness_level)
                        new_exercises.append(rep_ex)
                        substitutions_made.append(
                            {
                                "day": day.day_name,
                                "original_exercise": ex.exercise_name,
                                "replacement_exercise": rep_ex.exercise_name,
                                "reason": "Home safety block substitution (Home catalog only)",
                            }
                        )
                        continue
                new_exercises.append(ex)

            adapted_days.append(
                WorkoutDay(
                    day_number=day.day_number,
                    day_name=day.day_name,
                    split_type=day.split_type,
                    target_muscles=day.target_muscles,
                    warmup=day.warmup,
                    exercises=new_exercises,
                )
            )

        updated_warnings = list(current_plan.warnings)
        if substitutions_made:
            adaptive_notes.append(
                f"Applied {len(substitutions_made)} Home-only safety substitution(s)."
            )
            updated_warnings.append(
                f"Home Plan Adapted: {len(substitutions_made)} exercise(s) substituted within Home catalog."
            )

        metrics = self._compute_metrics(adapted_days)
        return AdaptedWorkoutPlan(
            training_days=current_plan.training_days,
            fitness_level=current_plan.fitness_level,
            goal=current_plan.goal,
            split_type=current_plan.split_type,
            days=adapted_days,
            muscle_coverage=metrics["muscle_coverage"],  # type: ignore[arg-type]
            weekly_frequency_per_muscle=current_plan.weekly_frequency_per_muscle,
            warnings=updated_warnings,
            weekly_coverage=metrics["weekly_coverage"],  # type: ignore[arg-type]
            target_area_coverage=metrics["target_area_coverage"],  # type: ignore[arg-type]
            diversity_score=metrics["diversity_score"],  # type: ignore[arg-type]
            target_area_coverage_score=metrics["target_area_coverage_score"],  # type: ignore[arg-type]
            weekly_target_area_count=metrics["weekly_target_area_count"],  # type: ignore[arg-type]
            repeated_target_area_count=metrics["repeated_target_area_count"],  # type: ignore[arg-type]
            muscle_group_balance_score=metrics["muscle_group_balance_score"],  # type: ignore[arg-type]
            target_area_diversity_score=metrics["target_area_diversity_score"],  # type: ignore[arg-type]
            workout_structure=current_plan.workout_structure,
            training_location="home",
            substitutions_made=substitutions_made,
            adaptive_notes=adaptive_notes,
        )
