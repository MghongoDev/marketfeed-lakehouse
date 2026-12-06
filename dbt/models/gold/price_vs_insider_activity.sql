{{
  config(
    materialized='table'
  )
}}

/*
  Gold: price returns after the first filing date seen for an open-market trade.

  Entry is the first trading day after the filing day, since the API gives a
  date without a time. A forward return stays null when its price is not yet
  in the series. Returns are suppressed for tickers with an unadjusted split
  inside the window.
*/

with events as (

    select
        natural_key,
        ticker,
        first_seen_filing_date as filing_date,
        transaction_date,
        transaction_code,
        trade_value
    from {{ ref('stg_insider_transactions') }}
    where is_open_market_trade

),

px as (

    select
        ticker,
        trade_date,
        adjusted_close,
        row_number() over (partition by ticker order by trade_date) as n
    from {{ ref('stg_equibles_prices') }}

),

entry as (

    select
        e.*,
        (
            select min(n) -- noqa: RF02,RF03
            from px
            where
                ticker = e.ticker -- noqa: RF02,RF03
                and trade_date > e.filing_date -- noqa: RF02,RF03
        ) as entry_n
    from events as e

),

priced as (

    select
        e.*,
        current.trade_date as entry_date,
        current.adjusted_close as entry_price,
        p1.adjusted_close as price_1,
        p5.adjusted_close as price_5,
        p20.adjusted_close as price_20
    from entry as e
    left join px as current
        on e.ticker = current.ticker and e.entry_n = current.n
    left join px as p1
        on e.ticker = p1.ticker and p1.n = e.entry_n + 1
    left join px as p5
        on e.ticker = p5.ticker and p5.n = e.entry_n + 5
    left join px as p20
        on e.ticker = p20.ticker and p20.n = e.entry_n + 20

),

daily as (

    select
        ticker,
        trade_date,
        adjusted_close / lag(adjusted_close) over (
            partition by ticker order by trade_date
        ) - 1 as daily_return
    from px

),

bench_ranked as (

    select
        trade_date,
        avg(daily_return) as bench_return,
        row_number() over (order by trade_date) as n
    from daily
    group by trade_date

),

bench_forward as (

    select
        b.n,
        b.trade_date,
        b1.bench_return as bench_1,
        b5.bench_return as bench_5,
        b20.bench_return as bench_20
    from bench_ranked as b
    left join bench_ranked as b1 on b1.n = b.n + 1
    left join bench_ranked as b5 on b5.n = b.n + 5
    left join bench_ranked as b20 on b20.n = b.n + 20

),

unadjusted as (

    select distinct e.natural_key
    from entry as e
    where exists (
        select 1
        from {{ ref('stg_equibles_splits') }} as s
        where
            s.ticker = e.ticker
            and not coalesce(s.price_history_adjusted, false)
            and s.effective_date > e.filing_date
            and s.effective_date <= (
                select max(trade_date) from px where ticker = e.ticker -- noqa: RF02,RF03
            )
    )

)

select
    p.natural_key,
    p.ticker,
    p.filing_date,
    p.entry_date,
    p.transaction_code,
    p.trade_value,
    coalesce(u.natural_key is not null, false) as split_unadjusted,
    case
        when u.natural_key is not null then null
        else p.price_1 / p.entry_price - 1
    end as return_1d,
    case
        when u.natural_key is not null then null
        else p.price_5 / p.entry_price - 1
    end as return_5d,
    case
        when u.natural_key is not null then null
        else p.price_20 / p.entry_price - 1
    end as return_20d,
    case
        when u.natural_key is not null then null
        else b.bench_1
    end as benchmark_return_1d,
    case
        when u.natural_key is not null then null
        else b.bench_5
    end as benchmark_return_5d,
    case
        when u.natural_key is not null then null
        else b.bench_20
    end as benchmark_return_20d
from priced as p
left join unadjusted as u on p.natural_key = u.natural_key
left join bench_forward as b on p.entry_date = b.trade_date
order by p.ticker, p.filing_date
