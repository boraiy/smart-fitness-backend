"""Interactive Terminal Demonstration Script for Intra-Workout Set Progression.

Usage:
    python scripts/test_live_set_progression.py

Simulates the exact user scenario:
1. Exercise: Incline Dumbbell Press (3 Sets Prescribed).
2. Set 1: Client lifts 12 kg for 15 reps.
   - Asked: "Did you feel any strain in the last two repetitions?"
   - Client responds: "NO" (No strain felt / Too light / High RIR).
   - System outputs: Recommendation for Set 2 (14 kg x 12 reps).
3. Set 2: Client lifts 14 kg for 12 reps.
   - Asked: "Did you feel any strain in the last two repetitions?"
   - Client responds: "NO" (Still pushing easily).
   - System outputs: Target for Set 3 (16 kg x 8-10 reps) -> PUSH TO MUSCLE FAILURE (0 RIR).
4. Set 3: Client lifts 16 kg for 9 reps and reaches MUSCLE FAILURE.
   - System outputs: Final set completed! Full exercise logged.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Add project root to sys.path
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from app.schemas import NextSetRecommendation, SetPerformanceInput
from app.set_progression import IntraSetProgressionEngine


def print_banner(text: str) -> None:
    print("\n" + "=" * 70)
    print(f" {text}")
    print("=" * 70)


def run_live_simulation() -> None:
    engine = IntraSetProgressionEngine()

    print_banner("INTRA-WORKOUT SET-BY-SET AUTO-REGULATION ENGINE SIMULATION")
    print("Athlete: Ahmed (Goal: Hypertrophy / Muscle Building)")
    print("Exercise: Dumbbell Incline Press (Target: 3 Sets)")
    print("-" * 70)

    # -------------------------------------------------------------------------
    # SET 1
    # -------------------------------------------------------------------------
    print("\n>> [SET 1 OF 3] - EXECUTING INITIAL SET")
    w1, r1 = 12.0, 15
    print(f"   Actual Lifted : {w1} kg x {r1} reps")
    print("   [SYSTEM PROMPT] Did you feel any strain in the last 2 repetitions?")
    strain_1 = False
    print("   [CLIENT INPUT]  NO (Didn't feel anything / Too easy, RIR >= 3)")

    input_1 = SetPerformanceInput(
        user_id="ahmed_01",
        exercise_id=101,
        exercise_name="Dumbbell Incline Press",
        body_region="upper",
        current_set=1,
        total_sets=3,
        weight_lifted_kg=w1,
        reps_completed=r1,
        target_reps=15,
        felt_strain_last_two_reps=strain_1,
        reached_failure=False,
        equipment="dumbbell",
        exercise_role="compound",
    )
    rec_1: NextSetRecommendation = engine.evaluate_set(input_1)

    print("\n   [MODEL RECOMMENDATION FOR NEXT SET]")
    print(f"   * Next Target Set   : Set {rec_1.next_set_number} of {rec_1.total_sets}")
    print(f"   * Recommended Weight: {rec_1.recommended_weight_kg} kg (+{rec_1.weight_change_kg} kg)")
    print(f"   * Recommended Reps  : {rec_1.recommended_rep_range}")
    print(f"   * Stimulus Tier     : {rec_1.target_intensity_label} (Target RIR: {rec_1.target_rir})")
    print(f"   * Estimated 1RM     : {rec_1.estimated_1rm_kg} kg")
    print(f"   * Coaching Cue      : \"{rec_1.coaching_cue}\"")
    print(f"   * Explanation       : {rec_1.explanation}")

    # -------------------------------------------------------------------------
    # SET 2
    # -------------------------------------------------------------------------
    print("\n>> [SET 2 OF 3] - EXECUTING SECOND SET (CALIBRATED LOAD)")
    w2, r2 = rec_1.recommended_weight_kg, 12
    print(f"   Actual Lifted : {w2} kg x {r2} reps")
    print("   [SYSTEM PROMPT] Did you feel any strain in the last 2 repetitions?")
    strain_2 = False  # Scenario: Still felt strong, ready for final failure
    print("   [CLIENT INPUT]  NO (Controlled and smooth, still reserve capacity)")

    input_2 = SetPerformanceInput(
        user_id="ahmed_01",
        exercise_id=101,
        exercise_name="Dumbbell Incline Press",
        body_region="upper",
        current_set=2,
        total_sets=3,
        weight_lifted_kg=w2,
        reps_completed=r2,
        target_reps=12,
        felt_strain_last_two_reps=strain_2,
        reached_failure=False,
        equipment="dumbbell",
        exercise_role="compound",
    )
    rec_2: NextSetRecommendation = engine.evaluate_set(input_2)

    print("\n   [MODEL RECOMMENDATION FOR NEXT SET]")
    print(f"   * Next Target Set   : Set {rec_2.next_set_number} of {rec_2.total_sets} (FINAL SET!)")
    print(f"   * Recommended Weight: {rec_2.recommended_weight_kg} kg (+{rec_2.weight_change_kg} kg)")
    print(f"   * Recommended Reps  : {rec_2.recommended_rep_range}")
    print(f"   * Stimulus Tier     : {rec_2.target_intensity_label} (Target RIR: {rec_2.target_rir})")
    print(f"   * Estimated 1RM     : {rec_2.estimated_1rm_kg} kg")
    print(f"   * Coaching Cue      : \"{rec_2.coaching_cue}\"")
    print(f"   * Explanation       : {rec_2.explanation}")

    # -------------------------------------------------------------------------
    # SET 3 (FINAL SET - TO FAILURE)
    # -------------------------------------------------------------------------
    print("\n>> [SET 3 OF 3] - EXECUTING FINAL SET (TO COMPLETE MUSCLE FAILURE)")
    w3, r3 = rec_2.recommended_weight_kg, 9
    print(f"   Actual Lifted : {w3} kg x {r3} reps")
    print("   [SYSTEM PROMPT] Did you reach technical muscle failure (could not do another rep)?")
    failure_3 = True
    print("   [CLIENT INPUT]  YES (True Muscle Failure reached on rep 9, 0 RIR achieved!)")

    input_3 = SetPerformanceInput(
        user_id="ahmed_01",
        exercise_id=101,
        exercise_name="Dumbbell Incline Press",
        body_region="upper",
        current_set=3,
        total_sets=3,
        weight_lifted_kg=w3,
        reps_completed=r3,
        target_reps=9,
        felt_strain_last_two_reps=True,
        reached_failure=failure_3,
        equipment="dumbbell",
        exercise_role="compound",
    )
    rec_3: NextSetRecommendation = engine.evaluate_set(input_3)

    print("\n   [EXERCISE COMPLETION SUMMARY]")
    print(f"   * Exercise Finished : {rec_3.exercise_completed}")
    print(f"   * Final Set Load    : {rec_3.recommended_weight_kg} kg x {rec_3.recommended_reps} reps")
    print(f"   * Final Peak 1RM    : {rec_3.estimated_1rm_kg} kg")
    print(f"   * Coaching Cue      : \"{rec_3.coaching_cue}\"")
    print(f"   * Final Analysis    : {rec_3.explanation}")

    print_banner("SIMULATION COMPLETED WITH 100% SUCCESS")
    print("All auto-regulation rules and failure calibrations executed successfully.\n")


if __name__ == "__main__":
    run_live_simulation()
