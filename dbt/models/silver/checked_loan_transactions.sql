with typed as (
    select
        bronze as raw,
        trim(loan_transaction_id) as loan_transaction_id,
        nullif(trim(loan_id), '') as loan_id,
        nullif(trim(participant_id), '') as participant_id,
        nullif(trim(plan_id), '') as plan_id,
        try_cast(transaction_date as date) as transaction_date,
        trim(transaction_type) as transaction_type,
        {{ to_money('transaction_amount') }} as transaction_amount,
        {{ to_money('principal_amount') }} as principal_amount,
        {{ to_money('interest_amount') }} as interest_amount,
        {{ to_money('outstanding_principal') }} as outstanding_principal,
        try_cast(annual_interest_rate as decimal(8, 4)) as annual_interest_rate,
        try_cast(loan_term_months as integer) as loan_term_months,
        _source_file,
        _source_row_number
    from {{ source('bronze', 'loan_transactions') }} as bronze
),

known_participants as (
    select distinct participant_id as known_participant_id from {{ ref('participant_history') }}
),

known_plans as (
    select distinct plan_id as known_plan_id from {{ ref('plan_history') }}
),

checked_alone as (
    select
        typed.*,
        {{ failed_checks([
            check_required([
                'loan_transaction_id', 'loan_id', 'participant_id', 'plan_id', 'transaction_date', 'transaction_type',
                'transaction_amount', 'principal_amount', 'interest_amount', 'outstanding_principal',
                'annual_interest_rate', 'loan_term_months',
            ]),
            check_dates(['transaction_date'], in_period=['transaction_date']),
            check_numbers(
                above_zero=['transaction_amount', 'loan_term_months'],
                zero_or_more=['principal_amount', 'interest_amount', 'outstanding_principal', 'annual_interest_rate']
            ),
            check_version(
                'UNKNOWN_PARTICIPANT', 'Participant', 'typed.participant_id',
                'known_participant_id', 'participant.participant_id', 'transaction_date'
            ),
            check_version('UNKNOWN_PLAN', 'Plan', 'typed.plan_id', 'known_plan_id', 'plan.plan_id', 'transaction_date'),
        ]) }} as failed_checks
    from typed
    left join known_participants on typed.participant_id = known_participant_id
    left join known_plans on typed.plan_id = known_plan_id
    asof left join {{ ref('participant_history') }} as participant
        on typed.participant_id = participant.participant_id and typed.transaction_date >= participant.effective_date
    asof left join {{ ref('plan_history') }} as plan
        on typed.plan_id = plan.plan_id and typed.transaction_date >= plan.effective_date
),

-- A repayment needs a valid payout, so payouts have to be checked first.
paid_out_loans as (
    select distinct loan_id as known_loan_id, participant_id as borrower_id
    from checked_alone
    where transaction_type = 'DISBURSEMENT' and len(failed_checks) = 0
),

checked as (
    select
        checked_alone.* exclude (failed_checks),
        list_concat(
            failed_checks,
            {{ failed_checks([
                check_rule(
                    'UNKNOWN_LOAN',
                    "transaction_type <> 'DISBURSEMENT' and loan_id is not null and known_loan_id is null",
                    'No valid payout exists for this loan and participant'
                ),
            ]) }}
        ) as failed_checks
    from checked_alone
    left join paid_out_loans on loan_id = known_loan_id and participant_id = borrower_id
)

{{ mark_duplicates('checked', ['loan_transaction_id']) }}
