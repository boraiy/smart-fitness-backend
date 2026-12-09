# Smart Adaptive Gym & Nutrition Recommendation System — Demonstration API Manual

This document provides ready-to-run commands for manual demonstration, academic presentation, and curl/PowerShell/Python testing of all public API endpoints.

---

## 1. Starting the FastAPI Application Server

Run the development server locally from the repository root:

```bash
# Using uvicorn directly
uvicorn app.api:app --host 127.0.0.1 --port 8000 --reload

# Or via Python module invocation
python -m uvicorn app.api:app --host 127.0.0.1 --port 8000 --reload
```

Interactive OpenAPI Documentation (Swagger UI):
- **Swagger UI**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **ReDoc**: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)

---

## 2. End-to-End Recommendation Endpoint (`POST /api/v1/recommendation`)

Orchestrates Phase 1 (Biometrics & Energy), Phase 2 (Egyptian Nutrition), Phase 3 (Resistance Workout), Phase 4 (Adaptive Preference Learning), and Phase 5 (Supervised ML Progression).

### Option A: Using `curl` with `scripts/demo_input.json`
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/recommendation" \
  -H "Content-Type: application/json" \
  -d @scripts/demo_input.json
```

### Option B: Using Windows PowerShell (`Invoke-RestMethod`)
```powershell
$payload = Get-Content -Raw -Path "scripts/demo_input.json"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/recommendation" `
  -Method Post `
  -ContentType "application/json" `
  -Body $payload | ConvertTo-Json -Depth 6
```

### Option C: Using Python `requests`
```python
import json
import requests

with open("scripts/demo_input.json", "r", encoding="utf-8") as f:
    payload = json.load(f)

response = requests.post("http://127.0.0.1:8000/api/v1/recommendation", json=payload)
print("Status Code:", response.status_code)
print(json.dumps(response.json(), indent=2, ensure_ascii=False))
```

---

## 3. Submitting Workout Feedback & Adaptive Learning (`POST /api/v1/feedback/workout`)

Submits per-exercise performance telemetry to update learned user preference memory.

### Positive Exercise Feedback (Promotes Exercise)
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/feedback/workout" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "demo_athlete_01",
    "exercise_id": 1,
    "body_region": "upper",
    "weight_lifted": 50.0,
    "reps_done": 10,
    "sets_done": 3,
    "rpe": 7.0,
    "difficulty": "optimal",
    "pain_discomfort": false,
    "liked_exercise": true,
    "completed": true
  }'
```

### Negative Feedback (Decreases Preference Score)
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/feedback/workout" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "demo_athlete_01",
    "exercise_id": 2,
    "body_region": "upper",
    "weight_lifted": 60.0,
    "reps_done": 6,
    "sets_done": 3,
    "rpe": 9.5,
    "difficulty": "hard",
    "pain_discomfort": false,
    "liked_exercise": false,
    "completed": true
  }'
```

---

## 4. Mandatory Safety Test: Pain & Injury Block (`pain_discomfort = true`)

Submitting `pain_discomfort: true` triggers immediate clinical safety blocking:
1. Exercise status transitions immediately to `BLOCKED`.
2. Exercise is permanently excluded from future workout generations.
3. An automatic machine-based substitute is selected when possible.
4. ML progression is overridden to force `DELOAD` (`safety_override = true`).

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/feedback/workout" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "demo_athlete_01",
    "exercise_id": 1,
    "body_region": "upper",
    "weight_lifted": 45.0,
    "reps_done": 4,
    "sets_done": 1,
    "rpe": 9.5,
    "difficulty": "hard",
    "pain_discomfort": true,
    "liked_exercise": false,
    "completed": false
  }'
```

---

## 5. Inspecting User Preferences & History

### Retrieve User Preference Profile
Inspects preference scores, equipment affinities, and blocked exercises:
```bash
curl -X GET "http://127.0.0.1:8000/api/v1/preferences/user/demo_athlete_01"
```

### Retrieve Historical Workout Submissions
```bash
curl -X GET "http://127.0.0.1:8000/api/v1/feedback/user/demo_athlete_01"
```

---

## 6. Machine Learning Progression Endpoints

### Check Model Availability & Version
```bash
curl -X GET "http://127.0.0.1:8000/api/v1/ml/progression/status"
```

### Retrieve Synthetic Benchmark Evaluation Metrics
```bash
curl -X GET "http://127.0.0.1:8000/api/v1/ml/progression/metrics"
```

### Retrieve Top Feature Importances (Gini Importance)
```bash
curl -X GET "http://127.0.0.1:8000/api/v1/ml/progression/features?top_n=10"
```

### Predict Next-Session Progression Action
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/ml/progression/predict" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "demo_athlete_01",
    "exercise_id": 1,
    "body_region": "upper",
    "muscle_group": "Chest",
    "equipment": "Dumbbell",
    "exercise_type": "free_weight",
    "is_compound": 1,
    "is_isolation": 0,
    "weight_kg": 50.0,
    "reps_completed": 10,
    "target_reps": 10,
    "sets_completed": 3,
    "target_sets": 3,
    "rpe": 7.0,
    "difficulty": "optimal",
    "completed": true,
    "liked": true,
    "pain": false,
    "discomfort": false,
    "age": 24,
    "sex": "male",
    "training_days": 4,
    "fitness_level": "intermediate",
    "goal": "bulking",
    "BMI": 23.36
  }'
```

---

## 7. Error Handling Demonstration

The API returns structured HTTP error responses (never unhandled Python tracebacks):

### Missing Required Fields (HTTP 422 Unprocessable Entity)
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/recommendation" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### Invalid Out-of-Range Field (HTTP 422)
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/recommendation" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "err_user",
    "height": 178.0,
    "weight": -10.0,
    "sex": "male",
    "age": 25,
    "fitness_level": "beginner",
    "goal": "bulking",
    "training_days": 3,
    "meals_per_day": 3
  }'
```

### Non-Existent Exercise ID (HTTP 404 Not Found)
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/feedback/workout" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "demo_athlete_01",
    "exercise_id": 99999,
    "body_region": "upper",
    "weight_lifted": 50.0,
    "reps_done": 10,
    "sets_done": 3,
    "rpe": 7.0,
    "difficulty": "optimal",
    "pain_discomfort": false,
    "liked_exercise": true,
    "completed": true
  }'
```
