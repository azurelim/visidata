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
