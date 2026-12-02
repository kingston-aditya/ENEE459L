from __future__ import annotations

from typing import Any

SCHEMA_VERSION = "1.0"
LAB = "lab12"

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_UNKNOWN = 2
EXIT_MALFORMED = 3

# Seconds in an hour. Spelled once, because "per hour" appears in three modules
# and 3600 written out in each of them is three places for a 360 to hide.
SECONDS_PER_HOUR = 3600.0

# One part per million, as a fraction. Named because `1e-6` on its own in a
# drift expression reads as a tolerance and is not one.
PPM = 1e-6

# The letters Lab 12's stages are named with. Lettered, never numbered, and in
# the order the handout runs them.
STAGES = ("A", "B", "C", "D", "E")

# The three stamps every pipeline writes per event, in the order they happen.
# `capture` is when the world did it, `available` is when your process could
# first see it, and `decided` is when the model had an answer. Lecture 12
# slide 12 draws them as a ladder and this is the rung order.
STAMP_KINDS = ("capture", "available", "decided")

# The four rungs of the camera ladder, in the order Lecture 12 slide 9 draws
# them and the order `clock.camera_ladder` returns them.
LADDER_RUNGS = ("readout", "queue", "preprocess", "infer")

# The seven times on a fused record. Six stamps and the one chosen from them.
EVENT_TIMES = ("t_audio_capture", "t_audio_available", "t_audio_decided",
               "t_vision_capture", "t_vision_available", "t_vision_decided",
               "t_event")

# The two fusion rules this lab implements. `AND` demands both streams inside
# the window; `OR` takes either. Lecture 12 Part 3 costs both.
RULES = ("AND", "OR")

# What has to be the same across everything in one session before any two
# numbers in it can be laid side by side. The same five as Labs 07 through 11.
FIXED_CONDITIONS = ("power_mode", "jetpack", "trt_version", "cuda_version",
                    "compute_capability")

# The clock this lab is about. A string, compared exactly, because the failure
# this guards against is not a typo -- it is somebody reaching for the obvious
# name and getting wall time.
CLOCK_NAME = "time.monotonic"

# How far two processes' readings of the same clock may disagree before the
# clock is not one clock. A millisecond is generous: two Python processes
# reading `time.monotonic()` in the same second on the same board agree to
# tens of microseconds, and anything at the millisecond scale is a second
# source that has not been found yet.
CLOCK_AGREEMENT_MAX_MS = 1.0

# How close the student's stated arithmetic has to land to the checker's before
# the two count as the same number. Half a millisecond: every term in the plan
# is a quotient of small integers, so a correct answer is exact and this
# tolerance exists only to absorb the way a float divides.
PLAN_TOL_MS = 0.5

# The same, for a rate an hour. Accidental coincidences at a quarter-second
# window come out near six hundredths an hour, so this tolerance is two orders
# of magnitude below the quantity it guards.
PLAN_TOL_PER_HOUR = 5e-4

# The same, for frames per second and for a bare ratio.
PLAN_TOL_ABS = 1e-6

# A ladder measured over fewer frames than this is one frame's luck. The
# handout asks for at least a hundred and asks for the median rather than the
# mean, which is the same defence stated twice.
FRAMES_MIN = 100

# Fewer blows than this and there is no uncertainty to report. Two points have
# a spread and a mean; they do not have a standard error anybody should divide
# by. Stage C's verdict refuses below this and says so.
BLOWS_MIN = 3

# A session is 110 minutes. A skew constant that expires inside one is a skew
# constant that has to be re-measured mid-session, which is a real result and a
# red verdict.
SESSION_MINUTES = 110.0

# A drift measured over less than this is not a drift. Ten minutes at 16 kHz
# is nine and a half million samples, which is enough for 500 ppm to be signal;
# ten seconds is not.
DRIFT_SECONDS_MIN = 300.0

# Above this, `ppm` is not an oscillator. A crystal specified at 50 ppm that
# reads 40,000 is a counting error -- bytes for samples, or frames for
# samples -- and the handout's troubleshooting section says which.
PPM_ABSURD = 10000.0

REQUIRED = (
    "schema_version",
    "lab",
    "generated",
    "conditions",
    "findings",
    "verdicts",
    "provenance",
    "notes",
)

# What a session must carry before it is a session. Five keys beyond the shared
# header and the plan, one per lettered stage, and every one of those five is
# nullable -- `plan` is not, because none of the plan needs a board.
REQUIRED_SESSION = (
    "schema_version",
    "lab",
    "generated",
    "device_id",
    "conditions",
    "plan",
    "stage_a",
    "stage_b",
    "stage_c",
    "stage_d",
    "stage_e",
    "record",
)

# The plan. Eleven numbers from the handout's table, the two nuisance rates the
# eleventh is computed from, and the tolerance Stage B's verdict is judged at.
REQUIRED_PLAN = ("fps", "frame_ms", "hop_s", "hop_ms",
                 "worst_case_skew_ms", "rms_skew_ms",
                 "audio_ladder_ms", "vision_ladder_ms", "expected_skew_ms",
                 "window_s", "accidentals_per_h",
                 "audio_rate_per_h", "vision_rate_per_h", "ladder_tol_ms")

REQUIRED_STAGE_A = ("clock", "clock_agreement_ms", "audio_stamps",
                    "vision_stamps", "capture_back_dated",
                    "vision_capture_source", "notes")

REQUIRED_STAGE_B = ("fps", "readout_ms", "queue_ms", "queue_p95_ms",
                    "preprocess_ms", "infer_ms", "frames_measured",
                    "power_mode", "notes")

REQUIRED_STAGE_C = ("stimulus", "blows_attempted", "blows_paired",
                    "skew_samples_s", "skew_ms", "skew_ms_uncertainty",
                    "skew_spread_ms", "residual_ms", "notes")

REQUIRED_STAGE_D = ("nominal_hz", "samples", "elapsed_s", "actual_hz", "ppm",
                    "budget_s", "minutes_to_exhaust", "notes")

REQUIRED_STAGE_E = ("window_s", "window_reason", "rule", "rule_reason",
                    "seconds_observed", "raw_audio_events",
                    "raw_vision_events", "fused_events", "fused_rate_per_h",
                    "accidentals_per_h", "common_mode_examined",
                    "common_mode_coincident", "common_mode_fraction",
                    "t_event_rule", "events", "notes")

# The fifteen fields of one fused record: the seven times, two labels, two
# scores, and the four pieces of context without which the record cannot be
# re-fused next week.
REQUIRED_EVENT = EVENT_TIMES + ("label_audio", "score_audio",
                                "label_vision", "score_vision",
                                "window_s", "skew_s", "skew_measured_at",
                                "rule")

FINDING_STATUSES = ("ok", "note", "warn", "fail")
VERDICT_RESULTS = ("pass", "fail", "unknown")


class SchemaError(ValueError):
    """A document this module refuses to call a session or a report."""


def _need(doc: Any, keys: tuple[str, ...], what: str) -> None:
    if not isinstance(doc, dict):
        raise SchemaError(f"{what} is {type(doc).__name__}, not an object.")
    missing = [k for k in keys if k not in doc]
    if missing:
        raise SchemaError(
            f"{what} has no " + ", ".join(repr(k) for k in missing)
            + ". A field that may be absent is a field somebody forgets, and "
            "the document still looks complete."
        )


def _pos_int(v: Any, what: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
        raise SchemaError(f"{what} is {v!r}, which is not a positive integer.")
    return v


def _count(v: Any, what: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise SchemaError(f"{what} is {v!r}, which is not a count.")
    return v


def _number(v: Any, what: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise SchemaError(f"{what} is {v!r}, which is not a number.")
    return float(v)


def _positive(v: Any, what: str) -> float:
    f = _number(v, what)
    if f <= 0.0:
        raise SchemaError(
            f"{what} is {f}. Every duration, rate and grid size in this lab "
            "is positive; a zero here is a field that was left for later and "
            "then shipped."
        )
    return f


def _score(v: Any, what: str) -> float:
    f = _number(v, what)
    if f < 0.0 or f > 1.0:
        raise SchemaError(
            f"{what} is {f}. Scores in this lab are in [0, 1]. A value outside "
            "it is a logit, a percentage or an unnormalised distance, and all "
            "three look like a confident model from here."
        )
    return f


def _sentence(v: Any, what: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise SchemaError(
            f"{what} is empty. This is one of the four fields in this lab "
            "that hold a sentence rather than a number, and an empty one is "
            "a choice that was made and not defended."
        )
    return v


def validate_session(doc: Any) -> None:
    """Raise `SchemaError` unless `doc` is a Lab 12 session.

    Checks structure and the handful of values that make a document about a
    different thing rather than a document with a bad number in it. It does not
    check whether the numbers are any good; that is what the verdicts are for
    and the difference between the two is the difference between exit 3 and
    exit 1.
    """
    _need(doc, REQUIRED_SESSION, "the session")
    if doc["schema_version"] != SCHEMA_VERSION:
        raise SchemaError(
            f"session schema {doc['schema_version']!r}; this tool reads "
            f"{SCHEMA_VERSION!r}."
        )
    if doc["lab"] != LAB:
        raise SchemaError(f"this is a {doc['lab']!r} session, not a {LAB} one.")

    _need(doc["conditions"], FIXED_CONDITIONS, "conditions")

    _validate_plan(doc["plan"])
    if doc["stage_a"] is not None:
        _validate_stage_a(doc["stage_a"])
    if doc["stage_b"] is not None:
        _validate_stage_b(doc["stage_b"])
    if doc["stage_c"] is not None:
        _validate_stage_c(doc["stage_c"])
    if doc["stage_d"] is not None:
        _validate_stage_d(doc["stage_d"])
    if doc["stage_e"] is not None:
        _validate_stage_e(doc["stage_e"])
    if doc["record"] is not None and not isinstance(doc["record"], dict):
        raise SchemaError("record is present and is not an object.")


def _validate_plan(plan: Any) -> None:
    _need(plan, REQUIRED_PLAN, "plan")
    for k in ("fps", "frame_ms", "hop_s", "hop_ms", "worst_case_skew_ms",
              "rms_skew_ms", "audio_ladder_ms", "vision_ladder_ms",
              "window_s", "audio_rate_per_h", "vision_rate_per_h",
              "ladder_tol_ms"):
        _positive(plan[k], f"plan.{k}")
    # Signed on purpose. A camera behind a compositor is slower than the
    # microphone and the expected skew goes negative; a schema that refused
    # that would be a schema that had decided the answer.
    _number(plan["expected_skew_ms"], "plan.expected_skew_ms")
    if _number(plan["accidentals_per_h"], "plan.accidentals_per_h") < 0.0:
        raise SchemaError(
            f"plan.accidentals_per_h is {plan['accidentals_per_h']!r}. Two "
            "streams cannot line up by chance a negative number of times."
        )
    if plan["hop_ms"] <= 0.0 or plan["frame_ms"] <= 0.0:
        raise SchemaError("plan.hop_ms and plan.frame_ms are both positive.")
    if plan["worst_case_skew_ms"] < plan["rms_skew_ms"]:
        raise SchemaError(
            f"plan.worst_case_skew_ms is {plan['worst_case_skew_ms']} and "
            f"plan.rms_skew_ms is {plan['rms_skew_ms']}. The worst case is an "
            "upper bound on the root mean square by construction, so these "
            "two are the wrong way round and one of them was computed from a "
            "different pair of grids."
        )


def _validate_stamps(st: Any, what: str) -> None:
    _need(st, STAMP_KINDS, what)
    last = None
    for k in STAMP_KINDS:
        t = _number(st[k], f"{what}.{k}")
        if t < 0.0:
            raise SchemaError(
                f"{what}.{k} is {t}. A stamp is seconds from the start of the "
                "run on a monotonic clock, and a run does not start before it "
                "starts."
            )
        if last is not None and t < last:
            raise SchemaError(
                f"{what}.{k} is {t} and the stamp before it is {last}. A "
                "pipeline decides after it has the data and has the data "
                "after the world produced it. A ladder that goes backwards is "
                "two clocks, not a fast stage."
            )
        last = t


def _validate_stage_a(a: Any) -> None:
    _need(a, REQUIRED_STAGE_A, "stage_a")
    if not isinstance(a["clock"], str) or not a["clock"].strip():
        raise SchemaError("stage_a.clock is empty; name the clock you read.")
    if _number(a["clock_agreement_ms"], "stage_a.clock_agreement_ms") < 0.0:
        raise SchemaError(
            "stage_a.clock_agreement_ms is negative. It is the size of a "
            "disagreement, so it has no sign; if you subtracted one reading "
            "from the other, take the magnitude."
        )
    _validate_stamps(a["audio_stamps"], "stage_a.audio_stamps")
    _validate_stamps(a["vision_stamps"], "stage_a.vision_stamps")
    if not isinstance(a["capture_back_dated"], bool):
        raise SchemaError(
            "stage_a.capture_back_dated is not a boolean. It says whether "
            "`capture` was recovered from the driver's timestamp or was set "
            "to the moment your code first looked, and those two are a rung "
            "of the ladder apart."
        )
    if not isinstance(a["vision_capture_source"], str):
        raise SchemaError("stage_a.vision_capture_source is not a string.")


def _validate_stage_b(b: Any) -> None:
    _need(b, REQUIRED_STAGE_B, "stage_b")
    _positive(b["fps"], "stage_b.fps")
    for k in ("readout_ms", "queue_ms", "queue_p95_ms", "preprocess_ms",
              "infer_ms"):
        if _number(b[k], f"stage_b.{k}") < 0.0:
            raise SchemaError(
                f"stage_b.{k} is {b[k]}. A negative rung is two clocks, not a "
                "fast stage, and no ladder can be built on top of it."
            )
    if b["queue_p95_ms"] < b["queue_ms"]:
        raise SchemaError(
            f"stage_b.queue_p95_ms is {b['queue_p95_ms']} and stage_b.queue_ms "
            f"is {b['queue_ms']}. A 95th percentile below the median is the "
            "two fields swapped, and the swap hides exactly the jitter this "
            "stage exists to expose."
        )
    _pos_int(b["frames_measured"], "stage_b.frames_measured")
    if not isinstance(b["power_mode"], str) or not b["power_mode"].strip():
        raise SchemaError(
            "stage_b.power_mode is empty. A latency ladder with no power mode "
            "beside it is a number about an afternoon."
        )


def _validate_stage_c(c: Any) -> None:
    _need(c, REQUIRED_STAGE_C, "stage_c")
    _sentence(c["stimulus"], "stage_c.stimulus")
    _count(c["blows_attempted"], "stage_c.blows_attempted")
    _count(c["blows_paired"], "stage_c.blows_paired")
    if c["blows_paired"] > c["blows_attempted"]:
        raise SchemaError(
            f"stage_c.blows_paired is {c['blows_paired']} of "
            f"{c['blows_attempted']} attempted. More pairs than blows means "
            "one blow was matched twice, which is what happens when the "
            "window is wider than the gap between hits."
        )
    if not isinstance(c["skew_samples_s"], list):
        raise SchemaError(
            "stage_c.skew_samples_s is not a list. It is the raw per-blow "
            "difference in seconds, and it is the evidence; the mean, the "
            "spread and the standard error beside it are summaries and this "
            "harness recomputes all three."
        )
    if len(c["skew_samples_s"]) != c["blows_paired"]:
        raise SchemaError(
            f"stage_c.skew_samples_s holds {len(c['skew_samples_s'])} values "
            f"and stage_c.blows_paired is {c['blows_paired']}. One number per "
            "paired blow. A list shorter than the count is the discarded blow "
            "that was taken out of the evidence and left in the summary."
        )
    for i, v in enumerate(c["skew_samples_s"]):
        _number(v, f"stage_c.skew_samples_s[{i}]")
    _number(c["skew_ms"], "stage_c.skew_ms")
    if c["skew_ms_uncertainty"] is not None:
        if _number(c["skew_ms_uncertainty"], "stage_c.skew_ms_uncertainty") < 0.0:
            raise SchemaError(
                "stage_c.skew_ms_uncertainty is negative. An uncertainty is a "
                "width, not an offset."
            )
    for k in ("skew_spread_ms", "residual_ms"):
        if _number(c[k], f"stage_c.{k}") < 0.0:
            raise SchemaError(
                f"stage_c.{k} is {c[k]}. Both of these are widths taken over "
                "magnitudes and neither can be negative."
            )


def _validate_stage_d(d: Any) -> None:
    _need(d, REQUIRED_STAGE_D, "stage_d")
    _positive(d["nominal_hz"], "stage_d.nominal_hz")
    _positive(d["actual_hz"], "stage_d.actual_hz")
    _count(d["samples"], "stage_d.samples")
    _positive(d["elapsed_s"], "stage_d.elapsed_s")
    _positive(d["budget_s"], "stage_d.budget_s")
    # Signed. A crystal that runs slow is as normal as one that runs fast.
    _number(d["ppm"], "stage_d.ppm")
    if _number(d["minutes_to_exhaust"], "stage_d.minutes_to_exhaust") < 0.0:
        raise SchemaError(
            "stage_d.minutes_to_exhaust is negative. Drift in either "
            "direction exhausts a budget; the sign belongs on `ppm` and the "
            "time to exhaustion is taken over the magnitude."
        )


def _validate_stage_e(e: Any) -> None:
    _need(e, REQUIRED_STAGE_E, "stage_e")
    _positive(e["window_s"], "stage_e.window_s")
    _sentence(e["window_reason"], "stage_e.window_reason")
    _sentence(e["rule_reason"], "stage_e.rule_reason")
    _sentence(e["t_event_rule"], "stage_e.t_event_rule")
    if e["rule"] not in RULES:
        raise SchemaError(
            f"stage_e.rule is {e['rule']!r}; one of " + ", ".join(RULES)
            + ". A third rule is a lab report about a different lab."
        )
    _positive(e["seconds_observed"], "stage_e.seconds_observed")
    for k in ("raw_audio_events", "raw_vision_events", "fused_events",
              "common_mode_examined", "common_mode_coincident"):
        _count(e[k], f"stage_e.{k}")
    if e["common_mode_coincident"] > e["common_mode_examined"]:
        raise SchemaError(
            f"stage_e.common_mode_coincident is {e['common_mode_coincident']} "
            f"of {e['common_mode_examined']} examined. The coincident ones are "
            "a subset of the ones you looked at."
        )
    for k in ("fused_rate_per_h", "accidentals_per_h"):
        if _number(e[k], f"stage_e.{k}") < 0.0:
            raise SchemaError(f"stage_e.{k} is {e[k]}, which is not a rate.")
    _score(e["common_mode_fraction"], "stage_e.common_mode_fraction")
    if not isinstance(e["events"], list):
        raise SchemaError("stage_e.events is not a list.")
    for i, ev in enumerate(e["events"]):
        _validate_event(ev, f"stage_e.events[{i}]")


def _validate_event(ev: Any, what: str) -> None:
    _need(ev, REQUIRED_EVENT, what)
    for k in EVENT_TIMES:
        if _number(ev[k], f"{what}.{k}") < 0.0:
            raise SchemaError(
                f"{what}.{k} is {ev[k]}. Every time on a fused record is "
                "seconds on the monotonic clock, measured from the start of "
                "the run."
            )
    for k in ("score_audio", "score_vision"):
        _score(ev[k], f"{what}.{k}")
    for k in ("label_audio", "label_vision"):
        if not isinstance(ev[k], str):
            raise SchemaError(f"{what}.{k} is {ev[k]!r}, which is not a label.")
    _positive(ev["window_s"], f"{what}.window_s")
    _number(ev["skew_s"], f"{what}.skew_s")
    if _number(ev["skew_measured_at"], f"{what}.skew_measured_at") < 0.0:
        raise SchemaError(
            f"{what}.skew_measured_at is {ev['skew_measured_at']}. It is when "
            "the calibration this record was compensated with was taken, and "
            "it is on the same clock as everything else here."
        )
    if ev["rule"] not in RULES:
        raise SchemaError(
            f"{what}.rule is {ev['rule']!r}; one of " + ", ".join(RULES)
        )


def validate(doc: Any) -> None:
    """Raise `SchemaError` unless `doc` is a Lab 12 report."""
    _need(doc, REQUIRED, "the report")
    if doc["schema_version"] != SCHEMA_VERSION:
        raise SchemaError(
            f"report schema {doc['schema_version']!r}; this tool writes "
            f"{SCHEMA_VERSION!r}."
        )
    if doc["lab"] != LAB:
        raise SchemaError(f"this is a {doc['lab']!r} report, not a {LAB} one.")
    if not isinstance(doc["findings"], list):
        raise SchemaError("findings is not a list.")
    for i, f in enumerate(doc["findings"]):
        _need(f, ("status", "message"), f"findings[{i}]")
        if f["status"] not in FINDING_STATUSES:
            raise SchemaError(
                f"findings[{i}].status is {f['status']!r}; one of "
                + ", ".join(FINDING_STATUSES)
            )
    if not isinstance(doc["verdicts"], list) or not doc["verdicts"]:
        raise SchemaError(
            "verdicts is empty. A report with no verdicts exits 0 by "
            "arithmetic and says nothing, which is the worst of the four "
            "outcomes because it looks like the best."
        )
    for i, v in enumerate(doc["verdicts"]):
        _need(v, ("name", "result", "because"), f"verdicts[{i}]")
        if v["result"] not in VERDICT_RESULTS:
            raise SchemaError(
                f"verdicts[{i}].result is {v['result']!r}; one of "
                + ", ".join(VERDICT_RESULTS)
            )
        if not str(v["because"]).strip():
            raise SchemaError(
                f"verdicts[{i}] ({v['name']}) has an empty reason. A verdict "
                "without a sentence is a number somebody has to take on trust."
            )


def exit_code(verdicts: list[dict[str, Any]]) -> int:
    """The exit code these verdicts earn. Fail dominates unknown.

    A report carrying one failure and six unknowns exits 1, because a student
    who fixes the six unknowns and re-runs would otherwise see the exit code
    change from 2 to 1 and read it as a regression.

    The unrecognised-result check is not decoration, and this function did not
    have it until Lab 12's hidden suite went looking. Two `if` statements and
    a `return EXIT_OK` mean that **anything which is not the exact string
    `fail` or `unknown` is a pass**, so a verdict whose result reads `failed`
    -- one character, and the more natural English -- exits 0 and the run
    looks clean. The failure is silent, it is in the generous direction, and
    it is invisible to every fixture, because a fixture built by code that
    writes `fail` never produces `failed`.

    `validate` does reject an unrecognised result, and `engine.py` calls it
    first, so the engine was never exposed. That is an argument for leaving
    the hole open only if you believe this function will never be called by
    anything else, which is a bet on the future behaviour of code nobody has
    written yet. Cheaper to close it.
    """
    results = []
    for i, v in enumerate(verdicts):
        try:
            r = v["result"]
        except (TypeError, KeyError) as exc:
            raise SchemaError(
                f"verdict {i} has no 'result'. Findings carry 'status' and "
                "verdicts carry 'result'; the two vocabularies are separate "
                "on purpose, because a finding is an observation and a "
                "verdict is a judgement."
            ) from exc
        if r not in VERDICT_RESULTS:
            raise SchemaError(
                f"verdict {i} has a result of {r!r}, which is not one of "
                f"{', '.join(sorted(VERDICT_RESULTS))}. This is refused "
                "rather than treated as a pass because treating it as a pass "
                "is what a plain fall-through does, and 'failed' would then "
                "exit 0."
            )
        results.append(r)
    if any(r == "fail" for r in results):
        return EXIT_FAILED
    if any(r == "unknown" for r in results):
        return EXIT_UNKNOWN
    return EXIT_OK