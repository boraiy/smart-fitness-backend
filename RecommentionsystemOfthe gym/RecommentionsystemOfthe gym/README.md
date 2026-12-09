# Smart Adaptive Gym & Nutrition Recommendation System

A modular, production-ready backend engine for personalized fitness, energy calculation, and authentic Egyptian nutrition planning.

---

## 1. System Architecture

The recommendation pipeline follows a strict, single-source-of-truth flow:

```text
UserAssessmentInput
       ↓
UserAssessmentEngine (Phase 1: Deterministic Scientific Assessment)
       ↓
AssessmentResult (BMI, BMR, TDEE, Target Calories, Macros)
       ↓
NutritionEngine (Phase 2: Multi-Objective Meal Recommendation)
       ↓
NutritionPlan (Personalized Daily Meals, Budget Verification & Deviations)
```

### Directory Structure

```text
project_root/
├── app/
│   ├── __init__.py           # Package exports for clean modular integration
│   ├── calculators.py       # Phase 1: UserAssessmentEngine
│   ├── exceptions.py        # Domain-specific assessment and nutrition exceptions
│   ├── schemas.py           # Pydantic input and output validation models
│   └── nutrition_engine.py  # Phase 2: Nutrition recommendation engine & CSV loader
├── nutration_data/
│   └── food_database_100_per_serving.csv  # Authoritative Egyptian food database
├── tests/
│   ├── __init__.py
│   ├── test_calculators.py       # Phase 1 unit tests (63 tests)
│   └── test_nutrition_engine.py  # Phase 2 unit tests (23 tests)
├── requirements.txt         # Dependencies (pydantic, pytest)
└── README.md
```

---

## 2. Phase 1 — Core Scientific Calculator

### Biometric Calculations
- **BMI (Body Mass Index)**:
  $$\text{BMI} = \frac{\text{weight (kg)}}{(\text{height (m)})^2}$$
  Classifications:
  - $\text{BMI} < 18.5$: Underweight
  - $18.5 \le \text{BMI} < 25.0$: Normal
  - $25.0 \le \text{BMI} < 30.0$: Overweight
  - $\text{BMI} \ge 30.0$: Obese

### Energy Expenditure
- **BMR (Basal Metabolic Rate)** via the Mifflin-St Jeor equation:
  - **Male**: $(10 \times \text{weight}) + (6.25 \times \text{height}) - (5 \times \text{age}) + 5$
  - **Female**: $(10 \times \text{weight}) + (6.25 \times \text{height}) - (5 \times \text{age}) - 161$
- **TDEE (Total Daily Energy Expenditure)**:
  $$\text{TDEE} = \text{BMR} \times \text{activity\_multiplier}$$
  Multipliers mapped from weekly resistance training days:
  - 2 days/week: $1.375$
  - 3 or 4 days/week: $1.55$
  - 5 days/week: $1.725$

### Goal-Adjusted Caloric Target
- **Maintenance**: $\text{Target} = \text{TDEE}$
- **Bulking**: $\text{Target} = \text{TDEE} \times 1.12$ ($+12\%$ surplus)
- **Cutting**: $\text{Target} = \text{TDEE} \times 0.80$ ($-20\%$ deficit)

### Macronutrient Allocation
- **Protein**:
  - Cutting: $2.2\,\text{g/kg}$ bodyweight ($4\,\text{kcal/g}$)
  - Bulking / Maintenance: $1.8\,\text{g/kg}$ bodyweight ($4\,\text{kcal/g}$)
- **Fat**:
  - Fixed at $25\%$ of target calories ($9\,\text{kcal/g}$)
- **Carbohydrates**:
  - Allocated from all remaining calories ($4\,\text{kcal/g}$)

---

## 3. Phase 2 — Nutrition Recommendation Engine

### Dataset Integrity & Source of Truth
- **Dataset**: `nutration_data/food_database_100_per_serving.csv` containing 100 authentic Egyptian food items across categories (`Breakfast`, `Main Meal`, `Snack`, `Before Gym`, `After Gym`).
- **Dynamic Loading**: `FoodDataLoader` loads and validates column formats, strips BOMs, normalizes headers, and safely parses numeric values.
- **Authoritative Integrity**: The original CSV remains strictly unmodified. No food items, servings, or nutrition values are invented.

### Meal Planning Algorithm & Multi-Objective Optimization
1. **Calorie Distribution**: Configurable meal ratios across frequencies ($3, 4, 5, 6$ meals/day).
2. **Category Compatibility**:
   - `Breakfast` draws from breakfast-appropriate staples (eggs, ful, oats, dairy, baladi bread).
   - `Lunch` & `Dinner` draw from main meal staples (poultry, meat, fish, legumes, rice, potatoes, vegetables).
   - `Snack` slots draw from snacks, pre-workout, post-workout, fruits, nuts, and yogurt.
3. **Portion Handling**: Practical portion multipliers ($0.5\times, 1.0\times, 1.5\times, 2.0\times$).
4. **Variety Enforcement**: Configurable rule limiting any single food item to a maximum of $2$ occurrences per day, while rewarding distinct food diversity.
5. **Beam Search Optimization**: Explores candidate combinations across meal slots, minimizing deviations from target calories ($\pm 5\%$) and target macros while penalizing budget violations.
6. **Transparent Budget Handling**:
   - Budget defined in Egyptian Pounds (**EGP**).
   - Evaluates whether the generated plan satisfies $\text{minimum\_budget} \le \text{daily\_cost} \le \text{maximum\_budget}$.
   - If the database lacks price data (prices default to $0.00\,\text{EGP}$) or the budget cannot be satisfied, `budget_feasible` is flagged as `False` with clear explanation warnings.

---

## 4. Usage Example

```python
from app import (
    UserAssessmentEngine,
    UserAssessmentInput,
    NutritionEngine,
    NutritionInput,
)

# 1. Run Phase 1 Assessment
user_input = UserAssessmentInput(
    weight_kg=70.0,
    height_cm=175.0,
    age=22,
    sex="male",
    fitness_level="beginner",
    goal="maintenance",
    meal_frequency=4,
    training_days=4,
)
assessment = UserAssessmentEngine.calculate_assessment(user_input)

# 2. Configure Phase 2 Nutrition Input
nutrition_input = NutritionInput(
    meal_frequency=4,
    minimum_budget=0.0,
    maximum_budget=200.0,
    currency="EGP",
)

# 3. Generate Personalized Meal Plan
engine = NutritionEngine()
plan = engine.generate_plan(assessment=assessment, nutrition_input=nutrition_input)

# 4. Inspect Daily Summary
print(f"Goal: {plan.goal.capitalize()}")
print(f"Target Calories: {plan.target_calories} kcal | Actual: {plan.actual_calories} kcal ({plan.calorie_deviation_percent:+.2f}%)")
print(f"Target Protein: {plan.target_protein_g}g | Actual: {plan.actual_protein_g}g ({plan.protein_deviation_percent:+.2f}%)")
print(f"Daily Cost: {plan.actual_daily_cost:.2f} {nutrition_input.currency} | Feasible: {plan.budget_feasible}")

# 5. Inspect Scheduled Meals
for meal in plan.meals:
    print(f"\n--- {meal.meal_name} ({meal.meal_calories} kcal) ---")
    for food in meal.foods:
        print(f"  • {food.food_name} ({food.food_name_arabic}) - {food.quantity}x {food.serving_unit}")
```

---

## 5. Phase 3 — Adaptive Workout Recommendation Engine

### Authoritative Datasets
- `training_splits_dataset.csv`: 42 validated split records across 2, 3, 4, 5 days and Beginner, Intermediate, Advanced levels.
- `upper_body_exercises_database.csv`: 81 upper-body movements.
- `lower_body_exercises_database.csv`: 54 lower-body movements.
- `warmup_exercises_database.csv`: 14 authentic warm-up exercises.

### Core Features
1. **Dynamic Split Selection**: Pulls exact weekly schedules, volume, rep ranges, and rest periods from the split dataset without hardcoding.
2. **Muscle Normalization & Taxonomy**: Matches target muscle groups against exercise primary, secondary, and sub-focus attributes.
3. **Compound/Isolation Sequencing**: Prioritizes multi-joint compound movements first in each workout day, followed by isolation movements.
4. **Machine → Dumbbell Fallbacks**: Every machine exercise includes an authentic dumbbell alternative matching muscle group and movement pattern.
5. **Beginner Safety Rules**: Attaches clear safety warnings and qualified coaching disclaimers to compound/free-weight exercises for beginners.
6. **Structured 3-Phase Warm-up**: General cardio warm-up + mobility movements + specific compound warm-up.

---

## 6. Phase 4 — Adaptive Feedback & User Preference Learning

### Adaptive Workflow
```text
User Workout Feedback (RPE, difficulty, completion, likes, pain/discomfort)
       ↓
UserPreferenceLearner
       ↓
UserPreferenceProfile (Memory of scores, safety status, stats, equipment weights)
       ↓
Safety Evaluation (Pain reported → BLOCKED; Safety strictly overrides preference)
       ↓
AdaptiveSubstitutionResolver (Finds authentic catalog replacement for blocked exercises)
       ↓
AdaptiveWorkoutEngine.adapt_workout_plan()
       ↓
AdaptedWorkoutPlan (Preserved split structure + safe substitutions + preference re-ranking)
```

### Deterministic Preference Scoring
- **Like / Dislike**: $+10.0$ / $-10.0$
- **Completion / Failure**: $+3.0$ / $-5.0$
- **Perceived Difficulty**: Too easy ($+1.0$), Optimal ($+3.0$), Hard ($-2.0$), Failed ($-8.0$)
- **Score Bounds**: Strictly clamped between $-100.0$ and $+100.0$.
- **Discouraged Threshold**: Score $\le -30.0$ or $\ge 3$ dislikes flags exercise as `DISCOURAGE` with ranking penalties.
- **Safety Rule**: Reporting `pain_discomfort == True` immediately sets status to `BLOCKED`. Blocked exercises are strictly excluded from future recommendations and substituted with authentic alternatives.

### REST API Endpoints (FastAPI)
- `POST /api/v1/feedback/workout`: Submit exercise feedback and update profile.
- `GET /api/v1/feedback/user/{user_id}`: Retrieve chronological user feedback history.
- `GET /api/v1/preferences/user/{user_id}`: Inspect learned user preference profile.
- `POST /api/v1/workout/adapt`: Adapt an existing workout plan with learned preferences and safe substitutions.

---

## 7. Phase 5 — Supervised Machine Learning Progression Engine

Phase 5 introduces the first true machine learning component to the platform: a supervised **Random Forest Classifier** trained on controlled synthetic data to predict personalized exercise progression actions.

```text
Session Performance & User History
       ↓
Feature Engineering & Scientific 1RM (Epley Formula)
       ↓
Phase 4 Safety Gate (Pain / Discomfort / Blocked Check)
       ├── [Pain / Blocked = True] ──→ Safety Override (DELOAD, progression blocked)
       └── [Safe] ──→ RandomForestClassifier (200 trees, balanced weights)
                           ↓
                     ProgressionPrediction (Action, Confidence, Probabilities, Explanation)
                           ↓ (if ML unavailable)
                     Deterministic Rule-Based Fallback Engine
```

### Dataset Provenance & Realism
- **Data Source**: `data/synthetic_training_data.csv` generated by `data/synthetic_training_generator.py` with fixed random seed (`RANDOM_SEED = 42`).
- **CRITICAL NOTICE**: **This dataset is purely SYNTHETIC / SIMULATED and does NOT represent real human users, clinical trial subjects, or gym telemetry.**
- **Why Synthetic Data?**: The project does not yet collect long-term telemetry from live human participants at scale. A controlled simulation allows reproducible development, validation, and benchmarking of algorithmic behaviors before deploying to human cohorts.
- **Correlated Physiology**: Generation simulates multi-variable interactions rather than independent columns. Exercise performance directly correlates with target reps, RPE, fatigue, fitness level, exercise category, and prior volume.
- **Authentic Exercise Catalog**: Uses real exercise IDs and metadata dynamically loaded from `ExerciseDataLoader` (81 upper-body and 54 lower-body movements).

### Scientific Estimated 1RM (Epley Formula)
All 1RM calculations strictly utilize the Epley equation:
$$\text{estimated\_1rm} = \text{weight\_kg} \times \left(1 + \frac{\text{reps\_completed}}{30}\right) \quad (\text{if reps} > 0, \text{else } 0.0)$$

### Supervised Classification Target
The model predicts one of four distinct progression actions:
1. `INCREASE_LOAD`: Resistance increase indicated by comfortable completion exceeding target reps at low RPE.
2. `INCREASE_REPS`: Repetition increase indicated by target reps completed at moderate RPE.
3. `MAINTAIN`: Current load and reps maintained to consolidate adaptation.
4. `DELOAD`: Planned volume/load reduction indicated by high RPE ($\ge 9.0$), failed sets, or elevated fatigue.

### Preventing Data Leakage & User-Level Splitting
- **Explicit Features List (`ML_FEATURES`)**: 46 observable numeric and categorical features. The target column `progression_action` and user identifier `user_id` are strictly excluded from model inputs.
- **User-Level Split**: Data is partitioned **80% train / 20% test grouped by `user_id`**. Records from the same synthetic user never appear in both training and test sets (`set(train_users).isdisjoint(set(test_users))`).
- **Group-Aware Cross-Validation**: `GroupKFold(n_splits=5)` groups folds by synthetic user ID.

### Model Performance & Evaluation (Held-Out Test Users)
- **Baseline Model**: Most Frequent Class (`DummyClassifier`) achieving **28.12% accuracy**.
- **Random Forest Classifier**:
  - **Test Accuracy**: **96.03%**
  - **Weighted Precision**: **96.32%**
  - **Weighted Recall**: **96.03%**
  - **Weighted F1-Score**: **96.03%**
  - **5-Fold GroupKFold CV (Train Users)**: **96.07% ± 0.27%**
- **Top Predictive Features**:
  1. `rpe` (21.76%)
  2. `fatigue_score` (14.24%)
  3. `consecutive_successes` (8.94%)
  4. `consecutive_failures` (6.27%)
  5. `difficulty_optimal` (4.36%)
  6. `reps_completed` (4.02%)

### Absolute Safety Invariant
Phase 4 safety rules remain unconditionally authoritative:
- **Pain / Discomfort**: If `pain == True` or `discomfort == True`, the system forces `safety_override = True`, restricts the recommendation to `DELOAD`, and halts all load/rep progression.
- **Blocked Exercises**: Exercises blocked in user memory cannot receive progression recommendations.
- **Rule-Based Fallback**: If model artifacts are missing, corrupt, or input features fail, the system falls back to deterministic physiological rules without crashing.

### REST API Endpoints (FastAPI)
- `POST /api/v1/ml/progression/train`: Train/retrain the Random Forest model and update artifacts.
- `GET /api/v1/ml/progression/status`: Inspect model availability, metadata, version, and training date.
- `POST /api/v1/ml/progression/predict`: Predict recommended progression action with confidence and probabilities.
- `GET /api/v1/ml/progression/metrics`: Retrieve test evaluation metrics, confusion matrix, and classification report.
- `GET /api/v1/ml/progression/features`: Retrieve top features ranked by Gini importance.

### CLI Training Script
Train the end-to-end machine learning pipeline from the command line:
```bash
python scripts/train_progression_model.py
```

### Important Limitations
1. **Benchmark Only**: Model metrics reflect performance on a controlled synthetic benchmark.
2. **Not Human Clinical Data**: These metrics cannot be presented as real-world human accuracy.
3. **Future Human Validation**: Real user validation will be required once live workout telemetry and feedback are collected.

---

## 8. Phase 6 — Integrated Recommendation System & End-to-End Orchestration

Phase 6 provides the final orchestration layer connecting all five underlying recommendation components into one coherent, production-ready pipeline.

### Architectural Invariant
Phase 6 is strictly an **ORCHESTRATION LAYER**, not a new algorithm. It does not rewrite Phase 1 biometrics, Phase 2 nutrition beam search, Phase 3 split sequencing, Phase 4 preference learning, or Phase 5 ML progression. It coordinates existing domain services and consolidates them into a single, fully-typed response.

```text
User Input (Biometrics, Goal, Preferences, Feedback)
    ↓
Phase 1 — Scientific Assessment (BMI, BMR, TDEE, Calorie/Macro Targets)
    ↓
Phase 2 — Nutrition Recommendation Engine (Authentic Egyptian Meals, Budget Verification)
    ↓
Phase 3 — Adaptive Workout Engine (Split Selection, Sequencing, Warm-up, Fallbacks)
    ↓
Phase 4 — User Preference & Feedback Adaptation (Safety Blocks, Substitutions, Re-ranking)
    ↓
Phase 5 — Supervised ML Progression Engine (Random Forest Prediction or Rule Fallback)
    ↓
Phase 6 — Final Integrated Recommendation (Unified Typed Response, Metadata, Trace)
```

### 1. Unified User Input
`RecommendationRequest`:
- `user_id`: Unique identifier (e.g. `"demo_user"`).
- `height`: Height in cm ($1 \le \text{height} \le 300$). Also accepts alias `height_cm`.
- `weight`: Bodyweight in kg ($1 \le \text{weight} \le 500$). Also accepts alias `weight_kg`.
- `sex`: Biological sex (`"male"` or `"female"`).
- `age`: Age in years ($1 \le \text{age} \le 120$).
- `fitness_level`: `"beginner"`, `"intermediate"`, or `"advanced"`.
- `goal`: `"bulking"`, `"maintenance"`, or `"cutting"`.
- `meals_per_day`: Daily meal frequency ($3$ to $6$). Also accepts alias `meal_frequency`.
- `training_days`: Resistance training frequency ($2$ to $5$ days/week).
- Optional: `minimum_budget`, `maximum_budget`, `currency` (defaults: `0.0`, `200.0`, `"EGP"`).
- Optional: `feedback_history` (list of `WorkoutFeedbackInput` records).
- Optional: `progression_input` (`MLProgressionInput` session record).

### 2. Unified Recommendation Response
`RecommendationResponse`:
```json
{
  "assessment": { ... },
  "nutrition": { ... },
  "workout": { ... },
  "adaptation": { ... },
  "progression": { ... },
  "warnings": [ ... ],
  "metadata": { ... }
}
```
- `assessment`: Authoritative `AssessmentResult` from Phase 1.
- `nutrition`: Authoritative `NutritionPlan` from Phase 2.
- `workout`: Authoritative `AdaptedWorkoutPlan` from Phase 4/Phase 3.
- `adaptation`: Structured `AdaptationSummary` tracking blocked/discouraged exercises and equipment preferences.
- `progression`: Authoritative `ProgressionPrediction` from Phase 5.
- `warnings`: Consolidated list of safety advisories, beginner guidelines, medical disclaimers, and deviations.
- `metadata`: System execution trace (`pipeline`, `phase_versions`, `model_used`, `fallback_used`, `safety_override`, `timestamp`).

### 3. Absolute Safety Priority
The system enforces a strict hierarchy of authority across all recommendation stages:
$$\text{SAFETY} \longrightarrow \text{USER BLOCKED EXERCISES} \longrightarrow \text{PHASE 4 PREFERENCES} \longrightarrow \text{PHASE 5 PROGRESSION} \longrightarrow \text{BASELINE PLAN}$$

1. **Pain / Discomfort**: If pain or joint discomfort is reported, the exercise is unconditionally flagged as `BLOCKED`.
2. **Exclusion from Workout**: Blocked exercises are strictly excluded from future workout plans and replaced with authentic catalog alternatives matching muscle group and mechanics.
3. **ML Safety Override**: Machine learning predictions CANNOT override safety. If pain or discomfort is present, `safety_override = True`, progression is halted, and `DELOAD` is forced.
4. **Neutral Language**: The system provides clear non-diagnostic advisories:
   > *"User-reported pain or discomfort was detected. The affected exercise is excluded from automatic recommendation. Consider consulting a qualified healthcare or fitness professional."*

### 4. REST API Endpoint
- **URL**: `POST /api/v1/recommendation`
- **Request Body**:
  ```json
  {
    "user_id": "demo_user",
    "height": 179.0,
    "weight": 65.0,
    "sex": "male",
    "age": 22,
    "fitness_level": "beginner",
    "goal": "bulking",
    "meals_per_day": 3,
    "training_days": 4
  }
  ```
- **Response**: Full `RecommendationResponse` (HTTP 200 OK).

### 5. Manual Demonstration Script
Run the manual demonstration showing the complete end-to-end pipeline across all 13 required verification points:
```bash
python scripts/demo_recommendation_pipeline.py
```

---

## 9. Phase 7 — Final Validation, Real-World Testing & Production Readiness

Phase 7 executes a rigorous, multi-layered quality assurance audit verifying the system across realistic user personas, boundary conditions, database integrity, and production latency SLA.

### 1. Validation Architecture & Test Matrix
The Phase 7 test suite (`tests/test_phase7_validation.py`) implements 30 specialized test cases across the following dimensions:
1. **End-to-End Scenarios**: Validated across Beginner Bulking, Beginner Cutting, Maintenance, Intermediate, and Advanced personas.
2. **Frequency Permutations**: Verified meal frequencies ($3, 4, 5, 6$ meals/day) and training frequencies ($2, 3, 4, 5$ days/week).
3. **Physiological Edge Cases**: Evaluated low bodyweight ($40\,\text{kg}$), high bodyweight ($140\,\text{kg}$), short stature ($145\,\text{cm}$), tall stature ($205\,\text{cm}$), senior adult ($70\,\text{yo}$), and young adult ($18\,\text{yo}$). Verified zero division-by-zero, zero NaN/inf values, and strictly non-negative calories/macronutrients.
4. **Input Boundaries & HTTP Errors**: Tested non-positive values, physical extremes, type mismatches, and malformed JSON payloads returning HTTP 422 Unprocessable Entity.
5. **Database Integrity**: Verified exact schema columns, row counts, and positive numeric ranges for:
   - `nutration_data/food_database_100_per_serving.csv` ($100$ items)
   - `exercice_data/upper_body_exercises_database.csv` ($81$ items)
   - `exercice_data/lower_body_exercises_database.csv` ($54$ items)
   - `exercice_data/warmup_exercises_database.csv` ($14$ movements)
   - `exercice_data/training_splits_dataset.csv` ($42$ splits)
6. **Safety Hierarchy**: Confirmed that `pain_discomfort == True` unconditionally overrides user like preferences and halts ML progression (forces `DELOAD`, sets `safety_override = True`, excludes blocked exercise from workout).
7. **ML Progression & Graceful Degradation**: Tested Random Forest inference, class probabilities sum to $1.0$, safety override gate, and deterministic rule fallback when model artifacts are simulated as unavailable.
8. **Pipeline Determinism**: Verified identical consecutive outputs for identical inputs.
9. **Latency SLA**: Measured response time for `POST /api/v1/recommendation` (average latency $\approx 100-160\,\text{ms}$, well within $< 2.0\,\text{s}$ local SLA).

> **IMPORTANT CLINICAL & SCIENTIFIC NOTICE:**
> Phase 5 ML evaluation is based on controlled synthetic training data and should not be interpreted as real-world human or clinical validation. Future human validation will be conducted once live user feedback and telemetry are accumulated.

### 2. Validation Scripts
- **Manual Verification Script**:
  ```bash
  python scripts/manual_validation.py
  ```
  Executes 4 distinct real-world personas and prints comprehensive formatted traces with PASS/FAIL diagnostics.
- **Automated Health Check**:
  ```bash
  python scripts/project_health_check.py
  ```
  Validates runtime environment, third-party libraries, datasets, ML artifacts, domain services, and FastAPI OpenAPI routes.

---

## 10. Phase 9 — Web Interface & Smart Food Replacement System

Phase 9 establishes the user-facing web interface and introduces the **Smart Food Replacement / Substitution System**, allowing athletes to dynamically substitute individual meal items with nutritionally compatible alternatives from the authoritative Egyptian food database without redesigning backend recommendation domain engines.

### 1. Smart Food Replacement Algorithm

The replacement engine calculates authentic Egyptian food alternatives based on multi-objective nutritional distance and dynamic portion sizing:

1. **Authoritative Nutritional Context**: Given an original food ID ($f_{\text{orig}}$) and quantity in grams or servings from `nutration_data/food_database_100_per_serving.csv`, the engine calculates target nutritional yield:
   $$\text{Target} = (\text{calories}^*, \text{protein}^*, \text{carbs}^*, \text{fat}^*)$$
2. **Dynamic Quantity Optimization ($q^*$)**: Portion sizes are NOT fixed to $100\,\text{g}$. For each candidate food item, the optimal portion quantity $q^*$ is calculated using weighted least-squares across normalized macronutrient yields:
   $$q^* = \frac{\sum_k w_k y_k x_k}{\sum_k w_k x_k^2}$$
   Bounded within practical serving thresholds ($0.2\times$ to $5.0\times$ baseline serving).
3. **Multi-Objective Nutritional Distance**:
   $$\text{Distance} = 0.30 \cdot |\Delta \text{cal}| + 0.35 \cdot |\Delta \text{pro}| + 0.20 \cdot |\Delta \text{carb}| + 0.15 \cdot |\Delta \text{fat}|$$
   With category bonuses for meal and food-group compatibility.
4. **Ranking & Budget Impact**: Candidates are sorted by similarity score ($1 - \text{distance}$), returning the top $3-5$ authentic alternatives with transparent budget impact indications.
5. **Real-Time Recalculation**: Selecting an alternative replaces the food in the meal plan and recalculates meal totals, daily totals, macro deviations, and budget feasibility in real time.

---

### 2. New API Endpoint: `POST /api/v1/nutrition/food-replacements`

#### Real Request Example:
```json
{
  "user_id": "demo_athlete_01",
  "food_id": 1,
  "quantity_g": 100.0,
  "meal_name": "Breakfast",
  "maximum_budget": 200.0,
  "limit": 4
}
```

#### Real Response Generated from Authoritative Database:
```json
{
  "original_food": {
    "food_id": 1,
    "name": "Boiled egg (large)",
    "name_arabic": "بيضة مسلوقة",
    "category": "Breakfast",
    "food_group": "Dairy & Eggs",
    "quantity_g": 100.0,
    "serving_quantity": 2.0,
    "serving_unit": "1 egg (50 g)",
    "calories": 156.0,
    "protein_g": 12.6,
    "carbs_g": 1.2,
    "fat_g": 10.6,
    "cost": 0.0
  },
  "target_nutrition": {
    "calories": 156.0,
    "protein_g": 12.6,
    "carbs_g": 1.2,
    "fat_g": 10.6
  },
  "alternatives": [
    {
      "food_id": 3,
      "name": "Omelette (2 eggs + 1 tsp olive oil)",
      "name_arabic": "أومليت (بيضتين + ملعقة زيت زيتون)",
      "category": "Breakfast",
      "food_group": "Dairy & Eggs",
      "quantity_g": 92.4,
      "serving_quantity": 0.88,
      "serving_unit": "1 serving (105 g)",
      "calories": 167.2,
      "protein_g": 11.09,
      "carbs_g": 1.06,
      "fat_g": 12.76,
      "cost": 0.0,
      "price_available": false,
      "budget_impact": "Price information unavailable for this food.",
      "calorie_deviation_percent": 7.18,
      "protein_deviation_percent": -11.98,
      "carbs_deviation_percent": -11.67,
      "fat_deviation_percent": 20.38,
      "similarity_score": 0.909
    },
    {
      "food_id": 77,
      "name": "Part-skim mozzarella stick",
      "name_arabic": "جبنة موزاريلا أصابع",
      "category": "Snack",
      "food_group": "Dairy & Eggs",
      "quantity_g": 51.5,
      "serving_quantity": 1.84,
      "serving_unit": "28 g",
      "calories": 132.48,
      "protein_g": 12.88,
      "carbs_g": 1.47,
      "fat_g": 8.28,
      "cost": 0.0,
      "price_available": false,
      "budget_impact": "Price information unavailable for this food.",
      "calorie_deviation_percent": -15.08,
      "protein_deviation_percent": 2.22,
      "carbs_deviation_percent": 22.5,
      "fat_deviation_percent": -21.89,
      "similarity_score": 0.900
    },
    {
      "food_id": 26,
      "name": "Grilled kofta (estimate)",
      "name_arabic": "كفتة مشوية",
      "category": "Main Meal",
      "food_group": "Poultry & Meat",
      "quantity_g": 54.0,
      "serving_quantity": 0.54,
      "serving_unit": "100 g cooked",
      "calories": 132.3,
      "protein_g": 10.8,
      "carbs_g": 1.62,
      "fat_g": 9.18,
      "cost": 0.0,
      "price_available": false,
      "budget_impact": "Price information unavailable for this food.",
      "calorie_deviation_percent": -15.19,
      "protein_deviation_percent": -14.29,
      "carbs_deviation_percent": 35.0,
      "fat_deviation_percent": -13.4,
      "similarity_score": 0.843
    },
    {
      "food_id": 78,
      "name": "Cheddar cheese cubes",
      "name_arabic": "جبنة شيدر مكعبات",
      "category": "Snack",
      "food_group": "Dairy & Eggs",
      "quantity_g": 42.8,
      "serving_quantity": 1.53,
      "serving_unit": "28 g",
      "calories": 174.42,
      "protein_g": 9.79,
      "carbs_g": 0.61,
      "fat_g": 14.23,
      "cost": 0.0,
      "price_available": false,
      "budget_impact": "Price information unavailable for this food.",
      "calorie_deviation_percent": 11.81,
      "protein_deviation_percent": -22.3,
      "carbs_deviation_percent": -49.17,
      "fat_deviation_percent": 34.25,
      "similarity_score": 0.817
    }
  ]
}
```

---

### 3. Web Interface Components

The web application is located in `frontend/` and served statically by FastAPI at `/`:
- **User Input & Preset Selection**: Biometrics, goal, fitness level, training days, meal frequency, daily budget, and 3 one-click presets.
- **Pipeline Stepper**: Visual progress tracker showing execution of assessment, nutrition, workout, adaptation, and ML progression.
- **Assessment Card**: BMI, category badge, BMR, TDEE, target calories, and macronutrient distribution progress bars.
- **Nutrition Table with `[ Replace ]` Buttons**: Displays Egyptian meal plans, food portions, macros, cost, and dynamic replacement triggers.
- **Smart Replacement Modal**: Interactive modal showing target nutrition, top ranked alternatives, dynamic portions ($g$), similarity match percentages, budget status, `[ Select ]`, and `[ Cancel ]`.
- **Workout Plan & Dynamic Warm-Up**: Training days tabs, primary muscle chips, 3-phase warm-up routines, exercise cards, sets, reps, rest, and fallback equipment options.
- **Adaptive Feedback Controls**: Exercise feedback modal for likes, dislikes, and pain signals updating in-memory adaptive profiles.
- **Machine Learning Progression Dashboard**: Random Forest predicted action badge, confidence bar, class probabilities distribution, and safety override alerts.

---

## 11. Running Tests & Demonstrations

### Complete Automated Regression Suite
```bash
python -m pytest -q
```

### Manual Demonstration of Smart Food Replacement
```bash
python scripts/test_food_replacement.py
```

### End-to-End Live Web & API Test Suite
```bash
python scripts/test_phase9_web_e2e.py
```

### Complete Test Suite Status
- **Phase 1 (Calculators & Scientific Biometrics)**: 63 tests passing
- **Phase 2 (Authentic Nutrition Recommendation)**: 23 tests passing
- **Phase 3 (Adaptive Workout Engine)**: 45 tests passing
- **Phase 4 (Adaptive Feedback & Preference Learning)**: 37 tests passing
- **Phase 5 (Supervised Machine Learning Progression)**: 25 tests passing
- **Phase 6 (Integration & End-to-End Orchestration)**: 12 tests passing
- **Phase 7 (Final Validation & Production Readiness)**: 30 tests passing
- **Phase 9 (Smart Food Replacement Engine)**: 15 tests passing
- **Total**: **250 tests passing (100% success rate, 0 failures)**



