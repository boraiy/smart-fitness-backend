from __future__ import annotations

import unittest
import uuid
from unittest.mock import MagicMock, patch

from app.services import persistence
from app.services.persistence import (
    _is_missing_column,
    save_ai_interaction,
    save_generated_plan,
    save_nutrition_plan,
    save_pose_analysis,
    save_profile,
    save_workout,
    save_workout_log,
)
from tests.helpers import real_pose


class PosePersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        _, _, cls.landmarks, cls.connections = real_pose()

    def test_extended_payload_contains_real_landmarks_and_coordinates(self) -> None:
        with patch.object(
            persistence,
            "_insert",
            return_value={"saved": True, "table": "pose_analysis", "id": 1},
        ) as insert:
            result = save_pose_analysis(
                exercise_name="bicep_curl",
                score=87.6,
                feedback="Good form.",
                landmarks=self.landmarks,
                connections=self.connections,
                angles={"elbow": 160.2},
                evaluations=[{"form_score": 87.6, "is_correct": True}],
                orientation="side",
                active_side="left",
                reps=4,
                duration_seconds=30,
                source="live_camera",
                session_id=str(uuid.uuid4()),
            )

        self.assertTrue(result["saved"])
        table, payload = insert.call_args.args
        self.assertEqual(table, "pose_analysis")
        self.assertEqual(payload["landmarks"], self.landmarks)
        self.assertEqual(payload["connections"], self.connections)
        self.assertEqual(len(payload["landmarks"]), 33)
        self.assertIn("x_px", payload["landmarks"][11])
        self.assertEqual(payload["reps"], 4)
        self.assertEqual(payload["score"], 88)
        self.assertEqual(payload["orientation"], "side")

    def test_missing_extended_columns_fall_back_to_summary(self) -> None:
        inserts = [
            Exception("column pose_analysis.landmarks does not exist"),
            {"saved": True, "table": "pose_analysis", "id": 2, "row": {}},
        ]
        with patch.object(persistence, "_insert", side_effect=inserts) as insert:
            result = save_pose_analysis(
                exercise_name="squat",
                score=75,
                feedback="Depth needs work.",
                landmarks=self.landmarks,
                connections=self.connections,
            )

        self.assertTrue(result["saved"])
        self.assertIn("extended columns are missing", result["warning"])
        self.assertEqual(insert.call_count, 2)
        first_payload = insert.call_args_list[0].args[1]
        second_payload = insert.call_args_list[1].args[1]
        self.assertIn("landmarks", first_payload)
        self.assertNotIn("landmarks", second_payload)
        self.assertNotIn("connections", second_payload)
        self.assertEqual(second_payload["score"], 75)

    def test_non_schema_error_is_not_silently_downgraded(self) -> None:
        with patch.object(
            persistence, "_insert", side_effect=RuntimeError("network unavailable")
        ) as insert:
            result = save_pose_analysis(
                exercise_name="squat",
                score=90,
                feedback="Good.",
                landmarks=self.landmarks,
                connections=self.connections,
            )

        self.assertFalse(result["saved"])
        self.assertIn("network unavailable", result["warning"])
        self.assertEqual(insert.call_count, 1)

    def test_missing_column_detection_handles_postgrest_errors(self) -> None:
        self.assertTrue(
            _is_missing_column(Exception("column pose_analysis.landmarks does not exist"))
        )
        self.assertTrue(
            _is_missing_column(
                Exception("PGRST204 could not find the 'landmarks' column in schema cache")
            )
        )
        self.assertFalse(_is_missing_column(Exception("permission denied for table")))


class OtherPersistenceTests(unittest.TestCase):
    def test_generated_plan_uses_integer_version_and_json_object(self) -> None:
        with patch.object(
            persistence, "_insert", return_value={"saved": True, "id": "plan-id"}
        ) as insert:
            result = save_generated_plan(
                plan_type="nutrition_and_workout",
                model_used="Mifflin-St Jeor AI Engine",
                response_json={"bmr": 1700, "tdee": 2200},
                version=1,
            )

        self.assertTrue(result["saved"])
        _, payload = insert.call_args.args
        self.assertIs(type(payload["version"]), int)
        self.assertEqual(payload["version"], 1)
        self.assertIsInstance(payload["response_json"], dict)

    def test_workout_payload(self) -> None:
        profile_id = str(uuid.uuid4())
        with patch.object(
            persistence, "_insert", return_value={"saved": True, "id": profile_id}
        ) as insert:
            save_workout(
                name="Squat Session",
                description="3 sets",
                duration_minutes=20,
                workout_date="2026-10-26",
                user_id=profile_id,
            )

        _, payload = insert.call_args.args
        self.assertEqual(payload["user_id"], profile_id)
        self.assertEqual(payload["date"], "2026-10-26")
        self.assertEqual(payload["duration_minutes"], 20)

    def test_workout_log_resolves_exercise_id(self) -> None:
        with (
            patch.object(persistence, "_lookup_exercise_id", return_value=7) as lookup,
            patch.object(
                persistence, "_insert", return_value={"saved": True, "id": 9}
            ) as insert,
        ):
            result = save_workout_log(
                sets_done=3,
                reps_done=12,
                notes="Good set",
                exercise_name="bicep_curl",
                log_date="2026-10-26",
                user_id=4,
            )

        self.assertTrue(result["saved"])
        lookup.assert_called_once_with("bicep_curl")
        _, payload = insert.call_args.args
        self.assertEqual(payload["exercise_id"], 7)
        self.assertEqual(payload["user_id"], 4)
        self.assertEqual(payload["sets_done"], 3)

    def test_nutrition_and_ai_payloads(self) -> None:
        with patch.object(
            persistence, "_insert", return_value={"saved": True, "id": 10}
        ) as insert:
            save_nutrition_plan(
                daily_calories=2200,
                protein_target=160,
                carbs_target=220,
                fat_target=70,
            )
            nutrition_payload = insert.call_args.args[1]

        self.assertEqual(nutrition_payload["daily_calories"], 2200)
        self.assertEqual(nutrition_payload["protein_target"], 160)

        with patch.object(
            persistence, "_insert", return_value={"saved": True, "id": 11}
        ) as insert:
            save_ai_interaction(question="How?", response="Like this.")
            ai_payload = insert.call_args.args[1]

        self.assertEqual(ai_payload["type"], "fitness_coaching")
        self.assertEqual(ai_payload["question"], "How?")

    def test_profile_upsert_uses_the_authenticated_uuid(self) -> None:
        profile_id = str(uuid.uuid4())
        fake_client = MagicMock()
        fake_client.table.return_value.upsert.return_value.execute.return_value.data = [
            {"id": profile_id}
        ]

        with patch.object(persistence, "get_supabase_client", return_value=fake_client):
            result = save_profile(
                profile_id=profile_id,
                full_name="Test User",
                age=30,
                weight_kg=80,
                height_cm=180,
                activity_level="active",
                goal="build muscle",
                bmr=1800,
                bmi=24.7,
                daily_calories=2500,
            )

        self.assertTrue(result["saved"])
        payload = fake_client.table.return_value.upsert.call_args.args[0]
        self.assertEqual(payload["id"], profile_id)
        self.assertEqual(payload["full_name"], "Test User")
        self.assertEqual(payload["bmr"], 1800.0)

    def test_profile_without_auth_user_is_rejected_before_writing(self) -> None:
        fake_client = MagicMock()

        with patch.object(persistence, "get_supabase_client", return_value=fake_client):
            result = save_profile(
                profile_id=None,
                full_name="Anonymous",
                age=30,
                weight_kg=80,
                height_cm=180,
                activity_level="active",
                goal="build muscle",
            )

        self.assertFalse(result["saved"])
        self.assertIn("Supabase Auth user id", result["warning"])
        fake_client.table.assert_not_called()


if __name__ == "__main__":
    unittest.main()
