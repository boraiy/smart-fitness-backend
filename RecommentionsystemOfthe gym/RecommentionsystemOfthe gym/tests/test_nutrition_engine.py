"""Unit tests for Phase 2 Nutrition Recommendation Engine."""

from pathlib import Path
import pytest
from pydantic import ValidationError

from app.calculators import UserAssessmentEngine
from app.exceptions import (
    DatasetLoadError,
    DatasetValidationError,
    InfeasibleNutritionPlanError,
)
from app.nutrition_engine import (
    CALORIE_TOLERANCE_PERCENT,
    MEAL_CALORIE_DISTRIBUTIONS,
    FoodDataLoader,
    NutritionEngine,
)
from app.schemas import (
    AssessmentResult,
    FoodItem,
    NutritionInput,
    NutritionPlan,
    UserAssessmentInput,
)

# Reference synthetic price map for testing budget dynamics (EGP per serving)
# Assign base prices to all 100 items, with realistic premiums for animal proteins and discounts for grains
SYNTHETIC_PRICE_MAP = {i: 12.0 for i in range(1, 101)}
SYNTHETIC_PRICE_MAP.update({
    # High protein / animal protein
    21: 30.0, 22: 28.0, 23: 35.0, 24: 45.0, 27: 25.0, 28: 50.0, 29: 25.0, 30: 40.0,
    # Dairy & eggs
    1: 6.0, 2: 8.0, 3: 15.0, 6: 20.0, 7: 12.0, 13: 8.0, 14: 8.0,
    # Grains & starches / plant protein
    4: 10.0, 5: 12.0, 8: 3.0, 9: 5.0, 35: 8.0, 36: 8.0, 40: 6.0, 41: 7.0, 42: 6.0, 44: 5.0, 45: 5.0,
    # Nuts
    61: 20.0, 62: 22.0, 63: 10.0, 64: 25.0, 65: 25.0,
    # Fruits & snacks
    68: 15.0, 69: 6.0, 70: 8.0, 71: 5.0, 76: 10.0, 82: 12.0, 87: 22.0,
})


@pytest.fixture
def default_assessment() -> AssessmentResult:
    """Standard Section 16 assessment fixture."""
    user_input = UserAssessmentInput(
        weight_kg=70.0,
        height_cm=175.0,
        age=22,
        sex="male",
        fitness_level="beginner",
        goal="maintenance",
        meal_frequency=4,
        training_days=4,
    )
    return UserAssessmentEngine.calculate_assessment(user_input)


@pytest.fixture
def priced_engine() -> NutritionEngine:
    """Engine instance configured with synthetic prices for budget tests."""
    return NutritionEngine(price_map=SYNTHETIC_PRICE_MAP)


@pytest.fixture
def default_engine() -> NutritionEngine:
    """Standard engine loaded directly from the authoritative CSV."""
    return NutritionEngine()


# ==============================================================================
# 1. Dataset Loading & Integrity Tests
# ==============================================================================


def test_dataset_exists_and_loads():
    """Verify that the official CSV file exists and loads exactly 100 food items."""
    foods = FoodDataLoader.load_dataset()
    assert len(foods) == 100
    assert all(isinstance(f, FoodItem) for f in foods)


def test_dataset_required_columns_and_numeric_parsing():
    """Verify all required columns are present and numeric attributes parse safely."""
    foods = FoodDataLoader.load_dataset()
    for f in foods:
        assert f.id > 0
        assert len(f.english_name) > 0
        assert f.category in ("Breakfast", "Main Meal", "Snack", "Before Gym", "After Gym")
        assert len(f.serving) > 0
        assert f.calories >= 0
        assert f.protein_g >= 0
        assert f.carbs_g >= 0
        assert f.fat_g >= 0


def test_dataset_invalid_path_raises_load_error(tmp_path: Path):
    """Verify that a non-existent CSV path raises DatasetLoadError."""
    fake_path = tmp_path / "non_existent_food_database.csv"
    with pytest.raises(DatasetLoadError):
        FoodDataLoader.load_dataset(csv_path=fake_path)


def test_dataset_missing_required_column_raises_validation_error(tmp_path: Path):
    """Verify that a CSV missing required columns raises DatasetValidationError."""
    bad_csv = tmp_path / "corrupted_food.csv"
    bad_csv.write_text("Food (English),Category\nApple,Snack\n", encoding="utf-8")
    with pytest.raises(DatasetValidationError) as excinfo:
        FoodDataLoader.load_dataset(csv_path=bad_csv)
    assert "missing" in str(excinfo.value).lower()


# ==============================================================================
# 2. Meal Frequency & Structure Tests
# ==============================================================================


@pytest.mark.parametrize("freq, expected_count", [(3, 3), (4, 4), (5, 5), (6, 6)])
def test_meal_frequency_plan_generation(
    default_engine: NutritionEngine,
    default_assessment: AssessmentResult,
    freq: int,
    expected_count: int,
):
    """Verify meal plans are generated with the exact requested meal count."""
    nut_input = NutritionInput(
        meal_frequency=freq,
        minimum_budget=0.0,
        maximum_budget=1000.0,
    )
    plan = default_engine.generate_plan(default_assessment, nut_input)
    assert plan.meal_frequency == freq
    assert len(plan.meals) == expected_count

    # Check that calorie distribution ratios sum to 1.0
    ratios = [ratio for _, ratio in MEAL_CALORIE_DISTRIBUTIONS[freq]]
    assert pytest.approx(sum(ratios), abs=1e-4) == 1.0


@pytest.mark.parametrize("invalid_freq", [0, 1, 2, 7, 8])
def test_invalid_meal_frequency_rejected_by_schema(invalid_freq: int):
    """Verify meal frequencies outside [3, 6] are rejected with validation errors."""
    with pytest.raises(ValidationError):
        NutritionInput(
            meal_frequency=invalid_freq,
            minimum_budget=100.0,
            maximum_budget=200.0,
        )


# ==============================================================================
# 3. Budget Validation & Functionality Tests
# ==============================================================================


def test_budget_schema_validations():
    """Test valid and invalid budget scenarios at the schema level."""
    # Valid min < max
    b1 = NutritionInput(meal_frequency=4, minimum_budget=100.0, maximum_budget=200.0)
    assert b1.minimum_budget == 100.0
    assert b1.maximum_budget == 200.0
    assert b1.currency == "EGP"

    # Valid min == max
    b2 = NutritionInput(meal_frequency=4, minimum_budget=150.0, maximum_budget=150.0)
    assert b2.minimum_budget == b2.maximum_budget == 150.0

    # Invalid: min > max
    with pytest.raises(ValidationError) as excinfo:
        NutritionInput(meal_frequency=4, minimum_budget=200.0, maximum_budget=100.0)
    assert "cannot be less than minimum_budget" in str(excinfo.value)

    # Invalid: negative minimum budget
    with pytest.raises(ValidationError):
        NutritionInput(meal_frequency=4, minimum_budget=-10.0, maximum_budget=100.0)

    # Invalid: negative maximum budget
    with pytest.raises(ValidationError):
        NutritionInput(meal_frequency=4, minimum_budget=0.0, maximum_budget=-50.0)


def test_budget_compliance_when_feasible(
    priced_engine: NutritionEngine,
    default_assessment: AssessmentResult,
):
    """Verify the plan lands within the budget window when a feasible solution exists."""
    nut_input = NutritionInput(
        meal_frequency=4,
        minimum_budget=90.0,
        maximum_budget=160.0,
    )
    plan = priced_engine.generate_plan(default_assessment, nut_input)
    assert plan.budget_feasible is True
    assert 90.0 <= plan.actual_daily_cost <= 160.0
    assert any("within the requested budget" in w for w in plan.warnings)


def test_infeasible_budget_detection_and_warning(
    priced_engine: NutritionEngine,
    default_assessment: AssessmentResult,
):
    """Verify that an impossibly low budget marks budget_feasible=False and provides a warning."""
    nut_input = NutritionInput(
        meal_frequency=4,
        minimum_budget=5.0,
        maximum_budget=20.0,  # Unrealistic for a full 2600 kcal day
    )
    plan = priced_engine.generate_plan(default_assessment, nut_input)
    assert plan.budget_feasible is False
    assert plan.actual_daily_cost > 20.0
    assert any("No combination in the current food database" in w for w in plan.warnings)


def test_unpriced_database_budget_warning(
    default_engine: NutritionEngine,
    default_assessment: AssessmentResult,
):
    """Verify that requesting a positive budget on the unpriced database emits a clear dataset notice."""
    nut_input = NutritionInput(
        meal_frequency=4,
        minimum_budget=150.0,
        maximum_budget=250.0,
    )
    plan = default_engine.generate_plan(default_assessment, nut_input)
    assert plan.budget_feasible is False
    assert plan.actual_daily_cost == 0.0
    assert any("does not contain price data" in w for w in plan.warnings)


# ==============================================================================
# 4. Phase 1 Integration & Target Inheriting Tests (Section 22)
# ==============================================================================


def test_phase1_integration_and_target_inheritance(
    default_engine: NutritionEngine,
    default_assessment: AssessmentResult,
):
    """Verify that Phase 2 strictly inherits Phase 1 targets without recalculation."""
    nut_input = NutritionInput(meal_frequency=4, minimum_budget=0.0, maximum_budget=1000.0)
    plan = default_engine.generate_plan(default_assessment, nut_input)

    # Strictly matches Phase 1 targets
    assert plan.target_calories == default_assessment.target_calories
    assert plan.target_protein_g == default_assessment.protein_g
    assert plan.target_carbs_g == default_assessment.carbs_g
    assert plan.target_fat_g == default_assessment.fat_g
    assert plan.goal == default_assessment.goal

    # Expected values for Section 16 test user
    assert plan.target_calories == 2617.56
    assert plan.target_protein_g == 126.0
    assert plan.target_carbs_g == 364.79
    assert plan.target_fat_g == 72.71


# ==============================================================================
# 5. Caloric & Macronutrient Accuracy Tests (±5% Target)
# ==============================================================================


def test_daily_plan_calories_within_five_percent(
    default_engine: NutritionEngine,
    default_assessment: AssessmentResult,
):
    """Verify daily calories remain within approximately ±5% of the target."""
    nut_input = NutritionInput(meal_frequency=4, minimum_budget=0.0, maximum_budget=1000.0)
    plan = default_engine.generate_plan(default_assessment, nut_input)

    assert abs(plan.calorie_deviation_percent) <= CALORIE_TOLERANCE_PERCENT
    assert abs(plan.actual_calories - plan.target_calories) / plan.target_calories <= 0.05


def test_macro_deviations_calculated_accurately(
    default_engine: NutritionEngine,
    default_assessment: AssessmentResult,
):
    """Verify that macro deviations are calculated and populated accurately."""
    nut_input = NutritionInput(meal_frequency=4, minimum_budget=0.0, maximum_budget=1000.0)
    plan = default_engine.generate_plan(default_assessment, nut_input)

    expected_p_dev = round(((plan.actual_protein_g - plan.target_protein_g) / plan.target_protein_g) * 100, 2)
    expected_c_dev = round(((plan.actual_carbs_g - plan.target_carbs_g) / plan.target_carbs_g) * 100, 2)
    expected_f_dev = round(((plan.actual_fat_g - plan.target_fat_g) / plan.target_fat_g) * 100, 2)

    assert plan.protein_deviation_percent == expected_p_dev
    assert plan.carbs_deviation_percent == expected_c_dev
    assert plan.fat_deviation_percent == expected_f_dev


# ==============================================================================
# 6. Food Variety & Repetition Limits Tests
# ==============================================================================


def test_food_repetition_limit_enforced(
    default_engine: NutritionEngine,
    default_assessment: AssessmentResult,
):
    """Verify no single food item appears more than 2 times in the daily plan."""
    nut_input = NutritionInput(meal_frequency=5, minimum_budget=0.0, maximum_budget=1000.0)
    plan = default_engine.generate_plan(default_assessment, nut_input)

    food_counts: dict[int, int] = {}
    for meal in plan.meals:
        for item in meal.foods:
            food_counts[item.food_id] = food_counts.get(item.food_id, 0) + 1

    for food_id, count in food_counts.items():
        assert count <= 2, f"Food ID {food_id} was repeated {count} times (max allowed is 2)."

    # Diversity: at least 6 distinct food items across the day
    assert len(food_counts) >= 6


# ==============================================================================
# 7. Goal Diversity: Cutting & Bulking Profiles
# ==============================================================================


def test_cutting_profile_plan(default_engine: NutritionEngine):
    """Verify plan generation for a cutting profile (lower calories, higher protein)."""
    cutting_input = UserAssessmentInput(
        weight_kg=60.0,
        height_cm=165.0,
        age=28,
        sex="female",
        fitness_level="intermediate",
        goal="cutting",
        meal_frequency=3,
        training_days=3,
    )
    assessment = UserAssessmentEngine.calculate_assessment(cutting_input)
    nut_input = NutritionInput(meal_frequency=3, minimum_budget=0.0, maximum_budget=1000.0)

    plan = default_engine.generate_plan(assessment, nut_input)
    assert plan.goal == "cutting"
    assert plan.target_calories == assessment.target_calories
    assert abs(plan.calorie_deviation_percent) <= CALORIE_TOLERANCE_PERCENT
    assert len(plan.meals) == 3


def test_bulking_profile_plan(default_engine: NutritionEngine):
    """Verify plan generation for a bulking profile (higher calories and carbs)."""
    bulking_input = UserAssessmentInput(
        weight_kg=85.0,
        height_cm=182.0,
        age=30,
        sex="male",
        fitness_level="advanced",
        goal="bulking",
        meal_frequency=5,
        training_days=5,
    )
    assessment = UserAssessmentEngine.calculate_assessment(bulking_input)
    nut_input = NutritionInput(meal_frequency=5, minimum_budget=0.0, maximum_budget=1000.0)

    plan = default_engine.generate_plan(assessment, nut_input)
    assert plan.goal == "bulking"
    assert plan.target_calories == assessment.target_calories
    assert abs(plan.calorie_deviation_percent) <= CALORIE_TOLERANCE_PERCENT
    assert len(plan.meals) == 5


# ==============================================================================
# 8. Goal-Driven Food Selection & Zero-Repetition Tests (User Enhancements)
# ==============================================================================


def test_bulking_lunch_has_rice_or_pasta_and_vegetable(default_engine: NutritionEngine):
    """Verify Lunch in bulking ALWAYS contains a plate of rice or pasta, protein, and vegetable (e.g. spinach)."""
    bulking_input = UserAssessmentInput(
        weight_kg=80.0,
        height_cm=180.0,
        age=25,
        sex="male",
        fitness_level="intermediate",
        goal="bulking",
        meal_frequency=4,
        training_days=4,
    )
    assessment = UserAssessmentEngine.calculate_assessment(bulking_input)
    nut_input = NutritionInput(meal_frequency=4, minimum_budget=0.0, maximum_budget=1000.0)
    plan = default_engine.generate_plan(assessment, nut_input)

    lunch = next(m for m in plan.meals if m.meal_name.lower() == "lunch")
    lunch_food_names = [f.food_name.lower() for f in lunch.foods]
    lunch_food_ids = [f.food_id for f in lunch.foods]

    # Must contain rice or pasta
    has_rice_or_pasta = any(
        any(kw in name for kw in ("rice", "pasta")) or fid in (40, 41, 42, 43, 50, 51, 52, 56)
        for name, fid in zip(lunch_food_names, lunch_food_ids)
    )
    assert has_rice_or_pasta, f"Lunch did not contain rice or pasta: {lunch_food_names}"

    # Must contain a vegetable (specifically spinach [ID 60] or broccoli [ID 59] or cucumber [ID 88])
    has_vegetable = any(
        fid in (59, 60, 88) or "spinach" in name or "broccoli" in name
        for name, fid in zip(lunch_food_names, lunch_food_ids)
    )
    assert has_vegetable, f"Lunch did not contain vegetable portion: {lunch_food_names}"

    # Must contain protein portion
    has_protein = any(
        fid in (21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 38, 51, 52, 56)
        for fid in lunch_food_ids
    )
    assert has_protein, f"Lunch did not contain primary protein portion: {lunch_food_names}"


def test_bulking_breakfast_high_carb_and_protein(default_engine: NutritionEngine):
    """Verify Breakfast in bulking contains high-carbohydrate and high-protein foods."""
    bulking_input = UserAssessmentInput(
        weight_kg=80.0,
        height_cm=180.0,
        age=25,
        sex="male",
        fitness_level="intermediate",
        goal="bulking",
        meal_frequency=4,
        training_days=4,
    )
    assessment = UserAssessmentEngine.calculate_assessment(bulking_input)
    nut_input = NutritionInput(meal_frequency=4, minimum_budget=0.0, maximum_budget=1000.0)
    plan = default_engine.generate_plan(assessment, nut_input)

    breakfast = next(m for m in plan.meals if m.meal_name.lower() == "breakfast")
    # Substantial meal with at least 2 food items
    assert len(breakfast.foods) >= 2

    # High protein and high carb macros
    assert breakfast.meal_protein_g >= 20.0, f"Breakfast protein too low: {breakfast.meal_protein_g}g"
    assert breakfast.meal_carbs_g >= 35.0, f"Breakfast carbs too low: {breakfast.meal_carbs_g}g"


def test_strict_zero_repetition_across_meals(default_engine: NutritionEngine):
    """Verify that NO food item is repeated across multiple meals in the day (strict 1 occurrence max)."""
    for freq in (3, 4, 5):
        assessment = UserAssessmentEngine.calculate_assessment(
            UserAssessmentInput(
                weight_kg=78.0,
                height_cm=178.0,
                age=24,
                sex="male",
                fitness_level="intermediate",
                goal="bulking",
                meal_frequency=freq,
                training_days=4,
            )
        )
        nut_input = NutritionInput(meal_frequency=freq, minimum_budget=0.0, maximum_budget=1000.0)
        plan = default_engine.generate_plan(assessment, nut_input)

        seen_food_ids: list[int] = []
        for meal in plan.meals:
            for f in meal.foods:
                assert f.food_id not in seen_food_ids, (
                    f"Food ID {f.food_id} ('{f.food_name}') repeated across meals in {freq}-meal plan! "
                    f"Foods so far: {seen_food_ids}"
                )
                seen_food_ids.append(f.food_id)

        # Repetition metadata is empty because 0 foods are repeated
        assert len(plan.repetition_metadata) == 0
        assert plan.diversity_score == 1.0


def test_goal_driven_food_item_differentiation(default_engine: NutritionEngine):
    """Verify that bulking and cutting select fundamentally different food items, not merely different quantities."""
    base_input = dict(
        weight_kg=75.0,
        height_cm=175.0,
        age=26,
        sex="male",
        fitness_level="intermediate",
        meal_frequency=4,
        training_days=4,
    )
    bulking_plan = default_engine.generate_plan(
        UserAssessmentEngine.calculate_assessment(UserAssessmentInput(**base_input, goal="bulking")),
        NutritionInput(meal_frequency=4, minimum_budget=0.0, maximum_budget=1000.0),
    )
    cutting_plan = default_engine.generate_plan(
        UserAssessmentEngine.calculate_assessment(UserAssessmentInput(**base_input, goal="cutting")),
        NutritionInput(meal_frequency=4, minimum_budget=0.0, maximum_budget=1000.0),
    )

    bulking_food_ids = {f.food_id for m in bulking_plan.meals for f in m.foods}
    cutting_food_ids = {f.food_id for m in cutting_plan.meals for f in m.foods}

    # The food items must not be identical!
    assert bulking_food_ids != cutting_food_ids, "Bulking and Cutting selected identical food items!"
    # Ensure substantial difference in food selection (at least 3 unique items)
    difference_count = len(bulking_food_ids.symmetric_difference(cutting_food_ids))
    assert difference_count >= 3, f"Only {difference_count} food items differed between bulking and cutting!"

