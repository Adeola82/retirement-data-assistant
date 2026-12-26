{# Monthly balances with permanent IDs, because version keys change over time. #}
{% macro balances_by_id() %}
    select balance.*, participant_id, plan.plan_id, calendar_date as month_end_date
    from {{ ref('fact_balance_monthly') }} as balance
    inner join {{ ref('dim_participant') }} using (participant_key)
    inner join {{ ref('dim_plan') }} as plan using (plan_key)
    inner join {{ ref('dim_date') }} on month_end_date_key = date_key
{% endmacro %}
