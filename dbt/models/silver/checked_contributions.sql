with typed as (
    select
        bronze as raw,
        trim(contribution_id) as contribution_id,
        nullif(trim(participant_id), '') as participant_id,
        nullif(trim(plan_id), '') as plan_id,
        nullif(trim(fund_id), '') as fund_id,
        try_cast(pay_date as date) as pay_date,
        trim(contribution_source) as contribution_source,
        {{ to_money('contribution_amount') }} as contribution_amount,
        _source_file,
        _source_row_number
    from {{ source('bronze', 'contributions') }} as bronze
),

known_participants as (
    select distinct participant_id as known_participant_id from {{ ref('participant_history') }}
),

known_plans as (
    select distinct plan_id as known_plan_id from {{ ref('plan_history') }}
),

-- An "asof" join finds the latest version that started on or before the date.
checked as (
    select
        typed.*,
        {{ failed_checks([
            check_required([
                'contribution_id', 'participant_id', 'plan_id', 'fund_id', 'pay_date',
                'contribution_source', 'contribution_amount',
            ]),
            check_dates(['pay_date'], in_period=['pay_date']),
            check_numbers(above_zero=['contribution_amount']),
            check_version(
                'UNKNOWN_PARTICIPANT', 'Participant', 'typed.participant_id',
                'known_participant_id', 'participant.participant_id', 'pay_date'
            ),
            check_version('UNKNOWN_PLAN', 'Plan', 'typed.plan_id', 'known_plan_id', 'plan.plan_id', 'pay_date'),
            check_rule('UNKNOWN_FUND', 'typed.fund_id is not null and fund.fund_id is null', 'Fund does not exist'),
            check_rule(
                'PLAN_MISMATCH', 'known_plan_id is not null and participant.plan_id <> typed.plan_id',
                'Participant was not in this plan on the pay date'
            ),
        ]) }} as failed_checks
    from typed
    left join known_participants on typed.participant_id = known_participant_id
    left join known_plans on typed.plan_id = known_plan_id
    left join {{ ref('funds') }} as fund on typed.fund_id = fund.fund_id
    asof left join {{ ref('participant_history') }} as participant
        on typed.participant_id = participant.participant_id and typed.pay_date >= participant.effective_date
    asof left join {{ ref('plan_history') }} as plan
        on typed.plan_id = plan.plan_id and typed.pay_date >= plan.effective_date
)

{{ mark_duplicates('checked', ['contribution_id']) }}
