from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from utils import read_bridge_csv


def add_slots(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"])
    out["date"] = out["timestamp"].dt.strftime("%Y-%m-%d")
    out["slot"] = out["timestamp"].dt.hour * 2 + (out["timestamp"].dt.minute >= 30).astype(int)
    return out


def dirty_slice(df: pd.DataFrame, workload_id: str, start: str, end: str, target_date: str) -> pd.DataFrame:
    work = df[(df["timestamp"] >= start) & (df["timestamp"] <= end)].copy()
    work["workload_id"] = workload_id
    work["target_date"] = target_date
    work = work.reset_index(drop=True)
    if len(work) > 20:
        work = work.drop(index=work.index[[5, 6, 35]], errors="ignore")
        dup = work.iloc[[12, 48]].copy()
        dup["timestamp"] = dup["timestamp"] + pd.to_timedelta([70, -65], unit="s")
        work = pd.concat([work, dup], ignore_index=True)
        spike_idx = min(30, len(work) - 1)
        work.loc[spike_idx, "x_mm"] = float(work.loc[spike_idx, "x_mm"]) + 8.0
        work.loc[spike_idx, "y_mm"] = float(work.loc[spike_idx, "y_mm"]) - 6.0
    return work.sort_values("timestamp")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw_csv", required=True)
    parser.add_argument("--out_dir", default=str(ROOT / "data" / "public"))
    args = parser.parse_args()

    out = Path(args.out_dir)
    inputs = out / "dev_workloads" / "inputs"
    truth_dir = out / "dev_workloads" / "sample_truth"
    inputs.mkdir(parents=True, exist_ok=True)
    truth_dir.mkdir(parents=True, exist_ok=True)

    raw = read_bridge_csv(args.raw_csv, workload_id="history")
    cleanish = raw[(raw["timestamp"] >= "2025-09-17") & (raw["timestamp"] < "2026-02-15")].copy()
    dirty = dirty_slice(raw, "history_dirty", "2026-02-15", "2026-02-28 23:59:59", "2026-03-01")
    cleanish.to_csv(out / "history_train_cleanish.csv", index=False)
    dirty.to_csv(out / "history_train_dirty.csv", index=False)

    w1 = dirty_slice(raw, "dev_w01", "2026-03-01", "2026-03-07 23:59:59", "2026-03-08")
    w2 = dirty_slice(raw, "dev_w02", "2026-03-08", "2026-03-14 23:59:59", "2026-03-15")
    w1.to_csv(inputs / "dev_w01.csv", index=False)
    w2.to_csv(inputs / "dev_w02.csv", index=False)

    truth = add_slots(raw)
    rows = []
    for workload_id, target_date in [("dev_w01", "2026-03-08"), ("dev_w02", "2026-03-15")]:
        sub = truth[truth["date"].eq(target_date)].sort_values("slot").head(8)
        for _, row in sub.iterrows():
            rows.append(
                {
                    "workload_id": workload_id,
                    "timestamp": pd.Timestamp(row["timestamp"]).round("30min"),
                    "slot": int(row["slot"]),
                    "x_true": float(row["x_mm"]),
                    "y_true": float(row["y_mm"]),
                }
            )
    pd.DataFrame(rows).to_csv(truth_dir / "sample_truth.csv", index=False)


if __name__ == "__main__":
    main()
