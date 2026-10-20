'''A sheet nothing refers to any more must be freed, with its rows.

VisiData keeps every sheet in vd.allSheets on purpose, so that gU can reopen
it; these tests are about the references nobody meant to keep, which grow
with every sheet a session opens, and which a program that runs VisiData
in-process (vd.run() from a REPL) keeps for as long as it runs.'''

import gc
import threading
import weakref
from unittest.mock import Mock, patch

import pytest

import visidata
from visidata import vd


def _gone(ref):
    vd.clearCaches()  # as mainloop does on every keystroke; Extensible caches are meant to last until then
    gc.collect()
    return ref() is None


def test_option_lookup_keeps_no_sheet():
    'Looking up options and commands on a sheet leaves nothing holding it.'
    vs = visidata.Sheet('memtest', rows=[{'a': 1}])
    vs.options.disp_float_fmt
    vd.options.getonly('quitguard', vs, False)
    vs.getCommand('select-row')

    ref = weakref.ref(vs)
    del vs
    assert _gone(ref)


def test_run_lets_go_of_last_sheet():
    'mainloop() marks its thread with the active sheet; run() must clear that mark on return.'
    vs = visidata.Sheet('memtest')

    def mainloop(scr):
        threading.current_thread().sheet = vs

    with patch.object(vd, 'initCurses', return_value=Mock()), \
         patch.object(vd, 'mainloop', side_effect=mainloop), \
         patch('visidata.mainloop.curses.endwin'):
        vd.run()

    assert getattr(threading.current_thread(), 'sheet', None) is None


def test_quit_free_releases_frame():
    'Q (quit-sheet-free) on a PandasSheet frees its DataFrame.'
    pd = pytest.importorskip('pandas')

    def make():
        df = pd.DataFrame({'k': [1, 2, 1], 'v': [1.5, 2.5, 3.5]})
        return weakref.ref(df), visidata.PandasSheet('memtest', source=df)

    ref, vs = make()
    vd.push(vs)
    vd.sync()
    vs.options.disp_float_fmt
    vs.quitAndReleaseMemory()
    assert vs not in vd.allSheets
    # the sheet itself may live on, in a cmdlog or a sheet derived from it;
    # its frame must not
    assert _gone(ref)
