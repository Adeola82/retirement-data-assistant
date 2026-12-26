"""Prove that the totals checks notice missing, changed and moved money."""

import pytest
from helpers import copy_source, dbt_failures_after_damage, query

from retirement_data import pipeline
from retirement_data.dbt_runner import RECONCILIATION, DbtError

# A holding with money in it, in the middle of the three years.
ONE_BALANCE = """balance_key = (
    select min(balance_key) from gold.fact_balance_monthly
    where month_end_date_key = 20240630 and opening_balance > 100 and closing_balance > 100
)"""

# Each case gives the damage and exactly which checks must fail.
DAMAGE = {
    "contribution lost from gold": (
        "delete from gold.fact_contribution where contribution_id = 'C0400000'",
        {"totals_match_from_source_to_gold", "contributions_match_balances"},
    ),
    # The overall total stays the same, so only the detailed check can see this.
    "one cent moved between two people": (
        """
        update gold.fact_contribution
        set contribution_amount = contribution_amount + case contribution_id when 'C0400000' then 0.01 else -0.01 end
        where contribution_id in ('C0400000', 'C0500000')
        """,
        {"contributions_match_balances"},
    ),
    "rejected row lost from quarantine": (
        "delete from quarantine.quarantined_record where record_id = 'C9000001'",
        {"totals_match_from_source_to_gold"},
    ),
    "amount changed in bronze": (
        "update bronze.contributions set contribution_amount = '1.00' where contribution_id = 'C0400000'",
        {"totals_match_from_source_to_gold"},
    ),
    "closing balance changed": (
        f"update gold.fact_balance_monthly set closing_balance = closing_balance + 1 where {ONE_BALANCE}",
        {"totals_match_from_source_to_gold", "balance_adds_up", "opening_equals_previous_closing"},
    ),
    # The row still adds up by itself, but not with the months around it.
    "money invented inside one month": (
        f"""
        update gold.fact_balance_monthly
        set opening_balance = opening_balance + 1, investment_gain_loss = investment_gain_loss - 1
        where {ONE_BALANCE}
        """,
        {"opening_equals_previous_closing"},
    ),
    "money lost in a plan change": (
        """
        update gold.fact_balance_monthly
        set net_transfer_amount = net_transfer_amount - 1, investment_gain_loss = investment_gain_loss + 1
        where balance_key = (select min(balance_key) from gold.fact_balance_monthly where net_transfer_amount > 100)
        """,
        {"plan_transfers_net_to_zero"},
    ),
    "loan repayment recorded as a payout": (
        "update gold.fact_loan_transaction set transaction_type = 'DISBURSEMENT' where loan_transaction_id = 'LT005000'",
        {"loans_match_balances"},
    ),
}


@pytest.mark.parametrize("damage", DAMAGE)
def test_damage_is_noticed_by_the_right_checks(built, tmp_path, damage):
    sql, expected = DAMAGE[damage]
    assert set(dbt_failures_after_damage(built, tmp_path, sql, RECONCILIATION)) == expected


def test_run_fails_if_the_sender_total_is_one_cent_out(generated, tmp_path):
    data_dir = copy_source(generated, tmp_path)
    controls = data_dir / "source" / "control_totals.csv"
    lines = [line.split(",") for line in controls.read_text().splitlines()]
    for line in lines:
        if line[0] == "contributions.csv":
            line[2] = f"{int(line[2].replace('.', '')) + 1}"
            line[2] = f"{line[2][:-2]}.{line[2][-2:]}"
    controls.write_text("\n".join(",".join(line) for line in lines) + "\n")

    with pytest.raises(DbtError, match="totals_match_from_source_to_gold"):
        pipeline.run(data_dir, generate=False)
    assert query(data_dir, "select status from ops.pipeline_run") == [("FAILED",)]
    assert query(data_dir, "select step_name from ops.pipeline_step where status = 'FAILED'") == [("reconciliation_tests",)]
