{#
  Check a Type 2 table. For each ID, sorted by start date, every version must:
    - start before it ends
    - end on exactly the day the next one starts (later means an overlap,
      earlier means a gap)
    - be marked current only if it is the last, which must end on 9999-12-31
  Returns each version that breaks a rule, with the reason.
#}
{% test history_is_continuous(model, id_column) %}
with versions as (
    select
        {{ id_column }}, valid_from, valid_to, is_current,
        lead(valid_from) over (partition by {{ id_column }} order by valid_from, valid_to) as next_valid_from
    from {{ model }}
),

problems as (
    select
        *,
        case
            when valid_from >= valid_to then 'does not start before it ends'
            when next_valid_from < valid_to then 'overlaps the next version'
            when next_valid_from > valid_to then 'leaves a gap before the next version'
            when next_valid_from is null and valid_to <> date '9999-12-31' then 'last version has ended'
            when is_current is distinct from (next_valid_from is null) then 'wrong current flag'
        end as problem
    from versions
)

select * from problems where problem is not null
{% endtest %}
