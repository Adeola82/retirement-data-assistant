with typed as (
    select
        bronze as raw,
        trim(participant_id) as participant_id,
        try_cast(effective_date as date) as effective_date,
        trim(first_name) as first_name,
        trim(last_name) as last_name,
        try_cast(birth_date as date) as birth_date,
        try_cast(hire_date as date) as hire_date,
        try_cast(termination_date as date) as termination_date,
        trim(employment_status) as employment_status,
        trim(street_address) as street_address,
        trim(city) as city,
        trim(state_code) as state_code,
        trim(postal_code) as postal_code,
        {{ to_money('annual_salary') }} as annual_salary,
        trim(plan_id) as plan_id,
        _source_file,
        _source_row_number
    from {{ source('bronze', 'participant_history') }} as bronze
),

known_plans as (
    select distinct plan_id as known_plan_id from {{ ref('plan_history') }}
),

checked as (
    select
        typed.*,
        {{ failed_checks([
            check_required([
                'participant_id', 'effective_date', 'first_name', 'last_name', 'birth_date', 'hire_date',
                'employment_status', 'street_address', 'city', 'state_code', 'postal_code', 'annual_salary', 'plan_id',
            ]),
            check_dates(['effective_date', 'birth_date', 'hire_date', 'termination_date']),
            check_numbers(above_zero=['annual_salary']),
            check_rule('INVALID_BIRTH_DATE', 'birth_date >= hire_date', 'Birth date is not before the hire date'),
            check_rule('UNKNOWN_PLAN', 'not ' ~ is_blank('plan_id') ~ ' and known_plan_id is null', 'Plan does not exist'),
        ]) }} as failed_checks
    from typed
    left join known_plans on typed.plan_id = known_plan_id
)

{{ mark_duplicates('checked', ['participant_id', 'effective_date']) }}
