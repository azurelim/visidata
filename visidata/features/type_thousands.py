'''Number types for data that groups thousands, like `1,234,567.89` or `1.234.567,89`.'''

import functools

from visidata import vd, Sheet, ColumnsSheet
from visidata.type_currency import GROUPED_COMMA, GROUPED_DOT, parse_grouped


vd.option('disp_thousands_fmt', '{:,.2f}', 'default fmtstr to format values with a thousands separator', replay=True, help=vd.help_float_fmt)


@functools.lru_cache(maxsize=None)  # register each separator with vd.addType only once
def thousands(groupsep:str=','):
    'Return a numeric type that reads *groupsep* as the separator between thousands.'
    def _thousands(*args):
        if args and isinstance(args[0], str):
            return parse_grouped(args[0], groupsep)
        return float(*args)

    _thousands.__name__ = 'thousands(%s)' % groupsep

    # read the option at format time rather than now, so that changing it takes effect
    vd.addType(_thousands, ',', name=_thousands.__name__,
               formatter=lambda fmtstr, val: vd.numericFormatter(fmtstr or vd.options.disp_thousands_fmt, val))
    vd.numericTypes.append(_thousands)
    return _thousands


@Sheet.api
def detect_thousands_sep(sheet, col, nsample=100):
    '''Return the separator grouping thousands in the first *nsample* values of *col*.

    Deciding once for the whole column keeps one column from reading two ways.  Values
    that group with both separators cannot be told apart, so ask rather than guess.'''
    ncomma = ndot = 0
    for r in sheet.rows[:nsample]:
        v = col.getValue(r)
        if not isinstance(v, str):
            continue
        if GROUPED_COMMA.search(v):
            ncomma += 1
        if GROUPED_DOT.search(v):
            ndot += 1

    if ncomma and ndot:
        # input() belongs in the execstr, except when asking depends on a condition too
        # involved to put there, which is the case here
        return vd.input(f'{col.name} groups thousands with: ', value=',')

    return '.' if ndot else ','


Sheet.addCommand('z$', 'type-thousands', 'cursorCol.type = thousands(detect_thousands_sep(cursorCol))', 'set type of current column to number with a thousands separator, taken from the column')
ColumnsSheet.addCommand('gz$', 'type-thousands-selected', 'for c in onlySelectedRows: c.type = thousands(source[0].detect_thousands_sep(c))', 'set type of selected source columns to number with a thousands separator')

vd.addMenuItems('''
    Column > Type as > thousands separator > type-thousands
''')

vd.addGlobals(thousands=thousands)
