select
    ticker,
    filing_date,
    return_1d,
    return_5d,
    return_20d
from {{ ref('price_vs_insider_activity') }}
where split_unadjusted
  and (
      return_1d is not null
      or return_5d is not null
      or return_20d is not null
  )
