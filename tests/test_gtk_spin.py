#python3
"""
    File: tests/test_gtk_spin.py
    SpinCtrl dans le sens d'une liste (Phase 9 étape 19c1, tests de 19b1,
    docs/DESIGN.md § Phase 9 étape 19a S1-S2 et Avancement 19b1) :
    - ui.gtk_spin.invert_spin sur un vrai GtkSpinButton, vraies touches GDK :
      Bas +1, Haut −1, PageDown +10, PageUp −10, Début / Fin = bornes, pavé
      compris ; champ non inversé inchangé ; bornes ; feuille de style
      installée une fois ; sans GTK : sans effet ;
    - vraie fenêtre principale : BPM, Vol:, Pan: et Vol / Pan des pads
      inversés ; Bas dans le champ BPM = BPM +1 annulable ; Bas dans le Vol
      d'un pad = volume du pad +1.
    Date: Thu, 10/12/2026
    Author: Coolbrother
"""
import ctypes
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

from ui import gtk_spin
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
def frame():
    if wx.GetApp() is None:
        wx.App(False)
    f = wx.Frame(None)
    yield f
    f.Destroy()


def _spin(frame, value=0, lo=-100, hi=100, inverted=True):
    sp = wx.SpinCtrl(frame, min=lo, max=hi, initial=value)
    if inverted:
        assert gtk_spin.invert_spin(sp)
    frame.Show()
    sp.SetFocus()
    _yield(10)
    return sp


def _after(sp, keyval, start=0):
    sp.SetValue(start)
    _press(sp, keyval)
    return sp.GetValue()


# ---------------------------------------------------------------------------
# invert_spin : vrai GtkSpinButton
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("keyval, expected", [
    (DOWN, 1), (UP, -1), (PAGE_DOWN, 10), (PAGE_UP, -10), (HOME, -100), (END, 100),
    (KP_DOWN, 1), (KP_UP, -1), (KP_PAGE_DOWN, 10), (KP_PAGE_UP, -10),
    (KP_HOME, -100), (KP_END, 100),
])
def test_inverted_keys(frame, keyval, expected):
    sp = _spin(frame)
    assert gtk_spin.is_inverted(sp)
    assert _after(sp, keyval) == expected


def test_plain_spin_keeps_gtk_direction(frame):
    sp = _spin(frame, inverted=False)
    assert not gtk_spin.is_inverted(sp)
    assert [_after(sp, k) for k in (UP, DOWN, PAGE_UP, PAGE_DOWN)] == [1, -1, 10, -10]


def test_inverted_spin_stops_at_its_bounds(frame):
    sp = _spin(frame)
    assert _after(sp, DOWN, start=100) == 100
    assert _after(sp, PAGE_DOWN, start=95) == 100
    assert _after(sp, UP, start=-100) == -100
    assert _after(sp, PAGE_UP, start=-95) == -100


def test_style_sheet_installed_once(frame, monkeypatch):
    _spin(frame)
    lib = gtk_spin._lib()
    calls = []
    monkeypatch.setattr(lib, "gtk_css_provider_new", lambda: calls.append(1) or None)
    assert gtk_spin.invert_spin(wx.SpinCtrl(frame))
    assert calls == []


def test_without_gtk_does_nothing(frame, monkeypatch):
    monkeypatch.setattr(gtk_spin, "_lib", lambda: False)
    sp = wx.SpinCtrl(frame)
    assert gtk_spin.invert_spin(sp) is False
    assert gtk_spin.is_inverted(sp) is False


def test_outside_wxgtk_does_nothing(frame, monkeypatch):
    sp = wx.SpinCtrl(frame)
    monkeypatch.setattr(gtk_spin.wx, "PlatformInfo", ("wxMSW",))
    assert gtk_spin.invert_spin(sp) is False
    monkeypatch.undo()
    assert not gtk_spin.is_inverted(sp)


# ---------------------------------------------------------------------------
# Vraie fenêtre principale
# ---------------------------------------------------------------------------

def test_main_window_fields_are_inverted(win):
    fields = [win._bpm_ctrl, win._volume_ctrl, win._pan_ctrl] \
        + list(win._vol_ctrls) + list(win._pan_ctrls)
    assert len(fields) == 3 + 2 * win.ROWS
    assert all(gtk_spin.is_inverted(f) for f in fields)


def test_down_in_bpm_field_raises_the_tempo_and_can_be_undone(win):
    win.Show()
    win._bpm_ctrl.SetFocus()
    _yield(10)
    bpm = win._player.bpm
    _press(win._bpm_ctrl, DOWN)
    assert win._bpm_ctrl.GetValue() == bpm + 1
    assert round(win._player.bpm) == bpm + 1
    win._undo_action()
    assert round(win._player.bpm) == bpm


def test_down_in_pad_volume_field_raises_the_pad_volume(win):
    win.Show()
    vm = win._player.voice_manager
    sp = win._vol_ctrls[2]
    vm.set_volume(2, 50)
    sp.SetValue(50)
    sp.SetFocus()
    _yield(10)
    _press(sp, DOWN)
    assert vm.get_voice(2).volume == 51
    _press(sp, UP)
    _press(sp, UP)
    assert vm.get_voice(2).volume == 49
