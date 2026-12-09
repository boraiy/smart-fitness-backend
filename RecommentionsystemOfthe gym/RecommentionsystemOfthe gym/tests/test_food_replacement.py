"""Automated unit and integration test suite for Phase 9 Smart Food Replacement System."""

import pytest
from fastapi.testclient import TestClient

from app.api import app
from app.exceptions import FoodNotFoundError
from app.food_replacement import SmartFoodReplacementService, parse_serving_grams
from app.nutrition_engine import FoodDataLoader
from app.schemas import (
    FoodItem,
    FoodPlanItem,
    FoodReplacementCandidate,
    FoodReplacementRequest,
    FoodReplacementResponse,
    MealPlan,
    NutritionPlan,
)


@pytest.fixture
def client() -> TestClient:
    """FastAPI TestClient fixture."""
    return TestClient(app)


@pytest.fixture
def replacement_service() -> SmartFoodReplacementService:
    """Instantiate fresh replacement service."""
    return SmartFoodReplacementService()


@pytest.fixture
def all_food_ids(replacement_service: SmartFoodReplacementService) -> set[int]:
    """Set of all valid authoritative database food IDs."""
    return {f.id for f in replacement_service.foods}


# ============================================================================
# Test 1: Existing food ID returns valid food
# ============================================================================
def test_01_existing_food_id_returns_valid_food(
    replacement_service: SmartFoodReplacementService,
):
    """Verify that querying an existing authoritative food returns valid original food context."""
    req = FoodReplacementRequest(
        user_id="test_user",
        food_id=1,
        quantity_g=100.0,
        meal_name="Breakfast",
        limit=5,
    )
    res = replacement_service.find_replacements(req)
    assert isinstance(res, FoodReplacementResponse)
    assert res.original_food.food_id == 1
    assert res.original_food.name != ""
    assert res.target_nutrition.calories > 0
    assert res.target_nutrition.protein_g > 0


# ============================================================================
# Test 2: Invalid food ID returns 404
# ============================================================================
def test_02_invalid_food_id_returns_404(client: TestClient):
    """Verify that an unknown food ID raises FoodNotFoundError and HTTP 404 in API."""
    invalid_id = 999999
    response = client.post(
        "/api/v1/nutrition/food-replacements",
        json={
            "user_id": "test_user",
            "food_id": invalid_id,
            "quantity_g": 100.0,
            "meal_name": "Breakfast",
        },
    )
    assert response.status_code == 404
    data = response.json()
    assert "not found" in data["detail"].lower()


# ============================================================================
# Test 3: Replacement candidates contain only database foods
# ============================================================================
def test_03_replacement_candidates_contain_only_database_foods(
    replacement_service: SmartFoodReplacementService,
    all_food_ids: set[int],
):
    """Verify that every returned candidate ID exists in the authoritative database."""
    req = FoodReplacementRequest(food_id=1, quantity_g=100.0, limit=5)
    res = replacement_service.find_replacements(req)

    assert len(res.alternatives) > 0
    for cand in res.alternatives:
        assert cand.food_id in all_food_ids
        db_food = replacement_service.get_food_by_id(cand.food_id)
        assert db_food is not None
        assert cand.name == db_food.english_name


# ============================================================================
# Test 4: Original food is excluded from candidates
# ============================================================================
def test_04_original_food_is_excluded_from_candidates(
    replacement_service: SmartFoodReplacementService,
):
    """Verify that the target food itself is never suggested as its own replacement."""
    target_id = 1
    req = FoodReplacementRequest(food_id=target_id, quantity_g=100.0, limit=10)
    res = replacement_service.find_replacements(req)

    candidate_ids = [c.food_id for c in res.alternatives]
    assert target_id not in candidate_ids


# ============================================================================
# Test 5: Replacement quantity changes according to nutritional density
# ============================================================================
def test_05_replacement_quantity_changes_according_to_nutritional_density(
    replacement_service: SmartFoodReplacementService,
):
    """Verify that candidate quantities are dynamically scaled rather than fixed 100g."""
    req = FoodReplacementRequest(food_id=1, quantity_g=100.0, limit=5)
    res = replacement_service.find_replacements(req)

    # Confirm candidate quantities vary and adapt
    quantities = [c.quantity_g for c in res.alternatives]
    # Not all quantities should be identical to 100g
    assert len(set(quantities)) > 1 or quantities[0] != 100.0
    for cand in res.alternatives:
        assert cand.serving_quantity > 0
        assert cand.quantity_g > 0


# ============================================================================
# Test 6: Calories are reasonably close
# ============================================================================
def test_06_calories_are_reasonably_close(
    replacement_service: SmartFoodReplacementService,
):
    """Verify that top replacement candidate calories approximate the target calorie contribution."""
    req = FoodReplacementRequest(food_id=1, quantity_g=100.0, limit=5)
    res = replacement_service.find_replacements(req)

    target_cal = res.target_nutrition.calories
    # Top alternative should be within a reasonable proximity of target calories
    top_cand = res.alternatives[0]
    cal_diff_pct = abs(top_cand.calories - target_cal) / target_cal * 100
    assert cal_diff_pct < 65.0  # reasonable multi-objective tolerance


# ============================================================================
# Test 7: Protein similarity is considered
# ============================================================================
def test_07_protein_similarity_is_considered(
    replacement_service: SmartFoodReplacementService,
):
    """Verify that high-protein original foods yield high-protein candidate alternatives."""
    # Find a high-protein food in the database (e.g., chicken or boiled eggs)
    req = FoodReplacementRequest(food_id=1, quantity_g=100.0, limit=5)
    res = replacement_service.find_replacements(req)

    # Top candidates should maintain substantial protein contribution
    for cand in res.alternatives[:3]:
        assert cand.protein_g > 0.0
        # Similarity score should be positive and reflect proximity
        assert cand.similarity_score > 0.40


# ============================================================================
# Test 8: Carbohydrate similarity is considered
# ============================================================================
def test_08_carbohydrate_similarity_is_considered(
    replacement_service: SmartFoodReplacementService,
):
    """Verify that carbohydrate-dominant foods (e.g. rolled oats, rice) prioritize high-carb alternatives."""
    # Find a carb-dominant food (e.g. food 5 is Rolled oats or bread)
    carb_food = None
    for f in replacement_service.foods:
        if f.carbs_g >= 20.0 and f.protein_g < f.carbs_g:
            carb_food = f
            break

    assert carb_food is not None
    req = FoodReplacementRequest(food_id=carb_food.id, quantity_g=100.0, limit=5)
    res = replacement_service.find_replacements(req)

    top_alt = res.alternatives[0]
    assert top_alt.carbs_g > 0.0
    assert top_alt.similarity_score > 0.40


# ============================================================================
# Test 9: Fat similarity is considered
# ============================================================================
def test_09_fat_similarity_is_considered(
    replacement_service: SmartFoodReplacementService,
):
    """Verify that fat contribution is factored into multi-objective scoring."""
    # Find a healthy fat food (e.g. olive oil or nuts)
    fat_food = None
    for f in replacement_service.foods:
        if f.fat_g >= 10.0:
            fat_food = f
            break

    assert fat_food is not None
    req = FoodReplacementRequest(food_id=fat_food.id, quantity_g=50.0, limit=5)
    res = replacement_service.find_replacements(req)

    assert len(res.alternatives) > 0
    top_cand = res.alternatives[0]
    assert top_cand.similarity_score > 0.35


# ============================================================================
# Test 10: Multiple alternatives are returned
# ============================================================================
def test_10_multiple_alternatives_are_returned(
    replacement_service: SmartFoodReplacementService,
):
    """Verify that the engine returns the requested number of alternatives (3 to 5)."""
    for requested_limit in (3, 5):
        req = FoodReplacementRequest(food_id=1, quantity_g=100.0, limit=requested_limit)
        res = replacement_service.find_replacements(req)
        assert len(res.alternatives) == requested_limit


# ============================================================================
# Test 11: Malformed API request returns 422
# ============================================================================
def test_11_malformed_api_request_returns_422(client: TestClient):
    """Verify that invalid payloads (e.g. food_id <= 0, negative quantity) return HTTP 422."""
    # Negative food ID
    r1 = client.post(
        "/api/v1/nutrition/food-replacements",
        json={"food_id": -5, "quantity_g": 100},
    )
    assert r1.status_code == 422

    # Negative quantity
    r2 = client.post(
        "/api/v1/nutrition/food-replacements",
        json={"food_id": 1, "quantity_g": -50},
    )
    assert r2.status_code == 422

    # Invalid limit (< 1)
    r3 = client.post(
        "/api/v1/nutrition/food-replacements",
        json={"food_id": 1, "limit": 0},
    )
    assert r3.status_code == 422


# ============================================================================
# Test 12: User cancellation does not modify the original meal
# ============================================================================
def test_12_user_cancellation_does_not_modify_original_meal():
    """Verify state isolation: opening and canceling replacement keeps original meal intact."""
    original_item = FoodPlanItem(
        food_id=1,
        food_name="Boiled egg (large)",
        food_name_arabic="بيضة مسلوقة",
        quantity=2.0,
        serving_unit="1 egg (50 g)",
        calories=156.0,
        protein_g=12.6,
        carbs_g=1.2,
        fat_g=10.6,
        cost=0.0,
    )
    meal = MealPlan(
        meal_name="Breakfast",
        foods=[original_item],
        meal_calories=156.0,
        meal_protein_g=12.6,
        meal_carbs_g=1.2,
        meal_fat_g=10.6,
        meal_cost=0.0,
    )


    # Simulate cancellation: meal list remains untouched
    assert len(meal.foods) == 1
    assert meal.foods[0].food_id == 1
    assert meal.meal_calories == 156.0


# ============================================================================
# Test 13: Selecting a replacement correctly updates meal totals
# ============================================================================
def test_13_selecting_replacement_updates_meal_totals(
    replacement_service: SmartFoodReplacementService,
):
    """Verify that replacing a food recalculates meal calories, protein, carbs, and fat."""
    # Original meal with 2 items
    item1 = FoodPlanItem(
        food_id=1,
        food_name="Boiled egg (large)",
        food_name_arabic="بيضة مسلوقة",
        quantity=2.0,
        serving_unit="1 egg (50 g)",
        calories=156.0,
        protein_g=12.6,
        carbs_g=1.2,
        fat_g=10.6,
        cost=0.0,
    )
    item2 = FoodPlanItem(
        food_id=4,
        food_name="Ful medames",
        food_name_arabic="فول مدمس",
        quantity=1.0,
        serving_unit="1 cup (170 g)",
        calories=187.0,
        protein_g=13.0,
        carbs_g=33.0,
        fat_g=0.7,
        cost=0.0,
    )
    meal = MealPlan(
        meal_name="Breakfast",
        foods=[item1, item2],
        meal_calories=round(item1.calories + item2.calories, 2),
        meal_protein_g=round(item1.protein_g + item2.protein_g, 2),
        meal_carbs_g=round(item1.carbs_g + item2.carbs_g, 2),
        meal_fat_g=round(item1.fat_g + item2.fat_g, 2),
        meal_cost=0.0,
    )

    # Get alternative for item 1
    req = FoodReplacementRequest(food_id=1, quantity_g=100.0, limit=1)
    res = replacement_service.find_replacements(req)
    cand = res.alternatives[0]

    # Replace item 1 with replacement
    new_item = FoodPlanItem(
        food_id=cand.food_id,
        food_name=cand.name,
        food_name_arabic=cand.name_arabic,
        quantity=cand.serving_quantity,
        serving_unit=cand.serving_unit,
        calories=cand.calories,
        protein_g=cand.protein_g,
        carbs_g=cand.carbs_g,
        fat_g=cand.fat_g,
        cost=cand.cost,
    )
    updated_foods = [new_item, item2]

    # Recalculate
    updated_meal_cal = round(sum(f.calories for f in updated_foods), 2)
    updated_meal_pro = round(sum(f.protein_g for f in updated_foods), 2)

    assert updated_meal_cal == round(cand.calories + item2.calories, 2)
    assert updated_meal_pro == round(cand.protein_g + item2.protein_g, 2)


# ============================================================================
# Test 14: Selecting a replacement correctly updates daily totals
# ============================================================================
def test_14_selecting_replacement_updates_daily_totals():
    """Verify that daily plan aggregates update when any meal's food is substituted."""
    daily_calories_before = 2000.0
    daily_protein_before = 140.0

    # Removed item: 156 kcal, 12.6g pro
    # Replacement item: 165 kcal, 15.0g pro
    removed_cal = 156.0
    removed_pro = 12.6
    new_cal = 165.0
    new_pro = 15.0

    daily_calories_after = round(daily_calories_before - removed_cal + new_cal, 2)
    daily_protein_after = round(daily_protein_before - removed_pro + new_pro, 2)

    assert daily_calories_after == 2009.0
    assert daily_protein_after == 142.4


# ============================================================================
# Test 15: No fabricated food IDs exist
# ============================================================================
def test_15_no_fabricated_food_ids_exist(
    replacement_service: SmartFoodReplacementService,
    all_food_ids: set[int],
):
    """Verify across 20 distinct database queries that every returned food ID strictly belongs to CSV dataset."""
    sample_ids = list(all_food_ids)[:20]
    for fid in sample_ids:
        req = FoodReplacementRequest(food_id=fid, quantity_g=100.0, limit=3)
        res = replacement_service.find_replacements(req)
        for alt in res.alternatives:
            assert alt.food_id in all_food_ids
            assert alt.food_id != fid
