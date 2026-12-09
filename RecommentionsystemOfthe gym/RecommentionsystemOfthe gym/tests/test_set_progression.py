"""Phase 10: Automated Test Suite for Intra-Workout Set Auto-Regulation.

Tests verify:
1. Exact user scenario:
   - Set 1: 12 kg x 15 reps, felt_strain_last_two_reps=False -> elevates load (+2kg to 14kg) and adjusts reps.
   - Set 2: 14 kg x 12 reps, felt_strain_last_two_reps=False -> elevates load (+2kg to 16kg) to guarantee muscle failure (0 RIR).
   - Set 2 (alternate): felt_strain_last_two_reps=True -> preserves/fine-tunes load, targeting failure (0 RIR) on Set 3.
   - Set 3: Terminal set completion (exercise_completed=True, next_set_number=None).
2. Equipment micro-loading step compliance (dumbbells, barbells, machines).
3. Early failure safety compensation (micro-deload when failure occurs on early sets).
4. FastAPI API endpoint integration (POST /api/v1/workout/set-progression).
"""

import pytest
from fastapi.testclient import TestClient

from app.api import app
from app.schemas import NextSetRecommendation, SetPerformanceInput
from app.set_progression import IntraSetProgressionEngine, compute_epley_1rm


# ==============================================================================
# 1. 1RM and Helper Function Tests
# ==============================================================================


def test_epley_1rm_calculation():
    """Verify Epley 1RM formula calculation."""
    # 12 kg x 15 reps: 12 * (1 + 15/30) = 12 * 1.5 = 18.0 kg
    est = compute_epley_1rm(12.0, 15)
    assert est == 18.0

    # 1 rep max identity: 100 kg x 1 rep = 100 kg
    assert compute_epley_1rm(100.0, 1) == 100.0

    # Zero handling
    assert compute_epley_1rm(0.0, 10) == 0.0
    assert compute_epley_1rm(50.0, 0) == 0.0


# ==============================================================================
# 2. Exact User Scenario: Set 1 (12kg x 15 reps, No Strain)
# ==============================================================================


def test_user_scenario_set_1_no_strain_recommends_higher_load():
    """Client starts Set 1 at 12 kg x 15 reps. Reports NO strain in last 2 reps.

    Expected:
    - Next set: Set 2 of 3.
    - Load increased (+2kg -> 14kg).
    - Reps adjusted (e.g. 12 reps).
    - adjusted_due_to_low_strain is True.
    - is_final_set is False.
    """
    engine = IntraSetProgressionEngine()

    set_1_input = SetPerformanceInput(
        user_id="client_ahmed",
        exercise_id=1,
        exercise_name="Dumbbell Bicep Curl",
        body_region="upper",
        current_set=1,
        total_sets=3,
        weight_lifted_kg=12.0,
        reps_completed=15,
        target_reps=15,
        felt_strain_last_two_reps=False,  # Client felt no strain
        reached_failure=False,
        equipment="dumbbell",
    )

    rec: NextSetRecommendation = engine.evaluate_set(set_1_input)

    assert rec.current_set == 1
    assert rec.total_sets == 3
    assert rec.next_set_number == 2
    assert not rec.is_final_set
    assert not rec.exercise_completed

    # Weight must increase
    assert rec.recommended_weight_kg > 12.0
    assert rec.weight_change_kg > 0.0
    assert rec.recommended_weight_kg == 14.0  # +2.0 kg dumbbell step
    assert rec.adjusted_due_to_low_strain is True
    assert rec.recommended_reps <= 15
    assert rec.target_rir in (1, 2)
    assert "increased" in rec.coaching_cue.lower()


# ==============================================================================
# 3. Final Set Progression Towards Muscle Failure
# ==============================================================================


def test_user_scenario_set_2_no_strain_targets_failure_on_set_3():
    """Client does Set 2 at 14 kg x 12 reps, still reporting NO strain.

    Expected:
    - Next set: Set 3 of 3 (FINAL SET).
    - Load increased further to 16 kg.
    - Target RIR = 0 (Complete Muscle Failure).
    - Target intensity label emphasizes Muscle Failure.
    """
    engine = IntraSetProgressionEngine()

    set_2_input = SetPerformanceInput(
        user_id="client_ahmed",
        exercise_id=1,
        exercise_name="Dumbbell Bicep Curl",
        body_region="upper",
        current_set=2,
        total_sets=3,
        weight_lifted_kg=14.0,
        reps_completed=12,
        target_reps=12,
        felt_strain_last_two_reps=False,  # Still felt no strain
        reached_failure=False,
        equipment="dumbbell",
    )

    rec: NextSetRecommendation = engine.evaluate_set(set_2_input)

    assert rec.current_set == 2
    assert rec.next_set_number == 3
    assert rec.is_final_set is True
    assert not rec.exercise_completed

    # Load increased to 16 kg
    assert rec.recommended_weight_kg == 16.0
    assert rec.weight_change_kg == 2.0
    assert rec.adjusted_due_to_low_strain is True

    # Target: MUSCLE FAILURE on the final set
    assert rec.target_rir == 0
    assert "failure" in rec.target_intensity_label.lower()
    assert "technical muscle failure" in rec.coaching_cue.lower()


def test_user_scenario_set_2_felt_strain_targets_failure_at_current_load():
    """Client does Set 2 at 14 kg x 12 reps, and DOES feel strain in last 2 reps.

    Expected:
    - Next set: Set 3 of 3 (FINAL SET).
    - Load maintained at 14 kg (or micro-adjusted).
    - Target RIR = 0 (Muscle Failure).
    - Account for fatigue accumulation.
    """
    engine = IntraSetProgressionEngine()

    set_2_input = SetPerformanceInput(
        user_id="client_ahmed",
        exercise_id=1,
        exercise_name="Dumbbell Bicep Curl",
        body_region="upper",
        current_set=2,
        total_sets=3,
        weight_lifted_kg=14.0,
        reps_completed=12,
        target_reps=12,
        felt_strain_last_two_reps=True,  # Felt strain
        reached_failure=False,
        equipment="dumbbell",
    )

    rec: NextSetRecommendation = engine.evaluate_set(set_2_input)

    assert rec.current_set == 2
    assert rec.next_set_number == 3
    assert rec.is_final_set is True
    assert rec.recommended_weight_kg == 14.0
    assert rec.weight_change_kg == 0.0
    assert rec.target_rir == 0  # Still drives to failure on final set
    assert "failure" in rec.target_intensity_label.lower()


# ==============================================================================
# 4. Terminal Set: Exercise Session Completed
# ==============================================================================


def test_user_scenario_set_3_completes_exercise():
    """Client finishes Set 3 (final set) to failure.

    Expected:
    - exercise_completed is True.
    - next_set_number is None.
    - Final summary generated.
    """
    engine = IntraSetProgressionEngine()

    set_3_input = SetPerformanceInput(
        user_id="client_ahmed",
        exercise_id=1,
        exercise_name="Dumbbell Bicep Curl",
        body_region="upper",
        current_set=3,
        total_sets=3,
        weight_lifted_kg=14.0,
        reps_completed=10,
        target_reps=10,
        felt_strain_last_two_reps=True,
        reached_failure=True,  # Hit failure
        equipment="dumbbell",
    )

    rec: NextSetRecommendation = engine.evaluate_set(set_3_input)

    assert rec.current_set == 3
    assert rec.total_sets == 3
    assert rec.exercise_completed is True
    assert rec.next_set_number is None
    assert "completed" in rec.coaching_cue.lower()


# ==============================================================================
# 5. Equipment Micro-Loading Steps
# ==============================================================================


def test_equipment_micro_loading_steps():
    """Verify equipment-specific increments (barbell vs dumbbell)."""
    engine = IntraSetProgressionEngine()

    # Barbell Bench Press: 60 kg x 10 reps, no strain -> +2.5 kg barbell step -> 62.5 kg
    bb_input = SetPerformanceInput(
        exercise_id=5,
        exercise_name="Barbell Bench Press",
        current_set=1,
        total_sets=3,
        weight_lifted_kg=60.0,
        reps_completed=12,
        target_reps=10,
        felt_strain_last_two_reps=False,
        equipment="barbell",
    )
    rec_bb = engine.evaluate_set(bb_input)
    assert rec_bb.recommended_weight_kg >= 62.5
    assert rec_bb.weight_change_kg in (2.5, 5.0)


# ==============================================================================
# 6. Premature Failure Safety Handling
# ==============================================================================


def test_premature_failure_micro_deloads():
    """Client hits failure unexpectedly on Set 1 of 3.

    Expected:
    - Reduces weight slightly to protect form.
    - Does NOT increase load.
    """
    engine = IntraSetProgressionEngine()

    fail_input = SetPerformanceInput(
        exercise_id=10,
        exercise_name="Shoulder Press",
        current_set=1,
        total_sets=3,
        weight_lifted_kg=20.0,
        reps_completed=6,
        target_reps=10,
        felt_strain_last_two_reps=True,
        reached_failure=True,  # Failed early
        equipment="dumbbell",
    )
    rec_fail = engine.evaluate_set(fail_input)
    assert rec_fail.recommended_weight_kg < 20.0
    assert rec_fail.weight_change_kg < 0.0
    assert "reduced" in rec_fail.coaching_cue.lower()


# ==============================================================================
# 7. FastAPI Endpoint Integration
# ==============================================================================


def test_api_set_progression_endpoint():
    """Test POST /api/v1/workout/set-progression endpoint via TestClient."""
    client = TestClient(app)

    payload = {
        "user_id": "test_athlete",
        "exercise_id": 1,
        "exercise_name": "Incline Dumbbell Press",
        "body_region": "upper",
        "current_set": 1,
        "total_sets": 3,
        "weight_lifted_kg": 12.0,
        "reps_completed": 15,
        "target_reps": 15,
        "felt_strain_last_two_reps": False,
        "reached_failure": False,
        "equipment": "dumbbell",
        "exercise_role": "compound",
    }

    response = client.post("/api/v1/workout/set-progression", json=payload)
    assert response.status_code == 200

    data = response.json()
    assert data["current_set"] == 1
    assert data["next_set_number"] == 2
    assert data["recommended_weight_kg"] == 14.0
    assert data["adjusted_due_to_low_strain"] is True
    assert data["target_rir"] in (1, 2)
    assert "14" in data["coaching_cue"]
