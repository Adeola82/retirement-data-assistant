with typed as (
    select
        bronze as raw,
        trim(fund_id) as fund_id,
        trim(fund_name) as fund_name,
        trim(asset_class) as asset_class,
        try_cast(risk_level as integer) as risk_level,
        try_cast(expense_ratio as decimal(8, 4)) as expense_ratio,
        _source_file,
        _source_row_number
    from {{ source('bronze', 'funds') }} as bronze
),

checked as (
    select
        *,
        {{ failed_checks([
            check_required(['fund_id', 'fund_name', 'asset_class', 'risk_level', 'expense_ratio']),
            check_numbers(above_zero=['risk_level'], zero_or_more=['expense_ratio']),
        ]) }} as failed_checks
    from typed
)

{{ mark_duplicates('checked', ['fund_id']) }}
