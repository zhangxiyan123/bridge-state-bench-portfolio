from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from solution import solve_all


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--input_dir", default=str(ROOT / "data" / "public"))
    parser.add_argument("--output_dir", default=str(ROOT / "outputs_recent_slot_mean"))
    args = parser.parse_args()
    solve_all(args.input_dir, args.output_dir, strategy="recent_slot_mean")
