select
    contribution.contribution_id,
    participant.participant_key,
    plan.plan_key,
    fund.fund_key,
    pay_date.date_key as pay_date_key,
    contribution.contribution_source,
    contribution.contribution_amount
from {{ ref('contributions') }} as contribution
{{ join_versions('contribution', 'pay_date') }}
left join {{ ref('dim_fund') }} as fund on contribution.fund_id = fund.fund_id
left join {{ ref('dim_date') }} as pay_date on contribution.pay_date = pay_date.calendar_date
