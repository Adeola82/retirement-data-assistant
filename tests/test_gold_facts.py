"""Check answers from the star schema, and prove that the dbt tests notice damage."""

import duckdb
import pytest
from helpers import dbt_failures_after_damage, query

ONE_CONTRIBUTION = "contribution_id = 'C0400000'"
DAMAGE = {
    "lost row": (
        "fact_contribution", f"delete from gold.fact_contribution where {ONE_CONTRIBUTION}", "equal_rowcount",
    ),
    "repeated row": (
        "fact_contribution",
        f"insert into gold.fact_contribution from gold.fact_contribution where {ONE_CONTRIBUTION}",
        "unique_fact_contribution_contribution_id",
    ),
    "key that does not exist": (
        "fact_contribution",
        f"update gold.fact_contribution set participant_key = 'broken' where {ONE_CONTRIBUTION}",
        "relationships_fact_contribution_participant_key",
    ),
    "right person, wrong version": (
        "fact_contribution",
        """
        update gold.fact_contribution set participant_key = (
            select other.participant_key from gold.dim_participant as this
            join gold.dim_participant as other using (participant_id)
            where this.participant_key = fact_contribution.participant_key and other.participant_key <> this.participant_key
            limit 1
        )
        where contribution_id = (
            select min(contribution_id) from gold.fact_contribution
            join gold.dim_participant using (participant_key) where not is_current
        )
        """,
        "event_falls_within_version_fact_contribution_participant_key",
    ),
    "wrong person": (
        "fact_contribution",
        f"""
        update gold.fact_contribution set participant_key = (
            select participant_key from gold.dim_participant
            join gold.dim_date on calendar_date >= valid_from and calendar_date < valid_to
            where date_key = pay_date_key and participant_key <> fact_contribution.participant_key limit 1
        ) where {ONE_CONTRIBUTION}
        """,
        "fact_contribution_rebuilds_silver",
    ),
    "balance changed by one cent": (
        "fact_balance_monthly",
        """
        update gold.fact_balance_monthly set closing_balance = closing_balance + 0.01
        where balance_key = (select min(balance_key) from gold.fact_balance_monthly)
        """,
        "fact_balance_monthly_rebuilds_silver",
    ),
    "loan moved to another day": (
        "fact_loan_transaction",
        """
        update gold.fact_loan_transaction set transaction_date_key = 20240101
        where loan_transaction_id = 'LT005000'
        """,
        "fact_loan_transaction_rebuilds_silver",
    ),
}


@pytest.mark.parametrize("damage", DAMAGE)
def test_dbt_notices_damage(built, tmp_path, damage):
    table, sql, expected = DAMAGE[damage]
    failed = dbt_failures_after_damage(built, tmp_path, sql, table)
    assert any(expected in name for name in failed), failed


def from_files(folder, sql):
    """Answer a question directly from the good source rows, without the warehouse."""
    with duckdb.connect() as connection:
        for path in folder.glob("*.csv"):
            connection.execute(f"create view {path.stem} as select * from read_csv('{path}')")
        return connection.sql(sql).fetchall()


def test_contributions_by_sponsor_in_2024(built, folder):
    gold = query(built, """
        select sponsor_name, sum(contribution_amount)::decimal(18, 2)
        from gold.fact_contribution
        join gold.dim_plan using (plan_key)
        join gold.dim_date on pay_date_key = date_key
        where year_number = 2024 group by 1 order by 1
    """)
    files = from_files(folder, """
        select sponsor_name, sum(contribution_amount::decimal(18, 2))::decimal(18, 2)
        from contributions join (select distinct plan_id, sponsor_name from plan_history) using (plan_id)
        where year(pay_date) = 2024 group by 1 order by 1
    """)
    assert len(gold) == 10
    assert gold == files


def test_final_balance_by_asset_class(built, folder):
    gold = query(built, """
        select asset_class, sum(closing_balance)::decimal(18, 2)
        from gold.fact_balance_monthly join gold.dim_fund using (fund_key)
        where month_end_date_key = 20251231 group by 1 order by 1
    """)
    files = from_files(folder, """
        select asset_class, sum(closing_balance::decimal(18, 2))::decimal(18, 2)
        from balances_monthly join funds using (fund_id)
        where month_end_date = date '2025-12-31' group by 1 order by 1
    """)
    assert len(gold) == 4
    assert gold == files


def test_contribution_uses_the_salary_of_its_time(built, folder):
    """Find people who had a raise. Each side of it must show a different salary."""
    gold = query(built, """
        select participant_id, calendar_date, any_value(annual_salary)
        from gold.fact_contribution
        join gold.dim_participant using (participant_key)
        join gold.dim_date on pay_date_key = date_key
        group by all order by all
    """)
    files = from_files(folder, """
        select paid.participant_id, pay_date, annual_salary::decimal(18, 2)
        from (select distinct participant_id, pay_date from contributions) as paid
        asof join participant_history as person
            on paid.participant_id = person.participant_id and pay_date >= effective_date
        order by all
    """)
    assert gold == files
    assert len({(person, salary) for person, _, salary in gold}) > len({person for person, *_ in gold})
