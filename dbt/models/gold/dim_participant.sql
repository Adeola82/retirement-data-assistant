select
    {{ dbt_utils.generate_surrogate_key(['participant_id', 'effective_date']) }} as participant_key,
    participant_id,
    first_name,
    last_name,
    birth_date,
    hire_date,
    termination_date,
    employment_status,
    street_address,
    city,
    state_code,
    postal_code,
    annual_salary,
    plan_id,
    {{ history_columns() }}
from {{ ref('participant_history') }}
window history as (partition by participant_id order by effective_date)
