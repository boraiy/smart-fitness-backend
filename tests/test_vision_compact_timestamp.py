"""Vision regressions: global VIDEO timestamps + compact=2 payload.

The shared MediaPipe landmarker is process-wide VIDEO mode, so timestamps
must increase across analyzers/sessions, not per session. compact=2 must
stay small and exact without breaking compact=1 or the full payload.
"""
from __future__ import annotations

import json
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import app.routers.live_cv as live_cv
import app.services.cv_engine as cv_engine
from app.routers.live_cv import LiveWorkoutSession, parse_compact_level
from app.services.cv_engine import (
    BODY_LANDMARK_INDICES,
    ExerciseType,
    PoseAnalyzer,
    pose_engine_status,
    serialize_landmarks_compact2,
)


def _landmark(x=0.5, y=0.5, z=0.0, visibility=0.99):
    return SimpleNamespace(x=x, y=y, z=z, visibility=visibility)


def _body_landmarks():
    """33 landmarks forming a plausible side-view standing pose."""
    points = [_landmark() for _ in range(33)]
    coords = {
        11: (0.50, 0.25), 12: (0.52, 0.25),   # shoulders
        13: (0.50, 0.45), 14: (0.52, 0.45),   # elbows
        15: (0.50, 0.65), 16: (0.52, 0.65),   # wrists
        23: (0.50, 0.55), 24: (0.52, 0.55),   # hips
        25: (0.50, 0.75), 26: (0.52, 0.75),   # knees
        27: (0.50, 0.95), 28: (0.52, 0.95),   # ankles
        29: (0.49, 0.97), 30: (0.51, 0.97),   # heels
        31: (0.55, 0.98), 32: (0.57, 0.98),   # feet
    }
    for index, (x, y) in coords.items():
        points[index] = _landmark(x, y)
    return points


class _FakeLandmarker:
    """Records every detect_for_video timestamp; result is configurable."""

    def __init__(self, pose_landmarks=None, error=None):
        self.timestamps: list[int] = []
        self._pose_landmarks = (
            [_body_landmarks()] if pose_landmarks is None else pose_landmarks
        )
        self._error = error

    def detect_for_video(self, image, ts_ms):
        self.timestamps.append(ts_ms)
        if self._error is not None:
            raise self._error
        return SimpleNamespace(pose_landmarks=self._pose_landmarks)


def _fake_mediapipe():
    return SimpleNamespace(
        Image=lambda image_format, data: SimpleNamespace(data=data),
        ImageFormat=SimpleNamespace(SRGB="SRGB"),
    )


class GlobalTimestampTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved_ts = cv_engine._LAST_VIDEO_TS_MS
        self._saved_state = dict(cv_engine._POSE_ENGINE_STATE)
        self.frame = np.zeros((64, 64, 3), dtype=np.uint8)

    def tearDown(self) -> None:
        cv_engine._LAST_VIDEO_TS_MS = self._saved_ts
        cv_engine._POSE_ENGINE_STATE.clear()
        cv_engine._POSE_ENGINE_STATE.update(self._saved_state)

    def _analyzer_with(self, fake: _FakeLandmarker) -> PoseAnalyzer:
        analyzer = PoseAnalyzer(enable_audio=False, lang="en")
        analyzer._get_landmarker = lambda: fake  # type: ignore[method-assign]
        self.addCleanup(analyzer.release)
        return analyzer

    def test_timestamps_increase_across_analyzers_and_sessions(self) -> None:
        # Simulate a previous long session having pushed the shared
        # landmarker's last timestamp far ahead.
        cv_engine._LAST_VIDEO_TS_MS = 10_000_000
        fake = _FakeLandmarker()
        first = self._analyzer_with(fake)
        second = self._analyzer_with(fake)  # brand-new session/analyzer

        with patch.object(cv_engine, "_mp", _fake_mediapipe()):
            # Legacy per-session values: long session, then a new session
            # restarting near zero — the exact live failure.
            self.assertIsNotNone(first.extract_landmarks(self.frame, 600_000))
            self.assertIsNotNone(second.extract_landmarks(self.frame, 1))
            self.assertIsNotNone(second.extract_landmarks(self.frame, 2))
            self.assertIsNotNone(first.extract_landmarks(self.frame, 3))

        self.assertEqual(len(fake.timestamps), 4)
        self.assertGreater(fake.timestamps[0], 10_000_000)
        self.assertEqual(fake.timestamps, sorted(fake.timestamps))
        self.assertEqual(len(set(fake.timestamps)), 4, "must strictly increase")
        self.assertEqual(second.last_inference_status, "person")

    def test_timestamps_strictly_increase_under_concurrency(self) -> None:
        fake = _FakeLandmarker()
        analyzers = [self._analyzer_with(fake) for _ in range(4)]

        def run(analyzer: PoseAnalyzer) -> None:
            for ts in range(25):
                analyzer.extract_landmarks(self.frame, ts)

        with patch.object(cv_engine, "_mp", _fake_mediapipe()):
            threads = [threading.Thread(target=run, args=(a,)) for a in analyzers]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

        self.assertEqual(len(fake.timestamps), 100)
        self.assertEqual(fake.timestamps, sorted(fake.timestamps))
        self.assertEqual(len(set(fake.timestamps)), 100)

    def test_inference_error_is_distinguished_from_no_person(self) -> None:
        errors_before = pose_engine_status()["error_count"]

        failing = self._analyzer_with(
            _FakeLandmarker(error=RuntimeError("internal detail xyz"))
        )
        with patch.object(cv_engine, "_mp", _fake_mediapipe()):
            self.assertIsNone(failing.extract_landmarks(self.frame, 1))
        self.assertEqual(failing.last_inference_status, "error")
        status = pose_engine_status()
        self.assertEqual(status["last_outcome"], "error")
        self.assertEqual(status["error_count"], errors_before + 1)
        self.assertEqual(status["last_error_type"], "RuntimeError")
        self.assertNotIn("internal detail xyz", json.dumps(status))

        empty = self._analyzer_with(_FakeLandmarker(pose_landmarks=[]))
        with patch.object(cv_engine, "_mp", _fake_mediapipe()):
            self.assertIsNone(empty.extract_landmarks(self.frame, 1))
        self.assertEqual(empty.last_inference_status, "no_person")
        status = pose_engine_status()
        self.assertEqual(status["last_outcome"], "no_person")
        self.assertEqual(status["error_count"], errors_before + 1)


class Compact2SerializerTests(unittest.TestCase):
    def test_body_only_index_xy_arrays_three_decimals(self) -> None:
        points = _body_landmarks()
        points[11] = _landmark(0.123456, 0.987654)
        serialized = serialize_landmarks_compact2(points)

        self.assertEqual([p[0] for p in serialized], list(BODY_LANDMARK_INDICES))
        self.assertEqual(len(serialized), 16)
        self.assertTrue(all(len(p) == 3 for p in serialized))
        self.assertEqual(serialized[0], [11, 0.123, 0.988])
        self.assertEqual(serialize_landmarks_compact2([]), [])
        self.assertEqual(serialize_landmarks_compact2(None), [])


class CompactSessionTests(unittest.TestCase):
    def _session(self, compact, landmarks=None) -> LiveWorkoutSession:
        session = LiveWorkoutSession(
            ExerciseType.BICEP_CURL, lang="en", compact=compact
        )
        self.addCleanup(session.close)
        fake_landmarks = _body_landmarks() if landmarks is None else landmarks

        def fake_extract(frame, ts_ms=None):
            session.analyzer.last_inference_status = (
                "person" if fake_landmarks else "no_person"
            )
            return fake_landmarks

        session.analyzer.extract_landmarks = fake_extract  # type: ignore[method-assign]
        return session

    def _frame(self):
        return np.zeros((480, 640, 3), dtype=np.uint8)

    def test_parse_compact_level_legacy_and_new_spellings(self) -> None:
        for value, expected in [
            (False, 0), (True, 1), (0, 0), (1, 1), (2, 2),
            ("0", 0), ("1", 1), ("true", 1), ("2", 2), ("", 0),
            (None, 0), ("bogus", 0), (7, 0),
        ]:
            self.assertEqual(parse_compact_level(value), expected, value)

    def test_compact2_exact_shape_and_size(self) -> None:
        result2 = self._session(2).process_frame(self._frame())
        result1 = self._session(1).process_frame(self._frame())
        result0 = self._session(0).process_frame(self._frame())

        expected_keys = {
            "person_detected", "body_visible", "reps", "hold_seconds",
            "is_holding", "form_score", "average_form_score", "phase",
            "progress", "orientation", "orientation_mismatch",
            "coaching_tip", "audio_cue", "audio_priority", "tip_key",
            "faulty_joint", "has_mistake", "new_rep", "frame_width",
            "frame_height", "landmarks", "server_ms",
        }
        # tips is the only conditional extra key.
        self.assertTrue(expected_keys <= set(result2))
        self.assertTrue(set(result2) <= expected_keys | {"tips"})
        for dropped in ("connections", "pose_connections", "angles",
                        "left_angles", "right_angles", "form_feedback",
                        "coaching_tip_ar", "coaching_tip_en", "exercise",
                        "active_side", "required_view", "landmark_count"):
            self.assertNotIn(dropped, result2)

        self.assertTrue(result2["person_detected"])
        self.assertTrue(result2["body_visible"])
        self.assertEqual(result2["frame_width"], 640)
        self.assertEqual(result2["frame_height"], 480)
        self.assertIn("server_ms", result2)
        self.assertEqual(
            [p[0] for p in result2["landmarks"]], list(BODY_LANDMARK_INDICES)
        )
        self.assertTrue(all(isinstance(p, list) and len(p) == 3
                            for p in result2["landmarks"]))

        size2 = len(json.dumps(result2))
        size1 = len(json.dumps(result1))
        size0 = len(json.dumps(result0))
        self.assertLess(size2, size1 * 0.5, (size2, size1))
        self.assertLess(size2, size0 * 0.35, (size2, size0))

    def test_compact1_shape_unchanged_for_current_client(self) -> None:
        result = self._session("1").process_frame(self._frame())
        self.assertTrue(result["person_detected"])
        self.assertEqual(len(result["landmarks"]), 33)
        self.assertEqual(
            set(result["landmarks"][11]),
            {"index", "x", "y", "visibility"},
        )
        self.assertTrue(result["connections"], "compact=1 keeps connections")
        self.assertNotIn("pose_connections", result)
        self.assertNotIn("coaching_tip_ar", result)
        self.assertNotIn("left_angles", result)
        self.assertIn("angles", result)
        self.assertIn("server_ms", result)
        self.assertEqual(result["landmark_count"], 33)

    def test_full_payload_unchanged(self) -> None:
        result = self._session(0).process_frame(self._frame())
        self.assertEqual(len(result["landmarks"]), 33)
        self.assertIn("x_px", result["landmarks"][11])
        self.assertTrue(result["connections"])
        self.assertTrue(result["pose_connections"])
        self.assertIn("coaching_tip_ar", result)
        self.assertIn("left_angles", result)

    def test_compact2_no_person_keeps_tip_and_empty_landmarks(self) -> None:
        session = self._session(2, landmarks=[])
        # extract returns [] in the fake; process_frame treats falsy lm
        # via `lm is None` only, so return None like the real engine.
        session.analyzer.extract_landmarks = (  # type: ignore[method-assign]
            lambda frame, ts_ms=None: None
        )
        session.analyzer.last_inference_status = "no_person"
        result = session.process_frame(self._frame())
        self.assertFalse(result["person_detected"])
        self.assertEqual(result["landmarks"], [])
        self.assertEqual(len(result["tips"]), 1)
        self.assertNotIn("connections", result)

    def test_compact2_persist_serializes_full_landmarks_from_last_lm(self) -> None:
        session = self._session(2)
        session.process_frame(self._frame())
        self.assertEqual(session.last_landmarks, [])  # not built per frame
        session.rep_state.rep_count = 1

        captured = {}

        def fake_save_pose(**kwargs):
            captured.update(kwargs)
            return {"saved": True, "id": "pose-1"}

        with patch.object(live_cv, "save_pose_analysis", fake_save_pose), \
                patch.object(live_cv, "save_workout",
                             return_value={"saved": True}), \
                patch.object(live_cv, "save_workout_log",
                             return_value={"saved": True}):
            outcome = session.persist()

        self.assertTrue(outcome["saved"])
        self.assertEqual(len(captured["landmarks"]), 33)
        self.assertIn("x_px", captured["landmarks"][11])
        self.assertTrue(captured["connections"])


class RealCompactWebSocketTests(unittest.TestCase):
    """Sequential real sessions: compact=1, then a fresh compact=2 session.

    The second session restarting its per-session timestamp near zero is
    the live failure this guards (shared VIDEO landmarker).
    """

    def test_compact1_then_fresh_compact2_session_both_detect_person(self) -> None:
        from fastapi.testclient import TestClient

        from app.main import app
        from tests.helpers import image_bytes

        # Some dev VMs lack MediaPipe's native GLES library (the Docker
        # image installs libgles2); skip only for that environment gap,
        # never for a detection regression.
        probe = PoseAnalyzer(enable_audio=False, lang="en")
        try:
            probe.extract_landmarks(np.zeros((64, 64, 3), dtype=np.uint8), 1)
        finally:
            probe.release()
        if probe.last_inference_status == "error" and \
                pose_engine_status()["last_error_type"] == "OSError":
            self.skipTest("MediaPipe native library unavailable here")

        client = TestClient(app)
        with client.websocket_connect(
            "/api/v1/live/ws/track/BICEP_CURL?lang=en&compact=1"
        ) as websocket:
            websocket.send_bytes(image_bytes())
            data1 = websocket.receive_json()
        self.assertTrue(data1["person_detected"], data1)
        self.assertEqual(len(data1["landmarks"]), 33)
        self.assertTrue(data1["connections"])

        with client.websocket_connect(
            "/api/v1/live/ws/track/BICEP_CURL?lang=en&compact=2"
        ) as websocket:
            websocket.send_bytes(image_bytes())
            data2 = websocket.receive_json()
        self.assertTrue(data2["person_detected"], data2)
        self.assertEqual(
            [p[0] for p in data2["landmarks"]], list(BODY_LANDMARK_INDICES)
        )
        self.assertNotIn("connections", data2)
        self.assertIn("server_ms", data2)
        self.assertLess(
            len(json.dumps(data2)), len(json.dumps(data1)) * 0.5
        )


class EnsureModelTests(unittest.TestCase):
    def test_lite_downloads_instead_of_using_bundled_full(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            model_dir = Path(tmp)
            (model_dir / "pose_landmarker_full.task").write_bytes(b"full")

            def fake_download(url, filename):
                self.assertIn("pose_landmarker_lite", url)
                Path(filename).write_bytes(b"lite")

            with patch.object(cv_engine, "_MODEL_DIR", model_dir), patch.object(
                cv_engine.urllib.request, "urlretrieve", fake_download
            ):
                self.assertEqual(
                    Path(cv_engine._ensure_model("lite")).name,
                    "pose_landmarker_lite.task",
                )

    def test_full_is_only_download_failure_fallback(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            model_dir = Path(tmp)
            (model_dir / "pose_landmarker_full.task").write_bytes(b"full")
            with patch.object(cv_engine, "_MODEL_DIR", model_dir), patch.object(
                cv_engine.urllib.request,
                "urlretrieve",
                side_effect=OSError("offline"),
            ):
                self.assertEqual(
                    Path(cv_engine._ensure_model("lite")).name,
                    "pose_landmarker_full.task",
                )


class ReadyPoseEngineTests(unittest.TestCase):
    def test_ready_keeps_checks_and_adds_sanitized_pose_engine(self) -> None:
        from fastapi.testclient import TestClient

        from app.main import app

        response = TestClient(app).get("/ready")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            set(body["checks"]),
            {"supabase_configured", "auth_configured",
             "pose_model_present", "ml_model_present"},
        )
        self.assertTrue(all(isinstance(v, bool) for v in body["checks"].values()))
        pose = body["pose_engine"]
        for key in ("loaded", "configured_variant", "warmup",
                    "last_outcome", "inference_count", "error_count"):
            self.assertIn(key, pose)
        self.assertIn(pose["last_outcome"],
                      ("not_run", "person", "no_person", "error"))


if __name__ == "__main__":
    unittest.main()
