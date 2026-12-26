-- Contributions in a month must equal the contributions shown in the balance,
-- for each participant, plan and fund.
with balances as ({{ balances_by_id() }}),

contributions as (
    select
        participant_id, plan.plan_id, fund_key, last_day(calendar_date) as month_end_date,
        sum(contribution_amount) as contributed
    from {{ ref('fact_contribution') }}
    inner join {{ ref('dim_participant') }} using (participant_key)
    inner join {{ ref('dim_plan') }} as plan using (plan_key)
    inner join {{ ref('dim_date') }} on pay_date_key = date_key
    group by all
)

select participant_id, plan_id, fund_key, month_end_date, contributed, contribution_amount
from contributions
full join balances using (participant_id, plan_id, fund_key, month_end_date)
where coalesce(contributed, 0) <> coalesce(contribution_amount, 0)
