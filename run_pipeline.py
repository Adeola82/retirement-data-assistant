"""Build the warehouse with one command: uv run python run_pipeline.py"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import duckdb  # noqa: E402

from retirement_data.common import DATA_DIR, SEED  # noqa: E402
from retirement_data.pipeline import run  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Build the retirement data warehouse.")
    parser.add_argument("--seed", type=int, default=SEED, help="same seed, same data")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="folder for files and the database")
    parser.add_argument("--skip-generate", action="store_true", help="use the source files already in the folder")
    args = parser.parse_args()

    try:
        run_id = run(args.data_dir, args.seed, generate=not args.skip_generate)
    except Exception as error:
        print(f"FAILED  {error}\nDetails are in ops.pipeline_run and ops.pipeline_step.", file=sys.stderr)
        return 1

    with duckdb.connect(str(args.data_dir / "warehouse.duckdb"), read_only=True) as connection:
        steps = connection.execute(
            "select step_name, row_count from ops.pipeline_step where run_id = ? order by started_at", [run_id]
        ).fetchall()
    for step_name, row_count in steps:
        print(f"{step_name:<32}{'' if row_count is None else f'{row_count:,}':>10}")
    print(f"SUCCESS  run {run_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
