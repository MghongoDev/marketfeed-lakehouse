select
    p.natural_key,
    p.ticker,
    p.entry_date
from {{ ref('price_vs_insider_activity') }} as p
where p.return_1d is not null
  and not exists (
      select 1
      from {{ ref('stg_equibles_prices') }} as px
      where px.ticker = p.ticker
        and px.trade_date > p.entry_date
  )
