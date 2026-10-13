import contextlib
from unittest.mock import Mock

import pytest

import visidata


def _editline_input(scr):
    'Stand-in for vd.input that runs the real line editor with the caller bindings.'
    def _input(prompt, *args, bindings={}, **kwargs):
        return visidata.InputWidget().editline(scr, 0, 0, 0, bindings=bindings)
    return _input


def test_chooseMany_ctrlx_opens_menu(mock_screen, monkeypatch):
    'Ctrl+X at the chooser prompt opens the menu of choices, as the prompt says.'
    vd = visidata.vd
    monkeypatch.setattr(vd, 'getkeystroke', Mock(side_effect=['Ctrl+X']))
    monkeypatch.setattr(vd, 'input', _editline_input(mock_screen))
    chooseFancy = Mock(return_value=['b'])
    monkeypatch.setattr(vd, 'chooseFancy', chooseFancy)

    assert vd.chooseMany([dict(key='a'), dict(key='b')]) == ['b']
    chooseFancy.assert_called_once()


def test_chooser_menu_input_goes_to_outer_command(mock_screen, monkeypatch):
    'Commands run inside the chooser menu stay out of the cmdlog; the choice is input for the command that opened it.'
    vd = visidata.vd
    monkeypatch.setattr(vd, 'getkeystroke', Mock(side_effect=['Ctrl+X']))
    monkeypatch.setattr(vd, 'input', _editline_input(mock_screen))

    def _runresult():
        vd.activeSheet.execCommand('select-row')  # a loggable command, inside the menu
        return ['b']
    monkeypatch.setattr(vd, 'runresult', _runresult)

    outer = vd.cmdlog.newRow(sheet='', col='', row='', longname='theme-input', input='')
    nrows = len(vd.cmdlog.rows)
    vd.activeCommand = outer
    try:
        assert vd.chooseMany([dict(key='a'), dict(key='b')]) == ['b']
        assert vd.activeCommand is outer
        assert outer.input == 'b'
        assert len(vd.cmdlog.rows) == nrows
    finally:
        vd.activeCommand = None


def test_chooser_menu_quit_returns_to_prompt():
    'Quitting the chooser menu ends it with no choice, instead of stranding the user in its inner loop.'
    vs = visidata.choose.ChoiceSheet('choices', source=[dict(key='a')])
    vs.reload()
    with pytest.raises(visidata.ReturnValue) as e:
        vs.execCommand('quit-sheet')
    assert e.value.args[0] == []


def test_inputPythonExpr_ctrlx_launches_repl(mock_screen, monkeypatch):
    'Ctrl+X at the eval prompt drops into a Python REPL.'
    vd = visidata.vd
    monkeypatch.setattr(vd, 'getkeystroke', Mock(side_effect=['Ctrl+X', 'Enter']))
    monkeypatch.setattr(vd, 'input', _editline_input(mock_screen))
    monkeypatch.setattr(visidata.pyobj, 'SuspendCurses', contextlib.nullcontext)
    console = Mock()
    monkeypatch.setattr('code.InteractiveConsole', console)

    visidata.BaseSheet('test').inputPythonExpr()
    console.return_value.interact.assert_called_once()
