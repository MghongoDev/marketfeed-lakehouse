{{
  config(
    materialized='table'
  )
}}

/*
  Gold: monthly insider net value beside the macro series known at that time.

  FRED observations are monthly or quarterly, so the join takes the latest
  observation on or before the insider month. Later revisions are not visible
  to this mart.
*/

with monthly as (

    select
        ticker,
        cast(date_trunc('month', first_seen_filing_date) as date) as month_start,
        sum(
            case
                when upper(transaction_code) = 'P' then trade_value
                when upper(transaction_code) = 'S' then -trade_value
                else 0
            end
        ) as net_value,
        count(*) as transaction_count
    from {{ ref('stg_insider_transactions') }}
    where is_open_market_trade
    group by ticker, month_start

),

macro as (

    select
        observation_date,
        max(case when series_id = 'FEDFUNDS' then value end) as fed_funds_rate,
        max(case when series_id = 'CPIAUCSL' then value end) as cpi,
        max(case when series_id = 'UNRATE' then value end) as unemployment_rate,
        max(case when series_id = 'GDP' then value end) as gdp
    from {{ ref('stg_macro_indicators') }}
    group by observation_date

)

select
    m.ticker,
    m.month_start,
    m.net_value,
    m.transaction_count,
    mc.fed_funds_rate,
    mc.cpi,
    mc.unemployment_rate,
    mc.gdp,
    mc.observation_date as macro_observation_date
from monthly as m
left join macro as mc
    on mc.observation_date = (
        select max(macro_dates.observation_date)
        from macro as macro_dates
        where macro_dates.observation_date <= m.month_start
    )
order by m.ticker, m.month_start
