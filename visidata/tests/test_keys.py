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

    def test_keystroke_name(self):
        assert vd._keystroke_name('o') == 'o'
        assert vd._keystroke_name('O') == 'O'
        assert vd._keystroke_name('\r') == '^M'
        assert vd._keystroke_name('\n') == '^J'
        assert vd._keystroke_name('\x18') == '^X'
        assert vd._keystroke_name(259) == 'KEY_UP'
        assert vd._keystroke_name('å') == 'å'  # Option char bound in macos.py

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
