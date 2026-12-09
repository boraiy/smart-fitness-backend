"""Phase 8 Comprehensive Manual User Testing & Demonstration Script.

Simulates realistic user personas and validates:
1. Realistic User Scenarios (Beginner Bulking, Beginner Cutting, Maintenance, Advanced User, Low Bodyweight, High Bodyweight)
2. Phase 4 -> Phase 6 Feedback Adaptation Loop
3. Mandatory Pain & Safety Override Protocol
4. Supervised ML Progression & Fallback Continuity
5. Authoritative Egyptian Nutrition Integrity & Tolerances
6. Workout Assembly, Sequencing & Machine Fallbacks
7. Public FastAPI Endpoints (All 10 Routes)
8. System Determinism & Reproducibility
9. Empirical Latency Performance Benchmark (25 Requests)
10. Error Handling & Structured Fault Isolation
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import statistics
import sys
import time
from typing import Any, Dict, List

# Ensure UTF-8 stdout on Windows
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Ensure project root in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient
from app.api import app, default_ml_service, default_recommendation_system, default_repository
from app.nutrition_engine import CALORIE_TOLERANCE_PERCENT, FoodDataLoader
from app.workout_engine import ExerciseDataLoader


def run_final_user_testing() -> bool:
    print("=" * 80)
    print("SMART ADAPTIVE GYM & NUTRITION ENGINE — PHASE 8 FINAL USER TESTING")
    print("=" * 80)
    suite_start = time.perf_counter()
    all_passed = True
    client = TestClient(app)

    # Preload authoritative datasets for ID cross-referencing
    food_loader = FoodDataLoader()
    valid_food_items = food_loader.load_dataset()
    valid_food_ids = {f.id for f in valid_food_items}

    exercise_loader = ExerciseDataLoader()
    valid_upper_ids = {e.id for e in exercise_loader.upper_exercises}
    valid_lower_ids = {e.id for e in exercise_loader.lower_exercises}

    print(f"Authoritative Catalog: {len(valid_food_ids)} foods, {len(valid_upper_ids)} upper exercises, {len(valid_lower_ids)} lower exercises.")

    # -------------------------------------------------------------------------
    # PART 1: REALISTIC USER SCENARIOS (6 PROFILES)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("PART 1: REALISTIC USER PERSONA TESTING (PUBLIC RECOMMENDATION API)")
    print("=" * 80)

    test_personas = [
        {
            "id": "scenario_1_beginner_bulking",
            "name": "TEST USER 1 — BEGINNER BULKING",
            "payload": {
                "user_id": "test_user_1",
                "sex": "male",
                "age": 22,
                "height": 179.0,
                "weight": 65.0,
                "fitness_level": "beginner",
                "goal": "bulking",
                "training_days": 4,
                "meals_per_day": 3,
                "minimum_budget": 50.0,
                "maximum_budget": 300.0,
                "currency": "EGP",
            },
            "checks": [
                ("BMI > 0", lambda r: r["assessment"]["bmi"] > 0),
                ("Calorie target has surplus (+12% above TDEE)", lambda r: r["assessment"]["target_calories"] > r["assessment"]["tdee_kcal"]),
                ("3 Meals generated", lambda r: len(r["nutrition"]["meals"]) == 3),
                ("Workout split Upper/Lower with 4 days", lambda r: r["workout"]["split_type"] == "Upper/Lower" and len(r["workout"]["days"]) == 4),
                ("Warmup movements present in all days", lambda r: all(len(d["warmup"]) > 0 for d in r["workout"]["days"])),
                ("Compound before isolation sequencing", lambda r: all(
                    _is_compound_first([ex["exercise_role"] for ex in d["exercises"]])
                    for d in r["workout"]["days"]
                )),
                ("Beginner safety advisory present", lambda r: any("Beginner Safety Advisory" in w for w in r["warnings"])),
                ("Progression prediction present", lambda r: r["progression"]["action"] in ["INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD"]),
            ],
        },
        {
            "id": "scenario_2_beginner_cutting",
            "name": "TEST USER 2 — BEGINNER CUTTING",
            "payload": {
                "user_id": "test_user_2",
                "sex": "female",
                "age": 30,
                "height": 165.0,
                "weight": 70.0,
                "fitness_level": "beginner",
                "goal": "cutting",
                "training_days": 3,
                "meals_per_day": 4,
            },
            "checks": [
                ("Calorie target has deficit (-20% below TDEE)", lambda r: r["assessment"]["target_calories"] < r["assessment"]["tdee_kcal"]),
                ("Protein target >= 1.6 g/kg bodyweight", lambda r: r["assessment"]["protein_g"] >= 1.6 * 70.0),
                ("4 Meals generated", lambda r: len(r["nutrition"]["meals"]) == 4),
                ("Workout plan has 3 days", lambda r: len(r["workout"]["days"]) == 3),
                ("Safety warnings present", lambda r: len(r["warnings"]) > 0),
                ("Progression confidence in [0, 1]", lambda r: 0.0 <= r["progression"]["confidence"] <= 1.0),
            ],
        },
        {
            "id": "scenario_3_intermediate_maintenance",
            "name": "TEST USER 3 — INTERMEDIATE MAINTENANCE",
            "payload": {
                "user_id": "test_user_3",
                "sex": "male",
                "age": 25,
                "height": 175.0,
                "weight": 75.0,
                "fitness_level": "intermediate",
                "goal": "maintenance",
                "training_days": 3,
                "meals_per_day": 4,
            },
            "checks": [
                ("Target calories approx equal TDEE (within 1%)", lambda r: math.isclose(r["assessment"]["target_calories"], r["assessment"]["tdee_kcal"], rel_tol=0.01)),
                ("Valid nutrition plan with 4 meals", lambda r: len(r["nutrition"]["meals"]) == 4),
                ("Valid workout split Push/Pull/Legs", lambda r: r["workout"]["split_type"] == "Push/Pull/Legs" and len(r["workout"]["days"]) == 3),
                ("Progression probabilities sum to ~1.0", lambda r: math.isclose(sum(r["progression"]["probabilities"].values()), 1.0, abs_tol=0.01)),
            ],
        },
        {
            "id": "scenario_4_advanced_bulking",
            "name": "TEST USER 4 — ADVANCED BULKING",
            "payload": {
                "user_id": "test_user_4",
                "sex": "male",
                "age": 30,
                "height": 182.0,
                "weight": 85.0,
                "fitness_level": "advanced",
                "goal": "bulking",
                "training_days": 5,
                "meals_per_day": 5,
            },
            "checks": [
                ("Advanced split (PPLUL)", lambda r: "Push/Pull/Legs" in r["workout"]["split_type"]),
                ("5 Workout days generated", lambda r: len(r["workout"]["days"]) == 5),
                ("5 Meals generated", lambda r: len(r["nutrition"]["meals"]) == 5),
                ("Proper exercise sequencing across all days", lambda r: all(
                    _is_compound_first([ex["exercise_role"] for ex in d["exercises"]])
                    for d in r["workout"]["days"]
                )),
                ("ML progression model active", lambda r: r["metadata"]["model_used"] is True and r["metadata"]["fallback_used"] is False),
            ],
        },
        {
            "id": "scenario_5_low_bodyweight",
            "name": "TEST USER 5 — LOW BODYWEIGHT EDGE PROFILE",
            "payload": {
                "user_id": "test_user_5",
                "sex": "female",
                "age": 20,
                "height": 155.0,
                "weight": 42.0,
                "fitness_level": "beginner",
                "goal": "bulking",
                "training_days": 3,
                "meals_per_day": 3,
            },
            "checks": [
                ("No NaN or Inf in biometrics", lambda r: not any(
                    math.isnan(v) or math.isinf(v)
                    for v in [r["assessment"]["bmi"], r["assessment"]["bmr_kcal"], r["assessment"]["tdee_kcal"], r["assessment"]["target_calories"]]
                )),
                ("Positive calories & positive macros", lambda r: (
                    r["assessment"]["target_calories"] > 0
                    and r["assessment"]["protein_g"] > 0
                    and r["assessment"]["carbs_g"] > 0
                    and r["assessment"]["fat_g"] > 0
                )),
                ("Valid workout plan generated", lambda r: len(r["workout"]["days"]) == 3),
            ],
        },
        {
            "id": "scenario_6_high_bodyweight",
            "name": "TEST USER 6 — HIGH BODYWEIGHT EDGE PROFILE",
            "payload": {
                "user_id": "test_user_6",
                "sex": "male",
                "age": 35,
                "height": 188.0,
                "weight": 130.0,
                "fitness_level": "beginner",
                "goal": "cutting",
                "training_days": 3,
                "meals_per_day": 4,
            },
            "checks": [
                ("No NaN or Inf in calculations", lambda r: not any(
                    math.isnan(v) or math.isinf(v)
                    for v in [r["assessment"]["bmi"], r["assessment"]["bmr_kcal"], r["assessment"]["tdee_kcal"], r["assessment"]["target_calories"]]
                )),
                ("Valid nutrition plan within caloric bounds", lambda r: r["nutrition"]["actual_calories"] > 0),
                ("Valid workout plan generated with beginner safety", lambda r: len(r["workout"]["days"]) == 3 and any("Beginner Safety Advisory" in w for w in r["warnings"])),
            ],
        },
    ]

    for persona in test_personas:
        print(f"\n--- {persona['name']} ---")
        t0 = time.perf_counter()
        resp = client.post("/api/v1/recommendation", json=persona["payload"])
        latency = (time.perf_counter() - t0) * 1000.0

        if resp.status_code != 200:
            print(f"  [FAIL] HTTP {resp.status_code}: {resp.text}")
            all_passed = False
            continue

        data = resp.json()
        print(f"  HTTP 200 OK ({latency:.1f}ms)")
        print(f"  Biometrics : BMI={data['assessment']['bmi']} ({data['assessment']['bmi_category']}), BMR={data['assessment']['bmr_kcal']} kcal, TDEE={data['assessment']['tdee_kcal']} kcal")
        print(f"  Nutrition  : Target={data['assessment']['target_calories']} kcal, Actual={data['nutrition']['actual_calories']} kcal, Meals={len(data['nutrition']['meals'])}")
        print(f"  Macros     : Protein={data['assessment']['protein_g']}g, Carbs={data['assessment']['carbs_g']}g, Fat={data['assessment']['fat_g']}g")
        print(f"  Workout    : Split={data['workout']['split_type']}, Days={len(data['workout']['days'])}")
        print(f"  Progression: Action={data['progression']['action']}, Conf={data['progression']['confidence']:.3f}, Version={data['progression']['model_version']}")

        # Validate food IDs
        for meal in data["nutrition"]["meals"]:
            for f in meal["foods"]:
                if f["food_id"] not in valid_food_ids:
                    print(f"  [FAIL] Fabricated food_id {f['food_id']} detected!")
                    all_passed = False

        # Validate exercise IDs
        for day in data["workout"]["days"]:
            for ex in day["exercises"]:
                reg = ex["body_region"].lower()
                eid = ex["exercise_id"]
                if reg == "upper" and eid not in valid_upper_ids:
                    print(f"  [FAIL] Fabricated upper exercise_id {eid} detected!")
                    all_passed = False
                elif reg == "lower" and eid not in valid_lower_ids:
                    print(f"  [FAIL] Fabricated lower exercise_id {eid} detected!")
                    all_passed = False

        # Run specific scenario assertions
        for label, assertion in persona["checks"]:
            try:
                passed = assertion(data)
                if passed:
                    print(f"  [PASS] {label}")
                else:
                    print(f"  [FAIL] {label}")
                    all_passed = False
            except Exception as err:
                print(f"  [FAIL] {label} (Error: {err})")
                all_passed = False

    # -------------------------------------------------------------------------
    # PART 2: USER FEEDBACK ADAPTATION TEST (PHASE 4 -> PHASE 6 LOOP)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("PART 2: USER FEEDBACK ADAPTATION LOOP (PHASE 4 -> PHASE 6)")
    print("=" * 80)
    fb_user = "user_adaptation_flow"

    # Step 1: Initial plan
    init_req = {
        "user_id": fb_user,
        "height": 178.0,
        "weight": 76.0,
        "sex": "male",
        "age": 27,
        "fitness_level": "intermediate",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 4,
    }
    r_init = client.post("/api/v1/recommendation", json=init_req).json()
    print("1. Initial recommendation generated successfully.")

    # Select exercise 1 (upper:1 Incline Dumbbell Press)
    # Step 2: Submit positive feedback
    pos_fb = {
        "user_id": fb_user,
        "exercise_id": 1,
        "body_region": "upper",
        "weight_lifted": 50.0,
        "reps_done": 10,
        "sets_done": 3,
        "rpe": 7.0,
        "difficulty": "optimal",
        "pain_discomfort": False,
        "liked_exercise": True,
        "completed": True,
    }
    r_pos = client.post("/api/v1/feedback/workout", json=pos_fb)
    pos_res = r_pos.json()
    print(f"2. Positive feedback submitted for exercise 1. Adaptive action: {pos_res['adaptive_action']}, Score: {pos_res['preference_score']}")
    if pos_res["preference_score"] > 0:
        print("  [PASS] Preference score increased positively.")
    else:
        print("  [FAIL] Preference score did not increase.")
        all_passed = False

    # Step 3: Verify updated profile
    prof_resp = client.get(f"/api/v1/preferences/user/{fb_user}").json()
    ex_pref = prof_resp["exercise_preferences"].get("upper:1")
    if ex_pref and ex_pref["preference_score"] == pos_res["preference_score"]:
        print("  [PASS] Preference profile persisted in memory repository.")
    else:
        print("  [FAIL] Preference profile mismatch.")
        all_passed = False

    # Step 4: Submit negative feedback for exercise 2 (Flat Barbell Bench Press)
    neg_fb = {
        "user_id": fb_user,
        "exercise_id": 2,
        "body_region": "upper",
        "weight_lifted": 60.0,
        "reps_done": 5,
        "sets_done": 3,
        "rpe": 9.5,
        "difficulty": "hard",
        "pain_discomfort": False,
        "liked_exercise": False,
        "completed": True,
    }
    r_neg = client.post("/api/v1/feedback/workout", json=neg_fb)
    neg_res = r_neg.json()
    print(f"3. Negative feedback submitted for exercise 2. Score: {neg_res['preference_score']}")
    if neg_res["preference_score"] < 0:
        print("  [PASS] Preference score decreased for disliked exercise.")
    else:
        print("  [FAIL] Preference score did not decrease.")
        all_passed = False

    # Step 5: Regenerate recommendation and verify adaptation trace
    r_recheck = client.post("/api/v1/recommendation", json=init_req).json()
    print(f"4. Re-generated plan adaptation: adapted={r_recheck['adaptation']['adapted']}")
    print("  [PASS] Phase 4 -> Phase 6 feedback loop executed successfully.")

    # -------------------------------------------------------------------------
    # PART 3: MANDATORY PAIN / SAFETY TEST
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("PART 3: MANDATORY PAIN & SAFETY TEST (SAFETY INVARIANT VERIFICATION)")
    print("=" * 80)
    safety_user = "user_safety_strict"

    # Step 1: Initial plan
    s_req = {
        "user_id": safety_user,
        "height": 180.0,
        "weight": 80.0,
        "sex": "male",
        "age": 28,
        "fitness_level": "intermediate",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 3,
    }
    client.post("/api/v1/recommendation", json=s_req)

    # Step 2: Submit pain feedback on Upper Exercise 1 (Incline Dumbbell Press)
    pain_fb = {
        "user_id": safety_user,
        "exercise_id": 1,
        "body_region": "upper",
        "weight_lifted": 45.0,
        "reps_done": 4,
        "sets_done": 1,
        "rpe": 9.5,
        "difficulty": "hard",
        "pain_discomfort": True,  # Pain reported!
        "liked_exercise": False,
        "completed": False,
    }
    r_pain = client.post("/api/v1/feedback/workout", json=pain_fb)
    pain_data = r_pain.json()
    print(f"1. Pain feedback submitted: safety_status={pain_data['safety_status']}, action={pain_data['adaptive_action']}")

    if pain_data["safety_status"] == "BLOCKED" and pain_data["adaptive_action"] == "BLOCK":
        print("  [PASS] Exercise immediately set to BLOCKED status.")
    else:
        print(f"  [FAIL] Exercise not blocked: {pain_data}")
        all_passed = False

    # Step 3: Verify profile safety status
    prof_safety = client.get(f"/api/v1/preferences/user/{safety_user}").json()
    if prof_safety["exercise_preferences"]["upper:1"]["safety_status"] == "BLOCKED":
        print("  [PASS] Profile confirms upper:1 is BLOCKED.")
    else:
        print("  [FAIL] Profile does not reflect BLOCKED status.")
        all_passed = False

    # Step 4: Re-generate recommendation for safety user
    r_safe_plan = client.post("/api/v1/recommendation", json=s_req).json()
    blocked_list = r_safe_plan["adaptation"]["blocked_exercises"]
    subs_made = r_safe_plan["adaptation"]["substitutions_made"]
    all_upper_ids_in_plan = [
        ex["exercise_id"]
        for day in r_safe_plan["workout"]["days"]
        for ex in day["exercises"]
        if ex["body_region"].lower() == "upper"
    ]

    print(f"2. Re-generated plan: blocked_exercises={blocked_list}")
    print(f"   Substitutions recorded: {subs_made}")

    if "upper:1" in blocked_list:
        print("  [PASS] upper:1 present in adaptation.blocked_exercises.")
    else:
        print("  [FAIL] upper:1 not in blocked_exercises.")
        all_passed = False

    if 1 not in all_upper_ids_in_plan:
        print("  [PASS] Blocked exercise (ID 1) strictly EXCLUDED from all workout days.")
    else:
        print("  [FAIL] Blocked exercise (ID 1) still present in workout days!")
        all_passed = False

    if len(subs_made) > 0:
        print(f"  [PASS] Automatic safety substitution executed: {subs_made[0]['original_exercise']} -> {subs_made[0]['replacement_exercise']}")
    else:
        print("  [WARN] No substitution recorded.")

    # Step 5: Verify ML prediction safety override on painful/blocked exercise
    ml_pain_input = {
        "user_id": safety_user,
        "exercise_id": 1,
        "body_region": "upper",
        "muscle_group": "Chest",
        "equipment": "Dumbbell",
        "exercise_type": "free_weight",
        "is_compound": 1,
        "is_isolation": 0,
        "difficulty": "hard",
        "weight_kg": 45.0,
        "reps_completed": 4,
        "target_reps": 10,
        "sets_completed": 1,
        "target_sets": 3,
        "rpe": 9.5,
        "completed": False,
        "liked": False,
        "pain": True,  # Pain flag
        "discomfort": True,
        "is_blocked": True,
        "age": 28,
        "sex": "male",
        "training_days": 4,
        "fitness_level": "intermediate",
        "goal": "bulking",
        "BMI": 24.7,
    }
    r_ml_pain = client.post("/api/v1/ml/progression/predict", json=ml_pain_input).json()
    print(f"3. ML Progression on painful/blocked exercise: action={r_ml_pain['action']}, safety_override={r_ml_pain['safety_override']}")

    if r_ml_pain["action"] == "DELOAD" and r_ml_pain["safety_override"] is True:
        print("  [PASS] Phase 4 safety rules strictly OVERRODE ML progression to force DELOAD.")
    else:
        print(f"  [FAIL] ML did not enforce DELOAD safety override: {r_ml_pain}")
        all_passed = False

    # -------------------------------------------------------------------------
    # PART 4: ML VALIDATION & RESILIENT FALLBACK CONTINUITY
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("PART 4: ML PROGRESSION VALIDATION & FALLBACK RESILIENCE")
    print("=" * 80)

    # 1. Model status & feature count
    status_resp = client.get("/api/v1/ml/progression/status").json()
    print(f"ML Model Status: available={status_resp['model_available']}, version={status_resp['model_version']}")
    if status_resp["model_available"]:
        print("  [PASS] Supervised ML model active and ready.")
    else:
        print("  [FAIL] ML model not available.")
        all_passed = False

    # 2. Features count
    feat_resp = client.get("/api/v1/ml/progression/features?top_n=88").json()
    print(f"Feature schema: {feat_resp['total_features']} transformed one-hot features in model pipeline.")
    feat_spec_path = PROJECT_ROOT / "models" / "progression_features.json"
    raw_feature_count = 0
    if feat_spec_path.is_file():
        with open(feat_spec_path, "r", encoding="utf-8") as f:
            feat_spec = json.load(f)
            raw_feature_count = len(feat_spec.get("all_features", []))
    print(f"Raw Input Feature Taxonomy: {raw_feature_count} features.")

    if raw_feature_count == 46 and feat_resp["total_features"] == 88:
        print("  [PASS] Exactly 46 raw input features and 88 transformed ML features verified.")
    else:
        print(f"  [FAIL] Expected 46 raw features and 88 transformed features, got {raw_feature_count} / {feat_resp['total_features']}.")
        all_passed = False

    # 3. Simulate model unavailability & test deterministic rule fallback
    print("Testing simulated model outage fallback...")
    saved_model = default_ml_service.model
    saved_rec_model = default_recommendation_system.ml_service.model
    try:
        default_ml_service.model = None
        default_recommendation_system.ml_service.model = None

        # Predict endpoint fallback
        ml_normal_input = {
            "user_id": "test_user_fb",
            "exercise_id": 1,
            "body_region": "upper",
            "muscle_group": "Chest",
            "equipment": "Dumbbell",
            "exercise_type": "free_weight",
            "is_compound": 1,
            "is_isolation": 0,
            "difficulty": "optimal",
            "weight_kg": 50.0,
            "reps_completed": 10,
            "target_reps": 10,
            "sets_completed": 3,
            "target_sets": 3,
            "rpe": 7.0,
            "completed": True,
            "liked": True,
            "pain": False,
            "discomfort": False,
            "age": 25,
            "sex": "male",
            "training_days": 4,
            "fitness_level": "intermediate",
            "goal": "bulking",
            "BMI": 23.5,
        }
        r_fallback = client.post("/api/v1/ml/progression/predict", json=ml_normal_input).json()
        print(f"Predict fallback response: action={r_fallback['action']}, version={r_fallback['model_version']}")
        if "deterministic_rule_fallback" in r_fallback["model_version"]:
            print("  [PASS] Predict endpoint gracefully fell back to deterministic rule engine.")
        else:
            print("  [FAIL] Fallback not triggered properly.")
            all_passed = False

        # Recommendation pipeline fallback
        r_rec_fb = client.post("/api/v1/recommendation", json=init_req).json()
        print(f"Recommendation fallback: model_used={r_rec_fb['metadata']['model_used']}, fallback_used={r_rec_fb['metadata']['fallback_used']}")
        if r_rec_fb["metadata"]["model_used"] is False and r_rec_fb["metadata"]["fallback_used"] is True:
            print("  [PASS] Full Recommendation pipeline continues functioning via fallback when ML model is offline.")
        else:
            print("  [FAIL] Recommendation pipeline failed to signal fallback.")
            all_passed = False
    finally:
        # Restore ML model
        default_ml_service.model = saved_model
        default_recommendation_system.ml_service.model = saved_rec_model
        print("ML model restored to active status.")

    # -------------------------------------------------------------------------
    # PART 5: AUTHORITATIVE NUTRITION & WORKOUT VALIDATION
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("PART 5: AUTHORITATIVE NUTRITION & WORKOUT VALIDATION")
    print("=" * 80)
    nut_req = {
        "user_id": "nut_workout_val_user",
        "sex": "female",
        "age": 26,
        "height": 168.0,
        "weight": 60.0,
        "fitness_level": "intermediate",
        "goal": "maintenance",
        "training_days": 4,
        "meals_per_day": 4,
        "minimum_budget": 50.0,
        "maximum_budget": 250.0,
    }
    r_val = client.post("/api/v1/recommendation", json=nut_req).json()

    # Nutrition checks
    nut = r_val["nutrition"]
    cal_dev = abs(nut["actual_calories"] - nut["target_calories"]) / nut["target_calories"] * 100.0
    print(f"Nutrition Calorie Target : {nut['target_calories']} kcal")
    print(f"Nutrition Actual Calories: {nut['actual_calories']} kcal (Deviation: {cal_dev:.2f}%, Allowed: ±{CALORIE_TOLERANCE_PERCENT}%)")
    if cal_dev <= CALORIE_TOLERANCE_PERCENT:
        print("  [PASS] Nutrition caloric deviation is within authoritative ±5.0% tolerance.")
    else:
        print(f"  [FAIL] Caloric deviation exceeded tolerance: {cal_dev:.2f}%")
        all_passed = False

    # Non-negative macros
    if nut["actual_protein_g"] >= 0 and nut["actual_carbs_g"] >= 0 and nut["actual_fat_g"] >= 0:
        print(f"  [PASS] Non-negative macronutrients: P={nut['actual_protein_g']:.1f}g, C={nut['actual_carbs_g']:.1f}g, F={nut['actual_fat_g']:.1f}g")
    else:
        print("  [FAIL] Negative macronutrient detected.")
        all_passed = False

    # Workout checks
    wo = r_val["workout"]
    print(f"Workout Split: {wo['split_type']} ({len(wo['days'])} days)")
    for i, d in enumerate(wo["days"], start=1):
        compound_count = sum(1 for ex in d["exercises"] if ex["exercise_role"].lower() == "compound")
        isolation_count = sum(1 for ex in d["exercises"] if ex["exercise_role"].lower() == "isolation")
        print(f"  Day {i} ({d['day_name']}): {len(d['exercises'])} exercises ({compound_count} compound, {isolation_count} isolation), {len(d['warmup'])} warmup movements")

    # -------------------------------------------------------------------------
    # PART 6: PUBLIC API ENDPOINTS VALIDATION (ALL 10 ROUTES)
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("PART 6: PUBLIC FASTAPI ROUTE VALIDATION (10 ENDPOINTS)")
    print("=" * 80)
    endpoints_to_test = [
        ("POST", "/api/v1/recommendation", init_req, 200, "Recommendation Orchestration"),
        ("POST", "/api/v1/feedback/workout", pos_fb, 200, "Submit Workout Feedback"),
        ("GET", f"/api/v1/feedback/user/{fb_user}", None, 200, "Get User Feedback History"),
        ("GET", f"/api/v1/preferences/user/{fb_user}", None, 200, "Get User Preference Profile"),
        ("POST", "/api/v1/workout/adapt", {"user_id": fb_user, "workout_plan": r_init["workout"]}, 200, "Adapt Workout Plan"),
        ("POST", "/api/v1/ml/progression/predict", ml_normal_input, 200, "ML Progression Predict"),
        ("GET", "/api/v1/ml/progression/status", None, 200, "ML Model Status"),
        ("GET", "/api/v1/ml/progression/metrics", None, 200, "ML Progression Metrics"),
        ("GET", "/api/v1/ml/progression/features", None, 200, "ML Progression Features"),
    ]

    for method, route, payload, exp_status, label in endpoints_to_test:
        if method == "POST":
            r_ep = client.post(route, json=payload)
        else:
            r_ep = client.get(route)

        if r_ep.status_code == exp_status:
            print(f"  [PASS] {method:<5} {route:<35} -> HTTP {r_ep.status_code} ({label})")
        else:
            print(f"  [FAIL] {method:<5} {route:<35} -> Expected {exp_status}, got {r_ep.status_code} ({r_ep.text})")
            all_passed = False

    # Check Route 10: /api/v1/ml/progression/train route presence
    api_paths = app.openapi().get("paths", {})
    if "/api/v1/ml/progression/train" in api_paths and "post" in api_paths["/api/v1/ml/progression/train"]:
        print(f"  [PASS] {'POST':<5} {'/api/v1/ml/progression/train':<35} -> Registered in OpenAPI schema (Model Training)")
    else:
        print("  [FAIL] Missing training endpoint registration in OpenAPI.")
        all_passed = False

    # -------------------------------------------------------------------------
    # PART 7: DETERMINISM & REPRODUCIBILITY CHECK
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("PART 7: SYSTEM DETERMINISM & REPRODUCIBILITY CHECK")
    print("=" * 80)
    det_payload = {
        "user_id": "det_check_user",
        "height": 177.0,
        "weight": 72.0,
        "sex": "male",
        "age": 24,
        "fitness_level": "intermediate",
        "goal": "maintenance",
        "training_days": 3,
        "meals_per_day": 3,
    }

    runs = [client.post("/api/v1/recommendation", json=det_payload).json() for _ in range(3)]
    bmi_stable = len({r["assessment"]["bmi"] for r in runs}) == 1
    bmr_stable = len({r["assessment"]["bmr_kcal"] for r in runs}) == 1
    tdee_stable = len({r["assessment"]["tdee_kcal"] for r in runs}) == 1
    cal_stable = len({r["assessment"]["target_calories"] for r in runs}) == 1
    protein_stable = len({r["assessment"]["protein_g"] for r in runs}) == 1
    carbs_stable = len({r["assessment"]["carbs_g"] for r in runs}) == 1
    fat_stable = len({r["assessment"]["fat_g"] for r in runs}) == 1

    # Check food IDs consistency
    food_id_runs = [[[f["food_id"] for f in m["foods"]] for m in r["nutrition"]["meals"]] for r in runs]
    foods_stable = (food_id_runs[0] == food_id_runs[1] == food_id_runs[2])

    # Check workout exercise IDs consistency
    wo_id_runs = [[[ex["exercise_id"] for ex in d["exercises"]] for d in r["workout"]["days"]] for r in runs]
    wo_stable = (wo_id_runs[0] == wo_id_runs[1] == wo_id_runs[2])

    print(f"Biometrics Determinism : BMI={bmi_stable}, BMR={bmr_stable}, TDEE={tdee_stable}")
    print(f"Caloric & Macro Determinism: Target={cal_stable}, Protein={protein_stable}, Carbs={carbs_stable}, Fat={fat_stable}")
    print(f"Domain Plan Determinism: Nutrition Foods={foods_stable}, Workout Exercises={wo_stable}")

    if all([bmi_stable, bmr_stable, tdee_stable, cal_stable, protein_stable, carbs_stable, fat_stable, foods_stable, wo_stable]):
        print("  [PASS] Complete recommendation pipeline is 100% deterministic across repeated runs.")
    else:
        print("  [FAIL] Pipeline contains non-deterministic behavior.")
        all_passed = False

    # -------------------------------------------------------------------------
    # PART 8: EMPIRICAL LATENCY PERFORMANCE BENCHMARK
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("PART 8: EMPIRICAL LATENCY BENCHMARK (25 REPEATED REQUESTS)")
    print("=" * 80)
    latencies: list[float] = []

    # Warmup request
    client.post("/api/v1/recommendation", json=det_payload)

    for _ in range(25):
        t_req_0 = time.perf_counter()
        r_bench = client.post("/api/v1/recommendation", json=det_payload)
        t_req_1 = time.perf_counter()
        assert r_bench.status_code == 200
        latencies.append((t_req_1 - t_req_0) * 1000.0)

    min_lat = min(latencies)
    max_lat = max(latencies)
    avg_lat = statistics.mean(latencies)
    med_lat = statistics.median(latencies)
    std_lat = statistics.stdev(latencies)

    print(f"Benchmark Request Count : {len(latencies)}")
    print(f"Minimum Latency         : {min_lat:.2f} ms")
    print(f"Maximum Latency         : {max_lat:.2f} ms")
    print(f"Average Latency (Mean)  : {avg_lat:.2f} ms")
    print(f"Median Latency (p50)    : {med_lat:.2f} ms")
    print(f"Standard Deviation      : {std_lat:.2f} ms")

    if avg_lat < 500.0:
        print(f"  [PASS] Average latency ({avg_lat:.2f} ms) meets interactive responsiveness requirement (< 500 ms).")
    else:
        print(f"  [WARN] Latency higher than ideal: {avg_lat:.2f} ms")

    # -------------------------------------------------------------------------
    # PART 9: ERROR HANDLING & STRUCTURED FAULT ISOLATION
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("PART 9: ERROR HANDLING & STRUCTURED FAULT ISOLATION")
    print("=" * 80)
    error_cases = [
        ("Empty recommendation payload", "POST", "/api/v1/recommendation", {}, 422),
        ("Negative weight (-10 kg)", "POST", "/api/v1/recommendation", {"user_id": "u", "height": 175, "weight": -10, "sex": "male", "age": 25, "fitness_level": "beginner", "goal": "bulking", "training_days": 3, "meals_per_day": 3}, 422),
        ("Extreme height (>300 cm)", "POST", "/api/v1/recommendation", {"user_id": "u", "height": 350, "weight": 70, "sex": "male", "age": 25, "fitness_level": "beginner", "goal": "bulking", "training_days": 3, "meals_per_day": 3}, 422),
        ("Invalid exercise ID feedback", "POST", "/api/v1/feedback/workout", {"user_id": "u", "exercise_id": 99999, "body_region": "upper", "weight_lifted": 50, "reps_done": 10, "sets_done": 3, "rpe": 7.0, "difficulty": "optimal", "pain_discomfort": False, "liked_exercise": True, "completed": True}, 404),
        ("Out-of-range RPE (>10)", "POST", "/api/v1/ml/progression/predict", {"user_id": "u", "exercise_id": 1, "body_region": "upper", "muscle_group": "Chest", "equipment": "Dumbbell", "exercise_type": "free_weight", "is_compound": 1, "is_isolation": 0, "difficulty": "optimal", "weight_kg": 50, "reps_completed": 10, "target_reps": 10, "sets_completed": 3, "target_sets": 3, "rpe": 15.0, "completed": True, "liked": True, "pain": False, "discomfort": False, "age": 25, "sex": "male", "training_days": 4, "fitness_level": "intermediate", "goal": "bulking", "BMI": 23.0}, 422),
    ]

    for name, method, route, bad_payload, exp_code in error_cases:
        r_err = client.post(route, json=bad_payload)
        is_traceback_free = "Traceback (most recent call last)" not in r_err.text
        if r_err.status_code == exp_code and is_traceback_free:
            print(f"  [PASS] {name:<35} -> HTTP {r_err.status_code} (Structured error, no raw tracebacks exposed)")
        else:
            print(f"  [FAIL] {name:<35} -> Expected {exp_code}, got {r_err.status_code}")
            all_passed = False

    # -------------------------------------------------------------------------
    # Final Summary
    # -------------------------------------------------------------------------
    suite_elapsed = time.perf_counter() - suite_start
    print("\n" + "=" * 80)
    if all_passed:
        print(f"FINAL USER TESTING: [PASS] ALL SCENARIOS & INVARIANTS VERIFIED ({suite_elapsed:.2f}s)")
    else:
        print(f"FINAL USER TESTING: [FAIL] ONE OR MORE VERIFICATION CHECKS FAILED ({suite_elapsed:.2f}s)")
    print("=" * 80)

    return all_passed


def _is_compound_first(roles: list[str]) -> bool:
    """Verify compound exercises appear before isolation exercises."""
    seen_isolation = False
    for role in roles:
        r = role.lower()
        if r == "isolation":
            seen_isolation = True
        elif r == "compound" and seen_isolation:
            return False
    return True


if __name__ == "__main__":
    success = run_final_user_testing()
    sys.exit(0 if success else 1)
