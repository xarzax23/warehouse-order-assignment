"""Reproducible synthetic data. Nothing here comes from a real company or user."""
from __future__ import annotations

from typing import Dict, Tuple

import numpy as np
import pandas as pd

from .solver import STOCK, WORKSHOP


def generate(n_orders: int = 150, n_machines: int = 6, n_queues: int = 8,
             seed: int = 42) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, float], Dict[str, float]]:
    """Return (orders, options, channel_groups, queue_limits, current_load)."""
    rng = np.random.default_rng(seed)
    now = pd.Timestamp("2026-01-15 08:00")
    queues = [f"Q{i:02d}" for i in range(1, n_queues + 1)]
    machines = [f"M{i:02d}" for i in range(1, n_machines + 1)]

    rows, opt_rows = [], []
    next_pos = {m: 1 for m in machines}
    for i in range(n_orders):
        oid = f"ORD{i:05d}"
        is_ws = rng.random() < 0.35
        machine, pos = None, None
        if is_ws:
            machine = str(rng.choice(machines))
            pos = next_pos[machine]
            next_pos[machine] += 1
        n_lines = int(rng.integers(1, 9))
        rows.append(dict(
            order_id=oid,
            priority=int(rng.choice([10, 100, 500, 1000, 10000], p=[.35, .3, .15, .15, .05])),
            order_type=WORKSHOP if is_ws else STOCK,
            machine=machine,
            planned_position=pos if is_ws else np.nan,
            num_lines=n_lines,
            volume=int(rng.integers(1, 12)),
            reserved_at=now - pd.Timedelta(hours=float(rng.uniform(1, 96))),
        ))
        for _ in range(n_lines):
            opt_rows.append(dict(order_id=oid, queue=str(rng.choice(queues)),
                                 prep_time=float(rng.choice([2, 3, 4]))))

    orders = pd.DataFrame(rows)
    options = pd.DataFrame(opt_rows)
    groups = pd.DataFrame(dict(group_id=["G6", "G12", "G24"],
                               capacity_per_channel=[6, 12, 24],
                               available_channels=[20, 12, 6]))
    limits = {q: float(rng.integers(150, 260)) for q in queues}
    current = {q: float(rng.integers(0, 40)) for q in queues}
    return orders, options, groups, limits, current
