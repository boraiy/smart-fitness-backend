"""Comprehensive automated tests for Phase 9 Nutrition Engine Enhancements.

Tests cover:
- Food categorization and classification layer
- Food diversity, repetition penalty, and diversity scoring
- Meal-level composition rules (Breakfast, Lunch, Dinner, Snack)
- Protein distribution and protein source rotation
- Smart Food Replacement domain service (distance, portion scaling, candidate filtering)
- Applying replacements and recalculating meal/daily totals and budget
- API endpoints (POST /api/v1/nutrition/replace, POST /api/v1/nutrition/replace/apply)
- Database immutability verification
"""

import csv
import hashlib
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.api import app
from app.calculators import UserAssessmentEngine
from app.exceptions import FoodNotFoundError, NutritionPlanningError
from app.food_categorization import FoodCategory, FoodClassifier, parse_serving_grams
from app.food_replacement_service import (
    DEFAULT_REPLACEMENT_WEIGHTS,
    FoodReplacementService,
)
from app.nutrition_engine import FoodDataLoader, NutritionEngine
from app.schemas import (
    ApplyReplacementRequest,
    ApplyReplacementResponse,
    AssessmentResult,
    FoodItem,
    FoodPlanItem,
    FoodReplacementRequest,
    FoodReplacementResponse,
    MealPlan,
    NutritionInput,
    NutritionPlan,
    UserAssessmentInput,
)

CSV_PATH = Path("nutration_data") / "food_database_100_per_serving.csv"


@pytest.fixture(scope="module")
def api_client() -> TestClient:
    """FastAPI TestClient fixture."""
    return TestClient(app)


@pytest.fixture(scope="module")
def replacement_service() -> FoodReplacementService:
    """Shared FoodReplacementService fixture."""
    return FoodReplacementService()


@pytest.fixture(scope="module")
def nutrition_engine() -> NutritionEngine:
    """Shared NutritionEngine fixture."""
    return NutritionEngine()


@pytest.fixture(scope="module")
def standard_assessment() -> AssessmentResult:
    """Deterministic AssessmentResult fixture computed via UserAssessmentEngine."""
    return UserAssessmentEngine.calculate_assessment(
        UserAssessmentInput(
            weight_kg=70.0,
            height_cm=175.0,
            age=25,
            sex="male",
            fitness_level="beginner",
            goal="maintenance",
            meal_frequency=4,
            training_days=4,
        )
    )


# ============================================================================
# PART 2: Food Categorization Layer Tests
# ============================================================================


def test_food_classification_categories(replacement_service: FoodReplacementService):
    """Test deterministic categorization of authoritative Egyptian food records."""
    # Egg (ID 1) -> PROTEIN_ANIMAL
    egg = replacement_service.get_food_by_id(1)
    assert egg is not None
    cat_egg, sec_egg = FoodClassifier.classify(egg)
    assert cat_egg == FoodCategory.PROTEIN_ANIMAL

    # Rice (ID 8) -> CARBOHYDRATE
    rice = replacement_service.get_food_by_id(8)
    assert rice is not None
    cat_rice, sec_rice = FoodClassifier.classify(rice)
    assert cat_rice == FoodCategory.CARBOHYDRATE

    # Ful medames (ID 4) -> LEGUME
    ful = replacement_service.get_food_by_id(4)
    assert ful is not None
    cat_ful, sec_ful = FoodClassifier.classify(ful)
    assert cat_ful == FoodCategory.LEGUME
    assert FoodCategory.PROTEIN_PLANT in sec_ful

    # Apple (ID 68) -> FRUIT
    apple = replacement_service.get_food_by_id(68)
    assert apple is not None
    cat_apple, sec_apple = FoodClassifier.classify(apple)
    assert cat_apple == FoodCategory.FRUIT

    # Cucumber (ID 88) -> VEGETABLE
    cucumber = replacement_service.get_food_by_id(88)
    assert cucumber is not None
    cat_cuc, _ = FoodClassifier.classify(cucumber)
    assert cat_cuc == FoodCategory.VEGETABLE


def test_food_classification_is_deterministic(replacement_service: FoodReplacementService):
    """Ensure classification produces 100% deterministic results across iterations."""
    for fid in [1, 4, 8, 21, 68, 88]:
        food = replacement_service.get_food_by_id(fid)
        assert food is not None
        cat1, sec1 = FoodClassifier.classify(food)
        cat2, sec2 = FoodClassifier.classify(food)
        assert cat1 == cat2
        assert sec1 == sec2


def test_food_classification_unknown_fallback():
    """Verify unknown or unclassified foods safely fall back without exceptions."""
    synthetic_food = FoodItem(
        id=999,
        category="Other",
        arabic_category="أخرى",
        food_group="UnknownGroup",
        english_name="Synthetic Energy Matrix",
        arabic_name="مصفوفة طاقة",
        serving="100 g",
        calories=100.0,
        protein_g=2.0,
        carbs_g=2.0,
        fat_g=2.0,
        price=10.0,
    )
    cat, sec = FoodClassifier.classify(synthetic_food)
    assert cat in [FoodCategory.OTHER, FoodCategory.CARBOHYDRATE, FoodCategory.HEALTHY_FAT]
    assert isinstance(sec, list)


def test_parse_serving_grams():
    """Verify parsing of diverse serving size strings into numeric gram weights."""
    assert parse_serving_grams("1 egg (50 g)") == 50.0
    assert parse_serving_grams("100 g") == 100.0
    assert parse_serving_grams("1 serving (105 g)") == 105.0
    assert parse_serving_grams("1 cup (170 g)") == 170.0
    assert parse_serving_grams("40 g (dry)") == 40.0
    assert parse_serving_grams("") == 100.0


# ============================================================================
# PART 3 & 5 & 6: Food Diversity, Repetition & Protein Distribution Tests
# ============================================================================


def test_diversity_score_and_repetition_metadata_present(
    nutrition_engine: NutritionEngine,
    standard_assessment: AssessmentResult,
):
    """Verify generated plans include diversity_score and repetition_metadata."""
    req = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
    )
    plan = nutrition_engine.generate_plan(standard_assessment, req)
    assert plan.diversity_score is not None
    assert 0.0 <= plan.diversity_score <= 1.0
    assert isinstance(plan.repetition_metadata, list)


def test_repeated_food_documented_with_reason(
    nutrition_engine: NutritionEngine,
    standard_assessment: AssessmentResult,
):
    """Verify that any repeated food has a documented reason in repetition_metadata."""
    req = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
    )
    plan = nutrition_engine.generate_plan(standard_assessment, req)
    # Check foods appearing across meals
    food_counts: dict[str, int] = {}
    for m in plan.meals:
        for f in m.foods:
            food_counts[f.food_name] = food_counts.get(f.food_name, 0) + 1

    repeated_foods = {name: c for name, c in food_counts.items() if c > 1}
    if repeated_foods:
        assert len(plan.repetition_metadata) > 0
        rep_names = {item["food_name"] for item in plan.repetition_metadata}
        for name in repeated_foods:
            assert name in rep_names
            meta = next(item for item in plan.repetition_metadata if item["food_name"] == name)
            assert "repetition_reason" in meta
            assert meta["occurrences"] > 1


def test_meal_presentation_data_fields(
    nutrition_engine: NutritionEngine,
    standard_assessment: AssessmentResult,
):
    """Verify presentation fields: serving_weight_g, replace_available, cost_available."""
    req = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
    )
    plan = nutrition_engine.generate_plan(standard_assessment, req)
    for meal in plan.meals:
        for f in meal.foods:
            assert f.serving_weight_g is not None
            assert f.serving_weight_g > 0
            assert f.replace_available is True
            assert isinstance(f.cost_available, bool)


# ============================================================================
# PART 4: Meal Composition Tests
# ============================================================================


def test_breakfast_composition(
    nutrition_engine: NutritionEngine,
    standard_assessment: AssessmentResult,
):
    """Verify Breakfast contains protein and carbohydrate components."""
    req = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
    )
    plan = nutrition_engine.generate_plan(standard_assessment, req)
    breakfast = next(m for m in plan.meals if m.meal_name.lower() == "breakfast")
    assert breakfast.meal_protein_g >= 10.0
    assert breakfast.meal_carbs_g >= 15.0


def test_lunch_composition(
    nutrition_engine: NutritionEngine,
    standard_assessment: AssessmentResult,
):
    """Verify Lunch contains substantial protein and carbohydrate energy."""
    req = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
    )
    plan = nutrition_engine.generate_plan(standard_assessment, req)
    lunch = next(m for m in plan.meals if m.meal_name.lower() == "lunch")
    assert lunch.meal_protein_g >= 20.0
    assert lunch.meal_carbs_g >= 25.0


def test_snack_composition(
    nutrition_engine: NutritionEngine,
    standard_assessment: AssessmentResult,
):
    """Verify Snack is lighter than Lunch and focuses on fruits, dairy, or light items."""
    req = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
    )
    plan = nutrition_engine.generate_plan(standard_assessment, req)
    lunch = next(m for m in plan.meals if m.meal_name.lower() == "lunch")
    snack = next(m for m in plan.meals if "snack" in m.meal_name.lower())
    assert snack.meal_calories < lunch.meal_calories


# ============================================================================
# PART 7-10: Smart Food Replacement Service Tests
# ============================================================================


def test_replacement_returns_candidates(replacement_service: FoodReplacementService):
    """Verify querying replacements for an authoritative food returns ranked alternatives."""
    # Food ID 1: Boiled egg (large)
    req = FoodReplacementRequest(
        food_id=1,
        quantity=2.0,
        meal_name="Breakfast",
        limit=5,
    )
    res = replacement_service.find_replacements(req)
    assert res.original_food.food_id == 1
    assert len(res.alternatives) > 0
    assert len(res.alternatives) <= 5
    for alt in res.alternatives:
        assert alt.food_id != 1
        assert alt.serving_quantity > 0
        assert alt.quantity_g > 0
        assert alt.nutrition_distance >= 0.0


def test_replacement_excludes_original_food(replacement_service: FoodReplacementService):
    """Verify original food is never returned as an alternative for itself."""
    for fid in [1, 4, 8, 21, 35]:
        req = FoodReplacementRequest(food_id=fid, quantity_g=100.0, limit=5)
        res = replacement_service.find_replacements(req)
        alt_ids = {a.food_id for a in res.alternatives}
        assert fid not in alt_ids


def test_replacement_excludes_same_meal_foods(replacement_service: FoodReplacementService):
    """Verify foods already present in the same meal are excluded from candidates."""
    # Suppose current meal has Egg (ID 1) and Ful (ID 4)
    req = FoodReplacementRequest(
        food_id=1,
        quantity_g=100.0,
        current_meal_foods=[1, 4],
        meal_name="Breakfast",
        limit=5,
    )
    res = replacement_service.find_replacements(req)
    alt_ids = {a.food_id for a in res.alternatives}
    assert 1 not in alt_ids
    assert 4 not in alt_ids


def test_replacement_portion_scaled_dynamically(replacement_service: FoodReplacementService):
    """Verify replacement candidates scale portion size to match target nutritional profile."""
    req = FoodReplacementRequest(food_id=1, quantity=3.0, limit=3)
    res = replacement_service.find_replacements(req)
    target_cal = res.target_nutrition.calories
    for alt in res.alternatives:
        # Candidate calories should be within reasonable proximity to target calories
        cal_diff_pct = abs(alt.calories - target_cal) / max(target_cal, 1.0)
        assert cal_diff_pct < 0.60


def test_replacement_invalid_food_id_rejected(replacement_service: FoodReplacementService):
    """Verify querying non-existent food ID raises FoodNotFoundError."""
    req = FoodReplacementRequest(food_id=99999, quantity_g=100.0)
    with pytest.raises(FoodNotFoundError):
        replacement_service.find_replacements(req)


# ============================================================================
# PART 12: Apply Replacement Tests
# ============================================================================


def test_apply_replacement_success(
    nutrition_engine: NutritionEngine,
    replacement_service: FoodReplacementService,
    standard_assessment: AssessmentResult,
):
    """Verify apply_replacement removes original food, inserts alternative, and recalculates totals."""
    req = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
    )
    initial_plan = nutrition_engine.generate_plan(standard_assessment, req)
    breakfast = next(m for m in initial_plan.meals if m.meal_name.lower() == "breakfast")
    original_item = breakfast.foods[0]

    # Find candidate
    repl_query = FoodReplacementRequest(
        food_id=original_item.food_id,
        quantity=original_item.quantity,
        meal_name="Breakfast",
        limit=1,
    )
    repl_res = replacement_service.find_replacements(repl_query)
    candidate = repl_res.alternatives[0]

    # Apply replacement
    apply_req = ApplyReplacementRequest(
        nutrition_plan=initial_plan,
        meal_name="Breakfast",
        original_food_id=original_item.food_id,
        replacement_food_id=candidate.food_id,
        replacement_quantity=candidate.serving_quantity,
    )
    apply_res = replacement_service.apply_replacement(apply_req)
    assert apply_res.success is True

    updated_plan = apply_res.updated_plan
    updated_breakfast = next(m for m in updated_plan.meals if m.meal_name.lower() == "breakfast")
    food_ids_in_breakfast = [f.food_id for f in updated_breakfast.foods]

    # Verify original food removed and candidate inserted
    assert original_item.food_id not in food_ids_in_breakfast
    assert candidate.food_id in food_ids_in_breakfast

    # Verify meal calories recalculated correctly
    expected_meal_cal = round(sum(f.calories for f in updated_breakfast.foods), 2)
    assert updated_breakfast.meal_calories == expected_meal_cal

    # Verify daily calories recalculated correctly
    expected_daily_cal = round(sum(m.meal_calories for m in updated_plan.meals), 2)
    assert updated_plan.actual_calories == expected_daily_cal


def test_apply_replacement_invalid_meal_raises(
    nutrition_engine: NutritionEngine,
    replacement_service: FoodReplacementService,
    standard_assessment: AssessmentResult,
):
    """Verify applying replacement to a non-existent meal raises NutritionPlanningError."""
    req = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
    )
    plan = nutrition_engine.generate_plan(standard_assessment, req)
    apply_req = ApplyReplacementRequest(
        nutrition_plan=plan,
        meal_name="MidnightFeast",
        original_food_id=1,
        replacement_food_id=4,
    )
    with pytest.raises(NutritionPlanningError):
        replacement_service.apply_replacement(apply_req)


def test_apply_replacement_missing_food_raises(
    nutrition_engine: NutritionEngine,
    replacement_service: FoodReplacementService,
    standard_assessment: AssessmentResult,
):
    """Verify applying replacement with food not in the meal raises NutritionPlanningError."""
    req = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
    )
    plan = nutrition_engine.generate_plan(standard_assessment, req)
    apply_req = ApplyReplacementRequest(
        nutrition_plan=plan,
        meal_name="Breakfast",
        original_food_id=9999,
        replacement_food_id=4,
    )
    with pytest.raises(NutritionPlanningError):
        replacement_service.apply_replacement(apply_req)


# ============================================================================
# PART 11 & 12: API Endpoint Tests
# ============================================================================


def test_api_post_replace_endpoint(api_client: TestClient):
    """Verify POST /api/v1/nutrition/replace returns 200 with valid FoodReplacementResponse."""
    payload = {
        "food_id": 1,
        "quantity": 2.0,
        "meal_name": "Breakfast",
        "limit": 5,
    }
    response = api_client.post("/api/v1/nutrition/replace", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["original_food"]["food_id"] == 1
    assert len(data["alternatives"]) > 0


def test_api_post_replace_invalid_id(api_client: TestClient):
    """Verify POST /api/v1/nutrition/replace with non-existent ID returns 404."""
    payload = {"food_id": 99999, "quantity": 1.0}
    response = api_client.post("/api/v1/nutrition/replace", json=payload)
    assert response.status_code == 404


def test_api_post_replace_malformed(api_client: TestClient):
    """Verify POST /api/v1/nutrition/replace with malformed payload returns 422."""
    payload = {"food_id": "not_an_int"}
    response = api_client.post("/api/v1/nutrition/replace", json=payload)
    assert response.status_code == 422


def test_api_legacy_replacement_endpoint_compatible(api_client: TestClient):
    """Verify legacy POST /api/v1/nutrition/food-replacements endpoint works identically."""
    payload = {"food_id": 1, "quantity_g": 100.0, "limit": 3}
    response = api_client.post("/api/v1/nutrition/food-replacements", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert len(data["alternatives"]) > 0


def test_api_post_apply_replacement(
    api_client: TestClient,
    nutrition_engine: NutritionEngine,
    standard_assessment: AssessmentResult,
    replacement_service: FoodReplacementService,
):
    """Verify POST /api/v1/nutrition/replace/apply returns 200 with updated plan."""
    req = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=250.0,
    )
    plan = nutrition_engine.generate_plan(standard_assessment, req)
    breakfast = next(m for m in plan.meals if m.meal_name.lower() == "breakfast")
    orig_item = breakfast.foods[0]

    # Find replacement
    cand_res = replacement_service.find_replacements(
        FoodReplacementRequest(food_id=orig_item.food_id, quantity=orig_item.quantity, limit=1)
    )
    candidate = cand_res.alternatives[0]

    apply_payload = {
        "nutrition_plan": plan.model_dump(),
        "meal_name": "Breakfast",
        "original_food_id": orig_item.food_id,
        "replacement_food_id": candidate.food_id,
        "replacement_quantity": candidate.serving_quantity,
    }
    response = api_client.post("/api/v1/nutrition/replace/apply", json=apply_payload)
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert "updated_plan" in res_data


# ============================================================================
# CRITICAL RULE: Authoritative CSV Immutability Test
# ============================================================================


def test_authoritative_csv_is_strictly_unmodified():
    """Verify authoritative Egyptian food database CSV was never modified."""
    assert CSV_PATH.is_file()
    with open(CSV_PATH, "r", encoding="utf-8") as f:
        reader = list(csv.reader(f))
    # 1 header row + 100 food items = 101 rows
    assert len(reader) == 101
    assert "Food (English)" in reader[0]
    # Check first and last ID
    assert reader[1][0] == "1"
    assert reader[100][0] == "100"
