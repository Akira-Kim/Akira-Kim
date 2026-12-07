# Install the updated Akira-Kim profile README

This package is designed to be copied into the existing `Akira-Kim` profile repository. It does not replace the repository or change the existing contribution-snake workflow.

## 1. Copy the files

Extract the ZIP and copy its contents into the root of `Akira-Kim`, merging folders when Windows asks. Replace the existing `README.md` with the one in this package.

The repository should contain these paths:

```text
Akira-Kim/
├── README.md
├── SETUP.md
├── assets/
│   ├── profile-banner.png
│   ├── devlog-preview.png
│   └── analytics/
│       ├── README.md
│       ├── overview.svg
│       ├── languages.svg
│       └── recent-activity.svg
├── scripts/
│   ├── README.md
│   └── generate_analytics.py
└── .github/
    └── workflows/
        └── update-analytics.yml
```

Keep any existing files and workflows that are not listed here, especially your current snake workflow.

## 2. Commit and push

Commit the replaced README and all new/updated folders to the `main` branch. The `Update GitHub Analytics` workflow is configured to run when these files are pushed.

## 3. Check the first run

Open the repository's **Actions** tab, select **Update GitHub Analytics**, and check the latest run. When it succeeds, it commits fresh SVG files into `assets/analytics/`; the README will then display your metrics instead of the initial placeholders.

You can also run the workflow manually using **Actions → Update GitHub Analytics → Run workflow**.

## 4. What the metrics mean

- **Total contributions:** GitHub contributions summed across calendar years since the account was created. Private/internal contributions are included only when profile sharing and API permissions allow them.
- **Stars / Forks:** totals across public, non-fork repositories owned by `Akira-Kim`.
- **Most used languages:** top two by language byte size across those repositories.
- **Recent contributions:** daily contribution counts for the last 15 calendar days, including today.

The workflow uses GitHub Actions and the GitHub GraphQL API. It uses the built-in `github.token` automatically, so you do not need to create a token secret for the public-profile metrics. An optional `ANALYTICS_TOKEN` repository secret can be supplied for additional access, but never put a token directly in a file. No third-party statistics-card rendering service is used. The generated SVGs are stored in this repository.

By default, the workflow uses the automatically generated `GITHUB_TOKEN`. Private/internal contribution counts are not included unless GitHub profile visibility settings and an appropriately scoped user token are configured. Never put a token directly in a file.

## 5. Troubleshooting

If the workflow fails in `Generate SVG analytics`, open that step and inspect the `ERROR:` line. The language query must use the GraphQL `LanguageOrder` input object (`{ field: SIZE, direction: DESC }`), not the bare `SIZE` enum. This package already includes that corrected query.

