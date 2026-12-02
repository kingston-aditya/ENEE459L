from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
import wave

import numpy as np
import scipy.io.wavfile as wav
import scipy.signal as signal

import skew_calib as sc
import clock_model as cm


def extract_audio_blows_s(
    audio_path: Path,
    hop_ms: float = 100.0,
    min_distance_s: float = 0.25,
    threshold_ratio: float = 0.25,
) -> list[float]:
    """Detect transient peaks ('blows') in a WAV file and quantize to the audio hop grid.

    Args:
        audio_path: Path to a PCM .wav file.
        hop_ms: Audio processing hop size in milliseconds (quantizes timestamps).
        min_distance_s: Minimum time allowed between consecutive blows.
        threshold_ratio: Peak amplitude threshold relative to the max envelope peak (0 to 1).
    """
    sample_rate, data = wav.read(audio_path)

    # Convert stereo/multi-channel to mono
    if data.ndim > 1:
        data = np.mean(data, axis=1)

    # Normalize to [-1.0, 1.0]
    data = data.astype(np.float64)
    max_val = np.max(np.abs(data))
    if max_val > 0:
        data /= max_val

    # Compute amplitude envelope using Hilbert transform + short smoothing window
    analytic = signal.hilbert(data)
    envelope = np.abs(analytic)
    smooth_samples = max(1, int(sample_rate * 0.005))  # 5 ms smoothing
    envelope = np.convolve(envelope, np.ones(smooth_samples) / smooth_samples, mode="same")

    # Find peaks corresponding to physical impacts
    min_dist_samples = int(min_distance_s * sample_rate)
    prominence = threshold_ratio * np.max(envelope)
    peaks, _ = signal.find_peaks(
        envelope,
        distance=min_dist_samples,
        prominence=prominence,
    )

    raw_times_s = peaks / float(sample_rate)

    # Quantize to the audio hop grid to match pipeline decision stamps
    hop_s = hop_ms / sc.MS_PER_S
    quantized_s = [round(t / hop_s) * hop_s for t in raw_times_s]
    return quantized_s


def load_vision_timestamps(vision_arg: str, meta_path: Path | None = None) -> list[float]:
    """Load vision decided_s timestamps from vision_events.json, a float list, or CSV string."""
    offset_s = 0.0
    if meta_path is not None and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        offset_s = float(meta.get("audio_start_monotonic_s", 0.0))

    p = Path(vision_arg)
    if p.exists() and p.is_file():
        payload = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(payload, list):
            if payload and isinstance(payload[0], dict):
                return [float(ev["decided_s"]) - offset_s for ev in payload]
            return [float(x) - offset_s for x in payload]
        if isinstance(payload, dict) and "vision_decided_s" in payload:
            return [float(x) - offset_s for x in payload["vision_decided_s"]]
        raise ValueError(
            "Vision JSON must be a list of floats, a list of event dicts with 'decided_s', "
            "or {'vision_decided_s': [...]}."
        )
    return [float(x.strip()) - offset_s for x in vision_arg.split(",") if x.strip()]


def run_pipeline(
    audio_path: Path,
    vision_decided_s: list[float],
    hop_ms: float,
    frame_ms: float,
    window_s: float,
    min_distance_s: float,
    threshold_ratio: float,
) -> dict[str, Any]:
    raw_audio_s = extract_audio_blows_s(
        audio_path=audio_path,
        hop_ms=hop_ms,
        min_distance_s=min_distance_s,
        threshold_ratio=threshold_ratio,
    )

    paired_audio_s, paired_vision_s, coarse_skew_s = auto_pair_blows(
        raw_audio_s, vision_decided_s
    )

    # Stage C: Pair blows and compute calibration statistics
    samples_s = sc.skew_samples(paired_audio_s, paired_vision_s)
    cal = sc.calibration(samples_s)
    compensated_s = sc.compensate(samples_s, cal["skew_ms"] / sc.MS_PER_S)

    # Grid theoretical floor & coverage geometry
    rms_floor_ms = ((hop_ms**2 + frame_ms**2) / 12.0) ** 0.5
    knee = sc.coverage_knee(hop_ms=hop_ms, frame_ms=frame_ms)
    worst_case_ms = knee["full_ms"]

    # Floor diagnostic and Stage E window checks
    floor_check = sc.residual_against_floor(
        residual_ms_=cal["residual_ms"],
        residual_rms_ms=cal["residual_rms_ms"],
        rms_floor_ms=rms_floor_ms,
        worst_case_ms=worst_case_ms,
    )
    window_check = sc.window_covers_residual(
        window_s=window_s,
        residual_ms_=cal["residual_ms"],
    )
    window_cov = sc.coverage(
        half_width_ms=window_s * sc.MS_PER_S,
        hop_ms=hop_ms,
        frame_ms=frame_ms,
    )
    uncomp_half_ms = sc.uncompensated_half_window_ms(
        skew_ms=cal["skew_ms"],
        residual_ms_=cal["residual_ms"],
    )

    return {
        "inputs": {
            "audio_file": str(audio_path),
            "hop_ms": hop_ms,
            "frame_ms": frame_ms,
            "window_s": window_s,
        },
        "timestamps": {
            "raw_audio_count": len(raw_audio_s),
            "raw_vision_count": len(vision_decided_s),
            "blows_paired": len(paired_audio_s),
            "coarse_skew_s": round(coarse_skew_s, 6),
            "audio_decided_s": paired_audio_s,
            "vision_decided_s": paired_vision_s,
            "skew_samples_s": samples_s,
            "compensated_residuals_s": compensated_s,
        },
        "calibration": cal,
        "floor_analysis": floor_check,
        "coverage_geometry": {
            **knee,
            "declared_window_coverage": window_cov,
            "uncompensated_half_window_ms": uncomp_half_ms,
        },
        "window_check": window_check,
    }

def inspect_wav(audio_path: Path) -> dict[str, Any]:
    """Read frame count, sample rate, channels, and nominal duration from a WAV file."""
    with wave.open(str(audio_path), "rb") as wf:
        channels = wf.getnchannels()
        sample_width_bytes = wf.getsampwidth()
        nominal_hz = float(wf.getframerate())
        sample_frames = wf.getnframes()

    if sample_frames <= 0:
        raise cm.ClockError(f"{audio_path} contains 0 audio frames.")

    nominal_duration_s = sample_frames / nominal_hz
    return {
        "audio_file": str(audio_path),
        "channels": channels,
        "sample_width_bytes": sample_width_bytes,
        "nominal_hz": nominal_hz,
        "sample_frames": sample_frames,
        "nominal_duration_s": nominal_duration_s,
    }


def run_clock_analysis(
    audio_path: Path,
    elapsed_s: float | None,
    fps: float,
    hop_ms: float,
    budget_s: float,
    session_minutes: float,
    cam_rungs_ms: tuple[float, float, float, float],
    aud_rungs_ms: tuple[float, float, float, float],
) -> dict[str, Any]:
    """Run clock drift, quantisation floor, and latency ladder calculations."""
    wav_info = inspect_wav(audio_path)
    nominal_hz = wav_info["nominal_hz"]
    sample_frames = wav_info["sample_frames"]

    # Use measured wall-clock elapsed time if supplied; otherwise fall back to nominal duration
    actual_elapsed_s = elapsed_s if elapsed_s is not None else wav_info["nominal_duration_s"]

    # 1. Codec clock rate & crystal drift (Stage D)
    actual_hz = cm.sample_rate_from_count(samples=sample_frames, elapsed_s=actual_elapsed_s)
    ppm = cm.ppm_from_rates(actual_hz=actual_hz, nominal_hz=nominal_hz)
    sec_per_hr = cm.seconds_per_hour(ppm=ppm)
    session_s = session_minutes * 60.0
    session_drift_s = cm.drift_seconds(ppm=ppm, seconds=session_s)
    session_surplus = cm.surplus_samples(nominal_hz=nominal_hz, ppm=ppm, seconds=session_s)
    shelf_life_min = cm.minutes_to_exhaust(budget_s=budget_s, ppm=ppm)

    # 2. Grid quantisation floor (Stage A/C)
    f_ms = cm.frame_ms(fps=fps)
    floor = cm.quantisation_floor(hop_ms=hop_ms, frame_ms_=f_ms)

    # 3. Camera & Audio latency ladders and expected skew (Stage B)
    cam_ladder = cm.camera_ladder(*cam_rungs_ms)
    cam_shares = cm.ladder_share(cam_ladder)
    aud_ladder = cm.audio_ladder(*aud_rungs_ms)
    pred_skew_ms = cm.expected_skew_ms(
        audio_total_ms=aud_ladder["total_ms"],
        vision_total_ms=cam_ladder["total_ms"],
    )

    # 4. Example event triple & completeness validation
    sample_event = {
        "t_audio_capture": 0.0,
        "t_audio_available": aud_rungs_ms[1] / cm.MS_PER_S,
        "t_audio_decided": aud_ladder["total_ms"] / cm.MS_PER_S,
        "t_vision_capture": 0.0,
        "t_vision_available": cam_rungs_ms[1] / cm.MS_PER_S,
        "t_vision_decided": cam_ladder["total_ms"] / cm.MS_PER_S,
    }
    missing_fields = cm.stamps_complete(
        sample_event,
        required=(
            "t_audio_capture",
            "t_audio_available",
            "t_audio_decided",
            "t_vision_capture",
            "t_vision_available",
            "t_vision_decided",
        ),
    )
    audio_triple = cm.stamp_triple(
        capture_s=sample_event["t_audio_capture"],
        available_s=sample_event["t_audio_available"],
        decided_s=sample_event["t_audio_decided"],
    )
    vision_queue_ms = cm.queue_ms(
        capture_s=sample_event["t_vision_capture"],
        available_s=sample_event["t_vision_available"],
    )
    clk_agree_ms = cm.clock_agreement_ms([0.0, actual_elapsed_s], [0.0, actual_elapsed_s])

    return {
        "wav_metadata": wav_info,
        "clock_drift": {
            "elapsed_wall_s": actual_elapsed_s,
            "actual_hz": actual_hz,
            "ppm": ppm,
            "seconds_per_hour": sec_per_hr,
            "session_minutes": session_minutes,
            "session_drift_s": session_drift_s,
            "session_surplus_samples": session_surplus,
            "budget_s": budget_s,
            "minutes_to_exhaust_budget": shelf_life_min,
        },
        "quantisation_floor": {
            "fps": fps,
            "frame_ms": f_ms,
            "hop_ms": hop_ms,
            **floor,
        },
        "latency_ladders": {
            "camera_ladder_ms": cam_ladder,
            "camera_rung_shares": cam_shares,
            "audio_ladder_ms": aud_ladder,
            "expected_skew_ms": pred_skew_ms,
        },
        "stamp_validation": {
            "missing_fields": missing_fields,
            "clock_agreement_ms": clk_agree_ms,
            "vision_queue_ms": vision_queue_ms,
            "audio_stamp_triple": audio_triple,
        },
    }

def auto_pair_blows(
    audio_s: list[float],
    vision_s: list[float],
    max_skew_s: float = 2.0,
    bin_width_s: float = 0.05,
    match_tol_s: float = 0.20,
) -> tuple[list[float], list[float], float]:
    """Automatically align and 1-to-1 pair audio/vision timestamps despite misses or extras.

    Returns (paired_audio_s, paired_vision_s, coarse_skew_s).
    """
    if not audio_s or not vision_s:
        raise sc.SkewError("Cannot pair events: one of the timestamp lists is empty.")

    # 1. Estimate coarse skew via the densest histogram bin of pairwise differences (a - v)
    diffs = [a - v for a in audio_s for v in vision_s if abs(a - v) <= max_skew_s]
    if not diffs:
        raise sc.SkewError(
            f"No audio/vision pairs found within ±{max_skew_s}s. "
            "Check that both streams use the same monotonic clock."
        )

    bins = np.arange(-max_skew_s, max_skew_s + bin_width_s, bin_width_s)
    counts, edges = np.histogram(diffs, bins=bins)
    best_bin = int(np.argmax(counts))
    coarse_skew_s = float(0.5 * (edges[best_bin] + edges[best_bin + 1]))

    # 2. Greedily match closest pairs around the coarse skew (1-to-1)
    candidates = []
    for i, a in enumerate(audio_s):
        for j, v in enumerate(vision_s):
            err = abs((a - v) - coarse_skew_s)
            if err <= match_tol_s:
                candidates.append((err, i, j))
    candidates.sort()

    used_a: set[int] = set()
    used_v: set[int] = set()
    matched_idx: list[tuple[int, int]] = []
    for _, i, j in candidates:
        if i not in used_a and j not in used_v:
            used_a.add(i)
            used_v.add(j)
            matched_idx.append((i, j))

    # Keep chronological order
    matched_idx.sort(key=lambda pair: audio_s[pair[0]])
    paired_a = [audio_s[i] for i, _ in matched_idx]
    paired_v = [vision_s[j] for _, j in matched_idx]
    return paired_a, paired_v, coarse_skew_s



## Main function for clock model
def main_clock_model() -> None:
    parser = argparse.ArgumentParser(
        description="Analyze WAV codec clock drift, quantisation floor, and A/V latency ladders."
    )
    parser.add_argument("audio_file", type=Path, help="Path to input .wav file.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("clock_report.json"),
        help="Output JSON file path (default: clock_report.json).",
    )
    parser.add_argument(
        "--elapsed-s",
        type=float,
        default=None,
        help="Measured monotonic wall-clock capture duration in seconds (defaults to nominal WAV duration).",
    )
    parser.add_argument("--fps", type=float, default=30.0, help="Camera frame rate in FPS (default: 30.0).")
    parser.add_argument("--hop-ms", type=float, default=100.0, help="Audio hop interval in ms (default: 100.0).")
    parser.add_argument(
        "--budget-s",
        type=float,
        default=0.25,
        help="Declared fusion window budget in seconds (default: 0.25).",
    )
    parser.add_argument(
        "--session-minutes",
        type=float,
        default=110.0,
        help="Target session length in minutes for drift projection (default: 110.0).",
    )
    parser.add_argument(
        "--cam-rungs",
        type=float,
        nargs=4,
        default=(16.333, 100.0, 15.0, 35.0),
        metavar=("READOUT", "QUEUE", "PREPROCESS", "INFER"),
        help="Four camera ladder rungs in ms (default: 16.333 100.0 15.0 35.0).",
    )
    parser.add_argument(
        "--aud-rungs",
        type=float,
        nargs=4,
        default=(350.0, 100.0, 62.0, 200.0),
        metavar=("EVENT", "HOP", "INFER", "VOTE"),
        help="Four audio ladder rungs in ms (default: 350.0 100.0 62.0 200.0).",
    )

    args = parser.parse_args()

    report = run_clock_analysis(
        audio_path=args.audio_file,
        elapsed_s=args.elapsed_s,
        fps=args.fps,
        hop_ms=args.hop_ms,
        budget_s=args.budget_s,
        session_minutes=args.session_minutes,
        cam_rungs_ms=tuple(args.cam_rungs),
        aud_rungs_ms=tuple(args.aud_rungs),
    )

    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Clock report saved to {args.output}")


def main_skew_calib() -> None:
    parser = argparse.ArgumentParser(
        description="Extract audio blow timestamps and run A/V skew calibration."
    )
    parser.add_argument("audio_file", type=Path, help="Path to input .wav audio file.")
    parser.add_argument(
        "-v",
        "--vision",
        required=True,
        help="Path to JSON file with vision timestamps or comma-separated floats (e.g. '1.0,2.1,3.2').",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("calibration_output.json"),
        help="Output JSON file path (default: calibration_output.json).",
    )
    parser.add_argument(
        "--meta",
        type=Path,
        default=Path("capture_meta.json"),
        help="Path to capture_meta.json from capture_av.py for monotonic clock alignment.",
    )
    parser.add_argument("--hop-ms", type=float, default=100.0, help="Audio hop size in ms.")
    parser.add_argument("--frame-ms", type=float, default=33.333, help="Video frame interval in ms.")
    parser.add_argument("--window-s", type=float, default=0.100, help="Declared fusion half-window in seconds.")
    parser.add_argument(
        "--min-distance-s",
        type=float,
        default=0.25,
        help="Minimum separation between detected audio blows in seconds.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.25,
        help="Peak detection prominence ratio relative to max amplitude (0.0 - 1.0).",
    )

    args = parser.parse_args()

    vision_ts = load_vision_timestamps(args.vision, meta_path=args.meta)
    result = run_pipeline(
        audio_path=args.audio_file,
        vision_decided_s=vision_ts,
        hop_ms=args.hop_ms,
        frame_ms=args.frame_ms,
        window_s=args.window_s,
        min_distance_s=args.min_distance_s,
        threshold_ratio=args.threshold,
    )

    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Calibration written to {args.output}")


if __name__ == "__main__":
    # Run the functions one by one
    # to run skew_calib function
    main_skew_calib()

    # to run clock_model function
    # main_clock_model()
