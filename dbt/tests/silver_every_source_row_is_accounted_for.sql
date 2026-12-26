-- Every bronze row must be in silver or in quarantine, and never in both.
-- Returns any row that is missing or appears twice.
{% for file in ['funds', 'plan_history', 'participant_history', 'contributions', 'balances_monthly', 'loan_transactions'] %}
select bronze._source_file, bronze._source_row_number
from {{ source('bronze', file) }} as bronze
left join {{ ref(file) }} as silver on bronze._source_row_number = silver._source_row_number
left join {{ ref('quarantined_record') }} as rejected
    on bronze._source_row_number = rejected.source_row_number and rejected.source_file = '{{ file }}.csv'
where (silver._source_row_number is null) = (rejected.source_row_number is null)
{% if not loop.last %}union all{% endif %}
{% endfor %}
