# Self-hosted GitHub Analytics

This folder contains a small Python generator that creates the SVG cards used by the profile README.

## What it generates

- `assets/analytics/overview.svg`: lifetime contributions, stars received, and forks received.
- `assets/analytics/languages.svg`: the two most-used languages by code size across public repositories owned by `Akira-Kim` (forked repositories are excluded).
- `assets/analytics/recent-activity.svg`: daily contribution counts for the most recent 15 calendar days, including today.

## Data definitions

- **Total contributions:** sum of GitHub `contributionsCollection.totalContributions` across calendar years since the account was created. Each year is queried separately.
- **Stars and forks:** sums of `stargazerCount` and `forkCount` across public, non-fork repositories owned by the account.
- **Languages:** sum of the language byte sizes reported by GitHub for those public, non-fork repositories. The two largest totals are shown as percentages of all language bytes collected.
- **Recent activity:** contribution counts for the last 15 calendar dates. GitHub's contribution definition includes eligible commits, issues, pull requests, and reviews.

## Automation

The workflow at `.github/workflows/update-analytics.yml` runs daily, on pushes that change the generator/README/workflow, and on manual dispatch. It queries GitHub's GraphQL API and commits the SVGs back into this repository.

No external statistics-card service is used. The SVG files are hosted with the profile repository itself. GitHub's API remains the source of the underlying data.

## Authentication

The workflow uses the repository's automatically generated `GITHUB_TOKEN` by default. If you later want private/internal contribution counts, enable private contribution counts in your GitHub profile settings and configure an `ANALYTICS_TOKEN` repository secret with the required `read:user` access. Keep tokens in GitHub Actions Secrets; never put them in the README or source code.

## Local execution

```bash
GITHUB_TOKEN="YOUR_TOKEN" GITHUB_USERNAME="Akira-Kim" python3 scripts/generate_analytics.py
```

The script uses only Python's standard library.
