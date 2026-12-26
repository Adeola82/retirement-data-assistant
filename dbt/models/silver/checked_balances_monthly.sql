{%- set zero_or_more = [
    'opening_balance', 'contribution_amount', 'loan_repayment_amount', 'loan_disbursement_amount', 'closing_balance',
] -%}
{%- set any_number = ['net_transfer_amount', 'investment_gain_loss'] -%}

with typed as (
    select
        bronze as raw,
        nullif(trim(participant_id), '') as participant_id,
        nullif(trim(plan_id), '') as plan_id,
        nullif(trim(fund_id), '') as fund_id,
        try_cast(month_end_date as date) as month_end_date,
        {{ to_money('opening_balance') }} as opening_balance,
        {{ to_money('contribution_amount') }} as contribution_amount,
        {{ to_money('loan_repayment_amount') }} as loan_repayment_amount,
        {{ to_money('loan_disbursement_amount') }} as loan_disbursement_amount,
        {{ to_money('net_transfer_amount') }} as net_transfer_amount,
        {{ to_money('investment_gain_loss') }} as investment_gain_loss,
        {{ to_money('closing_balance') }} as closing_balance,
        _source_file,
        _source_row_number
    from {{ source('bronze', 'balances_monthly') }} as bronze
),

known_participants as (
    select distinct participant_id as known_participant_id from {{ ref('participant_history') }}
),

known_plans as (
    select distinct plan_id as known_plan_id from {{ ref('plan_history') }}
),

-- PLAN_MISMATCH is not checked here: in a plan-change month, the old plan
-- correctly has one last row showing the money moving out.
checked as (
    select
        typed.*,
        {{ failed_checks([
            check_required(['participant_id', 'plan_id', 'fund_id', 'month_end_date'] + zero_or_more + any_number),
            check_dates(['month_end_date'], in_period=['month_end_date'], month_end=['month_end_date']),
            check_numbers(zero_or_more=zero_or_more, any_number=any_number),
            check_version(
                'UNKNOWN_PARTICIPANT', 'Participant', 'typed.participant_id',
                'known_participant_id', 'participant.participant_id', 'month_end_date'
            ),
            check_version('UNKNOWN_PLAN', 'Plan', 'typed.plan_id', 'known_plan_id', 'plan.plan_id', 'month_end_date'),
            check_rule('UNKNOWN_FUND', 'typed.fund_id is not null and fund.fund_id is null', 'Fund does not exist'),
            check_rule(
                'BALANCE_DOES_NOT_ADD_UP',
                'opening_balance + contribution_amount + loan_repayment_amount - loan_disbursement_amount'
                ~ ' + net_transfer_amount + investment_gain_loss <> closing_balance',
                'Closing balance does not equal the opening balance plus the movements'
            ),
        ]) }} as failed_checks
    from typed
    left join known_participants on typed.participant_id = known_participant_id
    left join known_plans on typed.plan_id = known_plan_id
    left join {{ ref('funds') }} as fund on typed.fund_id = fund.fund_id
    asof left join {{ ref('participant_history') }} as participant
        on typed.participant_id = participant.participant_id and typed.month_end_date >= participant.effective_date
    asof left join {{ ref('plan_history') }} as plan
        on typed.plan_id = plan.plan_id and typed.month_end_date >= plan.effective_date
)

{{ mark_duplicates('checked', ['participant_id', 'plan_id', 'fund_id', 'month_end_date']) }}
