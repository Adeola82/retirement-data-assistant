"""Run dbt for one or more layers and copy its results into the run log."""

import json
import os
import subprocess
import sys
from datetime import datetime

import duckdb

from retirement_data.common import PROJECT_ROOT
from retirement_data.run_log import utc_now

DBT_DIR = PROJECT_ROOT / "dbt"
RECONCILIATION = "path:tests/reconciliation"


class DbtError(Exception):
    """dbt could not start, or a model or test failed."""


def run_dbt(arguments, data_dir):
    """Run a dbt command against the warehouse in data_dir."""
    return subprocess.run(
        [
            sys.executable, "-m", "dbt.cli.main", *arguments, "--profiles-dir", ".",
            "--target-path", str(data_dir / "dbt_output"), "--log-path", str(data_dir / "dbt_output" / "logs"),
        ],
        cwd=DBT_DIR,
        env={**os.environ, "WAREHOUSE_PATH": str(data_dir / "warehouse.duckdb")},
        capture_output=True,
        text=True,
    )


def install_packages(data_dir):
    """Download dbt_utils the first time the project is used."""
    if not (DBT_DIR / "dbt_packages" / "dbt_utils").exists():
        result = run_dbt(["deps"], data_dir)
        if result.returncode != 0:
            raise DbtError(f"dbt deps failed: {result.stdout[-1_500:]}")


def count_rows(warehouse_path, schema):
    """Return the total number of rows in every table of a schema."""
    with duckdb.connect(str(warehouse_path), read_only=True) as connection:
        tables = connection.execute(
            "select table_name from information_schema.tables where table_schema = ?", [schema]
        ).fetchall()
        return sum(connection.execute(f'select count(*) from "{schema}"."{name}"').fetchone()[0] for (name,) in tables)


def build(layers, data_dir, log):
    """Build and test the given layers."""
    # "buildable" leaves out tests that need a layer which is not built yet.
    paths = [f"path:models/{layer}" for layer in layers]
    arguments = ["build", "--indirect-selection", "buildable", "--select", *paths, "--exclude", RECONCILIATION]
    run_and_log(arguments, f"{'_and_'.join(layers)}_tests", data_dir, log)


def reconcile(data_dir, log):
    """Check the totals from source to gold, once every layer is built."""
    run_and_log(["test", "--select", RECONCILIATION], "reconciliation_tests", data_dir, log)


def run_and_log(arguments, test_step_name, data_dir, log):
    """Run dbt and log the results. Raise DbtError if anything fails.

    One step is logged for each table, and one for all the tests together.
    """
    data_dir = data_dir.resolve()
    install_packages(data_dir)
    results_path = data_dir / "dbt_output" / "run_results.json"
    results_path.unlink(missing_ok=True)

    run = run_dbt(arguments, data_dir)
    if not results_path.exists():
        raise DbtError(f"dbt could not run: {run.stdout[-1_500:]}{run.stderr[-500:]}")

    results = json.loads(results_path.read_text())["results"]
    failures = log_results(results, test_step_name, data_dir, log)
    if failures or run.returncode != 0:
        raise DbtError("; ".join(failures) or run.stdout[-1_500:])


def log_results(results, test_step_name, data_dir, log):
    """Write dbt's results to the run log and return a line for each failure."""
    failures, tests = [], []
    with duckdb.connect(str(data_dir / "warehouse.duckdb"), read_only=True) as connection:
        steps = []
        for result in results:
            kind, name = result["unique_id"].split(".")[0], result["unique_id"].split(".")[2]
            failed = result["status"] in ("error", "fail", "runtime error")
            message = f"{name}: {result['message']}" if failed else None
            if failed:
                failures.append(message)
            if kind == "test":
                tests.append((result, message))
            elif result["status"] != "skipped":
                table = result["relation_name"]
                rows = None if failed else connection.execute(f"select count(*) from {table}").fetchone()[0]
                layer = table.replace('"', "").split(".")[1]
                steps.append((f"{layer}.{name}", layer, *run_times([result]), rows, message))

    for step in steps:
        log.add_finished_step(*step)
    if tests:
        messages = [message for _, message in tests if message]
        started_at, ended_at = run_times([result for result, _ in tests])
        log.add_finished_step(
            test_step_name, "test", started_at, ended_at, None, "; ".join(messages)[:2_000] or None
        )
    return failures


def run_times(results):
    """Return the earliest start and latest end, as UTC without a time zone.

    A skipped test has no times, so the current time is used if none ran.
    """
    times = [
        datetime.fromisoformat(timing[key].replace("Z", "+00:00")).replace(tzinfo=None)
        for result in results
        for timing in result["timing"]
        for key in ("started_at", "completed_at")
        if timing.get(key)
    ]
    return (min(times), max(times)) if times else (utc_now(), utc_now())
