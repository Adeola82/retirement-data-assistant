{#
  Collect the rejected rows from every checked_ model.
  Each entry is: file (without .csv), business ID, amount used for totals.
#}
{%- set files = [
    ('funds', 'fund_id', 'null'),
    ('plan_history', "concat_ws(' | ', plan_id, effective_date)", 'null'),
    ('participant_history', "concat_ws(' | ', participant_id, effective_date)", 'null'),
    ('contributions', 'contribution_id', 'contribution_amount'),
    ('balances_monthly', "concat_ws(' | ', participant_id, plan_id, fund_id, month_end_date)", 'closing_balance'),
    ('loan_transactions', 'loan_transaction_id', 'transaction_amount'),
] -%}

{% for file, record_id, amount in files %}
select
    checked._source_file || ':' || checked._source_row_number as quarantine_key,
    checked._source_file as source_file,
    checked._source_row_number as source_row_number,
    checked.record_id,
    checked.failed_checks[1].code as reason_code,
    array_to_string(list_transform(checked.failed_checks, lambda failure: failure.detail), '; ') as reason_detail,
    checked.amount,
    -- The original text of each column, before any conversion.
    to_json({
        {%- for column in adapter.get_columns_in_relation(source('bronze', file)) if not column.name.startswith('_') %}
        '{{ column.name }}': bronze.{{ column.name }}{% if not loop.last %},{% endif %}
        {%- endfor %}
    })::varchar as raw_record,
    bronze._run_id as run_id,
    timestamp '{{ run_started_at.strftime("%Y-%m-%d %H:%M:%S") }}' as quarantined_at
from (
    select
        _source_file, _source_row_number, failed_checks,
        {{ record_id }} as record_id,
        cast({{ amount }} as decimal(18, 2)) as amount
    from {{ ref('checked_' ~ file) }}
    where len(failed_checks) > 0
) as checked
inner join {{ source('bronze', file) }} as bronze
    on checked._source_row_number = bronze._source_row_number
{% if not loop.last %}union all{% endif %}
{% endfor %}
