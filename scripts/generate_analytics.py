#!/usr/bin/env python3
"""Generate Akira-Kim's self-hosted GitHub profile analytics.

Uses only Python's standard library and GitHub's GraphQL API.
Outputs: overview.svg, languages.svg, recent-activity.svg and metrics.json.
"""
from __future__ import annotations

import html
import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "assets" / "analytics"
USERNAME = os.getenv("GITHUB_USERNAME", "Akira-Kim")
TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
API_URL = "https://api.github.com/graphql"

COLORS = {
    "background": "#08111F",
    "panel": "#101D30",
    "border": "#263B59",
    "blue": "#4A91E8",
    "blue_light": "#7DB6F4",
    "yellow": "#F2CC59",
    "text": "#F3F6FC",
    "muted": "#9AAAC0",
    "track": "#263B59",
    "zero": "#17283D",
}

# The contribution calendar query covers the latest 15 days and also provides
# the account creation date. Lifetime totals are then requested one year at a time.
CONTRIBUTIONS_QUERY = """
query ProfileContributions($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    createdAt
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks {
          contributionDays { date contributionCount }
        }
      }
    }
  }
}
"""

ANNUAL_TOTAL_QUERY = """
query AnnualContributionTotal($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { totalContributions }
    }
  }
}
"""

# NOTE: LanguageOrder is an input object. Passing bare SIZE causes the exact
# GraphQL validation error shown in the user's Actions log.
REPOSITORIES_QUERY = """
query ProfileRepositories($login: String!, $after: String) {
  user(login: $login) {
    repositories(
      first: 100
      after: $after
      ownerAffiliations: [OWNER]
      privacy: PUBLIC
      isFork: false
      orderBy: { field: UPDATED_AT, direction: DESC }
    ) {
      nodes {
        stargazerCount
        forkCount
        languages(first: 20, orderBy: { field: SIZE, direction: DESC }) {
          edges { size node { name } }
        }
      }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""


def utc_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def api_query(query: str, variables: dict[str, Any]) -> dict[str, Any]:
    if not TOKEN:
        raise RuntimeError(
            "GITHUB_TOKEN is missing. The Actions workflow should pass github.token automatically."
        )
    body = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-self-hosted-analytics",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL API returned HTTP {exc.code}: {details}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not connect to GitHub GraphQL API: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("GitHub GraphQL API returned invalid JSON.") from exc

    if result.get("errors"):
        messages = "; ".join(
            error.get("message", "Unknown GraphQL error") for error in result["errors"]
        )
        raise RuntimeError(f"GitHub GraphQL API error: {messages}")
    if "data" not in result:
        raise RuntimeError(f"GitHub GraphQL response did not contain data: {result}")
    return result["data"]


def collect_data() -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    recent_start = now.date() - timedelta(days=14)
    calendar_start = now - timedelta(days=365)

    print(f"[1/3] Reading contribution calendar for @{USERNAME}...")
    contribution_payload = api_query(
        CONTRIBUTIONS_QUERY,
        {"login": USERNAME, "from": utc_iso(calendar_start), "to": utc_iso(now)},
    )
    user = contribution_payload.get("user")
    if not user:
        raise RuntimeError(f"GitHub user '{USERNAME}' was not found or is not accessible.")

    created_at = datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    day_counts: dict[str, int] = {}
    calendar = user["contributionsCollection"]["contributionCalendar"]
    for week in calendar.get("weeks", []):
        for day_data in week.get("contributionDays", []):
            day_counts[day_data["date"]] = int(day_data["contributionCount"])

    recent_days = [
        {"date": (recent_start + timedelta(days=offset)).isoformat(),
         "count": day_counts.get((recent_start + timedelta(days=offset)).isoformat(), 0)}
        for offset in range(15)
    ]

    print(f"[2/3] Summing contribution totals from {created_at.year} through {now.year}...")
    lifetime_contributions = 0
    for year in range(created_at.year, now.year + 1):
        year_start = max(datetime(year, 1, 1, tzinfo=timezone.utc), created_at)
        year_end = (
            now if year == now.year
            else datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
        )
        annual_payload = api_query(
            ANNUAL_TOTAL_QUERY,
            {"login": USERNAME, "from": utc_iso(year_start), "to": utc_iso(year_end)},
        )
        annual_user = annual_payload.get("user")
        if not annual_user:
            raise RuntimeError(f"Could not read contribution data for {USERNAME} in {year}.")
        year_total = int(
            annual_user["contributionsCollection"]["contributionCalendar"]["totalContributions"]
        )
        lifetime_contributions += year_total
        print(f"  - {year}: {year_total:,} contributions")

    print("[3/3] Reading public repositories, stars, forks and language sizes...")
    stars = 0
    forks = 0
    language_bytes: defaultdict[str, int] = defaultdict(int)
    repository_count = 0
    cursor: str | None = None
    page = 0
    while True:
        repository_payload = api_query(REPOSITORIES_QUERY, {"login": USERNAME, "after": cursor})
        repo_user = repository_payload.get("user")
        if not repo_user:
            raise RuntimeError(f"Could not read repositories for '{USERNAME}'.")
        connection = repo_user["repositories"]
        nodes = connection.get("nodes", [])
        page += 1
        print(f"  - Repository page {page}: {len(nodes)} repositories")
        for repository in nodes:
            repository_count += 1
            stars += int(repository.get("stargazerCount") or 0)
            forks += int(repository.get("forkCount") or 0)
            for edge in (repository.get("languages") or {}).get("edges", []):
                language = (edge.get("node") or {}).get("name")
                size = int(edge.get("size") or 0)
                if language and size > 0:
                    language_bytes[language] += size
        page_info = connection.get("pageInfo") or {}
        if not page_info.get("hasNextPage"):
            break
        cursor = page_info.get("endCursor")
        if not cursor:
            raise RuntimeError("GitHub indicated another repository page but returned no cursor.")

    all_language_bytes = sum(language_bytes.values())
    top_languages = sorted(language_bytes.items(), key=lambda item: item[1], reverse=True)[:2]
    language_rows = [
        {
            "name": name,
            "bytes": size,
            "percentage": (size / all_language_bytes * 100) if all_language_bytes else 0.0,
        }
        for name, size in top_languages
    ]

    result = {
        "username": USERNAME,
        "generated_at": now.isoformat(timespec="minutes").replace("+00:00", " UTC"),
        "total_contributions": lifetime_contributions,
        "stars": stars,
        "forks": forks,
        "public_owned_repositories": repository_count,
        "languages": language_rows,
        "recent_days": recent_days,
        "recent_15_day_total": sum(day["count"] for day in recent_days),
        "contribution_visibility": (
            "Private/internal contributions are included only when the token has read:user access."
        ),
    }
    return result


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def svg_start(width: int, height: int, title: str, description: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">'
        f'<title id="title">{esc(title)}</title><desc id="desc">{esc(description)}</desc>'
        '<defs>'
        '<linearGradient id="blueGradient" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="{COLORS["blue"]}"/>'
        f'<stop offset="100%" stop-color="{COLORS["blue_light"]}"/>'
        '</linearGradient>'
        '<linearGradient id="yellowGradient" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="{COLORS["yellow"]}"/><stop offset="100%" stop-color="#E8B83B"/>'
        '</linearGradient></defs>'
        f'<rect x="1" y="1" width="{width-2}" height="{height-2}" rx="18" '
        f'fill="{COLORS["background"]}" stroke="{COLORS["border"]}" stroke-width="2"/>'
    )


def svg_text(x: float, y: float, text: str, size: int = 16,
             color: str | None = None, weight: int = 400,
             anchor: str = "start", letter_spacing: float | None = None) -> str:
    color = color or COLORS["text"]
    spacing = f' letter-spacing="{letter_spacing}"' if letter_spacing is not None else ""
    return (
        f'<text x="{x}" y="{y}" fill="{color}" '
        f'font-family="Inter, Segoe UI, Arial, sans-serif" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}"{spacing}>{esc(text)}</text>'
    )


def finish_svg(filename: str, parts: list[str]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / filename
    path.write_text("".join(parts) + "</svg>\n", encoding="utf-8")
    # Validate each generated SVG before the workflow attempts to commit it.
    ET.parse(path)
    try:
        display_path = path.relative_to(ROOT)
    except ValueError:
        display_path = path.name
    print(f"  ✓ Generated {display_path} ({path.stat().st_size:,} bytes)")


def render_overview(data: dict[str, Any]) -> list[str]:
    parts = [svg_start(1000, 222, "GitHub overview for Akira Kim",
                       "Lifetime contributions, stars received and forks of public repositories.")]
    parts.append(svg_text(34, 39, "GITHUB OVERVIEW", 13, COLORS["yellow"], 700, letter_spacing=2.0))
    parts.append(svg_text(966, 39, "AKIRA-KIM", 12, COLORS["muted"], 600, "end", 1.5))
    metrics = [
        ("TOTAL CONTRIBUTIONS", "total_contributions", COLORS["blue"]),
        ("STARS RECEIVED", "stars", COLORS["yellow"]),
        ("FORKS RECEIVED", "forks", COLORS["blue_light"]),
    ]
    for index, (label, key, accent) in enumerate(metrics):
        x = [30, 354, 678][index]
        parts.append(f'<rect x="{x}" y="66" width="292" height="124" rx="12" fill="{COLORS["panel"]}" stroke="{COLORS["border"]}"/>')
        parts.append(f'<rect x="{x+18}" y="84" width="4" height="78" rx="2" fill="{accent}"/>')
        parts.append(svg_text(x+36, 105, label, 11, COLORS["muted"], 700, letter_spacing=1.1))
        parts.append(svg_text(x+36, 151, f'{int(data[key]):,}', 34, COLORS["text"], 700))
        parts.append(svg_text(x+36, 174, "Updated automatically", 11, COLORS["muted"]))
    parts.append(svg_text(34, 210, f"Generated by GitHub Actions · {data['generated_at']}", 10, COLORS["muted"]))
    return parts


def render_languages(data: dict[str, Any]) -> list[str]:
    parts = [svg_start(480, 238, "Most used programming languages",
                       "Top two languages by code size across public non-fork repositories owned by Akira Kim.")]
    parts.append(svg_text(26, 36, "MOST USED LANGUAGES", 13, COLORS["yellow"], 700, letter_spacing=1.5))
    parts.append(svg_text(26, 57, "TOP 2 · PUBLIC OWNED REPOSITORIES", 9, COLORS["muted"], 500, letter_spacing=0.8))
    languages = data.get("languages", [])
    colors = [COLORS["blue"], COLORS["yellow"]]
    if not languages:
        parts.append(svg_text(240, 119, "No public language data found", 14, COLORS["muted"], 500, "middle"))
        parts.append(svg_text(240, 145, "Repositories may be empty or contain no detected code", 10, COLORS["muted"], 400, "middle"))
    else:
        for index, language in enumerate(languages[:2]):
            y = 102 + index * 64
            name = str(language["name"])
            pct = max(0.0, min(100.0, float(language.get("percentage", 0))))
            parts.append(svg_text(28, y, name, 14, COLORS["text"], 600))
            parts.append(svg_text(452, y, f"{pct:.1f}%", 13, COLORS["muted"], 600, "end"))
            parts.append(f'<rect x="28" y="{y+15}" width="424" height="11" rx="5.5" fill="{COLORS["track"]}"/>')
            width = 424 * pct / 100
            if width > 0:
                parts.append(f'<rect x="28" y="{y+15}" width="{width:.2f}" height="11" rx="5.5" fill="{colors[index]}"/>')
    parts.append(svg_text(26, 222, "Share of all detected code bytes", 9, COLORS["muted"]))
    return parts


def render_recent_activity(data: dict[str, Any]) -> list[str]:
    parts = [svg_start(1000, 260, "GitHub contributions in the last 15 days",
                       "Daily contribution count over the most recent 15 calendar days.")]
    parts.append(svg_text(30, 37, "RECENT CONTRIBUTIONS", 13, COLORS["yellow"], 700, letter_spacing=1.8))
    parts.append(svg_text(30, 59, "LAST 15 DAYS", 10, COLORS["muted"], 600, letter_spacing=1.1))
    days = data["recent_days"]
    max_count = max((int(day["count"]) for day in days), default=0)
    baseline, plot_top, x_start, step, bar_width = 194, 91, 43, 63, 32
    parts.append(f'<line x1="30" y1="{baseline}" x2="970" y2="{baseline}" stroke="{COLORS["border"]}" stroke-width="1"/>')
    for index, item in enumerate(days[-15:]):
        count = max(0, int(item["count"]))
        day_date = date.fromisoformat(item["date"])
        x = x_start + index * step
        height = max(4, ((count / max_count) * (baseline - plot_top)) if max_count else 4)
        y = baseline - height
        fill = "url(#yellowGradient)" if count == max_count and count > 0 else "url(#blueGradient)" if count > 0 else COLORS["zero"]
        parts.append(f'<rect x="{x}" y="{y:.1f}" width="{bar_width}" height="{height:.1f}" rx="6" fill="{fill}"/>')
        if count:
            parts.append(svg_text(x + bar_width/2, max(78, y-8), str(count), 10, COLORS["text"], 600, "middle"))
        parts.append(svg_text(x + bar_width/2, 218, day_date.strftime("%d/%m"), 9, COLORS["muted"], 400, "middle"))
    parts.append(svg_text(970, 236, f"{int(data['recent_15_day_total']):,} contributions in this period", 11, COLORS["text"], 600, "end"))
    parts.append(svg_text(30, 236, f"Updated {data['generated_at']}", 9, COLORS["muted"]))
    return parts


def write_outputs(data: dict[str, Any]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    finish_svg("overview.svg", render_overview(data))
    finish_svg("languages.svg", render_languages(data))
    finish_svg("recent-activity.svg", render_recent_activity(data))
    metrics_path = OUTPUT_DIR / "metrics.json"
    metrics_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        metrics_display_path = metrics_path.relative_to(ROOT)
    except ValueError:
        metrics_display_path = metrics_path.name
    print(f"  ✓ Generated {metrics_display_path} ({metrics_path.stat().st_size:,} bytes)")


def write_step_summary(data: dict[str, Any]) -> None:
    summary_path = os.getenv("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    lines = [
        "## Akira-Kim GitHub Analytics",
        "| Metric | Value |",
        "|:--|--:|",
        f"| Total contributions | **{data['total_contributions']:,}** |",
        f"| Stars received | **{data['stars']:,}** |",
        f"| Forks received | **{data['forks']:,}** |",
        f"| Contributions · last 15 days | **{data['recent_15_day_total']:,}** |",
        f"| Public repositories analyzed | **{data['public_owned_repositories']:,}** |",
        f"| Top languages | **{', '.join(row['name'] for row in data['languages']) or 'No detected languages'}** |",
        f"| Generated at | {data['generated_at']} |",
        "",
        "> Private/internal contribution visibility depends on the token's `read:user` scope.",
    ]
    Path(summary_path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    try:
        data = collect_data()
        write_outputs(data)
        write_step_summary(data)
        print("\nAnalytics generated successfully:")
        print(f"  Total contributions: {data['total_contributions']:,}")
        print(f"  Stars: {data['stars']:,} | Forks: {data['forks']:,}")
        print(f"  Recent contributions (15 days): {data['recent_15_day_total']:,}")
        print(f"  Top languages: {', '.join(row['name'] for row in data['languages']) or 'none detected'}")
        print(f"  Repositories analyzed: {data['public_owned_repositories']}")
        return 0
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
