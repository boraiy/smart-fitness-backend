from __future__ import annotations

import uuid
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.security import AuthUser, get_current_user
from app.main import app

client = TestClient(app)


class HealthAndDocsTests(unittest.TestCase):
    def test_health(self) -> None:
        response = client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertEqual(response.json()["service"], "smart-fitness-backend")

    def test_all_application_routes_are_registered(self) -> None:
        paths = set(client.get("/openapi.json").json()["paths"])
        expected = {
            "/api/v1/auth/signup",
            "/api/v1/auth/onboarding",
            "/api/v1/auth/profile/{profile_id}",
            "/api/v1/workouts/analyze-video",
            "/api/v1/workouts/log",
            "/api/v1/workouts",
            "/api/v1/workouts/logs",
            "/api/v1/workouts/pose-analysis",
            "/api/v1/workouts/pose-analysis/latest",
            "/api/v1/workouts/pose-analysis/{analysis_id}",
            "/api/v1/workouts/{workout_id}",
            "/api/v1/live/info",
            "/api/v1/live/analyze-frame",
            "/api/v1/nutrition/generate-plan",
            "/api/v1/ai/chat",
            "/api/v1/ai/history",
        }
        self.assertTrue(expected.issubset(paths), expected - paths)


class NutritionEndpointTests(unittest.TestCase):
    payload = {
        "weight_kg": 80,
        "height_cm": 180,
        "age": 30,
        "gender": "male",
        "activity_level": "active",
    }

    def test_plan_returns_persistence_ids(self) -> None:
        nutrition_result = {
            "saved": True,
            "table": "nutrition_plans",
            "id": 7,
            "warning": None,
        }
        generated_result = {
            "saved": True,
            "table": "generated_plans",
            "id": "0f0e5e2d-5a5d-4b0b-a2d5-0de2b0d39a0d",
            "warning": None,
        }
        with (
            patch(
                "app.routers.nutrition.save_nutrition_plan",
                return_value=nutrition_result,
            ) as save_nutrition,
            patch(
                "app.routers.nutrition.save_generated_plan",
                return_value=generated_result,
            ) as save_generated,
        ):
            response = client.post("/api/v1/nutrition/generate-plan", json=self.payload)

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertIsNone(payload["error"])
        self.assertIn("saved to Supabase", payload["message"])
        persistence = payload["data"]["persistence"]
        self.assertTrue(persistence["saved"])
        self.assertEqual(persistence["nutrition_plan"]["id"], 7)
        self.assertEqual(
            persistence["generated_plan"]["id"],
            generated_result["id"],
        )

        save_nutrition.assert_called_once()
        save_generated.assert_called_once()
        generated_kwargs = save_generated.call_args.kwargs
        self.assertIs(type(generated_kwargs["version"]), int)
        self.assertIsInstance(generated_kwargs["response_json"], dict)

    def test_partial_persistence_is_reported_honestly(self) -> None:
        with (
            patch(
                "app.routers.nutrition.save_nutrition_plan",
                return_value={
                    "saved": False,
                    "id": None,
                    "warning": "nutrition_plans unavailable",
                },
            ),
            patch(
                "app.routers.nutrition.save_generated_plan",
                return_value={"saved": True, "id": "plan-id", "warning": None},
            ),
        ):
            response = client.post("/api/v1/nutrition/generate-plan", json=self.payload)

        body = response.json()
        self.assertTrue(body["success"])
        self.assertIn("only part", body["message"])
        self.assertIn("nutrition_plans unavailable", body["error"])
        self.assertFalse(body["data"]["persistence"]["saved"])

    def test_invalid_physical_data_is_rejected(self) -> None:
        response = client.post(
            "/api/v1/nutrition/generate-plan",
            json={**self.payload, "age": 0},
        )
        self.assertEqual(response.status_code, 422)


class WorkoutEndpointTests(unittest.TestCase):
    def test_manual_log_returns_database_ids(self) -> None:
        with (
            patch(
                "app.routers.workouts.save_workout_log",
                return_value={"saved": True, "id": 21, "warning": None},
            ) as save_log,
            patch(
                "app.routers.workouts.save_workout",
                return_value={"saved": True, "id": "workout-id", "warning": None},
            ) as save_workout,
        ):
            response = client.post(
                "/api/v1/workouts/log",
                json={
                    "workout_id": "BICEP_CURL",
                    "completed_sets": 3,
                    "completed_reps": 12,
                    "notes": "Felt strong",
                },
            )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["data"]["log_id"], 21)
        self.assertEqual(body["data"]["workout_id"], "workout-id")
        self.assertTrue(body["data"]["persistence"]["workout_log"]["saved"])
        save_log.assert_called_once()
        save_workout.assert_called_once()

    def test_manual_log_failure_is_not_reported_as_success(self) -> None:
        with (
            patch(
                "app.routers.workouts.save_workout_log",
                return_value={"saved": False, "warning": "database offline"},
            ),
            patch(
                "app.routers.workouts.save_workout",
                return_value={"saved": True, "id": "workout-id"},
            ),
        ):
            response = client.post(
                "/api/v1/workouts/log",
                json={
                    "workout_id": "SQUAT",
                    "completed_sets": 3,
                    "completed_reps": 10,
                },
            )

        body = response.json()
        self.assertFalse(body["success"])
        self.assertIn("Failed", body["message"])
        self.assertEqual(body["error"], "database offline")

    def test_video_upload_rejects_unsupported_extension(self) -> None:
        response = client.post(
            "/api/v1/workouts/analyze-video",
            files={"video": ("notes.txt", b"not a video", "text/plain")},
            data={"exercise_type": "BICEP_CURL"},
        )
        body = response.json()
        self.assertFalse(body["success"])
        self.assertEqual(body["error"], "unsupported_video_type")

    def test_video_upload_rejects_unknown_exercise_before_writing(self) -> None:
        response = client.post(
            "/api/v1/workouts/analyze-video",
            files={"video": ("sample.mp4", b"fake bytes", "video/mp4")},
            data={"exercise_type": "BENCH_PRESS"},
        )
        body = response.json()
        self.assertFalse(body["success"])
        self.assertEqual(body["error"], "unsupported_exercise")

    def test_workout_log_validation(self) -> None:
        response = client.post(
            "/api/v1/workouts/log",
            json={"workout_id": "SQUAT", "completed_sets": 0, "completed_reps": 1},
        )
        self.assertEqual(response.status_code, 422)


class AssistantEndpointTests(unittest.TestCase):
    def test_chat_returns_interaction_id(self) -> None:
        with patch(
            "app.routers.ai_assistant.save_ai_interaction",
            return_value={"saved": True, "id": 33, "warning": None},
        ):
            response = client.post(
                "/api/v1/ai/chat", json={"query": "How do I improve my squat?"}
            )

        body = response.json()
        self.assertTrue(body["success"])
        self.assertIn("saved to Supabase", body["message"])
        self.assertEqual(body["data"]["interaction_id"], 33)

    def test_chat_reports_storage_failure(self) -> None:
        with patch(
            "app.routers.ai_assistant.save_ai_interaction",
            return_value={"saved": False, "id": None, "warning": "offline"},
        ):
            response = client.post("/api/v1/ai/chat", json={"query": "Hello"})

        body = response.json()
        self.assertIn("could not be saved", body["message"])
        self.assertEqual(body["error"], "offline")

    def test_history_requires_authentication(self) -> None:
        # Personal history fails closed without a token.
        response = client.get("/api/v1/ai/history")
        self.assertIn(response.status_code, (401, 503))


class AuthEndpointTests(unittest.TestCase):
    def tearDown(self) -> None:
        app.dependency_overrides.pop(get_current_user, None)

    def test_onboarding_persists_profile(self) -> None:
        profile_id = str(uuid.uuid4())
        app.dependency_overrides[get_current_user] = lambda: AuthUser(id=profile_id)
        with patch("app.routers.auth.is_supabase_configured", return_value=True), patch(
            "app.routers.auth.save_profile",
            return_value={"saved": True, "id": profile_id, "warning": None},
        ) as save_profile:
            response = client.post(
                "/api/v1/auth/onboarding",
                json={
                    "user_id": profile_id,
                    "full_name": "Test User",
                    "age": 30,
                    "gender": "male",
                    "weight_kg": 80,
                    "height_cm": 180,
                    "activity_level": "active",
                    "fitness_goal": "build muscle",
                    "medical_conditions": ["asthma"],
                    "equipment_available": ["dumbbells"],
                },
            )

        body = response.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["data"]["profile_id"], profile_id)
        self.assertEqual(body["data"]["bmi"], 24.69)
        self.assertTrue(body["data"]["persisted"])
        save_profile.assert_called_once()
        kwargs = save_profile.call_args.kwargs
        self.assertEqual(kwargs["health_issues"], "asthma")
        self.assertEqual(kwargs["goal"], "build muscle")

    def test_onboarding_failure_is_reported(self) -> None:
        app.dependency_overrides[get_current_user] = lambda: AuthUser(
            id="22222222-2222-2222-2222-222222222222")
        with patch("app.routers.auth.is_supabase_configured", return_value=True), patch(
            "app.routers.auth.save_profile",
            return_value={"saved": False, "id": None, "warning": "db down"},
        ):
            response = client.post(
                "/api/v1/auth/onboarding",
                json={
                    "full_name": "Test User",
                    "age": 30,
                    "gender": "female",
                    "weight_kg": 60,
                    "height_cm": 165,
                    "activity_level": "sedentary",
                    "fitness_goal": "lose weight",
                },
            )

        body = response.json()
        self.assertFalse(body["success"])
        self.assertEqual(body["error"], "persistence_failed")

    def test_signup_without_credentials_is_not_faked(self) -> None:
        response = client.post("/api/v1/auth/signup")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertFalse(body["success"])
        self.assertEqual(body["error"], "missing_credentials")


if __name__ == "__main__":
    unittest.main()
