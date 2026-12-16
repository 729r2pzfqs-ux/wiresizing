"""Add a 'Privacy & cookie settings' footer link that reopens Google's consent message.

GDPR requires that consent can be withdrawn as easily as it was given. AdSense delivers
Google's CMP (Funding Choices); googlefc.showRevocationMessage() reopens it. The footer
link stays hidden unless the CMP reports that GDPR applies, so visitors outside the
EEA/UK/CH don't see a link that does nothing. Any element with data-consent-settings
gets the click handler (the privacy policy uses one in its text).

Idempotent: run from the repo root after regenerating pages.
"""
import pathlib

MARK = 'data-consent-settings'
FOOTER_ANCHOR = '<a href="/privacy/" class="block text-sm mb-2 hover:text-white">Privacy Policy</a>'
FOOTER_LINK = ('<a href="#" class="block text-sm mb-2 hover:text-white" data-consent-settings data-gdpr-only hidden>'
               'Privacy &amp; cookie settings</a>')
JS = ("<script>(function(){var q=document.querySelectorAll('[data-consent-settings]');if(!q.length)return;"
      "function open(e){e.preventDefault();window.googlefc=window.googlefc||{};"
      "googlefc.callbackQueue=googlefc.callbackQueue||[];"
      "googlefc.callbackQueue.push({'CONSENT_API_READY':function(){googlefc.showRevocationMessage()}});}"
      "q.forEach(function(a){a.addEventListener('click',open)});"
      "var n=0;(function ping(){if(typeof window.__tcfapi==='function'){__tcfapi('ping',2,function(d){"
      "if(d&&d.gdprApplies)document.querySelectorAll('[data-gdpr-only]').forEach(function(a){a.hidden=false})});}"
      "else if(n++<20)setTimeout(ping,500);})();})();</script>")


def patch(path):
    s = path.read_text(encoding='utf-8')
    if 'adsbygoogle.js' not in s:
        return False
    changed = False
    if FOOTER_ANCHOR in s and 'data-gdpr-only' not in s:
        s = s.replace(FOOTER_ANCHOR, FOOTER_ANCHOR + '\n        ' + FOOTER_LINK, 1)
        changed = True
    if MARK in s and 'showRevocationMessage' not in s:
        i = s.rfind('</body>')
        s = s[:i] + JS + '\n' + s[i:]
        changed = True
    if changed:
        path.write_text(s, encoding='utf-8')
    return changed


if __name__ == '__main__':
    root = pathlib.Path('.')
    n = sum(patch(p) for p in root.rglob('*.html')
            if '.git' not in p.parts and 'printables' not in p.parts)
    print(f'patched {n} pages')
