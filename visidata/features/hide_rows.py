'''Hide rows in place, like hide-col does for columns.
Hidden rows are taken out of sheet.rows (so they are not drawn, searched, or counted)
and kept aside until unhide-rows puts them back where they were.
Only the view changes, unlike delete-row: hidden rows are still written by save, so this
works on a --readonly sheet and does not mark the sheet modified.
Not available on sheets whose rows are not a list (e.g. pandas); use `"` there instead.'''

from copy import copy

from visidata import vd, VisiData, Sheet

Sheet.init('_hiddenRowBatches', list)  # stack of [(index, row), ...], one batch per hide; not copied with the sheet


@Sheet.property
def nHiddenRows(sheet):
    return sum(len(batch) for batch in sheet._hiddenRowBatches)


@Sheet.api
def addUndoHiddenRows(sheet):
    oldrows = list(sheet.rows)
    oldbatches = list(sheet._hiddenRowBatches)
    def _undo():
        sheet.rows[:] = oldrows
        sheet._hiddenRowBatches[:] = oldbatches
    vd.addUndo(_undo)


@Sheet.api
def hideRows(sheet, rows):
    'Take *rows* out of the sheet until unhideRows().'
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
    sheet.hideRows([r for r in sheet.rows if not sheet.isSelected(r)])


@Sheet.api
def rowsWithHidden(sheet):
    'Return a new list of all rows, with hidden rows back at their original positions.  The sheet is not changed.'
    rows = list(sheet.rows)
    for batch in reversed(sheet._hiddenRowBatches):  # last hidden first, so each batch's indexes are valid again
        for i, r in batch:
            rows.insert(i, r)
    if sheet._ordering and sheet._hiddenRowBatches:
        ordering = sheet.ordering
        rows.sort(key=lambda r: sheet.sortkey(r, ordering=ordering))  # rows may have been sorted since they were hidden
    return rows


@Sheet.api
def unhideRows(sheet):
    'Put all hidden rows back at their original positions.'
    n = sheet.nHiddenRows
    if not n:
        vd.fail('no hidden rows')

    sheet.addUndoHiddenRows()
    sheet.rows[:] = sheet.rowsWithHidden()  # must not reassign sheet.rows
    sheet._hiddenRowBatches.clear()
    vd.status(f'unhid {n} rows')


@VisiData.around
def saveSheets(vd, oldfunc, givenpath, *vsheets, **kwargs):
    'Hiding is only a view change, so save every row: hand savers a copy of each sheet that has hidden rows put back.'
    tosave = []
    withhidden = []
    for vs in vsheets:
        if getattr(vs, 'nHiddenRows', 0):
            withhidden.append(vs)
            vs = copy(vs)  # the copy starts with nothing hidden
            vs.rows = withhidden[-1].rowsWithHidden()
        tosave.append(vs)
    ret = oldfunc(vd, givenpath, *tosave, **kwargs)
    for vs in withhidden:
        vs.hasBeenModified = False  # saveSheets only cleared it on the copies
    return ret


@Sheet.before
def beforeLoad(sheet):
    sheet._hiddenRowBatches.clear()  # reload brings back every row


Sheet.addCommand('Shift+V', 'hide-selected-rows', 'hideRows(selectedRows or [cursorRow])', 'hide selected rows (or current row) (gShift+V to unhide)')
Sheet.addCommand('zShift+V', 'hide-unselected-rows', 'hideUnselectedRows()', 'hide rows that are not selected, keeping only the selected rows')
Sheet.addCommand('gShift+V', 'unhide-rows', 'unhideRows()', 'unhide all hidden rows on current sheet')

vd.addMenuItems('''
    Row > Hide > Selected rows > hide-selected-rows
    Row > Hide > Unselected rows > hide-unselected-rows
    Row > Hide > Unhide all > unhide-rows
''')
