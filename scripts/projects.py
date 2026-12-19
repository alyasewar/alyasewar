"""Render the "a few things i've built" section (assets/built.svg).

One static image in the poster's paper style: hand-underlined heading, ruled
rows, halftone thumbnails, language on the right, flower strip with tape.
Paper, flower and tape are cropped from assets/poster-paper.jpg.
Repo links live in the README under the image.
Edit PROJECTS and run:  python3 scripts/projects.py
"""
from __future__ import annotations

import base64
import io
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / 'assets'
INK = '#1c1c1a'
PAPER = '#f4f3ee'
SANS = "'Helvetica Neue',Helvetica,Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif"

PROJECTS = [
    {'name': 'OBS Input Visualizer', 'lang': 'C++', 'thumb': 'gamepad',
     'desc': ['Live controller, keyboard, and mouse', 'overlays for OBS on macOS.']},
    {'name': 'Etsy Image Puller', 'lang': 'Python', 'thumb': 'film',
     'desc': ['Preview, select, and download', 'listing images as a ZIP.']},
    {'name': 'PM Website', 'lang': 'HTML &#183; CSS &#183; JS', 'thumb': 'browser',
     'desc': ['Project website demo.', 'Archived, with a live preview.']},
]
FOOTER = 'alyasewar &#183; build something useful, make it feel good.'

W = 780
TOP, ROW = 150, 132
X0, X1, TX = 44, 556, 164
H = TOP + ROW * len(PROJECTS) + 74
# Right edge of the template (paper sliver + tape end + flower), in template pixels
EDGE_X0, PAPER_EDGE_X = 1556, 1556
STRIP_X = 600 - (PAPER_EDGE_X - EDGE_X0) // 2   # where that crop starts on the canvas


def _jpeg(im: Image.Image, q=76) -> str:
    buf = io.BytesIO()
    im.convert('RGB').save(buf, 'JPEG', quality=q, optimize=True, progressive=True)
    return base64.b64encode(buf.getvalue()).decode()


def _t(x, y, s, size, w=400, op=.94, extra=''):
    return (f'<text x="{x}" y="{y}" font-family="{SANS}" font-size="{size}" font-weight="{w}" '
            f'fill="{INK}" fill-opacity="{op}" {extra}>{s}</text>')


def _ht(name, r, color=INK):
    return (f'<pattern id="{name}" width="2.4" height="2.4" patternUnits="userSpaceOnUse" '
            f'patternTransform="rotate(45)"><circle cx="1.2" cy="1.2" r="{r}" fill="{color}"/></pattern>')


DEFS = f'''
<filter id="ink" x="-2%" y="-2%" width="104%" height="104%" color-interpolation-filters="sRGB">
 <feTurbulence type="fractalNoise" baseFrequency="1.1" numOctaves="2" seed="3" result="n"/>
 <feColorMatrix in="n" type="matrix" result="m" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.0 1.55"/>
 <feComposite in="SourceGraphic" in2="m" operator="in" result="s"/>
 <feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="1" seed="8" result="w"/>
 <feDisplacementMap in="s" in2="w" scale=".7" xChannelSelector="R" yChannelSelector="G" result="d"/>
 <feGaussianBlur in="d" stdDeviation=".1"/>
</filter>
{_ht("ht1", .42)}{_ht("ht2", .78)}{_ht("ht3", 1.08)}{_ht("ht0", .5, PAPER)}'''


# ----------------------------------------------------------- thumbnails ----
# Each draws in a 96 x 96 box at the origin.
def thumb_gamepad():
    s = f'stroke="{INK}" stroke-width="1.3" stroke-linejoin="round"'
    return ''.join([
        '<rect width="96" height="96" fill="url(#ht1)"/>',
        f'<path fill="{INK}" d="M17 34 C18 26 26 23 33 25 L39 27 H57 L63 25 C70 23 78 26 79 34 '
        f'L84 58 C86 70 75 75 68 67 L62 60 H34 L28 67 C21 75 10 70 12 58 Z"/>',
        f'<path fill="url(#ht0)" d="M22 32 C24 28 30 27 34 29 L36 30 C30 31 25 34 23 40 Z"/>',
        f'<path fill="{PAPER}" d="M27 37h5v6h6v5h-6v6h-5v-6h-6v-5h6z"/>',
        *[f'<circle cx="{cx}" cy="{cy}" r="3.1" fill="{PAPER}"/>'
          for cx, cy in ((67, 36), (73, 42), (67, 48), (61, 42))],
        f'<circle cx="40" cy="55" r="5.6" fill="{PAPER}"/><circle cx="40" cy="55" r="3" fill="{INK}"/>',
        f'<circle cx="56" cy="55" r="5.6" fill="{PAPER}"/><circle cx="56" cy="55" r="3" fill="{INK}"/>',
        # isometric keycap overlapping the controller
        f'<path fill="{PAPER}" {s} d="M54 70 L71 61 L89 70 L72 79 Z"/>',
        f'<path fill="url(#ht2)" {s} d="M54 70 L72 79 L72 92 L54 83 Z"/>',
        f'<path fill="url(#ht3)" {s} d="M72 79 L89 70 L89 83 L72 92 Z"/>',
        f'<path fill="url(#ht1)" d="M59 70 L71 64 L84 70 L72 76 Z"/>',
        f'<path d="M67 70.5 q4 -3.5 8 -.5 m-1.6 -2.2 l1.6 2.2 l-2.6 .6" fill="none" stroke="{INK}" '
        f'stroke-width="1.4" stroke-linecap="round"/>',
    ])


def _frame(x, y, w, h, seed):
    if seed % 2:
        hill = f'M{x} {y+h*.75} q{w*.25} {-h*.45} {w*.5} {-h*.2} t{w*.5} {-h*.15} V{y+h} H{x} Z'
    else:
        hill = f'M{x} {y+h*.8} l{w*.35} {-h*.5} l{w*.25} {h*.3} l{w*.4} {-h*.2} V{y+h} H{x} Z'
    tree = (f'<path fill="{INK}" d="M{x+w*.7} {y+h} v{-h*.3} h{-w*.14} l{w*.14} {-h*.4} '
            f'l{w*.14} {h*.4} h{-w*.14} Z"/>' if seed % 3 == 0 else '')
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{PAPER}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="url(#ht1)"/>'
            f'<path d="{hill}" fill="url(#ht3)"/>{tree}')


def _strip(y):
    o = [f'<rect x="-14" y="{y}" width="126" height="32" fill="{INK}"/>']
    for k in range(17):
        for yy in (y + 2.5, y + 26.5):
            o.append(f'<rect x="{-12 + k * 7.4:.1f}" y="{yy}" width="3.6" height="3" rx=".6" fill="{PAPER}"/>')
    for k in range(5):
        o.append(_frame(-10 + k * 25, y + 8, 21, 16, k + y))
    return ''.join(o)


def thumb_film():
    return ''.join([
        '<clipPath id="fc"><rect width="96" height="96"/></clipPath><g clip-path="url(#fc)">',
        '<rect width="96" height="96" fill="url(#ht2)"/>',
        _frame(0, 0, 96, 96, 4),
        f'<g transform="rotate(-9 48 30)">{_strip(14)}</g>',
        f'<g transform="rotate(6 48 70)">{_strip(56)}</g>',
        '</g>',
    ])


def thumb_browser():
    s = f'stroke="{INK}" stroke-width="1.5" fill="{PAPER}"'
    return ''.join([
        '<clipPath id="bc"><rect width="96" height="96"/></clipPath><g clip-path="url(#bc)">',
        '<rect width="96" height="96" fill="url(#ht1)"/>',
        f'<rect x="8" y="10" width="100" height="100" rx="5" {s}/>',
        f'<rect x="8" y="10" width="100" height="14" rx="5" fill="url(#ht2)" stroke="{INK}" stroke-width="1.5"/>',
        *[f'<circle cx="{17 + k * 7}" cy="17" r="2.3" fill="{PAPER}" stroke="{INK}" stroke-width="1.1"/>' for k in range(3)],
        f'<rect x="15" y="31" width="44" height="30" {s}/>',
        '<rect x="15" y="31" width="44" height="30" fill="url(#ht1)"/>',
        f'<rect x="65" y="31" width="40" height="13" {s}/>',
        f'<rect x="65" y="48" width="40" height="13" {s}/>',
        *[f'<rect x="{15 + k * 31}" y="67" width="26" height="40" {s}/>' for k in range(3)],
        '<rect x="15" y="67" width="26" height="40" fill="url(#ht1)"/>',
        '</g>',
    ])


THUMBS = {'gamepad': thumb_gamepad, 'film': thumb_film, 'browser': thumb_browser}


# --------------------------------------------------------------- render ----
def render() -> str:
    tpl = Image.open(ASSETS / 'poster-paper.jpg')
    tw, th = tpl.size
    paper = _jpeg(tpl.crop((100, 1180, 1440, 1400)).resize((STRIP_X * 2 + 40, H * 2)), 74)
    sw = tw - EDGE_X0
    sh = min(th, round(sw * H / (W - STRIP_X)))
    strip = _jpeg(tpl.crop((EDGE_X0, th - sh, tw, th)), 76)

    b = [f'<defs>{DEFS}</defs>',
         f'<image href="data:image/jpeg;base64,{paper}" x="0" y="0" width="{STRIP_X + 20}" height="{H}" preserveAspectRatio="none"/>',
         f'<image href="data:image/jpeg;base64,{strip}" x="{STRIP_X}" y="0" width="{W - STRIP_X}" height="{H}" preserveAspectRatio="none"/>',
         '<g style="mix-blend-mode:multiply" filter="url(#ink)">',
         _t(X0, 86, 'a few things i&#8217;ve built', 36, 700, .95, 'letter-spacing="-1"'),
         f'<path d="M{X0} 108 C{X0 + 80} 103 {X0 + 200} 100 {X0 + 300} 101 C{X0 + 330} 101 {X0 + 350} 103 {X0 + 366} 105 '
         f'm-7 -4 l7 4 l-8 2" fill="none" stroke="{INK}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>']
    rule = f'stroke="{INK}" stroke-opacity=".8" stroke-width="1.2"'
    for i, p in enumerate(PROJECTS):
        y = TOP + i * ROW
        b.append(f'<line x1="{X0}" y1="{y}" x2="{X1}" y2="{y}" {rule}/>')
        b.append(f'<g transform="translate({X0} {y + 18})">{THUMBS[p["thumb"]]()}</g>')
        b.append(_t(TX, y + 52, p['name'], 24, 600, .95, 'letter-spacing="-.4"'))
        b.append(_t(X1, y + 52, p['lang'], 16, 400, .85, 'text-anchor="end"'))
        for k, line in enumerate(p['desc']):
            b.append(_t(TX, y + 82 + k * 23, line, 18.5, 400, .9, 'letter-spacing="-.2"'))
    b.append(_t(X0, H - 32, FOOTER, 15.5, 400, .88))
    b.append('</g>')
    label = '; '.join(f'{p["name"]}: {" ".join(p["desc"])}' for p in PROJECTS)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'role="img" aria-label="a few things I have built. {label}">'
            f'<title>a few things i&#8217;ve built</title>{"".join(b)}</svg>\n')


if __name__ == '__main__':
    (ASSETS / 'built.svg').write_text(render())
