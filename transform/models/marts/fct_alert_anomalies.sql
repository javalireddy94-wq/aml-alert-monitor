-- Statistical anomaly detection with SQL window functions.
-- Baseline = average of the previous 28 days (not including today).
-- A day is anomalous when it is more than 3 standard deviations from that baseline.
with stats as (
    select
        alert_date,
        scenario,
        alert_count,
        avg(alert_count) over w     as baseline_avg,
        stddev_samp(alert_count) over w as baseline_sd,
        count(*) over w             as baseline_days
    from {{ ref('fct_daily_alerts') }}
    window w as (
        partition by scenario
        order by alert_date
        rows between 28 preceding and 1 preceding
    )
)
select
    alert_date,
    scenario,
    alert_count,
    round(baseline_avg, 1)                       as baseline_avg,
    round(baseline_sd, 1)                        as baseline_sd,
    round(baseline_avg + 3 * baseline_sd, 1)     as upper_band,
    round(greatest(baseline_avg - 3 * baseline_sd, 0), 1) as lower_band,
    round((alert_count - baseline_avg) / nullif(baseline_sd, 0), 2) as z_score,
    case
        when baseline_days < 14 then 'warming_up'
        when alert_count > baseline_avg + 3 * baseline_sd then 'spike'
        when alert_count < baseline_avg - 3 * baseline_sd then 'drop'
        else 'normal'
    end as anomaly_status
from stats
