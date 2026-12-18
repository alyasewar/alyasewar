"""Compute outlier-resistant public+private language telemetry and render dark/light SVGs.

Privacy invariant: only aggregate language metrics, aggregate repo counts, and an update date
are published. Private repository names, URLs, source code, and per-repo breakdowns are never
written to output files or logged.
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

START = '<!-- LANGUAGES:START -->'
END = '<!-- LANGUAGES:END -->'

# Outlier-resistant weighting constants
SIZE_LOG_CAP = 3.0          # log10(KB + 1) cap ~= 1 MB so vendored/monorepo outliers cannot dominate
RECENCY_FLOOR = 0.45        # older active repos retain meaningful credit
RECENCY_SPAN = 0.55         # additional weight for recently pushed repos
RECENCY_HALF_LIFE_DAYS = 365.0
ARCHIVED_FACTOR = 0.60      # archived repos keep historical credit at reduced weight
ACTIVE_WINDOW_DAYS = 90
MAX_CORE_LANGUAGES = 9

# Official GitHub Linguist palette (with light-mode contrast refinements where needed)
LANGUAGE_COLORS_DARK: dict[str, str] = {
    'TypeScript': '#3178c6',
    'JavaScript': '#f1e05a',
    'CSS': '#8b5cf6',
    'HTML': '#e34c26',
    'Python': '#3b82f6',
    'C++': '#f34b7d',
    'Rust': '#dea584',
    'C': '#94a3b8',
    'Swift': '#f05138',
    'Go': '#00add8',
    'Jupyter Notebook': '#da5b0b',
    'Shell': '#89e051',
    'Objective-C++': '#6866fb',
    'Objective-C': '#438eff',
    'Vue': '#41b883',
    'Svelte': '#ff3e00',
    'SCSS': '#c6538c',
    'TeX': '#4d9a2a',
    'CMake': '#da3434',
    'TSQL': '#e38c00',
    'PLpgSQL': '#336790',
    'SQL': '#e38c00',
    'Makefile': '#65a30d',
    'Dockerfile': '#38bdf8',
    'Java': '#b07219',
    'Kotlin': '#a97bff',
    'C#': '#178600',
    'Ruby': '#cc342d',
    'PHP': '#777bb4',
    'Dart': '#00b4ab',
    'Zig': '#ec915c',
    'Lua': '#5b7cfa',
    'R': '#198ce7',
    'Scala': '#c22d40',
    'Elixir': '#9b6dff',
    'Haskell': '#8f72d9',
    'GLSL': '#5686a5',
    'WGSL': '#3b9eff',
    'Metal': '#8f9ba8',
    'Astro': '#ff5a03',
    'MDX': '#fcb32c',
}

LANGUAGE_COLORS_LIGHT: dict[str, str] = {
    **LANGUAGE_COLORS_DARK,
    'JavaScript': '#ca9a04',
    'CSS': '#7c3aed',
    'Python': '#2563eb',
    'Rust': '#c26d3a',
    'C': '#475569',
    'Shell': '#16a34a',
    'Dockerfile': '#0284c7',
}

DOMAIN_ORDER = ('Web & UI', 'Systems & Native', 'Scripting & Data')

DOMAIN_MAP: dict[str, str] = {
    'TypeScript': 'Web & UI',
    'JavaScript': 'Web & UI',
    'HTML': 'Web & UI',
    'CSS': 'Web & UI',
    'SCSS': 'Web & UI',
    'Sass': 'Web & UI',
    'Less': 'Web & UI',
    'Vue': 'Web & UI',
    'Svelte': 'Web & UI',
    'Astro': 'Web & UI',
    'MDX': 'Web & UI',
    'C++': 'Systems & Native',
    'Rust': 'Systems & Native',
    'C': 'Systems & Native',
    'Swift': 'Systems & Native',
    'Objective-C++': 'Systems & Native',
    'Objective-C': 'Systems & Native',
    'Zig': 'Systems & Native',
    'Assembly': 'Systems & Native',
    'GLSL': 'Systems & Native',
    'WGSL': 'Systems & Native',
    'Metal': 'Systems & Native',
    'Kotlin': 'Systems & Native',
    'Dart': 'Systems & Native',
    'C#': 'Systems & Native',
    'Java': 'Systems & Native',
    'Python': 'Scripting & Data',
    'Go': 'Scripting & Data',
    'Jupyter Notebook': 'Scripting & Data',
    'Shell': 'Scripting & Data',
    'TSQL': 'Scripting & Data',
    'PLpgSQL': 'Scripting & Data',
    'SQL': 'Scripting & Data',
    'R': 'Scripting & Data',
    'Ruby': 'Scripting & Data',
    'PHP': 'Scripting & Data',
    'Lua': 'Scripting & Data',
    'Elixir': 'Scripting & Data',
    'Scala': 'Scripting & Data',
    'Haskell': 'Scripting & Data',
}

DOMAIN_META: dict[str, dict[str, str]] = {
    'Web & UI': {'dark': '#38bdf8', 'light': '#0284c7', 'accent': '#3178c6'},
    'Systems & Native': {'dark': '#f472b6', 'light': '#db2777', 'accent': '#f34b7d'},
    'Scripting & Data': {'dark': '#a78bfa', 'light': '#7c3aed', 'accent': '#8b5cf6'},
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
class DomainStat:
    name: str
    percent: float
    top_languages: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class ProfileStats:
    languages: tuple[LanguageStat, ...]
    domains: tuple[DomainStat, ...]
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


def compute_stats(
    repo_records: list[tuple[dict, dict[str, int]]],
    now: datetime.datetime | None = None,
) -> ProfileStats:
    """Aggregate language telemetry with per-repo normalization, capped log-size, and recency."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    scores: collections.Counter[str] = collections.Counter()
    repo_counts: collections.Counter[str] = collections.Counter()
    primary_counts: collections.Counter[str] = collections.Counter()
    recent_counts: collections.Counter[str] = collections.Counter()
    domain_scores: collections.Counter[str] = collections.Counter()
    domain_lang_scores: dict[str, collections.Counter[str]] = {
        d: collections.Counter() for d in DOMAIN_ORDER
    }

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

        for language, size in clean_langs.items():
            share = size / total_bytes
            weighted = share * repo_weight
            scores[language] += weighted
            repo_counts[language] += 1
            if is_recent:
                recent_counts[language] += 1

            domain = DOMAIN_MAP.get(language)
            if domain:
                domain_scores[domain] += weighted
                domain_lang_scores[domain][language] += weighted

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

    domain_total = sum(domain_scores.values())
    domain_stats = tuple(
        DomainStat(
            name=domain,
            percent=(domain_scores[domain] / domain_total * 100.0) if domain_total > 0 else 0.0,
            top_languages=tuple(
                lang for lang, _ in domain_lang_scores[domain].most_common(4)
            ),
        )
        for domain in DOMAIN_ORDER
    )

    return ProfileStats(
        languages=language_stats,
        domains=domain_stats,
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
    lightness = 65 if theme == 'dark' else 44
    return f'hsl({hue}, 70%, {lightness}%)'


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


def estimate_chip_width(label: str) -> float:
    # Tuned for 10px system-ui / SF Pro Medium + 6px dot + crisp compact horizontal padding
    narrow = set('ijlI1tfr.,:;!| ')
    wide = set('WMm@%&')
    text_w = 0.0
    for ch in label:
        if ch in narrow:
            text_w += 3.5
        elif ch in wide:
            text_w += 8.0
        elif ch.isupper():
            text_w += 6.3
        else:
            text_w += 5.6
    return round(22.5 + text_w, 1)


def format_percent(percent: float) -> str:
    if percent < 0.1:
        return '&lt;0.1%'
    return f'{percent:.1f}%'


def render(stats: ProfileStats, theme: str = 'dark') -> str:
    is_dark = theme == 'dark'
    W, H = 880, 548

    # Theme design tokens
    if is_dark:
        t = {
            'bg_top': '#0d1220',
            'bg_bot': '#080b14',
            'card_border_top': 'rgba(255,255,255,0.13)',
            'card_border_bot': 'rgba(255,255,255,0.04)',
            'panel_bg': 'rgba(255,255,255,0.032)',
            'panel_border': 'rgba(255,255,255,0.075)',
            'pill_bg': 'rgba(255,255,255,0.045)',
            'pill_border': 'rgba(255,255,255,0.085)',
            'chip_bg': 'rgba(255,255,255,0.045)',
            'chip_border': 'rgba(255,255,255,0.09)',
            'track': 'rgba(255,255,255,0.075)',
            'divider': 'rgba(255,255,255,0.075)',
            'gap_stroke': '#0b0f1b',
            'text_primary': '#f8fafc',
            'text_secondary': '#cbd5e1',
            'text_muted': '#8b9ab5',
            'text_faint': '#64748b',
            'eyebrow_bg': 'rgba(52,211,153,0.10)',
            'eyebrow_border': 'rgba(52,211,153,0.28)',
            'eyebrow_text': '#6ee7b7',
            'dot_live': '#34d399',
            'kpi_2': '#38bdf8',
            'kpi_3': '#c084fc',
            'priv_a': '#8b5cf6',
            'priv_b': '#6366f1',
            'pub_a': '#22d3ee',
            'pub_b': '#10b981',
            'grid_dot': 'rgba(255,255,255,0.045)',
            'glow_1': '#3178c6',
            'glow_2': '#8b5cf6',
            'glow_3': '#f472b6',
            'glow_op_1': '0.16',
            'glow_op_2': '0.13',
            'glow_op_3': '0.07',
            'ribbon_glow_op': '0.35',
            'other_color': '#475569',
        }
    else:
        t = {
            'bg_top': '#ffffff',
            'bg_bot': '#f6f8fc',
            'card_border_top': '#d8e1ee',
            'card_border_bot': '#e2e8f0',
            'panel_bg': 'rgba(255,255,255,0.78)',
            'panel_border': '#e2e8f0',
            'pill_bg': '#ffffff',
            'pill_border': '#e2e8f0',
            'chip_bg': '#f8fafc',
            'chip_border': '#dce4f0',
            'track': '#e8eef7',
            'divider': '#e2e8f0',
            'gap_stroke': '#ffffff',
            'text_primary': '#0f172a',
            'text_secondary': '#334155',
            'text_muted': '#64748b',
            'text_faint': '#94a3b8',
            'eyebrow_bg': 'rgba(16,185,129,0.09)',
            'eyebrow_border': 'rgba(16,185,129,0.28)',
            'eyebrow_text': '#047857',
            'dot_live': '#10b981',
            'kpi_2': '#0284c7',
            'kpi_3': '#7c3aed',
            'priv_a': '#7c3aed',
            'priv_b': '#4f46e5',
            'pub_a': '#06b6d4',
            'pub_b': '#10b981',
            'grid_dot': 'rgba(15,23,42,0.04)',
            'glow_1': '#3b82f6',
            'glow_2': '#8b5cf6',
            'glow_3': '#ec4899',
            'glow_op_1': '0.08',
            'glow_op_2': '0.07',
            'glow_op_3': '0.04',
            'ribbon_glow_op': '0.18',
            'other_color': '#94a3b8',
        }

    core = stats.languages[:MAX_CORE_LANGUAGES]
    tail = stats.languages[MAX_CORE_LANGUAGES:]
    max_score = core[0].score if core else 1.0

    # Unique prefix per theme prevents gradient ID collisions if both SVGs are ever embedded inline
    p = f'{theme[0]}_'

    # Build per-language bar gradients
    bar_defs: list[str] = []
    for idx, lang in enumerate(core):
        c1 = language_color(lang.name, theme)
        c2 = lighten_hex(c1, 0.22 if is_dark else 0.14)
        bar_defs.append(
            f'<linearGradient id="{p}bar{idx}" x1="0" y1="0" x2="1" y2="0">'
            f'<stop offset="0%" stop-color="{c1}"/>'
            f'<stop offset="100%" stop-color="{c2}"/>'
            f'</linearGradient>'
        )

    # Ribbon geometry (x=28..852, width=824)
    rx, ry, rw, rh = 28.0, 100.0, 824.0, 14.0
    ribbon_segments: list[tuple[float, float, str]] = []
    if stats.languages:
        cursor = rx
        core_pct_sum = sum(item.percent for item in core)
        tail_pct = max(0.0, 100.0 - core_pct_sum)
        seg_specs: list[tuple[float, str]] = [
            (item.percent, language_color(item.name, theme)) for item in core if item.percent > 0
        ]
        if tail_pct >= 0.4:
            seg_specs.append((tail_pct, t['other_color']))
        total_seg_pct = sum(pct for pct, _ in seg_specs) or 100.0
        gap = 2.0
        usable_w = rw - gap * max(0, len(seg_specs) - 1)
        for i, (pct, col) in enumerate(seg_specs):
            seg_w = usable_w * (pct / total_seg_pct)
            if i == len(seg_specs) - 1:
                seg_w = max(0.0, rx + rw - cursor)
            ribbon_segments.append((cursor, seg_w, col))
            cursor += seg_w + gap

    # Donut ring math (Private vs Public)
    donut_cx, donut_cy, donut_r = 626.0, 282.0, 38.0
    circumference = 2.0 * math.pi * donut_r
    total_repos = stats.repos_with_code
    priv_ratio = (stats.private_repos / total_repos) if total_repos > 0 else 0.0
    pub_ratio = (stats.public_repos / total_repos) if total_repos > 0 else 0.0
    priv_pct_int = round(priv_ratio * 100)
    pub_pct_int = 100 - priv_pct_int if total_repos > 0 else 0
    recent_ratio = (stats.active_recent_repos / total_repos) if total_repos > 0 else 0.0
    recent_pct_int = round(recent_ratio * 100)

    # Leave a clean gap accounting for stroke-linecap="round" (each cap adds stroke_width/2 = 4.75px)
    arc_gap = 14.0 if (stats.private_repos > 0 and stats.public_repos > 0) else 0.0
    priv_len = max(2.0, circumference * priv_ratio - arc_gap) if stats.private_repos > 0 else 0.0
    pub_len = max(2.0, circumference * pub_ratio - arc_gap) if stats.public_repos > 0 else 0.0
    priv_offset = -(arc_gap / 2.0) if arc_gap > 0 else 0.0
    pub_offset = -(circumference * priv_ratio + arc_gap / 2.0) if arc_gap > 0 else 0.0

    # Start assembling SVG
    out: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="{p}title {p}desc">',
        f'<title id="{p}title">Languages I build with across public and private repositories</title>',
        f'<desc id="{p}desc">Outlier-resistant weighted language mix across {stats.repos_with_code} accessible owned repositories ({stats.private_repos} private, {stats.public_repos} public), updated {stats.updated_date} UTC.</desc>',
        '<defs>',
        f'<linearGradient id="{p}bg" x1="0" y1="0" x2="0.4" y2="1">',
        f'  <stop offset="0%" stop-color="{t["bg_top"]}"/>',
        f'  <stop offset="100%" stop-color="{t["bg_bot"]}"/>',
        '</linearGradient>',
        f'<linearGradient id="{p}frame" x1="0" y1="0" x2="0" y2="1">',
        f'  <stop offset="0%" stop-color="{t["card_border_top"]}"/>',
        f'  <stop offset="100%" stop-color="{t["card_border_bot"]}"/>',
        '</linearGradient>',
        f'<radialGradient id="{p}glow1" cx="12%" cy="8%" r="46%">',
        f'  <stop offset="0%" stop-color="{t["glow_1"]}" stop-opacity="{t["glow_op_1"]}"/>',
        f'  <stop offset="100%" stop-color="{t["glow_1"]}" stop-opacity="0"/>',
        '</radialGradient>',
        f'<radialGradient id="{p}glow2" cx="88%" cy="14%" r="42%">',
        f'  <stop offset="0%" stop-color="{t["glow_2"]}" stop-opacity="{t["glow_op_2"]}"/>',
        f'  <stop offset="100%" stop-color="{t["glow_2"]}" stop-opacity="0"/>',
        '</radialGradient>',
        f'<radialGradient id="{p}glow3" cx="84%" cy="92%" r="36%">',
        f'  <stop offset="0%" stop-color="{t["glow_3"]}" stop-opacity="{t["glow_op_3"]}"/>',
        f'  <stop offset="100%" stop-color="{t["glow_3"]}" stop-opacity="0"/>',
        '</radialGradient>',
        f'<linearGradient id="{p}privGrad" x1="0" y1="0" x2="1" y2="1">',
        f'  <stop offset="0%" stop-color="{t["priv_a"]}"/>',
        f'  <stop offset="100%" stop-color="{t["priv_b"]}"/>',
        '</linearGradient>',
        f'<linearGradient id="{p}pubGrad" x1="0" y1="0" x2="1" y2="1">',
        f'  <stop offset="0%" stop-color="{t["pub_a"]}"/>',
        f'  <stop offset="100%" stop-color="{t["pub_b"]}"/>',
        '</linearGradient>',
        f'<linearGradient id="{p}velGrad" x1="0" y1="0" x2="1" y2="0">',
        f'  <stop offset="0%" stop-color="{t["pub_a"]}"/>',
        f'  <stop offset="100%" stop-color="{t["pub_b"]}"/>',
        '</linearGradient>',
        f'<pattern id="{p}dots" width="22" height="22" patternUnits="userSpaceOnUse">',
        f'  <circle cx="1.5" cy="1.5" r="1" fill="{t["grid_dot"]}"/>',
        '</pattern>',
        f'<clipPath id="{p}cardClip"><rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="22"/></clipPath>',
        f'<clipPath id="{p}ribbonClip"><rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="7"/></clipPath>',
        f'<filter id="{p}ribbonBlur" x="-4%" y="-120%" width="108%" height="340%">',
        '  <feGaussianBlur stdDeviation="7"/>',
        '</filter>',
        *bar_defs,
        '</defs>',
        '<style>',
        f'  .sans {{ font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Inter, Helvetica, Arial, sans-serif; }}',
        f'  .mono {{ font-family: "SF Mono", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-variant-numeric: tabular-nums; }}',
        '  @keyframes pulseRing { 0% { opacity: 0.6; transform: scale(1); } 70% { opacity: 0; transform: scale(2.15); } 100% { opacity: 0; transform: scale(2.15); } }',
        '  .pulse { transform-box: fill-box; transform-origin: center; animation: pulseRing 2.8s cubic-bezier(0.22, 1, 0.36, 1) infinite; }',
        '  @media (prefers-reduced-motion: reduce) { .pulse { animation: none !important; } }',
        '</style>',
        # Outer card background + subtle mesh glow + dot grid
        f'<g clip-path="url(#{p}cardClip)">',
        f'  <rect width="{W}" height="{H}" fill="url(#{p}bg)"/>',
        f'  <rect width="{W}" height="{H}" fill="url(#{p}dots)"/>',
        f'  <rect width="{W}" height="{H}" fill="url(#{p}glow1)"/>',
        f'  <rect width="{W}" height="{H}" fill="url(#{p}glow2)"/>',
        f'  <rect width="{W}" height="{H}" fill="url(#{p}glow3)"/>',
        '</g>',
        f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="22" fill="none" stroke="url(#{p}frame)" stroke-width="1"/>',
    ]

    # ROW 1: HEADER + KPI PILLS
    out += [
        '<g class="sans">',
        # Eyebrow badge
        f'  <rect x="28" y="24" width="204" height="22" rx="11" fill="{t["eyebrow_bg"]}" stroke="{t["eyebrow_border"]}" stroke-width="1"/>',
        f'  <circle cx="41" cy="35" r="3.5" fill="{t["dot_live"]}" class="pulse"/>',
        f'  <circle cx="41" cy="35" r="3.5" fill="{t["dot_live"]}"/>',
        f'  <text x="52" y="38.5" class="mono" font-size="9.5" font-weight="600" letter-spacing="0.09em" fill="{t["eyebrow_text"]}">LANGUAGE DNA · PUB + PRIV</text>',
        # Title
        f'  <text x="28" y="75" font-size="25" font-weight="700" letter-spacing="-0.025em" fill="{t["text_primary"]}">What I Build With</text>',
    ]

    # 3 KPI stat cards
    kpis = [
        (494, 114, str(stats.repos_with_code), 'REPOS ANALYZED', t['text_primary']),
        (618, 114, str(stats.active_recent_repos), 'ACTIVE (90D)', t['kpi_2']),
        (742, 110, str(len(stats.languages)), 'LANGUAGES', t['kpi_3']),
    ]
    for kx, kw, kval, klabel, kcolor in kpis:
        out += [
            f'  <rect x="{kx}" y="26" width="{kw}" height="52" rx="12" fill="{t["pill_bg"]}" stroke="{t["pill_border"]}" stroke-width="1"/>',
            f'  <text x="{kx + 14}" y="50" class="mono" font-size="20" font-weight="700" fill="{kcolor}">{kval}</text>',
            f'  <text x="{kx + 14}" y="67" class="mono" font-size="9" font-weight="600" letter-spacing="0.07em" fill="{t["text_muted"]}">{klabel}</text>',
        ]

    # ROW 2: HERO PROPORTIONAL SPECTRUM RIBBON
    if ribbon_segments:
        out.append(f'  <g opacity="{t["ribbon_glow_op"]}" filter="url(#{p}ribbonBlur)">')
        for sx, sw, scol in ribbon_segments:
            out.append(f'    <rect x="{sx:.2f}" y="{ry + 1:.2f}" width="{sw:.2f}" height="{rh:.2f}" rx="5" fill="{scol}"/>')
        out.append('  </g>')
        out.append(f'  <rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="7" fill="{t["track"]}"/>')
        out.append(f'  <g clip-path="url(#{p}ribbonClip)">')
        for sx, sw, scol in ribbon_segments:
            out.append(f'    <rect x="{sx:.2f}" y="{ry:.2f}" width="{sw:.2f}" height="{rh:.2f}" fill="{scol}"/>')
        out.append('  </g>')
    else:
        out.append(f'  <rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="7" fill="{t["track"]}"/>')

    # ROW 2B: 3 DOMAIN PILLAR MINI-CARDS (y=128..178)
    dom_w, dom_gap, dom_y, dom_h = 266, 13, 128, 50
    for idx, dom in enumerate(stats.domains):
        dx = 28 + idx * (dom_w + dom_gap)
        dcol = DOMAIN_META[dom.name]['dark' if is_dark else 'light']
        sub_langs = ' · '.join(CHIP_LABELS.get(n, n) for n in dom.top_languages) if dom.top_languages else 'No activity yet'
        bar_max_w = dom_w - 28
        bar_w = max(0.0, bar_max_w * min(dom.percent, 100.0) / 100.0)
        out += [
            f'  <rect x="{dx}" y="{dom_y}" width="{dom_w}" height="{dom_h}" rx="12" fill="{t["panel_bg"]}" stroke="{t["panel_border"]}" stroke-width="1"/>',
            f'  <circle cx="{dx + 16}" cy="{dom_y + 18}" r="3.5" fill="{dcol}"/>',
            f'  <text x="{dx + 26}" y="{dom_y + 22}" font-size="12" font-weight="600" fill="{t["text_primary"]}">{html.escape(dom.name)}</text>',
            f'  <text x="{dx + dom_w - 14}" y="{dom_y + 22}" text-anchor="end" class="mono" font-size="12.5" font-weight="700" fill="{dcol}">{dom.percent:.1f}%</text>',
            f'  <text x="{dx + 14}" y="{dom_y + 38}" font-size="10" fill="{t["text_muted"]}">{html.escape(sub_langs)}</text>',
            f'  <rect x="{dx + 14}" y="{dom_y + 44}" width="{bar_max_w}" height="2.5" rx="1.25" fill="{t["track"]}"/>',
            f'  <rect x="{dx + 14}" y="{dom_y + 44}" width="{bar_w:.2f}" height="2.5" rx="1.25" fill="{dcol}"/>',
        ]

    # ROW 3 LEFT PANEL: CORE LANGUAGES BREAKDOWN (x=28..550, y=192..496)
    out += [
        f'  <rect x="28" y="192" width="522" height="304" rx="16" fill="{t["panel_bg"]}" stroke="{t["panel_border"]}" stroke-width="1"/>',
        f'  <text x="46" y="216" class="mono" font-size="10" font-weight="600" letter-spacing="0.09em" fill="{t["text_muted"]}">CORE STACK BREAKDOWN</text>',
        f'  <text x="532" y="216" text-anchor="end" class="mono" font-size="9.5" letter-spacing="0.06em" fill="{t["text_faint"]}">WEIGHTED SHARE · BREADTH</text>',
        f'  <line x1="46" y1="226" x2="532" y2="226" stroke="{t["divider"]}" stroke-width="1"/>',
    ]

    if core:
        bar_x, bar_max_w = 172.0, 224.0
        for idx, lang in enumerate(core):
            row_y = 250 + idx * 28
            col = language_color(lang.name, theme)
            fill_w = max(5.0, bar_max_w * (lang.score / max_score)) if max_score > 0 else 0.0
            repo_label = f'{lang.repo_count} {"repo" if lang.repo_count == 1 else "repos"}'
            if idx > 0:
                out.append(f'  <line x1="46" y1="{row_y - 18}" x2="532" y2="{row_y - 18}" stroke="{t["divider"]}" stroke-width="0.7" opacity="0.55"/>')
            out += [
                '  <g>',
                f'    <circle cx="50" cy="{row_y - 4}" r="7.5" fill="{col}" opacity="0.18"/>',
                f'    <circle cx="50" cy="{row_y - 4}" r="4" fill="{col}"/>',
                f'    <text x="65" y="{row_y}" font-size="13" font-weight="600" fill="{t["text_primary"]}">{html.escape(lang.name)}</text>',
                f'    <rect x="{bar_x}" y="{row_y - 8}" width="{bar_max_w}" height="8" rx="4" fill="{t["track"]}"/>',
                f'    <rect x="{bar_x}" y="{row_y - 8}" width="{fill_w:.2f}" height="8" rx="4" fill="url(#{p}bar{idx})"/>',
                f'    <text x="454" y="{row_y}" text-anchor="end" class="mono" font-size="12.5" font-weight="600" fill="{t["text_primary"]}">{format_percent(lang.percent)}</text>',
                f'    <text x="532" y="{row_y - 0.5}" text-anchor="end" class="mono" font-size="10.5" fill="{t["text_muted"]}">{repo_label}</text>',
                '  </g>',
            ]
    else:
        out.append(f'  <text x="46" y="256" font-size="13" fill="{t["text_muted"]}">No language data detected yet.</text>')

    # ROW 3 RIGHT TOP CARD: PRIVATE + PUBLIC SCOPE & MOMENTUM (x=564..852, y=192..348)
    out += [
        f'  <rect x="564" y="192" width="288" height="156" rx="16" fill="{t["panel_bg"]}" stroke="{t["panel_border"]}" stroke-width="1"/>',
        f'  <text x="582" y="216" class="mono" font-size="10" font-weight="600" letter-spacing="0.09em" fill="{t["text_muted"]}">VISIBILITY &amp; MOMENTUM</text>',
        f'  <line x1="582" y1="226" x2="834" y2="226" stroke="{t["divider"]}" stroke-width="1"/>',
        # Donut ring track
        f'  <circle cx="{donut_cx}" cy="{donut_cy}" r="{donut_r}" fill="none" stroke="{t["track"]}" stroke-width="9.5"/>',
    ]
    if priv_len > 0:
        out.append(
            f'  <circle cx="{donut_cx}" cy="{donut_cy}" r="{donut_r}" fill="none" '
            f'stroke="url(#{p}privGrad)" stroke-width="9.5" stroke-linecap="round" '
            f'stroke-dasharray="{priv_len:.2f} {circumference:.2f}" '
            f'stroke-dashoffset="{priv_offset:.2f}" '
            f'transform="rotate(-90 {donut_cx} {donut_cy})"/>'
        )
    if pub_len > 0:
        out.append(
            f'  <circle cx="{donut_cx}" cy="{donut_cy}" r="{donut_r}" fill="none" '
            f'stroke="url(#{p}pubGrad)" stroke-width="9.5" stroke-linecap="round" '
            f'stroke-dasharray="{pub_len:.2f} {circumference:.2f}" '
            f'stroke-dashoffset="{pub_offset:.2f}" '
            f'transform="rotate(-90 {donut_cx} {donut_cy})"/>'
        )

    center_val = f'{priv_pct_int}%' if stats.private_repos >= stats.public_repos else f'{pub_pct_int}%'
    center_lbl = 'PRIVATE' if stats.private_repos >= stats.public_repos else 'PUBLIC'
    vel_bar_w = 148.0 * recent_ratio

    out += [
        f'  <text x="{donut_cx}" y="{donut_cy + 2}" text-anchor="middle" class="mono" font-size="16" font-weight="700" fill="{t["text_primary"]}">{center_val}</text>',
        f'  <text x="{donut_cx}" y="{donut_cy + 15}" text-anchor="middle" class="mono" font-size="8" font-weight="600" letter-spacing="0.08em" fill="{t["text_muted"]}">{center_lbl}</text>',
        # Legend next to donut
        f'  <circle cx="690" cy="252" r="4" fill="{t["priv_a"]}"/>',
        f'  <text x="700" y="256" font-size="11.5" font-weight="500" fill="{t["text_secondary"]}">Private</text>',
        f'  <text x="834" y="256" text-anchor="end" class="mono" font-size="11.5" font-weight="700" fill="{t["text_primary"]}">{stats.private_repos}</text>',
        f'  <circle cx="690" cy="274" r="4" fill="{t["pub_a"]}"/>',
        f'  <text x="700" y="278" font-size="11.5" font-weight="500" fill="{t["text_secondary"]}">Public</text>',
        f'  <text x="834" y="278" text-anchor="end" class="mono" font-size="11.5" font-weight="700" fill="{t["text_primary"]}">{stats.public_repos}</text>',
        f'  <line x1="686" y1="291" x2="834" y2="291" stroke="{t["divider"]}" stroke-width="1"/>',
        f'  <text x="686" y="308" class="mono" font-size="9.5" fill="{t["text_muted"]}">90-DAY ACTIVITY</text>',
        f'  <text x="834" y="308" text-anchor="end" class="mono" font-size="10.5" font-weight="700" fill="{t["pub_b"]}">{recent_pct_int}%</text>',
        f'  <rect x="686" y="316" width="148" height="6" rx="3" fill="{t["track"]}"/>',
        f'  <rect x="686" y="316" width="{vel_bar_w:.2f}" height="6" rx="3" fill="url(#{p}velGrad)"/>',
        f'  <text x="686" y="335" font-size="9.5" fill="{t["text_faint"]}">{stats.active_recent_repos} of {total_repos} repos pushed</text>',
    ]

    # ROW 3 RIGHT BOTTOM CARD: ALSO IN THE TOOLKIT CHIPS (x=564..852, y=362..496)
    tail_badge = f'+{len(tail)} MORE' if tail else 'COMPLETE'
    out += [
        f'  <rect x="564" y="362" width="288" height="134" rx="16" fill="{t["panel_bg"]}" stroke="{t["panel_border"]}" stroke-width="1"/>',
        f'  <text x="582" y="386" class="mono" font-size="10" font-weight="600" letter-spacing="0.09em" fill="{t["text_muted"]}">ALSO IN THE TOOLKIT</text>',
        f'  <text x="834" y="386" text-anchor="end" class="mono" font-size="9.5" font-weight="600" fill="{t["text_faint"]}">{tail_badge}</text>',
        f'  <line x1="582" y1="396" x2="834" y2="396" stroke="{t["divider"]}" stroke-width="1"/>',
    ]

    if tail:
        chip_start_x = 582.0
        chip_max_x = 834.0
        chip_y = 407.0
        chip_h = 22.0
        chip_gap_x = 5.0
        chip_gap_y = 7.0
        max_rows = 3
        cur_x = chip_start_x
        cur_row = 0
        rendered_count = 0

        # Prepare chip descriptors
        chips = [(CHIP_LABELS.get(item.name, item.name), language_color(item.name, theme)) for item in tail]
        for idx, (label, col) in enumerate(chips):
            w = estimate_chip_width(label)
            remaining_after = len(chips) - idx - 1
            # Reserve room for "+N more" if on last row and more items remain
            reserve = estimate_chip_width(f'+{remaining_after + 1} more') + chip_gap_x if remaining_after > 0 else 0.0

            if cur_x + w > chip_max_x and cur_x > chip_start_x:
                cur_row += 1
                cur_x = chip_start_x

            if cur_row >= max_rows or (cur_row == max_rows - 1 and remaining_after > 0 and cur_x + w + reserve > chip_max_x):
                overflow = len(chips) - rendered_count
                more_label = f'+{overflow} more'
                more_w = min(estimate_chip_width(more_label), chip_max_x - cur_x)
                cy = chip_y + (max_rows - 1) * (chip_h + chip_gap_y)
                out += [
                    f'  <rect x="{cur_x:.1f}" y="{cy:.1f}" width="{more_w:.1f}" height="{chip_h}" rx="11" fill="{t["pill_bg"]}" stroke="{t["chip_border"]}" stroke-width="1"/>',
                    f'  <text x="{cur_x + more_w / 2:.1f}" y="{cy + 14.5:.1f}" text-anchor="middle" class="mono" font-size="10" font-weight="600" fill="{t["text_muted"]}">{more_label}</text>',
                ]
                break

            cy = chip_y + cur_row * (chip_h + chip_gap_y)
            out += [
                f'  <rect x="{cur_x:.1f}" y="{cy:.1f}" width="{w:.1f}" height="{chip_h}" rx="11" fill="{t["chip_bg"]}" stroke="{t["chip_border"]}" stroke-width="1"/>',
                f'  <circle cx="{cur_x + 9.5:.1f}" cy="{cy + chip_h / 2:.1f}" r="3" fill="{col}"/>',
                f'  <text x="{cur_x + 16.5:.1f}" y="{cy + 14.2:.1f}" font-size="10" font-weight="500" fill="{t["text_secondary"]}">{html.escape(label)}</text>',
            ]
            cur_x += w + chip_gap_x
            rendered_count += 1
    else:
        out.append(f'  <text x="582" y="428" font-size="11.5" fill="{t["text_muted"]}">All detected languages shown in core breakdown.</text>')

    # ROW 4: FOOTER STRIP
    out += [
        f'  <line x1="28" y1="511" x2="852" y2="511" stroke="{t["divider"]}" stroke-width="1"/>',
        f'  <text x="28" y="531" font-size="10.5" fill="{t["text_faint"]}">Weighted by per-repo share · log-scaled size (1 MB cap) · recency · excludes forks</text>',
        f'  <text x="852" y="531" text-anchor="end" class="mono" font-size="10.5" fill="{t["text_muted"]}">Updated {stats.updated_date} UTC</text>',
        '</g>',
        '</svg>',
    ]
    return '\n'.join(out) + '\n'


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


def main() -> None:
    token = (os.environ.get('PROFILE_STATS_TOKEN') or '').strip()
    if not token:
        raise ValueError('Missing token')
    owner = os.environ.get('PROFILE_OWNER', 'alyasewar')
    stats = collect(owner, token)

    readme_path = Path('README.md')
    readme = readme_path.read_text()
    if readme.count(START) != 1 or readme.count(END) != 1 or readme.index(START) > readme.index(END):
        raise ValueError('Missing or invalid markers')

    dark_svg = render(stats, theme='dark')
    light_svg = render(stats, theme='light')

    assets_dir = Path('assets')
    assets_dir.mkdir(exist_ok=True)
    (assets_dir / 'languages-dark.svg').write_text(dark_svg)
    (assets_dir / 'languages-light.svg').write_text(light_svg)
    (assets_dir / 'languages.svg').write_text(dark_svg)

    updated = readme.split(START)[0] + START + build_readme_section() + END + readme.split(END)[1]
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
