#python3
"""
    File: tests/test_gtk_spin.py
    Champs numériques dans le sens d'une liste (Phase 9 étape 19f1, tests de
    19b1 et 19e1, docs/DESIGN.md § Phase 9 étape 19a S1-S2, avenant 19d1
    S6-S9) :
    - gtk_spin.install sur de vrais GtkSpinButton, vraies touches GDK : Bas
      +1, Haut −1, PageDown +10, PageUp −10, Début / Fin = bornes, pavé
      compris ; tout champ, sans réglage ; SpinCtrlDouble (pas décimal) ;
      bornes ; uninstall rend le sens GTK ; installée une fois ; sans GTK et
      hors wxGTK : sans effet ;
    - démarrage (src/main.py) : feuille installée avant la fenêtre
      principale ;
    - vrais dialogues : GenRowDialog (Bas, Fin), « Aller à » (Bas par son
      code, PageDown par GTK, texte suivi) ;
    - vraie fenêtre principale : Bas dans le champ BPM = BPM +1 annulable ;
      Bas / Haut dans le Vol d'un pad.
    La feuille est retirée après chaque test (elle vaut pour tout l'écran).
    Date: Thu, 10/12/2026
    Author: Coolbrother
"""
import ctypes
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import main as app_main
from ui import gtk_spin
from ui.dialogs_simple import GenRowDialog
from ui.dialogs_temporal import GotoDialog
from gtk_keys import send_real_key
from test_add_tracks_window import _main_window, win                     # noqa: F401

pytestmark = pytest.mark.gui

KEY_PRESS, KEY_RELEASE = 8, 9
UP, DOWN, PAGE_UP, PAGE_DOWN, HOME, END = 0xff52, 0xff54, 0xff55, 0xff56, 0xff50, 0xff57
KP_UP, KP_DOWN, KP_PAGE_UP, KP_PAGE_DOWN, KP_HOME, KP_END = (
    0xff97, 0xff99, 0xff9a, 0xff9b, 0xff95, 0xff9c)


def _yield(n=5):
    for _ in range(n):
        wx.GetApp().Yield(True)


def _press(ctrl, keyval):
    widget = ctypes.c_void_p(int(ctrl.GetGtkWidget()))
    send_real_key(widget, KEY_PRESS, keyval)
    send_real_key(widget, KEY_RELEASE, keyval)
    _yield()


@pytest.fixture
def sheet():
    """Feuille installée pour le test, retirée après."""
    gtk_spin.uninstall()
    assert gtk_spin.install()
    yield
    gtk_spin.uninstall()


@pytest.fixture
def frame():
    if wx.GetApp() is None:
        wx.App(False)
    f = wx.Frame(None)
    yield f
    gtk_spin.uninstall()
    f.Destroy()


def _spin(frame, value=0, lo=-100, hi=100, cls=wx.SpinCtrl, **kw):
    sp = cls(frame, min=lo, max=hi, initial=value, **kw)
    frame.Show()
    sp.SetFocus()
    _yield(10)
    return sp


def _after(sp, keyval, start=0):
    sp.SetValue(start)
    _press(sp, keyval)
    return sp.GetValue()


# ---------------------------------------------------------------------------
# install : vrais GtkSpinButton, sans réglage par champ
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("keyval, expected", [
    (DOWN, 1), (UP, -1), (PAGE_DOWN, 10), (PAGE_UP, -10), (HOME, -100), (END, 100),
    (KP_DOWN, 1), (KP_UP, -1), (KP_PAGE_DOWN, 10), (KP_PAGE_UP, -10),
    (KP_HOME, -100), (KP_END, 100),
])
def test_installed_keys(frame, sheet, keyval, expected):
    sp = _spin(frame)
    assert gtk_spin.installed()
    assert _after(sp, keyval) == expected


def test_field_created_before_install_follows_too(frame):
    sp = _spin(frame)
    assert gtk_spin.install()
    _yield()
    assert _after(sp, DOWN) == 1


def test_spin_ctrl_double(frame, sheet):
    sp = _spin(frame, lo=-10, hi=10, cls=wx.SpinCtrlDouble, inc=0.5)
    assert [_after(sp, k) for k in (DOWN, UP, HOME, END)] == [0.5, -0.5, -10, 10]


def test_stops_at_the_bounds(frame, sheet):
    sp = _spin(frame)
    assert _after(sp, DOWN, start=100) == 100
    assert _after(sp, PAGE_DOWN, start=95) == 100
    assert _after(sp, UP, start=-100) == -100
    assert _after(sp, PAGE_UP, start=-95) == -100


def test_uninstall_gives_back_the_gtk_direction(frame):
    assert gtk_spin.install()
    sp = _spin(frame)
    gtk_spin.uninstall()
    _yield()
    assert not gtk_spin.installed()
    assert [_after(sp, k) for k in (UP, DOWN, PAGE_UP, PAGE_DOWN)] == [1, -1, 10, -10]


def test_installed_once(frame, sheet, monkeypatch):
    lib = gtk_spin._lib()
    calls = []
    monkeypatch.setattr(lib, "gtk_css_provider_new", lambda: calls.append(1) or None)
    assert gtk_spin.install()
    assert calls == []


def test_without_gtk_does_nothing(frame, monkeypatch):
    gtk_spin.uninstall()
    monkeypatch.setattr(gtk_spin, "_lib", lambda: False)
    assert gtk_spin.install() is False
    assert not gtk_spin.installed()
    gtk_spin.uninstall()                            # sans GTK : sans erreur


def test_outside_wxgtk_does_nothing(frame, monkeypatch):
    gtk_spin.uninstall()
    monkeypatch.setattr(gtk_spin.wx, "PlatformInfo", ("wxMSW",))
    assert gtk_spin.install() is False
    assert not gtk_spin.installed()


# ---------------------------------------------------------------------------
# Démarrage de l'appli
# ---------------------------------------------------------------------------

def test_main_installs_the_sheet_before_the_main_window(monkeypatch):
    gtk_spin.uninstall()
    seen = []

    class FakeWindow:
        def __init__(self, **kw):
            seen.append(gtk_spin.installed())
        def wait_loaded(self):
            pass
        def Show(self):
            pass

    class FakeApp:
        def __init__(self, *a):
            pass
        def MainLoop(self):
            pass

    monkeypatch.setattr(app_main, "MainWindow", FakeWindow)
    monkeypatch.setattr(app_main.wx, "App", FakeApp)
    monkeypatch.setattr(sys, "argv", ["groovyboxit"])
    try:
        app_main.main()
    finally:
        monkeypatch.undo()
        gtk_spin.uninstall()
    assert seen == [True]


# ---------------------------------------------------------------------------
# Vrais dialogues
# ---------------------------------------------------------------------------

def test_dialog_field(frame, sheet):
    dlg = GenRowDialog(frame, cur_row=3, cur_quant_idx=0, num_rows=16)
    try:
        dlg.Show()
        _yield(10)
        _press(dlg._row_ctrl, DOWN)
        assert dlg.get_row() == 4
        _press(dlg._row_ctrl, END)
        assert dlg.get_row() == 15
        _press(dlg._row_ctrl, HOME)
        assert dlg.get_row() == 0
    finally:
        dlg.Destroy()


def test_goto_dialog(frame, sheet):
    dlg = GotoDialog(frame, 0, num_bars=40, num_beats=4, num_steps=16, step_duration=0.125)
    try:
        dlg.Show()
        dlg._spin.SetFocus()
        _yield(10)
        _press(dlg._spin, DOWN)                     # son code (S7)
        assert dlg._spin.GetValue() == 2
        _press(dlg._spin, PAGE_DOWN)                # GTK
        assert dlg._spin.GetValue() == 12
        assert dlg._text.GetValue().startswith("12")
        _press(dlg._spin, UP)
        assert dlg._spin.GetValue() == 11
    finally:
        dlg.Destroy()


# ---------------------------------------------------------------------------
# Vraie fenêtre principale
# ---------------------------------------------------------------------------

def _focus_field(win, ctrl, monkeypatch):
    """Focus sur le champ, tel que le voit le KeyManager de la fenêtre
    (wx.Window.FindFocus) : une fenêtre restée active d'un test précédent
    du même processus (destruction différée) le lui cachait, et il prenait
    alors la flèche avant GTK — échec au hasard de l'ordre des tests,
    trouvé en Phase 9 étape 23g1."""
    win.Show()
    ctrl.SetFocus()
    _yield(10)
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: ctrl))


def test_down_in_bpm_field_raises_the_tempo_and_can_be_undone(win, sheet, monkeypatch):
    _focus_field(win, win._bpm_ctrl, monkeypatch)
    bpm = win._player.bpm
    _press(win._bpm_ctrl, DOWN)
    assert win._bpm_ctrl.GetValue() == bpm + 1
    assert round(win._player.bpm) == bpm + 1
    win._undo_action()
    assert round(win._player.bpm) == bpm


def test_down_in_pad_volume_field_raises_the_pad_volume(win, sheet, monkeypatch):
    vm = win._player.voice_manager
    sp = win._vol_ctrls[2]
    vm.set_volume(2, 50)
    sp.SetValue(50)
    _focus_field(win, sp, monkeypatch)
    _press(sp, DOWN)
    assert vm.get_voice(2).volume == 51
    _press(sp, UP)
    _press(sp, UP)
    assert vm.get_voice(2).volume == 49
