"""Run the pipeline and check that bad rows, and only bad rows, are rejected."""

import csv
import json

import duckdb
import pytest
import yaml
from helpers import PROJECT, copy_source, query

from retirement_data import pipeline
from retirement_data.dbt_runner import DbtError
from retirement_data.load import FILE_COLUMNS

DATA_FILES = [name for name in FILE_COLUMNS if name != "control_totals.csv"]


@pytest.fixture(scope="module")
def built(generated, tmp_path_factory):
    """A data folder after one full run. Tests must not change it."""
    data_dir = copy_source(generated, tmp_path_factory.mktemp("built"))
    pipeline.run(data_dir, generate=False)
    return data_dir


def test_pipeline_runs_without_the_answer_key(built):
    assert not (built / "planted_bad_records.csv").exists()


def test_quarantine_matches_the_answer_key_exactly(built, answer_key):
    rejected = query(built, "select source_file, source_row_number, reason_code from quarantine.quarantined_record")
    planted = [(name, number, reason) for name, rows in answer_key.items() for number, reason in rows.items()]
    assert sorted(rejected) == sorted(planted)


@pytest.mark.parametrize("name", DATA_FILES)
def test_silver_holds_every_good_row_with_the_same_values(built, folder, name):
    """Compare silver with the good rows, as numbers and dates rather than text."""
    columns = ", ".join(FILE_COLUMNS[name])
    table = name.removesuffix(".csv")
    with duckdb.connect(str(built / "warehouse.duckdb"), read_only=True) as connection:
        types = dict(connection.execute(
            "select column_name, data_type from information_schema.columns where table_schema = 'silver' and table_name = ?",
            [table],
        ).fetchall())
        typed = {column: types[column] for column in FILE_COLUMNS[name]}
        connection.execute(f"create temp view good as select {columns} from read_csv('{folder / name}', types = {typed})")
        silver = f"select {columns} from silver.{table}"
        assert connection.sql(f"(from good except all {silver}) union all ({silver} except all from good)").fetchall() == []
        assert connection.sql("select count(*) from good").fetchone() == connection.sql(f"select count(*) from ({silver})").fetchone()


def test_money_and_dates_have_exact_types(built):
    types = dict(query(built, """
        select column_name, data_type from information_schema.columns
        where table_schema = 'silver' and table_name = 'contributions'
    """))
    assert types["contribution_amount"] == "DECIMAL(18,2)"
    assert types["pay_date"] == "DATE"
    assert query(built, "select min(length(postal_code)) from silver.participant_history") == [(5,)]


def test_every_fault_on_a_row_is_explained(built):
    ((reason, detail),) = query(built, """
        select reason_code, reason_detail from quarantine.quarantined_record
        where raw_record like '%-25.00%' and raw_record like '%F99%'
    """)
    assert reason == "INVALID_AMOUNT"
    assert "contribution_amount (-25.00)" in detail and "Fund does not exist" in detail


def test_raw_record_is_the_original_row(built):
    rejected = {
        (name, number): {column: value or "" for column, value in json.loads(raw).items()}
        for name, number, raw in query(
            built, "select source_file, source_row_number, raw_record from quarantine.quarantined_record"
        )
    }
    original = {}
    for name in DATA_FILES:
        with (built / "source" / name).open(newline="", encoding="utf-8") as handle:
            rows = csv.reader(handle)
            header = next(rows)
            for number, row in enumerate(rows, 1):
                if (name, number) in rejected:
                    original[name, number] = dict(zip(header, row))
    assert rejected == original


def test_run_log_covers_every_table(built):
    ((status, quarantined),) = query(built, "select status, quarantined_row_count from ops.pipeline_run")
    assert (status, quarantined) == ("SUCCESS", 61)
    logged = query(built, "select step_name from ops.pipeline_step where layer in ('silver', 'quarantine')")
    actual = query(built, """
        select table_schema || '.' || table_name from information_schema.tables
        where table_schema in ('silver', 'quarantine')
    """)
    assert sorted(logged) == sorted(actual)
    assert query(built, "select status, error_message from ops.pipeline_step where layer = 'test'") == [("SUCCESS", None)]


def test_every_dbt_table_and_column_is_described(built):
    described = {}
    for path in (PROJECT / "dbt" / "models").rglob("*.yml"):
        for model in yaml.safe_load(path.read_text()).get("models", []):
            assert model["description"].startswith("One row = "), model["name"]
            assert all(column["description"].strip() for column in model["columns"])
            described[model["name"]] = sorted(column["name"] for column in model["columns"])
    actual = query(built, """
        select table_name, list(column_name order by column_name) from information_schema.columns
        where table_schema in ('silver', 'quarantine', 'gold') group by 1
    """)
    assert described == dict(actual)


def test_too_many_bad_rows_fail_the_run(generated, tmp_path):
    """Damage 2% of contributions. The row count is still right, so bronze loads."""
    data_dir = copy_source(generated, tmp_path)
    path = data_dir / "source" / "contributions.csv"
    lines = path.read_text().splitlines()
    lines[1::50] = [line.rsplit(",", 1)[0] + ",abc" for line in lines[1::50]]
    path.write_text("\n".join(lines) + "\n")

    with pytest.raises(DbtError, match="quarantine_share_is_within_limit"):
        pipeline.run(data_dir, generate=False)
    ((status, message),) = query(data_dir, "select status, error_message from ops.pipeline_run")
    assert status == "FAILED" and "quarantine_share_is_within_limit" in message
    assert query(data_dir, "select step_name from ops.pipeline_step where status = 'FAILED'") == [
        ("silver_and_quarantine_tests",)
    ]


def test_a_corrected_resend_is_accepted(generated, tmp_path):
    """If the first copy of a contribution is faulty, a later good copy is kept."""
    data_dir = copy_source(generated, tmp_path)
    path = data_dir / "source" / "contributions.csv"
    lines = path.read_text().splitlines()
    good = lines[1]
    contribution_id = good.split(",")[0]
    lines[1] = good.rsplit(",", 1)[0] + ",abc"
    lines.append(good)
    path.write_text("\n".join(lines) + "\n")
    controls = data_dir / "source" / "control_totals.csv"
    controls.write_text(controls.read_text().replace(f",{len(lines) - 2},", f",{len(lines) - 1},"))

    pipeline.run(data_dir, generate=False)
    kept = query(data_dir, f"select _source_row_number from silver.contributions where contribution_id = '{contribution_id}'")
    assert kept == [(len(lines) - 1,)]
