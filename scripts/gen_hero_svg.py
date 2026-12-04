"""Generate docs/images/opm-hero.svg, the animation under the tagline on the home page.

Usage: python scripts/gen_hero_svg.py docs/images/opm-hero.svg

It shows what the intro paragraph says: TEI, DocBook or JATS go into opm,
and HTML, PDF, EPUB, Word, Markdown or a whole website come out. Portrait
layout (sources on top, outputs below) for the right half of the hero.
Pure CSS animation, so it plays inside a plain <img>.
Palette and drawing style follow gen_overview_svg.py.
"""
import sys
from html import escape as esc

ORANGE = "#F5A623"
INK = "#ECECF1"
MUTED = "#9A9BB0"
PANEL = "#2A2C38"
LINE = "#3B3E4E"
BG = "#21222C"
BLUE = "#8EC5FF"
GREEN = "#B5E08A"

W, H = 520, 606
STEP = 0.9           # seconds each output is shown
SLOT = 6 * STEP      # one source, all six outputs in turn
LOOP = 3 * SLOT      # three sources

kf = []
_n = [0]


def pct(t):
    return round(max(0.0, min(LOOP, t)) / LOOP * 100, 3)


def blink(t0, t1, fade=0.3):
    """class that is visible from t0 to t1 within the loop, hidden otherwise."""
    _n[0] += 1
    name = f"opmh-a{_n[0]}"
    steps = [(0, 0)]
    if t0 > 0:
        steps.append((pct(t0), 0))
    steps += [(pct(t0 + fade), 1), (pct(t1 - fade), 1), (pct(t1), 0), (100, 0)]
    body = "".join(f"{p}%{{opacity:{o}}}" for p, o in steps)
    kf.append(f"@keyframes {name}{{{body}}}.{name}{{animation:{name} {LOOP}s linear infinite}}")
    return name


def rect(x, y, w, h, rx=6, fill=PANEL, stroke=None, sw=1, cls=""):
    s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
    c = f' class="{cls}"' if cls else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"{s}{c}/>'


def text(x, y, s, size=13, fill=INK, weight=400, anchor="start", mono=False, raw=False):
    cls = ' class="opmh-mono"' if mono else ""
    content = s if raw else esc(s)
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}"{cls}>{content}</text>')


def bars(x, y, widths, gap=8, h=3, fill="#555869"):
    return "".join(rect(x, y + i * gap, w, h, rx=1.5, fill=fill) for i, w in enumerate(widths))


def sheet(x, y, w, h, fill=PANEL, stroke=LINE, fold=10):
    return (f'<path d="M{x} {y+4} q0 -4 4 -4 H{x+w-fold} L{x+w} {y+fold} V{y+h-4} q0 4 -4 4 H{x+4} '
            f'q-4 0 -4 -4 Z" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>'
            f'<path d="M{x+w-fold} {y} V{y+fold} H{x+w}" fill="none" stroke="{stroke}" stroke-width="1.2"/>')


def tag(name, attr=None, val=None):
    s = f'<tspan fill="{ORANGE}">&lt;{name}</tspan>'
    if attr:
        s += f' <tspan fill="{BLUE}">{attr}</tspan>=<tspan fill="{GREEN}">"{val}"</tspan>'
    return s + f'<tspan fill="{ORANGE}">&gt;</tspan>'


parts = []
add = parts.append

add(rect(0, 0, W, H, rx=20, fill=BG))
add('<defs><radialGradient id="opmh-glow"><stop offset="0" stop-color="#F5A623" stop-opacity=".45"/>'
    '<stop offset="1" stop-color="#F5A623" stop-opacity="0"/></radialGradient></defs>')

# ---------------------------------------------------------------- sources
CX, CY = W / 2, 232        # centre of the opm tile
SX0, SW_, SH, SG = 24, 148, 70, 14
sources = [
    ("TEI", tag("text")),
    ("DocBook", tag("section")),
    ("JATS", tag("article-title")),
]
for i, (label, code) in enumerate(sources):
    x, y = SX0 + i * (SW_ + SG), 24
    on = blink(i * SLOT, (i + 1) * SLOT)
    add(sheet(x, y, SW_, SH))
    add(f'<path class="{on}" d="M{x} {y+4} q0 -4 4 -4 H{x+SW_-10} L{x+SW_} {y+10} V{y+SH-4} q0 4 -4 4 H{x+4} '
        f'q-4 0 -4 -4 Z" fill="none" stroke="{ORANGE}" stroke-width="2"/>')
    add(text(x + 14, y + 26, label, size=13, weight=700))
    add(text(x + 14, y + 50, code, size=10.5, mono=True, raw=True))
    sx = x + SW_ / 2
    path = f"M{sx} {y+SH} C{sx} {y+SH+60} {CX} {CY-110} {CX} {CY-50}"
    add(f'<path d="{path}" fill="none" stroke="{LINE}" stroke-width="2"/>')
    add(f'<g class="{on}"><path class="opmh-flow" d="{path}" fill="none" stroke="{ORANGE}" stroke-width="2"/></g>')

# ---------------------------------------------------------------- opm core
add(f'<circle class="opmh-pulse" cx="{CX}" cy="{CY}" r="86" fill="url(#opmh-glow)"/>')
s = 1.45
add(f'<g transform="translate({CX-32*s},{CY-32*s}) scale({s})">'
    '<rect x="2" y="2" width="60" height="60" rx="14" fill="#2F3140" stroke="#F5A623" stroke-opacity=".6" stroke-width="1"/>'
    f'<path d="M28 17 L15 32 L28 47" fill="none" stroke="{ORANGE}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'
    f'<rect x="34" y="20" width="17" height="4.6" rx="2.3" fill="{INK}"/>'
    f'<rect x="34" y="29.7" width="17" height="4.6" rx="2.3" fill="{ORANGE}"/>'
    f'<rect x="34" y="39.4" width="11" height="4.6" rx="2.3" fill="{INK}"/></g>')
add(text(CX + 60, CY + 6, "opm", size=15, weight=700))


# ---------------------------------------------------------------- outputs
def html_icon(x, y):
    return (rect(x, y, 70, 50, rx=4, fill="#343747") + rect(x, y, 70, 10, rx=4, fill="#3E4153")
            + "".join(f'<circle cx="{x+6+i*6}" cy="{y+5}" r="1.6" fill="{c}"/>' for i, c in enumerate([ORANGE, MUTED, MUTED]))
            + rect(x + 6, y + 16, 50, 5, rx=2.5, fill=ORANGE) + bars(x + 6, y + 26, [56, 48, 52, 30], gap=6, h=2.5))


def pdf_icon(x, y):
    return (sheet(x + 14, y - 4, 44, 58, fill=INK, stroke=INK, fold=8)
            + rect(x + 20, y + 6, 26, 4, rx=2, fill=BG) + bars(x + 20, y + 16, [32, 28, 32, 22], gap=6, h=2.5, fill=MUTED)
            + rect(x + 36, y + 40, 26, 13, rx=6.5, fill="#E0533D")
            + text(x + 49, y + 50, "PDF", size=8, fill="#fff", weight=700, anchor="middle"))


def epub_icon(x, y):
    return (rect(x + 16, y - 6, 40, 62, rx=7, fill="#343747", stroke="#555869")
            + rect(x + 21, y, 30, 44, rx=2, fill=INK) + bars(x + 24, y + 5, [24, 20, 24, 16, 22], gap=7, h=2.5, fill=MUTED)
            + f'<circle cx="{x+36}" cy="{y+50}" r="2.5" fill="#555869"/>')


def word_icon(x, y):
    return (sheet(x + 22, y - 4, 44, 58, fill=INK, stroke=INK, fold=8)
            + bars(x + 32, y + 6, [28, 24, 28, 20, 26, 22], gap=7, h=2.5, fill=MUTED)
            + rect(x + 8, y + 14, 24, 24, rx=4, fill="#2B6CD4")
            + text(x + 20, y + 31, "W", size=14, fill="#fff", weight=800, anchor="middle"))


def md_icon(x, y):
    return (rect(x - 4, y - 2, 78, 54, rx=5, fill="#343747")
            + text(x + 3, y + 13, "# Letter", size=9.5, fill=ORANGE, mono=True)
            + text(x + 3, y + 28, "**Serafin**", size=9, fill=INK, mono=True)
            + text(x + 3, y + 43, "note[^1]", size=9, fill=MUTED, mono=True))


def site_icon(x, y):
    out = ""
    for k in (2, 1):
        out += rect(x + k * 6, y - k * 5, 66, 50, rx=4, fill="#2F3140", stroke="#555869", sw=0.8)
    out += (rect(x, y, 66, 50, rx=4, fill="#343747", stroke="#555869", sw=0.8)
            + rect(x, y, 66, 10, rx=4, fill="#3E4153")
            + rect(x + 5, y + 15, 14, 30, rx=2, fill="#3E4153")
            + rect(x + 24, y + 16, 34, 4, rx=2, fill=ORANGE) + bars(x + 24, y + 25, [36, 30, 34, 24], gap=5.5, h=2.5))
    return out


outs = [("HTML", html_icon), ("PDF", pdf_icon), ("EPUB", epub_icon),
        ("Word", word_icon), ("Markdown", md_icon), ("Website", site_icon)]
# three columns, two rows; lines to the bottom row pass behind the upper tiles
OX0, OW, OH, OG = 24, 148, 110, 14
rows_y = [348, 348 + OH + 14]
trunk = CY + 50


def place(i):
    col, row = i % 3, i // 3
    return OX0 + col * (OW + OG), rows_y[row]


def branch(i):
    x, y = place(i)
    tx = x + OW / 2
    return f"M{CX} {trunk} C{CX} {trunk+50} {tx} {rows_y[0]-60} {tx} {rows_y[0]} V{y}"


def active(i):
    """classes for output i: on while it is being generated, once per source"""
    return [blink(k * SLOT + i * STEP, k * SLOT + (i + 1) * STEP, fade=0.15) for k in range(3)]


for i in range(len(outs)):
    add(f'<path d="{branch(i)}" fill="none" stroke="{LINE}" stroke-width="2"/>')
# the orange flow follows the output being generated
for i in range(len(outs)):
    for on in active(i):
        add(f'<g class="{on}"><path class="opmh-flow" d="{branch(i)}" fill="none" stroke="{ORANGE}" stroke-width="2"/></g>')
for i, (label, icon) in enumerate(outs):
    x, y = place(i)
    add(rect(x, y, OW, OH, rx=10, fill=PANEL, stroke=LINE))
    add(icon(x + (OW - 70) / 2, y + 20))
    add(text(x + OW / 2, y + OH - 12, label, size=12, weight=700, anchor="middle"))
    for on in active(i):
        add(rect(x, y, OW, OH, rx=10, fill="none", stroke=ORANGE, sw=2, cls=on))

style = (
    "<style>"
    '.opm-hero text{font-family:Inter,"Segoe UI",Roboto,system-ui,-apple-system,sans-serif}'
    '.opm-hero .opmh-mono{font-family:"JetBrains Mono","SFMono-Regular",Menlo,Consolas,ui-monospace,monospace}'
    ".opm-hero .opmh-flow{stroke-dasharray:5 7;animation:opmh-flow 1.1s linear infinite}"
    "@keyframes opmh-flow{to{stroke-dashoffset:-24}}"
    ".opm-hero .opmh-pulse{transform-box:fill-box;transform-origin:center;animation:opmh-pulse 4s ease-in-out infinite}"
    "@keyframes opmh-pulse{0%,100%{opacity:.55;transform:scale(.92)}50%{opacity:1;transform:scale(1.05)}}"
    + "".join(kf)
    + "@media (prefers-reduced-motion:reduce){.opm-hero *{animation:none!important}}"
    "</style>"
)

title = "From XML to every format"
desc = ("TEI, DocBook and JATS documents go into opm. "
        "Out come HTML, PDF, EPUB, Word, Markdown and complete websites.")
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" class="opm-hero" role="img" '
       f'aria-labelledby="opmh-title opmh-desc"><title id="opmh-title">{esc(title)}</title>'
       f'<desc id="opmh-desc">{esc(desc)}</desc>{style}{"".join(parts)}</svg>\n')

out = sys.argv[1] if len(sys.argv) > 1 else "docs/images/opm-hero.svg"
with open(out, "w", encoding="utf-8") as f:
    f.write(svg)
print(f"wrote {out} ({len(svg)} bytes)")
