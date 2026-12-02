import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
import pandas as pd
import pytest
from warehouse_assignment import (SolverConfig, assign_orders, effective_priorities,
                                  generate, pairwise_score, global_score, WORKSHOP)

NOW = pd.Timestamp("2026-01-15 08:00")


def run(**kw):
    o, op, g, lim, cur = generate(60)
    res = assign_orders(o, op, g, lim, cur, SolverConfig(max_time_seconds=10, **kw), now=NOW)
    return res, lim, cur


def test_queue_limits_never_exceeded():
    res, lim, _ = run()
    for q, load in res.final_queue_load.items():
        assert load <= lim[q] + 1e-6


def test_high_priority_assigned_before_low():
    res, _, _ = run()
    df = res.assignments
    if (~df.assigned).any() and df.assigned.any():
        assert df[df.assigned].priority.mean() >= df[~df.assigned].priority.mean()


def test_workshop_bonus_normalised_per_machine():
    o, *_ = generate(80)
    df = effective_priorities(o, SolverConfig(), NOW)
    ws = df[df.order_type == WORKSHOP]
    first = ws[ws.planned_position == 1]
    assert (first.workshop_bonus > 8).all()
    assert (df.workshop_bonus < 10).all()
    assert (df[df.order_type != WORKSHOP].age_bonus < 1).all()


def test_overbooking_ignored_in_priority_mode():
    cfg = SolverConfig(mode="PRIORITY", overbooking_pct=50)
    o, op, g, lim, cur = generate(40)
    res = assign_orders(o, op, g, lim, cur, cfg, now=NOW)
    assert all(res.final_queue_load[q] <= lim[q] + 1e-6 for q in res.final_queue_load)


def test_pairwise_score_perfect_and_inverted():
    t = pd.Timestamp("2026-01-15 08:00")
    ok = pd.DataFrame(dict(machine="M1", day="d", planned_position=[1, 2, 3],
                           delivered_at=[t, t + pd.Timedelta(hours=1), t + pd.Timedelta(hours=2)]))
    assert global_score(pairwise_score(ok)) == 1.0
    bad = ok.assign(delivered_at=ok.delivered_at[::-1].values)
    assert global_score(pairwise_score(bad)) == 0.0


def test_pairwise_excludes_ties_and_close_deliveries():
    t = pd.Timestamp("2026-01-15 08:00")
    df = pd.DataFrame(dict(machine="M1", day="d", planned_position=[1, 1, 2],
                           delivered_at=[t, t, t + pd.Timedelta(minutes=10)]))
    assert pairwise_score(df).empty
