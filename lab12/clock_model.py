from __future__ import annotations

import math
from typing import Any, Iterable, Sequence

# Milliseconds in a second. Spelled once because this module converts in six
# places and 100 written for 1000 is the arithmetic slip that survives review.
MS_PER_S = 1000.0

# One part per million as a fraction, and the seconds an hour that one part per
# million costs: 1e-6 * 3600 = 0.0036. The second constant is the one worth
# having by name, because "parts per million" and "seconds per hour" are the two
# units a drift is quoted in and the conversion between them is a number nobody
# remembers.
PPM = 1e-6
SECONDS_PER_HOUR_PER_PPM = 0.0036

# The variance of a uniform error over a cell of width w is w^2 / 12. This
# constant is that twelve, named so that the expression in `rms_skew_ms` reads
# as the formula it is rather than as a magic number.
UNIFORM_VARIANCE_DIVISOR = 12.0

# The four rungs of the camera ladder, in the order Lecture 12 slide 9 draws
# them. The order matters here because `ladder_share` reports against it.
RUNGS = ("readout", "queue", "preprocess", "infer")

# The four rungs of the audio ladder, inherited from Lab 11 unchanged.
AUDIO_RUNGS = ("event", "hop", "infer", "vote")


class ClockError(ValueError):
    """A timing input this module refuses to do arithmetic on."""


def _positive(v: Any, what: str) -> float:
    """A duration, a rate or a grid spacing. Zero is not allowed and here is why.

    Every quantity guarded by this function ends up in a denominator or is a
    cell width. A zero grid spacing is a pipeline that can place an event
    anywhere, which is a claim no sampled system can make, and a zero elapsed
    time is a stopwatch that was never started.
    """
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ClockError(f"{what} is {v!r}, which is not a number.")
    f = float(v)
    if not math.isfinite(f):
        raise ClockError(f"{what} is {f}, which is not a finite number.")
    if f <= 0.0:
        raise ClockError(
            f"{what} is {f}. A grid spacing, a duration or a rate of zero "
            "makes this arithmetic divide by nothing, and the reason it is "
            "zero is almost always that the field was left for later."
        )
    return f


def _nonneg(v: Any, what: str) -> float:
    """A rung of a ladder. Zero is allowed; negative is two clocks.

    A preprocessing step that costs nothing measurable is a real outcome on a
    board with a hardware scaler. A step that costs less than nothing is a
    subtraction between a stamp taken from one clock and a stamp taken from
    another, and no ladder built on top of it means anything.
    """
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ClockError(f"{what} is {v!r}, which is not a number.")
    f = float(v)
    if not math.isfinite(f):
        raise ClockError(f"{what} is {f}, which is not a finite number.")
    if f < 0.0:
        raise ClockError(
            f"{what} is {f}. A negative rung means the later stamp is earlier "
            "than the earlier one, which is two clocks rather than a fast "
            "stage, and Stage A exists to make that impossible."
        )
    return f


def _finite(v: Any, what: str) -> float:
    """A signed quantity: a skew, a drift, a difference of two ladders."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ClockError(f"{what} is {v!r}, which is not a number.")
    f = float(v)
    if not math.isfinite(f):
        raise ClockError(f"{what} is {f}, which is not a finite number.")
    return f


def _count(v: Any, what: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ClockError(f"{what} is {v!r}, which is not a count.")
    return v


def frame_ms(fps: float) -> float:
    """Milliseconds between frames, from frames per second.

    One line, and it is here as a named function rather than inline for two
    reasons. The first is that `1000 / fps` and `1 / fps` differ by a factor of
    a thousand and both are plausible-looking numbers; the second is that this
    is the *cell width* of the video grid, not the time a frame takes to
    arrive, and giving it a name is the only place that distinction can be
    written down.

    At 30 fps this is 33.333 ms. At 60 it is 16.667. It does not depend on the
    resolution, the exposure or the model.
    """
    return MS_PER_S / _positive(fps, "fps")


def worst_case_skew_ms(hop_ms: float, frame_ms_: float) -> float:
    """The largest skew two grids can produce before anything has gone wrong.

    An audio decision can be up to half a hop away from the moment the sound
    happened, because that is how far the nearest hop boundary can be. A frame
    can be up to half a frame away for the same reason. If both errors point the
    same way -- and nothing stops them -- the two decisions are half a hop plus
    half a frame apart.

    At a 100 ms hop and 33.333 ms frames this is 50 + 16.667 = 66.667 ms, and
    it is a floor rather than a budget: no amount of engineering removes it
    without changing one of the two grids.
    """
    return _positive(hop_ms, "hop_ms") / 2.0 + _positive(frame_ms_, "frame_ms") / 2.0


def rms_skew_ms(hop_ms: float, frame_ms_: float) -> float:
    """The same disagreement if the two grid errors are independent.

    Each error is uniform over its own cell, so each has variance `w^2 / 12`,
    and independent errors add in variance rather than in magnitude. The root
    of the sum is the number to quote when you want a typical skew rather than
    a bound.

    At 100 and 33.333 this is 30.429 ms, which is 2.19 times smaller than the
    worst case. Quoting the wrong one of the two is not a rounding difference;
    it is the difference between a window that is generous and a window that is
    marginal.

    The independence assumption is worth one sentence of doubt. It holds when
    the two pipelines are driven by different clocks and different interrupts,
    which on one board with one crystal they are not quite. Lecture 12 slide 38
    is about exactly that, and the answer is that the *grids* are still
    independent even when the oscillator is shared, because the phase of the
    hop against the phase of the frame is not controlled by anything.
    """
    a = _positive(hop_ms, "hop_ms")
    b = _positive(frame_ms_, "frame_ms")
    return math.sqrt((a * a + b * b) / UNIFORM_VARIANCE_DIVISOR)


def quantisation_floor(hop_ms: float, frame_ms_: float) -> dict[str, Any]:
    pass


def stamp_triple(capture_s: float, available_s: float,
                 decided_s: float) -> dict[str, float]:
    pass


def clock_agreement_ms(readings_a: Sequence[float],
                       readings_b: Sequence[float]) -> float:
    pass


def queue_ms(capture_s: float, available_s: float) -> float:
    """The rung nobody measures: capture to first touch, in milliseconds.

    This is one subtraction and it is the point of Stage B. Nothing you wrote
    puts a frame in a buffer -- the driver did, or the compositor did, or the
    USB stack did while it negotiated bandwidth -- so the only way to see it is
    to stamp the frame when the sensor exposed it and stamp it again when your
    code first had it.

    A result near zero is a real and interesting outcome: it means your capture
    path has no compositor in it, your ladder is around 66 ms rather than 166,
    and your skew against audio is *larger* than the handout's rather than
    smaller. Say so in the notes; it is a finding about your board.
    """
    c = _nonneg(capture_s, "capture_s")
    a = _nonneg(available_s, "available_s")
    if a < c:
        raise ClockError(
            f"available_s is {a} and capture_s is {c}. The frame became "
            "available before it was captured, which means the two stamps "
            "came from different clocks or the arguments are the wrong way "
            "round."
        )
    return (a - c) * MS_PER_S


def camera_ladder(readout_ms: float, queue_ms_: float, preprocess_ms: float,
                  infer_ms: float) -> dict[str, float]:
    """The four rungs of the vision delay and their total, in milliseconds.

    Returns the four named rungs plus `total_ms`.

        readout      the frame has to finish being read out of the sensor
        queue        it sat in a buffer between the driver and you
        preprocess   resize, normalise, layout
        infer        the model

    The second one is why this function takes four arguments rather than three.
    Every ladder anybody writes without being made to has three rungs, because
    three of them are in code you wrote and one is not, and the missing rung is
    the largest of the four on most capture paths. At the handout's numbers
    it is 100 ms out of 166.333, which is sixty per cent of the answer.

    Nothing here is measured by this function. All four numbers come from
    Stage B, and the only arithmetic is the sum -- which is exactly why it is
    worth writing down, because a sum of four measured things is checkable and
    a single measured total is not.
    """
    r = _nonneg(readout_ms, "readout_ms")
    q = _nonneg(queue_ms_, "queue_ms")
    p = _nonneg(preprocess_ms, "preprocess_ms")
    i = _nonneg(infer_ms, "infer_ms")
    return {
        "readout_ms": r,
        "queue_ms": q,
        "preprocess_ms": p,
        "infer_ms": i,
        "total_ms": r + q + p + i,
    }


def ladder_share(ladder: dict[str, float]) -> dict[str, float]:
    """What fraction of the total each rung is, keyed by rung name.

    Takes what `camera_ladder` returned. Returns one entry per rung, summing to
    1.0, and the key is the bare rung name -- `queue`, not `queue_ms` --
    because a share is not in milliseconds and a suffix that says it is would
    be a unit error waiting to be pasted into a table.

    The reason to have this at all is that a ladder of four numbers invites the
    eye to the largest one, and the largest one is not always the one worth
    attacking. A 25 ms model that is 15 per cent of the total is not where the
    afternoon goes.
    """
    if not isinstance(ladder, dict):
        raise ClockError(f"ladder is {type(ladder).__name__}, not an object.")
    total = _positive(ladder.get("total_ms"), "ladder['total_ms']")
    out: dict[str, float] = {}
    for rung in RUNGS:
        key = f"{rung}_ms"
        if key not in ladder:
            raise ClockError(
                f"the ladder has no {key!r}. All four rungs are required, "
                "including the one that was zero, because a rung that is "
                "absent and a rung that is zero mean different things and "
                "only one of them has been measured."
            )
        out[rung] = _nonneg(ladder[key], f"ladder['{key}']") / total
    return out


def audio_ladder(event_ms: float, hop_ms: float, infer_ms: float,
                 vote_ms: float) -> dict[str, float]:
    """Lab 11's four rungs, inherited unchanged, and their total.

    Returns the four named rungs plus `total_ms`.

        event    half the word has to have happened before it is a word
        hop      the decision waits for the next hop boundary
        infer    the model
        vote     k-of-n cannot answer before the k-th window is scored

    This is here rather than imported from Lab 11 because a lab that depended
    on the previous lab's tree would not run on its own, and because the
    fourth rung is the one this lab needs students to have in front of them:
    at the handout's numbers it is 200 ms of the 712, and it is the rung Lab 11
    existed to make visible.

    The point of computing both ladders in the same units in the same module is
    that the skew is their difference, and a difference of two numbers that
    were derived in two files with two conventions is the classic way to get a
    factor of a thousand into a result that still looks plausible.
    """
    e = _nonneg(event_ms, "event_ms")
    h = _nonneg(hop_ms, "hop_ms")
    i = _nonneg(infer_ms, "infer_ms")
    v = _nonneg(vote_ms, "vote_ms")
    return {
        "event_ms": e,
        "hop_ms": h,
        "infer_ms": i,
        "vote_ms": v,
        "total_ms": e + h + i + v,
    }


def expected_skew_ms(audio_total_ms: float, vision_total_ms: float) -> float:
    """Audio ladder minus vision ladder: what the plan says the skew will be.

    Signed, and the sign is the whole content. Positive means audio decides
    later than vision, which is the ordinary case because the audio ladder
    carries a vote and the vision one does not. At the handout's numbers it is
    712 minus 166.333, which is **545.667 ms**, and that is more than half a
    second of disagreement between two sensors bolted to the same board,
    predicted before either one has been switched on.

    Negative is not an error and the function does not treat it as one. A camera
    behind a compositor and a microphone with no vote can easily come out the
    other way, and a student who gets a negative number here has measured
    something true about their board.

    What makes this number worth computing before the bench rather than after
    is that Stage C measures the same quantity a completely different way -- by
    hitting a block of wood -- and the two are allowed to disagree. When they
    do, the difference is a rung nobody instrumented.
    """
    return _nonneg(audio_total_ms, "audio_total_ms") - _nonneg(
        vision_total_ms, "vision_total_ms")


def sample_rate_from_count(samples: int, elapsed_s: float) -> float:
    """The rate the codec actually ran at: samples divided by wall seconds.

    The codec was asked for 16,000 Hz. The number it delivers is
    `samples / elapsed_s` and it is not 16,000, because the crystal that clocks
    the codec is a component with a tolerance and not a definition.

    `elapsed_s` has to be read from the same monotonic clock everything else in
    this lab uses, and it has to bracket the capture rather than the process:
    the seconds between the first sample and the last, not the seconds the
    script was alive.

    If this comes back at exactly twice the nominal rate you counted bytes and
    the audio is 16-bit. If it comes back at a third, you counted samples across
    three channels. Both of those produce a `ppm` in the tens of thousands,
    which is the tell.
    """
    n = _count(samples, "samples")
    t = _positive(elapsed_s, "elapsed_s")
    return n / t


def ppm_from_rates(actual_hz: float, nominal_hz: float) -> float:
    """How far the codec is from what it claimed, in parts per million.

    `(actual - nominal) / nominal * 1e6`, signed, and the sign says which way.
    A crystal that runs fast delivers more samples than it should and comes out
    positive; one that runs slow is negative and is exactly as normal.

    Parts per million is the unit because the numbers are otherwise unreadable:
    16,008 Hz against 16,000 is 500 ppm, and 500 ppm is a sentence anybody can
    reason about while 8 Hz is not.

    A consumer crystal is specified somewhere between 20 and 100 ppm and a
    cheap one drifts further with temperature. Anything past about 10,000 is
    not an oscillator; it is a counting error.
    """
    a = _positive(actual_hz, "actual_hz")
    n = _positive(nominal_hz, "nominal_hz")
    return (a - n) / n * 1e6


def seconds_per_hour(ppm: float) -> float:
    """Parts per million turned into seconds of drift per hour of running.

    One part per million for one hour is 3600e-6 seconds, which is 0.0036, so
    this is `ppm * 0.0036` and nothing else. It is a named function because it
    is the conversion that makes a drift figure mean something: 100 ppm is
    0.36 seconds an hour, 50 ppm is 0.18, and 20 ppm is 0.072.

    Signed, like `ppm`. The magnitude is what exhausts a budget and the sign is
    what says whether your audio ends up ahead of or behind your video.
    """
    return _finite(ppm, "ppm") * SECONDS_PER_HOUR_PER_PPM


def drift_seconds(ppm: float, seconds: float) -> float:
    """Seconds of accumulated error after running for `seconds` at `ppm`.

    `ppm * 1e-6 * seconds`, signed. The reason this is separate from
    `seconds_per_hour` is that a session is 110 minutes and not an hour, and
    converting to an hourly figure and back is where the factor of 1.83 gets
    lost.

    This is the function that makes the drift argument concrete. A skew you
    measured once at 546 ms is not 546 ms an hour later, and how far it has
    moved is this number.
    """
    return _finite(ppm, "ppm") * PPM * _nonneg(seconds, "seconds")


def minutes_to_exhaust(budget_s: float, ppm: float) -> float:
    """How long a fixed skew compensation survives before it is out of budget.

    The budget is what you are prepared to be wrong by -- in this lab, the
    window you declared. The drift eats it at `|ppm| * 1e-6` seconds per
    second, so the answer is `budget / (|ppm| * 1e-6) / 60`.

    Taken over the magnitude of `ppm`, because drifting the wrong way exhausts
    a budget exactly as fast as drifting the right way.

    At a quarter-second budget and 100 ppm this is 41.7 minutes, which is
    shorter than one session of this course. At the 500 ppm the handout's
    Stage D reports it is 8.3 minutes, which is shorter than one stage. That is
    the result: **a skew constant is not a constant, it is a measurement with a
    shelf life**, and this function is where the shelf life gets a number.

    A `ppm` of exactly zero returns infinity, which is correct and is also the
    tell that the drift was assumed rather than measured.
    """
    b = _positive(budget_s, "budget_s")
    p = abs(_finite(ppm, "ppm"))
    if p == 0.0:
        return math.inf
    return b / (p * PPM) / 60.0


def surplus_samples(nominal_hz: float, ppm: float, seconds: float) -> float:
    """How many samples more (or fewer) than nominal arrive in `seconds`.

    `nominal_hz * ppm * 1e-6 * seconds`, signed. Ten minutes at 16 kHz and
    500 ppm is 4,800 samples, which is 0.3 seconds of audio that exists and
    was not expected.

    This is the same fact as `drift_seconds` counted in the other unit, and
    both are here because the two failure modes look different. A pipeline that
    indexes by sample and assumes the rate loses time; a pipeline that reads a
    fixed number of samples per block and assumes each block is 100 ms
    accumulates this surplus in a buffer until something overflows.
    """
    return (_positive(nominal_hz, "nominal_hz") * _finite(ppm, "ppm") * PPM
            * _nonneg(seconds, "seconds"))


def stamps_complete(event: dict[str, Any],
                    required: Iterable[str]) -> list[str]:
    """Which of the required time fields this record is missing, in order.

    Returns a list of names, empty when the record is complete. A list rather
    than a boolean, because "incomplete" is not actionable and "missing
    `t_vision_capture`" is, and because the same three fields go missing on
    every student's first attempt: the three `capture` stamps, which are the
    ones that have to be recovered from the driver rather than read off a
    clock.

    A field present and set to `None` counts as missing. A field present and
    set to zero does not: zero is a legitimate stamp on a run whose clock was
    zeroed at the start, and treating it as absent would be the falsy-value bug
    this course has now seen in four labs.
    """
    if not isinstance(event, dict):
        raise ClockError(f"event is {type(event).__name__}, not an object.")
    return [k for k in required if event.get(k) is None]
