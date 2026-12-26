-- Loan payouts and repayments in a month must equal those shown in the
-- balance, for each participant and plan. Loans are not split by fund.
with balances as (
    select
        participant_id, plan_id, month_end_date,
        sum(loan_disbursement_amount) as balance_paid_out,
        sum(loan_repayment_amount) as balance_repaid
    from ({{ balances_by_id() }})
    group by all
),

loans as (
    select
        participant_id, plan.plan_id, last_day(calendar_date) as month_end_date,
        sum(case when transaction_type = 'DISBURSEMENT' then transaction_amount else 0 end) as paid_out,
        sum(case when transaction_type = 'REPAYMENT' then transaction_amount else 0 end) as repaid
    from {{ ref('fact_loan_transaction') }}
    inner join {{ ref('dim_participant') }} using (participant_key)
    inner join {{ ref('dim_plan') }} as plan using (plan_key)
    inner join {{ ref('dim_date') }} on transaction_date_key = date_key
    group by all
)

select participant_id, plan_id, month_end_date, paid_out, balance_paid_out, repaid, balance_repaid
from loans
full join balances using (participant_id, plan_id, month_end_date)
where coalesce(paid_out, 0) <> coalesce(balance_paid_out, 0)
    or coalesce(repaid, 0) <> coalesce(balance_repaid, 0)
