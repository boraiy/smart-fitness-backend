# PHASE 9 AUDIT REPORT: NUTRITION ENGINE ENHANCEMENT

## 1. Current Architecture & State
- **Authoritative Dataset**: `nutration_data/food_database_100_per_serving.csv` containing 100 authentic Egyptian food records.
- **Data Loader**: `FoodDataLoader` parses CSV, validates 7 required headers, strips BOMs, and creates `FoodItem` models.
- **Engine Core**: `NutritionEngine` uses discrete portion multipliers `[0.5, 1.0, 1.5, 2.0]` and beam search (`beam_width = 50`) across meal slots.
- **Current Test Status**: 250 automated tests passing (235 from Phases 1–8 + 15 from initial replacement tests), 0 failures.

## 2. Current Nutrition Algorithm Inspection
1. **Food Selection**:
   - Foods are partitioned into three static pools (`_breakfast_pool`, `_main_meal_pool`, `_snack_pool`) based solely on the raw CSV `Category` string.
   - For Breakfast, combinations of `Dairy & Eggs` / `Plant Protein` / `Animal Protein` with `Grains & Starches` / `Mixed Dish` are generated.
   - For Main Meals, combinations of `Animal Protein` / `Plant Protein` with `Grains & Starches` / `Mixed Dish` and up to one vegetable are generated.
   - For Snacks, standalone items or fruits + nuts are generated.
2. **Portion Calculation**:
   - Portions are restricted to discrete multipliers (`0.5, 1.0, 1.5, 2.0`).
3. **Calorie & Macro Optimization**:
   - `MEAL_CALORIE_DISTRIBUTIONS` maps 3–6 meals per day to fractional targets.
   - Scoring balances `calorie_deviation` (weight 50.0), `protein_deviation` (weight 20.0), `carbs_deviation` (15.0), `fat_deviation` (15.0).
4. **Repetition & Diversity Limits**:
   - Hard threshold: `MAX_FOOD_REPETITION_PER_DAY = 2`.
   - Variety bonus: `0.5` per unique food, which is small compared to calorie/macro deviations.
5. **Budget Enforcement**:
   - Evaluates total cost against `minimum_budget` and `maximum_budget` on the final meal slot of beam search.

## 3. Current Weaknesses Identified
1. **Unnecessary Duplication**: Because any food can appear up to 2 times without a graded repetition penalty, foods frequently repeat across meals (e.g. baladi bread at breakfast and dinner, or same legume at lunch and dinner).
2. **Lack of Semantic Food Classification**: The engine relies strictly on CSV strings without internal semantic tags (`PROTEIN_ANIMAL`, `PROTEIN_PLANT`, `CARBOHYDRATE`, `HEALTHY_FAT`, `VEGETABLE`, `FRUIT`, `DAIRY`, `LEGUME`).
3. **Meal Composition Rigidity**: Lunch and dinner do not enforce composition quality (e.g., ensuring a primary protein + carbohydrate + vegetable trio in lunch).
4. **Uniform Protein Distribution**: Does not prioritize higher protein allocation to main meals and lower protein to snacks.
5. **Protein Source Repetition**: Does not reward diversifying protein types across meals (e.g. eggs -> poultry -> fish/legumes).
6. **Data Presentation Gaps**: `FoodPlanItem` lacks structured serving gram weights, `replace_available` flags, and explicit `cost_available` flags.

## 4. Files That Will Be Created or Modified
### Files to Create:
- `app/food_categorization.py`: Lightweight semantic classifier mapping authoritative Egyptian food items to primary/secondary nutrient categories.
- `app/food_replacement_service.py`: Domain service implementing `FoodReplacementService` with normalized multi-objective nutritional distance and replacement application logic.
- `tests/test_phase9_nutrition_enhancements.py`: Comprehensive test suite for classification, diversity, meal composition, protein distribution, replacement, and API endpoints.
- `scripts/demo_nutrition_phase9.py`: Manual demonstration script covering Demos 1–5.
- `PHASE_9_IMPLEMENTATION_REPORT.md`: Comprehensive final report.

### Files to Modify:
- `app/nutrition_engine.py`:
  - Enhance `_generate_meal_candidates` and `_optimize_plan` with diversity scoring, repetition penalty, meal composition bonuses, protein distribution targets, and protein source rotation.
  - Populate structured fields on `FoodPlanItem` (`serving_weight_g`, `replace_available`, `cost_available`).
  - Add `repetition_reasons` metadata.
- `app/schemas.py`:
  - Add `replace_available` and `cost_available` to `FoodPlanItem` (with defaults for full backward compatibility).
  - Add `repetition_metadata` to `NutritionPlan`.
  - Add schemas for `POST /api/v1/nutrition/replace` and `POST /api/v1/nutrition/replace/apply`.
- `app/api.py`:
  - Add endpoints: `POST /api/v1/nutrition/replace` and `POST /api/v1/nutrition/replace/apply`.
  - Ensure existing `POST /api/v1/nutrition/food-replacements` remains active as an alias.

### Files That Will NOT Be Modified:
- `app/calculators.py` (Phase 1)
- `app/workout_engine.py` (Phase 3)
- `app/adaptation.py` (Phase 4)
- `app/ml_progression.py` (Phase 5)
- `nutration_data/food_database_100_per_serving.csv` (Authoritative Dataset remains 100% untouched)
- All existing workout and ML datasets

## 5. Compatibility Risks & Mitigation Strategy
- **Risk**: Stricter diversity rules might cause `InfeasibleNutritionPlanError` on narrow calorie targets or edge-case personas (e.g., 40kg cutting or 140kg bulking).
  - **Mitigation**: Repetition restriction is implemented as a soft graded penalty (`repetition_penalty = 15.0`) with max 1 occurrence preferred, while still permitting a 2nd occurrence when necessary to hit calorie/protein targets.
- **Risk**: Altering deterministic candidate scores could change meal plan outputs expected by existing regression tests.
  - **Mitigation**: Calorie tolerance ($\pm 5\%$), macro non-negativity, and meal counts remain strictly guaranteed. All existing tests in `test_nutrition_engine.py`, `test_recommendation_system.py`, and `test_phase7_validation.py` will be run and verified.
