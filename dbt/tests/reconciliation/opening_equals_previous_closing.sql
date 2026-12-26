-- Money must not appear or vanish between months. A missing month counts as
-- zero, so a balance that suddenly disappears is also returned. The first
-- month has nothing before it and is not checked.
with balances as ({{ balances_by_id() }}),

previous_month as (
    select
        participant_id, plan_id, fund_key, closing_balance,
        last_day(month_end_date + interval 1 day) as month_end_date
    from balances
    where month_end_date < date '{{ var("period_end") }}'
)

select
    participant_id, plan_id, fund_key, month_end_date,
    previous_month.closing_balance as previous_closing, balances.opening_balance
from balances
full join previous_month using (participant_id, plan_id, fund_key, month_end_date)
where coalesce(balances.opening_balance, 0) <> coalesce(previous_month.closing_balance, 0)
    and month_end_date > last_day(date '{{ var("period_start") }}')
