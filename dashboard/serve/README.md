# Demo fixtures for the Vercel container build

These three Parquet files are the synthetic CI fixtures produced by
`scripts/seed_ci_fixtures.py`. They are not Equibles data and contain no real
filers, prices or returns. The image copies them to `/app/data/serve` and sets
`SERVE_DIR` so the dashboard renders a complete demo without a warehouse.

Replace them with exported gold marts before showing this dashboard to anyone
who could mistake the numbers for real filings.