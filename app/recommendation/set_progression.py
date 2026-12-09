"""Phase 10: Dynamic Intra-Workout Set Auto-Regulation & Live Progression Engine.

Biomechanical and physiological set-by-set adaptation:
Evaluates real-time feedback after each set ("Did you feel strain in the last two repetitions?"),
computes Epley estimated 1RM, equipment-aware micro-loading increments, and auto-regulates
weight and repetition targets so that the trainee reaches technical muscle failure (0 RIR)
on the final set without premature exhaustion on earlier sets.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

from app.recommendation.schemas import NextSetRecommendation, SetPerformanceInput


def compute_epley_1rm(weight_kg: float, reps: int) -> float:
    """Compute 1-Rep Max using the validated Epley formula: 1RM = w * (1 + r / 30)."""
    if weight_kg <= 0 or reps <= 0:
        return 0.0
    if reps == 1:
        return round(float(weight_kg), 2)
    return round(float(weight_kg * (1.0 + reps / 30.0)), 2)


class IntraSetProgressionEngine:
    """Production service for live set-by-set weight and repetition auto-regulation."""

    # Equipment-specific micro-loading steps (kg)
    EQUIPMENT_STEP_MAP: dict[str, float] = {
        "dumbbell": 2.0,
        "dumbbells": 2.0,
        "barbell": 2.5,
        "barbells": 2.5,
        "machine": 2.5,
        "cable": 2.5,
        "bodyweight": 0.0,
    }

    @classmethod
    def get_equipment_step(cls, equipment: Optional[str]) -> float:
        """Resolve realistic physical gym equipment increment."""
        if not equipment:
            return 2.0
        eq_clean = equipment.strip().lower()
        for key, step in cls.EQUIPMENT_STEP_MAP.items():
            if key in eq_clean:
                return step
        return 2.0

    @classmethod
    def round_to_step(cls, weight: float, step: float) -> float:
        """Round weight to the nearest realistic gym equipment increment."""
        if step <= 0.0:
            return round(weight, 1)
        return round(round(weight / step) * step, 1)

    def evaluate_set(
        self,
        input_data: SetPerformanceInput | dict[str, Any],
    ) -> NextSetRecommendation:
        """Evaluate set performance and return tailored recommendation for the next set.

        Parameters
        ----------
        input_data : SetPerformanceInput | dict[str, Any]
            Performance metrics and strain feedback for the completed set.

        Returns
        -------
        NextSetRecommendation
            Recommended weight, reps, target RIR, stimulus tier, and coaching cues for next set.
        """
        if isinstance(input_data, dict):
            data = SetPerformanceInput(**input_data)
        else:
            data = input_data

        curr_set = data.current_set
        total_sets = data.total_sets
        w_lifted = float(data.weight_lifted_kg)
        reps_done = int(data.reps_completed)
        target_reps = int(data.target_reps or 12)
        felt_strain = bool(data.felt_strain_last_two_reps)
        reached_fail = bool(data.reached_failure)
        equipment = data.equipment or "dumbbell"
        is_compound = (data.exercise_role or "compound").lower() == "compound"

        est_1rm = compute_epley_1rm(w_lifted, reps_done)
        eq_step = self.get_equipment_step(equipment)

        # ------------------------------------------------------------------
        # 1. Terminal Set Check: Exercise Session Completed
        # ------------------------------------------------------------------
        if curr_set >= total_sets:
            return NextSetRecommendation(
                current_set=curr_set,
                total_sets=total_sets,
                next_set_number=None,
                is_final_set=True,
                exercise_completed=True,
                recommended_weight_kg=w_lifted,
                weight_change_kg=0.0,
                recommended_reps=reps_done,
                recommended_rep_range=f"{reps_done} reps (Completed)",
                target_rir=0,
                target_intensity_label="Exercise Complete",
                adjusted_due_to_low_strain=False,
                estimated_1rm_kg=est_1rm,
                coaching_cue="All prescribed sets completed! Take a 2-3 minute rest before transitioning to the next movement.",
                explanation=(
                    f"Exercise finished after {curr_set}/{total_sets} sets. "
                    f"Final set executed at {w_lifted}kg x {reps_done} reps (Estimated 1RM: {est_1rm}kg). "
                    "Data is ready for cumulative session progression evaluation."
                ),
            )

        # ------------------------------------------------------------------
        # 2. Next Set Calculation (curr_set < total_sets)
        # ------------------------------------------------------------------
        next_set_num = curr_set + 1
        is_next_final = (next_set_num == total_sets)
        adjusted_due_to_low_strain = False

        # --- SCENARIO A: Trainee felt NO strain in last 2 reps (Too Easy / High RIR >= 3) ---
        if not felt_strain and not reached_fail:
            adjusted_due_to_low_strain = True

            # Determine load increment
            # If trainee achieved or exceeded reps easily, increase by equipment step (or 2 steps if very high reps)
            if reps_done >= target_reps + 3 and eq_step > 0:
                raw_increment = eq_step * 1.5 if is_compound else eq_step
            else:
                raw_increment = eq_step

            # Minimum 1.0 kg increment if step is 0 or bodyweight with added load
            if raw_increment <= 0.0:
                raw_increment = 1.0

            next_weight = self.round_to_step(w_lifted + raw_increment, eq_step if eq_step > 0 else 1.0)
            weight_change = round(next_weight - w_lifted, 1)

            if is_next_final:
                # Next is the FINAL SET: Drive toward complete muscle failure (0 RIR)
                # Adjust rep target down to high-stimulus hypertrophy range
                next_reps = max(8, min(target_reps, reps_done - 3))
                target_rir = 0
                intensity_label = "Muscle Failure Target (0 RIR)"
                rep_range_str = f"{next_reps}-{next_reps + 2} reps to failure (AMRAP)"
                coaching_cue = (
                    f"FINAL SET: Because the previous set felt comfortable, weight is increased by +{weight_change}kg "
                    f"to {next_weight}kg. Push with strict technique until complete technical muscle failure (0 RIR)!"
                )
                explanation = (
                    f"Set {curr_set} exhibited low perceived strain (RIR >= 3) at {w_lifted}kg x {reps_done} reps. "
                    f"Load elevated to {next_weight}kg (+{weight_change}kg) with a target of {next_reps} reps to "
                    "maximize high-threshold motor unit recruitment and guarantee muscle failure on the final set."
                )
            else:
                # Next is an intermediate set (e.g., Set 2 of 3)
                next_reps = max(10, min(target_reps, reps_done - 2))
                target_rir = 2
                intensity_label = "Potentiation Calibration (1-2 RIR)"
                rep_range_str = f"{next_reps}-{next_reps + 2} reps"
                coaching_cue = (
                    f"Weight increased by +{weight_change}kg to {next_weight}kg. Aim for {next_reps} reps, "
                    "focusing on feeling progressive mechanical tension during the eccentric phase."
                )
                explanation = (
                    f"Client reported no strain in last 2 reps of Set {curr_set} ({w_lifted}kg x {reps_done} reps). "
                    f"Load incremented to {next_weight}kg (+{weight_change}kg) for Set {next_set_num} to prime the muscle "
                    f"for final-set overload."
                )

        # --- SCENARIO B: Trainee felt strain in last 2 reps (Optimal Stimulus / RIR 1-2) ---
        elif felt_strain and not reached_fail:
            # Trainee is in the ideal stimulus pocket (RIR 1-2)
            # Localized fatigue accumulation reduces endurance capacity by approx 3-5%
            if is_next_final:
                # Final set: Keep the challenging load or micro-load if reps were high, and push to failure
                if reps_done > target_reps:
                    next_weight = self.round_to_step(w_lifted + eq_step * 0.5, eq_step if eq_step > 0 else 1.0)
                    weight_change = round(next_weight - w_lifted, 1)
                else:
                    next_weight = w_lifted
                    weight_change = 0.0

                next_reps = max(6, reps_done - 2)
                target_rir = 0
                intensity_label = "Muscle Failure Target (0 RIR)"
                rep_range_str = f"{next_reps}-{reps_done} reps to failure"
                coaching_cue = (
                    f"FINAL SET: Load maintained at {next_weight}kg. Channel maximum mental focus to exhaust "
                    "remaining glycogen and motor units until reaching technical failure."
                )
                explanation = (
                    f"Set {curr_set} achieved target tension (strain felt in last 2 reps). "
                    f"With natural intra-workout fatigue, maintaining {next_weight}kg will produce genuine muscle "
                    f"failure at ~{next_reps} reps on this final set."
                )
            else:
                # Intermediate set: maintain load, preserve volume
                next_weight = w_lifted
                weight_change = 0.0
                next_reps = max(8, reps_done - 1)
                target_rir = 1
                intensity_label = "Effective Volume Accumulation (1 RIR)"
                rep_range_str = f"{next_reps}-{reps_done} reps"
                coaching_cue = (
                    f"Keep load steady at {next_weight}kg. Maintain controlled tempo and prepare for Set {next_set_num}."
                )
                explanation = (
                    f"Optimal exertion confirmed in Set {curr_set}. Preserving {next_weight}kg for Set {next_set_num} "
                    "to prevent premature central nervous system fatigue before the final set."
                )

        # --- SCENARIO C: Trainee reached failure prematurely on early set (reached_failure=True) ---
        else:
            # Trainee hit failure early (e.g. Set 1 or 2). Micro-deload to protect joints and form.
            drop_amount = eq_step if eq_step > 0 else 2.0
            next_weight = max(1.0, self.round_to_step(w_lifted - drop_amount, eq_step if eq_step > 0 else 1.0))
            weight_change = round(next_weight - w_lifted, 1)
            next_reps = max(8, reps_done)
            target_rir = 1
            intensity_label = "Fatigue Compensation / Form Preservation"
            rep_range_str = f"{next_reps} reps"
            coaching_cue = (
                f"Failure occurred early on Set {curr_set}. Weight reduced to {next_weight}kg ({weight_change}kg) "
                "to maintain strict biomechanical form and protect joint integrity."
            )
            explanation = (
                f"Client reached complete failure on an early set ({curr_set}/{total_sets}). "
                f"Load lowered to {next_weight}kg to prevent technique degradation and allow quality reps."
            )

        return NextSetRecommendation(
            current_set=curr_set,
            total_sets=total_sets,
            next_set_number=next_set_num,
            is_final_set=is_next_final,
            exercise_completed=False,
            recommended_weight_kg=next_weight,
            weight_change_kg=weight_change,
            recommended_reps=next_reps,
            recommended_rep_range=rep_range_str,
            target_rir=target_rir,
            target_intensity_label=intensity_label,
            adjusted_due_to_low_strain=adjusted_due_to_low_strain,
            estimated_1rm_kg=est_1rm,
            coaching_cue=coaching_cue,
            explanation=explanation,
        )
