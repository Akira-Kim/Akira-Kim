# Akira-Kim Profile — Complete README and Self-hosted Analytics

This package contains the updated profile README, local images, a Python SVG generator and a GitHub Actions workflow. The analytics cards are rendered by your own workflow and committed into this repository; no external statistics-card rendering service is used.

## 1. Copy the package into the profile repository

1. Download and extract this ZIP.
2. Open the extracted folder. It contains `README.md`, `assets/`, `scripts/` and `.github/` directly at its root.
3. Copy **all contents** into the root of your `Akira-Kim` profile repository, merging folders when prompted.
4. Replace the existing `README.md` and `scripts/generate_analytics.py` and `.github/workflows/update-analytics.yml` with these versions.
5. The three project screenshots are already included in `assets/projects/` and linked from the matching README cards: Gerenciador de Turmas, Simulador de Bilhares Simpléticos and Ctrl-Play (Roblox Studio).
6. Keep your existing `.github/workflows/snake.yml` (or whatever your current snake workflow is named). This package does not replace or delete it.
7. Commit and push everything to the `main` branch.

Expected repository layout:

```text
Akira-Kim/
├── README.md
├── SETUP.md
├── assets/
│   ├── profile-banner.png
│   ├── devlog-preview.png
│   ├── projects/
│   │   ├── class-manager.jpg
│   │   ├── symplectic-billiards-simulator.jpg
│   │   └── roblox-studio-ctrl-play.jpg
│   └── analytics/
│       ├── README.md
│       ├── overview.svg
│       ├── languages.svg
│       ├── recent-activity.svg
│       └── metrics.json       # created by the first successful run
├── scripts/
│   ├── README.md
│   └── generate_analytics.py
└── .github/
    └── workflows/
        ├── update-analytics.yml
        └── snake.yml          # keep your existing snake workflow
```

## 2. Enable workflow permissions

In the repository, open **Settings → Actions → General → Workflow permissions**. Select **Read and write permissions**, then save. The workflow file also requests `contents: write`; the repository setting must not block that permission.

## 3. Run the analytics workflow

1. Open the repository's **Actions** tab.
2. Select **Update GitHub Analytics**.
3. Click **Run workflow** and choose `main`.
4. Open the run and inspect the **Generate SVG analytics and metrics** step.
5. After success, check the workflow summary: it lists the actual contribution, star, fork, recent-activity and language values collected.
6. The final step commits the three SVGs and `metrics.json`. Refresh the profile page after that commit.

The validation step intentionally fails if an old placeholder SVG remains, an SVG is malformed or `metrics.json` is missing required fields. This avoids a green workflow that leaves empty cards behind.

## 4. Metrics and scope

- **Total contributions:** sum of GitHub's contribution-calendar totals, requested one calendar year at a time from the account's creation year to the current year.
- **Stars received / forks received:** sums across public, non-fork repositories owned by `Akira-Kim`.
- **Most used languages:** top two languages by code-byte size across those repositories. The percentage is each language's share of all detected language bytes, not a share normalized only across the top two.
- **Recent contributions:** daily contribution counts for the latest 15 calendar days, including today.

GitHub documents that private and internal contributions are included in `ContributionsCollection` only when the token has the optional `read:user` scope. The workflow's built-in `GITHUB_TOKEN` is sufficient for public profile metrics. To include private/internal contributions, create a personal access token with the necessary `read:user` access and store it as a repository Actions secret named `ANALYTICS_TOKEN` under **Settings → Secrets and variables → Actions**. Never paste a token into the script, README or workflow file.

## 5. Troubleshooting

- **The workflow fails in Generate SVG analytics:** open that step and read the `ERROR:` line. The script logs which API stage it is processing.
- **The validation step reports a placeholder:** the generator did not replace the initial SVGs. Check the API error above it.
- **The job succeeds but the profile still shows old numbers:** check whether the final commit step pushed `assets/analytics/*.svg` and `metrics.json`. Refresh the profile after the commit.
- **All contribution counts appear lower than the profile's private-inclusive number:** the token probably lacks `read:user`; configure `ANALYTICS_TOKEN` as explained above.
- **The SVGs exist but still show dashes:** open `assets/analytics/metrics.json` in the repository. It is the raw output used to generate the cards and helps distinguish a data-collection issue from a README display issue.

The script uses only Python's standard library. The only data service it calls is GitHub's own GraphQL API; SVG rendering and hosting happen in this repository.
