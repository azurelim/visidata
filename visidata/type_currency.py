import re

from visidata import vd, Sheet, Column

vd.option('disp_currency_fmt', '%.02f', 'default fmtstr to format for currency values', replay=True, help=vd.help_float_fmt)
vd.theme_option('color_currency_neg', 'red', 'color for negative values in currency displayer', replay=True)


# A separator only groups thousands when every group after it is exactly three digits.
# That is what tells `1.234` (one thousand) apart from `1.234` (a decimal), and it is why
# `3.142` reads as 3142: the two cannot be told apart from the text alone.
GROUPED_COMMA = re.compile(r'\d{1,3}(?:,\d{3})+(?![\d,])')
GROUPED_DOT = re.compile(r'\d{1,3}(?:\.\d{3})+(?![\d.])')


def parse_grouped(s:str, groupsep:str=',') -> float:
    '''Return the number in *s*, which groups thousands with *groupsep* and uses the other
    of `.` and `,` for its decimals.  Surrounding text like a currency symbol is ignored,
    and parentheses around the whole number make it negative, as in accounting.'''
    s = s.strip()
    negative = s.startswith('(') and s.endswith(')')
    if negative:
        s = s[1:-1]

    decsep = '.' if groupsep == ',' else ','
    s = ''.join(ch for ch in s if ch.isdigit() or ch in '+-' + groupsep + decsep)
    s = s.replace(groupsep, '').replace(decsep, '.')

    return -float(s) if negative else float(s)


def parse_number(s:str) -> float:
    'Return the number in *s*, deciding from the text itself which separator groups its thousands.'
    return parse_grouped(s, '.' if GROUPED_DOT.search(s) else ',')


@vd.numericType('$')
def currency(*args):
    'dirty float (ignore currency symbols and other surrounding text)'
    if args and isinstance(args[0], str):
        return parse_number(args[0])
    return float(*args)


@Column.api
def displayer_currency(col, dw, width=None):
    text = dw.text

    if isinstance(dw.typedval, (int, float)):
        if dw.typedval < 0:
            text = f'({dw.text[1:]})'.rjust(width-1)
            yield ('currency_neg', '')
        else:
            text = text.rjust(width-2)

    yield ('', text)

Sheet.addCommand('$', 'type-currency', 'cursorCol.type=currency; cursorCol.displayer="currency"', 'set type of current column to currency')

vd.addMenuItems('''
    Column > Type as > dirty float > type-currency
''')
