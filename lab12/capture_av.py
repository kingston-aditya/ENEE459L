from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np


def open_csi_camera(sensor_id: int, width: int, height: int, fps: int) -> cv2.VideoCapture:
    gst = (
        f"nvarguscamerasrc sensor-id={sensor_id} ! "
        f"video/x-raw(memory:NVMM), width={width}, height={height}, framerate={fps}/1 ! "
        "nvvidconv ! video/x-raw, format=BGRx ! "
        "videoconvert ! video/x-raw, format=BGR ! appsink drop=1"
    )
    cap = cv2.VideoCapture(gst, cv2.CAP_GSTREAMER)
    if not cap.isOpened():
        raise RuntimeError(
            f"Failed to open CSI camera sensor-id={sensor_id}. "
            "Try: sudo systemctl restart nvargus-daemon"
        )
    return cap


def capture_av(
    audio_out: Path,
    vision_out: Path,
    meta_out: Path,
    alsa_device: str = "plughw:2,0",
    sample_rate: int = 16000,
    sensor_id: int = 0,
    width: int = 640,
    height: int = 480,
    fps: int = 30,
    duration_s: float = 15.0,
    motion_threshold: float = 12.0,
    cooldown_s: float = 0.30,
    label: str = "knock",
) -> None:
    cap = open_csi_camera(sensor_id, width, height, fps)
    frame_interval_s = 1.0 / fps

    # Warm up the CSI sensor auto-exposure before starting the clock
    for _ in range(15):
        cap.read()

    # Start ALSA WAV recording and record the exact monotonic start time
    rec_cmd = [
        "arecord",
        "-D", alsa_device,
        "-f", "S16_LE",
        "-r", str(sample_rate),
        "-c", "1",
        str(audio_out),
    ]
    t_audio_start = time.monotonic()
    audio_proc = subprocess.Popen(rec_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    prev_gray: np.ndarray | None = None
    vision_events: list[dict[str, Any]] = []
    last_trigger_s = -cooldown_s

    print(f"Recording audio ({alsa_device}) + CSI camera for {duration_s:.1f}s...")
    try:
        while (time.monotonic() - t_audio_start) < duration_s:
            grabbed = cap.grab()
            t_available = time.monotonic()
            if not grabbed:
                continue

            t_capture = max(0.0, t_available - frame_interval_s)
            ok, frame = cap.retrieve()
            if not ok or frame is None:
                continue

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (9, 9), 0)

            if prev_gray is not None:
                mean_motion = float(np.mean(cv2.absdiff(gray, prev_gray)))
                t_decided = time.monotonic()

                if mean_motion >= motion_threshold and (t_decided - last_trigger_s) >= cooldown_s:
                    score = min(1.0, round(mean_motion / (motion_threshold * 3.0), 4))
                    vision_events.append(
                        {
                            "capture_s": round(t_capture, 6),
                            "available_s": round(t_available, 6),
                            "decided_s": round(t_decided, 6),
                            "label": label,
                            "score": score,
                        }
                    )
                    last_trigger_s = t_decided
                    print(f"[VISION] t_decided={t_decided:.3f}s  motion={mean_motion:.2f}")

            prev_gray = gray
    except KeyboardInterrupt:
        pass
    finally:
        # Stop audio recording cleanly so the WAV header finalizes
        audio_proc.terminate()
        audio_proc.wait(timeout=3)
        t_audio_end = time.monotonic()
        cap.release()

    vision_out.write_text(json.dumps(vision_events, indent=2), encoding="utf-8")
    meta_out.write_text(
        json.dumps(
            {
                "audio_file": str(audio_out),
                "alsa_device": alsa_device,
                "nominal_hz": sample_rate,
                "audio_start_monotonic_s": round(t_audio_start, 6),
                "audio_end_monotonic_s": round(t_audio_end, 6),
                "elapsed_wall_s": round(t_audio_end - t_audio_start, 6),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Saved {audio_out}, {vision_out} ({len(vision_events)} events), and {meta_out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--alsa-device", default="plughw:2,0", help="ALSA mic ID from 'arecord -l'.")
    parser.add_argument("--duration", type=float, default=15.0)
    parser.add_argument("--threshold", type=float, default=12.0)
    parser.add_argument("--sensor-id", type=int, default=0)
    parser.add_argument("--audio-out", type=Path, default=Path("recording.wav"))
    parser.add_argument("--vision-out", type=Path, default=Path("vision_events.json"))
    parser.add_argument("--meta-out", type=Path, default=Path("capture_meta.json"))
    args = parser.parse_args()

    capture_av(
        audio_out=args.audio_out,
        vision_out=args.vision_out,
        meta_out=args.meta_out,
        alsa_device=args.alsa_device,
        duration_s=args.duration,
        motion_threshold=args.threshold,
        sensor_id=args.sensor_id,
    )