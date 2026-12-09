{{
  config(
    materialized='table'
  )
}}

/*
  Gold: price returns after each day a ticker's insiders filed open-market
  trades. One row per ticker and first filing date seen.

  Entry is the first trading day after the filing day, since the API gives a
  date without a time. A forward return stays null when its price is not yet
  in the series. The benchmark is the equal-weight mean of every tracked
  ticker's own return over the same trading days. Returns are suppressed for
  tickers with an unadjusted split inside the window.
*/

with events as (

    select
        ticker,
        first_seen_filing_date as filing_date,
        count(*) as trade_count,
        sum(case when transaction_code = 'P' then trade_value else 0 end) as buy_value,
        sum(case when transaction_code = 'S' then trade_value else 0 end) as sell_value
    from {{ ref('stg_insider_transactions') }}
    where is_open_market_trade
    group by ticker, first_seen_filing_date

),

px as (

    select
        ticker,
        trade_date,
        adjusted_close,
        lead(adjusted_close, 1) over w / adjusted_close - 1 as forward_1d,
        lead(adjusted_close, 5) over w / adjusted_close - 1 as forward_5d,
        lead(adjusted_close, 20) over w / adjusted_close - 1 as forward_20d
    from {{ ref('stg_equibles_prices') }}
    window w as (partition by ticker order by trade_date)

),

benchmark as (

    select
        trade_date,
        avg(forward_1d) as bench_1d,
        avg(forward_5d) as bench_5d,
        avg(forward_20d) as bench_20d
    from px
    group by trade_date

),

entry as (

    select
        e.*,
        (
            select min(px.trade_date)
            from px
            where px.ticker = e.ticker and px.trade_date > e.filing_date
        ) as entry_date
    from events as e

),

unadjusted as (

    select distinct
        e.ticker,
        e.filing_date
    from entry as e
    inner join {{ ref('stg_equibles_splits') }} as s
        on
            e.ticker = s.ticker
            and not coalesce(s.price_history_adjusted, false)
            and s.effective_date > e.filing_date
            and s.effective_date <= (
                select max(px.trade_date) from px where px.ticker = e.ticker
            )

)

select
    e.ticker,
    e.filing_date,
    e.entry_date,
    e.trade_count,
    e.buy_value,
    e.sell_value,
    e.buy_value - e.sell_value as net_value,
    u.ticker is not null as split_unadjusted,
    case when u.ticker is null then p.forward_1d end as return_1d,
    case when u.ticker is null then p.forward_5d end as return_5d,
    case when u.ticker is null then p.forward_20d end as return_20d,
    case when u.ticker is null then b.bench_1d end as benchmark_return_1d,
    case when u.ticker is null then b.bench_5d end as benchmark_return_5d,
    case when u.ticker is null then b.bench_20d end as benchmark_return_20d
from entry as e
left join px as p
    on e.ticker = p.ticker and e.entry_date = p.trade_date
left join benchmark as b
    on e.entry_date = b.trade_date
left join unadjusted as u
    on e.ticker = u.ticker and e.filing_date = u.filing_date
order by e.ticker, e.filing_date
