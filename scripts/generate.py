#!/usr/bin/env python3
"""Rigenera README.md e assets/*.svg del profilo GitHub in stile terminale.

Usa solo la libreria standard. Legge config.json e l'API pubblica di GitHub
(con GITHUB_TOKEN, se presente, per avere limiti di richieste più alti).

    python3 scripts/generate.py
"""
import json
import os
import textwrap
import urllib.request
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))

W = 840                      # larghezza di ogni pannello (il README la scala)
PAD = 32                     # margine interno dei pannelli
FONT = "'JetBrains Mono','SFMono-Regular',Menlo,Consolas,'Liberation Mono',monospace"
CW = 0.602                   # larghezza di un carattere monospace, in em

THEMES = {
    "dark": {
        "page": "#0d1117", "win": "#010409", "bar": "#161b22", "line": "#30363d",
        "text": "#c9d1d9", "bright": "#f0f6fc", "muted": "#8b949e",
        "green": "#7ee787", "blue": "#79c0ff", "purple": "#d2a8ff",
        "yellow": "#e3b341", "red": "#ff7b72", "card": "#0d1117", "track": "#21262d",
    },
    "light": {
        "page": "#ffffff", "win": "#f6f8fa", "bar": "#eaeef2", "line": "#d0d7de",
        "text": "#1f2328", "bright": "#1f2328", "muted": "#59636e",
        "green": "#1a7f37", "blue": "#0969da", "purple": "#8250df",
        "yellow": "#9a6700", "red": "#cf222e", "card": "#ffffff", "track": "#eaeef2",
    },
}

LANG_COLORS = {
    "Java": "#b07219", "Python": "#3572A5", "C": "#555555", "C++": "#f34b7d",
    "C#": "#178600", "JavaScript": "#f1e05a", "TypeScript": "#3178c6",
    "Swift": "#F05138", "Kotlin": "#A97BFF", "Go": "#00ADD8", "Rust": "#dea584",
    "VHDL": "#adb2cb", "QML": "#44a51c", "Lua": "#000080", "Nix": "#7e7eff",
    "Jupyter Notebook": "#DA5B0B", "TeX": "#3D6117", "HTML": "#e34c26",
}

THONY = r""" _____ _
|_   _| |__   ___  _ __  _   _
  | | | '_ \ / _ \| '_ \| | | |
  | | | | | | (_) | | | | |_| |
  |_| |_| |_|\___/|_| |_|\__, |
                         |___/"""

LOGOS = {
    "arch": r"""      /\
     /  \
    /\   \
   /  __  \
  /  (  )  \
 / __|  |__ \
/.`        `.\ """,
    "tux": r"""    .--.
   |o_o |
   |:_/ |
  //   \ \
 (|     | )
/'\_   _/`\
\___)=(___/""",
}


# --------------------------------------------------------------------------
# GitHub API
# --------------------------------------------------------------------------
def api(url):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-readme-generator",
    })
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch():
    user = CFG["user"]
    repos = api(f"https://api.github.com/users/{user}/repos?per_page=100&type=owner")
    repos = [r for r in repos
             if not r["private"] and not r["archived"] and r["name"].lower() != user.lower()]

    pc = CFG["projects"]
    shown = [r for r in repos
             if r["name"] not in pc["hide"] and (pc["include_forks"] or not r["fork"])]
    shown.sort(key=lambda r: r["pushed_at"], reverse=True)
    shown = shown[: pc["max"]]

    lc = CFG["languages"]
    totals = {}
    for r in repos:
        if r["fork"] and not lc["include_forks"]:
            continue
        for lang, n in api(r["languages_url"]).items():
            if lang not in lc["ignore"]:
                totals[lang] = totals.get(lang, 0) + n
    return shown, totals


# --------------------------------------------------------------------------
# Pezzi SVG
# --------------------------------------------------------------------------
def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">'
            f'<title>{escape(title)}</title>'
            f'<style>text{{font-family:{FONT};white-space:pre}}</style>'
            f'{body}</svg>\n')


def panel(h, t, chrome=False):
    out = f'<rect x="0.5" y="0.5" width="{W-1}" height="{h-1}" rx="10" fill="{t["win"]}" stroke="{t["line"]}"/>'
    if chrome:
        out += (f'<path d="M0.5 40V10.5a10 10 0 0 1 10-10h{W-21}a10 10 0 0 1 10 10V40z" '
                f'fill="{t["bar"]}" stroke="{t["line"]}"/>')
        for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")):
            out += f'<circle cx="{22 + i*20}" cy="20" r="6" fill="{c}"/>'
        out += (f'<text x="96" y="25" font-size="13" fill="{t["muted"]}">'
                f'{CFG["nick"]}@{CFG["host"]}: ~ — zsh</text>')
    return out


def prompt(y, cmd, t, comment=""):
    c = f'<tspan fill="{t["muted"]}">  # {escape(comment)}</tspan>' if comment else ""
    return (f'<text x="{PAD}" y="{y}" font-size="14">'
            f'<tspan fill="{t["green"]}">{CFG["nick"]}@{CFG["host"]}</tspan>'
            f'<tspan fill="{t["muted"]}">:</tspan><tspan fill="{t["blue"]}">~</tspan>'
            f'<tspan fill="{t["muted"]}">$ </tspan><tspan fill="{t["text"]}">{escape(cmd)}</tspan>{c}</text>')


def blink(x, y, w, h, color, begin="0s"):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}">'
            f'<animate attributeName="opacity" values="1;0" dur="1s" begin="{begin}" '
            f'calcMode="discrete" repeatCount="indefinite"/></rect>')


def typing(x, y, size, lines, color, cursor):
    """Effetto macchina da scrivere: scrive, aspetta, cancella, passa alla riga dopo.

    Ogni riga è un <text> tagliato da un clipPath la cui larghezza cresce a scatti
    (animazione SMIL 'discrete'), così funziona anche dentro un <img> su GitHub."""
    cw = size * CW
    events, t = [], 0.0          # (tempo, indice riga, caratteri visibili)
    for i, line in enumerate(lines):
        for n in range(len(line) + 1):
            events.append((t, i, n)); t += 0.055
        t += 2.2
        for n in range(len(line), -1, -1):
            events.append((t, i, n)); t += 0.022
        t += 0.35
    total = t
    times = ";".join(f"{e[0]/total:.5f}" for e in events)
    out = ""
    for i, line in enumerate(lines):
        widths = ";".join(f"{(n*cw if li == i else 0):.1f}" for _, li, n in events)
        out += (f'<clipPath id="tp{i}"><rect x="{x}" y="{y-size}" width="0" height="{size*1.5}">'
                f'<animate attributeName="width" values="{widths}" keyTimes="{times}" '
                f'dur="{total:.2f}s" calcMode="discrete" repeatCount="indefinite"/></rect></clipPath>'
                f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" clip-path="url(#tp{i})">'
                f'{escape(line)}</text>')
    xs = ";".join(f"{x + n*cw:.1f}" for _, _, n in events)
    out += (f'<rect x="{x}" y="{y-size+2}" width="{cw:.1f}" height="{size+2}" fill="{cursor}">'
            f'<animate attributeName="x" values="{xs}" keyTimes="{times}" dur="{total:.2f}s" '
            f'calcMode="discrete" repeatCount="indefinite"/></rect>')
    return out


def header(t):
    lines = THONY.split("\n")
    h = 300
    b = panel(h, t, chrome=True) + prompt(76, "whoami", t)
    b += f'<text x="{PAD}" y="106" font-size="15" fill="{t["green"]}">'
    for i, ln in enumerate(lines):
        b += f'<tspan x="{PAD}" y="{106 + i*17}">{escape(ln)}</tspan>'
    b += "</text>"
    b += (f'<text x="{PAD}" y="236" font-size="22" font-weight="700" fill="{t["bright"]}">'
          f'{escape(CFG["name"])}<tspan font-weight="400" fill="{t["muted"]}"> aka {escape(CFG["alias"])}</tspan></text>')
    b += f'<text x="{PAD}" y="270" font-size="15" fill="{t["muted"]}">&gt;</text>'
    b += typing(PAD + 2 * 15 * CW, 270, 15, CFG["taglines"], t["blue"], t["green"])
    return svg(W, h, b, f'{CFG["name"]} — terminal profile')


def rows_block(y, rows, t, key_color, key_w=150):
    out = ""
    for k, v in rows:
        out += (f'<text x="{PAD+18}" y="{y}" font-size="14" fill="{key_color}">{escape(k)}</text>'
                f'<text x="{PAD+18+key_w}" y="{y}" font-size="14" fill="{t["text"]}">{escape(v)}</text>')
        y += 26
    return out, y


def about(t):
    n = len(CFG["about"])
    h = 40 + 34 + n * 26 + 50
    b = panel(h, t) + prompt(44, "cat about.txt", t)
    b += f'<rect x="{PAD}" y="60" width="2" height="{n*26}" fill="{t["line"]}"/>'
    rows, y = rows_block(80, CFG["about"], t, t["muted"])
    b += rows + prompt(y + 24, "ls -l projects/", t)
    return svg(W, h, b, "about")


def card(repo, t):
    o = CFG["projects"]["overrides"].get(repo["name"], {})
    cw_, ch = 410, 140
    name = o.get("title", repo["name"])
    name = (name[:33] + "…") if len(name) > 34 else name
    desc = o.get("description") or repo["description"] or "no description yet"
    lang = o.get("language") or repo["language"] or ""
    tag = o.get("tag") or ("fork" if repo["fork"] else "repo")
    perms = "lrwxr-xr-x" if repo["fork"] else "drwxr-xr-x"
    wrapped = textwrap.wrap(desc, 46)
    if len(wrapped) > 2:
        wrapped = [wrapped[0], wrapped[1][:44] + "…"]
    b = (f'<rect x="0.5" y="0.5" width="{cw_-1}" height="{ch-1}" rx="8" fill="{t["card"]}" stroke="{t["line"]}"/>'
         f'<text x="18" y="30" font-size="12" fill="{t["muted"]}">{perms}  {escape(tag)}  {escape(lang.lower())}</text>'
         f'<text x="18" y="58" font-size="17" font-weight="700" fill="{t["green"]}">{escape(name)}/</text>')
    for i, ln in enumerate(wrapped):
        b += f'<text x="18" y="{84 + i*19}" font-size="13" fill="{t["text"]}">{escape(ln)}</text>'
    meta_x = 18
    if lang:
        b += f'<circle cx="{meta_x+5}" cy="122" r="5" fill="{LANG_COLORS.get(lang, t["muted"])}"/>'
        b += f'<text x="{meta_x+16}" y="126" font-size="12" fill="{t["muted"]}">{escape(lang)}</text>'
        meta_x += 16 + len(lang) * 12 * CW + 18
    b += f'<text x="{meta_x:.0f}" y="126" font-size="12" fill="{t["muted"]}">★ {repo["stargazers_count"]}</text>'
    b += f'<text x="{cw_-18}" y="126" font-size="12" text-anchor="end" fill="{t["blue"]}">cd →</text>'
    return svg(cw_, ch, b, f"{name}: {desc}")


def stack(t, langs):
    logo = LOGOS.get(CFG.get("logo", "arch"), LOGOS["arch"]).split("\n")
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: kv[1], reverse=True)[: CFG["languages"]["max"]]
    rx = PAD + 170                              # colonna destra
    y = 80
    b = prompt(44, "neofetch --stack", t)
    b += f'<text x="{PAD}" y="80" font-size="14" fill="{t["blue"]}">'
    for i, ln in enumerate(logo):
        b += f'<tspan x="{PAD}" y="{80 + i*17}">{escape(ln)}</tspan>'
    b += "</text>"
    b += (f'<text x="{rx}" y="{y}" font-size="14" font-weight="700" fill="{t["green"]}">{CFG["nick"]}@{CFG["host"]}</text>'
          f'<text x="{rx}" y="{y+20}" font-size="14" fill="{t["muted"]}">{"-" * len(CFG["nick"] + CFG["host"]) + "-"}</text>')
    y += 48
    b += f'<text x="{rx}" y="{y}" font-size="14" font-weight="700" fill="{t["blue"]}">langs</text>'
    bar_x, bar_w = rx + 260, 250
    for lang, n in top:
        pct = n / total
        b += (f'<text x="{rx+120}" y="{y}" font-size="14" fill="{t["text"]}">{escape(lang)}</text>'
              f'<rect x="{bar_x}" y="{y-10}" width="{bar_w}" height="10" rx="2" fill="{t["track"]}"/>'
              f'<rect x="{bar_x}" y="{y-10}" width="{max(pct*bar_w, 3):.1f}" height="10" rx="2" '
              f'fill="{LANG_COLORS.get(lang, t["purple"])}"/>'
              f'<text x="{W-PAD}" y="{y}" font-size="13" text-anchor="end" fill="{t["muted"]}">{pct*100:.1f}%</text>')
        y += 24
    if not top:
        b += f'<text x="{rx+120}" y="{y}" font-size="14" fill="{t["muted"]}">(nessun dato)</text>'
        y += 24
    y += 6
    for k, v in CFG["stack"]:
        b += (f'<text x="{rx}" y="{y}" font-size="14" font-weight="700" fill="{t["blue"]}">{escape(k)}</text>'
              f'<text x="{rx+120}" y="{y}" font-size="14" fill="{t["text"]}">{escape(v)}</text>')
        y += 24
    b += f'<text x="{rx}" y="{y}" font-size="14" font-weight="700" fill="{t["blue"]}">colors</text>'
    for i, c in enumerate(("red", "yellow", "green", "blue", "purple", "muted")):
        b += f'<rect x="{rx+120+i*26}" y="{y-13}" width="26" height="16" fill="{t[c]}"/>'
    y = max(y, 80 + len(logo) * 17) + 44
    b += prompt(y, "./contact.sh", t)
    h = y + 26
    return svg(W, h, panel(h, t) + b, "tech stack")


def badge(label, t):
    w, h = 150, 42
    b = (f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="6" fill="{t["win"]}" stroke="{t["green"]}"/>'
         f'<text x="{w/2}" y="26" font-size="14" text-anchor="middle" fill="{t["green"]}">[ {label} ]</text>')
    return svg(w, h, b, label)


def footer(t, stamp):
    h = 96
    b = panel(h, t) + prompt(42, "exit", t, "thanks for stopping by")
    x = PAD + len(f'{CFG["nick"]}@{CFG["host"]}:~$ exit  # thanks for stopping by') * 14 * CW + 4
    b += blink(f"{x:.0f}", 29, 9, 17, t["green"])
    b += (f'<text x="{PAD}" y="74" font-size="12" fill="{t["muted"]}">'
          f'last boot: {escape(stamp)} · regenerated nightly by GitHub Actions</text>')
    return svg(W, h, b, f"last boot {stamp}")


# --------------------------------------------------------------------------
# README
# --------------------------------------------------------------------------
def pic(name, alt, width=None):
    w = f' width="{width}"' if width else ""
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
            f'<source media="(prefers-color-scheme: light)" srcset="assets/{name}-light.svg">'
            f'<img alt="{escape(alt, {chr(34): "&quot;"})}" src="assets/{name}-dark.svg"{w}></picture>')


def readme(repos):
    c = CFG["contact"]
    cards = []
    for r in repos:
        o = CFG["projects"]["overrides"].get(r["name"], {})
        cards.append(f'<a href="{r["html_url"]}">{pic("card-" + r["name"].lower(), o.get("title", r["name"]), "49%")}</a>')
    card_rows = "\n".join(" ".join(cards[i:i + 2]) + "<br>" for i in range(0, len(cards), 2))
    links = []
    if c.get("email"):
        links.append(f'<a href="mailto:{c["email"]}">{pic("badge-email", "email")}</a>')
    if c.get("linkedin"):
        links.append(f'<a href="{c["linkedin"]}">{pic("badge-linkedin", "LinkedIn")}</a>')
    links.append(f'<a href="https://github.com/{CFG["user"]}">{pic("badge-github", "GitHub")}</a>')
    return f"""<!-- Generato da scripts/generate.py: modifica config.json, non questo file. -->
<div align="center">

{pic("header", CFG["name"] + " — " + CFG["taglines"][0])}

{pic("about", "about")}

{card_rows}

{pic("stack", "tech stack")}

{" ".join(links)}

{pic("footer", "thanks for stopping by")}

</div>
"""


def main():
    repos, langs = fetch()
    stamp = datetime.now(ZoneInfo(CFG.get("timezone", "UTC"))).strftime("%Y-%m-%d %H:%M %Z")
    ASSETS.mkdir(exist_ok=True)
    for old in ASSETS.glob("card-*.svg"):       # i progetti spariti non lasciano file orfani
        old.unlink()
    for name, t in THEMES.items():
        files = {
            "header": header(t), "about": about(t), "stack": stack(t, langs),
            "footer": footer(t, stamp), "badge-email": badge("email", t),
            "badge-linkedin": badge("linkedin", t), "badge-github": badge("github", t),
        }
        for r in repos:
            files["card-" + r["name"].lower()] = card(r, t)
        for base, content in files.items():
            (ASSETS / f"{base}-{name}.svg").write_text(content, encoding="utf-8")
    (ROOT / "README.md").write_text(readme(repos), encoding="utf-8")
    print(f"ok: {len(repos)} progetti, {len(langs)} linguaggi, {stamp}")


if __name__ == "__main__":
    main()
