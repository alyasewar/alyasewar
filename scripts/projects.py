"""Render the "things I've built" paper cards (assets/built-*.svg).

Each project is its own SVG so the README can wrap it in a link (images inside
SVGs are not clickable on GitHub). Paper and the flower strip are cropped from
assets/poster-paper.jpg so the cards match the poster header.
Static content: edit PROJECTS and run  python3 scripts/projects.py
"""
from __future__ import annotations

import base64
import io
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / 'assets'
W, H = 720, 250
PAPER_W = 604
INK = '#1a1a18'
RED = '#c4372c'
SANS = "'Helvetica Neue',Helvetica,Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif"

PROJECTS = [
    {'slug': 'obs', 'repo': 'obs-gamepad-view', 'name': 'OBS Input Visualizer',
     'desc': ['Live controller, keyboard &amp; mouse', 'overlays for OBS on macOS.'],
     'tags': 'C++ &#183; macOS &#183; OBS', 'art': 'gamepad', 'strip_y': 60},
    {'slug': 'etsy', 'repo': 'etsy-image-downloader', 'name': 'Etsy Image Puller',
     'desc': ['Preview, select, and download', 'listing images as a ZIP.'],
     'tags': 'Python', 'art': 'grid', 'strip_y': 420},
    {'slug': 'pm', 'repo': 'pm-website', 'name': 'PM Website',
     'desc': ['A project website demo,', 'with a live preview.'],
     'tags': 'HTML &#183; CSS &#183; JavaScript &#183; archived', 'art': 'browser', 'strip_y': 800},
]


def _jpeg(im: Image.Image, q=78) -> str:
    buf = io.BytesIO()
    im.convert('RGB').save(buf, 'JPEG', quality=q, optimize=True, progressive=True)
    return base64.b64encode(buf.getvalue()).decode()


def _t(x, y, s, size, w=400, op=.95, extra='', fill=INK):
    return (f'<text x="{x}" y="{y}" font-family="{SANS}" font-size="{size}" font-weight="{w}" '
            f'fill="{fill}" fill-opacity="{op}" {extra}>{s}</text>')


INK_FILTER = '''<filter id="ink" x="-3%" y="-3%" width="106%" height="106%" color-interpolation-filters="sRGB">
 <feTurbulence type="fractalNoise" baseFrequency="1.1" numOctaves="2" seed="3" result="n"/>
 <feColorMatrix in="n" type="matrix" result="m" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.1 1.6"/>
 <feComposite in="SourceGraphic" in2="m" operator="in" result="s"/>
 <feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="1" seed="8" result="w"/>
 <feDisplacementMap in="s" in2="w" scale=".8" xChannelSelector="R" yChannelSelector="G" result="d"/>
 <feGaussianBlur in="d" stdDeviation=".12"/>
</filter>
<filter id="stamp" x="-10%" y="-20%" width="120%" height="140%">
 <feTurbulence type="fractalNoise" baseFrequency=".35" numOctaves="3" seed="11" result="n"/>
 <feColorMatrix in="n" type="matrix" result="m" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -2.4 1.9"/>
 <feComposite in="SourceGraphic" in2="m" operator="in"/>
</filter>'''


def art_gamepad(x, y):
    s = f'stroke="{INK}" stroke-width="1.7" fill="none" stroke-linecap="round" stroke-linejoin="round"'
    o = [f'<path {s} d="M{x+22} {y+40} C{x+8} {y+40} {x} {y+60} {x+4} {y+96} C{x+8} {y+128} {x+30} {y+132} {x+44} {y+110} '
         f'L{x+56} {y+94} H{x+124} L{x+136} {y+110} C{x+150} {y+132} {x+172} {y+128} {x+176} {y+96} '
         f'C{x+180} {y+60} {x+172} {y+40} {x+158} {y+40} Z"/>',
         # d-pad
         f'<path fill="{INK}" d="M{x+34} {y+58}h8v10h10v8h-10v10h-8v-10h-10v-8h10z"/>']
    for dx, dy in ((0, -11), (11, 0), (0, 11), (-11, 0)):
        o.append(f'<circle cx="{x+144+dx}" cy="{y+70+dy}" r="4.6" fill="{INK}"/>')
    o += [f'<circle cx="{x+70}" cy="{y+96}" r="10" {s}/>', f'<circle cx="{x+110}" cy="{y+96}" r="10" {s}/>',
          f'<circle cx="{x+70}" cy="{y+96}" r="3" fill="{INK}"/>', f'<circle cx="{x+110}" cy="{y+96}" r="3" fill="{INK}"/>']
    # live "pressed" ring on one button + signal lines
    o.append(f'<circle class="pulse" cx="{x+155}" cy="{y+70}" r="8" fill="none" stroke="{RED}" stroke-width="1.6"/>')
    o.append(f'<path {s} d="M{x+90} {y+30} v-14 M{x+76} {y+33} l-6 -12 M{x+104} {y+33} l6 -12"/>')
    return ''.join(o)


def art_grid(x, y):
    s = f'stroke="{INK}" stroke-width="1.5" fill="none" stroke-linejoin="round"'
    o = []
    picks = {0, 2, 4}
    for i in range(6):
        cx, cy = x + (i % 3) * 52, y + 18 + (i // 3) * 48
        o.append(f'<rect x="{cx}" y="{cy}" width="44" height="38" {s}/>')
        o.append(f'<path {s} d="M{cx+4} {cy+33} l12 -13 l9 9 l6 -6 l10 10"/>')
        o.append(f'<circle cx="{cx+32}" cy="{cy+11}" r="3.4" fill="{INK}"/>')
        bx, by = cx + 34, cy - 6
        if i in picks:
            o.append(f'<rect x="{bx}" y="{by}" width="13" height="13" fill="{INK}"/>'
                     f'<path d="M{bx+3} {by+6.5} l3 3 l5 -6" stroke="#f4f3ee" stroke-width="1.8" fill="none"/>')
        else:
            o.append(f'<rect x="{bx}" y="{by}" width="13" height="13" fill="#f4f3ee" stroke="{INK}" stroke-width="1.3"/>')
    # arrow to zip
    o.append(f'<path {s} d="M{x+168} {y+62} h18 m-6 -6 l6 6 l-6 6"/>')
    zx, zy = x + 194, y + 34
    o.append(f'<path {s} d="M{zx} {zy} h26 l10 10 v40 h-36 z M{zx+26} {zy} v10 h10"/>')
    for k in range(5):
        o.append(f'<rect x="{zx+14}" y="{zy+8+k*7}" width="6" height="4" fill="{INK}"/>')
    o.append(_t(zx + 18, zy + 66, 'ZIP', 11, 700, .9, 'text-anchor="middle" letter-spacing="1"'))
    return ''.join(o)


def art_browser(x, y):
    s = f'stroke="{INK}" stroke-width="1.6" fill="none" stroke-linejoin="round"'
    o = [f'<rect x="{x}" y="{y+18}" width="200" height="132" rx="6" {s}/>',
         f'<line x1="{x}" y1="{y+40}" x2="{x+200}" y2="{y+40}" stroke="{INK}" stroke-width="1.4"/>']
    for k in range(3):
        o.append(f'<circle cx="{x+14+k*12}" cy="{y+29}" r="3.4" fill="{INK}"/>')
    o.append(f'<rect x="{x+60}" y="{y+24}" width="120" height="10" rx="5" {s}/>')
    o.append(f'<rect x="{x+14}" y="{y+54}" width="172" height="40" fill="{INK}" fill-opacity=".85"/>')
    for k, w in enumerate((150, 120, 136)):
        o.append(f'<rect x="{x+14}" y="{y+104+k*12}" width="{w}" height="5" fill="{INK}" fill-opacity=".7"/>')
    stamp = (f'<g filter="url(#stamp)" transform="rotate(-11 {x+120} {y+86})">'
             f'<rect x="{x+56}" y="{y+66}" width="130" height="40" rx="4" fill="none" stroke="{RED}" stroke-width="3"/>'
             f'<text x="{x+121}" y="{y+93}" font-family="{SANS}" font-size="18" font-weight="800" fill="{RED}" '
             f'text-anchor="middle" letter-spacing="2">ARCHIVED</text></g>')
    return ''.join(o), stamp


def card(p, idx, paper_b64, template: Image.Image) -> str:
    strip = template.crop((1536, p['strip_y'] * 2, 1790, p['strip_y'] * 2 + H * 2))
    strip_b64 = _jpeg(strip, 74)
    b = [f'<defs>{INK_FILTER}<clipPath id="cut"><rect width="{W}" height="{H}" rx="3"/></clipPath></defs>',
         '<g clip-path="url(#cut)">',
         f'<image href="data:image/jpeg;base64,{paper_b64}" x="0" y="0" width="{PAPER_W}" height="{H}" preserveAspectRatio="none"/>',
         f'<image href="data:image/jpeg;base64,{strip_b64}" x="{PAPER_W}" y="0" width="{W-PAPER_W}" height="{H}" preserveAspectRatio="none"/>',
         f'<line x1="{PAPER_W}" y1="0" x2="{PAPER_W}" y2="{H}" stroke="#000" stroke-opacity=".12"/>',
         # vellum tape across the seam
         f'<rect x="{PAPER_W-46}" y="-4" width="92" height="56" fill="#efeee6" fill-opacity=".55" '
         f'transform="rotate({(-4, 3, -2)[idx]} {PAPER_W} 24)"/>',
         '<g style="mix-blend-mode:multiply" filter="url(#ink)">']
    b.append(_t(44, 56, f'{idx + 1:02d}', 15, 500, .55, 'letter-spacing="1"'))
    b.append(f'<line x1="72" y1="51" x2="110" y2="51" stroke="{INK}" stroke-opacity=".45"/>')
    b.append(_t(42, 102, p['name'], 40, 700, .95, 'letter-spacing="-1.3"'))
    for i, line in enumerate(p['desc']):
        b.append(_t(44, 140 + i * 27, line, 21, 400, .9, 'letter-spacing="-.3"'))
    b.append(_t(44, 220, p['tags'].upper(), 13.5, 500, .66, 'letter-spacing="1.2"'))
    b.append(_t(PAPER_W - 28, 220, f'open repo &#8599;', 15, 500, .82, 'text-anchor="end"'))
    b.append(f'<line x1="{PAPER_W-118}" y1="226" x2="{PAPER_W-28}" y2="226" stroke="{INK}" stroke-opacity=".6"/>')
    stamp = ''
    if p['art'] == 'gamepad':
        b.append(f'<g transform="translate(454 100) scale(.64)">{art_gamepad(0, 0)}</g>')
    elif p['art'] == 'grid':
        b.append(f'<g transform="translate(412 50) scale(.68)">{art_grid(0, 0)}</g>')
    else:
        art, stamp = art_browser(0, 0)
        b.append(f'<g transform="translate(424 36) scale(.8)">{art}</g>')
        stamp = f'<g transform="translate(408 70) scale(.76)">{stamp}</g>'
    b.append('</g>')
    if stamp:
        b.append(f'<g style="mix-blend-mode:multiply" opacity=".85">{stamp}</g>')
    b.append('</g>')
    style = ('.pulse{transform-box:fill-box;transform-origin:center;animation:p 1.8s ease-out infinite}'
             '@keyframes p{0%{opacity:.9;transform:scale(.6)}100%{opacity:0;transform:scale(1.8)}}'
             '@media (prefers-reduced-motion:reduce){.pulse{animation:none}}')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'role="img" aria-label="{p["name"]}: {" ".join(p["desc"])}"><style>{style}</style>{"".join(b)}</svg>\n')


def heading(paper_b64, template) -> str:
    hh = 128
    strip = _jpeg(template.crop((1536, 1900, 1790, 1900 + hh * 2)), 74)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {hh}" width="{W}" height="{hh}" '
            f'role="img" aria-label="a few things I have built"><defs>{INK_FILTER}</defs>'
            f'<image href="data:image/jpeg;base64,{paper_b64}" x="0" y="0" width="{PAPER_W}" height="{hh}" preserveAspectRatio="none"/>'
            f'<image href="data:image/jpeg;base64,{strip}" x="{PAPER_W}" y="0" width="{W-PAPER_W}" height="{hh}" preserveAspectRatio="none"/>'
            f'<g style="mix-blend-mode:multiply" filter="url(#ink)">'
            + _t(42, 74, 'a few things i&#8217;ve built', 36, 700, .95, 'letter-spacing="-1.1"')
            + _t(44, 104, 'the public ones. most of the work lives in private repos.', 17, 400, .62, 'font-style="italic"')
            + '</g></svg>\n')


def main():
    template = Image.open(ASSETS / 'poster-paper.jpg')
    paper = template.crop((100, 1180, 1440, 1400))
    paper_b64 = _jpeg(paper.resize((PAPER_W * 2, H * 2)), 72)
    (ASSETS / 'built-heading.svg').write_text(heading(_jpeg(paper.resize((PAPER_W * 2, 264)), 72), template))
    for i, p in enumerate(PROJECTS):
        (ASSETS / f'built-{p["slug"]}.svg').write_text(card(p, i, paper_b64, template))


if __name__ == '__main__':
    main()
