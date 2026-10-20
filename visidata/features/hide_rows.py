'''Hide rows in place, like hide-col does for columns.
Hidden rows are taken out of the sheet (so they are not drawn, searched, or counted)
and kept aside until unhide-rows puts them back where they were.
Only the view changes, unlike delete-row: hidden rows are still written by save, so this
works on a --readonly sheet and does not mark the sheet modified.

On a sheet whose rows are a list the hidden rows are kept as (index, row) pairs.  On a
PandasSheet they are kept as a DataFrame slice plus their positions, and sheet.df and
sheet.rows are changed together.  Rows added or deleted while others are hidden shift the
position where the hidden rows come back; a sort is applied again when they return.

For code that drives a sheet without the command loop (e.g. after visidata.run() returns),
sheet.restoreHiddenRows() puts every hidden row back with no undo and no status message.'''

from copy import copy

from visidata import vd, VisiData, Sheet
from visidata.loaders._pandas import PandasSheet, DataFrameAdapter

Sheet.init('_hiddenRowBatches', list)  # stack of batches, one per hide; not copied with the sheet


class FrameBatch:
    '''Rows hidden from a PandasSheet: *frame* holds them, *positions* where each was in the frame before the hide.
    *stores* holds what SettableColumns kept for them, as {column: {row number in frame: value}}.'''
    def __init__(self, positions, frame, stores=None):
        self.positions = positions
        self.frame = frame
        self.stores = stores or {}

    def __len__(self):
        return len(self.frame)


def _isframe(sheet):
    return isinstance(sheet.rows, DataFrameAdapter)


@Sheet.property
def nHiddenRows(sheet):
    return sum(len(batch) for batch in sheet._hiddenRowBatches)


@Sheet.api
def addUndoHiddenRows(sheet):
    oldbatches = list(sheet._hiddenRowBatches)
    if _isframe(sheet):
        olddf = sheet.df  # replaced, not modified in place, by hide and unhide
        oldmask = copy(sheet._selectedMask)
        oldstores = sheet._snapshotStores()  # values are keyed by the index label, which hide and unhide renumber
        def _undo():
            sheet.df = olddf
            sheet._selectedMask = oldmask
            sheet._restoreStores(oldstores)
            sheet._hiddenRowBatches[:] = oldbatches
    else:
        oldrows = list(sheet.rows)
        def _undo():
            sheet.rows[:] = oldrows
            sheet._hiddenRowBatches[:] = oldbatches
    vd.addUndo(_undo)


@Sheet.api
def hideRows(sheet, rows):
    'Take *rows* out of the sheet until unhideRows().'
    if _isframe(sheet):
        return sheet._hideFrameRows(rows)
    if not isinstance(sheet.rows, list):
        vd.fail('cannot hide rows on this sheet; use `"` to open the selected rows instead')
    hideids = {sheet.rowid(r) for r in rows if r is not None}  # None: cursorRow on an empty sheet
    if not hideids:
        vd.fail('no rows to hide')

    sheet.addUndoHiddenRows()
    sheet.addUndoSelection()
    keep = []
    batch = []
    for i, r in enumerate(sheet.rows):
        if sheet.rowid(r) in hideids:
            batch.append((i, r))
            sheet.unselectRow(r)  # a hidden row must not count as selected
        else:
            keep.append(r)
    sheet.rows[:] = keep  # must not reassign sheet.rows
    sheet._hiddenRowBatches.append(batch)
    vd.status(f'hid {len(batch)} rows (gShift+V to unhide)')


@Sheet.api
def hideUnselectedRows(sheet):
    'Hide every row that is not selected, keeping only the selected rows.'
    sheet.onlySelectedRows  # fail if nothing is selected, instead of hiding everything
    if _isframe(sheet):
        return sheet._hideFrameMask(~sheet._selectedMask.to_numpy())
    sheet.hideRows([r for r in sheet.rows if not sheet.isSelected(r)])


@Sheet.api
def _hideFrameRows(sheet, rows):
    'Hide *rows* (a DataFrameAdapter, a DataFrame, or an iterable of Series) from a PandasSheet.'
    if isinstance(rows, DataFrameAdapter):
        rows = rows.df
    if hasattr(rows, 'index') and hasattr(rows, 'columns'):  # a DataFrame
        labels = rows.index
    else:
        labels = [r.name for r in rows if r is not None]  # None: cursorRow on an empty sheet
    sheet._checkSelectedIndex()
    sheet._hideFrameMask(sheet.df.index.isin(labels))


@Sheet.api
def _hideFrameMask(sheet, mask):
    'Hide the rows of a PandasSheet where the boolean array *mask* (one entry per row) is True.'
    pd = vd.importExternal('pandas')
    np = vd.importExternal('numpy')
    if not mask.any():
        vd.fail('no rows to hide')

    sheet.addUndoHiddenRows()
    sheet.addUndoSelection()
    df = sheet.df
    hidden = df.index[mask].tolist()
    stores = {c: {j: c._store[label] for j, label in enumerate(hidden) if label in c._store}
              for c in sheet._settableCols()}
    batch = FrameBatch(np.flatnonzero(mask), df[mask].copy(), stores)
    sheet._rekeyStores(df.index[~mask].get_indexer)  # a shown row's place among the shown rows is its new label
    keep = df[~mask].copy()  # copy: later cell edits must not write to a view of the old frame
    keep.index = pd.RangeIndex(len(keep))
    selected = sheet._selectedMask[~mask].reset_index(drop=True)  # hidden rows leave the selection
    sheet.df = keep  # replaces the frame inside sheet.rows; sheet.rows stays the same object
    sheet._selectedMask = selected
    sheet._hiddenRowBatches.append(batch)
    vd.status(f'hid {len(batch)} rows (gShift+V to unhide)')


def _frame_with_hidden(sheet):
    '''Return (frame, selected mask, stores) of a PandasSheet with hidden rows put back, renumbered from 0 and sorted if the sheet is.
    *stores* is {column: {new row number: value}} for the SettableColumns, which follow their rows.'''
    pd = vd.importExternal('pandas')
    np = vd.importExternal('numpy')
    sheet._checkSelectedIndex()
    frame = sheet.df
    selected = sheet._selectedMask.to_numpy()
    # every row gets a token that survives the shuffling below: shown rows their
    # position now, hidden rows a number past those, in the order they come back
    track = np.arange(len(frame))
    labelpos = {label: p for p, label in enumerate(frame.index.tolist())}
    values = {c: {labelpos[k]: v for k, v in c._store.items() if k in labelpos}
              for c in sheet._settableCols()}  # {column: {token: value}}
    for batch in reversed(sheet._hiddenRowBatches):  # last hidden first, so each batch's positions are valid again
        n, k = len(frame), len(batch)
        for c, store in batch.stores.items():
            if c in values:
                values[c].update({n + j: v for j, v in store.items()})
        # list.insert at each position in turn, but in one step: row j lands at min(position, n + j)
        dest = np.minimum(batch.positions, n + np.arange(k))
        perm = np.empty(n + k, dtype=np.intp)
        isbatch = np.zeros(n + k, dtype=bool)
        isbatch[dest] = True
        perm[dest] = n + np.arange(k)
        perm[~isbatch] = np.arange(n)
        frame = pd.concat((frame, batch.frame))
        selected = np.concatenate((selected, np.zeros(k, dtype=bool)))[perm]
        track = np.concatenate((track, n + np.arange(k)))[perm]  # the token of a hidden row is its place in the concat
        frame = frame.iloc[perm]
    frame = frame.reset_index(drop=True)
    if sheet._ordering and sheet._hiddenRowBatches:  # rows may have been sorted since they were hidden
        ordering = sheet.ordering[::-1]  # the same by/ascending as PandasSheet.sort
        frame = frame.sort_values(by=[c.expr for c, rev in ordering], ascending=[not rev for c, rev in ordering], kind='stable')
        selected = selected[frame.index.to_numpy()]
        track = track[frame.index.to_numpy()]
        frame = frame.reset_index(drop=True)
    stores = {c: {pos: vals[tok] for pos, tok in enumerate(track.tolist()) if tok in vals}
              for c, vals in values.items()}
    return frame, pd.Series(selected, index=frame.index), stores


@Sheet.api
def rowsWithHidden(sheet):
    'Return a new rows container with all rows, hidden rows back at their original positions.  The sheet is not changed.'
    if _isframe(sheet):
        if not sheet._hiddenRowBatches:
            return DataFrameAdapter(sheet.df.copy(deep=False))
        return DataFrameAdapter(_frame_with_hidden(sheet)[0])
    rows = list(sheet.rows)
    for batch in reversed(sheet._hiddenRowBatches):  # last hidden first, so each batch's indexes are valid again
        for i, r in batch:
            rows.insert(i, r)
    if sheet._ordering and sheet._hiddenRowBatches:
        ordering = sheet.ordering
        rows.sort(key=lambda r: sheet.sortkey(r, ordering=ordering))  # rows may have been sorted since they were hidden
    return rows


@Sheet.api
def restoreHiddenRows(sheet):
    '''Put all hidden rows back at their original positions and return how many.  Returns 0 if none are hidden.
    Unlike unhideRows(), no undo is recorded and no message is shown, so it is safe to call outside a command.'''
    n = sheet.nHiddenRows
    if not n:
        return 0
    if _isframe(sheet):
        frame, selected, stores = _frame_with_hidden(sheet)
        sheet.df = frame  # replaces the frame inside sheet.rows; sheet.rows stays the same object
        sheet._selectedMask = selected
        for c, store in stores.items():
            c._store = store
    else:
        sheet.rows[:] = sheet.rowsWithHidden()  # must not reassign sheet.rows
    sheet._hiddenRowBatches.clear()
    return n


@Sheet.api
def unhideRows(sheet):
    'Put all hidden rows back at their original positions.'
    if not sheet.nHiddenRows:
        vd.fail('no hidden rows')

    sheet.addUndoHiddenRows()
    if _isframe(sheet):
        sheet.addUndoSelection()
    n = sheet.restoreHiddenRows()
    vd.status(f'unhid {n} rows')


@VisiData.around
def saveSheets(vd, oldfunc, givenpath, *vsheets, **kwargs):
    'Hiding is only a view change, so save every row: hand savers a copy of each sheet that has hidden rows put back.'
    tosave = []
    withhidden = []
    for vs in vsheets:
        if getattr(vs, 'nHiddenRows', 0):
            withhidden.append(vs)
            orig = vs
            vs = copy(vs)  # the copy starts with nothing hidden
            vs.rows = orig.rowsWithHidden()
            if _isframe(orig):  # the copy's own columns hold values keyed by the renumbered labels
                for c, store in _frame_with_hidden(orig)[2].items():
                    vs.columns[orig.columns.index(c)]._store = store
        tosave.append(vs)
    ret = oldfunc(vd, givenpath, *tosave, **kwargs)
    for vs in withhidden:
        vs.hasBeenModified = False  # saveSheets only cleared it on the copies
    return ret


@Sheet.before
def beforeLoad(sheet):
    sheet._hiddenRowBatches.clear()  # reload brings back every row


@PandasSheet.before
def reload(sheet):  # PandasSheet.reload does not go through beforeLoad
    sheet._hiddenRowBatches.clear()


Sheet.addCommand('Shift+V', 'hide-selected-rows', 'hideRows(selectedRows or [cursorRow])', 'hide selected rows (or current row) (gShift+V to unhide)')
Sheet.addCommand('zShift+V', 'hide-unselected-rows', 'hideUnselectedRows()', 'hide rows that are not selected, keeping only the selected rows')
Sheet.addCommand('gShift+V', 'unhide-rows', 'unhideRows()', 'unhide all hidden rows on current sheet')

vd.addMenuItems('''
    Row > Hide > Selected rows > hide-selected-rows
    Row > Hide > Unselected rows > hide-unselected-rows
    Row > Hide > Unhide all > unhide-rows
''')
