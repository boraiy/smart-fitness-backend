from __future__ import annotations

import base64
import json
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.routers.live_cv import LiveWorkoutSession
from app.services.cv_engine import ExerciseType, FormEvaluation, POSE_CONNECTIONS
from tests.helpers import POSE_IMAGE, blank_jpeg, image_bytes, real_pose

client = TestClient(app)


class AnalyzeFrameEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.frame, _, _, _ = real_pose()

    def test_health_and_realtime_info(self) -> None:
        health = client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertTrue(health.json()["success"])

        info = client.get("/api/v1/live/info")
        self.assertEqual(info.status_code, 200)
        payload = info.json()
        self.assertIn("BICEP_CURL", payload["supported_exercises"])
        self.assertIn("landmarks", payload["response_fields"])
        self.assertIn("connections", payload["response_fields"])

    def test_real_image_returns_coordinates_and_visible_overlay(self) -> None:
        response = client.post(
            "/api/v1/live/analyze-frame",
            files={"image": ("pose.jpg", image_bytes(), "image/jpeg")},
            data={"exercise_type": "BICEP_CURL", "include_overlay": "true"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        data = payload["data"]

        self.assertTrue(data["person_detected"])
        self.assertTrue(data["body_visible"])
        self.assertEqual(data["landmark_count"], 33)
        self.assertEqual(len(data["landmarks"]), 33)
        self.assertEqual(len(data["connections"]), len(POSE_CONNECTIONS))
        self.assertGreater(data["frame_width"], 0)
        self.assertGreater(data["frame_height"], 0)
        self.assertIn("elbow", data["angles"])

        for point in data["landmarks"]:
            self.assertTrue(0 <= point["x_px"] <= data["frame_width"])
            self.assertTrue(0 <= point["y_px"] <= data["frame_height"])

        self.assertEqual(data["annotated_image_mime"], "image/jpeg")
        annotated_bytes = base64.b64decode(data["annotated_image_base64"])
        annotated = cv2.imdecode(
            np.frombuffer(annotated_bytes, np.uint8), cv2.IMREAD_COLOR
        )
        self.assertIsNotNone(annotated)
        assert annotated is not None
        # Frames are downscaled to MAX_FRAME_DIMENSION for free-tier inference;
        # the overlay matches the analyzed (downscaled) frame size.
        self.assertEqual(
            annotated.shape[:2], (data["frame_height"], data["frame_width"])
        )
        self.assertLessEqual(max(annotated.shape[:2]), 640)
        resized = cv2.resize(
            self.frame, (annotated.shape[1], annotated.shape[0]))
        difference = np.abs(
            annotated.astype(np.int16) - resized.astype(np.int16)
        ).mean()
        self.assertGreater(difference, 0.5, "overlay did not change the image")

    def test_image_without_person_is_not_fabricated(self) -> None:
        response = client.post(
            "/api/v1/live/analyze-frame",
            files={"image": ("blank.jpg", blank_jpeg(), "image/jpeg")},
            data={"exercise_type": "BICEP_CURL"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertFalse(payload["data"]["person_detected"])
        self.assertEqual(payload["data"]["landmarks"], [])
        self.assertEqual(payload["data"]["connections"], [])

    def test_invalid_image_and_exercise_are_rejected(self) -> None:
        invalid_image = client.post(
            "/api/v1/live/analyze-frame",
            files={"image": ("bad.jpg", b"this is not an image", "image/jpeg")},
            data={"exercise_type": "BICEP_CURL"},
        )
        self.assertEqual(invalid_image.status_code, 200)
        self.assertFalse(invalid_image.json()["success"])
        self.assertEqual(invalid_image.json()["error"], "invalid_image")

        invalid_exercise = client.post(
            "/api/v1/live/analyze-frame",
            files={"image": ("pose.jpg", image_bytes(), "image/jpeg")},
            data={"exercise_type": "BENCH_PRESS"},
        )
        self.assertEqual(invalid_exercise.status_code, 200)
        self.assertFalse(invalid_exercise.json()["success"])
        self.assertEqual(invalid_exercise.json()["error"], "unsupported_exercise")

    def test_overlay_is_optional(self) -> None:
        response = client.post(
            "/api/v1/live/analyze-frame",
            files={"image": ("pose.jpg", image_bytes(), "image/jpeg")},
            data={"exercise_type": "SQUAT"},
        )
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertNotIn("annotated_image_base64", payload["data"])


class WebSocketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.frame, _, cls.serialized, cls.connections = real_pose()

    def _assert_pose_payload(self, data: dict) -> None:
        self.assertTrue(data["person_detected"])
        self.assertEqual(data["landmark_count"], 33)
        self.assertEqual(len(data["landmarks"]), 33)
        self.assertEqual(len(data["connections"]), len(POSE_CONNECTIONS))
        self.assertEqual(
            [landmark["index"] for landmark in data["landmarks"]], list(range(33))
        )
        self.assertTrue(all("x_px" in p and "y_px" in p for p in data["landmarks"]))

    def test_text_frame_returns_real_pose(self) -> None:
        encoded = base64.b64encode(image_bytes()).decode("ascii")
        with client.websocket_connect(
            "/api/v1/live/ws/track/BICEP_CURL"
        ) as websocket:
            websocket.send_text(json.dumps({"frame": encoded}))
            data = websocket.receive_json()

        self.assertNotIn("error", data)
        self._assert_pose_payload(data)
        self.assertEqual(data["exercise"], "bicep_curl")

    def test_binary_frame_is_accepted(self) -> None:
        with client.websocket_connect(
            "/api/v1/live/ws/track/BICEP_CURL"
        ) as websocket:
            websocket.send_bytes(image_bytes())
            data = websocket.receive_json()

        self.assertNotIn("error", data)
        self._assert_pose_payload(data)

    def test_invalid_exercise_closes_with_clear_error(self) -> None:
        with self.assertRaises(WebSocketDisconnect):
            with client.websocket_connect(
                "/api/v1/live/ws/track/BENCH_PRESS"
            ) as websocket:
                message = websocket.receive_json()
                self.assertIn("Unsupported exercise", message["error"])
                websocket.receive_json()

    def test_malformed_frame_keeps_session_alive(self) -> None:
        with client.websocket_connect(
            "/api/v1/live/ws/track/BICEP_CURL"
        ) as websocket:
            websocket.send_text(json.dumps({"frame": "@@@not-base64@@@"}))
            error = websocket.receive_json()
            self.assertIn("error", error)

            encoded = base64.b64encode(image_bytes()).decode("ascii")
            websocket.send_text(json.dumps({"frame": encoded}))
            data = websocket.receive_json()
            self._assert_pose_payload(data)


class LiveSessionPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.frame, _, _, _ = real_pose()

    def test_no_repetitions_means_no_fake_workout_row(self) -> None:
        session = LiveWorkoutSession(ExerciseType.BICEP_CURL)
        try:
            result = session.persist()
        finally:
            session.close()
        self.assertFalse(result["saved"])
        self.assertIn("No repetitions", result["reason"])

    def test_persist_passes_landmarks_connections_and_coordinates(self) -> None:
        session = LiveWorkoutSession(ExerciseType.BICEP_CURL)
        try:
            processed = session.process_frame(self.frame.copy())
            session.rep_state.rep_count = 3
            session.evals = [
                FormEvaluation(
                    dtw_distance=2.5,
                    form_score=88.0,
                    is_correct=True,
                    threshold=25.0,
                    feedback="Good form.",
                )
            ]
            with (
                patch(
                    "app.routers.live_cv.save_pose_analysis",
                    return_value={"saved": True, "id": 101},
                ) as save_pose,
                patch(
                    "app.routers.live_cv.save_workout",
                    return_value={"saved": True, "id": "workout-id"},
                ),
                patch(
                    "app.routers.live_cv.save_workout_log",
                    return_value={"saved": True, "id": 202},
                ),
            ):
                persisted = session.persist()
        finally:
            session.close()

        self.assertTrue(persisted["saved"])
        self.assertEqual(persisted["reps"], 3)
        save_pose.assert_called_once()
        kwargs = save_pose.call_args.kwargs
        self.assertEqual(len(kwargs["landmarks"]), 33)
        self.assertEqual(len(kwargs["connections"]), len(POSE_CONNECTIONS))
        self.assertEqual(kwargs["landmarks"][11]["name"], "left_shoulder")
        self.assertIn("x_px", kwargs["landmarks"][11])
        self.assertEqual(kwargs["reps"], 3)
        self.assertEqual(kwargs["source"], "live_camera")
        self.assertEqual(processed["landmark_count"], 33)

    def test_partial_persistence_is_reported_honestly(self) -> None:
        session = LiveWorkoutSession(ExerciseType.BICEP_CURL)
        try:
            session.process_frame(self.frame.copy())
            session.rep_state.rep_count = 2
            session.evals = [
                FormEvaluation(
                    dtw_distance=3.0,
                    form_score=75.0,
                    is_correct=True,
                    threshold=25.0,
                    feedback="Partial test.",
                )
            ]
            with (
                patch(
                    "app.routers.live_cv.save_pose_analysis",
                    return_value={"saved": True, "id": 303, "warning": None},
                ),
                patch(
                    "app.routers.live_cv.save_workout",
                    return_value={"saved": False, "warning": "workout offline"},
                ),
                patch(
                    "app.routers.live_cv.save_workout_log",
                    return_value={"saved": False, "warning": "log offline"},
                ),
            ):
                persisted = session.persist()
        finally:
            session.close()

        self.assertFalse(persisted["saved"])
        self.assertTrue(persisted["partial"])
        self.assertEqual(persisted["saved_components"], 1)
        self.assertEqual(persisted["total_components"], 3)
        self.assertIn("workout offline", persisted["warnings"])


if __name__ == "__main__":
    unittest.main()
