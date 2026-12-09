# PHASE 9B — WORKOUT QUALITY & COVERAGE REFINEMENT: ARCHITECTURAL AUDIT

**Project:** Smart Adaptive Gym & Nutrition Recommendation System  
**Phase:** Phase 9B — Workout Quality & Coverage Refinement  
**Date:** 2026-10-01  
**Baseline Test Suite Status:** 288 passed, 0 failed (100% passing)  
**Safety Hierarchy Invariant:** `SAFETY -> BLOCKED -> PREFERENCES -> ML -> NORMAL`  

---

## 1. Current Selector Behavior

The workout generation pipeline is orchestrated by `ExerciseSelector.select_day_exercises()` in `app/workout_engine.py`:
1. **Day Region & Candidate Partitioning:**  
   - Filters candidate exercises by body region:
     - "Upper" days: Upper Body catalog (81 exercises).
     - "Push" days: Upper Body filtered to `PUSH_TARGET_AREAS` (Upper/Mid/Lower Chest, Front/Lateral Delts, Triceps heads).
     - "Pull" days: Upper Body filtered to `PULL_TARGET_AREAS` (Lats, Mid/Upper/Lower Back, Rear Delts, Traps, Biceps heads, Forearms).
     - "Lower" / "Leg" days: Lower Body catalog (54 exercises).
     - "Full Body" days: Unified catalog (135 exercises).
2. **Target Token Decomposition:**  
   - `MuscleMatcher.parse_split_targets()` extracts canonical muscle tokens from the split definition string (e.g., `["chest", "back", "shoulders", "biceps", "triceps"]`).
3. **Session Volume Determination:**  
   - Parses `exercises_per_day` from `training_splits_dataset.csv` (e.g., `"6-7"`):
     - Beginner: `min_ex` (6 exercises).
     - Intermediate: `min_ex` if cutting (6 exercises), else `max_ex` (7 exercises).
     - Advanced: `max_ex` (7 exercises).
4. **Phase A (Primary Coverage):**  
   - For each target muscle token, scores candidates matching that token.
   - Selects the single highest-scoring candidate, adding to `selected_exercises` and `selected_keys`.
5. **Phase B (Volume & Secondary Slot Allocation):**  
   - Iterates through remaining slots until `len(selected_exercises) == target_count`.
   - Candidates are scored based on maximum match against any target token, plus rotation bonuses, minus category saturation penalties (`cat_count >= 2 -> -30.0`, `area_count >= 1 -> -15.0`, `weekly_used -> -40.0`).
6. **Phase C (Biomechanical Sequencing):**  
   - Enforces multi-joint compound movements first, followed by single-joint isolations: `compounds + isolations`.
7. **Phase D (Fallback & Warning Resolution):**  
   - For machine exercises, invokes `FallbackResolver.find_fallback()` to populate `fallback_exercise` and `alternative_exercise_id`.
   - Attaches `BEGINNER_SAFETY_WARNING` for beginners when compound or dumbbell movements are selected.

---

## 2. Current Target-Area Mapping

Exercise taxonomy is classified in `classify_exercise_target_area()`:

### Upper Body (81 Authoritative Catalog Records)
- **Chest (12 exercises):**
  - `Upper Chest`: Incline Dumbbell Press (ID 1), Incline Dumbbell Fly (ID 2), Incline Chest Press Machine (ID 3), Incline Chest Fly Machine (ID 4).
  - `Mid Chest`: Flat Dumbbell Bench Press (ID 5), Flat Dumbbell Fly (ID 6), Seated Chest Press Machine (ID 7), Pec Deck Machine (ID 8).
  - `Lower Chest`: Decline Dumbbell Press (ID 9), Decline Dumbbell Fly (ID 10), Decline Chest Press Machine (ID 11), High-to-Low Chest Press Machine (ID 12).
- **Back (18 exercises):**
  - `Lats`: One-Arm Dumbbell Row (ID 13), Dumbbell Pullover (ID 14), Lat Pulldown Machine (ID 15), Single-Arm Lat Pulldown Machine (ID 16), Pullover Machine (ID 17).
  - `Mid Back`: Bent-Over Dumbbell Row (ID 18), Chest-Supported Dumbbell Row (ID 19), Seated Cable Row (ID 20), Chest-Supported Row Machine (ID 21), T-Bar Row Machine (ID 22).
  - `Upper Back`: Dumbbell Shrugs (ID 23), High Row Machine (ID 26), Face Pull Machine (ID 27).
  - `Rear Delts`: Dumbbell Reverse Fly (ID 24), Reverse Pec Deck Machine (ID 25).
  - `Lower Back`: Hyperextension Machine (ID 28), Back Extension Machine (ID 29), Reverse Hyperextension Machine (ID 30).
- **Shoulders (21 exercises):**
  - `Front Delts`: Dumbbell Shoulder Press (ID 57), Seated Dumbbell Shoulder Press (ID 58), Dumbbell Front Raise (ID 59), Alternating Dumbbell Front Raise (ID 60), Arnold Press (ID 61), Machine Shoulder Press (ID 62), Front Shoulder Press Machine (ID 63), Single-Arm Shoulder Press Machine (ID 64).
  - `Lateral Delts`: Dumbbell Lateral Raise (ID 65), Seated Dumbbell Lateral Raise (ID 66), Lean-Away Dumbbell Lateral Raise (ID 67), One-Arm Dumbbell Lateral Raise (ID 68), Lateral Raise Machine (ID 69), Single-Arm Lateral Raise Machine (ID 70).
  - `Rear Delts`: Seated Dumbbell Reverse Fly (ID 71), Chest-Supported Dumbbell Reverse Fly (ID 72), Rear Delt Machine (ID 73), Single-Arm Rear Delt Machine (ID 74).
  - `Traps`: Incline Dumbbell Shrugs (ID 75), Cable Upright Row (ID 76), Trap Machine (ID 77).
- **Arms (26 exercises):**
  - `Biceps Long Head`: Incline Dumbbell Curl (ID 33).
  - `Biceps Short Head`: Dumbbell Biceps Curl (ID 31), Alternating Dumbbell Curl (ID 32), Concentration Curl (ID 35), Biceps Curl Machine (ID 38), Preacher Curl Machine (ID 39), Single-Arm Biceps Curl Machine (ID 40).
  - `Brachialis/Forearms`: Hammer Curl (ID 34), Cross-Body Hammer Curl (ID 36), Zottman Curl (ID 37), Reverse Dumbbell Curl (ID 49), Reverse Curl Machine (ID 50), Forearm Curl Machine (ID 51), Dumbbell Wrist Curl (ID 52), Dumbbell Reverse Wrist Curl (ID 53), Dumbbell Farmer's Hold (ID 54), Wrist Curl Machine (ID 55), Reverse Wrist Curl Machine (ID 56).
  - `Triceps Long Head`: Dumbbell Overhead Triceps Extension (ID 41), Single-Arm Dumbbell Overhead Extension (ID 45).
  - `Triceps Lateral/Medial`: Dumbbell Lying Triceps Extension (ID 42), Dumbbell Kickback (ID 43), Dumbbell Tate Press (ID 44), Triceps Extension Machine (ID 46), Assisted Dip Machine (ID 47), Triceps Press Machine (ID 48).
- **Abs & Core (4 exercises):**
  - `Abs & Core`: Ab Crunch Machine (ID 78), Dumbbell Weighted Crunch (ID 79), Dumbbell Russian Twist (ID 80), Dumbbell Side Bend (ID 81).

### Lower Body (54 Authoritative Catalog Records)
- `Quads` (14 exercises): IDs 1–14 (Goblet Squat, Reverse Lunge, Step-Up, Leg Press, Leg Extension, Hack Squat, Bulgarian Split Squat, Front Squat, Walking Lunge, Pendulum Squat, Front-Foot Elevated Split Squat, Cyclist Squat, 45-Deg Leg Press, Single-Leg Leg Press).
- `Hamstrings` (9 exercises): IDs 15–23 (Romanian Deadlift, Stiff-Leg Deadlift, Single-Leg RDL, Good Morning, Hamstring Walkout, Seated Leg Curl, Lying Leg Curl, Standing Leg Curl, Glute-Ham Raise).
- `Glutes` (5 exercises): IDs 24, 26, 27, 28, 30 (Dumbbell Hip Thrust, Hip Thrust Machine, Glute Drive Machine, Glute Kickback Machine, Smith Machine Hip Thrust).
- `Calves` (12 exercises): IDs 31–42 (Standing Calf Raise, Seated Calf Raise, Single-Leg Calf Raise, Calf Raise on Step, Farmer's Calf Raise, Donkey Calf Raise, Standing Calf Machine, Seated Calf Machine, Leg Press Calf Raise, Donkey Calf Machine, Single-Leg Calf Machine, Hack Squat Calf Raise).
- `Adductors` (8 exercises): IDs 25, 43, 44, 45, 46, 47, 48, 49 (Sumo Squat, Cossack Squat, Lateral Lunge, Wide-Stance Squat, Hip Adduction Machine, Wide-Stance Leg Press, Wide-Stance Hack Squat, Adductor Machine).
- `Abductors` (6 exercises): IDs 29, 50, 51, 52, 53, 54 (Hip Abduction Machine, Curtsy Lunge, Lateral Step-Up, Single-Leg Squat, Abductor Machine, Single-Leg Hip Abduction Machine).

---

## 3. Current Split Behavior

- **3-Day Split (Push / Pull / Legs):**
  - Day 1 (Push): Chest, Shoulders, Triceps.
  - Day 2 (Pull): Back, Rear Delts, Biceps, Traps.
  - Day 3 (Legs): Quads, Hamstrings, Glutes, Calves, Adductors & Abductors.
- **4-Day Split (Upper / Lower):**
  - Day 1: Upper A (Chest, Back, Shoulders, Biceps, Triceps).
  - Day 2: Lower A (Quads, Hamstrings, Glutes, Calves, Adductors).
  - Day 3: Upper B (Chest, Back, Shoulders, Biceps, Triceps with rotated angles).
  - Day 4: Lower B (Quads, Hamstrings, Glutes, Calves, Abductors).
- **2-Day Split:** Full Body A, Full Body B.
- **5-Day Split:** Push, Pull, Legs, Upper, Lower (PPLUL).

---

## 4. Current Candidate Scoring Mechanics

Candidates are evaluated by accumulating component scores:
```python
score = muscle_score + comp_level + rotation_bonus + role_bonus + goal_modifier - weekly_penalty
```
- **Base Match (`MuscleMatcher.score_exercise_for_target`):**
  - Primary muscle substring match: `+60.0`
  - Sub-focus substring match: `+25.0`
  - Category substring match: `+15.0`
  - Secondary muscle substring match: `+10.0`
  - Target area substring match: `+25.0`
- **Level Compatibility (`LEVEL_COMPATIBILITY_SCORES`):**
  - `+10.0` to `+30.0` for matching level; `-1000.0` for incompatible tiers.
- **Rotation Bonus (`compute_rotation_bonus`):**
  - `Upper A`: Upper Chest (`+25`), Lats/Upper Back (`+20`), Lateral Delts (`+25`), Triceps Long Head (`+25`), Biceps Long Head (`+25`).
  - `Upper B`: Mid/Lower Chest (`+25`), Mid Back (`+25`), Rear Delts (`+25`), Triceps Lateral/Medial (`+25`), Biceps Short Head/Brachialis (`+25`).
  - `Lower A`: Adductors (`+30`), Quads (`+15`).
  - `Lower B`: Abductors (`+30`), Hamstrings (`+15`).
- **Accessory Role Preference:** `+15.0` (Compound for primary sessions, Isolation for accessory).
- **Goal Factor:** Bulking compound `+10.0`, Cutting machine `+5.0`.
- **Weekly Used Penalty:** `-40.0` if `(body_region, exercise_id)` was programmed earlier in the week.

---

## 5. Current Beginner Equipment Weighting

- In Phase 9A, a flat bonus was applied:
  ```python
  if user_level == "beginner" and c.equipment.lower() == "machine":
      score += 20.0
  ```
- **Consequence:** Because `+20.0` is very large relative to movement distinctions, beginners in Phase 9A received **100% machine-guided exercises** (18 out of 18 in 3-day PPL).
- **Weakness:** This is too rigid. When an authentic dumbbell exercise provides superior target-area coverage or no machine alternative exists for a sub-target, the engine is forced into suboptimal machine selections or repetition.

---

## 6. Current Weekly Coverage

- Computed via `WorkoutValidator.compute_weekly_coverage(days)`.
- Returns `{target_area: [exercise_names]}` across the whole week.
- **Weakness:** Does not expose the per-day anatomical distribution (e.g. what target areas are hit in Upper A vs Upper B vs Lower A vs Lower B).

---

## 7. Current Diversity Calculation

- Computed via `WorkoutValidator.compute_diversity_score(days)`:
  $$\text{diversity\_score} = \frac{|\text{unique exercise names}|}{|\text{total exercises}|}$$
- **Weakness:** Measures only literal exercise ID uniqueness. A plan could select Incline DB Press, Incline Machine Press, and Incline DB Fly (100% exercise diversity), yet have 100% repetition in target area (Upper Chest) with 0% Mid or Lower Chest coverage.

---

## 8. Identified Weaknesses

1. **Chest Coverage Across Upper A + Upper B:** Upper A and Upper B are not constrained to cover all 3 heads (`Upper Chest`, `Mid Chest`, `Lower Chest`). Upper B often repeats Upper Chest if volume permits.
2. **Back Target Area Distribution:** Phase A picks the highest scoring back movement, but Phase B fails to guarantee complementary coverage between Lats, Mid Back, and Upper Back.
3. **Shoulder Front Delt Redundancy:** Heavy chest pressing already works the Anterior Deltoid. Selecting direct overhead presses or front raises alongside multiple chest presses overloads Front Delts while Lateral and Rear Delts get insufficient coverage.
4. **Biceps & Triceps Head Isolation:** Rotation bonuses exist, but Phase B selection does not enforce clean target-head distribution (Long Head vs Short Head/Brachialis; Long Head vs Lateral/Medial).
5. **Lower Body Angle Emphasis:** While Adductors and Abductors are integrated, secondary lower body emphasis (Quad-dominant Lower A vs Hamstring-dominant Lower B) is not explicitly guided across remaining slots.
6. **Beginner Over-Constraint:** The +20 machine bonus prevents dumbbell selection even when a dumbbell movement is the natural and biomechanically balanced choice.
7. **Coverage Metadata Granularity:** `weekly_coverage` does not report per-day target-area distribution.
8. **Single-Dimensional Diversity Metric:** Lack of target-area diversity scoring.

---

## 9. Planned Modifications

1. **Chest Tri-Head Coverage Rule (Upper A + Upper B):**
   - Upper A: Program Upper Chest + Mid Chest.
   - Upper B: Program Mid Chest + Lower Chest (or Mid + Lower when available).
   - Discourage duplicate Upper Chest on Upper B when Mid/Lower options exist.
2. **Back Tri-Area Distribution Rule:**
   - Upper A: Target Lats + Upper/Mid Back.
   - Upper B: Target Mid Back + Lats (or Upper Back).
   - Prevent identical back target areas from repeating across primary back slots in the same week when alternatives exist.
3. **Shoulder Biomechanical Balance:**
   - Account for indirect front-delt fatigue from chest pressing.
   - Upper A: Prioritize Lateral Delts (+ controlled Front Delts).
   - Upper B: Prioritize Rear Delts + Lateral Delts.
   - Disincentivize redundant Front Delt isolation when pressing volume is high.
4. **Arm Rotation Refinement:**
   - Upper A: Biceps Long Head + Triceps Long Head.
   - Upper B: Biceps Short Head / Brachialis + Triceps Lateral/Medial.
5. **Lower A / Lower B Anatomical Distribution:**
   - Lower A: Quads (primary), Glutes, Hamstrings, Calves, Adductors.
   - Lower B: Hamstrings (primary), Glutes, Quads, Calves, Abductors.
6. **Calibrated Beginner Equipment Preference:**
   - Lower the unconditional machine bonus from `+20.0` to `+14.0` pts.
   - Introduce a coverage-gap bonus for dumbbells if no machine exists for that target area or if machine would cause severe target area duplication.
   - Preserve Machine-first preference while eliminating the rigid 100% machine constraint.
7. **Enhanced Weekly Coverage Structure:**
   - Generate per-day target area mapping: `{"Upper A": [target_areas...], "Upper B": [target_areas...], ...}`.
   - Expose target-area mapping cleanly while maintaining backward compatibility with `test_phase9a_workout_intelligence.py`.
8. **Multi-Dimensional Quality Metrics on `WorkoutPlan`:**
   - `target_area_coverage_score`: Ratio of covered canonical target areas to total requested target areas.
   - `weekly_target_area_count`: Number of distinct anatomical target areas hit across the week.
   - `repeated_target_area_count`: Number of target areas repeated across multiple sessions.
   - `muscle_group_balance_score`: Balance ratio between push/pull/legs or anterior/posterior muscle allocations.
   - `target_area_diversity_score`: Distinct target areas / total exercise count.
9. **Compound $\to$ Isolation Ordering:**
   - Maintain strict `compounds + isolations` sequencing at the end of selection.

---

## 10. Regression Risks & Mitigation Strategy

| Risk | Impact | Mitigation Strategy |
| :--- | :--- | :--- |
| **`test_phase9a_workout_intelligence.py` line 234 (`area in plan.weekly_coverage`)** | Test failure if `weekly_coverage` keys change from area names to day names | Structure `weekly_coverage` to support both day-level mapping and area lookups, or update only the affected assertion as explicitly authorized by Section 1. |
| **Beginner Machine Priority Test (`beg_machine_count >= adv_machine_count`)** | Failure if beginner machines drop below advanced | Keep machine preference strong (`+14.0` pts) so beginner machine ratio remains high (~70–85%) and strictly greater than advanced (~10–20%). |
| **Exercise Volume Per Day (`len(exercises) in (6, 7)`)** | Volume violation across 2, 3, 4, 5-day splits | Maintain exact volume bounds: Beginner = 6, Intermediate = 6 or 7, Advanced = 7. |
| **Safety Invariant Violation** | Safety/pain overrides could be bypassed by coverage scoring | Enforce `LEVEL_COMPATIBILITY_SCORES < 0` hard rejection and preserve `AdaptiveWorkoutEngine` pain deload/blocking. Coverage scoring operates ONLY on safe candidates. |
| **Pydantic Schema Serialization** | Breaking changes on API endpoints | Add all new metrics as optional fields with safe defaults (`None` or `0.0`) and `model_config = ConfigDict(extra="ignore")`. |

---
**Audit Complete. Ready for Phase 9B implementation.**
