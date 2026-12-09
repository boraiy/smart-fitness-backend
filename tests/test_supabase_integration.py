from __future__ import annotations

import unittest
import uuid

from fastapi.testclient import TestClient

from app.core.database import get_supabase_client, is_supabase_configured
from app.main import app
from app.services.persistence import (
    save_ai_interaction,
    save_generated_plan,
    save_nutrition_plan,
    save_pose_analysis,
    save_profile,
    save_workout,
    save_workout_log,
)
from tests.helpers import real_pose

client = TestClient(app)


@unittest.skipUnless(
    is_supabase_configured(), "Supabase is not configured in the environment"
)
class SupabaseLiveIntegrationTests(unittest.TestCase):
    """Live round-trip tests.  Every created row is deleted in tearDown."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.client = get_supabase_client()
        cls.frame, _, cls.landmarks, cls.connections = real_pose()

    def setUp(self) -> None:
        self.created: list[tuple[str, object]] = []
        self.tag = uuid.uuid4().hex[:10]

    def tearDown(self) -> None:
        for table, row_id in reversed(self.created):
            try:
                self.client.table(table).delete().eq("id", row_id).execute()
            except Exception as error:  # pragma: no cover - cleanup diagnostics
                print(f"Cleanup failed for {table}/{row_id}: {error}")

    def remember(self, table: str, row_id: object) -> None:
        if row_id is not None:
            self.created.append((table, row_id))

    def _delete_auth_user(self, user_id: str) -> None:
        try:
            self.client.auth.admin.delete_user(str(user_id))
        except Exception as error:  # pragma: no cover - cleanup diagnostics
            print(f"Cleanup failed for auth user/{user_id}: {error}")

    def test_tables_are_reachable(self) -> None:
        for table in (
            "workouts",
            "workout_logs",
            "pose_analysis",
            "generated_plans",
            "nutrition_plans",
            "ai_interactions",
            "profiles",
        ):
            response = self.client.table(table).select("*").limit(1).execute()
            self.assertIsInstance(response.data, list)

    def _has_extended_pose_columns(self) -> bool:
        try:
            self.client.table("pose_analysis").select(
                "session_id,source,landmarks,connections,angles,evaluations,"
                "orientation,active_side,reps,form_score,duration_seconds"
            ).limit(1).execute()
            return True
        except Exception:
            return False

    def test_pose_summary_and_workout_round_trip(self) -> None:
        pose_result = save_pose_analysis(
            exercise_name="bicep_curl",
            score=84,
            feedback=f"Integration test {self.tag}",
            landmarks=self.landmarks,
            connections=self.connections,
            angles={"elbow": 155.0},
            orientation="side",
            active_side="left",
            reps=5,
            duration_seconds=30,
            source="integration_test",
            source_filename="tests/fixtures/pose.jpg",
        )
        self.assertTrue(pose_result["saved"], pose_result.get("warning"))
        self.assertIsNotNone(pose_result["id"])
        self.remember("pose_analysis", pose_result["id"])

        pose_rows = (
            self.client.table("pose_analysis")
            .select("*")
            .eq("id", pose_result["id"])
            .execute()
            .data
            or []
        )
        self.assertEqual(len(pose_rows), 1)
        self.assertEqual(pose_rows[0]["exercise_name"], "bicep_curl")
        self.assertEqual(pose_rows[0]["score"], 84)
        self.assertEqual(pose_rows[0]["feedback"], f"Integration test {self.tag}")

        if self._has_extended_pose_columns():
            self.assertIsNone(pose_result.get("warning"))
            self.assertEqual(pose_rows[0]["landmarks"], self.landmarks)
            self.assertEqual(pose_rows[0]["connections"], self.connections)
            self.assertEqual(pose_rows[0]["reps"], 5)
            self.assertEqual(pose_rows[0]["source"], "integration_test")
        else:
            self.assertIn("extended columns are missing", pose_result["warning"])

        api_pose = client.get(
            f"/api/v1/workouts/pose-analysis/{pose_result['id']}"
        )
        self.assertEqual(api_pose.status_code, 200)
        self.assertTrue(api_pose.json()["success"])
        self.assertEqual(api_pose.json()["data"]["id"], pose_result["id"])

        workout_result = save_workout(
            name=f"Integration Test {self.tag}",
            description="Automated round-trip test",
            duration_minutes=12,
        )
        self.assertTrue(workout_result["saved"], workout_result.get("warning"))
        self.remember("workouts", workout_result["id"])
        workout_rows = (
            self.client.table("workouts")
            .select("*")
            .eq("id", workout_result["id"])
            .execute()
            .data
            or []
        )
        self.assertEqual(len(workout_rows), 1)
        self.assertEqual(workout_rows[0]["name"], f"Integration Test {self.tag}")

        api_workout = client.get(f"/api/v1/workouts/{workout_result['id']}")
        self.assertEqual(api_workout.status_code, 200)
        self.assertTrue(api_workout.json()["success"])
        self.assertEqual(api_workout.json()["data"]["id"], workout_result["id"])

        log_result = save_workout_log(
            sets_done=3,
            reps_done=15,
            notes=f"Integration test {self.tag}",
            exercise_name="bicep_curl",
        )
        self.assertTrue(log_result["saved"], log_result.get("warning"))
        self.remember("workout_logs", log_result["id"])
        log_rows = (
            self.client.table("workout_logs")
            .select("*")
            .eq("id", log_result["id"])
            .execute()
            .data
            or []
        )
        self.assertEqual(len(log_rows), 1)
        self.assertEqual(log_rows[0]["reps_done"], 15)

    def test_real_frame_live_session_round_trip(self) -> None:
        """The exact live pipeline: image -> MediaPipe -> payload -> Supabase -> API."""
        from app.routers.live_cv import LiveWorkoutSession
        from app.services.cv_engine import ExerciseType, FormEvaluation

        session = LiveWorkoutSession(ExerciseType.BICEP_CURL)
        try:
            processed = session.process_frame(self.frame.copy())
            session.rep_state.rep_count = 4
            session.evals = [
                FormEvaluation(
                    dtw_distance=2.0,
                    form_score=88.0,
                    is_correct=True,
                    threshold=25.0,
                    feedback=f"Integration live {self.tag}",
                )
            ]
            persisted = session.persist()
        finally:
            session.close()

        self.assertTrue(processed["person_detected"])
        self.assertTrue(processed["body_visible"])
        self.assertEqual(processed["landmark_count"], 33)
        self.assertEqual(len(processed["connections"]), len(self.connections))
        self.assertTrue(persisted["saved"])

        pose = persisted["pose_analysis"]
        self.assertTrue(pose["saved"], pose.get("warning"))
        self.remember("pose_analysis", pose["id"])
        pose_row = client.get(
            f"/api/v1/workouts/pose-analysis/{pose['id']}"
        ).json()["data"]
        self.assertEqual(pose_row["exercise_name"], "bicep_curl")
        self.assertEqual(pose_row["score"], 88)
        if self._has_extended_pose_columns():
            self.assertIsNone(pose.get("warning"))
            self.assertEqual(len(pose_row["landmarks"]), 33)
        else:
            self.assertIn("extended columns are missing", pose["warning"])

        workout = persisted["workout"]
        self.assertTrue(workout["saved"], workout.get("warning"))
        self.remember("workouts", workout["id"])
        workout_row = client.get(f"/api/v1/workouts/{workout['id']}").json()["data"]
        self.assertIn("Live CV", workout_row["name"])

        log = persisted["workout_log"]
        self.assertTrue(log["saved"], log.get("warning"))
        self.remember("workout_logs", log["id"])
        log_rows = (
            self.client.table("workout_logs")
            .select("*")
            .eq("id", log["id"])
            .execute()
            .data
            or []
        )
        self.assertEqual(len(log_rows), 1)
        self.assertEqual(log_rows[0]["reps_done"], 4)

    def test_nutrition_and_generated_plan_round_trip(self) -> None:
        nutrition_result = save_nutrition_plan(
            daily_calories=2400,
            protein_target=170,
            carbs_target=250,
            fat_target=70,
        )
        self.assertTrue(nutrition_result["saved"], nutrition_result.get("warning"))
        self.remember("nutrition_plans", nutrition_result["id"])

        plan_result = save_generated_plan(
            plan_type="integration_test",
            model_used="test",
            response_json={
                "tag": self.tag,
                "nutrition_plan": {"daily_calories": 2400},
                "workout_plan": {"focus": "full body"},
            },
            version=1,
        )
        self.assertTrue(plan_result["saved"], plan_result.get("warning"))
        self.remember("generated_plans", plan_result["id"])

        plan_rows = (
            self.client.table("generated_plans")
            .select("*")
            .eq("id", plan_result["id"])
            .execute()
            .data
            or []
        )
        self.assertEqual(len(plan_rows), 1)
        self.assertEqual(plan_rows[0]["version"], 1)
        self.assertIs(type(plan_rows[0]["version"]), int)
        self.assertIsInstance(plan_rows[0]["response_json"], dict)
        self.assertEqual(plan_rows[0]["response_json"]["tag"], self.tag)

    def test_ai_interaction_round_trip(self) -> None:
        result = save_ai_interaction(
            question=f"Integration question {self.tag}",
            response="Integration answer",
        )
        self.assertTrue(result["saved"], result.get("warning"))
        self.remember("ai_interactions", result["id"])
        rows = (
            self.client.table("ai_interactions")
            .select("*")
            .eq("id", result["id"])
            .execute()
            .data
            or []
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["question"], f"Integration question {self.tag}")

    def test_profile_round_trip(self) -> None:
        # profiles.id is a UUID that references auth.users(id) in Supabase, so the
        # parent auth user must exist before a profile row can be written.
        try:
            auth_user = self.client.auth.admin.create_user(
                {
                    "email": f"integration-{self.tag}@example.com",
                    "password": f"Audit!{self.tag}9",
                    "email_confirm": True,
                }
            )
        except Exception as error:
            self.skipTest(f"Supabase admin API cannot create a test auth user: {error}")
        auth_user_id = auth_user.user.id
        self.addCleanup(self._delete_auth_user, auth_user_id)
        profile_id = str(auth_user_id)
        result = save_profile(
            profile_id=profile_id,
            full_name=f"Integration {self.tag}",
            age=30,
            weight_kg=80,
            height_cm=180,
            activity_level="active",
            goal="build muscle",
            bmr=1800,
            bmi=24.69,
            daily_calories=2500,
        )
        self.assertTrue(result["saved"], result.get("warning"))
        self.remember("profiles", result["id"])
        rows = (
            self.client.table("profiles")
            .select("*")
            .eq("id", profile_id)
            .execute()
            .data
            or []
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["full_name"], f"Integration {self.tag}")

    def test_extended_pose_landmark_round_trip(self) -> None:
        if not self._has_extended_pose_columns():
            self.skipTest(
                "Run supabase_schema.sql to add the landmark columns; "
                "summary persistence already passed."
            )

        result = save_pose_analysis(
            exercise_name="squat",
            score=91,
            feedback=f"Extended integration {self.tag}",
            landmarks=self.landmarks,
            connections=self.connections,
            angles={"knee": 120.0, "hip": 110.0},
            evaluations=[{"form_score": 91, "is_correct": True}],
            orientation="side",
            active_side="right",
            reps=2,
            duration_seconds=20,
            source="integration_test",
            session_id=str(uuid.uuid4()),
        )
        self.assertTrue(result["saved"], result.get("warning"))
        self.assertIsNone(result.get("warning"))
        self.remember("pose_analysis", result["id"])
        row = (
            self.client.table("pose_analysis")
            .select("*")
            .eq("id", result["id"])
            .execute()
            .data[0]
        )
        self.assertEqual(len(row["landmarks"]), 33)
        self.assertEqual(len(row["connections"]), len(self.connections))
        self.assertIn("x_px", row["landmarks"][11])
        self.assertEqual(row["reps"], 2)
        self.assertEqual(row["orientation"], "side")


if __name__ == "__main__":
    unittest.main()
