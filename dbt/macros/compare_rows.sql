{# Return every row found in only one of two queries. Repeated rows count. #}
{% macro rows_that_differ(first, second) %}
(select 'only in first' as found, * from ({{ first }} except all {{ second }}))
union all
(select 'only in second' as found, * from ({{ second }} except all {{ first }}))
{% endmacro %}
