"""Phase 9 Comprehensive Web & API End-to-End Validation Script.

Tests all required Phase 9 scenarios against the live FastAPI server at http://127.0.0.1:8000:
- Static Web Assets: /, /css/style.css, /js/app.js
- Test A: Beginner Bulking (Biometrics, Nutrition, Workout, Warmup, ML Progression)
- Test B: Beginner Cutting (Female biometrics, deficit calories, 3-day split)
- Test C: Intermediate Maintenance (Energy balance, target == TDEE)
- Test D: Interactive Exercise Feedback (Like exercise, preference adaptation)
- Test E: Pain & Discomfort Safety Adaptation (Block, substitution, warning, ML safety override)
- Test F: Invalid Inputs & Error Handling (HTTP 422 validations)
"""

import sys
import json
import httpx

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

BASE_URL = "http://127.0.0.1:8000"

def log_test(name: str, passed: bool, details: str = ""):
    status = "[PASS]" if passed else "[FAIL]"
    print(f"{status} {name}")
    if details:
        print(f"       {details}")

def main():
    print("=" * 70)
    print("Phase 9 Web Interface & Real System End-to-End Test Suite")

    try:
        r = httpx.get(f"{BASE_URL}/", timeout=0.8)
        client = httpx.Client(base_url=BASE_URL, timeout=15.0)
        print(f"Target Server: {BASE_URL} (Live Server)")
    except Exception:
        from fastapi.testclient import TestClient
        from app.api import app
        client = TestClient(app)
        print("Target Server: In-Process TestClient (FastAPI app)")
    print("=" * 70)

    total_passed = 0
    total_failed = 0

    # -------------------------------------------------------------------------
    # 1. Static Web Assets Serving
    # -------------------------------------------------------------------------
    print("\n--- 1. Testing Web Interface Static Asset Delivery ---")
    r_index = client.get("/")
    passed = r_index.status_code == 200 and "Smart Adaptive Gym & Nutrition" in r_index.text and "Section G" in r_index.text
    log_test("GET / (frontend/index.html)", passed, f"Status: {r_index.status_code}, Length: {len(r_index.text)} chars")
    if passed: total_passed += 1
    else: total_failed += 1

    r_css = client.get("/css/style.css")
    passed = r_css.status_code == 200 and "--primary-gradient" in r_css.text and "arabic-text" in r_css.text
    log_test("GET /css/style.css", passed, f"Status: {r_css.status_code}, Length: {len(r_css.text)} chars")
    if passed: total_passed += 1
    else: total_failed += 1

    r_js = client.get("/js/app.js")
    passed = r_js.status_code == 200 and "requestRecommendation" in r_js.text and "submitFeedback" in r_js.text
    log_test("GET /js/app.js", passed, f"Status: {r_js.status_code}, Length: {len(r_js.text)} chars")
    if passed: total_passed += 1
    else: total_failed += 1

    # -------------------------------------------------------------------------
    # 2. Test A — Beginner Bulking Preset
    # -------------------------------------------------------------------------
    print("\n--- 2. Test A: Beginner Bulking Preset (Demo 1) ---")
    payload_a = {
        "user_id": "test_athlete_bulking",
        "sex": "male",
        "age": 22,
        "height": 179.0,
        "weight": 65.0,
        "fitness_level": "beginner",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 3,
        "minimum_budget": 50.0,
        "maximum_budget": 200.0,
        "currency": "EGP"
    }
    r_a = client.post("/api/v1/recommendation", json=payload_a)
    data_a = r_a.json()

    passed = r_a.status_code == 200
    log_test("Test A: API HTTP 200 Response", passed)
    if passed: total_passed += 1
    else: total_failed += 1

    asmt = data_a.get("assessment", {})
    bmi_pass = abs(asmt.get("bmi", 0) - 20.29) < 0.05 and asmt.get("bmi_category") == "Normal"
    log_test("Test A: Biometrics (BMI 20.29, Normal category)", bmi_pass, f"BMI: {asmt.get('bmi')}, Cat: {asmt.get('bmi_category')}")
    if bmi_pass: total_passed += 1
    else: total_failed += 1

    bmr_pass = abs(asmt.get("bmr_kcal", 0) - 1663.75) < 1.0 and abs(asmt.get("tdee_kcal", 0) - 2578.81) < 1.0
    log_test("Test A: Energy Assessment (BMR ~1664 kcal, TDEE ~2579 kcal)", bmr_pass, f"BMR: {asmt.get('bmr_kcal')}, TDEE: {asmt.get('tdee_kcal')}")
    if bmr_pass: total_passed += 1
    else: total_failed += 1

    cal_pass = abs(asmt.get("target_calories", 0) - 2888.27) < 1.0
    log_test("Test A: Target Calories (+12% Bulking Surplus ~2888 kcal)", cal_pass, f"Target: {asmt.get('target_calories')}")
    if cal_pass: total_passed += 1
    else: total_failed += 1

    nut = data_a.get("nutrition", {})
    # Check Arabic food name presence
    arabic_names = [f.get("food_name_arabic") for m in nut.get("meals", []) for f in m.get("foods", []) if f.get("food_name_arabic")]
    has_arabic = len(arabic_names) > 0
    # In authentic dataset, price data is unavailable, emitting the documented budget warning
    has_budget_warning = any("price data" in w.lower() or "budget" in w.lower() for w in nut.get("warnings", []))
    nut_pass = len(nut.get("meals", [])) == 3 and (nut.get("actual_daily_cost", 0) > 0 or has_budget_warning)
    log_test("Test A: Nutrition Plan (3 Egyptian meals, Arabic text rendering, Budget warning)", nut_pass and has_arabic, f"Meals: {len(nut.get('meals', []))}, Sample Arabic: {arabic_names[0] if arabic_names else 'None'}, Warnings: {len(nut.get('warnings', []))}")
    if nut_pass and has_arabic: total_passed += 1
    else: total_failed += 1

    wk = data_a.get("workout", {})
    days = wk.get("days", [])
    has_warmup = len(days) > 0 and len(days[0].get("warmup", [])) > 0
    has_exercises = len(days) > 0 and len(days[0].get("exercises", [])) > 0
    log_test("Test A: Workout Routine (4 Days, Warm-up routines, Exercise cards)", len(days) == 4 and has_warmup and has_exercises, f"Split: {wk.get('split_type')}, Days: {len(days)}, Day 1 warmup items: {len(days[0].get('warmup', [])) if days else 0}")
    if len(days) == 4 and has_warmup and has_exercises: total_passed += 1
    else: total_failed += 1

    ml = data_a.get("progression", {})
    ml_pass = ml.get("action") in ("INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD") and ml.get("confidence", 0) > 0.5
    log_test("Test A: ML Progression Prediction", ml_pass, f"Action: {ml.get('action')}, Confidence: {ml.get('confidence'):.2f}, Model: {ml.get('model_version')}")
    if ml_pass: total_passed += 1
    else: total_failed += 1

    # -------------------------------------------------------------------------
    # 3. Test B — Cutting Preset (Female, 30y, 165cm, 70kg)
    # -------------------------------------------------------------------------
    print("\n--- 3. Test B: Beginner Cutting Preset (Demo 2) ---")
    payload_b = {
        "user_id": "test_athlete_cutting",
        "sex": "female",
        "age": 30,
        "height": 165.0,
        "weight": 70.0,
        "fitness_level": "beginner",
        "goal": "cutting",
        "training_days": 3,
        "meals_per_day": 4,
        "minimum_budget": 60.0,
        "maximum_budget": 220.0,
        "currency": "EGP"
    }
    r_b = client.post("/api/v1/recommendation", json=payload_b)
    data_b = r_b.json()
    asmt_b = data_b.get("assessment", {})
    wk_b = data_b.get("workout", {})

    b_pass = (
        r_b.status_code == 200
        and abs(asmt_b.get("bmi", 0) - 25.71) < 0.05
        and asmt_b.get("bmi_category") == "Overweight"
        and asmt_b.get("target_calories", 0) < asmt_b.get("tdee_kcal", 0)
        and wk_b.get("training_days") == 3
    )
    log_test("Test B: Female Cutting (Deficit kcal, BMI 25.71, 3 Training Days)", b_pass, f"Target: {asmt_b.get('target_calories')} < TDEE: {asmt_b.get('tdee_kcal')}, Days: {wk_b.get('training_days')}")
    if b_pass: total_passed += 1
    else: total_failed += 1

    # -------------------------------------------------------------------------
    # 4. Test C — Maintenance Preset (Male, 25y, 175cm, 75kg)
    # -------------------------------------------------------------------------
    print("\n--- 4. Test C: Intermediate Maintenance Preset (Demo 3) ---")
    payload_c = {
        "user_id": "test_athlete_maint",
        "sex": "male",
        "age": 25,
        "height": 175.0,
        "weight": 75.0,
        "fitness_level": "intermediate",
        "goal": "maintenance",
        "training_days": 3,
        "meals_per_day": 4,
        "minimum_budget": 60.0,
        "maximum_budget": 250.0,
        "currency": "EGP"
    }
    r_c = client.post("/api/v1/recommendation", json=payload_c)
    data_c = r_c.json()
    asmt_c = data_c.get("assessment", {})
    tdee_diff = abs(asmt_c.get("target_calories", 0) - asmt_c.get("tdee_kcal", 0))
    c_pass = r_c.status_code == 200 and tdee_diff < 1.0
    log_test("Test C: Maintenance Energy Balance (Target Calories == TDEE)", c_pass, f"Target: {asmt_c.get('target_calories')}, TDEE: {asmt_c.get('tdee_kcal')}, Delta: {tdee_diff}")
    if c_pass: total_passed += 1
    else: total_failed += 1

    # -------------------------------------------------------------------------
    # 5. Test D — Feedback & Preference Adaptation (Like Exercise)
    # -------------------------------------------------------------------------
    print("\n--- 5. Test D: Workout Feedback (Like Exercise) ---")
    user_d = "test_feedback_user_01"
    fb_payload_like = {
        "user_id": user_d,
        "exercise_id": 1,
        "body_region": "upper",
        "weight_lifted": 50.0,
        "reps_done": 10,
        "sets_done": 3,
        "rpe": 7.5,
        "difficulty": "optimal",
        "pain_discomfort": False,
        "liked_exercise": True,
        "completed": True
    }
    r_fb = client.post("/api/v1/feedback/workout", json=fb_payload_like)
    fb_data = r_fb.json()
    d_pass = r_fb.status_code == 200 and fb_data.get("feedback_recorded") and fb_data.get("preference_score") > 0
    log_test("Test D: Positive Feedback Processed", d_pass, f"Action: {fb_data.get('adaptive_action')}, Score: {fb_data.get('preference_score')}")
    if d_pass: total_passed += 1
    else: total_failed += 1

    # Check preference endpoint
    r_pref = client.get(f"/api/v1/preferences/user/{user_d}")
    pref_data = r_pref.json()
    pref_pass = r_pref.status_code == 200 and "upper:1" in pref_data.get("exercise_preferences", {})
    log_test("Test D: Preference Profile In-Memory Storage", pref_pass, f"User: {pref_data.get('user_id')}, Preferences tracked: {list(pref_data.get('exercise_preferences', {}).keys())}")
    if pref_pass: total_passed += 1
    else: total_failed += 1

    # -------------------------------------------------------------------------
    # 6. Test E — Pain & Safety Hierarchy Adaptation
    # -------------------------------------------------------------------------
    print("\n--- 6. Test E: Pain Signal & Safety Hierarchy Adaptation ---")
    user_e = "test_safety_user_02"
    # Initial recommendation to find an exercise
    r_init = client.post("/api/v1/recommendation", json={
        "user_id": user_e,
        "sex": "male",
        "age": 26,
        "height": 180.0,
        "weight": 80.0,
        "fitness_level": "intermediate",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 4,
        "minimum_budget": 60.0,
        "maximum_budget": 200.0,
    })
    initial_data = r_init.json()
    first_day_exercises = initial_data["workout"]["days"][0]["exercises"]
    target_ex = first_day_exercises[0]
    target_ex_id = target_ex["exercise_id"]
    target_ex_name = target_ex["exercise_name"]
    target_ex_region = (target_ex.get("body_region") or "upper").lower()

    # Submit Pain Feedback
    pain_payload = {
        "user_id": user_e,
        "exercise_id": target_ex_id,
        "body_region": target_ex_region,
        "weight_lifted": 40.0,
        "reps_done": 6,
        "sets_done": 2,
        "rpe": 9.5,
        "difficulty": "hard",
        "pain_discomfort": True,
        "liked_exercise": False,
        "completed": False
    }
    r_pain = client.post("/api/v1/feedback/workout", json=pain_payload)
    pain_res = r_pain.json()
    pain_blocked = r_pain.status_code == 200 and pain_res.get("safety_status") == "BLOCKED" and pain_res.get("adaptive_action") == "BLOCK"
    log_test("Test E: Pain Signal Triggers Immediate BLOCKED Status", pain_blocked, f"Status: {pain_res.get('safety_status')}, Action: {pain_res.get('adaptive_action')}")
    if pain_blocked: total_passed += 1
    else: total_failed += 1

    # Regenerate recommendation for user_e
    r_regen = client.post("/api/v1/recommendation", json={
        "user_id": user_e,
        "sex": "male",
        "age": 26,
        "height": 180.0,
        "weight": 80.0,
        "fitness_level": "intermediate",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 4,
        "minimum_budget": 60.0,
        "maximum_budget": 200.0,
    })
    regen_data = r_regen.json()
    regen_adapt = regen_data.get("adaptation", {})
    regen_warnings = regen_data.get("warnings", [])
    regen_ex_keys = [
        (ex["exercise_id"], (ex.get("body_region") or "upper").lower())
        for d in regen_data["workout"]["days"]
        for ex in d["exercises"]
    ]

    target_key = (target_ex_id, target_ex_region)
    ex_excluded = target_key not in regen_ex_keys
    has_sub = len(regen_adapt.get("substitutions_made", [])) > 0
    has_warning = any("pain" in w.lower() or "discomfort" in w.lower() or "blocked" in w.lower() for w in regen_warnings)
    ml_override = regen_data.get("progression", {}).get("safety_override") is True or "DELOAD" in regen_data.get("progression", {}).get("action", "")

    log_test("Test E: Blocked Exercise Excluded from Prescribed Routine", ex_excluded, f"Target ({target_ex_region}:{target_ex_id}) '{target_ex_name}' not in new routine")
    if ex_excluded: total_passed += 1
    else: total_failed += 1

    log_test("Test E: Biomechanical Safe Alternative Substituted", has_sub, f"Substitutions count: {len(regen_adapt.get('substitutions_made', []))}")
    if has_sub: total_passed += 1
    else: total_failed += 1

    log_test("Test E: Safety Warning Emitted in Response", has_warning, f"Warnings count: {len(regen_warnings)}")
    if has_warning: total_passed += 1
    else: total_failed += 1

    log_test("Test E: ML Progression Respects Safety Override", ml_override, f"Safety Override: {regen_data.get('progression', {}).get('safety_override')}, Action: {regen_data.get('progression', {}).get('action')}")
    if ml_override: total_passed += 1
    else: total_failed += 1

    # -------------------------------------------------------------------------
    # 7. Test F — Invalid Inputs & Frontend/Backend Validation
    # -------------------------------------------------------------------------
    print("\n--- 7. Test F: Invalid Input Validation & Readable Errors ---")
    invalid_cases = [
        ("Negative weight (-10 kg)", {"user_id": "inv_1", "height": 175, "weight": -10, "sex": "male", "age": 25, "fitness_level": "beginner", "goal": "bulking", "training_days": 4, "meals_per_day": 3}),
        ("Impossible height (450 cm)", {"user_id": "inv_2", "height": 450, "weight": 70, "sex": "male", "age": 25, "fitness_level": "beginner", "goal": "bulking", "training_days": 4, "meals_per_day": 3}),
        ("Invalid age (150 yrs)", {"user_id": "inv_3", "height": 175, "weight": 70, "sex": "male", "age": 150, "fitness_level": "beginner", "goal": "bulking", "training_days": 4, "meals_per_day": 3}),
        ("Invalid training days (7 days)", {"user_id": "inv_4", "height": 175, "weight": 70, "sex": "male", "age": 25, "fitness_level": "beginner", "goal": "bulking", "training_days": 7, "meals_per_day": 3}),
        ("Invalid meals (8 meals)", {"user_id": "inv_5", "height": 175, "weight": 70, "sex": "male", "age": 25, "fitness_level": "beginner", "goal": "bulking", "training_days": 4, "meals_per_day": 8}),
        ("Min budget > Max budget", {"user_id": "inv_6", "height": 175, "weight": 70, "sex": "male", "age": 25, "fitness_level": "beginner", "goal": "bulking", "training_days": 4, "meals_per_day": 3, "minimum_budget": 300, "maximum_budget": 100}),
    ]

    for label, bad_payload in invalid_cases:
        r_inv = client.post("/api/v1/recommendation", json=bad_payload)
        is_422 = r_inv.status_code == 422
        log_test(f"Test F: {label} -> HTTP 422", is_422, f"Status: {r_inv.status_code}")
        if is_422: total_passed += 1
        else: total_failed += 1

    # -------------------------------------------------------------------------
    # 8. Test G — Phase 9 Smart Food Replacement System Validation
    # -------------------------------------------------------------------------
    print("\n--- 8. Test G: Smart Food Replacement & Dynamic Portioning ---")
    # Valid replacement request
    rep_req = {
        "user_id": "test_athlete_01",
        "food_id": 1,
        "quantity_g": 100.0,
        "meal_name": "Breakfast",
        "maximum_budget": 200.0,
        "limit": 4
    }
    r_rep = client.post("/api/v1/nutrition/food-replacements", json=rep_req)
    rep_pass = r_rep.status_code == 200
    rep_data = r_rep.json() if rep_pass else {}
    alts = rep_data.get("alternatives", [])
    has_alts = len(alts) > 0
    # Original excluded
    orig_excluded = all(a.get("food_id") != 1 for a in alts)
    # Dynamic portion scaling verified
    portions_differ = any(abs(a.get("quantity_g", 100.0) - 100.0) > 1.0 for a in alts)

    log_test("Test G: POST /api/v1/nutrition/food-replacements HTTP 200", rep_pass and has_alts, f"Alternatives count: {len(alts)}")
    if rep_pass and has_alts: total_passed += 1
    else: total_failed += 1

    log_test("Test G: Original Food Excluded from Candidates", orig_excluded, f"Candidate IDs: {[a.get('food_id') for a in alts]}")
    if orig_excluded: total_passed += 1
    else: total_failed += 1

    log_test("Test G: Dynamic Portion Scaling Active", portions_differ, f"Sample portions: {[round(a.get('quantity_g', 0), 1) for a in alts]}")
    if portions_differ: total_passed += 1
    else: total_failed += 1

    # Invalid food ID -> 404
    r_404 = client.post("/api/v1/nutrition/food-replacements", json={"user_id": "u", "food_id": 999999, "quantity_g": 100})
    is_404 = r_404.status_code == 404
    log_test("Test G: Non-existent Food ID -> HTTP 404", is_404, f"Status: {r_404.status_code}")
    if is_404: total_passed += 1
    else: total_failed += 1

    # Malformed request -> 422
    r_422 = client.post("/api/v1/nutrition/food-replacements", json={"user_id": "u", "food_id": -5})
    is_422 = r_422.status_code == 422
    log_test("Test G: Invalid/Malformed Payload -> HTTP 422", is_422, f"Status: {r_422.status_code}")
    if is_422: total_passed += 1
    else: total_failed += 1

    print("\n" + "=" * 70)
    print(f"Summary: {total_passed} Passed / {total_failed} Failed out of {total_passed + total_failed} Tests")
    print("=" * 70)

    return total_failed == 0

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

