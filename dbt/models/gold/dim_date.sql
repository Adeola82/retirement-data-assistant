with days as (
    select unnest(generate_series(
        date '{{ var("period_start") }}', date '{{ var("period_end") }}', interval 1 day
    ))::date as calendar_date
)

select
    strftime(calendar_date, '%Y%m%d')::integer as date_key,
    calendar_date,
    year(calendar_date)::integer as year_number,
    quarter(calendar_date)::integer as quarter_number,
    month(calendar_date)::integer as month_number,
    day(calendar_date)::integer as day_of_month,
    monthname(calendar_date) as month_name,
    dayname(calendar_date) as day_name,
    isodow(calendar_date) >= 6 as is_weekend,
    calendar_date = last_day(calendar_date) as is_month_end
from days
