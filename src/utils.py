from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


CANONICAL_COLUMNS = [
    "workload_id",
    "timestamp",
    "x_mm",
    "y_mm",
    "z_mm",
    "xy_mm",
    "theta_deg",
]

VALUE_COLUMNS = ["x_mm", "y_mm", "z_mm", "xy_mm", "theta_deg"]

RAW_COLUMN_ALIASES = {
    "timestamp": ["timestamp", "time", "datetime", "date_time", "时间"],
    "x_mm": ["x_mm", "x", "△x(E)(mm)", "dx", "east"],
    "y_mm": ["y_mm", "y", "△y(N)(mm)", "dy", "north"],
    "z_mm": ["z_mm", "z", "△z(U)(mm)", "dz", "up"],
    "xy_mm": ["xy_mm", "xy", "△xy(mm)", "XY"],
    "theta_deg": ["theta_deg", "theta", "△θ(°)", "θ"],
}


def ensure_dir(path: str | Path) -> Path:
    out = Path(path)
    out.mkdir(parents=True, exist_ok=True)
    return out


def slot_to_time(slot: int) -> str:
    minutes = int(slot) * 30
    return f"{minutes // 60:02d}:{minutes % 60:02d}:00"


def finite_frame(df: pd.DataFrame, columns: Iterable[str]) -> bool:
    for col in columns:
        vals = pd.to_numeric(df[col], errors="coerce")
        if vals.isna().any() or not np.isfinite(vals.to_numpy(dtype=float)).all():
            return False
    return True


def write_json(path: str | Path, payload: dict) -> None:
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def find_column(df: pd.DataFrame, canonical: str) -> str | None:
    aliases = RAW_COLUMN_ALIASES[canonical]
    for alias in aliases:
        if alias in df.columns:
            return alias
    lower_map = {str(c).lower(): c for c in df.columns}
    for alias in aliases:
        found = lower_map.get(str(alias).lower())
        if found is not None:
            return found
    return None


def read_bridge_csv(path: str | Path, workload_id: str | None = None) -> pd.DataFrame:
    """Read canonical or raw bridge GNSS CSVs, including exports with a trailing empty field."""
    path = Path(path)
    df = pd.read_csv(path, encoding="utf-8-sig", engine="python", index_col=False)
    df = df.loc[:, ~pd.Index(df.columns).astype(str).str.match(r"^Unnamed")]

    rename = {}
    for canonical in RAW_COLUMN_ALIASES:
        found = find_column(df, canonical)
        if found is not None:
            rename[found] = canonical
    df = df.rename(columns=rename)

    missing = [c for c in ["timestamp", *VALUE_COLUMNS] if c not in df.columns]
    if missing:
        raise ValueError(f"{path} is missing required bridge columns: {missing}")

    keep = ["timestamp", *VALUE_COLUMNS]
    if "workload_id" in df.columns:
        keep = ["workload_id", *keep]
    out = df[keep].copy()
    if "workload_id" not in out.columns:
        out.insert(0, "workload_id", workload_id or path.stem)

    out["timestamp"] = pd.to_datetime(out["timestamp"], errors="coerce")
    out = out.dropna(subset=["timestamp"])
    for col in VALUE_COLUMNS:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out = out.dropna(subset=VALUE_COLUMNS).sort_values(["workload_id", "timestamp"])
    return out[CANONICAL_COLUMNS].reset_index(drop=True)


def load_public_history(input_dir: str | Path) -> pd.DataFrame:
    root = Path(input_dir)
    candidates = [
        root / "history_train_cleanish.csv",
        root / "history_train_dirty.csv",
    ]
    frames = [read_bridge_csv(p, workload_id="history") for p in candidates if p.exists()]
    if not frames:
        raise FileNotFoundError(f"No public history CSV found under {root}")
    return pd.concat(frames, ignore_index=True)


def list_workload_files(input_dir: str | Path) -> list[Path]:
    root = Path(input_dir)
    candidates = root / "dev_workloads" / "inputs"
    if candidates.exists():
        return sorted(candidates.glob("*.csv"))
    return sorted(root.glob("*.csv"))
