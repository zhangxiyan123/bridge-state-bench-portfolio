from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from bridge_pipeline import forecast_from_history, rebuild_workload
from utils import ensure_dir, list_workload_files, load_public_history, read_bridge_csv, write_json


def _target_date_for_workload(workload: pd.DataFrame) -> str:
    if "target_date" in workload.columns:
        vals = workload["target_date"].dropna().astype(str).unique()
        if len(vals):
            return vals[0]
    last_ts = pd.to_datetime(workload["timestamp"]).max()
    return (last_ts.normalize() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")


def _validate_outputs(reconstructed: pd.DataFrame, state: pd.DataFrame, forecast: pd.DataFrame) -> None:
    checks = [
        (reconstructed, ["x_mm", "y_mm", "z_mm", "xy_mm", "theta_deg"]),
        (state, ["x_state", "y_state"]),
        (forecast, ["x_pred", "y_pred"]),
    ]
    for frame, cols in checks:
        for col in cols:
            vals = pd.to_numeric(frame[col], errors="coerce")
            if vals.isna().any() or not np.isfinite(vals.to_numpy(dtype=float)).all():
                raise ValueError(f"non-finite values in {col}")
        ts = pd.to_datetime(frame["timestamp"], errors="coerce")
        if ts.isna().any():
            raise ValueError("unparseable timestamp in output")
        if not frame["slot"].between(0, 47).all():
            raise ValueError("slot must be in 0..47")


def solve_all(input_dir: str | Path, output_dir: str | Path, strategy: str = "robust") -> dict:
    """Run the starter bridge GNSS reconstruction, state estimation, and forecast pipeline."""
    input_dir = Path(input_dir)
    output_dir = ensure_dir(output_dir)
    history = load_public_history(input_dir)
    workload_files = list_workload_files(input_dir)
    if not workload_files:
        raise FileNotFoundError(f"No workload CSV files found under {input_dir}")

    reconstructed_parts = []
    state_parts = []
    forecast_parts = []
    diagnostics = []

    for path in workload_files:
        observed = read_bridge_csv(path, workload_id=path.stem)
        target_date = _target_date_for_workload(pd.read_csv(path, encoding="utf-8-sig", engine="python", index_col=False))
        result = rebuild_workload(observed, history)

        state = result.state.rename(columns={"x_mm": "x_state", "y_mm": "y_state"})
        state["quality_flag"] = "estimated"
        state = state[["workload_id", "timestamp", "slot", "x_state", "y_state", "quality_flag"]]

        if strategy == "persistence":
            k = 1
        elif strategy == "recent_slot_mean":
            k = 7
        else:
            k = 7
        forecast = forecast_from_history(str(observed["workload_id"].iloc[0]), target_date, history, result.state, k=k)
        reconstructed_parts.append(result.reconstructed)
        state_parts.append(state)
        forecast_parts.append(forecast)
        diagnostics.append({**result.diagnostics, "target_date": target_date})

    reconstructed_all = pd.concat(reconstructed_parts, ignore_index=True)
    state_all = pd.concat(state_parts, ignore_index=True)
    forecast_all = pd.concat(forecast_parts, ignore_index=True)
    _validate_outputs(reconstructed_all, state_all, forecast_all)

    reconstructed_all.to_csv(output_dir / "reconstructed.csv", index=False)
    state_all.to_csv(output_dir / "state_estimate.csv", index=False)
    forecast_all.to_csv(output_dir / "forecast.csv", index=False)
    metadata = {
        "pipeline": f"starter_{strategy}",
        "workload_count": len(workload_files),
        "deterministic": True,
        "network_required": False,
        "diagnostics": diagnostics,
    }
    write_json(output_dir / "metadata.json", metadata)
    return metadata


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--input_dir", required=True)
    parser.add_argument("--output_dir", required=True)
    parser.add_argument("--strategy", default="robust", choices=["persistence", "recent_slot_mean", "robust"])
    args = parser.parse_args()
    print(json.dumps(solve_all(args.input_dir, args.output_dir, strategy=args.strategy), ensure_ascii=False, indent=2))
