# ADR-0005: Build silver from the latest complete Equibles pull

## Status

Accepted, 2026-12-06

## Context

Equibles pages are stored one pull at a time. A later pull can restate an
earlier one. Prices change when the provider adjusts for a new dividend, and a
filing date can change when a filer corrects a form. Stitching pages from
different pulls would mix restatements. Keeping every row would double count
the same trade.

Insider requests also have a date window. A pull that stops on `has_more`
before the window end does not cover the whole period, so its rows cannot be
treated as complete.

## Decision

Silver reads only the latest pull that reached the end of its request window.
For insider rows the model groups pages by `run_id` and keeps a run only when
one page reports `has_more = false`. It then takes, for each ticker and
transaction date, the newest complete run whose window covers that date.

`first_seen_filing_date` is the minimum filing date across all pulls for the
same natural key. Corrections keep the original observation date for the
return window.

Prices take the whole series from the latest complete pull for the ticker.
Splits take the latest pull for the ticker. No model mixes pages from two
pulls.

The natural key hashes ticker, insider name, transaction date, code, security
title, security kind, ownership form, shares and price. `dup_seq` separates
identical rows inside one pull.

## Consequences

A provider restatement replaces the older view in one step. Historical
`first_seen_filing_date` values stay stable across corrections, so a return is
measured from when the market could first see the filing. An incomplete pull
never becomes silver. The cost is that a ticker with no complete pull has no
silver rows, and the models need a full rebuild when a pull lands.
