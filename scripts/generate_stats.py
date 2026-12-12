#!/usr/bin/env python3
"""
Generate self-hosted editorial dark & light GitHub telemetry SVGs
for Sambit003/Sambit003 using only the Python standard library.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "Sambit003")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

EXCLUDED_LANGS = {
    "HTML",
    "CSS",
    "SCSS",
    "CMake",
    "Makefile",
    "Dockerfile",
    "Jupyter Notebook",
    "Batchfile",
    "Rich Text Format",
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    pullRequests(states: MERGED) {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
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

THEMES = {
    "dark": {
        "bg": "#141210",
        "surface": "#1C1815",
        "border": "#2D2622",
        "hairline": "#28221E",
        "text": "#F5EFE8",
        "text_sec": "#C7BBB0",
        "muted": "#8C7E72",
        "accent": "#E89B5B",
        "accent_soft": "#593B23",
        "green": "#6BB587",
        "bar_zero": "#27211D",
        "bar_mid": "#9E6439",
        "bar_hi": "#E89B5B",
        "bar_peak": "#6BB587",
        "glow": "#E89B5B",
        "glow_opacity": "0.09",
    },
    "light": {
        "bg": "#FAF6F0",
        "surface": "#FFFFFF",
        "border": "#E5DBD0",
        "hairline": "#E5DBD0",
        "text": "#1F1A16",
        "text_sec": "#4D423A",
        "muted": "#7D7066",
        "accent": "#C46333",
        "accent_soft": "#EBCBB9",
        "green": "#2D6A4F",
        "bar_zero": "#EAE1D6",
        "bar_mid": "#D89A77",
        "bar_hi": "#C46333",
        "bar_peak": "#2D6A4F",
        "glow": "#C46333",
        "glow_opacity": "0.06",
    },
}

LANG_COLOR_OVERRIDES = {
    "dark": {
        "C": "#9AA5B1",
        "C++": "#E87A90",
        "Go": "#4CC3E0",
        "TypeScript": "#5B9EE8",
        "Python": "#E2B55A",
        "Rust": "#DEA584",
        "Shell": "#8CD790",
        "Java": "#D8965A",
    },
    "light": {
        "C": "#5C6670",
        "C++": "#C94A67",
        "Go": "#008CB3",
        "TypeScript": "#2B6CB0",
        "Python": "#C28B21",
        "Rust": "#B85D32",
        "Shell": "#3F8E47",
        "Java": "#B07219",
    },
}


def fetch_github_data(username: str, token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "Sambit003-Profile-Telemetry",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {detail}") from exc

    if "errors" in body:
        raise RuntimeError(f"GitHub GraphQL errors: {body['errors']}")
    return body["data"]["user"]


def compute_metrics(user: dict) -> dict:
    repos = user["repositories"]["nodes"]
    public_repos = user["repositories"]["totalCount"]
    total_stars = sum(r["stargazerCount"] for r in repos)
    followers = user["followers"]["totalCount"]
    merged_prs = user["pullRequests"]["totalCount"]

    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    total_contribs = cal["totalContributions"]
    commits = cc["totalCommitContributions"]
    prs = cc["totalPullRequestContributions"]
    issues = cc["totalIssueContributions"]

    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    active_days = sum(1 for d in days if d["contributionCount"] > 0)

    best_streak = 0
    cur = 0
    for d in days:
        if d["contributionCount"] > 0:
            cur += 1
            best_streak = max(best_streak, cur)
        else:
            cur = 0

    current_streak = 0
    for idx, d in enumerate(reversed(days)):
        if d["contributionCount"] > 0:
            current_streak += 1
        elif idx == 0:
            continue
        else:
            break

    weekly_26 = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks[-26:]]

    lang_sizes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    for r in repos:
        for edge in r["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in EXCLUDED_LANGS:
                continue
            lang_sizes[name] = lang_sizes.get(name, 0) + edge["size"]
            if name not in lang_colors and edge["node"].get("color"):
                lang_colors[name] = edge["node"]["color"]

    total_bytes = sum(lang_sizes.values()) or 1
    sorted_langs = sorted(lang_sizes.items(), key=lambda kv: -kv[1])[:6]
    top_langs = [
        {
            "name": name,
            "pct": (size / total_bytes) * 100.0,
            "color": lang_colors.get(name, "#888888"),
        }
        for name, size in sorted_langs
    ]

    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    updated = dt.datetime.now(ist).strftime("%Y-%m-%d")

    return {
        "followers": followers,
        "public_repos": public_repos,
        "total_stars": total_stars,
        "merged_prs": merged_prs,
        "total_contribs": total_contribs,
        "commits": commits,
        "prs": prs,
        "issues": issues,
        "best_streak": best_streak,
        "current_streak": current_streak,
        "active_days": active_days,
        "weekly_26": weekly_26,
        "top_langs": top_langs,
        "updated": updated,
    }


def fmt_int(n: int) -> str:
    return f"{n:,}"


def render_svg(metrics: dict, mode: str) -> str:
    t = THEMES[mode]
    color_map = LANG_COLOR_OVERRIDES[mode]

    # Left column: 4 metric tiles (2x2 grid)
    streak_value = f"{metrics['best_streak']}d"
    streak_sub = (
        f"{metrics['current_streak']}d current · {metrics['active_days']} active days"
        if metrics["current_streak"] > 0
        else f"{metrics['active_days']} active days / yr"
    )
    tiles = [
        (
            "CONTRIBUTIONS (1Y)",
            fmt_int(metrics["total_contribs"]),
            f"{metrics['commits']} commits · {metrics['prs']} PRs",
            t["accent"],
        ),
        (
            "MERGED PULL REQUESTS",
            fmt_int(metrics["merged_prs"]),
            "all-time merged on GitHub",
            t["green"],
        ),
        (
            "LONGEST STREAK",
            streak_value,
            streak_sub,
            t["accent"],
        ),
        (
            "STARS & FOLLOWERS",
            fmt_int(metrics["total_stars"]),
            f"{fmt_int(metrics['followers'])} followers · {metrics['public_repos']} repos",
            t["green"],
            True,
        ),
    ]

    tile_svg_parts: list[str] = []
    positions = [(24, 58), (206, 58), (24, 160), (206, 160)]
    for (x, y), tile in zip(positions, tiles):
        label, val, sub, bar_col = tile[:4]
        is_star = len(tile) > 4 and tile[4]
        star_icon = ""
        if is_star:
            # Place a clean vector star glyph right after the numeric count
            star_x = 14 + len(val) * 14.8 + 6
            star_icon = (
                f'<path transform="translate({star_x:.1f}, 40.5) scale(0.78)" '
                f'd="M10 1.5l2.6 5.3 5.8.8-4.2 4.1 1 5.8L10 14.8 4.8 17.5l1-5.8-4.2-4.1 5.8-.8z" '
                f'fill="{t["accent"]}"/>'
            )
        tile_svg_parts.append(
            f"""
    <g transform="translate({x}, {y})">
      <rect width="170" height="88" rx="9" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
      <rect x="0" y="14" width="2.5" height="16" rx="1.2" fill="{bar_col}"/>
      <text x="14" y="25" class="mono" font-size="9" font-weight="600" fill="{t['muted']}" letter-spacing="0.9">{html.escape(label)}</text>
      <text x="14" y="57" class="serif" font-size="26" font-weight="500" fill="{t['text']}" letter-spacing="-0.4">{html.escape(val)}</text>
      {star_icon}
      <text x="14" y="75" class="mono" font-size="9" fill="{t['muted']}">{html.escape(sub)}</text>
    </g>"""
        )

    # Right upper: Language segmented bar + 3x2 legend
    bar_x = 420
    bar_y = 82
    bar_total_w = 432
    bar_h = 9
    gap = 2.5

    langs = metrics["top_langs"]
    pct_sum = sum(l["pct"] for l in langs) or 100.0
    usable_w = bar_total_w - gap * max(len(langs) - 1, 0)

    seg_parts: list[str] = []
    cursor_x = float(bar_x)
    for i, lang in enumerate(langs):
        col = color_map.get(lang["name"], lang["color"])
        raw_w = usable_w * (lang["pct"] / pct_sum)
        w = max(raw_w, 6.0)
        if i == len(langs) - 1:
            w = max(bar_x + bar_total_w - cursor_x, 4.0)
        seg_parts.append(
            f'<rect x="{cursor_x:.1f}" y="{bar_y}" width="{w:.1f}" height="{bar_h}" rx="3.5" fill="{col}"/>'
        )
        cursor_x += w + gap

    legend_parts: list[str] = []
    for i, lang in enumerate(langs):
        col = color_map.get(lang["name"], lang["color"])
        row = i // 3
        col_idx = i % 3
        lx = 420 + col_idx * 148
        ly = 112 + row * 20
        legend_parts.append(
            f"""
    <circle cx="{lx + 4}" cy="{ly - 3.5}" r="3.5" fill="{col}"/>
    <text x="{lx + 14}" y="{ly}" class="sans" font-size="11" font-weight="500" fill="{t['text_sec']}">{html.escape(lang['name'])}</text>
    <text x="{lx + 132}" y="{ly}" text-anchor="end" class="mono" font-size="10" fill="{t['muted']}">{lang['pct']:.1f}%</text>"""
        )

    # Right lower: 26-week cadence bar chart
    weekly = metrics["weekly_26"]
    max_wk = max(weekly) if weekly else 1
    max_wk = max(max_wk, 1)
    chart_x = 420
    chart_base_y = 228
    chart_max_h = 46
    bar_w = 11.5
    step = 16.85  # 25*16.85 + 11.5 = 432.75

    cadence_parts: list[str] = []
    for idx, cnt in enumerate(weekly):
        bx = chart_x + idx * step
        if cnt == 0:
            bh = 3.5
            fill = t["bar_zero"]
        else:
            ratio = math.sqrt(cnt / max_wk)
            bh = max(6.0, ratio * chart_max_h)
            if cnt == max_wk:
                fill = t["bar_peak"]
            elif ratio >= 0.55:
                fill = t["bar_hi"]
            else:
                fill = t["bar_mid"]
        by = chart_base_y - bh
        cadence_parts.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w}" height="{bh:.1f}" rx="2.8" fill="{fill}"/>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="270" viewBox="0 0 880 270" fill="none" role="img" aria-label="GitHub Telemetry for {html.escape(USERNAME)}">
  <defs>
    <radialGradient id="statsGlow" cx="85%" cy="20%" r="50%">
      <stop offset="0%" stop-color="{t['glow']}" stop-opacity="{t['glow_opacity']}"/>
      <stop offset="100%" stop-color="{t['bg']}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="statsClip">
      <rect x="0.5" y="0.5" width="879" height="269" rx="14"/>
    </clipPath>
    <style>
      .serif {{ font-family: Georgia, 'Times New Roman', Cambria, serif; }}
      .sans  {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
      .mono  {{ font-family: ui-monospace, SFMono-Regular, 'JetBrains Mono', Menlo, Monaco, Consolas, monospace; }}
      @keyframes pulseLive {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.35; }}
      }}
      .dot-live {{ animation: pulseLive 2.8s ease-in-out infinite; }}
    </style>
  </defs>

  <g clip-path="url(#statsClip)">
    <rect width="880" height="270" fill="{t['bg']}"/>
    <rect width="880" height="270" fill="url(#statsGlow)"/>

    <!-- Header hairline & column divider -->
    <line x1="0" y1="40" x2="880" y2="40" stroke="{t['hairline']}" stroke-width="1"/>
    <line x1="398" y1="40" x2="398" y2="270" stroke="{t['hairline']}" stroke-width="1"/>

    <!-- Header bar -->
    <text x="24" y="24" class="mono" font-size="10" font-weight="600" fill="{t['muted']}" letter-spacing="1.2">GITHUB TELEMETRY · @{html.escape(USERNAME.upper())}</text>
    <circle class="dot-live" cx="678" cy="20.5" r="3" fill="{t['green']}"/>
    <text x="856" y="24" text-anchor="end" class="mono" font-size="10" fill="{t['muted']}" letter-spacing="0.6">SYNCED {metrics['updated']} · DAILY</text>

    <!-- Left 2x2 Metric Grid -->
    {"".join(tile_svg_parts)}

    <!-- Right Upper: Language Footprint -->
    <text x="420" y="68" class="mono" font-size="9.5" font-weight="600" fill="{t['muted']}" letter-spacing="1.1">LANGUAGE FOOTPRINT</text>
    <text x="852" y="68" text-anchor="end" class="mono" font-size="9.5" fill="{t['muted']}" letter-spacing="0.6">OWNED PUBLIC CODEBASES</text>
    {"".join(seg_parts)}
    {"".join(legend_parts)}

    <!-- Hairline divider inside right panel -->
    <line x1="420" y1="150" x2="852" y2="150" stroke="{t['hairline']}" stroke-width="1"/>

    <!-- Right Lower: 26-Week Contribution Cadence -->
    <text x="420" y="170" class="mono" font-size="9.5" font-weight="600" fill="{t['muted']}" letter-spacing="1.1">26-WEEK CONTRIBUTION CADENCE</text>
    <text x="852" y="170" text-anchor="end" class="mono" font-size="9.5" fill="{t['green']}" letter-spacing="0.6">PEAK {max_wk}/WK</text>
    {"".join(cadence_parts)}
    <line x1="420" y1="232" x2="852" y2="232" stroke="{t['hairline']}" stroke-width="1"/>
    <text x="420" y="247" class="mono" font-size="8.5" fill="{t['muted']}" letter-spacing="0.6">6 MONTHS AGO</text>
    <text x="636" y="247" text-anchor="middle" class="mono" font-size="8.5" fill="{t['muted']}" letter-spacing="0.6">3 MONTHS AGO</text>
    <text x="852" y="247" text-anchor="end" class="mono" font-size="8.5" fill="{t['muted']}" letter-spacing="0.6">THIS WEEK</text>
  </g>

  <rect x="0.5" y="0.5" width="879" height="269" rx="14" stroke="{t['border']}" stroke-width="1"/>
</svg>
"""


def main() -> int:
    if not TOKEN:
        print("Error: GITHUB_TOKEN or GH_TOKEN environment variable is required.", file=sys.stderr)
        return 1

    user = fetch_github_data(USERNAME, TOKEN)
    metrics = compute_metrics(user)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for mode in ("dark", "light"):
        out_path = ASSETS_DIR / f"stats-{mode}.svg"
        out_path.write_text(render_svg(metrics, mode), encoding="utf-8")
        print(f"Wrote {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
