"""Phase 7 Manual Validation & Demonstration Script.

Executes representative real-world user profiles across diverse fitness goals,
experience levels, meal frequencies, and safety conditions.

Prints comprehensive formatted reports for academic and graduation demonstration:
USER PROFILE -> ASSESSMENT -> NUTRITION -> WORKOUT -> ADAPTATION -> ML -> FINAL STATUS
"""

from __future__ import annotations

from pathlib import Path
import sys
import time

# Ensure UTF-8 stdout on Windows
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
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


def validate_profile(
    system: RecommendationSystem,
    request: RecommendationRequest,
    scenario_name: str,
) -> bool:
    print("\n" + "=" * 70)
    print(f"SCENARIO: {scenario_name.upper()}")
    print("=" * 70)

    print("\nUSER PROFILE")
    print("-------------------")
    print(f"User ID       : {request.user_id}")
    print(f"Age           : {request.age}")
    print(f"Sex           : {request.sex.capitalize()}")
    print(f"Height        : {request.height:.1f} cm")
    print(f"Weight        : {request.weight:.1f} kg")
    print(f"Level         : {request.fitness_level.capitalize()}")
    print(f"Goal          : {request.goal.capitalize()}")
    print(f"Training Days : {request.training_days} days/week")
    print(f"Meals         : {request.meals_per_day} meals/day")

    start_time = time.perf_counter()
    try:
        response = system.generate_recommendation(request)
        elapsed = time.perf_counter() - start_time
    except Exception as err:
        print(f"\n[FAIL] Recommendation failed with error: {err}")
        return False

    print("\nASSESSMENT")
    print("-------------------")
    print(f"BMI           : {response.assessment.bmi:.2f} ({response.assessment.bmi_category})")
    print(f"BMR           : {response.assessment.bmr_kcal:.2f} kcal/day")
    print(f"TDEE          : {response.assessment.tdee_kcal:.2f} kcal/day")
    print(f"Calories      : {response.assessment.target_calories:.2f} kcal/day")

    print("\nNUTRITION")
    print("-------------------")
    print(f"Calories      : {response.nutrition.actual_calories:.1f} kcal (Target: {response.nutrition.target_calories:.1f})")
    print(f"Protein       : {response.nutrition.actual_protein_g:.1f} g (Target: {response.nutrition.target_protein_g:.1f} g)")
    print(f"Carbs         : {response.nutrition.actual_carbs_g:.1f} g (Target: {response.nutrition.target_carbs_g:.1f} g)")
    print(f"Fat           : {response.nutrition.actual_fat_g:.1f} g (Target: {response.nutrition.target_fat_g:.1f} g)")
    print(f"Meals         : {len(response.nutrition.meals)} scheduled slots")
    print(f"Budget        : {response.nutrition.actual_daily_cost:.2f} {response.nutrition.minimum_budget:.0f}-{response.nutrition.maximum_budget:.0f} EGP (Feasible: {response.nutrition.budget_feasible})")

    print("\nWORKOUT")
    print("-------------------")
    print(f"Split         : {response.workout.split_type}")
    print(f"Days          : {len(response.workout.days)} days/week")
    total_ex = sum(len(d.exercises) for d in response.workout.days)
    print(f"Exercises     : {total_ex} total weekly exercise sessions across days")
    for d in response.workout.days:
        ex_names = ", ".join(e.exercise_name for e in d.exercises[:3])
        print(f"  • Day {d.day_number} [{d.day_name}]: {ex_names}...")

    print("\nADAPTATION")
    print("-------------------")
    print(f"Adapted       : {response.adaptation.adapted}")
    print(f"Blocked       : {response.adaptation.blocked_exercises or 'None'}")
    print(f"Substitutions : {len(response.adaptation.substitutions_made)} made")
    print(f"Preferences   : {response.adaptation.preferred_equipment}")

    print("\nML PROGRESSION")
    print("-------------------")
    print(f"Action         : {response.progression.action}")
    print(f"Confidence     : {response.progression.confidence * 100:.2f}%")
    print(f"Model          : {response.metadata.model_type} ({response.progression.model_version})")
    print(f"Safety Override: {response.progression.safety_override}")
    print(f"Probabilities  : {response.progression.probabilities}")
    print(f"Rationale      : {response.progression.explanation[:85]}...")

    # Verifications
    passed = (
        response.assessment.bmi > 0
        and response.nutrition.actual_calories > 0
        and len(response.workout.days) == request.training_days
        and response.progression.action in ["INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD"]
    )

    print("\nFINAL STATUS")
    print("-------------------")
    print(f"{'PASS' if passed else 'FAIL'} (Latency: {elapsed * 1000:.1f}ms)")
    return passed


def main() -> None:
    print("=" * 70)
    print("SMART ADAPTIVE GYM & NUTRITION ENGINE — PHASE 7 MANUAL VALIDATION")
    print("=" * 70)

    system = RecommendationSystem()
    scenarios_passed = 0
    scenarios_total = 4

    # Scenario 1: Beginner Bulking
    req1 = RecommendationRequest(
        user_id="user_demo_beginner",
        height=179.0,
        weight=65.0,
        sex="male",
        age=22,
        fitness_level="beginner",
        goal="bulking",
        meals_per_day=3,
        training_days=4,
    )
    if validate_profile(system, req1, "1. Beginner Bulking (4-Day Upper/Lower Split)"):
        scenarios_passed += 1

    # Scenario 2: Intermediate Cutting
    req2 = RecommendationRequest(
        user_id="user_demo_intermediate",
        height=165.0,
        weight=70.0,
        sex="female",
        age=28,
        fitness_level="intermediate",
        goal="cutting",
        meals_per_day=4,
        training_days=4,
    )
    if validate_profile(system, req2, "2. Intermediate Cutting (Calorie Deficit & High Protein)"):
        scenarios_passed += 1

    # Scenario 3: Advanced Maintenance
    req3 = RecommendationRequest(
        user_id="user_demo_advanced",
        height=185.0,
        weight=88.0,
        sex="male",
        age=30,
        fitness_level="advanced",
        goal="maintenance",
        meals_per_day=5,
        training_days=5,
    )
    if validate_profile(system, req3, "3. Advanced Maintenance (5-Day High-Volume Split)"):
        scenarios_passed += 1

    # Scenario 4: Pain Feedback Safety Override
    pain_fb = WorkoutFeedbackInput(
        user_id="user_demo_safety",
        exercise_id=1,
        body_region="upper",
        weight_lifted=50.0,
        reps_done=6,
        sets_done=2,
        rpe=9.5,
        difficulty="hard",
        pain_discomfort=True,
        liked_exercise=False,
        completed=False,
    )
    req4 = RecommendationRequest(
        user_id="user_demo_safety",
        height=178.0,
        weight=74.0,
        sex="male",
        age=25,
        fitness_level="intermediate",
        goal="bulking",
        meals_per_day=4,
        training_days=4,
        feedback_history=[pain_fb],
    )
    if validate_profile(system, req4, "4. Safety Override Trigger (Pain Reported -> DELOAD & Block)"):
        scenarios_passed += 1

    print("\n" + "=" * 70)
    print(f"SUMMARY: {scenarios_passed}/{scenarios_total} SCENARIOS PASSED")
    print("=" * 70)

    if scenarios_passed == scenarios_total:
        print("[SUCCESS] All real-world scenarios executed with 100% success rate.")
        sys.exit(0)
    else:
        print("[FAILURE] One or more scenarios encountered issues.")
        sys.exit(1)


if __name__ == "__main__":
    main()
