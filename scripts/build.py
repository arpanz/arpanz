#!/usr/bin/env python3
"""Draws every SVG the profile README shows, each in a light and a dark version.

    python3 scripts/build.py           # full run on your machine (needs `gh`, signed in)
    python3 scripts/build.py --public  # what the daily Action runs: calendar only,
                                       # languages come from assets/data.json

GitHub strips scripts and CSS from a README, so all motion lives inside these SVG
files. Each file carries its own colours and uses system fonts. Animations rest on
their final frame, so a viewer with reduced motion turned on still sees everything.
Every random choice is seeded, so unchanged data gives byte-identical files.
"""
import argparse
import base64
import hashlib
import json
import math
import random
import subprocess
import sys
from datetime import date, datetime, timezone
from html import escape
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
DATA = OUT / "data.json"
ICONS = json.loads((ROOT / "scripts" / "icons.json").read_text())  # simple-icons 13.21.0, CC0
APP_ICONS = ROOT / "scripts" / "app-icons"
LOGIN = "arpanz"
W = 840

# Hand-set, as of 28 Nov 2026: GitHub cannot see Play Console numbers.
APPS_ON_PLAY = "8"
INSTALLS = "50K+"

# Featured apps: what each one does, and the engineering under it.
APPS = [
    dict(icon="csv", name="CSVLab", installs="10K+",
         note=["Streams huge files into SQLite", "on a background isolate"]),
    dict(icon="json", name="JSONLab", installs="10K+",
         note=["Parses, validates and searches", "off the UI thread"]),
    dict(icon="kampusvibes", name="Kampus Vibes", installs="1K+",
         note=["Campus app for KIIT: a full", "timetable from a roll number"]),
]

TIMELINE = [
    ("2020", ["Joined GitHub"]),
    ("2022", ["First repos:", "HTML and JavaScript"]),
    ("2025", ["Flutter. First apps", "with real users"]),
    ("Early 2026", ["LivinLabs tools", "ship on Google Play"]),
    ("Sep 2026", ["Native macOS", "apps in Swift"]),
    ("Nov 2026", ["PDF reader on a Rust", "engine, PRs upstream"]),
]

TOOLBOX = ["flutter", "android", "firebase", "supabase", "react", "nodedotjs", "fastapi",
           "sqlite", "githubactions", "cloudflare"]
LANG_ICON = {"Dart": "dart", "Rust": "rust", "TypeScript": "typescript", "Python": "python",
             "Kotlin": "kotlin", "JavaScript": "javascript", "Swift": "swift"}
# Brand colours that vanish on one of the two backgrounds.
ICON_FIX = {
    "dark": {"flutter": "#54C5F8", "dart": "#2CB7F6", "rust": "#DEA584", "sqlite": "#4FB3E8",
             "python": "#5A9FD4", "firebase": "#FFCA28"},
    "light": {"react": "#149ECA", "javascript": "#C9A800", "firebase": "#F57C00"},
}

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"

# Blueprint in dark mode, whiteprint in light mode. Line work, a drafting grid, one
# redline colour for emphasis. The jungle keeps its own natural colours.
THEMES = {
    "light": dict(
        mode="light", paper="#f5f8fc", paper2="#ebf1f9", grid="#e3ebf5", grid2="#cfdcee",
        line="#8aa8cf", ink="#0f2a4d", ink2="#4c6c93", accent="#1f6fd1", accent2="#e0571b",
        clay="#e0571b", window="#7fa7dc",
        sky=("#cfe6ff", "#e9f7ff", "#f3fbf2"), hills=("#cfe9dc", "#b4dcc6"), sun="#fcd34d",
        ground=("#8fcf6e", "#6fb556"), soil=("#a0693f", "#7c4d2c"), dot="#5d9a45",
        trunk="#7a4e2d", greens=["#2f9e4f", "#3cb35a", "#258a48", "#4caf50", "#2b9a6b", "#55b748"],
        light_side="#ffffff", shadow="#1f4d1f", j_ink="#14361f", j_ink2="#3d5f48",
    ),
    "dark": dict(
        mode="dark", paper="#0b1e3a", paper2="#0f2748", grid="#122b52", grid2="#1a3a68",
        line="#4f78ad", ink="#e8f2ff", ink2="#9fbbe0", accent="#5ad1ff", accent2="#ffb547",
        clay="#ffb547", window="#ffcf70",
        sky=("#070b1d", "#0e1d36", "#132a2c"), hills=("#10233a", "#12302f"), sun="#f1f5f9",
        ground=("#1f4a2f", "#183b26"), soil=("#3a2a1e", "#2a1d14"), dot="#2c6a3e",
        trunk="#4b3527", greens=["#1f7a4c", "#25875a", "#1b6a45", "#2e8650", "#1f7f63", "#3a8f4a"],
        light_side="#cfe9ff", shadow="#000000", j_ink="#e6edf3", j_ink2="#9fb3c0",
    ),
}

CAL_QUERY = """
query($login: String!) { user(login: $login) {
  contributionsCollection { contributionCalendar { totalContributions
    weeks { contributionDays { date weekday contributionCount } } } } } }
"""
LANG_QUERY = """
{ viewer { repositories(ownerAffiliations: OWNER, isFork: false, first: 100) {
    nodes { languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
      edges { size node { name } } } } } } }
"""
SKIP_LANGS = {"Jupyter Notebook", "HTML", "CSS", "SCSS", "Astro", "Shell", "CMake", "C++", "C",
              "Ruby", "Objective-C", "Makefile", "Dockerfile", "Batchfile", "PowerShell", "AIDL",
              "AppleScript"}
# Someone else's code kept in my repos: patched copies of the hayro crates in the PDF reader.
VENDORED = {"Rust": 1_773_814}
TOP_LANGS = 7
# The calendar picture: "city" (3D buildings) or "jungle" (trees).
CALENDAR_STYLE = "city"


# ---------------------------------------------------------------- data

def gh_graphql(query, **variables):
    args = ["gh", "api", "graphql", "-f", "query=" + query]
    for key, value in variables.items():
        args += ["-F", f"{key}={value}"]
    res = subprocess.run(args, capture_output=True, text=True)
    if res.returncode:
        sys.exit(f"gh api graphql failed: {res.stderr.strip()}")
    return json.loads(res.stdout)["data"]


def fetch_calendar():
    cal = gh_graphql(CAL_QUERY, login=LOGIN)["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = [[(d["date"], d["weekday"], d["contributionCount"]) for d in w["contributionDays"]]
             for w in cal["weeks"]]
    return cal["totalContributions"], weeks


def fetch_languages():
    sizes = {}
    for repo in gh_graphql(LANG_QUERY)["viewer"]["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name not in SKIP_LANGS:
                sizes[name] = sizes.get(name, 0) + edge["size"]
    for name, size in VENDORED.items():
        sizes[name] = max(0, sizes.get(name, 0) - size)
    total = sum(sizes.values())
    top = sorted(sizes.items(), key=lambda kv: -kv[1])[:TOP_LANGS]
    return [[name, round(100 * size / total, 2)] for name, size in top]


# ---------------------------------------------------------------- helpers

def svg(width, height, label, style, body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" role="img" aria-label="{escape(label)}">\n'
            f'<title>{escape(label)}</title>\n<defs>{defs}</defs>\n<style>\n{style}\n'
            '@media (prefers-reduced-motion: reduce){*{animation:none!important}}\n'
            f'</style>\n{body}\n</svg>\n')


def mix(a, b, t):
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def stable(seed):
    return int(hashlib.md5(str(seed).encode()).hexdigest()[:8], 16)


def icon_path(slug, x, y, size, color):
    return (f'<path transform="translate({x:.1f} {y:.1f}) scale({size / 24:.4f})" fill="{color}" '
            f'd="{ICONS[slug]["path"]}"/>')


def icon_color(slug, t):
    return ICON_FIX[t["mode"]].get(slug, ICONS[slug]["hex"])


def app_icon_href(name):
    return "data:image/png;base64," + base64.b64encode((APP_ICONS / f"{name}.png").read_bytes()).decode()


# ---------------------------------------------------------------- shared drawing bits

def ridge(base, amp, seed, width=W, height=400, step=(60, 130)):
    """A soft hill line from x=0 to width, closed down to the bottom (used by the jungle)."""
    r = random.Random(seed)
    d, x = f"M0 {height} L0 {base:.0f}", 0
    while x < width:
        nx = min(width, x + r.uniform(*step))
        d += f" Q{(x + nx) / 2:.0f} {base - r.uniform(.3, 1) * amp:.0f} {nx:.0f} {base + r.uniform(-amp * .15, amp * .15):.0f}"
        x = nx
    return d + f" L{width} {height} Z"


def grid_defs(t):
    """Drafting grid: fine lines every 12px, heavier every 60px."""
    return (f'<pattern id="gm" width="12" height="12" patternUnits="userSpaceOnUse">'
            f'<path d="M12 0 L0 0 0 12" fill="none" stroke="{t["grid"]}" stroke-width=".7"/></pattern>'
            f'<pattern id="gM" width="60" height="60" patternUnits="userSpaceOnUse">'
            f'<rect width="60" height="60" fill="url(#gm)"/>'
            f'<path d="M60 0 L0 0 0 60" fill="none" stroke="{t["grid2"]}" stroke-width="1"/></pattern>'
            f'<pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<rect width="6" height="6" fill="{t["accent"]}" fill-opacity=".14"/>'
            f'<path d="M0 0 V6" stroke="{t["accent"]}" stroke-width="2"/></pattern>')


def sheet(width, height, t, rx=10, marks=True):
    """Paper, grid, border and corner registration marks."""
    out = (f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="{rx}" fill="{t["paper"]}"/>'
           f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="{rx}" fill="url(#gM)"/>'
           f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="{rx}" fill="none" stroke="{t["line"]}"/>')
    if marks:
        m, L = 8, 10
        for cx, cy, sx, sy in [(m, m, 1, 1), (width - m, m, -1, 1), (m, height - m, 1, -1), (width - m, height - m, -1, -1)]:
            out += (f'<path d="M{cx} {cy + sy * L} V{cy} H{cx + sx * L}" fill="none" stroke="{t["accent"]}" '
                    f'stroke-opacity=".7" stroke-width="1.2"/>')
    return out


BP_STYLE = """
.plot{{stroke-dasharray:100;animation:plot 1.6s ease-out backwards}}
.fade{{animation:fade .8s ease-out backwards}}
@keyframes plot{{from{{stroke-dashoffset:100}}}}
@keyframes fade{{from{{opacity:0}}}}
.model{{transform-box:fill-box;transform-origin:50% 100%;animation:rise 1s cubic-bezier(.2,.8,.2,1) backwards}}
@keyframes rise{{from{{transform:scaleY(0)}}}}"""


# ---------------------------------------------------------------- jungle

def tree(kind, x, y, s, t, seed, depth):
    """One tree standing at (x, y), s px tall. depth 0 = back row, 1 = front row."""
    rnd = random.Random(seed)
    fog = t["sky"][1]
    g1 = mix(t["greens"][rnd.randrange(len(t["greens"]))], fog, .3 * (1 - depth))
    g2 = mix(g1, t["light_side"], .24 if t["mode"] == "light" else .14)
    g0 = mix(g1, "#000000", .25)
    trunk = mix(t["trunk"], fog, .2 * (1 - depth))
    out = [f'<ellipse cx="{x:.1f}" cy="{y + .5:.1f}" rx="{max(2.5, s * .26):.1f}" ry="{max(1, s * .07):.1f}" '
           f'fill="{t["shadow"]}" fill-opacity=".22"/>']
    if kind == "bush":
        out += [f'<ellipse cx="{x:.1f}" cy="{y - s * .3:.1f}" rx="{s * .5:.1f}" ry="{s * .34:.1f}" fill="{g1}"/>',
                f'<ellipse cx="{x - s * .14:.1f}" cy="{y - s * .4:.1f}" rx="{s * .24:.1f}" ry="{s * .17:.1f}" fill="{g2}"/>']
    elif kind == "round":
        r = s * .33
        out += [f'<rect x="{x - .9:.1f}" y="{y - s * .5:.1f}" width="1.8" height="{s * .5:.1f}" fill="{trunk}"/>',
                f'<circle cx="{x:.1f}" cy="{y - s + r:.1f}" r="{r:.1f}" fill="{g1}"/>',
                f'<circle cx="{x - r * .35:.1f}" cy="{y - s + r * .7:.1f}" r="{r * .45:.1f}" fill="{g2}"/>']
    elif kind == "pine":
        out.append(f'<rect x="{x - 1:.1f}" y="{y - s * .25:.1f}" width="2" height="{s * .25:.1f}" fill="{trunk}"/>')
        # Three tiers, widest at the bottom; each tier's base sits a little above the last.
        for base, apex, half, fill in [(.18, .62, .26, g1), (.42, .82, .2, g0), (.62, 1.0, .14, g1)]:
            yb, ya, hw = y - s * base, y - s * apex, s * half + 1.5
            out.append(f'<path d="M{x - hw:.1f} {yb:.1f} L{x:.1f} {ya:.1f} L{x + hw:.1f} {yb:.1f} Z" fill="{fill}"/>')
            out.append(f'<path d="M{x - hw:.1f} {yb:.1f} L{x:.1f} {ya:.1f} L{x - hw * .15:.1f} {yb:.1f} Z" fill="{g2}"/>')
    elif kind == "broad":
        r = s * .26
        out += [f'<path d="M{x - 1.2:.1f} {y:.1f} L{x - .8:.1f} {y - s * .55:.1f} L{x + .8:.1f} {y - s * .55:.1f} L{x + 1.2:.1f} {y:.1f} Z" fill="{trunk}"/>',
                f'<circle cx="{x - r * .8:.1f}" cy="{y - s * .62:.1f}" r="{r:.1f}" fill="{g0}"/>',
                f'<circle cx="{x + r * .85:.1f}" cy="{y - s * .6:.1f}" r="{r * .95:.1f}" fill="{g1}"/>',
                f'<circle cx="{x:.1f}" cy="{y - s + r * 1.05:.1f}" r="{r * 1.1:.1f}" fill="{g1}"/>',
                f'<circle cx="{x - r * .4:.1f}" cy="{y - s + r * .8:.1f}" r="{r * .5:.1f}" fill="{g2}"/>']
    else:  # palm, for the five busiest days
        lean = (rnd.random() - .5) * s * .35
        tx, ty = x + lean, y - s
        out.append(f'<path d="M{x - 1.6:.1f} {y:.1f} Q{x + lean * .2:.1f} {y - s * .5:.1f} {tx - .9:.1f} {ty:.1f} '
                   f'L{tx + .9:.1f} {ty:.1f} Q{x + lean * .2 + 2:.1f} {y - s * .5:.1f} {x + 1.6:.1f} {y:.1f} Z" fill="{trunk}"/>')
        for a in (-165, -130, -95, -60, -25, 195, -5):
            rad = math.radians(a)
            L = s * .5
            ex, ey = tx + math.cos(rad) * L, ty + math.sin(rad) * L * .5 + L * .4
            cx, cy = tx + math.cos(rad) * L * .5, ty + math.sin(rad) * L * .7 - 2
            fill = g2 if a in (-95, -60) else g1
            out.append(f'<path d="M{tx:.1f} {ty:.1f} Q{cx:.1f} {cy:.1f} {ex:.1f} {ey:.1f} '
                       f'Q{cx:.1f} {cy + 3.5:.1f} {tx:.1f} {ty + 1.8:.1f} Z" fill="{fill}"/>')
        out.append(f'<circle cx="{tx - 1.5:.1f}" cy="{ty + 2:.1f}" r="1.8" fill="{trunk}"/>'
                   f'<circle cx="{tx + 1.5:.1f}" cy="{ty + 2.5:.1f}" r="1.8" fill="{trunk}"/>')
    return "".join(out)


def tree_height(n, p95):
    return 11 + 62 * min(1.15, n / p95) ** .65


def jungle(t, total, weeks):
    H = 330
    ncol = len(weeks)
    px, dx, dy = 14.2, 5.0, 8.6
    x0 = (W - ((ncol - 1) * px + 6 * dx)) / 2 - 2
    y0 = 236
    counts = sorted(c for w in weeks for _, _, c in w if c)

    def q(f):
        return counts[min(len(counts) - 1, int(len(counts) * f))] if counts else 1

    q1, q2, q3, p95 = q(.25), q(.5), q(.75), max(q(.95), 1)
    ranked = sorted(((c, d) for w in weeks for d, _, c in w if c), reverse=True)
    top_days = {d for _, d in ranked[:5]}
    sway_days = {d for _, d in ranked[:18]}
    busiest = ranked[0] if ranked else (0, "")

    def pos(c, r):
        return x0 + c * px + r * dx, y0 + r * dy

    rnd = random.Random(11)
    night = t["mode"] == "dark"
    if night:
        stars = "".join(
            f'<circle cx="{rnd.uniform(10, 830):.0f}" cy="{rnd.uniform(8, 175):.0f}" r="{rnd.choice([.6, .8, 1, 1.3]):.1f}" '
            f'fill="{t["ink"]}" class="tw{rnd.randrange(3)}"/>' for _ in range(70))
        sky = (f'{stars}<circle cx="770" cy="64" r="48" fill="url(#halo)"/>'
               f'<circle cx="770" cy="64" r="17" fill="{t["sun"]}"/>'
               f'<circle cx="777" cy="59" r="15" fill="{mix(t["sky"][0], t["sky"][1], .3)}"/>')
    else:
        clouds = "".join(
            f'<g class="cloud" style="animation-duration:{dur}s;animation-delay:{d}s"><g transform="translate({cx} {cy}) scale({sc})">'
            '<path fill="#fff" fill-opacity=".85" d="M-30 6 Q-30 -6 -16 -6 Q-12 -18 2 -16 Q14 -24 24 -10 Q36 -10 34 6 Z"/></g></g>'
            for cx, cy, sc, dur, d in [(140, 92, 1.0, 90, -20), (470, 128, .7, 120, -70), (620, 74, .55, 150, -110)])
        sky = (f'<circle cx="770" cy="64" r="60" fill="url(#halo)"/>'
               f'<circle cx="770" cy="64" r="20" fill="{t["sun"]}"/>{clouds}'
               f'<g class="bird"><path d="M0 0 q5 -5 10 0 q5 -5 10 0" fill="none" stroke="{t["ink2"]}" stroke-width="1.4"/>'
               f'<path d="M26 8 q4 -4 8 0 q4 -4 8 0" fill="none" stroke="{t["ink2"]}" stroke-width="1.2"/></g>')

    hills = (f'<path d="{ridge(205, 46, 3, height=H)}" fill="{t["hills"][0]}"/>'
             f'<path d="{ridge(222, 30, 5, height=H)}" fill="{t["hills"][1]}"/>')
    xl, xr = x0 - 10, x0 + (ncol - 1) * px + 10
    yb, yf, sh = y0 - 7, y0 + 6 * dy + 7, 6 * dx + 4
    ground = (f'<path d="M{xl:.1f} {yb} L{xr:.1f} {yb} L{xr + sh:.1f} {yf} L{xl + sh:.1f} {yf} Z" fill="url(#gr)"/>'
              f'<path d="M{xl + sh:.1f} {yf} H{xr + sh:.1f} V{yf + 12} H{xl + sh:.1f} Z" fill="url(#so)"/>')

    dots, trees = [], []
    for r in range(7):
        for c, week in enumerate(weeks):
            day = next((d for d in week if d[1] == r), None)
            if not day:
                continue
            d, _, n = day
            x, y = pos(c, r)
            dots.append(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="3.6" ry="1.4" fill="{t["dot"]}" fill-opacity=".55"/>')
            if not n:
                continue
            size, hv = tree_height(n, p95), stable(d)
            if d in top_days:
                kind = "palm"
            elif n <= q1:
                kind = "bush"
            elif n <= q2:
                kind = ("round", "pine")[hv % 2]
            elif n <= q3:
                kind = ("pine", "broad", "round")[hv % 3]
            else:
                kind = ("broad", "pine")[hv % 2]
            inner = tree(kind, x, y, size, t, hv, r / 6)
            if d in sway_days:
                inner = (f'<g class="sw" style="animation-delay:-{(hv % 40) / 10:.1f}s;'
                         f'animation-duration:{4 + hv % 3}s">{inner}</g>')
            trees.append(f'<g class="gw" style="animation-delay:{.2 + c * .045 + r * .02:.2f}s">{inner}</g>')

    flies = ""
    if night:
        flies = "".join(
            f'<g class="fly f{i % 4}" style="animation-delay:-{rnd.uniform(0, 6):.1f}s">'
            f'<circle cx="{fx:.0f}" cy="{fy:.0f}" r="5" fill="url(#ff)"/>'
            f'<circle cx="{fx:.0f}" cy="{fy:.0f}" r="1.3" fill="#f3e6a6"/></g>'
            for i, (fx, fy) in enumerate((rnd.uniform(40, 800), rnd.uniform(175, 280)) for _ in range(12)))

    months, last = [], None
    end_x = x0 + (len(weeks) - 1) * px + 6 * dx
    for c, week in enumerate(weeks):
        m = week[0][0][:7]
        if m != last and int(week[0][0][8:10]) <= 7:
            mx = x0 + c * px + 6 * dx
            if mx < end_x - 44:
                months.append(f'<text x="{mx:.0f}" y="{yf + 30}" class="mo">'
                              f'{datetime.strptime(m, "%Y-%m").strftime("%b")}</text>')
        last = m

    tx, ty_ = pos(len(weeks) - 1, weeks[-1][-1][1])
    marks = (f'<ellipse cx="{tx:.1f}" cy="{ty_:.1f}" rx="6" ry="2.4" fill="none" stroke="{t["clay"]}" '
             f'stroke-width="1.4" class="today"/>'
             f'<text x="{tx + 3:.1f}" y="{yf + 30}" class="mo" text-anchor="end" style="fill:{t["clay"]}">today</text>')
    if busiest[1]:
        bc, br = next((c, wd) for c, w in enumerate(weeks) for dd, wd, _ in w if dd == busiest[1])
        bx, by = pos(bc, br)
        by -= tree_height(busiest[0], p95) + 8
        when = datetime.strptime(busiest[1], "%Y-%m-%d").strftime("%-d %b")
        anchor = "end" if bx > W - 200 else "start"
        lx = bx - 6 if anchor == "end" else bx + 6
        marks += (f'<g class="up" style="animation-delay:2.8s"><line x1="{bx:.1f}" y1="{by:.1f}" x2="{bx:.1f}" y2="{by - 24:.1f}" '
                  f'stroke="{t["j_ink2"]}" stroke-width="1" stroke-dasharray="2 2"/>'
                  f'<circle cx="{bx:.1f}" cy="{by - 24:.1f}" r="2.5" fill="{t["clay"]}"/>'
                  f'<text x="{lx:.1f}" y="{by - 20:.1f}" class="flag" text-anchor="{anchor}">busiest day: {busiest[0]} on {when}</text></g>')

    defs = f"""<linearGradient id="sk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t['sky'][0]}"/><stop offset=".6" stop-color="{t['sky'][1]}"/><stop offset="1" stop-color="{t['sky'][2]}"/></linearGradient>
<linearGradient id="gr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t['ground'][1]}"/><stop offset="1" stop-color="{t['ground'][0]}"/></linearGradient>
<linearGradient id="so" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t['soil'][0]}"/><stop offset="1" stop-color="{t['soil'][1]}"/></linearGradient>
<radialGradient id="halo"><stop offset="0" stop-color="{t['sun']}" stop-opacity="{.25 if night else .45}"/><stop offset="1" stop-color="{t['sun']}" stop-opacity="0"/></radialGradient>
<radialGradient id="ff"><stop offset="0" stop-color="#f3e6a6" stop-opacity=".5"/><stop offset="1" stop-color="#f3e6a6" stop-opacity="0"/></radialGradient>
<clipPath id="jc"><rect width="{W}" height="{H}" rx="14"/></clipPath>"""
    style = f"""
text{{font-family:{SANS}}}
.tt{{font-family:{MONO};font-size:14px;font-weight:700;letter-spacing:2px;fill:{t['j_ink']}}}
.st{{font-size:12.5px;fill:{t['j_ink2']}}}
.mo{{font-size:11.5px;fill:{t['j_ink2']}}}
.flag{{font-size:12px;fill:{t['j_ink']};font-weight:600}}
.gw{{transform-box:fill-box;transform-origin:50% 100%;animation:grow .7s cubic-bezier(.3,1.45,.5,1) backwards}}
.sw{{transform-box:fill-box;transform-origin:50% 100%;animation:sway 5s ease-in-out infinite alternate}}
.up{{animation:up .6s ease-out backwards}}
.today{{animation:blink 2.4s ease-in-out infinite}}
.tw0{{animation:tw 3s ease-in-out infinite}}.tw1{{animation:tw 4.2s ease-in-out 1s infinite}}.tw2{{opacity:.6}}
.fly{{animation:fa 7s ease-in-out infinite alternate,blink 2.6s ease-in-out infinite}}
.f1{{animation-name:fb,blink;animation-duration:9s,3.1s}}.f2{{animation-name:fc,blink;animation-duration:8s,2.2s}}.f3{{animation-name:fd,blink;animation-duration:10s,3.6s}}
.cloud{{animation:drift 90s linear infinite}}
.bird{{transform:translate(-60px,90px);animation:birds 38s linear 3s infinite}}
@keyframes grow{{from{{transform:scale(0)}}}}
@keyframes sway{{from{{transform:rotate(-2deg)}}to{{transform:rotate(2deg)}}}}
@keyframes up{{from{{opacity:0;transform:translateY(6px)}}}}
@keyframes tw{{50%{{opacity:.2}}}}
@keyframes blink{{0%,100%{{opacity:.25}}50%{{opacity:1}}}}
@keyframes fa{{to{{transform:translate(18px,-12px)}}}}@keyframes fb{{to{{transform:translate(-14px,-16px)}}}}
@keyframes fc{{to{{transform:translate(10px,14px)}}}}@keyframes fd{{to{{transform:translate(-20px,8px)}}}}
@keyframes drift{{from{{transform:translateX(-720px)}}to{{transform:translateX({W - 60}px)}}}}
@keyframes birds{{from{{transform:translate(-60px,90px)}}to{{transform:translate({W + 60}px,60px)}}}}"""
    body = f"""<g clip-path="url(#jc)">
<rect width="{W}" height="{H}" fill="url(#sk)"/>
{sky}
{hills}
{ground}
{''.join(dots)}
{''.join(trees)}
{flies}
</g>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="none" stroke="{t['line']}"/>
<text x="24" y="36" class="tt">COMMIT JUNGLE</text>
<text x="24" y="60" class="st">{total:,} contributions in the last year. One tree per day: the busier the day, the bigger the tree.</text>
{''.join(months)}
{marks}"""
    label = (f"Commit jungle: {total:,} contributions in the last year, one tree per day, sized by that day's count. "
             f"Busiest day: {busiest[0]} contributions on {busiest[1]}.")
    return svg(W, H, label, style, body, defs)


# ---------------------------------------------------------------- 3D models
# A small orthographic engine. World units: x and y on the ground, z up. yaw turns the
# scene on the ground and tilt is how far we look down (the sine of the pitch). With
# 0 < yaw < 90 only the +x and +y faces can be seen; parts are drawn back to front by hand.

ISO_K = math.sqrt(1.5)  # yaw 45 with tilt 1/sqrt(3) gives classic 2:1 isometric at scale 1


class Iso:
    def __init__(self, t, s=1.0, delay=0.0, hl=False, yaw=45, tilt=1 / math.sqrt(3), ox=0.0, oy=0.0):
        self.t, self.delay, self.ox, self.oy, self.yaw = t, delay, ox, oy, yaw
        self.k = s * ISO_K
        self.c, self.sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        self.tilt, self.zs = tilt, math.sqrt(1 - tilt * tilt)
        self.parts, self.bb = [], [1e9, 1e9, -1e9, -1e9]
        ink = t["accent2"] if hl else t["accent"]
        p = t["paper"]
        self.stroke = ink
        self.top, self.left, self.right, self.dark = mix(p, ink, .26), mix(p, ink, .08), mix(p, ink, .17), mix(p, ink, .45)

    def p(self, x, y, z):
        k = self.k
        X = self.ox + (x * self.c - y * self.sn) * k
        Y = self.oy + (x * self.sn + y * self.c) * self.tilt * k - z * self.zs * k
        self.grow(X, Y)
        return X, Y

    def grow(self, X, Y):
        b = self.bb
        b[0], b[1], b[2], b[3] = min(b[0], X), min(b[1], Y), max(b[2], X), max(b[3], Y)

    def depth(self, x, y):
        return x * self.sn + y * self.c

    def path(self, pts, close=True):
        return "M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in (self.p(*q) for q in pts)) + (" Z" if close else "")

    def poly(self, pts, fill, sw=.8, close=True, stroke=None, op=1):
        self.parts.append(f'<path d="{self.path(pts, close)}" fill="{fill}" stroke="{stroke or self.stroke}" '
                          f'stroke-width="{sw}" stroke-linejoin="round"' + (f' stroke-opacity="{op}"' if op != 1 else "") + "/>")

    def line(self, pts, sw=.6, op=.7, stroke=None):
        self.poly(pts, "none", sw, close=False, stroke=stroke, op=op)

    # -- primitives
    def box(self, x, y, z, w, d, h, top=None, front=None, sw=.8):
        self.poly([(x, y + d, z), (x + w, y + d, z), (x + w, y + d, z + h), (x, y + d, z + h)], front or self.left, sw)
        self.poly([(x + w, y, z), (x + w, y + d, z), (x + w, y + d, z + h), (x + w, y, z + h)], self.right, sw)
        self.poly([(x, y, z + h), (x + w, y, z + h), (x + w, y + d, z + h), (x, y + d, z + h)], top or self.top, sw)

    def on_face(self, axis, fixed, pts2d):
        """(u, z) points on a vertical face: axis 'x' is the face along x at y = fixed."""
        return [(u, fixed, v) if axis == "x" else (fixed, u, v) for u, v in pts2d]

    def face_shape(self, axis, fixed, pts2d, fill, sw=.5):
        self.poly(self.on_face(axis, fixed, pts2d), fill, sw)

    def render(self, cls="model"):
        return f'<g class="{cls}" style="animation-delay:{self.delay:.2f}s">{"".join(self.parts)}</g>'

    def place(self, x, bottom, cls="model"):
        """Render so the drawing's bottom edge is centred on (x, bottom)."""
        dx, dy = x - (self.bb[0] + self.bb[2]) / 2, bottom - self.bb[3]
        return f'<g transform="translate({dx:.1f} {dy:.1f})">{self.render(cls)}</g>'


# ---------------------------------------------------------------- commit city

def city(t, total, weeks):
    H = 420
    yaw, tilt, cell = 18, .6, 14.6
    ncol = len(weeks)
    counts = sorted(c for w in weeks for _, _, c in w if c)
    p95 = max(counts[min(len(counts) - 1, int(len(counts) * .95))] if counts else 1, 1)
    ranked = sorted(((c, d) for w in weeks for d, _, c in w if c), reverse=True)
    busiest = ranked[0] if ranked else (0, "")

    probe = Iso(t, s=1 / ISO_K, yaw=yaw, tilt=tilt)
    corners = [probe.p(x, y, 0) for x in (0, ncol * cell) for y in (0, 7 * cell)]
    ox = W / 2 - (min(p[0] for p in corners) + max(p[0] for p in corners)) / 2
    oy = 172 - min(p[1] for p in corners)

    def eng(**kw):
        return Iso(t, s=1 / ISO_K, yaw=yaw, tilt=tilt, ox=ox, oy=oy, **kw)

    def centre(c, r):
        return (c + .5) * cell, (r + .5) * cell

    def height_px(n):
        return 5 + 64 * min(1.15, n / p95) ** .65

    g = eng()

    rnd = random.Random(31)
    if t["mode"] == "dark":
        sky = "".join(f'<circle cx="{rnd.uniform(470, 820):.0f}" cy="{rnd.uniform(84, 200):.0f}" r="{rnd.choice([.6, .8, 1]):.1f}" '
                      f'fill="{t["ink"]}" class="tw{rnd.randrange(3)}"/>' for _ in range(30))
        sky += (f'<circle cx="772" cy="110" r="16" fill="none" stroke="{t["ink2"]}"/>'
                f'<path d="M766 96 A16 16 0 1 0 786 116 A12 12 0 1 1 766 96 Z" fill="{t["ink2"]}" fill-opacity=".35"/>')
    else:
        rays = "".join(f'<path d="M{772 + math.cos(a) * 20:.1f} {110 + math.sin(a) * 20:.1f} L{772 + math.cos(a) * 27:.1f} {110 + math.sin(a) * 27:.1f}"/>'
                       for a in (k * math.pi / 6 for k in range(12)))
        sky = (f'<g class="sun" stroke="{t["accent"]}" stroke-opacity=".7" fill="none">'
               f'<circle cx="772" cy="110" r="14"/>{rays}</g>')

    # Ground slab and the faint footprint of every day.
    e, sl = 5, 7
    X0, X1, Y0, Y1 = -e, ncol * cell + e, -e, 7 * cell + e
    ground = (f'<path d="{g.path([(X0, Y1, -sl), (X1, Y1, -sl), (X1, Y1, 0), (X0, Y1, 0)])}" fill="url(#hatch)" '
              f'stroke="{t["accent"]}" stroke-width=".8"/>'
              f'<path d="{g.path([(X1, Y0, -sl), (X1, Y1, -sl), (X1, Y1, 0), (X1, Y0, 0)])}" fill="{t["paper2"]}" '
              f'stroke="{t["accent"]}" stroke-width=".8"/>'
              f'<path d="{g.path([(X0, Y0, 0), (X1, Y0, 0), (X1, Y1, 0), (X0, Y1, 0)])}" fill="{t["paper2"]}" '
              f'stroke="{t["line"]}"/>')
    q = .34 * cell
    plots = "".join(g.path([(px - q, py - q, 0), (px + q, py - q, 0), (px + q, py + q, 0), (px - q, py + q, 0)])
                    for px, py in (centre(c, r) for c, w in enumerate(weeks) for _, r, _ in w))
    ground += f'<path d="{plots}" fill="none" stroke="{t["line"]}" stroke-width=".5" stroke-opacity=".8"/>'

    def building(c, r, n, d):
        m = eng(delay=.2 + c * .035 + r * .02)
        unit = m.zs * m.k
        hz = height_px(n) / unit
        px, py = centre(c, r)
        bw = .62 * cell
        x0 = px - bw / 2
        m.box(x0, py - bw / 2, 0, bw, bw, hz, front=t["paper"], sw=.6)
        rr = random.Random(stable(d))
        for row in range(int((height_px(n) - 7) // 7)):
            z1 = hz - (4 + row * 7) / unit
            for k in (.16, .56):
                if rr.random() < .4:
                    m.face_shape("x", py + bw / 2, [(x0 + bw * k, z1 - 2.8 / unit), (x0 + bw * (k + .26), z1 - 2.8 / unit),
                                                    (x0 + bw * (k + .26), z1), (x0 + bw * k, z1)], t["window"], sw=0)
        return m.render("gw"), m.bb

    items, tops = [], {}
    for r in range(7):
        for c, week in enumerate(weeks):
            day = next((x for x in week if x[1] == r), None)
            if not day or not day[2]:
                continue
            html, bb = building(c, r, day[2], day[0])
            tops[day[0]] = bb
            items.append(html)

    months, last = [], None
    for c, week in enumerate(weeks):
        mo = week[0][0][:7]
        if mo != last and int(week[0][0][8:10]) <= 7 and c < ncol - 3:
            mx, my = g.p(c * cell + 2, Y1, -sl)
            months.append(f'<text x="{mx:.0f}" y="{my + 16:.0f}" class="mo">{datetime.strptime(mo, "%Y-%m").strftime("%b").upper()}</text>')
        last = mo

    today = (ncol - 1, weeks[-1][-1][1])
    tx, ty = g.p(*centre(*today), 0)
    fx, fy = g.p(X1, Y1, -sl)
    flag = (f'<path d="M{tx - 6:.1f} {ty:.1f} h12 M{tx:.1f} {ty - 6:.1f} v12" stroke="{t["accent2"]}" stroke-width="1.2" class="today"/>')
    flag += (f'<text x="{fx:.1f}" y="{fy + 16:.1f}" class="mo" text-anchor="end" style="fill:{t["accent2"]}">TODAY</text>')
    if busiest[1] in tops:
        bb = tops[busiest[1]]
        bx, by = (bb[0] + bb[2]) / 2, bb[1] - 6
        when = datetime.strptime(busiest[1], "%Y-%m-%d").strftime("%-d %b").upper()
        right = bx < W / 2
        lx = bx + 10 if right else bx - 10
        ly = max(86, min(by - 16, 120), by - 60)
        flag += (f'<g class="fade" style="animation-delay:3.4s"><path d="M{bx:.1f} {by:.1f} V{ly:.1f} H{lx:.1f}" fill="none" '
                 f'stroke="{t["ink2"]}" stroke-dasharray="2 2"/>'
                 f'<text x="{lx + (4 if right else -4):.1f}" y="{ly + 3.5:.1f}" class="flag" text-anchor="{"start" if right else "end"}">'
                 f'BUSIEST DAY · {busiest[0]} CONTRIBUTION{"S" if busiest[0] != 1 else ""} · {when}</text></g>')

    # Legend in the empty corner below the strip's high end.
    legend = [f'<text x="40" y="{H - 108}" class="mo">CONTRIBUTIONS A DAY</text>']
    steps = sorted({1, max(1, p95 // 2), p95})
    for j, n in enumerate(steps):
        m = Iso(t, s=1 / ISO_K, yaw=yaw, tilt=tilt)
        m.box(0, 0, 0, 9, 9, height_px(n) * .7 / (m.zs * m.k), front=t["paper"], sw=.6)
        lab = f"{n}+" if n == p95 else str(n)
        legend.append(m.place(52 + j * 36, H - 40, "none") +
                      f'<text x="{52 + j * 36}" y="{H - 24}" class="mo" text-anchor="middle">{lab}</text>')

    style = f"""
text{{font-family:{MONO};fill:{t['ink']}}}
.tt{{font-size:14px;font-weight:700;letter-spacing:2px}}
.st{{font-family:{SANS};font-size:12.5px;fill:{t['ink2']}}}
.mo{{font-size:10px;letter-spacing:1.5px;fill:{t['ink2']}}}
.flag{{font-size:10px;letter-spacing:1px;fill:{t['ink']};paint-order:stroke;stroke:{t['paper']};stroke-width:3px;stroke-linejoin:round}}
.gw{{transform-box:fill-box;transform-origin:50% 100%;animation:rise .8s cubic-bezier(.2,.8,.2,1) backwards}}
.today{{animation:blink 2.4s ease-in-out infinite}}
.tw0{{animation:tw 3s ease-in-out infinite}}.tw1{{animation:tw 4.4s ease-in-out 1s infinite}}.tw2{{opacity:.5}}
.sun{{transform-box:fill-box;transform-origin:center;animation:spin 60s linear infinite}}
@keyframes blink{{0%,100%{{opacity:.3}}50%{{opacity:1}}}}
@keyframes tw{{50%{{opacity:.15}}}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
{BP_STYLE.format()}"""
    body = f"""{sheet(W, H, t)}
<text x="24" y="34" class="tt">COMMIT CITY</text>
<text x="{W - 24}" y="34" class="mo" text-anchor="end">SHEET 05 · SITE PLAN · LAST 12 MONTHS</text>
<path d="M24 44 H{W - 24}" stroke="{t['line']}" stroke-opacity=".6"/>
<text x="24" y="64" class="st">{total:,} contributions. One building per day, taller on busier days.</text>
{sky}
{ground}
{''.join(items)}
{''.join(months)}
{''.join(legend)}
{flag}"""
    label = (f"Commit city: {total:,} contributions in the last year as a 3D city block, one building per day, taller on "
             f"busier days. "
             + (f"Busiest day: {busiest[0]} contributions on {busiest[1]}." if busiest[1] else ""))
    return svg(W, H, label, style, body, grid_defs(t))


# ---------------------------------------------------------------- perspective plates
# A pinhole camera and a few mesh builders. World units are metres, z is up. Each structure is a
# list of solids; faces are back-face culled, clipped at the near plane, shaded by one light and
# drawn far to near. Decorations (arches, clock faces, slits) ride on a parent face and are drawn
# right after it, so they never sort behind their wall.

def _sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a):
    n = math.sqrt(_dot(a, a)) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


def _centroid(pts):
    n = len(pts)
    return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n, sum(p[2] for p in pts) / n)


def _newell(pts):
    nx = ny = nz = 0.0
    for i, a in enumerate(pts):
        b = pts[(i + 1) % len(pts)]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return _norm((nx, ny, nz))


class Face:
    __slots__ = ("pts", "mat", "n", "decor", "edge", "cull", "closed")

    def __init__(self, pts, mat="stone", out=None, edge=.7, cull=True, closed=True, n=None):
        self.pts, self.mat, self.edge, self.cull, self.closed = pts, mat, edge, cull, closed
        self.decor = []
        if n is not None:
            self.n = n
        elif closed and len(pts) > 2:
            self.n = _newell(pts)
            if out is not None and _dot(self.n, _sub(_centroid(pts), out)) < 0:
                self.n = _mul(self.n, -1)
        else:
            self.n = None

    def basis(self):
        """A local frame on this face: origin = first vertex, u along the first edge, v = n x u."""
        u = _norm(_sub(self.pts[1], self.pts[0]))
        return self.pts[0], u, _cross(self.n, u)

    def on(self, uv, mat="dark", edge=.4, lift=.02, origin=None, u=None, v=None, closed=True):
        """Add a decoration given as (u, v) points in metres in this face's frame."""
        o0, u0, v0 = self.basis()
        o, u, v = origin or o0, u or u0, v or v0
        o = _add(o, _mul(self.n, lift))
        pts = [_add(o, _add(_mul(u, a), _mul(v, b))) for a, b in uv]
        d = Face(pts, mat, edge=edge, cull=False, closed=closed, n=self.n)
        self.decor.append(d)
        return d


class Solid:
    def __init__(self, faces, key=None):
        self.faces, self.key = faces, key


# -- mesh builders -------------------------------------------------------------------------------

def prism(poly, z0, z1, mat="stone", top=True, bottom=True, top_mat=None, edge=.7):
    """Vertical prism over a 2D polygon. Returns (solid, side faces in polygon order)."""
    c = (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly), (z0 + z1) / 2)
    sides = []
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        sides.append(Face([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], mat, out=c, edge=edge))
    faces = list(sides)
    if top:
        faces.append(Face([(p[0], p[1], z1) for p in poly], top_mat or mat, out=c, edge=edge))
    if bottom:
        faces.append(Face([(p[0], p[1], z0) for p in poly][::-1], mat, out=c, edge=edge))
    return Solid(faces), sides


def square(cx, cy, h):
    return [(cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h)]


def ngon(cx, cy, r, n, rot=0.0, ry=None):
    ry = r if ry is None else ry
    return [(cx + r * math.cos(rot + 2 * math.pi * k / n), cy + ry * math.sin(rot + 2 * math.pi * k / n)) for k in range(n)]


def frustum(poly0, z0, poly1, z1, mat="roof", edge=.7, bottom=False):
    """Loft between two polygons with the same vertex count (poly1 may collapse to a point)."""
    allp = [(p[0], p[1], z0) for p in poly0] + [(p[0], p[1], z1) for p in poly1]
    c = _centroid(allp)
    faces = []
    for i in range(len(poly0)):
        j = (i + 1) % len(poly0)
        a, b = poly0[i], poly0[j]
        p, q = poly1[i % len(poly1)], poly1[j % len(poly1)]
        pts = [(a[0], a[1], z0), (b[0], b[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)]
        if p == q:
            pts = pts[:3]
        faces.append(Face(pts, mat, out=c, edge=edge))
    if bottom:
        faces.append(Face([(p[0], p[1], z0) for p in poly0][::-1], mat, out=c, edge=edge))
    return Solid(faces), faces


def revolve(cx, cy, z0, profile, n=24, mat="dome", edge=0.0, ry_scale=1.0):
    """Surface of revolution from (radius, height) pairs; quads are shaded one by one."""
    faces = []
    c = (cx, cy, z0 + profile[len(profile) // 2][1])
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        for (r0, h0), (r1, h1) in zip(profile, profile[1:]):
            pts = [(cx + r0 * math.cos(a0), cy + r0 * ry_scale * math.sin(a0), z0 + h0),
                   (cx + r0 * math.cos(a1), cy + r0 * ry_scale * math.sin(a1), z0 + h0),
                   (cx + r1 * math.cos(a1), cy + r1 * ry_scale * math.sin(a1), z0 + h1),
                   (cx + r1 * math.cos(a0), cy + r1 * ry_scale * math.sin(a0), z0 + h1)]
            if r1 == 0:
                pts = pts[:3]
            if r0 == 0:
                pts = [pts[0], pts[2], pts[3]]
            faces.append(Face(pts, mat, out=c, edge=edge))
    return Solid(faces)


def arch(u0, u1, v0, v1, pointed=True, n=8):
    """2D arch outline in (u, v): straight jambs from v0, rounded or pointed head reaching v1."""
    r = (u1 - u0) / 2
    rise = r * (1.35 if pointed else 1.0)
    spring = v1 - rise
    pts = [(u0, v0), (u0, spring)]
    for k in range(1, n):
        a = math.pi - math.pi * k / n
        pts.append((u0 + r + r * math.cos(a), spring + rise * math.sin(a) ** (.7 if pointed else 1)))
    return pts + [(u1, spring), (u1, v0)]


def rect(u0, u1, v0, v1):
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


# -- camera and renderer -------------------------------------------------------------------------

class Camera:
    def __init__(self, eye, target, f, cx, cy, near=.5):
        self.eye, self.f, self.cx, self.cy, self.near = eye, f, cx, cy, near
        self.F = _norm(_sub(target, eye))
        self.R = _norm(_cross(self.F, (0, 0, 1)))
        self.U = _cross(self.R, self.F)

    def view(self, p):
        d = _sub(p, self.eye)
        return (_dot(d, self.R), _dot(d, self.U), _dot(d, self.F))

    def proj(self, v):
        return (self.cx + self.f * v[0] / v[2], self.cy - self.f * v[1] / v[2])

    def point(self, p):
        return self.proj(self.view(p))

    def clip(self, vs, closed=True):
        """Sutherland-Hodgman against z = near."""
        out, nr = [], self.near
        m = len(vs) if closed else len(vs) - 1
        if not closed and vs and vs[0][2] >= nr:
            out.append(vs[0])
        for i in range(m):
            a, b = vs[i], vs[(i + 1) % len(vs)]
            ia, ib = a[2] >= nr, b[2] >= nr
            if ia and ib:
                out.append(b)
            elif ia != ib:
                t = (nr - a[2]) / (b[2] - a[2])
                out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, nr))
                if ib:
                    out.append(b)
        return out


class Painter:
    """Turns solids into SVG paths for one camera and one theme."""

    def __init__(self, cam, t, light=(-.55, -.65, .52)):
        self.cam, self.t, self.L = cam, t, _norm(light)
        p, a = t["paper"], t["accent"]
        self.mats = {
            "stone": (.05, .30), "roof": (.16, .34), "dome": (.03, .32), "metal": (.18, .30),
            "ground": (.04, .04), "dark": (.52, .0), "deep": (.68, .0), "paper": (0, 0), "water": (.10, .02),
            "far": (.07, .05), "snow": (.0, .05), "mount": (.2, .14),
        }
        self.mats_dark = {
            "stone": (.13, .3), "roof": (.09, .28), "dome": (.15, .32), "metal": (.1, .28),
            "ground": (.05, .03), "dark": (.04, .0), "deep": (.02, .0), "water": (.1, .02),
            "far": (.07, .05), "mount": (.13, .14),
        }
        self.p, self.a = p, a
        self.styles = {}

    def cls(self, fill, stroke, sw, op=1.0):
        key = (fill, stroke, sw, round(op, 2))
        if key not in self.styles:
            self.styles[key] = f"p{len(self.styles)}"
        return self.styles[key]

    def css(self, prefix=""):
        out = []
        for (fill, stroke, sw, op), name in self.styles.items():
            rule = f"fill:{fill};stroke:{stroke};stroke-width:{sw}"
            if op < 1:
                rule += f";stroke-opacity:{op}"
            out.append(f".{name}{{{rule}}}")
        return "path{stroke-linejoin:round;stroke-linecap:round}" + "".join(out)

    def shade(self, f):
        if f.mat == "paper":
            return self.p
        if f.mat == "hi":
            return self.t["accent2"]
        if f.mat == "window":
            return self.t["window"]
        if f.mat == "snow":
            lam = max(0.0, _dot(f.n, self.L)) if f.n else .5
            if self.t["mode"] == "dark":
                return mix(self.p, self.t["ink"], round((.55 + .3 * lam) * 20) / 20)
            return mix(self.p, self.a, round((.02 + .1 * (1 - lam)) * 40) / 40)
        lam = max(0.0, _dot(f.n, self.L)) if f.n else .5
        if self.t["mode"] == "dark":
            # On dark paper the lit faces are the bright ones and openings sink into shadow.
            base, span = self.mats_dark.get(f.mat, (.1, .3))
            return mix(self.p, self.a, round(min(.9, base + lam * span) * 40) / 40)
        base, span = self.mats.get(f.mat, (.1, .3))
        return mix(self.p, self.a, round(min(.9, base + (1 - lam) * span) * 40) / 40)

    def _path(self, vs, closed):
        pts = [self.cam.proj(v) for v in vs]
        return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + (" Z" if closed else "")

    def face_cd(self, f, stroke=None, op=1.0):
        """(class, path data) for a face, or None when it is clipped away."""
        vs = self.cam.clip([self.cam.view(p) for p in f.pts], f.closed)
        if len(vs) < (3 if f.closed else 2):
            return None
        d = self._path(vs, f.closed)
        sc = stroke or (self.t["accent2"] if f.mat == "hi" else self.a)
        if not f.closed:
            return self.cls("none", sc, f.edge, op), d
        fill = self.shade(f)
        if f.edge:
            return self.cls(fill, sc, f.edge, op), d
        return self.cls(fill, fill, .5), d

    def face_svg(self, f, stroke=None, op=1.0):
        cd = self.face_cd(f, stroke, op)
        return f'<path class="{cd[0]}" d="{cd[1]}"/>' if cd else ""

    @staticmethod
    def merge(cds):
        """Join consecutive paths that share a class into one element."""
        out, cur, buf = [], None, []
        for cd in cds:
            if cd is None:
                continue
            if cd[0] != cur and buf:
                out.append(f'<path class="{cur}" d="{"".join(buf)}"/>')
                buf = []
            cur = cd[0]
            buf.append(cd[1])
        if buf:
            out.append(f'<path class="{cur}" d="{"".join(buf)}"/>')
        return "".join(out)

    def visible(self, f):
        if not f.cull or f.n is None:
            return True
        return _dot(f.n, _sub(self.cam.eye, _centroid(f.pts))) > 1e-6

    def depth(self, pts):
        return sum(self.cam.view(p)[2] for p in pts) / len(pts)

    def render(self, solids, order="depth"):
        """Draw solids far to near (or in the given order); faces inside a solid far to near."""
        items = []
        for i, s in enumerate(solids):
            faces = [f for f in s.faces if self.visible(f)]
            if not faces:
                continue
            key = s.key if s.key is not None else self.depth([p for f in s.faces for p in f.pts])
            items.append((key if order == "depth" else i, i, faces))
        if order == "depth":
            items.sort(key=lambda it: (-it[0], it[1]))
        out = []
        for _, _, faces in items:
            faces.sort(key=lambda f: -self.depth(f.pts))
            for f in faces:
                out.append(self.face_cd(f))
                for d in f.decor:
                    out.append(self.face_cd(d))
                    for dd in d.decor:
                        out.append(self.face_cd(dd))
        return self.merge(out)

    def vp_lines(self, direction, starts, length=400, op=.5):
        """Faint construction lines from points toward the vanishing point of a direction."""
        vd = (_dot(direction, self.cam.R), _dot(direction, self.cam.U), _dot(direction, self.cam.F))
        if vd[2] <= 1e-6:
            return ""
        vp = (self.cam.cx + self.cam.f * vd[0] / vd[2], self.cam.cy - self.cam.f * vd[1] / vd[2])
        d = "".join(f"M{x:.1f} {y:.1f} L{vp[0]:.1f} {vp[1]:.1f}" for x, y in (self.cam.point(p) for p in starts))
        return (f'<path d="{d}" fill="none" stroke="{self.t["line"]}" stroke-width=".6" stroke-dasharray="3 4" '
                f'stroke-opacity="{op}"/>'), vp


def plate_sheet(width, height, t, caption, clip_id):
    """Sheet background, clip path and caption for a plate."""
    defs = grid_defs(t) + f'<clipPath id="{clip_id}"><rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="10"/></clipPath>'
    back = (f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="10" fill="{t["paper"]}"/>'
            f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="10" fill="url(#gM)"/>')
    m, L = 8, 10
    marks = "".join(f'<path d="M{cx} {cy + sy * L} V{cy} H{cx + sx * L}" fill="none" stroke="{t["accent"]}" '
                    f'stroke-opacity=".7" stroke-width="1.2"/>'
                    for cx, cy, sx, sy in [(m, m, 1, 1), (width - m, m, -1, 1), (m, height - m, 1, -1), (width - m, height - m, -1, -1)])
    front = (f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="10" fill="none" stroke="{t["line"]}"/>' + marks +
             f'<text x="24" y="28" class="cap">{escape(caption)}</text>')
    return defs, back, front


PLATE_STYLE = """
text{{font-family:{mono}}}
.cap{{font-size:10px;letter-spacing:2px;fill:{ink2};paint-order:stroke;stroke:{paper};stroke-width:4px;stroke-linejoin:round}}
.draw{{animation:fade 1.4s ease-out backwards}}
.guide{{animation:fade 1s ease-out .2s backwards}}
@keyframes fade{{from{{opacity:0}}}}"""


def in_frame(pt, pts, w, h, pad=20):
    vs = [pt.cam.view(p) for p in pts]
    if any(v[2] < pt.cam.near for v in vs):
        return False
    xy = [pt.cam.proj(v) for v in vs]
    return (max(x for x, _ in xy) > -pad and min(x for x, _ in xy) < w + pad and
            max(y for _, y in xy) > -pad and min(y for _, y in xy) < h + pad)


# ---------------------------------------------------------------- structures (metres)

def clock_tower():
    """Gothic clock tower: panelled shaft, clock stage, belfry, steep roof with dormers, spire."""
    solids = []
    shaft, sides = prism(square(0, 0, 6), 0, 55, top=False, bottom=False)
    for f in sides:
        for u in (.9, 11.1):
            f.on(rect(u - .35, u + .35, 0, 55), "stone", edge=.45)
        for u in (4.0, 8.0):
            f.on([(u, 0), (u, 55)], "line", edge=.35, closed=False)
        for lvl in range(5):
            z = 4 + lvl * 9.6
            for c in (2.4, 6.0, 9.6):
                f.on(arch(c - .55, c + .55, z, z + 6.2), "dark", edge=.3)
            f.on([(.9, z + 7.6), (11.1, z + 7.6)], "line", edge=.35, closed=False)
        for c in [1.8 + k * .95 for k in range(9)]:
            f.on(arch(c - .3, c + .3, 50.5, 54), "dark", edge=.25)
    solids.append(shaft)
    for sx in (-1, 1):
        for sy in (-1, 1):
            b, _ = prism(square(sx * 6, sy * 6, .75), 0, 56)
            solids.append(b)

    stage, sides = prism(square(0, 0, 6.8), 55, 67)
    for f in sides:
        f.on(rect(1.6, 12, 1.0, 11.0), "roof", edge=.4)
        dial = f.on([(6.8 + 3.7 * math.cos(a), 6.1 + 3.7 * math.sin(a)) for a in (k * math.pi / 18 for k in range(36))], "paper", edge=.8, lift=.05)
        o, u, v = f.basis()
        for k in range(12):
            a = k * math.pi / 6
            dial.decor.append(Face([_add(_add(o, _mul(f.n, .08)), _add(_mul(u, 6.8 + r * math.cos(a)), _mul(v, 6.1 + r * math.sin(a))))
                                    for r in (3.0, 3.45)], "line", edge=.5, cull=False, closed=False))
        for (du, dv) in ((0, 2.5), (1.8, .6)):
            dial.decor.append(Face([_add(_add(o, _mul(f.n, .1)), _add(_mul(u, 6.8 + a), _mul(v, 6.1 + b))) for a, b in ((0, 0), (du, dv))],
                                   "hi", edge=1.1, cull=False, closed=False))
        f.on([(0, 11.4), (13.6, 11.4)], "line", edge=.4, closed=False)
    solids.append(stage)
    for sx in (-1, 1):
        for sy in (-1, 1):
            p, _ = prism(square(sx * 6.6, sy * 6.6, .7), 67, 69)
            solids.append(p)
            sp, _ = frustum(square(sx * 6.6, sy * 6.6, .7), 69, [(sx * 6.6, sy * 6.6)], 73.5)
            solids.append(sp)

    belfry, sides = prism(square(0, 0, 5.8), 67, 73, top=False)
    for f in sides:
        for k in range(5):
            c = 1.6 + k * 2.15
            f.on(arch(c - .7, c + .7, .6, 5.2), "deep", edge=.35)
    solids.append(belfry)
    cornice, _ = prism(square(0, 0, 6.3), 73, 74.2)
    solids.append(cornice)

    roof, faces = frustum(square(0, 0, 5.9), 74.2, square(0, 0, 2.6), 86)
    for f in faces:
        L = math.dist(f.pts[0], f.pts[3])
        w = math.dist(f.pts[0], f.pts[1])
        for row, (vv, count) in enumerate(((.12, 6), (.36, 5), (.6, 3))):
            v0 = vv * L
            inset = (w - w * (1 - vv * .55)) / 2 + .6
            span = w - 2 * inset
            for k in range(count):
                c = inset + span * (k + .5) / count
                f.on([(c - .45, v0), (c + .45, v0), (c + .45, v0 + .9), (c, v0 + 1.6), (c - .45, v0 + .9)], "stone", edge=.35, lift=.06)
                f.on(rect(c - .22, c + .22, v0 + .15, v0 + .75), "dark", edge=0, lift=.1)
    solids.append(roof)
    lantern, sides = prism(square(0, 0, 2.6), 86, 89.4, top=False, bottom=False)
    for f in sides:
        for c in (1.3, 2.6, 3.9):
            f.on(arch(c - .38, c + .38, .4, 2.9), "deep", edge=.3)
    solids.append(lantern)
    spire, _ = frustum(square(0, 0, 2.5), 89.4, [(0, 0)], 99.5)
    solids.append(spire)
    finial = Solid([Face([(0, 0, 99.5), (0, 0, 103)], "line", edge=1.1, cull=False, closed=False),
                    Face([(-.9, 0, 101.6), (.9, 0, 101.6)], "line", edge=.8, cull=False, closed=False)])
    solids.append(finial)
    return solids


def _chhatri(cx, cy, z, r, h):
    body, sides = prism(ngon(cx, cy, r, 8, math.pi / 8), z, z + h, top=False, bottom=False)
    for f in sides:
        w = math.dist(f.pts[0], f.pts[1])
        f.on(arch(w * .2, w * .8, h * .08, h * .85, pointed=True, n=5), "deep", edge=.25)
    cap, _ = prism(ngon(cx, cy, r * 1.18, 8, math.pi / 8), z + h, z + h + r * .22)
    dome = revolve(cx, cy, z + h + r * .22, [(r * .95, 0), (r * 1.02, r * .4), (r * .8, r * .95), (r * .38, r * 1.35), (0, r * 1.6)], 14, "dome")
    return [body, cap, dome]


def _minaret(cx, cy, z, H):
    """Bottom-up: shaft segments between the balconies, then the kiosk on top."""
    out, z_prev, r_prev = [], 0.0, 2.9
    for f in (.33, .66, .97):
        zf = f * H
        r_here = 2.9 - .5 * f
        out.append(revolve(cx, cy, z + z_prev, [(r_prev, 0), (r_here, zf - z_prev)], 14, "stone", edge=0))
        out.append(revolve(cx, cy, z + zf, [(2.5, 0), (3.6, .4), (3.6, 1.3), (2.5, 1.5)], 14, "stone"))
        z_prev, r_prev = zf + 1.5, r_here
    out.append(revolve(cx, cy, z + z_prev, [(r_prev, 0), (2.4, H + 1.5 - z_prev)], 14, "stone", edge=0))
    out += _chhatri(cx, cy, z + H + 1.5, 2.6, 3.4)
    return out


def mausoleum():
    """Domed mausoleum on a plinth with four minarets.

    Returns (plinth, main block, roof clusters, minaret clusters); clusters are (ground anchor, solids
    in bottom-up order)."""
    base, sides = prism(square(0, 0, 48), 0, 6.5, top_mat="ground")
    for f in sides:
        f.on([(0, 5.6), (96, 5.6)], "line", edge=.4, closed=False)
    z0, hw, c, H = 6.5, 28.5, 9.5, 30
    oct_ = [(-hw + c, -hw), (hw - c, -hw), (hw, -hw + c), (hw, hw - c), (hw - c, hw), (-hw + c, hw), (-hw, hw - c), (-hw, -hw + c)]
    main, sides = prism(oct_, z0, z0 + H)
    for i, f in enumerate(sides):
        w = math.dist(f.pts[0], f.pts[1])
        if i % 2 == 0:
            m = w / 2
            f.on(rect(m - 9.5, m + 9.5, 0, H - 1.2), "stone", edge=.45)
            f.on(arch(m - 6.5, m + 6.5, 0, H - 4.5), "dark", edge=.5)
            f.on(arch(m - 4.2, m + 4.2, 0, H * .52, n=6), "deep", edge=.3, lift=.06)
            for u in (2.2, w - 6.2):
                f.on(arch(u, u + 4, 1.2, 12), "dark", edge=.35)
                f.on(arch(u, u + 4, 15, 26), "dark", edge=.35)
        else:
            f.on(arch(w / 2 - 2.6, w / 2 + 2.6, 1.2, 12), "dark", edge=.35)
            f.on(arch(w / 2 - 2.6, w / 2 + 2.6, 15, 26), "dark", edge=.35)
        f.on([(0, H - .9), (w, H - .9)], "line", edge=.35, closed=False)
    zr = z0 + H
    roof = [((sx * 17, sy * 17, zr), _chhatri(sx * 17, sy * 17, zr, 3.8, 5.2)) for sx in (-1, 1) for sy in (-1, 1)]
    prof = [(13.6, 0), (15.6, 2.8), (17.2, 7.5), (17.4, 11.5), (16.6, 15.5), (14.4, 19.5), (11, 23), (7, 26), (3.6, 28.6), (1.3, 31), (0, 32.5)]
    top = zr + 10.8 + 32.5
    dome = [revolve(0, 0, zr, [(13.5, 0), (13.5, 9)], 28, "stone", edge=0),
            revolve(0, 0, zr + 9, [(13.5, 0), (14.4, .6), (14.4, 1.4), (13.6, 1.8)], 28, "stone"),
            revolve(0, 0, zr + 10.8, prof, 30, "dome"),
            revolve(0, 0, top - .3, [(.9, 0), (1.25, .7), (.9, 1.4), (.5, 1.7), (.85, 2.3), (.5, 2.9), (0, 3.2)], 10, "dome"),
            Solid([Face([(0, 0, top + 2.9), (0, 0, top + 6)], "line", edge=.9, cull=False, closed=False)])]
    roof.append(((0, 0, zr), dome))
    minarets = [((sx * 42, sy * 42, z0), _minaret(sx * 42, sy * 42, z0, 38)) for sx in (-1, 1) for sy in (-1, 1)]
    return [base], main, roof, minarets


def amphitheatre():
    """Elliptical amphitheatre with arcaded outer wall, stepped seating and a broken near side."""
    A, B, H, n = 94, 78, 48, 72
    ai, bi = 43.5, 27.5

    def ell(a, b, k):
        t = 2 * math.pi * k / n
        return a * math.cos(t), b * math.sin(t)

    def broken(k):
        deg = 360 * k / n
        return 228 < deg < 318

    def wall_h(k):
        return H * (.6 if broken(k) else 1.0)

    solids = [Solid([Face([(*ell(ai, bi, k), .1) for k in range(n)], "ground", edge=.6)])]
    # podium wall facing the arena
    pod = []
    for k in range(n):
        (x0, y0), (x1, y1) = ell(ai, bi, k), ell(ai, bi, k + 1)
        pod.append(Face([(x1, y1, 0), (x0, y0, 0), (x0, y0, 4), (x1, y1, 4)], "stone", out=(x0 * 2, y0 * 2, 2), edge=.4))
        pod[-1].n = _mul(pod[-1].n, -1)
    solids.append(Solid(pod))
    # seating: treads and risers stepping up from the podium to the outer wall
    tiers = 7
    seats = []
    for j in range(tiers):
        f0, f1 = j / tiers, (j + 1) / tiers
        for k in range(n):
            def pt(f, kk, z):
                (xa, ya), (xb, yb) = ell(ai, bi, kk), ell(A * .93, B * .93, kk)
                return (xa + (xb - xa) * f, ya + (yb - ya) * f, z)
            top_k = H - 4
            z0 = 4 + (top_k - 4) * f0
            z1 = 4 + (top_k - 4) * f1
            riser = Face([pt(f0, k + 1, z0), pt(f0, k, z0), pt(f0, k, z1), pt(f0, k + 1, z1)], "dark" if j % 3 == 0 else "roof", edge=0)
            riser.n = _norm((-pt(f0, k, 0)[0], -pt(f0, k, 0)[1], 0))
            tread = Face([pt(f0, k, z1), pt(f0, k + 1, z1), pt(f1, k + 1, z1), pt(f1, k, z1)], "stone", edge=0, n=(0, 0, 1))
            seats += [riser, tread]
    solids.append(Solid(seats))
    # outer wall: outer face panel per bay with arches, plus the rim
    wall, rim = [], []
    for k in range(n):
        (x0, y0), (x1, y1) = ell(A, B, k), ell(A, B, k + 1)
        h0, h1 = wall_h(k), wall_h(k + 1)
        hh = min(h0, h1)
        f = Face([(x0, y0, 0), (x1, y1, 0), (x1, y1, hh), (x0, y0, hh)], "stone", out=(0, 0, hh / 2), edge=.35)
        w = math.dist((x0, y0), (x1, y1))
        for lvl, (a0, a1) in enumerate(((1.0, 10.2), (11.8, 21.0), (22.6, 31.6))):
            if a1 < hh:
                f.on(arch(w * .18, w * .82, a0, a1, pointed=False, n=5), "deep", edge=.25)
        for zline in (10.8, 22.0, 32.2):
            if zline < hh:
                f.on([(0, zline), (w, zline)], "line", edge=.3, closed=False)
        if hh >= H * .99:
            f.on(rect(w * .38, w * .62, 38, 41.5), "dark", edge=0)
        wall.append(f)
        (i0, j0), (i1, j1) = ell(A * .93, B * .93, k), ell(A * .93, B * .93, k + 1)
        rim.append(Face([(x0, y0, hh), (x1, y1, hh), (i1, j1, hh), (i0, j0, hh)], "stone", edge=.3, n=(0, 0, 1)))
        if hh > H - 4:
            inner = Face([(i1, j1, H - 4), (i0, j0, H - 4), (i0, j0, hh), (i1, j1, hh)], "roof", edge=.3)
            inner.n = _norm((-(i0 + i1), -(j0 + j1), 0))
            rim.append(inner)
        if broken(k) or broken(k + 1):
            ring = Face([(i0, j0, hh), (i1, j1, hh), (i1, j1, H - 4), (i0, j0, H - 4)], "stone", out=(0, 0, H), edge=.35)
            wi = math.dist((i0, j0), (i1, j1))
            ring.on(arch(wi * .2, wi * .8, 1.2, 9.5, pointed=False, n=5), "deep", edge=.25)
            rim.append(ring)
    solids.append(Solid(wall + rim))
    return solids


def gable_house(x, y, w, d, h, r, rot=0.0):
    """Box with a pitched roof, ridge along its local x axis, rotated about its centre."""
    cr, sr = math.cos(rot), math.sin(rot)

    def P(u, v, z):
        return (x + u * cr - v * sr, y + u * sr + v * cr, z)
    c = P(0, 0, h / 2)
    walls = [Face([P(-w, -d, 0), P(w, -d, 0), P(w, -d, h), P(-w, -d, h)], "stone", out=c, edge=.35),
             Face([P(w, d, 0), P(-w, d, 0), P(-w, d, h), P(w, d, h)], "stone", out=c, edge=.35),
             Face([P(w, -d, 0), P(w, d, 0), P(w, d, h), P(w, 0, h + r), P(w, -d, h)], "stone", out=c, edge=.35),
             Face([P(-w, d, 0), P(-w, -d, 0), P(-w, -d, h), P(-w, 0, h + r), P(-w, d, h)], "stone", out=c, edge=.35)]
    cr_ = P(0, 0, h - r)
    roofs = [Face([P(-w * 1.05, -d * 1.12, h - .3), P(w * 1.05, -d * 1.12, h - .3), P(w * 1.05, 0, h + r), P(-w * 1.05, 0, h + r)], "roof", out=cr_, edge=.35),
             Face([P(w * 1.05, d * 1.12, h - .3), P(-w * 1.05, d * 1.12, h - .3), P(-w * 1.05, 0, h + r), P(w * 1.05, 0, h + r)], "roof", out=cr_, edge=.35)]
    return Solid(walls + roofs)


def pagoda_parts():
    """Five-storey pagoda, bottom first. Each storey is a dict of parts; rails carry outward normals."""
    storeys = []
    z = 0.0
    for i in range(5):
        b = 4.3 - i * .45
        hb = 3.8 if i == 0 else 3.0
        body, sides = prism(square(0, 0, b), z, z + hb, top=False, bottom=False)
        for f in sides:
            w = math.dist(f.pts[0], f.pts[1])
            for u in (0.35, w / 3, 2 * w / 3, w - .35):
                f.on(rect(u - .22, u + .22, 0, hb), "dark", edge=0)
            f.on(rect(w / 3 + .5, 2 * w / 3 - .5, .4, hb - .6), "paper", edge=.35)
            f.on([(0, hb - .35), (w, hb - .35)], "line", edge=.4, closed=False)
        deck, rails = None, []
        if i > 0:
            r = b + .9
            deck, _ = prism(square(0, 0, r), z - .25, z, mat="roof", edge=.4)
            for side in range(4):
                def R(x, y):
                    return [(x, y), (-y, x), (-x, -y), (y, -x)][side]
                nrm = (*R(0, -1), 0)
                faces = [Face([(*R(-r, -r), z + .9), (*R(r, -r), z + .9)], "line", edge=.7, closed=False, n=nrm)]
                for k in range(-4, 5):
                    faces.append(Face([(*R(r * k / 4, -r), z), (*R(r * k / 4, -r), z + .9)], "line", edge=.45, closed=False, n=nrm))
                rails.append(Solid(faces))
        ze = z + hb
        e = b + 2.7
        nb = 4.3 - (i + 1) * .45 if i < 4 else 1.0
        zt = ze + 1.5
        tops, soffits = [], []
        for side in range(4):
            def R(x, y):
                return [(x, y), (-y, x), (-x, -y), (y, -x)][side]
            eave = []
            for k in range(11):
                u = -e + 2 * e * k / 10
                x, y = R(u, -e)
                eave.append((x, y, ze - .3 + .9 * (abs(u) / e) ** 4))
            tops.append(Face(eave + [(*R(nb, -nb), zt), (*R(-nb, -nb), zt)], "roof", out=(0, 0, ze - 5), edge=.6))
            tops.append(Face(eave + [(x, y, zz - .45) for x, y, zz in eave][::-1], "stone", out=(0, 0, ze), edge=.5))
            fu = Face([(x, y, zz - .45) for x, y, zz in eave] + [(*R(b, -b), ze), (*R(-b, -b), ze)], "dark", edge=.4)
            fu.n = (0, 0, -1)
            soffits.append(fu)
        storeys.append({"deck": deck, "rails": rails, "soffit": Solid(soffits), "body": body, "roof": Solid(tops)})
        z = zt
    pole = [Face([(0, 0, z), (0, 0, z + 8.5)], "line", edge=1.4, cull=False, closed=False)]
    for k in range(9):
        zz = z + 1.6 + k * .6
        pole.append(Face([(x, y, zz) for x, y in ngon(0, 0, .75 - k * .03, 12)] + [(0.75 - k * .03, 0, zz)], "line", edge=.6, cull=False, closed=False))
    return storeys, Solid(pole)


# ---------------------------------------------------------------- lattice tower (drafted by Codex)
# A second, self-contained polygon renderer used only for the lattice tower plate.

_CX_TAU = 2 * math.pi

def _cx_sub(a,b): return tuple(x-y for x,y in zip(a,b))
def _cx_dot(a,b): return sum(x*y for x,y in zip(a,b))
def _cx_cross(a,b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def _cx_unit(a): return tuple(x/math.sqrt(_cx_dot(a,a)) for x in a)
def _cx_lerp(a,b,t): return tuple(x+(y-x)*t for x,y in zip(a,b))
def _cx_num(x): return f'{x:.1f}'.removesuffix('.0').replace('-0.', '-.') if abs(x)>=.05 else '0'


class CxScene:
    def __init__(self, eye, target, focal, center):
        self.eye, self.focal, self.center = eye, focal, center
        self.forward = _cx_unit(_cx_sub(target,eye))
        self.right = _cx_unit(_cx_cross(self.forward,(0,0,1)))
        self.up = _cx_cross(self.right,self.forward)
        self.groups = []
        self.faces = []

    def depth(self,p): return _cx_dot(_cx_sub(p,self.eye), self.forward)

    def group(self, anchor, layer=0):
        self.faces = []
        self.groups.append((layer, -self.depth(anchor), self.faces))

    def draw(self, pts, tone=None, width=.65, edge='accent', closed=True, double=False, bias=0):
        if closed:
            normal = _cx_cross(_cx_sub(pts[1],pts[0]),_cx_sub(pts[-1],pts[0]))
            if _cx_dot(normal,normal)<1e-12: return
            facing = _cx_dot(normal,_cx_sub(self.eye,pts[0]))
            if facing<=0 and not double: return
            if facing<0: normal = tuple(-i for i in normal)
            light = _cx_dot(_cx_unit(normal),(-.55,-.55,.63))
            if tone is None: tone = round(8+17*(1-light))
        depth = [self.depth(p) for p in pts]
        if max(depth)<1: return
        if min(depth)<1:
            clipped = []
            for i,(p,d) in enumerate(zip(pts,depth)):
                if i or closed:
                    prev = depth[i-1]
                    if (prev<1)!=(d<1):
                        clipped.append(_cx_lerp(pts[i-1],p,(1-prev)/(d-prev)))
                if d>=1: clipped.append(p)
            pts = clipped
        xy = []
        for p in pts:
            v = _cx_sub(p,self.eye)
            k = self.focal/_cx_dot(v,self.forward)
            xy.append((self.center[0]+k*_cx_dot(v,self.right),self.center[1]-k*_cx_dot(v,self.up)))
        if any(all(test(p) for p in xy) for test in (
                lambda p:p[0]<-2,lambda p:p[0]>842,lambda p:p[1]<-2,lambda p:p[1]>262)): return
        path = 'M'+' '.join(_cx_num(x)+','+_cx_num(y) for x,y in xy)+('Z' if closed else '')
        self.faces.append((-sum(depth)/len(depth)+bias,(tone if closed else 'none',edge,width),path))

    def line(self,pts,width=.65,edge='accent',bias=0):
        self.draw(pts,width=width,edge=edge,closed=False,bias=bias)

    def shell(self,rings,tone=None,width=.65,edge='accent',cap=True):
        for lower,upper in zip(rings,rings[1:]):
            for i in range(len(lower)):
                j=(i+1)%len(lower)
                self.draw([lower[i],lower[j],upper[j],upper[i]],tone,width,edge)
        if cap:
            self.draw(rings[-1],tone,width,edge)
            self.draw(rings[0][::-1],tone,width,edge)


def _cx_square(x,y,z,r):
    return [(x-r,y-r,z),(x+r,y-r,z),(x+r,y+r,z),(x-r,y+r,z)]


def _cx_revolve(s,x,y,profile,n=16,tone=None,width=.55,layer=0):
    s.group((x,y,(profile[0][0]+profile[-1][0])/2),layer)
    rings=[[(x+r*math.cos(_CX_TAU*i/n),y+r*math.sin(_CX_TAU*i/n),z) for i in range(n)] for z,r in profile]
    s.shell(rings,tone,width)


def _cx_facade(s,a,b,layer=0):
    mid=_cx_lerp(a,b,.5)
    direction=_cx_unit(_cx_sub(b,a))
    normal=(direction[1],-direction[0],0)
    if _cx_dot(normal,_cx_sub(s.eye,mid))<=0: return None
    s.group(mid,layer)
    def point(u,z): return (mid[0]+u*direction[0],mid[1]+u*direction[1],z)
    def panel(coords,tone,width=.55):
        s.draw([point(u,z) for u,z in coords],tone,width,double=True)
    return point,panel


def _cx_girder(s,a,b,c,d,t,width=.5):
    s.draw([a,b,c,d],t,width,double=True)


def cx_lattice_tower():
    s=CxScene((37,-143,4),(0,0,83),213,(443,159))
    profile=[(0,62,9),(17,52,8.5),(35,42,7.7),(57,32,7),(80,24,6),
             (106,17,5.3),(120,14,5),(150,11,4.5),(185,8.2,3.9),
             (220,6.6,3.5),(254,5.4,2.7),(279,4.6,2.2)]
    for sx in (-1,1):
        for sy in (-1,1):
            for (z,r,w),(zz,rr,ww) in zip(profile,profile[1:]):
                rows=[_cx_square(sx*R,sy*R,Z,W) for Z,R,W in [(z,r,w),(zz,rr,ww)]]
                for i in range(4):
                    a,b=rows[0][i],rows[0][(i+1)%4]
                    c,d=rows[1][(i+1)%4],rows[1][i]
                    s.group(_cx_lerp(a,c,.5))
                    def pt(u,v): return _cx_lerp(_cx_lerp(a,b,u),_cx_lerp(d,c,u),v)
                    def strip(u,v,U,V,delta,t):
                        _cx_girder(s,pt(u-delta,v),pt(u+delta,v),pt(U+delta,V),pt(U-delta,V),t)
                    for v in (0,.5):
                        strip(.06,v,.94,v+.5,.025,39)
                        strip(.94,v,.06,v+.5,.025,39)
                        _cx_girder(s,pt(0,v),pt(1,v),pt(1,v+.026),pt(0,v+.026),28)
                    for u in (.046,.954): strip(u,0,u,1,.046,25 if i%2 else 47)
    # The four upright ribs enclose a continuous latticed mast above deck two.
    for a,b in zip(profile[6:],profile[7:]):
        z,r,w=a
        zz,rr,ww=b
        lower=_cx_square(0,0,z,r+w*.85)
        upper=_cx_square(0,0,zz,rr+ww*.85)
        for j in range(4):
            k=(j+1)%4
            s.group(_cx_lerp(lower[j],upper[k],.5))
            for v in (0,.5):
                l=_cx_lerp(lower[j],upper[j],v)
                m=_cx_lerp(lower[k],upper[k],v)
                L=_cx_lerp(lower[j],upper[j],v+.5)
                M=_cx_lerp(lower[k],upper[k],v+.5)
                for ends in ([l,M],[m,L],[l,m]): s.line(ends,.55)
    for z,r,h in [(55,44,5.4),(115,24,4.8),(278,9,5)]:
        # Sort the sides individually where the legs pass through the deck.
        # Deep edge girders frame an open well beneath the deck.
        outer=_cx_square(0,0,z,r)
        inner=_cx_square(0,0,z,r*.82)
        for i in range(4):
            j=(i+1)%4
            s.group(_cx_lerp(outer[i],outer[j],.5))
            _cx_girder(s,outer[i],outer[j],inner[j],inner[i],32)
        for i,a in enumerate(_cx_square(0,0,z,r)):
            b=_cx_square(0,0,z,r)[(i+1)%4]
            f=_cx_facade(s,a,b,1)
            if f:
                p,poly=f
                poly([(-r,z),(r,z),(r,z+h),(-r,z+h)],41)
                # Riveted fascia, edge moulding, and panelled observation deck.
                poly([(-r,z),(r,z),(r,z+.65),(-r,z+.65)],56)
                for j in range(19):
                    u=(r-1)*(j/9-1)
                    s.line([p(u,z+.7),p(u,z+h-.4)],.55,bias=4)
                s.line([p(-r,z+h+1.6),p(r,z+h+1.6)])
                for j in range(17):
                    u=r*(j/8-1)
                    s.line([p(u,z+h),p(u,z+h+1.6)],.5)
    # Perforated arch spandrels span the four pairs of splayed legs.
    for side in range(4):
        def archpt(u,z):
            v=-(62-z*.52)
            return [(u,v,z),(-v,u,z),(-u,-v,z),(v,-u,z)][side]
        def crown(u): return 8+39*math.sqrt(max(0,1-(u/49)**2))
        nx, ny = [(0, -1), (1, 0), (0, 1), (-1, 0)][side]
        ex, ey = s.eye[0], s.eye[1]
        edge_on = abs(nx * ex + ny * ey) / math.hypot(ex, ey) < .3
        for i in range(26):
            a=-49+98*i/26
            b=a+98/26
            lo,hi=crown(a),crown(b)
            s.group(archpt((a+b)/2,(lo+55)/2))
            _cx_girder(s,archpt(a,lo),archpt(b,hi),archpt(b,hi+2),archpt(a,lo+2),33)
            for u,z,v,h in ([] if edge_on else [(a,lo+2,b,54.8),(b,hi+2,a,54.8)]):
                s.line([archpt(u,z),archpt(v,h)],.7)
    _cx_revolve(s,0,0,[(283,6),(291,4),(294,1),(309,.3)],8)
    return s


def cx_paths(scene, t, prefix="e"):
    """Render a CxScene to (css, paths) with the theme's colours."""
    def color(key):
        if isinstance(key, str):
            return t.get(key, key)
        return mix(t["paper"], t["accent"], key / 100)
    faces = [item for _, _, group in sorted(scene.groups, key=lambda g: g[:2])
             for item in sorted(group, key=lambda f: f[0])]
    classes, paths = {}, []
    for style, items in groupby(faces, key=lambda f: f[1]):
        cls = classes.setdefault(style, prefix + str(len(classes)))
        paths.append(f'<path class="{cls}" d="' + "".join(item[2] for item in items) + '"/>')
    css = "".join(f".{name}{{fill:{color(fill)};stroke:{color(edge)};stroke-width:{width}}}"
                  for (fill, edge, width), name in classes.items())
    return css, "".join(paths)


# ---------------------------------------------------------------- plates

def _plate(t, w, h, caption, label, cid, art, guides="", pt=None):
    defs, back, front = plate_sheet(w, h, t, caption, cid)
    style = PLATE_STYLE.format(mono=MONO, ink2=t["ink2"], paper=t["paper"]) + (pt.css() if pt else "")
    body = (back + f'<g clip-path="url(#{cid})"><g class="guide">{guides}</g><g class="draw">{art}</g></g>' + front)
    return svg(w, h, label, style, body, defs)


def plate_dome(t, w=840, h=260):
    cam = Camera(eye=(-155, -170, 118), target=(6, 10, 24), f=550, cx=w * .5, cy=h * .58)
    pt = Painter(cam, t)
    G = lambda pts, mat: Solid([Face([(x, y, z) for x, y, z in pts], mat, edge=0, n=(0, 0, 1))])
    ground = [G([(-900, -400, -.2), (900, -400, -.2), (900, 72, -.2), (-900, 72, -.2)], "ground"),
              G([(-900, 72, -.3), (900, 72, -.3), (900, 190, -.3), (-900, 190, -.3)], "water"),
              G([(-900, 190, -.2), (900, 190, -.2), (900, 900, -.2), (-900, 900, -.2)], "ground"),
              G([(-260, 120, -.25), (-60, 104, -.25), (120, 130, -.25), (-40, 150, -.25), (-300, 160, -.25)], "far"),
              G([(180, 160, -.25), (420, 140, -.25), (600, 175, -.25), (300, 182, -.25)], "far")]
    bank = "".join(pt.face_svg(Face([(-900, 72, 0), (900, 72, 0)], "line", edge=.6, closed=False)) for _ in [0])
    plinth, main, roof, minarets = mausoleum()
    centre = pt.depth([(0, 0, 6.5)])
    back = [m for m in minarets if pt.depth([m[0]]) > centre]
    front = [m for m in minarets if pt.depth([m[0]]) <= centre]

    def clusters(cs):
        return "".join(pt.render(sols, order="list") for _, sols in sorted(cs, key=lambda c: -pt.depth([c[0]])))
    art = (pt.render(ground, order="list") + bank + pt.render(plinth) + clusters(back) + pt.render([main])
           + clusters(roof) + clusters(front))
    return _plate(t, w, h, "AERIAL OBLIQUE · TWO-POINT PERSPECTIVE",
                  "A white domed mausoleum with four minarets on a raised plinth, seen from the air beside a river.", "cpt", art, pt=pt)


def plate_arena(t, w=840, h=260):
    cam = Camera(eye=(30, -265, 225), target=(0, 22, 4), f=500, cx=w * .5, cy=h * .5)
    pt = Painter(cam, t)
    rnd = random.Random(7)
    houses_far, houses_near = [], []
    G = lambda pts, mat: Solid([Face([(x, y, z) for x, y, z in pts], mat, edge=0, n=(0, 0, 1))])
    ground = [G([(-1200, -600, -.2), (1200, -600, -.2), (1200, 1400, -.2), (-1200, 1400, -.2)], "ground"),
              G([(-1200, -122, -.15), (1200, -122, -.15), (1200, -108, -.15), (-1200, -108, -.15)], "far"),
              G([(-160, -1200, -.15), (-146, -1200, -.15), (-146, 1400, -.15), (-160, 1400, -.15)], "far")]
    plaza = [(x, y, -.1) for x, y in ngon(0, 0, 122, 48, ry=104)]
    ground.append(G(plaza, "far"))
    anchor = cam.view((0, 0, 0))[2]
    for gx in range(-14, 15):
        for gy in range(-9, 22):
            x, y = gx * 27 + rnd.uniform(-3, 3), gy * 25 + rnd.uniform(-3, 3)
            if (x / 135) ** 2 + (y / 117) ** 2 < 1 or abs(y + 115) < 14 or abs(x + 153) < 14:
                rnd.random(); rnd.random(); continue
            hw, hd, hh = rnd.uniform(7, 11), rnd.uniform(5, 8), rnd.uniform(9, 18)
            sol = gable_house(x, y, hw, hd, hh, hd * .7, rot=rnd.choice([0, 0, math.pi / 2]))
            if not in_frame(pt, [(x, y, 0), (x, y, hh)], w, h, 30):
                continue
            (houses_far if cam.view((x, y, 0))[2] > anchor else houses_near).append(sol)
    art = (pt.render(ground, order="list") + pt.render(houses_far) +
           pt.render(amphitheatre(), order="list") + pt.render(houses_near))
    return _plate(t, w, h, "AERIAL · THREE-POINT PERSPECTIVE",
                  "An elliptical stone amphitheatre with arcaded walls and tiered seating, seen from the air among city blocks.", "cpa", art, pt=pt)


def plate_lattice(t, w=840, h=260):
    css, art = cx_paths(cx_lattice_tower(), t)
    defs, back, front = plate_sheet(w, h, t, "WORM'S-EYE · LATTICE STUDY", "cpe")
    style = PLATE_STYLE.format(mono=MONO, ink2=t["ink2"], paper=t["paper"]) + "path{stroke-linejoin:round;stroke-linecap:round}" + css
    body = back + f'<g clip-path="url(#cpe)"><g class="draw">{art}</g></g>' + front
    return svg(w, h, "A wrought-iron lattice tower seen from beside one of its feet, looking up.", style, body, defs)


def plate_pagoda(t, w=840, h=260):
    cam = Camera(eye=(-21, -27, 15.5), target=(118, 963, 68), f=520, cx=w * .5, cy=h * .5, near=1)
    pt = Painter(cam, t)
    rnd = random.Random(11)
    # far volcano: a revolved concave cone, snow above a ragged line
    mx, my, mz = -4300, 19000, -120
    prof = [(9800, 0), (7000, 600), (4700, 1300), (3000, 2050), (1750, 2800), (900, 3400), (340, 3720), (0, 3735)]
    n = 40
    vol = []
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        snow = 2350 + rnd.uniform(-260, 260)
        for (r0, h0), (r1, h1) in zip(prof, prof[1:]):
            pts = [(mx + r0 * math.cos(a0), my + r0 * math.sin(a0), mz + h0), (mx + r0 * math.cos(a1), my + r0 * math.sin(a1), mz + h0),
                   (mx + r1 * math.cos(a1), my + r1 * math.sin(a1), mz + h1), (mx + r1 * math.cos(a0), my + r1 * math.sin(a0), mz + h1)]
            if r1 == 0:
                pts = pts[:3]
            vol.append(Face(pts, "snow" if h0 >= snow else "mount", out=(mx, my, mz + 1500), edge=0))
    G = lambda pts, mat: Solid([Face([(x, y, z) for x, y, z in pts], mat, edge=0, n=(0, 0, 1))])
    ground = [G([(-30000, 300, -120), (30000, 300, -120), (30000, 40000, -120), (-30000, 40000, -120)], "ground")]
    town = []
    for _ in range(260):
        x, y = rnd.uniform(-5200, 2600), rnd.uniform(500, 6500)
        s = rnd.uniform(7, 16)
        if not in_frame(pt, [(x, y, -120)], w, h, 0):
            continue
        sol, _ = prism(square(x, y, s), -120, -120 + rnd.uniform(5, 14), mat="far", edge=0)
        town.append(sol)
    storeys, pole = pagoda_parts()
    parts = []
    for st in storeys:
        near = [r for r in st["rails"] if pt.visible(r.faces[0])]
        far = [Solid([Face(f.pts, f.mat, edge=f.edge, cull=False, closed=False) for f in r.faces])
               for r in st["rails"] if not pt.visible(r.faces[0])]
        parts += ([st["deck"]] if st["deck"] else []) + far + [st["soffit"], st["body"]] + near + [st["roof"]]
    parts.append(pole)
    haze = (f'<linearGradient id="hz" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t["paper"]}" stop-opacity="0"/>'
            f'<stop offset=".6" stop-color="{t["paper"]}" stop-opacity=".7"/><stop offset="1" stop-color="{t["paper"]}" stop-opacity=".2"/></linearGradient>')
    hy = cam.point((mx, my, mz + 900))[1]
    art = (pt.render([Solid(vol)]) + f'<defs>{haze}</defs><rect x="0" y="{hy - 40:.0f}" width="{w}" height="120" fill="url(#hz)"/>'
           + pt.render(ground, order="list") + pt.render(town) + pt.render(parts, order="list"))
    return _plate(t, w, h, "EYE LEVEL · TWO-POINT PERSPECTIVE",
                  "A five-storey pagoda with wide curved eaves in the foreground, a snow-capped volcano far behind it.", "cpp", art, pt=pt)


PLATES = {"lattice": plate_lattice, "arena": plate_arena, "pagoda": plate_pagoda, "dome": plate_dome}


# ---------------------------------------------------------------- hero

def hero(t, total):
    H = 300
    cam = Camera(eye=(52, -38, 2), target=(0, 0, 76), f=900, cx=688, cy=176)
    pt = Painter(cam, t)
    guides, _ = pt.vp_lines((0, 0, 1), [(6.75, -6.75, 36), (-6.75, -6.75, 36), (6.75, 6.75, 36)], op=.45)
    tower = pt.render(clock_tower())

    cells = [("APPS ON PLAY", APPS_ON_PLAY, 118), ("INSTALLS", INSTALLS, 112), ("CONTRIBUTIONS · 1 YR", f"{total:,}", 168)]
    x0, y0 = 40, 186
    stats = [f'<rect x="{x0}" y="{y0}" width="{sum(c[2] for c in cells)}" height="54" fill="{t["paper"]}" stroke="{t["line"]}"/>']
    x = x0
    for i, (lab, val, cw) in enumerate(cells):
        if i:
            stats.append(f'<path d="M{x} {y0} V{y0 + 54}" stroke="{t["line"]}"/>')
        stats.append(f'<text x="{x + 12}" y="{y0 + 18}" class="cl">{lab}</text>'
                     f'<text x="{x + 12}" y="{y0 + 43}" class="cv">{escape(val)}</text>')
        x += cw

    style = f"""
text{{fill:{t['ink']};font-family:{SANS}}}
.lbl{{font-family:{MONO};font-size:10.5px;letter-spacing:2.5px;fill:{t['accent']}}}
.name{{font-size:44px;font-weight:800;letter-spacing:3px}}
.tag{{font-size:16px;fill:{t['ink2']}}}
.cl{{font-family:{MONO};font-size:9.5px;letter-spacing:1.5px;fill:{t['ink2']}}}
.cv{{font-family:{MONO};font-size:20px;font-weight:700}}
.tower{{animation:fade 1.6s ease-out .3s backwards}}
{BP_STYLE.format()}
{pt.css()}"""
    defs = grid_defs(t) + f'<clipPath id="hc"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="10"/></clipPath>'
    body = f"""{sheet(W, H, t)}
<g clip-path="url(#hc)"><g class="fade" style="animation-delay:.2s">{guides}</g><g class="tower">{tower}</g></g>
<text x="40" y="54" class="lbl fade">SHEET 01 · WORM'S-EYE</text>
<text x="38" y="108" class="name fade" style="animation-delay:.15s">ARPAN SINGH</text>
<text x="40" y="142" class="tag fade" style="animation-delay:.3s">I build Android apps, from the UI down to the engine.</text>
{''.join(stats)}"""
    label = (f"Arpan Singh. I build Android apps, from the UI down to the engine. {APPS_ON_PLAY} apps on Google Play, "
             f"{INSTALLS} installs, {total:,} contributions in the last year. Beside it, a Gothic clock tower drawn "
             f"from near its base, looking up.")
    return svg(W, H, label, style, body, defs)


# ---------------------------------------------------------------- timeline

def timeline(t):
    n = len(TIMELINE)
    x_first, x_last, base = 80, 760, 26
    xs = [x_first + i * (x_last - x_first) / (n - 1) for i in range(n)]
    nodes = []
    for i, ((when, lines), x) in enumerate(zip(TIMELINE, xs)):
        last = i == n - 1
        d = .3 + i * .25
        dot = (f'<circle cx="{x:.0f}" cy="{base}" r="5" fill="{t["accent2"] if last else t["paper"]}" '
               f'stroke="{t["accent2"] if last else t["accent"]}" stroke-width="1.4"/>')
        text = "".join(f'<text x="{x:.0f}" y="{base + 42 + j * 16}" class="what">{escape(s)}</text>'
                       for j, s in enumerate(lines))
        nodes.append(f'<g class="fade" style="animation-delay:{d:.2f}s">{dot}'
                     f'<text x="{x:.0f}" y="{base + 24}" class="when">{escape(when.upper())}</text>{text}</g>')
    style = f"""
text{{font-family:{SANS};text-anchor:middle}}
.when{{font-family:{MONO};font-size:11.5px;font-weight:700;letter-spacing:1.5px;fill:{t['ink']}}}
.what{{font-size:12.5px;fill:{t['ink2']}}}
{BP_STYLE.format()}"""
    body = (f'<path d="M{x_first - 60} {base} H{x_last + 60}" stroke="{t["accent"]}" stroke-width="1.2" '
            f'pathLength="100" class="plot"/>' + "\n".join(nodes))
    label = "Timeline. " + ". ".join(f"{when}: {' '.join(lines)}" for when, lines in TIMELINE) + "."
    return svg(W, base + 82, label, style, body, grid_defs(t))


# ---------------------------------------------------------------- app cards (compact)

def app_card(t, app, idx):
    CW, CH = 270, 92
    defs = grid_defs(t) + '<clipPath id="ic"><rect x="16" y="20" width="52" height="52" rx="10"/></clipPath>'
    style = f"""
text{{font-family:{SANS};fill:{t['ink']}}}
.nm{{font-family:{MONO};font-size:13.5px;font-weight:700;letter-spacing:1px}}
.nt{{font-size:12.5px;fill:{t['ink2']}}}
.ins{{font-family:{MONO};font-size:11px;font-weight:700;fill:{t['accent2']}}}
.ico{{animation:fade .8s ease-out {idx * .15:.2f}s backwards}}
{BP_STYLE.format()}"""
    notes = "".join(f'<text x="82" y="{58 + i * 16}" class="nt">{escape(n)}</text>' for i, n in enumerate(app["note"]))
    body = f"""{sheet(CW, CH, t, 8, marks=False)}
<rect x="12" y="16" width="60" height="60" rx="12" fill="none" stroke="{t['accent']}" stroke-dasharray="3 3" stroke-opacity=".7"/>
<g class="ico"><image href="{app_icon_href(app['icon'])}" x="16" y="20" width="52" height="52" clip-path="url(#ic)"/></g>
<text x="82" y="37" class="nm">{escape(app['name'].upper())}</text>
<text x="{CW - 14}" y="37" class="ins" text-anchor="end">{app['installs']}</text>
{notes}"""
    label = f"{app['name']}: {' '.join(app['note'])}. {app['installs']} installs."
    return svg(CW, CH, label, style, body, defs)


# ---------------------------------------------------------------- architecture diagrams

class Diagram:
    """Boxes plotted in line work, with a small dot travelling along each arrow."""

    def __init__(self, t):
        self.t, self.parts, self.kf, self.n = t, [], [], 0

    def box(self, x, y, w, h, title, subs=(), hl=False, dashed=False, delay=0.0, mono=True, size=12.5):
        t = self.t
        stroke = t["accent2"] if hl else t["accent"]
        dash = ' stroke-dasharray="4 4"' if dashed else ""
        plot = "" if dashed else ' pathLength="100" class="plot"'
        subs_svg = "".join(f'<text x="{x + 12}" y="{y + 40 + i * 16}" class="bs">{escape(s)}</text>'
                           for i, s in enumerate(subs))
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{t["paper"]}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{stroke}" fill-opacity="{.09 if hl else .04}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="none" stroke="{stroke}" stroke-width="{1.5 if hl else 1.1}"'
            f'{dash}{plot} style="animation-delay:{delay:.2f}s"/>'
            f'<g class="fade" style="animation-delay:{delay + .5:.2f}s">'
            f'<text x="{x + 12}" y="{y + 22}" class="{"bt" if mono else "bt sans"}" style="font-size:{size}px">{escape(title)}</text>{subs_svg}</g>')

    def chip(self, x, y, w, h, title, sub, delay=0.0):
        t = self.t
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{t["paper"]}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="none" stroke="{t["accent"]}" stroke-width="1.1" '
            f'pathLength="100" class="plot" style="animation-delay:{delay:.2f}s"/>'
            f'<g class="fade" style="animation-delay:{delay + .5:.2f}s">'
            f'<text x="{x + w / 2}" y="{y + 21}" class="bt" style="font-size:11.5px" text-anchor="middle">{escape(title)}</text>'
            f'<text x="{x + w / 2}" y="{y + 37}" class="bs" style="font-size:11.5px" text-anchor="middle">{escape(sub)}</text></g>')

    def text(self, x, y, s, cls, anchor="start"):
        self.parts.append(f'<text x="{x}" y="{y}" class="{cls}" text-anchor="{anchor}">{escape(s)}</text>')

    def arrow(self, pts, delay=0.0, dashed=False, accent=False, label=None, packet=True, head=True):
        t = self.t
        color = t["accent2"] if accent else t["accent"]
        d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        dash = ' stroke-dasharray="4 4"' if dashed else ""
        marker = f' marker-end="url(#{"ha" if accent else "hd"})"' if head else ""
        self.parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-opacity=".75" stroke-width="1.2"{dash}{marker}/>')
        if label:
            lx, ly, ls = label
            self.text(lx, ly, ls, "al")
        if not packet:
            return
        seg = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
        total = sum(seg)
        x0, y0 = pts[0]
        steps, acc = [], 0.0
        for (x, y), L in zip(pts[1:], seg):
            acc += L
            steps.append(f"{8 + 84 * acc / total:.1f}%{{transform:translate({x - x0:.1f}px,{y - y0:.1f}px)}}")
        n = self.n
        self.n += 1
        xe, ye = pts[-1][0] - x0, pts[-1][1] - y0
        self.kf.append(f"@keyframes p{n}{{0%{{transform:translate(0,0);opacity:0}}8%{{transform:translate(0,0);opacity:1}}"
                       + "".join(steps) + f"96%{{opacity:1}}100%{{transform:translate({xe:.1f}px,{ye:.1f}px);opacity:0}}}}")
        dur = max(1.6, total / 70)
        self.parts.append(f'<rect x="{x0 - 2.5:.1f}" y="{y0 - 2.5:.1f}" width="5" height="5" fill="{color}" '
                          f'style="opacity:0;animation:p{n} {dur:.1f}s ease-in-out {delay + 1.5:.1f}s infinite"/>')

    def render(self, width, height, label, title, sub, sheet_no):
        t = self.t
        style = f"""
text{{font-family:{MONO};fill:{t['ink']}}}
.tt{{font-size:14px;font-weight:700;letter-spacing:2px}}
.st{{font-size:10.5px;letter-spacing:1.5px;fill:{t['ink2']}}}
.bt{{font-weight:700}}
.sans{{font-family:{SANS}}}
.bs{{font-family:{SANS};font-size:12px;fill:{t['ink2']}}}
.ly{{font-size:10px;letter-spacing:1.5px;fill:{t['accent']}}}
.al{{font-size:10.5px;fill:{t['ink2']}}}
.pt{{font-family:{SANS};font-size:12.5px}}
{BP_STYLE.format()}
{chr(10).join(self.kf)}"""
        defs = (grid_defs(t) +
                f'<marker id="hd" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">'
                f'<path d="M0 0 L8 4 L0 8 Z" fill="{t["accent"]}"/></marker>'
                f'<marker id="ha" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">'
                f'<path d="M0 0 L8 4 L0 8 Z" fill="{t["accent2"]}"/></marker>')
        head = (sheet(width, height, t) +
                f'<text x="22" y="32" class="tt">{escape(title.upper())}</text>'
                f'<text x="{width - 22}" y="32" class="st" text-anchor="end">{escape(sub.upper())} · SHEET {sheet_no}</text>'
                f'<path d="M22 42 H{width - 22}" stroke="{t["line"]}" stroke-opacity=".6"/>')
        return svg(width, height, label, style, head + "\n".join(self.parts), defs)


def arch_pdf(t):
    g = Diagram(t)
    X, BW, BH = 96, 470, 52
    rows = [56, 130, 204, 278, 352]
    for y, name in zip(rows, ["UI", "API", "JNI", "ENGINE", "CRATES"]):
        g.text(22, y + 30, name, "ly")
    for y in rows[1:]:
        g.parts.append(f'<path d="M22 {y - 11} H570" stroke="{t["line"]}" stroke-dasharray="2 5" stroke-opacity=".7"/>')
    for i, title in enumerate(["Library", "Reader", "Settings"]):
        g.box(X + i * 160, rows[0], 150, BH, title, ["Compose module"], delay=.05 * i)
        g.arrow([(X + i * 160 + 75, rows[0] + BH), (X + i * 160 + 75, rows[1] - 2)], delay=.4 + .5 * i)
    g.box(X, rows[1], BW, BH, "engine-api · Kotlin interface", ["Engine-neutral: Rust today, a PDFium build stays possible"], delay=.15)
    g.box(X, rows[2], BW, BH, "pdfjni · JNI bridge", ["Handle registry with generation-checked IDs, no raw pointers"], delay=.25)
    g.box(X, rows[3], BW, BH, "pdfcore · Rust", ["forbid(unsafe) · no unwrap on file data · one memory budget"], hl=True, delay=.35)
    for a, b in zip(rows[1:], rows[2:]):
        g.arrow([(X + BW / 2, a + BH), (X + BW / 2, b - 2)], delay=1 + a / 200)
    for i, (name, what) in enumerate([("syntax", "parsing"), ("interpret", "content"), ("font", "fonts"), ("vello_cpu", "raster")]):
        g.box(X + i * 120, rows[4], 110, BH, name, [what], delay=.45 + .05 * i)
    g.parts.append(f'<rect x="{X - 8}" y="{rows[4] + BH + 6}" width="{BW + 16}" height="8" fill="url(#hatch)" stroke="{t["accent"]}" stroke-width=".8"/>')
    g.text(X + BW / 2, rows[4] + BH + 28, "FOUNDATION · hayro crates (syntax, interpret, font) + vello_cpu", "al", "middle")

    px, pw = 594, 224
    g.box(px, rows[0], pw, rows[4] + BH - rows[0], "HOW IT'S CHECKED", [], delay=.3)
    items = [["Benchmarked against PDFium", "on a mid-range phone: on par"],
             ["Fidelity scored with SSIM", "against reference renderers"],
             ["Fuzzed; clippy denies panics", "and unchecked indexing"],
             ["Font bugs fixed upstream:", "2 hayro PRs merged"],
             ["Every decision logged, with", "the alternatives weighed"]]
    for i, lines in enumerate(items):
        y = rows[0] + 54 + i * 62
        g.parts.append(f'<g class="fade" style="animation-delay:{.9 + i * .12:.2f}s">'
                       f'<rect x="{px + 12}" y="{y - 11}" width="11" height="11" fill="none" stroke="{t["accent"]}"/>'
                       f'<path d="M{px + 14.5} {y - 5.5} l2.5 2.5 l4.5 -5" fill="none" stroke="{t["accent"]}" stroke-width="1.5"/>'
                       + "".join(f'<text x="{px + 32}" y="{y + j * 17}" class="pt">{escape(s)}</text>' for j, s in enumerate(lines))
                       + '</g>')
    fy = rows[0] + 54 + 3 * 62
    g.arrow([(X + 2 * 120 + 55, rows[4]), (X + 2 * 120 + 55, rows[4] - 12), (562, rows[4] - 12), (576, fy - 5), (px + 8, fy - 5)],
            accent=True, dashed=True, delay=2)
    label = ("PDF reader architecture: Compose feature modules on an engine-neutral Kotlin interface, a JNI bridge with a "
             "generation-checked handle registry, and a Rust core built on hayro crates and vello_cpu. Checked by benchmarks "
             "against PDFium on a real phone, SSIM fidelity scoring, fuzzing and strict lints; font fixes go upstream to hayro.")
    return g.render(W, 446, label, "PDF reader for Android", "Kotlin + Rust · in progress", "02")


def arch_csv(t):
    g = Diagram(t)
    r1, r2, h = 58, 168, 70
    g.box(20, r1, 180, h, "File in", ["CSV, TSV or PSV,", "shared from any app"])
    g.box(250, r1, 250, h, "Import isolate", ["Streaming decoder: quotes stay", "safe across chunk boundaries"], delay=.1)
    g.box(550, r1, 270, h, "SQLite on disk", ["Rows land in 5,000-row", "transactions"], hl=True, delay=.2)
    g.box(20, r2, 230, h, "UI isolate", ["Virtualized grid: builds only", "visible rows, never blocks"], delay=.4)
    g.box(300, r2, 250, h, "DB worker isolate", ["Paged SELECT … LIMIT/OFFSET;", "sort, filter, search in SQL"], delay=.3)
    g.box(600, r2, 220, h, "Small file?", ["Stays in memory. The cut-off", "scales with the phone's RAM"], dashed=True, delay=.5)
    g.arrow([(200, r1 + 35), (248, r1 + 35)], delay=.2)
    g.arrow([(500, r1 + 35), (548, r1 + 35)], delay=.9)
    g.arrow([(685, r1 + h), (685, 150), (470, 150), (470, r2 - 2)], delay=1.6)
    g.arrow([(300, r2 + 35), (252, r2 + 35)], delay=2.6)
    g.arrow([(330, r1 + h), (330, 144), (135, 144), (135, r2 - 2)], dashed=True, accent=True, delay=1.2,
            label=(170, 139, "progress via SendPort"))
    label = ("CSVLab architecture: an import isolate streams the file into SQLite in 5,000-row transactions; a DB worker "
             "isolate serves paged, sorted and filtered queries; the UI isolate draws a virtualized grid and never blocks. "
             "Small files stay in memory, with a cut-off that scales with the phone's RAM.")
    return g.render(W, 260, label, "CSVLab: huge files, no jank", "Flutter · Riverpod · sqlite3", "03")


def arch_rag(t):
    g = Diagram(t)
    r1, h1 = 58, 58
    g.box(20, r1, 200, h1, "React 19 · Vite", ["Upload, summary, chat"])
    g.box(280, r1, 220, h1, "Node · Express", ["JWT auth, proxies the engine"], delay=.1)
    g.box(560, r1, 260, h1, "FastAPI RAG engine", ["Parses, retrieves, answers"], hl=True, delay=.2)
    g.arrow([(220, r1 + 29), (278, r1 + 29)], delay=.2)
    g.arrow([(500, r1 + 29), (558, r1 + 29)], delay=.8)
    g.parts.append(f'<path d="M20 148 H820" stroke="{t["line"]}" stroke-dasharray="2 5"/>')
    g.arrow([(690, r1 + h1), (690, 146)], packet=False, head=False)
    chips = [("PyMuPDF parse", "local, ~0.2 s"), ("Chunk", "clean, split"), ("Jina v3 embed", "768-dim vectors"),
             ("Vector search", "pgvector, cosine"), ("BGE rerank", "cross-encoder"), ("Kimi answer", "streamed to chat")]
    cw, gap, cy = 118, 18.4, 160
    for i, (a, b) in enumerate(chips):
        x = 20 + i * (cw + gap)
        g.chip(x, cy, cw, 48, a, b, delay=.4 + i * .1)
        if i:
            g.arrow([(x - gap, cy + 24), (x - 2, cy + 24)], delay=1.4 + i * .35)
    sx = 20 + 3 * (cw + gap) + cw / 2
    g.box(20, 232, 800, 40, "Supabase · Postgres + pgvector", [], delay=.9, size=12.5)
    g.text(806, 257, "chunks · summaries · policies · users · chat history", "al", "end")
    g.arrow([(sx - 8, cy + 48), (sx - 8, 230)], delay=2.2)
    g.arrow([(sx + 8, 232), (sx + 8, cy + 50)], delay=2.9)
    label = ("PolicyLens architecture: a React front end, a Node and Express API with JWT auth, and a FastAPI RAG engine "
             "that parses the PDF with PyMuPDF, chunks it, embeds with Jina v3, searches pgvector, reranks with BGE and "
             "streams an answer from Kimi. Supabase stores chunks, summaries, users and chat history.")
    return g.render(W, 290, label, "PolicyLens: ask a policy PDF anything", "React · Node · FastAPI", "04")


# ---------------------------------------------------------------- toolbox

def toolbox(t):
    tile, gap = 52, 26
    n = len(TOOLBOX)
    x0 = (W - (n * tile + (n - 1) * gap)) / 2
    parts = []
    for k, slug in enumerate(TOOLBOX):
        x = x0 + k * (tile + gap)
        parts.append(
            f'<rect x="{x:.1f}" y="4" width="{tile}" height="{tile}" rx="6" fill="none" stroke="{t["accent"]}" '
            f'stroke-opacity=".8" pathLength="100" class="plot" style="animation-delay:{k * .08:.2f}s"/>'
            f'<g class="fade" style="animation-delay:{.4 + k * .08:.2f}s">'
            f'{icon_path(slug, x + 14, 18, 24, t["ink"])}'
            f'<text x="{x + tile / 2:.1f}" y="{tile + 22}" class="lb">{escape(ICONS[slug]["title"])}</text></g>')
    style = f"""
text{{font-family:{SANS};font-size:11.5px;fill:{t['ink2']};text-anchor:middle}}
{BP_STYLE.format()}"""
    label = "Also in the toolbox: " + ", ".join(ICONS[s]["title"] for s in TOOLBOX) + "."
    return svg(W, tile + 32, label, style, "\n".join(parts))


# ---------------------------------------------------------------- languages

def languages(t, langs):
    row, top, x_bar, bar_max = 34, 8, 150, 600
    biggest = langs[0][1]
    rows = []
    for i, (name, pct) in enumerate(langs):
        y = top + i * row
        w = max(6, bar_max * pct / biggest)
        value = f"{pct:.0f}%" if pct >= 0.5 else "<1%"
        slug = LANG_ICON.get(name)
        ico = icon_path(slug, 20, y + 3, 18, t["ink"]) if slug else ""
        rows.append(
            f'{ico}<text x="50" y="{y + 17}" class="name">{escape(name)}</text>'
            f'<path d="M{x_bar} {y + 12.5} H{x_bar + bar_max}" stroke="{t["line"]}" stroke-dasharray="1 4"/>'
            f'<g class="bar" style="animation-delay:{i * 0.08:.2f}s">'
            f'<rect x="{x_bar}" y="{y + 5}" width="{w:.1f}" height="15" fill="url(#hatch)"/>'
            f'<rect x="{x_bar}" y="{y + 5}" width="{w:.1f}" height="15" fill="none" stroke="{t["accent"]}" stroke-width="1.1"/></g>'
            f'<text class="val fade" style="animation-delay:{0.5 + i * 0.08:.2f}s" x="{x_bar + bar_max + 14}" '
            f'y="{y + 17}">{escape(value)}</text>')
    style = f"""
text{{font-family:{SANS};font-size:14px}}
.name{{fill:{t['ink']}}}
.val{{font-family:{MONO};font-size:13px;fill:{t['ink2']}}}
.bar{{transform-box:fill-box;transform-origin:left center;animation:grow 1s cubic-bezier(.2,.7,.2,1) backwards}}
@keyframes grow{{from{{transform:scaleX(0)}}}}
{BP_STYLE.format()}"""
    label = "Languages by share of code: " + ", ".join(f"{n} {p:.0f}%" for n, p in langs) + "."
    return svg(W, top * 2 + len(langs) * row, label, style, "\n".join(rows), grid_defs(t))


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--public", action="store_true", help="calendar only; reuse cached languages")
    args = ap.parse_args()

    total, weeks = fetch_calendar()
    cache = json.loads(DATA.read_text()) if DATA.exists() else {}
    # Guard for the daily Action: if the token can't see private contributions, the total
    # collapses. Fail instead of committing a shrunken calendar.
    if args.public and cache.get("total") and total < cache["total"] * 0.6:
        sys.exit(f"Total fell from {cache['total']} to {total}; not overwriting.")
    langs = cache.get("languages") if args.public else fetch_languages()
    if not langs:
        sys.exit("No cached language data: run once without --public first.")
    OUT.mkdir(exist_ok=True)
    DATA.write_text(json.dumps({"languages": langs, "total": total}, indent=1) + "\n")

    for mode, theme in THEMES.items():
        (OUT / f"hero-{mode}.svg").write_text(hero(theme, total))
        if CALENDAR_STYLE == "city":
            (OUT / f"city-{mode}.svg").write_text(city(theme, total, weeks))
        else:
            (OUT / f"jungle-{mode}.svg").write_text(jungle(theme, total, weeks))
        if args.public:
            continue
        for i, app in enumerate(APPS):
            (OUT / f"app-{app['icon']}-{mode}.svg").write_text(app_card(theme, app, i))
        (OUT / f"arch-pdf-{mode}.svg").write_text(arch_pdf(theme))
        (OUT / f"arch-csv-{mode}.svg").write_text(arch_csv(theme))
        (OUT / f"arch-rag-{mode}.svg").write_text(arch_rag(theme))
        (OUT / f"toolbox-{mode}.svg").write_text(toolbox(theme))
        (OUT / f"timeline-{mode}.svg").write_text(timeline(theme))
        for name, draw in PLATES.items():
            (OUT / f"plate-{name}-{mode}.svg").write_text(draw(theme))
        (OUT / f"languages-{mode}.svg").write_text(languages(theme, langs))
    print(f"{total:,} contributions; " + ", ".join(f"{n} {p:.1f}%" for n, p in langs))


if __name__ == "__main__":
    main()
