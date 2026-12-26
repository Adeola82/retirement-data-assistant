select
    {{ dbt_utils.generate_surrogate_key(['plan_id', 'effective_date']) }} as plan_key,
    plan_id,
    plan_name,
    sponsor_name,
    plan_type,
    employer_match_rate,
    match_limit_rate,
    {{ history_columns() }}
from {{ ref('plan_history') }}
window history as (partition by plan_id order by effective_date)
