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

    b = [f'''<defs>
<filter id="ink" x="-2%" y="-2%" width="104%" height="104%" color-interpolation-filters="sRGB">
 <feTurbulence type="fractalNoise" baseFrequency="1.1" numOctaves="2" seed="3" result="n"/>
 <feColorMatrix in="n" type="matrix" result="m" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.1 1.6"/>
 <feComposite in="SourceGraphic" in2="m" operator="in" result="s"/>
 <feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="1" seed="8" result="w"/>
 <feDisplacementMap in="s" in2="w" scale=".7" xChannelSelector="R" yChannelSelector="G" result="d"/>
 <feGaussianBlur in="d" stdDeviation=".12"/>
</filter>
<pattern id="screen" width="1.8" height="1.8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
 <circle cx=".9" cy=".9" r=".55" fill="{INK}"/></pattern>
</defs>''']
    if img:
        b.append(f'<image href="data:image/jpeg;base64,{img}" x="0" y="0" width="{W}" height="{H}" preserveAspectRatio="none"/>')
    else:
        b.append(f'<rect width="{W}" height="{H}" fill="#f3f2ee"/>')
    b.append('<g style="mix-blend-mode:multiply" filter="url(#ink)">')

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
                b.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.75" fill="url(#screen)" '
                         f'fill-opacity="{.7 if n is not None else .3}"/>')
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
