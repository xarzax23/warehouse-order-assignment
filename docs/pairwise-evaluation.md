# Pairwise ranking evaluation

Goal: measure objectively whether the assignment algorithm improves the *order* in which the
warehouse delivers material to production machines.

* **Unit:** machine-day.
* **Planned order:** integer position (1, 2, 3 …) per machine and day (not a clock time).
* **Real order:** timestamp at which the warehouse marked the material as ready.

For each pair (A, B) with `position(A) < position(B)`: correct if A was delivered first.
Ties in position and deliveries closer than 30 min are excluded.

```
score(machine-day) = correct_pairs / evaluable_pairs          # normalised Kendall tau
score(day)         = pair-weighted mean over machines
```

Worked example:

| OF | machine | planned position | delivered |
|----|---------|------------------|-----------|
| 1 | M01 | 1 | 07:45 |
| 2 | M01 | 2 | 09:30 |
| 3 | M01 | 3 | 13:00 |
| 4 | M02 | 1 | 09:10 |
| 5 | M02 | 2 | 08:30 |

M01 → 3/3 correct, M02 → 0/1 → day score = 3/4 = 0.75.

Why it is robust: one late delivery does not contaminate the whole metric; it compares *relative* order,
so periods with different volume or machine count remain comparable.

Historical comparison splits days into *before algorithm*, *algorithm active* and *algorithm inactive*,
and uses a Mann-Whitney U test and Cohen's d. Implementation: `src/warehouse_assignment/evaluation.py`.
