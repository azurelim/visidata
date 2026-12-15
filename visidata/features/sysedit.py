from copy import copy
from visidata import vd, asyncthread, Path, Sheet, IndexSheet, TableSheet


@Sheet.api
def syseditCells(sheet, cols, rows, filetype=None):
    filetype = filetype or vd.input("edit %d %s as filetype: " % (len(rows), sheet.rowtype), value=sheet.options.save_filetype or 'tsv')
    vd.sync(sheet.syseditCells_async(cols, rows, filetype))


@Sheet.api
def syseditCell(sheet, col, row):
    'Open the cell at *row*, *col* in $EDITOR and set it to the result.  On a readonly sheet the cell only opens for viewing (e.g. to copy part of it); edits are discarded.'
    readonly = getattr(sheet, 'isReadonly', False)
    cd = col.getFullDisplayValue(row)
    e = vd.launchExternalEditor(cd, viewonly=readonly)  # vim gets -M -R
    if e == cd:
        return
    if readonly:  # editors without view-only flags can still change the temp file
        vd.warning('sheet is readonly; edits discarded')
        return
    try:
        v = col.type(e)  # convert like edit-cell does; pandas 3 refuses a str in an int64 column
    except Exception as ex:
        vd.fail(f'cannot convert `{e}` to {getattr(col.type, "__name__", col.type)}: {ex}')
    else:
        return col.setValues([row], v)


@Sheet.api
@asyncthread
def syseditCells_async(sheet, cols, rows, filetype=None):
    vs = copy(sheet)
    vs.rows = rows or vd.fail('no %s selected' % sheet.rowtype)
    vs.columns = cols

    with vd.TempFile() as temp:
        temp.close()  #2118
        p = Path(temp.name)

        vd.status(f'copying {vs.nRows} {vs.rowtype} to {p} as {filetype}')
        vd.sync(vd.saveSheets(p, vs))

        tempvs = vd.openSource(p, filetype=filetype)

        vd.launchExternalEditorPath(p)
        tempvs.source = p
        vd.sync(tempvs.ensureLoaded())

        while isinstance(tempvs, IndexSheet):
            vd.sync(tempvs.ensureLoaded())
            tempvs = tempvs.rows[0]

        for col in sheet.visibleCols:
            tempcol = tempvs.colsByName.get(col.name)
            if not tempcol: # column not in edited version
                continue
            # only assign values that were changed by the editor
            edited_rows = []
            edited_vals = []
            for r, r_edited in zip(rows, tempvs.rows):
                v = tempcol.getFullDisplayValue(r_edited)
                if col.getFullDisplayValue(r) != v:
                    edited_rows.append(r)
                    edited_vals.append(v)
            if edited_rows:
                col.setValuesTyped(edited_rows, *edited_vals)


TableSheet.addCommand('Ctrl+O', 'sysedit-cell', 'syseditCell(cursorCol, cursorRow)', 'edit current cell in external $EDITOR (view only on a readonly sheet)')
Sheet.addCommand('gCtrl+O', 'sysedit-selected', 'syseditCells(visibleCols, onlySelectedRows)', 'edit rows in $EDITOR')
