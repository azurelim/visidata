import collections

#1179  Line Separated Values for e.g. awk

from visidata import vd, VisiData, Sheet, ItemColumn


@VisiData.api
def open_lsv(vd, p):
    return LsvSheet(p.base_stem, source=p)


@VisiData.api
def save_lsv(vd, p, *vsheets):
    vs = vsheets[0]
    with p.open(mode='w', encoding=vs.options.save_encoding) as fp:
        for row in vs.iterrows('saving'):
            for col in vs.visibleCols:
                fp.write('%s: %s\n' % (col.name, col.getFullDisplayValue(row)))
            fp.write('\n')


class LsvSheet(Sheet):
    def addRow(self, row, **kwargs):
        super().addRow(row, **kwargs)
        for k in row:
            if k not in self._knownCols:
                self.addColumn(ItemColumn(k))
                self._knownCols.add(k)


    def iterload(self):
        self.columns = []
        self.rows = []
        self._knownCols = set()
        row = collections.defaultdict(str)
        k = ''

        with self.open_text_source() as fp:
            for line in fp:
                line = line.strip()
                if not line:
                    # a blank line ends the record and is not itself data; without
                    # the continue it fell through and seeded the next record with
                    # the previous key, yielding a phantom row at end of file
                    if row:
                        yield row
                        row = collections.defaultdict(str)
                    continue

                if ':' in line:
                    k, line = line.split(':', maxsplit=1)
                # else append to previous k

                row[k.strip()] += line.strip()

        if row:
            yield row

vd.addGlobals(LsvSheet=LsvSheet)


def test_lsv_record_separation(vd):
    '''A blank line ends a record and is not data itself.

    Without that, the fall-through seeded each new record with the previous
    key, so a file ending in a blank line loaded one phantom row -- and every
    save then appended another.'''
    import os
    import tempfile
    from visidata import Path

    def load(text):
        fd, fn = tempfile.mkstemp(suffix='.lsv')
        os.close(fd)
        try:
            with open(fn, 'w') as fp:
                fp.write(text)
            return [dict(r) for r in LsvSheet('t', source=Path(fn)).iterload()]
        finally:
            os.unlink(fn)

    two = [{'a': '1', 'b': '2'}, {'a': '3', 'b': '4'}]

    assert load('a: 1\nb: 2\n\na: 3\nb: 4\n\n') == two   # trailing blank line
    assert load('a: 1\nb: 2\n\na: 3\nb: 4\n') == two     # none
    assert load('a: 1\nb: 2\n\n\na: 3\nb: 4\n') == two   # repeated blanks
    assert load('') == []
