import curses
from unittest.mock import patch

import pytest

from visidata import vd, VisiData


@pytest.fixture
def real_curses():
    'curses.keyname() refuses to work before initscr(), which needs a terminal.'
    try:
        curses.initscr()
    except Exception:
        pytest.skip('no terminal available for curses.initscr()')
    yield
    try:
        curses.endwin()
    except curses.error:
        pass


@pytest.mark.usefixtures('real_curses')
class TestKeystrokeNames:
    'Alt+ must name its second key the way a bare key is named.'

    def test_keyname(self):
        assert vd.keyname('o') == 'o'
        assert vd.keyname('O') == 'O'
        assert vd.keyname('\r') == '^M'
        assert vd.keyname('\n') == '^J'
        assert vd.keyname('\x18') == '^X'
        assert vd.keyname(259) == 'KEY_UP'
        assert vd.keyname('å') == 'å'  # Option char bound in macos.py

    def test_alt_combos(self):
        def alt(k):
            with patch.object(VisiData, 'drainPendingKeys', lambda self, scr: None):
                vd.pendingKeys = [27, k]  # 27 == Esc, which curses names ^[
                # via the class: other tests leave a Mock on vd.getkeystroke
                return VisiData.getkeystroke(vd, None)

        assert alt('\r') == 'Alt+Enter'
        assert alt('\n') == 'Alt+Enter'
        assert alt(259) == 'Alt+Up'
        assert alt('\x18') == 'Alt+Ctrl+X'

        # unchanged by the fix, and worth keeping that way
        assert alt('o') == 'Alt+o'
        assert alt('O') == 'Alt+Shift+O'  # 1497
        assert alt('å') == 'Alt+å'

# v3.4 prettykeys overhaul (#2594): curses key codes render as human-readable
# names. Pure translation, asserted directly.
class TestPrettyKeys:
    def test_prettykeys(self):
        assert vd.prettykeys('^S') == 'Ctrl+S'
        assert vd.prettykeys('^M') == 'Enter'
        assert vd.prettykeys(' ') == 'Space'
        assert vd.prettykeys('kUP') == 'Shift+Up'      # curses shifted-arrow code
        assert vd.prettykeys('KEY_HOME') == 'Home'
        assert vd.prettykeys('g^S') == 'gCtrl+S'        # g prefix preserved, ^ translated


class GetchScreen:
    def __init__(self, keys):
        self.keys = iter(keys)

    def getch(self):
        return next(self.keys, -1)

    def timeout(self, value):
        pass


class GetWchScreen(GetchScreen):
    def get_wch(self):
        k = self.getch()
        if k == -1:
            raise curses.error('no char ready')
        return chr(k) if k < 256 else k


@pytest.mark.parametrize('screen_class', [GetchScreen, GetWchScreen])
@pytest.mark.parametrize('keys, expected', [
    ([ord('L')], 'L'),
    ([ord(' ')], ' '),
    ([ord('x')], 'x'),
    ([ord('0')], '0'),
    ([ord('!')], '!'),
    ([ord('~')], '~'),
    ([9], 'Tab'),
    ([127], 'Ctrl+?'),
    ([curses.KEY_UP], 'Up'),
    ([27], 'Esc'),
    ([27, ord('x')], 'Alt+x'),
    ([27, ord('L')], 'Alt+Shift+L'),
    ([27, ord(' ')], 'Alt+Space'),
    ([27, curses.KEY_UP], 'Alt+Up'),
    ([27, 9], 'Alt+Tab'),
    ([27, 10], 'Alt+Enter'),
    ([27, 127], 'Alt+Ctrl+?'),
])
def test_getkeystroke(screen_class, keys, expected, monkeypatch):
    keynames = {k: bytes([k]) for k in range(32, 127)}
    keynames.update({9: b'^I', 10: b'^J', 27: b'^[', 127: b'^?', curses.KEY_UP: b'KEY_UP'})
    monkeypatch.setattr(curses, 'keyname', keynames.__getitem__)
    monkeypatch.setattr(vd, 'pendingKeys', [])
    monkeypatch.setattr(vd, 'get_curses_timeout', lambda: 0)

    assert VisiData.getkeystroke(vd, screen_class(keys)) == expected  # class method: test_commands leaves a Mock on vd
    assert vd.pendingKeys == []
