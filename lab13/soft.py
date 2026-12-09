
from __future__ import annotations

import math
from typing import Any, Iterable, Sequence

from schema import TEMPERATURES_MIN, SchemaError

import json
from pathlib import Path


def softmax_at(logits: Sequence[float], T: float = 1.0) -> list[float]:
    if T <= 0.0:
        raise SchemaError(
            f"softmax_at called with T={T}. A temperature divides the logits "
            "and zero is not a divisor; the schema refuses anything under "
            "0.05 for the same reason."
        )
    z = [float(x) / float(T) for x in logits]
    if not z:
        raise SchemaError("softmax_at called with no logits.")
    m = max(z)
    e = [math.exp(x - m) for x in z]
    s = sum(e)
    return [x / s for x in e]


def log_softmax_at(logits: Sequence[float], T: float = 1.0) -> list[float]:
    if T <= 0.0:
        raise SchemaError(f"log_softmax_at called with T={T}.")
    z = [float(x) / float(T) for x in logits]
    if not z:
        raise SchemaError("log_softmax_at called with no logits.")
    m = max(z)
    lse = m + math.log(sum(math.exp(x - m) for x in z))
    return [x - lse for x in z]


def alignment(teacher_classes: Sequence[str],
              student_classes: Sequence[str]) -> dict[str, Any]:
    t = list(teacher_classes)
    s = list(student_classes)
    if not t or not s:
        raise SchemaError(
            f"alignment called with {len(t)} teacher classes and {len(s)} "
            "student ones. An empty list is not agreement. A checkpoint that "
            "reports no classes was loaded from the wrong key, and returning "
            "aligned=True here would turn Stage A green on the strength of "
            "having compared nothing."
        )
    first = None
    for i in range(min(len(t), len(s))):
        if t[i] != s[i]:
            first = i
            break
    if first is None and len(t) != len(s):
        first = min(len(t), len(s))
    return {
        "aligned": t == s,
        "same_length": len(t) == len(s),
        "same_set": set(t) == set(s),
        "first_mismatch": first,
        "teacher_n": len(t),
        "student_n": len(s),
    }


def predicted_index(logits: Sequence[float]) -> int:
    v = list(logits)
    if not v:
        raise SchemaError("predicted_index called with no logits.")
    best = 0
    for i in range(1, len(v)):
        if v[i] > v[best]:
            best = i
    return best


def one_hot(index: int, n: int) -> list[float]:
    if n <= 0:
        raise SchemaError(f"one_hot called with n={n}.")
    if index < 0 or index >= n:
        raise SchemaError(
            f"one_hot index {index} is outside a {n}-class vector. An index "
            "one past the end is a label file that was one-based."
        )
    return [1.0 if i == index else 0.0 for i in range(n)]


def wrong_class_mass(probs: Sequence[float], label_index: int) -> float:
    p = list(probs)
    if label_index < 0 or label_index >= len(p):
        raise SchemaError(
            f"wrong_class_mass label_index {label_index} is outside a "
            f"{len(p)}-entry vector."
        )
    return float(sum(p) - p[label_index])


def entropy(probs: Sequence[float]) -> float:
    total = 0.0
    for p in probs:
        if p > 0.0:
            total -= float(p) * math.log(float(p))
    return total


def ordering(probs: Sequence[float],
             classes: Sequence[str]) -> list[tuple[str, float]]:
    p = list(probs)
    c = list(classes)
    if len(p) != len(c):
        raise SchemaError(
            f"ordering got {len(p)} probabilities and {len(c)} class names."
        )
    idx = sorted(range(len(p)), key=lambda i: (-p[i], i))
    return [(c[i], p[i]) for i in idx]


def pair_ratio(logits: Sequence[float], i: int, j: int, T: float) -> float:
    if T <= 0.0:
        raise SchemaError(f"pair_ratio called with T={T}.")
    v = list(logits)
    for k in (i, j):
        if k < 0 or k >= len(v):
            raise SchemaError(
                f"pair_ratio index {k} is outside a {len(v)}-entry vector.")
    return math.exp((v[i] - v[j]) / float(T))


def ordering_preserved(logits: Sequence[float],
                       temperatures: Iterable[float]) -> dict[str, Any]:
    ts = [float(t) for t in temperatures]
    if len(ts) < 2:
        raise SchemaError(
            f"ordering_preserved called with {len(ts)} temperature(s). The "
            "question is whether the ranking CHANGES between temperatures, "
            "and one temperature answers it vacuously: every single-element "
            "list is constant, so the function would return preserved=True "
            "having established nothing. Stage B records at least "
            f"{TEMPERATURES_MIN}."
        )
    orders = []
    for t in ts:
        p = softmax_at(logits, t)
        orders.append(tuple(sorted(range(len(p)), key=lambda i: (-p[i], i))))
    return {
        "preserved": all(o == orders[0] for o in orders),
        "reference": orders[0],
        "orders": orders,
        "temperatures": ts,
    }


def sigmoid(x: float) -> float:
    if x >= 0.0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def two_class_prob(gap: float, T: float = 1.0) -> float:
    if T <= 0.0:
        raise SchemaError(f"two_class_prob called with T={T}.")
    return sigmoid(float(gap) / float(T))


def same_picture(gap_a: float, t_a: float, gap_b: float,
                 t_b: float, tol: float = 1e-9) -> dict[str, Any]:
    if t_a <= 0.0 or t_b <= 0.0:
        raise SchemaError(
            f"same_picture called with T={t_a} and T={t_b}.")
    ra = float(gap_a) / float(t_a)
    rb = float(gap_b) / float(t_b)
    pa = sigmoid(ra)
    pb = sigmoid(rb)
    return {
        "same": abs(pa - pb) <= tol,
        "p_a": pa,
        "p_b": pb,
        "difference": pa - pb,
        "ratio_a": ra,
        "ratio_b": rb,
    }


def top_k_mass(probs: Sequence[float], k: int) -> float:
    pass


def truncate_top_k(probs: Sequence[float], k: int) -> dict[str, Any]:
    pass


def temperature_row(logits: Sequence[float], T: float, label_index: int,
                    k: int) -> dict[str, Any]:
    pass


def temperature_table(logits: Sequence[float],
                      temperatures: Iterable[float], label_index: int,
                      k: int) -> list[dict[str, Any]]:
    pass


def main(output_path: str | Path = "soft_outputs.json") -> dict[str, Any]:
    """Run every function in soft.py and save the outputs to a JSON file."""
    logits = [5.0, 2.0, 1.0, -1.0]
    teacher_classes = ["cat", "dog", "bird", "fish"]
    student_classes = ["cat", "bird", "dog", "fish"]
    temperatures = [1.0, 2.0, 4.0, 10.0]
    T = 2.0
    label_index = 0
    k = 2

    probs = softmax_at(logits, T=T)

    results: dict[str, Any] = {
        "softmax_at": probs,
        "log_softmax_at": log_softmax_at(logits, T=T),
        "alignment": alignment(teacher_classes, student_classes),
        "predicted_index": predicted_index(logits),
        "one_hot": one_hot(label_index, len(logits)),
        "wrong_class_mass": wrong_class_mass(probs, label_index),
        "entropy": entropy(probs),
        "ordering": ordering(probs, teacher_classes),
        "pair_ratio": pair_ratio(logits, i=0, j=1, T=T),
        "ordering_preserved": ordering_preserved(logits, temperatures),
        "sigmoid": sigmoid(1.5),
        "two_class_prob": two_class_prob(gap=4.0, T=T),
        "same_picture": same_picture(gap_a=4.0, t_a=4.0, gap_b=1.0, t_b=1.0),
        "top_k_mass": top_k_mass(probs, k=k),
        "truncate_top_k": truncate_top_k(probs, k=k),
        "temperature_row": temperature_row(logits, T=T, label_index=label_index, k=k),
        "temperature_table": temperature_table(
            logits, temperatures=temperatures, label_index=label_index, k=k
        ),
    }

    out = Path(output_path)
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


if __name__ == "__main__":
    main()

