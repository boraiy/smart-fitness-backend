from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.chatbot.rag_knowledge import knowledge_base
from app.core.security import AuthUser, get_current_user
from app.main import app
from app.recommendation.feedback_system import (
    AdaptiveWorkoutEngine,
    InMemoryFeedbackRepository,
    UserPreferenceLearner,
)
from app.recommendation.home_workout_engine import HomeExerciseDataLoader, HomeWorkoutEngine
from app.recommendation.schemas import WorkoutFeedbackInput
from app.recommendation.workout_engine import ExerciseDataLoader
from app.routers.live_cv import LiveWorkoutSession
from app.services.cv_engine import (
    ExerciseType,
    PoseAnalyzer,
    generate_synthetic_reference,
    get_exercise_reference,
    parse_exercise_name,
)
from tests.helpers import real_pose

ROOT = Path(__file__).resolve().parents[1]
client = TestClient(app)


class VisionV45Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.frame, _, _, _ = real_pose()

    def test_all_16_exercises_parse_and_have_valid_references(self) -> None:
        analyzer = PoseAnalyzer(enable_audio=False, lang="en")
        try:
            canonical = [ex for ex in ExerciseType]
            self.assertEqual(len(canonical), 16)
            for ex in canonical:
                self.assertEqual(parse_exercise_name(ex.value), ex)
                self.assertEqual(parse_exercise_name(ex.name), ex)
                ref = get_exercise_reference(ex)
                synth = generate_synthetic_reference(ex)
                self.assertEqual(ref.shape[1], synth.shape[1])
                ev = analyzer.evaluate_form(synth, synth, lang="en")
                self.assertGreaterEqual(ev.form_score, 85.0)
        finally:
            analyzer.release()

    def test_live_exercises_endpoint_lists_16_exercises(self) -> None:
        resp = client.get("/api/v1/live/exercises")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertEqual(len(body["data"]), 16)
        ids = {item["id"] for item in body["data"]}
        self.assertIn("lateral_raise", ids)
        self.assertIn("wall_sit", ids)
        self.assertIn("chest_fly", ids)
        self.assertIn("bent_over_row", ids)

    def test_front_view_exercises_return_bilateral_angles(self) -> None:
        for ex in (ExerciseType.LATERAL_RAISE, ExerciseType.CHEST_FLY):
            session = LiveWorkoutSession(ex, lang="ar")
            try:
                res = session.process_frame(self.frame.copy())
            finally:
                session.close()
            self.assertTrue(res["person_detected"])
            self.assertEqual(res["required_view"], "front")
            self.assertIn("left_angles", res)
            self.assertIn("right_angles", res)
            if res["body_visible"]:
                self.assertTrue(res["left_angles"] or res["right_angles"])

    def test_wall_sit_is_recognized_as_hold_exercise(self) -> None:
        session = LiveWorkoutSession(ExerciseType.WALL_SIT, lang="en")
        try:
            res = session.process_frame(self.frame.copy())
        finally:
            session.close()
        self.assertIn("hold_seconds", res)
        self.assertIn("is_holding", res)
        self.assertEqual(res["reps"], 0)


class HomeRecommendationTests(unittest.TestCase):
    def test_home_exercises_and_splits_endpoints(self) -> None:
        ex_resp = client.get("/api/v1/rec/home/exercises")
        self.assertEqual(ex_resp.status_code, 200)
        ex_body = ex_resp.json()
        self.assertTrue(ex_body["success"])
        self.assertEqual(len(ex_body["data"]), 16)
        self.assertTrue(all(item["id"] >= 1001 for item in ex_body["data"]))
        self.assertTrue(all(item["cv_exercise_key"] for item in ex_body["data"]))

        split_resp = client.get("/api/v1/rec/home/splits?days_per_week=6")
        self.assertEqual(split_resp.status_code, 200)
        split_body = split_resp.json()
        self.assertTrue(split_body["success"])
        self.assertEqual(len(split_body["data"]), 6)

    def test_recommend_home_6_days_succeeds_and_gym_6_days_rejected(self) -> None:
        base_payload = {
            "user_id": "test-home-user",
            "age": 26,
            "sex": "male",
            "weight_kg": 75,
            "height_cm": 176,
            "fitness_level": "intermediate",
            "goal": "maintenance",
            "meals_per_day": 4,
            "training_days": 6,
            "minimum_budget": 100,
            "maximum_budget": 250,
        }

        gym_resp = client.post(
            "/api/v1/rec/recommend",
            json={**base_payload, "training_location": "gym"},
        )
        self.assertEqual(gym_resp.status_code, 422)

        with patch(
            "app.routers.recommendation.save_generated_plan",
            return_value={"saved": True, "id": "mock-plan-id", "warning": None},
        ) as mock_save:
            home_resp = client.post(
                "/api/v1/rec/recommend",
                json={**base_payload, "training_location": "home"},
            )

        self.assertEqual(home_resp.status_code, 200)
        body = home_resp.json()
        self.assertTrue(body["success"])
        workout = body["data"]["workout"]
        self.assertEqual(workout["training_location"], "home")
        self.assertEqual(workout["training_days"], 6)
        self.assertEqual(len(workout["days"]), 6)
        for day in workout["days"]:
            for ex in day["exercises"]:
                self.assertGreaterEqual(ex["exercise_id"], 1001)
        mock_save.assert_called_once()
        self.assertEqual(mock_save.call_args.kwargs["training_location"], "home")

    def test_home_feedback_and_adaptation_stay_within_home_catalog(self) -> None:
        repo = InMemoryFeedbackRepository()
        gym_loader = ExerciseDataLoader()
        home_loader = HomeExerciseDataLoader()
        learner = UserPreferenceLearner(repo, gym_loader, home_loader)
        adaptive = AdaptiveWorkoutEngine(gym_loader, repo)

        fb = WorkoutFeedbackInput(
            user_id="home-adapt-user",
            exercise_id=1007,  # Push-up
            body_region="upper",
            weight_lifted=0.0,
            reps_done=12,
            sets_done=3,
            rpe=8.0,
            difficulty="optimal",
            pain_discomfort=True,
            liked_exercise=False,
            completed=True,
        )
        fb_res = learner.process_feedback(fb)
        self.assertEqual(fb_res.safety_status, "BLOCKED")
        self.assertEqual(fb_res.adaptive_action, "BLOCK")

        home_engine = HomeWorkoutEngine()
        from app.recommendation.calculators import UserAssessmentEngine
        from app.recommendation.schemas import UserAssessmentInput

        assess = UserAssessmentEngine.calculate_assessment(
            UserAssessmentInput(
                weight_kg=75,
                height_cm=175,
                age=25,
                sex="male",
                fitness_level="beginner",
                goal="maintenance",
                meal_frequency=4,
                training_days=3,
                training_location="home",
            )
        )
        plan = home_engine.generate_workout_plan(
            assessment=assess,
            fitness_level="beginner",
            training_days=3,
            goal="maintenance",
        )
        profile = repo.get_user_profile("home-adapt-user")
        adapted = adaptive.adapt_workout_plan(plan, profile)
        self.assertEqual(adapted.training_location, "home")
        for day in adapted.days:
            for ex in day.exercises:
                self.assertGreaterEqual(ex.exercise_id, 1001)
                self.assertNotEqual(ex.exercise_id, 1007)


class ChatbotHomeRagTests(unittest.TestCase):
    def test_home_rag_isolation(self) -> None:
        self.assertTrue(knowledge_base.is_home_query("عايز تمارين صدر في البيت"))
        self.assertFalse(knowledge_base.is_home_query("عايز تمارين صدر في الجيم"))
        matches = knowledge_base.search_home_exercises("صدر", limit=5)
        self.assertTrue(matches)
        self.assertTrue(all(int(m["id"]) >= 1001 for m in matches))
        splits_6 = knowledge_base.get_home_splits(days_per_week=6)
        self.assertEqual(len(splits_6), 6)


class V2SqlMigrationTests(unittest.TestCase):
    def test_v2_migration_is_idempotent_and_secure(self) -> None:
        sql = (ROOT / "supabase_v2_rec_cv_migration.sql").read_text(encoding="utf-8")
        upper = sql.upper()
        self.assertNotIn("DISABLE ROW LEVEL SECURITY", upper)
        self.assertNotIn("GRANT ALL", upper)
        self.assertNotIn("AUTH.ROLE()", upper)
        self.assertNotIn("SERVICE_ROLE", upper)
        self.assertIn("ADD COLUMN IF NOT EXISTS HOLD_SECONDS", upper)
        self.assertIn("ADD COLUMN IF NOT EXISTS LEFT_ANGLES", upper)
        self.assertIn("ADD COLUMN IF NOT EXISTS RIGHT_ANGLES", upper)
        self.assertIn("ADD COLUMN IF NOT EXISTS MISTAKES", upper)
        self.assertIn("ADD COLUMN IF NOT EXISTS COACH_SUMMARY", upper)
        self.assertIn("ADD COLUMN IF NOT EXISTS TRAINING_LOCATION", upper)
        self.assertIn("(SELECT AUTH.UID())::TEXT = USER_ID", upper)
        self.assertIn("ENABLE ROW LEVEL SECURITY", upper)


class OnboardingLocationDaysTests(unittest.TestCase):
    def test_onboarding_supports_home_and_gym_location_days(self) -> None:
        base_payload = {
            "user_id": "11111111-1111-1111-1111-111111111111",
            "full_name": "Onboarding Tester",
            "age": 27,
            "gender": "male",
            "weight_kg": 78,
            "height_cm": 178,
            "activity_level": "active",
            "fitness_goal": "build muscle",
        }

        app.dependency_overrides[get_current_user] = lambda: AuthUser(
            id=base_payload["user_id"])
        try:
            self._onboarding_location_days(base_payload)
        finally:
            app.dependency_overrides.pop(get_current_user, None)

    def _onboarding_location_days(self, base_payload) -> None:
        # 1. Gym with 6 days is rejected
        bad = client.post(
            "/api/v1/auth/onboarding",
            json={**base_payload, "training_location": "gym", "training_days": 6},
        )
        self.assertEqual(bad.status_code, 422)

        # 2. Home with 6 days succeeds and passes fields to save_profile
        with patch("app.routers.auth.is_supabase_configured", return_value=True), patch(
            "app.routers.auth.save_profile",
            return_value={"saved": True, "id": base_payload["user_id"], "warning": None},
        ) as mock_save:
            ok_home = client.post(
                "/api/v1/auth/onboarding",
                json={**base_payload, "training_location": "home", "training_days": 6},
            )
        self.assertEqual(ok_home.status_code, 200)
        body = ok_home.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["data"]["training_location"], "home")
        self.assertEqual(body["data"]["training_days"], 6)
        self.assertEqual(mock_save.call_args.kwargs["training_location"], "home")
        self.assertEqual(mock_save.call_args.kwargs["training_days"], 6)

        # 3. Omitting both keeps backwards-compatible defaults ("gym", 4)
        with patch("app.routers.auth.is_supabase_configured", return_value=True), patch(
            "app.routers.auth.save_profile",
            return_value={"saved": True, "id": base_payload["user_id"], "warning": None},
        ) as mock_default:
            ok_def = client.post("/api/v1/auth/onboarding", json=base_payload)
        self.assertEqual(ok_def.status_code, 200)
        self.assertEqual(mock_default.call_args.kwargs["training_location"], "gym")
        self.assertEqual(mock_default.call_args.kwargs["training_days"], 4)


if __name__ == "__main__":
    unittest.main()
