"""Smart Food Replacement Domain Service for Phase 9.

Implements multi-objective nutritional distance optimization with dynamic portion sizing,
semantic meal context filtering, same-meal duplicate exclusion, and replacement application.
"""

from __future__ import annotations

import copy
import re
from typing import Dict, List, Optional

from app.recommendation.exceptions import FoodNotFoundError, NutritionPlanningError
from app.recommendation.food_categorization import FoodCategory, FoodClassifier, parse_serving_grams
from app.recommendation.nutrition_engine import CALORIE_TOLERANCE_PERCENT, FoodDataLoader
from app.recommendation.schemas import (
    ApplyReplacementRequest,
    ApplyReplacementResponse,
    FoodItem,
    FoodPlanItem,
    FoodReplacementCandidate,
    FoodReplacementResponse,
    MealPlan,
    NutritionPlan,
    OriginalFoodSummary,
    ReplaceFoodRequest,
    TargetNutritionSummary,
)

# Configurable multi-objective nutritional distance weights (tunable constants)
DEFAULT_REPLACEMENT_WEIGHTS: Dict[str, float] = {
    "calorie_error": 0.35,
    "protein_error": 0.30,
    "carb_error": 0.20,
    "fat_error": 0.15,
}

# Practical candidate portion boundaries
MIN_PORTION_MULTIPLIER = 0.20
MAX_PORTION_MULTIPLIER = 5.00


class FoodReplacementService:
    """Production domain service providing nutritional replacement search and application."""

    def __init__(
        self,
        foods: Optional[List[FoodItem]] = None,
        weights: Optional[Dict[str, float]] = None,
    ) -> None:
        """Initialize service with authoritative Egyptian food records."""
        self.foods: List[FoodItem] = foods if foods is not None else FoodDataLoader.load_dataset()
        self.food_map: Dict[int, FoodItem] = {f.id: f for f in self.foods}
        self.weights: Dict[str, float] = dict(weights if weights is not None else DEFAULT_REPLACEMENT_WEIGHTS)

    def get_food_by_id(self, food_id: int) -> Optional[FoodItem]:
        """Lookup food record by authoritative database ID."""
        return self.food_map.get(food_id)

    def find_replacements(self, request: ReplaceFoodRequest) -> FoodReplacementResponse:
        """Find ranked, nutritionally compatible alternatives for an original food portion.

        Args:
            request: Validated ReplaceFoodRequest payload.

        Returns:
            FoodReplacementResponse with original food context, target nutrition, and top alternatives.

        Raises:
            FoodNotFoundError: If food_id does not exist in the database.
        """
        original_food = self.get_food_by_id(request.food_id)
        if not original_food:
            raise FoodNotFoundError(
                f"Food item with ID {request.food_id} not found in authoritative food database."
            )

        orig_base_g = parse_serving_grams(original_food.serving)

        # Determine portion multiplier and quantity in grams
        if request.quantity_g is not None and request.quantity_g > 0:
            quantity_g = float(request.quantity_g)
            servings = quantity_g / orig_base_g if orig_base_g > 0 else 1.0
        elif request.quantity is not None and request.quantity > 0:
            servings = float(request.quantity)
            quantity_g = round(servings * orig_base_g, 1)
        else:
            servings = 1.0
            quantity_g = orig_base_g

        # Compute exact target nutritional yield
        target_cal = round(original_food.calories * servings, 2)
        target_pro = round(original_food.protein_g * servings, 2)
        target_carb = round(original_food.carbs_g * servings, 2)
        target_fat = round(original_food.fat_g * servings, 2)
        orig_cost = round(original_food.price * servings, 2)

        original_summary = OriginalFoodSummary(
            food_id=original_food.id,
            name=original_food.english_name,
            name_arabic=original_food.arabic_name,
            category=original_food.category,
            food_group=original_food.food_group,
            quantity_g=round(quantity_g, 1),
            serving_quantity=round(servings, 2),
            serving_unit=original_food.serving,
            calories=target_cal,
            protein_g=target_pro,
            carbs_g=target_carb,
            fat_g=target_fat,
            cost=orig_cost,
        )

        target_summary = TargetNutritionSummary(
            calories=target_cal,
            protein_g=target_pro,
            carbs_g=target_carb,
            fat_g=target_fat,
        )

        # Classify original food
        orig_primary, orig_secondaries = FoodClassifier.classify(original_food)
        orig_all_cats = {orig_primary} | set(orig_secondaries)

        # Set of IDs to exclude (original food + any other food in same meal)
        excluded_ids = {original_food.id}
        if request.current_meal_foods:
            excluded_ids.update(request.current_meal_foods)

        # Weights
        w_cal = self.weights.get("calorie_error", 0.35)
        w_pro = self.weights.get("protein_error", 0.30)
        w_carb = self.weights.get("carb_error", 0.20)
        w_fat = self.weights.get("fat_error", 0.15)

        denom_cal = max(target_cal, 10.0)
        denom_pro = max(target_pro, 1.0)
        denom_carb = max(target_carb, 1.0)
        denom_fat = max(target_fat, 1.0)

        y_cal = target_cal / denom_cal
        y_pro = target_pro / denom_pro
        y_carb = target_carb / denom_carb
        y_fat = target_fat / denom_fat

        candidates: List[FoodReplacementCandidate] = []

        for candidate in self.foods:
            # Rule: Exclude original food and foods already in the same meal
            if candidate.id in excluded_ids:
                continue

            c_cal = candidate.calories
            c_pro = candidate.protein_g
            c_carb = candidate.carbs_g
            c_fat = candidate.fat_g

            if (c_cal + c_pro + c_carb + c_fat) <= 0.0:
                continue

            x_cal = c_cal / denom_cal
            x_pro = c_pro / denom_pro
            x_carb = c_carb / denom_carb
            x_fat = c_fat / denom_fat

            # Closed-form weighted least-squares optimal serving multiplier q*
            numerator = (
                w_cal * y_cal * x_cal
                + w_pro * y_pro * x_pro
                + w_carb * y_carb * x_carb
                + w_fat * y_fat * x_fat
            )
            denominator = (
                w_cal * (x_cal ** 2)
                + w_pro * (x_pro ** 2)
                + w_carb * (x_carb ** 2)
                + w_fat * (x_fat ** 2)
            )

            if denominator <= 0:
                continue

            q_star = numerator / denominator
            q_star = max(MIN_PORTION_MULTIPLIER, min(MAX_PORTION_MULTIPLIER, q_star))

            cand_cal = round(c_cal * q_star, 2)
            cand_pro = round(c_pro * q_star, 2)
            cand_carb = round(c_carb * q_star, 2)
            cand_fat = round(c_fat * q_star, 2)

            # Normalized deviation errors
            dev_cal = abs(cand_cal - target_cal) / denom_cal
            dev_pro = abs(cand_pro - target_pro) / denom_pro
            dev_carb = abs(cand_carb - target_carb) / denom_carb
            dev_fat = abs(cand_fat - target_fat) / denom_fat

            raw_distance = (
                w_cal * dev_cal
                + w_pro * dev_pro
                + w_carb * dev_carb
                + w_fat * dev_fat
            )

            # Classify candidate
            cand_primary, cand_secondaries = FoodClassifier.classify(candidate)
            cand_all_cats = {cand_primary} | set(cand_secondaries)

            context_bonus = 0.0

            # 1. Primary category compatibility
            if orig_primary == cand_primary:
                context_bonus += 0.15
            elif orig_all_cats & cand_all_cats:
                context_bonus += 0.08

            # 2. Strict category alignment for specific types
            if orig_primary == FoodCategory.VEGETABLE and cand_primary != FoodCategory.VEGETABLE:
                raw_distance += 0.40
            if orig_primary == FoodCategory.FRUIT and cand_primary != FoodCategory.FRUIT:
                raw_distance += 0.40

            # 3. Meal context compatibility
            meal_name_lower = (request.meal_name or "").lower()
            if "breakfast" in meal_name_lower:
                if candidate.category == "Breakfast" or cand_primary in (FoodCategory.DAIRY, FoodCategory.LEGUME):
                    context_bonus += 0.05
            elif any(m in meal_name_lower for m in ("lunch", "dinner")):
                if candidate.category == "Main Meal" or cand_primary in (FoodCategory.PROTEIN_ANIMAL, FoodCategory.MIXED_MEAL):
                    context_bonus += 0.05

            # 4. Same-day heavy repetition penalty
            if request.daily_foods_used and candidate.id in request.daily_foods_used:
                raw_distance += 0.20

            final_distance = max(0.0, raw_distance - context_bonus)
            final_distance = round(min(1.0, final_distance), 4)
            similarity_score = round(max(0.0, 1.0 - final_distance), 3)

            # Calculate candidate grams and serving
            cand_base_g = parse_serving_grams(candidate.serving)
            cand_grams = round(q_star * cand_base_g, 1)

            # Macro deviation percentages
            cal_dev_pct = round(((cand_cal - target_cal) / denom_cal) * 100, 2)
            pro_dev_pct = round(((cand_pro - target_pro) / denom_pro) * 100, 2)
            carb_dev_pct = round(((cand_carb - target_carb) / denom_carb) * 100, 2)
            fat_dev_pct = round(((cand_fat - target_fat) / denom_fat) * 100, 2)

            # Budget awareness
            cand_cost = round(candidate.price * q_star, 2)
            price_avail = candidate.price > 0
            if price_avail and orig_cost > 0:
                cost_diff = cand_cost - orig_cost
                sign = "+" if cost_diff >= 0 else "-"
                budget_impact = f"Budget impact: {sign}{abs(cost_diff):.2f} EGP (Total: {cand_cost:.2f} EGP)"
            elif price_avail:
                budget_impact = f"Cost: {cand_cost:.2f} EGP"
            else:
                budget_impact = "Price information unavailable for this food."

            candidates.append(
                FoodReplacementCandidate(
                    food_id=candidate.id,
                    name=candidate.english_name,
                    name_arabic=candidate.arabic_name,
                    category=candidate.category,
                    food_group=candidate.food_group,
                    quantity_g=cand_grams,
                    serving_quantity=round(q_star, 2),
                    serving_unit=candidate.serving,
                    calories=cand_cal,
                    protein_g=cand_pro,
                    carbs_g=cand_carb,
                    fat_g=cand_fat,
                    cost=cand_cost,
                    price_available=price_avail,
                    budget_impact=budget_impact,
                    calorie_deviation_percent=cal_dev_pct,
                    protein_deviation_percent=pro_dev_pct,
                    carbs_deviation_percent=carb_dev_pct,
                    fat_deviation_percent=fat_dev_pct,
                    similarity_score=similarity_score,
                    nutrition_distance=final_distance,
                )
            )

        # Sort by distance ascending (similarity score descending)
        candidates.sort(key=lambda c: (c.nutrition_distance, -c.similarity_score))
        top_candidates = candidates[: request.limit]

        return FoodReplacementResponse(
            original_food=original_summary,
            target_nutrition=target_summary,
            alternatives=top_candidates,
        )

    def apply_replacement(self, request: ApplyReplacementRequest) -> ApplyReplacementResponse:
        """Apply a food replacement into an existing meal plan and recalculate all aggregates.

        Args:
            request: Validated ApplyReplacementRequest payload.

        Returns:
            ApplyReplacementResponse containing the fully recalculated NutritionPlan.

        Raises:
            FoodNotFoundError: If replacement food ID does not exist in dataset.
            NutritionPlanningError: If target meal or original food cannot be found.
        """
        replacement_food = self.get_food_by_id(request.replacement_food_id)
        if not replacement_food:
            raise FoodNotFoundError(
                f"Replacement food ID {request.replacement_food_id} not found in database."
            )

        # Deep clone the incoming nutrition plan
        plan_dict = request.nutrition_plan.model_dump()
        target_meal = None
        target_food_idx = -1

        for meal in plan_dict["meals"]:
            if meal["meal_name"].strip().lower() == request.meal_name.strip().lower():
                target_meal = meal
                for idx, f in enumerate(meal["foods"]):
                    if f["food_id"] == request.original_food_id:
                        target_food_idx = idx
                        break
                break

        if target_meal is None:
            raise NutritionPlanningError(f"Meal '{request.meal_name}' not found in provided plan.")
        if target_food_idx < 0:
            raise NutritionPlanningError(
                f"Original food ID {request.original_food_id} not found in meal '{request.meal_name}'."
            )

        original_item = target_meal["foods"][target_food_idx]
        orig_base_g = parse_serving_grams(original_item["serving_unit"])
        repl_base_g = parse_serving_grams(replacement_food.serving)

        # Calculate replacement portion
        if request.replacement_quantity_g is not None and request.replacement_quantity_g > 0:
            repl_qty = request.replacement_quantity_g / repl_base_g if repl_base_g > 0 else 1.0
            repl_grams = round(request.replacement_quantity_g, 1)
        elif request.replacement_quantity is not None and request.replacement_quantity > 0:
            repl_qty = float(request.replacement_quantity)
            repl_grams = round(repl_qty * repl_base_g, 1)
        else:
            # Query candidate portion via distance optimizer
            query = ReplaceFoodRequest(
                food_id=request.original_food_id,
                quantity=original_item["quantity"],
                meal_name=request.meal_name,
                limit=1,
            )
            repl_alts = self.find_replacements(query).alternatives
            matched = next((a for a in repl_alts if a.food_id == replacement_food.id), None)
            if matched:
                repl_qty = matched.serving_quantity
                repl_grams = matched.quantity_g
            else:
                # Direct calorie scaling
                repl_qty = original_item["calories"] / max(replacement_food.calories, 1.0)
                repl_grams = round(repl_qty * repl_base_g, 1)

        # Create new FoodPlanItem dict
        new_food_dict = {
            "food_id": replacement_food.id,
            "food_name": replacement_food.english_name,
            "food_name_arabic": replacement_food.arabic_name,
            "quantity": round(repl_qty, 2),
            "serving_unit": replacement_food.serving,
            "calories": round(replacement_food.calories * repl_qty, 2),
            "protein_g": round(replacement_food.protein_g * repl_qty, 2),
            "carbs_g": round(replacement_food.carbs_g * repl_qty, 2),
            "fat_g": round(replacement_food.fat_g * repl_qty, 2),
            "cost": round(replacement_food.price * repl_qty, 2),
            "serving_weight_g": repl_grams,
            "replace_available": True,
            "cost_available": replacement_food.price > 0,
        }

        # Drop-in replace item
        target_meal["foods"][target_food_idx] = new_food_dict

        # Recalculate Meal Totals
        target_meal["meal_calories"] = round(sum(f["calories"] for f in target_meal["foods"]), 2)
        target_meal["meal_protein_g"] = round(sum(f["protein_g"] for f in target_meal["foods"]), 2)
        target_meal["meal_carbs_g"] = round(sum(f["carbs_g"] for f in target_meal["foods"]), 2)
        target_meal["meal_fat_g"] = round(sum(f["fat_g"] for f in target_meal["foods"]), 2)
        target_meal["meal_cost"] = round(sum(f["cost"] for f in target_meal["foods"]), 2)

        # Recalculate Daily Totals across all meals
        actual_calories = round(sum(m["meal_calories"] for m in plan_dict["meals"]), 2)
        actual_protein = round(sum(m["meal_protein_g"] for m in plan_dict["meals"]), 2)
        actual_carbs = round(sum(m["meal_carbs_g"] for m in plan_dict["meals"]), 2)
        actual_fat = round(sum(m["meal_fat_g"] for m in plan_dict["meals"]), 2)
        actual_cost = round(sum(m["meal_cost"] for m in plan_dict["meals"]), 2)

        plan_dict["actual_calories"] = actual_calories
        plan_dict["actual_protein_g"] = actual_protein
        plan_dict["actual_carbs_g"] = actual_carbs
        plan_dict["actual_fat_g"] = actual_fat
        plan_dict["actual_daily_cost"] = actual_cost

        # Recalculate Deviation percentages
        tgt_cal = plan_dict["target_calories"]
        tgt_pro = plan_dict["target_protein_g"]
        tgt_carb = plan_dict["target_carbs_g"]
        tgt_fat = plan_dict["target_fat_g"]

        plan_dict["calorie_deviation_percent"] = round(((actual_calories - tgt_cal) / tgt_cal) * 100, 2)
        plan_dict["protein_deviation_percent"] = round(((actual_protein - tgt_pro) / tgt_pro) * 100, 2)
        plan_dict["carbs_deviation_percent"] = round(((actual_carbs - tgt_carb) / tgt_carb) * 100, 2)
        plan_dict["fat_deviation_percent"] = round(((actual_fat - tgt_fat) / tgt_fat) * 100, 2)

        # Recalculate budget feasibility
        max_b = plan_dict.get("maximum_budget", 0)
        min_b = plan_dict.get("minimum_budget", 0)
        if max_b > 0:
            plan_dict["budget_feasible"] = (actual_cost <= max_b) and (actual_cost >= min_b)

        updated_plan = NutritionPlan.model_validate(plan_dict)

        return ApplyReplacementResponse(
            success=True,
            updated_plan=updated_plan,
            message=(
                f"Successfully replaced '{original_item['food_name']}' with '{replacement_food.english_name}' "
                f"({repl_grams}g) in {request.meal_name}. Daily totals recalculated."
            ),
        )
