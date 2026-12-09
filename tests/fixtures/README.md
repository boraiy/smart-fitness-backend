# Pose test fixture

`pose.jpg` is a real photograph (1000 x 667) downloaded during the audit. It is
used to run actual MediaPipe Pose Landmarker inference in the tests. The
expected 33 landmarks, visibility values and pixel coordinates are never
hard-coded or synthesized.

Verified detection on this fixture:

- 33/33 landmarks returned
- confidence/visibility >= 0.90 for every returned point
- the full canonical 35-connection skeleton is visible
- `/api/v1/live/analyze-frame` returns an annotated JPEG overlay

The original frame is kept under `C:\Users\moham\AppData\Local\Temp\opencode\pose_test.jpg`
on the audit machine; this copy makes the test suite reproducible.
