import collections
from copy import copy
from statistics import mode, median, mean, stdev

from visidata import vd, Column, ColumnAttr, vlen, RowColorizer, asyncthread, Progress, wrapply
from visidata import BaseSheet, Sheet, TableSheet, ColumnsSheet, IndexSheet


vd.option('describe_aggrs', 'mean stdev p25 p75', 'numeric aggregators to calculate on Describe sheet', help=vd.help_aggregators)
vd.option('describe_topn', 5, 'number of most frequent values to show in the top_values column on Describe sheet')


@Column.api
def isError(col, row):
    'Return True if the computed or typed value for *row* in this column is an error.'
    try:
        v = col.getValue(row)
        if v is not None:
            col.type(v)
        return False
    except Exception:
        return True


@Sheet.api
def describeMeta(sheet, srccol):
    '''Return a dict of source-specific metadata about *srccol* to show on the Describe sheet.

    Recognised keys are `dtype` (the type as named by the source itself, which may be more
    specific than VisiData's own type) and `membytes` (bytes of memory used by the column).
    Sheets that cannot supply these return nothing and their cells are left blank.'''
    return {}


class DescribeColumn(Column):
    def __init__(self, name, **kwargs):
        kwargs.setdefault('width', 10)
        # a statistic that does not apply to a column has no value at all; '' would be typed
        # as a number and fail, marking the cell as an error instead of as empty
        super().__init__(name, getter=lambda col,srccol: col.sheet.describeData[srccol].get(col.expr), expr=name, **kwargs)


# rowdef: Column from source sheet
class DescribeSheet(ColumnsSheet):
#    rowtype = 'columns'
    guide = '''
        # Describe Sheet
        This `Describe Sheet` shows a few basic metrics over data in {sheet.displaySource}, with each column represented by a row.

        For example, row {sheet.cursorRowIndex} describes the _{sheet.cursorRow.name}_ column, showing its minimum value, maximum value, mean, median, and other measures.
    '''
    precious = True
    columns = [
            ColumnAttr('sheet', 'sheet', width=0),
            ColumnAttr('column', 'name'),
            ColumnAttr('type', 'typestr', width=0),
            DescribeColumn('dtype',    type=str, width=8),
            DescribeColumn('membytes', type=int, width=9),
            DescribeColumn('count',    type=int, width=7),
            DescribeColumn('errors', type=vlen),
            DescribeColumn('nulls',  type=vlen),
            DescribeColumn('null_percent', type=float, width=8),
            DescribeColumn('distinct',type=vlen),
            DescribeColumn('distinct_percent', type=float, width=8),
            DescribeColumn('flags',  type=str, width=10),
            DescribeColumn('mode',   type=str),
            DescribeColumn('top_values', type=str, width=24),
            DescribeColumn('min',    type=str),
            DescribeColumn('max',    type=str),
            DescribeColumn('sum'),
            DescribeColumn('median', type=str),
    ]
    colorizers = [
        RowColorizer(7, 'color_key_col', lambda s,c,r,v: r and r in r.sheet.keyCols),
    ]
    nKeys = 2
    aggrs = []  # Aggregator objects named by vd.options.describe_aggrs, resolved at load

    def loader(self):
        super().loader()
        self.rows = [c for c in self.rows if not c.hidden]
        self.describeData = { col: {} for col in self.rows }
        self.resetCols()

        self.aggrs = self.describeAggrs()
        for aggr in self.aggrs:
            if not self.colsByName.get(aggr.name):  # do not shadow one of the columns above
                # an aggregator that declares no type of its own takes the type of whatever
                # column it summarises, and here that differs from row to row, so show it as text
                self.addColumn(DescribeColumn(aggr.name, type=aggr.type or str))

        for srccol in Progress(self.rows, 'categorizing'):
            if not srccol.hidden:
                self.reloadColumn(srccol)

    def describeAggrs(self):
        'Return the aggregators named by vd.options.describe_aggrs, flattened and deduped.'
        aggrs = {}
        for aggrname in vd.options.describe_aggrs.split():
            aggr = vd.aggregators.get(aggrname)
            if aggr is None:
                vd.warning(f'no aggregator `{aggrname}`')
                continue

            for a in (aggr if isinstance(aggr, list) else [aggr]):  # q3/q4/q5/q10 are lists
                if not a.funcValues:
                    vd.warning(f'aggregator `{a.name}` cannot be used on describe sheet')
                elif a.name not in aggrs:
                    aggrs[a.name] = a

        return list(aggrs.values())

    def reloadColumn(self, srccol):
            d = self.describeData[srccol]
            isNull = srccol.sheet.isNullFunc()

            vals = list()
            d['errors'] = list()
            d['nulls'] = list()
            d['distinct'] = collections.Counter()

            for sr in Progress(srccol.sheet.rows, 'calculating'):
                try:
                    v = srccol.getValue(sr)
                    if isNull(v):
                        d['nulls'].append(sr)
                    else:
                        v = srccol.type(v)
                        vals.append(v)
                        d['distinct'][v] += 1  # nulls are not values, so they are not distinct values
                except Exception:
                    d['errors'].append(sr)

            nrows = srccol.sheet.nRows
            d['count'] = len(vals)
            if nrows:
                d['null_percent'] = len(d['nulls'])*100/nrows
                d['distinct_percent'] = len(d['distinct'])*100/nrows
            d['flags'] = describe_flags(len(vals), len(d['distinct']))
            d['top_values'] = describe_top_values(d['distinct'], len(vals))
            d.update(srccol.sheet.describeMeta(srccol) or {})

            self.calcStatistic(d, 'mode', mode, vals)
            if vd.isNumeric(srccol):
                for func in [min, max, sum, median]:  # use type
                    self.calcStatistic(d, func.__name__, func, vals)
                for aggr in self.aggrs:
                    v = self.calcStatistic(d, aggr.name, aggr.funcValues, vals)
                    if not aggr.type:  # as makeAggrColumn does, give the result the source column type
                        d[aggr.name] = wrapply(srccol.type, v)

    def calcStatistic(self, d, key, func, *args, **kwargs):
        d[key] = wrapply(func, *args, **kwargs)
        return d[key]

    def openCell(self, col, row):
        'open copy of source sheet with rows described in current cell'
        val = col.getValue(row)
        if isinstance(val, list):
            vs=copy(row.sheet)
            vs.rows=val
            vs.name+="_%s_%s"%(row.name,col.name)
            return vs
        vd.warning(val)


def describe_flags(count, ndistinct):
    'Return a note about the shape of a column with *ndistinct* distinct values among *count* values.'
    if not count:
        return ''
    if ndistinct <= 1:
        return 'constant'
    if ndistinct == count:
        return 'all-unique'
    return ''


def describe_top_values(counter, count):
    'Return the most common values in *counter* with the share of *count* that each takes.'
    ndistinct = len(counter)
    if not count or ndistinct <= 1 or ndistinct == count:
        return ''  # a constant column is already described by mode, and every share is equal when all-unique

    return ', '.join(f'{v}: {n*100/count:.1f}%' for v, n in counter.most_common(vd.options.describe_topn))


TableSheet.addCommand('I', 'describe-sheet', 'vd.push(DescribeSheet(sheet.name+"_describe", source=[sheet]))', 'open Describe Sheet with descriptive statistics for all visible columns')
BaseSheet.addCommand('gI', 'describe-all', 'vd.push(DescribeSheet("describe_all", source=vd.stackedSheets))', 'open Describe Sheet with description statistics for all visible columns from all sheets')
IndexSheet.addCommand('gI', 'describe-selected', 'vd.push(DescribeSheet("describe_all", source=selectedRows))', 'open Describe Sheet with all visible columns from selected sheets')

DescribeSheet.addCommand('zs', 'select-cell', 'cursorRow.sheet.select(cursorValue)', 'select rows on source sheet which are being described in current cell')
DescribeSheet.addCommand('zu', 'unselect-cell', 'cursorRow.sheet.unselect(cursorValue)', 'unselect rows on source sheet which are being described in current cell')

vd.addMenuItems('Data > Statistics > describe-sheet')

vd.addGlobals(DescribeSheet=DescribeSheet)
