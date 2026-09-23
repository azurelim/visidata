import datetime
import sys
from decimal import Decimal

from visidata import VisiData, vd, Sheet, ItemColumn, date, datedelta, boolean, anytype, run


# rowdef: dict of source column name -> value, as polars iter_rows(named=True) yields
class PolarsSheet(Sheet):
    '''Sheet sourced from a polars DataFrame, Series or LazyFrame.

    Edits stay on the sheet, since polars frames are immutable; `df` builds a
    new DataFrame from the current rows, in the source schema, so a caller can
    take the edited result back.'''
    rowtype = 'rows'
    _schema = None

    def dtype_to_type(self, dtype):
        'Return the VisiData type closest to polars *dtype*.'
        pl = vd.importExternal('polars')

        if dtype.is_integer():
            return int
        if dtype.is_float() or dtype.is_decimal():
            return float
        if dtype == pl.Boolean:
            return boolean
        if dtype == pl.Duration:
            return datedelta
        if dtype in (pl.Date, pl.Datetime):
            return date
        if dtype in (pl.String, pl.Categorical, pl.Enum):
            return str

        # Time, Binary, List, Struct, Object: anytype passes the value through untouched
        return anytype

    def iterload(self):
        pl = vd.importExternal('polars')

        df = self.source
        if isinstance(df, pl.LazyFrame):
            df = df.collect()
            vd.status(f'collected LazyFrame: {df.height} rows')
        elif isinstance(df, pl.Series):
            df = df.to_frame(df.name or 'value')
        elif not isinstance(df, pl.DataFrame):
            try:
                df = pl.DataFrame(self.source)
            except Exception as e:
                vd.fail(f'error building polars DataFrame from source data: {e}')

        self._schema = df.schema
        for name, dtype in self._schema.items():
            # expr is the source column name, as on PandasSheet, so a renamed
            # column can still be traced back to its source
            self.addColumn(ItemColumn(name, name, type=self.dtype_to_type(dtype)))

        yield from df.iter_rows(named=True)

    def newRow(self):
        return {name: None for name in (self._schema or {})}

    def _writeValue(self, dtype, v):
        '''Return *v* converted for a column of polars *dtype*.

        A cell that was edited holds the string that was typed in, so that
        string is parsed with the column's type.  A string that does not
        parse is returned as is, and _series() widens the column for it.'''
        if not isinstance(v, str):
            return v

        t = self.dtype_to_type(dtype)
        if t in (str, anytype):
            return v
        try:
            if dtype.is_decimal():  # float() would lose the exact digits
                return Decimal(v)
            v = t(v)
        except Exception:
            return v

        if isinstance(v, datetime.datetime):  # a VisiData date is a datetime subclass
            pl = vd.importExternal('polars')
            if dtype == pl.Date:
                return v.date()
            return datetime.datetime.combine(v.date(), v.timetz())
        return v

    def _series(self, name, dtype):
        '''Return the Series for source column *name*, in *dtype* when every
        value fits it; otherwise in the narrowest dtype that holds them all,
        with a warning.  Never turn a value that does not fit into a null.'''
        pl = vd.importExternal('polars')

        vals = [self._writeValue(dtype, row.get(name)) for row in self.rows]
        try:
            return pl.Series(name, vals, dtype=dtype, strict=True)
        except Exception:
            pass

        try:
            s = pl.Series(name, vals, strict=True)
        except Exception:
            s = pl.Series(name, [None if v is None else str(v) for v in vals], dtype=pl.String)
        vd.warning(f'column `{name}` changed from {dtype} to {s.dtype} to hold edited values')
        return s

    @property
    def df(self):
        'Return a new polars DataFrame of the current rows in the source columns.'
        if self._schema is None:
            return None
        pl = vd.importExternal('polars')
        return pl.DataFrame([self._series(name, dtype) for name, dtype in self._schema.items()])

    def describeMeta(self, srccol):
        'Supply the polars dtype and memory use of *srccol* to the Describe sheet.'
        dtype = (self._schema or {}).get(srccol.expr)
        if dtype is None:
            return {}
        return dict(dtype=str(dtype), membytes=int(self._series(srccol.expr, dtype).estimated_size()))


def polarsSheetFactory(pyobj, *names, **kwargs):
    'Open polars frames and series as a PolarsSheet; see PyobjSheet.'
    pl = sys.modules.get('polars')  # if polars was never imported, pyobj cannot be one of its types
    if pl and isinstance(pyobj, (pl.DataFrame, pl.Series, pl.LazyFrame)):
        return PolarsSheet(*names, **kwargs)

vd.pyobjSheetFactories.append(polarsSheetFactory)


@VisiData.global_api
def view_polars(vd, df):
    run(PolarsSheet('', source=df))


vd.addGlobals(PolarsSheet=PolarsSheet)


def _polars():
    'Return the polars module, or None when it is not installed.'
    try:
        import polars
        return polars
    except ImportError:
        return None


def _sheet(vd, df):
    from visidata import PyobjSheet
    vs = PyobjSheet('t', source=df)
    vd.sync(vs.reload())
    return vs


def test_pyobj_dispatch(vd):
    '''A polars DataFrame, Series or LazyFrame opens as a PolarsSheet, not as
    a list of attributes; a pandas DataFrame or Series opens as a PandasSheet.'''
    from visidata import PyobjSheet
    pl = _polars()
    if pl is None:
        return  # polars is an optional dependency

    df = pl.DataFrame({'a': [1, 2], 'b': ['x', 'y']})
    for obj in (df, df['a'], df.lazy()):
        vs = PyobjSheet('t', source=obj)
        assert type(vs).__name__ == 'PolarsSheet', type(obj)
        vd.sync(vs.reload())
        assert vs.nRows == 2

    try:
        import pandas as pd
    except ImportError:
        return
    pdf = pd.DataFrame({'a': [1, 2]})
    for obj in (pdf, pdf['a']):
        assert type(PyobjSheet('t', source=obj)).__name__ == 'PandasSheet', type(obj)


def test_dtype_to_type(vd):
    'Each polars dtype family maps to the closest VisiData type.'
    import datetime
    from decimal import Decimal
    from visidata import date, datedelta, boolean, anytype
    pl = _polars()
    if pl is None:
        return

    df = pl.DataFrame({
        'i': pl.Series([1, None], dtype=pl.Int64),
        'u': pl.Series([1, 2], dtype=pl.UInt8),
        'f': [1.5, None],
        'dec': pl.Series([Decimal('1.10'), None], dtype=pl.Decimal(10, 2)),
        'b': [True, None],
        's': ['x', None],
        'cat': pl.Series(['x', 'y'], dtype=pl.Categorical),
        'd': [datetime.date(2026, 1, 2), None],
        'dt': [datetime.datetime(2026, 1, 2, 3, 4), None],
        'dur': [datetime.timedelta(seconds=5), None],
        'lst': [[1], [2, 3]],
    })
    vs = _sheet(vd, df)
    types = {c.name: c.type for c in vs.columns}
    assert types == dict(i=int, u=int, f=float, dec=float, b=boolean, s=str, cat=str,
                         d=date, dt=date, dur=datedelta, lst=anytype), types

    # nulls stay null rather than becoming 0, False or ''
    row = vs.rows[1]
    for name in ('i', 'f', 'dec', 'b', 's', 'd', 'dt', 'dur'):
        assert vs.column(name).getValue(row) is None, name


def test_roundtrip_unchanged(vd):
    'With no edits, sheet.df equals the source, dtypes included.'
    import datetime
    from decimal import Decimal
    pl = _polars()
    if pl is None:
        return

    df = pl.DataFrame({
        'i': pl.Series([1, None], dtype=pl.Int32),
        'dec': pl.Series([Decimal('1.10'), None], dtype=pl.Decimal(10, 2)),
        'b': [True, None],
        'd': [datetime.date(2026, 1, 2), None],
        'lst': [[1], [2, 3]],
    })
    vs = _sheet(vd, df)
    assert vs.df.schema == df.schema
    assert vs.df.equals(df)


def test_edits_come_back_typed(vd):
    '''An edited cell holds the string that was typed in; write-back converts
    it to the column's type, so an Int64 column stays Int64.'''
    import datetime
    pl = _polars()
    if pl is None:
        return

    df = pl.DataFrame({'i': [1, 2], 'b': [True, False], 'd': [datetime.date(2026, 1, 2)] * 2})
    vs = _sheet(vd, df)
    vs.column('i').setValue(vs.rows[0], '10')
    vs.column('b').setValue(vs.rows[0], 'false')
    vs.column('d').setValue(vs.rows[0], '2026-03-04')

    out = vs.df
    assert out.schema == df.schema
    assert out['i'].to_list() == [10, 2]
    assert out['b'].to_list() == [False, False]
    assert out['d'].to_list() == [datetime.date(2026, 3, 4), datetime.date(2026, 1, 2)]


def test_bad_edit_widens(vd):
    '''Text typed into an Int64 column widens that column rather than turning
    the value into a null.'''
    pl = _polars()
    if pl is None:
        return

    df = pl.DataFrame({'i': [1, 2], 'j': [3, 4]})
    vs = _sheet(vd, df)
    vs.column('i').setValue(vs.rows[0], 'abc')

    out = vs.df
    assert out['i'].to_list() == ['abc', '2']
    assert out['i'].dtype == pl.String
    assert out['j'].dtype == df['j'].dtype, 'only the offending column widens'


def test_add_delete_rows(vd):
    'Added rows are blank (null) and deleted rows are gone from sheet.df.'
    pl = _polars()
    if pl is None:
        return

    df = pl.DataFrame({'i': [1, 2, 3], 's': ['x', 'y', 'z']})
    vs = _sheet(vd, df)
    vs.addRow(vs.newRow())
    vs.deleteBy(lambda r: r['i'] == 2)

    out = vs.df
    assert out.schema == df.schema
    assert out['i'].to_list() == [1, 3, None]
    assert out['s'].to_list() == ['x', 'z', None]


def test_source_left_alone(vd):
    "Editing the sheet never mutates the caller's frame."
    pl = _polars()
    if pl is None:
        return

    df = pl.DataFrame({'i': [1, 2]})
    vs = _sheet(vd, df)
    vs.column('i').setValue(vs.rows[0], '99')
    vs.addRow(vs.newRow())
    assert df['i'].to_list() == [1, 2]
    assert vs.df['i'].to_list() == [99, 2, None]


def test_describeMeta(vd):
    'The Describe sheet gets the polars dtype and the column size.'
    pl = _polars()
    if pl is None:
        return

    vs = _sheet(vd, pl.DataFrame({'i': pl.Series([1, 2], dtype=pl.Int16)}))
    meta = vs.describeMeta(vs.column('i'))
    assert meta['dtype'] == 'Int16'
    assert meta['membytes'] > 0
