#!/usr/bin/env python3
"""Refreshes the live parts of the profile: stats card, project cards, README project block.

Standard library only. Runs inside GitHub Actions (see .github/workflows/update-profile.yml).
"""
import calendar
import datetime as dt
import html
import json
import os
import re
import textwrap
import urllib.request

USER = os.environ.get("GH_USER", "iamplaho")
TOKEN = os.environ.get("GH_TOKEN", "")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
DATA = os.path.join(ROOT, "data", "profile.json")

THEMES = {
    "dark": dict(card="#151b23", line="#3d444d", ink="#e6edf3", mut="#9198a1", acc="#cdd5de"),
    "light": dict(card="#f6f8fa", line="#d1d9e0", ink="#1f2328", mut="#59636e", acc="#7b848e"),
}
SANS = "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"
HEAD = "'SyneE','Syne'," + SANS
LANG_COLORS = {"Python": "#3572A5", "Rust": "#dea584", "C#": "#178600", "C++": "#f34b7d", "C": "#555555",
               "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Shell": "#89e051", "HTML": "#e34c26"}
esc = html.escape


# ---------------------------------------------------------------- data
def http(url, use_api=False):
    headers = {"User-Agent": "profile-readme-bot"}
    if use_api:
        headers["Accept"] = "application/vnd.github+json"
        if TOKEN:
            headers["Authorization"] = "Bearer " + TOKEN
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as exc:  # network problems must never break the profile
        print("warn:", url, exc)
        return None


def api(path):
    text = http("https://api.github.com" + path, True)
    return json.loads(text) if text else None


def contributions(year):
    page = http(f"https://github.com/users/{USER}/contributions?from={year}-01-01&to={year}-12-31")
    if not page:
        return {}
    ids = {i: d for d, i in re.findall(r'data-date="(\d{4}-\d\d-\d\d)"\s+id="([^"]+)"', page)}
    out = {}
    for i, n in re.findall(r'for="([^"]+)"[^>]*>\s*(No|\d+) contributions?', page):
        if i in ids:
            out[ids[i]] = 0 if n == "No" else int(n)
    return out


def monthly(days):
    today = dt.date.today()
    seq = []
    for k in range(11, -1, -1):
        y, m = today.year, today.month - k
        while m <= 0:
            m += 12
            y -= 1
        seq.append((y, m))
    return [{"label": calendar.month_abbr[m],
             "count": sum(c for d, c in days.items() if d.startswith(f"{y}-{m:02d}"))} for y, m in seq]


def collect():
    old = json.load(open(DATA, encoding="utf-8")) if os.path.exists(DATA) else {}
    data = dict(old)
    user = api(f"/users/{USER}")
    repos = api(f"/users/{USER}/repos?per_page=100&type=owner")
    if user and repos is not None:
        own = [r for r in repos if not r["fork"] and not r["archived"] and r["name"].lower() != USER.lower()]
        own.sort(key=lambda r: r["pushed_at"] or "", reverse=True)
        own.sort(key=lambda r: r["stargazers_count"], reverse=True)
        langs = {}
        for r in own:
            for k, v in (api(f"/repos/{USER}/{r['name']}/languages") or {}).items():
                langs[k] = langs.get(k, 0) + v
        data.update(
            followers=user["followers"], repos=len(own), stars=sum(r["stargazers_count"] for r in own), langs=langs,
            projects=[dict(name=r["name"], desc=r["description"] or "", lang=r["language"] or "",
                           stars=r["stargazers_count"], forks=r["forks_count"], url=r["html_url"]) for r in own[:4]])
    days = {}
    for y in (dt.date.today().year - 1, dt.date.today().year):
        days.update(contributions(y))
    if days:
        data["months"] = monthly(days)
        data["contribs"] = sum(m["count"] for m in data["months"])
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    json.dump(data, open(DATA, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return data


# ---------------------------------------------------------------- svg helpers
def font_face():
    path = os.path.join(ROOT, "scripts", "fonts", "syne-800.b64")
    if not os.path.exists(path):
        return ""
    b64 = open(path).read().strip()
    return ("@font-face{font-family:'SyneE';font-weight:800;"
            f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")


def css(t):
    return f"""{font_face()}
.h{{font-family:{HEAD};font-weight:800}}.s{{font-family:{SANS}}}
@keyframes up{{from{{opacity:0;transform:translateY(8px)}}}}
@keyframes draw{{from{{stroke-dashoffset:1}}to{{stroke-dashoffset:0}}}}
@keyframes fade{{from{{opacity:0}}}}
@keyframes grow{{from{{transform:scaleX(0)}}}}
.u{{animation:up .9s cubic-bezier(.16,1,.3,1) both}}
.ln{{fill:none;stroke:{t['acc']};stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:1;animation:draw 2.4s cubic-bezier(.65,0,.35,1) .5s both}}
.ar{{animation:fade 1.4s ease 1.7s both}}
.dt{{fill:{t['card']};stroke:{t['acc']};stroke-width:2;animation:fade .5s ease both}}
.bar{{transform-box:fill-box;transform-origin:left center;animation:grow 1.7s cubic-bezier(.16,1,.3,1) both}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}"""


def wrap_svg(w, h, t, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{esc(title)}"><title>{esc(title)}</title><style>{css(t)}</style>{body}</svg>\n')


# ---------------------------------------------------------------- stats
def stats_svg(d, t):
    W = 800
    out = []
    tiles = [("Contributions, last 12 months", d.get("contribs", 0)), ("Repositories", d.get("repos", 0)),
             ("Stars", d.get("stars", 0)), ("Followers", d.get("followers", 0))]
    tw = (W - 36) / 4
    for i, (label, val) in enumerate(tiles):
        x = i * (tw + 12)
        out.append(f'<g class="u" style="animation-delay:{i * .1:.1f}s"><rect x="{x:.1f}" y="1" width="{tw:.1f}" height="84" rx="12" '
                   f'fill="{t["card"]}" stroke="{t["line"]}"/><text class="h" x="{x + 18:.1f}" y="46" font-size="32" fill="{t["ink"]}">{val:,}</text>'
                   f'<text class="s" x="{x + 18:.1f}" y="69" font-size="12" fill="{t["mut"]}">{esc(label)}</text></g>')
    # chart
    y0, ch = 104, 232
    months = d.get("months") or [{"label": m, "count": 0} for m in calendar.month_abbr[1:]]
    mx = max(max(m["count"] for m in months), 1)
    base, top = y0 + 188, y0 + 66
    X = lambda i: 56 + i * (720 / 11)
    Y = lambda v: base - v / mx * (base - top)
    pts = [(X(i), Y(m["count"])) for i, m in enumerate(months)]
    path = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    grid = "".join(f'<line x1="56" x2="776" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{t["line"]}" stroke-dasharray="3 5"/>'
                   f'<text class="s" x="44" y="{Y(v) + 4:.1f}" font-size="11" fill="{t["mut"]}" text-anchor="end">{round(v)}</text>'
                   for v in (0, mx / 2, mx))
    out.append(f'<g class="u" style="animation-delay:.4s"><rect x="0" y="{y0}" width="{W}" height="{ch}" rx="12" fill="{t["card"]}" stroke="{t["line"]}"/>'
               f'<text class="s" x="20" y="{y0 + 30}" font-size="13" fill="{t["mut"]}">Contributions per month</text>{grid}'
               f'<defs><linearGradient id="ag" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t["acc"]}" stop-opacity=".28"/>'
               f'<stop offset="1" stop-color="{t["acc"]}" stop-opacity="0"/></linearGradient></defs>'
               f'<path class="ar" d="{path} L{X(11):.1f},{base} L{X(0):.1f},{base}Z" fill="url(#ag)"/>'
               f'<path class="ln" pathLength="1" d="{path}"/>'
               + "".join(f'<circle class="dt" style="animation-delay:{1.2 + i * .15:.2f}s" cx="{x:.1f}" cy="{y:.1f}" r="3.6"/>' for i, (x, y) in enumerate(pts))
               + "".join(f'<text class="s" x="{X(i):.1f}" y="{base + 24}" font-size="11" fill="{t["mut"]}" text-anchor="middle">{m["label"]}</text>' for i, m in enumerate(months))
               + '</g>')
    # languages
    y1 = y0 + ch + 16
    langs = sorted((d.get("langs") or {}).items(), key=lambda kv: -kv[1])[:5]
    total = sum(v for _, v in langs) or 1
    h = 62 + 30 * max(len(langs), 1)
    rows = [f'<text class="s" x="20" y="{y1 + 30}" font-size="13" fill="{t["mut"]}">Languages by code size</text>']
    if not langs:
        rows.append(f'<text class="s" x="20" y="{y1 + 62}" font-size="13" fill="{t["mut"]}">No public code yet.</text>')
    for i, (name, v) in enumerate(langs):
        yy = y1 + 62 + i * 30
        pct = v / total
        rows.append(f'<text class="s" x="20" y="{yy + 4}" font-size="13" fill="{t["ink"]}">{esc(name)}</text>'
                    f'<rect x="130" y="{yy - 3}" width="590" height="6" rx="3" fill="{t["line"]}"/>'
                    f'<rect class="bar" style="animation-delay:{.5 + i * .12:.2f}s" x="130" y="{yy - 3}" width="{max(590 * pct, 6):.1f}" height="6" rx="3" fill="{t["acc"]}"/>'
                    f'<text class="s" x="780" y="{yy + 4}" font-size="12" fill="{t["mut"]}" text-anchor="end">{pct * 100:.0f}%</text>')
    out.append(f'<g class="u" style="animation-delay:.6s"><rect x="0" y="{y1}" width="{W}" height="{h}" rx="12" fill="{t["card"]}" stroke="{t["line"]}"/>{"".join(rows)}</g>')
    return wrap_svg(W, y1 + h + 2, t, f"GitHub statistics for {USER}", "".join(out))


# ---------------------------------------------------------------- project cards
def card_svg(p, t):
    desc = p["desc"] or "Open-source project on GitHub."
    lines = textwrap.wrap(desc, 52)
    if len(lines) > 2:
        lines = lines[:2]
        lines[1] = lines[1].rstrip(" .,;") + "…"
    body = (f'<g class="u"><rect x="1" y="1" width="390" height="118" rx="12" fill="{t["card"]}" stroke="{t["line"]}"/>'
            f'<text class="h" x="20" y="34" font-size="17" fill="{t["ink"]}">{esc(p["name"])}</text>'
            + "".join(f'<text class="s" x="20" y="{58 + i * 18}" font-size="12.5" fill="{t["mut"]}">{esc(l)}</text>' for i, l in enumerate(lines)))
    x = 20
    if p["lang"]:
        body += (f'<circle cx="{x + 5}" cy="99" r="5" fill="{LANG_COLORS.get(p["lang"], "#8b949e")}"/>'
                 f'<text class="s" x="{x + 16}" y="103" font-size="12" fill="{t["mut"]}">{esc(p["lang"])}</text>')
        x += 30 + 7 * len(p["lang"])
    body += f'<text class="s" x="{x}" y="103" font-size="12" fill="{t["mut"]}">★ {p["stars"]}   ⑂ {p["forks"]}</text></g>'
    return wrap_svg(392, 120, t, f"Repository {p['name']}", body)


def update_projects(data):
    projects = data.get("projects") or []
    pdir = os.path.join(ASSETS, "projects")
    os.makedirs(pdir, exist_ok=True)
    keep = set()
    cards = []
    for p in projects:
        for th, t in THEMES.items():
            fn = f"{p['name']}-{th}.svg"
            keep.add(fn)
            open(os.path.join(pdir, fn), "w", encoding="utf-8").write(card_svg(p, t))
        n = esc(p["name"])
        cards.append(f'<a href="{esc(p["url"])}"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/projects/{n}-dark.svg">'
                     f'<source media="(prefers-color-scheme: light)" srcset="assets/projects/{n}-light.svg">'
                     f'<img src="assets/projects/{n}-light.svg" width="390" alt="{n}"></picture></a>')
    for fn in os.listdir(pdir):
        if fn not in keep:
            os.remove(os.path.join(pdir, fn))
    if len(projects) % 2 == 1 or not projects:
        cards.append('<picture><source media="(prefers-color-scheme: dark)" srcset="assets/soon-dark.svg">'
                     '<source media="(prefers-color-scheme: light)" srcset="assets/soon-light.svg">'
                     '<img src="assets/soon-light.svg" width="390" alt="More coming soon"></picture>')
    block = '<!--PROJECTS:START-->\n<p align="center">\n' + "\n".join(cards) + '\n</p>\n<!--PROJECTS:END-->'
    path = os.path.join(ROOT, "README.md")
    text = open(path, encoding="utf-8").read()
    text = re.sub(r"<!--PROJECTS:START-->.*?<!--PROJECTS:END-->", lambda _: block, text, flags=re.S)
    open(path, "w", encoding="utf-8").write(text)


def main():
    data = collect()
    for th, t in THEMES.items():
        open(os.path.join(ASSETS, f"stats-{th}.svg"), "w", encoding="utf-8").write(stats_svg(data, t))
    update_projects(data)
    print("done:", {k: data.get(k) for k in ("contribs", "repos", "stars", "followers")})


if __name__ == "__main__":
    main()
