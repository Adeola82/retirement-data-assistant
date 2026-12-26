{#
  Turn effective dates into periods for a Type 2 table.

  valid_from is included and valid_to is not, so one version ends on exactly
  the day the next one starts. The latest version ends on 9999-12-31, which
  means "still in force" and keeps date comparisons simple.
#}
{% macro history_columns() -%}
    effective_date as valid_from,
    lead(effective_date, 1, date '9999-12-31') over history as valid_to,
    lead(effective_date) over history is null as is_current
{%- endmacro %}
