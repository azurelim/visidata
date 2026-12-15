import stat

import pytest

from visidata import vd


# rowdef: n/a — exercises the $EDITOR launch+readback path that Ctrl+O uses
# during cell editing (visidata/_input.py: `edit_v = vd.launchExternalEditor(v)`)
# and that DirSheet sysopen-row uses. A non-interactive $EDITOR script stands in
# for the human, so the launch/readback is assertable headlessly (manual-tests.md #18).
class TestLaunchEditor:
    def _editor(self, tmp_path, body):
        'Write an executable $EDITOR script whose body acts on "$1" (the temp file).'
        p = tmp_path / 'fakeeditor.sh'
        p.write_text('#!/bin/sh\n' + body + '\n')
        p.chmod(p.stat().st_mode | stat.S_IXUSR)
        return str(p)

    def test_readback(self, tmp_path, monkeypatch):
        # editor rewrites the file; launchExternalEditor returns the new contents
        monkeypatch.setenv('EDITOR', self._editor(tmp_path, 'printf EDITED-"$(cat "$1")" > "$1"'))
        assert vd.launchExternalEditor('hello') == 'EDITED-hello'

    def test_trailing_newlines_trimmed(self, tmp_path, monkeypatch):
        # the function rstrips inevitable trailing newlines a real editor adds
        monkeypatch.setenv('EDITOR', self._editor(tmp_path, 'printf "one\\ntwo\\n\\n" > "$1"'))
        assert vd.launchExternalEditor('x') == 'one\ntwo'

    def test_unchanged_roundtrips(self, tmp_path, monkeypatch):
        # editor that leaves the file alone returns the original value
        monkeypatch.setenv('EDITOR', self._editor(tmp_path, ':'))
        assert vd.launchExternalEditor('keepme') == 'keepme'

    def test_no_editor_fails(self, monkeypatch):
        monkeypatch.delenv('EDITOR', raising=False)
        monkeypatch.delenv('VISUAL', raising=False)
        with pytest.raises(Exception):
            vd.launchExternalEditor('hello')


# Ctrl+O (sysedit-cell): on a --readonly sheet the cell still opens in $EDITOR,
# so text can be selected and copied, but whatever the editor writes is discarded.
class TestSyseditCell:
    def _sheet(self, readonly):
        from visidata import Sheet, ItemColumn
        vs = Sheet('t', columns=[ItemColumn('a', 0)], rows=[['orig']])
        vs.options.readonly = readonly
        return vs

    def _run(self, tmp_path, monkeypatch, readonly):
        marker = tmp_path / 'opened'
        monkeypatch.setenv('EDITOR', TestLaunchEditor._editor(None, tmp_path, f'touch {marker}; printf changed > "$1"'))
        vs = self._sheet(readonly)
        vd.sync(vs.syseditCell(vs.columns[0], vs.rows[0]))
        vd.sync()
        return marker.exists(), vs.rows[0][0]

    def test_edits_cell(self, tmp_path, monkeypatch):
        assert self._run(tmp_path, monkeypatch, readonly=False) == (True, 'changed')

    def test_readonly_opens_but_discards(self, tmp_path, monkeypatch):
        assert self._run(tmp_path, monkeypatch, readonly=True) == (True, 'orig')

    # a vim-family $EDITOR is told not to modify the buffer (-M -R) on a readonly sheet
    def _vim_args(self, tmp_path, monkeypatch, readonly):
        argsfile = tmp_path / 'args'
        bindir = tmp_path / 'bin'
        bindir.mkdir()
        vim = bindir / 'vim'
        vim.write_text(f'#!/bin/sh\necho "$@" > {argsfile}\n')
        vim.chmod(vim.stat().st_mode | stat.S_IXUSR)
        monkeypatch.setenv('EDITOR', str(vim))
        vs = self._sheet(readonly)
        vd.sync(vs.syseditCell(vs.columns[0], vs.rows[0]))
        return argsfile.read_text().split()[:-1]  # drop the temp file path

    def test_readonly_vim_viewonly_flags(self, tmp_path, monkeypatch):
        assert self._vim_args(tmp_path, monkeypatch, readonly=True) == ['-M', '-R']

    def test_vim_no_flags_when_writable(self, tmp_path, monkeypatch):
        assert self._vim_args(tmp_path, monkeypatch, readonly=False) == []


# Ctrl+O on a typed column converts the editor's text through the column type,
# like edit-cell does.  pandas 3 refuses to write a str into an int64 column
# (`TypeError: Invalid value '77' for dtype 'int64'`); pandas 2 silently upcast it.
class TestSyseditCellTyped:
    def _edit(self, tmp_path, monkeypatch, vs, col, text):
        monkeypatch.setenv('EDITOR', TestLaunchEditor._editor(None, tmp_path, f'printf {text} > "$1"'))
        vd.sync(vs.syseditCell(col, vs.rows[0]))
        vd.sync()

    def test_int_column(self, tmp_path, monkeypatch):
        from visidata import Sheet, ItemColumn
        vs = Sheet('t', columns=[ItemColumn('a', 0, type=int)], rows=[[1]])
        self._edit(tmp_path, monkeypatch, vs, vs.columns[0], '77')
        assert vs.rows[0][0] == 77

    def test_bad_value_fails_and_keeps_cell(self, tmp_path, monkeypatch):
        from visidata import Sheet, ItemColumn
        vs = Sheet('t', columns=[ItemColumn('a', 0, type=int)], rows=[[1]])
        with pytest.raises(Exception, match='int'):
            self._edit(tmp_path, monkeypatch, vs, vs.columns[0], 'abc')
        assert vs.rows[0][0] == 1

    def test_pandas_int64(self, tmp_path, monkeypatch):
        pd = pytest.importorskip('pandas')
        from visidata import PandasSheet
        vs = PandasSheet('df', source=pd.DataFrame({'kol': [1, 2]}))
        vd.sync(vs.ensureLoaded())
        col = vs.colsByName['kol']
        self._edit(tmp_path, monkeypatch, vs, col, '77')
        assert vs.df['kol'].dtype == 'int64'
        assert vs.df['kol'].iloc[0] == 77
