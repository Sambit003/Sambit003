#!/usr/bin/env python3
"""
Generate self-hosted editorial dark & light GitHub telemetry SVGs
for Sambit003/Sambit003 using only the Python standard library.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "Sambit003")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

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

SHORT_LANG_NAMES = {
    "TypeScript": "TS",
    "JavaScript": "JS",
    "Python": "Py",
    "PowerShell": "PS",
}

LEVEL_INDEX = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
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
            node { name }
          }
        }
      }
    }
    pullRequests(states: MERGED) {
      totalCount
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

THEMES = {
    "dark": {
        "hairline": "#262C36",
        "text": "#E6EDF3",
        "text_sec": "#8B949E",
        "muted": "#6E7681",
        "accent": "#E29B6B",
        "cell_zero": "#161B22",
        "cell_zero_stroke": "#21262D",
        "heatmap": ["#161B22", "#4B2F21", "#7D4930", "#B26B46", "#E29B6B"],
        "lang_ramp": ["#E29B6B", "#A27C64", "#7D8590", "#5C6570", "#48505A"],
        "sheen": "#FFF2E6",
        "sheen_opacity": "0.45",
    },
    "light": {
        "hairline": "#E5E7EB",
        "text": "#1F2328",
        "text_sec": "#57606A",
        "muted": "#8C959F",
        "accent": "#C46333",
        "cell_zero": "#F4F1EC",
        "cell_zero_stroke": "#E6E0D8",
        "heatmap": ["#F4F1EC", "#F0D5C4", "#E2AA8A", "#D38258", "#C46333"],
        "lang_ramp": ["#C46333", "#9B7B68", "#6E7781", "#939DA8", "#B4BDC6"],
        "sheen": "#FFFFFF",
        "sheen_opacity": "0.65",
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

    cal = user["contributionsCollection"]["contributionCalendar"]
    total_contribs = cal["totalContributions"]
    weeks = cal["weeks"][-52:]
    days = [d for w in weeks for d in w["contributionDays"]]

    active_days = 0
    best_day = 0
    longest_streak = 0
    cur_streak = 0
    for d in days:
        cnt = d["contributionCount"]
        if cnt > 0:
            active_days += 1
            cur_streak += 1
            if cur_streak > longest_streak:
                longest_streak = cur_streak
            if cnt > best_day:
                best_day = cnt
        else:
            cur_streak = 0

    lang_sizes: dict[str, int] = {}
    for r in repos:
        for edge in r["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in EXCLUDED_LANGS:
                continue
            lang_sizes[name] = lang_sizes.get(name, 0) + edge["size"]

    total_bytes = sum(lang_sizes.values()) or 1
    top_langs = [
        {"name": name, "pct": (size / total_bytes) * 100.0}
        for name, size in sorted(lang_sizes.items(), key=lambda kv: -kv[1])[:5]
    ]

    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    updated = dt.datetime.now(ist).strftime("%Y-%m-%d")

    return {
        "followers": followers,
        "public_repos": public_repos,
        "total_stars": total_stars,
        "merged_prs": merged_prs,
        "total_contribs": total_contribs,
        "active_days": active_days,
        "best_day": best_day,
        "longest_streak": longest_streak,
        "weeks": weeks,
        "top_langs": top_langs,
        "updated": updated,
    }


def build_month_labels(weeks: list[dict]) -> list[tuple[int, str]]:
    labels: list[tuple[int, str]] = []
    last_month = -1
    total = len(weeks)
    for idx, week in enumerate(weeks):
        days = week["contributionDays"]
        if not days:
            continue
        m = int(days[0]["date"][5:7]) - 1
        if m == last_month:
            continue
        last_month = m
        if idx == 0 and total > 1:
            next_days = weeks[1]["contributionDays"]
            if next_days and int(next_days[0]["date"][5:7]) - 1 != m:
                continue
        if idx >= total - 2:
            continue
        labels.append((idx, MONTH_NAMES[m]))
    return labels


def render_svg(metrics: dict, mode: str) -> str:
    t = THEMES[mode]
    weeks = metrics["weeks"]
    n_weeks = len(weeks)

    cell = 13.4
    step = (880.0 - cell) / max(n_weeks - 1, 1)
    grid_top = 56.0

    # Month labels
    month_parts: list[str] = []
    for w_idx, label in build_month_labels(weeks):
        mx = w_idx * step
        month_parts.append(
            f'<text x="{mx:.1f}" y="45" class="mono" font-size="9.5" fill="{t["muted"]}">{label}</text>'
        )

    # Heatmap columns with continuous calm left-to-right tidal wave (visible whenever scrolled into view)
    week_groups: list[str] = []
    ember_idx = 0
    for w_idx, week in enumerate(weeks):
        cx = w_idx * step
        # Negative stagger across 6.4s cycle keeps the wave smoothly gliding left -> right continuously
        wave_delay = -(6.4 - (w_idx * 0.055))
        rects: list[str] = []
        for d_idx, day in enumerate(week["contributionDays"]):
            cy = grid_top + d_idx * step
            lvl = LEVEL_INDEX.get(day.get("contributionLevel", "NONE"), 0)
            fill = t["heatmap"][lvl]
            if lvl == 0:
                rects.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell}" height="{cell}" rx="3" '
                    f'fill="{fill}" stroke="{t["cell_zero_stroke"]}" stroke-width="0.7"/>'
                )
            elif lvl >= 3:
                phase_s = -(ember_idx % 6) * 0.65
                ember_idx += 1
                rects.append(
                    f'<rect class="ember" style="animation-delay:{phase_s:.2f}s" '
                    f'x="{cx:.1f}" y="{cy:.1f}" width="{cell}" height="{cell}" rx="3" fill="{fill}"/>'
                )
            else:
                rects.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell}" height="{cell}" rx="3" fill="{fill}"/>'
                )
        week_groups.append(
            f'<g class="wk" style="animation-delay:{wave_delay:.2f}s">{"".join(rects)}</g>'
        )

    # Legend swatches flush right of grid (y=183)
    legend_y = 183
    swatch_parts: list[str] = []
    swatch_start = 784
    for lvl in range(5):
        sx = swatch_start + lvl * 13
        fill = t["heatmap"][lvl]
        stroke = f' stroke="{t["cell_zero_stroke"]}" stroke-width="0.7"' if lvl == 0 else ""
        swatch_parts.append(
            f'<rect x="{sx}" y="{legend_y}" width="10" height="10" rx="2.3" fill="{fill}"{stroke}/>'
        )

    # Bottom right tonal language bar
    langs = metrics["top_langs"]
    bar_x = 468.0
    bar_y = 240.0
    bar_w = 412.0
    bar_h = 4.5
    gap = 2.5
    pct_sum = sum(l["pct"] for l in langs) or 100.0
    usable_w = bar_w - gap * max(len(langs) - 1, 0)

    seg_parts: list[str] = []
    cx = bar_x
    for idx, lang in enumerate(langs):
        col = t["lang_ramp"][min(idx, len(t["lang_ramp"]) - 1)]
        w = max(usable_w * (lang["pct"] / pct_sum), 5.0)
        if idx == len(langs) - 1:
            w = max(bar_x + bar_w - cx, 4.0)
        seg_parts.append(
            f'<rect x="{cx:.1f}" y="{bar_y}" width="{w:.1f}" height="{bar_h}" rx="2.2" fill="{col}"/>'
        )
        cx += w + gap

    lang_readout = "  ·  ".join(
        f"{SHORT_LANG_NAMES.get(l['name'], l['name'])} {l['pct']:.1f}%" for l in langs
    )

    stats_summary = (
        f"{metrics['active_days']} active days · peak {metrics['best_day']}/day · "
        f"{metrics['longest_streak']}d streak"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="288" viewBox="0 0 880 288" fill="none" role="img" aria-label="GitHub Activity for {html.escape(USERNAME)}">
  <defs>
    <clipPath id="langBarClip">
      <rect x="468" y="239" width="412" height="6.5" rx="2.2"/>
    </clipPath>
    <linearGradient id="sheenGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t['sheen']}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{t['sheen']}" stop-opacity="{t['sheen_opacity']}"/>
      <stop offset="100%" stop-color="{t['sheen']}" stop-opacity="0"/>
    </linearGradient>
    <style>
      .serif {{ font-family: Georgia, 'Times New Roman', Cambria, serif; }}
      .sans  {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
      .mono  {{ font-family: ui-monospace, SFMono-Regular, 'JetBrains Mono', Menlo, Monaco, Consolas, monospace; }}

      /* Calm continuous left-to-right tidal wave across the 52 weeks */
      @keyframes weekWave {{
        0%, 100% {{ opacity: 0.72; }}
        18%      {{ opacity: 1; }}
        36%      {{ opacity: 0.72; }}
      }}

      /* Warm ember shimmer on peak contribution days */
      @keyframes emberPulse {{
        0%, 100% {{ opacity: 1; }}
        50%      {{ opacity: 0.52; }}
      }}

      /* Subtle light sheen gliding across the tonal language bar */
      @keyframes sheenSweep {{
        0%   {{ transform: translateX(-110px); }}
        42%  {{ transform: translateX(460px); }}
        100% {{ transform: translateX(460px); }}
      }}

      /* Live sync indicator halo */
      @keyframes syncPing {{
        0%   {{ opacity: 0.75; transform: scale(1); }}
        80%  {{ opacity: 0; transform: scale(2.8); }}
        100% {{ opacity: 0; transform: scale(2.8); }}
      }}

      .wk {{ animation: weekWave 6.4s ease-in-out infinite; }}
      .ember {{ animation: emberPulse 3.6s ease-in-out infinite; }}
      .bar-sheen {{ animation: sheenSweep 4.8s cubic-bezier(0.37, 0, 0.63, 1) infinite; }}
      .sync-halo {{
        transform-box: fill-box;
        transform-origin: center;
        animation: syncPing 2.8s cubic-bezier(0.23, 1, 0.32, 1) infinite;
      }}

      @media (prefers-reduced-motion: reduce) {{
        .wk, .ember, .bar-sheen, .sync-halo {{ animation: none; }}
        .wk {{ opacity: 1; }}
        .bar-sheen, .sync-halo {{ opacity: 0; }}
      }}
    </style>
  </defs>

  <!-- Top hairline & editorial header -->
  <line x1="0" y1="0.5" x2="880" y2="0.5" stroke="{t['hairline']}" stroke-width="1"/>
  <text x="0" y="24" class="mono" font-size="11.5" fill="{t['text_sec']}">
    <tspan font-weight="600" fill="{t['text']}">{metrics['total_contribs']:,}</tspan>
    <tspan> contributions in the last year</tspan>
  </text>
  <text x="880" y="24" text-anchor="end" class="mono" font-size="10.5" fill="{t['muted']}">{html.escape(stats_summary)}</text>

  <!-- 52-week single-hue heatmap -->
  {"".join(month_parts)}
  {"".join(week_groups)}

  <!-- Heatmap footer strip -->
  <circle class="sync-halo" cx="7" cy="188" r="2.4" fill="none" stroke="{t['accent']}" stroke-width="0.9"/>
  <circle cx="7" cy="188" r="2.2" fill="{t['accent']}"/>
  <text x="18" y="191.5" class="mono" font-size="10" fill="{t['muted']}">@{html.escape(USERNAME)} · synced {metrics['updated']}</text>
  <text x="776" y="191.5" text-anchor="end" class="mono" font-size="9.5" fill="{t['muted']}">Less</text>
  {"".join(swatch_parts)}
  <text x="880" y="191.5" text-anchor="end" class="mono" font-size="9.5" fill="{t['muted']}">More</text>
  <line x1="0" y1="208.5" x2="880" y2="208.5" stroke="{t['hairline']}" stroke-width="1"/>

  <!-- Borderless editorial metrics ledger -->
  <text x="0" y="229" class="mono" font-size="9" fill="{t['muted']}" letter-spacing="1.0">MERGED PRS</text>
  <text x="0" y="256" class="serif" font-size="23" font-weight="400" fill="{t['text']}">{metrics['merged_prs']:,}</text>
  <text x="0" y="270" class="mono" font-size="9.5" fill="{t['muted']}">all-time</text>

  <text x="150" y="229" class="mono" font-size="9" fill="{t['muted']}" letter-spacing="1.0">STARS</text>
  <text x="150" y="256" class="serif" font-size="23" font-weight="400" fill="{t['text']}">{metrics['total_stars']:,}</text>
  <text x="150" y="270" class="mono" font-size="9.5" fill="{t['muted']}">{metrics['public_repos']} public repos</text>

  <text x="300" y="229" class="mono" font-size="9" fill="{t['muted']}" letter-spacing="1.0">FOLLOWERS</text>
  <text x="300" y="256" class="serif" font-size="23" font-weight="400" fill="{t['text']}">{metrics['followers']:,}</text>
  <text x="300" y="270" class="mono" font-size="9.5" fill="{t['muted']}">community</text>

  <!-- Subtle column rule -->
  <line x1="440" y1="221" x2="440" y2="271" stroke="{t['hairline']}" stroke-width="1"/>

  <!-- Tonal language footprint with ambient sheen sweep -->
  <text x="468" y="229" class="mono" font-size="9" fill="{t['muted']}" letter-spacing="1.0">LANGUAGE FOOTPRINT</text>
  <text x="880" y="229" text-anchor="end" class="mono" font-size="9" fill="{t['muted']}" letter-spacing="0.6">OWNED CODEBASES</text>
  <g clip-path="url(#langBarClip)">
    {"".join(seg_parts)}
    <rect class="bar-sheen" x="468" y="239" width="96" height="6.5" fill="url(#sheenGrad)"/>
  </g>
  <text x="468" y="264" class="mono" font-size="10" fill="{t['text_sec']}">{html.escape(lang_readout)}</text>

  <!-- Bottom hairline -->
  <line x1="0" y1="287.5" x2="880" y2="287.5" stroke="{t['hairline']}" stroke-width="1"/>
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
