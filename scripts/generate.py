#!/usr/bin/env python3
"""Rigenera README.md e assets/*.svg del profilo GitHub in stile terminale.

Usa solo la libreria standard. Legge config.json e l'API pubblica di GitHub
(con GITHUB_TOKEN per i repo pubblici; con PROFILE_TOKEN, se presente,
conta nel grafico anche i linguaggi dei repo privati, senza mostrarli).

    python3 scripts/generate.py
"""
import json
import os
import textwrap
import urllib.error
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
def api(url, token=None):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-readme-generator",
    })
    token = token or os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        # Il corpo della risposta di GitHub dice il perché (token scaduto, permessi...).
        detail = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"GitHub API {e.code} su {url}: {detail}") from None


def warn(msg):
    # Formato che GitHub Actions mostra come avviso giallo nel riepilogo del run.
    print(f"::warning::{msg}")


def fetch():
    user = CFG["user"]
    public = api(f"https://api.github.com/users/{user}/repos?per_page=100&type=owner")
    public = [r for r in public
              if not r["private"] and not r["archived"] and r["name"].lower() != user.lower()]

    # Schede progetto: SEMPRE e solo repo pubblici.
    pc = CFG["projects"]
    shown = [r for r in public
             if r["name"] not in pc["hide"] and (pc["include_forks"] or not r["fork"])]
    shown.sort(key=lambda r: r["pushed_at"], reverse=True)
    shown = shown[: pc["max"]]

    # Grafico linguaggi: con PROFILE_TOKEN anche i privati (solo i byte per linguaggio).
    private_token = os.environ.get("PROFILE_TOKEN") or None
    counted = public
    if private_token:
        try:
            mine = api("https://api.github.com/user/repos?per_page=100&affiliation=owner&visibility=all",
                       private_token)
            counted = [r for r in mine if r["name"].lower() != user.lower()]
            print(f"PROFILE_TOKEN ok: {len(counted)} repo contati ({sum(r['private'] for r in counted)} privati)")
        except RuntimeError as e:
            warn(f"PROFILE_TOKEN non funziona, conto solo i repo pubblici. {e}")
            private_token = None
    lc = CFG["languages"]
    totals = {}
    for r in counted:
        if r["fork"] and not lc["include_forks"]:
            continue
        try:
            langs = api(r["languages_url"], private_token)
        except RuntimeError as e:
            warn(f"salto i linguaggi di {r['name']}: {e}")
            continue
        for lang, n in langs.items():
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


def window(h, t):
    out = (f'<rect x="0.5" y="0.5" width="{W-1}" height="{h-1}" rx="10" fill="{t["win"]}" stroke="{t["line"]}"/>'
           f'<path d="M0.5 40V10.5a10 10 0 0 1 10-10h{W-21}a10 10 0 0 1 10 10V40z" '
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


def prompt_width(cmd, comment=""):
    s = f'{CFG["nick"]}@{CFG["host"]}:~$ {cmd}' + (f"  # {comment}" if comment else "")
    return len(s) * 14 * CW


def blink(x, y, w, h, color):
    return (f'<rect x="{x:.1f}" y="{y}" width="{w}" height="{h}" fill="{color}">'
            f'<animate attributeName="opacity" values="1;0" dur="1s" '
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


# Ogni sezione riceve la y da cui partire e restituisce (markup, y dopo la sezione).
def sec_whoami(y, t):
    b = prompt(y, "whoami", t)
    y += 30
    b += f'<text x="{PAD}" y="{y}" font-size="15" fill="{t["green"]}">'
    for i, ln in enumerate(THONY.split("\n")):
        b += f'<tspan x="{PAD}" y="{y + i*17}">{escape(ln)}</tspan>'
    b += "</text>"
    y += 130
    b += (f'<text x="{PAD}" y="{y}" font-size="22" font-weight="700" fill="{t["bright"]}">'
          f'{escape(CFG["name"])}<tspan font-weight="400" fill="{t["muted"]}"> aka {escape(CFG["alias"])}</tspan></text>')
    y += 34
    b += f'<text x="{PAD}" y="{y}" font-size="15" fill="{t["muted"]}">&gt;</text>'
    b += typing(PAD + 2 * 15 * CW, y, 15, CFG["taglines"], t["blue"], t["green"])
    return b, y + 48


def sec_about(y, t):
    b = prompt(y, "cat about.txt", t)
    y += 18
    n = len(CFG["about"])
    b += f'<rect x="{PAD}" y="{y}" width="2" height="{n*26}" fill="{t["line"]}"/>'
    y += 20
    for k, v in CFG["about"]:
        b += (f'<text x="{PAD+18}" y="{y}" font-size="14" fill="{t["muted"]}">{escape(k)}</text>'
              f'<text x="{PAD+168}" y="{y}" font-size="14" fill="{t["text"]}">{escape(v)}</text>')
        y += 26
    return b, y + 30


def card(repo, t, cw_):
    """Una scheda progetto, disegnata con l'origine in (0,0): la sposta chi la usa."""
    o = CFG["projects"]["overrides"].get(repo["name"], {})
    ch = 140
    chars = int((cw_ - 36) / (13 * CW))
    name = o.get("title", repo["name"])
    name = (name[:33] + "…") if len(name) > 34 else name
    desc = o.get("description") or repo["description"] or "no description yet"
    lang = o.get("language") or repo["language"] or ""
    tag = o.get("tag") or ("fork" if repo["fork"] else "repo")
    perms = "lrwxr-xr-x" if repo["fork"] else "drwxr-xr-x"
    wrapped = textwrap.wrap(desc, chars)
    if len(wrapped) > 2:
        wrapped = [wrapped[0], wrapped[1][: chars - 2] + "…"]
    b = (f'<rect x="0.5" y="0.5" width="{cw_-1}" height="{ch-1}" rx="8" fill="{t["card"]}" stroke="{t["line"]}"/>'
         f'<text x="18" y="30" font-size="12" fill="{t["muted"]}">{perms}  {escape(tag)}  {escape(lang.lower())}</text>'
         f'<text x="18" y="58" font-size="17" font-weight="700" fill="{t["green"]}">{escape(name)}/</text>')
    for i, ln in enumerate(wrapped):
        b += f'<text x="18" y="{84 + i*19}" font-size="13" fill="{t["text"]}">{escape(ln)}</text>'
    mx = 18
    if lang:
        b += f'<circle cx="{mx+5}" cy="122" r="5" fill="{LANG_COLORS.get(lang, t["muted"])}"/>'
        b += f'<text x="{mx+16}" y="126" font-size="12" fill="{t["muted"]}">{escape(lang)}</text>'
        mx += 16 + len(lang) * 12 * CW + 18
    b += f'<text x="{mx:.0f}" y="126" font-size="12" fill="{t["muted"]}">★ {repo["stargazers_count"]}</text>'
    return b, ch


def sec_projects(y, t, repos):
    b = prompt(y, "ls -l projects/", t)
    y += 20
    gap = 16
    cw_ = (W - 2 * PAD - gap) / 2
    if not repos:
        b += f'<text x="{PAD}" y="{y+16}" font-size="14" fill="{t["muted"]}">total 0</text>'
        return b, y + 56
    for i, r in enumerate(repos):
        inner, ch = card(r, t, cw_)
        x = PAD + (i % 2) * (cw_ + gap)
        yy = y + (i // 2) * (ch + gap)
        b += f'<g transform="translate({x:.1f},{yy})">{inner}</g>'
    rows = (len(repos) + 1) // 2
    return b, y + rows * (140 + gap) - gap + 46


def sec_stack(y, t, langs):
    logo = LOGOS.get(CFG.get("logo", "arch"), LOGOS["arch"]).split("\n")
    total = sum(langs.values()) or 1
    lc = CFG["languages"]
    top = [(l, n) for l, n in sorted(langs.items(), key=lambda kv: kv[1], reverse=True)
           if n / total * 100 >= lc.get("min_percent", 1)][: lc["max"]]
    b = prompt(y, "neofetch --stack", t)
    y0 = y + 36
    rx = PAD + 170
    b += f'<text x="{PAD}" y="{y0}" font-size="14" fill="{t["blue"]}">'
    for i, ln in enumerate(logo):
        b += f'<tspan x="{PAD}" y="{y0 + i*17}">{escape(ln)}</tspan>'
    b += "</text>"
    y = y0
    b += (f'<text x="{rx}" y="{y}" font-size="14" font-weight="700" fill="{t["green"]}">{CFG["nick"]}@{CFG["host"]}</text>'
          f'<text x="{rx}" y="{y+20}" font-size="14" fill="{t["muted"]}">{"-" * (len(CFG["nick"] + CFG["host"]) + 1)}</text>')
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
        b += f'<text x="{rx+120}" y="{y}" font-size="14" fill="{t["muted"]}">(no data yet)</text>'
        y += 24
    y += 6
    for k, v in CFG["stack"]:
        b += (f'<text x="{rx}" y="{y}" font-size="14" font-weight="700" fill="{t["blue"]}">{escape(k)}</text>'
              f'<text x="{rx+120}" y="{y}" font-size="14" fill="{t["text"]}">{escape(v)}</text>')
        y += 24
    b += f'<text x="{rx}" y="{y}" font-size="14" font-weight="700" fill="{t["blue"]}">colors</text>'
    for i, c in enumerate(("red", "yellow", "green", "blue", "purple", "muted")):
        b += f'<rect x="{rx+120+i*26}" y="{y-13}" width="26" height="16" fill="{t[c]}"/>'
    return b, max(y, y0 + len(logo) * 17) + 46


def sec_contact(y, t):
    c = CFG["contact"]
    b = prompt(y, "./contact.sh", t)
    y += 30
    rows = []
    if c.get("email"):
        rows.append(("email", c["email"]))
    if c.get("linkedin"):
        rows.append(("linkedin", c["linkedin"].replace("https://www.", "").rstrip("/")))
    rows.append(("github", f'github.com/{CFG["user"]}'))
    for k, v in rows:
        b += (f'<text x="{PAD}" y="{y}" font-size="14" fill="{t["muted"]}">{escape(k)}</text>'
              f'<text x="{PAD+150}" y="{y}" font-size="14" fill="{t["blue"]}">{escape(v)}</text>')
        y += 24
    b += f'<text x="{PAD}" y="{y+4}" font-size="13" fill="{t["muted"]}"># clickable links right below ↓</text>'
    return b, y + 50


def sec_exit(y, t, stamp):
    b = prompt(y, "exit", t, "thanks for stopping by")
    b += blink(PAD + prompt_width("exit", "thanks for stopping by") + 4, y - 13, 9, 17, t["green"])
    y += 32
    b += (f'<text x="{PAD}" y="{y}" font-size="12" fill="{t["muted"]}">'
          f'last boot: {escape(stamp)} · regenerated nightly by GitHub Actions</text>')
    return b, y + 30


def terminal(t, repos, langs, stamp):
    y, body = 76, ""
    for part in (lambda y: sec_whoami(y, t), lambda y: sec_about(y, t),
                 lambda y: sec_projects(y, t, repos), lambda y: sec_stack(y, t, langs),
                 lambda y: sec_contact(y, t), lambda y: sec_exit(y, t, stamp)):
        b, y = part(y)
        body += b
    return svg(W, y, window(y, t) + body, f'{CFG["name"]} — terminal profile')


def badge(label, t):
    w, h = badge_size(label)
    b = (f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="6" fill="{t["win"]}" stroke="{t["green"]}"/>'
         f'<text x="{w/2}" y="23" font-size="14" text-anchor="middle" fill="{t["green"]}">[ {escape(label)} ]</text>')
    return svg(w, h, b, label)


def badge_size(label):
    return round((len(label) + 4) * 14 * CW + 28), 36


# --------------------------------------------------------------------------
# README
# --------------------------------------------------------------------------
def slug(s):
    return "".join(ch if ch.isalnum() else "-" for ch in s.lower()).strip("-")


def pic(name, alt, width=None):
    w = f' width="{width}"' if width else ""
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
            f'<source media="(prefers-color-scheme: light)" srcset="assets/{name}-light.svg">'
            f'<img alt="{escape(alt, {chr(34): "&quot;"})}" src="assets/{name}-dark.svg"{w}></picture>')


def links(repos):
    """[(nome file badge, etichetta, url)] per la riga di link sotto il terminale."""
    out = []
    for r in repos:
        title = CFG["projects"]["overrides"].get(r["name"], {}).get("title", r["name"])
        out.append(("badge-cd-" + slug(r["name"]), f"cd {title}", r["html_url"]))
    c = CFG["contact"]
    if c.get("email"):
        out.append(("badge-email", "email", f'mailto:{c["email"]}'))
    if c.get("linkedin"):
        out.append(("badge-linkedin", "linkedin", c["linkedin"]))
    out.append(("badge-github", "github", f'https://github.com/{CFG["user"]}'))
    return out


def readme(repos):
    row = " ".join(f'<a href="{url}">{pic(name, label, badge_size(label)[0])}</a>'
                   for name, label, url in links(repos))
    return f"""<!-- Generato da scripts/generate.py: modifica config.json, non questo file. -->
<div align="center">

{pic("terminal", CFG["name"] + " — " + CFG["taglines"][0])}

{row}

</div>
"""


def main():
    repos, langs = fetch()
    stamp = datetime.now(ZoneInfo(CFG.get("timezone", "UTC"))).strftime("%Y-%m-%d %H:%M %Z")
    ASSETS.mkdir(exist_ok=True)
    for old in ASSETS.glob("*.svg"):            # niente file orfani di progetti spariti
        old.unlink()
    for name, t in THEMES.items():
        files = {"terminal": terminal(t, repos, langs, stamp)}
        for base, label, _ in links(repos):
            files[base] = badge(label, t)
        for base, content in files.items():
            (ASSETS / f"{base}-{name}.svg").write_text(content, encoding="utf-8")
    (ROOT / "README.md").write_text(readme(repos), encoding="utf-8")
    print(f"ok: {len(repos)} progetti, {len(langs)} linguaggi, {stamp}")


if __name__ == "__main__":
    main()
