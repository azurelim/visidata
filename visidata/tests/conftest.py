import pytest
from unittest.mock import Mock


@pytest.fixture(autouse=True)
def restore_global_state():
    """Undo whatever a test did to the vd singleton and the command registries.

    The suite shares one VisiData object and one set of command tables, and
    nothing randomizes test order, so a test that stubs vd.getkeystroke or
    unbinds a key silently changes the meaning of every test that sorts after
    it.  Snapshotting costs well under a millisecond per test.

    vd.options is deliberately not restored: curses_setup sets options.confirm
    once per class, and reverting it between tests would strand the classes
    that depend on it.
    """
    import visidata
    vd = visidata.vd

    attrs = dict(vd.__dict__)
    commands = {k: dict(v) for k, v in vd.commands.items()}
    bindkeys = {k: dict(v) for k, v in vd.bindkeys.items()}
    # vd.cmdlog appends its hook here when first created, so a test that
    # creates one would leave a stale cmdlog hooked in for the next test
    beforeExecHooks = list(vd.beforeExecHooks)

    yield

    vd.beforeExecHooks[:] = beforeExecHooks
    vd.__dict__.clear()
    vd.__dict__.update(attrs)
    vd.commands.clear()
    vd.commands.update(commands)
    vd.bindkeys.clear()
    vd.bindkeys.update(bindkeys)


@pytest.fixture(scope="class")
def curses_setup():
    """Perform some curses prepwork"""

    import curses
    import visidata

    curses.curs_set = lambda v: None
    curses.doupdate = lambda: None
    visidata.options.confirm = 'y'


@pytest.fixture(scope="function")
def mock_screen():
    """Set up and return a mock curses screen object."""

    scr = Mock()
    scr.addstr = lambda *args, **kwargs: None
    scr.move = lambda *args, **kwargs: None
    scr.getmaxyx = lambda: (25, 80)

    return scr
