-- opening + contributions + loan repayments - loan payouts + transfers + gain = closing
select *
from {{ ref('fact_balance_monthly') }}
where opening_balance + contribution_amount + loan_repayment_amount - loan_disbursement_amount
    + net_transfer_amount + investment_gain_loss <> closing_balance
