"""Compute outlier-resistant public+private language telemetry and render animated dark/light SVGs.

Generates:
  - assets/poster.svg   (paper-poster README header, see scripts/poster.py)
  - assets/header-dark.svg & assets/header-light.svg   (Swiss radial color-beam animated hero banner)
  - assets/languages-dark.svg & assets/languages-light.svg (+ assets/languages.svg fallback)
    (Studio analytics dashboard with rolling odometer counters, segmented capsule donut,
     glowing dual-wave activity curve, 5-axis radar, vivid Swiss metric tile, chunky capsule bars,
     and 12-month stacked capsule history)

Privacy invariant: only aggregate language metrics, aggregate repo counts, monthly aggregate counts,
and an update date are published. Private repository names, URLs, source code, and per-repo details
are never written to output files or logged.
"""
from __future__ import annotations

import collections
import concurrent.futures
import dataclasses
import datetime
import hashlib
import html
import json
import math
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poster  # noqa: E402

HEADER_START = '<!-- HEADER:START -->'
HEADER_END = '<!-- HEADER:END -->'
START = '<!-- LANGUAGES:START -->'
END = '<!-- LANGUAGES:END -->'

# Outlier-resistant weighting constants
SIZE_LOG_CAP = 3.0          # log10(KB + 1) cap ~= 1 MB so vendored/monorepo outliers cannot dominate
RECENCY_FLOOR = 0.45        # older active repos retain meaningful credit
RECENCY_SPAN = 0.55         # additional weight for recently pushed repos
RECENCY_HALF_LIFE_DAYS = 365.0
ARCHIVED_FACTOR = 0.60      # archived repos keep historical credit at reduced weight
ACTIVE_WINDOW_DAYS = 90
MAX_CORE_LANGUAGES = 8

MONTH_ABBR = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')

# Vibrant Swiss / editorial palette rooted in GitHub Linguist hues
LANGUAGE_COLORS_DARK: dict[str, str] = {
    'TypeScript': '#3b82f6',
    'JavaScript': '#facc15',
    'CSS': '#c084fc',
    'HTML': '#ff5a1f',
    'Python': '#22d3ee',
    'C++': '#f43f5e',
    'Rust': '#fb923c',
    'C': '#94a3b8',
    'Swift': '#ff6b35',
    'Go': '#06b6d4',
    'Jupyter Notebook': '#f97316',
    'Shell': '#4ade80',
    'Objective-C++': '#818cf8',
    'Objective-C': '#60a5fa',
    'Vue': '#34d399',
    'Svelte': '#ff3e00',
    'SCSS': '#ec4899',
    'TeX': '#84cc16',
    'CMake': '#ef4444',
    'TSQL': '#f59e0b',
    'PLpgSQL': '#38bdf8',
    'SQL': '#f59e0b',
    'Makefile': '#a3e635',
    'Dockerfile': '#0ea5e9',
    'Java': '#f59e0b',
    'Kotlin': '#a855f7',
    'C#': '#22c55e',
    'Ruby': '#e11d48',
    'PHP': '#818cf8',
    'Dart': '#14b8a6',
    'Zig': '#f59e0b',
}

LANGUAGE_COLORS_LIGHT: dict[str, str] = {
    **LANGUAGE_COLORS_DARK,
    'TypeScript': '#2563eb',
    'JavaScript': '#eab308',
    'CSS': '#a855f7',
    'HTML': '#f94f15',
    'Python': '#0891b2',
    'C++': '#e11d48',
    'Rust': '#ea580c',
    'C': '#64748b',
    'Swift': '#ea580c',
    'Shell': '#16a34a',
    'Makefile': '#65a30d',
}

LANGUAGE_MONOGRAMS: dict[str, str] = {
    'TypeScript': 'TS',
    'JavaScript': 'JS',
    'CSS': 'CS',
    'HTML': 'HT',
    'Python': 'PY',
    'C++': 'C+',
    'Rust': 'RS',
    'C': 'C',
    'Swift': 'SW',
    'Go': 'GO',
    'Jupyter Notebook': 'JP',
    'Shell': 'SH',
    'Objective-C++': 'OC',
    'Vue': 'VU',
    'SCSS': 'SC',
    'TeX': 'TX',
    'CMake': 'CM',
    'TSQL': 'SQ',
    'PLpgSQL': 'PG',
    'Makefile': 'MK',
    'Dockerfile': 'DK',
}

RADAR_AXES = ('Web', 'UI', 'Script', 'Systems', 'Tooling')

RADAR_AXIS_MAP: dict[str, str] = {
    'TypeScript': 'Web',
    'JavaScript': 'Web',
    'Vue': 'Web',
    'Svelte': 'Web',
    'Astro': 'Web',
    'CSS': 'UI',
    'HTML': 'UI',
    'SCSS': 'UI',
    'Sass': 'UI',
    'Less': 'UI',
    'MDX': 'UI',
    'Python': 'Script',
    'Go': 'Script',
    'Jupyter Notebook': 'Script',
    'TSQL': 'Script',
    'PLpgSQL': 'Script',
    'SQL': 'Script',
    'R': 'Script',
    'Ruby': 'Script',
    'PHP': 'Script',
    'C++': 'Systems',
    'Rust': 'Systems',
    'C': 'Systems',
    'Swift': 'Systems',
    'Objective-C++': 'Systems',
    'Objective-C': 'Systems',
    'Zig': 'Systems',
    'Assembly': 'Systems',
    'Java': 'Systems',
    'Kotlin': 'Systems',
    'C#': 'Systems',
    'Shell': 'Tooling',
    'CMake': 'Tooling',
    'Makefile': 'Tooling',
    'Dockerfile': 'Tooling',
    'TeX': 'Tooling',
}

CHIP_LABELS: dict[str, str] = {
    'Jupyter Notebook': 'Jupyter',
    'Objective-C++': 'Obj-C++',
    'Objective-C': 'Obj-C',
}


@dataclasses.dataclass(frozen=True)
class LanguageStat:
    name: str
    score: float
    percent: float
    repo_count: int
    primary_count: int
    active_recent_count: int


@dataclasses.dataclass(frozen=True)
class MonthActivity:
    key: str            # YYYY-MM
    label: str          # Jan..Dec
    cumulative: int     # cumulative non-empty repos created through this month
    touched: int        # repos created or pushed in this month
    languages: tuple[tuple[str, int], ...]  # primary language counts for stacked capsules


@dataclasses.dataclass(frozen=True)
class RadarAxisStat:
    name: str
    all_time: float     # normalized 0.0..1.0
    recent: float       # normalized 0.0..1.0


@dataclasses.dataclass(frozen=True)
class ProfileStats:
    languages: tuple[LanguageStat, ...]
    months: tuple[MonthActivity, ...]
    radar: tuple[RadarAxisStat, ...]
    repos_with_code: int
    public_repos: int
    private_repos: int
    active_recent_repos: int
    updated_date: str


def request(path: str, token: str):
    req = urllib.request.Request('https://api.github.com' + path, headers={
        'Authorization': 'Bearer ' + token,
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2026-03-10',
        'User-Agent': 'profile-language-chart',
    })
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(1.5 * (2 ** attempt))
                continue
            raise
        except urllib.error.URLError:
            if attempt < 3:
                time.sleep(1.5 * (2 ** attempt))
                continue
            raise


def parse_iso_timestamp(value: str | None, fallback: datetime.datetime) -> datetime.datetime:
    if not value:
        return fallback
    try:
        dt = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return fallback


def build_last_12_months(now: datetime.datetime) -> list[tuple[str, str]]:
    res: list[tuple[str, str]] = []
    y, m = now.year, now.month
    for _ in range(12):
        res.append((f'{y:04d}-{m:02d}', MONTH_ABBR[m - 1]))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    res.reverse()
    return res


def compute_stats(
    repo_records: list[tuple[dict, dict[str, int]]],
    now: datetime.datetime | None = None,
) -> ProfileStats:
    """Aggregate language telemetry, 12-month history, and 5-axis radar with outlier resistance."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    scores: collections.Counter[str] = collections.Counter()
    repo_counts: collections.Counter[str] = collections.Counter()
    primary_counts: collections.Counter[str] = collections.Counter()
    recent_counts: collections.Counter[str] = collections.Counter()

    axis_all_repos: collections.Counter[str] = collections.Counter()
    axis_rec_repos: collections.Counter[str] = collections.Counter()

    month_slots = build_last_12_months(now)
    month_keys = {k for k, _ in month_slots}
    month_touched: collections.Counter[str] = collections.Counter()
    month_langs: dict[str, collections.Counter[str]] = {k: collections.Counter() for k, _ in month_slots}
    created_month_keys: list[str] = []

    repos_with_code = 0
    public_repos = 0
    private_repos = 0
    active_recent_repos = 0

    for repo, languages in repo_records:
        clean_langs: dict[str, int] = {}
        for language, size in languages.items():
            if not isinstance(size, int) or size < 0:
                raise ValueError('Invalid language data')
            if size > 0:
                clean_langs[language] = size

        total_bytes = sum(clean_langs.values())
        if total_bytes == 0:
            continue

        repos_with_code += 1
        if repo.get('private'):
            private_repos += 1
        else:
            public_repos += 1

        pushed_at = parse_iso_timestamp(repo.get('pushed_at') or repo.get('updated_at'), now)
        created_at = parse_iso_timestamp(repo.get('created_at') or repo.get('pushed_at'), now)
        age_days = max(0.0, (now - pushed_at).total_seconds() / 86400.0)
        is_recent = age_days <= ACTIVE_WINDOW_DAYS
        if is_recent:
            active_recent_repos += 1

        recency_weight = RECENCY_FLOOR + RECENCY_SPAN * math.exp(-age_days / RECENCY_HALF_LIFE_DAYS)
        if repo.get('archived'):
            recency_weight *= ARCHIVED_FACTOR

        size_weight = min(math.log10(total_bytes / 1024.0 + 1.0), SIZE_LOG_CAP)
        repo_weight = size_weight * recency_weight

        primary_lang = max(clean_langs.items(), key=lambda item: (item[1], item[0]))[0]
        primary_counts[primary_lang] += 1

        created_key = created_at.strftime('%Y-%m')
        pushed_key = pushed_at.strftime('%Y-%m')
        created_month_keys.append(created_key)
        if created_key in month_keys:
            month_touched[created_key] += 1
            month_langs[created_key][primary_lang] += 1
        if pushed_key in month_keys and pushed_key != created_key:
            month_touched[pushed_key] += 1
            month_langs[pushed_key][primary_lang] += 1

        seen_axes: set[str] = set()
        for language, size in clean_langs.items():
            share = size / total_bytes
            scores[language] += share * repo_weight
            repo_counts[language] += 1
            if is_recent:
                recent_counts[language] += 1
            seen_axes.add(RADAR_AXIS_MAP.get(language, 'Tooling'))

        for ax in seen_axes:
            axis_all_repos[ax] += 1
            if is_recent:
                axis_rec_repos[ax] += 1

    total_score = sum(scores.values())
    sorted_langs = sorted(
        scores.items(),
        key=lambda item: (-item[1], -repo_counts[item[0]], item[0]),
    )

    language_stats = tuple(
        LanguageStat(
            name=name,
            score=score,
            percent=(score / total_score * 100.0) if total_score > 0 else 0.0,
            repo_count=repo_counts[name],
            primary_count=primary_counts[name],
            active_recent_count=recent_counts[name],
        )
        for name, score in sorted_langs
    )

    month_activities = tuple(
        MonthActivity(
            key=mkey,
            label=mlabel,
            cumulative=sum(1 for ck in created_month_keys if ck <= mkey),
            touched=month_touched[mkey],
            languages=tuple(month_langs[mkey].most_common(6)),
        )
        for mkey, mlabel in month_slots
    )

    max_axis_repos = max(axis_all_repos.values()) if axis_all_repos else 1
    radar_stats = tuple(
        RadarAxisStat(
            name=ax,
            all_time=math.sqrt(axis_all_repos[ax] / max_axis_repos) if max_axis_repos > 0 else 0.0,
            recent=math.sqrt(axis_rec_repos[ax] / max_axis_repos) if max_axis_repos > 0 else 0.0,
        )
        for ax in RADAR_AXES
    )

    return ProfileStats(
        languages=language_stats,
        months=month_activities,
        radar=radar_stats,
        repos_with_code=repos_with_code,
        public_repos=public_repos,
        private_repos=private_repos,
        active_recent_repos=active_recent_repos,
        updated_date=now.strftime('%Y-%m-%d'),
    )


def collect(owner: str, token: str, api=request, now: datetime.datetime | None = None) -> ProfileStats:
    eligible_repos: list[dict] = []
    page = 1
    while True:
        repos = api(f'/user/repos?affiliation=owner&visibility=all&per_page=100&page={page}', token)
        if not repos:
            break
        for repo in repos:
            if (
                repo['owner']['login'].lower() != owner.lower()
                or repo.get('fork')
                or repo['name'].lower() == owner.lower()
            ):
                continue
            eligible_repos.append(repo)
        if len(repos) < 100:
            break
        page += 1

    owner_quoted = urllib.parse.quote(owner, safe='')

    def fetch_repo_languages(repo: dict) -> tuple[dict, dict[str, int]]:
        repo_quoted = urllib.parse.quote(repo['name'], safe='')
        langs = api(f'/repos/{owner_quoted}/{repo_quoted}/languages', token)
        if not isinstance(langs, dict):
            raise ValueError('Invalid language response')
        return repo, langs

    records: list[tuple[dict, dict[str, int]]] = []
    if eligible_repos:
        max_workers = min(8, len(eligible_repos))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [pool.submit(fetch_repo_languages, repo) for repo in eligible_repos]
            for future in futures:
                records.append(future.result())

    return compute_stats(records, now=now)


def language_color(language: str, theme: str) -> str:
    palette = LANGUAGE_COLORS_DARK if theme == 'dark' else LANGUAGE_COLORS_LIGHT
    if language in palette:
        return palette[language]
    hue = int(hashlib.sha256(language.encode()).hexdigest()[:6], 16) % 360
    lightness = 62 if theme == 'dark' else 46
    return f'hsl({hue}, 76%, {lightness}%)'


def lighten_hex(hex_color: str, factor: float = 0.25) -> str:
    if not hex_color.startswith('#') or len(hex_color) != 7:
        return hex_color
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    r = min(255, int(r + (255 - r) * factor))
    g = min(255, int(g + (255 - g) * factor))
    b = min(255, int(b + (255 - b) * factor))
    return f'#{r:02x}{g:02x}{b:02x}'


def hex_luminance(hex_color: str) -> float:
    if not hex_color.startswith('#') or len(hex_color) != 7:
        return 0.5
    r = int(hex_color[1:3], 16) / 255.0
    g = int(hex_color[3:5], 16) / 255.0
    b = int(hex_color[5:7], 16) / 255.0
    return 0.299 * r + 0.587 * g + 0.114 * b


def monogram_for(language: str) -> str:
    if language in LANGUAGE_MONOGRAMS:
        return LANGUAGE_MONOGRAMS[language]
    clean = ''.join(ch for ch in language if ch.isalnum())
    return (clean[:2] or '??').upper()


def estimate_chip_width(label: str) -> float:
    narrow = set('ijlI1tfr.,:;!| ')
    wide = set('WMm@%&')
    text_w = 0.0
    for ch in label:
        if ch in narrow:
            text_w += 3.5
        elif ch in wide:
            text_w += 8.0
        elif ch.isupper():
            text_w += 6.2
        else:
            text_w += 5.5
    return round(21.5 + text_w, 1)


def smooth_spline_path(points: list[tuple[float, float]]) -> str:
    """Convert (x, y) series into a smooth Catmull-Rom cubic Bezier SVG path."""
    if not points:
        return ''
    if len(points) == 1:
        x, y = points[0]
        return f'M {x:.2f},{y:.2f}'
    cmds = [f'M {points[0][0]:.2f},{points[0][1]:.2f}']
    for i in range(len(points) - 1):
        p0 = points[max(0, i - 1)]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[min(len(points) - 1, i + 2)]
        cp1x = p1[0] + (p2[0] - p0[0]) / 6.0
        cp1y = p1[1] + (p2[1] - p0[1]) / 6.0
        cp2x = p2[0] - (p3[0] - p1[0]) / 6.0
        cp2y = p2[1] - (p3[1] - p1[1]) / 6.0
        # Clamp y control points so flat regions never overshoot wildly or dip below baseline
        min_y = min(p1[1], p2[1])
        max_y = max(p1[1], p2[1])
        cp1y = max(min_y - 8.0, min(max_y, cp1y))
        cp2y = max(min_y - 8.0, min(max_y, cp2y))
        cmds.append(f'C {cp1x:.2f},{cp1y:.2f} {cp2x:.2f},{cp2y:.2f} {p2[0]:.2f},{p2[1]:.2f}')
    return ' '.join(cmds)


def render_odometer_value(
    value_str: str,
    x: float,
    baseline_y: float,
    font_size: float,
    fill: str,
    clip_id_prefix: str,
    anim_class: str,
    align: str = 'left',
    font_weight: int = 700,
) -> tuple[list[str], list[str]]:
    """Build crisp animated odometer digit reels that rest at the exact value at t=0%.

    Returns (defs_entries, svg_elements).
    """
    char_w = font_size * 0.62
    punct_w = font_size * 0.38
    pct_w = font_size * 0.78
    slot_h = round(font_size * 1.18, 2)
    top_y = round(baseline_y - font_size * 0.88, 2)

    widths: list[float] = []
    for ch in value_str:
        if ch.isdigit():
            widths.append(char_w)
        elif ch == '%':
            widths.append(pct_w)
        else:
            widths.append(punct_w)

    total_w = sum(widths)
    if align == 'center':
        start_x = x - total_w / 2.0
    elif align == 'right':
        start_x = x - total_w
    else:
        start_x = x

    defs: list[str] = []
    elems: list[str] = []
    cursor = start_x
    digit_idx = 0

    for idx, (ch, w) in enumerate(zip(value_str, widths)):
        if ch.isdigit():
            d = int(ch)
            cid = f'{clip_id_prefix}_d{idx}'
            defs.append(
                f'<clipPath id="{cid}"><rect x="{cursor - 1:.2f}" y="{top_y:.2f}" '
                f'width="{w + 2:.2f}" height="{slot_h:.2f}"/></clipPath>'
            )
            # 5-stop vertical reel: [d, d+1, d+2, d+3, d] -> starts & ends at exact target d
            reel_digits = [d, (d + 1) % 10, (d + 2) % 10, (d + 3) % 10, d]
            delay_ms = digit_idx * 90
            digit_idx += 1
            elems.append(f'<g clip-path="url(#{cid})">')
            elems.append(
                f'  <g class="{anim_class}" style="--step:{-4 * slot_h:.2f}px; animation-delay:{delay_ms}ms">'
            )
            for stop_i, rd in enumerate(reel_digits):
                ry = baseline_y + stop_i * slot_h
                elems.append(
                    f'    <text x="{cursor + w / 2:.2f}" y="{ry:.2f}" text-anchor="middle" '
                    f'class="mono" font-size="{font_size}" font-weight="{font_weight}" fill="{fill}">{rd}</text>'
                )
            elems.append('  </g>')
            elems.append('</g>')
        else:
            elems.append(
                f'<text x="{cursor + w / 2:.2f}" y="{baseline_y:.2f}" text-anchor="middle" '
                f'class="mono" font-size="{font_size}" font-weight="{font_weight}" fill="{fill}">{html.escape(ch)}</text>'
            )
        cursor += w

    return defs, elems


def render_header(stats: ProfileStats, theme: str = 'dark') -> str:
    """Render an animated Swiss radial color-beam hero banner inspired by kinetic geometric poster art."""
    is_dark = theme == 'dark'
    W, H = 900, 276
    p = f'h{theme[0]}_'

    if is_dark:
        bg = '#0b0c10'
        bg_alt = '#11131a'
        border = 'rgba(255,255,255,0.11)'
        ink = '#f8fafc'
        sub = '#94a3b8'
        muted = '#64748b'
        ring_stroke = '#f8fafc'
        pill_bg = 'rgba(255,255,255,0.055)'
        pill_border = 'rgba(255,255,255,0.12)'
        live_bg = 'rgba(238,252,52,0.12)'
        live_border = 'rgba(238,252,52,0.34)'
        live_ink = '#eefc34'
        accent_dot = '#eefc34'
        grain_dot = 'rgba(255,255,255,0.035)'
        label_ink = '#cbd5e1'
    else:
        bg = '#f5f3ef'
        bg_alt = '#efece6'
        border = '#dedad2'
        ink = '#111216'
        sub = '#4b5563'
        muted = '#6b7280'
        ring_stroke = '#111216'
        pill_bg = 'rgba(255,255,255,0.78)'
        pill_border = '#d8d4cb'
        live_bg = '#111216'
        live_border = '#111216'
        live_ink = '#eefc34'
        accent_dot = '#ff5a1f'
        grain_dot = 'rgba(17,18,22,0.038)'
        label_ink = '#1f2937'

    # Radial color-beam specs: (angle_deg, length, width, c_start, c_end, label_or_none, label_dx, label_dy, anchor)
    # Center hub at (676, 140), creating an expressive asymmetric Swiss starburst inspired by Image 1!
    cx, cy = 676.0, 140.0
    top_names = [l.name for l in stats.languages[:9]]
    fallback_names = ['TypeScript', 'JavaScript', 'CSS', 'HTML', 'Python', 'C++', 'Rust', 'C', 'Swift']
    while len(top_names) < 9:
        top_names.append(fallback_names[len(top_names)])

    beams = [
        (-92, 108, 16, '#ec4899', '#ef4444', top_names[3].upper(), -16, -2, 'end'),     # 12 o'clock crimson-pink
        (-60, 122, 16, '#3b82f6', '#e11d48', top_names[0].upper(), 16, -4, 'start'),    # 1 o'clock blue->crimson
        (-30, 118, 15, '#0891b2', '#2563eb', top_names[4].upper(), 16, -2, 'start'),    # 2 o'clock teal->royal
        (-4,  124, 15, '#16a34a', '#eab308', 'JS',                 16,  3, 'start'),    # 3 o'clock emerald->gold
        (24,  112, 15, '#fb923c', '#f43f5e', top_names[5].upper(), 16,  5, 'start'),    # 4 o'clock coral->rose
        (54,  114, 15, '#6366f1', '#f472b6', top_names[2].upper(), 16,  8, 'start'),    # 5 o'clock indigo->orchid
        (84,  106, 15, '#16a34a', '#a3e635', top_names[6].upper(), 16,  4, 'start'),    # 6 o'clock green->lime
        (114, 110, 15, '#f97316', '#ef4444', top_names[8].upper(), -16, 4, 'end'),      # 7 o'clock orange->red
        (146, 126, 15, '#3b82f6', '#e879f9', None, 0, 0, 'end'),                        # 8 o'clock blue->pink
        (174, 112, 15, '#be123c', '#ef4444', top_names[7].upper(), -16, 4, 'end'),      # 9 o'clock ruby
        (206, 118, 15, '#15803d', '#22c55e', 'GO',                 -16, -2, 'end'),     # 10 o'clock forest->green
        (238, 120, 15, '#6366f1', '#c084fc', None, 0, 0, 'end'),                        # 11 o'clock indigo->lilac
    ]

    # Secondary edge-entering editorial rays (just like Image 1's border-crossing beams!)
    edge_rays = [
        (898, 22,  838, 52,  14, '#8b5cf6', '#ec4899'),
        (902, 234, 834, 212, 14, '#f59e0b', '#ef4444'),
        (520, -4,  544, 34,  14, '#3b82f6', '#f472b6'),
        (518, 280, 548, 238, 14, '#f97316', '#facc15'),
    ]

    defs: list[str] = [
        f'<linearGradient id="{p}bg" x1="0" y1="0" x2="1" y2="1">',
        f'  <stop offset="0%" stop-color="{bg}"/>',
        f'  <stop offset="100%" stop-color="{bg_alt}"/>',
        '</linearGradient>',
        f'<pattern id="{p}grain" width="16" height="16" patternUnits="userSpaceOnUse">',
        f'  <circle cx="2" cy="2" r="0.9" fill="{grain_dot}"/>',
        f'  <circle cx="10" cy="10" r="0.8" fill="{grain_dot}"/>',
        '</pattern>',
        f'<clipPath id="{p}clip"><rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="22"/></clipPath>',
    ]

    beam_elems: list[str] = []
    label_elems: list[str] = []

    for i, (deg, length, bw, c1, c2, lbl, ldx, ldy, anchor) in enumerate(beams):
        rad = math.radians(deg)
        x2 = cx + math.cos(rad) * length
        y2 = cy + math.sin(rad) * length
        gid = f'{p}bm{i}'
        defs.append(
            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" '
            f'x1="{cx:.1f}" y1="{cy:.1f}" x2="{x2:.1f}" y2="{y2:.1f}">'
            f'<stop offset="0%" stop-color="{c1}"/>'
            f'<stop offset="100%" stop-color="{c2}"/>'
            '</linearGradient>'
        )
        # Subtle breathing along beam direction
        shift_x = round(math.cos(rad) * 6.5, 2)
        shift_y = round(math.sin(rad) * 6.5, 2)
        dur = 5.4 + (i % 5) * 0.7
        delay = -(i * 0.65)
        ring_r = bw * 0.68
        # Beam + concentric hollow Swiss circle ring at tip
        beam_elems += [
            f'  <g class="beam" style="--bx:{shift_x}px; --by:{shift_y}px; animation-duration:{dur:.1f}s; animation-delay:{delay:.2f}s">',
            f'    <line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="url(#{gid})" stroke-width="{bw}" stroke-linecap="round"/>',
            f'    <circle cx="{x2:.1f}" cy="{y2:.1f}" r="{ring_r:.1f}" fill="none" stroke="{ring_stroke}" stroke-width="1.15" opacity="0.88"/>',
            '  </g>',
        ]
        if lbl:
            lx = max(476.0, min(884.0, x2 + ldx))
            ly = max(22.0, min(260.0, y2 + ldy))
            short_lbl = lbl[:10]
            label_elems.append(
                f'  <text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" class="mono" font-size="8.8" font-weight="600" '
                f'letter-spacing="0.09em" fill="{label_ink}" opacity="0.86">{html.escape(short_lbl)}</text>'
            )

    for j, (ex1, ey1, ex2, ey2, ebw, ec1, ec2) in enumerate(edge_rays):
        egid = f'{p}ebm{j}'
        defs.append(
            f'<linearGradient id="{egid}" gradientUnits="userSpaceOnUse" '
            f'x1="{ex1}" y1="{ey1}" x2="{ex2}" y2="{ey2}">'
            f'<stop offset="0%" stop-color="{ec1}"/>'
            f'<stop offset="100%" stop-color="{ec2}"/>'
            '</linearGradient>'
        )
        beam_elems += [
            f'  <g opacity="0.92">',
            f'    <line x1="{ex1}" y1="{ey1}" x2="{ex2}" y2="{ey2}" stroke="url(#{egid})" stroke-width="{ebw}" stroke-linecap="round"/>',
            f'    <circle cx="{ex2}" cy="{ey2}" r="{ebw * 0.68:.1f}" fill="none" stroke="{ring_stroke}" stroke-width="1.1" opacity="0.85"/>',
            '  </g>',
        ]

    # Mini animated odometer stats inside the header pill strip
    h_defs_1, h_odo_1 = render_odometer_value(str(stats.repos_with_code), 46, 224, 15, ink, f'{p}k1', 'odo-a', 'left', 700)
    h_defs_2, h_odo_2 = render_odometer_value(str(stats.active_recent_repos), 160, 224, 15, ink, f'{p}k2', 'odo-b', 'left', 700)
    h_defs_3, h_odo_3 = render_odometer_value(str(len(stats.languages)), 294, 224, 15, ink, f'{p}k3', 'odo-c', 'left', 700)
    defs += h_defs_1 + h_defs_2 + h_defs_3

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="{p}title {p}desc">',
        f'<title id="{p}title">hey, i\'m alya — interactive profile header</title>',
        f'<desc id="{p}desc">Editorial radial color-beam banner showing {stats.repos_with_code} public and private repositories across {len(stats.languages)} languages.</desc>',
        '<defs>',
        *defs,
        '</defs>',
        '<style>',
        '  .sans { font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Inter", "Helvetica Neue", Arial, sans-serif; }',
        '  .mono { font-family: "SF Mono", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; font-variant-numeric: tabular-nums; }',
        '  @keyframes beamBreath { 0%, 100% { transform: translate(0px, 0px); } 50% { transform: translate(var(--bx), var(--by)); } }',
        '  @keyframes pulseLive { 0% { opacity: 0.7; transform: scale(1); } 70% { opacity: 0; transform: scale(2.2); } 100% { opacity: 0; transform: scale(2.2); } }',
        '  @keyframes odoA { 0%, 24% { transform: translateY(0); } 38%, 100% { transform: translateY(var(--step)); } }',
        '  @keyframes odoB { 0%, 50% { transform: translateY(0); } 64%, 100% { transform: translateY(var(--step)); } }',
        '  @keyframes odoC { 0%, 74% { transform: translateY(0); } 88%, 100% { transform: translateY(var(--step)); } }',
        '  .beam { animation: beamBreath 6s ease-in-out infinite; }',
        '  .pulse { transform-box: fill-box; transform-origin: center; animation: pulseLive 2.6s ease-out infinite; }',
        '  .odo-a { animation: odoA 11s cubic-bezier(0.22, 1, 0.36, 1) infinite; }',
        '  .odo-b { animation: odoB 11s cubic-bezier(0.22, 1, 0.36, 1) infinite; }',
        '  .odo-c { animation: odoC 11s cubic-bezier(0.22, 1, 0.36, 1) infinite; }',
        '  @media (prefers-reduced-motion: reduce) { .beam, .pulse, .odo-a, .odo-b, .odo-c { animation: none !important; } }',
        '</style>',
        f'<g clip-path="url(#{p}clip)">',
        f'  <rect width="{W}" height="{H}" fill="url(#{p}bg)"/>',
        f'  <rect width="{W}" height="{H}" fill="url(#{p}grain)"/>',
        # Right-half radial color-beam art
        '  <g>',
        *beam_elems,
        f'    <circle cx="{cx:.1f}" cy="{cy:.1f}" r="9" fill="{bg}" stroke="{ring_stroke}" stroke-width="1.4"/>',
        f'    <circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.5" fill="{accent_dot}"/>',
        *label_elems,
        '  </g>',
        '</g>',
        f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="22" fill="none" stroke="{border}" stroke-width="1"/>',
        '<g class="sans">',
        # Live Swiss eyebrow pill
        f'  <rect x="34" y="30" width="234" height="24" rx="12" fill="{live_bg}" stroke="{live_border}" stroke-width="1"/>',
        f'  <circle cx="48" cy="42" r="3.6" fill="{live_ink}" class="pulse"/>',
        f'  <circle cx="48" cy="42" r="3.6" fill="{live_ink}"/>',
        f'  <text x="60" y="45.5" class="mono" font-size="9.5" font-weight="700" letter-spacing="0.09em" fill="{live_ink}">BUILDING · PUBLIC + PRIVATE</text>',
        # Bold sculptural display title
        f'  <text x="34" y="122" font-size="52" font-weight="800" letter-spacing="-0.04em" fill="{ink}">hey, i&apos;m alya<tspan fill="{accent_dot}">.</tspan></text>',
        # Editorial subtitle
        f'  <text x="36" y="156" font-size="14.5" font-weight="400" fill="{sub}">Small tools. Interactive interfaces. Ideas turned into code.</text>',
        # Live stat ticker pills
        f'  <rect x="34" y="196" width="104" height="44" rx="12" fill="{pill_bg}" stroke="{pill_border}" stroke-width="1"/>',
        *h_odo_1,
        f'  <text x="72" y="223" class="mono" font-size="10" font-weight="600" fill="{muted}">REPOS</text>',
        f'  <rect x="148" y="196" width="124" height="44" rx="12" fill="{pill_bg}" stroke="{pill_border}" stroke-width="1"/>',
        *h_odo_2,
        f'  <text x="188" y="223" class="mono" font-size="10" font-weight="600" fill="{muted}">ACTIVE 90D</text>',
        f'  <rect x="282" y="196" width="106" height="44" rx="12" fill="{pill_bg}" stroke="{pill_border}" stroke-width="1"/>',
        *h_odo_3,
        f'  <text x="322" y="223" class="mono" font-size="10" font-weight="600" fill="{muted}">LANGS</text>',
        '</g>',
        '</svg>',
    ]
    return '\n'.join(out) + '\n'


def render(stats: ProfileStats, theme: str = 'dark') -> str:
    """Render the Studio Analytics Dashboard SVG synthesizing all 5 reference aesthetics."""
    is_dark = theme == 'dark'
    W, H = 900, 760
    p = f'd{theme[0]}_'

    if is_dark:
        t = {
            'outer_bg': '#0b0c10',
            'chrome_bg': '#11131a',
            'card_bg': '#131620',
            'card_border': 'rgba(255,255,255,0.085)',
            'outer_border': 'rgba(255,255,255,0.12)',
            'divider': 'rgba(255,255,255,0.075)',
            'track': '#1d2230',
            'text_primary': '#f8fafc',
            'text_secondary': '#cbd5e1',
            'text_muted': '#8b95ab',
            'text_faint': '#5c667d',
            'tab_active_bg': 'rgba(255,255,255,0.09)',
            'tab_active_ink': '#f8fafc',
            'delta_green_bg': 'rgba(34,197,94,0.16)',
            'delta_green_ink': '#4ade80',
            'delta_blue_bg': 'rgba(59,130,246,0.16)',
            'delta_blue_ink': '#60a5fa',
            'delta_violet_bg': 'rgba(168,85,247,0.16)',
            'delta_violet_ink': '#c084fc',
            'wave_a': '#3b82f6',
            'wave_a2': '#22d3ee',
            'wave_b': '#e879f9',
            'wave_b2': '#f43f5e',
            'tooltip_bg': '#1e2230',
            'tooltip_border': 'rgba(255,255,255,0.16)',
            'tooltip_ink': '#f8fafc',
            'radar_grid': 'rgba(255,255,255,0.09)',
            'radar_all': '#8b5cf6',
            'radar_rec': '#22d3ee',
            'yellow_bg': '#eefc34',
            'yellow_ink': '#0b0c10',
            'chip_bg': 'rgba(255,255,255,0.045)',
            'chip_border': 'rgba(255,255,255,0.09)',
            'dot_r': '#ff5f57',
            'dot_y': '#febc2e',
            'dot_g': '#28c840',
            'live_dot': '#4ade80',
        }
    else:
        t = {
            'outer_bg': '#f6f6f3',
            'chrome_bg': '#ffffff',
            'card_bg': '#ffffff',
            'card_border': '#e5e5e0',
            'outer_border': '#dcdcd5',
            'divider': '#ebebea',
            'track': '#f0f0ec',
            'text_primary': '#111216',
            'text_secondary': '#374151',
            'text_muted': '#6b7280',
            'text_faint': '#9ca3af',
            'tab_active_bg': '#f1f2f5',
            'tab_active_ink': '#111216',
            'delta_green_bg': 'rgba(22,163,74,0.11)',
            'delta_green_ink': '#15803d',
            'delta_blue_bg': 'rgba(37,99,235,0.10)',
            'delta_blue_ink': '#2563eb',
            'delta_violet_bg': 'rgba(147,51,234,0.10)',
            'delta_violet_ink': '#7e22ce',
            'wave_a': '#2563eb',
            'wave_a2': '#06b6d4',
            'wave_b': '#d946ef',
            'wave_b2': '#f43f5e',
            'tooltip_bg': '#111216',
            'tooltip_border': '#111216',
            'tooltip_ink': '#ffffff',
            'radar_grid': '#e5e7eb',
            'radar_all': '#6366f1',
            'radar_rec': '#f59e0b',
            'yellow_bg': '#f4ff2e',
            'yellow_ink': '#111216',
            'chip_bg': '#f7f7f5',
            'chip_border': '#e2e2dc',
            'dot_r': '#ff5f57',
            'dot_y': '#febc2e',
            'dot_g': '#28c840',
            'live_dot': '#16a34a',
        }

    core = stats.languages[:MAX_CORE_LANGUAGES]
    tail = stats.languages[MAX_CORE_LANGUAGES:]
    max_score = core[0].score if core else 1.0
    total_repos = stats.repos_with_code
    priv_pct = round(stats.private_repos / total_repos * 100) if total_repos > 0 else 0
    recent_pct = round(stats.active_recent_repos / total_repos * 100) if total_repos > 0 else 0
    top_lang_name = core[0].name if core else 'None'
    top_lang_pct_str = f'{core[0].percent:.1f}%' if core else '0.0%'

    defs: list[str] = [
        f'<clipPath id="{p}frameClip"><rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="20"/></clipPath>',
        f'<linearGradient id="{p}waveA" x1="0" y1="0" x2="1" y2="0">',
        f'  <stop offset="0%" stop-color="{t["wave_a"]}"/>',
        f'  <stop offset="100%" stop-color="{t["wave_a2"]}"/>',
        '</linearGradient>',
        f'<linearGradient id="{p}waveAFill" x1="0" y1="0" x2="0" y2="1">',
        f'  <stop offset="0%" stop-color="{t["wave_a"]}" stop-opacity="{"0.28" if is_dark else "0.18"}"/>',
        f'  <stop offset="100%" stop-color="{t["wave_a"]}" stop-opacity="0"/>',
        '</linearGradient>',
        f'<linearGradient id="{p}waveB" x1="0" y1="0" x2="1" y2="0">',
        f'  <stop offset="0%" stop-color="{t["wave_b"]}"/>',
        f'  <stop offset="100%" stop-color="{t["wave_b2"]}"/>',
        '</linearGradient>',
        f'<linearGradient id="{p}waveBFill" x1="0" y1="0" x2="0" y2="1">',
        f'  <stop offset="0%" stop-color="{t["wave_b"]}" stop-opacity="{"0.22" if is_dark else "0.14"}"/>',
        f'  <stop offset="100%" stop-color="{t["wave_b"]}" stop-opacity="0"/>',
        '</linearGradient>',
    ]

    # Rolling odometer values for the 4 KPI strip counters + Donut center + Yellow card
    d1, kpi_odo_1 = render_odometer_value(str(total_repos), 44, 114, 28, t['text_primary'], f'{p}k1', 'odo-1', 'left', 800)
    d2, kpi_odo_2 = render_odometer_value(str(stats.active_recent_repos), 258, 114, 28, t['text_primary'], f'{p}k2', 'odo-2', 'left', 800)
    d3, kpi_odo_3 = render_odometer_value(top_lang_pct_str, 472, 114, 28, t['text_primary'], f'{p}k3', 'odo-3', 'left', 800)
    d4, kpi_odo_4 = render_odometer_value(str(len(stats.languages)), 686, 114, 28, t['text_primary'], f'{p}k4', 'odo-4', 'left', 800)
    d5, donut_odo = render_odometer_value(str(total_repos), 148, 300, 34, t['text_primary'], f'{p}dn', 'odo-2', 'center', 800)
    d6, yellow_odo = render_odometer_value(f'{priv_pct}%', 678, 405, 34, t['yellow_ink'], f'{p}yl', 'odo-4', 'left', 800)
    defs += d1 + d2 + d3 + d4 + d5 + d6

    # --- COL 1: CHUNKY SEGMENTED CAPSULE DONUT (Image 4 homage) ---
    # Center (148, 294), r = 74, stroke-width = 22
    donut_cx, donut_cy, donut_r = 148.0, 294.0, 74.0
    circ = 2.0 * math.pi * donut_r
    donut_arcs: list[str] = []
    if stats.languages:
        top_donut = list(stats.languages[:5])
        other_pct = max(0.0, 100.0 - sum(l.percent for l in top_donut))
        donut_slices: list[tuple[str, float, str]] = [
            (l.name, l.percent, language_color(l.name, theme)) for l in top_donut if l.percent >= 1.0
        ]
        if other_pct >= 1.5:
            donut_slices.append(('Other', other_pct, '#475569' if is_dark else '#cbd5e1'))
        total_dpct = sum(s[1] for s in donut_slices) or 100.0
        # Generous gap so thick round-caps (radius 11px each => 22px total) stay cleanly separated!
        seg_gap = 27.0 if len(donut_slices) > 1 else 0.0
        usable_circ = max(40.0, circ - seg_gap * len(donut_slices))
        offset = 0.0
        for s_name, s_pct, s_col in donut_slices:
            seg_len = max(6.0, usable_circ * (s_pct / total_dpct))
            donut_arcs.append(
                f'  <circle cx="{donut_cx}" cy="{donut_cy}" r="{donut_r}" fill="none" '
                f'stroke="{s_col}" stroke-width="21" stroke-linecap="round" '
                f'stroke-dasharray="{seg_len:.2f} {circ:.2f}" '
                f'stroke-dashoffset="{-offset:.2f}" '
                f'transform="rotate(-90 {donut_cx} {donut_cy})"/>'
            )
            offset += seg_len + seg_gap

    # --- COL 2: GLOWING DUAL-WAVE ACTIVITY GRAPH (Images 2 & 3 homage) ---
    gx0, gx1 = 318.0, 628.0
    gy_top, gy_bot = 224.0, 384.0
    gh = gy_bot - gy_top
    months = stats.months
    max_cum = max([m.cumulative for m in months] + [10])
    # Nice rounded Y ceiling
    y_ceil = int(math.ceil(max_cum / 10.0) * 10)
    max_touched = max([m.touched for m in months] + [1])

    pts_cum: list[tuple[float, float]] = []
    pts_act: list[tuple[float, float]] = []
    n_m = max(1, len(months) - 1)
    for idx, m in enumerate(months):
        px = gx0 + (gx1 - gx0) * (idx / n_m)
        py_c = gy_bot - gh * (m.cumulative / y_ceil)
        # Scale monthly active gently onto the same canvas (up to 72% height for clear dual-wave silhouette)
        py_a = gy_bot - gh * 0.74 * (m.touched / max_touched)
        pts_cum.append((px, py_c))
        pts_act.append((px, py_a))

    cum_path = smooth_spline_path(pts_cum)
    act_path = smooth_spline_path(pts_act)
    cum_area = f'{cum_path} L {gx1:.2f},{gy_bot:.2f} L {gx0:.2f},{gy_bot:.2f} Z' if pts_cum else ''
    act_area = f'{act_path} L {gx1:.2f},{gy_bot:.2f} L {gx0:.2f},{gy_bot:.2f} Z' if pts_act else ''

    # Callout target: pick peak non-last month or strong mid-year highlight so tooltip never clips edge
    highlight_idx = len(months) - 1
    if len(months) >= 4:
        # Highlight a mid-chart peak or second-to-last if right edge is tight; keep tooltip centered inside graph
        peak_m = max(range(len(months)), key=lambda i: (months[i].touched, i))
        highlight_idx = peak_m
    hx, hy = pts_cum[highlight_idx] if pts_cum else (gx1, gy_top)
    hl_month = months[highlight_idx] if months else MonthActivity('', '', 0, 0, ())
    # Position floating tooltip cleanly inside chart bounds with generous text padding
    tip_w, tip_h = 156.0, 44.0
    tip_x = max(gx0 + 4, min(gx1 - tip_w - 4, hx - tip_w / 2.0))
    tip_y = max(gy_top - 4, min(hy - tip_h - 14, gy_top + 6))
    # If highlight is near right edge (Dec), place tooltip cleanly to the upper-left of the peak dot
    if highlight_idx >= len(months) - 2:
        tip_x = hx - tip_w - 16
        tip_y = gy_top + 4

    # --- COL 3 TOP: 5-AXIS SKILL RADAR (Image 2 homage) ---
    rcx, rcy, rr = 769.0, 260.0, 46.0
    radar_rings: list[str] = []
    radar_spokes: list[str] = []
    radar_labels: list[str] = []
    all_poly_pts: list[str] = []
    rec_poly_pts: list[str] = []
    rec_dots: list[str] = []

    num_axes = len(stats.radar)
    for ring_f in (0.33, 0.66, 1.0):
        rpts = []
        for i in range(num_axes):
            ang = math.radians(-90 + i * (360.0 / num_axes))
            rpts.append(f'{rcx + math.cos(ang) * rr * ring_f:.1f},{rcy + math.sin(ang) * rr * ring_f:.1f}')
        radar_rings.append(f'  <polygon points="{" ".join(rpts)}" fill="none" stroke="{t["radar_grid"]}" stroke-width="1"/>')

    for i, ax in enumerate(stats.radar):
        ang = math.radians(-90 + i * (360.0 / num_axes))
        ex = rcx + math.cos(ang) * rr
        ey = rcy + math.sin(ang) * rr
        radar_spokes.append(f'  <line x1="{rcx}" y1="{rcy}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="{t["radar_grid"]}" stroke-width="1"/>')

        lx = rcx + math.cos(ang) * (rr + 14)
        ly = rcy + math.sin(ang) * (rr + 13) + 3
        anchor = 'middle'
        if math.cos(ang) > 0.35:
            anchor = 'start'
            lx -= 4
        elif math.cos(ang) < -0.35:
            anchor = 'end'
            lx += 4
        radar_labels.append(
            f'  <text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" class="mono" font-size="8.5" '
            f'font-weight="600" fill="{t["text_muted"]}">{html.escape(ax.name)}</text>'
        )

        # Keep minimum 0.16 radius so polygon stays geometrically legible
        av = max(0.16, ax.all_time)
        rv = max(0.14, ax.recent)
        ax_x, ax_y = rcx + math.cos(ang) * rr * av, rcy + math.sin(ang) * rr * av
        rx_x, rx_y = rcx + math.cos(ang) * rr * rv, rcy + math.sin(ang) * rr * rv
        all_poly_pts.append(f'{ax_x:.1f},{ax_y:.1f}')
        rec_poly_pts.append(f'{rx_x:.1f},{rx_y:.1f}')
        rec_dots.append(f'  <circle cx="{rx_x:.1f}" cy="{rx_y:.1f}" r="2.8" fill="{t["radar_rec"]}"/>')

    # --- ROW 3 LEFT: CHUNKY TACTILE CAPSULE BARS (Image 4 homage) ---
    capsule_rows: list[str] = []
    if core:
        bar_x = 136.0
        bar_max_w = 248.0
        for idx, lang in enumerate(core):
            ry = 486.0 + idx * 27.0
            col = language_color(lang.name, theme)
            # Capsule fill width (min 26px so badge + rounded tip always looks sculptural!)
            fill_w = max(28.0, bar_max_w * (lang.score / max_score)) if max_score > 0 else 28.0
            mono_text = monogram_for(lang.name)
            badge_ink = '#0b0c10' if hex_luminance(col) > 0.58 else '#ffffff'
            repo_txt = f'{lang.repo_count}r'
            capsule_rows += [
                f'  <text x="42" y="{ry + 14:.1f}" font-size="12" font-weight="600" fill="{t["text_primary"]}">{html.escape(lang.name)}</text>',
                f'  <rect x="{bar_x:.1f}" y="{ry:.1f}" width="{bar_max_w:.1f}" height="20" rx="10" fill="{t["track"]}"/>',
                f'  <rect x="{bar_x:.1f}" y="{ry:.1f}" width="{fill_w:.1f}" height="20" rx="10" fill="{col}"/>',
                f'  <circle cx="{bar_x + 10:.1f}" cy="{ry + 10:.1f}" r="7.5" fill="rgba(0,0,0,0.16)"/>',
                f'  <text x="{bar_x + 10:.1f}" y="{ry + 13:.1f}" text-anchor="middle" class="mono" font-size="7.5" font-weight="800" fill="{badge_ink}">{html.escape(mono_text)}</text>',
                f'  <text x="444" y="{ry + 14:.1f}" text-anchor="end" class="mono" font-size="12" font-weight="700" fill="{t["text_primary"]}">{lang.percent:.1f}%</text>',
                f'  <text x="480" y="{ry + 13.5:.1f}" text-anchor="end" class="mono" font-size="10" fill="{t["text_muted"]}">{repo_txt}</text>',
            ]
    else:
        capsule_rows.append(f'  <text x="42" y="510" font-size="13" fill="{t["text_muted"]}">No language data yet.</text>')

    # --- ROW 3 RIGHT TOP: STACKED CAPSULE MONTHLY EQUALIZER (Image 4 History homage) ---
    hist_elems: list[str] = []
    hist_x0 = 538.0
    hist_col_pitch = 28.4
    hist_base_y = 588.0
    hist_max_h = 92.0
    max_m_touched = max([m.touched for m in months] + [1])

    # Subtle horizontal guide lines
    for frac in (0.33, 0.66, 1.0):
        gy = hist_base_y - hist_max_h * frac
        hist_elems.append(f'  <line x1="530" y1="{gy:.1f}" x2="860" y2="{gy:.1f}" stroke="{t["divider"]}" stroke-width="0.8"/>')

    for idx, m in enumerate(months):
        cx_m = hist_x0 + idx * hist_col_pitch
        hist_elems.append(
            f'  <text x="{cx_m:.1f}" y="604" text-anchor="middle" class="mono" font-size="8.5" font-weight="600" fill="{t["text_muted"]}">{m.label[0]}</text>'
        )
        if not m.languages or m.touched == 0:
            hist_elems.append(
                f'  <rect x="{cx_m - 4.5:.1f}" y="{hist_base_y - 2:.1f}" width="9" height="2" rx="1" fill="{t["text_faint"]}" opacity="0.45"/>'
            )
            continue

        # Sqrt scaling keeps mid-volume months (4-9 repos) rich and expressive alongside big burst months
        col_h = max(14.0, hist_max_h * math.sqrt(m.touched / max_m_touched))
        # Take up to 5 stacked language segments
        segs = m.languages[:5]
        seg_sum = sum(cnt for _, cnt in segs) or 1
        seg_gap = 2.5
        avail_h = max(8.0, col_h - seg_gap * (len(segs) - 1))
        cur_y = hist_base_y
        # Subtle staggered vertical breathing per column
        delay_s = -(idx * 0.35)
        hist_elems.append(f'  <g class="cap-col" style="animation-delay:{delay_s:.2f}s">')
        for lang_name, cnt in segs:
            sh = max(6.5, avail_h * (cnt / seg_sum))
            # Clamp inside top bound
            if cur_y - sh < hist_base_y - hist_max_h - 4:
                sh = max(5.0, cur_y - (hist_base_y - hist_max_h - 4))
            if sh < 4.5:
                break
            col = language_color(lang_name, theme)
            hist_elems.append(
                f'    <rect x="{cx_m - 4.5:.1f}" y="{cur_y - sh:.1f}" width="9" height="{sh:.1f}" rx="4.5" fill="{col}"/>'
            )
            cur_y -= (sh + seg_gap)
        hist_elems.append('  </g>')

    # --- ROW 3 RIGHT BOTTOM: TOOLKIT CHIPS (strict non-overlapping flow layout) ---
    chip_elems: list[str] = []
    if tail:
        c_start_x, c_max_x = 528.0, 860.0
        c_y, c_h, c_gx, c_gy = 656.0, 21.0, 5.0, 6.0
        max_rows = 2
        cur_x, cur_row = c_start_x, 0
        chips = [(CHIP_LABELS.get(item.name, item.name), language_color(item.name, theme)) for item in tail]
        placed: list[tuple[float, float, float, str, str]] = []
        overflow = 0

        for idx, (label, col) in enumerate(chips):
            cw = estimate_chip_width(label)
            rem = len(chips) - idx - 1

            # Wrap to next row if this chip doesn't fit on current row
            if cur_x + cw > c_max_x and cur_x > c_start_x:
                if cur_row + 1 < max_rows:
                    cur_row += 1
                    cur_x = c_start_x
                else:
                    overflow = len(chips) - idx
                    break

            # On the final row, check whether remaining chips will also need an overflow pill
            if cur_row == max_rows - 1 and rem > 0:
                more_w = max(34.0, estimate_chip_width(f'+{rem}'))
                if cur_x + cw + c_gx + more_w > c_max_x:
                    overflow = len(chips) - idx
                    break

            cy_c = c_y + cur_row * (c_h + c_gy)
            placed.append((cur_x, cy_c, cw, label, col))
            cur_x += cw + c_gx

        for px_c, py_c, pw_c, label, col in placed:
            chip_elems += [
                f'  <rect x="{px_c:.1f}" y="{py_c:.1f}" width="{pw_c:.1f}" height="{c_h}" rx="10.5" fill="{t["chip_bg"]}" stroke="{t["chip_border"]}" stroke-width="1"/>',
                f'  <circle cx="{px_c + 9.5:.1f}" cy="{py_c + c_h / 2:.1f}" r="3" fill="{col}"/>',
                f'  <text x="{px_c + 16.5:.1f}" y="{py_c + 13.8:.1f}" font-size="9.8" font-weight="500" fill="{t["text_secondary"]}">{html.escape(label)}</text>',
            ]

        if overflow > 0:
            ml = f'+{overflow}'
            mw = max(32.0, min(estimate_chip_width(ml), c_max_x - cur_x))
            cy_c = c_y + (max_rows - 1) * (c_h + c_gy)
            if cur_x + mw <= c_max_x:
                chip_elems += [
                    f'  <rect x="{cur_x:.1f}" y="{cy_c:.1f}" width="{mw:.1f}" height="{c_h}" rx="10.5" fill="{t["track"]}" stroke="{t["chip_border"]}" stroke-width="1"/>',
                    f'  <text x="{cur_x + mw / 2:.1f}" y="{cy_c + 14:.1f}" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{t["text_muted"]}">{ml}</text>',
                ]
    else:
        chip_elems.append(f'  <text x="528" y="672" font-size="11" fill="{t["text_muted"]}">All detected languages shown on the left.</text>')

    # Grid labels for dual-wave trend graph
    wave_grid: list[str] = []
    for step_i in range(4):
        frac = step_i / 3.0
        gy = gy_bot - gh * frac
        val = int(round(y_ceil * frac))
        wave_grid += [
            f'  <line x1="{gx0:.1f}" y1="{gy:.1f}" x2="{gx1:.1f}" y2="{gy:.1f}" stroke="{t["divider"]}" stroke-width="1"/>',
            f'  <text x="{gx0 - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" class="mono" font-size="8.5" fill="{t["text_faint"]}">{val}</text>',
        ]
    # X-axis labels every 2 months + Dec
    x_labels: list[str] = []
    for idx, m in enumerate(months):
        if idx % 2 == 0 or idx == len(months) - 1:
            px = gx0 + (gx1 - gx0) * (idx / n_m)
            x_labels.append(
                f'  <text x="{px:.1f}" y="{gy_bot + 18:.1f}" text-anchor="middle" class="mono" font-size="8.5" fill="{t["text_muted"]}">{m.label}</text>'
            )

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="{p}title {p}desc">',
        f'<title id="{p}title">Languages I build with — public and private studio analytics</title>',
        f'<desc id="{p}desc">Interactive animated dashboard showing {total_repos} repositories ({stats.private_repos} private, {stats.public_repos} public), {stats.active_recent_repos} active in the last 90 days, across {len(stats.languages)} languages, updated {stats.updated_date} UTC.</desc>',
        '<defs>',
        *defs,
        '</defs>',
        '<style>',
        '  .sans { font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Inter", "Helvetica Neue", Arial, sans-serif; }',
        '  .mono { font-family: "SF Mono", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; font-variant-numeric: tabular-nums; }',
        '  @keyframes pulseDot { 0% { opacity: 0.7; transform: scale(1); } 75% { opacity: 0; transform: scale(2.4); } 100% { opacity: 0; transform: scale(2.4); } }',
        '  @keyframes odo1 { 0%, 14% { transform: translateY(0); } 28%, 100% { transform: translateY(var(--step)); } }',
        '  @keyframes odo2 { 0%, 36% { transform: translateY(0); } 50%, 100% { transform: translateY(var(--step)); } }',
        '  @keyframes odo3 { 0%, 58% { transform: translateY(0); } 72%, 100% { transform: translateY(var(--step)); } }',
        '  @keyframes odo4 { 0%, 78% { transform: translateY(0); } 92%, 100% { transform: translateY(var(--step)); } }',
        '  @keyframes capFloat { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-2.5px); } }',
        '  .pulse { transform-box: fill-box; transform-origin: center; animation: pulseDot 2.5s ease-out infinite; }',
        '  .odo-1 { animation: odo1 12s cubic-bezier(0.22, 1, 0.36, 1) infinite; }',
        '  .odo-2 { animation: odo2 12s cubic-bezier(0.22, 1, 0.36, 1) infinite; }',
        '  .odo-3 { animation: odo3 12s cubic-bezier(0.22, 1, 0.36, 1) infinite; }',
        '  .odo-4 { animation: odo4 12s cubic-bezier(0.22, 1, 0.36, 1) infinite; }',
        '  .cap-col { animation: capFloat 4.2s ease-in-out infinite; }',
        '  @media (prefers-reduced-motion: reduce) { .pulse, .odo-1, .odo-2, .odo-3, .odo-4, .cap-col { animation: none !important; } }',
        '</style>',
        f'<g clip-path="url(#{p}frameClip)">',
        f'  <rect width="{W}" height="{H}" fill="{t["outer_bg"]}"/>',
        # --- TOP STUDIO WINDOW CHROME (Image 5 homage) ---
        f'  <rect x="0" y="0" width="{W}" height="46" fill="{t["chrome_bg"]}"/>',
        f'  <line x1="0" y1="46" x2="{W}" y2="46" stroke="{t["divider"]}" stroke-width="1"/>',
        '</g>',
        f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="20" fill="none" stroke="{t["outer_border"]}" stroke-width="1"/>',
        '<g class="sans">',
        # macOS dots
        f'  <circle cx="26" cy="23" r="5" fill="{t["dot_r"]}"/>',
        f'  <circle cx="44" cy="23" r="5" fill="{t["dot_y"]}"/>',
        f'  <circle cx="62" cy="23" r="5" fill="{t["dot_g"]}"/>',
        # Window tabs
        f'  <rect x="92" y="11" width="84" height="24" rx="8" fill="{t["tab_active_bg"]}"/>',
        f'  <text x="134" y="26.5" text-anchor="middle" font-size="11.5" font-weight="600" fill="{t["tab_active_ink"]}">Overview</text>',
        f'  <text x="208" y="26.5" text-anchor="middle" font-size="11.5" font-weight="500" fill="{t["text_muted"]}">Stack</text>',
        f'  <text x="268" y="26.5" text-anchor="middle" font-size="11.5" font-weight="500" fill="{t["text_muted"]}">Activity</text>',
        # Right live status badge
        f'  <circle cx="662" cy="23" r="3.5" fill="{t["live_dot"]}" class="pulse"/>',
        f'  <circle cx="662" cy="23" r="3.5" fill="{t["live_dot"]}"/>',
        f'  <text x="673" y="26.5" class="mono" font-size="9.5" font-weight="600" letter-spacing="0.06em" fill="{t["text_muted"]}">PUBLIC + PRIVATE · SYNCED DAILY</text>',
        # --- ROW 1: 4-COLUMN MOVING ODOMETER KPI STRIP (Images 5 & 3 homage) ---
        f'  <rect x="24" y="60" width="852" height="88" rx="16" fill="{t["card_bg"]}" stroke="{t["card_border"]}" stroke-width="1"/>',
        f'  <line x1="237" y1="74" x2="237" y2="134" stroke="{t["divider"]}" stroke-width="1"/>',
        f'  <line x1="450" y1="74" x2="450" y2="134" stroke="{t["divider"]}" stroke-width="1"/>',
        f'  <line x1="663" y1="74" x2="663" y2="134" stroke="{t["divider"]}" stroke-width="1"/>',
        # KPI 1
        f'  <text x="44" y="81" class="mono" font-size="9.5" font-weight="600" letter-spacing="0.08em" fill="{t["text_muted"]}">REPOS ANALYZED</text>',
        *kpi_odo_1,
        f'  <rect x="44" y="122" width="118" height="18" rx="9" fill="{t["delta_green_bg"]}"/>',
        f'  <text x="103" y="134" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{t["delta_green_ink"]}">▲ {stats.private_repos} priv · {stats.public_repos} pub</text>',
        # KPI 2
        f'  <text x="258" y="81" class="mono" font-size="9.5" font-weight="600" letter-spacing="0.08em" fill="{t["text_muted"]}">ACTIVE (90 DAYS)</text>',
        *kpi_odo_2,
        f'  <rect x="258" y="122" width="110" height="18" rx="9" fill="{t["delta_green_bg"]}"/>',
        f'  <text x="313" y="134" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{t["delta_green_ink"]}">▲ {recent_pct}% velocity</text>',
        # KPI 3
        f'  <text x="472" y="81" class="mono" font-size="9.5" font-weight="600" letter-spacing="0.08em" fill="{t["text_muted"]}">LEADING STACK</text>',
        *kpi_odo_3,
        f'  <rect x="472" y="122" width="116" height="18" rx="9" fill="{t["delta_blue_bg"]}"/>',
        f'  <text x="530" y="134" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{t["delta_blue_ink"]}">{html.escape(top_lang_name)} · #1</text>',
        # KPI 4
        f'  <text x="686" y="81" class="mono" font-size="9.5" font-weight="600" letter-spacing="0.08em" fill="{t["text_muted"]}">LANGUAGES USED</text>',
        *kpi_odo_4,
        f'  <rect x="686" y="122" width="114" height="18" rx="9" fill="{t["delta_violet_bg"]}"/>',
        f'  <text x="743" y="134" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{t["delta_violet_ink"]}">● 5 skill axes</text>',
        # --- ROW 2 COL 1: CHUNKY SEGMENTED CAPSULE DONUT (Image 4 homage) ---
        f'  <rect x="24" y="162" width="248" height="270" rx="16" fill="{t["card_bg"]}" stroke="{t["card_border"]}" stroke-width="1"/>',
        f'  <text x="42" y="187" font-size="13" font-weight="700" fill="{t["text_primary"]}">Stack Mix</text>',
        f'  <text x="254" y="187" text-anchor="end" class="mono" font-size="9" font-weight="600" fill="{t["text_muted"]}">TOP SEGMENTS</text>',
        f'  <circle cx="{donut_cx}" cy="{donut_cy}" r="{donut_r}" fill="none" stroke="{t["track"]}" stroke-width="21"/>',
        *donut_arcs,
        *donut_odo,
        f'  <text x="{donut_cx}" y="317" text-anchor="middle" class="mono" font-size="9.5" font-weight="600" letter-spacing="0.08em" fill="{t["text_muted"]}">CODE REPOS</text>',
        f'  <rect x="46" y="394" width="204" height="24" rx="12" fill="{t["track"]}"/>',
        f'  <text x="148" y="409.5" text-anchor="middle" class="mono" font-size="9.5" font-weight="600" fill="{t["text_secondary"]}">{stats.private_repos} private · {stats.public_repos} public</text>',
        # --- ROW 2 COL 2: GLOWING DUAL-WAVE MOMENTUM CURVE (Images 2 & 3 homage) ---
        f'  <rect x="286" y="162" width="362" height="270" rx="16" fill="{t["card_bg"]}" stroke="{t["card_border"]}" stroke-width="1"/>',
        f'  <text x="304" y="187" font-size="13" font-weight="700" fill="{t["text_primary"]}">Build Momentum</text>',
        f'  <circle cx="486" cy="183" r="3.5" fill="{t["wave_a"]}"/>',
        f'  <text x="494" y="187" font-size="10" font-weight="500" fill="{t["text_muted"]}">Cumulative</text>',
        f'  <circle cx="566" cy="183" r="3.5" fill="{t["wave_b"]}"/>',
        f'  <text x="574" y="187" font-size="10" font-weight="500" fill="{t["text_muted"]}">Monthly</text>',
        *wave_grid,
        *x_labels,
        # Area fills & smooth dual splines
        f'  <path d="{cum_area}" fill="url(#{p}waveAFill)"/>' if cum_area else '',
        f'  <path d="{act_area}" fill="url(#{p}waveBFill)"/>' if act_area else '',
        f'  <path d="{act_path}" fill="none" stroke="url(#{p}waveB)" stroke-width="2.2" stroke-linecap="round" opacity="0.9"/>' if act_path else '',
        f'  <path id="{p}cumLine" d="{cum_path}" fill="none" stroke="url(#{p}waveA)" stroke-width="2.8" stroke-linecap="round"/>' if cum_path else '',
        # Vertical dashed crosshair at highlight point
        f'  <line x1="{hx:.1f}" y1="{hy:.1f}" x2="{hx:.1f}" y2="{gy_bot:.1f}" stroke="{t["text_faint"]}" stroke-width="1" stroke-dasharray="3 3" opacity="0.7"/>',
        f'  <circle cx="{hx:.1f}" cy="{hy:.1f}" r="4.5" fill="{t["card_bg"]}" stroke="{t["wave_a2"]}" stroke-width="2.5"/>',
        # Live gliding tracer beacon moving smoothly along the cumulative curve!
        *(
            [
                f'  <circle r="7.5" fill="{t["wave_a2"]}" opacity="0.28">'
                f'    <animateMotion dur="7.5s" repeatCount="indefinite" path="{cum_path}"/>'
                f'  </circle>',
                f'  <circle r="3.5" fill="{t["wave_a2"]}" stroke="{t["card_bg"]}" stroke-width="1.5">'
                f'    <animateMotion dur="7.5s" repeatCount="indefinite" path="{cum_path}"/>'
                f'  </circle>',
            ]
            if cum_path
            else []
        ),
        # Floating glass tooltip callout (Image 2 & 3 homage)
        f'  <rect x="{tip_x:.1f}" y="{tip_y:.1f}" width="{tip_w:.1f}" height="{tip_h:.1f}" rx="10" fill="{t["tooltip_bg"]}" stroke="{t["tooltip_border"]}" stroke-width="1"/>',
        f'  <text x="{tip_x + 11:.1f}" y="{tip_y + 17:.1f}" class="mono" font-size="9" font-weight="600" fill="#94a3b8">{html.escape(hl_month.label)} {hl_month.key[:4]}</text>',
        f'  <text x="{tip_x + 11:.1f}" y="{tip_y + 33:.1f}" class="mono" font-size="11.5" font-weight="700" fill="{t["tooltip_ink"]}">{hl_month.cumulative} total · +{hl_month.touched} act</text>',
        # --- ROW 2 COL 3 TOP: 5-AXIS SKILL RADAR (Image 2 homage) ---
        f'  <rect x="662" y="162" width="214" height="166" rx="16" fill="{t["card_bg"]}" stroke="{t["card_border"]}" stroke-width="1"/>',
        f'  <text x="678" y="185" font-size="12.5" font-weight="700" fill="{t["text_primary"]}">Skill Radar</text>',
        f'  <circle cx="792" cy="181" r="3" fill="{t["radar_all"]}"/>',
        f'  <text x="798" y="184.5" font-size="8.5" fill="{t["text_muted"]}">All</text>',
        f'  <circle cx="826" cy="181" r="3" fill="{t["radar_rec"]}"/>',
        f'  <text x="832" y="184.5" font-size="8.5" fill="{t["text_muted"]}">90d</text>',
        *radar_rings,
        *radar_spokes,
        f'  <polygon points="{" ".join(all_poly_pts)}" fill="{t["radar_all"]}" fill-opacity="0.22" stroke="{t["radar_all"]}" stroke-width="1.6"/>',
        f'  <polygon points="{" ".join(rec_poly_pts)}" fill="{t["radar_rec"]}" fill-opacity="0.24" stroke="{t["radar_rec"]}" stroke-width="1.8"/>',
        *rec_dots,
        *radar_labels,
        # --- ROW 2 COL 3 BOTTOM: VIVID ELECTRIC-YELLOW SWISS ACCENT TILE (Image 4 homage!) ---
        f'  <rect x="662" y="340" width="214" height="92" rx="16" fill="{t["yellow_bg"]}"/>',
        f'  <text x="678" y="361" class="mono" font-size="9" font-weight="700" letter-spacing="0.08em" fill="{t["yellow_ink"]}" opacity="0.72">PRIVATE WORK SHARE</text>',
        *yellow_odo,
        f'  <text x="678" y="421" class="mono" font-size="9.5" font-weight="700" fill="{t["yellow_ink"]}" opacity="0.78">{stats.private_repos} of {total_repos} repos private</text>',
        # Minimal geometric Swiss ring icon in corner of yellow tile (echoing Image 4)
        f'  <circle cx="848" cy="396" r="14" fill="none" stroke="{t["yellow_ink"]}" stroke-width="1.6"/>',
        f'  <circle cx="848" cy="396" r="5" fill="{t["yellow_ink"]}"/>',
        # --- ROW 3 LEFT: CHUNKY TACTILE CAPSULE BARS (Image 4 Categories homage) ---
        f'  <rect x="24" y="446" width="474" height="268" rx="16" fill="{t["card_bg"]}" stroke="{t["card_border"]}" stroke-width="1"/>',
        f'  <text x="42" y="471" font-size="13" font-weight="700" fill="{t["text_primary"]}">Core Languages</text>',
        f'  <text x="480" y="471" text-anchor="end" class="mono" font-size="9" font-weight="600" fill="{t["text_muted"]}">WEIGHTED SHARE · REPOS</text>',
        *capsule_rows,
        # --- ROW 3 RIGHT TOP: STACKED CAPSULE MONTHLY EQUALIZER (Image 4 History homage) ---
        f'  <rect x="512" y="446" width="364" height="170" rx="16" fill="{t["card_bg"]}" stroke="{t["card_border"]}" stroke-width="1"/>',
        f'  <text x="530" y="471" font-size="13" font-weight="700" fill="{t["text_primary"]}">History</text>',
        f'  <text x="860" y="471" text-anchor="end" class="mono" font-size="9" font-weight="600" fill="{t["text_muted"]}">12-MONTH LANGUAGE CAPSULES</text>',
        *hist_elems,
        # --- ROW 3 RIGHT BOTTOM: TOOLKIT CHIPS ---
        f'  <rect x="512" y="628" width="364" height="86" rx="16" fill="{t["card_bg"]}" stroke="{t["card_border"]}" stroke-width="1"/>',
        f'  <text x="528" y="647" class="mono" font-size="9" font-weight="700" letter-spacing="0.08em" fill="{t["text_muted"]}">ALSO IN THE TOOLKIT</text>',
        f'  <text x="860" y="647" text-anchor="end" class="mono" font-size="9" font-weight="600" fill="{t["text_faint"]}">+{len(tail)} MORE</text>',
        *chip_elems,
        # --- FOOTER ---
        f'  <text x="26" y="741" class="mono" font-size="9.5" fill="{t["text_faint"]}">Outlier-resistant · per-repo normalized · 1 MB log cap · recency weighted · excludes forks</text>',
        f'  <text x="874" y="741" text-anchor="end" class="mono" font-size="9.5" fill="{t["text_muted"]}">Updated {stats.updated_date} UTC</text>',
        '</g>',
        '</svg>',
    ]
    return '\n'.join(line for line in out if line != '') + '\n'


def build_header_section() -> str:
    return (
        '\n\n'
        '<p align="center">\n'
        '  <img alt="alya. small tools, interactive interfaces, ideas turned into code." src="assets/poster.svg" width="100%" />\n'
        '</p>\n\n'
    )


def build_readme_section() -> str:
    return (
        '\n\n'
        '<p align="center">\n'
        '  <picture>\n'
        '    <source media="(prefers-color-scheme: dark)" srcset="assets/languages-dark.svg" />\n'
        '    <source media="(prefers-color-scheme: light)" srcset="assets/languages-light.svg" />\n'
        '    <img alt="Languages I build with across public and private repositories" src="assets/languages-dark.svg" />\n'
        '  </picture>\n'
        '</p>\n\n'
        '<details>\n'
        '<summary><sub>How this is estimated (public + private, outlier-resistant)</sub></summary>\n\n'
        '<sub>\n'
        'Refreshed daily across all accessible owned public and private repositories (forks and this profile repo excluded; private repo names and code are never logged or published). '
        'Instead of raw byte totals—which a single vendored or generated repository can skew—each repository\'s language mix is normalized to 100%, weighted by log-scaled project size (capped at 1 MB) and gentle recency/archive factors.\n'
        '</sub>\n\n'
        '</details>\n\n'
    )


def replace_section(content: str, start: str, end: str, body: str) -> str:
    if content.count(start) != 1 or content.count(end) != 1 or content.index(start) > content.index(end):
        raise ValueError('Missing or invalid markers')
    return content.split(start)[0] + start + body + end + content.split(end)[1]


def main() -> None:
    token = (os.environ.get('PROFILE_STATS_TOKEN') or '').strip()
    if not token:
        raise ValueError('Missing token')
    owner = os.environ.get('PROFILE_OWNER', 'alyasewar')
    stats = collect(owner, token)
    try:
        shipped, hours = poster.collect_public_extras(owner, token, request)
    except Exception:
        # Public-only extras are optional; the poster falls back to placeholders.
        shipped, hours = [], None

    readme_path = Path('README.md')
    readme = readme_path.read_text()
    updated = replace_section(readme, START, END, build_readme_section())
    if HEADER_START in updated and HEADER_END in updated:
        updated = replace_section(updated, HEADER_START, HEADER_END, build_header_section())

    header_dark = render_header(stats, theme='dark')
    header_light = render_header(stats, theme='light')
    dash_dark = render(stats, theme='dark')
    dash_light = render(stats, theme='light')

    assets_dir = Path('assets')
    assets_dir.mkdir(exist_ok=True)
    (assets_dir / 'header-dark.svg').write_text(header_dark)
    (assets_dir / 'header-light.svg').write_text(header_light)
    (assets_dir / 'languages-dark.svg').write_text(dash_dark)
    (assets_dir / 'languages-light.svg').write_text(dash_light)
    (assets_dir / 'languages.svg').write_text(dash_dark)
    (assets_dir / 'poster.svg').write_text(poster.render_poster(stats, shipped, hours))

    readme_path.write_text(updated)


if __name__ == '__main__':
    try:
        main()
    except urllib.error.HTTPError as exc:
        # Never log URLs or response details that could include private repo names.
        if exc.code == 401:
            print('Language refresh failed (HTTP 401): PROFILE_STATS_TOKEN is expired, revoked, or invalid. Renew it and update the repository secret. No partial results committed.', file=sys.stderr)
        elif exc.code == 403:
            print('Language refresh failed (HTTP 403): PROFILE_STATS_TOKEN lacks required permissions (needs Metadata: Read-only) or hit an API rate limit. No partial results committed.', file=sys.stderr)
        else:
            print(f'Language refresh failed (HTTP {exc.code}). Check API availability and PROFILE_STATS_TOKEN. No partial results committed.', file=sys.stderr)
        sys.exit(1)
    except Exception:
        # Exceptions can contain private repository URLs; do not print them.
        print('Language refresh failed. Check PROFILE_STATS_TOKEN access/expiry, API availability, and README markers. No partial results committed.', file=sys.stderr)
        sys.exit(1)
