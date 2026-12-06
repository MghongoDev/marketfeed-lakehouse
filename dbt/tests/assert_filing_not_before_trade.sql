select
    natural_key,
    filing_date
from {{ ref('stg_insider_transactions') }}
where filing_date < transaction_date
