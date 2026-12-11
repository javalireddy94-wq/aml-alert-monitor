-- One row per day and feed, with a simple "was it late?" flag.
select
    cast(load_date as date)          as load_date,
    feed_name,
    arrival_ts,
    row_count,
    load_status,
    duplicate_file_flag,
    hour(arrival_ts) >= 6            as is_late
from {{ source('raw', 'raw_feed_log') }}
