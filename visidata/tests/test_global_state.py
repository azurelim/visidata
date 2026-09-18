from visidata import vd, Sheet, BaseSheet


class TestGlobalStateGuard:
    """The restore_global_state fixture in conftest must undo what a test leaks.

    These two run in definition order, so the second one sees whatever the
    first one failed to clean up.
    """

    def test_leak(self):
        vd.leaked_attr = 'leaked'
        Sheet.unbindkey('s')
        BaseSheet.addCommand('', 'test-leaked-command', 'pass')

        assert Sheet('probe').getCommand('s') is None
        assert Sheet('probe').getCommand('test-leaked-command') is not None

    def test_clean(self):
        assert not hasattr(vd, 'leaked_attr')
        assert Sheet('probe').getCommand('s').longname == 'select-row'
        assert Sheet('probe').getCommand('test-leaked-command') is None
