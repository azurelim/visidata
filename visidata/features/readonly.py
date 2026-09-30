'''Refuse changes to the data on data sheets: editing cells, adding/deleting rows, and
adding/deleting/renaming columns, for browsing data without risk of changing it.
Columns are covered on the sheet itself and through its Columns Sheet, whose rows are the source columns.
Other metasheets (Options, Sheets, ...) stay editable, so the lock can be lifted with zO
(sheet options; the CLI flag also sets it per-sheet, so the global Options Sheet is not enough).
Hiding columns, sliding rows, sorting, and saving are not affected; add --no-overwrite to also protect files.'''

from visidata import vd, VisiData, Sheet, Column, ColumnsSheet
from visidata.loaders._pandas import PandasSheet

vd.option('readonly', False, 'refuse editing cells, adding/deleting rows, and adding/deleting/renaming columns on data sheets')
vd.optalias('ro', 'readonly')


@Sheet.api
def checkEditsAllowed(sheet):
    'Fail if *sheet* is readonly.'
    if sheet.isReadonly:
        vd.fail('sheet is readonly (--readonly)')


@Sheet.property
def isReadonly(sheet):
    'True if edits are locked on *sheet*.  Metasheets (non-precious) are never readonly.'
    return sheet.precious and sheet.options.readonly


@ColumnsSheet.api
def checkSourceEditsAllowed(sheet):
    'Fail if edits are locked on any source sheet, whose columns are the rows of this Columns Sheet.'
    for vs in sheet.source:
        if isinstance(vs, Sheet):
            vs.checkEditsAllowed()


def checkColumnsEditsAllowed(col, rows):
    'Renaming source columns on a Columns Sheet (the `name` column) is locked with the source sheet.'
    if isinstance(col.sheet, ColumnsSheet) and col.name == 'name':
        for srcsheet in {id(r.sheet): r.sheet for r in rows if getattr(r, 'sheet', None)}.values():
            srcsheet.checkEditsAllowed()


# fail before prompting for input; negative rowidx is the column name (rename-col)
@Sheet.before
def editCell(sheet, vcolidx=None, rowidx=None, value=None, **kwargs):
    sheet.checkEditsAllowed()
    if isinstance(sheet, ColumnsSheet) and (rowidx is None or rowidx >= 0) and sheet.rows:
        col = sheet.availCols[sheet.cursorVisibleColIndex if vcolidx is None else vcolidx]
        checkColumnsEditsAllowed(col, [sheet.rows[sheet.cursorRowIndex if rowidx is None else rowidx]])


@Sheet.before
def syseditCells(sheet, cols, rows, filetype=None):
    sheet.checkEditsAllowed()


# fail once per bulk edit, instead of once per row
@VisiData.before
def addUndoSetValues(vd, cols, rows):
    for col in cols:
        if col.sheet:
            col.sheet.checkEditsAllowed()
            checkColumnsEditsAllowed(col, rows)


# every edit path ends here
@Column.before
def setValue(col, row, val, setModified=True):
    if col.sheet:
        col.sheet.checkEditsAllowed()
        checkColumnsEditsAllowed(col, [row])


# adding and deleting rows (a, ga, p, P, d, gd, x, gx); loaders use addRow, so loading is unaffected
@Sheet.before
def addRows(sheet, *args, **kwargs):
    sheet.checkEditsAllowed()


@Sheet.before
def deleteBy(sheet, *args, **kwargs):
    sheet.checkEditsAllowed()


@Sheet.before
def delete_row(sheet, *args, **kwargs):  # d, x
    sheet.checkEditsAllowed()


# PandasSheet overrides all three
@PandasSheet.before
def addRows(sheet, *args, **kwargs):
    sheet.checkEditsAllowed()


@PandasSheet.before
def delete_row(sheet, *args, **kwargs):
    sheet.checkEditsAllowed()


@PandasSheet.before
def deleteBy(sheet, *args, **kwargs):
    sheet.checkEditsAllowed()


# adding columns (za, gza, =, split, regex capture, ...); loaders use addColumn
@Sheet.before
def addColumnAtCursor(sheet, *cols):
    sheet.checkEditsAllowed()


# renaming columns from row contents (z^, g^, gz^)
@Sheet.before
def updateColNames(sheet, rows, cols, overwrite=False):
    sheet.checkEditsAllowed()


# on a Columns Sheet, adding/deleting rows adds/deletes source columns
@ColumnsSheet.before
def addRows(sheet, *args, **kwargs):
    sheet.checkSourceEditsAllowed()


@ColumnsSheet.before
def deleteBy(sheet, *args, **kwargs):
    sheet.checkSourceEditsAllowed()


@ColumnsSheet.before
def delete_row(sheet, *args, **kwargs):
    sheet.checkSourceEditsAllowed()


@ColumnsSheet.before
def join_cols(sheet):
    sheet.checkSourceEditsAllowed()
