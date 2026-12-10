# ADR-0006: Run the Streamlit dashboard on Vercel's container runtime

## Status

Accepted, 2026-12-10

## Context

The dashboard is a Streamlit app. Vercel's Python runtime expects a WSGI or
ASGI application object. `dashboard/app.py` is a Streamlit script, not that
kind of app. A deployment that uses the Python runtime fails before it builds.

The repository also ships `dashboard/Dockerfile`, which starts Streamlit as a
long-running process. Streamlit keeps a browser session on a WebSocket. Vercel
functions cap a connection at the function duration. The default cap is five
minutes. Some plans can raise it to 30 minutes. A dashboard session that runs
for hours will drop and reload at the cap.

The current demo data is synthetic. It comes from `scripts/seed_ci_fixtures.py`,
not from Equibles.

## Decision

Deploy the dashboard as a Vercel container function. Add
`dashboard/Dockerfile.vercel` and `dashboard/vercel.json` with
`"framework": "container"`. The image installs the dashboard requirements,
copies the app, and serves Streamlit on `$PORT` (80 by default) in headless
mode. It copies the synthetic fixtures from `dashboard/serve` to
`/app/data/serve` and sets `SERVE_DIR` to that path.

Build with `vercel build` and deploy with `vercel deploy --prebuilt`. Production
is protected by Vercel Authentication. The production URL is
https://dashboard-mwandairodavid-6870.vercel.app and requires a Vercel login.

## Consequences

The build no longer stops at the missing Python entrypoint. The container serves
the app, and `/_stcore/health` returns `ok`.

The demo uses synthetic fixtures. It shows a complete dashboard without a
warehouse. The app still displays its local-only warning until the project
decides to change that policy.

A browser session ends when the function reaches its duration cap. Streamlit
reconnects and reruns the script. Ticker selection and other session state
reset. A read-only demo can tolerate that. A session that must last longer needs
a persistent container host, such as Render, Railway or Fly.io, running the same
image against real exports.

The image includes only the dashboard and its fixtures. It does not include the
warehouse or the data pipeline.