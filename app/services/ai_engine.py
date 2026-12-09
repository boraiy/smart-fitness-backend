from app.models.schemas import PhysicalDataInput, PlanResponse

def calculate_bmr(weight_kg: float, height_cm: float, age: int, gender: str) -> float:
    """
    Calculates Basal Metabolic Rate using the Mifflin-St Jeor Equation.
    """
    if gender.lower() == 'male':
        return (10 * weight_kg) + (6.25 * height_cm) - (5 * age) + 5
    else:
        return (10 * weight_kg) + (6.25 * height_cm) - (5 * age) - 161

def calculate_tdee(bmr: float, activity_level: str) -> float:
    """
    Calculates Total Daily Energy Expenditure based on activity level.
    """
    multipliers = {
        'sedentary': 1.2,
        'lightly active': 1.375,
        'active': 1.55,
        'very active': 1.725
    }
    multiplier = multipliers.get(activity_level.lower(), 1.2)
    return bmr * multiplier

def generate_recommendation_plan(data: PhysicalDataInput) -> PlanResponse:
    """
    Generates a customized dummy workout and nutrition plan based on physical data.
    """
    bmr = calculate_bmr(data.weight_kg, data.height_cm, data.age, data.gender)
    tdee = calculate_tdee(bmr, data.activity_level)
    
    # Generate dummy nutrition plan
    protein_grams = int(data.weight_kg * 2.2) # Roughly 2.2g per kg
    fats_grams = int((tdee * 0.25) / 9) # 25% of calories from fat
    carbs_grams = int((tdee - (protein_grams * 4) - (fats_grams * 9)) / 4)
    
    nutrition_plan = {
        "daily_calories": int(tdee),
        "macros": {
            "protein_g": protein_grams,
            "carbs_g": carbs_grams,
            "fats_g": fats_grams
        },
        "meals": [
            {"name": "Breakfast", "suggestion": "Oatmeal with protein powder and berries"},
            {"name": "Lunch", "suggestion": "Chicken breast with quinoa and broccoli"},
            {"name": "Dinner", "suggestion": "Salmon with sweet potato and asparagus"}
        ]
    }
    
    # Generate dummy workout plan
    workout_plan = {
        "focus": "Full Body Hypertrophy",
        "frequency": "3 days/week",
        "exercises": [
            {"name": "Squats", "sets": 3, "reps": "8-12"},
            {"name": "Bench Press", "sets": 3, "reps": "8-12"},
            {"name": "Barbell Rows", "sets": 3, "reps": "8-12"}
        ]
    }
    
    return PlanResponse(
        bmr=round(bmr, 2),
        tdee=round(tdee, 2),
        workout_plan=workout_plan,
        nutrition_plan=nutrition_plan
    )
