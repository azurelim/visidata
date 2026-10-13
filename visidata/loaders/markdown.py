from visidata import VisiData, vd, options, Progress

def markdown_link(s, href):
    if not href:
        return s

    return f'[{s}]({href})'

def markdown_escape(s, style='orgmode'):
    if style == 'jira':
        return s

    ret = ''
    for ch in s:
        if ch in '\\`*_{}[]()>#+-.!':
            ret += '\\'+ch
        else:
            ret += ch
    return ret

def markdown_colhdr(col):
    width = col.width or options.default_width  # None until the column is first drawn
    if vd.isNumeric(col):
        return ('-' * (width-1)) + ':'
    else:
        return '-' * width

def write_md(p, *vsheets, md_style='orgmode'):
    'pipe tables compatible with org-mode'

    if md_style == 'jira':
        delim = '||'
    else:
        delim = '|'

    with p.open(mode='w', encoding=vsheets[0].options.save_encoding) as fp:
        for vs in vsheets:
            if len(vsheets) > 1:
                fp.write('# %s\n\n' % vs.name)

            hdrs = []
            for col in vs.visibleCols:
                if col.name.endswith('_href'):
                    continue
                hdrs.append('%-*s' % (col.width or options.default_width, markdown_escape(col.name, md_style)))

            fp.write(delim + delim.join(hdrs) + delim + '\n')

            if md_style == 'orgmode':
                fp.write('|' + '|'.join(markdown_colhdr(col) for col in vs.visibleCols if not col.name.endswith('_href')) + '|\n')

            with Progress(gerund='saving'):
                for dispvals in vs.iterdispvals(format=True):
                    vals = []
                    for col, val in dispvals.items():
                        if col.name.endswith('_href'):
                            continue
                        val = markdown_escape(val, md_style)
                        linkcol = vs.colsByName.get(col.name + '_href')
                        if linkcol:
                            val = markdown_link(val, dispvals.get(linkcol))
                        vals.append('%-*s' % (col.width or options.default_width, val))
                    fp.write('|' + '|'.join(vals) + '|\n')

            fp.write('\n')


@VisiData.api
def save_md(vd, p, *sheets):
    write_md(p, *sheets, md_style='orgmode')


@VisiData.api
def save_jira(vd, p, *sheets):
    write_md(p, *sheets, md_style='jira')


def test_save_md_undrawn_columns(vd):
    '''A sheet saved before it was ever drawn has col.width None.

    markdown_colhdr() subtracted from it, and the TypeError was swallowed by
    the async save, so a DataFrame copied with gY as md came out as a header
    line and nothing else.'''
    import io
    from visidata import Path, TableSheet, ItemColumn

    vs = TableSheet('t', rows=[{'a': 1, 'b': 'x'}, {'a': 2, 'b': 'y'}],
                    columns=[ItemColumn('a', type=int), ItemColumn('b')])
    assert vs.columns[0].width is None, 'premise: column never had its width set'

    buf = io.StringIO()
    vd.sync(vd.saveSheets(Path('t.md', fptext=buf), vs, confirm_overwrite=False))
    lines = buf.getvalue().strip().splitlines()
    assert len(lines) == 4, buf.getvalue()
    assert lines[2].replace(' ', '').startswith('|1|x'), lines[2]
