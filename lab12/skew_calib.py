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
    """One skew per blow, in seconds, audio minus vision.

    The two lists are the `decided` stamps from the two pipelines for the same
    physical events, in the same order. The result is signed and positive means
    audio decided later, which is the ordinary direction because the audio
    ladder carries a vote.

    Pairing by position is what this function does and it is what makes it
    fragile. The lists came from a stage where somebody hit a block of wood
    five times and both pipelines were supposed to notice all five. If one
    pipeline missed a blow, the lists are still both lists of numbers, they are
    still both sorted, and every pair after the miss is wrong by one blow --
    which shows up as a spread of hundreds of milliseconds rather than tens.
    So the lengths are checked, and `blows_attempted` against `blows_paired` in
    the session is the other half of the same guard.
    """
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
    """The constant to subtract, in seconds: the arithmetic mean of the blows.

    The mean rather than the median, and this is a choice rather than a
    default. The median is the robust estimator and would be the right one if
    the errors here were heavy-tailed. They are not: they are two bounded
    uniform grid errors plus whatever jitter the capture path has, so every
    sample carries information and throwing away all but the middle one throws
    away four fifths of five blows.

    If one of your blows is a clear outlier, the answer is not to switch to a
    median quietly. It is to say in `notes` which blow and why, and to leave it
    in `skew_samples_s` so that the discard is visible.
    """
    s = _samples(samples, "samples")
    return sum(s) / len(s)


def skew_spread_ms(samples: Sequence[float]) -> float:
    """Largest minus smallest, in milliseconds. The honest width.

    The spread is not the uncertainty on the mean and this lab records both,
    because they answer different questions and students routinely report one
    for the other. The spread says how variable the skew is; the standard error
    says how well you know its centre. Five blows spanning 90 ms give a centre
    known to about 16 ms, and quoting the 16 as though it bounded the skew
    would be a claim nearly three times stronger than the data supports.

    A spread of zero over more than one blow is not a very good measurement. It
    is two lists that are the same list, and `residual_against_floor` is where
    that gets caught.
    """
    s = _samples(samples, "samples")
    return (max(s) - min(s)) * MS_PER_S


def skew_stderr_ms(samples: Sequence[float]) -> float:
    """The standard error of the mean, in milliseconds.

    Sample standard deviation with the `n - 1` denominator, divided by the root
    of `n`. The `n - 1` matters at five blows: dividing by five instead of four
    understates the deviation by eleven per cent, and this is a stage where
    five is a realistic count.

    Returns zero for a single sample rather than raising, because the caller
    that wants a refusal at low counts is `calibration`, and it refuses on the
    count rather than on a division. A single blow has no standard error and
    zero is the wrong answer, which is precisely why nothing in this lab reads
    this function's output without going through `calibration` first.
    """
    s = _samples(samples, "samples")
    n = len(s)
    if n < 2:
        return 0.0
    m = sum(s) / n
    var = sum((x - m) ** 2 for x in s) / (n - 1)
    return math.sqrt(var) / math.sqrt(n) * MS_PER_S


def calibration(samples: Sequence[float]) -> dict[str, Any]:
    """The whole of Stage C's answer: constant, uncertainty, spread, residual.

    Returns `n`, `skew_ms`, `skew_ms_uncertainty`, `skew_spread_ms`,
    `residual_ms` -- the largest magnitude left after the mean has been
    subtracted from every blow -- and `residual_rms_ms`, the root mean square
    of the same magnitudes.

    Both residuals, because they are compared against different things. The
    maximum is what the window has to cover, and it is compared against the
    worst-case grid error. The rms is what says whether the measurement is
    physically possible at all, and it is compared against the rms floor. A
    maximum compared against an rms floor is apples against oranges and reads
    about a third too high, which is exactly the direction that hides the bug
    the floor check exists to find.

    **Refuses fewer than three blows.** Two points always have a mean, always
    have a spread, and give a standard error that is a number rather than an
    estimate. The refusal is the point of the function: a calibration is not a
    constant, it is a constant with an error bar, and below three blows there
    is no error bar to put on it. The handout asks for five and expects one or
    two to be unusable.

    The residual is a maximum rather than an rms, deliberately. The window in
    Stage E has to cover the *worst* pair it will see, not the typical one, and
    a residual quoted as an rms would make a window look about a third wider
    than it is.
    """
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
    """Subtract the constant from every blow, and hand back what is left.

    Separated from `calibration` because the constant you subtract at the bench
    is not always the mean of the blows in front of you. It might be last
    week's calibration, which is exactly the case Stage D is about: the
    constant has a shelf life, and the way to find out whether it has expired
    is to subtract the old one from new blows and look at what is left.

    Sign convention, stated once because getting it backwards doubles the
    offset instead of removing it and the symptom is identical to not
    compensating at all: `skew = audio - vision`, so compensating means
    subtracting the skew *from the audio times*, which is what this does.
    """
    s = _samples(samples, "samples")
    k = _finite(skew_s, "skew_s")
    return [x - k for x in s]


def residual_ms(compensated: Sequence[float]) -> float:
    """The largest magnitude left after compensation, in milliseconds.

    This is the number the window has to cover. Not the mean of the
    magnitudes, not their rms: the largest, because a window sized to the
    typical residual misses the atypical pair and the atypical pair is the
    event somebody will ask about.
    """
    c = _samples(compensated, "compensated")
    return max(abs(x) for x in c) * MS_PER_S


def residual_against_floor(residual_ms_: float, residual_rms_ms: float,
                           rms_floor_ms: float,
                           worst_case_ms: float) -> dict[str, Any]:
    """Where the residual sits against the floor the two grids impose.

    Takes both residuals from `calibration` and compares each against the
    quantity it belongs with: the rms against the rms floor, the maximum
    against the worst case.

    Returns `residual_ms`, `residual_rms_ms`, `rms_floor_ms`, `worst_case_ms`,
    `ratio_to_rms` -- the rms residual over the rms floor -- and `verdict`,
    one of four strings:

        "below_floor"    smaller than the grids allow: a bug, see below
        "at_floor"       between the rms and the worst case: nothing left to win
        "above_floor"    between the worst case and three times it: jitter
        "far_above"      more than three times the worst case: something else

    **"below_floor" is the interesting one and it is a bug rather than a
    triumph.** Two independent grids of 100 ms and 33.333 ms have an rms
    disagreement of 30.429 ms before anything has gone wrong, and no
    engineering removes it without changing a grid. An rms residual under that
    means the two streams are not independent -- almost always because both
    "detectors" are reading one event source in the harness, which produces a
    residual of essentially zero and a spread to match.

    "at_floor" is the good outcome and it is also the end of the road: more
    blows shrink the standard error on the constant, and they do not shrink the
    residual at all, because the residual is quantisation and quantisation is
    not noise you can average away.

    "far_above" points at Stage B. If the residual is 200 ms and the floor is
    30, the skew is not a constant, which usually means one of the ladders is
    not a constant, and `queue_p95_ms` against `queue_ms` is the first place to
    look.
    """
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
    """How wide a window would have to be if you never subtracted the skew.

    `|skew| + residual`. At the handout's numbers that is 545.6 plus 45.6,
    which is **591.2 ms of half-width, or 1.182 seconds end to end**, to cover
    a disagreement whose irreducible part is 46 ms.

    The reason to compute this is that "just use a wide window" is the first
    idea everybody has and it sounds cheap. It is not: accidental coincidences
    are linear in the window, so a window 13 times wider costs 13 times the
    false pairings, and at that width a window is longer than the events it is
    supposed to be separating. Measuring the constant once and subtracting it
    is the difference between a window of a quarter of a second and a window
    longer than a spoken word.
    """
    return abs(_finite(skew_ms, "skew_ms")) + _nonneg(residual_ms_, "residual_ms")


def summaries_agree(stated: dict[str, Any], recomputed: dict[str, Any],
                    tol_ms: float) -> list[str]:
    """Which of Stage C's summaries disagree with the raw list, by name.

    Returns a list of field names, empty when everything agrees. Compares
    `skew_ms`, `skew_ms_uncertainty`, `skew_spread_ms` and `residual_ms`, and
    skips any field the student recorded as `None` rather than calling it a
    disagreement, because a missing uncertainty is a different finding with its
    own verdict.

    **Where a summary disagrees with the list, the list wins.** The list is the
    evidence and the summaries are arithmetic over it, so a disagreement means
    one of three things: an arithmetic slip, a unit error, or a blow that was
    taken out of the mean and left in the list. The third is the one worth
    catching, and it is invisible to every other check in this lab.
    """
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