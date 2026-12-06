{{
  config(
    materialized='table'
  )
}}

/*
  Silver: split-adjusted Equibles prices.

  A new dividend restates older adjustedClose values, so this model takes the
  whole series from the latest complete pull. It never stitches pages from
  different pulls together.
*/

with pages as (

    select
        ticker,
        run_id,
        ingested_at,
        coalesce(has_more, false) as has_more,
        json_transform(
            payload::json -> '$.data',
            '[{
                "date":"DATE",
                "open":"DOUBLE",
                "high":"DOUBLE",
                "low":"DOUBLE",
                "close":"DOUBLE",
                "adjustedClose":"DOUBLE",
                "volume":"BIGINT"
            }]'
        ) as rows
    from {{ source('bronze', 'equibles_prices_raw') }}

),

parsed as (

    select
        p.ticker,
        p.run_id,
        p.ingested_at,
        p.has_more,
        r."date" as trade_date,
        r."open" as open_price,
        r."high" as high_price,
        r."low" as low_price,
        r."close" as close_price,
        r."adjustedClose" as adjusted_close,
        r."volume" as volume
    from pages as p, unnest(p.rows) as u(r)

),

complete_runs as (

    select
        ticker,
        run_id,
        min(ingested_at) as run_at
    from parsed
    group by ticker, run_id
    having bool_or(not has_more)

),

latest as (

    select
        ticker,
        run_id,
        row_number() over (partition by ticker order by run_at desc) as rn
    from complete_runs

)

select
    p.ticker,
    p.trade_date,
    p.open_price,
    p.high_price,
    p.low_price,
    p.close_price,
    p.adjusted_close,
    p.volume,
    p.run_id,
    p.ingested_at
from parsed as p
join latest as l
    on l.ticker = p.ticker
    and l.run_id = p.run_id
    and l.rn = 1
