'''Refuse changes to the data on data sheets: editing cells, adding/deleting rows, and
adding/deleting/renaming columns, for browsing data without risk of changing it.
Columns are covered on the sheet itself and through its Columns Sheet, whose rows are the source columns.
Other metasheets (Options, Sheets, ...) stay editable, so the lock can be lifted with zO
(sheet options; the CLI flag also sets it per-sheet, so the global Options Sheet is not enough).
Hiding columns, sliding rows, sorting, and saving are not affected; add --no-overwrite to also protect files.'''

import functools

from visidata import vd, VisiData, Sheet, Column, ColumnsSheet
from visidata.loaders._pandas import PandasSheet

vd.option('readonly', False, 'refuse editing cells, adding/deleting rows, and adding/deleting/renaming columns on data sheets')
vd.optalias('ro', 'readonly')


@Sheet.api
def checkEditsAllowed(sheet):
    'Fail if *sheet* is readonly.'
    if sheet.isReadonly:
        vd.fail('sheet is readonly')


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


# every edit path ends in a setValue: Column's, or a subclass's own that may
# never call it (ExpandedColumn writes into the nested value), so each one is guarded
def guardSetValue(cls):
    'Make *cls*.setValue, if *cls* defines one, fail on a readonly sheet before it changes anything.'
    orig = cls.__dict__.get('setValue')
    if orig is None or getattr(orig, '_readonly_guard', False):
        return

    @functools.wraps(orig)
    def setValue(col, row, *args, **kwargs):
        if col.sheet:
            col.sheet.checkEditsAllowed()
            checkColumnsEditsAllowed(col, [row])
        return orig(col, row, *args, **kwargs)

    setValue._readonly_guard = True
    cls.setValue = setValue


def guardSubclasses(cls):
    guardSetValue(cls)
    for sub in cls.__subclasses__():
        guardSubclasses(sub)


guardSubclasses(Column)  # the classes defined so far, and through __init_subclass__ those defined later

def _init_subclass(cls, **kwargs):
    super(Column, cls).__init_subclass__(**kwargs)
    guardSetValue(cls)

# set directly: Column.class_api would wraps() the builtin object.__init_subclass__, which refuses it
Column.__init_subclass__ = classmethod(_init_subclass)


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


def test_readonly_covers_columns_that_override_setValue(vd):
    '''A Column subclass with its own setValue must not slip past the lock.

    The lock wrapped Column.setValue only; ExpandedColumn (expand-col) writes
    into the nested value itself, so `f` (setcol-fill) on an expanded column
    changed the data of a readonly sheet.'''
    from visidata import Sheet, ItemColumn, WritableColumn
    from visidata.features.expand_cols import ExpandedColumn

    vs = Sheet('t', rows=[{'d': {'x': 'a'}}, {'d': {'x': None}}], columns=[ItemColumn('d')])
    vs.precious = True
    vs.options.readonly = True
    expanded = ExpandedColumn('d.x', origCol=vs.column('d'), expr='x')
    vs.addColumn(expanded)

    class LaterColumn(WritableColumn):   # defined after this feature was loaded
        def setValue(self, row, val, setModified=True):
            row['d'] = val
    later = LaterColumn('later')
    vs.addColumn(later)

    for col in (expanded, later):
        try:
            col.setValue(vs.rows[1], 'changed')
        except Exception as e:
            assert 'readonly' in str(e), e
        else:
            assert False, f'{type(col).__name__}.setValue changed a readonly sheet'
    assert vs.rows[1] == {'d': {'x': None}}
