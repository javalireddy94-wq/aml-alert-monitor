-- One row per day, scenario and business unit.
select
    cast(alert_date as date)  as alert_date,
    scenario,
    business_unit,
    cast(alert_count as integer) as alert_count
from {{ source('raw', 'raw_alerts') }}
