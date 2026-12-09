"""Smart Food Replacement / Food Substitution Service for Phase 9.

Calculates nutritionally compatible alternatives from the authoritative Egyptian food database
using multi-objective distance optimization across calories, protein, carbohydrates, and fat,
with dynamic quantity scaling and category compatibility.
"""

import re
from typing import Dict, List, Optional

from app.recommendation.exceptions import FoodNotFoundError
from app.recommendation.nutrition_engine import FoodDataLoader
from app.recommendation.schemas import (
    FoodItem,
    FoodReplacementCandidate,
    FoodReplacementRequest,
    FoodReplacementResponse,
    OriginalFoodSummary,
    TargetNutritionSummary,
)

# Configurable multi-objective nutritional deviation weights
DEFAULT_NUTRITION_WEIGHTS: Dict[str, float] = {
    "calorie_deviation": 0.30,
    "protein_deviation": 0.35,
    "carbs_deviation": 0.20,
    "fat_deviation": 0.15,
}

# Practical candidate serving multiplier boundaries
MIN_SERVING_MULTIPLIER = 0.20
MAX_SERVING_MULTIPLIER = 5.00


def parse_serving_grams(serving_str: str) -> float:
    """Extract gram weight from serving description string.

    Examples:
        '1 egg (50 g)' -> 50.0
        '100 g' -> 100.0
        '1 serving (105 g)' -> 105.0
        '1 cup (170 g)' -> 170.0
        '40 g (dry)' -> 40.0
    """
    if not serving_str:
        return 100.0

    # Match parenthetical grams first: e.g. "(50 g)" or "(105 g)"
    paren_match = re.search(r"\((\d+(?:\.\d+)?)\s*g\)", serving_str, re.IGNORECASE)
    if paren_match:
        try:
            return float(paren_match.group(1))
        except ValueError:
            pass

    # Match direct grams: e.g. "100 g", "40 g (dry)"
    g_match = re.search(r"(\d+(?:\.\d+)?)\s*g", serving_str, re.IGNORECASE)
    if g_match:
        try:
            return float(g_match.group(1))
        except ValueError:
            pass

    return 100.0


class SmartFoodReplacementService:
    """Nutritional distance optimizer finding authentic food replacements with dynamic quantity calculation."""

    def __init__(
        self,
        foods: Optional[List[FoodItem]] = None,
        weights: Optional[Dict[str, float]] = None,
    ):
        """Initialize replacement service with authoritative food records."""
        self.foods: List[FoodItem] = foods if foods is not None else FoodDataLoader.load_dataset()
        self.food_map: Dict[int, FoodItem] = {f.id: f for f in self.foods}
        self.weights: Dict[str, float] = dict(weights if weights is not None else DEFAULT_NUTRITION_WEIGHTS)

    def get_food_by_id(self, food_id: int) -> Optional[FoodItem]:
        """Lookup food record by authoritative database ID."""
        return self.food_map.get(food_id)

    def find_replacements(self, request: FoodReplacementRequest) -> FoodReplacementResponse:
        """Find ranked, nutritionally compatible alternatives for an original food portion.

        Args:
            request: Validated FoodReplacementRequest payload.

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

        # Determine serving multiplier and quantity in grams
        if request.quantity_g is not None and request.quantity_g > 0:
            quantity_g = float(request.quantity_g)
            servings = quantity_g / orig_base_g if orig_base_g > 0 else 1.0
        elif request.quantity is not None and request.quantity > 0:
            servings = float(request.quantity)
            quantity_g = round(servings * orig_base_g, 1)
        else:
            servings = 1.0
            quantity_g = orig_base_g

        # Compute exact target nutritional contribution
        target_calories = round(original_food.calories * servings, 2)
        target_protein = round(original_food.protein_g * servings, 2)
        target_carbs = round(original_food.carbs_g * servings, 2)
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
            calories=target_calories,
            protein_g=target_protein,
            carbs_g=target_carbs,
            fat_g=target_fat,
            cost=orig_cost,
        )

        target_summary = TargetNutritionSummary(
            calories=target_calories,
            protein_g=target_protein,
            carbs_g=target_carbs,
            fat_g=target_fat,
        )

        # Multi-objective weights
        w_cal = self.weights.get("calorie_deviation", 0.30)
        w_pro = self.weights.get("protein_deviation", 0.35)
        w_carb = self.weights.get("carbs_deviation", 0.20)
        w_fat = self.weights.get("fat_deviation", 0.15)

        denom_cal = max(target_calories, 10.0)
        denom_pro = max(target_protein, 1.0)
        denom_carb = max(target_carbs, 1.0)
        denom_fat = max(target_fat, 1.0)

        y_cal = target_calories / denom_cal
        y_pro = target_protein / denom_pro
        y_carb = target_carbs / denom_carb
        y_fat = target_fat / denom_fat

        candidates: List[FoodReplacementCandidate] = []

        for candidate in self.foods:
            # Rule: Exclude the original food itself
            if candidate.id == original_food.id:
                continue

            c_cal = candidate.calories
            c_pro = candidate.protein_g
            c_carb = candidate.carbs_g
            c_fat = candidate.fat_g

            # Avoid degenerate zero-nutrient items
            if (c_cal + c_pro + c_carb + c_fat) <= 0.0:
                continue

            x_cal = c_cal / denom_cal
            x_pro = c_pro / denom_pro
            x_carb = c_carb / denom_carb
            x_fat = c_fat / denom_fat

            # Closed-form weighted least-squares solution for optimal candidate quantity multiplier q*
            num = (
                (w_cal * x_cal * y_cal)
                + (w_pro * x_pro * y_pro)
                + (w_carb * x_carb * y_carb)
                + (w_fat * x_fat * y_fat)
            )
            den = (
                (w_cal * (x_cal ** 2))
                + (w_pro * (x_pro ** 2))
                + (w_carb * (x_carb ** 2))
                + (w_fat * (x_fat ** 2))
            )

            if den <= 1e-6:
                continue

            q_raw = num / den
            # Constrain to practical realistic serving range
            q_opt = max(MIN_SERVING_MULTIPLIER, min(MAX_SERVING_MULTIPLIER, q_raw))
            cand_servings = round(q_opt, 2)

            # Compute actual nutrition delivered by candidate portion
            cand_cals = round(c_cal * cand_servings, 2)
            cand_pro = round(c_pro * cand_servings, 2)
            cand_carb = round(c_carb * cand_servings, 2)
            cand_fat = round(c_fat * cand_servings, 2)

            # Calculate relative deviations
            cal_dev_pct = round(((cand_cals - target_calories) / max(target_calories, 1.0)) * 100, 2)
            pro_dev_pct = round(((cand_pro - target_protein) / max(target_protein, 1.0)) * 100, 2)
            carb_dev_pct = round(((cand_carb - target_carbs) / max(target_carbs, 1.0)) * 100, 2)
            fat_dev_pct = round(((cand_fat - target_fat) / max(target_fat, 1.0)) * 100, 2)

            # Normalized nutritional distance
            raw_dist = (
                w_cal * (abs(cand_cals - target_calories) / max(target_calories, 1.0))
                + w_pro * (abs(cand_pro - target_protein) / max(target_protein, 1.0))
                + w_carb * (abs(cand_carb - target_carbs) / max(target_carbs, 1.0))
                + w_fat * (abs(cand_fat - target_fat) / max(target_fat, 1.0))
            )

            # Category and food group compatibility bonus
            category_match = False
            if request.meal_name and (
                request.meal_name.strip().lower() in candidate.category.lower()
                or candidate.category.lower() in request.meal_name.strip().lower()
            ):
                category_match = True
            elif original_food.category and (
                original_food.category.strip().lower() == candidate.category.strip().lower()
            ):
                category_match = True

            food_group_match = bool(
                original_food.food_group
                and candidate.food_group
                and original_food.food_group.strip().lower() == candidate.food_group.strip().lower()
            )

            if food_group_match:
                raw_dist *= 0.85
            elif category_match:
                raw_dist *= 0.90

            similarity = round(max(0.01, min(1.0, 1.0 / (1.0 + raw_dist))), 4)

            # Calculate candidate gram weight
            cand_base_g = parse_serving_grams(candidate.serving)
            cand_quantity_g = round(cand_servings * cand_base_g, 1)

            # Evaluate budget awareness
            cand_cost = round(candidate.price * cand_servings, 2)
            has_price_info = candidate.price > 0 or original_food.price > 0
            if not has_price_info:
                budget_impact = "Price information unavailable for this food."
                price_available = False
            else:
                price_available = True
                diff = cand_cost - orig_cost
                diff_str = f"+{diff:.2f}" if diff > 0 else f"{diff:.2f}"
                budget_impact = f"Cost: {cand_cost:.2f} EGP (Diff: {diff_str} EGP)"

            candidates.append(
                FoodReplacementCandidate(
                    food_id=candidate.id,
                    name=candidate.english_name,
                    name_arabic=candidate.arabic_name,
                    category=candidate.category,
                    food_group=candidate.food_group,
                    quantity_g=cand_quantity_g,
                    serving_quantity=cand_servings,
                    serving_unit=candidate.serving,
                    calories=cand_cals,
                    protein_g=cand_pro,
                    carbs_g=cand_carb,
                    fat_g=cand_fat,
                    cost=cand_cost,
                    price_available=price_available,
                    budget_impact=budget_impact,
                    calorie_deviation_percent=cal_dev_pct,
                    protein_deviation_percent=pro_dev_pct,
                    carbs_deviation_percent=carb_dev_pct,
                    fat_deviation_percent=fat_dev_pct,
                    similarity_score=similarity,
                )
            )

        # Sort candidates: highest similarity score first, then lowest calorie deviation
        candidates.sort(
            key=lambda c: (-c.similarity_score, abs(c.calorie_deviation_percent))
        )

        top_candidates = candidates[: request.limit]

        return FoodReplacementResponse(
            original_food=original_summary,
            target_nutrition=target_summary,
            alternatives=top_candidates,
        )
