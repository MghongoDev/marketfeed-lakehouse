{{
  config(
    materialized='table'
  )
}}

/*
  Gold: weekly open-market insider activity by ticker.

  Net value excludes nothing by default. The two 10b5-1 columns treat a null
  flag as not a 10b5-1 trade, since the flag was only recorded from April 2023.
*/

with events as (

    select
        ticker,
        natural_key,
        transaction_date,
        cast(date_trunc('week', transaction_date) as date) as week_start,
        insider_name,
        upper(transaction_code) as transaction_code,
        coalesce(is_rule_10b5_1, false) as is_rule_10b5_1,
        trade_value
    from {{ ref('stg_insider_transactions') }}
    where is_open_market_trade

),

weekly as (

    select
        ticker,
        week_start,
        sum(case when transaction_code = 'P' then trade_value else 0 end) as buy_value,
        sum(case when transaction_code = 'S' then trade_value else 0 end) as sell_value,
        sum(
            case
                when transaction_code = 'P' then trade_value
                when transaction_code = 'S' then -trade_value
                else 0
            end
        ) as net_value,
        count(distinct case when transaction_code = 'P' then insider_name end) as distinct_buyers,
        count(distinct case when transaction_code = 'S' then insider_name end) as distinct_sellers,
        sum(
            case
                when not is_rule_10b5_1 and transaction_code = 'P'
                    then trade_value
                else 0
            end
        ) as buy_value_excluding_10b5_1,
        sum(
            case
                when not is_rule_10b5_1 and transaction_code = 'S'
                    then trade_value
                else 0
            end
        ) as sell_value_excluding_10b5_1
    from events
    group by ticker, week_start

)

select
    w.ticker,
    w.week_start,
    w.buy_value,
    w.sell_value,
    w.net_value,
    w.distinct_buyers,
    w.distinct_sellers,
    w.buy_value_excluding_10b5_1,
    w.sell_value_excluding_10b5_1,
    (
        select count(distinct e.insider_name)
        from events as e
        where
            e.ticker = w.ticker
            and e.transaction_code = 'P'
            and e.transaction_date between w.week_start - interval 30 day
            and w.week_start + interval 6 day
    ) >= 3 as cluster_buy
from weekly as w
order by w.ticker, w.week_start
