"""Auto-updates heatmap.svg, assets/github-stats.svg, assets/cp-card.svg, and assets/receipt.svg
in the exact PD logo palette (obsidian #050506 / brushed silver #eaecef / champagne gold #e8c99b).
"""
import datetime
import json
import os
import urllib.request
from collections import Counter

USERNAME = os.environ.get("GH_USER", "DPanvish")
LC_USER = os.environ.get("LC_USER", "panvish")
CF_USER = os.environ.get("CF_USER", "Panvish")
WAKAPI_API_KEY = os.environ.get("WAKAPI_API_KEY", "").strip()
WAKAPI_URL = os.environ.get("WAKAPI_URL", "https://wakapi.dev/api").rstrip("/")
WAKAPI_USER = os.environ.get("WAKAPI_USER", "Panvish").strip() or "Panvish"
GH_TOKEN = os.environ["GH_TOKEN"]
TODAY = datetime.date.today().isoformat()


def fetch_github():
    query = """
    query($login: String!) {
      user(login: $login) {
        createdAt
        repositories(first: 100, privacy: PUBLIC, ownerAffiliations: OWNER) {
          totalCount
          nodes { primaryLanguage { name } }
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
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"login": USERNAME}}).encode(),
        headers={"Authorization": f"Bearer {GH_TOKEN}", "Content-Type": "application/json"},
    )
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())["data"]["user"]


def fetch_leetcode():
    query = """
    query($username: String!) {
      matchedUser(username: $username) {
        submitStats { acSubmissionNum { difficulty count } }
        badges { id }
      }
      userContestRanking(username: $username) {
        rating
        topPercentage
        attendedContestsCount
      }
    }
    """
    req = urllib.request.Request(
        "https://leetcode.com/graphql",
        data=json.dumps({"query": query, "variables": {"username": LC_USER}}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "github-actions-profile-updater"},
    )
    try:
        res = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
        d = res.get("data", {})
        mu = d.get("matchedUser") or {}
        ac = {x["difficulty"]: x["count"] for x in (mu.get("submitStats") or {}).get("acSubmissionNum", [])}
        cr = d.get("userContestRanking") or {}
        return {
            "total": ac.get("All", 691),
            "easy": ac.get("Easy", 260),
            "medium": ac.get("Medium", 404),
            "hard": ac.get("Hard", 27),
            "badges": len(mu.get("badges") or []) or 12,
            "rating": round(cr.get("rating", 1866)),
            "top": round(cr.get("topPercentage", 5.93), 2),
            "contests": cr.get("attendedContestsCount", 48),
        }
    except Exception as exc:
        print(f"Warning: LeetCode fetch skipped ({exc}); using fallback snapshot.")
        return {
            "total": 691, "easy": 260, "medium": 404, "hard": 27,
            "badges": 12, "rating": 1866, "top": 5.93, "contests": 48,
        }


def fetch_codeforces():
    try:
        info_url = f"https://codeforces.com/api/user.info?handles={CF_USER}"
        info = json.loads(urllib.request.urlopen(info_url, timeout=15).read().decode())["result"][0]
        status_url = f"https://codeforces.com/api/user.status?handle={CF_USER}"
        subs = json.loads(urllib.request.urlopen(status_url, timeout=15).read().decode())["result"]
        solved = len({
            (s["problem"].get("contestId"), s["problem"].get("index"))
            for s in subs if s.get("verdict") == "OK"
        })
        return {
            "rating": info.get("rating", 1026),
            "maxRating": info.get("maxRating", 1031),
            "solved": solved or 20,
        }
    except Exception as exc:
        print(f"Warning: Codeforces fetch skipped ({exc}); using fallback snapshot.")
        return {"rating": 1026, "maxRating": 1031, "solved": 20}


def fetch_codechef():
    try:
        url = "https://www.codechef.com/users/panvish"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", errors="ignore")
        import re
        rating_m = re.search(r'class="rating-number"[^>]*>\s*(\d+)', html)
        max_m = re.search(r"Highest Rating\s*(\d+)", html)
        star_m = re.search(r'class="rating-star"[^>]*>(.*?)</span>', html, re.S)
        stars_count = star_m.group(1).count("&#9733;") if star_m else 0
        rating = int(rating_m.group(1)) if rating_m else 1553
        max_rating = int(max_m.group(1)) if max_m else 1630
        stars = f"{stars_count}★" if stars_count else "2★"
        return {"rating": rating, "maxRating": max_rating, "stars": stars}
    except Exception as exc:
        print(f"Warning: CodeChef fetch skipped ({exc}); using fallback snapshot.")
        return {"rating": 1553, "maxRating": 1630, "stars": "2★"}


def fetch_wakapi():
    """Fetch last 7 days coding stats from Wakapi (tries stats then summaries endpoint)."""
    if not WAKAPI_API_KEY:
        return None
    import base64
    import urllib.error
    token = base64.b64encode(f"{WAKAPI_API_KEY}:".encode()).decode()
    headers = {"Authorization": f"Basic {token}", "User-Agent": "github-actions-profile-updater"}

    urls = [
        f"{WAKAPI_URL}/compat/wakatime/v1/users/{WAKAPI_USER}/summaries?range=last_7_days",
        f"{WAKAPI_URL}/compat/wakatime/v1/users/{WAKAPI_USER}/summaries?range=last_7_days&api_key={WAKAPI_API_KEY}",
    ]
    for url in urls:
        try:
            req = urllib.request.Request(url, headers=headers)
            raw = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
            d = raw.get("data") or raw
            # Handle list-shaped summaries response
            if isinstance(d, list):
                langs_map, proj_map, ed_map, os_map = {}, {}, {}, {}
                total_sec = 0.0
                for day in d:
                    for l in day.get("languages") or []:
                        n = l.get("name", "Other")
                        s = float(l.get("total_seconds", 0))
                        langs_map[n] = langs_map.get(n, 0.0) + s
                        total_sec += s
                    for p in day.get("projects") or []:
                        pn = p.get("name")
                        if pn:
                            proj_map[pn] = proj_map.get(pn, 0.0) + float(p.get("total_seconds", 0))
                    for e in day.get("editors") or []:
                        en = e.get("name")
                        if en:
                            ed_map[en] = ed_map.get(en, 0.0) + float(e.get("total_seconds", 0))
                    for o in day.get("operating_systems") or []:
                        on = o.get("name")
                        if on:
                            os_map[on] = os_map.get(on, 0.0) + float(o.get("total_seconds", 0))
                sorted_l = sorted(langs_map.items(), key=lambda kv: -kv[1])[:6]
                top_proj = max(proj_map.items(), key=lambda kv: kv[1])[0] if proj_map else "—"
                top_ed = max(ed_map.items(), key=lambda kv: kv[1])[0] if ed_map else "—"
                top_os = max(os_map.items(), key=lambda kv: kv[1])[0] if os_map else "—"
                def fmt(sec):
                    h, m = int(sec // 3600), int((sec % 3600) // 60)
                    return f"{h} hrs {m} mins" if h else f"{m} mins"
                return {
                    "total_text": fmt(total_sec),
                    "daily_avg": fmt(total_sec / max(1, len(d))),
                    "top_editor": top_ed,
                    "top_os": top_os,
                    "top_project": top_proj,
                    "languages": [
                        {"name": n, "text": fmt(s), "percent": (s / total_sec * 100) if total_sec else 0.0}
                        for n, s in sorted_l
                    ],
                }
            langs = (d.get("languages") or [])[:6]
            editors = d.get("editors") or []
            oss = d.get("operating_systems") or []
            projects = d.get("projects") or []
            return {
                "total_text": d.get("human_readable_total_including_other_language")
                or d.get("human_readable_total")
                or "0 mins",
                "daily_avg": d.get("human_readable_daily_average") or "0 mins",
                "top_editor": editors[0].get("name", "—") if editors else "—",
                "top_os": oss[0].get("name", "—") if oss else "—",
                "top_project": projects[0].get("name", "—") if projects else "—",
                "languages": [
                    {
                        "name": l.get("name", "Other"),
                        "text": l.get("text", "0 mins"),
                        "percent": float(l.get("percent", 0)),
                    }
                    for l in langs
                ],
            }
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")[:200]
            safe_url = url.split("?api_key=")[0].replace(f"api_key={WAKAPI_API_KEY}", "api_key=***")
            print(f"Warning: Wakapi {safe_url} returned HTTP {exc.code}: {body}")
        except Exception as exc:
            safe_url = url.split("?api_key=")[0].replace(f"api_key={WAKAPI_API_KEY}", "api_key=***")
            print(f"Warning: Wakapi {safe_url} skipped ({exc}).")

    # Fallback placeholder so README never shows a broken image on a brand-new account
    return {
        "total_text": "0 mins",
        "daily_avg": "0 mins",
        "top_editor": "VS Code",
        "top_os": "Windows",
        "top_project": "Syncing...",
        "languages": [{"name": "Awaiting heartbeats", "text": "0 mins", "percent": 0.0}],
    }


def write_coding_time_card(wk):
    if not wk:
        return
    BAR_COLORS = ["#f0d5a4", "#eaecef", "#c8ccd0", "#9aa0a6", "#6d727a", "#4a4e55"]
    rows = []
    langs = wk["languages"] or [{"name": "No data yet", "text": "0 mins", "percent": 0.0}]
    for i, l in enumerate(langs):
        pct = min(100.0, max(0.0, l["percent"]))
        w_px = max(12 if pct > 0 else 0, round((pct / 100.0) * 520))
        y = 92 + i * 28
        color = BAR_COLORS[i % len(BAR_COLORS)]
        dur = f"{2.6 + i * 0.4:.2f}s"
        name = l["name"].upper()[:18]
        shimmer = (
            f'<rect x="210" y="{y - 9}" width="28" height="7" rx="3.5" fill="#ffffff" opacity="0.5">'
            f'<animate attributeName="x" values="210;{210 + max(0, w_px - 28)};210" dur="{dur}" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0.15;0.75;0.15" dur="{dur}" repeatCount="indefinite"/>'
            f'</rect>'
            if w_px >= 30 else ""
        )
        rows.append(
            f'<text x="28" y="{y}" font-family="Consolas, monospace" font-size="11.5" fill="#eaecef">{name}</text>'
            f'<text x="196" y="{y}" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" fill="#a1a6ad">{l["text"]}</text>'
            f'<rect x="210" y="{y - 9}" width="520" height="7" rx="3.5" fill="#181a1e"/>'
            f'<rect x="210" y="{y - 9}" width="{w_px}" height="7" rx="3.5" fill="{color}"/>'
            f'{shimmer}'
            f'<text x="752" y="{y}" text-anchor="end" font-family="Consolas, monospace" font-size="11" fill="#e8c99b">{pct:.1f}%</text>'
        )

    H = max(268, 98 + len(langs) * 28 + 26)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 973 {H}" width="973" height="{H}">
  <defs>
    <linearGradient id="wkBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0f1013"/><stop offset="55%" stop-color="#090a0c"/><stop offset="100%" stop-color="#050506"/>
    </linearGradient>
    <linearGradient id="wkSpark" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#e8c99b" stop-opacity="0"/><stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.9"/><stop offset="100%" stop-color="#e8c99b" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="wkSweep" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/><stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.08"/><stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="wkClip"><rect width="973" height="{H}" rx="8"/></clipPath>
  </defs>
  <g clip-path="url(#wkClip)">
    <rect width="973" height="{H}" fill="url(#wkBg)"/>
    <rect x="-260" y="0" width="240" height="{H}" fill="url(#wkSweep)" transform="skewX(-22)">
      <animate attributeName="x" from="-260" to="1180" dur="6.2s" repeatCount="indefinite"/>
    </rect>
    <rect x="0" y="0" width="973" height="1.5" fill="url(#wkSpark)"/>
    <rect x="0" y="{H - 1.5:.1f}" width="973" height="1.5" fill="url(#wkSpark)"/>
  </g>
  <rect x="0.5" y="0.5" width="972" height="{H - 1}" rx="8" fill="none" stroke="#24262a" stroke-width="1"/>
  <text x="28" y="32" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" letter-spacing="2.8" fill="#eaecef">WEEKLY CODING TIME</text>
  <circle cx="940" cy="27" r="3.5" fill="#e8c99b"><animate attributeName="opacity" values="1;0.2;1" dur="1.9s" repeatCount="indefinite"/></circle>
  <text x="928" y="31" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" letter-spacing="1.5" fill="#6b7078">WAKAPI · LAST 7 DAYS · {TODAY}</text>
  <line x1="28" y1="45" x2="945" y2="45" stroke="#24262a" stroke-width="1"/>

  <text x="28" y="68" font-family="Consolas, monospace" font-size="10.5" fill="#6b7078">TOTAL: <tspan fill="#e8c99b" font-weight="700">{wk["total_text"]}</tspan>  ·  DAILY AVG: <tspan fill="#eaecef">{wk["daily_avg"]}</tspan></text>

  {"".join(rows)}

  <!-- Right summary panel: Time, Top Project, Editor, OS -->
  <g transform="translate(778, 62)">
    <rect width="167" height="{H - 84}" rx="6" fill="#0f1013" stroke="#e8c99b" stroke-opacity="0.4" stroke-width="1"/>
    <text x="14" y="22" font-family="Consolas, monospace" font-size="9" letter-spacing="1.4" fill="#6b7078">EDITOR TIME (7D)</text>
    <text x="14" y="42" font-family="Segoe UI, Arial, sans-serif" font-size="15" font-weight="700" fill="#e8c99b">{wk["total_text"]}</text>
    <line x1="14" y1="54" x2="153" y2="54" stroke="#24262a" stroke-width="1"/>
    <text x="14" y="72" font-family="Consolas, monospace" font-size="9" letter-spacing="1.2" fill="#6b7078">TOP PROJECT</text>
    <text x="14" y="88" font-family="Consolas, monospace" font-size="11" fill="#eaecef">{str(wk["top_project"])[:18]}</text>
    <text x="14" y="110" font-family="Consolas, monospace" font-size="9" letter-spacing="1.2" fill="#6b7078">EDITOR</text>
    <text x="14" y="126" font-family="Consolas, monospace" font-size="11" fill="#eaecef">{str(wk["top_editor"])[:18]}</text>
    <text x="14" y="148" font-family="Consolas, monospace" font-size="9" letter-spacing="1.2" fill="#6b7078">OS</text>
    <text x="14" y="164" font-family="Consolas, monospace" font-size="11" fill="#c8ccd0">{str(wk["top_os"])[:18]}</text>
  </g>
</svg>'''
    os.makedirs("assets", exist_ok=True)
    with open("assets/coding-time.svg", "w", encoding="utf-8") as f:
        f.write(svg)
    print("Wrote animated assets/coding-time.svg")


def update_hero_and_readme(total, lc, cf, cc):
    import re
    if os.path.exists("assets/hero.svg"):
        hero = open("assets/hero.svg", "r", encoding="utf-8").read()
        hero = re.sub(r"LC \d+ · TOP [\d.]+%", f"LC {lc['rating']} · TOP {lc['top']}%", hero)
        hero = re.sub(r"[\d,]+ / YR COMMITS", f"{total:,} / YR COMMITS", hero)
        open("assets/hero.svg", "w", encoding="utf-8").write(hero)

    if os.path.exists("README.md"):
        md = open("README.md", "r", encoding="utf-8").read()
        md = re.sub(r"LeetCode_·_\d+-0c0d0f", f"LeetCode_·_{lc['rating']}-0c0d0f", md)
        md = re.sub(r"CodeChef_·_\d+★_\d+-0c0d0f", f"CodeChef_·_{cc['stars']}_{cc['rating']}-0c0d0f", md)
        md = re.sub(r"Codeforces_·_\d+-0c0d0f", f"Codeforces_·_{cf['rating']}-0c0d0f", md)
        md = re.sub(r"LEETCODE\+\d+\+\(TOP\+[\d.]+%25\)", f"LEETCODE+{lc['rating']}+(TOP+{lc['top']}%25)", md)
        md = re.sub(r"\+\+\d+\+PROBLEMS\+SOLVED", f"++{lc['total']}+PROBLEMS+SOLVED", md)
        open("README.md", "w", encoding="utf-8").write(md)


def write_heatmap(weeks, total):
    LEVEL_MAP = {
        "NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4,
    }
    LEVEL_COLORS = {0: "#121316", 1: "#35383e", 2: "#6d727a", 3: "#b9bec6", 4: "#f0d5a4"}

    cell, gap, left, top = 13, 4, 48, 56
    stride = cell + gap
    W = left + len(weeks) * stride + 24
    H = top + 7 * stride + 44

    cells_svg, months_svg, seen = [], [], set()
    for wi, w in enumerate(weeks):
        for ri, d in enumerate(w["contributionDays"]):
            dt = datetime.date.fromisoformat(d["date"])
            key = (dt.year, dt.month)
            if key not in seen and dt.day <= 7:
                seen.add(key)
                months_svg.append(
                    f'<text x="{left + wi * stride}" y="{top - 12}" font-family="Consolas, monospace" font-size="9.5" letter-spacing="1" fill="#7a7e86">{dt.strftime("%b").upper()}</text>'
                )
            x, y = left + wi * stride, top + ri * stride
            lvl = LEVEL_MAP.get(d["contributionLevel"], 0)
            cnt = d["contributionCount"]
            color = LEVEL_COLORS[lvl]
            if lvl == 4:
                delay = f"{(wi * 0.13 + ri * 0.21) % 4:.2f}s"
                cells_svg.append(
                    f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{color}">'
                    f'<title>{d["date"]}: {cnt} contributions</title>'
                    f'<animate attributeName="opacity" values="1;0.6;1" dur="3.2s" begin="{delay}" repeatCount="indefinite"/></rect>'
                )
            else:
                cells_svg.append(
                    f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{color}">'
                    f'<title>{d["date"]}: {cnt} contributions</title></rect>'
                )

    days_svg = "".join(
        f'<text x="{left - 10}" y="{top + r * stride + 10}" text-anchor="end" font-family="Consolas, monospace" font-size="9" fill="#5d6168">{lbl}</text>'
        for r, lbl in [(1, "MON"), (3, "WED"), (5, "FRI")]
    )
    lx, ly = W - 24 - 5 * (cell + 3), H - 24
    legend = f'<text x="{lx - 8}" y="{ly + 10}" text-anchor="end" font-family="Consolas, monospace" font-size="9" fill="#5d6168">LESS</text>'
    legend += "".join(
        f'<rect x="{lx + i * (cell + 3)}" y="{ly}" width="{cell - 1}" height="{cell - 1}" rx="2" fill="{LEVEL_COLORS[i]}"/>'
        for i in range(5)
    )
    legend += f'<text x="{lx + 5 * (cell + 3) + 6}" y="{ly + 10}" font-family="Consolas, monospace" font-size="9" fill="#5d6168">MORE</text>'

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0f1013"/><stop offset="55%" stop-color="#090a0c"/><stop offset="100%" stop-color="#050506"/>
    </linearGradient>
    <linearGradient id="spark" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#e8c99b" stop-opacity="0"/>
      <stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="#e8c99b" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="hmSweep" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.08"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="hmClip"><rect width="{W}" height="{H}" rx="8"/></clipPath>
  </defs>
  <g clip-path="url(#hmClip)">
    <rect width="{W}" height="{H}" fill="url(#bg)"/>
    <rect x="-260" y="0" width="240" height="{H}" fill="url(#hmSweep)" transform="skewX(-22)">
      <animate attributeName="x" from="-260" to="{W + 260}" dur="6.4s" repeatCount="indefinite"/>
    </rect>
    <rect x="0" y="0" width="{W}" height="1.5" fill="url(#spark)"/>
    <rect x="0" y="{H - 1.5:.1f}" width="{W}" height="1.5" fill="url(#spark)"/>
  </g>
  <rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="8" fill="none" stroke="#24262a" stroke-width="1"/>
  <text x="24" y="28" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" letter-spacing="2.8" fill="#eaecef">CONTRIBUTION ACTIVITY</text>
  <text x="{W - 24}" y="28" text-anchor="end" font-family="Consolas, monospace" font-size="11.5" letter-spacing="1.5" fill="#e8c99b">{total:,} CONTRIBUTIONS</text>
  {"".join(months_svg)}{days_svg}{"".join(cells_svg)}
  <text x="24" y="{ly + 10}" font-family="Consolas, monospace" font-size="9.5" letter-spacing="1" fill="#5d6168">@{USERNAME.upper()} · LAST 12 MONTHS · SYNCED {TODAY}</text>
  {legend}
</svg>'''
    with open("heatmap.svg", "w", encoding="utf-8") as f:
        f.write(svg)


def write_streak_card(total, current_streak, longest_streak, longest_range, since):
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 495 195" width="495" height="195">
  <defs>
    <linearGradient id="stBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0f1013"/><stop offset="55%" stop-color="#090a0c"/><stop offset="100%" stop-color="#050506"/>
    </linearGradient>
    <linearGradient id="stSpark" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#e8c99b" stop-opacity="0"/><stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.9"/><stop offset="100%" stop-color="#e8c99b" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="stSweep" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/><stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.08"/><stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="stClip"><rect width="495" height="195" rx="8"/></clipPath>
  </defs>
  <g clip-path="url(#stClip)">
    <rect width="495" height="195" fill="url(#stBg)"/>
    <rect x="-180" y="0" width="160" height="195" fill="url(#stSweep)" transform="skewX(-22)">
      <animate attributeName="x" from="-180" to="680" dur="5.8s" repeatCount="indefinite"/>
    </rect>
    <rect x="0" y="0" width="495" height="1.5" fill="url(#stSpark)"/>
    <rect x="0" y="193.5" width="495" height="1.5" fill="url(#stSpark)"/>
  </g>
  <rect x="0.5" y="0.5" width="494" height="194" rx="8" fill="none" stroke="#24262a" stroke-width="1"/>

  <!-- Column Dividers -->
  <line x1="165" y1="28" x2="165" y2="168" stroke="#24262a" stroke-width="1"/>
  <line x1="330" y1="28" x2="330" y2="168" stroke="#24262a" stroke-width="1"/>

  <!-- Left: Total Contributions (12M) -->
  <g transform="translate(82.5, 0)">
    <text x="0" y="72" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="28" font-weight="700" fill="#eaecef">{total:,}</text>
    <text x="0" y="106" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" fill="#a1a6ad">Total Contributions</text>
    <text x="0" y="140" text-anchor="middle" font-family="Consolas, monospace" font-size="11" fill="#6b7078">Last 12M · Since {since}</text>
  </g>

  <!-- Center: Current Streak with animated champagne ring -->
  <g transform="translate(247.5, 0)">
    <g transform="translate(0, 70)">
      <circle cx="0" cy="0" r="38" fill="none" stroke="#1b1d21" stroke-width="5"/>
      <circle cx="0" cy="0" r="38" fill="none" stroke="#e8c99b" stroke-width="5" stroke-linecap="round" stroke-dasharray="198 41" transform="rotate(-90)"/>
      <g>
        <circle cx="0" cy="-38" r="3.5" fill="#f5dfb8"/>
        <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="5.2s" repeatCount="indefinite"/>
      </g>
      <text x="0" y="8" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="28" font-weight="700" fill="#eaecef">{current_streak}</text>
    </g>
    <text x="0" y="132" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13.5" font-weight="600" fill="#e8c99b">Current Streak</text>
    <text x="0" y="156" text-anchor="middle" font-family="Consolas, monospace" font-size="11" fill="#6b7078">Active · {TODAY}</text>
  </g>

  <!-- Right: Longest Streak -->
  <g transform="translate(412.5, 0)">
    <text x="0" y="72" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="28" font-weight="700" fill="#eaecef">{longest_streak}</text>
    <text x="0" y="106" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" fill="#a1a6ad">Longest Streak</text>
    <text x="0" y="140" text-anchor="middle" font-family="Consolas, monospace" font-size="10.5" fill="#6b7078">{longest_range}</text>
  </g>
</svg>'''
    os.makedirs("assets", exist_ok=True)
    with open("assets/streak.svg", "w", encoding="utf-8") as f:
        f.write(svg)
    print("Wrote native animated assets/streak.svg")


def wrap_external_svg(url, out_path, dur="6.2s"):
    """Fetch an external stats SVG and wrap it in our flowing obsidian light-sweep card."""
    import re
    import xml.etree.ElementTree as ET
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "github-actions-profile-updater"})
        raw = urllib.request.urlopen(req, timeout=25).read().decode("utf-8")
        vb = re.search(r'viewBox="([^"]+)"', raw)
        if vb:
            _, _, iw, ih = [float(v) for v in vb.group(1).split()]
        else:
            wm = re.search(r'width="([\d.]+)', raw)
            hm = re.search(r'height="([\d.]+)', raw)
            iw, ih = float(wm.group(1)), float(hm.group(1))
        inner = re.sub(r'^.*?<svg[^>]*>', '', raw, count=1, flags=re.S)
        inner = re.sub(r'</svg>\s*$', '', inner, count=1, flags=re.S)
        cid = re.sub(r"\W+", "", out_path)
        wrapped = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {iw:.0f} {ih:.0f}" width="{iw:.0f}" height="{ih:.0f}">'
            f'<defs>'
            f'<linearGradient id="sp_{cid}" x1="0%" y1="0%" x2="100%" y2="0%">'
            f'<stop offset="0%" stop-color="#e8c99b" stop-opacity="0"/>'
            f'<stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.9"/>'
            f'<stop offset="100%" stop-color="#e8c99b" stop-opacity="0"/>'
            f'</linearGradient>'
            f'<linearGradient id="sw_{cid}" x1="0%" y1="0%" x2="100%" y2="0%">'
            f'<stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>'
            f'<stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.08"/>'
            f'<stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>'
            f'</linearGradient>'
            f'<clipPath id="cl_{cid}"><rect width="{iw:.0f}" height="{ih:.0f}" rx="8"/></clipPath>'
            f'</defs>'
            f'<g clip-path="url(#cl_{cid})">'
            f'<svg x="0" y="0" width="{iw:.0f}" height="{ih:.0f}" viewBox="0 0 {iw:.0f} {ih:.0f}">{inner}</svg>'
            f'<rect x="-240" y="0" width="220" height="{ih:.0f}" fill="url(#sw_{cid})" transform="skewX(-22)">'
            f'<animate attributeName="x" from="-240" to="{iw + 240:.0f}" dur="{dur}" repeatCount="indefinite"/>'
            f'</rect>'
            f'<rect x="0" y="0" width="{iw:.0f}" height="1.5" fill="url(#sp_{cid})"/>'
            f'<rect x="0" y="{ih - 1.5:.1f}" width="{iw:.0f}" height="1.5" fill="url(#sp_{cid})"/>'
            f'</g>'
            f'<rect x="0.5" y="0.5" width="{iw - 1:.0f}" height="{ih - 1:.0f}" rx="8" fill="none" stroke="#24262a" stroke-width="1"/>'
            f'</svg>'
        )
        ET.fromstring(wrapped)
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(wrapped)
        print(f"Wrapped animated {out_path}")
    except Exception as exc:
        print(f"Warning: skipped wrapping {out_path} ({exc})")


def write_github_stats(repos_total, total, active_days, days_count, longest, peak, since, top_langs):
    total_lang = sum(c for _, c in top_langs) or 1
    BAR_COLORS = ["#f0d5a4", "#eaecef", "#c8ccd0", "#9aa0a6", "#6d727a", "#4a4e55"]
    lang_rows = []
    for i, (lang, count) in enumerate(top_langs):
        pct = (count / total_lang) * 100
        w_px = max(20, round((pct / 100) * 330))
        y = 28 + i * 26
        dur = f"{2.6 + i * 0.45:.2f}s"
        color = BAR_COLORS[i % len(BAR_COLORS)]
        lang_rows.append(
            f'<g transform="translate(0, {y})">'
            f'<text x="0" y="0" font-family="Consolas, monospace" font-size="10.5" fill="#c8ccd0">{lang.upper()}</text>'
            f'<text x="330" y="0" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" fill="#a1a6ad">{pct:.1f}%</text>'
            f'<rect x="0" y="5" width="330" height="5.5" rx="2.75" fill="#181a1e"/>'
            f'<rect x="0" y="5" width="{w_px}" height="5.5" rx="2.75" fill="{color}"/>'
            f'<rect x="0" y="5" width="28" height="5.5" rx="2.75" fill="#ffffff" opacity="0.55">'
            f'<animate attributeName="x" values="0;{max(0, w_px - 28)};0" dur="{dur}" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0.15;0.75;0.15" dur="{dur}" repeatCount="indefinite"/>'
            f'</rect></g>'
        )

    kpis = [
        ("REPOSITORIES", str(repos_total), "PUBLIC", False),
        ("CONTRIBUTIONS", f"{total:,}", "LAST 12M", True),
        ("ACTIVE DAYS", str(active_days), f"OF {days_count}", False),
        ("LONGEST STREAK", f"{longest}d", "DAYS", True),
        ("PEAK DAY", str(peak), "COMMITS", False),
        ("MEMBER SINCE", since, "GITHUB", False),
    ]
    kpi_svgs = []
    for i, (label, val, sub, hl) in enumerate(kpis):
        x, y = (i % 3) * 176, (i // 3) * 74
        val_color = "#e8c99b" if hl else "#eaecef"
        stroke_col = "#e8c99b" if hl else "#24262a"
        anim = (
            f'<animate attributeName="stroke-opacity" values="0.35;0.95;0.35" dur="{3.0 + i * 0.4:.1f}s" repeatCount="indefinite"/>'
            if hl else ""
        )
        kpi_svgs.append(
            f'<g transform="translate({x}, {y})">'
            f'<rect width="164" height="62" rx="6" fill="#0f1013" stroke="{stroke_col}" stroke-width="1" stroke-opacity="{"0.55" if hl else "1"}">{anim}</rect>'
            f'<text x="14" y="21" font-family="Consolas, monospace" font-size="9.5" letter-spacing="1.4" fill="#6b7078">{label}</text>'
            f'<text x="14" y="47" font-family="Segoe UI, Arial, sans-serif" font-size="22" font-weight="700" fill="{val_color}">{val}</text>'
            f'<text x="150" y="46" text-anchor="end" font-family="Consolas, monospace" font-size="9" letter-spacing="1" fill="#6b7078">{sub}</text>'
            f'</g>'
        )

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 973 244" width="973" height="244">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0f1013"/><stop offset="55%" stop-color="#090a0c"/><stop offset="100%" stop-color="#050506"/>
    </linearGradient>
    <linearGradient id="spark" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#e8c99b" stop-opacity="0"/><stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.9"/><stop offset="100%" stop-color="#e8c99b" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="sweep" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/><stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.08"/><stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="clipCard"><rect width="973" height="244" rx="8"/></clipPath>
  </defs>
  <g clip-path="url(#clipCard)">
    <rect width="973" height="244" fill="url(#bg)"/>
    <rect x="-260" y="0" width="240" height="244" fill="url(#sweep)" transform="skewX(-22)">
      <animate attributeName="x" from="-260" to="1180" dur="5.8s" repeatCount="indefinite"/>
    </rect>
    <rect x="0" y="0" width="973" height="1.5" fill="url(#spark)"/>
    <rect x="0" y="242.5" width="973" height="1.5" fill="url(#spark)"/>
  </g>
  <rect x="0.5" y="0.5" width="972" height="243" rx="8" fill="none" stroke="#24262a" stroke-width="1"/>
  <text x="28" y="32" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" letter-spacing="2.8" fill="#eaecef">GITHUB TELEMETRY</text>
  <circle cx="940" cy="27" r="3.5" fill="#e8c99b"><animate attributeName="opacity" values="1;0.2;1" dur="1.8s" repeatCount="indefinite"/></circle>
  <text x="928" y="31" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" letter-spacing="1.5" fill="#6b7078">LIVE · SYNCED {TODAY}</text>
  <line x1="28" y1="45" x2="945" y2="45" stroke="#24262a" stroke-width="1"/>
  <g transform="translate(28, 70)">{"".join(kpi_svgs)}</g>
  <line x1="578" y1="68" x2="578" y2="216" stroke="#24262a" stroke-width="1"/>
  <g transform="translate(612, 68)">
    <text x="0" y="4" font-family="Consolas, monospace" font-size="10" letter-spacing="1.8" fill="#6b7078">LANGUAGE DISTRIBUTION</text>
    {"".join(lang_rows)}
  </g>
</svg>'''
    os.makedirs("assets", exist_ok=True)
    with open("assets/github-stats.svg", "w", encoding="utf-8") as f:
        f.write(svg)


def write_cp_card(lc, cf, cc):
    tot = max(1, lc["total"])
    ew = min(220, max(24, round(230 * (lc["easy"] / tot) * 1.6)))
    mw = min(220, max(24, round(230 * (lc["medium"] / tot) * 1.4)))
    hw = min(220, max(24, round(230 * (lc["hard"] / tot) * 2.5)))

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 973 212" width="973" height="212">
  <defs>
    <linearGradient id="cardBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0f1013"/><stop offset="55%" stop-color="#090a0c"/><stop offset="100%" stop-color="#050506"/>
    </linearGradient>
    <linearGradient id="topSpark" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#e8c99b" stop-opacity="0"/><stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.9"/><stop offset="100%" stop-color="#e8c99b" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="silverText" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#f4f6f8"/><stop offset="60%" stop-color="#b8bdc5"/><stop offset="100%" stop-color="#8c929c"/>
    </linearGradient>
    <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#f5dfb8"/><stop offset="55%" stop-color="#e8c99b"/><stop offset="100%" stop-color="#b8bdc5"/>
    </linearGradient>
    <linearGradient id="sweep" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/><stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.08"/><stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="cpClip"><rect width="973" height="212" rx="8"/></clipPath>
  </defs>
  <g clip-path="url(#cpClip)">
    <rect width="973" height="212" fill="url(#cardBg)"/>
    <rect x="-260" y="0" width="240" height="212" fill="url(#sweep)" transform="skewX(-22)">
      <animate attributeName="x" from="-260" to="1180" dur="6.4s" repeatCount="indefinite"/>
    </rect>
    <rect x="0" y="0" width="973" height="1.5" fill="url(#topSpark)"/>
    <rect x="0" y="210.5" width="973" height="1.5" fill="url(#topSpark)"/>
  </g>
  <rect x="0.5" y="0.5" width="972" height="211" rx="8" fill="none" stroke="#24262a" stroke-width="1"/>
  <text x="28" y="32" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" letter-spacing="2.8" fill="#eaecef">COMPETITIVE PROGRAMMING</text>
  <circle cx="940" cy="27" r="3.5" fill="#e8c99b"><animate attributeName="opacity" values="1;0.2;1" dur="1.9s" repeatCount="indefinite"/></circle>
  <text x="928" y="31" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" letter-spacing="1.6" fill="#6b7078">@{LC_USER.upper()} · SYNCED {TODAY}</text>
  <line x1="28" y1="44" x2="945" y2="44" stroke="#24262a" stroke-width="1"/>
  <g transform="translate(115, 128)">
    <circle cx="0" cy="0" r="52" fill="none" stroke="#1b1d21" stroke-width="8"/>
    <circle cx="0" cy="0" r="52" fill="none" stroke="url(#ringGrad)" stroke-width="8" stroke-linecap="round" stroke-dasharray="254.7 72" transform="rotate(-90)"/>
    <g>
      <circle cx="0" cy="-52" r="4" fill="#f5dfb8"/>
      <circle cx="0" cy="-52" r="8" fill="#e8c99b" opacity="0.28"/>
      <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="5.5s" repeatCount="indefinite"/>
    </g>
    <text x="0" y="-2" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="26" font-weight="700" fill="url(#silverText)">{lc["total"]}</text>
    <text x="0" y="16" text-anchor="middle" font-family="Consolas, monospace" font-size="9.5" letter-spacing="1.6" fill="#e8c99b">SOLVED</text>
  </g>
  <g transform="translate(205, 80)">
    <text x="0" y="0" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="600" letter-spacing="1.8" fill="#eaecef">LEETCODE</text>
    <text x="230" y="0" text-anchor="end" font-family="Consolas, monospace" font-size="11" fill="#e8c99b">{lc["rating"]} · TOP {lc["top"]}%</text>
    <text x="0" y="28" font-family="Consolas, monospace" font-size="10.5" fill="#a1a6ad">EASY</text>
    <text x="230" y="28" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" fill="#eaecef">{lc["easy"]}</text>
    <rect x="0" y="34" width="230" height="5.5" rx="2.75" fill="#181a1e"/>
    <rect x="0" y="34" width="{ew}" height="5.5" rx="2.75" fill="#8f96a0"/>
    <rect x="0" y="34" width="24" height="5.5" rx="2.75" fill="#ffffff" opacity="0.45"><animate attributeName="x" values="0;{max(0, ew - 24)};0" dur="2.8s" repeatCount="indefinite"/></rect>
    <text x="0" y="60" font-family="Consolas, monospace" font-size="10.5" fill="#a1a6ad">MEDIUM</text>
    <text x="230" y="60" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" fill="#eaecef">{lc["medium"]}</text>
    <rect x="0" y="66" width="230" height="5.5" rx="2.75" fill="#181a1e"/>
    <rect x="0" y="66" width="{mw}" height="5.5" rx="2.75" fill="#c8ccd0"/>
    <rect x="0" y="66" width="26" height="5.5" rx="2.75" fill="#ffffff" opacity="0.55"><animate attributeName="x" values="0;{max(0, mw - 26)};0" dur="3.4s" repeatCount="indefinite"/></rect>
    <text x="0" y="92" font-family="Consolas, monospace" font-size="10.5" fill="#a1a6ad">HARD</text>
    <text x="230" y="92" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" fill="#e8c99b">{lc["hard"]}</text>
    <rect x="0" y="98" width="230" height="5.5" rx="2.75" fill="#181a1e"/>
    <rect x="0" y="98" width="{hw}" height="5.5" rx="2.75" fill="#e8c99b"/>
    <rect x="0" y="98" width="16" height="5.5" rx="2.75" fill="#fffaf0" opacity="0.7"><animate attributeName="x" values="0;{max(0, hw - 16)};0" dur="2.4s" repeatCount="indefinite"/></rect>
  </g>
  <line x1="472" y1="64" x2="472" y2="188" stroke="#24262a" stroke-width="1"/>
  <g transform="translate(502, 66)">
    <rect width="210" height="54" rx="5" fill="#0f1013" stroke="#e8c99b" stroke-opacity="0.45" stroke-width="1"><animate attributeName="stroke-opacity" values="0.3;0.9;0.3" dur="3.2s" repeatCount="indefinite"/></rect>
    <text x="14" y="21" font-family="Consolas, monospace" font-size="10" letter-spacing="1.4" fill="#6b7078">LC CONTESTS</text>
    <text x="14" y="42" font-family="Segoe UI, Arial, sans-serif" font-size="18" font-weight="700" fill="#eaecef">{lc["contests"]}</text>
    <text x="196" y="41" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" fill="#e8c99b">{lc["badges"]} BADGES</text>
  </g>
  <g transform="translate(730, 66)">
    <rect width="215" height="54" rx="5" fill="#0f1013" stroke="#24262a" stroke-width="1"/>
    <text x="14" y="21" font-family="Consolas, monospace" font-size="10" letter-spacing="1.4" fill="#6b7078">CODECHEF</text>
    <text x="14" y="42" font-family="Segoe UI, Arial, sans-serif" font-size="18" font-weight="700" fill="#eaecef">{cc["rating"]}</text>
    <text x="201" y="41" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" fill="#e8c99b">{cc["stars"]} · MAX {cc["maxRating"]}</text>
  </g>
  <g transform="translate(502, 132)">
    <rect width="210" height="54" rx="5" fill="#0f1013" stroke="#24262a" stroke-width="1"/>
    <text x="14" y="21" font-family="Consolas, monospace" font-size="10" letter-spacing="1.4" fill="#6b7078">CODEFORCES</text>
    <text x="14" y="42" font-family="Segoe UI, Arial, sans-serif" font-size="18" font-weight="700" fill="#eaecef">{cf["rating"]}</text>
    <text x="196" y="41" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" fill="#a1a6ad">MAX {cf["maxRating"]} · {cf["solved"]} SOLVED</text>
  </g>
  <g transform="translate(730, 132)">
    <rect width="215" height="54" rx="5" fill="#0f1013" stroke="#24262a" stroke-width="1"/>
    <text x="14" y="21" font-family="Consolas, monospace" font-size="10" letter-spacing="1.4" fill="#6b7078">HACKERRANK</text>
    <text x="14" y="42" font-family="Segoe UI, Arial, sans-serif" font-size="16" font-weight="600" fill="#eaecef">@panvishd</text>
    <text x="201" y="41" text-anchor="end" font-family="Consolas, monospace" font-size="10.5" fill="#a1a6ad">ACTIVE PROFILE</text>
  </g>
</svg>'''
    os.makedirs("assets", exist_ok=True)
    with open("assets/cp-card.svg", "w", encoding="utf-8") as f:
        f.write(svg)


def write_receipt(total, active_days, days_count, longest, peak, repos_total, lc, top_lang):
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 380 340" width="380" height="340">
  <defs>
    <linearGradient id="recBg" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#101114"/><stop offset="100%" stop-color="#070709"/>
    </linearGradient>
    <linearGradient id="topGlow" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#e8c99b" stop-opacity="0"/><stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.9"/><stop offset="100%" stop-color="#e8c99b" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="sweep" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/><stop offset="50%" stop-color="#f5dfb8" stop-opacity="0.06"/><stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="recClip"><rect width="380" height="340" rx="8"/></clipPath>
  </defs>
  <g clip-path="url(#recClip)">
    <rect width="380" height="340" fill="url(#recBg)"/>
    <rect x="-140" y="0" width="120" height="340" fill="url(#sweep)" transform="skewX(-18)">
      <animate attributeName="x" from="-140" to="520" dur="6s" repeatCount="indefinite"/>
    </rect>
    <rect x="0" y="0" width="380" height="1.5" fill="url(#topGlow)"/>
  </g>
  <rect x="0.5" y="0.5" width="379" height="339" rx="8" fill="none" stroke="#24262a" stroke-width="1"/>
  <g font-family="Consolas, 'SFMono-Regular', monospace" fill="#a1a6ad">
    <text x="190" y="34" text-anchor="middle" font-size="13" font-weight="700" letter-spacing="3" fill="#eaecef">YEAR IN CODE</text>
    <text x="190" y="51" text-anchor="middle" font-size="9.5" letter-spacing="2" fill="#6b7078">TELEMETRY RECEIPT · @{USERNAME.upper()}</text>
    <line x1="26" y1="66" x2="354" y2="66" stroke="#24262a" stroke-width="1" stroke-dasharray="3 4"/>
    <g font-size="11">
      <text x="28" y="92">CONTRIBUTIONS (12M)</text><text x="352" y="92" text-anchor="end" fill="#e8c99b" font-weight="700">{total:,}</text>
      <text x="28" y="116">ACTIVE DAYS</text><text x="352" y="116" text-anchor="end" fill="#eaecef">{active_days} / {days_count}</text>
      <text x="28" y="140">LONGEST STREAK</text><text x="352" y="140" text-anchor="end" fill="#e8c99b">{longest} DAYS</text>
      <text x="28" y="164">PEAK COMMIT DAY</text><text x="352" y="164" text-anchor="end" fill="#eaecef">{peak}</text>
      <text x="28" y="188">PUBLIC REPOS</text><text x="352" y="188" text-anchor="end" fill="#eaecef">{repos_total}</text>
      <text x="28" y="212">LEETCODE SOLVED</text><text x="352" y="212" text-anchor="end" fill="#f5dfb8">{lc["total"]} (TOP {lc["top"]}%)</text>
      <text x="28" y="236">TOP LANGUAGE</text><text x="352" y="236" text-anchor="end" fill="#eaecef">{top_lang.upper()}</text>
    </g>
    <line x1="26" y1="254" x2="354" y2="254" stroke="#24262a" stroke-width="1" stroke-dasharray="3 4"/>
    <text x="28" y="274" font-size="10.5" fill="#6b7078">STATUS</text>
    <text x="352" y="274" text-anchor="end" font-size="10.5" fill="#e8c99b">● SHIPPING</text>
    <g transform="translate(85, 290)" fill="#c8ccd0" opacity="0.65">
      <rect x="0" y="0" width="3" height="24"/><rect x="6" y="0" width="1.5" height="24"/><rect x="11" y="0" width="4" height="24"/>
      <rect x="19" y="0" width="2" height="24"/><rect x="25" y="0" width="1.5" height="24"/><rect x="30" y="0" width="5" height="24"/>
      <rect x="39" y="0" width="2" height="24"/><rect x="44" y="0" width="3.5" height="24"/><rect x="52" y="0" width="1.5" height="24"/>
      <rect x="57" y="0" width="4" height="24"/><rect x="65" y="0" width="2" height="24"/><rect x="70" y="0" width="3" height="24"/>
      <rect x="77" y="0" width="1.5" height="24"/><rect x="83" y="0" width="5" height="24"/><rect x="92" y="0" width="2" height="24"/>
      <rect x="98" y="0" width="3" height="24"/><rect x="105" y="0" width="1.5" height="24"/><rect x="110" y="0" width="4" height="24"/>
      <rect x="118" y="0" width="2.5" height="24"/><rect x="125" y="0" width="1.5" height="24"/><rect x="131" y="0" width="5" height="24"/>
      <rect x="140" y="0" width="2" height="24"/><rect x="146" y="0" width="3" height="24"/><rect x="153" y="0" width="1.5" height="24"/>
      <rect x="159" y="0" width="4" height="24"/><rect x="167" y="0" width="2" height="24"/><rect x="173" y="0" width="3.5" height="24"/>
      <rect x="181" y="0" width="1.5" height="24"/><rect x="187" y="0" width="4.5" height="24"/><rect x="196" y="0" width="2" height="24"/>
      <rect x="202" y="0" width="3" height="24"/>
    </g>
    <text x="190" y="328" text-anchor="middle" font-size="8.5" letter-spacing="2" fill="#5d6168">BENGALURU · {TODAY}</text>
  </g>
</svg>'''
    os.makedirs("assets", exist_ok=True)
    with open("assets/receipt.svg", "w", encoding="utf-8") as f:
        f.write(svg)


def main():
    user = fetch_github()
    cal = user["contributionsCollection"]["contributionCalendar"]
    total = cal["totalContributions"]
    weeks = cal["weeks"]
    repos_total = user["repositories"]["totalCount"]
    since = user["createdAt"][:4]

    all_days = [d for w in weeks for d in w["contributionDays"]]
    active_days = sum(1 for d in all_days if d["contributionCount"] > 0)
    peak = max((d["contributionCount"] for d in all_days), default=0)
    longest = cur = 0
    l_start = l_end = c_start = None
    for d in all_days:
        if d["contributionCount"] > 0:
            if cur == 0:
                c_start = d["date"]
            cur += 1
            if cur > longest:
                longest = cur
                l_start, l_end = c_start, d["date"]
        else:
            cur = 0
    current_streak = 0
    for d in reversed(all_days):
        if d["contributionCount"] > 0:
            current_streak += 1
        elif current_streak > 0 or d["date"] < TODAY:
            break
    longest_range = f"{l_start} – {l_end}" if l_start and l_end else "Last 12M"

    langs = Counter(
        n["primaryLanguage"]["name"]
        for n in user["repositories"]["nodes"]
        if n.get("primaryLanguage")
    )
    top_langs = langs.most_common(6)
    top_lang = top_langs[0][0] if top_langs else "JavaScript"
    lc = fetch_leetcode()
    cf = fetch_codeforces()
    cc = fetch_codechef()
    wk = fetch_wakapi()

    write_heatmap(weeks, total)
    write_github_stats(repos_total, total, active_days, len(all_days), longest, peak, since, top_langs)
    write_cp_card(lc, cf, cc)
    write_receipt(total, active_days, len(all_days), longest, peak, repos_total, lc, top_lang)
    write_coding_time_card(wk)
    write_streak_card(total, current_streak, longest, longest_range, since)
    wrap_external_svg(
        f"https://github-readme-activity-graph.vercel.app/graph?username={USERNAME}&bg_color=0c0d0f&color=eaecef&line=c8ccd0&point=f5dfb8&area=true&area_color=e8c99b&hide_border=true",
        "assets/activity-graph.svg",
        dur="6.6s",
    )
    update_hero_and_readme(total, lc, cf, cc)
    print(f"Updated all 6 targets on {TODAY}: total={total}, repos={repos_total}, lc={lc['total']}, cf={cf['rating']}, cc={cc['rating']}")


if __name__ == "__main__":
    main()
