from __future__ import annotations

import unittest

import cv2
import numpy as np
from fastapi import FastAPI

from app.routers.live_cv import LiveWorkoutSession
from app.services.cv_engine import (
    POSE_CONNECTIONS,
    POSE_LANDMARK_NAMES,
    ExerciseType,
    FormEvaluation,
    PoseAnalyzer,
    RepetitionState,
    generate_synthetic_reference,
    parse_exercise_name,
    serialize_landmarks,
    visible_connections,
)
from tests.helpers import blank_jpeg, real_pose
from ws_test_client import draw_pose


class RealPoseDetectionTests(unittest.TestCase):
    """Verify the real MediaPipe pipeline and the exact data sent to clients."""

    def setUp(self) -> None:
        self.frame, self.landmarks, self.serialized, self.connections = real_pose()
        self.analyzer = PoseAnalyzer(enable_audio=False, lang="en")

    def tearDown(self) -> None:
        self.analyzer.release()

    def test_real_image_has_all_33_canonical_landmarks(self) -> None:
        self.assertEqual(len(self.landmarks), 33)
        self.assertEqual(len(self.serialized), 33)
        self.assertEqual([p["index"] for p in self.serialized], list(range(33)))
        self.assertEqual([p["name"] for p in self.serialized], POSE_LANDMARK_NAMES)

        for point in self.serialized:
            self.assertAlmostEqual(
                point["x_px"], point["x"] * self.frame.shape[1], places=1
            )
            self.assertAlmostEqual(
                point["y_px"], point["y"] * self.frame.shape[0], places=1
            )
            self.assertGreaterEqual(point["visibility"], 0.9)
            self.assertLessEqual(point["x_px"], self.frame.shape[1])
            self.assertLessEqual(point["y_px"], self.frame.shape[0])

    def test_all_canonical_connections_are_valid_and_visible(self) -> None:
        self.assertGreaterEqual(len(POSE_CONNECTIONS), 35)
        self.assertEqual(len(set(POSE_CONNECTIONS)), len(POSE_CONNECTIONS))
        for start, end in POSE_CONNECTIONS:
            self.assertTrue(0 <= start < 33)
            self.assertTrue(0 <= end < 33)
            self.assertNotEqual(start, end)

        self.assertEqual(self.connections, [list(pair) for pair in POSE_CONNECTIONS])
        for start, end in self.connections:
            self.assertGreaterEqual(self.landmarks[start].visibility, 0.15)
            self.assertGreaterEqual(self.landmarks[end].visibility, 0.15)

    def test_serialization_without_frame_size_omits_pixel_fields(self) -> None:
        points = serialize_landmarks(self.landmarks)
        self.assertEqual(len(points), 33)
        self.assertNotIn("x_px", points[0])
        self.assertNotIn("y_px", points[0])

    def test_server_skeleton_overlay_is_visible(self) -> None:
        canvas = np.zeros_like(self.frame)
        self.analyzer._draw_skeleton(canvas, self.landmarks)
        changed = int(np.count_nonzero(cv2.absdiff(canvas, np.zeros_like(canvas))))
        self.assertGreater(changed, 2000, "skeleton drawing produced no visible overlay")

    def test_client_draws_server_landmarks_and_connections(self) -> None:
        canvas = np.zeros_like(self.frame)
        data = {
            "landmarks": self.serialized,
            "connections": self.connections,
            "frame_width": self.frame.shape[1],
            "frame_height": self.frame.shape[0],
        }
        points, lines = draw_pose(canvas, data)
        self.assertEqual(points, 33)
        self.assertEqual(lines, len(POSE_CONNECTIONS))
        self.assertGreater(int(np.count_nonzero(canvas)), 2000)

    def test_active_side_and_angles_are_computed_from_real_pose(self) -> None:
        side = self.analyzer.detect_active_side(self.landmarks, ExerciseType.BICEP_CURL)
        self.assertIn(side, {"left", "right"})
        angles = self.analyzer.extract_features(
            self.landmarks, ExerciseType.BICEP_CURL, side
        )
        self.assertIsNotNone(angles)
        assert angles is not None
        self.assertIn("elbow", angles)
        self.assertIn("shoulder", angles)
        self.assertIn(self.analyzer.detect_orientation(self.landmarks), {"front", "side"})

    def test_blank_image_does_not_invent_landmarks(self) -> None:
        import numpy as np

        buffer = np.frombuffer(blank_jpeg(), np.uint8)
        frame = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
        self.assertIsNone(self.analyzer.extract_landmarks(frame, 1))


class ExerciseNameTests(unittest.TestCase):
    def test_supported_names_and_aliases(self) -> None:
        self.assertEqual(parse_exercise_name("bicep_curl"), ExerciseType.BICEP_CURL)
        self.assertEqual(parse_exercise_name("BICEP-CURL"), ExerciseType.BICEP_CURL)
        self.assertEqual(parse_exercise_name("chair dips"), ExerciseType.DIPS)
        self.assertEqual(parse_exercise_name("pushups"), ExerciseType.PUSH_UP)
        self.assertEqual(
            parse_exercise_name("shoulder press"), ExerciseType.SHOULDER_PRESS
        )

    def test_invalid_names_are_rejected(self) -> None:
        for name in ("", "   ", "not_an_exercise", "bench_press"):
            self.assertIsNone(parse_exercise_name(name))


class RepStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.analyzer = PoseAnalyzer(enable_audio=False, lang="en")

    def tearDown(self) -> None:
        self.analyzer.release()

    def test_bicep_curl_rep_state_machine_counts_and_evaluates_a_rep(self) -> None:
        state = RepetitionState()
        evals: list[FormEvaluation] = []
        config = self.analyzer._REP_CONFIG[ExerciseType.BICEP_CURL]
        reference = generate_synthetic_reference(ExerciseType.BICEP_CURL)

        sequence = [
            {"elbow": 150.0, "shoulder": 15.0},
            {"elbow": 130.0, "shoulder": 15.0},
            {"elbow": 80.0, "shoulder": 15.0},
            {"elbow": 50.0, "shoulder": 15.0},
            {"elbow": 100.0, "shoulder": 15.0},
            {"elbow": 150.0, "shoulder": 15.0},
        ]
        new_rep = False
        for angles in sequence:
            new_rep = self.analyzer._update_rep(
                state,
                angles["elbow"],
                angles,
                config,
                reference,
                evals,
                ExerciseType.BICEP_CURL,
                dt_sec=0.03,
            )

        self.assertTrue(new_rep)
        self.assertEqual(state.rep_count, 1)
        self.assertEqual(len(evals), 1)
        self.assertGreaterEqual(evals[0].form_score, 60.0)
        self.assertLessEqual(evals[0].form_score, 100.0)

    def test_synthetic_reference_matches_itself(self) -> None:
        for exercise in ExerciseType:
            reference = generate_synthetic_reference(exercise)
            self.assertEqual(reference.shape[0], 60)
            self.assertGreater(reference.shape[1], 0)
            evaluation = self.analyzer.evaluate_form(
                reference, reference, lang="en"
            )
            self.assertGreaterEqual(evaluation.form_score, 85.0)
            self.assertTrue(evaluation.is_correct)

    def test_short_sequence_is_not_scored(self) -> None:
        evaluation = self.analyzer.evaluate_form(
            np.array([[1.0]]), np.array([[1.0]]), lang="en"
        )
        self.assertEqual(evaluation.form_score, 0.0)
        self.assertFalse(evaluation.is_correct)
        self.assertFalse(np.isfinite(evaluation.dtw_distance))


class LiveSessionPayloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.frame, self.landmarks, self.serialized, self.connections = real_pose()

    def test_session_returns_full_pose_and_coordinates(self) -> None:
        session = LiveWorkoutSession(ExerciseType.BICEP_CURL)
        try:
            result = session.process_frame(self.frame.copy())
        finally:
            session.close()

        self.assertTrue(result["person_detected"])
        self.assertTrue(result["body_visible"])
        self.assertEqual(result["landmark_count"], 33)
        self.assertEqual(len(result["landmarks"]), 33)
        self.assertEqual(len(result["connections"]), len(POSE_CONNECTIONS))
        self.assertEqual(result["frame_width"], self.frame.shape[1])
        self.assertEqual(result["frame_height"], self.frame.shape[0])
        self.assertEqual(result["exercise"], "bicep_curl")
        self.assertIn("elbow", result["angles"])
        self.assertIn("x_px", result["landmarks"][11])
        self.assertIn("y_px", result["landmarks"][11])

    def test_session_does_not_invent_a_pose_for_blank_frame(self) -> None:
        buffer = np.frombuffer(blank_jpeg(), np.uint8)
        frame = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
        session = LiveWorkoutSession(ExerciseType.BICEP_CURL)
        try:
            result = session.process_frame(frame)
        finally:
            session.close()

        self.assertFalse(result["person_detected"])
        self.assertFalse(result["body_visible"])
        self.assertEqual(result["landmarks"], [])
        self.assertEqual(result["connections"], [])
        self.assertEqual(result["landmark_count"], 0)
        self.assertTrue(result["tips"])

    def test_invalid_exercise_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            LiveWorkoutSession("NOT_A_REAL_EXERCISE")


if __name__ == "__main__":
    unittest.main()
