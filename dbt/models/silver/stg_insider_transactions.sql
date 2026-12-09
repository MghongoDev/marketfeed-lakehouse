{{
  config(
    materialized='table'
  )
}}

/*
  Silver: typed insider transactions from raw Equibles pages.

  Bronze keeps every pull. This model keeps rows from the latest complete pull
  whose request window covers the transaction date. A correction changes the
  filing date, so first_seen_filing_date comes from the earliest pull for the
  same natural key.
*/

with pages as (

    select
        ticker,
        run_id,
        -- One request window landed on one day. A rerun of the same window
        -- on a later day is a newer snapshot, not more rows for the same one.
        run_id || '@' || cast(ingest_date as varchar) as pull_id,
        ingested_at,
        cast(request_start_date as date) as request_start_date,
        cast(request_end_date as date) as request_end_date,
        coalesce(has_more, false) as has_more,
        json_transform(
            json_extract(payload, '$.data'),
            '[{
                "transactionDate":"DATE",
                "filingDate":"DATE",
                "insiderName":"VARCHAR",
                "role":"VARCHAR",
                "transactionType":"VARCHAR",
                "transactionCode":"VARCHAR",
                "isOpenMarketTrade":"BOOLEAN",
                "isRule10b5One":"BOOLEAN",
                "shares":"BIGINT",
                "pricePerShare":"DOUBLE",
                "value":"DOUBLE",
                "sharesOwnedAfter":"BIGINT",
                "securityKind":"VARCHAR",
                "securityTitle":"VARCHAR",
                "ownershipForm":"VARCHAR"
            }]'
        ) as records
    from {{ source('bronze', 'equibles_insider_raw') }}

),

typed as (

    select
        p.ticker,
        p.run_id,
        p.pull_id,
        p.ingested_at,
        p.request_start_date,
        p.request_end_date,
        p.has_more,
        r."transactionDate" as transaction_date,
        r."filingDate" as filing_date,
        r."insiderName" as insider_name,
        r."role",
        r."transactionType" as transaction_type,
        r."transactionCode" as transaction_code,
        r."isOpenMarketTrade" as is_open_market_trade,
        r."isRule10b5One" as is_rule_10b5_1,
        r."shares",
        r."pricePerShare" as price_per_share,
        r."value" as trade_value,
        r."sharesOwnedAfter" as shares_owned_after,
        r."securityKind" as security_kind,
        r."securityTitle" as security_title,
        r."ownershipForm" as ownership_form
    from pages as p, unnest(p.records) as u(r) -- noqa: LT01

),

keyed as (

    select
        md5(concat_ws(
            '|', ticker, insider_name, cast(transaction_date as varchar),
            transaction_code, security_title, security_kind, ownership_form,
            cast(shares as varchar), cast(price_per_share as varchar)
        )) as natural_key,
        row_number() over (
            partition by
                md5(concat_ws(
                    '|', ticker, insider_name, cast(transaction_date as varchar),
                    transaction_code, security_title, security_kind, ownership_form,
                    cast(shares as varchar), cast(price_per_share as varchar)
                )), pull_id
            order by ingested_at, insider_name
        ) as dup_seq,
        min(filing_date) over (
            partition by
                md5(concat_ws(
                    '|', ticker, insider_name, cast(transaction_date as varchar),
                    transaction_code, security_title, security_kind, ownership_form,
                    cast(shares as varchar), cast(price_per_share as varchar)
                ))
        ) as first_seen_filing_date,
        *
    from typed

),

complete_runs as (

    select
        ticker,
        pull_id,
        min(ingested_at) as run_at,
        min(request_start_date) as window_start,
        max(request_end_date) as window_end
    from keyed
    group by ticker, pull_id
    having bool_or(not has_more)

),

cover as (

    select
        dates.ticker,
        dates.transaction_date,
        runs.pull_id,
        row_number() over (
            partition by dates.ticker, dates.transaction_date
            order by runs.run_at desc
        ) as rn
    from (
        select distinct
            keyed.ticker,
            keyed.transaction_date
        from keyed
    ) as dates
    inner join complete_runs as runs
        on
            dates.ticker = runs.ticker
            and dates.transaction_date between runs.window_start and runs.window_end

)

select
    k.natural_key,
    k.dup_seq,
    k.first_seen_filing_date,
    k.ticker,
    k.transaction_date,
    k.filing_date,
    k.insider_name,
    k.role,
    k.transaction_type,
    k.transaction_code,
    k.is_open_market_trade,
    k.is_rule_10b5_1,
    k.shares,
    k.price_per_share,
    k.trade_value,
    k.shares_owned_after,
    k.security_kind,
    k.security_title,
    k.ownership_form,
    k.run_id,
    k.pull_id,
    k.ingested_at
from keyed as k
inner join cover as v
    on
        k.ticker = v.ticker
        and k.transaction_date = v.transaction_date
        and k.pull_id = v.pull_id
        and v.rn = 1
