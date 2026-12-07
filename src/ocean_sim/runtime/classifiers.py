"""Common contract for model backends used by the operator pipeline."""

from __future__ import annotations

import math
from typing import Any, Iterable


def ordered_probabilities(predictions: Any, labels: list[str]) -> list[float]:
    """Return probabilities in the requested label order without hiding bad output."""
    if not isinstance(predictions, list) or not labels or len(set(labels)) != len(labels):
        raise ValueError("invalid prediction or label schema")
    by_label: dict[str, float] = {}
    for row in predictions:
        if not isinstance(row, dict) or set(row) != {"className", "probability"}:
            raise ValueError("invalid classifier row")
        name, probability = row["className"], row["probability"]
        if not isinstance(name, str) or name in by_label or name not in labels:
            raise ValueError("unknown or duplicate classifier label")
        if type(probability) not in (int, float) or not math.isfinite(probability) or not 0 <= probability <= 1:
            raise ValueError("invalid classifier probability")
        by_label[name] = float(probability)
    if set(by_label) != set(labels):
        raise ValueError("missing classifier label")
    values = [by_label[name] for name in labels]
    if not math.isclose(sum(values), 1.0, rel_tol=0.0, abs_tol=1e-5):
        raise ValueError("classifier probabilities do not sum to one")
    return values


def average_image_scores(rows: Iterable[list[dict[str, Any]]], labels: list[str]) -> list[float]:
    """Aggregate observed TM image scores; this is not learned temporal inference."""
    rows = list(rows)
    if not rows:
        raise ValueError("no observed image predictions")
    ordered = [ordered_probabilities(row, labels) for row in rows]
    return [sum(row[index] for row in ordered) / len(ordered) for index in range(len(labels))]
