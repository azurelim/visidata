import os
import re
import subprocess
import sys
from urllib.parse import urlparse

from visidata import vd, VisiData, Sheet, Column, DisplayWrapper


# matched against the running app's name; a substring is enough to catch
# variants like 'Google Chrome Canary' and 'Firefox Developer Edition'
BROWSER_NAMES = '''chrome chromium safari firefox brave edge arc opera
                   vivaldi orion zen thorium librewolf waterfox'''.split()


@Column.api
def displayer_url(self, dw:DisplayWrapper, width=None):
    'Display cell text as clickable url'
    yield ('onclick '+dw.text, dw.text)


def is_url(s) -> bool:
    'Return True if *s* is a string a browser can open as an http(s) url.'
    if not isinstance(s, str):
        return False

    s = s.strip()
    if not s or any(c.isspace() for c in s):
        return False

    try:
        u = urlparse(s)
    except ValueError:  # malformed, like an unclosed IPv6 literal
        return False

    return u.scheme in ('http', 'https') and bool(u.netloc)


def frontmost_browser():
    '''Return the name of the frontmost running browser, or None.

    macOS only.  `lsappinfo visibleProcessList` lists apps front-to-back, so the
    first browser in it is the one the user looked at most recently.'''
    if sys.platform != 'darwin':
        return None

    try:
        out = subprocess.run(['lsappinfo', 'visibleProcessList'],
                             capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return None

    for name in re.findall(r'"([^"]*)"', out):
        name = name.replace('_', ' ')
        if any(b in name.lower() for b in BROWSER_NAMES):
            return name

    return None


@VisiData.api
def browseURL(vd, url):
    '''Open *url* in a new tab of the frontmost running browser.

    Falls back to $BROWSER, then to the platform default browser.'''
    vd.status('opening ' + url)

    app = frontmost_browser()
    if app:
        # url is known to start with http(s) so it cannot be read as an option
        ret = subprocess.call(['open', '-a', app, url],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if ret == 0:
            return
        vd.debug(f'could not open {app}; falling back')

    if os.environ.get('BROWSER'):
        return vd.launchBrowser(url)

    import webbrowser
    if not webbrowser.open(url):
        vd.warning('could not open a browser')


@Sheet.api
def open_url(sheet):
    'Open the url in the current cell in a browser.'
    v = sheet.cursorValue
    if not is_url(v):
        vd.warning('not a url')
        return

    vd.browseURL(v.strip())


Sheet.addCommand("", "type-url", "sheet.cursorCol.displayer = 'url'", "set column to open URLs in $BROWSER on mouse click")
Sheet.addCommand('Alt+o', 'open-url', 'sheet.open_url()', 'open url in current cell in a browser', testable=False)

vd.addMenuItems('''
    Row > Open url in browser > open-url
''')


def test_is_url(vd):
    assert is_url('https://visidata.org')
    assert is_url('http://example.com/a?b=c#d')
    assert is_url('  https://example.com  ')

    assert not is_url('')
    assert not is_url(None)
    assert not is_url(42)
    assert not is_url('example.com')        # no scheme
    assert not is_url('ftp://example.com')  # not browsable
    assert not is_url('https://')           # no netloc
    assert not is_url('file:///etc/passwd')
    assert not is_url('javascript:alert(1)')
    assert not is_url('https://a b.com')    # embedded space
    assert not is_url('http://[::1')        # malformed


def test_open_url_only_for_urls(vd):
    from unittest.mock import patch

    vs = Sheet('t', columns=[Column('u', getter=lambda c,r: r)],
                    rows=['not a url', 'https://visidata.org'])

    with patch.object(vd, 'browseURL') as m:
        vs.cursorRowIndex = 0
        vs.open_url()
        assert not m.called

        vs.cursorRowIndex = 1
        vs.open_url()
        m.assert_called_once_with('https://visidata.org')
