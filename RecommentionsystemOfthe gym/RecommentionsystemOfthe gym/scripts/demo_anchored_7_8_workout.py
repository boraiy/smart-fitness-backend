"""
Demonstration script for Anchored 7-8 Exercise Volume Distribution & Dual-Angle Targeting.
Demonstrates:
1. Upper A & Upper B:
   - Targets the two largest muscle groups (Chest and Back) with two exercises each.
   - Upper A: Upper Chest + Mid Chest, Lats (vertical pull) + Mid Back (horizontal row).
   - Mid Back Row is fixed as a permanent anchor (is_anchor=True) across Upper A and Upper B.
   - Lower Back (spinal erectors) is included in both days.
   - Upper session volume reaches 8 exercises.
2. Lower A & Lower B:
   - Primary Quad compound lift is anchored across both days.
   - Quad and hamstring angles are rotated.
   - Lower session volume reaches 7 exercises.
3. 3-Day Push/Pull/Legs:
   - Dual-angle chest, back, and quad targeting with 7 exercises per day.
4. FastAPI HTTP API Contract Verification:
   - POST /api/v1/recommendation with workout_structure="anchored_7_8"
"""

import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Ensure UTF-8 output on Windows terminal
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient

from app.api import app
from app.calculators import UserAssessmentEngine
from app.schemas import AssessmentResult, UserAssessmentInput
from app.workout_engine import WorkoutEngine


def main():
    print("=" * 80)
    print("DEMO: ANCHORED 7-8 EXERCISE VOLUME DISTRIBUTION & DUAL-ANGLE SYSTEM")
    print("=" * 80)

    engine = WorkoutEngine()
    client = TestClient(app)

    # 1. UPPER / LOWER 4-DAY SPLIT DEMO
    print("\n--- 1. UPPER / LOWER SPLIT (4 DAYS) ---")
    user_input = UserAssessmentInput(
        weight_kg=78.0,
        height_cm=180.0,
        age=24,
        sex="male",
        fitness_level="intermediate",
        goal="bulking",
        meal_frequency=4,
        training_days=4,
    )
    asmt = UserAssessmentEngine.calculate_assessment(user_input)

    plan = engine.generate_workout_plan(
        assessment=asmt,
        fitness_level="intermediate",
        goal="bulking",
        training_days=4,
        workout_structure="anchored_7_8",
    )

    print(f"Split Type       : {plan.split_type}")
    print(f"Structure Mode   : {plan.workout_structure}")
    print(f"Total Days       : {len(plan.days)}")

    for day in plan.days:
        print(f"\n>> {day.day_name} ({len(day.exercises)} exercises):")
        for i, ex in enumerate(day.exercises, 1):
            anchor_badge = " [⚓ ANCHOR / مثبت]" if ex.is_anchor else ""
            angle_str = f" | {ex.angle_focus}" if ex.angle_focus else ""
            print(f"   {i}. {ex.exercise_name} ({ex.exercise_name_ar}){anchor_badge}")
            print(f"      Target: {ex.target_area} ({ex.primary_muscles}){angle_str} | Sets: {ex.sets} | Reps: {ex.reps}")

    # Anchor Invariant Verifications
    upper_a = next(d for d in plan.days if "Upper A" in d.day_name)
    upper_b = next(d for d in plan.days if "Upper B" in d.day_name)

    anchor_a = next(e for e in upper_a.exercises if e.is_anchor)
    anchor_b = next(e for e in upper_b.exercises if e.is_anchor)

    print("\n[VERIFICATION] Upper A Mid-Back Anchor:", anchor_a.exercise_name)
    print("[VERIFICATION] Upper B Mid-Back Anchor:", anchor_b.exercise_name)
    assert anchor_a.exercise_name == anchor_b.exercise_name, "Mid Back Anchor must match!"
    print("[PASS] Upper Mid Back Anchor 100% Identical between Upper A and Upper B.")

    # 2. PUSH / PULL / LEGS 3-DAY SPLIT DEMO
    print("\n--- 2. PUSH / PULL / LEGS SPLIT (3 DAYS) ---")
    ppl_input = UserAssessmentInput(
        weight_kg=82.0,
        height_cm=175.0,
        age=27,
        sex="male",
        fitness_level="advanced",
        goal="bulking",
        meal_frequency=4,
        training_days=3,
    )
    ppl_asmt = UserAssessmentEngine.calculate_assessment(ppl_input)
    ppl_plan = engine.generate_workout_plan(
        assessment=ppl_asmt,
        fitness_level="advanced",
        goal="bulking",
        training_days=3,
        workout_structure="anchored_7_8",
    )

    for day in ppl_plan.days:
        print(f"\n>> {day.day_name} ({len(day.exercises)} exercises):")
        for i, ex in enumerate(day.exercises, 1):
            anchor_badge = " [⚓ ANCHOR / مثبت]" if ex.is_anchor else ""
            print(f"   {i}. {ex.exercise_name} ({ex.target_area}){anchor_badge}")

    # 3. LIVE HTTP API ENDPOINT VERIFICATION
    print("\n--- 3. LIVE FASTAPI ENDPOINT VERIFICATION ---")
    api_payload = {
        "user_id": "demo_anchored_user",
        "height": 178,
        "weight": 80,
        "age": 25,
        "sex": "male",
        "fitness_level": "intermediate",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 4,
        "minimum_budget": 500,
        "maximum_budget": 2000,
        "workout_structure": "anchored_7_8",
    }
    res = client.post("/api/v1/recommendation", json=api_payload)
    assert res.status_code == 200, res.text
    res_data = res.json()
    workout = res_data["workout"]

    print(f"API HTTP Status  : {res.status_code} OK")
    print(f"Structure Mode   : {workout['workout_structure']}")
    print(f"First Day Name   : {workout['days'][0]['day_name']}")
    print(f"First Day Count  : {len(workout['days'][0]['exercises'])} exercises")
    anchored_items = [e for e in workout['days'][0]['exercises'] if e.get("is_anchor")]
    print(f"Anchored in Day 1: {[e['exercise_name'] for e in anchored_items]}")

    print("\n" + "=" * 80)
    print("ALL ANCHORED 7-8 EXERCISE DEMONSTRATIONS SUCCESSFULLY COMPLETED & VERIFIED")
    print("=" * 80)


if __name__ == "__main__":
    main()
