-- The benchmark for k days is the equal-weight mean of every tracked
-- ticker's own k-day return from the entry date. This recomputes it from
-- silver prices by trading-day position and compares.
with px as (

    select
        ticker,
        trade_date,
        adjusted_close,
        row_number() over (partition by ticker order by trade_date) as n
    from {{ ref('stg_equibles_prices') }}

),

expected as (

    select
        start_px.trade_date,
        avg(case when horizon.k = 1 then end_px.adjusted_close / start_px.adjusted_close - 1 end) as bench_1,
        avg(case when horizon.k = 5 then end_px.adjusted_close / start_px.adjusted_close - 1 end) as bench_5,
        avg(case when horizon.k = 20 then end_px.adjusted_close / start_px.adjusted_close - 1 end) as bench_20
    from px as start_px
    cross join (values (1), (5), (20)) as horizon (k)
    inner join px as end_px
        on start_px.ticker = end_px.ticker and end_px.n = start_px.n + horizon.k
    group by start_px.trade_date

)

select
    mart.ticker,
    mart.filing_date,
    mart.entry_date
from {{ ref('price_vs_insider_activity') }} as mart
left join expected as e on mart.entry_date = e.trade_date
where
    not mart.split_unadjusted
    and (
        abs(coalesce(mart.benchmark_return_1d, 0) - coalesce(e.bench_1, 0)) > 1e-9
        or abs(coalesce(mart.benchmark_return_5d, 0) - coalesce(e.bench_5, 0)) > 1e-9
        or abs(coalesce(mart.benchmark_return_20d, 0) - coalesce(e.bench_20, 0)) > 1e-9
        or (mart.benchmark_return_5d is null) != (e.bench_5 is null)
        or (mart.benchmark_return_20d is null) != (e.bench_20 is null)
    )
