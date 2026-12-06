{{
  config(
    materialized='table'
  )
}}

/*
  Silver: current split list from the latest Equibles pull.

  Splits are a current-state list, not a history of announcements. Each row
  says whether the provider already restated the price history for that split.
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
                "effectiveDate":"DATE",
                "numerator":"BIGINT",
                "denominator":"BIGINT",
                "priceHistoryAdjusted":"BOOLEAN"
            }]'
        ) as rows
    from {{ source('bronze', 'equibles_splits_raw') }}

),

parsed as (

    select
        p.ticker,
        p.run_id,
        p.ingested_at,
        p.has_more,
        r."effectiveDate" as effective_date,
        r."numerator" as numerator,
        r."denominator" as denominator,
        r."priceHistoryAdjusted" as price_history_adjusted
    from pages as p, unnest(p.rows) as u(r)

),

latest as (

    select
        ticker,
        max(ingested_at) as run_at
    from parsed
    group by ticker

)

select
    p.ticker,
    p.effective_date,
    p.numerator,
    p.denominator,
    p.price_history_adjusted,
    p.run_id,
    p.ingested_at
from parsed as p
join latest as l
    on l.ticker = p.ticker
    and l.run_at = p.ingested_at
