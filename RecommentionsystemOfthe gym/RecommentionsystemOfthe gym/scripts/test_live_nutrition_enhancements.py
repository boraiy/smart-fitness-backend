"""Live verification script for Goal-Driven Nutrition Engine & Zero-Repetition Enhancements.

Demonstrates:
1. Bulking Nutrition Plan:
   - High-carbohydrate and high-protein breakfast.
   - Lunch with protein portion + plate of rice or pasta + vegetable (cooked spinach or broccoli).
   - Zero food repetition across all meals in the day.
2. Comparison against Cutting Plan demonstrating dynamic food item selection (not just quantity changes).
"""

import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.calculators import UserAssessmentEngine
from app.nutrition_engine import NutritionEngine
from app.schemas import NutritionInput, UserAssessmentInput


def main():
    engine = NutritionEngine()

    print("=" * 80)
    print("1. GENERATING BULKING NUTRITION PLAN (4 MEALS)")
    print("=" * 80)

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
    nut_input = NutritionInput(
        meal_frequency=4,
        minimum_budget=0.0,
        maximum_budget=1000.0,
    )

    plan = engine.generate_plan(assessment, nut_input)

    print(f"Goal: {plan.goal.upper()}")
    print(f"Target Calories: {plan.target_calories} kcal | Actual: {plan.actual_calories} kcal ({plan.calorie_deviation_percent:+.2f}%)")
    print(f"Target Protein: {plan.target_protein_g}g | Actual: {plan.actual_protein_g}g")
    print(f"Target Carbs: {plan.target_carbs_g}g | Actual: {plan.actual_carbs_g}g")
    print(f"Target Fat: {plan.target_fat_g}g | Actual: {plan.actual_fat_g}g")
    print(f"Diversity Score: {plan.diversity_score * 100:.1f}%")
    print(f"Repetitions Across Meals: {len(plan.repetition_metadata)}")
    print("-" * 80)

    all_foods = []
    for m in plan.meals:
        print(f"\n--- {m.meal_name.upper()} ({m.meal_calories} kcal | P: {m.meal_protein_g}g | C: {m.meal_carbs_g}g | F: {m.meal_fat_g}g) ---")
        for f in m.foods:
            all_foods.append(f.food_id)
            print(f"  * {f.food_name}: {f.quantity}x {f.serving_unit} ({f.serving_weight_g}g) -> {f.calories} kcal, {f.protein_g}g P, {f.carbs_g}g C, {f.fat_g}g F")

    print("\n" + "=" * 80)
    print("REPETITION ANALYSIS:")
    unique_ids = set(all_foods)
    print(f"Total Food Items in Day: {len(all_foods)}")
    print(f"Unique Food IDs: {len(unique_ids)}")
    if len(all_foods) == len(unique_ids):
        print(">>> SUCCESS: ZERO FOOD REPETITIONS! Every single food item in the day is 100% unique!")
    else:
        print(">>> WARNING: Repetitions detected!")

    print("\n" + "=" * 80)
    print("2. COMPARING BULKING VS CUTTING FOOD ITEM SELECTION")
    print("=" * 80)

    cutting_input = UserAssessmentInput(
        weight_kg=80.0,
        height_cm=180.0,
        age=25,
        sex="male",
        fitness_level="intermediate",
        goal="cutting",
        meal_frequency=4,
        training_days=4,
    )
    cutting_assessment = UserAssessmentEngine.calculate_assessment(cutting_input)
    cutting_plan = engine.generate_plan(cutting_assessment, nut_input)

    bulking_set = {f.food_name for m in plan.meals for f in m.foods}
    cutting_set = {f.food_name for m in cutting_plan.meals for f in m.foods}

    print("Foods in Bulking Plan:")
    for fn in sorted(bulking_set):
        print(f"  + {fn}")

    print("\nFoods in Cutting Plan:")
    for fn in sorted(cutting_set):
        print(f"  - {fn}")

    only_bulking = bulking_set - cutting_set
    only_cutting = cutting_set - bulking_set
    print(f"\nDistinct items only in Bulking: {only_bulking}")
    print(f"Distinct items only in Cutting: {only_cutting}")
    print(f"Total differences in food selection: {len(only_bulking) + len(only_cutting)}")
    print("=" * 80)


if __name__ == "__main__":
    main()
