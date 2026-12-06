# Limits of the Equibles models

The Equibles marts answer a narrow question: what did insiders at ten tracked
companies do, and how did the share price move after the market could first
see the filing. They do not support a claim about the wider market.

## Coverage

The Free plan covers US filers and the tickers in `dbt/seeds/company_metadata.csv`.
A ticker outside that seed has no price series, so its insider rows have no
return. Ten tickers is a sample, not a universe.

Open-market rows are codes `P` and `S`. Awards, option exercises and gifts stay
in silver but do not enter the activity marts.

## Filing dates and returns

Equibles gives a filing date without a time of day. The return model enters on
the first trading day after the filing date, which assumes the filing was
public before that day opened. A filing released after the close can make the
entry one day early.

`return_1d`, `return_5d` and `return_20d` use trading rows, not calendar days.
A return stays null when the series ends before that row. The benchmark is the
equal-weight mean return of the same tracked tickers on the entry date, so it
is not a broad market index.

## Prices and splits

`adjustedClose` includes dividends and is restated by the provider after a new
dividend. `close` is adjusted for splits only. The models use `adjustedClose`
so a dividend does not look like a price fall.

Splits are a current-state list. When a split has `priceHistoryAdjusted =
false` and falls inside a return window, the model sets the return and
benchmark columns to null and marks `split_unadjusted`. It does not repair the
series. A split marked adjusted is trusted as restated.

## Macro context

`insider_macro_context` joins the latest FRED observation on or before the
insider month. FRED revises values later, and this model does not keep a
vintage history. Treat the macro columns as context, not a point-in-time
record.

## Licence and budget

Redistribution and public display need a written answer from Equibles. See
[Equibles data terms](equibles-terms.md) for the consent status and the request
budget. Keep the dashboard on localhost until that answer arrives.

None of these marts is investment advice.
