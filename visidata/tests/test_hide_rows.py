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
