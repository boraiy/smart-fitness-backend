"""Bot Tools for Agent Function Calling & Deterministic Calculations.

Enforces zero-hallucination deterministic scientific calculations for
calories, macros, Egyptian nutrition data, and resistance exercises.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Literal, Optional

from app.recommendation.calculators import UserAssessmentEngine
from app.chatbot.rag_knowledge import knowledge_base
from app.recommendation.exceptions import AssessmentCalculationError
from app.recommendation.schemas import UserAssessmentInput

logger = logging.getLogger(__name__)


def calculate_biometrics_and_calories(
    weight_kg: float,
    height_cm: float,
    age: int,
    sex: Literal["male", "female"],
    goal: Literal["bulking", "maintenance", "cutting"] = "cutting",
    training_days: int = 4,
    fitness_level: Literal["beginner", "intermediate", "advanced"] = "intermediate",
    meal_frequency: int = 4,
) -> Dict[str, Any]:
    """Calculate deterministic BMR, TDEE, Target Calories, and Macros.
    
    Uses Mifflin-St Jeor equation and evidence-based macro allocation.
    """
    try:
        # Validate and clamp bounds
        training_days = max(2, min(5, int(training_days)))
        meal_frequency = max(3, min(6, int(meal_frequency)))
        sex_normalized = "male" if sex.lower() in ["male", "ذكر", "ولد", "رجل", "m"] else "female"

        goal_map = {
            "bulking": "bulking",
            "تضخيم": "bulking",
            "زيادة": "bulking",
            "cutting": "cutting",
            "تنشيف": "cutting",
            "تخسيس": "cutting",
            "خسارة": "cutting",
            "maintenance": "maintenance",
            "ثبات": "maintenance",
            "تثبيت": "maintenance",
        }
        goal_normalized = goal_map.get(goal.lower(), "cutting")

        assessment_input = UserAssessmentInput(
            weight_kg=float(weight_kg),
            height_cm=float(height_cm),
            age=int(age),
            sex=sex_normalized,
            fitness_level=fitness_level,
            goal=goal_normalized,
            meal_frequency=meal_frequency,
            training_days=training_days,
        )

        result = UserAssessmentEngine.calculate_assessment(assessment_input)

        goal_ar_map = {
            "bulking": "تضخيم (+12% فائض سعرات)",
            "cutting": "تنشيف (-20% عجز سعرات)",
            "maintenance": "ثبات (سعرات المحافظة)",
        }

        category_ar_map = {
            "Underweight": "نحافة (أقل من المعدل الطبيعي)",
            "Normal": "وزن طبيعي وصحي",
            "Overweight": "زيادة في الوزن",
            "Obese": "سمنة",
        }

        return {
            "success": True,
            "inputs": {
                "weight_kg": weight_kg,
                "height_cm": height_cm,
                "age": age,
                "sex": "ذكر" if sex_normalized == "male" else "أنثى",
                "goal": goal_ar_map.get(goal_normalized, goal_normalized),
                "training_days": f"{training_days} أيام أسبوعياً",
            },
            "biometrics": {
                "bmi": result.bmi,
                "bmi_category": category_ar_map.get(result.bmi_category, result.bmi_category),
                "bmr_kcal": result.bmr_kcal,
                "tdee_kcal": result.tdee_kcal,
                "target_calories": result.target_calories,
            },
            "macros": {
                "protein_g": result.protein_g,
                "protein_calories": result.protein_calories,
                "fat_g": result.fat_g,
                "fat_calories": result.fat_calories,
                "carbs_g": result.carbs_g,
                "carbs_calories": result.carbs_calories,
            },
            "summary_text_ar": (
                f"✅ **الحسابات العلمية المعتمدة (معادلة Mifflin-St Jeor):**\n"
                f"- **مؤشر كتلة الجسم (BMI):** {result.bmi} ({category_ar_map.get(result.bmi_category, result.bmi_category)})\n"
                f"- **معدل الأيض الأساسي (BMR):** {result.bmr_kcal:,.0f} سعرة حرارية/يوم\n"
                f"- **احتياج الطاقة اليومي الكلي (TDEE):** {result.tdee_kcal:,.0f} سعرة حرارية/يوم\n"
                f"- **السعرات المستهدفة للهدف ({goal_ar_map.get(goal_normalized, '')}):** **{result.target_calories:,.0f} سعرة حرارية/يوم**\n\n"
                f"📊 **توزيع الماكروز الموصى به:**\n"
                f"- 🥩 **البروتين:** {result.protein_g:.1f} جم ({result.protein_calories:,.0f} سعرة)\n"
                f"- 🥑 **الدهون الصحية:** {result.fat_g:.1f} جم ({result.fat_calories:,.0f} سعرة)\n"
                f"- 🍚 **الكاربوهيدرات:** {result.carbs_g:.1f} جم ({result.carbs_calories:,.0f} سعرة)"
            ),
        }
    except Exception as e:
        logger.error("Error in calculate_biometrics_and_calories: %s", e)
        return {
            "success": False,
            "error": str(e),
            "message": "حدث خطأ أثناء حساب السعرات. يرجى التأكد من إدخال قيم صحيحة للوزن، الطول، والسن.",
        }


def search_egyptian_foods(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Search authoritative Egyptian food database with calories, macros, and serving sizes."""
    return knowledge_base.search_foods(query=query, limit=limit)


def find_food_alternatives(food_name: str, limit: int = 3) -> Dict[str, Any]:
    """Find smart food replacements with close nutritional values."""
    matches = knowledge_base.search_foods(query=food_name, limit=1)
    if not matches:
        return {
            "found": False,
            "message": f"عذراً، لم أجد طعاماً باسم '{food_name}' في قاعدة البيانات المعتمدة.",
            "suggestions": [],
        }

    target = matches[0]
    category = target["category"]

    # Find alternatives in same category
    candidates = [
        f for f in knowledge_base.foods
        if f["category"] == category and f["canonical_id"] != target["canonical_id"]
    ]

    # Rank candidates by protein and calories closeness
    def distance(item: Dict[str, Any]) -> float:
        cal_diff = abs(item["calories"] - target["calories"]) / max(1.0, target["calories"])
        prot_diff = abs(item["protein"] - target["protein"]) / max(1.0, target["protein"])
        return cal_diff + prot_diff

    candidates.sort(key=distance)
    top_alternatives = candidates[:limit]

    return {
        "found": True,
        "target_food": target,
        "category": target["category_ar"],
        "alternatives": top_alternatives,
    }


def search_exercises(
    query: str = "",
    muscle: Optional[str] = None,
    equipment: Optional[str] = None,
    level: Optional[str] = None,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """Search gym exercise database by muscle group, equipment, or technique keywords."""
    return knowledge_base.search_exercises(
        query=query,
        muscle=muscle,
        equipment=equipment,
        level=level,
        limit=limit,
    )


def get_training_splits(
    days_per_week: Optional[int] = None,
    level: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Retrieve verified training split schedules from ACSM/NSCA standards."""
    return knowledge_base.get_training_splits(days_per_week=days_per_week, level=level)

