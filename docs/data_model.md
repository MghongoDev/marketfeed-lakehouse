# MarketFeed Lakehouse — Data Model Documentation

## Overview

This lakehouse implements a three-layer medallion architecture optimized for incremental loading, historical accuracy, and analytical consumption.

## Design Principles

1. **Bronze = Immutable Truth:** Raw API responses, never transformed
2. **Silver = Clean Foundation:** Typed, deduplicated, conformed
3. **Gold = Business Value:** Aggregated, denormalized, optimized for consumption

---

## Bronze Layer

### Partitioning Strategy
All bronze tables are partitioned by `ingest_date` (not trade date) to preserve auditability. This allows us to know *when* we pulled data even if the source API backfills or corrects values.

### daily_prices_raw

**Purpose:** Raw stock price API responses from Alpha Vantage

**Schema:**
```
ticker: STRING           -- Stock symbol
raw_payload: JSON        -- Complete API response
ingested_at: TIMESTAMP   -- UTC ingest timestamp
source: STRING           -- 'alpha_vantage'
api_function: STRING     -- API endpoint used
```

**Partitioning:** `ingest_date=YYYY-MM-DD` (derived from ingested_at)

**Grain:** One row per API call (typically one per ticker per day)

**Storage Format:** Parquet with Hive-style partitioning

### fred_series_raw

**Purpose:** Raw macroeconomic indicator data from FRED

**Schema:**
```
series_id: STRING        -- FRED series identifier (e.g., 'CPIAUCSL')
raw_payload: JSON        -- Complete API response with observations array
ingested_at: TIMESTAMP   -- UTC ingest timestamp
source: STRING           -- 'fred'
```

**Partitioning:** `ingest_date=YYYY-MM-DD`

**Grain:** One row per API call (one per series per day)

### equibles_insider_raw

**Purpose:** Raw insider transaction pages from Equibles

**Schema:**
```
ticker: STRING             -- Stock symbol
run_id: STRING             -- Groups pages from one DAG run
ingested_at: TIMESTAMP     -- UTC ingest timestamp
request_start_date: DATE   -- First day in the requested window
request_end_date: DATE     -- Last day in the requested window
has_more: BOOLEAN          -- Whether the provider has another page
payload: JSON              -- Complete page response
```

**Partitioning:** `ingest_date=YYYY-MM-DD`

**Grain:** One row per page per pull

### equibles_prices_raw

**Purpose:** Raw split-adjusted price pages from Equibles

**Schema:**
```
ticker: STRING             -- Stock symbol
run_id: STRING             -- Groups pages from one pull
ingested_at: TIMESTAMP
has_more: BOOLEAN
payload: JSON              -- Complete page response with data and meta
```

**Partitioning:** `ingest_date=YYYY-MM-DD`

**Grain:** One row per page per pull

### equibles_splits_raw

**Purpose:** Raw split list pages from Equibles

**Schema:**
```
ticker: STRING
run_id: STRING
ingested_at: TIMESTAMP
has_more: BOOLEAN
payload: JSON
```

**Partitioning:** `ingest_date=YYYY-MM-DD`

**Grain:** One row per page per pull

---

## Silver Layer

### Deduplication Strategy
Bronze intentionally contains overlapping data (Alpha Vantage returns last 100 days on every call). Silver deduplicates via window functions, keeping the most recent ingestion per business key.

### stg_stock_prices

**Purpose:** Cleaned, typed, deduplicated stock prices

**Business Key:** `(ticker, trade_date)`

**Schema:**
```
ticker: STRING
trade_date: DATE
open_price: DECIMAL(18,4)
high_price: DECIMAL(18,4)
low_price: DECIMAL(18,4)
close_price: DECIMAL(18,4)
volume: BIGINT
last_updated_at: TIMESTAMP
```

**Grain:** One row per (ticker, trade_date)

**Transformations:**
- JSON parsing from nested `Time Series (Daily)` structure
- Type coercion to decimal/bigint
- Deduplication via `row_number() over (partition by ticker, trade_date order by ingested_at desc)`

**Tests:**
- `not_null` on all price columns
- Unique combination of (ticker, trade_date)

### stg_macro_indicators

**Purpose:** Cleaned macroeconomic indicators

**Business Key:** `(series_id, observation_date)`

**Schema:**
```
series_id: STRING
observation_date: DATE
value: DECIMAL(18,4)
last_updated_at: TIMESTAMP
```

**Grain:** One row per (series_id, observation_date)

**Transformations:**
- Unnest observations array from raw JSON
- Filter out FRED's `.` missing value sentinel
- Type coercion
- Deduplication

### stg_insider_transactions

**Purpose:** Typed insider rows from the authoritative complete pull

**Business Key:** `(natural_key, dup_seq)`

**Schema:**
```
natural_key: STRING          -- Hash of fields a correction does not change
dup_seq: INTEGER             -- Separates identical rows in one pull
first_seen_filing_date: DATE -- Earliest filing date across pulls
ticker: STRING
transaction_date: DATE
filing_date: DATE
insider_name: STRING
role: STRING
transaction_type: STRING
transaction_code: STRING      -- SEC Form 4 code; gold uses P and S only
is_open_market_trade: BOOLEAN
is_rule_10b5_1: BOOLEAN
shares: BIGINT
price_per_share: DOUBLE
trade_value: DOUBLE
shares_owned_after: BIGINT
security_kind: STRING
security_title: STRING
ownership_form: STRING
run_id: STRING
pull_id: STRING              -- run_id and ingest_date: one landing of one window
ingested_at: TIMESTAMP
```

**Grain:** One row per natural key and duplicate counter

**Transformations:**
- Parse the page payload into typed rows
- Keep the newest complete run whose window covers each transaction date
- Keep the earliest filing date seen for the natural key

**Tests:**
- `not_null` on key and date columns
- Unique combination of (natural_key, dup_seq)
- Transaction code is one of the 20 SEC Form 4 codes. Silver keeps awards (`A`), exercises (`M`), tax withholding (`F`) and the rest; the open-market marts use `P` and `S` only
- Relationship from ticker to `dim_company`

### stg_equibles_prices

**Purpose:** Split-adjusted price series from the latest complete pull

**Business Key:** `(ticker, trade_date)`

**Schema:**
```
ticker: STRING
trade_date: DATE
open_price: DOUBLE
high_price: DOUBLE
low_price: DOUBLE
close_price: DOUBLE
adjusted_close: DOUBLE
volume: BIGINT
run_id: STRING
pull_id: STRING              -- run_id and ingest_date: one landing of one window
ingested_at: TIMESTAMP
```

**Grain:** One row per (ticker, trade_date)

**Transformations:**
- Parse the page payload into typed rows
- Keep the whole series from the latest complete pull per ticker
- Do not mix pages from two pulls. A pull is a `pull_id`, so the same window landed on two days counts as two pulls

**Tests:**
- `not_null` on ticker, trade_date and adjusted_close
- Unique combination of (ticker, trade_date)

### stg_equibles_splits

**Purpose:** Current split list from the latest pull

**Business Key:** `(ticker, effective_date)`

**Schema:**
```
ticker: STRING
effective_date: DATE
numerator: BIGINT
denominator: BIGINT
price_history_adjusted: BOOLEAN
run_id: STRING
ingested_at: TIMESTAMP
```

**Grain:** One row per split in the latest pull

**Transformations:**
- Parse the page payload into typed rows
- Keep the latest pull per ticker

**Tests:**
- `not_null` on ticker and effective_date

### dim_company (SCD Type 2)

**Purpose:** Slowly changing company metadata with full history

**Business Key:** `ticker`

**Schema:**
```
ticker: STRING
company_name: STRING
sector: STRING
exchange: STRING
effective_date: DATE
valid_from: TIMESTAMP      -- When this version became effective
valid_to: TIMESTAMP        -- When superseded (NULL for current)
is_current: BOOLEAN        -- Convenience flag for current records
```

**Grain:** One row per (ticker, valid_from) — multiple rows per ticker track history

**SCD Strategy:** dbt snapshot with `check` strategy on [company_name, sector, exchange]

**Implementation:**
- dbt automatically manages validity windows
- New records have `valid_to = NULL`
- Historical records have closed `valid_to`
- Enables point-in-time-correct downstream joins

---

## Gold Layer

### daily_price_summary

**Purpose:** Stock prices enriched with technical indicators

**Grain:** One row per (ticker, trade_date)

**Schema:**
```
ticker, trade_date, open_price, high_price, low_price, close_price, volume
ma_7d: DECIMAL(18,4)           -- 7-day moving average
ma_30d: DECIMAL(18,4)          -- 30-day moving average
volatility_30d: DECIMAL(18,4)  -- 30-day rolling std dev
daily_change: DECIMAL(18,4)    -- Absolute price change
daily_return_pct: DECIMAL(18,4) -- Percentage return
```

**Window Functions:**
- Moving averages: `avg(close_price) over (partition by ticker order by trade_date rows between N preceding and current row)`
- Volatility: `stddev(close_price) over (...)`
- Returns: `lag(close_price) over (partition by ticker order by trade_date)`

### sector_performance

**Purpose:** Aggregated daily performance by market sector

**Grain:** One row per (trade_date, sector)

**Schema:**
```
trade_date: DATE
sector: STRING
num_companies: INTEGER
avg_daily_return_pct: DECIMAL(18,4)
total_volume: BIGINT
avg_close_price: DECIMAL(18,4)
min_close_price: DECIMAL(18,4)
max_close_price: DECIMAL(18,4)
```

**Key Join Pattern — Point-in-Time Correctness:**
```sql
from daily_price_summary p
inner join dim_company c
    on p.ticker = c.ticker
    and p.trade_date >= cast(c.valid_from as date)
    and p.trade_date < cast(c.valid_to as date)
```

This ensures historical prices join against the sector classification that was actually true on that date, avoiding anachronistic joins.

### macro_market_correlation

**Purpose:** Market returns with macroeconomic context

**Grain:** One row per trade_date

**Schema:**
```
trade_date: DATE
market_avg_return: DECIMAL(18,4)    -- Average return across all tickers
market_total_volume: BIGINT         -- Total market volume
num_tickers: INTEGER                -- Ticker count
fed_funds_rate: DECIMAL(18,4)       -- As-of join
cpi: DECIMAL(18,4)                  -- As-of join
unemployment_rate: DECIMAL(18,4)    -- As-of join
gdp: DECIMAL(18,4)                  -- As-of join
macro_observation_date: DATE        -- Date of macro snapshot used
```

**Key Join Pattern — As-Of Join:**
```sql
left join macro mc
    on mc.observation_date = (
        select max(observation_date)
        from macro
        where observation_date <= m.trade_date
    )
```

Macro indicators are monthly/quarterly, but market data is daily. The as-of join matches each daily record to the most recent prior macro observation, preventing null rows for dates between macro releases.

### insider_activity_by_ticker

**Purpose:** Weekly open-market insider activity by ticker

**Grain:** One row per (ticker, week_start)

**Schema:**
```
ticker: STRING
week_start: DATE
buy_value: DOUBLE
sell_value: DOUBLE
net_value: DOUBLE
distinct_buyers: INTEGER
distinct_sellers: INTEGER
buy_value_excluding_10b5_1: DOUBLE
sell_value_excluding_10b5_1: DOUBLE
cluster_buy: BOOLEAN          -- Three or more buyers in a 30-day window
```

**Transformations:**
- Filter to open-market trades
- Group by ticker and Monday of the transaction week
- Treat a null 10b5-1 flag as not a 10b5-1 trade
- Flag a cluster when at least three distinct buyers appear from 30 days before the week start through the week end

**Tests:**
- `not_null` on ticker, week_start and net_value
- Unique combination of (ticker, week_start)

### price_vs_insider_activity

**Purpose:** Forward returns after each day a ticker's insiders filed open-market trades

**Grain:** One row per (ticker, filing_date). Trades with the same first filing date fold into one event, so a busy filing day counts once.

**Schema:**
```
ticker: STRING
filing_date: DATE             -- First filing date seen for the trades
entry_date: DATE              -- First trading day after the filing
trade_count: BIGINT           -- Open-market trades in the event
buy_value: DOUBLE             -- Value of code P trades
sell_value: DOUBLE            -- Value of code S trades
net_value: DOUBLE             -- buy_value - sell_value
split_unadjusted: BOOLEAN
return_1d: DOUBLE
return_5d: DOUBLE
return_20d: DOUBLE
benchmark_return_1d: DOUBLE
benchmark_return_5d: DOUBLE
benchmark_return_20d: DOUBLE
```

**Transformations:**
- Enter on the first trading row after the filing date
- Measure each return from the entry price to the price 1, 5 or 20 trading rows later
- Measure the benchmark over the same rows: the mean of every tracked ticker's own return from the entry date
- Null the return when the later price row does not exist
- Null the return and benchmark when an unadjusted split falls inside the window

**Tests:**
- `not_null` on ticker, filing_date and entry_date
- Unique (ticker, filing_date)
- Entry date is after the filing date
- A filing date is not before the transaction date
- An unadjusted split has no return
- A return is present only when a later price exists
- Each benchmark equals the cumulative equal-weight return recomputed from silver prices

### insider_macro_context

**Purpose:** Monthly insider net value with the latest known FRED observation

**Grain:** One row per (ticker, month_start)

**Schema:**
```
ticker: STRING
month_start: DATE
net_value: DOUBLE
transaction_count: INTEGER
fed_funds_rate: DOUBLE
cpi: DOUBLE
unemployment_rate: DOUBLE
gdp: DOUBLE
macro_observation_date: DATE
```

**Transformations:**
- Aggregate open-market trades by ticker and month
- Pivot the four FRED series to one row per observation date
- Join the latest observation on or before the month start

**Tests:**
- `not_null` on ticker, month_start and net_value
- Unique combination of (ticker, month_start)

---

## Data Quality Strategy

### dbt Tests (Column-Level)
- `not_null` on key business columns
- `unique_combination_of_columns` on business keys
- Custom accepted_values tests on categorical columns

### Great Expectations (Table-Level)
- Freshness checks: bronze data not stale >3 days
- Volume checks: reasonable ticker count per day
- Sanity checks: no negative prices

### Quality Gates
Airflow DAG structure ensures quality checks block downstream:
```
bronze_ingestion → quality_gate → [BLOCK if fail] → dbt_transform
```

---

## Future Enhancements

1. **Incremental dbt Models:** Convert silver to incremental materialization with merge keys
2. **Partition Pruning:** Add date-based partitioning to silver/gold for query performance
3. **Lineage Tracking:** Implement dbt exposures to document downstream BI consumption
4. **Real-Time Layer:** Add streaming ingestion for intraday data
5. **Data Catalog:** Integrate with DataHub or Amundsen for discoverability
