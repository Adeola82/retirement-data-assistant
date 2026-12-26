"""Checks on the generated contributions, loans and balances.

The rules are written again here in SQL, separately from the generator, so a
mistake in the generator is not repeated in its own test. Each query returns
the rows that break a rule, so a pass means zero rows.
"""

import duckdb
import pytest

MONEY = "DECIMAL(18,2)"
TYPES = {
    "contributions": {"contribution_amount": MONEY},
    "balances_monthly": {
        column: MONEY
        for column in (
            "opening_balance", "contribution_amount", "loan_repayment_amount",
            "loan_disbursement_amount", "net_transfer_amount", "investment_gain_loss", "closing_balance",
        )
    },
    "loan_transactions": {
        column: MONEY
        for column in ("transaction_amount", "principal_amount", "interest_amount", "outstanding_principal")
    },
    "participant_history": {"annual_salary": MONEY, "termination_date": "DATE"},
    "plan_history": {"employer_match_rate": "DECIMAL(6,4)", "match_limit_rate": "DECIMAL(6,4)"},
}


@pytest.fixture(scope="module")
def db(folder):
    connection = duckdb.connect()
    for table, types in TYPES.items():
        connection.execute(
            f"create table {table} as select * from read_csv('{folder / table}.csv', types={types})"
        )
    for table, key in (("participant_history", "participant_id"), ("plan_history", "plan_id")):
        connection.execute(f"""
            create table {table}_periods as
            select *, lead(effective_date, 1, date '9999-12-31')
                over (partition by {key} order by effective_date) as end_date
            from {table}
        """)
    yield connection
    connection.close()


RULES = {
    "balance formula holds": """
        select * from balances_monthly
        where opening_balance + contribution_amount + loan_repayment_amount - loan_disbursement_amount
            + net_transfer_amount + investment_gain_loss <> closing_balance
    """,
    "balances are never negative": "select * from balances_monthly where closing_balance < 0 or opening_balance < 0",
    "each opening equals the closing one month before": """
        select * from balances_monthly as this
        full join (
            select participant_id, plan_id, fund_id, closing_balance,
                last_day(month_end_date + interval 1 day) as month_end_date
            from balances_monthly where month_end_date < date '2025-12-31'
        ) as previous using (participant_id, plan_id, fund_id, month_end_date)
        where coalesce(this.opening_balance, 0) <> coalesce(previous.closing_balance, 0)
            and month_end_date > date '2023-01-31'
    """,
    "people hired during the data start with nothing": """
        select * from balances_monthly
        join (select participant_id, min(hire_date) as hired from participant_history group by 1) using (participant_id)
        where hired >= date '2023-01-01' and month_end_date = last_day(hired) and opening_balance <> 0
    """,
    "transfers between plans net to zero": """
        select participant_id, fund_id, month_end_date from balances_monthly
        group by all having sum(net_transfer_amount) <> 0
    """,
    "one balance row per person, plan, fund and month": """
        select participant_id, plan_id, fund_id, month_end_date from balances_monthly group by all having count(*) > 1
    """,
    "contributions equal the balance file": """
        select * from (
            select participant_id, plan_id, fund_id, last_day(pay_date) as month_end_date, sum(contribution_amount) as paid
            from contributions group by all
        ) full join balances_monthly using (participant_id, plan_id, fund_id, month_end_date)
        where coalesce(paid, 0) <> coalesce(contribution_amount, 0)
    """,
    "loans equal the balance file": """
        select * from (
            select participant_id, plan_id, last_day(transaction_date) as month_end_date,
                coalesce(sum(transaction_amount) filter (transaction_type = 'DISBURSEMENT'), 0) as lent,
                coalesce(sum(transaction_amount) filter (transaction_type = 'REPAYMENT'), 0) as repaid
            from loan_transactions group by all
        ) full join (
            select participant_id, plan_id, month_end_date,
                sum(loan_disbursement_amount) as out_amount, sum(loan_repayment_amount) as in_amount
            from balances_monthly group by all
        ) using (participant_id, plan_id, month_end_date)
        where coalesce(lent, 0) <> coalesce(out_amount, 0) or coalesce(repaid, 0) <> coalesce(in_amount, 0)
    """,
    "one contribution per person, plan, pay date, fund and source": """
        select participant_id, plan_id, pay_date, fund_id, contribution_source
        from contributions group by all having count(*) > 1
    """,
    "contribution IDs are unique": "select contribution_id from contributions group by 1 having count(*) > 1",
    "contributions are positive": "select * from contributions where contribution_amount <= 0",
    "contributors were working and in that plan on pay day": """
        select * from contributions as c
        left join participant_history_periods as p
            on c.participant_id = p.participant_id and c.pay_date >= p.effective_date and c.pay_date < p.end_date
        where p.participant_id is null or p.employment_status <> 'ACTIVE' or p.plan_id <> c.plan_id
    """,
    "employees stay within the yearly limit": """
        select participant_id, year(pay_date) as pay_year from contributions
        where contribution_source <> 'EMPLOYER_MATCH' group by all
        having sum(contribution_amount) > case pay_year when 2023 then 22500 when 2024 then 23000 else 23500 end
    """,
    "employer match follows the plan rules, allowing two cents for rounding": """
        select * from (
            select participant_id, plan_id, pay_date,
                coalesce(sum(contribution_amount) filter (contribution_source <> 'EMPLOYER_MATCH'), 0) as employee,
                coalesce(sum(contribution_amount) filter (contribution_source = 'EMPLOYER_MATCH'), 0) as employer
            from contributions group by all
        ) as c
        join participant_history_periods as p
            on c.participant_id = p.participant_id and c.pay_date >= p.effective_date and c.pay_date < p.end_date
        join plan_history_periods as l
            on c.plan_id = l.plan_id and c.pay_date >= l.effective_date and c.pay_date < l.end_date
        where abs(employer - least(employee, annual_salary * match_limit_rate / 12) * employer_match_rate) > 0.02
    """,
    "loan transaction IDs are unique": """
        select loan_transaction_id from loan_transactions group by 1 having count(*) > 1
    """,
    "every loan has one payout, and it comes first": """
        select loan_id from loan_transactions group by 1
        having count(*) filter (transaction_type = 'DISBURSEMENT') <> 1
            or min(transaction_date) <> min(transaction_date) filter (transaction_type = 'DISBURSEMENT')
    """,
    "loans are at most $50,000 or half the balance": """
        select * from loan_transactions as l
        join (
            select participant_id, month_end_date, sum(opening_balance + net_transfer_amount) as available
            from balances_monthly group by all
        ) as b on l.participant_id = b.participant_id and last_day(l.transaction_date) = b.month_end_date
        where transaction_type = 'DISBURSEMENT' and transaction_amount > least(50000, available / 2)
    """,
    "amount still owed is correct after every transaction": """
        select * from (
            select *, sum(case transaction_type when 'DISBURSEMENT' then principal_amount else -principal_amount end)
                over (partition by loan_id order by loan_transaction_id) as expected
            from loan_transactions
        ) where expected <> outstanding_principal or outstanding_principal < 0
            or principal_amount + interest_amount <> transaction_amount
    """,
    "leavers owe nothing": """
        select loan_id from loan_transactions
        join (
            select participant_id, max(termination_date) as left_on from participant_history group by 1
        ) using (participant_id)
        where left_on is not null
        group by loan_id, left_on
        having arg_max(outstanding_principal, loan_transaction_id) <> 0 or max(transaction_date) >= left_on
    """,
    "loans are not repaid beyond their term": """
        select loan_id from loan_transactions where transaction_type = 'REPAYMENT'
        group by loan_id, loan_term_months having count(*) > loan_term_months
    """,
    "borrowers never change plan": """
        select participant_id from loan_transactions
        join participant_history as p using (participant_id)
        group by 1 having count(distinct p.plan_id) > 1
    """,
}


@pytest.mark.parametrize("rule", RULES)
def test_rule(db, rule):
    broken = db.sql(RULES[rule])
    assert broken.fetchall() == []


def test_every_part_of_the_data_is_present(db):
    """Guard against rules that pass only because there is nothing to check."""
    counts = db.sql("""
        select
            (select count(distinct contribution_source) from contributions),
            (select count(distinct fund_id) from contributions),
            (select count(distinct plan_id) from contributions),
            (select count(*) from balances_monthly where net_transfer_amount <> 0),
            (select count(*) from loan_transactions where outstanding_principal = 0),
            (select count(distinct last_day(pay_date)) from contributions)
    """).fetchone()
    sources, funds, plans, transfers, finished_loans, months = counts
    assert (sources, funds, plans, months) == (3, 15, 20, 36)
    assert transfers > 100
    assert finished_loans > 50
