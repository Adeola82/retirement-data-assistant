-- Follow every key back to its dimension. The result must be exactly silver,
-- which proves that no row was lost, repeated, changed or linked wrongly.
{% set amounts = 'opening_balance, contribution_amount, loan_repayment_amount, loan_disbursement_amount, net_transfer_amount, investment_gain_loss, closing_balance' %}
{% set gold %}
    select participant_id, plan.plan_id, fund_id, calendar_date, {{ amounts }}
    from {{ ref('fact_balance_monthly') }}
    inner join {{ ref('dim_participant') }} using (participant_key)
    inner join {{ ref('dim_plan') }} as plan using (plan_key)
    inner join {{ ref('dim_fund') }} using (fund_key)
    inner join {{ ref('dim_date') }} on month_end_date_key = date_key
{% endset %}
{% set silver %}
    select participant_id, plan_id, fund_id, month_end_date, {{ amounts }}
    from {{ ref('balances_monthly') }}
{% endset %}
{{ rows_that_differ(gold, silver) }}
