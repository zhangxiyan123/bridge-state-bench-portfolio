# Data Schema

## Public History And Workload Inputs

Canonical input columns:

| Column | Meaning |
|---|---|
| `workload_id` | Workload identifier. Historical files may use a shared id. |
| `timestamp` | Observation timestamp, parseable by pandas. |
| `x_mm` | East-west displacement in millimeters. |
| `y_mm` | North-south displacement in millimeters. |
| `z_mm` | Up-down displacement in millimeters. |
| `xy_mm` | Horizontal displacement magnitude in millimeters. |
| `theta_deg` | Horizontal displacement angle in degrees. |

Workload input files may also include an optional `target_date` column. When present, it tells the starter pipeline which next-day date to forecast for that workload. Private evaluation may provide target information through its own input wrapper.

Some raw exports may contain Chinese column names or trailing empty CSV fields. Robust solutions should handle common variants such as `时间`, `△x(E)(mm)`, `△y(N)(mm)`, `△z(U)(mm)`, `△xy(mm)`, and `△θ(°)`.

The theoretical sampling interval is 30 minutes, so a complete day contains 48 slots.

## Output Files

### `reconstructed.csv`

Required columns:

```text
workload_id,timestamp,slot,x_mm,y_mm,z_mm,xy_mm,theta_deg
```

### `state_estimate.csv`

Required columns:

```text
workload_id,timestamp,slot,x_state,y_state,quality_flag
```

### `forecast.csv`

Required columns:

```text
workload_id,timestamp,slot,x_pred,y_pred
```

### `metadata.json`

Should contain enough high-level diagnostic information to understand the run, such as workload count, pipeline name, and basic reconstruction diagnostics.

## Output Rules

- Timestamps must be parseable.
- `slot` must be an integer in `0..47`.
- Numeric values must be finite.
- Output must be deterministic.
