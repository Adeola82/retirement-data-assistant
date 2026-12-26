-- A few bad rows are expected, but many suggest a broken file.
-- Returns any file with more than 1% rejected, or 10% if it has under 1,000 rows.
with sent as (
    {% for file in ['funds', 'plan_history', 'participant_history', 'contributions', 'balances_monthly', 'loan_transactions'] %}
    select '{{ file }}.csv' as source_file, count(*) as row_count from {{ source('bronze', file) }}
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

rejected as (
    select source_file, count(*) as rejected_count
    from {{ ref('quarantined_record') }}
    group by source_file
)

select source_file, row_count, rejected_count
from sent
inner join rejected using (source_file)
where rejected_count > row_count * case when row_count < 1000 then 0.10 else 0.01 end
