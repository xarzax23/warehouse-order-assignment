# Warehouse Order Assignment — Constraint Programming (OR-Tools CP-SAT)

> 🇪🇸 Versión en español: [README.es.md](README.es.md)

An optimisation engine that automatically assigns warehouse order lines to teams of pickers ("queues"),
so that urgent and production-critical orders are released first without ever overloading a team.
It is a sanitised, generic re-implementation of a system that ran in a real warehouse;
**all data in this repository is synthetic.**

## The problem

Every morning hundreds of order lines are pending. Each picker queue has a limited workload,
dispatch channels have limited capacity, and some orders feed production machines that expect
material in a planned sequence. Choosing by hand is slow and inconsistent.

## The solution

A CP-SAT model decides which orders to release and to which channel group:

* maximise **priority-weighted** released orders (optionally + number of lines),
* hard per-queue workload limits (current load + new load ≤ limit, optional overbooking),
* channel-group volume capacity,
* **production orders** get a per-machine normalised bonus so the planned sequence is respected,
* **older stock orders** win ties via a sub-priority age bonus,
* optional **two-phase** solve: urgent orders first, the remainder against the leftover capacity.

```text
maximise  Σ y[o] · ( effective_priority[o]·SCALE  [+ lines[o]·LINE_WEIGHT]  + assignment_bonus )
s.t.      Σ_g x[o,g] = y[o]                         (one channel group per released order)
          Σ_o volume[o]·x[o,g] ≤ capacity[g]        (channel capacity)
          current_load[q] + Σ_o time[o,q]·y[o] ≤ limit[q]   (queue workload)
```

## Quick start

```bash
pip install -r requirements.txt
python run_demo.py                      # PRIORITY mode, two-phase
python run_demo.py --mode LINES --overbooking 15
pytest -q
```

Sample output (150 synthetic orders, solved in < 1 s):

```text
Solved in 0.1s  status={'phase1': 'OPTIMAL', 'phase2': 'OPTIMAL'}
Assigned 72/150 orders (48%)

Assignment rate by priority level:
          sum  count  mean
priority
10         14     49  0.29
100        17     49  0.35
500        13     24  0.54
1000       18     18  1.00
10000      10     10  1.00

```

## Repository layout

| Path | What it contains |
|---|---|
| `src/warehouse_assignment/solver.py` | CP-SAT model, effective-priority computation, two-phase logic |
| `src/warehouse_assignment/evaluation.py` | Pairwise-ranking (Kendall-tau) evaluation of delivery order vs plan |
| `src/warehouse_assignment/synthetic_data.py` | Reproducible synthetic data generator |
| `tests/` | pytest suite: limits never exceeded, priority ordering, bonus normalisation, metric edge cases |
| `docs/architecture.md` | End-to-end pipeline diagram and modelling decisions |
| `docs/pairwise-evaluation.md` | How impact is measured (with/without algorithm) |
| `docs/ai-agents.md` | Agent-based development & operations design (Dev, Eval, Tuning, Monitor, Data-Quality) |
| `examples/config.example.txt` | Example runtime parameters |

## Highlights

* **Optimisation modelling**: integer-scaled objective, tier-safe fractional bonuses, saturated-queue pre-blocking.
* **Measurable impact**: a robust ranking metric (normalised Kendall tau) plus Mann-Whitney U / Cohen's d for before-vs-after.
* **Production concerns**: spreadsheet-macro launch flag, watcher scripts, data-quality gate, monitoring, usage log.
* **AI-assisted engineering**: role-specific agents with explicit contracts and human approval for production changes.
* **Dashboard** (not included): read-only FastAPI + React app for operational and historical KPIs.

## Tech

Python 3.12 · OR-Tools CP-SAT · pandas / NumPy · pytest · GitHub Actions · (production: SQL Server, FastAPI, React)

## License

MIT
