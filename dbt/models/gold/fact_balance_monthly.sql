select
    {{ dbt_utils.generate_surrogate_key([
        'balance.participant_id', 'balance.plan_id', 'balance.fund_id', 'balance.month_end_date',
    ]) }} as balance_key,
    participant.participant_key,
    plan.plan_key,
    fund.fund_key,
    month_end.date_key as month_end_date_key,
    balance.opening_balance,
    balance.contribution_amount,
    balance.loan_repayment_amount,
    balance.loan_disbursement_amount,
    balance.net_transfer_amount,
    balance.investment_gain_loss,
    balance.closing_balance
from {{ ref('balances_monthly') }} as balance
{{ join_versions('balance', 'month_end_date') }}
left join {{ ref('dim_fund') }} as fund on balance.fund_id = fund.fund_id
left join {{ ref('dim_date') }} as month_end on balance.month_end_date = month_end.calendar_date
