# Architecture

```mermaid
flowchart LR
    ERP[(ERP / WMS<br/>SQL Server)] -->|extract & clean| PREP[Data preparation<br/>pandas]
    PREP --> CSV[(orders · options<br/>channels · queue load)]
    CFG[[Runtime config<br/>flag + parameters]] --> SOLVER
    CSV --> DQ{Data-quality<br/>agent}
    DQ -->|ok| SOLVER[CP-SAT solver<br/>OR-Tools]
    SOLVER --> OUT[Assignments · queue load<br/>global ordering · rejections]
    OUT --> WMS[Warehouse floor / team leaders]
    OUT --> LOG[(Usage log)]
    LOG --> EVAL[Evaluation agent<br/>pairwise ranking]
    ERP --> EVAL
    EVAL --> DASH[Read-only web dashboard<br/>FastAPI + React]
    EVAL --> TUNE[Tuning agent<br/>Optuna]
    TUNE -.proposes.-> CFG
```

## Components

| Component | Role |
|---|---|
| **Data preparation** | Pulls pending order lines from the ERP, normalises them, builds the four solver inputs (orders, queue options, channels, current queue load). |
| **Solver** | CP-SAT model: maximise priority-weighted released orders subject to per-queue workload limits and channel-group capacity. See `src/warehouse_assignment/solver.py`. |
| **Trigger** | A flag in a shared config file (`Lanzar calculo = YES`) is polled by a watcher; the solver resets it after running. Allows non-developers to launch a run from a spreadsheet macro. |
| **Evaluation** | Measures whether the warehouse delivers material in the order production planned (pairwise ranking, see `pairwise-evaluation.md`), comparing days with and without the algorithm. |
| **Dashboard** | Read-only FastAPI + React app that shows operational status and before/after KPIs. |

## Modelling decisions worth noting

* **Integer objective** – CP-SAT needs integers, so priorities are scaled (`SCALE = 10 000`) and
  the fractional bonuses live below one priority level. A bonus can never promote an order across a priority tier.
* **Per-machine normalisation** of the workshop bonus – position 1 on every machine gets the same maximum bonus, whatever the queue length.
* **Age sub-bonus (< 1.0)** breaks ties between stock orders of equal priority in favour of older ones; deliberately *not* applied to production orders, where the plan already defines the sequence.
* **Two-phase solve** – urgent orders are solved first; the rest see the workload and channel capacity that remain. This keeps the model small and gives a strict "urgent first" guarantee.
* **No-overbooking policy** – overbooking is only honoured in `LINES` mode; in `PRIORITY` mode queue limits are hard.
* **Saturated queues** – if a queue is already at/over its limit, every order using it is blocked up-front instead of leaving it to the solver.
