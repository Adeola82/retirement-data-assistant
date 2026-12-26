"""Check the gold dimensions, and prove that the dbt tests notice damage."""

import json
import shutil

import duckdb
import pytest
from helpers import query

from retirement_data.dbt_runner import run_dbt


def test_counts(built):
    assert query(built, "select count(distinct participant_id), count(*) filter (is_current) from gold.dim_participant") == [(5000, 5000)]
    assert query(built, "select count(distinct plan_id), count(*) filter (is_current) from gold.dim_plan") == [(20, 20)]
    assert query(built, "select count(*) from gold.dim_fund") == [(15,)]
    assert query(built, "select count(*), min(calendar_date)::text, max(calendar_date)::text from gold.dim_date") == [
        (1096, "2023-01-01", "2025-12-31")
    ]


@pytest.mark.parametrize(
    "dimension, source, key",
    [("dim_participant", "participant_history", "participant_id"), ("dim_plan", "plan_history", "plan_id")],
)
def test_one_correct_version_on_every_month_end(built, dimension, source, key):
    """Look up each ID on each month-end in gold, and compare with silver.

    Silver is searched a different way: the latest change up to that date.
    """
    columns = [name for (name,) in query(built, f"""
        select column_name from information_schema.columns
        where table_schema = 'silver' and table_name = '{source}'
            and column_name not like '\\_%' escape '\\' and column_name <> 'effective_date'
    """)]
    selected = ", ".join(columns)
    differences = query(built, f"""
        with month_ends as (select calendar_date from gold.dim_date where is_month_end),
        from_gold as (
            select calendar_date, {selected} from month_ends
            join gold.{dimension} on calendar_date >= valid_from and calendar_date < valid_to
        ),
        from_silver as (
            select calendar_date, {selected} from month_ends
            join silver.{source} on effective_date <= calendar_date
            qualify row_number() over (partition by calendar_date, {key} order by effective_date desc) = 1
        )
        (from from_gold except all from from_silver) union all (from from_silver except all from from_gold)
    """)
    assert differences == []


def test_date_details(built):
    rows = query(built, """
        select date_key, year_number, quarter_number, month_number, day_of_month, month_name, day_name,
            is_weekend, is_month_end
        from gold.dim_date where date_key in (20240229, 20251231, 20230101) order by 1
    """)
    assert rows == [
        (20230101, 2023, 1, 1, 1, "January", "Sunday", True, False),
        (20240229, 2024, 1, 2, 29, "February", "Thursday", False, True),
        (20251231, 2025, 4, 12, 31, "December", "Wednesday", False, True),
    ]
    assert query(built, "select count(*) from gold.dim_date where is_month_end") == [(36,)]


# Each case damages one row that has a later version, then names the test that must fail.
ONE_OLD_VERSION = "participant_key = (select min(participant_key) from gold.dim_participant where not is_current)"
DAMAGE = {
    "overlap": (f"update gold.dim_participant set valid_to = valid_to + 1 where {ONE_OLD_VERSION}", "history_is_continuous"),
    "gap": (f"update gold.dim_participant set valid_to = valid_to - 1 where {ONE_OLD_VERSION}", "history_is_continuous"),
    "two current rows": (f"update gold.dim_participant set is_current = true where {ONE_OLD_VERSION}", "history_is_continuous"),
    "missing version": (f"delete from gold.dim_participant where {ONE_OLD_VERSION}", "equal_rowcount"),
    "repeated key": (
        f"insert into gold.dim_participant from gold.dim_participant where {ONE_OLD_VERSION}", "unique_dim_participant",
    ),
}


@pytest.mark.parametrize("damage", DAMAGE)
def test_dbt_notices_damage(built, tmp_path, damage):
    """Damage a copy of the warehouse. The matching dbt test must fail."""
    sql, expected = DAMAGE[damage]
    shutil.copy(built / "warehouse.duckdb", tmp_path)
    with duckdb.connect(str(tmp_path / "warehouse.duckdb")) as connection:
        assert connection.execute(sql).fetchone()[0] == 1
    run_dbt(["test", "--select", "dim_participant"], tmp_path)
    results = json.loads((tmp_path / "dbt_output" / "run_results.json").read_text())["results"]
    failed = [result["unique_id"].split(".")[2] for result in results if result["status"] == "fail"]
    assert any(expected in name for name in failed), failed
