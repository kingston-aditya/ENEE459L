from __future__ import annotations

from typing import Any

SCHEMA_VERSION = "1.0"
LAB = "lab13"

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_UNKNOWN = 2
EXIT_MALFORMED = 3

# The letters Lab 13's stages are named with. Lettered, never numbered, and in
# the order the handout runs them.
STAGES = ("A", "B", "C", "D", "E")

# How far a probability vector may miss summing to one before it stops being a
# probability vector. 1e-6 and not 1e-9: these are numbers a student printed
# with six decimals, and the tolerance is about the printing.
PROB_TOL = 1e-6

# Below this, a temperature is not softening anything and the exponentials are
# about to overflow. T = 0.01 on a logit gap of 4 is exp(400).
T_MIN = 0.05

# Above this, every class is equiprobable to the sixth decimal and the soft
# term has become a constant. Lecture 13 slide 23 lists T = 20 as a default
# somebody copies; this ceiling is well above it on purpose, because refusing
# a value the lecture discusses would be a schema arguing with its own deck.
T_MAX = 100.0

# The four temperatures the handout's Stage B table asks for. A session may
# use others -- `REQUIRED_STAGE_B` checks the count, not the values -- but
# fewer than this many rows cannot show a trend and the verdict says so.
TEMPERATURES_MIN = 3

# Backward is about twice forward. The standard rule of thumb, spelled once,
# and Stage D records its own `backward_factor` so that a student who measures
# something else can say so rather than being told they are wrong.
BACKWARD_FACTOR_DEFAULT = 2.0

# How far a measured step time may sit from the computed one before Stage D's
# reconciliation calls it a disagreement. Twenty-five per cent is loose, and
# it is loose because the FLOP model ignores memory traffic, kernel launch
# overhead and the data loader. The fault it is built to catch -- a teacher
# with a backward pass -- is a factor of 2.9, which clears this by a mile.
STEP_RECONCILE_TOL = 0.25

# A cache entry per example: `top_k` logits and `top_k` indices. Bytes per
# logit and per index, spelled here because Stage D prices a cache and a bare
# 2 written twice in one expression reads as a loop bound.
#
# The index is two bytes and not four. A class index has to address the number
# of classes and nothing else, and 1000 classes -- ImageNet, the largest thing
# this course prices -- needs ten bits. A student who writes int32 out of habit
# doubles the index half of every cache entry and pays a third more for the
# whole cache, which at ImageNet scale is 13.7 MB of nothing. Lecture 13 slide
# 36 prices the entry at 32 bytes and this is where the 32 comes from.
BYTES_PER_LOGIT_FP16 = 2
BYTES_PER_INDEX_UINT16 = 2

# Fewer epochs than this and the cached ledger's amortisation is not the point
# it is being used to make.
EPOCHS_MIN = 2

# The session, in minutes, from doc 03 §1. Stage D's timetable verdict
# compares against it.
SESSION_MINUTES = 110.0

# Bench minutes inside that session, from doc 03 §1 and the handout's five
# stage headings. A run that does not fit in this does not fit in the lab.
BENCH_MINUTES = 70.0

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

# What a session must carry before it is a session. Five keys beyond the
# shared header and the plan, one per lettered stage, and every one of those
# five is nullable -- `plan` is not, because none of the plan needs a board.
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

# The plan. The numbers a student fills in before they arrive, from the
# handout's pre-lab table. `classes` is here and not only in Stage A because
# the plan is the document that exists without a board, and a class order
# decided at the bench is a class order decided under time pressure.
REQUIRED_PLAN = ("classes", "temperature", "alpha", "epochs",
                 "teacher_gflops", "student_gflops", "backward_factor",
                 "train_examples", "top_k", "plain_run_min")

REQUIRED_STAGE_A = ("teacher_classes", "student_classes", "sample_id",
                    "teacher_logits", "student_logits", "teacher_probs",
                    "label_index", "notes")

REQUIRED_STAGE_B = ("sample_id", "logits", "rows", "notes")

# One row of Stage B's table: a temperature and what the teacher's
# distribution looks like at it.
REQUIRED_STAGE_B_ROW = ("temperature", "probs", "wrong_mass", "entropy",
                        "top_k_mass")

REQUIRED_STAGE_C = ("temperature", "alpha", "tsq_applied", "epochs", "notes")

# One epoch of Stage C. Two terms, separately, and no field for their sum.
REQUIRED_STAGE_C_EPOCH = ("epoch", "soft", "hard")

REQUIRED_STAGE_D = ("teacher_gflops", "student_gflops", "backward_factor",
                    "epochs", "train_examples", "top_k", "num_classes",
                    "step_ms_measured", "step_ms_plain_measured",
                    "cache_used", "plain_run_min", "notes")

REQUIRED_STAGE_E = ("acc_plain_fp32", "acc_kd_fp32", "drop_plain_pts",
                    "drop_kd_pts", "reading_tol_pts", "protocol", "notes")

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
            f"{what} is {f}. Every rate, count, cost and temperature in this "
            "lab is positive; a zero here is a field that was left for later "
            "and then shipped."
        )
    return f


def _unit(v: Any, what: str) -> float:
    f = _number(v, what)
    if f < 0.0 or f > 1.0:
        raise SchemaError(
            f"{what} is {f}. Weights and masses in this lab are in [0, 1]. A "
            "value outside it is a percentage, and a percentage multiplied "
            "into a loss is a hundredfold learning-rate change nobody made."
        )
    return f


def _sentence(v: Any, what: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise SchemaError(
            f"{what} is empty. This is one of the fields in this lab that "
            "holds a sentence rather than a number, and an empty one is a "
            "choice that was made and not defended."
        )
    return v


def _names(v: Any, what: str) -> list[str]:
    if not isinstance(v, list) or not v:
        raise SchemaError(f"{what} is not a non-empty list of class names.")
    for i, n in enumerate(v):
        if not isinstance(n, str) or not n.strip():
            raise SchemaError(f"{what}[{i}] is {n!r}, which is not a name.")
    if len(set(v)) != len(v):
        raise SchemaError(
            f"{what} repeats a name. Two classes with one name is a "
            "directory listing that was globbed twice, and every "
            "probability attributed to either of them is now ambiguous."
        )
    return list(v)


def _vector(v: Any, what: str, n: int | None = None) -> list[float]:
    if not isinstance(v, list) or not v:
        raise SchemaError(f"{what} is not a non-empty list of numbers.")
    out = [_number(x, f"{what}[{i}]") for i, x in enumerate(v)]
    if n is not None and len(out) != n:
        raise SchemaError(
            f"{what} has {len(out)} entries and the class list has {n}. This "
            "is the mismatch the lab exists to catch and it is being caught "
            "at the schema rather than in a loss, which is the only place it "
            "would ever have raised."
        )
    return out


def _distribution(v: Any, what: str, n: int | None = None) -> list[float]:
    out = _vector(v, what, n)
    for i, p in enumerate(out):
        if p < 0.0 or p > 1.0:
            raise SchemaError(
                f"{what}[{i}] is {p}, which is not a probability. A negative "
                "entry is a logit that was never softmaxed; an entry above "
                "one is a count."
            )
    total = sum(out)
    if abs(total - 1.0) > PROB_TOL:
        raise SchemaError(
            f"{what} sums to {total:.9f}, not 1. A vector that misses by "
            "more than a rounding error is a truncated top-k list nobody "
            "renormalised, which is Stage B's subject and not a rounding "
            "problem."
        )
    return out


def _temperature(v: Any, what: str) -> float:
    f = _positive(v, what)
    if f < T_MIN:
        raise SchemaError(
            f"{what} is {f}, below the floor of {T_MIN}. Dividing a logit "
            "gap of four by this overflows the exponential before it softens "
            "anything."
        )
    if f > T_MAX:
        raise SchemaError(
            f"{what} is {f}, above the ceiling of {T_MAX}. Every class is "
            "equiprobable to the sixth decimal well before here and the soft "
            "term has become a constant with a gradient of zero."
        )
    return f


def validate_session(doc: Any) -> None:
    """Raise `SchemaError` unless `doc` is a Lab 13 session.

    Checks structure and the handful of values that make a document about a
    distillation run rather than about some other run. It does not check
    whether the arithmetic in it is right -- that is what the verdicts are
    for, and a session that is wrong about its own numbers must survive to
    be judged, or the report can never say so.
    """
    _need(doc, REQUIRED_SESSION, "session")
    if doc["schema_version"] != SCHEMA_VERSION:
        raise SchemaError(
            f"session schema_version is {doc['schema_version']!r}, not "
            f"{SCHEMA_VERSION!r}."
        )
    if doc["lab"] != LAB:
        raise SchemaError(f"session lab is {doc['lab']!r}, not {LAB!r}.")
    if not isinstance(doc["device_id"], str) or not doc["device_id"].strip():
        raise SchemaError("session device_id is empty.")
    if not isinstance(doc["conditions"], dict):
        raise SchemaError("session conditions is not an object.")
    _validate_plan(doc["plan"])
    n = len(doc["plan"]["classes"])
    for letter, fn in (("a", _validate_stage_a), ("b", _validate_stage_b),
                       ("c", _validate_stage_c), ("d", _validate_stage_d),
                       ("e", _validate_stage_e)):
        st = doc[f"stage_{letter}"]
        if st is not None:
            fn(st, n)


def _validate_plan(plan: Any) -> None:
    _need(plan, REQUIRED_PLAN, "session plan")
    classes = _names(plan["classes"], "plan classes")
    if len(classes) < 2:
        raise SchemaError(
            "plan classes has one entry. A one-class problem has one "
            "distribution, which is the constant 1, and nothing in this lab "
            "has anything to say about it."
        )
    _temperature(plan["temperature"], "plan temperature")
    _unit(plan["alpha"], "plan alpha")
    epochs = _pos_int(plan["epochs"], "plan epochs")
    if epochs < EPOCHS_MIN:
        raise SchemaError(
            f"plan epochs is {epochs}. Below {EPOCHS_MIN} the cache "
            "amortises over nothing and Stage D's whole argument is a "
            "division by one."
        )
    _positive(plan["teacher_gflops"], "plan teacher_gflops")
    _positive(plan["student_gflops"], "plan student_gflops")
    _positive(plan["backward_factor"], "plan backward_factor")
    _pos_int(plan["train_examples"], "plan train_examples")
    k = _pos_int(plan["top_k"], "plan top_k")
    if k > len(classes):
        raise SchemaError(
            f"plan top_k is {k} and there are {len(classes)} classes. "
            "Keeping more entries than exist is a top-k that was copied from "
            "an ImageNet configuration and never read."
        )
    _positive(plan["plain_run_min"], "plan plain_run_min")


def _validate_stage_a(a: Any, n: int) -> None:
    _need(a, REQUIRED_STAGE_A, "stage_a")
    _names(a["teacher_classes"], "stage_a teacher_classes")
    _names(a["student_classes"], "stage_a student_classes")
    if not isinstance(a["sample_id"], str) or not a["sample_id"].strip():
        raise SchemaError("stage_a sample_id is empty.")
    _vector(a["teacher_logits"], "stage_a teacher_logits", n)
    _vector(a["student_logits"], "stage_a student_logits", n)
    _distribution(a["teacher_probs"], "stage_a teacher_probs", n)
    idx = _count(a["label_index"], "stage_a label_index")
    if idx >= n:
        raise SchemaError(
            f"stage_a label_index is {idx} and there are {n} classes. An "
            "index one past the end is a label file that was one-based."
        )


def _validate_stage_b(b: Any, n: int) -> None:
    _need(b, REQUIRED_STAGE_B, "stage_b")
    if not isinstance(b["sample_id"], str) or not b["sample_id"].strip():
        raise SchemaError("stage_b sample_id is empty.")
    _vector(b["logits"], "stage_b logits", n)
    rows = b["rows"]
    if not isinstance(rows, list) or len(rows) < TEMPERATURES_MIN:
        raise SchemaError(
            f"stage_b rows has {len(rows) if isinstance(rows, list) else '?'}"
            f" entries and needs at least {TEMPERATURES_MIN}. Two points "
            "make a line and the shape of this table is the finding."
        )
    seen = []
    for i, r in enumerate(rows):
        _need(r, REQUIRED_STAGE_B_ROW, f"stage_b rows[{i}]")
        t = _temperature(r["temperature"], f"stage_b rows[{i}] temperature")
        if any(abs(t - s) < 1e-9 for s in seen):
            raise SchemaError(
                f"stage_b rows[{i}] repeats temperature {t}. A table with a "
                "duplicated row was built by a loop that overwrote its "
                "index, and one of the temperatures you meant to record is "
                "missing."
            )
        seen.append(t)
        _distribution(r["probs"], f"stage_b rows[{i}] probs", n)
        _unit(r["wrong_mass"], f"stage_b rows[{i}] wrong_mass")
        _number(r["entropy"], f"stage_b rows[{i}] entropy")
        _unit(r["top_k_mass"], f"stage_b rows[{i}] top_k_mass")


def _validate_stage_c(c: Any, n: int) -> None:
    _need(c, REQUIRED_STAGE_C, "stage_c")
    _temperature(c["temperature"], "stage_c temperature")
    _unit(c["alpha"], "stage_c alpha")
    if not isinstance(c["tsq_applied"], bool):
        raise SchemaError(
            "stage_c tsq_applied is not a boolean. Whether the T-squared "
            "factor is in your loss is not a matter of degree, and a "
            "session that is unsure is a session that has not read its own "
            "code."
        )
    eps = c["epochs"]
    if not isinstance(eps, list) or not eps:
        raise SchemaError("stage_c epochs is not a non-empty list.")
    if len(eps) < EPOCHS_MIN:
        raise SchemaError(
            f"stage_c records {len(eps)} epoch(s), below the floor of "
            f"{EPOCHS_MIN}. Stage C's deliverable is that the ratio between "
            "the two terms MOVES, and a single record cannot show movement: "
            "`ratio_trend` over one point reports flat, which is the answer "
            "you would have got from a run that never happened."
        )
    for i, e in enumerate(eps):
        _need(e, REQUIRED_STAGE_C_EPOCH, f"stage_c epochs[{i}]")
        _count(e["epoch"], f"stage_c epochs[{i}] epoch")
        _number(e["soft"], f"stage_c epochs[{i}] soft")
        _number(e["hard"], f"stage_c epochs[{i}] hard")
        if e["soft"] < 0.0 or e["hard"] < 0.0:
            raise SchemaError(
                f"stage_c epochs[{i}] has a negative loss term. Both terms "
                "here are divergences or cross-entropies and neither can be "
                "negative; a negative one is a sign error in the "
                "log, which flips the direction of training."
            )
    nums = [e["epoch"] for e in eps]
    if nums != sorted(nums) or len(set(nums)) != len(nums):
        raise SchemaError(
            "stage_c epochs are out of order or repeat. The whole point of "
            "this table is the trend down it, and a table you cannot read "
            "top to bottom has no trend in it."
        )


def _validate_stage_d(d: Any, n: int) -> None:
    _need(d, REQUIRED_STAGE_D, "stage_d")
    _positive(d["teacher_gflops"], "stage_d teacher_gflops")
    _positive(d["student_gflops"], "stage_d student_gflops")
    _positive(d["backward_factor"], "stage_d backward_factor")
    _pos_int(d["epochs"], "stage_d epochs")
    _pos_int(d["train_examples"], "stage_d train_examples")
    k = _pos_int(d["top_k"], "stage_d top_k")
    nc = _pos_int(d["num_classes"], "stage_d num_classes")
    if k > nc:
        raise SchemaError(
            f"stage_d top_k is {k} against {nc} classes."
        )
    if nc != n:
        raise SchemaError(
            f"stage_d num_classes is {nc} and the plan has {n} classes. The "
            "cache is priced per class and a document that disagrees with "
            "itself about how many there are has priced the wrong cache."
        )
    _positive(d["step_ms_measured"], "stage_d step_ms_measured")
    _positive(d["step_ms_plain_measured"], "stage_d step_ms_plain_measured")
    if not isinstance(d["cache_used"], bool):
        raise SchemaError(
            "stage_d cache_used is not a boolean. Whether the teacher ran "
            "this epoch is the question this stage answers and it does not "
            "have a middle."
        )
    _positive(d["plain_run_min"], "stage_d plain_run_min")


def _validate_stage_e(e: Any, n: int) -> None:
    _need(e, REQUIRED_STAGE_E, "stage_e")
    for key in ("acc_plain_fp32", "acc_kd_fp32"):
        v = _number(e[key], f"stage_e {key}")
        if not 0.0 <= float(e[key]) <= 100.0:
            raise SchemaError(
                f"stage_e {key} is {e[key]!r}, outside 0 to 100. Top-1 in "
                "this course is a percentage, not a fraction and not a count "
                "of correct images. A 0.528 recorded here is a fraction that "
                "would make the gain 0.012 points and turn Stage E green on "
                "a hundredth of the evidence it thinks it has."
            )
    for key in ("drop_plain_pts", "drop_kd_pts"):
        if e[key] is not None:
            _number(e[key], f"stage_e {key}")
            if abs(float(e[key])) > 100.0:
                raise SchemaError(
                    f"stage_e {key} is {e[key]!r}. A drop is a difference of "
                    "two percentages and cannot exceed a hundred points."
                )
    _number(e["reading_tol_pts"], "stage_e reading_tol_pts")
    if e["reading_tol_pts"] < 0.0:
        raise SchemaError(
            "stage_e reading_tol_pts is negative. A tolerance is a width."
        )
    _sentence(e["protocol"], "stage_e protocol")


def validate(doc: Any) -> None:
    """Raise `SchemaError` unless `doc` is a Lab 13 report."""
    _need(doc, REQUIRED, "report")
    if doc["schema_version"] != SCHEMA_VERSION:
        raise SchemaError(
            f"report schema_version is {doc['schema_version']!r}, not "
            f"{SCHEMA_VERSION!r}."
        )
    if doc["lab"] != LAB:
        raise SchemaError(f"report lab is {doc['lab']!r}, not {LAB!r}.")
    if not isinstance(doc["conditions"], dict):
        raise SchemaError("report conditions is not an object.")
    findings = doc["findings"]
    if not isinstance(findings, list):
        raise SchemaError("report findings is not a list.")
    for i, f in enumerate(findings):
        if not isinstance(f, dict):
            raise SchemaError(f"findings[{i}] is not an object.")
        for k in ("key", "status", "detail"):
            if k not in f:
                raise SchemaError(f"findings[{i}] has no {k!r}.")
        if f["status"] not in FINDING_STATUSES:
            raise SchemaError(
                f"findings[{i}] status is {f['status']!r}, not one of "
                f"{FINDING_STATUSES}."
            )
    verdicts = doc["verdicts"]
    if not isinstance(verdicts, list) or not verdicts:
        raise SchemaError("report verdicts is not a non-empty list.")
    for i, v in enumerate(verdicts):
        if not isinstance(v, dict):
            raise SchemaError(f"verdicts[{i}] is not an object.")
        for k in ("key", "result", "because"):
            if k not in v:
                raise SchemaError(f"verdicts[{i}] has no {k!r}.")
        if v["result"] not in VERDICT_RESULTS:
            raise SchemaError(
                f"verdicts[{i}] result is {v['result']!r}, not one of "
                f"{VERDICT_RESULTS}."
            )
        if not isinstance(v["because"], str) or not v["because"].strip():
            raise SchemaError(
                f"verdicts[{i}] has an empty 'because'. A verdict with no "
                "sentence under it is a colour, and a colour is not evidence."
            )
    if not isinstance(doc["provenance"], dict):
        raise SchemaError("report provenance is not an object.")


def exit_code(verdicts: list[dict[str, Any]]) -> int:
    """The exit code the CLI returns, from the verdicts and nothing else.

    Fail dominates unknown. A run with one failure and nine unknowns is a
    failure, because the one thing you established is that something is
    wrong, and reporting `unknown` would let it be read as "come back with
    more data" rather than "fix this".
    """
    results = [v["result"] for v in verdicts]
    unknown_words = sorted(set(results) - set(VERDICT_RESULTS))
    if unknown_words:
        raise SchemaError(
            f"exit_code was handed the result(s) {unknown_words!r}, which are "
            f"not among {list(VERDICT_RESULTS)!r}. This function used to reach its "
            "final `return EXIT_OK` for anything it did not recognise, which "
            "means a verdict misspelled as \"passed\" or \"FAIL\" exited 0 "
            "and the marker recorded a green run. A checker may not fail "
            "open: an unrecognised verdict is a broken checker, and a broken "
            "checker reports nothing rather than success."
        )
    if any(r == "fail" for r in results):
        return EXIT_FAILED
    if any(r == "unknown" for r in results):
        return EXIT_UNKNOWN
    return EXIT_OK