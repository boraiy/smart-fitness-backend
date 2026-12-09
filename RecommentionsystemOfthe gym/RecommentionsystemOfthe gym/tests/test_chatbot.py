"""Comprehensive Test Suite for Conversational Fitness & Nutrition Assistant (Phase 11)."""

import pytest
from fastapi.testclient import TestClient

from app.api import app
from app.chatbot import default_chatbot_engine, knowledge_base
from app.chatbot.bot_tools import (
    calculate_biometrics_and_calories,
    find_food_alternatives,
    search_egyptian_foods,
    search_exercises,
)
from app.calculators import UserAssessmentEngine
from app.schemas import UserAssessmentInput


@pytest.fixture
def client():
    return TestClient(app)


def test_knowledge_base_loaded():
    """Ensure datasets are loaded and indexed properly."""
    assert len(knowledge_base.foods) >= 100
    assert len(knowledge_base.all_exercises) > 50
    assert len(knowledge_base.splits) > 20


def test_domain_guardrails():
    """Strict Domain Guardrail: reject non-fitness queries."""
    # Out of domain queries
    out_of_domain_samples = [
        "اكتبلي كود بايثون لحساب المصفوفة",
        "مين فاز في الانتخابات الرئاسية",
        "اشرحلي نظرية النسبية العامة لآينشتاين",
        "ما هي عاصمة اليابان وتاريخها",
    ]
    for q in out_of_domain_samples:
        assert not knowledge_base.is_in_fitness_domain(q), f"Query should be out of domain: {q}"

    # In domain queries
    in_domain_samples = [
        "السلام عليكم يا كابتن",
        "احسبلي سعراتي وزني 80 وطولي 175",
        "عايز تمرين لعضلة الصدر العلوي",
        "سعرات الجبنة القريش",
        "بديل لصدور الفراخ",
    ]
    for q in in_domain_samples:
        assert knowledge_base.is_in_fitness_domain(q), f"Query should be in domain: {q}"


def test_deterministic_calculator_tool_matches_engine():
    """Verify tool output matches UserAssessmentEngine calculation exactly."""
    tool_res = calculate_biometrics_and_calories(
        weight_kg=80.0,
        height_cm=175.0,
        age=25,
        sex="male",
        goal="cutting",
        training_days=4,
    )
    assert tool_res["success"] is True

    direct_res = UserAssessmentEngine.calculate_assessment(
        UserAssessmentInput(
            weight_kg=80.0,
            height_cm=175.0,
            age=25,
            sex="male",
            fitness_level="intermediate",
            goal="cutting",
            meal_frequency=4,
            training_days=4,
        )
    )

    assert tool_res["biometrics"]["bmi"] == direct_res.bmi
    assert tool_res["biometrics"]["bmr_kcal"] == direct_res.bmr_kcal
    assert tool_res["biometrics"]["tdee_kcal"] == direct_res.tdee_kcal
    assert tool_res["biometrics"]["target_calories"] == direct_res.target_calories
    assert tool_res["macros"]["protein_g"] == direct_res.protein_g
    assert tool_res["macros"]["fat_g"] == direct_res.fat_g
    assert tool_res["macros"]["carbs_g"] == direct_res.carbs_g


def test_chatbot_guardrail_rejection():
    """Test chatbot engine rejects non-domain queries."""
    res = default_chatbot_engine.process_message(
        "اكتبلي كود بايثون لتصميم موقع", session_id="test_guardrail"
    )
    assert res["engine_used"] == "guardrail_safety"
    assert "متخصص فقط" in res["response"]


def test_chatbot_incomplete_biometrics_inquiry():
    """Test chatbot inquires about missing data when asked to calculate calories."""
    res = default_chatbot_engine.process_message(
        "عايز احسب سعراتي يا كوتش", session_id="test_incomplete"
    )
    assert res["engine_used"] == "slot_filling_inquiry"
    assert "الوزن" in res["response"]


def test_chatbot_multi_turn_accumulation():
    """Test state accumulation across multi-turn messages."""
    session_id = "test_multi_turn_acc"
    # Turn 1
    r1 = default_chatbot_engine.process_message(
        "عايز احسب سعراتي انا ولد 24 سنة وبتمرن 4 ايام", session_id=session_id
    )
    assert r1["engine_used"] == "slot_filling_inquiry"

    # Turn 2: provides remaining data
    r2 = default_chatbot_engine.process_message(
        "وزني 82 وطولي 180 وعايز انشف", session_id=session_id
    )
    assert r2["engine_used"] == "deterministic_scientific_calculator"
    assert "المعتمدة" in r2["response"]
    assert "البروتين" in r2["response"]


def test_food_search_and_replacement():
    """Test Egyptian food search and smart replacement."""
    foods = search_egyptian_foods("جبنة قريش", limit=2)
    assert len(foods) > 0
    assert "جبنة قريش" in foods[0]["name_ar"]

    alt = find_food_alternatives("شوفان", limit=3)
    assert alt["found"] is True
    assert len(alt["alternatives"]) > 0


def test_exercise_search():
    """Test resistance exercise query."""
    exercises = search_exercises(query="بنش مائل", limit=3)
    assert len(exercises) > 0


def test_api_chat_flow(client):
    """Test full FastAPI chat API lifecycle."""
    # 1. Status
    res_stat = client.get("/api/v1/chat/status")
    assert res_stat.status_code == 200
    stat_json = res_stat.json()
    assert stat_json["status"] == "operational"
    assert stat_json["foods_count"] >= 100

    # 2. Chat calculation
    payload = {"message": "وزني 75 وطولي 175 وسني 23 وشاب وبتمرن 3 ايام وعايز اضخم"}
    res_chat = client.post("/api/v1/chat", json=payload)
    assert res_chat.status_code == 200
    chat_json = res_chat.json()
    assert chat_json["engine_used"] == "deterministic_scientific_calculator"
    session_id = chat_json["session_id"]

    # 3. History
    res_hist = client.get(f"/api/v1/chat/history/{session_id}")
    assert res_hist.status_code == 200
    assert len(res_hist.json()["messages"]) >= 2

    # 4. Clear
    res_del = client.delete(f"/api/v1/chat/history/{session_id}")
    assert res_del.status_code == 200
    assert res_del.json()["cleared"] is True

