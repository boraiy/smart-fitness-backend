"""Unit tests for Phase 1 Core Scientific Calculator."""

import pytest
from pydantic import ValidationError

from app.calculators import (
    ACTIVITY_MULTIPLIERS,
    BULKING_SURPLUS_RATIO,
    CARB_CALORIES_PER_GRAM,
    CUTTING_DEFICIT_RATIO,
    FAT_CALORIE_PERCENTAGE,
    FAT_CALORIES_PER_GRAM,
    PROTEIN_CALORIES_PER_GRAM,
    PROTEIN_FACTOR_CUTTING,
    PROTEIN_FACTOR_DEFAULT,
    UserAssessmentEngine,
)
from app.exceptions import (
    AssessmentCalculationError,
    InvalidMacroDistributionError,
)
from app.schemas import AssessmentResult, UserAssessmentInput


# ==============================================================================
# 1. BMI Calculation & Classification Tests
# ==============================================================================


@pytest.mark.parametrize(
    "weight_kg, height_cm, expected_bmi, expected_category",
    [
        (45.0, 170.0, 15.57, "Underweight"),  # BMI < 18.5
        (53.0, 170.0, 18.34, "Underweight"),  # Just under 18.5
        (54.0, 170.0, 18.69, "Normal"),       # Normal lower end
        (70.0, 175.0, 22.86, "Normal"),       # Standard normal
        (76.0, 175.0, 24.82, "Normal"),       # Near 25 boundary
        (77.0, 175.0, 25.14, "Overweight"),   # Overweight lower end
        (88.0, 175.0, 28.73, "Overweight"),   # Overweight mid range
        (92.0, 175.0, 30.04, "Obese"),        # Just above 30
        (110.0, 175.0, 35.92, "Obese"),       # Clearly obese
    ],
)
def test_bmi_calculation_and_categories(
    weight_kg: float, height_cm: float, expected_bmi: float, expected_category: str
):
    bmi, category = UserAssessmentEngine.calculate_bmi(weight_kg, height_cm)
    assert bmi == expected_bmi
    assert category == expected_category


def test_bmi_zero_or_negative_dimensions():
    with pytest.raises(AssessmentCalculationError):
        UserAssessmentEngine.calculate_bmi(weight_kg=0.0, height_cm=175.0)

    with pytest.raises(AssessmentCalculationError):
        UserAssessmentEngine.calculate_bmi(weight_kg=70.0, height_cm=0.0)

    with pytest.raises(AssessmentCalculationError):
        UserAssessmentEngine.calculate_bmi(weight_kg=-70.0, height_cm=175.0)


# ==============================================================================
# 2. BMR (Mifflin-St Jeor) Calculation Tests
# ==============================================================================


def test_bmr_male_manual():
    # Male: (10 * 70) + (6.25 * 175) - (5 * 22) + 5
    # = 700 + 1093.75 - 110 + 5 = 1688.75
    bmr = UserAssessmentEngine.calculate_bmr(
        weight_kg=70.0, height_cm=175.0, age=22, sex="male"
    )
    assert bmr == 1688.75


def test_bmr_female_manual():
    # Female: (10 * 60) + (6.25 * 165) - (5 * 28) - 161
    # = 600 + 1031.25 - 140 - 161 = 1330.25
    bmr = UserAssessmentEngine.calculate_bmr(
        weight_kg=60.0, height_cm=165.0, age=28, sex="female"
    )
    assert bmr == 1330.25


def test_bmr_invalid_sex():
    with pytest.raises(AssessmentCalculationError):
        UserAssessmentEngine.calculate_bmr(
            weight_kg=70.0, height_cm=175.0, age=25, sex="unknown"  # type: ignore
        )


# ==============================================================================
# 3. TDEE & Activity Multipliers Tests
# ==============================================================================


@pytest.mark.parametrize(
    "training_days, expected_multiplier",
    [
        (2, 1.375),
        (3, 1.55),
        (4, 1.55),
        (5, 1.725),
    ],
)
def test_activity_multipliers(training_days: int, expected_multiplier: float):
    multiplier = UserAssessmentEngine.get_activity_multiplier(training_days)
    assert multiplier == expected_multiplier
    assert multiplier == ACTIVITY_MULTIPLIERS[training_days]


def test_invalid_training_days_multiplier():
    with pytest.raises(AssessmentCalculationError):
        UserAssessmentEngine.get_activity_multiplier(1)

    with pytest.raises(AssessmentCalculationError):
        UserAssessmentEngine.get_activity_multiplier(6)


def test_tdee_calculation():
    bmr = 1688.75
    # 4 days -> 1.55 -> 1688.75 * 1.55 = 2617.5625 -> 2617.56
    tdee = UserAssessmentEngine.calculate_tdee(bmr, 1.55)
    assert tdee == 2617.56


# ==============================================================================
# 4. Goal-Based Calorie Target Tests
# ==============================================================================


def test_goal_target_calories_maintenance():
    tdee = 2617.56
    target = UserAssessmentEngine.calculate_target_calories(tdee, "maintenance")
    assert target == tdee


def test_goal_target_calories_bulking():
    tdee = 2617.56
    # 12% surplus: 2617.56 * 1.12 = 2931.6672 -> 2931.67
    target = UserAssessmentEngine.calculate_target_calories(tdee, "bulking")
    assert target == round(tdee * BULKING_SURPLUS_RATIO, 2)
    assert target == 2931.67


def test_goal_target_calories_cutting():
    tdee = 2617.56
    # 20% deficit: 2617.56 * 0.80 = 2094.048 -> 2094.05
    target = UserAssessmentEngine.calculate_target_calories(tdee, "cutting")
    assert target == round(tdee * CUTTING_DEFICIT_RATIO, 2)
    assert target == 2094.05


def test_goal_invalid():
    with pytest.raises(AssessmentCalculationError):
        UserAssessmentEngine.calculate_target_calories(2500.0, "recomp")  # type: ignore


# ==============================================================================
# 5. Macronutrient Calculation Tests
# ==============================================================================


def test_macros_maintenance():
    weight_kg = 70.0
    target_calories = 2617.56
    macros = UserAssessmentEngine.calculate_macros(
        weight_kg=weight_kg,
        target_calories=target_calories,
        goal="maintenance",
    )

    # Protein: 70 * 1.8 = 126.0 g, calories = 504.0 kcal
    expected_protein_g = round(weight_kg * PROTEIN_FACTOR_DEFAULT, 2)
    expected_protein_cals = round(expected_protein_g * PROTEIN_CALORIES_PER_GRAM, 2)
    assert macros["protein_g"] == expected_protein_g
    assert macros["protein_calories"] == expected_protein_cals

    # Fat: 25% of 2617.56 = 654.39 kcal, grams = 654.39 / 9 = 72.71 g
    expected_fat_cals = round(target_calories * FAT_CALORIE_PERCENTAGE, 2)
    expected_fat_g = round(expected_fat_cals / FAT_CALORIES_PER_GRAM, 2)
    assert macros["fat_calories"] == expected_fat_cals
    assert macros["fat_g"] == expected_fat_g

    # Carbs: remaining = 2617.56 - 504.0 - 654.39 = 1459.17 kcal
    # carbs_g = 1459.17 / 4 = 364.79 g
    expected_carbs_g = 364.79
    expected_carbs_cals = round(364.79 * 4.0, 2)
    assert macros["carbs_g"] == expected_carbs_g
    assert macros["carbs_calories"] == expected_carbs_cals

    # Balance check: sum within tolerance
    total_cals = (
        macros["protein_calories"] + macros["fat_calories"] + macros["carbs_calories"]
    )
    assert abs(total_cals - target_calories) <= 1.0


def test_macros_cutting():
    weight_kg = 70.0
    target_calories = 2094.05
    macros = UserAssessmentEngine.calculate_macros(
        weight_kg=weight_kg,
        target_calories=target_calories,
        goal="cutting",
    )

    # Protein: 70 * 2.2 = 154.0 g, calories = 616.0 kcal
    expected_protein_g = round(weight_kg * PROTEIN_FACTOR_CUTTING, 2)
    expected_protein_cals = round(expected_protein_g * PROTEIN_CALORIES_PER_GRAM, 2)
    assert macros["protein_g"] == expected_protein_g
    assert macros["protein_calories"] == expected_protein_cals

    # Fat: 25% of 2094.05 = 523.51 kcal, grams = 523.51 / 9 = 58.17 g
    expected_fat_cals = round(target_calories * FAT_CALORIE_PERCENTAGE, 2)
    expected_fat_g = round(expected_fat_cals / FAT_CALORIES_PER_GRAM, 2)
    assert macros["fat_calories"] == expected_fat_cals
    assert macros["fat_g"] == expected_fat_g

    # Carbs: remaining = 2094.05 - 616.0 - 523.51 = 954.54 kcal
    remaining_cals = round(target_calories - expected_protein_cals - expected_fat_cals, 2)
    expected_carbs_g = round(remaining_cals / CARB_CALORIES_PER_GRAM, 2)
    assert macros["carbs_g"] == expected_carbs_g
    assert macros["carbs_calories"] == round(expected_carbs_g * CARB_CALORIES_PER_GRAM, 2)


def test_macros_bulking():
    weight_kg = 70.0
    target_calories = 2931.67
    macros = UserAssessmentEngine.calculate_macros(
        weight_kg=weight_kg,
        target_calories=target_calories,
        goal="bulking",
    )

    # Bulking uses 1.8 g/kg protein
    expected_protein_g = round(weight_kg * PROTEIN_FACTOR_DEFAULT, 2)
    assert macros["protein_g"] == expected_protein_g

    # Fat is 25% of 2931.67 = 732.92 kcal, grams = 732.92 / 9 = 81.44 g
    assert macros["fat_calories"] == 732.92
    assert macros["fat_g"] == 81.44

    # Carbs get remaining
    assert macros["carbs_g"] > 0
    total_cals = (
        macros["protein_calories"] + macros["fat_calories"] + macros["carbs_calories"]
    )
    assert abs(total_cals - target_calories) <= 1.0


def test_macros_negative_carbohydrate_error():
    # Extreme edge case: very high body weight with tiny target calories
    # e.g., 200kg bodyweight -> cutting protein = 440g * 4 = 1760 kcal
    # Fat on 1000 kcal = 250 kcal. Total = 2010 kcal > 1000 kcal.
    with pytest.raises(InvalidMacroDistributionError) as excinfo:
        UserAssessmentEngine.calculate_macros(
            weight_kg=200.0,
            target_calories=1000.0,
            goal="cutting",
        )
    assert "Negative carbohydrate allocation" in str(excinfo.value)


def test_macros_tolerance_error(monkeypatch):
    from app.exceptions import MacroBalanceToleranceError

    # Artificially set an impossibly tight tolerance to trigger MacroBalanceToleranceError
    monkeypatch.setattr("app.calculators.MACRO_CALORIE_TOLERANCE_KCAL", 0.000000001)
    with pytest.raises(MacroBalanceToleranceError) as excinfo:
        UserAssessmentEngine.calculate_macros(
            weight_kg=70.0,
            target_calories=2617.56,
            goal="maintenance",
        )
    assert "deviates from target calories" in str(excinfo.value)


def test_exceptions_hierarchy():
    from app.exceptions import (
        AssessmentCalculationError,
        InvalidMacroDistributionError,
        MacroBalanceToleranceError,
    )

    assert issubclass(InvalidMacroDistributionError, AssessmentCalculationError)
    assert issubclass(MacroBalanceToleranceError, AssessmentCalculationError)


# ==============================================================================
# 6. Input Schema Validation Tests
# ==============================================================================


@pytest.mark.parametrize("invalid_weight", [0.0, -1.0, -75.5])
def test_validation_weight_must_be_positive(invalid_weight: float):
    with pytest.raises(ValidationError):
        UserAssessmentInput(
            weight_kg=invalid_weight,
            height_cm=175.0,
            age=22,
            sex="male",
            fitness_level="beginner",
            goal="maintenance",
            meal_frequency=4,
            training_days=4,
        )


@pytest.mark.parametrize("invalid_height", [0.0, -10.0, -175.0])
def test_validation_height_must_be_positive(invalid_height: float):
    with pytest.raises(ValidationError):
        UserAssessmentInput(
            weight_kg=70.0,
            height_cm=invalid_height,
            age=22,
            sex="male",
            fitness_level="beginner",
            goal="maintenance",
            meal_frequency=4,
            training_days=4,
        )


@pytest.mark.parametrize("invalid_age", [0, -1, -30])
def test_validation_age_must_be_positive_integer(invalid_age: int):
    with pytest.raises(ValidationError):
        UserAssessmentInput(
            weight_kg=70.0,
            height_cm=175.0,
            age=invalid_age,
            sex="male",
            fitness_level="beginner",
            goal="maintenance",
            meal_frequency=4,
            training_days=4,
        )


@pytest.mark.parametrize("invalid_meals", [0, 1, 2, 7, 8, 10])
def test_validation_meal_frequency_range(invalid_meals: int):
    with pytest.raises(ValidationError):
        UserAssessmentInput(
            weight_kg=70.0,
            height_cm=175.0,
            age=22,
            sex="male",
            fitness_level="beginner",
            goal="maintenance",
            meal_frequency=invalid_meals,
            training_days=4,
        )


@pytest.mark.parametrize("valid_meals", [3, 4, 5, 6])
def test_validation_meal_frequency_valid_boundaries(valid_meals: int):
    user_input = UserAssessmentInput(
        weight_kg=70.0,
        height_cm=175.0,
        age=22,
        sex="male",
        fitness_level="beginner",
        goal="maintenance",
        meal_frequency=valid_meals,
        training_days=4,
    )
    assert user_input.meal_frequency == valid_meals


@pytest.mark.parametrize("invalid_days", [0, 1, 6, 7])
def test_validation_training_days_range(invalid_days: int):
    with pytest.raises(ValidationError):
        UserAssessmentInput(
            weight_kg=70.0,
            height_cm=175.0,
            age=22,
            sex="male",
            fitness_level="beginner",
            goal="maintenance",
            meal_frequency=4,
            training_days=invalid_days,
        )


@pytest.mark.parametrize("valid_days", [2, 3, 4, 5])
def test_validation_training_days_valid_boundaries(valid_days: int):
    user_input = UserAssessmentInput(
        weight_kg=70.0,
        height_cm=175.0,
        age=22,
        sex="male",
        fitness_level="beginner",
        goal="maintenance",
        meal_frequency=4,
        training_days=valid_days,
    )
    assert user_input.training_days == valid_days


def test_validation_sex_literal():
    with pytest.raises(ValidationError):
        UserAssessmentInput(
            weight_kg=70.0,
            height_cm=175.0,
            age=22,
            sex="other",  # type: ignore
            fitness_level="beginner",
            goal="maintenance",
            meal_frequency=4,
            training_days=4,
        )


def test_validation_fitness_level_literal():
    with pytest.raises(ValidationError):
        UserAssessmentInput(
            weight_kg=70.0,
            height_cm=175.0,
            age=22,
            sex="male",
            fitness_level="elite",  # type: ignore
            goal="maintenance",
            meal_frequency=4,
            training_days=4,
        )


def test_validation_goal_literal():
    with pytest.raises(ValidationError):
        UserAssessmentInput(
            weight_kg=70.0,
            height_cm=175.0,
            age=22,
            sex="male",
            fitness_level="beginner",
            goal="recomposition",  # type: ignore
            meal_frequency=4,
            training_days=4,
        )


def test_extra_fields_forbidden():
    with pytest.raises(ValidationError):
        UserAssessmentInput(
            weight_kg=70.0,
            height_cm=175.0,
            age=22,
            sex="male",
            fitness_level="beginner",
            goal="maintenance",
            meal_frequency=4,
            training_days=4,
            unauthorized_field=123,  # type: ignore
        )


# ==============================================================================
# 7. Section 16 Example Test User End-to-End Test
# ==============================================================================


def test_example_test_user_complete_pipeline():
    """Verify Section 16 test user:

    Weight: 70 kg, Height: 175 cm, Age: 22, Sex: male,
    Fitness level: beginner, Goal: maintenance, Meal frequency: 4, Training days: 4.
    """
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

    # Test via classmethod directly
    result = UserAssessmentEngine.calculate_assessment(user_input)

    # Also test instantiation capability
    engine = UserAssessmentEngine()
    result_from_instance = engine.calculate_assessment(user_input)
    assert result == result_from_instance

    assert isinstance(result, AssessmentResult)

    # 1. BMI: 70 / (1.75^2) = 22.8571... -> 22.86
    assert result.bmi == 22.86
    assert result.bmi_category == "Normal"

    # 2. BMR: (10 * 70) + (6.25 * 175) - (5 * 22) + 5 = 1688.75
    assert result.bmr_kcal == 1688.75

    # 3. Activity multiplier: 4 training days -> 1.55
    assert result.activity_multiplier == 1.55

    # 4. TDEE: 1688.75 * 1.55 = 2617.5625 -> 2617.56
    assert result.tdee_kcal == 2617.56

    # 5. Goal: maintenance -> target_calories = TDEE
    assert result.goal == "maintenance"
    assert result.target_calories == 2617.56

    # 6. Protein: 70 * 1.8 = 126.0 g -> 504.0 kcal
    assert result.protein_g == 126.0
    assert result.protein_calories == 504.0

    # 7. Fat: 2617.56 * 0.25 = 654.39 kcal -> 654.39 / 9 = 72.71 g
    assert result.fat_calories == 654.39
    assert result.fat_g == 72.71

    # 8. Carbs: 2617.56 - 504.0 - 654.39 = 1459.17 kcal
    # 1459.17 / 4 = 364.7925 -> 364.79 g -> 364.79 * 4 = 1459.16 kcal
    assert result.carbs_g == 364.79
    assert result.carbs_calories == 1459.16

    # Macro calories sum validation:
    macro_sum = (
        result.protein_calories + result.fat_calories + result.carbs_calories
    )
    assert abs(macro_sum - result.target_calories) <= 1.0


# ==============================================================================
# 8. Additional Diverse Profiles End-to-End Tests
# ==============================================================================


def test_female_cutting_profile():
    user_input = UserAssessmentInput(
        weight_kg=60.0,
        height_cm=165.0,
        age=28,
        sex="female",
        fitness_level="intermediate",
        goal="cutting",
        meal_frequency=3,
        training_days=3,
    )
    result = UserAssessmentEngine.calculate_assessment(user_input)

    # BMI: 60 / (1.65^2) = 22.04 -> Normal
    assert result.bmi == 22.04
    assert result.bmi_category == "Normal"

    # BMR: (10*60) + (6.25*165) - (5*28) - 161 = 1330.25
    assert result.bmr_kcal == 1330.25

    # Multiplier: 3 days -> 1.55
    assert result.activity_multiplier == 1.55

    # TDEE: 1330.25 * 1.55 = 2061.8875 -> 2061.89
    assert result.tdee_kcal == 2061.89

    # Cutting: 2061.89 * 0.80 = 1649.512 -> 1649.51
    assert result.target_calories == 1649.51

    # Protein cutting: 60 * 2.2 = 132.0 g -> 528.0 kcal
    assert result.protein_g == 132.0
    assert result.protein_calories == 528.0

    # Fat: 1649.51 * 0.25 = 412.38 kcal -> 412.38 / 9 = 45.82 g
    assert result.fat_calories == 412.38
    assert result.fat_g == 45.82

    # Carbs: 1649.51 - 528.0 - 412.38 = 709.13 kcal -> 709.13 / 4 = 177.28 g
    assert result.carbs_g == 177.28
    assert result.carbs_calories == round(177.28 * 4.0, 2)

    total_macro = (
        result.protein_calories + result.fat_calories + result.carbs_calories
    )
    assert abs(total_macro - result.target_calories) <= 1.0


def test_male_advanced_bulking_profile():
    user_input = UserAssessmentInput(
        weight_kg=85.0,
        height_cm=182.0,
        age=30,
        sex="male",
        fitness_level="advanced",
        goal="bulking",
        meal_frequency=5,
        training_days=5,
    )
    result = UserAssessmentEngine.calculate_assessment(user_input)

    # BMI: 85 / (1.82^2) = 25.66 -> Overweight
    assert result.bmi == 25.66
    assert result.bmi_category == "Overweight"

    # BMR: (10*85) + (6.25*182) - (5*30) + 5 = 850 + 1137.5 - 150 + 5 = 1842.5
    assert result.bmr_kcal == 1842.5

    # 5 days -> 1.725
    assert result.activity_multiplier == 1.725

    # TDEE: 1842.5 * 1.725 = 3178.3125 -> 3178.31
    assert result.tdee_kcal == 3178.31

    # Bulking: 3178.31 * 1.12 = 3559.7072 -> 3559.71
    assert result.target_calories == 3559.71

    # Protein bulking: 85 * 1.8 = 153.0 g -> 612.0 kcal
    assert result.protein_g == 153.0
    assert result.protein_calories == 612.0

    # Fat: 3559.71 * 0.25 = 889.93 kcal -> 889.93 / 9 = 98.88 g
    assert result.fat_calories == 889.93
    assert result.fat_g == 98.88

    # Carbs: 3559.71 - 612.0 - 889.93 = 2057.78 kcal -> 2057.78 / 4 = 514.45 g
    assert result.carbs_g == 514.45
    assert result.carbs_calories == round(514.45 * 4.0, 2)

    total_macro = (
        result.protein_calories + result.fat_calories + result.carbs_calories
    )
    assert abs(total_macro - result.target_calories) <= 1.0
