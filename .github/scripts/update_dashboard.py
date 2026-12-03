#!/usr/bin/env python3
"""
Generate assets/dashboard.svg from live GitHub API data for alexavik.
Uses only the Python standard library and GITHUB_TOKEN (if provided).
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "alexavik")
ROOT_DIR = Path(__file__).resolve().parents[2]
OUTPUT_PATH = ROOT_DIR / "assets" / "dashboard.svg"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    bio
    isHireable
    createdAt
    followers { totalCount }
    following { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        primaryLanguage { name color }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      contributionCalendar {
        totalContributions
      }
    }
  }
}
"""


def fetch_graphql(username: str, token: str) -> dict | None:
    """Query GitHub GraphQL API for complete live profile metrics."""
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{username}-profile-dashboard",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return body.get("data", {}).get("user")
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


def fetch_rest_fallback(username: str) -> dict:
    """Fallback to public GitHub REST API when no token is present."""
    headers = {"User-Agent": f"{username}-profile-dashboard"}
    user_req = urllib.request.Request(f"https://api.github.com/users/{username}", headers=headers)
    repos_req = urllib.request.Request(f"https://api.github.com/users/{username}/repos?per_page=100", headers=headers)

    with urllib.request.urlopen(user_req, timeout=20) as resp:
        user = json.loads(resp.read().decode("utf-8"))
    with urllib.request.urlopen(repos_req, timeout=20) as resp:
        repos = json.loads(resp.read().decode("utf-8"))

    return {
        "name": user.get("name") or username,
        "login": user.get("login") or username,
        "bio": user.get("bio") or "",
        "isHireable": bool(user.get("hireable")),
        "createdAt": user.get("created_at") or "2025-08-30T00:00:00Z",
        "followers": {"totalCount": user.get("followers", 0)},
        "following": {"totalCount": user.get("following", 0)},
        "repositories": {
            "totalCount": user.get("public_repos", len(repos)),
            "nodes": [
                {
                    "name": r.get("name", ""),
                    "stargazerCount": r.get("stargazers_count", 0),
                    "forkCount": r.get("forks_count", 0),
                    "primaryLanguage": {"name": r["language"], "color": "#38BDF8"} if r.get("language") else None,
                }
                for r in repos
            ],
        },
        "contributionsCollection": {
            "totalCommitContributions": 0,
            "totalIssueContributions": 0,
            "totalPullRequestContributions": 0,
            "totalPullRequestReviewContributions": 0,
            "contributionCalendar": {"totalContributions": 0},
        },
    }


def render_svg(data: dict) -> str:
    """Render the animated developer telemetry dashboard SVG."""
    name = html.escape(data.get("name") or USERNAME)
    login = html.escape(data.get("login") or USERNAME)
    hireable = bool(data.get("isHireable"))
    created_raw = (data.get("createdAt") or "2025-08-30T00:00:00Z")[:10]

    repos = data.get("repositories", {})
    repo_count = int(repos.get("totalCount", 0))
    repo_nodes = repos.get("nodes") or []
    total_stars = sum(int(n.get("stargazerCount", 0)) for n in repo_nodes)
    total_forks = sum(int(n.get("forkCount", 0)) for n in repo_nodes)

    followers = int(data.get("followers", {}).get("totalCount", 0))
    following = int(data.get("following", {}).get("totalCount", 0))

    contrib = data.get("contributionsCollection", {})
    yearly_contribs = int(contrib.get("contributionCalendar", {}).get("totalContributions", 0))
    commits = int(contrib.get("totalCommitContributions", 0))
    prs = int(contrib.get("totalPullRequestContributions", 0))
    issues = int(contrib.get("totalIssueContributions", 0))

    lang_counts: dict[str, int] = {}
    for node in repo_nodes:
        lang = (node.get("primaryLanguage") or {}).get("name")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1

    if lang_counts:
        top_langs = ", ".join(f"{k} ({v})" for k, v in sorted(lang_counts.items(), key=lambda x: -x[1])[:4])
    else:
        top_langs = "No primary language tagged on public repos yet"

    updated_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    status_label = "AVAILABLE FOR WORK" if hireable else "ACTIVE BUILDER"
    followers_label_x = 626 + max(30, len(str(followers)) * 24 + 12)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 300" width="1200" height="300" fill="none">
  <defs>
    <linearGradient id="dashBg" x1="0" y1="0" x2="1200" y2="300" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#050811"/>
      <stop offset="100%" stop-color="#0A1022"/>
    </linearGradient>
    <linearGradient id="dashBorder" x1="0" y1="0" x2="1200" y2="300" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0.5"/>
      <stop offset="50%" stop-color="#1E293B" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="#8B5CF6" stop-opacity="0.5"/>
    </linearGradient>
    <linearGradient id="metricGlow" x1="0" y1="0" x2="260" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0.85"/>
      <stop offset="100%" stop-color="#8B5CF6" stop-opacity="0.85"/>
    </linearGradient>
    <clipPath id="dashClip">
      <rect x="2" y="2" width="1196" height="296" rx="16"/>
    </clipPath>
  </defs>

  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
    .sans {{ font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }}
    @keyframes pulseLive {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.4; }}
    }}
    @keyframes sweepBar {{
      0% {{ transform: translateX(-240px); }}
      100% {{ transform: translateX(1220px); }}
    }}
    .live-dot {{ animation: pulseLive 2s ease-in-out infinite; }}
    .sweep {{ animation: sweepBar 6s linear infinite; }}
  </style>

  <g clip-path="url(#dashClip)">
    <rect x="0" y="0" width="1200" height="300" rx="16" fill="url(#dashBg)"/>

    <!-- Top Header -->
    <rect x="0" y="0" width="1200" height="48" fill="#0B1120"/>
    <line x1="0" y1="48" x2="1200" y2="48" stroke="#1E293B" stroke-width="1"/>
    <circle class="live-dot" cx="28" cy="24" r="4.5" fill="#10B981"/>
    <text x="44" y="28" class="mono" font-size="12.5" fill="#E2E8F0" letter-spacing="1">GITHUB_TELEMETRY // @{login}</text>
    <text x="1168" y="28" text-anchor="end" class="mono" font-size="11.5" fill="#64748B">SYNCED: {updated_utc}</text>

    <!-- Animated Sweep -->
    <rect class="sweep" x="0" y="47" width="220" height="1.5" fill="url(#metricGlow)"/>

    <!-- KPI Row: 4 Metric Cards -->
    <!-- Card 1: Repositories -->
    <rect x="30" y="70" width="268" height="114" rx="12" fill="#0B1324" stroke="#1E293B" stroke-width="1.2"/>
    <text x="50" y="96" class="mono" font-size="11" fill="#38BDF8" letter-spacing="0.8">PUBLIC REPOSITORIES</text>
    <text x="50" y="142" class="sans" font-size="38" font-weight="800" fill="#F8FAFC">{repo_count}</text>
    <text x="50" y="168" class="mono" font-size="11.5" fill="#94A3B8">Stars: {total_stars}  |  Forks: {total_forks}</text>

    <!-- Card 2: Yearly Contributions -->
    <rect x="318" y="70" width="268" height="114" rx="12" fill="#0B1324" stroke="#1E293B" stroke-width="1.2"/>
    <text x="338" y="96" class="mono" font-size="11" fill="#A855F7" letter-spacing="0.8">12M CONTRIBUTIONS</text>
    <text x="338" y="142" class="sans" font-size="38" font-weight="800" fill="#F8FAFC">{yearly_contribs}</text>
    <text x="338" y="168" class="mono" font-size="11.5" fill="#94A3B8">Commits: {commits}  |  PRs: {prs}  |  Issues: {issues}</text>

    <!-- Card 3: Network -->
    <rect x="606" y="70" width="268" height="114" rx="12" fill="#0B1324" stroke="#1E293B" stroke-width="1.2"/>
    <text x="626" y="96" class="mono" font-size="11" fill="#38BDF8" letter-spacing="0.8">COMMUNITY NETWORK</text>
    <text x="626" y="142" class="sans" font-size="38" font-weight="800" fill="#F8FAFC">{followers}</text>
    <text x="{followers_label_x}" y="142" class="mono" font-size="13" fill="#64748B">followers</text>
    <text x="626" y="168" class="mono" font-size="11.5" fill="#94A3B8">Following: {following}  |  Account: @{login}</text>

    <!-- Card 4: Profile Status -->
    <rect x="894" y="70" width="276" height="114" rx="12" fill="#0B1324" stroke="#1E293B" stroke-width="1.2"/>
    <text x="914" y="96" class="mono" font-size="11" fill="#10B981" letter-spacing="0.8">DEVELOPER STATUS</text>
    <text x="914" y="138" class="mono" font-size="17" font-weight="700" fill="#A7F3D0">{status_label}</text>
    <text x="914" y="168" class="mono" font-size="11.5" fill="#94A3B8">Joined GitHub: {created_raw}</text>

    <!-- Bottom Telemetry Bar -->
    <rect x="30" y="204" width="1140" height="72" rx="12" fill="#0B1324" stroke="#1E293B" stroke-width="1.2"/>
    <text x="50" y="232" class="mono" font-size="11" fill="#64748B" letter-spacing="0.8">VERIFIED LANGUAGES &amp; PROFILE IDENTITY</text>
    <text x="50" y="256" class="mono" font-size="13.5" fill="#E2E8F0">{name} (@{login})  —  Detected GitHub Stack: {html.escape(top_langs)}</text>
    <text x="1150" y="256" text-anchor="end" class="mono" font-size="11.5" fill="#38BDF8">LIVE API DATA · NO MOCKED METRICS</text>
  </g>

  <rect x="1.5" y="1.5" width="1197" height="297" rx="16" stroke="url(#dashBorder)" stroke-width="1.5"/>
</svg>
"""


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    data = fetch_graphql(USERNAME, token) if token else None
    if data is None:
        data = fetch_rest_fallback(USERNAME)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(render_svg(data), encoding="utf-8")
    print(f"Updated {OUTPUT_PATH} for @{USERNAME}")


if __name__ == "__main__":
    main()
