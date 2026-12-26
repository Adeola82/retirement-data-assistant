"""Checks on the bronze load and on the log of good, failed and killed runs."""

import csv
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest
import yaml

from retirement_data import pipeline
from retirement_data.load import FILE_COLUMNS, SourceFileError

PROJECT = Path(__file__).resolve().parents[1]


def query(data_dir, sql):
    with duckdb.connect(str(data_dir / "warehouse.duckdb"), read_only=True) as connection:
        return connection.sql(sql).fetchall()


def copy_source(generated, target):
    shutil.copytree(generated["first"] / "source", target / "source")
    return target


@pytest.fixture(scope="module")
def loaded(generated, tmp_path_factory):
    """A data folder after one successful run. Tests must not change it."""
    data_dir = copy_source(generated, tmp_path_factory.mktemp("loaded"))
    pipeline.run(data_dir, generate=False)
    return data_dir


@pytest.fixture
def ready(loaded, tmp_path):
    """A private copy of a loaded data folder that a test may damage."""
    return shutil.copytree(loaded, tmp_path / "data")


# --- Bronze -----------------------------------------------------------------

@pytest.mark.parametrize("name", FILE_COLUMNS)
def test_bronze_is_an_exact_copy_of_the_file(loaded, name):
    table = name.removesuffix(".csv")
    columns = ", ".join(f"coalesce({column}, '')" for column in FILE_COLUMNS[name])
    bronze = query(loaded, f"select {columns} from bronze.{table} order by _source_row_number")
    with (loaded / "source" / name).open(newline="", encoding="utf-8") as handle:
        rows = csv.reader(handle)
        next(rows)
        assert bronze == [tuple(row) for row in rows]


@pytest.mark.parametrize("name", FILE_COLUMNS)
def test_bronze_rows_can_be_traced(loaded, name):
    table = name.removesuffix(".csv")
    ((rows, first, last, distinct_rows, files, runs),) = query(loaded, f"""
        select count(*), min(_source_row_number), max(_source_row_number), count(distinct _source_row_number),
            list(distinct _source_file), list(distinct _run_id)
        from bronze.{table}
    """)
    assert (first, last, distinct_rows) == (1, rows, rows)
    assert files == [name]
    assert runs == [run_id for (run_id,) in query(loaded, "select run_id from ops.pipeline_run")]


def test_bronze_business_columns_are_text(loaded):
    types = query(loaded, """
        select distinct data_type from information_schema.columns
        where table_schema = 'bronze' and column_name not like '\\_%' escape '\\'
    """)
    assert types == [("VARCHAR",)]


def test_every_bronze_and_ops_column_is_described(loaded):
    described = {}
    for path in (PROJECT / "dbt" / "models" / "sources").glob("*.yml"):
        for source in yaml.safe_load(path.read_text())["sources"]:
            for table in source["tables"]:
                assert table["description"].startswith("One row = ")
                assert all(column["description"].strip() for column in table["columns"])
                described[source["name"], table["name"]] = [column["name"] for column in table["columns"]]
    actual = query(loaded, """
        select table_schema, table_name, list(column_name order by ordinal_position)
        from information_schema.columns where table_schema in ('bronze', 'ops') group by all
    """)
    assert described == {(schema, table): columns for schema, table, columns in actual}


# --- Run log ----------------------------------------------------------------

def test_successful_run_is_logged(loaded):
    ((status, started, ended, source_rows, error),) = query(
        loaded, "select status, started_at, ended_at, source_row_count, error_message from ops.pipeline_run"
    )
    assert (status, error) == ("SUCCESS", None)
    assert started < ended
    assert source_rows == query(loaded, "select sum(row_count::int) from bronze.control_totals")[0][0]
    steps = query(loaded, "select status, ended_at is not null, count(*) from ops.pipeline_step group by all")
    assert steps == [("SUCCESS", True, 8)]


def test_missing_file_is_logged_and_nothing_is_loaded(ready):
    before = query(ready, "select distinct _run_id from bronze.contributions")
    (ready / "source" / "contributions.csv").unlink()
    with pytest.raises(SourceFileError):
        pipeline.run(ready, generate=False)

    runs = query(ready, "select status, ended_at is not null, error_message from ops.pipeline_run order by started_at")
    assert [run[0] for run in runs] == ["SUCCESS", "FAILED"]
    assert runs[1][1] is True
    assert "contributions.csv" in runs[1][2]
    assert query(ready, "select step_name from ops.pipeline_step where status = 'FAILED'") == [("check_source_files",)]
    assert query(ready, "select distinct _run_id from bronze.contributions") == before


def test_incomplete_file_fails_and_bronze_keeps_the_last_good_load(ready):
    """The last file is cut short, so earlier tables were already replaced."""
    before = query(ready, "select distinct _run_id from bronze.funds")
    path = ready / "source" / "loan_transactions.csv"
    path.write_text("".join(path.read_text().splitlines(keepends=True)[:-5]))
    with pytest.raises(SourceFileError, match="the sender sent"):
        pipeline.run(ready, generate=False)
    assert query(ready, "select distinct _run_id from bronze.funds") == before
    assert query(ready, "select step_name from ops.pipeline_step where status = 'FAILED'") == [
        ("bronze.loan_transactions",)
    ]


def test_renamed_column_fails(ready):
    path = ready / "source" / "funds.csv"
    path.write_text(path.read_text().replace("fund_name", "name", 1))
    with pytest.raises(SourceFileError, match="unexpected columns"):
        pipeline.run(ready, generate=False)


def test_killed_run_stays_running(ready):
    """End the program halfway through loading, with no chance to tidy up."""
    program = f"""
import os, sys
sys.path.insert(0, {str(PROJECT / 'src')!r})
from pathlib import Path
from retirement_data import load, pipeline
load.check_row_count = lambda *args: os._exit(9)
pipeline.run(Path({str(ready)!r}), generate=False)
"""
    result = subprocess.run([sys.executable, "-c", program], timeout=60)
    assert result.returncode == 9

    runs = query(ready, "select status, ended_at from ops.pipeline_run order by started_at desc limit 1")
    assert runs == [("RUNNING", None)]
    steps = query(ready, "select step_name, ended_at from ops.pipeline_step where status = 'RUNNING'")
    assert steps == [("bronze.funds", None)]
    # The database still works, and the next run succeeds.
    pipeline.run(ready, generate=False)
    statuses = query(ready, "select status from ops.pipeline_run order by started_at")
    assert statuses == [("SUCCESS",), ("RUNNING",), ("SUCCESS",)]


def test_command_reports_failure(ready):
    """Other programs rely on the exit code to know that a run failed."""
    (ready / "source" / "funds.csv").unlink()
    result = subprocess.run(
        [sys.executable, PROJECT / "run_pipeline.py", "--skip-generate", "--data-dir", ready],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 1
    assert "funds.csv" in result.stderr
