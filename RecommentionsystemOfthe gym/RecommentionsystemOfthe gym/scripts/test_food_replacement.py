"""Phase 9 Smart Food Replacement Demonstration Script.

Demonstrates the complete end-to-end food replacement workflow:
1. Dynamically resolves real food items from the authoritative Egyptian dataset.
2. Formulates a replacement request with target portion size.
3. Computes multi-objective nutritional distance and ranks alternatives.
4. Selects an alternative and applies the substitution.
5. Recalculates meal totals and daily nutritional aggregates.
"""

import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from app.food_replacement import SmartFoodReplacementService
from app.nutrition_engine import FoodDataLoader
from app.schemas import FoodPlanItem, FoodReplacementRequest, MealPlan


if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        reconfig = getattr(sys.stdout, "reconfigure", None)
        if callable(reconfig):
            reconfig(encoding="utf-8", errors="replace")
    except Exception:
        pass


def run_demonstration():
    print("=" * 76)
    print("Smart Adaptive Gym & Nutrition Recommendation System — Phase 9")
    print("Smart Food Replacement & Dynamic Macro Adaptation Demonstration")
    print("=" * 76)

    service = SmartFoodReplacementService()

    # Step 1: Resolve a real food dynamically from database
    original_target = None
    for food in service.foods:
        if "egg" in food.english_name.lower():
            original_target = food
            break

    if not original_target:
        original_target = service.foods[0]

    print(f"\n[Step 1] Selected Original Food from Dataset:")
    print(f"  Food ID     : #{original_target.id}")
    print(f"  English Name: {original_target.english_name}")
    print(f"  Arabic Name : {original_target.arabic_name}")
    print(f"  Category    : {original_target.category} ({original_target.food_group})")
    print(f"  Serving Unit: {original_target.serving}")
    print(f"  Per Serving : {original_target.calories} kcal | P: {original_target.protein_g}g | C: {original_target.carbs_g}g | F: {original_target.fat_g}g")

    # Step 2: Query smart food replacements
    req = FoodReplacementRequest(
        user_id="demo_athlete_01",
        food_id=original_target.id,
        quantity_g=100.0,
        meal_name="Breakfast",
        maximum_budget=200.0,
        limit=4,
    )

    print(f"\n[Step 2] Querying Smart Replacement Engine for {req.quantity_g}g portion...")
    res = service.find_replacements(req)

    print(f"\nTarget Nutritional Contribution:")
    print(f"  Calories: {res.target_nutrition.calories} kcal")
    print(f"  Protein : {res.target_nutrition.protein_g} g")
    print(f"  Carbs   : {res.target_nutrition.carbs_g} g")
    print(f"  Fat     : {res.target_nutrition.fat_g} g")

    print(f"\n[Step 3] Ranked Replacement Alternatives (Top {len(res.alternatives)}):")
    for idx, alt in enumerate(res.alternatives, 1):
        print(f"\n  Candidate #{idx}: {alt.name} ({alt.name_arabic})")
        print(f"    Food ID         : #{alt.food_id}")
        print(f"    Dynamic Portion : {alt.quantity_g} g ({alt.serving_quantity}x {alt.serving_unit})")
        print(f"    Nutritional Yield: {alt.calories} kcal | P: {alt.protein_g}g | C: {alt.carbs_g}g | F: {alt.fat_g}g")
        print(f"    Deviations      : Cal: {alt.calorie_deviation_percent:+.1f}% | Pro: {alt.protein_deviation_percent:+.1f}% | Carb: {alt.carbs_deviation_percent:+.1f}% | Fat: {alt.fat_deviation_percent:+.1f}%")
        print(f"    Similarity Score: {alt.similarity_score * 100:.1f}%")
        print(f"    Budget Status   : {alt.budget_impact}")

    # Step 4: Simulate user selection of Top Alternative
    selected_alt = res.alternatives[0]
    print(f"\n[Step 4] User Selects Alternative #1: '{selected_alt.name}' ({selected_alt.quantity_g} g)")

    # Simulate Meal Context before replacement
    orig_item = FoodPlanItem(
        food_id=original_target.id,
        food_name=original_target.english_name,
        food_name_arabic=original_target.arabic_name,
        quantity=res.original_food.serving_quantity,
        serving_unit=original_target.serving,
        calories=res.original_food.calories,
        protein_g=res.original_food.protein_g,
        carbs_g=res.original_food.carbs_g,
        fat_g=res.original_food.fat_g,
        cost=res.original_food.cost,
    )

    other_item = FoodPlanItem(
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

    initial_meal = MealPlan(
        meal_name="Breakfast",
        foods=[orig_item, other_item],
        meal_calories=round(orig_item.calories + other_item.calories, 2),
        meal_protein_g=round(orig_item.protein_g + other_item.protein_g, 2),
        meal_carbs_g=round(orig_item.carbs_g + other_item.carbs_g, 2),
        meal_fat_g=round(orig_item.fat_g + other_item.fat_g, 2),
        meal_cost=0.0,
    )

    initial_daily_cal = 2200.0
    initial_daily_pro = 145.0
    initial_daily_carb = 260.0
    initial_daily_fat = 65.0

    print(f"\n[Step 5] Recalculating Meal & Daily Totals:")
    print(f"  --- BEFORE REPLACEMENT ---")
    print(f"  Meal Calories : {initial_meal.meal_calories} kcal (P: {initial_meal.meal_protein_g}g, C: {initial_meal.meal_carbs_g}g, F: {initial_meal.meal_fat_g}g)")
    print(f"  Daily Calories: {initial_daily_cal} kcal (P: {initial_daily_pro}g, C: {initial_daily_carb}g, F: {initial_daily_fat}g)")

    # Execute substitution
    replacement_item = FoodPlanItem(
        food_id=selected_alt.food_id,
        food_name=selected_alt.name,
        food_name_arabic=selected_alt.name_arabic,
        quantity=selected_alt.serving_quantity,
        serving_unit=selected_alt.serving_unit,
        calories=selected_alt.calories,
        protein_g=selected_alt.protein_g,
        carbs_g=selected_alt.carbs_g,
        fat_g=selected_alt.fat_g,
        cost=selected_alt.cost,
    )

    updated_foods = [replacement_item, other_item]
    updated_meal_cal = round(sum(f.calories for f in updated_foods), 2)
    updated_meal_pro = round(sum(f.protein_g for f in updated_foods), 2)
    updated_meal_carb = round(sum(f.carbs_g for f in updated_foods), 2)
    updated_meal_fat = round(sum(f.fat_g for f in updated_foods), 2)

    updated_daily_cal = round(initial_daily_cal - orig_item.calories + selected_alt.calories, 2)
    updated_daily_pro = round(initial_daily_pro - orig_item.protein_g + selected_alt.protein_g, 2)
    updated_daily_carb = round(initial_daily_carb - orig_item.carbs_g + selected_alt.carbs_g, 2)
    updated_daily_fat = round(initial_daily_fat - orig_item.fat_g + selected_alt.fat_g, 2)

    print(f"\n  --- AFTER REPLACEMENT ---")
    print(f"  Meal Calories : {updated_meal_cal} kcal (P: {updated_meal_pro}g, C: {updated_meal_carb}g, F: {updated_meal_fat}g)")
    print(f"  Daily Calories: {updated_daily_cal} kcal (P: {updated_daily_pro}g, C: {updated_daily_carb}g, F: {updated_daily_fat}g)")
    print(f"\n[SUCCESS] Replacement executed with dynamic portion scaling and real-time total recalculation.")
    print("=" * 76)


if __name__ == "__main__":
    run_demonstration()
