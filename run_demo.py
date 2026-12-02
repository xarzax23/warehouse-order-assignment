"""End-to-end demo on synthetic data:  python run_demo.py [--mode LINES] [--no-two-phase]"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
import pandas as pd
from warehouse_assignment import SolverConfig, assign_orders, generate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orders", type=int, default=150)
    ap.add_argument("--mode", choices=["PRIORITY", "LINES"], default="PRIORITY")
    ap.add_argument("--overbooking", type=float, default=0.0)
    ap.add_argument("--no-two-phase", action="store_true")
    ap.add_argument("--time", type=int, default=20)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    orders, options, groups, limits, current = generate(a.orders)
    cfg = SolverConfig(max_time_seconds=a.time, mode=a.mode, overbooking_pct=a.overbooking,
                       two_phase=not a.no_two_phase)
    res = assign_orders(orders, options, groups, limits, current, cfg, now=pd.Timestamp("2026-01-15 08:00"))

    df = res.assignments
    print(f"\nSolved in {res.elapsed_seconds:.1f}s  status={res.status}")
    print(f"Assigned {df.assigned.sum()}/{len(df)} orders ({df.assigned.mean():.0%})")
    print("\nAssignment rate by priority level:")
    print(df.groupby("priority").assigned.agg(["sum", "count", "mean"]).round(2).to_string())
    print("\nQueue utilisation after assignment (load / limit):")
    for q in sorted(limits):
        print(f"  {q}: {res.final_queue_load.get(q, 0):6.1f} / {limits[q]:5.1f}")
    Path("outputs").mkdir(exist_ok=True)
    df.to_csv("outputs/assignment.csv", index=False)
    print("\nWritten outputs/assignment.csv")


if __name__ == "__main__":
    main()
