"""Shared test fixtures.

The pose fixture is a real photograph.  Every landmark used by the tests comes
from MediaPipe inference on that image; no synthetic landmark coordinates are
used anywhere in the test suite.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import cv2

from app.services.cv_engine import (
    PoseAnalyzer,
    serialize_landmarks,
    visible_connections,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
POSE_IMAGE = FIXTURES_DIR / "pose.jpg"


def image_bytes(path: Path = POSE_IMAGE) -> bytes:
    return path.read_bytes()


def blank_jpeg(width: int = 640, height: int = 480) -> bytes:
    import numpy as np

    frame = np.zeros((height, width, 3), dtype=np.uint8)
    ok, buffer = cv2.imencode(".jpg", frame)
    assert ok
    return buffer.tobytes()


@lru_cache(maxsize=1)
def real_pose():
    """Return the real frame, MediaPipe landmarks, serialized points and links."""
    frame = cv2.imread(str(POSE_IMAGE))
    if frame is None:
        raise RuntimeError(f"Could not read pose fixture: {POSE_IMAGE}")

    analyzer = PoseAnalyzer(enable_audio=False, lang="en")
    try:
        landmarks = analyzer.extract_landmarks(frame, 0)
    finally:
        analyzer.release()

    if landmarks is None:
        raise RuntimeError("Pose fixture did not contain a detectable person")

    return (
        frame,
        landmarks,
        serialize_landmarks(landmarks, frame.shape),
        visible_connections(landmarks),
    )
