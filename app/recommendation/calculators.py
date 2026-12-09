"""Core scientific assessment engine implementing biometric and energy calculations."""

from typing import Literal
from app.recommendation.exceptions import (
    AssessmentCalculationError,
    InvalidMacroDistributionError,
    MacroBalanceToleranceError,
)
from app.recommendation.schemas import AssessmentResult, UserAssessmentInput

# BMR (Mifflin-St Jeor) Constants
BMR_WEIGHT_COEFFICIENT = 10.0
BMR_HEIGHT_COEFFICIENT = 6.25
BMR_AGE_COEFFICIENT = 5.0
MALE_BMR_CONSTANT = 5.0
FEMALE_BMR_CONSTANT = -161.0

# Caloric density per gram (Atwater general factors)
PROTEIN_CALORIES_PER_GRAM = 4.0
CARB_CALORIES_PER_GRAM = 4.0
FAT_CALORIES_PER_GRAM = 9.0

# Weekly resistance training days to activity multiplier mapping (Gym: 2-5 days)
ACTIVITY_MULTIPLIERS: dict[int, float] = {
    2: 1.375,
    3: 1.55,
    4: 1.55,
    5: 1.725,
}

# Weekly resistance training days to activity multiplier mapping (Home: 2-6 days)
HOME_ACTIVITY_MULTIPLIERS: dict[int, float] = {
    2: 1.375,
    3: 1.55,
    4: 1.55,
    5: 1.725,
    6: 1.725,
}

# Calorie adjustment factors by goal
BULKING_SURPLUS_RATIO = 1.12
CUTTING_DEFICIT_RATIO = 0.80
MAINTENANCE_RATIO = 1.0

# Protein requirements in grams per kg of bodyweight
PROTEIN_FACTOR_CUTTING = 2.2
PROTEIN_FACTOR_DEFAULT = 1.8

# Target dietary fat calorie percentage
FAT_CALORIE_PERCENTAGE = 0.25

# Permissible tolerance between macro caloric sum and target calories (kcal)
MACRO_CALORIE_TOLERANCE_KCAL = 1.0


class UserAssessmentEngine:
    """Rule-based, deterministic calculator for biometric and macronutrient assessment."""

    @staticmethod
    def calculate_bmi(
        weight_kg: float, height_cm: float
    ) -> tuple[float, Literal["Underweight", "Normal", "Overweight", "Obese"]]:
        """Calculate Body Mass Index and classification.

        Args:
            weight_kg: Weight in kilograms.
            height_cm: Height in centimeters.

        Returns:
            Tuple of (rounded BMI, BMI category).
        """
        if height_cm <= 0:
            raise AssessmentCalculationError("Height must be greater than 0.")
        if weight_kg <= 0:
            raise AssessmentCalculationError("Weight must be greater than 0.")

        height_m = height_cm / 100.0
        bmi = round(weight_kg / (height_m**2), 2)

        if bmi < 18.5:
            category: Literal["Underweight", "Normal", "Overweight", "Obese"] = "Underweight"
        elif bmi < 25.0:
            category = "Normal"
        elif bmi < 30.0:
            category = "Overweight"
        else:
            category = "Obese"

        return bmi, category

    @staticmethod
    def calculate_bmr(
        weight_kg: float,
        height_cm: float,
        age: int,
        sex: Literal["male", "female"],
    ) -> float:
        """Calculate Basal Metabolic Rate using the Mifflin-St Jeor equation.

        Args:
            weight_kg: Weight in kilograms.
            height_cm: Height in centimeters.
            age: Age in years.
            sex: 'male' or 'female'.

        Returns:
            BMR in kcal/day rounded to 2 decimal places.
        """
        if sex == "male":
            sex_offset = MALE_BMR_CONSTANT
        elif sex == "female":
            sex_offset = FEMALE_BMR_CONSTANT
        else:
            raise AssessmentCalculationError(f"Unsupported sex: {sex}")

        bmr_raw = (
            (BMR_WEIGHT_COEFFICIENT * weight_kg)
            + (BMR_HEIGHT_COEFFICIENT * height_cm)
            - (BMR_AGE_COEFFICIENT * age)
            + sex_offset
        )
        return round(bmr_raw, 2)

    @staticmethod
    def get_activity_multiplier(
        training_days: int,
        training_location: Literal["gym", "home"] = "gym",
    ) -> float:
        """Retrieve activity multiplier based on weekly training frequency and location.

        Args:
            training_days: Training days per week (Gym: 2-5, Home: 2-6).
            training_location: 'gym' or 'home'.

        Returns:
            Activity multiplier float.
        """
        table = HOME_ACTIVITY_MULTIPLIERS if training_location == "home" else ACTIVITY_MULTIPLIERS
        if training_days not in table:
            raise AssessmentCalculationError(
                f"Training days {training_days} not supported for {training_location}. "
                f"Expected one of {list(table.keys())}."
            )
        return table[training_days]

    @staticmethod
    def calculate_tdee(bmr_kcal: float, activity_multiplier: float) -> float:
        """Calculate Total Daily Energy Expenditure.

        Args:
            bmr_kcal: Basal Metabolic Rate in kcal.
            activity_multiplier: Activity multiplier.

        Returns:
            TDEE in kcal/day rounded to 2 decimal places.
        """
        return round(bmr_kcal * activity_multiplier, 2)

    @staticmethod
    def calculate_target_calories(
        tdee_kcal: float, goal: Literal["bulking", "maintenance", "cutting"]
    ) -> float:
        """Calculate target caloric intake adjusted for the user's goal.

        Args:
            tdee_kcal: Total Daily Energy Expenditure in kcal.
            goal: Fitness goal ('bulking', 'maintenance', or 'cutting').

        Returns:
            Goal-adjusted target calories rounded to 2 decimal places.
        """
        if goal == "maintenance":
            target = tdee_kcal * MAINTENANCE_RATIO
        elif goal == "bulking":
            target = tdee_kcal * BULKING_SURPLUS_RATIO
        elif goal == "cutting":
            target = tdee_kcal * CUTTING_DEFICIT_RATIO
        else:
            raise AssessmentCalculationError(f"Unsupported fitness goal: {goal}")

        return round(target, 2)

    @staticmethod
    def calculate_macros(
        weight_kg: float,
        target_calories: float,
        goal: Literal["bulking", "maintenance", "cutting"],
    ) -> dict[str, float]:
        """Calculate target protein, fat, and carbohydrate breakdown with validation.

        Args:
            weight_kg: Body weight in kilograms.
            target_calories: Daily calorie target.
            goal: Fitness goal ('bulking', 'maintenance', or 'cutting').

        Returns:
            Dictionary containing protein_g, protein_calories, fat_g, fat_calories,
            carbs_g, and carbs_calories.

        Raises:
            InvalidMacroDistributionError: If carbohydrate calories would be negative.
            MacroBalanceToleranceError: If macronutrient calories do not sum to target calories.
        """
        # Protein calculation
        if goal == "cutting":
            protein_factor = PROTEIN_FACTOR_CUTTING
        else:
            protein_factor = PROTEIN_FACTOR_DEFAULT

        protein_g = round(weight_kg * protein_factor, 2)
        protein_calories = round(protein_g * PROTEIN_CALORIES_PER_GRAM, 2)

        # Fat calculation (25% of target calories)
        fat_calories = round(target_calories * FAT_CALORIE_PERCENTAGE, 2)
        fat_g = round(fat_calories / FAT_CALORIES_PER_GRAM, 2)

        # Carbohydrate calculation (remaining calories)
        remaining_calories = round(target_calories - protein_calories - fat_calories, 2)

        if remaining_calories < 0:
            raise InvalidMacroDistributionError(
                f"Negative carbohydrate allocation: target calories ({target_calories:.2f} kcal) "
                f"insufficient for required protein ({protein_calories:.2f} kcal) "
                f"and fat ({fat_calories:.2f} kcal)."
            )

        carbs_g = round(remaining_calories / CARB_CALORIES_PER_GRAM, 2)
        carbs_calories = round(carbs_g * CARB_CALORIES_PER_GRAM, 2)

        # Macro summation validation against target calories
        total_macro_calories = round(protein_calories + fat_calories + carbs_calories, 2)
        discrepancy = abs(total_macro_calories - target_calories)
        if discrepancy > MACRO_CALORIE_TOLERANCE_KCAL:
            raise MacroBalanceToleranceError(
                f"Macro calorie sum ({total_macro_calories:.2f} kcal) deviates from target calories "
                f"({target_calories:.2f} kcal) by {discrepancy:.2f} kcal, exceeding allowed tolerance "
                f"of {MACRO_CALORIE_TOLERANCE_KCAL} kcal."
            )

        return {
            "protein_g": protein_g,
            "protein_calories": protein_calories,
            "fat_g": fat_g,
            "fat_calories": fat_calories,
            "carbs_g": carbs_g,
            "carbs_calories": carbs_calories,
        }

    @classmethod
    def calculate_assessment(
        cls, user_input: UserAssessmentInput
    ) -> AssessmentResult:
        """Run full assessment pipeline for the given user input.

        Args:
            user_input: Validated UserAssessmentInput instance.

        Returns:
            AssessmentResult containing all biometric, energy, and macronutrient targets.
        """
        bmi, bmi_category = cls.calculate_bmi(
            weight_kg=user_input.weight_kg,
            height_cm=user_input.height_cm,
        )

        bmr_kcal = cls.calculate_bmr(
            weight_kg=user_input.weight_kg,
            height_cm=user_input.height_cm,
            age=user_input.age,
            sex=user_input.sex,
        )

        activity_multiplier = cls.get_activity_multiplier(
            training_days=user_input.training_days,
            training_location=user_input.training_location,
        )

        tdee_kcal = cls.calculate_tdee(
            bmr_kcal=bmr_kcal,
            activity_multiplier=activity_multiplier,
        )

        target_calories = cls.calculate_target_calories(
            tdee_kcal=tdee_kcal,
            goal=user_input.goal,
        )

        macros = cls.calculate_macros(
            weight_kg=user_input.weight_kg,
            target_calories=target_calories,
            goal=user_input.goal,
        )

        return AssessmentResult(
            bmi=bmi,
            bmi_category=bmi_category,
            bmr_kcal=bmr_kcal,
            tdee_kcal=tdee_kcal,
            activity_multiplier=activity_multiplier,
            goal=user_input.goal,
            target_calories=target_calories,
            protein_g=macros["protein_g"],
            protein_calories=macros["protein_calories"],
            fat_g=macros["fat_g"],
            fat_calories=macros["fat_calories"],
            carbs_g=macros["carbs_g"],
            carbs_calories=macros["carbs_calories"],
            fitness_level=user_input.fitness_level,
            training_days=user_input.training_days,
            training_location=user_input.training_location,
        )
