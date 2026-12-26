{#
  Join the participant and plan versions in force on the event date.

  These are left joins on purpose. If no version matched, the key would be
  empty and a test would fail. An inner join would silently drop the row.
#}
{% macro join_versions(event, date_column) -%}
    left join {{ ref('dim_participant') }} as participant
        on {{ event }}.participant_id = participant.participant_id
        and {{ event }}.{{ date_column }} >= participant.valid_from
        and {{ event }}.{{ date_column }} < participant.valid_to
    left join {{ ref('dim_plan') }} as plan
        on {{ event }}.plan_id = plan.plan_id
        and {{ event }}.{{ date_column }} >= plan.valid_from
        and {{ event }}.{{ date_column }} < plan.valid_to
{%- endmacro %}
