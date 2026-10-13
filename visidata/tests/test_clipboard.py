from unittest.mock import Mock

import visidata


def test_syscopy_filetype_prompt_completes_savers(monkeypatch):
    'The filetype prompt of syscopy (gY) offers the filetypes that can be saved.'
    vd = visidata.vd
    seen = {}
    def _input(prompt, *args, completer=None, **kwargs):
        seen['completer'] = completer
        return 'tsv'
    monkeypatch.setattr(vd, 'input', _input)
    vs = visidata.TableSheet('test')
    monkeypatch.setattr(vs, 'syscopyCells_async', Mock())

    vs.syscopyCells([], [])
    complete = seen['completer']
    assert complete('js', 0) == 'json'
    assert 'md' in [complete('', i) for i in range(500)]
