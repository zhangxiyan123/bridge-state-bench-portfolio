from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from solution import solve_all


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_dir", default=str(ROOT / "data" / "public"))
    parser.add_argument("--output_dir", default=str(ROOT / "outputs"))
    parser.add_argument("--strategy", default="robust", choices=["persistence", "recent_slot_mean", "robust"])
    args = parser.parse_args()
    solve_all(args.input_dir, args.output_dir, strategy=args.strategy)


if __name__ == "__main__":
    main()
