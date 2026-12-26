-- Follow every key back to its dimension. The result must be exactly silver,
-- which proves that no row was lost, repeated, changed or linked wrongly.
{% set gold %}
    select contribution_id, participant_id, plan.plan_id, fund_id, calendar_date, contribution_source, contribution_amount
    from {{ ref('fact_contribution') }}
    inner join {{ ref('dim_participant') }} using (participant_key)
    inner join {{ ref('dim_plan') }} as plan using (plan_key)
    inner join {{ ref('dim_fund') }} using (fund_key)
    inner join {{ ref('dim_date') }} on pay_date_key = date_key
{% endset %}
{% set silver %}
    select contribution_id, participant_id, plan_id, fund_id, pay_date, contribution_source, contribution_amount
    from {{ ref('contributions') }}
{% endset %}
{{ rows_that_differ(gold, silver) }}
