"""Run and compare the public development-suite baselines.

This script intentionally uses only files tracked in this repository.  Its
results are a public-development signal, not a substitute for hidden formal
evaluation.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from evaluate_public_dev import evaluate_suite  # noqa: E402
from run_public_dev_suite import run_suite  # noqa: E402


STRATEGIES = ("persistence", "recent_slot_mean", "robust")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite_dir", default=str(ROOT / "data" / "public" / "dev_suite"))
    parser.add_argument("--output_root", default=str(ROOT / "artifacts" / "public_dev_baselines"))
    parser.add_argument("--report", default=str(ROOT / "artifacts" / "public_dev_baseline_comparison.json"))
    args = parser.parse_args()

    suite_dir = Path(args.suite_dir)
    output_root = Path(args.output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict] = {}

    for strategy in STRATEGIES:
        strategy_dir = output_root / strategy
        run_summary = run_suite(suite_dir, strategy_dir, strategy=strategy)
        score = evaluate_suite(strategy_dir, suite_dir)
        results[strategy] = {"run": run_summary, "score": score}

    reference = results["persistence"]["score"]["score"]
    for strategy, result in results.items():
        score = result["score"]["score"]
        delta = score - reference
        result["comparison_to_persistence"] = {
            "absolute_points": round(delta, 4),
            "relative_percent": None if reference == 0 else round(100.0 * delta / reference, 2),
        }

    report = {
        "scope": "public_development_suite_only",
        "case_count": 42,
        "scenario_count": 7,
        "strategies": results,
    }
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        strategy: {
            "score": value["score"]["score"],
            "forecast": value["score"]["subscores"]["forecast"],
            "mae_xy": value["score"]["diagnostics"]["per_scenario"]["clean"]["public_forecast_mae_xy_mean"],
            "comparison_to_persistence": value["comparison_to_persistence"],
        }
        for strategy, value in results.items()
    }
    print(json.dumps({"case_count": 42, "summary": summary, "full_report": str(report_path)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
