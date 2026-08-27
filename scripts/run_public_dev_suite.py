from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from solution import solve_all


def run_suite(suite_dir: Path, output_dir: Path, strategy: str = "robust") -> dict:
    cases_dir = suite_dir / "cases"
    if not cases_dir.exists():
        raise FileNotFoundError(f"Missing public dev suite cases directory: {cases_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    errors = []
    for case_dir in sorted(p for p in cases_dir.iterdir() if p.is_dir()):
        case_out = output_dir / case_dir.name
        case_out.mkdir(parents=True, exist_ok=True)
        try:
            solve_all(case_dir, case_out, strategy=strategy)
            results.append({"case_id": case_dir.name, "output_dir": str(case_out), "ok": True})
        except Exception as exc:  # noqa: BLE001 - report all case failures for local debugging
            errors.append({"case_id": case_dir.name, "error": repr(exc)})
            results.append({"case_id": case_dir.name, "output_dir": str(case_out), "ok": False})
    summary = {"ok": not errors, "case_count": len(results), "errors": errors, "results": results}
    (output_dir / "suite_run_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite_dir", default=str(ROOT / "data" / "public" / "dev_suite"))
    parser.add_argument("--output_dir", default=str(ROOT / "outputs_public_dev"))
    parser.add_argument("--strategy", default="robust", choices=["persistence", "recent_slot_mean", "robust"])
    args = parser.parse_args()
    summary = run_suite(Path(args.suite_dir), Path(args.output_dir), strategy=args.strategy)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not summary["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
