"""Constraint-programming solver that assigns warehouse orders to picker queues.

Model (OR-Tools CP-SAT)
-----------------------
Decision variables
    y[o]    = 1 if order ``o`` is released to the warehouse floor
    x[o,g]  = 1 if order ``o`` is routed to dispatch-channel group ``g``
              (sum_g x[o,g] == y[o])

Constraints
    1. an order uses at most one channel group
    2. channel-group volume capacity            (optional, ``ignore_channel_capacity``)
    3. per-queue workload limit                 (current load + new load <= limit)

Objective (maximise)
    sum_o y[o] * (effective_priority[o] * SCALE [+ lines * LINE_WEIGHT] + bonus)

    effective_priority = base priority
                       + workshop bonus   (urgent production orders, by planned position)
                       + age sub-bonus    (older stock orders first, always < 1 priority point)

Two-phase logic (optional)
    Phase 1 solves high-priority orders first; phase 2 solves the rest against the
    workload / channel usage left over by phase 1.
"""
from __future__ import annotations

import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Optional

import pandas as pd
from ortools.sat.python import cp_model

log = logging.getLogger(__name__)

WORKSHOP = "WORKSHOP"   # orders feeding a production machine (planned sequence matters)
STOCK = "STOCK"         # regular stock orders


@dataclass
class SolverConfig:
    max_time_seconds: int = 20
    mode: str = "PRIORITY"                 # "PRIORITY" | "LINES"
    overbooking_pct: float = 0.0           # only applied in LINES mode
    ignore_channel_capacity: bool = False
    max_orders_per_machine: int = 0        # 0 = unlimited; keeps the most urgent ones
    two_phase: bool = True
    phase1_priority_threshold: int = 1000
    workshop_in_phase1: bool = True
    assignment_bonus: int = 0              # flat reward for each assigned order
    bonus_factor: float = 9.0              # max workshop bonus (< 10 so it never beats 1 priority level)
    scale: int = 10_000                    # weight of one priority point
    line_weight: int = 100                 # weight of one order line (LINES mode)
    age_hours_divisor: float = 10_000.0    # hours -> sub-bonus (capped below 1.0)
    num_workers: int = 8
    random_seed: int = 7                   # reproducible demos


@dataclass
class AssignmentResult:
    assignments: pd.DataFrame              # one row per order
    status: Dict[str, str] = field(default_factory=dict)
    final_queue_load: Dict[str, float] = field(default_factory=dict)
    elapsed_seconds: float = 0.0


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def effective_priorities(orders: pd.DataFrame, cfg: SolverConfig,
                         now: Optional[pd.Timestamp] = None) -> pd.DataFrame:
    """Return ``orders`` with ``workshop_bonus``, ``age_bonus`` and ``effective_priority``.

    * Workshop bonus is normalised **per machine**: position 1 gets ``bonus_factor``,
      the last position gets ~0, so machines with few orders are not under-weighted.
    * Age bonus is applied to STOCK orders only. For WORKSHOP orders the planned
      position already encodes the order; adding age could invert the sequence.
    """
    df = orders.copy()
    now = now or pd.Timestamp.now()
    df["workshop_bonus"] = 0.0
    df["age_bonus"] = 0.0

    ws = df["order_type"] == WORKSHOP
    pos = pd.to_numeric(df["planned_position"], errors="coerce")
    valid = ws & pos.notna() & (pos > 0)
    max_pos = pos[valid].groupby(df.loc[valid, "machine"]).max()

    for idx in df.index[ws]:
        m = df.at[idx, "machine"]
        mp = int(max_pos.get(m, 1))
        p = pos.at[idx]
        p = mp if (pd.isna(p) or p <= 0) else int(p)    # unknown position -> last
        bonus = cfg.bonus_factor if mp <= 1 else cfg.bonus_factor * (1 - (p - 1) / mp)
        df.at[idx, "workshop_bonus"] = min(max(0.0, bonus), 9.99)

    stock = ~ws & df["reserved_at"].notna()
    age_h = (now - pd.to_datetime(df.loc[stock, "reserved_at"])).dt.total_seconds() / 3600
    df.loc[stock, "age_bonus"] = (age_h.clip(lower=0) / cfg.age_hours_divisor).clip(upper=0.999)

    df["effective_priority"] = df["priority"] + df["workshop_bonus"] + df["age_bonus"]
    return df


def _objective_value(row, cfg: SolverConfig) -> int:
    value = row["effective_priority"] * cfg.scale
    if cfg.mode == "LINES":
        value += row["num_lines"] * cfg.line_weight
    return int(value) + int(cfg.assignment_bonus)


def _limit(queue: str, limits: Dict[str, float], cfg: SolverConfig) -> float:
    base = limits.get(queue, 100.0)
    if cfg.mode == "LINES" and cfg.overbooking_pct > 0:
        base *= 1 + cfg.overbooking_pct / 100.0
    return base


# --------------------------------------------------------------------------- #
# Single CP-SAT solve
# --------------------------------------------------------------------------- #
def _solve_once(orders: pd.DataFrame, options: pd.DataFrame, groups: pd.DataFrame,
                workload: Dict[str, float], limits: Dict[str, float],
                channel_used: Dict[str, float], cfg: SolverConfig):
    """Solve one batch. Returns (assigned: dict order_id -> group_id, status_name)."""
    model = cp_model.CpModel()
    ids = list(orders["order_id"])
    y = {o: model.NewBoolVar(f"y_{o}") for o in ids}
    x = {(o, g): model.NewBoolVar(f"x_{o}_{g}") for o in ids for g in groups["group_id"]}

    # 1. one channel group per released order
    for o in ids:
        model.Add(sum(x[o, g] for g in groups["group_id"]) == y[o])

    # 2. channel-group capacity
    if not cfg.ignore_channel_capacity:
        vol = orders.set_index("order_id")["volume"].astype(int).to_dict()
        for _, g in groups.iterrows():
            cap = int(g["capacity_per_channel"] * g["available_channels"])
            cap = max(0, cap - int(channel_used.get(g["group_id"], 0)))
            model.Add(sum(vol[o] * x[o, g["group_id"]] for o in ids) <= cap)

    # 3. queue workload limits
    load_by_order_queue = (options.groupby(["order_id", "queue"])["prep_time"].sum()
                           .astype(int).to_dict())
    queues = set(options["queue"]) | set(workload)
    for q in queues:
        max_load = _limit(q, limits, cfg)
        current = workload.get(q, 0.0)
        terms = [(load_by_order_queue.get((o, q), 0), y[o]) for o in ids
                 if load_by_order_queue.get((o, q), 0) > 0]
        if not terms:
            continue
        if current >= max_load:                    # saturated -> block every order using it
            for t, var in terms:
                model.Add(var == 0)
            continue
        model.Add(sum(t * var for t, var in terms) <= int(max_load - current))

    # Objective
    model.Maximize(sum(_objective_value(r, cfg) * y[r["order_id"]]
                       for _, r in orders.iterrows()))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = cfg.max_time_seconds
    solver.parameters.num_workers = cfg.num_workers
    solver.parameters.random_seed = cfg.random_seed
    status = solver.Solve(model)
    name = solver.StatusName(status)

    assigned: Dict[str, str] = {}
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        for o in ids:
            if solver.Value(y[o]):
                assigned[o] = next(g for g in groups["group_id"] if solver.Value(x[o, g]))
    return assigned, name, load_by_order_queue


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def assign_orders(orders: pd.DataFrame, options: pd.DataFrame, groups: pd.DataFrame,
                  queue_limits: Dict[str, float], current_load: Optional[Dict[str, float]] = None,
                  cfg: Optional[SolverConfig] = None,
                  now: Optional[pd.Timestamp] = None) -> AssignmentResult:
    """Assign orders to channel groups while respecting per-queue workload limits."""
    cfg = cfg or SolverConfig()
    t0 = time.time()
    workload = defaultdict(float, current_load or {})

    # Overbooking is only meaningful in LINES mode (policy: never exceed limit otherwise)
    if cfg.mode != "LINES":
        cfg.overbooking_pct = 0.0

    df = effective_priorities(orders, cfg, now)

    # Keep only the N most urgent workshop orders per machine
    if cfg.max_orders_per_machine > 0:
        ws = df[df["order_type"] == WORKSHOP].sort_values("planned_position")
        keep = ws.groupby("machine").head(cfg.max_orders_per_machine)["order_id"]
        df = df[(df["order_type"] != WORKSHOP) | df["order_id"].isin(keep)]

    # Split into phases
    if cfg.two_phase:
        p1_mask = df["priority"] >= cfg.phase1_priority_threshold
        if cfg.workshop_in_phase1:
            p1_mask |= df["order_type"] == WORKSHOP
        batches = [("phase1", df[p1_mask]), ("phase2", df[~p1_mask])]
    else:
        batches = [("single", df)]

    channel_used: Dict[str, float] = defaultdict(float)
    assigned_all: Dict[str, str] = {}
    status: Dict[str, str] = {}

    for name, batch in batches:
        if batch.empty:
            continue
        opts = options[options["order_id"].isin(batch["order_id"])]
        assigned, st, per_queue = _solve_once(batch, opts, groups, workload, queue_limits,
                                              channel_used, cfg)
        status[name] = st
        vols = batch.set_index("order_id")["volume"].to_dict()
        for o, g in assigned.items():
            channel_used[g] += vols[o]
            for (oid, q), t in per_queue.items():
                if oid == o:
                    workload[q] += t
        assigned_all.update(assigned)
        log.info("%s: %d/%d assigned (%s)", name, len(assigned), len(batch), st)

    out = df.copy()
    out["assigned"] = out["order_id"].isin(assigned_all)
    out["channel_group"] = out["order_id"].map(assigned_all)
    return AssignmentResult(out, status, dict(workload), time.time() - t0)
