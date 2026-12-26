"""Checks on the planted bad records, the answer key and the control totals."""

import duckdb
import pytest

from retirement_data.bad_records import AMOUNT_COLUMNS, REASON_CODES


@pytest.fixture(scope="module")
def source(generated):
    return generated["first"] / "source"


def read_text(path):
    """Read a CSV with every column as text, plus its row number."""
    return duckdb.sql(f"""
        select *, row_number() over () as row_number
        from read_csv('{path}', all_varchar=true, header=true, parallel=false)
    """)


def test_every_reason_code_is_used(answer_key):
    used = {reason for rows in answer_key.values() for reason in rows.values()}
    assert used == set(REASON_CODES)


def test_about_sixty_bad_records(answer_key):
    assert 55 <= sum(len(rows) for rows in answer_key.values()) <= 65


def test_bad_rows_stay_under_the_limit_that_fails_a_run(source, answer_key):
    for name, bad_rows in answer_key.items():
        total = read_text(source / name).count("*").fetchone()[0]
        assert len(bad_rows) / total < (0.10 if total < 1_000 else 0.01), name


def test_pipeline_cannot_see_the_answer_key(source):
    assert not (source / "planted_bad_records.csv").exists()


@pytest.mark.parametrize(
    "name, key",
    [
        ("funds.csv", "fund_id"),
        ("plan_history.csv", "plan_id, effective_date"),
        ("participant_history.csv", "participant_id, effective_date"),
        ("contributions.csv", "contribution_id"),
        ("balances_monthly.csv", "participant_id, plan_id, fund_id, month_end_date"),
        ("loan_transactions.csv", "loan_transaction_id"),
    ],
)
def test_duplicates_are_exactly_the_planted_ones_and_come_second(source, answer_key, name, key):
    rows = read_text(source / name)
    found = duckdb.sql(f"""
        select row_number from rows
        qualify row_number() over (partition by {key} order by row_number) > 1
    """).fetchall()
    planted = {number for number, reason in answer_key[name].items() if reason == "DUPLICATE_RECORD"}
    assert {number for (number,) in found} == planted


def test_control_totals_match_the_files(source):
    controls = read_text(source / "control_totals.csv").fetchall()
    assert len(controls) == 6
    for name, row_count, total_amount, _ in controls:
        rows = read_text(source / name)
        assert rows.count("*").fetchone()[0] == int(row_count), name
        if name in AMOUNT_COLUMNS:
            column = AMOUNT_COLUMNS[name][1]
            total = rows.aggregate(f"sum(try_cast({column} as decimal(18,2)))").fetchone()[0]
            assert str(total) == total_amount, name
        else:
            assert total_amount is None
