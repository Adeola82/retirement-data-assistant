-- Follow every key back to its dimension. The result must be exactly silver,
-- which proves that no row was lost, repeated, changed or linked wrongly.
{% set details = 'transaction_type, transaction_amount, principal_amount, interest_amount, outstanding_principal, annual_interest_rate, loan_term_months' %}
{% set gold %}
    select loan_transaction_id, loan_id, participant_id, plan.plan_id, calendar_date, {{ details }}
    from {{ ref('fact_loan_transaction') }}
    inner join {{ ref('dim_participant') }} using (participant_key)
    inner join {{ ref('dim_plan') }} as plan using (plan_key)
    inner join {{ ref('dim_date') }} on transaction_date_key = date_key
{% endset %}
{% set silver %}
    select loan_transaction_id, loan_id, participant_id, plan_id, transaction_date, {{ details }}
    from {{ ref('loan_transactions') }}
{% endset %}
{{ rows_that_differ(gold, silver) }}
