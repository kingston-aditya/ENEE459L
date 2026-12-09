from __future__ import annotations

import math
from typing import Any, Iterable, Sequence

from schema import SchemaError
from soft import log_softmax_at, softmax_at

# How far a declared alpha may sit from the balancing alpha before Stage C
# stops calling them the same choice. Two percentage points: tighter than that
# and every session fails, because the balancing alpha moves during training
# and the declared one does not.
SPLIT_TOL = 0.02

# The share a reader assumes when they see alpha = 0.5. Named so that the one
# place that compares against it is readable, and so that nobody is tempted to
# write 0.5 twice and mean two different things by it.
ASSUMED_SHARE = 0.5

import json
from pathlib import Path


def kl(p: Sequence[float], q: Sequence[float]) -> float:
    a = [float(x) for x in p]
    b = [float(x) for x in q]
    if len(a) != len(b):
        raise SchemaError(
            f"kl called with {len(a)} and {len(b)} entries. A divergence is "
            "between two distributions over the same classes."
        )
    if not a:
        raise SchemaError("kl called with empty distributions.")
    total = 0.0
    for i, (pi, qi) in enumerate(zip(a, b)):
        if pi < 0.0 or qi < 0.0:
            raise SchemaError(
                f"kl entry {i} is negative ({pi!r}, {qi!r}). Whatever these "
                "two lists are, they are not distributions."
            )
        if pi == 0.0:
            continue
        if qi == 0.0:
            raise SchemaError(
                f"kl entry {i}: the teacher gives this class {pi:.6f} and "
                "the student gives it exactly zero, so the divergence is "
                "infinite. A student that has ruled a class out completely "
                "has almost always been handed the wrong class order; see "
                "`soft.alignment` and Stage A."
            )
        total += pi * math.log(pi / qi)
    return total


def soft_target(teacher_logits: Sequence[float], T: float) -> list[float]:
    return softmax_at(teacher_logits, T)


def tsq_factor(T: float) -> float:
    t = float(T)
    if t <= 0.0:
        raise SchemaError(
            f"tsq_factor called with T={T}. Squaring it would return 0 and "
            "silently delete the soft term."
        )
    return t * t


def soft_term(teacher_logits: Sequence[float], student_logits: Sequence[float],
              T: float, tsq: bool = True) -> float:
    p = softmax_at(teacher_logits, T)
    lq = log_softmax_at(student_logits, T)
    if len(p) != len(lq):
        raise SchemaError(
            f"soft_term: the teacher has {len(p)} logits and the student has "
            f"{len(lq)}. That is not a temperature problem; see Stage A."
        )
    d = 0.0
    for pi, lqi in zip(p, lq):
        if pi > 0.0:
            d += pi * (math.log(pi) - lqi)
    # A divergence is non-negative, and floating point can put it a few parts
    # in 1e16 below zero when the two distributions are identical. Clamp, so
    # that a converged run reports 0.0 rather than -1.1e-16 and the schema's
    # "no negative term" rule does not fire on success.
    if d < 0.0:
        d = 0.0
    return d * tsq_factor(T) if tsq else d


def hard_term(student_logits: Sequence[float], label_index: int) -> float:
    lq = log_softmax_at(student_logits, 1.0)
    if not 0 <= int(label_index) < len(lq):
        raise SchemaError(
            f"hard_term label_index is {label_index!r} against "
            f"{len(lq)} classes."
        )
    return -lq[int(label_index)]


def blended(soft: float, hard: float, alpha: float) -> dict[str, Any]:
    a = float(alpha)
    if not 0.0 <= a <= 1.0:
        raise SchemaError(
            f"blended alpha is {alpha!r}. Alpha is a weight in [0, 1]; "
            "outside it one of the two terms is being subtracted, and a loss "
            "with a term subtracted is minimised by making that term large."
        )
    s = float(soft)
    h = float(hard)
    if s < 0.0 or h < 0.0:
        raise SchemaError(
            f"blended called with a negative term (soft={s!r}, hard={h!r}). "
            "Neither a divergence nor a cross-entropy can be negative."
        )
    sw = a * s
    hw = (1.0 - a) * h
    return {"total": sw + hw, "soft_weighted": sw, "hard_weighted": hw,
            "alpha": a}


def term_ratio(soft: float, hard: float) -> float:
    h = float(hard)
    if h <= 0.0:
        raise SchemaError(
            f"term_ratio called with hard={hard!r}. A hard term of zero means "
            "the student assigns the true class probability 1 to the "
            "precision of a float, which on real data means the label leaked "
            "into the input; the ratio is not the interesting quantity there."
        )
    s = float(soft)
    if s < 0.0:
        raise SchemaError(f"term_ratio called with soft={soft!r}.")
    return s / h


def split(soft: float, hard: float, alpha: float) -> dict[str, Any]:
    b = blended(soft, hard, alpha)
    total = b["total"]
    if total <= 0.0:
        raise SchemaError(
            "split called on a total of zero. Both terms are zero, or alpha "
            "is at an end point and the surviving term is zero; either way "
            "there is no split to report."
        )
    ss = b["soft_weighted"] / total
    return {"soft_share": ss, "hard_share": b["hard_weighted"] / total,
            "total": total, "even": abs(ss - ASSUMED_SHARE) <= SPLIT_TOL,
            "alpha": b["alpha"]}


def balancing_alpha(soft: float, hard: float) -> float:
    s = float(soft)
    h = float(hard)
    if s < 0.0 or h < 0.0:
        raise SchemaError(
            f"balancing_alpha called with a negative term ({s!r}, {h!r})."
        )
    if s + h <= 0.0:
        raise SchemaError(
            "balancing_alpha called with both terms zero. There is nothing "
            "to balance and every alpha is as even as every other."
        )
    return h / (s + h)


def balancing_alpha_table(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = list(rows)
    if not rows:
        raise SchemaError(
            "balancing_alpha_table called with no epoch records. The table "
            "IS the argument -- that the balancing alpha moves -- and an "
            "empty one would return an empty list, which reads at the call "
            "site as a table with nothing wrong in it."
        )
    out: list[dict[str, Any]] = []
    for i, r in enumerate(rows):
        for key in ("epoch", "soft", "hard"):
            if key not in r:
                raise SchemaError(
                    f"balancing_alpha_table row {i} has no {key!r}. These are "
                    "stage_c epoch records; see schema.REQUIRED_STAGE_C_EPOCH."
                )
        s = float(r["soft"])
        h = float(r["hard"])
        out.append({"epoch": int(r["epoch"]), "soft": s, "hard": h,
                    "balancing": balancing_alpha(s, h)})
    return out


def terms_at(teacher_logits: Sequence[float], student_logits: Sequence[float],
             label_index: int, T: float,
             tsq: bool = True) -> dict[str, Any]:
    pass


def epoch_terms(rows: Iterable[dict[str, Any]],
                alpha: float) -> list[dict[str, Any]]:
    pass


def ratio_trend(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    pass


def alpha_matches_split(alpha: float, soft: float, hard: float,
                        tol: float = SPLIT_TOL) -> dict[str, Any]:
    pass

def main(output_path: str | Path = "blend_outputs.json") -> dict[str, Any]:
    """Run every function in blend.py and save the outputs to a JSON file."""
    teacher_logits = [5.0, 1.0]
    student_logits = [3.0, 2.0]
    T = 4.0
    label_index = 0
    alpha = 0.5

    p = soft_target(teacher_logits, T=T)
    q = softmax_at(student_logits, T=T)
    soft = soft_term(teacher_logits, student_logits, T=T, tsq=True)
    hard = hard_term(student_logits, label_index=label_index)

    epoch_rows = [
        {"epoch": 1, "soft": soft, "hard": hard},
        {"epoch": 2, "soft": 0.62, "hard": 0.25},
        {"epoch": 3, "soft": 0.31, "hard": 0.19},
    ]

    results: dict[str, Any] = {
        "kl": kl(p, q),
        "soft_target": p,
        "tsq_factor": tsq_factor(T),
        "soft_term": soft,
        "hard_term": hard,
        "blended": blended(soft, hard, alpha=alpha),
        "term_ratio": term_ratio(soft, hard),
        "split": split(soft, hard, alpha=alpha),
        "balancing_alpha": balancing_alpha(soft, hard),
        "balancing_alpha_table": balancing_alpha_table(epoch_rows),
        "terms_at": terms_at(
            teacher_logits, student_logits, label_index=label_index, T=T, tsq=True
        ),
        "epoch_terms": epoch_terms(epoch_rows, alpha=alpha),
        "ratio_trend": ratio_trend(epoch_rows),
        "alpha_matches_split": alpha_matches_split(alpha, soft, hard),
    }

    out = Path(output_path)
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


if __name__ == "__main__":
    main()

