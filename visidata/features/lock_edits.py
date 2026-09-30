'''Refuse edits to cell values on data sheets, for browsing data without risk of changing it.
Metasheets (Options, Columns, Sheets, ...) stay editable, so the lock can be lifted with zO
(sheet options; the CLI flag also sets it per-sheet, so the global Options Sheet is not enough).
Renaming columns, adding/deleting rows, and saving are not affected; combine with -ro to also protect files.'''

from visidata import vd, VisiData, Sheet, Column

vd.option('lock_edits', False, 'refuse edits to cell values on data sheets')


@Sheet.api
def checkEditsAllowed(sheet):
    'Fail if cell edits are locked on *sheet*.  Metasheets (non-precious) are never locked.'
    if sheet.precious and sheet.options.lock_edits:
        vd.fail('cell edits are locked (--lock-edits)')


# fail before prompting for input
@Sheet.before
def editCell(sheet, vcolidx=None, rowidx=None, value=None, **kwargs):
    if rowidx is None or rowidx >= 0:  # negative rowidx is the column name, not a cell
        sheet.checkEditsAllowed()


@Sheet.before
def syseditCells(sheet, cols, rows, filetype=None):
    sheet.checkEditsAllowed()


# fail once per bulk edit, instead of once per row
@VisiData.before
def addUndoSetValues(vd, cols, rows):
    for col in cols:
        if col.sheet:
            col.sheet.checkEditsAllowed()


# every edit path ends here
@Column.before
def setValue(col, row, val, setModified=True):
    if col.sheet:
        col.sheet.checkEditsAllowed()
