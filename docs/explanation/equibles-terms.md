# Equibles data terms

Equibles Free data may be used in this repository for local development and tests. The terms on 29 November 2026 do not allow redistribution outside a paid distribution licence. On the Free and Plus plans, showing prices or figures calculated from them to end users needs prior written consent from Equibles. Credit "Data by Equibles" wherever the data appears.

## Consent status

No consent request has been sent from this workspace. Treat that as a blocker for public output. Until Equibles replies in writing, keep the dashboard on localhost, publish no screenshots or videos that show Equibles-derived prices or returns, and share no real API responses. Tests use invented JSON only.

The owner of this project must send the request. Describe the public portfolio repository, name the figures to be shown (insider activity and post-filing returns), and ask for the wording Equibles wants. Save the reply here with its date. Do not record it as granted until it is.

## Request budget

On 6 December 2026 the response headers for the key in `.env` reported `X-RateLimit-Limit: 10000` and `X-RateLimit-Remaining` falling by one per request. The earlier figure of 100 requests a day in the plan does not match this account. Treat the headers as the source of truth and keep the client reserve at 30 requests so manual checks and MCP calls still work.

Each request counts, including one that returns 400, 403 or 404. The client retries only 5xx answers. A 429 stops the run; the DAG does not wait for the reset at 00:00 UTC.

## Limits on the results

Insider coverage on Free is US filers. Ten tickers cannot support a claim about insider trading behaviour. Filing dates have no time of day, so the return models enter on the first trading day after the filing. `adjustedClose` includes dividends and is restated after later dividends. Split-adjusted `close` does not include dividends. Results here are exploratory, not investment advice.
