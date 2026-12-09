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
        -- One request window landed on one day. A rerun of the same window
        -- on a later day is a newer snapshot, not more rows for the same one.
        run_id || '@' || cast(ingest_date as varchar) as pull_id,
        ingested_at,
        coalesce(has_more, false) as has_more,
        json_transform(
            json_extract(payload, '$.data'),
            '[{"date":"DATE","open":"DOUBLE","high":"DOUBLE","low":"DOUBLE",'
            || '"close":"DOUBLE","adjustedClose":"DOUBLE","volume":"BIGINT"}]'
        ) as records
    from {{ source('bronze', 'equibles_prices_raw') }}

),

parsed as (

    select
        p.ticker,
        p.run_id,
        p.pull_id,
        p.ingested_at,
        p.has_more,
        r."date" as trade_date,
        r."open" as open_price,
        r."high" as high_price,
        r."low" as low_price,
        r."close" as close_price,
        r."adjustedClose" as adjusted_close,
        r."volume"
    from pages as p, unnest(p.records) as u(r) -- noqa: LT01

),

complete_runs as (

    select
        ticker,
        pull_id,
        min(ingested_at) as run_at
    from parsed
    group by ticker, pull_id
    having bool_or(not has_more)

),

latest as (

    select
        ticker,
        pull_id,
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
    p.pull_id,
    p.ingested_at
from parsed as p
inner join latest as l
    on
        p.ticker = l.ticker
        and p.pull_id = l.pull_id
        and l.rn = 1
