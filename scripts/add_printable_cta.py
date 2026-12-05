#!/usr/bin/env python3
"""Insert (or refresh) the printable-version Etsy box on every page in sitemap.xml.

The site is hand-edited static HTML, so the box is written into each page between
<!-- printable-cta --> markers, just before the footer. Re-running replaces the old box;
`--remove` takes every box out again. Product and page mapping live in etsy_cta.py.

    python3 scripts/add_printable_cta.py [--remove]
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from etsy_cta import cta_for  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START, END = '<!-- printable-cta -->', '<!-- /printable-cta -->'
BLOCK_RE = re.compile(re.escape(START) + r'.*?' + re.escape(END) + r'\n?', re.S)


def main():
    remove = '--remove' in sys.argv
    with open(os.path.join(ROOT, 'sitemap.xml'), encoding='utf-8') as fh:
        locs = re.findall(r'<loc>https?://[^/<]+(/[^<]*)</loc>', fh.read())
    changed = boxed = 0
    for path in locs:
        f = os.path.join(ROOT, path.lstrip('/'), 'index.html') if path.endswith('/') \
            else os.path.join(ROOT, path.lstrip('/'))
        with open(f, encoding='utf-8') as fh:
            html = fh.read()
        new = BLOCK_RE.sub('', html)
        box = '' if remove else cta_for(path)
        if box:
            i = new.find('<footer')
            if i < 0:
                sys.exit(f'no <footer> in {f}')
            new = new[:i] + f'{START}<div class="wc-wrap">{box}</div>{END}\n' + new[i:]
            boxed += 1
        if new != html:
            with open(f, 'w', encoding='utf-8') as fh:
                fh.write(new)
            changed += 1
    print(f'{len(locs)} sitemap pages, {boxed} with a box, {changed} files changed')


if __name__ == '__main__':
    main()
