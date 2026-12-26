select
    loan.loan_transaction_id,
    loan.loan_id,
    participant.participant_key,
    plan.plan_key,
    transaction_date.date_key as transaction_date_key,
    loan.transaction_type,
    loan.transaction_amount,
    loan.principal_amount,
    loan.interest_amount,
    loan.outstanding_principal,
    loan.annual_interest_rate,
    loan.loan_term_months
from {{ ref('loan_transactions') }} as loan
{{ join_versions('loan', 'transaction_date') }}
left join {{ ref('dim_date') }} as transaction_date on loan.transaction_date = transaction_date.calendar_date
