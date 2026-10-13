import pytest

from visidata import vd, Sheet, ItemColumn, Path


# rowdef: list of one str; hide-rows only changes the view, so a save must still write every row
def _sheet(readonly=False):
    vs = Sheet('t', columns=[ItemColumn('a', 0)], rows=[[str(i)] for i in range(5)])
    vs.options.readonly = readonly
    return vs


def _saved(tmp_path, vs):
    p = Path(tmp_path / 'out.tsv')
    vd.sync(vd.saveSheets(p, vs, confirm_overwrite=False))
    return p.read_text().split()


class TestSaveHiddenRows:
    def test_hidden_rows_are_saved_in_place(self, tmp_path):
        vs = _sheet()
        vs.hideRows([vs.rows[1], vs.rows[3]])
        assert [r[0] for r in vs.rows] == ['0', '2', '4']
        assert _saved(tmp_path, vs) == ['a', '0', '1', '2', '3', '4']

    def test_save_leaves_the_view_hidden(self, tmp_path):
        vs = _sheet()
        vs.hideRows([vs.rows[1]])
        _saved(tmp_path, vs)
        assert [r[0] for r in vs.rows] == ['0', '2', '3', '4']
        assert vs.nHiddenRows == 1
        assert not vs.hasBeenModified

    def test_hidden_rows_are_saved_on_a_readonly_sheet(self, tmp_path):
        vs = _sheet(readonly=True)
        vs.hideRows([vs.rows[0], vs.rows[4]])
        assert _saved(tmp_path, vs) == ['a', '0', '1', '2', '3', '4']

    def test_two_batches_keep_original_order(self, tmp_path):
        vs = _sheet()
        vs.hideRows([vs.rows[1]])
        vs.hideRows([vs.rows[2]])  # '3' now that '1' is out
        assert _saved(tmp_path, vs) == ['a', '0', '1', '2', '3', '4']

    def test_deleted_rows_are_not_saved(self, tmp_path):
        vs = _sheet()
        vs.hideRows([vs.rows[1]])
        vs.deleteBy(lambda r: r[0] == '3')
        assert _saved(tmp_path, vs) == ['a', '0', '1', '2', '4']

    def test_rows_with_hidden_follows_sort_order(self):
        vs = _sheet()
        vs.hideRows([vs.rows[1]])
        vs._ordering = [(vs.columns[0], True)]  # descending
        assert [r[0] for r in vs.rowsWithHidden()] == ['4', '3', '2', '1', '0']

    def test_rows_with_hidden_is_a_copy(self):
        vs = _sheet()
        assert vs.rowsWithHidden() is not vs.rows


# rowdef: pandas row (Series named by its index label); hidden rows live outside the DataFrame
def _psheet(readonly=False):
    pd = pytest.importorskip('pandas')
    from visidata.loaders._pandas import PandasSheet
    vs = PandasSheet('t', source=pd.DataFrame({'a': [0, 1, 2, 3, 4], 'b': list('vwxyz')}))
    vs.options.readonly = readonly
    vd.sync(vs.reload())
    return vs


def _a(vs):
    return vs.df['a'].tolist()


class TestPandasHideRows:
    def test_hide_rows(self):
        vs = _psheet()
        vs.hideRows([vs.rows[0], vs.rows[3]])  # label 0 is falsy: rowid() cannot be used to find it
        assert _a(vs) == [1, 2, 4]
        assert len(vs.rows) == 3 and vs.nRows == 3
        assert vs.nHiddenRows == 2
        assert not vs.hasBeenModified
        assert list(vs.df.index) == [0, 1, 2]  # renumbered, as after delete-row

    def test_hide_selected_rows_dataframe(self):
        vs = _psheet()
        vd.sync(vs.select([vs.rows[1], vs.rows[2]]))
        vs.hideRows(vs.selectedRows)  # what `hideRows(selectedRows or [cursorRow])` passes
        assert _a(vs) == [0, 3, 4]
        assert vs.nSelectedRows == 0  # a hidden row must not count as selected

    def test_hide_on_readonly_sheet(self):
        vs = _psheet(readonly=True)
        vs.hideRows([vs.rows[2]])
        assert _a(vs) == [0, 1, 3, 4]
        vs.unhideRows()
        assert _a(vs) == [0, 1, 2, 3, 4]
        assert not vs.hasBeenModified

    def test_unhide_restores_df_and_rows_in_step(self):
        vs = _psheet()
        vs.hideRows([vs.rows[1], vs.rows[3]])
        vs.unhideRows()
        assert _a(vs) == [0, 1, 2, 3, 4]
        assert vs.df['b'].tolist() == list('vwxyz')
        assert len(vs.rows) == 5 and vs.rows[3]['a'] == 3
        assert list(vs.df.index) == [0, 1, 2, 3, 4]
        assert vs.nHiddenRows == 0

    def test_restore_hidden_rows_without_a_command(self):
        vs = _psheet()
        vs.hideRows([vs.rows[1]])
        assert vs.restoreHiddenRows() == 1  # no undo, no status: callable after run() has returned
        assert _a(vs) == [0, 1, 2, 3, 4]
        assert vs.restoreHiddenRows() == 0  # nothing hidden is not an error

    def test_two_batches(self):
        vs = _psheet()
        vs.hideRows([vs.rows[1]])
        vs.hideRows([vs.rows[1]])  # '2' now that '1' is out
        assert _a(vs) == [0, 3, 4] and vs.nHiddenRows == 2
        vs.unhideRows()
        assert _a(vs) == [0, 1, 2, 3, 4]

    def test_edits_to_visible_rows_survive(self):
        vs = _psheet()
        vs.hideRows([vs.rows[0]])
        vs.columns[0].setValue(vs.rows[0], 99)  # label 0 is the old row 1
        vs.unhideRows()
        assert _a(vs) == [0, 99, 2, 3, 4]

    def test_deleting_visible_rows_keeps_hidden_ones(self):
        vs = _psheet()
        vs.hideRows([vs.rows[1]])
        vs.deleteBy(vs.df['a'] == 3)
        assert _a(vs) == [0, 2, 4]
        vs.unhideRows()
        assert _a(vs) == [0, 1, 2, 4]

    def test_sorted_while_hidden(self):
        vs = _psheet()
        vs.hideRows([vs.rows[1]])
        vs._ordering = [(vs.columns[0], True)]  # descending
        vs.unhideRows()
        assert _a(vs) == [4, 3, 2, 1, 0]
        assert vs.df['b'].tolist() == list('zyxwv')

    def test_hide_unselected_rows(self):
        vs = _psheet()
        vd.sync(vs.select([vs.rows[0], vs.rows[2]]))
        vs.hideUnselectedRows()
        assert _a(vs) == [0, 2]
        assert vs.nSelectedRows == 2  # still selected, now at the renumbered positions
        assert vs.selectedRows.df['a'].tolist() == [0, 2]

    def test_hide_unselected_fails_when_nothing_selected(self):
        vs = _psheet()
        with pytest.raises(Exception, match='no rows selected'):
            vs.hideUnselectedRows()
        assert _a(vs) == [0, 1, 2, 3, 4]

    def test_hidden_rows_are_saved(self, tmp_path):
        vs = _psheet()
        vs.hideRows([vs.rows[1], vs.rows[3]])
        assert _saved(tmp_path, vs) == ['a', 'b', '0', 'v', '1', 'w', '2', 'x', '3', 'y', '4', 'z']
        assert _a(vs) == [0, 2, 4] and vs.nHiddenRows == 2

    def test_reload_clears_hidden_rows(self):
        vs = _psheet()
        vs.hideRows([vs.rows[1]])
        vd.sync(vs.reload())
        assert _a(vs) == [0, 1, 2, 3, 4] and vs.nHiddenRows == 0


# SettableColumn keeps its values by index label, which hiding renumbers: the values
# of a new column must follow their rows out of the view and back into it
def _settable(n=12):
    pytest.importorskip('pandas')
    from visidata.loaders._pandas import _settable_sheet
    return _settable_sheet(vd, n)       # a = 0..n-1, new = 1..5 on a = 5..9


def _new_by_a(vs):
    return {vs.rows[i]['a']: vs.column('new').getValue(vs.rows[i]) for i in range(vs.nRows)
            if vs.column('new').getValue(vs.rows[i]) is not None}


class TestPandasHideRowsSettableColumn:
    FILLED = {5: 1, 6: 2, 7: 3, 8: 4, 9: 5}

    def test_values_follow_rows_when_others_are_hidden(self):
        vs, col = _settable()
        vs.hideRows([vs.rows[0], vs.rows[1]])
        assert _new_by_a(vs) == self.FILLED
        vs.unhideRows()
        assert _new_by_a(vs) == self.FILLED

    def test_hidden_rows_keep_their_values(self):
        vs, col = _settable()
        vs.hideRows([vs.rows[6], vs.rows[8]])       # a=6 and a=8 hold 2 and 4
        assert _new_by_a(vs) == {5: 1, 7: 3, 9: 5}
        vs.unhideRows()
        assert _new_by_a(vs) == self.FILLED

    def test_two_batches(self):
        vs, col = _settable()
        vs.hideRows([vs.rows[6]])
        vs.hideRows([vs.rows[0], vs.rows[6]])       # a=0 and, now at position 6, a=7
        assert _new_by_a(vs) == {5: 1, 8: 4, 9: 5}
        vs.unhideRows()
        assert _new_by_a(vs) == self.FILLED

    def test_sorted_while_hidden(self):
        vs, col = _settable()
        vs.hideRows([vs.rows[6], vs.rows[0]])
        vs._ordering = [(vs.column('a'), True)]
        vs.sort()
        assert _new_by_a(vs) == {5: 1, 7: 3, 8: 4, 9: 5}
        vs.unhideRows()
        assert vs.df['a'].tolist() == list(range(11, -1, -1))
        assert _new_by_a(vs) == self.FILLED

    def test_value_set_while_hidden_survives(self):
        vs, col = _settable()
        vs.hideRows([vs.rows[0]])
        col.setValue(vs.rows[0], 'x')               # a=1
        vs.unhideRows()
        assert _new_by_a(vs) == {**self.FILLED, 1: 'x'}

    @staticmethod
    def _undo(action):
        'Run *action*, then replay the undos it registered the way vd.undo() does.'
        from unittest.mock import patch
        with patch.object(vd, 'addUndo') as m:
            action()
        for call in reversed(m.call_args_list):
            func, *args = call[0]
            func(*args, **call[1])

    def test_undo_of_hide(self):
        vs, col = _settable()
        self._undo(lambda: vs.hideRows([vs.rows[0], vs.rows[6]]))
        assert vs.nHiddenRows == 0
        assert _new_by_a(vs) == self.FILLED

    def test_undo_of_unhide(self):
        vs, col = _settable()
        vs.hideRows([vs.rows[0], vs.rows[6]])
        self._undo(vs.unhideRows)
        assert vs.nHiddenRows == 2
        assert _new_by_a(vs) == {5: 1, 7: 3, 8: 4, 9: 5}    # a=6 is hidden again, with its value
        vs.unhideRows()
        assert _new_by_a(vs) == self.FILLED

    def test_hidden_rows_are_saved_with_their_values(self, tmp_path):
        vs, col = _settable(10)
        vs.hideRows([vs.rows[0], vs.rows[6]])
        p = Path(tmp_path / 'out.tsv')
        vd.sync(vd.saveSheets(p, vs, confirm_overwrite=False))
        assert p.read_text().split('\n')[1:11] == ['0\t', '1\t', '2\t', '3\t', '4\t', '5\t1', '6\t2', '7\t3', '8\t4', '9\t5']
        assert _new_by_a(vs) == {5: 1, 7: 3, 8: 4, 9: 5}
