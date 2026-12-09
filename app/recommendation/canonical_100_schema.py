"""Canonical 100 Food Foundation Schema.

Evidence-based schema defining immutable nutritional properties per 100g.
"""

from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class Canonical100Record(BaseModel):
    """Immutable record for a real food ingredient in the Canonical 100 Food Foundation."""

    model_config = ConfigDict(extra="ignore")

    ingredient_id: str
    name: str
    arabic_name: str
    category: str
    source_name: str = ""
    source_reference: str = ""
    calories_per_100g: float
    protein_per_100g: float
    carbs_per_100g: float
    fat_per_100g: float
    fiber_per_100g: float = 0.0
    sugar_per_100g: float = 0.0
    sodium_mg: float = 0.0
    potassium_mg: float = 0.0
    is_egyptian_staple: bool = True
