select
    natural_key,
    filing_date,
    entry_date
from {{ ref('price_vs_insider_activity') }}
where entry_date <= filing_date
