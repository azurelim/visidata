from visidata import vd, Sheet, Column, Progress, PivotGroupRow, HistogramColumn, FreqTableSheet

from visidata.loaders._pandas import PandasSheet
from visidata.pivot import PivotSheet

class DataFrameRowSliceAdapter:
    """The rows of *df* at the integer positions *mask_iloc*, without copying them.

    Each frequency-table bin holds one of these.  Only the positions are
    kept, so all bins together hold one integer per source row; a boolean
    mask per bin would hold a full-length array for every bin.
    """
    def __init__(self, df, mask_iloc):
        self.df = df
        self.mask_iloc = mask_iloc  # integer positions of the rows in df

    def __len__(self):
        return len(self.mask_iloc)

    def __getitem__(self, k):
        if isinstance(k, slice):
            return DataFrameRowSliceAdapter(self.df, self.mask_iloc[k])
        return self.df.iloc[self.mask_iloc[k]]

    def __iter__(self):
        # With the internal selection API used by PandasSheet,
        # this should no longer be needed and can be replaced by
        # DataFrameAdapter(self.frame)
        return DataFrameRowSliceIter(self.df, self.mask_iloc)

    @property
    def frame(self):
        'Return a DataFrame of these rows.'
        return self.df.iloc[self.mask_iloc]

    def __getattr__(self, k):
        if 'df' not in self.__dict__:  # copy() looks up attributes before __init__ has run
            raise AttributeError(f"'{self.__class__.__name__}' has no attribute '{k}'")
        return getattr(self.frame, k)

class DataFrameRowSliceIter:
    def __init__(self, df, mask_iloc, index=0):
        self.df = df
        self.mask_iloc = mask_iloc
        self.index = index

    def __next__(self):
        # Accessing row of original dataframe, to ensure
        # that no copies are made and id() of selected rows
        # will match original dataframe's rows
        if self.index >= self.mask_iloc.shape[0]:
            raise StopIteration()
        row = self.df.iloc[self.mask_iloc[self.index]]
        self.index += 1
        return row

def makePandasFreqTable(sheet, *groupByCols):
    fqcolname = '%s_freq' % '-'.join(col.name for col in groupByCols)
    if not all(col.expr in sheet.df.columns for col in groupByCols):
        # a computed column has no data in the DataFrame for pandas to group
        # on; the row-by-row FreqTableSheet gets its values from the column
        return FreqTableSheet(sheet.name, fqcolname, groupByCols=groupByCols, source=sheet)
    return PandasFreqTableSheet(sheet.name, fqcolname, groupByCols=groupByCols, source=sheet)


class PandasFreqTableSheet(PivotSheet):
    'Generate frequency-table sheet on currently selected column.'
    rowtype = 'bins'  # rowdef FreqRow(keys, sourcerows)

    def selectRow(self, row):
        # Select all entries in the bin on the source sheet.
        # Use the internally defined _selectByLoc to avoid
        # looping which causes a significant performance hit.
        self.source._selectByILoc(row.sourcerows.mask_iloc, selected=True)
        # then select the bin itself on this sheet
        return super().selectRow(row)

    def unselectRow(self, row):
        self.source._selectByILoc(row.sourcerows.mask_iloc, selected=False)
        return super().unselectRow(row)

    def addUndoSelection(self):
        self.source.addUndoSelection()
        super().addUndoSelection()

    def loader(self):
        'Generate frequency table then reverse-sort by length.'
        # Note: visidata's base FrequencyTable bins numeric data in ranges
        # (e.g. as a histogram). We currently don't provide support for this
        # for PandasSheet, although we could implement it with a pd.Grouper
        # that operates similarly to pd.cut.
        if not self.groupByCols:
            vd.fail("no columns to group on")

        # A shallow copy shares the data, so nothing is duplicated, but it is a
        # frame of its own: sorting or deleting rows on the source sheet
        # rearranges the source's frame in place, and the positions held by
        # the bins must keep pointing at the rows they were counted from.
        df = self.source.df.copy(deep=False)
        nrows = len(df)

        # groupby() on a list of one would key the groups by 1-tuples in some
        # pandas versions and by scalars in others; a bare name is always a scalar
        keys = [c.expr for c in self.groupByCols]
        by = keys[0] if len(keys) == 1 else keys

        # .indices maps each group to the positions of its rows, in order of
        # first appearance.  dropna=False counts missing values as a group, as
        # FreqTableSheet does; observed=True leaves out categories no row has.
        groups = df.groupby(by, sort=False, dropna=False, observed=True).indices

        # most frequent first.  sorted() is stable, so groups of equal count
        # stay in order of first appearance, as on FreqTableSheet.
        bins = sorted(groups.items(), key=lambda kv: len(kv[1]), reverse=True)
        del groups

        # add default bonus columns
        countCol = Column('count', type=int,
                          getter=lambda col,row: len(row.sourcerows))
        bonuscols = [
                    countCol,
                    Column('percent', type=float,
                           getter=lambda col,row: len(row.sourcerows)*100/nrows),
                    ]

        histCol = None
        if self.options.disp_histogram:
            histCol = HistogramColumn('histogram', type=str, width=self.options.default_width*2, sourceCol=countCol)
            bonuscols.append(histCol)

        for c in bonuscols:
            self.addColumn(c)

        for element, iloc in Progress(bins):
            if len(keys) == 1:
                element = (element,)

            grouprow = PivotGroupRow(
                element,
                (0, 0),
                DataFrameRowSliceAdapter(df, iloc),
                {}
            )
            self.addRow(grouprow)
            if histCol:
                histCol.updateLargest(grouprow)

        vd.sync(self.addAggregateCols())

    def afterLoad(self):
        super().afterLoad()
        # histogram is only added when disp_histogram is set, so count the bonus columns that exist
        bonuscols = [c for c in [self.colsByName.get('percent'), self.colsByName.get('histogram')] if c]
        if self.nCols > len(self.groupByCols)+1+len(bonuscols):  # hide them if aggregations added
            for c in bonuscols:
                c.hide()

    def openRow(self, row):
        return self.source.expand_source_rows(row)

@Sheet.api
def expand_source_rows(sheet, row):
    """Support for expanding a row of frequency table to underlying rows"""
    if row.sourcerows is None:
        vd.fail("no source rows")
    # a DataFrame, not the bin itself: pandas would build a frame from the bin
    # row by row, and lose the column names and dtypes on the way
    return PandasSheet(sheet.name, vd.valueNames(row.discrete_keys, row.numeric_key), source=row.sourcerows.frame)

PandasSheet.addCommand('F', 'freq-col', 'vd.push(makePandasFreqTable(sheet, cursorCol))', 'open Frequency Table grouped on current column, with aggregations of other columns')
PandasSheet.addCommand('gF', 'freq-keys', 'vd.push(makePandasFreqTable(sheet, *keyCols))', 'open Frequency Table grouped by all key columns on source sheet, with aggregations of other columns')

PandasFreqTableSheet.options.numeric_binning = False

vd.addGlobals(makePandasFreqTable=makePandasFreqTable, PandasFreqTableSheet=PandasFreqTableSheet)


def _freqtbl(vd, df, *colnames):
    'Return a loaded PandasFreqTableSheet of *df* grouped on *colnames*, and its source sheet.'
    vs = PandasSheet('t', source=df)
    vd.sync(vs.reload())
    ft = makePandasFreqTable(vs, *[vs.column(c) for c in colnames])
    vd.sync(ft.ensureLoaded())
    vd.sync()
    return ft, vs


def test_counts(vd):
    '''Missing values are counted as a group, as on FreqTableSheet, so the
    counts add up to the number of rows; groups of equal count keep the order
    in which their values first appear.'''
    try:
        import pandas as pd
    except ImportError:
        return  # pandas is an optional dependency

    df = pd.DataFrame({'k': ['b', 'a', None, 'a', 'b', None, 'c'],
                       'j': [1, 1, 2, 1, 1, 2, 2]})
    ft, vs = _freqtbl(vd, df, 'k')
    got = [(r.discrete_keys[0], len(r.sourcerows)) for r in ft.rows]
    assert [n for k, n in got] == [2, 2, 2, 1], got
    assert [k for k, n in got][:2] == ['b', 'a'], got
    assert pd.isna(got[2][0]), got
    assert sum(n for k, n in got) == len(df)

    ft, vs = _freqtbl(vd, df, 'k', 'j')
    assert [r.discrete_keys for r in ft.rows][:2] == [('b', 1), ('a', 1)]


def test_bins_share_source(vd):
    '''Bins point into the source rows instead of copying the frame, and keep
    pointing at the rows they counted after the source sheet sorts or deletes
    rows in place.'''
    try:
        import pandas as pd
        import numpy as np
    except ImportError:
        return

    df = pd.DataFrame({'k': ['x', 'y', 'x', 'z', 'x'], 'v': [1.0, 2.0, 3.0, 4.0, 5.0]})
    ft, vs = _freqtbl(vd, df, 'k')
    top = ft.rows[0]
    assert top.discrete_keys == ('x',) and len(top.sourcerows) == 3
    assert np.shares_memory(top.sourcerows.df['v'].to_numpy(), vs.df['v'].to_numpy())

    vs._ordering = [(vs.column('v'), True)]
    vd.sync(vs.sort())
    vs._deleteRows(0)
    assert [r['v'] for r in top.sourcerows] == [1.0, 3.0, 5.0]


def test_openRow(vd):
    'Diving into a bin opens its rows with the source column names and dtypes.'
    try:
        import pandas as pd
    except ImportError:
        return

    df = pd.DataFrame({'k': ['x', 'y', 'x'], 'n': [1, 2, 3], 'v': [1.5, 2.5, 3.5]})
    ft, vs = _freqtbl(vd, df, 'k')
    dive = ft.openRow(ft.rows[0])
    vd.sync(dive.ensureLoaded())
    assert [c.name for c in dive.visibleCols] == ['k', 'n', 'v']
    assert [c.type for c in dive.visibleCols] == [str, int, float]
    assert list(dive.df['v']) == [1.5, 3.5]


def test_computed_column(vd):
    'Grouping on a column computed by VisiData, which pandas cannot see, counts row by row instead.'
    try:
        import pandas as pd
    except ImportError:
        return

    from visidata import ExprColumn
    vs = PandasSheet('t', source=pd.DataFrame({'v': [1, 2, 3]}))
    vd.sync(vs.reload())
    vs.addColumn(ExprColumn('big', 'v > 1'))
    ft = makePandasFreqTable(vs, vs.column('big'))
    vd.sync(ft.ensureLoaded())
    vd.sync()
    assert [(r.discrete_keys, len(r.sourcerows)) for r in ft.rows] == [([True], 2), ([False], 1)]
