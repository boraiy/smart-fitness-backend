"""
Unit and integration tests for Anchored 7-8 Exercise Volume Distribution & Dual-Angle Structure.
Ensures:
1. Upper days target the two largest muscle groups (Chest and Back) with two exercises each.
2. Upper A has Incline/Upper Chest + Mid Chest; Lats + Mid Back Row.
3. Mid Back Row is fixed/anchored across Upper A and Upper B (is_anchor=True).
4. Lower Back exercises (hyperextension / spinal erectors) are included.
5. Daily session volume is 7-8 exercises across all splits (Upper/Lower, PPL, etc.).
6. Lower days anchor the primary quad compound and vary angles.
7. Full API backward compatibility with standard 6-exercise mode.
"""

import pytest
from fastapi.testclient import TestClient

from app.api import app
from app.calculators import UserAssessmentEngine
from app.workout_engine import WorkoutEngine
from app.schemas import AssessmentResult, UserAssessmentInput

client = TestClient(app)


def make_assessment(
    fitness_level: str = "intermediate",
    training_days: int = 4,
    goal: str = "bulking",
    weight_kg: float = 75.0,
    height_cm: float = 178.0,
    age: int = 25,
    sex: str = "male",
) -> AssessmentResult:
    user_input = UserAssessmentInput(
        weight_kg=weight_kg,
        height_cm=height_cm,
        age=age,
        sex=sex,  # type: ignore[arg-type]
        fitness_level=fitness_level,  # type: ignore[arg-type]
        goal=goal,  # type: ignore[arg-type]
        meal_frequency=4,
        training_days=training_days,
    )
    return UserAssessmentEngine.calculate_assessment(user_input)


def test_upper_lower_anchored_structure():
    """Verify Upper/Lower split generates 8 exercises on Upper and 7 on Lower with anchored movements."""
    engine = WorkoutEngine()
    asmt = make_assessment(fitness_level="intermediate", training_days=4, goal="bulking")
    plan = engine.generate_workout_plan(
        assessment=asmt,
        fitness_level="intermediate",
        goal="bulking",
        training_days=4,
        workout_structure="anchored_7_8",
    )

    assert plan.workout_structure == "anchored_7_8"
    assert len(plan.days) == 4

    day_names = [d.day_name for d in plan.days]
    assert any("Upper" in name for name in day_names)
    assert any("Lower" in name for name in day_names)

    upper_days = [d for d in plan.days if "Upper" in d.day_name]
    lower_days = [d for d in plan.days if "Lower" in d.day_name]

    assert len(upper_days) == 2
    assert len(lower_days) == 2

    # Check Upper Day 1 (Upper A)
    upper_a = upper_days[0]
    assert len(upper_a.exercises) == 8, f"Upper A should have 8 exercises, got {len(upper_a.exercises)}"

    # Upper A muscle distribution:
    chest_ex_a = [e for e in upper_a.exercises if "chest" in e.primary_muscles.lower() or "pectoralis" in e.primary_muscles.lower()]
    back_ex_a = [e for e in upper_a.exercises if any(m in e.primary_muscles.lower() for m in ["back", "lats", "latissimus", "rhomboids", "trapezius"])]
    lower_back_a = [e for e in upper_a.exercises if "lower back" in e.primary_muscles.lower() or "erector" in e.primary_muscles.lower()]

    assert len(chest_ex_a) >= 2, f"Upper A must have at least 2 chest exercises, got {len(chest_ex_a)}"
    assert len(back_ex_a) >= 2, f"Upper A must have at least 2 back exercises, got {len(back_ex_a)}"
    assert len(lower_back_a) >= 1, f"Upper A must include a lower back exercise, got {len(lower_back_a)}"

    # Check for Upper Chest / Incline angle in Upper A
    chest_angles_a = [e.angle_focus for e in chest_ex_a if e.angle_focus]
    assert any("Incline" in a or "Upper" in a for a in chest_angles_a), f"Upper A should feature Upper/Incline chest angle, got {chest_angles_a}"

    # Check Upper Day 2 (Upper B)
    upper_b = upper_days[1]
    assert len(upper_b.exercises) == 8, f"Upper B should have 8 exercises, got {len(upper_b.exercises)}"

    chest_ex_b = [e for e in upper_b.exercises if "chest" in e.primary_muscles.lower() or "pectoralis" in e.primary_muscles.lower()]
    back_ex_b = [e for e in upper_b.exercises if any(m in e.primary_muscles.lower() for m in ["back", "lats", "latissimus", "rhomboids", "trapezius"])]
    lower_back_b = [e for e in upper_b.exercises if "lower back" in e.primary_muscles.lower() or "erector" in e.primary_muscles.lower()]

    assert len(chest_ex_b) >= 2, f"Upper B must have at least 2 chest exercises, got {len(chest_ex_b)}"
    assert len(back_ex_b) >= 2, f"Upper B must have at least 2 back exercises, got {len(back_ex_b)}"
    assert len(lower_back_b) >= 1, f"Upper B must include a lower back exercise, got {len(lower_back_b)}"

    # Check Mid Back row anchor preservation:
    anchor_a = [e for e in upper_a.exercises if e.is_anchor]
    anchor_b = [e for e in upper_b.exercises if e.is_anchor]

    assert len(anchor_a) >= 1, "Upper A should have an anchored exercise"
    assert len(anchor_b) >= 1, "Upper B should have an anchored exercise"
    assert anchor_a[0].exercise_name == anchor_b[0].exercise_name, (
        f"Anchored Mid Back exercise must be identical in Upper A and Upper B! "
        f"A: {anchor_a[0].exercise_name}, B: {anchor_b[0].exercise_name}"
    )

    # Check Lower Days
    lower_a = lower_days[0]
    lower_b = lower_days[1]
    assert len(lower_a.exercises) == 7, f"Lower A should have 7 exercises, got {len(lower_a.exercises)}"
    assert len(lower_b.exercises) == 7, f"Lower B should have 7 exercises, got {len(lower_b.exercises)}"

    # Lower days anchor preservation (Quad compound anchor):
    lower_anchor_a = [e for e in lower_a.exercises if e.is_anchor]
    lower_anchor_b = [e for e in lower_b.exercises if e.is_anchor]
    assert len(lower_anchor_a) >= 1, "Lower A should have a quad compound anchor"
    assert len(lower_anchor_b) >= 1, "Lower B should have a quad compound anchor"
    assert lower_anchor_a[0].exercise_name == lower_anchor_b[0].exercise_name, (
        f"Anchored Quad exercise must match in Lower A and Lower B! "
        f"A: {lower_anchor_a[0].exercise_name}, B: {lower_anchor_b[0].exercise_name}"
    )


def test_ppl_anchored_structure():
    """Verify 3-day PPL split generates 7 exercises per session with dual-angle major muscle targeting."""
    engine = WorkoutEngine()
    asmt = make_assessment(fitness_level="advanced", training_days=3, goal="bulking")
    plan = engine.generate_workout_plan(
        assessment=asmt,
        fitness_level="advanced",
        goal="bulking",
        training_days=3,
        workout_structure="anchored_7_8",
    )

    assert plan.workout_structure == "anchored_7_8"
    assert len(plan.days) == 3

    for day in plan.days:
        assert len(day.exercises) == 7, f"Day {day.day_name} should have 7 exercises, got {len(day.exercises)}"
        anchors = [e for e in day.exercises if e.is_anchor]
        assert len(anchors) >= 1, f"Day {day.day_name} should have at least one anchored exercise"


def test_api_recommendation_anchored_mode():
    """Verify recommendation API accepts workout_structure='anchored_7_8' and returns rich badges."""
    payload = {
        "user_id": "test_anchored_user",
        "height": 178,
        "weight": 80,
        "age": 26,
        "sex": "male",
        "fitness_level": "intermediate",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 4,
        "minimum_budget": 500,
        "maximum_budget": 2000,
        "workout_structure": "anchored_7_8",
    }

    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200, response.text
    data = response.json()

    assert "workout" in data
    workout = data["workout"]
    assert workout["workout_structure"] == "anchored_7_8"

    for day in workout["days"]:
        # Either 7 or 8 exercises per day
        assert 7 <= len(day["exercises"]) <= 8, f"Day {day['day_name']} has {len(day['exercises'])} exercises"
        # Verify anchor attributes exist in json
        for ex in day["exercises"]:
            assert "is_anchor" in ex
            assert "angle_focus" in ex


def test_standard_backward_compatibility():
    """Verify default workout_structure='standard' maintains standard 6-exercise baseline."""
    payload = {
        "user_id": "test_standard_user",
        "height": 175,
        "weight": 75,
        "age": 25,
        "sex": "male",
        "fitness_level": "intermediate",
        "goal": "bulking",
        "training_days": 4,
        "meals_per_day": 4,
        "minimum_budget": 500,
        "maximum_budget": 2000,
    }

    response = client.post("/api/v1/recommendation", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert "workout" in data
    workout = data["workout"]
    assert workout["workout_structure"] == "standard"
    for day in workout["days"]:
        assert 6 <= len(day["exercises"]) <= 7
