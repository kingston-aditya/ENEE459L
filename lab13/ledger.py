from __future__ import annotations

from typing import Any, Iterable, Sequence

from schema import (BYTES_PER_INDEX_UINT16, BYTES_PER_LOGIT_FP16,
                     SESSION_MINUTES, STEP_RECONCILE_TOL, SchemaError)

import json
from pathlib import Path

# What a caller means by "the teacher runs under no_grad". Named because
# `reconcile` returns it as a diagnosis and the handout quotes the string.
DIAG_AGREE = "the ledger and the clock agree"
DIAG_TEACHER_BACKWARD = (
    "the measurement matches the ledger's teacher-with-a-backward-pass "
    "prediction, not its no_grad prediction: the teacher is in the autograd "
    "graph"
)
DIAG_SLOW = ("slower than the ledger predicts, and not by the factor a "
             "teacher backward pass would cost")
DIAG_FAST = ("faster than the ledger predicts, which usually means the "
             "teacher forward is not happening every step")

# The three things a cache can be.
CACHE_FULL = "full"
CACHE_TOPK = "top-k"
CACHE_PER_VIEW = "per-view"


def _pos(v: Any, what: str) -> float:
    x = float(v)
    if x <= 0.0:
        raise SchemaError(f"{what} is {v!r}, which is not positive.")
    return x


def student_step_gflops(student_gflops: float,
                        backward_factor: float) -> float:
    """One plain training step: a forward and a backward through the student.

    `student_gflops * (1 + backward_factor)`. The backward factor is around 2
    for the networks this course uses and is a measured quantity, not a law;
    the schema takes it as a field for that reason and Stage D asks where the
    session's value came from.
    """
    s = _pos(student_gflops, "student_gflops")
    b = float(backward_factor)
    if b < 0.0:
        raise SchemaError(
            f"backward_factor is {backward_factor!r}. A backward pass cannot "
            "cost negative work; a value under 1 usually means somebody "
            "entered the ratio the other way up."
        )
    return s * (1.0 + b)


def kd_step_gflops(teacher_gflops: float, student_gflops: float,
                   backward_factor: float,
                   teacher_backward: bool = False) -> float:
    """One distillation step, with the teacher's forward pass added.

    With `teacher_backward` false, which is what `torch.no_grad()` buys, the
    teacher contributes one forward: 4.28 GFLOPs at this course's figures.
    With it true, the teacher contributes a forward and a backward and the
    step is 12.48 -- the same answer, at 2.92 times the price. Both are here
    because `reconcile` needs to be able to predict either one, and a
    diagnosis that can only predict the correct behaviour cannot name the bug.
    """
    t = _pos(teacher_gflops, "teacher_gflops")
    plain = student_step_gflops(student_gflops, backward_factor)
    if teacher_backward:
        t = t * (1.0 + float(backward_factor))
    return t + plain


def step_multiplier(kd_step: float, plain_step: float) -> float:
    """How many plain steps one distilled step costs.

    Divided in that order, always. 23.8 at this course's figures with the
    teacher under no_grad, 69.3 without it, 1.25 with a cache. A number below
    1 is not possible for any configuration this module can construct and is
    reported rather than clamped, because it means the two arguments arrived
    swapped and silently returning 0.042 would be worse.
    """
    p = _pos(plain_step, "plain_step")
    k = _pos(kd_step, "kd_step")
    return k / p


def inference_multiplier(teacher_gflops: float,
                         student_gflops: float) -> float:
    """How much cheaper the shipped student is than the teacher would be.

    68.3 at this course's figures. This is the number the training multiplier
    is being traded against and the reason anybody accepts the training
    multiplier at all: the 24 times is paid once, in a lab, on a machine
    that is plugged in. The 68 times is paid on every inference for the life
    of the deployment, on a board running off a battery.
    """
    return _pos(teacher_gflops, "teacher_gflops") / _pos(student_gflops,
                                                         "student_gflops")


def cached_step_gflops(teacher_gflops: float, student_gflops: float,
                       backward_factor: float, epochs: int) -> float:
    """The distilled step with the teacher amortised over the whole schedule.

    `student_step + teacher_gflops / epochs`. The teacher runs once over the
    training set before epoch 1 and never again, so its cost per step is its
    forward cost divided by the number of epochs that read the cache: 4.1 over
    90, which is 0.0456, against a plain step of 0.18.

    The division is by epochs and not by steps because the cache is read once
    per example per epoch, so the per-example accounting and the per-step
    accounting are the same accounting.
    """
    e = int(epochs)
    if e < 1:
        raise SchemaError(
            f"cached_step_gflops epochs is {epochs!r}. A cache amortised over "
            "no epochs is not a cache."
        )
    plain = student_step_gflops(student_gflops, backward_factor)
    return plain + _pos(teacher_gflops, "teacher_gflops") / float(e)


def cached_multiplier(teacher_gflops: float, student_gflops: float,
                      backward_factor: float, epochs: int) -> dict[str, Any]:
    """The cache's whole argument, as five numbers.

    Returns `{"plain_step", "kd_step", "cached_step", "multiplier",
    "uncached_multiplier", "overhead_removed"}`.

    `overhead_removed` is the fraction of the *extra* cost that caching
    eliminates -- the overhead above 1, not the multiplier itself. At this
    course's figures it is 0.9889, so the cache removes 98.9 per cent of
    distillation's training overhead. Reporting it against the multiplier
    instead would give 94.7 per cent, which is a smaller and less honest
    number about a quantity nobody cares about; the overhead is what is being
    removed, so the overhead is the denominator.
    """
    plain = student_step_gflops(student_gflops, backward_factor)
    kd = kd_step_gflops(teacher_gflops, student_gflops, backward_factor)
    cached = cached_step_gflops(teacher_gflops, student_gflops,
                                backward_factor, epochs)
    m = step_multiplier(cached, plain)
    um = step_multiplier(kd, plain)
    removed = None
    if um > 1.0:
        removed = 1.0 - (m - 1.0) / (um - 1.0)
    return {"plain_step": plain, "kd_step": kd, "cached_step": cached,
            "multiplier": m, "uncached_multiplier": um,
            "overhead_removed": removed}


def cache_bytes(train_examples: int, num_classes: int, top_k: int | None = None,
                views: int = 1,
                bytes_per_logit: int = BYTES_PER_LOGIT_FP16,
                bytes_per_index: int = BYTES_PER_INDEX_UINT16
                ) -> dict[str, Any]:
    """What the teacher's cached opinions occupy on disk.

    Returns `{"bytes", "per_view", "per_example", "mb", "gb", "mode",
    "entries", "views"}`.

    `per_view` is the size of one cached row -- one entry set for one view of
    one image. `per_example` is what a single training example costs in total,
    which is `per_view * views`, and the two are the same number only when
    `views` is 1.

    They are both here because the trap in this function is exactly the gap
    between them. Top-8 takes `per_view` from 2000 bytes to 32, a factor of
    62.5, and a student who reads that number and stops has the right answer
    to the wrong question. Under 90 epochs of augmentation `per_example` is
    2880 bytes, which is larger than the 2000 the unoptimised cache needed. A
    report that quotes `per_view` for a per-view cache is off by the epoch
    count, and at ImageNet scale that is 3.4 GB of disk that was budgeted as
    41 MB.

    Three cases, and the third is the one nobody prices:

        top_k None, views 1     every logit, one view. 2.56 GB at ImageNet
                                scale in fp16.
        top_k 8, views 1        the eight largest logits and their indices,
                                32 bytes an example (two for each of eight
                                fp16 logits and two for each of eight
                                uint16 indices), 40.96 MB -- 62.5 times
                                smaller, and Lecture 13 Part 1's argument
                                that the ordering is the information is what
                                makes it defensible.
        top_k 8, views 90       correct under augmentation, and 3.69 GB, which
                                is 1.44 times LARGER than the full single-view
                                cache. The option that fixes the correctness
                                problem is the option that undoes the saving,
                                and a slide that offers only the first two is
                                a slide that has hidden the trade.

    `views` is the number of distinct augmentations of each image the student
    will be shown. It is the epoch count for an ordinary augmented run and 1
    for a run with augmentation off.
    """
    n = int(train_examples)
    c = int(num_classes)
    v = int(views)
    if n < 1 or c < 1 or v < 1:
        raise SchemaError(
            f"cache_bytes({train_examples!r}, {num_classes!r}, views={views!r})"
            ": all three are counts and all three must be at least one."
        )
    if top_k is None:
        per = c * int(bytes_per_logit)
        mode = CACHE_FULL
        entries = c
    else:
        k = int(top_k)
        if k < 1 or k > c:
            raise SchemaError(
                f"cache_bytes top_k is {top_k!r} against {c} classes. Keeping "
                "more entries than exist is a top-k copied from another "
                "configuration; keeping none is not a cache."
            )
        per = k * (int(bytes_per_logit) + int(bytes_per_index))
        mode = CACHE_TOPK
        entries = k
    if v > 1:
        mode = CACHE_PER_VIEW
    total = per * n * v
    return {"bytes": total, "per_view": per, "per_example": per * v,
            "mb": total / 1e6, "gb": total / 1e9, "mode": mode,
            "entries": entries, "views": v}


def cache_reduction(full_bytes: int, small_bytes: int) -> dict[str, Any]:
    """How much smaller the second cache is than the first.

    Returns `{"factor", "saved", "fraction", "smaller"}`.

    `smaller` can be false, and that is the point of having the function
    rather than writing the division at the call site: the per-view top-8
    cache is 1.44 times larger than the full single-view cache, so the
    "reduction" is a factor of 0.69, and a call site that had assumed a
    reduction would print a saving that is a cost.
    """
    f = _pos(full_bytes, "full_bytes")
    s = _pos(small_bytes, "small_bytes")
    return {"factor": f / s, "saved": f - s, "fraction": 1.0 - s / f,
            "smaller": s < f}


def run_minutes(plain_run_min: float, multiplier: float) -> float:
    """How long the distilled run takes, given how long the plain one took.

    The whole of Stage D's timetable argument is this multiplication and the
    comparison that follows it. Eight minutes at 1.2531 is 10.02 minutes and
    fits Stage C's fifteen; eight minutes at 23.778 is 190.2 minutes and does
    not fit the session, the afternoon, or the room booking.

    A multiplier below one is refused. Distillation adds a teacher forward
    pass to a step that was already there; there is no arrangement of the
    arithmetic in which the distilled run comes out shorter than the plain
    one. A multiplier of 0.5 is `step_multiplier` called with its two
    arguments the wrong way round -- plain over distilled rather than
    distilled over plain -- and multiplying by it would report a 190-minute
    run as taking four, which is the one wrong answer in this lab that nobody
    would think to question.
    """
    m = _pos(multiplier, "multiplier")
    if m < 1.0:
        raise SchemaError(
            f"run_minutes multiplier is {multiplier!r}, which is below one. A "
            "distilled step contains a plain step and a teacher forward pass, "
            "so it cannot be cheaper than the plain step. This is "
            "step_multiplier called with its arguments swapped."
        )
    return _pos(plain_run_min, "plain_run_min") * m


def fits_in_session(minutes: float,
                    budget: float = SESSION_MINUTES) -> dict[str, Any]:
    """Does a run of this length fit in the time available.

    Returns `{"fits", "minutes", "budget", "over", "factor"}`, where `over` is
    zero when it fits and the overrun in minutes when it does not.

    The default budget is the whole 110-minute session, which is generous:
    Stage C actually has fifteen minutes. The generous budget is the default
    because the sentence the report prints is "does not fit the session",
    which is a stronger and less arguable claim than "does not fit the stage",
    and 190.2 minutes fails both.
    """
    m = _pos(minutes, "minutes")
    b = _pos(budget, "budget")
    return {"fits": m <= b, "minutes": m, "budget": b,
            "over": max(0.0, m - b), "factor": m / b}


def teacher_share(teacher_gflops: float, kd_step: float) -> float:
    """What fraction of a distillation step is the teacher's forward pass.

    0.9579 at this course's figures, which is the number that makes the cache
    obviously worth building: over ninety-five per cent of every step is work
    that produces the same answer it produced last epoch.
    """
    k = _pos(kd_step, "kd_step")
    t = _pos(teacher_gflops, "teacher_gflops")
    if t > k:
        raise SchemaError(
            f"teacher_share: the teacher's {t} GFLOPs exceed the whole step's "
            f"{k}. The step is the teacher plus the student, so one of these "
            "two numbers is from a different configuration."
        )
    return t / k


def reconcile(teacher_gflops: float, student_gflops: float,
              backward_factor: float, step_ms_measured: float,
              step_ms_plain_measured: float, cache_used: bool = False,
              epochs: int = 1,
              tol: float = STEP_RECONCILE_TOL) -> dict[str, Any]:
    pass


def gain_pts(acc_kd: float, acc_plain: float,
             multiplier: float | None = None) -> dict[str, Any]:
    pass


def survives(gain: float, drop_plain_pts: float | None,
             drop_kd_pts: float | None,
             tol: float = 0.0) -> dict[str, Any]:
    pass


def breakeven_table(gain: float,
                    differentials: Iterable[float]) -> list[dict[str, Any]]:
    pass

def main(output_path: str | Path = "ledger_outputs.json") -> dict[str, Any]:
    """Run every function in ledger.py and save the outputs to a JSON file."""
    teacher_gflops = 4.1
    student_gflops = 0.06
    backward_factor = 2.0
    epochs = 90
    train_examples = 1_280_000
    num_classes = 1000
    plain_run_min = 8.0

    plain_step = student_step_gflops(student_gflops, backward_factor)
    kd_step = kd_step_gflops(
        teacher_gflops, student_gflops, backward_factor, teacher_backward=False
    )
    mult = step_multiplier(kd_step, plain_step)
    cached_step = cached_step_gflops(
        teacher_gflops, student_gflops, backward_factor, epochs
    )

    full_cache = cache_bytes(train_examples, num_classes, top_k=None, views=1)
    topk_cache = cache_bytes(train_examples, num_classes, top_k=8, views=1)
    minutes = run_minutes(plain_run_min, mult)
    gain_info = gain_pts(acc_kd=72.4, acc_plain=71.2, multiplier=mult)

    results: dict[str, Any] = {
        "student_step_gflops": plain_step,
        "kd_step_gflops": kd_step,
        "step_multiplier": mult,
        "inference_multiplier": inference_multiplier(teacher_gflops, student_gflops),
        "cached_step_gflops": cached_step,
        "cached_multiplier": cached_multiplier(
            teacher_gflops, student_gflops, backward_factor, epochs
        ),
        "cache_bytes": topk_cache,
        "cache_reduction": cache_reduction(full_cache["bytes"], topk_cache["bytes"]),
        "run_minutes": minutes,
        "fits_in_session": fits_in_session(minutes),
        "teacher_share": teacher_share(teacher_gflops, kd_step),
        "reconcile": reconcile(
            teacher_gflops,
            student_gflops,
            backward_factor,
            step_ms_measured=238.0,
            step_ms_plain_measured=10.0,
            cache_used=False,
            epochs=epochs,
        ),
        "gain_pts": gain_info,
        "survives": survives(
            gain=gain_info["gain"], drop_plain_pts=0.4, drop_kd_pts=0.9
        ),
        "breakeven_table": breakeven_table(
            gain=gain_info["gain"], differentials=[0.0, 0.5, 1.0, 1.2, 1.5]
        ),
    }

    out = Path(output_path)
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


if __name__ == "__main__":
    main()
