{# Return facts whose date is outside the period of the version they link to. #}
{% test event_falls_within_version(model, column_name, dimension, date_key_column) %}
select fact.*
from {{ model }} as fact
inner join {{ dimension }} as version on fact.{{ column_name }} = version.{{ column_name }}
inner join {{ ref('dim_date') }} as event_date on fact.{{ date_key_column }} = event_date.date_key
where event_date.calendar_date < version.valid_from or event_date.calendar_date >= version.valid_to
{% endtest %}
