"""Run the pipeline from start to finish and log the result."""

from pathlib import Path

from retirement_data.common import DATA_DIR, SEED
from retirement_data.dbt_runner import build, count_rows, reconcile
from retirement_data.generate import generate_all
from retirement_data.load import load_bronze
from retirement_data.run_log import start_run


def run(data_dir=DATA_DIR, seed=SEED, generate=True, build_models=True):
    """Run every step and return the run ID. Any error is logged, then raised.

    Tests can skip parts: `generate=False` uses the files already present, and
    `build_models=False` stops after bronze.
    """
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    warehouse_path = data_dir / "warehouse.duckdb"

    log = start_run(warehouse_path, seed)
    row_counts = {}
    try:
        if generate:
            with log.step("generate_source_files", "source"):
                generate_all(data_dir, seed)
        row_counts["source"] = load_bronze(warehouse_path, data_dir / "source", log)
        if build_models:
            build(["silver", "quarantine"], data_dir, log)
            row_counts["quarantined"] = count_rows(warehouse_path, "quarantine")
            build(["gold"], data_dir, log)
            row_counts["gold"] = count_rows(warehouse_path, "gold")
            reconcile(data_dir, log)
    except BaseException as error:
        log.finish("FAILED", error, **row_counts)
        raise
    log.finish("SUCCESS", **row_counts)
    return log.run_id
