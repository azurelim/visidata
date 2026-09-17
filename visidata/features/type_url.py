from urllib.parse import urlparse

from visidata import vd, Sheet, Column, DisplayWrapper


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


@Sheet.api
def open_url(sheet):
    'Open the url in the current cell in a browser.'
    v = sheet.cursorValue
    if not is_url(v):
        vd.warning('not a url')
        return

    vd.browseURL(v.strip())


Sheet.addCommand("", "type-url", "sheet.cursorCol.displayer = 'url'", "set column to open URLs in a browser on mouse click")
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
