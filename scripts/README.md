# Analytics generator

`generate_analytics.py` retrieves profile contribution data and public repository metadata from GitHub GraphQL, then generates SVG cards in `assets/analytics/`.

## Run locally

```bash
GITHUB_TOKEN=YOUR_TOKEN GITHUB_USERNAME=Akira-Kim python3 scripts/generate_analytics.py
```

The token is read from the environment only. Do not hard-code it. The script uses Python's standard library and needs no pip packages.

## Outputs

- `assets/analytics/overview.svg` — lifetime contribution total, stars and forks.
- `assets/analytics/languages.svg` — top two languages by aggregate code bytes.
- `assets/analytics/recent-activity.svg` — contribution count for each of the last 15 days.
- `assets/analytics/metrics.json` — source values used to render the SVGs.

The script logs each API stage and writes a table to `GITHUB_STEP_SUMMARY` when run by GitHub Actions.
