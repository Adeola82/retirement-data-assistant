{#
  Use the layer name exactly as written: gold, not main_gold.
  By default dbt puts the connection's own schema name in front.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ (custom_schema_name or target.schema) | trim }}
{%- endmacro %}
