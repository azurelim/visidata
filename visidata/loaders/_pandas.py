import sys
import datetime
import random
from collections.abc import Sequence
from copy import copy
from functools import partial

from visidata import VisiData, vd, Sheet, date, datedelta, boolean, anytype, Path, options, Column, SettableColumn, asyncthread, Progress, undoAttrCopyFunc, run

@VisiData.api
def open_pandas(vd, p):
    return PandasSheet(p.base_stem, source=p)

@VisiData.api
def open_dta(vd, p):
    return PandasSheet(p.base_stem, source=p, filetype='stata')

VisiData.open_stata = VisiData.open_pandas

for ft in 'feather gbq orc pickle sas stata'.split():
    funcname ='open_'+ft
    if not getattr(VisiData, funcname, None):
        setattr(VisiData, funcname, lambda vd,p,ft=ft: PandasSheet(p.base_stem, source=p, filetype=ft))

@VisiData.api
@asyncthread
def save_dta(vd, p, *sheets):
    import pandas as pd
    import numpy as np

    # STATA is a one-sheet software
    # Save only the first sheet
    vs = sheets[0]

    columns = [col.name for col in vs.visibleCols]

    # Get data types
    types = list()
    dispvals = next(vs.iterdispvals(format=True))
    for col,_ in dispvals.items():
        if col.type in [boolean, bool, int, float]:
            types.append(col.type)
        elif vd.isNumeric(col):
            types.append(float)
        else:
            types.append(str)

    # Populate numpy array
    data = np.empty((vs.nRows, len(columns)), dtype=object)
    for r_i, dispvals in enumerate(vs.iterdispvals(format=True)):
        for c_i, v in enumerate(dispvals.values()):
            data[r_i, c_i] = v

    # Convert to pandas DataFrame and save
    dtype = {col:t for col,t in zip(columns, types)}
    df = pd.DataFrame(data, columns=columns)
    df = df.astype(dtype)
    df.to_stata(p, version=118, write_index=False)

class DataFrameAdapter:
    def __init__(self, df):
        pd = vd.importExternal('pandas')
        if not isinstance(df, pd.DataFrame):
            vd.fail('%s is not a dataframe' % type(df).__name__)

        self.df = df

    def __len__(self):
        if 'df' not in self.__dict__:
            return 0
        return len(self.df)

    def __getitem__(self, k):
        if isinstance(k, slice):
            return DataFrameAdapter(self.df.iloc[k])
        return self.df.iloc[k]

    def clear(self):
        '''Let go of the frame, as list.clear() lets go of the rows; Q
        (quit-sheet-free) calls this to free the memory.  Without it the call
        reached DataFrame, which has no clear(), and Q failed.'''
        self.__dict__.pop('df', None)

    def __getattr__(self, k):
        if 'df' not in self.__dict__:
            raise AttributeError(f"'{self.__class__.__name__}' has no attribute '{k}'")
        return getattr(self.df, k)

# random.sample (select-random, the sampling in expand-col) takes only a Sequence;
# DataFrameAdapter already has positional __len__ and __getitem__
Sequence.register(DataFrameAdapter)

# pandas' missing-value sentinels, bound once pandas is imported; getValue runs
# per cell, so this avoids reaching for the module on every lookup
_NA = _NAT = object()


# source=DataFrame
class PandasSheet(Sheet):
    '''Sheet sourced from a pandas.DataFrame

    Warning:
        The index of the pandas.DataFrame input must be unique.
        Otherwise the selection functionality, which relies on
        looking up selected rows via the index, will break.
        This can be done by calling reset_index().

    Note:
        Columns starting with "__vd_" are reserved for internal usage
        by the VisiData loader.
    '''

    def dtype_to_type(self, dtype):
        '''Return the VisiData type closest to pandas *dtype*.

        Discriminating on .kind covers numpy and pandas extension dtypes
        alike, including the timezone-aware and arrow-backed ones that
        np.issubdtype raises on.'''
        pd = vd.importExternal('pandas')

        if hasattr(dtype, 'categories'):  # the categories carry the real type
            return self.dtype_to_type(dtype.categories.dtype)

        kind = getattr(dtype, 'kind', '')

        if kind == 'm':
            # numpy reports timedelta64 as an integer subtype, so this has to
            # come first or durations end up typed as int and error on use
            return datedelta
        if kind == 'M':  # naive and tz-aware alike
            return date
        if kind == 'i' or kind == 'u':
            return int
        if kind == 'f':
            return float
        if kind == 'b':
            return boolean
        if isinstance(dtype, pd.StringDtype):  # 'string', and 'str' since pandas 3
            return str

        # complex, object, period and interval have no VisiData equivalent;
        # anytype passes the value through untouched rather than erroring on it
        return anytype

    def describeMeta(self, srccol):
        'Supply the pandas dtype and memory use of *srccol* to the Describe sheet.'
        df = self.df
        if df is None or srccol.expr not in df:
            return {}

        s = df[srccol.expr]
        # index=False so that the index memory is not charged to whichever column is measured
        return dict(dtype=str(s.dtype), membytes=int(s.memory_usage(deep=True, index=False)))

    def read_tsv(self, path, **kwargs):
        'Partial function for reading TSV files using pd.read_csv'
        pd = vd.importExternal('pandas')
        return pd.read_csv(path, sep='\t', **kwargs)

    @property
    def df(self):
        if isinstance(getattr(self, 'rows', None), DataFrameAdapter):
            return self.rows.df

    @df.setter
    def df(self, val):
        if isinstance(getattr(self, 'rows', None), DataFrameAdapter):
            self.rows.df = val
        else:
            self.rows = DataFrameAdapter(val)

    def getValue(self, col, row):
        '''Look up column values in the underlying DataFrame.'''
        v = col.sheet.df.loc[row.name, col.expr]
        # NA and NaT are not None, so wrapply() would hand them to the column
        # type and turn a missing value into an error instead of a null
        if v is _NA or v is _NAT:
            return None
        # text columns hold a gap as NaN (pandas 3 `str`, and object columns
        # from read_csv); only in a float column is NaN a value of its own
        if v.__class__ is float and v != v and col.sheet.df[col.expr].dtype.kind != 'f':
            return None
        return v

    def setValue(self, col, row, val):
        '''
        Update a column's value in the underlying DataFrame, loosening the
        column's type as needed. Take care to avoid assigning to a view or
        a copy as noted here:

        https://pandas.pydata.org/pandas-docs/stable/user_guide/indexing.html#why-does-assignment-fail-when-using-chained-indexing
        '''
        if isinstance(row, dict):
            # a row from newRow(), filled in by paste before addRows takes it
            row[col.expr] = val
            return

        df = col.sheet.df
        dtype = df[col.expr].dtype

        tz = getattr(dtype, 'tz', None)
        if tz is not None and isinstance(val, datetime.datetime):
            # the date type hands back a naive datetime; pandas 3 refuses it
            # in a tz-aware column and pandas 2 made the column object, so
            # every cell lost its zone.  Naive is wall time in the column's zone.
            pd = vd.importExternal('pandas')
            try:
                ts = pd.Timestamp(val)
                val = ts.tz_localize(tz) if ts.tzinfo is None else ts.tz_convert(tz)
            except Exception:   # e.g. a wall time a DST change skips: let the fallback below have it
                pass

        if val is None:
            # int and bool cannot hold a gap, and pandas settles on float64 and
            # NaN for them -- the column stops being integers at all. Widening
            # to the nullable counterpart first keeps the width and the type.
            blank = self.blank_dtype(dtype)
            if blank is not dtype:
                df[col.expr] = df[col.expr].astype(blank)

        try:
            df.loc[row.name, col.expr] = val
        except (ValueError, TypeError):
            # pandas <3 widened the column itself on assignment; pandas 3
            # raises TypeError and widens nothing, so do it explicitly or the
            # retry raises again and the edit is lost
            vd.warning(f'type of {val} does not match column `{col.name}`; changing type')
            col.type = anytype
            df[col.expr] = df[col.expr].astype(object)
            df.loc[row.name, col.expr] = val
        self.setModified()

    @asyncthread
    def reload(self):
        pd = vd.importExternal('pandas')

        global _NA, _NAT
        _NA, _NAT = pd.NA, pd.NaT

        df = None
        if isinstance(self.source, pd.DataFrame):
            df = self.source
        elif isinstance(self.source, Path):
            filetype = getattr(self, 'filetype', self.source.ext)
            if filetype == 'tsv':
                readfunc = self.read_tsv
            elif filetype == 'jsonl':
                readfunc = partial(pd.read_json, lines=True)
            elif filetype == 'hdf5':
                readfunc = partial(pd.read_hdf, lines=True)
            else:
                readfunc = getattr(pd, 'read_'+filetype) or vd.error('no pandas.read_'+filetype)
            # readfunc() handles binary and text open()
            df = readfunc(self.source, **options.getall('pandas_'+filetype+'_'))
            # some read methods (html, for example) return a list of dataframes
            if isinstance(df, list):
                for idx, inner_df in enumerate(df[1:], start=1):
                    vd.push(PandasSheet(f'{self.name}[{idx}]', source=inner_df))
                df = df[0]
                self.name += '[0]'
            if (filetype == 'pickle') and not isinstance(df, pd.DataFrame):
                vd.fail('pandas loader can only unpickle dataframes')
        else:
            try:
                df = pd.DataFrame(self.source)
            except ValueError as err:
                vd.fail('error building pandas DataFrame from source data: %s' % err)

        # Rows are addressed by position, so the index has to become a
        # RangeIndex -- but dropping it threw away whatever it held. Moving it
        # into columns keeps a DatetimeIndex, or any other meaningful index,
        # available instead of losing it silently.
        index_cols = []
        if type(df.index) is not pd.RangeIndex:
            index_cols = [str(n) if n is not None else 'index' for n in df.index.names]
            df = df.reset_index()

        # VisiData assumes string column names but pandas does not. Forcing string
        # columns at load-time avoids various errors later.
        if not all(isinstance(c, str) for c in df.columns):
            # renaming in place would rewrite the caller's own frame, so take a
            # shallow copy; frames that already have str names are left alone
            # and stay the very object the caller passed in
            df = df.copy(deep=False)
            df.columns = df.columns.astype(str)

        self.columns = []
        for col in (c for c in df.columns if not c.startswith("__vd_")):
            self.addColumn(Column(
                col,
                type=self.dtype_to_type(df[col].dtype),
                getter=self.getValue,
                setter=self.setValue,
                expr=col
            ))

        # the columns the index moved into, plus a leading 'index' a source may
        # have carried in already: present to unhide, but out of the way
        colnames = [c.name for c in self.columns]
        hide = set(index_cols)
        if colnames and colnames[0] == 'index':
            hide.add('index')
        for name in hide:
            if name in colnames:
                self.column(name).hide()

        self.rows = DataFrameAdapter(df)
        self._selectedMask = pd.Series(False, index=df.index)
        if df.index.nunique() != df.shape[0]:
            vd.warning("non-unique index; row selection may not work correctly")

    def orderBy(self, *cols, **kwargs):
        '''Sort as Sheet.orderBy does, and on undo also put back the selection and SettableColumn values.
        Sheet.orderBy already undoes the row order: sort() builds a new frame, so its copy of rows keeps the old one.'''
        self._checkSelectedIndex()
        oldmask, oldstores = copy(self._selectedMask), self._snapshotStores()
        def _undo():
            self._selectedMask = oldmask
            self._restoreStores(oldstores)
        vd.addUndo(_undo)
        return super().orderBy(*cols, **kwargs)

    @asyncthread
    def sort(self):
        '''Sort rows according to the current self._ordering.

        The index is numbered again from 0, because delete and insert take a
        row's label to be its position; the selection and SettableColumn
        values move with their rows.  A stable sort keeps tied rows in their
        current order, as Sheet.sort does.'''
        pd = vd.importExternal('pandas')
        np = vd.importExternal('numpy')
        by_cols = []
        ascending = []
        for col, reverse in self._ordering:  # first is the primary key, as pandas reads `by`
            by_cols.append(col.expr)
            ascending.append(not reverse)
        if not by_cols:
            return

        self._checkSelectedIndex()
        olddf = self.df
        df = olddf.sort_values(by=by_cols, ascending=ascending, kind='stable')
        positions = olddf.index.get_indexer(df.index)   # new position -> old position
        newpos = np.empty(len(df), dtype=int)
        newpos[positions] = np.arange(len(df))          # old position -> new position
        self._rekeyStores(lambda olds: newpos[olddf.index.get_indexer(olds)])

        df.index = pd.RangeIndex(len(df))
        mask = pd.Series(self._selectedMask.to_numpy()[positions], index=df.index)
        self.df = df
        self._selectedMask = mask

    def _checkSelectedIndex(self):
        pd = vd.importExternal('pandas')
        if not self._selectedMask.index.equals(self.df.index):
            # DataFrame was modified inplace, so the selection is no longer valid
            vd.status('pd.DataFrame.index updated, clearing {} selected rows'
                      .format(self._selectedMask.sum()))
            self._selectedMask = pd.Series(False, index=self.df.index)

    def rowid(self, row):
        # the index label; label 0 is a real row, so only a missing name maps to ''
        name = getattr(row, 'name', None)
        return '' if name is None else name

    def _settableCols(self):
        return [c for c in self.columns if isinstance(c, SettableColumn)]

    def _rekeyStores(self, newlabels):
        '''Move SettableColumn values to follow their rows across a renumbering.

        SettableColumn stores values under rowid(), which here is the index
        label, and every insert or delete renumbers the index. *newlabels*
        takes a list of old labels and returns their new labels, with -1 for
        a row that is gone, whose value is dropped.  It is given only the
        labels that hold a value: mapping every row would make each insert
        or delete cost a dict as long as the frame.'''
        for c in self._settableCols():
            olds = list(c._store)
            if olds:
                c._store = {int(new): c._store[old] for old, new in zip(olds, newlabels(olds)) if new >= 0}

    def _snapshotStores(self):
        return [(c, dict(c._store)) for c in self._settableCols()]

    def _restoreStores(self, snapshot):
        for c, store in snapshot:
            c._store = dict(store)

    # Base selection API. Refer to GH #266: using id() will not identify
    # pandas rows since iterating on rows / selecting rows will return
    # different copies. Instead, re-implement the selection API by
    # keeping a boolean pd.Series indicating the selected rows.
    def isSelected(self, row):
        if row is None:
            return False
        self._checkSelectedIndex()
        return self._selectedMask.loc[row.name]

    def selectRow(self, row):
        'Select given row'
        self._checkSelectedIndex()
        self._selectedMask.loc[row.name] = True

    def unselectRow(self, row):
        self._checkSelectedIndex()
        is_selected = self._selectedMask.loc[row.name]
        self._selectedMask.loc[row.name] = False
        return is_selected

    @property
    def nSelectedRows(self):
        self._checkSelectedIndex()
        return self._selectedMask.sum()

    @property
    def selectedRows(self):
        self._checkSelectedIndex()
        return DataFrameAdapter(self.df.loc[self._selectedMask])

    # Vectorized implementation of multi-row selections
    @asyncthread
    def select(self, rows, status=True, progress=True):
        self.addUndoSelection()
        for row in (Progress(rows, 'selecting') if progress else rows):
            self.selectRow(row)

    @asyncthread
    def unselect(self, rows, status=True, progress=True):
        self.addUndoSelection()
        for row in (Progress(rows, 'unselecting') if progress else rows):
            self.unselectRow(row)

    def clearSelected(self):
        pd = vd.importExternal('pandas')
        self._selectedMask = pd.Series(False, index=self.df.index)

    def selectByIndex(self, start=None, end=None):
        self._checkSelectedIndex()
        self._selectedMask.iloc[start:end] = True

    def unselectByIndex(self, start=None, end=None):
        self._checkSelectedIndex()
        self._selectedMask.iloc[start:end] = False

    def toggleByIndex(self, start=None, end=None):
        self._checkSelectedIndex()
        self.addUndoSelection()
        self._selectedMask.iloc[start:end] = ~self._selectedMask.iloc[start:end]

    def _selectByILoc(self, mask, selected=True):
        self._checkSelectedIndex()
        self._selectedMask.iloc[mask] = selected

    @asyncthread
    def selectByRegex(self, regex, columns, unselect=False):
        '''
        Find rows matching regex in the provided columns. By default, add
        matching rows to the selection. If unselect is True, remove from the
        active selection instead.
        '''
        pd = vd.importExternal('pandas')
        case_sensitive = 'I' not in vd.options.regex_flags
        masks = pd.DataFrame([
            self.df[col.expr].astype(str).str.contains(pat=regex, case=case_sensitive, regex=True)
            for col in columns
        ])
        if unselect:
            self._selectedMask = self._selectedMask & ~masks.any()
        else:
            self._selectedMask = self._selectedMask | masks.any()

    def addUndoSelection(self):
        vd.addUndo(undoAttrCopyFunc([self], '_selectedMask'))

    @property
    def nRows(self):
        if self.df is None:
            return 0
        return len(self.df)

    def newRows(self, n):
        '''
        Return n rows of empty data. Let pandas decide on the most
        appropriate missing value (NaN, NA, etc) based on the underlying
        DataFrame's dtypes.
        '''

        pd = vd.importExternal('pandas')

        dtypes = {c: self.blank_dtype(dt) for c, dt in self.df.dtypes.items()}

        return pd.DataFrame({
            col: [None] * n for col in self.df.columns
        }).astype(dtypes, errors='ignore')

    def blank_dtype(self, dt):
        '''Return a dtype like *dt* that can also hold a missing value.

        int and bool have none of their own: casting None to bool settles on a
        real False, and to int it raises, leaving the column object. Their
        nullable counterparts hold NA at the same width.'''
        np = vd.importExternal('numpy')

        if not isinstance(dt, np.dtype):
            return dt          # extension dtypes already have NA
        if dt.kind == 'b':
            return 'boolean'
        if dt.kind == 'i':
            return 'Int' + dt.name[3:]
        if dt.kind == 'u':
            return 'UInt' + dt.name[4:]
        return dt

    def addRows(self, rows, index=None, undo=True):
        '''Add *rows* after the row at *index*, or at the end if *index* is None, as Sheet.addRows does.

        This inserted them at *index*, in front of that row: `a` put the blank
        row above the cursor and `p` pasted above it, where on any other sheet
        they go below.'''
        return self._insertRows(rows, None if index is None else index + 1, undo=undo)

    def _insertRows(self, rows, index=None, undo=True):
        'Insert *rows* so that the first of them is at position *index*; at the end if *index* is None.'
        pd = vd.importExternal('pandas')
        if index is None:  # append; also makes the undo range below well-defined
            index = len(self.df)
        index = min(max(index, 0), len(self.df))
        newdf = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)

        if len(newdf) and newdf.columns.empty:
            # the `a` command and paste both build blanks with newRow(), which
            # PandasSheet does not override: it returns an empty row that knows
            # nothing of the columns, and concat would fill the gap with NaN
            # and take int columns down to float with it
            newdf = self.newRows(len(newdf))

        # otherwise line the incoming rows up with this sheet's types
        newdf = newdf.astype({c: self.blank_dtype(dt)
                              for c, dt in self.df.dtypes.items()
                              if c in newdf.columns}, errors='ignore')

        n = len(newdf)
        self._checkSelectedIndex()
        oldmask = self._selectedMask
        # new rows come in unselected; the rest keep their selection across
        # the renumbering, which _checkSelectedIndex would read as a new frame
        mask = pd.concat((oldmask.iloc[:index], pd.Series(False, index=range(n)), oldmask.iloc[index:]),
                         ignore_index=True)

        self.df = pd.concat((self.df.iloc[0:index], newdf, self.df.iloc[index:]))
        self.df.index = pd.RangeIndex(self.nRows)
        self._rekeyStores(lambda olds: [k if k < index else k + n for k in olds])
        self._selectedMask = mask
        if undo:
            self.setModified()
            vd.addUndo(self._deleteRows, range(index, index + len(rows)))

    def _deleteRows(self, which):
        pd = vd.importExternal('pandas')
        self._checkSelectedIndex()
        # the surviving rows keep their selection, as in deleteBy
        mask = self._selectedMask.drop(which).reset_index(drop=True)
        self.df.drop(which, inplace=True)
        # the surviving rows keep their old labels until the index is reset,
        # so a label's position among them is its new label
        self._rekeyStores(self.df.index.get_indexer)
        self.df.index = pd.RangeIndex(self.nRows)
        self._selectedMask = mask

    def newRow(self):
        '''Return a blank row for addRows: a dict of column name to value.

        paste fills one in with setValue before adding it, and a row that is
        not yet in the frame has no label to look up.  An empty dict is the
        blank row the `a` command adds.'''
        return {}

    def getSampleRows(self):
        'Return sample rows for expand-col, the cursor row first, as Sheet.getSampleRows does.'
        n = self.options.default_sample_size
        others = range(self.nRows - 1)       # every position but the cursor's
        if n != 0 and n < self.nRows:
            vd.aside(f'sampling {n} rows')
            others = random.sample(others, n)
        i = self.cursorRowIndex
        return [self.cursorRow] + [self.df.iloc[p if p < i else p + 1] for p in others]

    def dedupe_rows(self, suffix='_deduped'):
        '''Push a sheet of only the non-duplicate rows, as Sheet.dedupe_rows does.

        That one adds the kept rows one by one to a copy whose rows are a
        list, which a PandasSheet cannot hold; here they are taken from the
        frame by position instead.'''
        from visidata.features.dedupe import gen_identify_duplicates
        pd = vd.importExternal('pandas')
        src = self
        vs = copy(self)
        vs.name += suffix

        @asyncthread
        def _reload(self=vs):
            keep = [i for i, (row, is_dupe) in enumerate(Progress(gen_identify_duplicates(src), gerund='deduplicating', total=src.nRows))
                      if not is_dupe]
            df = src.df.iloc[keep].reset_index(drop=True)
            self.rows = DataFrameAdapter(df)
            self._selectedMask = pd.Series(False, index=df.index)

        vs.reload = _reload
        return vs

    def addRow(self, row, index=None):
        'Insert *row* at *index*, or at the end if *index* is None, as Sheet.addRow does.'
        # _insertRows registers the undo; this added a second one, which also
        # took index 0 for "the last row"
        self._insertRows([row], index)

    def delete_row(self, rowidx):
        vd.importExternal('pandas')
        oldrow = self.df.iloc[rowidx:rowidx+1]
        # registered first so it runs last on undo, after _insertRows has moved the
        # values back, and puts back what the deleted row held
        vd.addUndo(self._restoreStores, self._snapshotStores())
        self._checkSelectedIndex()
        vd.addUndo(setattr, self, '_selectedMask', copy(self._selectedMask))

        # Use to_dict() here to work around an edge case when applying undos.
        # As an action is undone, its entry gets removed from the cmdlog sheet.
        # If we use `oldrow` directly, we get errors comparing DataFrame objects
        # when there are multiple deletion commands for the same row index.
        # There may be a better way to handle that case.
        vd.addUndo(self._insertRows, oldrow.to_dict(), rowidx, undo=False)
        self._deleteRows(rowidx)
        vd.setClipboardRows([oldrow])
        self.setModified()

    def deleteBy(self, by):
        '''Delete rows for which func(row) is true.  Returns number of deleted rows.'''
        pd = vd.importExternal('pandas')
        nRows = self.nRows
        vd.addUndo(self._restoreStores, self._snapshotStores())   # runs after the df is back
        # the frame itself, not a copy: the delete below builds a new frame
        # and leaves this one as it is, so a copy would only double the memory
        vd.addUndo(setattr, self, 'df', self.df)

        keep = ~by
        # carry the selection over the renumbering below; left alone,
        # _checkSelectedIndex reads the new index as a different frame and
        # drops every selection, including rows the delete never touched
        mask = self._selectedMask[keep].reset_index(drop=True)

        self.df = self.df[keep]
        self._rekeyStores(self.df.index.get_indexer)
        self.df.index = pd.RangeIndex(self.nRows)
        self._selectedMask = mask
        ndeleted = nRows - self.nRows

        self.setModified()
        vd.status('deleted %s %s' % (ndeleted, self.rowtype))
        return ndeleted

    def deleteSelected(self):
        '''Delete all selected rows.'''
        self.deleteBy(self._selectedMask)

    def slide_row(self, rowidx, newidx):
        '''Move the row at *rowidx* to *newidx* (clamped to the sheet, as moveListItem does) and return its new index.
        The row takes its selection and SettableColumn values along.'''
        pd = vd.importExternal('pandas')
        np = vd.importExternal('numpy')
        last = self.nRows - 1
        rowidx = min(max(rowidx, 0), last)
        newidx = min(max(newidx, 0), last)
        if rowidx == newidx:
            return newidx

        self._checkSelectedIndex()
        # the frame is replaced below, not modified, so keeping it costs nothing
        olddf, oldmask, oldstores = self.df, self._selectedMask, self._snapshotStores()
        def _undo():
            self.df = olddf
            self._selectedMask = oldmask
            self._restoreStores(oldstores)
        vd.addUndo(_undo)

        order = list(range(self.nRows))
        order.insert(newidx, order.pop(rowidx))
        newpos = np.empty(len(order), dtype=int)
        newpos[order] = np.arange(len(order))   # old label -> new label
        self._rekeyStores(lambda olds: newpos[olds])

        df = self.df.iloc[order]
        df.index = pd.RangeIndex(len(df))
        mask = self._selectedMask.iloc[order].reset_index(drop=True)
        self.df = df
        self._selectedMask = mask
        self.setModified()
        return newidx


@VisiData.global_api
def view_pandas(vd, df):
    run(PandasSheet('', source=df))


def pandasSheetFactory(pyobj, *names, **kwargs):
    'Open pandas frames and series as a PandasSheet; see PyobjSheet.'
    pd = sys.modules.get('pandas')  # if pandas was never imported, pyobj cannot be one of its types
    if pd is None:
        return None
    if isinstance(pyobj, pd.Series):
        kwargs['source'] = pyobj.to_frame()
        return PandasSheet(*names, **kwargs)
    if isinstance(pyobj, pd.DataFrame):
        return PandasSheet(*names, **kwargs)

vd.pyobjSheetFactories.append(pandasSheetFactory)


# Override with vectorized implementations
PandasSheet.addCommand(None, 'stoggle-rows', 'toggleByIndex()', 'toggle selection of all rows')
PandasSheet.addCommand(None, 'select-rows', 'selectByIndex()', 'select all rows')
PandasSheet.addCommand(None, 'unselect-rows', 'unselectByIndex()', 'unselect all rows')

PandasSheet.addCommand(None, 'stoggle-before', 'toggleByIndex(end=cursorRowIndex)', 'toggle selection of rows from top to cursor')
PandasSheet.addCommand(None, 'select-before', 'selectByIndex(end=cursorRowIndex)', 'select all rows from top to cursor')
PandasSheet.addCommand(None, 'unselect-before', 'unselectByIndex(end=cursorRowIndex)', 'unselect all rows from top to cursor')
PandasSheet.addCommand(None, 'stoggle-after', 'toggleByIndex(start=cursorRowIndex)', 'toggle selection of rows from cursor to bottom')
PandasSheet.addCommand(None, 'select-after', 'selectByIndex(start=cursorRowIndex)', 'select all rows from cursor to bottom')
PandasSheet.addCommand(None, 'unselect-after', 'unselectByIndex(start=cursorRowIndex)', 'unselect all rows from cursor to bottom')
PandasSheet.addCommand(None, 'random-rows', 'nrows=int(input("random number to select: ", value=nRows)); vs=copy(sheet); vs.name=name+"_sample"; vs.rows=DataFrameAdapter(sheet.df.sample(nrows or nRows)); vd.push(vs)', 'open duplicate sheet with a random population subset of N rows')

# Handle the regex selection family of commands through a single method,
# since the core logic is shared
PandasSheet.addCommand('|', 'select-col-regex', 'selectByRegex(regex=inputRegex("select regex: ", defaultLast=True), columns=[cursorCol])', 'select rows matching regex in current column')
PandasSheet.addCommand('\\', 'unselect-col-regex', 'selectByRegex(regex=inputRegex("select regex: ", defaultLast=True), columns=[cursorCol], unselect=True)', 'unselect rows matching regex in current column')
PandasSheet.addCommand('g|', 'select-cols-regex', 'selectByRegex(regex=inputRegex("select regex: ", defaultLast=True), columns=visibleCols)', 'select rows matching regex in any visible column')
PandasSheet.addCommand('g\\', 'unselect-cols-regex', 'selectByRegex(regex=inputRegex("select regex: ", defaultLast=True), columns=visibleCols, unselect=True)', 'unselect rows matching regex in any visible column')

# Override with a pandas/dataframe-aware implementation
PandasSheet.addCommand('"', 'dup-selected', 'vs=PandasSheet(sheet.name, "selectedref", source=selectedRows.df); vd.push(vs)', 'open duplicate sheet with only selected rows')
PandasSheet.addCommand('g"', 'dup-rows', 'vs=PandasSheet(sheet.name, "copy", source=sheet.df); vd.push(vs)', 'open duplicate sheet with all rows')
PandasSheet.addCommand('z"', 'dup-selected-deep', 'vs=PandasSheet(sheet.name, "selecteddeepcopy", source=selectedRows.df.copy(deep=True)); vd.push(vs)', 'open duplicate sheet with deepcopy of selected rows')
PandasSheet.addCommand('gz"', 'dup-rows-deep', 'vs=PandasSheet(sheet.name, "deepcopy", source=sheet.df.copy(deep=True)); vd.push(vs)', 'open duplicate sheet with deepcopy of all rows')

vd.addGlobals({
    'PandasSheet': PandasSheet,
    'DataFrameAdapter': DataFrameAdapter,   # random-rows builds one in its execstr
})


def test_addRows_append(vd):
    '''addRows() without an index appends.

    pandas removed DataFrame.append in 2.0, and the old branch for index=None
    also left the undo range as range(None, ...).  Reached from
    clipboard.pasteFromClipboard(), which passes no index.'''
    from unittest.mock import patch
    try:
        import pandas as pd
    except ImportError:
        return  # pandas is an optional dependency

    vs = PandasSheet('t', source=pd.DataFrame({'a': [1, 2]}))
    vd.sync(vs.reload())

    vs.addRows([{'a': 3}])
    assert vs.nRows == 3
    assert list(vs.df['a']) == [1, 2, 3]

    with patch.object(vd, 'addUndo') as m:
        vs.addRows([{'a': 4}])
    assert m.call_args[0][1] == range(3, 4), 'undo must cover only the added rows'


def test_dtype_to_type(vd):
    '''Every pandas dtype maps to the closest VisiData type.

    getTypedValue() calls the type on the raw value, so a mapping is only
    correct if the type actually accepts what the column holds.'''
    try:
        import pandas as pd
    except ImportError:
        return  # pandas is an optional dependency

    from visidata import date, datedelta, boolean, anytype

    def typeof(series):
        return PandasSheet('t').dtype_to_type(series.dtype)

    # numpy says timedelta64 is an integer subtype, so this must be tested first
    assert typeof(pd.to_timedelta([1, 2], unit='D')) is datedelta
    assert typeof(pd.Series(pd.to_datetime(['2020-01-01']))) is date
    assert typeof(pd.Series(pd.to_datetime(['2020-01-01'], utc=True))) is date

    assert typeof(pd.Series([1, 2], dtype='int32')) is int
    assert typeof(pd.Series([1, None], dtype='Int64')) is int
    assert typeof(pd.Series([1.5], dtype='float32')) is float
    assert typeof(pd.Series([1.5, None], dtype='Float64')) is float

    assert typeof(pd.Series(['a'], dtype='string')) is str

    # pandas 3 gives a plain text column the str dtype; pandas 2 leaves it object
    plain_text = pd.Series(['a'])
    assert typeof(plain_text) is (str if isinstance(plain_text.dtype, pd.StringDtype) else anytype)

    # a category takes the type of whatever its categories are made of, which
    # differs between pandas versions for text
    for cat in (pd.Series(['x'], dtype='category'),
                pd.Series([1], dtype='int8').astype('category')):
        assert typeof(cat) is typeof(cat.dtype.categories)

    assert typeof(pd.Series([True, False])) is boolean
    assert typeof(pd.Series([True, None], dtype='boolean')) is boolean

    # no VisiData equivalent; anytype keeps the value rather than erroring on it
    assert typeof(pd.Series([{'a': 1}], dtype='object')) is anytype
    assert typeof(pd.Series([1 + 2j])) is anytype


def test_typed_values_survive(vd):
    'A mapped type must not turn its own column into error values.'
    try:
        import pandas as pd
    except ImportError:
        return

    from visidata import TypedWrapper

    df = pd.DataFrame({
        'dur': pd.to_timedelta([1, 2], unit='D'),
        'tz': pd.to_datetime(['2020-01-01', '2020-01-02'], utc=True),
        'txt': pd.Series(['a', 'b'], dtype='string'),
    })
    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())

    from visidata import date, datedelta
    assert {c.name: c.type for c in vs.visibleCols} == {
        'dur': datedelta, 'tz': date, 'txt': str,
    }, 'reload() runs in a thread, so a failure there leaves columns untyped'

    for c in vs.visibleCols:
        for r in vs.rows:
            v = c.getTypedValue(r)
            assert not isinstance(v, TypedWrapper), f'{c.name} typed to {v!r}'


def test_setValue_widens_column(vd):
    '''Editing a cell with a value the dtype cannot hold widens the column.

    Older pandas widened silently on assignment and raised ValueError only
    sometimes; pandas 3 raises TypeError and widens nothing, so the column has
    to be cast before the retry or the edit is simply lost.'''
    try:
        import pandas as pd
    except ImportError:
        return

    df = pd.DataFrame({'n': pd.Series([1, 2], dtype='int32')})
    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())

    col = vs.column('n')
    vd.sync(col.setValues([vs.rows[0]], 'not a number'))

    assert list(vs.df['n']) == ['not a number', 2]

    # a value the column can still hold must not widen it
    df2 = pd.DataFrame({'n': pd.Series([1, 2], dtype='int32')})
    vs2 = PandasSheet('t2', source=df2)
    vd.sync(vs2.reload())
    vd.sync(vs2.column('n').setValues([vs2.rows[0]], 99))
    assert list(vs2.df['n']) == [99, 2]
    assert str(vs2.df['n'].dtype) == 'int32'


def test_missing_values_are_null(vd):
    '''pandas NA and NaT must read as null, not as errors.

    Neither is None, so wrapply() passed them straight to the column type,
    where int(NA) and date(NaT) raise -- every missing value in a nullable,
    datetime or timedelta column became an error cell.'''
    try:
        import pandas as pd
    except ImportError:
        return

    from visidata import TypedExceptionWrapper, TypedWrapper

    df = pd.DataFrame({
        'i': pd.Series([1, None], dtype='Int64'),
        'f': pd.Series([1.5, None], dtype='Float64'),
        'd': pd.Series(pd.to_datetime(['2020-01-01', None])),
        't': pd.to_timedelta([1, None], unit='D'),
        's': pd.Series(['a', None], dtype='string'),
        'o': pd.Series(['a', float('nan')], dtype=object),   # read_csv text column on pandas 2
    })
    try:  # the default `str` dtype of pandas 3, which holds a gap as NaN
        df['s3'] = pd.Series(['a', None], dtype=pd.StringDtype(na_value=float('nan')))
    except TypeError:   # pandas without na_value
        pass
    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())

    for c in vs.visibleCols:
        missing = c.getTypedValue(vs.rows[1])
        assert not isinstance(missing, TypedExceptionWrapper), f'{c.name}: {missing!r}'
        assert isinstance(missing, TypedWrapper), f'{c.name} did not read as null'

        present = c.getTypedValue(vs.rows[0])
        assert not isinstance(present, TypedWrapper), f'{c.name} lost its value'


def test_reload_leaves_source_alone(vd):
    '''Opening a DataFrame must not rewrite it.

    Column names are forced to str at load time, and with a RangeIndex
    nothing had copied the frame first, so merely viewing a df renamed its
    integer columns in the caller's own object.'''
    try:
        import pandas as pd
    except ImportError:
        return

    df = pd.DataFrame({0: [1, 2], 1: [3, 4]})   # RangeIndex, integer column names
    before = list(df.columns)

    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())

    assert list(df.columns) == before, 'source DataFrame was renamed'
    assert [c.name for c in vs.visibleCols] == ['0', '1'], 'sheet still needs str names'


def test_newRows_are_blank(vd):
    '''A new row must be blank in every column.

    A plain bool column cannot hold a missing value, so astype turned the
    None into False and adding a blank row invented data. The nullable
    boolean dtype has NA and is left alone.'''
    try:
        import pandas as pd
    except ImportError:
        return

    df = pd.DataFrame({
        'b': pd.Series([True, False]),
        'bn': pd.Series([True, False], dtype='boolean'),
        'i': pd.Series([1, 2], dtype='int64'),
        'f': pd.Series([1.0, 2.0]),
    })
    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())

    blank = vs.newRows(1).iloc[0]
    for name in df.columns:
        v = blank[name]
        assert v is None or v is pd.NA or (isinstance(v, float) and v != v), \
            f'{name} invented {v!r} for a blank row'


def test_addRows_keeps_column_types(vd):
    '''Adding a blank row must not drop int and bool columns to object.

    Neither dtype has a missing value, so a blank row used to widen them all
    the way to object and lose the numeric and boolean semantics with it.
    The nullable counterparts hold NA at the same width.'''
    try:
        import pandas as pd
    except ImportError:
        return

    df = pd.DataFrame({
        'i': pd.Series([1, 2], dtype='int32'),
        'u': pd.Series([1, 2], dtype='uint8'),
        'b': pd.Series([True, False]),
        'f': pd.Series([1.0, 2.0]),
        's': pd.Series(['a', 'b'], dtype='string'),
    })
    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())
    vs.addRows(vs.newRows(1), index=None, undo=False)

    assert vs.df.dtypes.astype(str).to_dict() == {
        'i': 'Int32', 'u': 'UInt8', 'b': 'boolean', 'f': 'float64', 's': 'string',
    }
    assert list(vs.df['i'][:2]) == [1, 2], 'existing values must survive the widening'


def test_deleteBy_keeps_selection(vd):
    '''Deleting a row must not unselect the rows that survive it.

    deleteBy renumbers the index, and _checkSelectedIndex reads any change
    of index as the frame having been rebuilt underneath it and drops the
    whole selection.'''
    try:
        import pandas as pd
    except ImportError:
        return

    df = pd.DataFrame({'a': [1, 2, 3, 4]})
    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())

    vs.selectRow(vs.rows[2])
    vs.selectRow(vs.rows[3])
    assert vs.nSelectedRows == 2

    vs.deleteBy(vs.df['a'] == 1)     # delete a row that is not selected
    vs._checkSelectedIndex()

    assert vs.nSelectedRows == 2, 'deleting an unrelated row cleared the selection'
    assert [r.a for r in vs.selectedRows] == [3, 4]


def test_delete_and_insert_keep_selection(vd):
    '''delete_row and addRows must not unselect the rows that survive them.

    Both renumber the index as deleteBy does, and _checkSelectedIndex then
    dropped the whole selection.  Undoing the delete brings back the row's
    own selection too.'''
    try:
        import pandas as pd
    except ImportError:
        return

    vs = PandasSheet('t', source=pd.DataFrame({'v': list('pqrs')}))
    vd.sync(vs.reload())
    vs.selectRow(vs.rows[0])
    vs.selectRow(vs.rows[2])

    vs.delete_row(1)                 # q, not selected
    assert [r.v for r in vs.selectedRows] == ['p', 'r'], 'delete_row cleared the selection'

    vs.addRows([{'v': 'x'}], index=1, undo=False)   # after r
    assert list(vs.df.v) == list('prxs')
    assert [r.v for r in vs.selectedRows] == ['p', 'r'], 'addRows cleared the selection'

    from unittest.mock import patch
    vs._deleteRows(2)                # back to prs
    with patch.object(vd, 'addUndo') as m:
        vs.delete_row(1)             # r, selected
    assert [r.v for r in vs.selectedRows] == ['p']
    for call in reversed(m.call_args_list):               # how vd.undo() replays them
        func, *args = call[0]
        func(*args, **call[1])
    assert list(vs.df.v) == list('prs')
    assert [r.v for r in vs.selectedRows] == ['p', 'r'], 'undo did not bring back the selection'


def test_reload_keeps_the_index(vd):
    '''A meaningful index must not vanish on load.

    Rows are addressed by a RangeIndex, so a DatetimeIndex cannot stay as
    the index -- but dropping it threw the values away. Moving it into a
    column keeps them, hidden, where reload already expects such a column.'''
    try:
        import pandas as pd
    except ImportError:
        return

    idx = pd.date_range('2020-01-01', periods=3, name='when')
    df = pd.DataFrame({'a': [1, 2, 3]}, index=idx)

    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())

    assert 'when' in vs.df.columns, 'the index was thrown away'
    assert list(vs.df['when']) == list(idx)
    assert [c.name for c in vs.visibleCols] == ['a'], 'it belongs out of the way'
    assert df.index.equals(idx), 'and the caller keeps its own index'


def test_add_row_command_keeps_types(vd):
    '''The `a` command must widen like addRows(newRows(n)) does.

    add-row goes through newRow() singular, which PandasSheet does not
    override, so the blank arrived as a plain dict and dragged int columns
    down to float64 and bool ones to object.'''
    try:
        import pandas as pd
    except ImportError:
        return

    df = pd.DataFrame({
        'i': pd.Series([1, 2], dtype='int64'),
        'b': pd.Series([True, False]),
        'f': pd.Series([1.0, 2.0]),
    })
    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())

    vs.addRows([vs.newRow()], index=vs.cursorRowIndex)   # exactly what `a` runs
    vs.cursorDown(1)                                     # and then this

    assert vs.df.dtypes.astype(str).to_dict() == {
        'i': 'Int64', 'b': 'boolean', 'f': 'float64',
    }
    blank = vs.df.iloc[vs.cursorRowIndex]
    for name in df.columns:
        v = blank[name]
        assert v is None or v is pd.NA or (isinstance(v, float) and v != v), \
            f'{name} arrived as {v!r}'


def test_setValue_blank_keeps_the_column_numeric(vd):
    '''Blanking a cell must not turn an int column into floats.

    int64 cannot hold a gap, so pandas settles on float64 and NaN and the
    whole column stops being integers. Int64 holds NA at the same width.'''
    try:
        import pandas as pd
    except ImportError:
        return

    df = pd.DataFrame({
        'i': pd.Series([1, 2], dtype='int64'),
        'b': pd.Series([True, False]),
        'f': pd.Series([1.5, 2.5]),
    })
    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())

    for name in ('i', 'b', 'f'):
        vd.sync(vs.column(name).setValues([vs.rows[0]], None))

    assert vs.df.dtypes.astype(str).to_dict() == {
        'i': 'Int64', 'b': 'boolean', 'f': 'float64',
    }
    assert list(vs.df['i'][1:]) == [2], 'the other values must survive'
    assert vs.df['i'].iloc[0] is pd.NA


def _settable_sheet(vd, n=12, filled=range(5, 10)):
    'A PandasSheet of n rows (a = 0..n-1) with a SettableColumn holding 1.. on the rows in *filled*.'
    import pandas as pd
    from visidata import SettableColumn

    vs = PandasSheet('t', source=pd.DataFrame({'a': range(n)}))
    vd.sync(vs.reload())
    col = SettableColumn('new')
    vs.addColumn(col)
    for v, i in enumerate(filled, start=1):
        col.setValue(vs.rows[i], v)
    return vs, col


def _settable_by_a(vs, col):
    'Map the value of column a to the value of the settable column, for rows that have one.'
    return {vs.rows[i]['a']: col.getValue(vs.rows[i]) for i in range(vs.nRows)
            if col.getValue(vs.rows[i]) is not None}


def test_settable_column_follows_deleted_row(vd):
    '''SettableColumn keys its values by rowid, and a PandasSheet renumbers its
    index after a delete; the values stayed on the old labels and ended up one
    row too low.'''
    try:
        import pandas
    except ImportError:
        return

    vs, col = _settable_sheet(vd)
    vs.delete_row(0)
    assert _settable_by_a(vs, col) == {5: 1, 6: 2, 7: 3, 8: 4, 9: 5}

    vs.delete_row(vs.nRows - 1)         # below the filled rows: nothing moves
    assert _settable_by_a(vs, col) == {5: 1, 6: 2, 7: 3, 8: 4, 9: 5}

    vs.delete_row(6)                     # the row holding a=7 and its value 3 go together
    assert _settable_by_a(vs, col) == {5: 1, 6: 2, 8: 4, 9: 5}


def test_settable_column_follows_deleted_selection(vd):
    try:
        import pandas
    except ImportError:
        return

    vs, col = _settable_sheet(vd)
    vs.select([vs.rows[0], vs.rows[1], vs.rows[6]])
    vd.sync()
    vs.deleteSelected()
    assert _settable_by_a(vs, col) == {5: 1, 7: 3, 8: 4, 9: 5}   # a=6 held 2 and was deleted


def test_settable_column_follows_inserted_row(vd):
    try:
        import pandas
    except ImportError:
        return

    vs, col = _settable_sheet(vd)
    vs.addRows(vs.newRows(2), -1)                 # in front of everything
    assert [vs.rows[i]['a'] for i in (7, 11)] == [5, 9]
    assert [col.getValue(vs.rows[i]) for i in (7, 11)] == [1, 5]
    assert col.getValue(vs.rows[0]) is None and col.getValue(vs.rows[1]) is None

    vs, col = _settable_sheet(vd)
    vs.addRows(vs.newRows(1), 6)                  # in the middle of the filled rows
    assert [col.getValue(vs.rows[i]) for i in range(5, 11)] == [1, 2, None, 3, 4, 5]


def test_settable_column_survives_undo_of_delete(vd):
    '''Undo puts a deleted row back, with the value it held.'''
    from unittest.mock import patch
    try:
        import pandas
    except ImportError:
        return

    def delete_row(vs):
        vs.delete_row(6)

    def delete_selected(vs):
        vs.select([vs.rows[6]])
        vd.sync()
        vs.deleteSelected()

    for delete in (delete_row, delete_selected):
        vs, col = _settable_sheet(vd)
        before = _settable_by_a(vs, col)
        with patch.object(vd, 'addUndo') as m:
            delete(vs)
        assert 6 not in _settable_by_a(vs, col)
        for call in reversed(m.call_args_list):           # how vd.undo() replays them
            func, *args = call[0]
            func(*args, **call[1])
        assert _settable_by_a(vs, col) == before


def test_slide_row_carries_row_state(vd):
    '''Shift+J/K must move the row with its selection and SettableColumn values, and undo must put it back.

    slide_row assumed sheet.rows is a list, and on a PandasSheet it raised KeyError.'''
    try:
        import pandas as pd
    except ImportError:
        return
    from visidata import SettableColumn

    vs = PandasSheet('t', source=pd.DataFrame({'a': [1, 2, 3, 4]}))
    vd.sync(vs.reload())
    note = SettableColumn('note')
    vs.addColumn(note)
    note.setValue(vs.rows[0], 'first')
    vs.selectRow(vs.rows[0])

    assert vs.slide_row(0, 2) == 2
    assert list(vs.df['a']) == [2, 3, 1, 4]
    assert [r.a for r in vs.selectedRows] == [1]
    assert note.getValue(vs.rows[2]) == 'first'
    assert note.getValue(vs.rows[0]) is None

    from unittest.mock import patch
    with patch.object(vd, 'addUndo') as addUndo:
        vs.slide_row(2, 99)   # past the end goes to the bottom, as on a list
    assert list(vs.df['a']) == [2, 3, 4, 1]

    undo, = [c.args[0] for c in addUndo.call_args_list]
    undo()
    assert list(vs.df['a']) == [2, 3, 1, 4]
    assert [r.a for r in vs.selectedRows] == [1]
    assert note.getValue(vs.rows[2]) == 'first'


def test_edit_keeps_the_timezone(vd):
    '''Editing a tz-aware datetime cell must keep the column tz-aware.

    The edited value comes back from the date type naive.  pandas 2 quietly
    turned the column into object for it, pandas 3 raises and setValue then
    widened it to object: either way every cell lost its timezone.  A naive
    value is read as wall time in the column's own timezone.'''
    try:
        import pandas as pd
    except ImportError:
        return
    import datetime

    df = pd.DataFrame({'t': pd.to_datetime(['2024-01-01 10:00', None]).tz_localize('Asia/Jakarta')})
    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())
    col = vs.column('t')
    vd.sync(col.setValues([vs.rows[0]], col.type('2024-01-02 03:00')))
    assert str(vs.df['t'].dtype) == str(df['t'].dtype), vs.df['t'].dtype
    assert vs.df['t'].iloc[0] == pd.Timestamp('2024-01-02 03:00', tz='Asia/Jakarta')

    # an aware value in another zone is converted, not refused
    vs.setValue(col, vs.rows[1], datetime.datetime(2024, 1, 3, tzinfo=datetime.timezone.utc))
    assert str(vs.df['t'].dtype) == str(df['t'].dtype)
    assert vs.df['t'].iloc[1] == pd.Timestamp('2024-01-03 07:00', tz='Asia/Jakarta')


def test_random_rows_and_select_random(vd):
    '''random-rows names DataFrameAdapter in its execstr, which was not a
    global (NameError); select-random hands sheet.rows to random.sample,
    which wants a Sequence.'''
    try:
        import pandas as pd
    except ImportError:
        return
    import random

    assert vd.getGlobals().get('DataFrameAdapter') is DataFrameAdapter

    vs = PandasSheet('t', source=pd.DataFrame({'v': list('pqrs')}))
    vd.sync(vs.reload())
    picked = random.sample(vs.rows, 2)
    vs.select(picked, progress=False)
    assert sorted(r.v for r in vs.selectedRows) == sorted(r.v for r in picked)


def test_paste_rows(vd):
    '''y then p/P on a PandasSheet raised AttributeError: paste builds each
    row with newRow() and setValue() before adding it, and setValue looked
    the row up in the frame by row.name.'''
    try:
        import pandas as pd
    except ImportError:
        return

    vs = PandasSheet('t', source=pd.DataFrame({'n': [1, 2, 3], 'v': list('pqr')}))
    vd.sync(vs.reload())
    vs.copyRows([vs.rows[2]])
    vd.sync(vs.paste_after(0))
    assert list(vs.df.v) == list('prqr'), list(vs.df.v)
    assert list(vs.df.n) == [1, 3, 2, 3]
    # added rows widen int to its nullable counterpart, as `a` does; not to float or object
    assert vs.df.n.dtype.kind == 'i', vs.df.n.dtype


def test_dedupe_rows(vd):
    '''dedupe-rows copies the sheet and calls addRow on it per kept row;
    on a PandasSheet that ran addRows against a frame that was not there.'''
    try:
        import pandas as pd
    except ImportError:
        return

    vs = PandasSheet('t', source=pd.DataFrame({'a': [1, 2, 1, 3], 'v': list('pqpr')}))
    vd.sync(vs.reload())
    dd = vs.dedupe_rows()
    vd.sync(dd.ensureLoaded())
    assert list(dd.df.v) == list('pqr')
    assert list(dd.df.a) == [1, 2, 3]
    assert list(vs.df.v) == list('pqpr'), 'the source sheet was changed'


def test_expand_col(vd):
    '''expand-col sampled rows as rows[:i] + rows[i+1:], and DataFrameAdapter
    has no +.'''
    try:
        import pandas as pd
    except ImportError:
        return

    vs = PandasSheet('t', source=pd.DataFrame({'d': [{'x': 1}, {'x': 2, 'y': 3}, {'x': 4}]}))
    vd.sync(vs.reload())
    vs.cursorRowIndex = 1
    rows = vs.getSampleRows()
    assert sorted(r.d['x'] for r in rows) == [1, 2, 4]
    assert rows[0].d['x'] == 2, 'the cursor row comes first'
    vs.expandCols([vs.column('d')])
    assert {'d.x', 'd.y'} <= {c.name for c in vs.columns}


def test_rows_go_below_the_cursor(vd):
    '''`a` and `p` add below the cursor row and `P` above it, as on any other
    sheet; PandasSheet.addRows put them all above, one row too early.'''
    try:
        import pandas as pd
    except ImportError:
        return

    def sheet():
        vs = PandasSheet('t', source=pd.DataFrame({'v': list('pqr')}))
        vd.sync(vs.reload())
        vs.cursorRowIndex = 1                    # on q
        return vs

    vs = sheet()
    vs.addRows([vs.newRow()], index=vs.cursorRowIndex)          # a
    assert [None if v != v else v for v in vs.df.v] == ['p', 'q', None, 'r']

    vs = sheet()
    vs.copyRows([vs.rows[0]])
    vd.sync(vs.paste_after(vs.cursorRowIndex))                  # p
    assert list(vs.df.v) == list('pqpr')

    vs = sheet()
    vs.copyRows([vs.rows[0]])
    vd.sync(vs.paste_after(vs.cursorRowIndex-1))                # P
    assert list(vs.df.v) == list('ppqr')

    vs = sheet()
    vs.addRow({'v': 'x'}, index=0)                             # addRow inserts at, as Sheet.addRow does
    assert list(vs.df.v) == list('xpqr')

    from unittest.mock import patch
    vs = sheet()
    with patch.object(vd, 'addUndo') as m:
        vs.addRow({'v': 'x'}, index=0)
    deletes = [c for c in m.call_args_list if getattr(c[0][0], '__name__', '') == '_deleteRows']
    assert len(deletes) == 1, 'addRow registered its undo twice'
    for call in reversed(m.call_args_list):               # how vd.undo() replays them
        func, *args = call[0]
        func(*args, **call[1])
    assert list(vs.df.v) == list('pqr')
