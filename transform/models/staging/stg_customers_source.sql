select customer_id, full_name, country, risk_rating, is_active
from {{ source('raw', 'raw_customers_source') }}
