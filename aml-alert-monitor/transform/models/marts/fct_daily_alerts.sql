-- Total alerts per day and scenario, across business units.
select
    alert_date,
    scenario,
    sum(alert_count) as alert_count
from {{ ref('stg_alerts') }}
group by 1, 2
