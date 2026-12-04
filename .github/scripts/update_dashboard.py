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
import re
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "alexavik")
ROOT_DIR = Path(__file__).resolve().parents[2]
OUTPUT_PATH = ROOT_DIR / "assets" / "dashboard.svg"
HEATMAP_PATH = ROOT_DIR / "assets" / "heatmap.svg"
README_PATH = ROOT_DIR / "README.md"
PROJECTS_CONFIG_PATH = ROOT_DIR / ".github" / "featured-projects.json"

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
    repositories(first: 50, ownerAffiliations: OWNER, privacy: PUBLIC, orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        description
        url
        homepageUrl
        isFork
        isArchived
        stargazerCount
        forkCount
        pushedAt
        primaryLanguage { name color }
        languages(first: 5, orderBy: {field: SIZE, direction: DESC}) {
          nodes { name }
        }
        repositoryTopics(first: 6) {
          nodes { topic { name } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            weekday
          }
        }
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
    repos_req = urllib.request.Request(
        f"https://api.github.com/users/{username}/repos?sort=pushed&per_page=50", headers=headers
    )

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
                    "description": r.get("description") or "",
                    "url": r.get("html_url") or f"https://github.com/{username}/{r.get('name', '')}",
                    "homepageUrl": r.get("homepage") or "",
                    "isFork": bool(r.get("fork")),
                    "isArchived": bool(r.get("archived")),
                    "stargazerCount": r.get("stargazers_count", 0),
                    "forkCount": r.get("forks_count", 0),
                    "pushedAt": r.get("pushed_at") or "",
                    "primaryLanguage": {"name": r["language"], "color": "#38BDF8"} if r.get("language") else None,
                    "languages": {"nodes": [{"name": r["language"]}] if r.get("language") else []},
                    "repositoryTopics": {"nodes": [{"topic": {"name": t}} for t in (r.get("topics") or [])[:6]]},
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


def render_heatmap_svg(data: dict) -> str:
    """Render the glowing cyber contribution heatmap banner from live calendar data."""
    login = html.escape(data.get("login") or USERNAME)
    cal = data.get("contributionsCollection", {}).get("contributionCalendar", {})
    total = int(cal.get("totalContributions", 0))
    weeks = cal.get("weeks") or []

    # Normalize to the last 52 weeks
    if len(weeks) > 52:
        weeks = weeks[-52:]
    elif len(weeks) < 52:
        pad = [{"contributionDays": []} for _ in range(52 - len(weeks))]
        weeks = pad + weeks

    cell = 14
    gap = 6
    grid_w = 52 * cell + 51 * gap  # 728 + 306 = 1034
    start_x = (1200 - grid_w) // 2  # 83
    start_y = 66

    months_svg = []
    cells_svg = []
    last_month = ""
    month_names = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    for w_idx, week in enumerate(weeks):
        days_by_wd = {int(d.get("weekday", i)): d for i, d in enumerate(week.get("contributionDays") or [])}
        # Month header from first day in week
        first_day = (week.get("contributionDays") or [{}])[0]
        date_str = first_day.get("date", "")
        if len(date_str) >= 7:
            m_num = int(date_str[5:7])
            m_label = month_names[m_num] if 1 <= m_num <= 12 else ""
            if m_label and m_label != last_month and w_idx < 50:
                mx = start_x + w_idx * (cell + gap)
                months_svg.append(f'<text x="{mx}" y="56" class="mono" font-size="11" fill="#64748B">{m_label}</text>')
                last_month = m_label

        for wd in range(7):
            x = start_x + w_idx * (cell + gap)
            y = start_y + wd * (cell + gap)
            cnt = int(days_by_wd.get(wd, {}).get("contributionCount", 0))
            if cnt == 0:
                fill, stroke, op = "#0A1222", "#17253D", "0.95"
            elif cnt == 1:
                fill, stroke, op = "#1D4ED8", "#3B82F6", "0.9"
            elif cnt <= 3:
                fill, stroke, op = "#0EA5E9", "#38BDF8", "0.95"
            elif cnt <= 6:
                fill, stroke, op = "#38BDF8", "#BAE6FD", "1"
            else:
                fill, stroke, op = "#8B5CF6", "#DDD6FE", "1"
            cells_svg.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3.5" fill="{fill}" fill-opacity="{op}" stroke="{stroke}" stroke-width="0.8"/>'
            )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 228" width="1200" height="228" fill="none">
  <defs>
    <linearGradient id="hmBg" x1="0" y1="0" x2="1200" y2="228" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#04070F"/>
      <stop offset="100%" stop-color="#080F20"/>
    </linearGradient>
    <linearGradient id="hmBorder" x1="0" y1="0" x2="1200" y2="228" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0.45"/>
      <stop offset="50%" stop-color="#1E293B" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="#8B5CF6" stop-opacity="0.45"/>
    </linearGradient>
    <linearGradient id="hmSweep" x1="0" y1="0" x2="220" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0"/>
      <stop offset="50%" stop-color="#38BDF8" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#8B5CF6" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="hmClip">
      <rect x="2" y="2" width="1196" height="224" rx="16"/>
    </clipPath>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
    @keyframes sweepX {{
      0% {{ transform: translateX(-240px); }}
      100% {{ transform: translateX(1240px); }}
    }}
    @keyframes pulseDot {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.35; }}
    }}
    .hm-sweep {{ animation: sweepX 7s linear infinite; }}
    .hm-dot {{ animation: pulseDot 2.2s ease-in-out infinite; }}
  </style>
  <g clip-path="url(#hmClip)">
    <rect x="0" y="0" width="1200" height="228" rx="16" fill="url(#hmBg)"/>
    <text x="83" y="32" class="mono" font-size="13.5" fill="#E2E8F0" font-weight="700">{total} contributions in the last year</text>
    <rect x="1032" y="14" width="85" height="24" rx="6" fill="#0B1324" stroke="#1E3A5F" stroke-width="1"/>
    <text x="1074.5" y="30" text-anchor="middle" class="mono" font-size="11" fill="#38BDF8">Past year</text>
    {"".join(months_svg)}
    {"".join(cells_svg)}
    <rect class="hm-sweep" x="0" y="64" width="220" height="140" fill="url(#hmSweep)" fill-opacity="0.35"/>
    <circle class="hm-dot" cx="89" cy="212" r="3" fill="#10B981"/>
    <text x="100" y="216" class="mono" font-size="11" fill="#64748B">activity heatmap // @{login} contribution stream online</text>
    <text x="1117" y="216" text-anchor="end" class="mono" font-size="11" fill="#64748B">Less  ▪  ▪  ▪  ▪  More</text>
  </g>
  <rect x="1.5" y="1.5" width="1197" height="225" rx="16" stroke="url(#hmBorder)" stroke-width="1.5"/>
</svg>
"""


def infer_category(name: str, desc: str, topics: list[str], primary_lang: str) -> str:
    """Infer a concise engineering category from repository metadata."""
    haystack = " ".join([name, desc, *topics]).lower()
    if any(k in haystack for k in ("security", "phishing", "secret", "threat", "cyber", "recon", "vuln", "sentry")):
        return "Cybersecurity / Security Tooling"
    if any(k in haystack for k in ("telegram", "bot")):
        return "Telegram Bots / Automation"
    if any(k in haystack for k in ("rdp", "workflow", "action", "docker", "automation", "cli")):
        return "Automation / Infrastructure"
    if any(k in haystack for k in ("web", "react", "next", "html", "tailwind", "php", "studio")):
        return "Web Application"
    if primary_lang:
        return f"{primary_lang} Development"
    return "Public Repository"


def format_card_cell(card: dict) -> str:
    """Render a single <td> project card in GitHub-compatible HTML."""
    title = html.escape(card["title"])
    url = html.escape(card["url"], quote=True)
    category = html.escape(card["category"])
    status = html.escape(card["status"])
    desc = html.escape(card["description"])
    cta = html.escape(card.get("cta", "View Repository →"))
    stack_tags = " ".join(f"<code>{html.escape(s)}</code>" for s in card.get("stack", [])[:6])
    return (
        '    <td width="50%" valign="top">\n'
        f'      <h3><a href="{url}">{title}</a></h3>\n'
        f'      <p><sub><strong>CATEGORY:</strong> {category} &nbsp;|&nbsp; <strong>STATUS:</strong> {status}</sub></p>\n'
        f'      <p>{desc}</p>\n'
        f'      <p>{stack_tags}</p>\n'
        f'      <p><a href="{url}"><strong>{cta}</strong></a></p>\n'
        "    </td>"
    )


def render_table(cards: list[dict]) -> str:
    """Render a responsive 2-column HTML table from a list of project cards."""
    if not cards:
        return ""
    rows = []
    for i in range(0, len(cards), 2):
        left = format_card_cell(cards[i])
        right = format_card_cell(cards[i + 1]) if i + 1 < len(cards) else '    <td width="50%" valign="top"></td>'
        rows.append(f"  <tr>\n{left}\n{right}\n  </tr>")
    return '<table width="100%">\n' + "\n".join(rows) + "\n</table>"


def render_project_universe(data: dict, username: str) -> str:
    """Build the Project Universe HTML from live GitHub repos + featured-projects.json."""
    config = {"repo_overrides": {}, "custom_projects": []}
    if PROJECTS_CONFIG_PATH.exists():
        config = json.loads(PROJECTS_CONFIG_PATH.read_text(encoding="utf-8"))

    overrides = config.get("repo_overrides", {})
    custom_projects = config.get("custom_projects", [])

    repo_cards: list[dict] = []
    nodes = data.get("repositories", {}).get("nodes") or []
    for node in nodes:
        name = node.get("name", "")
        if not name or name.lower() == username.lower() or node.get("isFork") or node.get("isArchived"):
            continue

        ov = overrides.get(name, {})
        raw_desc = (node.get("description") or "").strip()
        desc = ov.get("description") or raw_desc or f"Public repository by @{username}."
        if ov.get("highlights") and ov["highlights"].lower() not in desc.lower():
            desc = f"{desc} — {ov['highlights']}"

        langs = [l["name"] for l in (node.get("languages", {}).get("nodes") or []) if l.get("name")]
        primary = (node.get("primaryLanguage") or {}).get("name") or ""
        topics = [t["topic"]["name"] for t in (node.get("repositoryTopics", {}).get("nodes") or []) if t.get("topic")]

        if ov.get("stack"):
            stack = ov["stack"]
        else:
            stack = list(dict.fromkeys(langs + [t for t in topics if t.lower() not in {l.lower() for l in langs}]))[:6]
            if not stack:
                stack = ["GitHub"]

        stars = int(node.get("stargazerCount", 0))
        forks = int(node.get("forkCount", 0))
        status_parts = ["Public Repo"]
        if stars > 0:
            status_parts.append(f"★ {stars}")
        if forks > 0:
            status_parts.append(f"⑂ {forks}")

        repo_cards.append(
            {
                "title": ov.get("title") or name,
                "url": node.get("url") or f"https://github.com/{username}/{name}",
                "category": ov.get("category") or infer_category(name, desc, topics, primary),
                "status": " · ".join(status_parts),
                "description": desc,
                "stack": stack,
                "cta": "View Repository →",
            }
        )

    parts = []
    if repo_cards:
        parts.append(f"### Public GitHub Repositories ({len(repo_cards)})\n\n" + render_table(repo_cards))
    if custom_projects:
        parts.append("### Web Platforms &amp; Bot Systems\n\n" + render_table(custom_projects))
    return "\n\n".join(parts)


def update_readme_projects(data: dict, username: str) -> bool:
    """Replace the <!-- PROJECTS:START --> ... <!-- PROJECTS:END --> block in README.md."""
    if not README_PATH.exists():
        return False
    readme = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(r"<!-- PROJECTS:START -->.*?<!-- PROJECTS:END -->", re.DOTALL)
    if not pattern.search(readme):
        return False
    generated = render_project_universe(data, username)
    replacement = f"<!-- PROJECTS:START -->\n\n{generated}\n\n<!-- PROJECTS:END -->"
    updated = pattern.sub(replacement, readme, count=1)
    if updated != readme:
        README_PATH.write_text(updated, encoding="utf-8")
        return True
    return False


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    data = fetch_graphql(USERNAME, token) if token else None
    if data is None:
        data = fetch_rest_fallback(USERNAME)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(render_svg(data), encoding="utf-8")
    HEATMAP_PATH.write_text(render_heatmap_svg(data), encoding="utf-8")
    readme_changed = update_readme_projects(data, USERNAME)
    print(f"Updated {OUTPUT_PATH}, {HEATMAP_PATH}, README projects={readme_changed} for @{USERNAME}")


if __name__ == "__main__":
    main()
