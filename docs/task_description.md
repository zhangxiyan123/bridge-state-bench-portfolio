# Task Description

BridgeState-Bench focuses on real bridge GNSS monitoring time series. The data comes from a bridge displacement monitoring workflow where timestamps, missing samples, duplicate records, local spikes, and noisy observations must be handled before forecasting is meaningful.

The public task is to implement a deterministic pipeline that accepts a public input directory and produces reconstruction, state-estimation, and forecast files. The private evaluation side will run the same interface on held-out workloads.

## Required Work

Your pipeline should:

1. read bridge GNSS CSV files robustly;
2. align irregular timestamps to a half-hour grid;
3. aggregate duplicate observations;
4. fill missing slots without creating invalid values;
5. suppress local spikes while preserving daily structure;
6. estimate displacement state from noisy observations;
7. forecast short-term x/y displacement for requested workloads.

The benchmark is about engineering-monitoring data modeling. It is not a bridge design, construction, or finite-element simulation task.

## Public Interface

Keep this function available in `src/solution.py`:

```python
solve_all(input_dir, output_dir)
```

It reads the public input directory and writes:

- `reconstructed.csv`
- `state_estimate.csv`
- `forecast.csv`
- `metadata.json`

The public smoke script checks output format and basic sanity only. Private evaluation will use held-out workloads and a separate scorer.

## Constraints

- CPU-only.
- No network access.
- Deterministic repeated runs.
- No reads from private, hidden, scorer, or test paths.
- No hard-coded hidden answers or private dates.
