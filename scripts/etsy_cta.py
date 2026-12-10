"""Printable-version call-to-action boxes linking to the WorkshopCharts Etsy listings.

One box per page at most. `cta_for(url)` returns the box for a site path or ''.
Listing ids are Etsy listing ids; https://www.etsy.com/listing/<id> only works once the
listing is published.
"""
from html import escape

SHOP = 'https://www.etsy.com/shop/WorkshopCharts'
IMG_BASE = '/assets/printables'

# key: (listing id, image file stem, title, one-line description)
PRODUCTS = {
    'poster': ('4632870375', 'ampacity-poster', 'Wire Gauge and Ampacity Poster, 24×36',
               'Copper and aluminum ampacity from 14 AWG to 4/0 with correction factors, each conductor drawn at actual size.'),
    'vd': ('4632876882', 'voltage-drop-chart', 'Voltage Drop Chart, 11×17',
           'Pre-calculated voltage drop for copper wire by size, load and run length up to 300 ft.'),
    'conduit': ('4632877268', 'conduit-card', 'Conduit Fill Pocket Card, 6×4',
                'The smallest EMT or PVC Schedule 40 conduit for 2 to 20 THHN wires, 14 AWG to 4/0.'),
    'bundle': ('4632871407', 'bundle', 'Electrician Chart Bundle',
               'The ampacity poster, the voltage drop chart and the conduit fill card in one download, '
               'for less than buying them separately.'),
}
BUNDLE = 'bundle'
# Physical (Printful) poster listings for the same chart: product key -> Etsy listing id
PRINTED = {'poster': '4636421256', 'vd': '4636423810'}
# (match, product key): match is an exact path ('/x/') or a prefix ending in '*'
RULES = [
    ('/', 'bundle'),
    ('/ampacity/*', 'poster'), ('/awg/*', 'poster'), ('/what-size/*', 'poster'), ('/breaker-size/*', 'poster'),
    ('/nec/table-310-16/', 'poster'), ('/nec/table-310-15/', 'poster'),
    ('/distance/*', 'vd'), ('/voltage-drop-formula/', 'vd'), ('/voltage-drop-calculator/', 'vd'), ('/calculator/', 'vd'),
    ('/conduit-fill/*', 'conduit'),
]


def _href(listing_id):
    return f'https://www.etsy.com/listing/{listing_id}'


def render(key):
    lid, img, title, desc = PRODUCTS[key]
    if key in PRINTED:
        kicker, buy = 'Printable or printed', 'Get the PDF'
        how = 'Instant PDF download, or order it printed and shipped, from our Etsy shop.'
        printed = (f'<a class="wc-b wc-b2" href="{_href(PRINTED[key])}" target="_blank" rel="noopener">'
                   'Order it printed</a>')
    else:
        kicker, buy, how, printed = ('Printable version', 'Get it on Etsy',
                                     'Instant PDF download from our Etsy shop.', '')
    if key == BUNDLE:
        second = f'<a class="wc-s" href="{SHOP}" target="_blank" rel="noopener">See every chart in the shop</a>'
    else:
        blid = PRODUCTS[BUNDLE][0]
        second = (f'<a class="wc-s" href="{_href(blid)}" target="_blank" rel="noopener">'
                  'Or get all three charts in the bundle</a>')
    return ('<aside class="wc-cta" aria-label="Printable version">'
            f'<img src="{IMG_BASE}/{img}.webp" alt="{escape(title)}" width="480" height="360" loading="lazy">'
            f'<div><p class="wc-k">{kicker}</p>'
            f'<p class="wc-t">{escape(title)}</p>'
            f'<p class="wc-d">{escape(desc)} {how}</p>'
            f'<p class="wc-a"><a class="wc-b" href="{_href(lid)}" target="_blank" rel="noopener">{buy}</a>'
            f'{printed}{second}</p></div></aside>')


# Fixed top bar for the same product. It sits just under the site header while the header
# is on screen (always, for a sticky header) and at the top once it has scrolled away; the
# bottom is left to AdSense anchor ads. Hidden until the reader scrolls past the first
# screen, hidden again while the box itself is in view; closing it hides it for the rest
# of the visit (sessionStorage).
BAR_JS = ("<script>(function(){var b=document.getElementById('wc-bar'),k=document.querySelector('.wc-cta');"
          "if(!b||!k)return;try{if(sessionStorage.getItem('wcBarClosed'))return}catch(e){}"
          "var h=document.querySelector('header'),s=false,v=false;function u(){b.hidden=!(s&&!v)}"
          "function p(){b.style.top=(h?Math.max(0,Math.round(h.getBoundingClientRect().bottom)):0)+'px'}"
          "p();window.addEventListener('resize',p);window.addEventListener('scroll',p,{passive:true});"
          "b.querySelector('.wc-bar-x').addEventListener('click',function(){b.parentNode.removeChild(b);"
          "try{sessionStorage.setItem('wcBarClosed','1')}catch(e){}});"
          "function o(){if(!s&&window.scrollY>window.innerHeight*0.6){s=true;u()}}"
          "window.addEventListener('scroll',o,{passive:true});o();"
          "if('IntersectionObserver' in window)new IntersectionObserver(function(e){v=e[0].isIntersecting;u()}).observe(k)"
          "})();</script>")


def render_bar(key):
    lid, _img, title, _desc = PRODUCTS[key]
    return ('<div id="wc-bar" class="wc-bar" hidden><div class="wc-bar-in">'
            f'<span class="wc-bar-t"><span class="wc-bar-k">{"Printable or printed" if key in PRINTED else "Printable version"}: </span><b>{escape(title)}</b></span>'
            f'<a class="wc-bar-b" href="{_href(lid)}" target="_blank" rel="noopener">'
            f'{"Get the PDF" if key in PRINTED else "Get it on Etsy"}</a>'
            + (f'<a class="wc-bar-p" href="{_href(PRINTED[key])}" target="_blank" rel="noopener">'
               '<span class="wc-bar-pl">Order it printed</span><span class="wc-bar-ps">Printed poster →</span></a>'
               if key in PRINTED else '') +
            '<button class="wc-bar-x" type="button" aria-label="Close">&times;</button>'
            f'</div></div>{BAR_JS}')


def product_for(path):
    for match, key in RULES:
        if match.endswith('*'):
            if path.startswith(match[:-1]):
                return key
        elif path == match:
            return key
    return None


def cta_for(path):
    key = product_for(path)
    return render(key) + render_bar(key) if key else ''
