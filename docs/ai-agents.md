# AI-assisted development: agent design

The project was developed and operated with a small set of role-specific agents
(specified as markdown contracts: purpose, trigger, inputs, outputs, skills).

| Agent | Purpose | Trigger |
|---|---|---|
| **DevAgent** | Compare algorithm versions, detect breaking changes, run regression tests between versions, keep config migrations and changelog. | Manual / new version detected |
| **EvalAgent** | Daily (D+1) and historical pairwise evaluation; flags days whose score drops > 5 pts vs the 30-day mean. | Daily / monthly |
| **TuningAgent** | Grid or Bayesian (Optuna) search over `BONUS_FACTOR`, `SCALE`, overbooking %, … on historical data; proposes a config, **human approves**. | Weekly / on degradation |
| **MonitorAgent** | Watches pipeline health (stuck flag, stale outputs, INFEASIBLE/timeout, network failures) and classifies/recovers. | Every 5 min |
| **DataQualityAgent** | Validates solver inputs before every run: `CRITICAL` blocks the run, `WARNING` continues with a note. | Before each run |

Design principles: explicit inputs/outputs per agent, human-in-the-loop for anything that changes
production parameters, structured logs, and deterministic checks (exit codes) rather than free-form judgement
for pipeline gating.
