"""Run the pipeline. For now this only generates the source files.

Run with: uv run python run_pipeline.py
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from retirement_data.common import SEED  # noqa: E402
from retirement_data.generate import generate_all  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Build the retirement data warehouse.")
    parser.add_argument("--seed", type=int, default=SEED, help="same seed, same data")
    args = parser.parse_args()
    for name, count in generate_all(seed=args.seed).items():
        print(f"{name:<28}{count:>10,} rows")


if __name__ == "__main__":
    main()
