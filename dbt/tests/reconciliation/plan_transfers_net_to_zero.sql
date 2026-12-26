-- When someone changes plan, what leaves the old plan must arrive in the new one.
with balances as ({{ balances_by_id() }})

select participant_id, fund_key, month_end_date, sum(net_transfer_amount) as difference
from balances
group by participant_id, fund_key, month_end_date
having sum(net_transfer_amount) <> 0
