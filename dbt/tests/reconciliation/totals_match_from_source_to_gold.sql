{#
  For each file, follow the row count and the money through the warehouse:

    what the sender says it sent = bronze = gold + quarantine

  Each entry is: file, gold table, amount column in the file and in gold.
  Amounts that cannot be read, such as "abc", count as zero everywhere.
  Returns each file that does not match.
#}
{%- set files = [
    ('funds', 'dim_fund', none),
    ('plan_history', 'dim_plan', none),
    ('participant_history', 'dim_participant', none),
    ('contributions', 'fact_contribution', 'contribution_amount'),
    ('balances_monthly', 'fact_balance_monthly', 'closing_balance'),
    ('loan_transactions', 'fact_loan_transaction', 'transaction_amount'),
] -%}

with totals as (
    {% for file, gold_table, amount in files %}
    select
        '{{ file }}.csv' as file_name,
        sent.row_count::bigint as sent_rows,
        (select count(*) from {{ source('bronze', file) }}) as bronze_rows,
        (select count(*) from {{ ref(gold_table) }}) as gold_rows,
        (select count(*) from {{ ref('quarantined_record') }} where source_file = '{{ file }}.csv') as rejected_rows,
        {% if amount %}
        sent.total_amount::decimal(38, 2) as sent_amount,
        (select sum({{ to_money(amount) }}) from {{ source('bronze', file) }}) as bronze_amount,
        (select sum({{ amount }}) from {{ ref(gold_table) }}) as gold_amount,
        (
            select coalesce(sum(amount), 0) from {{ ref('quarantined_record') }} where source_file = '{{ file }}.csv'
        ) as rejected_amount
        {% else %}
        0 as sent_amount, 0 as bronze_amount, 0 as gold_amount, 0 as rejected_amount
        {% endif %}
    from (select 1)
    left join {{ source('bronze', 'control_totals') }} as sent on sent.file_name = '{{ file }}.csv'
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select * from totals
where sent_rows is distinct from bronze_rows
    or bronze_rows is distinct from gold_rows + rejected_rows
    or sent_amount is distinct from bronze_amount
    or bronze_amount is distinct from gold_amount + rejected_amount
