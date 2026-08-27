from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from utils import VALUE_COLUMNS, slot_to_time


@dataclass
class RebuildResult:
    reconstructed: pd.DataFrame
    state: pd.DataFrame
    diagnostics: dict


def add_slot_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"], errors="coerce")
    out["aligned_timestamp"] = out["timestamp"].dt.round("30min")
    out["date"] = out["aligned_timestamp"].dt.strftime("%Y-%m-%d")
    out["slot"] = out["aligned_timestamp"].dt.hour * 2 + (out["aligned_timestamp"].dt.minute >= 30).astype(int)
    out = out[(out["slot"] >= 0) & (out["slot"] <= 47)].copy()
    return out


def _complete_grid(workload_id: str, dates: list[str]) -> pd.DataFrame:
    rows = []
    for date in dates:
        base = pd.Timestamp(date)
        for slot in range(48):
            rows.append(
                {
                    "workload_id": workload_id,
                    "date": date,
                    "slot": slot,
                    "timestamp": base + pd.Timedelta(minutes=30 * slot),
                    "time_of_day": slot_to_time(slot),
                }
            )
    return pd.DataFrame(rows)


def slot_profile(history: pd.DataFrame) -> pd.DataFrame:
    hist = add_slot_columns(history)
    return hist.groupby("slot", as_index=False)[VALUE_COLUMNS].median()


def hampel_like(values: pd.Series, window: int = 5, n_sigmas: float = 3.0) -> pd.Series:
    x = pd.to_numeric(values, errors="coerce").astype(float)
    med = x.rolling(window, center=True, min_periods=1).median()
    abs_dev = (x - med).abs()
    mad = abs_dev.rolling(window, center=True, min_periods=1).median()
    threshold = 1.4826 * mad * n_sigmas
    cleaned = x.mask(abs_dev > threshold, med)
    return cleaned


def rebuild_workload(observed: pd.DataFrame, history: pd.DataFrame) -> RebuildResult:
    obs = add_slot_columns(observed)
    workload_id = str(obs["workload_id"].iloc[0]) if not obs.empty else "unknown"
    duplicate_rows = int(obs.duplicated(["date", "slot"]).sum())
    dates = sorted(obs["date"].dropna().unique().tolist())
    if not dates:
        raise ValueError("workload has no parseable timestamps")

    aggregated = obs.groupby(["workload_id", "date", "slot"], as_index=False)[VALUE_COLUMNS].median()
    grid = _complete_grid(workload_id, dates)
    rebuilt = grid.merge(aggregated, on=["workload_id", "date", "slot"], how="left")

    profile = slot_profile(history).rename(columns={c: f"{c}_profile" for c in VALUE_COLUMNS})
    rebuilt = rebuilt.merge(profile, on="slot", how="left")
    missing_before = int(rebuilt[VALUE_COLUMNS].isna().any(axis=1).sum())

    for col in VALUE_COLUMNS:
        rebuilt[col] = rebuilt.groupby("date")[col].transform(lambda s: s.interpolate(limit_direction="both"))
        rebuilt[col] = rebuilt[col].fillna(rebuilt[f"{col}_profile"])
        rebuilt[col] = rebuilt[col].fillna(rebuilt[col].median())

    outlier_count = 0
    state = rebuilt[["workload_id", "timestamp", "slot"]].copy()
    for col in VALUE_COLUMNS:
        cleaned = rebuilt.groupby("date", group_keys=False)[col].apply(hampel_like)
        outlier_count += int((pd.to_numeric(rebuilt[col]) - cleaned).abs().gt(1e-9).sum())
        state[col] = cleaned.groupby(rebuilt["date"]).transform(lambda s: s.ewm(alpha=0.35, adjust=False).mean())

    reconstructed = rebuilt[["workload_id", "timestamp", "slot", *VALUE_COLUMNS]].copy()
    for col in VALUE_COLUMNS:
        reconstructed[col] = pd.to_numeric(reconstructed[col], errors="coerce").astype(float)
        state[col] = pd.to_numeric(state[col], errors="coerce").astype(float)

    diagnostics = {
        "workload_id": workload_id,
        "date_count": int(len(dates)),
        "rows_observed": int(len(obs)),
        "duplicate_date_slot_rows": duplicate_rows,
        "missing_grid_rows_before_fill": missing_before,
        "outlier_replacements": outlier_count,
    }
    return RebuildResult(reconstructed=reconstructed, state=state, diagnostics=diagnostics)


def forecast_from_history(workload_id: str, target_date: str, history: pd.DataFrame, state: pd.DataFrame, k: int = 7) -> pd.DataFrame:
    hist = add_slot_columns(history)
    hist = hist.sort_values("aligned_timestamp")
    recent_dates = sorted(hist["date"].unique().tolist())[-max(1, k):]
    recent = hist[hist["date"].isin(recent_dates)].groupby("slot", as_index=False)[VALUE_COLUMNS].median()
    state_last = state.sort_values("timestamp").drop_duplicates("slot", keep="last")
    state_last = state_last.rename(columns={"x_mm": "x_state_last", "y_mm": "y_state_last"})

    base = pd.Timestamp(target_date)
    rows = []
    for slot in range(48):
        rows.append({"workload_id": workload_id, "slot": slot, "timestamp": base + pd.Timedelta(minutes=30 * slot)})
    pred = pd.DataFrame(rows).merge(recent[["slot", "x_mm", "y_mm"]], on="slot", how="left")
    pred = pred.merge(state_last[["slot", "x_state_last", "y_state_last"]], on="slot", how="left")
    pred["x_pred"] = pred["x_mm"].fillna(pred["x_state_last"]).fillna(0.0)
    pred["y_pred"] = pred["y_mm"].fillna(pred["y_state_last"]).fillna(0.0)
    return pred[["workload_id", "timestamp", "slot", "x_pred", "y_pred"]]
