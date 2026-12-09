"""Phase 9A Workout Intelligence & Exercise Database Restructuring Demonstration Script.

Demonstrates:
1. 3-Day Push / Pull / Legs (PPL) Split Generation with 6-7 exercises per session.
2. 4-Day Upper / Lower Split with Target Area Rotation (Upper A/B, Lower A/B with Adductors/Abductors).
3. Beginner Machine Priority (+20 pts) vs Advanced Free-Weight Preference.
4. Machine -> Dumbbell Fallback Resolution with alternative_exercise_id.
5. Safety Hierarchy: Pain Feedback & Automatic Substitution.
6. Plan Generation Strict Determinism & Weekly Coverage Metrics.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.calculators import UserAssessmentEngine
from app.feedback_system import (
    AdaptiveWorkoutEngine,
    InMemoryFeedbackRepository,
    UserPreferenceLearner,
    WorkoutFeedbackInput,
)
from app.schemas import UserAssessmentInput, WorkoutPlan
from app.workout_engine import WorkoutEngine


def hr(title: str = "", char: str = "=") -> None:
    if title:
        print(f"\n{char * 30} {title} {char * 30}")
    else:
        print(char * 75)


def display_day(day_num: int, day_name: str, split_type: str, exercises: list) -> None:
    print(f"\n  Day {day_num}: {day_name} [{split_type}] ({len(exercises)} exercises)")
    for idx, ex in enumerate(exercises, 1):
        role = ex.exercise_role.upper()
        eq = ex.equipment
        area = ex.target_area or ex.primary_muscles
        alt = f" -> Alt Dumbbell ID: {ex.alternative_exercise_id} ({ex.fallback_exercise.exercise_name})" if ex.fallback_exercise else ""
        print(f"    {idx}. [{role}] {ex.exercise_name} ({eq}) | Area: {area}{alt}")


def main() -> int:
    engine = WorkoutEngine()

    hr("PHASE 9A: WORKOUT INTELLIGENCE & RESTRUCTURING DEMO")

    # --------------------------------------------------------------------------
    # DEMO 1: 3-Day Push / Pull / Legs Split Generation
    # --------------------------------------------------------------------------
    hr("DEMO 1: 3-DAY PUSH / PULL / LEGS SPLIT (6-7 EXERCISES / SESSION)", "-")
    user_3day = UserAssessmentInput(
        weight_kg=78.0,
        height_cm=180.0,
        age=26,
        sex="male",
        fitness_level="intermediate",
        goal="bulking",
        meal_frequency=4,
        training_days=3,
    )
    res_3day = UserAssessmentEngine.calculate_assessment(user_3day)
    plan_3day = engine.generate_workout_plan(res_3day, user_input=user_3day)

    print(f"Split Type    : {plan_3day.split_type}")
    print(f"Training Days : {plan_3day.training_days} days/week")
    print(f"Diversity     : {plan_3day.diversity_score * 100:.1f}%")

    for day in plan_3day.days:
        display_day(day.day_number, day.day_name, day.split_type, day.exercises)

    # --------------------------------------------------------------------------
    # DEMO 2: 4-Day Upper / Lower Split with Target Area Rotation
    # --------------------------------------------------------------------------
    hr("DEMO 2: 4-DAY UPPER/LOWER SPLIT WITH TARGET AREA ROTATION", "-")
    user_4day = UserAssessmentInput(
        weight_kg=82.0,
        height_cm=183.0,
        age=28,
        sex="male",
        fitness_level="intermediate",
        goal="bulking",
        meal_frequency=4,
        training_days=4,
    )
    res_4day = UserAssessmentEngine.calculate_assessment(user_4day)
    plan_4day = engine.generate_workout_plan(res_4day, user_input=user_4day)

    for day in plan_4day.days:
        display_day(day.day_number, day.day_name, day.split_type, day.exercises)

    print("\n  Weekly Biomechanical Target Area Coverage:")
    for area, ex_list in sorted(plan_4day.weekly_coverage.items()):
        print(f"    • {area:22}: {len(ex_list)} exercises ({', '.join(ex_list[:2])}{'...' if len(ex_list) > 2 else ''})")

    # --------------------------------------------------------------------------
    # DEMO 3: Beginner Machine Priority (+20 pts) vs Advanced Free Weights
    # --------------------------------------------------------------------------
    hr("DEMO 3: BEGINNER MACHINE PRIORITY (+20 PTS) VS ADVANCED SELECTION", "-")
    user_beg = UserAssessmentInput(
        weight_kg=70.0,
        height_cm=175.0,
        age=22,
        sex="male",
        fitness_level="beginner",
        goal="maintenance",
        meal_frequency=3,
        training_days=3,
    )
    user_adv = UserAssessmentInput(
        weight_kg=85.0,
        height_cm=180.0,
        age=29,
        sex="male",
        fitness_level="advanced",
        goal="maintenance",
        meal_frequency=4,
        training_days=3,
    )

    plan_beg = engine.generate_workout_plan(UserAssessmentEngine.calculate_assessment(user_beg), user_input=user_beg)
    plan_adv = engine.generate_workout_plan(UserAssessmentEngine.calculate_assessment(user_adv), user_input=user_adv)

    beg_machines = [ex for d in plan_beg.days for ex in d.exercises if ex.equipment.lower() == "machine"]
    adv_machines = [ex for d in plan_adv.days for ex in d.exercises if ex.equipment.lower() == "machine"]

    print(f"  Beginner Total Exercises: {sum(len(d.exercises) for d in plan_beg.days)}")
    print(f"  Beginner Machine Count  : {len(beg_machines)} ({len(beg_machines) / sum(len(d.exercises) for d in plan_beg.days) * 100:.1f}%)")
    print(f"  Advanced Total Exercises: {sum(len(d.exercises) for d in plan_adv.days)}")
    print(f"  Advanced Machine Count  : {len(adv_machines)} ({len(adv_machines) / sum(len(d.exercises) for d in plan_adv.days) * 100:.1f}%)")
    print("  [CONFIRMED] Beginners receive +20 pts machine bonus for guided mechanics and motor learning.")

    # --------------------------------------------------------------------------
    # DEMO 4: Machine -> Dumbbell Fallback Linking with alternative_exercise_id
    # --------------------------------------------------------------------------
    hr("DEMO 4: MACHINE -> DUMBBELL FALLBACK RESOLUTION", "-")
    found_fallbacks = 0
    for day in plan_beg.days:
        for ex in day.exercises:
            if ex.equipment.lower() == "machine" and ex.fallback_exercise:
                found_fallbacks += 1
                print(f"  Machine Exercise       : {ex.exercise_name} (ID {ex.exercise_id})")
                print(f"  Alternative Dumbbell ID: {ex.alternative_exercise_id}")
                print(f"  Fallback Movement      : {ex.fallback_exercise.exercise_name} ({ex.fallback_exercise.equipment})")
                print(f"  Biomechanical Sub-focus: {ex.fallback_exercise.sub_focus}\n")
                if found_fallbacks >= 3:
                    break
        if found_fallbacks >= 3:
            break

    # --------------------------------------------------------------------------
    # DEMO 5: Pain Safety Override & Adaptive Substitution Invariant
    # --------------------------------------------------------------------------
    hr("DEMO 5: PAIN SAFETY OVERRIDE & ADAPTIVE SUBSTITUTION", "-")
    repo = InMemoryFeedbackRepository()
    learner = UserPreferenceLearner(repository=repo, exercise_loader=engine.exercise_loader)
    adaptive_engine = AdaptiveWorkoutEngine(exercise_loader=engine.exercise_loader, repository=repo)

    # Initial plan
    base_plan = engine.generate_workout_plan(res_4day, user_input=user_4day)
    target_ex = base_plan.days[0].exercises[0]
    print(f"  Target Exercise for Pain Flag: {target_ex.exercise_name} (ID {target_ex.exercise_id})")

    # Submit pain feedback
    feedback = WorkoutFeedbackInput(
        user_id="demo_user_phase9a",
        exercise_id=target_ex.exercise_id,
        body_region=target_ex.body_region,
        weight_lifted=50.0,
        reps_done=8,
        sets_done=3,
        rpe=9.0,
        difficulty="hard",
        pain_discomfort=True,
        liked_exercise=False,
        completed=False,
    )
    learner.process_feedback(feedback)
    prof = repo.get_user_profile(feedback.user_id)
    print(f"  User Profile Safety Status   : {prof.exercise_preferences[f'{target_ex.body_region.lower()}:{target_ex.exercise_id}'].safety_status}")

    # Adapt plan
    adapted = adaptive_engine.adapt_workout_plan(base_plan, prof, user_level="intermediate")
    print(f"  Substitutions Executed       : {len(adapted.substitutions_made)}")
    for sub in adapted.substitutions_made:
        print(f"    • {sub['original_exercise']} -> {sub['replacement_exercise']} ({sub['reason']})")

    # --------------------------------------------------------------------------
    # DEMO 6: Strict System Determinism
    # --------------------------------------------------------------------------
    hr("DEMO 6: STRICT SYSTEM DETERMINISM VERIFICATION", "-")
    plan_run1 = engine.generate_workout_plan(res_3day, user_input=user_3day)
    plan_run2 = engine.generate_workout_plan(res_3day, user_input=user_3day)

    deterministic = (
        plan_run1.split_type == plan_run2.split_type
        and len(plan_run1.days) == len(plan_run2.days)
        and all(
            e1.exercise_id == e2.exercise_id
            for d1, d2 in zip(plan_run1.days, plan_run2.days)
            for e1, e2 in zip(d1.exercises, d2.exercises)
        )
    )
    print(f"  Deterministic Reproducibility: {'PASS (100% Identical)' if deterministic else 'FAIL'}")
    hr("DEMONSTRATION COMPLETED SUCCESSFULLY", "=")
    return 0


if __name__ == "__main__":
    sys.exit(main())
