"""Run the complete public release check from a clean checkout."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs_public_check"


def run(*args: str) -> None:
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def main() -> None:
    run(
        "scripts/run_solution.py",
        "--input_dir",
        "data/public",
        "--output_dir",
        str(OUTPUT_DIR),
    )
    run("scripts/evaluate_public_smoke.py", "--output_dir", str(OUTPUT_DIR))


if __name__ == "__main__":
    main()
