"""Security, ownership, exercise-video and deployment-contract tests."""
from __future__ import annotations

import base64
import csv
import json
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import jwt
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.services.exercise_videos import CORE_VIDEO_IDS, resolve_exercise_video_url
from tests.helpers import blank_jpeg

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]
SECRET = "test-only-secret-not-a-real-credential"
USER_ID = str(uuid.uuid4())
OTHER_ID = str(uuid.uuid4())


def _settings() -> Settings:
    return Settings(SUPABASE_JWT_SECRET=SECRET, SUPABASE_JWT_ISSUER="",
                    ALLOW_ANONYMOUS_DEMO=True, ENABLE_ML_TRAINING=False)


def _token(user_id: str = USER_ID) -> str:
    return jwt.encode(
        {"sub": user_id, "aud": "authenticated", "exp": int(time.time()) + 3600,
         "email": "athlete@example.com"},
        SECRET, algorithm="HS256")


def _auth(user_id: str = USER_ID) -> dict:
    return {"Authorization": f"Bearer {_token(user_id)}"}


class SecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch("app.core.security.get_settings", return_value=_settings())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_public_endpoints_stay_public(self) -> None:
        self.assertEqual(client.get("/health").status_code, 200)
        self.assertEqual(client.get("/ready").status_code, 200)
        exercises = client.get("/api/v1/live/exercises")
        self.assertEqual(exercises.status_code, 200)
        data = exercises.json()["data"]
        self.assertEqual(len(data), 16)
        self.assertTrue(all(item["video_url"] for item in data))
        self.assertTrue(all(item["vision_scope"] == "home_only" for item in data))
        info = client.get("/api/v1/live/info").json()
        self.assertNotIn("localhost", info["websocket_url"])
        self.assertIn("/api/v1/live/ws/track/", info["websocket_url"])
        self.assertEqual(len(info["video_urls"]), 16)

    def test_personal_endpoints_fail_closed_without_token(self) -> None:
        for path in (
            "/api/v1/auth/profile/me",
            f"/api/v1/auth/profile/{USER_ID}",
            "/api/v1/rec/plans/user/all",
            f"/api/v1/rec/plans/user/{USER_ID}",
            f"/api/v1/rec/feedback/user/{USER_ID}",
            f"/api/v1/rec/preferences/user/{USER_ID}",
            "/api/v1/ai/history",
            "/api/v1/workouts",
            "/api/v1/workouts/logs",
            "/api/v1/workouts/pose-analysis/latest",
        ):
            self.assertEqual(client.get(path).status_code, 401, path)
        self.assertEqual(client.post("/api/v1/rec/ml/train").status_code, 401)

    def test_invalid_token_rejected(self) -> None:
        response = client.get("/api/v1/auth/profile/me",
                              headers={"Authorization": "Bearer not-a-token"})
        self.assertEqual(response.status_code, 401)

    def test_cross_user_access_forbidden(self) -> None:
        for path in (
            f"/api/v1/auth/profile/{OTHER_ID}",
            "/api/v1/rec/plans/user/all",
            f"/api/v1/rec/plans/user/{OTHER_ID}",
            f"/api/v1/rec/feedback/user/{OTHER_ID}",
            f"/api/v1/rec/preferences/user/{OTHER_ID}",
        ):
            self.assertEqual(client.get(path, headers=_auth()).status_code, 403, path)

    def test_own_plans_filtered_in_database(self) -> None:
        query = MagicMock()
        query.select.return_value = query
        query.eq.return_value = query
        query.order.return_value = query
        query.limit.return_value = query
        query.execute.return_value = MagicMock(data=[{"id": "p1", "user_id": USER_ID}])
        fake_client = MagicMock()
        fake_client.table.return_value = query
        with patch("app.core.database.is_supabase_configured", return_value=True), \
                patch("app.core.database.get_supabase_client", return_value=fake_client):
            response = client.get(f"/api/v1/rec/plans/user/{USER_ID}", headers=_auth())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["data"]), 1)
        query.eq.assert_called_once_with("user_id", USER_ID)

    def test_onboarding_and_profile_update_home_gym(self) -> None:
        payload = {
            "user_id": USER_ID, "full_name": "Athlete", "age": 27, "gender": "male",
            "weight_kg": 78, "height_cm": 178, "activity_level": "active",
            "fitness_goal": "build muscle", "training_location": "home",
            "training_days": 6,
        }
        with patch("app.routers.auth.is_supabase_configured", return_value=True), \
                patch("app.routers.auth.save_profile",
                      return_value={"saved": True, "id": USER_ID, "warning": None}) as save:
            response = client.post("/api/v1/auth/onboarding", json=payload, headers=_auth())
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["data"]["onboarding_complete"])
        self.assertEqual(body["data"]["training_location"], "home")
        self.assertEqual(save.call_args.kwargs["profile_id"], USER_ID)

        # Onboarding as somebody else is forbidden.
        response = client.post("/api/v1/auth/onboarding",
                               json={**payload, "user_id": OTHER_ID}, headers=_auth())
        self.assertEqual(response.status_code, 403)

        with patch("app.routers.auth.is_supabase_configured", return_value=True), \
                patch("app.routers.auth.update_profile_fields",
                      return_value={"saved": True, "id": USER_ID,
                                    "row": {"id": USER_ID, "training_location": "gym",
                                            "training_days": 4,
                                            "onboarding_completed": True},
                                    "warning": None}) as update:
            response = client.put("/api/v1/auth/profile/me",
                                  json={"training_location": "gym", "training_days": 4},
                                  headers=_auth())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["training_location"], "gym")
        self.assertEqual(update.call_args.args[0], USER_ID)

    def test_ml_train_disabled_even_when_signed_in(self) -> None:
        with patch("app.routers.recommendation.get_settings", return_value=_settings()):
            response = client.post("/api/v1/rec/ml/train", headers=_auth())
        self.assertEqual(response.status_code, 403)

    def test_guest_claimed_user_id_is_ignored(self) -> None:
        with patch("app.routers.nutrition.save_nutrition_plan",
                   return_value={"saved": True, "id": 1, "warning": None}) as save_n, \
                patch("app.routers.nutrition.save_generated_plan",
                      return_value={"saved": True, "id": "x", "warning": None}) as save_g:
            response = client.post("/api/v1/nutrition/generate-plan", json={
                "weight_kg": 80, "height_cm": 180, "age": 30, "gender": "male",
                "activity_level": "active", "user_id": OTHER_ID,
            })
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(save_n.call_args.kwargs["user_id"])
        self.assertIsNone(save_g.call_args.kwargs["user_id"])


class ExerciseVideoTests(unittest.TestCase):
    def test_sixteen_verified_videos_consistent_everywhere(self) -> None:
        self.assertEqual(len(CORE_VIDEO_IDS), 16)
        sql_v3 = (ROOT / "supabase_v3_security_profile_migration.sql").read_text(encoding="utf-8")
        with (ROOT / "exercice_data/home_exercises_database.csv").open(
                encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 16)
        csv_urls = {row["video_url"] for row in rows}
        for key, video_id in CORE_VIDEO_IDS.items():
            url = f"https://www.youtube.com/watch?v={video_id}"
            self.assertIn(url, sql_v3, key)
            self.assertIn(url, csv_urls, key)
            self.assertEqual(resolve_exercise_video_url(cv_key=key), url)

    def test_unknown_exercise_has_no_misleading_fallback(self) -> None:
        self.assertIsNone(resolve_exercise_video_url("Underwater Basket Weaving"))
        self.assertIsNone(resolve_exercise_video_url(cv_key="not_an_exercise"))


class WebSocketSyntheticTests(unittest.TestCase):
    def test_blank_frame_and_ping(self) -> None:
        encoded = base64.b64encode(blank_jpeg()).decode("ascii")
        with client.websocket_connect("/api/v1/live/ws/track/squat?lang=en") as ws:
            ws.send_text(json.dumps({"type": "ping"}))
            self.assertEqual(ws.receive_json(), {"type": "pong"})
            ws.send_text(json.dumps({"frame": encoded}))
            data = ws.receive_json()
        self.assertFalse(data["person_detected"])
        self.assertEqual(data["exercise"], "squat")
        self.assertLessEqual(data["frame_width"], 640)


class DeploymentContractTests(unittest.TestCase):
    def test_deploy_files_exist_and_server_requirements_are_linux_safe(self) -> None:
        for name in ("Dockerfile", "Procfile", "render.yaml", "railway.toml",
                     ".env.example", "README.md", "requirements-server.txt",
                     "supabase_v3_security_profile_migration.sql"):
            self.assertTrue((ROOT / name).is_file(), name)
        server_reqs = "\n".join(
            line for line in (ROOT / "requirements-server.txt")
            .read_text(encoding="utf-8").lower().splitlines()
            if not line.strip().startswith("#"))
        for desktop_only in ("pyttsx3", "sounddevice", "soundfile", "opencv-python\n"):
            self.assertNotIn(desktop_only, server_reqs)
        self.assertIn("opencv-python-headless", server_reqs)
        self.assertIn("scikit-learn==1.9.1", server_reqs)


if __name__ == "__main__":
    unittest.main()


class WorkoutReportTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch("app.core.security.get_settings", return_value=_settings())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_home_and_gym_reports_persist_with_next_session(self) -> None:
        saved = {"saved": True, "id": "x", "warning": None}
        with patch("app.routers.recommendation.save_workout", return_value=saved), \
                patch("app.routers.recommendation.save_workout_log", return_value=saved), \
                patch("app.routers.recommendation.save_generated_plan", return_value=saved) as plan:
            home = client.post("/api/v1/rec/workout-report", headers=_auth(), json={
                "user_id": USER_ID, "training_location": "home",
                "exercise_name": "squat", "sets_done": 3, "reps_done": 12,
                "form_score": 88, "mistakes": {"squat_depth": 2}, "rpe": 6})
            gym = client.post("/api/v1/rec/workout-report", headers=_auth(), json={
                "user_id": USER_ID, "training_location": "gym",
                "exercise_name": "bench press", "sets_done": 4, "reps_done": 8,
                "completed": True, "rpe": 9.5, "pain_discomfort": True})
        self.assertEqual(home.status_code, 200)
        self.assertTrue(home.json()["success"])
        self.assertEqual(home.json()["data"]["next_session"]["action"], "INCREASE_REPS")
        self.assertEqual(gym.json()["data"]["next_session"]["action"], "DELOAD")
        self.assertEqual(plan.call_args.kwargs["user_id"], USER_ID)

    def test_workout_history_requires_auth(self) -> None:
        self.assertEqual(client.get("/api/v1/rec/workout-history").status_code, 401)
