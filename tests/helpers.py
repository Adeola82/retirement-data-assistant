"""Small functions shared by the tests."""

import json
import shutil
from pathlib import Path

import duckdb

from retirement_data.dbt_runner import run_dbt

PROJECT = Path(__file__).resolve().parents[1]


def query(data_dir, sql):
    with duckdb.connect(str(data_dir / "warehouse.duckdb"), read_only=True) as connection:
        return connection.sql(sql).fetchall()


def copy_source(generated, target):
    """Copy the generated source files into a new data folder."""
    shutil.copytree(generated / "source", target / "source")
    return target


def dbt_failures_after_damage(built, tmp_path, sql, selection):
    """Damage a copy of the warehouse and return the selected dbt tests that fail."""
    shutil.copy(built / "warehouse.duckdb", tmp_path)
    with duckdb.connect(str(tmp_path / "warehouse.duckdb")) as connection:
        assert connection.execute(sql).fetchone()[0] >= 1
    run_dbt(["test", "--select", selection], tmp_path)
    results = json.loads((tmp_path / "dbt_output" / "run_results.json").read_text())["results"]
    return [result["unique_id"].split(".")[2] for result in results if result["status"] == "fail"]
