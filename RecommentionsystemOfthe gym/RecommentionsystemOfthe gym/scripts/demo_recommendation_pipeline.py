"""Phase 6 Manual Demonstration Script.

Demonstrates the end-to-end recommendation workflow from User Input to
Final Integrated Recommendation across all 6 phases:
Phase 1 Assessment -> Phase 2 Nutrition -> Phase 3 Workout ->
Phase 4 Preference Adaptation -> Phase 5 ML Progression.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

# Ensure UTF-8 stdout on Windows
if sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.recommendation_system import RecommendationSystem
from app.schemas import RecommendationRequest, WorkoutFeedbackInput


def main() -> None:
    print("=" * 80)
    print("SMART ADAPTIVE GYM & NUTRITION RECOMMENDATION SYSTEM — END-TO-END DEMO")
    print("=" * 80)

    # 1. User Input Definition
    user_request = RecommendationRequest(
        user_id="grad_demo_user",
        height=179.0,
        weight=65.0,
        sex="male",
        age=22,
        fitness_level="beginner",
        goal="bulking",
        meals_per_day=3,
        training_days=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
        currency="EGP",
    )

    print("\n--- 1. USER PROFILE INPUT ---")
    print(f"User ID        : {user_request.user_id}")
    print(f"Biological Sex : {user_request.sex.capitalize()}")
    print(f"Age            : {user_request.age} years")
    print(f"Height         : {user_request.height} cm")
    print(f"Weight         : {user_request.weight} kg")
    print(f"Fitness Level  : {user_request.fitness_level.capitalize()}")
    print(f"Primary Goal   : {user_request.goal.capitalize()}")
    print(f"Meal Frequency : {user_request.meals_per_day} meals/day")
    print(f"Training Days  : {user_request.training_days} days/week")

    # 2. Initialize Orchestration Service
    system = RecommendationSystem()

    # 3. Generate Complete Recommendation
    print("\nExecuting End-to-End Orchestration Pipeline...")
    response = system.generate_recommendation(user_request)

    # 4. Display Phase 1 Assessment
    print("\n--- 2. PHASE 1: SCIENTIFIC ASSESSMENT ---")
    print(f"BMI                : {response.assessment.bmi:.2f} ({response.assessment.bmi_category})")
    print(f"BMR                : {response.assessment.bmr_kcal:.2f} kcal/day (Mifflin-St Jeor)")
    print(f"Activity Multiplier: {response.assessment.activity_multiplier} (4 training days/week)")
    print(f"TDEE               : {response.assessment.tdee_kcal:.2f} kcal/day")
    print(f"Target Calories    : {response.assessment.target_calories:.2f} kcal/day (+12% Bulking Surplus)")
    print("Macronutrient Allocation:")
    print(f"  • Protein        : {response.assessment.protein_g:.2f} g ({response.assessment.protein_calories:.2f} kcal)")
    print(f"  • Fats           : {response.assessment.fat_g:.2f} g ({response.assessment.fat_calories:.2f} kcal)")
    print(f"  • Carbohydrates  : {response.assessment.carbs_g:.2f} g ({response.assessment.carbs_calories:.2f} kcal)")

    # 5. Display Phase 2 Nutrition
    print("\n--- 3. PHASE 2: AUTHENTIC EGYPTIAN NUTRITION PLAN ---")
    print(f"Actual Daily Calories : {response.nutrition.actual_calories:.2f} kcal (Deviation: {response.nutrition.calorie_deviation_percent:+.2f}%)")
    print(f"Actual Protein        : {response.nutrition.actual_protein_g:.2f} g")
    print(f"Actual Carbs          : {response.nutrition.actual_carbs_g:.2f} g")
    print(f"Actual Fats           : {response.nutrition.actual_fat_g:.2f} g")
    print(f"Daily Estimated Cost  : {response.nutrition.actual_daily_cost:.2f} EGP (Feasible: {response.nutrition.budget_feasible})")
    print("\nScheduled Daily Meals:")
    for m_idx, meal in enumerate(response.nutrition.meals, start=1):
        print(f"  Meal {m_idx} [{meal.meal_name.upper()}] — {meal.meal_calories:.1f} kcal | P: {meal.meal_protein_g:.1f}g | C: {meal.meal_carbs_g:.1f}g | F: {meal.meal_fat_g:.1f}g")
        for f in meal.foods:
            print(f"    - {f.food_name} ({f.food_name_arabic}) | {f.quantity}x {f.serving_unit} ({f.calories:.0f} kcal)")

    # 6. Display Phase 3 & 4 Workout Plan
    print("\n--- 4. PHASE 3 & 4: ADAPTIVE WORKOUT RECOMMENDATION ---")
    print(f"Weekly Training Split : {response.workout.split_type}")
    print(f"Prescribed Frequency  : {response.workout.weekly_frequency_per_muscle}")
    print(f"Adaptive Status       : {'Adapted with User Preferences' if response.adaptation.adapted else 'Standard Authoritative Baseline'}")

    for day in response.workout.days:
        print(f"\n  Day {day.day_number}: {day.day_name} ({', '.join(day.target_muscles)})")
        print("    Warm-up Routine:")
        for w in day.warmup:
            print(f"      • [{w.phase}] {w.name} — {w.sets_reps_duration}")
        print("    Prescribed Exercises:")
        for ex in day.exercises:
            fb_text = f" [Fallback: {ex.fallback_exercise.equipment} {ex.fallback_exercise.exercise_name}]" if ex.fallback_exercise else ""
            print(f"      • {ex.exercise_name} ({ex.body_region}) | {ex.sets} sets x {ex.reps} reps | Rest: {ex.rest_seconds}s | Role: {ex.exercise_role}{fb_text}")

    # 7. Display Phase 5 Machine Learning Progression
    print("\n--- 5. PHASE 5: MACHINE LEARNING PROGRESSION ---")
    print(f"Model In Use       : {response.metadata.model_type} (Model Used: {response.metadata.model_used})")
    print(f"Model Version      : {response.progression.model_version}")
    print(f"Predicted Action   : {response.progression.action}")
    print(f"Confidence Score   : {response.progression.confidence * 100:.2f}%")
    print(f"Safety Override    : {response.progression.safety_override}")
    print(f"Class Probabilities: {response.progression.probabilities}")
    print(f"Rationale          : {response.progression.explanation}")

    # 8. Display Safety Warnings & Disclaimers
    print("\n--- 6. SAFETY ADVISORIES & CONSOLIDATED WARNINGS ---")
    for w in response.warnings:
        print(f"  [!] {w}")

    # 9. Safety Priority Demonstration
    print("\n" + "=" * 80)
    print("SAFETY PRIORITY DEMONSTRATION (PAIN REPORTED -> DELOAD & BLOCK)")
    print("=" * 80)
    pain_input = RecommendationRequest(
        user_id="grad_demo_user",
        height=179.0,
        weight=65.0,
        sex="male",
        age=22,
        fitness_level="beginner",
        goal="bulking",
        meals_per_day=3,
        training_days=4,
        feedback_history=[
            WorkoutFeedbackInput(
                user_id="grad_demo_user",
                exercise_id=1,
                body_region="upper",
                weight_lifted=40.0,
                reps_done=6,
                sets_done=2,
                rpe=9.5,
                difficulty="hard",
                pain_discomfort=True,
                liked_exercise=False,
                completed=False,
            )
        ],
    )
    safe_response = system.generate_recommendation(pain_input)
    print(f"Pain Feedback Processed : Upper Exercise ID 1 experienced pain/discomfort")
    print(f"Safety Override Active  : {safe_response.metadata.safety_override}")
    print(f"ML Action Forced        : {safe_response.progression.action}")
    print(f"Blocked Exercises List  : {safe_response.adaptation.blocked_exercises}")
    print(f"Substitutions Made      : {len(safe_response.adaptation.substitutions_made)}")
    print(f"Safety Warning Excluded : Upper Exercise ID 1 removed from plan: {'upper:1' not in [f'{ex.body_region.lower()}:{ex.exercise_id}' for d in safe_response.workout.days for ex in d.exercises]}")
    print(f"Advisory Notice         : {safe_response.warnings[0]}")

    print("\n" + "=" * 80)
    print("DEMO COMPLETE — ALL PHASES INTEGRATED SEAMLESSLY.")
    print("=" * 80)


if __name__ == "__main__":
    main()
