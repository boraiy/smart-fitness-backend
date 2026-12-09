"""Manual end-to-end client for the live pose WebSocket.

Usage:
    python ws_test_client.py --exercise BICEP_CURL --source 0
    python ws_test_client.py --exercise SQUAT --url ws://127.0.0.1:8000/api/v1/live/ws/track/SQUAT

The client draws the exact landmarks and connections returned by the server;
it does not generate or guess a skeleton when no person is detected.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import time

import cv2
import websockets

DISPLAY_WIDTH = 640
DISPLAY_HEIGHT = 480
VISIBILITY_THRESHOLD = 0.15


def _landmark_point(landmark, frame_w, frame_h, source_w, source_h):
    if "x_px" in landmark and source_w and source_h:
        x = float(landmark["x_px"]) * (frame_w / source_w)
        y = float(landmark["y_px"]) * (frame_h / source_h)
    else:
        x = float(landmark["x"]) * frame_w
        y = float(landmark["y"]) * frame_h
    return int(round(x)), int(round(y))


def draw_pose(frame, data):
    """Draw the server-provided skeleton and landmarks on the frame."""
    landmarks = data.get("landmarks") or []
    if not landmarks:
        return 0, 0

    frame_h, frame_w = frame.shape[:2]
    source_w = data.get("frame_width") or frame_w
    source_h = data.get("frame_height") or frame_h
    visible_pairs = 0

    for pair in data.get("connections") or []:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        start, end = int(pair[0]), int(pair[1])
        if not (0 <= start < len(landmarks) and 0 <= end < len(landmarks)):
            continue
        first, second = landmarks[start], landmarks[end]
        if (
            first.get("visibility", 0.0) < VISIBILITY_THRESHOLD
            or second.get("visibility", 0.0) < VISIBILITY_THRESHOLD
        ):
            continue

        point_a = _landmark_point(first, frame_w, frame_h, source_w, source_h)
        point_b = _landmark_point(second, frame_w, frame_h, source_w, source_h)
        is_face = start <= 10 and end <= 10
        color = (220, 200, 0) if is_face else (0, 230, 120)
        cv2.line(
            frame,
            point_a,
            point_b,
            color,
            1 if is_face else 2,
            cv2.LINE_AA,
        )
        visible_pairs += 1

    visible_points = 0
    for index, landmark in enumerate(landmarks):
        if landmark.get("visibility", 0.0) < VISIBILITY_THRESHOLD:
            continue
        point = _landmark_point(landmark, frame_w, frame_h, source_w, source_h)
        is_face = index <= 10
        cv2.circle(
            frame,
            point,
            2 if is_face else 4,
            (220, 200, 0) if is_face else (0, 140, 255),
            -1,
            cv2.LINE_AA,
        )
        visible_points += 1

    return visible_points, visible_pairs


async def test_live_workout(args):
    uri = args.url or f"ws://127.0.0.1:8000/api/v1/live/ws/track/{args.exercise}"
    print(f"[*] Connecting to {uri}...")

    source = int(args.source) if str(args.source).isdigit() else args.source
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"[!] Cannot open video source: {args.source}")
        return

    try:
        async with websockets.connect(uri) as websocket:
            print("[+] Connected. Send frames with q in the preview window to stop.")
            print("[*] TIP: stand sideways and step back so your arm & hip are visible.")

            while True:
                ret, frame = cap.read()
                if not ret:
                    print("[!] Failed to capture a frame.")
                    break

                frame = cv2.resize(frame, (DISPLAY_WIDTH, DISPLAY_HEIGHT))
                ok, buffer = cv2.imencode(
                    ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75]
                )
                if not ok:
                    print("[!] Failed to encode frame.")
                    break

                payload = json.dumps(
                    {"frame": base64.b64encode(buffer).decode("ascii")}
                )
                start_time = time.time()
                await websocket.send(payload)
                response = await websocket.recv()
                latency_ms = int((time.time() - start_time) * 1000)
                data = json.loads(response)

                if data.get("error"):
                    print(f"[!] Server error: {data['error']}")
                    continue

                reps = int(data.get("reps", 0))
                score = float(data.get("form_score", 0.0))
                average_score = float(data.get("average_form_score", 0.0))
                tips = data.get("tips") or []
                angles = data.get("angles") or {}
                phase = str(data.get("phase", "idle"))
                progress = float(data.get("progress", 0.0))
                person_detected = bool(data.get("person_detected"))
                body_visible = bool(data.get("body_visible"))

                point_count, line_count = draw_pose(frame, data)

                print(
                    f"{latency_ms:>4}ms | person={person_detected} "
                    f"body={body_visible} | reps={reps} | score={score:.0f}% "
                    f"avg={average_score:.0f}% | angles={angles} | phase={phase}"
                )
                if tips:
                    print(f"   coach: {tips}")

                # --- HUD ---------------------------------------------------
                overlay = frame.copy()
                cv2.rectangle(overlay, (0, 0), (DISPLAY_WIDTH, 82), (20, 20, 20), -1)
                cv2.addWeighted(overlay, 0.72, frame, 0.28, 0, frame)

                cv2.putText(
                    frame, f"REPS {reps}", (16, 32),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 255, 0), 2, cv2.LINE_AA,
                )
                cv2.putText(
                    frame, f"FORM {score:.0f}%", (170, 32),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 220, 255), 2, cv2.LINE_AA,
                )
                cv2.putText(
                    frame, f"AVG {average_score:.0f}%", (340, 32),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 200, 0), 2, cv2.LINE_AA,
                )
                cv2.putText(
                    frame, f"{latency_ms}ms", (540, 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (160, 160, 160), 1, cv2.LINE_AA,
                )
                cv2.putText(
                    frame, f"{phase.upper()}  {progress:.0f}%", (16, 62),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (220, 220, 220), 1, cv2.LINE_AA,
                )
                cv2.putText(
                    frame, f"pose: {point_count} pts / {line_count} lines", (300, 62),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (120, 220, 160), 1, cv2.LINE_AA,
                )

                angle_str = (
                    " | ".join(f"{name}: {value:.0f} deg" for name, value in angles.items())
                    if angles
                    else "Angles: detecting..."
                )
                cv2.putText(
                    frame, angle_str[:78], (16, 112),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA,
                )

                banner_color = (0, 0, 180)
                banner_text = "NO PERSON DETECTED - STAND IN FRONT OF THE CAMERA"
                if person_detected and not body_visible:
                    banner_color = (0, 120, 200)
                    banner_text = "STEP BACK - SHOULDER, ELBOW & HIP MUST BE VISIBLE"
                elif body_visible and tips:
                    banner_color = (0, 120, 180)
                    banner_text = str(tips[0])
                elif body_visible:
                    banner_color = (0, 100, 40)
                    banner_text = "POSE LOCKED - FORM TRACKING ACTIVE"
                elif tips:
                    banner_text = str(tips[0])

                cv2.rectangle(
                    frame,
                    (0, DISPLAY_HEIGHT - 46),
                    (DISPLAY_WIDTH, DISPLAY_HEIGHT),
                    banner_color,
                    -1,
                )
                cv2.putText(
                    frame, banner_text[:78], (14, DISPLAY_HEIGHT - 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 1, cv2.LINE_AA,
                )

                cv2.imshow("Smart Fitness - Real-Time AI Camera", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except Exception as error:
        print(f"[!] Connection error: {error}")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        print("[*] Test finished.")


def main():
    parser = argparse.ArgumentParser(description="Smart Fitness live WebSocket test client")
    parser.add_argument("--source", default="0", help="Camera index or video file path")
    parser.add_argument("--exercise", default="BICEP_CURL", help="Exercise enum name")
    parser.add_argument("--url", default=None, help="Full WebSocket URL (overrides --exercise)")
    args = parser.parse_args()
    asyncio.run(test_live_workout(args))


if __name__ == "__main__":
    main()
