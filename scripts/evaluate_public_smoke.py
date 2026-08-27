from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


REQUIRED = {
    "reconstructed.csv": ["workload_id", "timestamp", "slot", "x_mm", "y_mm", "z_mm", "xy_mm", "theta_deg"],
    "state_estimate.csv": ["workload_id", "timestamp", "slot", "x_state", "y_state", "quality_flag"],
    "forecast.csv": ["workload_id", "timestamp", "slot", "x_pred", "y_pred"],
    "metadata.json": [],
}


def _check_frame(path: Path, cols: list[str]) -> list[str]:
    errors = []
    df = pd.read_csv(path)
    missing = [c for c in cols if c not in df.columns]
    if missing:
        return [f"{path.name}: missing columns {missing}"]
    if "timestamp" in df.columns and pd.to_datetime(df["timestamp"], errors="coerce").isna().any():
        errors.append(f"{path.name}: has unparseable timestamps")
    if "slot" in df.columns and not df["slot"].between(0, 47).all():
        errors.append(f"{path.name}: slot outside 0..47")
    numeric = [c for c in cols if c not in {"workload_id", "timestamp", "quality_flag"}]
    for col in numeric:
        vals = pd.to_numeric(df[col], errors="coerce")
        if vals.isna().any() or not np.isfinite(vals.to_numpy(dtype=float)).all():
            errors.append(f"{path.name}: non-finite values in {col}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output_dir", default="outputs")
    parser.add_argument("--sample_truth", default="data/public/dev_workloads/sample_truth/sample_truth.csv")
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    errors = []
    for filename, cols in REQUIRED.items():
        path = output_dir / filename
        if not path.exists():
            errors.append(f"missing {filename}")
            continue
        if cols:
            errors.extend(_check_frame(path, cols))

    sample_metrics = {}
    truth_path = Path(args.sample_truth)
    forecast_path = output_dir / "forecast.csv"
    if truth_path.exists() and forecast_path.exists():
        truth = pd.read_csv(truth_path)
        pred = pd.read_csv(forecast_path)
        merged = truth.merge(pred, on=["workload_id", "timestamp", "slot"], how="inner")
        if not merged.empty:
            for axis in ["x", "y"]:
                err = merged[f"{axis}_pred"] - merged[f"{axis}_true"]
                sample_metrics[f"{axis}_mae"] = float(err.abs().mean())
                sample_metrics[f"{axis}_rmse"] = float(np.sqrt((err**2).mean()))

    result = {"ok": not errors, "errors": errors, "sample_metrics": sample_metrics}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
