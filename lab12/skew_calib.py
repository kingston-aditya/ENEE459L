from __future__ import annotations

import math
from typing import Any, Sequence

MS_PER_S = 1000.0

# Fewer paired blows than this and there is no uncertainty to quote. Two points
# have a mean and a spread; the standard error of two points is a number you
# can compute and should not divide by.
BLOWS_MIN = 3

# How far below the quantisation floor a residual has to fall before it is
# called a bug rather than a good afternoon. Ten per cent: measurement luck
# over five blows can put a maximum a little under the rms, and the failure
# this guards against -- both streams reading one event source -- produces a
# residual of essentially zero rather than one that is five per cent low.
FLOOR_SLACK = 0.90

# How much wider than the residual a window has to be before the margin is
# comfortable rather than nominal. Two is not a principle; it is the point at
# which one bad blow stops changing the answer.
COMFORTABLE_MARGIN = 2.0


class SkewError(ValueError):
    """A calibration input this module refuses to draw a conclusion from."""


def _finite(v: Any, what: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise SkewError(f"{what} is {v!r}, which is not a number.")
    f = float(v)
    if not math.isfinite(f):
        raise SkewError(f"{what} is {f}, which is not a finite number.")
    return f


def _positive(v: Any, what: str) -> float:
    f = _finite(v, what)
    if f <= 0.0:
        raise SkewError(
            f"{what} is {f}. A grid spacing, a window or a duration of zero "
            "makes this arithmetic meaningless rather than strict."
        )
    return f


def _nonneg(v: Any, what: str) -> float:
    f = _finite(v, what)
    if f < 0.0:
        raise SkewError(
            f"{what} is {f}. This is a width taken over magnitudes and it has "
            "no sign; if you subtracted one from the other, take the absolute "
            "value."
        )
    return f


def _samples(values: Sequence[float], what: str) -> list[float]:
    if isinstance(values, (str, bytes)) or not hasattr(values, "__iter__"):
        raise SkewError(f"{what} is {values!r}, which is not a sequence.")
    out = [_finite(v, f"{what}[{i}]") for i, v in enumerate(values)]
    if not out:
        raise SkewError(
            f"{what} is empty. A calibration over no blows is not a "
            "calibration with a large uncertainty; it is an absence, and the "
            "difference matters because the first has a number and the second "
            "does not."
        )
    return out


def skew_samples(audio_decided_s: Sequence[float],
                 vision_decided_s: Sequence[float]) -> list[float]:
    a = _samples(audio_decided_s, "audio_decided_s")
    v = _samples(vision_decided_s, "vision_decided_s")
    if len(a) != len(v):
        raise SkewError(
            f"{len(a)} audio decisions against {len(v)} vision decisions. One "
            "pipeline missed a blow, and pairing what is left by position "
            "makes every pair after the miss a pair of different events."
        )
    return [x - y for x, y in zip(a, v)]


def skew_mean_s(samples: Sequence[float]) -> float:
    s = _samples(samples, "samples")
    return sum(s) / len(s)


def skew_spread_ms(samples: Sequence[float]) -> float:
    s = _samples(samples, "samples")
    return (max(s) - min(s)) * MS_PER_S


def skew_stderr_ms(samples: Sequence[float]) -> float:
    s = _samples(samples, "samples")
    n = len(s)
    if n < 2:
        return 0.0
    m = sum(s) / n
    var = sum((x - m) ** 2 for x in s) / (n - 1)
    return math.sqrt(var) / math.sqrt(n) * MS_PER_S


def calibration(samples: Sequence[float]) -> dict[str, Any]:
    s = _samples(samples, "samples")
    n = len(s)
    if n < BLOWS_MIN:
        raise SkewError(
            f"{n} usable blow(s). A calibration needs at least {BLOWS_MIN}, "
            "because below three there is no uncertainty to put on the "
            "constant and a constant without one is a number somebody will "
            "subtract for the rest of the semester without re-measuring."
        )
    m = sum(s) / n
    comp = [x - m for x in s]
    return {
        "n": n,
        "skew_ms": m * MS_PER_S,
        "skew_ms_uncertainty": skew_stderr_ms(s),
        "skew_spread_ms": skew_spread_ms(s),
        "residual_ms": max(abs(c) for c in comp) * MS_PER_S,
        "residual_rms_ms": math.sqrt(sum(c * c for c in comp) / n) * MS_PER_S,
    }


def compensate(samples: Sequence[float], skew_s: float) -> list[float]:
    s = _samples(samples, "samples")
    k = _finite(skew_s, "skew_s")
    return [x - k for x in s]


def residual_ms(compensated: Sequence[float]) -> float:
    c = _samples(compensated, "compensated")
    return max(abs(x) for x in c) * MS_PER_S


def residual_against_floor(residual_ms_: float, residual_rms_ms: float,
                           rms_floor_ms: float,
                           worst_case_ms: float) -> dict[str, Any]:
    r = _nonneg(residual_ms_, "residual_ms")
    rr = _nonneg(residual_rms_ms, "residual_rms_ms")
    rms = _positive(rms_floor_ms, "rms_floor_ms")
    wc = _positive(worst_case_ms, "worst_case_ms")
    if rr > r + 1e-9:
        raise SkewError(
            f"the rms residual is {rr} and the maximum is {r}. A root mean "
            "square of a set of magnitudes cannot exceed the largest of them, "
            "so these two were computed over different sets of blows."
        )
    if wc < rms:
        raise SkewError(
            f"the worst case is {wc} and the rms floor is {rms}. The worst "
            "case bounds the rms by construction, so these two were computed "
            "from different pairs of grids."
        )
    if rr < rms * FLOOR_SLACK:
        verdict = "below_floor"
    elif r <= wc:
        verdict = "at_floor"
    elif r <= 3.0 * wc:
        verdict = "above_floor"
    else:
        verdict = "far_above"
    return {
        "residual_ms": r,
        "residual_rms_ms": rr,
        "rms_floor_ms": rms,
        "worst_case_ms": wc,
        "ratio_to_rms": rr / rms,
        "verdict": verdict,
    }


def window_covers_residual(window_s: float, residual_ms_: float) -> dict[str, Any]:
    pass


def coverage(half_width_ms: float, hop_ms: float, frame_ms: float) -> float:
    pass


def coverage_knee(hop_ms: float, frame_ms: float) -> dict[str, float]:
    pass


def uncompensated_half_window_ms(skew_ms: float, residual_ms_: float) -> float:
    return abs(_finite(skew_ms, "skew_ms")) + _nonneg(residual_ms_, "residual_ms")


def summaries_agree(stated: dict[str, Any], recomputed: dict[str, Any],
                    tol_ms: float) -> list[str]:
    tol = _positive(tol_ms, "tol_ms")
    out: list[str] = []
    for k in ("skew_ms", "skew_ms_uncertainty", "skew_spread_ms",
              "residual_ms", "residual_rms_ms"):
        if k not in recomputed:
            raise SkewError(f"the recomputed summaries have no {k!r}.")
        said = stated.get(k)
        if said is None:
            continue
        if abs(_finite(said, f"stated[{k!r}]")
               - _finite(recomputed[k], f"recomputed[{k!r}]")) > tol:
            out.append(k)
    return out