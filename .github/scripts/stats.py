#!/usr/bin/env python3
"""Build assets/stats.svg (+ assets/snake.svg via snake.py) for the tetra-uv profile (stdlib only).

Combines the public data of several GitHub accounts and renders a 900x260 SVG.
Auth: env GH_TOKEN (the workflow's GITHUB_TOKEN is enough for public data).
On any API/render failure this exits non-zero and leaves the existing SVG alone.
"""
import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape

USERS = ["tetra-uv", "uv-11"]
API = "https://api.github.com/graphql"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "stats.svg")
MAX_BYTES = 80 * 1024
WINDOW_DAYS = 364  # contributionsCollection spans at most one year
MAX_WINDOWS = 6  # look back up to ~6 years for the longest streak

SANS = "'Segoe UI', Inter, system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"
MONO = "'JetBrains Mono','Cascadia Code','Fira Code',Consolas,'SF Mono',Menlo,'Courier New',monospace"
FALLBACK = ["#22D3EE", "#8B5CF6", "#F472B6", "#34D399", "#FBBF24"]
ACC, DIM = "#D9DEE5", "#3D444D"  # silver accent
BAR_SHADES = [ACC, "#8B949E", "#5F6873", "#454D57", "#353C45"]

Q_CAL = """
query($login:String!, $from:DateTime!, $to:DateTime!) {
  user(login:$login) {
    createdAt
    contributionsCollection(from:$from, to:$to) {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""

Q_REPOS = """
query($login:String!, $after:String) {
  user(login:$login) {
    repositories(first:100, after:$after, privacy:PUBLIC, isFork:false,
                 ownerAffiliations:OWNER) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first:10, orderBy:{field:SIZE, direction:DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}"""


def gql(query, variables, token):
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": "bearer " + token,
            "Content-Type": "application/json",
            "User-Agent": "tetra-uv-stats-card",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError("GitHub API HTTP %s" % e.code) from None
    if body.get("errors") or not body.get("data") or not body["data"].get("user"):
        msgs = "; ".join(e.get("message", "?") for e in body.get("errors", []))
        raise RuntimeError("GraphQL error for %s: %s" % (variables.get("login"), msgs or "no user"))
    return body["data"]["user"]


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_user(login, token, now):
    """Return dict with per-day counts, last-year totals, repo + language data."""
    days = {}
    year = {"commits": 0, "contrib": 0}
    created = None
    to = now
    for i in range(MAX_WINDOWS):
        frm = to - timedelta(days=WINDOW_DAYS)
        u = gql(Q_CAL, {"login": login, "from": iso(frm), "to": iso(to)}, token)
        if created is None:
            created = datetime.strptime(u["createdAt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        cc = u["contributionsCollection"]
        for w in cc["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
        if i == 0:
            year["commits"] = cc["totalCommitContributions"] + (cc.get("restrictedContributionsCount") or 0)
            year["contrib"] = cc["contributionCalendar"]["totalContributions"]
        if frm <= created:
            break
        to = frm

    repos, stars, langs, after = 0, 0, {}, None
    while True:
        u = gql(Q_REPOS, {"login": login, "after": after}, token)["repositories"]
        repos = u["totalCount"]
        for n in u["nodes"]:
            stars += n["stargazerCount"]
            for e in n["languages"]["edges"]:
                name = e["node"]["name"]
                rec = langs.setdefault(name, {"size": 0, "color": e["node"]["color"]})
                rec["size"] += e["size"]
                rec["color"] = rec["color"] or e["node"]["color"]
        if not u["pageInfo"]["hasNextPage"]:
            break
        after = u["pageInfo"]["endCursor"]
    return {"days": days, "year": year, "repos": repos, "stars": stars, "langs": langs}


def streaks(days, today):
    """Current and longest streak (in days) from a merged {date: count} map."""
    longest = run = 0
    d = min(date.fromisoformat(k) for k in days) if days else today
    while d <= today:
        if days.get(d.isoformat(), 0) > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
        d += timedelta(days=1)
    # current: today may still be empty, so allow starting from yesterday
    cur, d = 0, today
    if days.get(d.isoformat(), 0) == 0:
        d -= timedelta(days=1)
    while days.get(d.isoformat(), 0) > 0:
        cur += 1
        d -= timedelta(days=1)
    return cur, longest


def lift(hexcolor):
    """Lighten colours that would disappear on the dark card."""
    try:
        h = hexcolor.lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return None
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if lum < 90:
        k = 0.45
        r, g, b = (int(c + (255 - c) * k) for c in (r, g, b))
    return "#%02X%02X%02X" % (r, g, b)


def render(stats, today):
    tiles = [
        ("commits · past year", stats["commits"], "across both accounts", ACC),
        ("contributions", stats["contrib"], "commits, prs, issues, reviews", DIM),
        ("longest streak", stats["longest"], "days · current %d" % stats["cur"], DIM),
        ("repos", stats["repos"], "public · %d star%s" % (stats["stars"], "" if stats["stars"] == 1 else "s"), DIM),
    ]
    o = []
    a = o.append
    a('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 260" width="900" height="260" role="img" aria-labelledby="st-t">')
    a('<title id="st-t">GitHub stats for tetra-uv and uv-11: %s</title>' % escape(
        "%d commits and %d contributions in the past year, %d day streak, %d public repos"
        % (stats["commits"], stats["contrib"], stats["cur"], stats["repos"])))
    a('<defs>'
      '<linearGradient id="st-sig" x1="0" y1="0" x2="1" y2="0">'
      '<stop offset="0" stop-color="#22D3EE"/><stop offset=".5" stop-color="#8B5CF6"/><stop offset="1" stop-color="#F472B6"/>'
      '</linearGradient></defs>')
    a('<style>'
      '.st-sans{font-family:%s}.st-mono{font-family:%s}'
      '.st-in{animation:st-in .7s cubic-bezier(.2,.7,.2,1) both}'
      '.st-bar{transform-box:fill-box;transform-origin:left center;animation:st-grow .9s cubic-bezier(.2,.7,.2,1) both}'
      '@keyframes st-in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}'
      '@keyframes st-grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}'
      '@keyframes st-tri{0%%,100%%{opacity:.55}50%%{opacity:1}}'
      '.st-tri{animation:st-tri 6s ease-in-out infinite}'
      '@media (prefers-reduced-motion: reduce){*{animation:none !important}}'
      '</style>' % (SANS.replace('"', "'"), MONO.replace('"', "'")))
    a('<defs><linearGradient id="st-bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#06070A"/>'
      '<stop offset=".55" stop-color="#0A0D12"/><stop offset="1" stop-color="#0E1218"/></linearGradient>'
      '<radialGradient id="st-gl" cx=".75" cy=".1" r=".6"><stop offset="0" stop-color="#D6DBE2" stop-opacity=".08"/>'
      '<stop offset="1" stop-color="#D6DBE2" stop-opacity="0"/></radialGradient></defs>')
    a('<rect x=".5" y=".5" width="899" height="259" rx="14" fill="url(#st-bg)" stroke="#1E232B"/>')
    a('<rect x=".5" y=".5" width="899" height="259" rx="14" fill="url(#st-gl)"/>')

    # tiles (2x2)
    tw, th, gx, gy, x0, y0 = 216, 96, 12, 12, 24, 22
    for i, (label, num, sub, col) in enumerate(tiles):
        x = x0 + (i % 2) * (tw + gx)
        y = y0 + (i // 2) * (th + gy)
        dl = "%.2fs" % (0.1 + i * 0.12)
        a('<g class="st-in" style="animation-delay:%s">' % dl)
        a('<rect x="%d" y="%d" width="%d" height="%d" rx="12" fill="#0F1217" fill-opacity=".75" stroke="#1E232B"/>' % (x, y, tw, th))
        # tiny triangle glyph (tetra motif), accent only on the first tile
        gx0, gy0 = x + tw - 30, y + 18
        a('<polygon points="%d,%d %d,%d %d,%d" fill="none" stroke="%s" stroke-width="1.2" stroke-linejoin="round"/>'
          % (gx0 + 6, gy0, gx0 + 12, gy0 + 11, gx0, gy0 + 11, col))
        a('<text class="st-mono" x="%d" y="%d" font-size="11" fill="#8B949E">%s</text>' % (x + 20, y + 28, escape(label)))
        a('<text class="st-sans" x="%d" y="%d" font-size="34" font-weight="600" fill="%s">%s</text>' % (x + 18, y + 66, ACC if i == 0 else "#E6EDF3", "{:,}".format(num)))
        a('<text class="st-mono" x="%d" y="%d" font-size="10.5" fill="#5F6873">%s</text>' % (x + 20, y + 84, escape(sub)))
        a('</g>')

    # languages
    lx, lw = 508, 368
    a('<g class="st-in" style="animation-delay:.1s">')
    a('<text class="st-mono" x="%d" y="40" font-size="11" fill="#8B949E"><tspan fill="#3D444D">//</tspan> top languages</text>' % lx)
    a('<line x1="%d" y1="50" x2="%d" y2="50" stroke="#1E232B"/>' % (lx, lx + lw))
    a('</g>')
    langs = stats["langs"]
    if not langs:
        a('<text class="st-mono" x="%d" y="100" font-size="12" fill="#484F58">no public code to measure yet</text>' % lx)
    for i, (name, pct, _apicol) in enumerate(langs):
        col = BAR_SHADES[min(i, len(BAR_SHADES) - 1)]  # minimal: accent + greys only
        y = 74 + i * 33
        dl = "%.2fs" % (0.3 + i * 0.12)
        track, h = lw, 7
        w = max(3.0, track * pct / 100.0)
        a('<g>')
        a('<text class="st-sans st-in" style="animation-delay:%s" x="%d" y="%d" font-size="13" fill="#E6EDF3">%s</text>' % (dl, lx, y, escape(name)))
        a('<text class="st-mono st-in" style="animation-delay:%s" x="%d" y="%d" font-size="11.5" text-anchor="end" fill="#8B949E">%.1f%%</text>' % (dl, lx + lw, y, pct))
        a('<rect x="%d" y="%d" width="%d" height="%d" rx="3.5" fill="#161B22"/>' % (lx, y + 8, lw, h))
        a('<rect class="st-bar" style="animation-delay:%s" x="%d" y="%d" width="%.1f" height="%d" rx="3.5" fill="%s"/>' % (dl, lx, y + 8, w, h, col))
        a('</g>')

    a('<text class="st-mono" x="%d" y="248" font-size="10" text-anchor="end" fill="#484F58">%s</text>'
      % (876, escape("%s · updated %s" % (" + ".join(USERS), today.isoformat()))))
    a('</svg>')
    return "".join(o)


def main():
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GH_TOKEN is not set", file=sys.stderr)
        return 2
    now = datetime.now(timezone.utc).replace(microsecond=0)
    today = now.date()

    merged_days, commits, contrib, repos, stars, langs = {}, 0, 0, 0, 0, {}
    for login in USERS:
        r = fetch_user(login, token, now)
        for k, v in r["days"].items():
            merged_days[k] = merged_days.get(k, 0) + v
        commits += r["year"]["commits"]
        contrib += r["year"]["contrib"]
        repos += r["repos"]
        stars += r["stars"]
        for n, rec in r["langs"].items():
            cur = langs.setdefault(n, {"size": 0, "color": rec["color"]})
            cur["size"] += rec["size"]
            cur["color"] = cur["color"] or rec["color"]
        print("%s: %d commits, %d contributions (past year), %d public repos" % (login, r["year"]["commits"], r["year"]["contrib"], r["repos"]))

    cur, longest = streaks(merged_days, today)
    total = sum(v["size"] for v in langs.values())
    top = sorted(langs.items(), key=lambda kv: kv[1]["size"], reverse=True)[:5]
    lang_rows = []
    for i, (name, rec) in enumerate(top):
        col = lift(rec["color"]) if rec["color"] else None
        lang_rows.append((name, 100.0 * rec["size"] / total if total else 0.0, col or FALLBACK[i % len(FALLBACK)]))

    stats = {"commits": commits, "contrib": contrib, "cur": cur, "longest": longest,
             "repos": repos, "stars": stars, "langs": lang_rows}
    svg = render(stats, today)

    ET.fromstring(svg)  # must be well-formed
    if len(svg.encode()) > MAX_BYTES:
        print("SVG too large", file=sys.stderr)
        return 3
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from snake import render_snake
    snake_svg = render_snake(merged_days, today, USERS)
    ET.fromstring(snake_svg)
    if len(snake_svg.encode()) > 120 * 1024:
        print("snake SVG too large", file=sys.stderr)
        return 3
    out = os.path.normpath(OUT)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    for path, body in ((out, svg), (os.path.join(os.path.dirname(out), "snake.svg"), snake_svg)):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        os.replace(tmp, path)
    print("combined: commits=%d contrib=%d streak=%d (longest %d) repos=%d stars=%d" % (commits, contrib, cur, longest, repos, stars))
    print("languages:", ", ".join("%s %.1f%%" % (n, p) for n, p, _ in lang_rows))
    print("wrote %s (%d bytes)" % (out, len(svg.encode())))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # never leave a half-written SVG behind
        print("stats.py failed: %s" % e, file=sys.stderr)
        sys.exit(1)
