"""Load the source files into bronze, exactly as received.

Every column is kept as text, so a bad date or amount cannot stop the load.
All tables load in one transaction: if any file fails, bronze keeps the last
complete load instead of a mixture of old and new.
"""

import csv

import duckdb

from retirement_data.activity import BALANCE_COLUMNS, CONTRIBUTION_COLUMNS, LOAN_COLUMNS
from retirement_data.bad_records import CONTROL_COLUMNS
from retirement_data.reference_data import FUND_COLUMNS, PARTICIPANT_COLUMNS, PLAN_COLUMNS
from retirement_data.run_log import utc_now

FILE_COLUMNS = {
    "control_totals.csv": CONTROL_COLUMNS,
    "funds.csv": FUND_COLUMNS,
    "plan_history.csv": PLAN_COLUMNS,
    "participant_history.csv": PARTICIPANT_COLUMNS,
    "contributions.csv": CONTRIBUTION_COLUMNS,
    "balances_monthly.csv": BALANCE_COLUMNS,
    "loan_transactions.csv": LOAN_COLUMNS,
}


class SourceFileError(Exception):
    """A source file is missing, has the wrong columns or is incomplete."""


def check_files(source_dir):
    """Stop before loading anything if a file is missing or has changed shape."""
    missing = [name for name in FILE_COLUMNS if not (source_dir / name).is_file()]
    if missing:
        raise SourceFileError(f"Missing source files: {', '.join(missing)}")
    for name, expected in FILE_COLUMNS.items():
        with (source_dir / name).open(newline="", encoding="utf-8") as handle:
            found = next(csv.reader(handle), [])
        if found != expected:
            raise SourceFileError(f"{name} has unexpected columns. Expected {expected}, found {found}")


def load_file(connection, path, run_id, loaded_at):
    """Load one file and return its row count."""
    table = f"bronze.{path.stem}"
    columns = ", ".join(FILE_COLUMNS[path.name])
    # Reading on one thread keeps rows in file order, so row numbers are exact.
    connection.execute(
        f"""
        create or replace table {table} as
        select {columns},
            $file as _source_file,
            row_number() over () as _source_row_number,
            $loaded_at::timestamp as _loaded_at,
            $run_id as _run_id
        from read_csv($path, header = true, all_varchar = true, delim = ',', quote = '"', parallel = false)
        """,
        {"file": path.name, "loaded_at": loaded_at, "run_id": run_id, "path": str(path)},
    )
    return connection.execute(f"select count(*) from {table}").fetchone()[0]


def check_row_count(connection, name, loaded):
    """Compare a table with the number of rows the sender says it sent."""
    sent = connection.execute("select row_count from bronze.control_totals where file_name = ?", [name]).fetchone()
    if sent is None:
        raise SourceFileError(f"{name} is not listed in control_totals.csv")
    if int(sent[0]) != loaded:
        raise SourceFileError(f"{name} has {loaded:,} rows but the sender sent {int(sent[0]):,}")


def load_bronze(warehouse_path, source_dir, log):
    """Load every file and return the total number of data rows."""
    with log.step("check_source_files", "source"):
        check_files(source_dir)

    total, loaded_at = 0, utc_now()
    with duckdb.connect(str(warehouse_path)) as connection:
        connection.begin()
        connection.execute("create schema if not exists bronze")
        # Control totals come first because every other file is checked against them.
        for name in FILE_COLUMNS:
            with log.step(f"bronze.{name.removesuffix('.csv')}", "bronze") as step:
                step.row_count = load_file(connection, source_dir / name, log.run_id, loaded_at)
                if name != "control_totals.csv":
                    check_row_count(connection, name, step.row_count)
                    total += step.row_count
        connection.commit()
    return total
