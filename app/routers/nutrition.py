import logging

from fastapi import APIRouter

from app.models.schemas import PhysicalDataInput, PlanResponse, StandardResponse
from app.services.ai_engine import generate_recommendation_plan
from app.services.persistence import save_generated_plan, save_nutrition_plan

logger = logging.getLogger("nutrition")
router = APIRouter()


@router.post("/generate-plan", response_model=StandardResponse[PlanResponse])
async def get_recommendation_plan(data: PhysicalDataInput):
    """
    Calculate BMR/TDEE and generate a customized workout + nutrition plan.
    The result is persisted to nutrition_plans and generated_plans.
    """
    try:
        plan = generate_recommendation_plan(data)
    except Exception as error:
        logger.exception("Plan generation failed")
        return StandardResponse(
            success=False,
            message=f"Failed to generate plan: {error}",
            error=str(error),
        )

    nutrition = plan.nutrition_plan or {}
    macros = nutrition.get("macros", {})
    nutrition_result = save_nutrition_plan(
        daily_calories=int(nutrition.get("daily_calories", 0)),
        protein_target=int(macros.get("protein_g", 0)),
        carbs_target=int(macros.get("carbs_g", 0)),
        fat_target=int(macros.get("fats_g", 0)),
    )
    generated_result = save_generated_plan(
        plan_type="nutrition_and_workout",
        model_used="Mifflin-St Jeor AI Engine",
        response_json={
            "bmr": plan.bmr,
            "tdee": plan.tdee,
            "nutrition_plan": plan.nutrition_plan,
            "workout_plan": plan.workout_plan,
        },
        version=1,
    )

    saved = bool(nutrition_result.get("saved") and generated_result.get("saved"))
    plan.persistence = {
        "saved": saved,
        "nutrition_plan": nutrition_result,
        "generated_plan": generated_result,
    }
    if saved:
        message = "Plan generated and saved to Supabase successfully!"
    elif nutrition_result.get("saved") or generated_result.get("saved"):
        message = (
            "Plan generated, but only part of the database write succeeded. "
            "Check the persistence details."
        )
    else:
        message = "Plan generated, but Supabase persistence failed."

    logger.info(
        "Plan persistence: nutrition=%s generated=%s",
        nutrition_result.get("saved"),
        generated_result.get("saved"),
    )
    return StandardResponse(
        success=True,
        message=message,
        data=plan,
        error=None
        if saved
        else "; ".join(
            part
            for part in (
                nutrition_result.get("warning"),
                generated_result.get("warning"),
            )
            if part
        ),
    )
