import os
import re
import sys
import signal
import subprocess
import curses

import visidata

visidata.vd.tstp_signal = None

class SuspendCurses:
    'Context manager to leave windowed mode on enter and restore it on exit.'
    def __enter__(self):
        if visidata.vd.scrFull:
            curses.endwin()
        if visidata.vd.tstp_signal:
            signal.signal(signal.SIGTSTP, visidata.vd.tstp_signal)

    def __exit__(self, exc_type, exc_val, tb):
        if visidata.vd.scrFull:
            curses.reset_prog_mode()
            visidata.vd.scrFull.refresh()
            curses.doupdate()


@visidata.VisiData.api
def launchEditor(vd, *args):
    'Launch $EDITOR with *args* as arguments.'
    editor = os.environ.get('EDITOR') or vd.fail('$EDITOR not set')
    args = editor.split() + list(args)
    with SuspendCurses():
        return subprocess.call(args)


# flags that open a file without allowing changes, by $EDITOR program name
editor_viewonly_args = {name: ['-M', '-R'] for name in 'vim nvim gvim mvim vi'.split()}

@visidata.VisiData.api
def editorViewonlyArgs(vd):
    'Return the view-only flags for $EDITOR, or [] if it has none known.'
    editor = os.environ.get('EDITOR', '').split()
    return editor_viewonly_args.get(os.path.basename(editor[0]), []) if editor else []


@visidata.VisiData.api
def launchBrowser(vd, *args):
    'Launch $BROWSER with *args* as arguments.'
    browser = os.environ.get('BROWSER') or vd.fail('no $BROWSER for %s' % args[0])
    vd.status('opening ' + args[0])
    args = [browser] + list(args)
    subprocess.call(args)


# matched against the running app's name; a substring is enough to catch
# variants like 'Google Chrome Canary' and 'Firefox Developer Edition'
BROWSER_NAMES = '''chrome chromium safari firefox brave edge arc opera
                   vivaldi orion zen thorium librewolf waterfox'''.split()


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


@visidata.VisiData.api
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


@visidata.VisiData.api
def launchExternalEditor(vd, v, linenum=0, viewonly=False):
    'Launch $EDITOR to edit string *v* starting on line *linenum*.  If *viewonly*, ask the editor not to allow changes (when it is known how).'
    with vd.TempFile() as temp:
        temp.close()  #2118 must close before re-opening on windows
        with open(temp.name, 'w') as fp:
            fp.write(v)
        return vd.launchExternalEditorPath(visidata.Path(temp.name), linenum, viewonly=viewonly)


@visidata.VisiData.api
def launchExternalEditorPath(vd, path, linenum=0, viewonly=False):
        'Launch $EDITOR to edit *path* starting on line *linenum*.  If *viewonly*, ask the editor not to allow changes (when it is known how).'
        args = vd.editorViewonlyArgs() if viewonly else []
        if linenum:
            visidata.vd.launchEditor(*args, path, '+%s' % linenum)
        else:
            visidata.vd.launchEditor(*args, path)

        with open(path, 'r') as fp:
            try:
                return fp.read().rstrip('\n')  # trim inevitable trailing newlines
            except Exception as e:
                visidata.vd.exceptionCaught(e)
                return ''


@visidata.VisiData.api
def suspend(vd):
    import signal
    with SuspendCurses():
        os.kill(os.getpid(), signal.SIGSTOP)


def _breakpoint(*args, **kwargs):
    import pdb
    class VisiDataPdb(pdb.Pdb):
        def precmd(self, line):
            r = super().precmd(line)
            if not r:
                SuspendCurses.__exit__(None, None, None, None)
            return r

        def postcmd(self, stop, line):
            if stop:
                SuspendCurses.__enter__(None)
            return super().postcmd(stop, line)

    SuspendCurses.__enter__(None)
    VisiDataPdb(nosigint=True).set_trace()


sys.breakpointhook = _breakpoint


visidata.BaseSheet.addCommand('Ctrl+Z', 'suspend', 'suspend()', 'suspend VisiData process')
visidata.BaseSheet.addCommand('', 'breakpoint', 'breakpoint()', 'drop into pdb REPL')

visidata.vd.addGlobals(SuspendCurses=SuspendCurses)
