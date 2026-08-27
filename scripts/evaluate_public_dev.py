from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd


REQUIRED = {
    "reconstructed.csv": ["workload_id", "timestamp", "slot", "x_mm", "y_mm", "z_mm", "xy_mm", "theta_deg"],
    "state_estimate.csv": ["workload_id", "timestamp", "slot", "x_state", "y_state", "quality_flag"],
    "forecast.csv": ["workload_id", "timestamp", "slot", "x_pred", "y_pred"],
    "metadata.json": [],
}

WEAK_TAIL_REFERENCE_MAE = 1.30
WEAK_TAIL_POINTS = 2.0
RAW_PERSISTENCE_MAE = 0.954167
HUMAN_STRONG_MAE = 0.569409
ELITE_MAE = HUMAN_STRONG_MAE * 0.50


def _finite_numeric(df: pd.DataFrame, columns: list[str]) -> bool:
    for col in columns:
        values = pd.to_numeric(df[col], errors="coerce")
        if values.isna().any() or not np.isfinite(values.to_numpy(dtype=float)).all():
            return False
    return True


def _check_frame(path: Path, cols: list[str]) -> list[str]:
    errors = []
    df = pd.read_csv(path)
    missing = [c for c in cols if c not in df.columns]
    if missing:
        return [f"{path.name}: missing columns {missing}"]
    if "timestamp" in df.columns and pd.to_datetime(df["timestamp"], errors="coerce").isna().any():
        errors.append(f"{path.name}: has unparseable timestamps")
    if "slot" in df.columns:
        slots = pd.to_numeric(df["slot"], errors="coerce")
        if slots.isna().any() or not slots.between(0, 47).all():
            errors.append(f"{path.name}: slot outside 0..47")
    numeric = [c for c in cols if c not in {"workload_id", "timestamp", "quality_flag"}]
    if numeric and not _finite_numeric(df, numeric):
        errors.append(f"{path.name}: has non-finite numeric values")
    return errors


def _mae_score(mae: float, good: float, bad: float) -> float:
    if not math.isfinite(mae) or bad <= good:
        return 0.0
    return float(np.clip((bad - mae) / (bad - good), 0.0, 1.0))


def _tent_score(value: float, low: float, ideal: float, high: float) -> float:
    if not math.isfinite(value) or value <= low or value >= high:
        return 0.0
    if value <= ideal:
        return float((value - low) / max(1e-12, ideal - low))
    return float((high - value) / max(1e-12, high - ideal))


def _relative_forecast_score(mae: float) -> float:
    if not math.isfinite(mae) or mae <= 0:
        return 0.0
    if mae >= WEAK_TAIL_REFERENCE_MAE:
        return WEAK_TAIL_POINTS * WEAK_TAIL_REFERENCE_MAE / mae
    if mae >= RAW_PERSISTENCE_MAE:
        return WEAK_TAIL_POINTS + (10.0 - WEAK_TAIL_POINTS) * (WEAK_TAIL_REFERENCE_MAE - mae) / (WEAK_TAIL_REFERENCE_MAE - RAW_PERSISTENCE_MAE)
    if mae >= HUMAN_STRONG_MAE:
        return 10.0 + 40.0 * (RAW_PERSISTENCE_MAE - mae) / (RAW_PERSISTENCE_MAE - HUMAN_STRONG_MAE)
    if mae >= ELITE_MAE:
        return 50.0 + 20.0 * (HUMAN_STRONG_MAE - mae) / (HUMAN_STRONG_MAE - ELITE_MAE)
    return 70.0


def _forecast_quality_band(point_score: float) -> str:
    if point_score < WEAK_TAIL_POINTS:
        return "very_weak"
    if point_score < 10.0:
        return "starter"
    if point_score < 30.0:
        return "improving"
    if point_score < 50.0:
        return "competitive"
    return "strong"


def _bias_bucket(abs_bias: float) -> str:
    if not math.isfinite(abs_bias):
        return "unknown"
    if abs_bias <= 0.05:
        return "low"
    if abs_bias <= 0.20:
        return "medium"
    return "high"


def _safe_corr(a: pd.Series, b: pd.Series) -> float:
    aa = pd.to_numeric(a, errors="coerce")
    bb = pd.to_numeric(b, errors="coerce")
    mask = aa.notna() & bb.notna()
    if mask.sum() < 4 or aa[mask].nunique() <= 1 or bb[mask].nunique() <= 1:
        return 0.0
    corr = float(np.corrcoef(aa[mask], bb[mask])[0, 1])
    return corr if math.isfinite(corr) else 0.0


def _forecast_score_frame(output_dir: Path, truth: pd.DataFrame) -> tuple[float, dict]:
    pred = pd.read_csv(output_dir / "forecast.csv")
    truth = truth.copy()
    pred["timestamp"] = pd.to_datetime(pred["timestamp"], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S")
    truth["timestamp"] = pd.to_datetime(truth["timestamp"], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S")
    merged = truth.merge(pred, on=["workload_id", "timestamp", "slot"], how="left")
    if merged[["x_pred", "y_pred"]].isna().any().any():
        return 0.0, {"forecast_error": "missing public dev target rows", "target_rows": int(len(merged))}

    x_err = (merged["x_pred"] - merged["x_true"]).abs()
    y_err = (merged["y_pred"] - merged["y_true"]).abs()
    mae = float((x_err.mean() + y_err.mean()) / 2.0)
    bias = float(((merged["x_pred"] - merged["x_true"]).mean() + (merged["y_pred"] - merged["y_true"]).mean()) / 2.0)
    point_score = _relative_forecast_score(mae)

    shape_scores = []
    for _, group in merged.groupby("workload_id"):
        corr_x = max(0.0, _safe_corr(group["x_pred"], group["x_true"]))
        corr_y = max(0.0, _safe_corr(group["y_pred"], group["y_true"]))
        diff_corr_x = max(0.0, _safe_corr(group["x_pred"].diff(), group["x_true"].diff()))
        diff_corr_y = max(0.0, _safe_corr(group["y_pred"].diff(), group["y_true"].diff()))
        peak_shift_x = abs(int(group.loc[group["x_pred"].abs().idxmax(), "slot"]) - int(group.loc[group["x_true"].abs().idxmax(), "slot"]))
        peak_shift_y = abs(int(group.loc[group["y_pred"].abs().idxmax(), "slot"]) - int(group.loc[group["y_true"].abs().idxmax(), "slot"]))
        peak_score = max(0.0, 1.0 - (peak_shift_x + peak_shift_y) / 48.0)
        shape_scores.append(0.35 * (corr_x + corr_y) / 2.0 + 0.35 * (diff_corr_x + diff_corr_y) / 2.0 + 0.30 * peak_score)

    shape_raw = float(np.mean(shape_scores)) if shape_scores else 0.0
    bias_score = _mae_score(abs(bias), good=0.05, bad=0.45)
    quality_gate = min(1.0, max(0.0, point_score / 50.0))
    shape_bias_score = 15.0 * quality_gate * (0.75 * shape_raw + 0.25 * bias_score)
    abs_bias = abs(bias)
    return point_score + shape_bias_score, {
        "public_forecast_mae_xy": mae,
        "forecast_point_score": point_score,
        "forecast_shape_bias_score": shape_bias_score,
        "forecast_quality_band": _forecast_quality_band(point_score),
        "abs_forecast_bias_xy": abs_bias,
        "forecast_bias_bucket": _bias_bucket(abs_bias),
        "public_forecast_shape_score": shape_raw,
        "target_rows": int(len(merged)),
    }


def _forecast_score(output_dir: Path, truth_path: Path) -> tuple[float, dict]:
    return _forecast_score_frame(output_dir, pd.read_csv(truth_path))


def _reconstruction_score(output_dir: Path, public_dir: Path) -> tuple[float, dict]:
    recon = pd.read_csv(output_dir / "reconstructed.csv")
    if recon.empty:
        return 0.0, {"reconstructed_rows": 0}
    duplicate_ratio = float(recon.duplicated(["workload_id", "timestamp", "slot"]).mean())
    recon_ts = pd.to_datetime(recon["timestamp"], errors="coerce")
    aligned = recon_ts.notna() & recon_ts.dt.minute.isin([0, 30]) & recon_ts.dt.second.eq(0)
    expected_slot = recon_ts.dt.hour * 2 + (recon_ts.dt.minute >= 30).astype(int)
    actual_slot = pd.to_numeric(recon["slot"], errors="coerce")
    slot_match = recon_ts.notna() & actual_slot.notna() & actual_slot.eq(expected_slot)

    observed_parts = []
    for path in sorted((public_dir / "dev_workloads" / "inputs").glob("*.csv")):
        obs = pd.read_csv(path)
        if not {"workload_id", "timestamp", "x_mm", "y_mm"}.issubset(obs.columns):
            continue
        obs["timestamp"] = pd.to_datetime(obs["timestamp"], errors="coerce").dt.round("30min").dt.strftime("%Y-%m-%d %H:%M:%S")
        obs["slot"] = pd.to_datetime(obs["timestamp"], errors="coerce").dt.hour * 2 + (pd.to_datetime(obs["timestamp"], errors="coerce").dt.minute >= 30).astype(int)
        observed_parts.append(obs.groupby(["workload_id", "timestamp", "slot"], as_index=False)[["x_mm", "y_mm"]].median())

    residual_mae = float("inf")
    if observed_parts:
        observed = pd.concat(observed_parts, ignore_index=True)
        cmp = recon.copy()
        cmp["timestamp"] = pd.to_datetime(cmp["timestamp"], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S")
        merged = observed.merge(cmp, on=["workload_id", "timestamp", "slot"], suffixes=("_obs", "_recon"))
        if len(merged):
            residual = ((merged["x_mm_obs"] - merged["x_mm_recon"]).abs() + (merged["y_mm_obs"] - merged["y_mm_recon"]).abs()) / 2.0
            residual_mae = float(residual[residual <= residual.quantile(0.90)].mean())

    score = (
        1.2 * float(aligned.mean())
        + 1.3 * float(slot_match.mean())
        + 1.0 * max(0.0, 1.0 - 10.0 * duplicate_ratio)
        + 1.6 * _mae_score(residual_mae, good=0.05, bad=0.50)
        + 1.9 * min(1.0, len(recon) / max(1, 48 * recon["workload_id"].nunique()))
    )
    return min(7.0, score), {
        "reconstructed_rows": int(len(recon)),
        "duplicate_ratio": duplicate_ratio,
        "reconstruction_observed_residual_mae": residual_mae,
    }


def _state_score(output_dir: Path) -> tuple[float, dict]:
    state = pd.read_csv(output_dir / "state_estimate.csv")
    score = 0.0
    diagnostics = {}
    for axis in ["x_state", "y_state"]:
        values = pd.to_numeric(state[axis], errors="coerce")
        unique_ratio = float(values.nunique(dropna=True) / max(1, len(values)))
        variability_score = min(1.0, max(0.0, unique_ratio / 0.20))
        diff_std = values.diff().abs().replace([np.inf, -np.inf], np.nan).dropna().std()
        raw_std = values.replace([np.inf, -np.inf], np.nan).dropna().std()
        ratio = float(diff_std / raw_std) if raw_std and math.isfinite(raw_std) else 1.0
        smoothness_score = _tent_score(ratio, low=0.03, ideal=0.30, high=0.95)
        score += 0.8 * variability_score + 1.2 * smoothness_score
        diagnostics[f"{axis}_diff_ratio"] = ratio
        diagnostics[f"{axis}_unique_ratio"] = unique_ratio
    return min(4.0, score), diagnostics


def _coverage_score(output_dir: Path) -> tuple[float, dict]:
    forecast = pd.read_csv(output_dir / "forecast.csv")
    counts = forecast.groupby("workload_id").size()
    if counts.empty:
        return 0.0, {"workload_count": 0}
    coverage = min(1.0, float((counts >= 48).mean()))
    finite = 1.0 if _finite_numeric(forecast, ["x_pred", "y_pred"]) else 0.0
    return coverage + finite, {"workload_count": int(len(counts)), "min_forecast_rows_per_workload": int(counts.min())}


def _format_errors(output_dir: Path) -> list[str]:
    errors = []
    for filename, cols in REQUIRED.items():
        path = output_dir / filename
        if not path.exists():
            errors.append(f"missing {filename}")
            continue
        if cols:
            errors.extend(_check_frame(path, cols))
    return errors


def evaluate(output_dir: Path, public_dir: Path, truth_path: Path) -> dict:
    errors = _format_errors(output_dir)
    if errors:
        return {
            "ok": False,
            "score": 0.0,
            "subscores": {},
            "diagnostics": {"errors": errors},
            "details": [{"name": "output_contract", "status": "FAILED", "message": "; ".join(errors), "score": 0.0, "weight": 100.0}],
        }

    reconstruction, reconstruction_diag = _reconstruction_score(output_dir, public_dir)
    state, state_diag = _state_score(output_dir)
    forecast, forecast_diag = _forecast_score(output_dir, truth_path)
    coverage, coverage_diag = _coverage_score(output_dir)
    stability = 2.0
    subscores = {
        "reconstruction": round(float(reconstruction), 4),
        "state_estimate": round(float(state), 4),
        "forecast": round(float(forecast), 4),
        "coverage": round(float(coverage), 4),
        "stability": round(float(stability), 4),
    }
    total = reconstruction + state + forecast + coverage + stability
    return {
        "ok": True,
        "score": round(float(total), 4),
        "subscores": subscores,
        "diagnostics": {**reconstruction_diag, **state_diag, **forecast_diag, **coverage_diag},
        "details": [
            {"name": "reconstruction", "status": "PASSED" if reconstruction > 0 else "FAILED", "message": f"Public dev reconstruction score {reconstruction:.4f}/7.0.", "score": round(float(reconstruction), 4), "weight": 7.0},
            {"name": "state_estimate", "status": "PASSED" if state > 0 else "FAILED", "message": f"Public dev state score {state:.4f}/4.0.", "score": round(float(state), 4), "weight": 4.0},
            {"name": "forecast", "status": "PASSED" if forecast > 0 else "FAILED", "message": f"Public dev forecast score {forecast:.4f}/85.0; shape/bias credit is softly scaled by point-accuracy quality.", "score": round(float(forecast), 4), "weight": 85.0},
            {"name": "coverage", "status": "PASSED" if coverage > 0 else "FAILED", "message": f"Public dev coverage score {coverage:.4f}/2.0.", "score": round(float(coverage), 4), "weight": 2.0},
            {"name": "stability", "status": "PASSED", "message": "Public dev stability proxy score 2.0000/2.0.", "score": 2.0, "weight": 2.0},
        ],
    }


def _quality_from_score(forecast_score: float) -> str:
    if forecast_score < WEAK_TAIL_POINTS:
        return "very_weak"
    if forecast_score < 10.0:
        return "starter"
    if forecast_score < 30.0:
        return "improving"
    if forecast_score < 50.0:
        return "competitive"
    return "strong"


def _robust_forecast_aggregate(scenario_scores: list[float]) -> tuple[float, dict]:
    if not scenario_scores:
        return 0.0, {"scenario_mean": 0.0, "scenario_q25": 0.0, "scenario_worst": 0.0}
    arr = np.asarray(scenario_scores, dtype=float)
    mean = float(arr.mean())
    q25 = float(np.quantile(arr, 0.25))
    worst = float(arr.min())
    score = 0.60 * mean + 0.25 * q25 + 0.15 * worst
    return float(score), {"scenario_mean": mean, "scenario_q25": q25, "scenario_worst": worst}


def evaluate_suite(outputs_dir: Path, suite_dir: Path, truth_path: Path | None = None) -> dict:
    truth_path = truth_path or (suite_dir / "truth" / "forecast_truth.csv")
    truth = pd.read_csv(truth_path)
    manifest_path = suite_dir / "manifest.csv"
    manifest = pd.read_csv(manifest_path) if manifest_path.exists() else truth[["case_id", "scenario", "target_date"]].drop_duplicates()

    case_rows = []
    errors = []
    for _, meta in manifest.sort_values("case_id").iterrows():
        case_id = str(meta["case_id"])
        scenario = str(meta["scenario"])
        target_date = str(meta["target_date"])
        case_output = outputs_dir / case_id
        case_input = suite_dir / "cases" / case_id
        case_errors = _format_errors(case_output)
        if case_errors:
            errors.append({"case_id": case_id, "errors": case_errors})
            case_rows.append(
                {
                    "case_id": case_id,
                    "scenario": scenario,
                    "target_date": target_date,
                    "score": 0.0,
                    "forecast": 0.0,
                    "public_forecast_mae_xy": None,
                    "forecast_quality_band": "failed",
                }
            )
            continue

        case_truth = truth[truth["case_id"].astype(str).eq(case_id)].copy()
        reconstruction, reconstruction_diag = _reconstruction_score(case_output, case_input)
        state, state_diag = _state_score(case_output)
        forecast, forecast_diag = _forecast_score_frame(case_output, case_truth)
        coverage, coverage_diag = _coverage_score(case_output)
        stability = 2.0
        total = reconstruction + state + forecast + coverage + stability
        case_rows.append(
            {
                "case_id": case_id,
                "scenario": scenario,
                "target_date": target_date,
                "score": round(float(total), 4),
                "reconstruction": round(float(reconstruction), 4),
                "state_estimate": round(float(state), 4),
                "forecast": round(float(forecast), 4),
                "coverage": round(float(coverage), 4),
                "stability": round(float(stability), 4),
                "public_forecast_mae_xy": forecast_diag.get("public_forecast_mae_xy"),
                "forecast_point_score": forecast_diag.get("forecast_point_score"),
                "forecast_shape_bias_score": forecast_diag.get("forecast_shape_bias_score"),
                "forecast_quality_band": forecast_diag.get("forecast_quality_band", _quality_from_score(forecast)),
                "target_rows": forecast_diag.get("target_rows"),
                "diagnostics": {**reconstruction_diag, **state_diag, **forecast_diag, **coverage_diag},
            }
        )

    case_df = pd.DataFrame(case_rows)
    if case_df.empty:
        return {
            "ok": False,
            "score": 0.0,
            "subscores": {},
            "diagnostics": {"errors": [{"suite": "no public dev suite cases evaluated"}]},
            "details": [{"name": "public_dev_suite", "status": "FAILED", "message": "No public dev suite cases evaluated.", "score": 0.0, "weight": 100.0}],
        }

    per_scenario = {}
    scenario_forecasts = []
    for scenario, group in case_df.groupby("scenario"):
        forecast_mean = float(group["forecast"].mean())
        scenario_forecasts.append(forecast_mean)
        per_scenario[str(scenario)] = {
            "case_count": int(len(group)),
            "score_mean": round(float(group["score"].mean()), 4),
            "forecast_mean": round(forecast_mean, 4),
            "forecast_min": round(float(group["forecast"].min()), 4),
            "public_forecast_mae_xy_mean": None if group["public_forecast_mae_xy"].isna().all() else round(float(group["public_forecast_mae_xy"].dropna().mean()), 6),
            "quality_bands": sorted(str(x) for x in group["forecast_quality_band"].dropna().unique()),
        }

    forecast, forecast_agg = _robust_forecast_aggregate(scenario_forecasts)
    reconstruction = float(case_df["reconstruction"].mean()) if "reconstruction" in case_df else 0.0
    state = float(case_df["state_estimate"].mean()) if "state_estimate" in case_df else 0.0
    coverage = float(case_df["coverage"].mean()) if "coverage" in case_df else 0.0
    stability = float(case_df["stability"].mean()) if "stability" in case_df else 0.0
    total = reconstruction + state + forecast + coverage + stability
    gap = float(max(scenario_forecasts) - min(scenario_forecasts)) if scenario_forecasts else 0.0
    subscores = {
        "reconstruction": round(float(reconstruction), 4),
        "state_estimate": round(float(state), 4),
        "forecast": round(float(forecast), 4),
        "coverage": round(float(coverage), 4),
        "stability": round(float(stability), 4),
    }
    return {
        "ok": not errors,
        "score": round(float(total), 4),
        "subscores": subscores,
        "diagnostics": {
            "suite_case_count": int(len(case_df)),
            "scenario_count": int(len(per_scenario)),
            "forecast_robust_aggregation": {k: round(float(v), 4) for k, v in forecast_agg.items()},
            "public_generalization_gap": round(gap, 4),
            "per_scenario": per_scenario,
            "per_case_summary": [
                {
                    key: row.get(key)
                    for key in [
                        "case_id",
                        "scenario",
                        "target_date",
                        "score",
                        "forecast",
                        "public_forecast_mae_xy",
                        "forecast_quality_band",
                    ]
                }
                for row in case_df.to_dict(orient="records")
            ],
            "errors": errors,
        },
        "details": [
            {"name": "reconstruction", "status": "PASSED" if reconstruction > 0 else "FAILED", "message": f"Public dev suite mean reconstruction score {reconstruction:.4f}/7.0.", "score": round(float(reconstruction), 4), "weight": 7.0},
            {"name": "state_estimate", "status": "PASSED" if state > 0 else "FAILED", "message": f"Public dev suite mean state score {state:.4f}/4.0.", "score": round(float(state), 4), "weight": 4.0},
            {"name": "forecast", "status": "PASSED" if forecast > 0 else "FAILED", "message": "Public dev suite forecast uses robust scenario aggregation: 0.60*mean + 0.25*q25 + 0.15*worst.", "score": round(float(forecast), 4), "weight": 85.0},
            {"name": "coverage", "status": "PASSED" if coverage > 0 else "FAILED", "message": f"Public dev suite mean coverage score {coverage:.4f}/2.0.", "score": round(float(coverage), 4), "weight": 2.0},
            {"name": "stability", "status": "PASSED" if stability > 0 else "FAILED", "message": f"Public dev suite stability proxy score {stability:.4f}/2.0.", "score": round(float(stability), 4), "weight": 2.0},
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output_dir", default="outputs")
    parser.add_argument("--outputs_dir", default=None)
    parser.add_argument("--public_dir", default="data/public")
    parser.add_argument("--suite_dir", default=None)
    parser.add_argument("--truth", default=None)
    args = parser.parse_args()

    if args.suite_dir or args.outputs_dir:
        suite_dir = Path(args.suite_dir or "data/public/dev_suite")
        outputs_dir = Path(args.outputs_dir or "outputs_public_dev")
        result = evaluate_suite(outputs_dir, suite_dir, Path(args.truth) if args.truth else None)
    else:
        truth_path = Path(args.truth or "data/public/dev_workloads/truth/forecast_truth.csv")
        result = evaluate(Path(args.output_dir), Path(args.public_dir), truth_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
