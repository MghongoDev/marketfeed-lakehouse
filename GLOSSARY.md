# Glossary

**bronze** Raw API responses landed once, without transformation. Files are partitioned by `ingest_date` and kept as the audit trail.

**silver** Typed, deduplicated rows derived from bronze. Business keys are established here.

**gold** Aggregated marts built for a specific question. Dashboards and analyses read gold tables.

**ingest_date** The UTC calendar day when a pull landed. It is not the date of the event in the data.

**run_id** A stable identifier derived from the requested date window. Rerunning the same window on the same `ingest_date` writes the same keys and lands no new files.

**pull_id** `run_id` and `ingest_date` together: one request window landed on one day. Silver picks the latest pull by `pull_id`, so a rerun of a window on a later day replaces the earlier snapshot instead of adding its rows twice.

**complete pull** A set of API pages for one ticker and window where the last page reports `hasMore = false`. Silver uses only complete pulls.

**natural_key** The fields that identify an insider row and do not change when a filing is corrected: ticker, insider, transaction date, code, security fields, shares and price.

**dup_seq** A counter for identical `natural_key` rows inside one pull. It keeps two trades with the same values as two rows.

**first_seen_filing_date** The earliest filing date seen for a `natural_key` across all pulls. Returns use this date, not the date on a corrected filing.

**entry date** The first trading day strictly after the filing date. The API gives a filing day, not a filing time.

**cluster buy** Three or more distinct buyers in 30 days for one ticker, using open-market buys only.

**object store** A service or directory that stores bronze Parquet files behind one `put_if_absent` interface. Local files, RustFS and R2 are the three backends.

**conditional put** A `PutObject` with `If-None-Match: *`. R2 rejects the second write with HTTP 412, which makes bronze write-once.

**exposure** A dbt definition of a downstream asset that reads gold models. It puts the dashboard in the lineage graph.

**container runtime** The Vercel runtime that builds a Dockerfile and runs the image as a request-driven function. It is not a long-lived server.

**Streamlit** A Python framework for interactive data apps. It keeps a browser session on a WebSocket.

**Vercel Authentication** A deployment protection that requires a Vercel login before a URL opens.
