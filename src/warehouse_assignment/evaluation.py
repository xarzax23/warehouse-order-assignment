"""Pairwise ranking evaluation (normalised Kendall tau) of delivery order vs plan.

Unit of analysis: machine-day. For every pair (A, B) on the same machine and day with
planned_position(A) < planned_position(B):

    delivered A before B  -> correct pair
    delivered B before A  -> inverted pair
    equal positions / delivery gap < ``min_gap`` -> excluded (not discriminable)

score = correct / evaluable pairs   (1.0 = perfect order, 0.0 = fully inverted)
"""
from __future__ import annotations

from itertools import combinations

import pandas as pd


def pairwise_score(df: pd.DataFrame, min_gap: pd.Timedelta = pd.Timedelta(minutes=30)) -> pd.DataFrame:
    """df columns: machine, day, planned_position, delivered_at. One row per machine-day."""
    d = df.dropna(subset=["planned_position", "delivered_at"])
    out = []
    for (machine, day), g in d.groupby(["machine", "day"]):
        if len(g) < 2:
            continue
        correct = total = 0
        for a, b in combinations(g.itertuples(), 2):
            if a.planned_position == b.planned_position:
                continue
            first, second = (a, b) if a.planned_position < b.planned_position else (b, a)
            gap = second.delivered_at - first.delivered_at
            if abs(gap) < min_gap:
                continue
            total += 1
            correct += gap > pd.Timedelta(0)
        if total:
            out.append(dict(machine=machine, day=day, pairs=total, correct=correct,
                            score=correct / total))
    return pd.DataFrame(out)


def global_score(per_machine: pd.DataFrame) -> float:
    """Pair-weighted mean over machine-days."""
    if per_machine.empty:
        return float("nan")
    return per_machine["correct"].sum() / per_machine["pairs"].sum()
