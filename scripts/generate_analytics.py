#!/usr/bin/env python3
"""Generate self-hosted GitHub profile analytics as SVG files.

Data comes directly from GitHub's GraphQL API. The generated SVGs are committed
back into this repository by the update-analytics GitHub Actions workflow.
Only Python's standard library is required.
"""

from __future__ import annotations

import html
import json
import os
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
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
    "panel_alt": "#13243A",
    "border": "#263B59",
    "blue": "#4A91E8",
    "blue_light": "#7DB6F4",
    "yellow": "#F2CC59",
    "text": "#F3F6FC",
    "muted": "#9AAAC0",
    "track": "#263B59",
    "zero": "#17283D",
}

CONTRIBUTIONS_QUERY = """
query ProfileContributions($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    createdAt
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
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
          edges {
            size
            node { name }
          }
        }
      }
      pageInfo {
        hasNextPage
        endCursor
      }
    }
  }
}
"""


def api_query(query: str, variables: dict[str, Any]) -> dict[str, Any]:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-analytics",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL API returned HTTP {exc.code}: {details}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not connect to GitHub GraphQL API: {exc.reason}") from exc

    if result.get("errors"):
        messages = "; ".join(error.get("message", "Unknown GraphQL error") for error in result["errors"])
        raise RuntimeError(f"GitHub GraphQL API error: {messages}")
    return result.get("data", {})


def collect_data() -> dict[str, Any]:
    if not TOKEN:
        raise RuntimeError(
            "GITHUB_TOKEN is missing. In GitHub Actions, the workflow supplies it automatically. "
            "For local testing, set GITHUB_TOKEN in your environment."
        )

    now = datetime.now(timezone.utc)
    start_365 = now - timedelta(days=365)
    start_15_date = now.date() - timedelta(days=14)
    start_365_iso = start_365.isoformat(timespec="seconds").replace("+00:00", "Z")
    now_iso = now.isoformat(timespec="seconds").replace("+00:00", "Z")

    contribution_data = api_query(
        CONTRIBUTIONS_QUERY,
        {"login": USERNAME, "from": start_365_iso, "to": now_iso},
    )
    user_data = contribution_data.get("user")
    if not user_data:
        raise RuntimeError(f"GitHub user '{USERNAME}' was not found or is not accessible.")

    calendar = user_data["contributionsCollection"]["contributionCalendar"]
    created_at = datetime.fromisoformat(user_data["createdAt"].replace("Z", "+00:00"))
    lifetime_contributions = 0
    for year in range(created_at.year, now.year + 1):
        year_from = datetime(year, 1, 1, tzinfo=timezone.utc)
        year_to = (
            now
            if year == now.year
            else datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
        )
        annual_data = api_query(
            ANNUAL_TOTAL_QUERY,
            {
                "login": USERNAME,
                "from": year_from.isoformat(timespec="seconds").replace("+00:00", "Z"),
                "to": year_to.isoformat(timespec="seconds").replace("+00:00", "Z"),
            },
        )
        annual_user = annual_data.get("user")
        if not annual_user:
            raise RuntimeError(f"Could not read contribution data for {USERNAME} in {year}.")
        lifetime_contributions += int(
            annual_user["contributionsCollection"]["contributionCalendar"]["totalContributions"]
        )

    contribution_days: dict[str, int] = {}
    for week in calendar.get("weeks", []):
        for day_data in week.get("contributionDays", []):
            contribution_days[day_data["date"]] = int(day_data["contributionCount"])

    recent_days = []
    for offset in range(15):
        current = start_15_date + timedelta(days=offset)
        recent_days.append({
            "date": current.isoformat(),
            "count": contribution_days.get(current.isoformat(), 0),
        })

    stars = 0
    forks = 0
    language_bytes: defaultdict[str, int] = defaultdict(int)
    cursor: str | None = None
    repository_count = 0

    while True:
        repository_data = api_query(
            REPOSITORIES_QUERY,
            {"login": USERNAME, "after": cursor},
        )
        repositories_user = repository_data.get("user")
        if not repositories_user:
            raise RuntimeError(f"Could not read repositories for '{USERNAME}'.")
        connection = repositories_user["repositories"]

        for repository in connection.get("nodes", []):
            repository_count += 1
            stars += int(repository.get("stargazerCount", 0))
            forks += int(repository.get("forkCount", 0))
            for edge in repository.get("languages", {}).get("edges", []):
                language = edge.get("node", {}).get("name")
                size = int(edge.get("size", 0))
                if language and size > 0:
                    language_bytes[language] += size

        page_info = connection.get("pageInfo", {})
        if not page_info.get("hasNextPage"):
            break
        cursor = page_info.get("endCursor")
        if not cursor:
            raise RuntimeError("GitHub indicated another repository page but returned no cursor.")

    top_languages = sorted(language_bytes.items(), key=lambda item: item[1], reverse=True)[:2]
    total_language_bytes = sum(language_bytes.values())
    language_rows = [
        {
            "name": name,
            "bytes": size,
            "percentage": (size / total_language_bytes * 100) if total_language_bytes else 0,
        }
        for name, size in top_languages
    ]

    return {
        "username": USERNAME,
        "generated_at": now.isoformat(timespec="minutes").replace("+00:00", " UTC"),
        "total_contributions": lifetime_contributions,
        "recent_days": recent_days,
        "stars": stars,
        "forks": forks,
        "public_owned_repositories": repository_count,
        "languages": language_rows,
    }


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def svg_start(width: int, height: int, title: str, description: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">'
        f'<title id="title">{esc(title)}</title>'
        f'<desc id="desc">{esc(description)}</desc>'
        '<defs>'
        '<linearGradient id="blueGradient" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="{COLORS["blue"]}"/>'
        f'<stop offset="100%" stop-color="{COLORS["blue_light"]}"/>'
        '</linearGradient>'
        '<linearGradient id="yellowGradient" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="{COLORS["yellow"]}"/>'
        '<stop offset="100%" stop-color="#E8B83B"/>'
        '</linearGradient>'
        '</defs>'
        f'<rect x="1" y="1" width="{width-2}" height="{height-2}" rx="18" '
        f'fill="{COLORS["background"]}" stroke="{COLORS["border"]}" stroke-width="2"/>'
    )


def svg_text(x: float, y: float, text: str, size: int = 16, color: str | None = None,
             weight: int = 400, anchor: str = "start", letter_spacing: float | None = None) -> str:
    color = color or COLORS["text"]
    spacing = f' letter-spacing="{letter_spacing}"' if letter_spacing is not None else ""
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-family="Inter, Segoe UI, Arial, sans-serif" '
        f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}"{spacing}>'
        f'{esc(text)}</text>'
    )


def write_svg(filename: str, content: str) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / filename).write_text(content + "</svg>\n", encoding="utf-8")


def render_overview(data: dict[str, Any] | None = None) -> str:
    parts = [svg_start(1000, 222, "GitHub overview for Akira Kim", "Lifetime contribution total, stars received and forks of public repositories.")]
    parts.append(svg_text(34, 39, "GITHUB OVERVIEW", 13, COLORS["yellow"], 700, letter_spacing=2.0))
    parts.append(svg_text(966, 39, "AKIRA-KIM", 12, COLORS["muted"], 600, "end", 1.5))

    metrics = [
        ("TOTAL CONTRIBUTIONS", "total_contributions", COLORS["blue"]),
        ("STARS RECEIVED", "stars", COLORS["yellow"]),
        ("FORKS RECEIVED", "forks", COLORS["blue_light"]),
    ]
    x_positions = [30, 354, 678]
    for index, (label, key, accent) in enumerate(metrics):
        x = x_positions[index]
        parts.append(f'<rect x="{x}" y="66" width="292" height="124" rx="12" fill="{COLORS["panel"]}" stroke="{COLORS["border"]}"/>')
        parts.append(f'<rect x="{x+18}" y="84" width="4" height="78" rx="2" fill="{accent}"/>')
        parts.append(svg_text(x+36, 105, label, 11, COLORS["muted"], 700, letter_spacing=1.1))
        if data is None:
            value = "—"
            note = "Waiting for first workflow run"
        else:
            value = f'{int(data.get(key, 0)):,}'
            note = "Updated automatically"
        parts.append(svg_text(x+36, 151, value, 34, COLORS["text"], 700))
        parts.append(svg_text(x+36, 174, note, 11, COLORS["muted"], 400))

    footer = "Generated by GitHub Actions · " + (data.get("generated_at", "") if data else "Run the Update GitHub Analytics workflow")
    parts.append(svg_text(34, 210, footer, 10, COLORS["muted"]))
    return "".join(parts)


def render_languages(data: dict[str, Any] | None = None) -> str:
    parts = [svg_start(480, 238, "Most used programming languages", "The two most-used languages by code size across public repositories owned by Akira Kim.")]
    parts.append(svg_text(26, 36, "MOST USED LANGUAGES", 13, COLORS["yellow"], 700, letter_spacing=1.5))
    parts.append(svg_text(26, 57, "BY CODE SIZE · PUBLIC OWNED REPOSITORIES", 9, COLORS["muted"], 500, letter_spacing=0.8))

    languages = data.get("languages", []) if data else []
    colors = [COLORS["blue"], COLORS["yellow"]]
    if not languages:
        parts.append(svg_text(240, 119, "Waiting for first workflow run", 14, COLORS["muted"], 500, "middle"))
        parts.append(svg_text(240, 145, "Language data will appear here", 11, COLORS["muted"], 400, "middle"))
    else:
        for index, language in enumerate(languages[:2]):
            y = 102 + index * 64
            name = str(language["name"])
            pct = max(0.0, min(100.0, float(language.get("percentage", 0))))
            parts.append(svg_text(28, y, name, 14, COLORS["text"], 600))
            parts.append(svg_text(452, y, f"{pct:.1f}%", 13, COLORS["muted"], 600, "end"))
            parts.append(f'<rect x="28" y="{y+15}" width="424" height="11" rx="5.5" fill="{COLORS["track"]}"/>')
            bar_width = 424 * pct / 100
            if bar_width > 0:
                parts.append(f'<rect x="28" y="{y+15}" width="{bar_width:.2f}" height="11" rx="5.5" fill="{colors[index]}"/>')

    parts.append(svg_text(26, 222, "Calculated from language bytes reported by GitHub", 9, COLORS["muted"]))
    return "".join(parts)


def render_recent_activity(data: dict[str, Any] | None = None) -> str:
    parts = [svg_start(1000, 260, "GitHub contributions in the last 15 days", "Daily contribution count over the most recent 15 calendar days.")]
    parts.append(svg_text(30, 37, "RECENT CONTRIBUTIONS", 13, COLORS["yellow"], 700, letter_spacing=1.8))
    parts.append(svg_text(30, 59, "LAST 15 DAYS", 10, COLORS["muted"], 600, letter_spacing=1.1))

    days = data.get("recent_days", []) if data else []
    if not days:
        today = datetime.now(timezone.utc).date()
        days = [{"date": (today - timedelta(days=14-i)).isoformat(), "count": 0} for i in range(15)]
        parts.append(svg_text(970, 40, "Waiting for first workflow run", 10, COLORS["muted"], 400, "end"))

    max_count = max((int(item.get("count", 0)) for item in days), default=0)
    plot_top = 91
    baseline = 194
    plot_height = baseline - plot_top
    x_start = 43
    step = 63
    bar_width = 32
    parts.append(f'<line x1="30" y1="{baseline}" x2="970" y2="{baseline}" stroke="{COLORS["border"]}" stroke-width="1"/>')

    for index, item in enumerate(days[-15:]):
        count = max(0, int(item.get("count", 0)))
        date_value = date.fromisoformat(item["date"])
        x = x_start + index * step
        if max_count > 0:
            height = max(4, (count / max_count) * plot_height)
        else:
            height = 4
        y = baseline - height
        fill = "url(#yellowGradient)" if count == max_count and count > 0 else "url(#blueGradient)" if count > 0 else COLORS["zero"]
        parts.append(f'<rect x="{x}" y="{y:.1f}" width="{bar_width}" height="{height:.1f}" rx="6" fill="{fill}"/>')
        if count > 0:
            parts.append(svg_text(x + bar_width/2, max(78, y-8), str(count), 10, COLORS["text"], 600, "middle"))
        parts.append(svg_text(x + bar_width/2, 218, date_value.strftime("%d/%m"), 9, COLORS["muted"], 400, "middle"))

    total = sum(int(item.get("count", 0)) for item in days[-15:])
    parts.append(svg_text(970, 236, f"{total:,} contributions in this period", 11, COLORS["text"], 600, "end"))
    if data:
        parts.append(svg_text(30, 236, f"Updated {data.get('generated_at', '')}", 9, COLORS["muted"]))
    return "".join(parts)


def write_placeholders() -> None:
    write_svg("overview.svg", render_overview())
    write_svg("languages.svg", render_languages())
    write_svg("recent-activity.svg", render_recent_activity())


def main() -> int:
    try:
        data = collect_data()
        write_svg("overview.svg", render_overview(data))
        write_svg("languages.svg", render_languages(data))
        write_svg("recent-activity.svg", render_recent_activity(data))
        print(
            "Analytics generated successfully: "
            f"{data['total_contributions']} lifetime contributions, "
            f"{data['stars']} stars, {data['forks']} forks, "
            f"{sum(day['count'] for day in data['recent_days'])} contributions / 15 days."
        )
        return 0
    except Exception as exc:  # Keep workflow logs useful if GitHub changes the API response.
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
