"""Render the paper-poster README header (assets/poster.svg).

The paper, tape, photos and fixed headings come from assets/poster-paper.jpg.
Four zones are printed live on top from aggregate stats:
  1. the year
  2. activity dots, Jan-Dec of the current year (one dot = one repo started or updated)
  3. "currently crafting" with real share-of-code per line
  4. recent shipped (PUBLIC repos only) and peak build hours (from PUBLIC commit times)

Privacy: only public repository names and public commit timestamps are used for
zone 4. Private repositories contribute aggregate counts and percentages only.
"""
from __future__ import annotations

import base64
import collections
import datetime
import html
import random
import urllib.parse
from pathlib import Path

W, H = 895, 1120
INK = '#1a1a18'
SANS = "'Helvetica Neue',Helvetica,Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif"
TEMPLATE = Path(__file__).resolve().parent.parent / 'assets' / 'poster-paper.jpg'

CRAFT = (
    ('Interactive UI in TypeScript &amp; CSS', ('TypeScript', 'JavaScript', 'HTML', 'CSS', 'SCSS', 'Vue')),
    ('Micro-tools in Python', ('Python', 'Jupyter Notebook', 'Shell')),
    ('Systems experiments in Rust &amp; C++', ('Rust', 'C++', 'C')),
)
STATUS_LINE = 'status: independent crafting'
FALLBACK_PEAK = ('peak hours: not enough', 'public commits yet')
PEAK_WINDOW_HOURS = 5
MAX_SHIPPED = 4
DOTS_PER_MONTH = 32  # 4 x 8 grid


# ------------------------------------------------------------ data ----------
def collect_public_extras(owner: str, token: str, api, now: datetime.datetime | None = None):
    """Recent public repos and public commit hours. Never touches private repos."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    public: list[dict] = []
    page = 1
    while True:
        repos = api(f'/user/repos?affiliation=owner&visibility=public&per_page=100&page={page}', token)
        if not repos:
            break
        for repo in repos:
            if (repo.get('private') or repo.get('fork')
                    or repo['owner']['login'].lower() != owner.lower()
                    or repo['name'].lower() == owner.lower()):
                continue
            public.append(repo)
        if len(repos) < 100:
            break
        page += 1

    public.sort(key=lambda r: r.get('pushed_at') or '', reverse=True)
    shipped = []
    for repo in public[:MAX_SHIPPED]:
        stamp = (repo.get('pushed_at') or '')[:7]  # YYYY-MM
        if len(stamp) == 7:
            shipped.append((f'{stamp[5:7]}.{stamp[2:4]}', repo['name']))

    hours: collections.Counter[int] = collections.Counter()
    owner_q = urllib.parse.quote(owner, safe='')
    since = (now - datetime.timedelta(days=365)).strftime('%Y-%m-%dT%H:%M:%SZ')
    for repo in public[:12]:
        repo_q = urllib.parse.quote(repo['name'], safe='')
        try:
            commits = api(f'/repos/{owner_q}/{repo_q}/commits?author={owner_q}&since={since}&per_page=100', token)
        except Exception:
            continue
        for c in commits if isinstance(commits, list) else []:
            date = ((c.get('commit') or {}).get('author') or {}).get('date') or ''
            if len(date) >= 13 and date.endswith('Z'):
                hours[int(date[11:13])] += 1
    return shipped, hours


def peak_window(hours: collections.Counter[int], span: int = PEAK_WINDOW_HOURS):
    total = sum(hours.values())
    if total < 20:
        return None
    top = max(range(24), key=lambda h: hours[h])
    # Busiest window; ties go to the window centred on the single busiest hour.
    best = max(range(24), key=lambda s: (sum(hours[(s + i) % 24] for i in range(span)),
                                         -abs((top - s) % 24 - span // 2)))
    share = sum(hours[(best + i) % 24] for i in range(span)) / total
    return best, (best + span) % 24, share, total


def year_months(stats, year: int):
    """Touched counts for Jan..Dec of `year` (None for months outside the data window)."""
    by_key = {m.key: m.touched for m in stats.months}
    return [by_key.get(f'{year:04d}-{i:02d}') for i in range(1, 13)]


# ------------------------------------------------------------ render --------
def _t(x, y, s, size, w=400, op=.95, extra=''):
    return (f'<text x="{x}" y="{y}" font-family="{SANS}" font-size="{size}" font-weight="{w}" '
            f'fill="{INK}" fill-opacity="{op}" {extra}>{s}</text>')


def render_poster(stats, shipped=(), hours=None, template: Path = TEMPLATE) -> str:
    year = int(stats.updated_date[:4])
    pct = {l.name: l.percent for l in stats.languages}
    img = base64.b64encode(template.read_bytes()).decode() if template.exists() else ''

    b = []
    if img:
        b.append(f'<image href="data:image/jpeg;base64,{img}" x="0" y="0" width="{W}" height="{H}" preserveAspectRatio="none"/>')
    else:
        b.append(f'<rect width="{W}" height="{H}" fill="#f3f2ee"/>')
    b.append('<g style="mix-blend-mode:multiply">')

    # 1. year
    b.append(_t(122, 93.5, f'&#8226; {year}', 16.5, 400, .86, 'letter-spacing="-.2"'))
    b.append(_t(454, 202, str(year), 27, 700, .95, 'letter-spacing="-.6"'))

    # 2. activity
    months = year_months(stats, year)
    rng = random.Random(year)
    labels = ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec')
    for m, n in enumerate(months):
        bx = 57.5 + m * 56.5
        b.append(_t(f'{bx - 3.5:.1f}', 584, labels[m], 13.5, 400, .92 if n is not None else .45))
        cells = list(range(DOTS_PER_MONTH))
        rng.shuffle(cells)
        lit = set(cells[:min(n or 0, DOTS_PER_MONTH)])
        for c in range(DOTS_PER_MONTH):
            cx, cy = bx + (c % 4) * 10.5, 598 + (c // 4) * 10.2
            if c in lit:
                op = rng.choice((.68, .78, .86, .92))
                b.append(f'<circle class="dt" style="animation-delay:{m * 85 + rng.randint(0, 160)}ms" '
                         f'cx="{cx:.1f}" cy="{cy:.1f}" r="3.75" fill="{INK}" fill-opacity="{op}"/>')
            else:
                b.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.3" fill="none" stroke="{INK}" '
                         f'stroke-width=".8" stroke-opacity="{.32 if n is not None else .14}"/>')
        if n and n > DOTS_PER_MONTH:
            b.append(_t(f'{bx + 15.75:.1f}', 690, f'+{n - DOTS_PER_MONTH}', 10.5, 600, .7, 'text-anchor="middle"'))
    b.append(_t(722, 704, 'one dot = one repo started or updated', 10.5, 400, .55,
                'text-anchor="end" font-style="italic"'))

    # 3. currently crafting
    for i, (line, langs) in enumerate(CRAFT):
        y = 758 + i * 24
        share = sum(pct.get(l, 0.0) for l in langs)
        b.append(_t(53, y, line, 19, 400, .95, 'letter-spacing="-.2"'))
        b.append(_t(392, y, f'{share:.0f}% of code', 12, 400, .62))

    # 4. table
    peak = peak_window(hours) if hours is not None else None
    if peak:
        right = [f'{peak[0]:02d}:00 &#8212; {peak[1]:02d}:00 UTC',
                 f'{peak[2] * 100:.0f}% of {peak[3]} public commits', STATUS_LINE]
    elif hours is None:  # not fetched (first build, or the public API call failed)
        right = ['syncing from public', 'commit history&#8230;', STATUS_LINE]
    else:
        right = [*FALLBACK_PEAK, STATUS_LINE]
    left = ([f'{d} &#8212; {html.escape(n)}' for d, n in shipped]
            or (['syncing from public repos&#8230;'] if hours is None else ['no public releases yet']))
    rows = max(len(left), len(right))
    yb = 974 + 22 * rows + 16
    rule = 'stroke="#262624" stroke-opacity=".6" stroke-width="1"'
    for x1, y1, x2, y2 in ((53, 948, 572, 948), (53, 974, 572, 974), (53, yb, 572, yb), (312, 948, 312, yb)):
        b.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" {rule}/>')
    b.append(_t(53, 966, 'RECENT SHIPPED', 13, 500, .92, 'letter-spacing=".45"'))
    b.append(_t(326, 966, 'PEAK BUILD HOURS', 13, 500, .92, 'letter-spacing=".45"'))
    for i, s in enumerate(left):
        b.append(_t(53, 996 + i * 22, s, 16.5, 400, .95, 'letter-spacing="-.15"'))
    for i, s in enumerate(right):
        b.append(_t(326, 996 + i * 22, s, 16.5, 400, .95, 'letter-spacing="-.15"'))
    b.append('</g>')

    style = ('.dt{animation:fd .6s ease-out both}@keyframes fd{from{fill-opacity:0}}'
             '@media (prefers-reduced-motion:reduce){.dt{animation:none}}')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'role="img" aria-label="alya. small tools, interactive interfaces, ideas turned into code.">'
            f'<title>alyasewar &#8212; README</title><style>{style}</style>{"".join(b)}</svg>\n')


# ------------------------------------------------------- languages sheet ----
SHEET = Path(__file__).resolve().parent.parent / 'assets' / 'languages-paper.jpg'
SW, SH = 800, 356
# Muted print inks, picked from the project cards (charcoal, terracotta, sage, sand).
SHEET_INKS = ('#2b2b29', '#cf7f62', '#93ab8f', '#c8b48f', '#7f97a3', '#5b4a3f', '#a9542f', '#9a9a94')
OTHER_INK = '#d8d4cb'


def render_languages_sheet(stats, paper: Path = SHEET, top: int = 8) -> str:
    """'Languages I build with' as a compact, gently animated printed paper sheet."""
    langs = list(stats.languages)[:top]
    other = max(0.0, 100.0 - sum(l.percent for l in langs))
    pct = {l.name: l.percent for l in stats.languages}
    total_langs = len(stats.languages)
    img = base64.b64encode(paper.read_bytes()).decode() if paper.exists() else ''

    groups = sorted(((sum(pct.get(n, 0.0) for n in names), label) for label, names in CRAFT), reverse=True)
    lead_share = groups[0][0] if groups else 0.0
    headline = {
        'Interactive UI in TypeScript &amp; CSS': 'Mostly interfaces.',
        'Micro-tools in Python': 'Mostly small tools.',
        'Systems experiments in Rust &amp; C++': 'Mostly systems code.',
    }.get(groups[0][1] if groups else '', 'A bit of everything.')
    lead = groups[0][1].split(' in ')[0].lower() if groups else 'one area'
    rest = ' and '.join(g[1].replace('&amp;', '/').replace(' / ', '/').lower() for g in groups[1:]) or 'everything else'
    sub = f'{lead_share:.0f}% {lead} &#183; the rest is {rest}.'

    def t(x, y, s, size, w=400, op=.95, extra=''):
        return (f'<text x="{x}" y="{y}" font-family="{SANS}" font-size="{size}" font-weight="{w}" '
                f'fill="{INK}" fill-opacity="{op}" {extra}>{s}</text>')

    x0, x1 = 44, 756
    bar_w = x1 - x0
    b = [
        '<defs>'
        '<linearGradient id="sheen" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0%" stop-color="#fffdf8" stop-opacity="0"/>'
        '<stop offset="50%" stop-color="#fffdf8" stop-opacity=".46"/>'
        '<stop offset="100%" stop-color="#fffdf8" stop-opacity="0"/>'
        '</linearGradient>'
        f'<clipPath id="bar-clip"><rect x="{x0}" y="124" width="{bar_w}" height="24" rx="4"/></clipPath>'
        '</defs>'
    ]
    if img:
        b.append(f'<image href="data:image/jpeg;base64,{img}" width="{SW}" height="{SH}" preserveAspectRatio="none"/>')
    else:
        b.append(f'<rect width="{SW}" height="{SH}" fill="#efede8"/>')

    # Compact header row + awake live sync dot
    b.append(t(x0, 40, f'languages &#8212; {total_langs} used across {stats.repos_with_code} repos', 12.5, 500, .68))
    b.append('<circle class="live-ring" cx="634" cy="35.5" r="4" fill="#4f8a5b" fill-opacity=".35"/>')
    b.append('<circle class="live-dot" cx="634" cy="35.5" r="3" fill="#4f8a5b"/>')
    b.append(t(x1, 40, f'updated {stats.updated_date}', 12.5, 400, .64, 'text-anchor="end"'))

    b.append(t(x0, 80, headline, 34, 700, .94, 'letter-spacing="-1.1"'))
    b.append(t(x0, 104, sub, 13.5, 400, .7))

    # Printed proportion strip with staggered grow-in, gentle wave, and sweeping paper sheen
    y, h, acc = 124, 24, 0.0
    segs = [(l.name, l.percent, SHEET_INKS[i % len(SHEET_INKS)]) for i, l in enumerate(langs)]
    if other >= .05:
        segs.append(('other', other, OTHER_INK))
    b.append('<g clip-path="url(#bar-clip)">')
    for i, (_name, p, ink) in enumerate(segs):
        w = bar_w * p / 100
        b.append(f'<rect class="sg" style="animation-delay:{i * 65}ms,{1200 + i * 260}ms" '
                 f'x="{x0 + bar_w * acc / 100:.1f}" y="{y}" width="{max(w - 1.4, .6):.1f}" height="{h}" '
                 f'fill="{ink}" fill-opacity=".92"/>')
        acc += p
    b.append(f'<rect class="shn" x="{x0 - 160}" y="{y}" width="160" height="{h}" fill="url(#sheen)"/>')
    b.append('</g>')

    # Compact two-column animated ledger (4 rows x 2 cols)
    rule = 'stroke="#262624" stroke-opacity=".45" stroke-width=".8"'
    b.append(f'<line x1="{x0}" y1="164" x2="{x1}" y2="164" {rule}/>')
    col_gap = 36
    col_w = (bar_w - col_gap) / 2
    max_pct = max((l.percent for l in langs), default=1.0)
    for i, l in enumerate(langs):
        col, row = divmod(i, 4)
        cx = x0 + col * (col_w + col_gap)
        cy = 190 + row * 34
        ink = SHEET_INKS[i % len(SHEET_INKS)]
        delay = i * 280
        b.append(f'<g class="rw" style="animation-delay:{i * 55}ms">')
        b.append(f'<rect class="sw" style="animation-delay:{delay}ms" x="{cx:.1f}" y="{cy - 10}" width="10" height="10" rx="2" fill="{ink}" fill-opacity=".92"/>')
        b.append(t(cx + 18, cy, f'{i + 1:02d}', 11.5, 400, .5))
        b.append(t(cx + 39, cy, html.escape(l.name), 15.5, 600, .93, 'letter-spacing="-.25"'))
        # Live mini-meter track & fill
        mx, mw = cx + 148, 84
        fw = max(4.0, mw * (l.percent / max_pct))
        b.append(f'<rect x="{mx:.1f}" y="{cy - 7}" width="{mw}" height="4" rx="2" fill="#262624" fill-opacity=".11"/>')
        b.append(f'<rect class="mb" style="animation-delay:{i * 75}ms,{1400 + delay}ms" x="{mx:.1f}" y="{cy - 7}" width="{fw:.1f}" height="4" rx="2" fill="{ink}" fill-opacity=".88"/>')
        b.append(t(f'{cx + col_w - 50:.1f}', cy, f'{l.percent:.1f}%', 14.5, 600, .92, 'text-anchor="end"'))
        b.append(t(f'{cx + col_w:.1f}', cy, f'{l.repo_count}r', 11.5, 400, .55, 'text-anchor="end"'))
        b.append(f'<line x1="{cx:.1f}" y1="{cy + 12}" x2="{cx + col_w:.1f}" y2="{cy + 12}" '
                 'stroke="#262624" stroke-opacity=".14" stroke-width=".7"/>')
        b.append('</g>')

    b.append(f'<line x1="{x0}" y1="322" x2="{x1}" y2="322" {rule}/>')
    split = f'{stats.private_repos} private &#183; {stats.public_repos} public'
    b.append(t(x0, 341, f'{split} &#183; {stats.active_recent_repos} active in 90d', 12.5, 400, .62))
    b.append(t(x1, 341, 'weighted per repo, not by bytes', 12.5, 400, .55, 'text-anchor="end"'))

    style = (
        '.sg{transform-box:fill-box;transform-origin:left;animation:sg .7s cubic-bezier(.2,.7,.2,1) both,br 5.2s ease-in-out infinite}'
        '.mb{transform-box:fill-box;transform-origin:left;animation:sg .65s cubic-bezier(.2,.7,.2,1) both,mbp 4.8s ease-in-out infinite}'
        '.rw{animation:rf .45s ease-out both}'
        '.sw{transform-box:fill-box;transform-origin:center;animation:swp 4.8s ease-in-out infinite}'
        '.shn{animation:shn 5.5s cubic-bezier(.4,0,.2,1) infinite}'
        '.live-ring{transform-box:fill-box;transform-origin:center;animation:lr 2.6s ease-out infinite}'
        '@keyframes sg{from{transform:scaleX(0)}}'
        '@keyframes rf{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:translateY(0)}}'
        '@keyframes br{0%,100%{fill-opacity:.92}50%{fill-opacity:.72}}'
        '@keyframes mbp{0%,100%{transform:scaleX(1)}50%{transform:scaleX(.92)}}'
        '@keyframes swp{0%,100%{transform:scale(1)}40%{transform:scale(1.18)}60%{transform:scale(1)}}'
        '@keyframes shn{0%{transform:translateX(0)}65%,100%{transform:translateX(920px)}}'
        '@keyframes lr{0%{transform:scale(1);fill-opacity:.45}80%,100%{transform:scale(2.5);fill-opacity:0}}'
        '@media (prefers-reduced-motion:reduce){.sg,.mb,.rw,.sw,.shn,.live-ring{animation:none}}'
    )
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SW} {SH}" width="{SW}" height="{SH}" '
            f'role="img" aria-label="Languages I build with, across public and private repositories">'
            f'<title>Languages I build with</title><style>{style}</style>{"".join(b)}</svg>\n')
