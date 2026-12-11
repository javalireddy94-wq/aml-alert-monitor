-- Source-to-target reconciliation: finds missing, duplicate and mismatched customers.
with tgt_counts as (
    select customer_id, count(*) as n
    from {{ ref('stg_customers_target') }}
    group by 1
),
tgt_first as (
    select * from {{ ref('stg_customers_target') }}
    qualify row_number() over (partition by customer_id order by customer_id) = 1
)
select
    s.customer_id,
    case
        when t.customer_id is null then 'missing_in_target'
        when c.n > 1 then 'duplicate_in_target'
        when s.risk_rating <> t.risk_rating then 'risk_rating_mismatch'
        else 'match'
    end as recon_status,
    s.risk_rating as source_risk_rating,
    t.risk_rating as target_risk_rating
from {{ ref('stg_customers_source') }} s
left join tgt_first t on s.customer_id = t.customer_id
left join tgt_counts c on s.customer_id = c.customer_id
