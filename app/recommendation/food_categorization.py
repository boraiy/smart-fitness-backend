"""Semantic Food Categorization Layer for Phase 9.

Provides deterministic, multi-attribute classification for the Egyptian food database
without mutating the authoritative CSV source.
"""

from __future__ import annotations

import re
from enum import Enum
from typing import List, Tuple

from app.recommendation.schemas import FoodItem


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

    paren_match = re.search(r"\((\d+(?:\.\d+)?)\s*g\)", serving_str, re.IGNORECASE)
    if paren_match:
        try:
            return float(paren_match.group(1))
        except ValueError:
            pass

    g_match = re.search(r"(\d+(?:\.\d+)?)\s*g", serving_str, re.IGNORECASE)
    if g_match:
        try:
            return float(g_match.group(1))
        except ValueError:
            pass

    return 100.0


class FoodCategory(str, Enum):
    """Semantic food categories for nutrition composition and diversity optimization."""

    PROTEIN_ANIMAL = "PROTEIN_ANIMAL"
    PROTEIN_PLANT = "PROTEIN_PLANT"
    CARBOHYDRATE = "CARBOHYDRATE"
    HEALTHY_FAT = "HEALTHY_FAT"
    VEGETABLE = "VEGETABLE"
    FRUIT = "FRUIT"
    DAIRY = "DAIRY"
    LEGUME = "LEGUME"
    MIXED_MEAL = "MIXED_MEAL"
    OTHER = "OTHER"


class FoodClassifier:
    """Deterministic semantic classifier mapping Egyptian food items to primary and secondary categories."""

    @classmethod
    def classify(cls, food: FoodItem) -> Tuple[FoodCategory, List[FoodCategory]]:
        """Classify a food item into (primary_category, secondary_categories).

        Args:
            food: Authoritative FoodItem instance.

        Returns:
            Tuple of (primary_category, list_of_secondary_categories).
        """
        fg = (food.food_group or "").strip()
        name_en = (food.english_name or "").lower()
        name_ar = (food.arabic_name or "").strip()
        p = food.protein_g
        c = food.carbs_g
        f = food.fat_g
        cal = max(food.calories, 1.0)

        # Canonical Category Mapping
        if fg == "PROTEIN":
            return FoodCategory.PROTEIN_ANIMAL, ([FoodCategory.HEALTHY_FAT] if f >= 5.0 else [])
        if fg == "CARBOHYDRATE":
            return FoodCategory.CARBOHYDRATE, ([FoodCategory.PROTEIN_PLANT] if p >= 5.0 else [])
        if fg == "VEGETABLE":
            return FoodCategory.VEGETABLE, ([FoodCategory.CARBOHYDRATE] if c >= 5.0 else [])
        if fg == "FRUIT":
            return FoodCategory.FRUIT, [FoodCategory.CARBOHYDRATE]
        if fg == "DAIRY":
            secondaries = []
            if p >= 5.0:
                secondaries.append(FoodCategory.PROTEIN_ANIMAL)
            if c >= 5.0:
                secondaries.append(FoodCategory.CARBOHYDRATE)
            if f >= 5.0:
                secondaries.append(FoodCategory.HEALTHY_FAT)
            return FoodCategory.DAIRY, secondaries
        if fg == "HEALTHY_FAT":
            return FoodCategory.HEALTHY_FAT, ([FoodCategory.PROTEIN_PLANT] if p >= 5.0 else [])
        if fg == "LEGUME":
            return FoodCategory.LEGUME, [FoodCategory.PROTEIN_PLANT, FoodCategory.CARBOHYDRATE]
        if fg == "HERB_EXTRA":
            return FoodCategory.VEGETABLE, []

        # 1. Vegetables
        if fg == "Vegetables" or "salad" in name_en or "cucumber" in name_en or "tomato" in name_en:
            secondaries = [FoodCategory.CARBOHYDRATE] if c >= 5.0 else []
            return FoodCategory.VEGETABLE, secondaries

        # 2. Fruits
        if fg == "Fruits" or any(w in name_en for w in ("apple", "banana", "orange", "dates", "guava", "watermelon")):
            secondaries = [FoodCategory.CARBOHYDRATE]
            return FoodCategory.FRUIT, secondaries

        # 3. Nuts & Seeds
        if fg == "Nuts & Seeds" or any(w in name_en for w in ("almonds", "walnuts", "peanuts", "cashews", "pistachio")):
            secondaries = [FoodCategory.PROTEIN_PLANT] if p >= 4.0 else []
            return FoodCategory.HEALTHY_FAT, secondaries

        # 4. Animal Proteins (Poultry, Meat, Fish, Seafood)
        if fg in ("Poultry & Meat", "Fish & Seafood") or any(
            w in name_en for w in ("chicken", "meat", "beef", "tuna", "fish", "turkey", "kofta", "liver", "steak")
        ):
            secondaries = []
            if f >= 5.0:
                secondaries.append(FoodCategory.HEALTHY_FAT)
            return FoodCategory.PROTEIN_ANIMAL, secondaries

        # 5. Dairy & Eggs
        if fg == "Dairy & Eggs" or any(w in name_en for w in ("egg", "cheese", "milk", "yogurt", "cottage", "laban", "omelette")):
            if "egg" in name_en or "omelette" in name_en:
                secondaries = [FoodCategory.HEALTHY_FAT] if f >= 4.0 else []
                return FoodCategory.PROTEIN_ANIMAL, secondaries
            # Dairy
            secondaries = []
            if p >= 5.0:
                secondaries.append(FoodCategory.PROTEIN_ANIMAL)
            if c >= 5.0:
                secondaries.append(FoodCategory.CARBOHYDRATE)
            if f >= 5.0:
                secondaries.append(FoodCategory.HEALTHY_FAT)
            return FoodCategory.DAIRY, secondaries

        # 6. Legumes & Plant Proteins
        is_legume = fg == "Plant Protein" or any(
            w in name_en for w in ("ful", "beans", "chickpea", "lentil", "hummus", "lupin", "fava", "falafel", "taameya")
        ) or any(w in name_ar for w in ("فول", "حمص", "عدس", "طعمية", "ترمس"))
        if is_legume:
            secondaries = [FoodCategory.PROTEIN_PLANT, FoodCategory.CARBOHYDRATE]
            return FoodCategory.LEGUME, secondaries

        # 7. Grains & Starches
        if fg == "Grains & Starches" or any(
            w in name_en for w in ("rice", "bread", "oats", "potato", "sweet potato", "pasta", "baladi", "toast")
        ):
            secondaries = [FoodCategory.PROTEIN_PLANT] if p >= 6.0 else []
            return FoodCategory.CARBOHYDRATE, secondaries

        # 8. Mixed Dishes
        if fg == "Mixed Dish" or any(w in name_en for w in ("koshari", "hawawshi", "shawarma", "molokhia")):
            secondaries = []
            if p >= 10.0:
                secondaries.append(FoodCategory.PROTEIN_ANIMAL if any(w in name_en for w in ("meat", "chicken", "shawarma", "hawawshi")) else FoodCategory.PROTEIN_PLANT)
            if c >= 15.0:
                secondaries.append(FoodCategory.CARBOHYDRATE)
            return FoodCategory.MIXED_MEAL, secondaries

        # 9. Macronutrient-ratio Fallbacks
        if (p * 4.0) / cal >= 0.35:
            return FoodCategory.PROTEIN_ANIMAL, []
        if (c * 4.0) / cal >= 0.50:
            return FoodCategory.CARBOHYDRATE, []
        if (f * 9.0) / cal >= 0.50:
            return FoodCategory.HEALTHY_FAT, []

        return FoodCategory.OTHER, []
