#!/usr/bin/env python3
"""Build the printable WireSizing workshop charts as print-ready PDFs.

    python3 printables/build_printables.py          # all charts
    python3 printables/build_printables.py ampacity # just one

Data is read from the live site pages in this repo (the calculator JS datasets
and the ampacity / derating pages), so the printables always match the site.
Output goes to printables/output/. If WeasyPrint isn't importable, the script
re-runs itself with the project venv (printables/.venv).
"""
from __future__ import annotations

import html
import json
import math
import os
import re
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parent
VENV_DIR = HERE / '.venv'
VENV_PY = VENV_DIR / 'bin' / 'python'

try:
    import jinja2
    import segno
    import weasyprint
except ImportError:  # fall back to the project venv for one-command builds
    # Compare environments, not binaries: the venv's python is a symlink to the
    # same interpreter, so resolved executable paths are identical.
    if VENV_PY.exists() and Path(sys.prefix).resolve() != VENV_DIR.resolve():
        os.execv(str(VENV_PY), [str(VENV_PY), *sys.argv])
    sys.exit('Missing dependencies. Run:\n'
             '  python3 -m venv printables/.venv && '
             'printables/.venv/bin/pip install -r printables/requirements.txt')

DOMAIN = 'https://wiresizing.com'   # the site's CNAME
GAUGES = ['14', '12', '10', '8', '6', '4', '3', '2', '1', '1/0', '2/0', '3/0', '4/0']
OCP_CAP_CU = {'14': 15, '12': 20, '10': 30}   # NEC 240.4(D) small-conductor limits
OCP_CAP_AL = {'12': 15, '10': 25}
CARD_COUNTS = [2, 3, 4, 5, 6, 8, 9, 12, 16, 20]   # wire counts on the conduit lookup card


# ---------------------------------------------------------------- site data
def read(rel: str) -> str:
    return (SITE / rel).read_text(encoding='utf-8')


def js_const(page: str, name: str):
    m = re.search(r'const\s+' + name + r'\s*=\s*(\{.*?\}|\[.*?\]);\s*\n', page, re.S)
    if not m:
        raise SystemExit(f'could not find `const {name}` in site page')
    return json.loads(m.group(1))


def html_tables(page: str) -> list[list[list[str]]]:
    tables = []
    for t in re.findall(r'<table.*?</table>', page, re.S):
        rows = []
        for r in re.findall(r'<tr.*?</tr>', t, re.S):
            cells = [html.unescape(re.sub(r'<[^>]+>', ' ', c)).split()
                     for c in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', r, re.S)]
            rows.append([' '.join(c) for c in cells])
        tables.append(rows)
    return tables


def num(s: str):
    s = s.strip().rstrip('*†')
    return None if s in ('', '—', '-') else float(s)


def awg_number(g: str) -> int:
    return 1 - int(g.split('/')[0]) if '/' in g else int(g)   # 1/0 -> 0, 4/0 -> -3


def table_with_header(page: str, first_header: str) -> list[list[str]]:
    """Find a table by its first header cell rather than by position on the page."""
    for t in html_tables(page):
        if t and t[0] and t[0][0].lower().startswith(first_header.lower()):
            return t
    raise SystemExit(f'no table starting with {first_header!r} found in site page')


def bundle_label(s: str) -> str:
    """'41–& above' -> '41+'; '4–6' unchanged."""
    m = re.match(r'(\d+)\D*above', s)
    return f'{m.group(1)}+' if m else s


def load_data() -> dict:
    calc = read('calculator/index.html')
    awg = {d['l']: d for d in js_const(calc, 'awgData')}

    # Ampacity by insulation temperature rating (site ampacity page).
    amp_rows = table_with_header(read('ampacity/index.html'), 'AWG')
    amp = {}
    for r in amp_rows[1:]:
        amp[r[0]] = {'cu60': num(r[1]), 'cu75': num(r[2]), 'cu90': num(r[3]), 'al75': num(r[4])}

    der_page = read('ampacity/derating/index.html')
    ambient = []
    for r in table_with_header(der_page, 'Temp')[1:]:
        ambient.append({'c': r[0], 'f': r[1], 'f60': num(r[2]), 'f75': num(r[3]), 'f90': num(r[4])})
    bundling = [{'n': bundle_label(r[0]), 'pct': r[1]}
                for r in table_with_header(der_page, 'Current-Carrying')[1:]]

    cf = read('conduit-fill/calculator/index.html')
    conduit = js_const(cf, 'cfConduit')
    wire_area = js_const(cf, 'cfWire')

    gauges = []
    for g in GAUGES:
        n = awg_number(g)
        d_in = 0.005 * 92 ** ((36 - n) / 39)          # ASTM B258 AWG definition
        cmil = (d_in * 1000) ** 2
        a = amp[g]
        gauges.append({
            'g': g, 'label': f'{g} AWG', 'd_in': d_in, 'd_mm': d_in * 25.4,
            'kcmil': cmil / 1000, 'mm2': cmil * 0.000506707,
            'r_cu': awg[g]['r_cu'], 'r_al': awg[g]['r_al'],
            'cu60': a['cu60'], 'cu75': a['cu75'], 'cu90': a['cu90'], 'al75': a['al75'],
            'cap_cu': OCP_CAP_CU.get(g), 'cap_al': OCP_CAP_AL.get(g),
            'thhn': wire_area['thhn'].get(g),
        })
    # sanity check against the site's established values
    assert amp['4/0']['cu75'] == 230 and awg['10']['r_cu'] == 1.24, 'site data changed shape'
    return {'gauges': gauges, 'ambient': ambient, 'bundling': bundling, 'conduit': conduit,
            'wire_area': wire_area}


# ---------------------------------------------------------------- calculations
def note7(raw: float) -> int:
    """NEC Chapter 9 Note 7: round up when the decimal is 0.8 or more."""
    return math.floor(raw) + (1 if raw - math.floor(raw) >= 0.8 - 1e-9 else 0)


def max_conductors(sizes: list[float], wire: float) -> int:
    """Max same-size conductors, matching the site's per-size conduit fill pages.

    3+ wires: 40% of the total internal area, with the Note 7 round-up at .8.
    2 wires: 31% of the total area, also with the Note 7 round-up.
    1 wire : must fit within 53% outright (never rounded up from below 1).
    Same rule as the site's conduit fill calculator and per-size pages; it
    reproduces NEC Annex C Table C.1 (EMT, THHN) except two lone-conductor
    cells where Annex C lists 0 although Table 1 permits one wire at 53%.
    """
    total = sizes[0]
    n = note7(total * 0.40 / wire)
    if n >= 3:
        return n
    if note7(total * 0.31 / wire) >= 2:
        return 2
    if wire <= total * 0.53 + 1e-12:
        return 1
    return 0


def check_against_site_pages(conduit: dict, wire_area: dict) -> int:
    """Fail the build if any computed count differs from the site's static pages."""
    checked = 0
    for key, by_size in conduit.items():
        for size, areas in by_size.items():
            page = SITE / 'conduit-fill' / key / (size.replace('/', '-') + '-inch') / 'index.html'
            if not page.exists():
                continue
            tables = [t for t in html_tables(page.read_text(encoding='utf-8'))
                      if t and t[0] and t[0][0] == 'Wire size']
            for ins, table in zip(('thhn', 'xhhw'), tables):
                for row in table[1:]:
                    if row[0] not in wire_area[ins]:
                        continue
                    site = 0 if row[2] in ('—', '-') else int(row[2])
                    mine = max_conductors(areas, wire_area[ins][row[0]])
                    if site != mine:
                        raise SystemExit(f'conduit fill mismatch: {key} {size}" {row[0]} {ins}: '
                                         f'site page {site}, computed {mine}')
                    checked += 1
    return checked


def nice_loads(limit: float) -> list[int]:
    """About 25/50/75/100% of the circuit's maximum load, rounded to the nearest 5 A."""
    picks = {max(5, int(limit * f / 5 + 0.5) * 5) for f in (0.25, 0.5, 0.75)}
    return sorted(p for p in picks if p < limit) + [int(limit)]


VD_DISTANCES = [25, 50, 75, 100, 125, 150, 200, 250, 300]


def vd_band(v: float) -> str:
    if v <= 3.6:
        return 'ok'        # within 3% even on a 120 V circuit
    if v <= 7.2:
        return 'ok240'     # within 3% on 240 V only
    if v <= 12:
        return 'warn'      # within 5% on 240 V
    return 'bad'


# Sequential blues for trade sizes 1/2" ... 4": bigger conduit, darker chip.
TRADE_TONES = [('#eff6ff', '#1e3a8a'), ('#dbeafe', '#1e3a8a'), ('#bfdbfe', '#1e3a8a'),
               ('#93c5fd', '#172554'), ('#60a5fa', '#172554'), ('#3b82f6', '#ffffff'),
               ('#2563eb', '#ffffff'), ('#1d4ed8', '#ffffff'), ('#1e40af', '#ffffff'),
               ('#1e3a8a', '#ffffff')]


def _mix(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{round(x + (y - x) * t):02x}' for x, y in zip(ca, cb))


def heat_color(f):
    """Cell color for an ambient correction factor: cool blue above 1, warm below."""
    if f is None:
        return '#f3f4f6'
    if f >= 1:
        return _mix('#ffffff', '#bfdbfe', (f - 1) / 0.29)
    return _mix('#fff7ed', '#f87171', (1 - f) / 0.71)


# ---------------------------------------------------------------- rendering
def qr_svg(path: str) -> str:
    q = segno.make(DOMAIN + path, error='m')
    # 4-module quiet zone (ISO/IEC 18004) on an explicit white background, so the
    # code scans on tinted panels and after print trimming.
    return q.svg_inline(scale=1, border=4, dark='#111827', light='#ffffff', omitsize=True)


FONT_FILES = {  # family -> [(file, weight, style)], full-character-set OFL fonts
    'Inter': [('Inter-Regular.ttf', 400, 'normal'), ('Inter-Italic.ttf', 400, 'italic'),
              ('Inter-Medium.ttf', 500, 'normal'), ('Inter-SemiBold.ttf', 600, 'normal'),
              ('Inter-Bold.ttf', 700, 'normal')],
    'JetBrains Mono': [('JetBrainsMono-Regular.ttf', 400, 'normal'),
                       ('JetBrainsMono-Medium.ttf', 500, 'normal'),
                       ('JetBrainsMono-SemiBold.ttf', 600, 'normal'),
                       ('JetBrainsMono-Bold.ttf', 700, 'normal')],
}


def fonts_css() -> str:
    faces, missing = [], []
    for family, files in FONT_FILES.items():
        for name, weight, style in files:
            f = HERE / 'fonts' / name
            if not f.exists():
                missing.append(name)
                continue
            faces.append(f"@font-face{{font-family:'{family}';font-weight:{weight};"
                         f"font-style:{style};src:url('{f.as_uri()}') format('truetype');}}")
    if missing:  # system fonts would be embedded instead; refuse rather than ship that
        raise SystemExit('missing fonts in printables/fonts/: ' + ', '.join(missing))
    return '\n'.join(faces)


def check_embedded_fonts(pdf: Path) -> None:
    """Fail the build if anything but the bundled Inter / JetBrains Mono got embedded
    (e.g. a system Menlo or Helvetica picked up for a missing glyph)."""
    import zlib
    raw = pdf.read_bytes()
    chunks = [raw]
    for m in re.finditer(rb'stream\r?\n(.*?)\r?\nendstream', raw, re.S):
        try:
            chunks.append(zlib.decompress(m.group(1)))
        except zlib.error:
            pass
    names = {n.split(b'+', 1)[-1].decode() for c in chunks
             for n in re.findall(rb'/(?:BaseFont|FontName)\s*/([A-Za-z0-9+\-]+)', c)}
    stray = sorted(n for n in names if not n.startswith(('Inter', 'JetBrains-Mono', 'JetBrainsMono')))
    if not names or stray:
        raise SystemExit(f'{pdf.name}: unexpected embedded fonts {stray or "(none found)"}')


def render(env, name: str, ctx: dict, out: Path):
    tpl = env.get_template(f'{name}.html')
    doc = tpl.render(**ctx, fonts_css=fonts_css(), built=date.today().isoformat(), domain=DOMAIN)
    weasyprint.HTML(string=doc, base_url=str(HERE)).write_pdf(
        out,
        stylesheets=[weasyprint.CSS(filename=str(HERE / 'styles' / 'base.css')),
                     weasyprint.CSS(filename=str(HERE / 'styles' / f'{name}.css'))],
        output_intent='srgb',   # embeds the sRGB ICC profile as the PDF output intent
        dpi=300,                # caps (downsamples) raster images at 300 DPI; the charts
                                # are all vector, so they print sharp at any resolution
        pdf_identifier=True,
        custom_metadata=True,
    )
    check_embedded_fonts(out)
    print(f'  wrote {out.relative_to(SITE)} ({out.stat().st_size // 1024} KB)')


def build(which: set[str]):
    data = load_data()
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(HERE / 'templates'),
                             autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.filters['f'] = lambda v, p=0: '—' if v is None else f'{v:,.{p}f}'
    env.filters['heat'] = heat_color
    env.filters['frac'] = lambda t: (t.replace('-1/4', '¼').replace('-1/2', '½')
                                     .replace('1/2', '½').replace('3/4', '¾'))
    env.globals['tone'] = lambda i: TRADE_TONES[i]
    env.filters['pct'] = lambda v, m: f'{100 * (v or 0) / m:.2f}%'
    out = HERE / 'output'
    out.mkdir(exist_ok=True)
    G = data['gauges']

    if 'ampacity' in which:
        max_amp = 260
        render(env, 'ampacity', {
            'gauges': G, 'max_amp': max_amp, 'ticks': list(range(0, max_amp - 19, 20)),
            'ambient': data['ambient'], 'bundling': data['bundling'],
            'qr': qr_svg('/ampacity/'),
        }, out / 'wiresizing-ampacity-wall-chart-24x36.pdf')

    if 'conduit' in which:
        checked = check_against_site_pages(data['conduit'], data['wire_area'])
        print(f'  conduit fill: {checked} counts match the site pages')
        types = [('emt', 'EMT', 'Electrical metallic tubing'),
                 ('pvc', 'PVC Schedule 40', 'Rigid PVC conduit')]
        sizes = list(data['conduit']['emt'].keys())
        # Inverse lookup: wire size + how many wires -> smallest trade size that holds them.
        cards = []
        for key, name, desc in types:
            rows = []
            for g in G:
                caps = [max_conductors(data['conduit'][key][s], g['thhn']) for s in sizes]
                picks = []
                for n in CARD_COUNTS:
                    idx = next((i for i, c in enumerate(caps) if c >= n), None)
                    picks.append(None if idx is None else {'size': sizes[idx], 'tone': idx})
                rows.append({'g': g['g'], 'picks': picks})
            cards.append({'key': key, 'name': name, 'desc': desc, 'rows': rows,
                          'qr': qr_svg(f'/conduit-fill/{key}/')})
        render(env, 'conduit', {'cards': cards, 'sizes': sizes, 'counts': CARD_COUNTS},
               out / 'wiresizing-conduit-fill-pocket-card-4x6.pdf')

    if 'voltage' in which:
        panels = []
        for g in G:
            limit = g['cap_cu'] or g['cu75']
            rows = []
            for amps in nice_loads(limit):
                cells = []
                for dist in VD_DISTANCES:
                    v = 2 * dist * amps * g['r_cu'] / 1000
                    cells.append({'v': v, 'band': vd_band(v)})
                rows.append({'amps': amps, 'cells': cells})
            panels.append({'g': g, 'limit': limit, 'rows': rows})
        render(env, 'voltage', {'panels': panels, 'distances': VD_DISTANCES,
                                'qr': qr_svg('/voltage-drop-formula/')},
               out / 'wiresizing-voltage-drop-chart-11x17.pdf')


if __name__ == '__main__':
    targets = set(sys.argv[1:]) or {'ampacity', 'conduit', 'voltage'}
    unknown = targets - {'ampacity', 'conduit', 'voltage'}
    if unknown:
        sys.exit(f'unknown chart(s): {", ".join(sorted(unknown))}')
    print('Building printables...')
    build(targets)
