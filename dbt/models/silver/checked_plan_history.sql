with typed as (
    select
        bronze as raw,
        trim(plan_id) as plan_id,
        try_cast(effective_date as date) as effective_date,
        trim(plan_name) as plan_name,
        trim(sponsor_name) as sponsor_name,
        trim(plan_type) as plan_type,
        try_cast(employer_match_rate as decimal(8, 4)) as employer_match_rate,
        try_cast(match_limit_rate as decimal(8, 4)) as match_limit_rate,
        _source_file,
        _source_row_number
    from {{ source('bronze', 'plan_history') }} as bronze
),

checked as (
    select
        *,
        {{ failed_checks([
            check_required([
                'plan_id', 'effective_date', 'plan_name', 'sponsor_name', 'plan_type',
                'employer_match_rate', 'match_limit_rate',
            ]),
            check_dates(['effective_date']),
            check_numbers(zero_or_more=['employer_match_rate', 'match_limit_rate']),
        ]) }} as failed_checks
    from typed
)

{{ mark_duplicates('checked', ['plan_id', 'effective_date']) }}
