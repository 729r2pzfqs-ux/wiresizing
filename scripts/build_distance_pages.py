#!/usr/bin/env python3
"""Build /distance/<gauge>-awg/, one voltage drop page per wire gauge.

These replace the 60 /distance/<gauge>-awg-<feet>-feet/ pages, which this script turns into
redirects to the matching table row. Voltage drop is 2 x I x R x L for single-phase copper,
with R from NEC Chapter 9 Table 8 at 75 C (the same figures the old pages used).

Only the page body and the page-specific head tags are rewritten; the site header, printable
box and footer already in each file are kept, so re-running is safe.

    python3 scripts/build_distance_pages.py
"""
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = 'https://wiresizing.com'
MODIFIED = '2026-12-28'
NEC = 'the NEC 240.4(D) limit'
# slug: (name, ohms per 1000 ft, loads, amps above which 75 C terminations are needed, max load, reason)
G = {
    '14': ('14', 3.14, (10, 15), None, 15, NEC),
    '12': ('12', 1.98, (15, 20), None, 20, NEC),
    '10': ('10', 1.24, (15, 20, 25, 30), None, 30, NEC),
    '8': ('8', 0.778, (20, 30, 40, 50), 40, 50, 'at 75°C'),
    '6': ('6', 0.491, (30, 40, 50, 60), 55, 65, 'at 75°C'),
    '4': ('4', 0.308, (40, 50, 60, 70, 80), 70, 85, 'at 75°C'),
    '2': ('2', 0.194, (60, 80, 100, 115), 95, 115, 'at 75°C'),
    '1-0': ('1/0', 0.122, (80, 100, 125, 150), None, 150, 'at 75°C'),
    '2-0': ('2/0', 0.0967, (100, 125, 150, 175), None, 175, 'at 75°C'),
    '4-0': ('4/0', 0.0608, (125, 150, 175, 200), None, 230, 'at 75°C'),
}
OLD = (25, 50, 75, 100, 150, 200)            # distances that had their own page
FEET = (25, 50, 75, 100, 125, 150, 200, 250, 300)
USES = {
    '14': 'Lighting circuits and 15 A receptacle runs. Because 120 V is the normal supply here, this gauge runs out of distance first: a full 15 A load reaches the 3% guideline in under 40 feet.',
    '12': 'The usual wire for 20 A kitchen, bathroom and garage receptacles. Runs to a shed, a far bedroom or an outdoor outlet are where 12 AWG most often needs an upsize to 10 AWG.',
    '10': 'Dryers, water heaters and 30 A air conditioners, and the usual upsize for long 20 A runs. At 120 V it carries 20 A almost twice as far as 14 AWG carries 15 A.',
    '8': '40 A ranges, larger air conditioners and small EV chargers. Most of these are 240 V loads, so runs across a house rarely come near 3%.',
    '6': 'EV chargers, 50 A ranges and hot tubs, and small subpanels. The long run to a detached garage or a pad at the end of a yard is the case to check.',
    '4': 'Feeders to garages, workshops and subpanels of about 60 to 80 A, where the run is often 100 feet or more.',
    '2': 'Subpanel feeders of around 100 A. Copper this size is costly on long runs, so compare it with an aluminum feeder one or two sizes larger before buying.',
    '1-0': 'Feeders of 125 to 150 A to barns, workshops and large subpanels. At these loads the run is nearly always 240 V.',
    '2-0': 'Feeders and services of 150 to 175 A in copper. Voltage drop only becomes the limit on long rural or detached-building runs.',
    '4-0': 'Feeders and services of 200 A and more in copper. At 200 A and 240 V a run can pass 250 feet before it reaches the 3% guideline.',
}


def drop(slug, amps, feet):
    return 2 * amps * G[slug][1] * feet / 1000


def pct(slug, amps, feet, volts):
    return 100 * drop(slug, amps, feet) / volts


def reach(slug, amps, volts):
    """Longest one-way run within 3%, rounded down to 5 ft."""
    return int(.03 * volts * 1000 / (2 * amps * G[slug][1]) // 5 * 5)


def smallest(slug, amps, feet, volts):
    """First size in the table, from this one up, that stays within 3%."""
    keys = list(G)
    for k in keys[keys.index(slug):]:
        if pct(k, amps, feet, volts) <= 3:
            return k
    return None


def table(head, rows):
    h = ''.join(f'<th scope="col" class="py-2 px-4">{x}</th>' for x in head)
    b = ''
    for rid, cells in rows:
        b += f'<tr class="border-b border-gray-100"{f" id={chr(34)}{rid}{chr(34)}" if rid else ""}><th scope="row" class="py-3 px-4 text-left font-medium">{cells[0]}</th>'
        b += ''.join(f'<td class="py-3 px-4">{c}</td>' for c in cells[1:]) + '</tr>'
    return ('<div class="overflow-x-auto"><table class="w-full text-sm"><thead><tr class="border-b border-gray-200 text-left text-gray-500 text-xs uppercase">'
            f'{h}</tr></thead><tbody>{b}</tbody></table></div>')


def card(title, note, body, cid=''):
    return (f'<div class="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden mb-8"{f" id={chr(34)}{cid}{chr(34)}" if cid else ""}>'
            f'<div class="bg-gray-50 px-4 py-3 border-b border-gray-200"><h2 class="font-bold text-gray-900">{title}</h2>'
            f'<p class="text-xs text-gray-500">{note}</p></div>{body}</div>')


def build(slug):
    n, r, loads, star, most, why = G[slug]
    name, top = f'{n} AWG', loads[-1]
    mark = lambda p: ('✅' if p <= 3 else '⚠️' if p <= 5 else '❌') + f' {p:.1f}%'
    lab = lambda a: f'{a}A' + (' *' if star and a > star else '')
    grid = lambda v, ids: table(['One-way distance', *map(lab, loads)],
                                [(f'{f}-feet' if ids and f in OLD else '', [f'{f} ft', *(mark(pct(slug, a, f, v)) for a in loads)]) for f in FEET])
    legend = 'Single phase, copper. ✅ = 3% or less, ⚠️ = 3–5%, ❌ = over 5%.'
    foot = (f'<p class="text-xs text-gray-500 px-4 py-3">* Above {star}A, {name} needs 75°C-rated terminations at both ends (NEC 110.14(C)); '
            'most breakers and panels rated 100A or less assume 60°C unless marked 75°C.</p>') if star else ''
    lo = loads[0]
    s = [f'''<div class="max-w-4xl mx-auto px-4 py-8">
  <nav class="text-sm text-gray-500 mb-6"><a href="/" class="hover:text-blue-600">Home</a> &rsaquo; <a href="/distance/" class="hover:text-blue-600">Distance Charts</a> &rsaquo; <span class="text-gray-900">{name}</span></nav>
  <h1 class="text-3xl md:text-4xl font-bold text-gray-900 mb-4">{name} Voltage Drop by Distance</h1>
  <p class="text-lg text-gray-600 mb-8">{name} copper carries {top}A for up to {reach(slug, top, 240)} feet at 240V, or {reach(slug, top, 120)} feet at 120V, before voltage drop passes 3%. The tables cover runs from 25 to 300 feet, measured one way.</p>
''']
    s.append(card(f'How far can {name} run?', 'Longest one-way distance that keeps the drop within 3%, rounded down to 5 feet.',
                  table(['Load', '@ 120V', '@ 240V'], [('', [lab(a), f'{reach(slug, a, 120)} ft', f'{reach(slug, a, 240)} ft']) for a in loads]) + foot, 'max-run'))
    s.append(card(f'{name} voltage drop at 240V', legend, grid(240, True)))
    s.append(card(f'{name} voltage drop at 120V', legend, grid(120, False)))
    s.append(card(f'{name} volts lost', 'Volts dropped over the full circuit, the same at either supply voltage.',
                  table(['One-way distance', *map(lab, loads)], [('', [f'{f} ft', *(f'{drop(slug, a, f):.1f} V' for a in loads)]) for f in FEET])))
    if slug != '4-0':
        def cell(a, f, v):
            k = smallest(slug, a, f, v)
            return f'{G[k][0]} AWG' if k else 'Over 4/0'
        s.append(card(f'When {name} is too small for the run', f'Smallest copper size on these charts that stays within 3% at {top}A. Sizes shown: 14, 12, 10, 8, 6, 4, 2, 1/0, 2/0 and 4/0 AWG.',
                      table(['One-way distance', f'{top}A @ 120V', f'{top}A @ 240V'], [('', [f'{f} ft', cell(top, f, 120), cell(top, f, 240)]) for f in FEET])))
    p120, p240 = pct(slug, top, 100, 120), pct(slug, top, 100, 240)
    s.append(f'''<div class="bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-8"><h2 class="font-bold text-gray-900 mb-3">Where {name} runs get long</h2><p class="text-gray-700 text-sm">{USES[slug]}</p></div>
<div class="bg-blue-50 rounded-xl p-6 mb-8"><h2 class="font-bold text-gray-900 mb-3">Worked example: {top}A over 100 feet</h2>
<p class="text-gray-700 text-sm mb-2"><strong>V<sub>drop</sub> = 2 &times; I &times; R &times; L</strong> = 2 &times; {top} A &times; {r} Ω/1000 ft &times; 100 ft = {drop(slug, top, 100):.1f} V</p>
<p class="text-gray-700 text-sm mb-2">That is {p120:.1f}% of 120V or {p240:.1f}% of 240V. The 2 counts both the supply and the return conductor. {r} Ω per 1000 ft is the NEC Chapter 9 Table 8 resistance of {name} copper at 75°C.</p>
<p class="text-gray-700 text-sm">The 3% figure for a branch circuit, and 5% for feeder and branch together, are NEC recommendations, not requirements for most circuits.</p></div>
''')
    faq = [(f'How far can you run {name} wire?',
            f'Within 3% voltage drop, {name} copper runs about {reach(slug, top, 120)} feet at {top}A on 120V, or {reach(slug, top, 240)} feet at {top}A on 240V, one way. At {lo}A it reaches {reach(slug, lo, 120)} feet on 120V and {reach(slug, lo, 240)} feet on 240V. Its maximum load is {most}A ({why}).'.replace(f'({why})', f'({why})' if why == NEC else why)),
           (f'Can I use {name} wire for a 100-foot run?',
            f'It depends on load and voltage. Over 100 feet, {name} copper drops ' + ', '.join(f'{pct(slug, a, 100, 120):.1f}% at {a}A' for a in loads) + ' on 120V, and half those percentages on 240V.'),
           (f'Can I use {name} wire for a 200-foot run?',
            f'Over 200 feet, {name} copper drops ' + ', '.join(f'{pct(slug, a, 200, 240):.1f}% at {a}A' for a in loads) + ' on 240V, and twice those percentages on 120V.')]
    s.append('<!-- faq:start -->\n<section id="faq" class="bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-8"><h2 class="font-bold text-gray-900 mb-4">Frequently Asked Questions</h2><div class="space-y-3">' +
             ''.join(f'<div><h3 class="font-semibold text-gray-900 mb-1">{q}</h3><p class="text-sm text-gray-700">{a}</p></div>' for q, a in faq) + '</div></section>\n<!-- faq:end -->\n')
    pill = 'inline-block bg-blue-50 text-blue-700 rounded px-2 py-1 text-xs hover:bg-blue-100'
    s.append(f'<div class="bg-white rounded-xl shadow-sm border border-gray-200 p-4 mb-8"><h2 class="font-bold text-gray-900 mb-2 text-sm">Other wire sizes</h2><div class="flex flex-wrap gap-2">' +
             ''.join(f'<a href="/distance/{k}-awg/" class="{pill}">{v[0]} AWG</a> ' for k, v in G.items() if k != slug) + '</div></div>\n')
    row = 'block py-2 px-3 rounded hover:bg-blue-50 text-sm text-blue-600'
    s.append('<div class="bg-white rounded-xl shadow-sm border border-gray-200 p-4"><h2 class="font-bold text-gray-900 mb-2">Related</h2>' + ''.join(
        f'<a href="{h}" class="{row}">{t} &rarr;</a>' for h, t in (
            (f'/voltage-drop-calculator/?size={n}&amp;len=100&amp;amps={top}&amp;v=240', f'Voltage drop calculator for {name}'), ('/voltage-drop-formula/', 'Voltage drop formula'),
            (f'/awg/{slug}/', f'{name} full specifications'), ('/calculator/', 'Wire size calculator'), ('/distance/', 'All distance charts'))) + '</div>\n</div>\n')

    title = f'{name} Voltage Drop Chart: Max Distance, 25–300 ft'
    desc = f'{name} copper runs {reach(slug, top, 240)} ft at {top}A/240V or {reach(slug, top, 120)} ft at {top}A/120V within 3% voltage drop. Tables for 25 to 300 ft and when to upsize.'
    url = f'{SITE}/distance/{slug}-awg/'
    org = {"@type": "Organization", "name": "WireSizing", "url": SITE}
    lds = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]},
           {"@context": "https://schema.org", "@type": "TechArticle", "headline": f'{name} Voltage Drop by Distance', "description": desc, "url": url, "mainEntityOfPage": {"@type": "WebPage", "@id": url},
            "inLanguage": "en", "image": f"{SITE}/og-default.png", "author": org, "publisher": org, "datePublished": "2026-06-09", "dateModified": MODIFIED},
           {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": a, "item": b} for i, (a, b) in enumerate(
               (('Home', SITE + '/'), ('Distance Charts', SITE + '/distance/'), (name, url)))]}]
    f = ROOT / f'distance/{slug}-awg/index.html'
    t = f.read_text(encoding='utf-8')
    head, rest = t.split('</header>', 1)
    tail = rest[rest.index('<!-- printable-cta -->'):]
    et, ed = html.escape(title), html.escape(desc)
    head = re.sub(r'<title>.*?</title>', f'<title>{et}</title>', head)
    for k, v in (('name="description"', ed), ('property="og:title"', et), ('property="og:description"', ed), ('property="og:url"', url),
                 ('name="twitter:title"', et), ('name="twitter:description"', ed)):
        head, c = re.subn(f'<meta {k} content="[^"]*">', f'<meta {k} content="{v}">', head)
        assert c == 1, (slug, k)
    head = re.sub(r'(<link rel="(?:canonical|alternate)"[^>]*href=")[^"]*', rf'\g<1>{url}', head)
    parts = re.split(r'(?:<script type="application/ld\+json">.*?</script>\n)+', head, flags=re.S)
    assert len(parts) == 2, slug
    head = parts[0] + ''.join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>\n' for x in lds) + parts[1]
    f.write_text(head + '</header>\n\n' + '\n'.join(s) + '\n' + tail, encoding='utf-8')

    for d in OLD:
        to = f'/distance/{slug}-awg/#{d}-feet'
        (ROOT / f'distance/{slug}-awg-{d}-feet/index.html').write_text(f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta http-equiv="refresh" content="0;url={to}">
<link rel="canonical" href="{url}">
<title>Moved to {name} Voltage Drop by Distance</title>
</head>
<body>
<p>This page is now part of <a href="{to}">{name} voltage drop by distance</a>.</p>
</body>
</html>
''', encoding='utf-8')
    return len(title), len(desc)


if __name__ == '__main__':
    for g in G:
        print(g, *build(g))
