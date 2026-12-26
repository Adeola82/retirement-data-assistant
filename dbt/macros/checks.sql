{#
  Building blocks for checking rows.

  Every checked_ model follows the same pattern:
    1. `typed` converts text to real types. A value that cannot be converted
       becomes empty, and the original row is kept in `raw`.
    2. `failed_checks` lists every rule the row breaks, in a fixed order.
       The first one becomes the reason code in quarantine.
    3. `mark_duplicates` flags repeats among rows that are otherwise valid,
       so the first valid row is the one that is kept.
#}

{# True when the original value is empty or only spaces. #}
{% macro is_blank(column) -%}
    coalesce(trim(raw.{{ column }}), '') = ''
{%- endmacro %}

{# Dollars and cents. Anything finer than a cent is refused, not rounded. #}
{% macro to_money(column) -%}
    case when try_cast({{ column }} as decimal(28, 8)) = try_cast({{ column }} as decimal(18, 2))
        then try_cast({{ column }} as decimal(18, 2)) end
{%- endmacro %}

{% macro failure(code, detail) -%}
    {'code': '{{ code }}', 'detail': {{ detail }}}
{%- endmacro %}

{# Turn a list of checks into a list of failures, dropping those that passed. #}
{% macro failed_checks(checks) -%}
    list_filter([
        {{ checks | join(',\n        ') }}
    ], lambda failure: failure is not null)
{%- endmacro %}

{# Name each faulty column and show the value received. #}
{% macro list_faults(faults) -%}
    array_to_string([
        {%- for column, condition in faults %}
        case when {{ condition }} then '{{ column }} (' || coalesce(raw.{{ column }}, 'empty') || ')' end
        {%- if not loop.last %},{% endif %}
        {%- endfor %}
    ], ', ')
{%- endmacro %}

{% macro check_faults(code, message, faults) -%}
    case when {% for column, condition in faults %}({{ condition }}){% if not loop.last %} or {% endif %}{% endfor %}
        then {{ failure(code, "'" ~ message ~ ": ' || " ~ list_faults(faults)) }} end
{%- endmacro %}

{% macro check_required(columns) -%}
    {%- set faults = [] -%}
    {%- for column in columns %}{% do faults.append((column, is_blank(column))) %}{% endfor -%}
    {{ check_faults('MISSING_REQUIRED_VALUE', 'Required value is missing', faults) }}
{%- endmacro %}

{# `in_period` dates must also fall inside the years this warehouse covers. #}
{% macro check_dates(columns, in_period=[], month_end=[]) -%}
    {%- set faults = [] -%}
    {%- for column in columns -%}
        {%- set condition = 'not ' ~ is_blank(column) ~ ' and (' ~ column ~ ' is null' -%}
        {%- if column in in_period -%}
            {%- set condition = condition ~ " or " ~ column ~ " not between date '" ~ var('period_start') ~ "' and date '" ~ var('period_end') ~ "'" -%}
        {%- endif -%}
        {%- if column in month_end -%}
            {%- set condition = condition ~ ' or ' ~ column ~ ' <> last_day(' ~ column ~ ')' -%}
        {%- endif -%}
        {%- do faults.append((column, condition ~ ')')) -%}
    {%- endfor -%}
    {{ check_faults('INVALID_DATE', 'Date is not valid here', faults) }}
{%- endmacro %}

{% macro check_numbers(above_zero=[], zero_or_more=[], any_number=[]) -%}
    {%- set faults = [] -%}
    {%- for columns, limit in [(above_zero, '<= 0'), (zero_or_more, '< 0'), (any_number, none)] -%}
        {%- for column in columns -%}
            {%- set too_low = ' or ' ~ column ~ ' ' ~ limit if limit else '' -%}
            {%- do faults.append((column, 'not ' ~ is_blank(column) ~ ' and (' ~ column ~ ' is null' ~ too_low ~ ')')) -%}
        {%- endfor -%}
    {%- endfor -%}
    {{ check_faults('INVALID_AMOUNT', 'Number is not valid here', faults) }}
{%- endmacro %}

{% macro check_rule(code, condition, message) -%}
    case when {{ condition }} then {{ failure(code, "'" ~ message ~ "'") }} end
{%- endmacro %}

{#
  A participant or plan must exist, and its history must have started by the
  event date. `known` is the ID found in the list of all IDs; `version` is the
  ID found in the version for that date.
#}
{% macro check_version(code, name, column, known, version, date_column) -%}
    case
        when {{ column }} is not null and {{ known }} is null
            then {{ failure(code, "'" ~ name ~ " does not exist: ' || " ~ column) }}
        when {{ column }} is not null and {{ version }} is null
            and {{ date_column }} between date '{{ var('period_start') }}' and date '{{ var('period_end') }}'
            then {{ failure(code, "'" ~ name ~ " has no record on this date: ' || " ~ column) }}
    end
{%- endmacro %}

{# Final step of a checked_ model: flag every repeat after the first valid row. #}
{% macro mark_duplicates(relation, key_columns) %}
select
    * exclude (raw, failed_checks),
    case
        when len(failed_checks) = 0 and row_number() over (
            partition by {{ key_columns | join(', ') }}, len(failed_checks) = 0
            order by _source_row_number
        ) > 1
            then [{{ failure('DUPLICATE_RECORD', "'An earlier valid row has the same " ~ key_columns | join(' + ') ~ "'") }}]
        else failed_checks
    end as failed_checks
from {{ relation }}
{% endmacro %}

{# A silver table is every checked row with nothing wrong. #}
{% macro valid_rows(checked_model) %}
select * exclude (failed_checks)
from {{ ref(checked_model) }}
where len(failed_checks) = 0
{% endmacro %}
