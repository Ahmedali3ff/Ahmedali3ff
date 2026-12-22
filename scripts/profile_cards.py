#!/usr/bin/env python3
"""Render the profile README cards (stats, top languages, milestones) as SVG.

Everything is generated from the public GitHub API, so the cards never depend on
a third-party image service that can rate-limit, go paid or disappear. Run it with
a token for a higher rate limit:

    GITHUB_TOKEN=... python3 scripts/profile_cards.py

Outputs (all committed to the repo, referenced by raw.githubusercontent.com):
    profile/stats.svg
    profile/top-langs.svg
    profile/trophy.svg
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import re
from datetime import datetime, timezone

USER = os.environ.get("PROFILE_USER", "Ahmedali3ff")
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "profile")

# ---------------------------------------------------------------- api helpers


def api(url: str) -> dict | list:
    req = urllib.request.Request(url)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "profile-cards")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def search_total(path: str) -> int | None:
    try:
        return int(api(f"https://api.github.com/search/{path}").get("total_count", 0))
    except Exception:
        return None


def collect_contributions() -> dict:
    """Streaks and totals from the public contribution calendar."""
    req = urllib.request.Request(
        f"https://github.com/users/{USER}/contributions",
        headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            html = r.read().decode("utf-8", "replace")
    except Exception:
        return {}

    dates = re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"', html)
    tips = re.findall(r"<tool-tip[^>]*>([^<]*)</tool-tip>", html)
    counts: dict[str, int] = {}
    for date, tip in zip(dates, tips):
        m = re.match(r"(No|\d+)\s+contribution", tip.strip())
        if m:
            counts[date] = 0 if m.group(1) == "No" else int(m.group(1))
    if not counts:
        return {}

    days = sorted(counts)
    longest = run = 0
    for d in days:
        run = run + 1 if counts[d] > 0 else 0
        longest = max(longest, run)
    current = 0
    for d in reversed(days):
        if counts[d] > 0:
            current += 1
        else:
            break
    return {
        "total": sum(counts.values()),
        "active_days": sum(1 for v in counts.values() if v > 0),
        "longest_streak": longest,
        "current_streak": current,
        "tracked_days": len(days),
    }


def collect() -> dict:
    user = api(f"https://api.github.com/users/{USER}")
    repos = []
    page = 1
    while True:
        chunk = api(f"https://api.github.com/users/{USER}/repos?per_page=100&page={page}")
        repos.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1

    languages: dict[str, int] = {}
    for repo in repos:
        if repo.get("fork"):
            continue
        try:
            langs = api(repo["languages_url"])
        except urllib.error.HTTPError:
            continue
        for name, size in langs.items():
            languages[name] = languages.get(name, 0) + int(size)

    contributions = collect_contributions()

    return {
        "commits": search_total(f"commits?q=author%3A{USER}"),
        "prs": search_total(f"issues?q=author%3A{USER}+type%3Apr"),
        "contributions": contributions,
        "repos": user.get("public_repos", len(repos)),
        "stars": sum(int(r.get("stargazers_count", 0)) for r in repos),
        "followers": user.get("followers", 0),
        "following": user.get("following", 0),
        "since": (user.get("created_at") or "")[:10],
        "languages": languages,
        "generated": datetime.now(timezone.utc).strftime("%b %d, %Y"),
    }


# ---------------------------------------------------------------- svg helpers

FONT = (
    "ui-sans-serif,-apple-system,BlinkMacSystemFont,'Segoe UI',"
    "Helvetica,Arial,sans-serif"
)

# Light first, dark override. Rendered inside <img> by GitHub, so the media query
# is what gives the cards a dark-mode version.
STYLE = """
    .card { fill: #ffffff; stroke: #d8dee4; }
    .title { fill: #1f2328; }
    .muted { fill: #656d76; }
    .accent { fill: #0969da; }
    .track { fill: #eaeef2; }
    .bar1 { fill: #0969da; } .bar2 { fill: #1a7f37; } .bar3 { fill: #8250df; }
    .bar4 { fill: #bc4c00; } .bar5 { fill: #cf222e; } .bar6 { fill: #0a7ea4; }
    @media (prefers-color-scheme: dark) {
      .card { fill: #0d1117; stroke: #30363d; }
      .title { fill: #e6edf3; }
      .muted { fill: #8b949e; }
      .accent { fill: #58a6ff; }
      .track { fill: #21262d; }
      .bar1 { fill: #58a6ff; } .bar2 { fill: #3fb950; } .bar3 { fill: #a371f7; }
      .bar4 { fill: #db6d28; } .bar5 { fill: #f85149; } .bar6 { fill: #39c5cf; }
    }
"""


def esc(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def frame(width: int, height: int, body: str, label: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(label)}">
  <style>{STYLE}</style>
  <rect class="card" x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" stroke-width="1"/>
{body}
</svg>
"""


def stats_svg(d: dict) -> str:
    contrib = d.get("contributions") or {}
    tiles = []
    if d.get("commits") is not None:
        tiles.append(("Commits", f"{d['commits']:,}"))
    if d.get("prs") is not None:
        tiles.append(("Pull requests", f"{d['prs']:,}"))
    if contrib.get("total") is not None:
        tiles.append(("Contributions", f"{contrib['total']:,}"))
    tiles.append(("Repositories", f"{d['repos']:,}"))
    tiles = tiles[:4]

    w, h = 495, 130
    col = w / len(tiles)
    parts = []
    for i, (label, value) in enumerate(tiles):
        cx = col * i + col / 2
        parts.append(
            f'  <text class="accent" x="{cx:.0f}" y="62" text-anchor="middle" '
            f'font-family="{FONT}" font-size="30" font-weight="700">{esc(value)}</text>'
        )
        parts.append(
            f'  <text class="muted" x="{cx:.0f}" y="86" text-anchor="middle" '
            f'font-family="{FONT}" font-size="12">{esc(label)}</text>'
        )
        if i:
            x = col * i
            parts.append(
                f'  <line x1="{x:.0f}" y1="34" x2="{x:.0f}" y2="94" '
                f'stroke="#d8dee4" stroke-width="1" opacity="0.6"/>'
            )
    parts.append(
        f'  <text class="muted" x="{w / 2:.0f}" y="115" text-anchor="middle" '
        f'font-family="{FONT}" font-size="10" opacity="0.8">github.com/{esc(USER)} · last 12 months</text>'
    )
    return frame(w, h, "\n".join(parts), f"{USER} GitHub stats")


def top_langs_svg(d: dict) -> str:
    langs = sorted(d["languages"].items(), key=lambda kv: kv[1], reverse=True)[:6]
    total = sum(size for _, size in langs) or 1
    w = 495
    row = 27
    top = 44
    h = top + row * max(len(langs), 1) + 12
    parts = [
        f'  <text class="title" x="22" y="27" font-family="{FONT}" font-size="14" '
        f'font-weight="600">Most used languages</text>'
    ]
    bar_x, bar_w = 132, w - 132 - 60
    for i, (name, size) in enumerate(langs):
        pct = size / total
        y = top + i * row
        parts.append(
            f'  <text class="muted" x="22" y="{y + 10}" font-family="{FONT}" '
            f'font-size="12">{esc(name)}</text>'
        )
        parts.append(
            f'  <rect class="track" x="{bar_x}" y="{y}" width="{bar_w}" height="9" rx="4.5"/>'
        )
        parts.append(
            f'  <rect class="bar{i % 6 + 1}" x="{bar_x}" y="{y}" '
            f'width="{max(bar_w * pct, 4):.1f}" height="9" rx="4.5"/>'
        )
        parts.append(
            f'  <text class="muted" x="{w - 22}" y="{y + 9}" text-anchor="end" '
            f'font-family="{FONT}" font-size="11">{pct * 100:.0f}%</text>'
        )
    return frame(w, h, "\n".join(parts), f"{USER} most used languages")


def trophy_svg(d: dict) -> str:
    contrib = d.get("contributions") or {}
    try:
        years = (
            datetime.now(timezone.utc)
            - datetime.strptime(d["since"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        ).days / 365.25
        since = f"{years:.1f} yr"
    except Exception:
        since = "-"

    badges = [
        ("Current streak", f"{contrib.get('current_streak', 0)} d"),
        ("Longest streak", f"{contrib.get('longest_streak', 0)} d"),
        ("Active days", f"{contrib.get('active_days', 0)}"),
        ("Languages", f"{len(d['languages'])}"),
        ("On GitHub", since),
    ]
    w, h = 495, 96
    tile = (w - 24) / len(badges)
    parts = []
    for i, (label, value) in enumerate(badges):
        x = 12 + i * tile
        cx = x + (tile - 8) / 2
        parts.append(
            f'  <rect class="track" x="{x:.0f}" y="14" width="{tile - 8:.0f}" height="68" rx="8"/>'
        )
        parts.append(
            f'  <text class="accent" x="{cx:.0f}" y="48" text-anchor="middle" '
            f'font-family="{FONT}" font-size="18" font-weight="700">{esc(value)}</text>'
        )
        parts.append(
            f'  <text class="muted" x="{cx:.0f}" y="66" text-anchor="middle" '
            f'font-family="{FONT}" font-size="10.5">{esc(label)}</text>'
        )
    return frame(w, h, "\n".join(parts), f"{USER} GitHub milestones")


def main() -> None:
    data = collect()
    os.makedirs(OUT_DIR, exist_ok=True)
    cards = {
        "stats.svg": stats_svg(data),
        "top-langs.svg": top_langs_svg(data),
        "trophy.svg": trophy_svg(data),
    }
    for name, svg in cards.items():
        path = os.path.join(OUT_DIR, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(svg)
        print(f"wrote {path}")
    print(
        "repos=%(repos)s stars=%(stars)s followers=%(followers)s "
        "languages=%(languages)s" % {**data, "languages": len(data["languages"])}
    )


if __name__ == "__main__":
    main()
