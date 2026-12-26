select
    {{ dbt_utils.generate_surrogate_key(['fund_id']) }} as fund_key,
    fund_id,
    fund_name,
    asset_class,
    risk_level,
    expense_ratio
from {{ ref('funds') }}
