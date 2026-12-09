"""Comprehensive UI Contract & End-to-End Integration Tests for Phase 9C.

Validates the full API and frontend contracts for the Smart Adaptive Gym & Nutrition Recommendation System:
1. Recommendation payload and UI-bound structures
2. 4-day Upper/Lower anatomical rotation response
3. 3-day Push/Pull/Legs (PPL) response
4. Nutrition data completeness & serving weights
5. Food replacement query endpoint (/nutrition/replace)
6. Food replacement application endpoint (/nutrition/replace/apply)
7. Exercise target area taxonomy mapping
8. Weekly anatomical workout coverage
9. Diversity & quality metrics across nutrition and workouts
10. Machine-to-Dumbbell alternative exercises
11. ML progression data schema & confidence
12. Safety response hierarchy & pain blocking
13. Invalid input handling (HTTP 422 / 404)
14. Resilience to missing/null optional fields
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api import app, default_repository, default_replacement_service
from app.feedback_system import InMemoryFeedbackRepository, UserPreferenceLearner
from app.schemas import (
    ApplyReplacementRequest,
    ApplyReplacementResponse,
    FoodReplacementRequest,
    FoodReplacementResponse,
    RecommendationRequest,
    RecommendationResponse,
    WorkoutFeedbackInput,
)
from app.workout_engine import ExerciseDataLoader


@pytest.fixture
def client() -> TestClient:
    """FastAPI TestClient instance."""
    return TestClient(app)


# ==============================================================================
# 1. Recommendation Payload & Contract
# ==============================================================================

def test_recommendation_payload_contract(client: TestClient) -> None:
    """Verify that unified recommendation endpoint returns valid schema expected by UI."""
    payload = {
        "user_id": "phase9c_test_user_01",
        "height": 179.0,
        "weight": 65.0,
        "age": 22,
        "sex": "male",
        "fitness_level": "beginner",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 3,
        "minimum_budget": 50.0,
        "maximum_budget": 200.0,
        "currency": "EGP",
    }
    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200, f"Expected 200 OK, got {response.status_code}: {response.text}"

    data = response.json()
    assert "assessment" in data
    assert "nutrition" in data
    assert "workout" in data
    assert "adaptation" in data
    assert "progression" in data
    assert "metadata" in data

    # Verify Biometric Assessment
    asmt = data["assessment"]
    assert asmt["bmi"] > 0
    assert asmt["bmi_category"] in ["Underweight", "Normal", "Overweight", "Obese"]
    assert asmt["bmr_kcal"] > 0
    assert asmt["tdee_kcal"] > 0
    assert asmt["target_calories"] > 0
    assert asmt["protein_g"] > 0
    assert asmt["carbs_g"] > 0
    assert asmt["fat_g"] > 0


# ==============================================================================
# 2. 4-Day Upper/Lower Split & Rotation
# ==============================================================================

def test_four_day_upper_lower_response(client: TestClient) -> None:
    """Verify 4-day beginner bulking profile generates Upper A, Lower A, Upper B, Lower B."""
    payload = {
        "user_id": "demo_athlete_01",
        "height": 179.0,
        "weight": 65.0,
        "age": 22,
        "sex": "male",
        "fitness_level": "beginner",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 3,
        "minimum_budget": 50.0,
        "maximum_budget": 200.0,
    }
    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200
    data = response.json()
    workout = data["workout"]

    assert workout["training_days"] == 4
    assert len(workout["days"]) == 4

    day_names = [d["day_name"] for d in workout["days"]]
    assert "Upper A" in day_names[0]
    assert "Lower A" in day_names[1]
    assert "Upper B" in day_names[2]
    assert "Lower B" in day_names[3]

    # Upper A vs Upper B Target Area Rotation Verification
    upper_a_areas = {ex["target_area"] for ex in workout["days"][0]["exercises"]}
    upper_b_areas = {ex["target_area"] for ex in workout["days"][2]["exercises"]}

    assert "Upper Chest" in upper_a_areas or "Lats" in upper_a_areas
    assert "Mid Chest" in upper_b_areas or "Lower Chest" in upper_b_areas or "Rear Delts" in upper_b_areas


# ==============================================================================
# 3. 3-Day Push/Pull/Legs Split
# ==============================================================================

def test_three_day_ppl_response(client: TestClient) -> None:
    """Verify 3-day intermediate maintenance profile generates Push, Pull, Legs."""
    payload = {
        "user_id": "demo_athlete_02",
        "height": 175.0,
        "weight": 75.0,
        "age": 25,
        "sex": "male",
        "fitness_level": "intermediate",
        "goal": "maintenance",
        "training_days": 3,
        "meals_per_day": 4,
        "minimum_budget": 60.0,
        "maximum_budget": 250.0,
    }
    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200
    data = response.json()
    workout = data["workout"]

    assert workout["training_days"] == 3
    assert len(workout["days"]) == 3
    assert "Push/Pull/Legs" in workout["split_type"]

    day_names = [d["day_name"] for d in workout["days"]]
    assert day_names == ["Push", "Pull", "Legs"]

    # Verify anatomical allocations
    push_muscles = workout["days"][0]["target_muscles"]
    pull_muscles = workout["days"][1]["target_muscles"]
    legs_muscles = workout["days"][2]["target_muscles"]

    assert any("Chest" in m for m in push_muscles)
    assert any("Back" in m for m in pull_muscles)
    assert any("Quads" in m or "Hamstrings" in m or "Legs" in m for m in legs_muscles)


# ==============================================================================
# 4. Nutrition Data Completeness
# ==============================================================================

def test_nutrition_data_completeness(client: TestClient) -> None:
    """Verify that nutrition plan provides calories, macros, gram weights, and costs."""
    payload = {
        "user_id": "phase9c_nut_user",
        "height": 175.0,
        "weight": 70.0,
        "age": 24,
        "sex": "male",
        "fitness_level": "intermediate",
        "goal": "maintenance",
        "training_days": 4,
        "meals_per_day": 3,
        "minimum_budget": 60.0,
        "maximum_budget": 200.0,
    }
    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200
    nut = response.json()["nutrition"]

    assert nut["actual_calories"] > 0
    assert nut["actual_protein_g"] > 0
    assert nut["actual_carbs_g"] > 0
    assert nut["actual_fat_g"] > 0
    assert nut["actual_daily_cost"] >= 0.0
    assert len(nut["meals"]) == 3

    for meal in nut["meals"]:
        assert len(meal["foods"]) > 0
        assert meal["meal_calories"] > 0
        for food in meal["foods"]:
            assert food["food_id"] >= 1
            assert len(food["food_name"]) > 0
            assert food["calories"] > 0
            assert food["protein_g"] >= 0
            assert food["carbs_g"] >= 0
            assert food["fat_g"] >= 0
            # Gram weights must be populated
            assert food["serving_weight_g"] is not None
            assert food["serving_weight_g"] > 0


# ==============================================================================
# 5. Food Replacement Query Endpoint
# ==============================================================================

def test_food_replacement_query_endpoint(client: TestClient) -> None:
    """Verify POST /api/v1/nutrition/replace returns ranked alternatives with dynamic portions."""
    # Test replacing boiled eggs (ID 2 in authoritative Egyptian database)
    request_payload = {
        "user_id": "test_user_replace",
        "food_id": 2,
        "quantity_g": 105.0,
        "quantity": 1.0,
        "meal_name": "Breakfast",
        "current_meal_foods": [2, 1],
        "daily_foods_used": [2, 1, 10, 25],
        "maximum_budget": 200.0,
        "limit": 5,
    }
    response = client.post("/api/v1/nutrition/replace", json=request_payload)
    assert response.status_code == 200
    data = response.json()

    assert "original_food" in data
    assert data["original_food"]["food_id"] == 2
    assert "alternatives" in data
    assert len(data["alternatives"]) > 0

    # Inspect top alternative
    top = data["alternatives"][0]
    assert top["food_id"] != 2
    assert top["quantity_g"] > 0
    assert top["serving_quantity"] > 0
    assert top["calories"] > 0
    assert top["similarity_score"] > 0.0
    assert top["nutrition_distance"] >= 0.0


# ==============================================================================
# 6. Food Replacement Application Endpoint
# ==============================================================================

def test_food_replacement_application_endpoint(client: TestClient) -> None:
    """Verify POST /api/v1/nutrition/replace/apply updates the plan and recalculates totals."""
    # First generate a baseline plan
    rec_payload = {
        "user_id": "test_apply_user",
        "height": 175.0,
        "weight": 70.0,
        "age": 23,
        "sex": "male",
        "fitness_level": "beginner",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 3,
        "minimum_budget": 50.0,
        "maximum_budget": 200.0,
    }
    rec_resp = client.post("/api/v1/recommendation", json=rec_payload)
    assert rec_resp.status_code == 200
    initial_nut = rec_resp.json()["nutrition"]

    # Pick the first food from the first meal
    target_meal = initial_nut["meals"][0]
    target_food = target_meal["foods"][0]
    original_food_id = target_food["food_id"]
    meal_name = target_meal["meal_name"]

    # Query replacements
    query_payload = {
        "user_id": "test_apply_user",
        "food_id": original_food_id,
        "quantity_g": target_food["serving_weight_g"],
        "quantity": target_food["quantity"],
        "meal_name": meal_name,
        "limit": 3,
    }
    repl_resp = client.post("/api/v1/nutrition/replace", json=query_payload)
    assert repl_resp.status_code == 200
    candidates = repl_resp.json()["alternatives"]
    assert len(candidates) > 0
    chosen_candidate = candidates[0]

    # Apply replacement
    apply_payload = {
        "nutrition_plan": initial_nut,
        "meal_name": meal_name,
        "original_food_id": original_food_id,
        "replacement_food_id": chosen_candidate["food_id"],
        "replacement_quantity": chosen_candidate["serving_quantity"],
        "replacement_quantity_g": chosen_candidate["quantity_g"],
    }
    apply_resp = client.post("/api/v1/nutrition/replace/apply", json=apply_payload)
    assert apply_resp.status_code == 200
    apply_data = apply_resp.json()

    assert apply_data["success"] is True
    updated_plan = apply_data["updated_plan"]

    # Verify original food is gone from target meal and replacement is present
    updated_meal = next(m for m in updated_plan["meals"] if m["meal_name"] == meal_name)
    updated_food_ids = [f["food_id"] for f in updated_meal["foods"]]
    assert original_food_id not in updated_food_ids
    assert chosen_candidate["food_id"] in updated_food_ids

    # Verify total daily calories and cost recalculated
    assert updated_plan["actual_calories"] > 0
    assert updated_plan["actual_daily_cost"] >= 0.0


# ==============================================================================
# 7. Workout Target Areas Taxonomy
# ==============================================================================

def test_workout_target_areas_taxonomy(client: TestClient) -> None:
    """Verify all exercises in the generated plan have valid target areas."""
    payload = {
        "user_id": "test_taxonomy_user",
        "height": 180.0,
        "weight": 75.0,
        "age": 26,
        "sex": "male",
        "fitness_level": "intermediate",
        "goal": "maintenance",
        "training_days": 4,
        "meals_per_day": 4,
        "minimum_budget": 60.0,
        "maximum_budget": 200.0,
    }
    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200
    workout = response.json()["workout"]

    valid_areas = {
        "Upper Chest", "Mid Chest", "Lower Chest", "Lats", "Mid Back", "Upper Back",
        "Rear Delts", "Lower Back", "Front Delts", "Lateral Delts", "Traps",
        "Biceps Long Head", "Biceps Short Head", "Brachialis/Forearms",
        "Triceps Long Head", "Triceps Lateral/Medial", "Abs & Core",
        "Quads", "Hamstrings", "Glutes", "Calves", "Adductors", "Abductors",
    }

    for day in workout["days"]:
        for ex in day["exercises"]:
            assert ex["target_area"], f"Exercise {ex['exercise_name']} missing target_area"
            assert ex["target_area"] in valid_areas, f"Unknown target area: {ex['target_area']}"


# ==============================================================================
# 8. Weekly Coverage Metrics
# ==============================================================================

def test_weekly_coverage_metrics(client: TestClient) -> None:
    """Verify weekly workout coverage scores and target area coverage maps."""
    payload = {
        "user_id": "test_coverage_user",
        "height": 178.0,
        "weight": 72.0,
        "age": 23,
        "sex": "male",
        "fitness_level": "beginner",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 3,
        "minimum_budget": 50.0,
        "maximum_budget": 200.0,
    }
    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200
    workout = response.json()["workout"]

    assert workout["target_area_coverage_score"] is not None
    assert 0.0 <= workout["target_area_coverage_score"] <= 1.0
    assert workout["target_area_coverage_score"] >= 0.70

    assert workout["weekly_target_area_count"] is not None
    assert workout["weekly_target_area_count"] >= 12


# ==============================================================================
# 9. Diversity Scores Across Nutrition and Workouts
# ==============================================================================

def test_diversity_metrics(client: TestClient) -> None:
    """Verify diversity scores are exposed on both nutrition and workout plans."""
    payload = {
        "user_id": "test_diversity_user",
        "height": 170.0,
        "weight": 68.0,
        "age": 28,
        "sex": "female",
        "fitness_level": "intermediate",
        "goal": "maintenance",
        "training_days": 4,
        "meals_per_day": 4,
        "minimum_budget": 60.0,
        "maximum_budget": 220.0,
    }
    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200
    data = response.json()

    # Workout diversity
    workout = data["workout"]
    assert workout["diversity_score"] is not None
    assert workout["diversity_score"] >= 0.80
    assert workout["target_area_diversity_score"] is not None
    assert workout["muscle_group_balance_score"] is not None

    # Nutrition diversity
    nut = data["nutrition"]
    assert nut["diversity_score"] is not None
    assert 0.0 <= nut["diversity_score"] <= 1.0


# ==============================================================================
# 10. Machine Equipment Preference & Dumbbell Alternatives
# ==============================================================================

def test_machine_preference_and_dumbbell_alternatives(client: TestClient) -> None:
    """Verify beginner machine preference and presence of dumbbell fallbacks."""
    payload = {
        "user_id": "test_beginner_equip_user",
        "height": 179.0,
        "weight": 65.0,
        "age": 22,
        "sex": "male",
        "fitness_level": "beginner",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 3,
        "minimum_budget": 50.0,
        "maximum_budget": 200.0,
    }
    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200
    workout = response.json()["workout"]

    machine_count = 0
    total_exercises = 0
    has_fallback = False

    for day in workout["days"]:
        for ex in day["exercises"]:
            total_exercises += 1
            if "machine" in ex["equipment"].lower():
                machine_count += 1
                if ex.get("fallback_exercise") or ex.get("alternative_exercise_id"):
                    has_fallback = True

    # Beginner receives strong machine representation
    assert machine_count > 0
    assert machine_count / total_exercises >= 0.50
    # Must have fallback dumbbell options
    assert has_fallback is True


# ==============================================================================
# 11. ML Progression Prediction
# ==============================================================================

def test_ml_progression_data(client: TestClient) -> None:
    """Verify progression recommendation data matches UI expectations."""
    payload = {
        "user_id": "test_ml_user",
        "height": 175.0,
        "weight": 70.0,
        "age": 25,
        "sex": "male",
        "fitness_level": "intermediate",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 3,
        "minimum_budget": 50.0,
        "maximum_budget": 200.0,
    }
    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200
    prog = response.json()["progression"]

    assert prog["action"] in ["INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD"]
    assert 0.0 <= prog["confidence"] <= 1.0
    assert len(prog["probabilities"]) == 4
    for action in ["INCREASE_LOAD", "INCREASE_REPS", "MAINTAIN", "DELOAD"]:
        assert action in prog["probabilities"]
    assert len(prog["explanation"]) > 0


# ==============================================================================
# 12. Safety Response & Joint Pain Blocking
# ==============================================================================

def test_safety_response_hierarchy(client: TestClient) -> None:
    """Verify that reporting pain blocks the exercise and forces substitution."""
    user_id = "safety_test_user_phase9c"

    # Submit feedback with joint pain
    feedback_payload = {
        "user_id": user_id,
        "exercise_id": 1,
        "body_region": "upper",
        "weight_lifted": 20.0,
        "reps_done": 6,
        "sets_done": 2,
        "rpe": 9.5,
        "difficulty": "hard",
        "pain_discomfort": True,
        "liked_exercise": False,
        "completed": False,
    }
    fb_resp = client.post("/api/v1/feedback/workout", json=feedback_payload)
    assert fb_resp.status_code == 200
    fb_data = fb_resp.json()
    assert fb_data["safety_status"] == "BLOCKED"
    assert "BLOCK" in fb_data["adaptive_action"]

    # Verify user profile shows blocked exercise
    pref_resp = client.get(f"/api/v1/preferences/user/{user_id}")
    assert pref_resp.status_code == 200
    pref_data = pref_resp.json()
    assert "upper:1" in pref_data["exercise_preferences"]
    assert pref_data["exercise_preferences"]["upper:1"]["safety_status"] == "BLOCKED"

    # Now request new recommendation and verify exercise 1 is excluded
    rec_payload = {
        "user_id": user_id,
        "height": 178.0,
        "weight": 70.0,
        "age": 24,
        "sex": "male",
        "fitness_level": "beginner",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 3,
        "minimum_budget": 50.0,
        "maximum_budget": 200.0,
    }
    rec_resp = client.post("/api/v1/recommendation", json=rec_payload)
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()

    # Blocked exercises list must contain upper:1
    assert "upper:1" in rec_data["adaptation"]["blocked_exercises"]

    # Exercise ID 1 must be strictly absent from all workout days
    for day in rec_data["workout"]["days"]:
        for ex in day["exercises"]:
            if ex["body_region"] == "upper":
                assert ex["exercise_id"] != 1


# ==============================================================================
# 13. Invalid Input Handling
# ==============================================================================

def test_invalid_input_handling(client: TestClient) -> None:
    """Verify that malformed payloads return structured HTTP 422 errors."""
    # Negative weight
    resp_neg_weight = client.post(
        "/api/v1/recommendation",
        json={"user_id": "u", "height": 175, "weight": -5, "age": 22, "sex": "male", "fitness_level": "beginner", "goal": "bulking", "training_days": 4},
    )
    assert resp_neg_weight.status_code == 422

    # Zero height
    resp_zero_height = client.post(
        "/api/v1/recommendation",
        json={"user_id": "u", "height": 0, "weight": 70, "age": 22, "sex": "male", "fitness_level": "beginner", "goal": "bulking", "training_days": 4},
    )
    assert resp_zero_height.status_code == 422

    # Non-existent food ID replacement
    resp_bad_food = client.post(
        "/api/v1/nutrition/replace",
        json={"user_id": "u", "food_id": 99999, "quantity": 1.0},
    )
    assert resp_bad_food.status_code in [404, 400]


# ==============================================================================
# 14. Missing or Null Optional Fields
# ==============================================================================

def test_optional_fields_resilience(client: TestClient) -> None:
    """Verify recommendation succeeds with minimal required fields."""
    minimal_payload = {
        "user_id": "minimal_user",
        "height": 170.0,
        "weight": 60.0,
        "age": 21,
        "sex": "female",
        "fitness_level": "beginner",
        "goal": "bulking",
        "training_days": 3,
    }
    response = client.post("/api/v1/recommendation", json=minimal_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["assessment"]["target_calories"] > 0
    assert len(data["nutrition"]["meals"]) >= 3
    assert len(data["workout"]["days"]) == 3
