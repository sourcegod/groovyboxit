#python3
"""
    File: tests/test_track_channel_follow.py
    Tests — liste des canaux des propriétés de la piste lue par Orca (Phase 9
    étape 26c1, tests de l'avenant 26b2, docs/DESIGN.md § Avenant 26b2,
    recette de § Avenant 24d4) : au changement de canal, seul le canal
    change ; programmes, slot (mode Rack), réglages GM et aperçu suivent
    après CHANNEL_FOLLOW_MS, une seule fois ; suivi fait tout de suite à une
    autre touche, à la sortie de la liste, à tout autre réglage et dans
    EndModal ; arrêté par Destroy ; listes hors focus en sélection seule,
    curseur posé à l'arrivée du focus.
    Date: Sun, 20/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import ui.dialogs_properties as dialogs_properties
from ui.dialogs import TrackPropertiesDialog
from ui.gtk_listbox import cursor_row

GTK = "__WXGTK__" in wx.PlatformInfo
BANK = 5


class FakeCall:
    """wx.CallLater factice : délai et fonction notés, lancée par fire()."""
    made = []

    def __init__(self, ms, fn, *args):
        self.ms, self.fn, self.args, self.stopped = ms, fn, args, False
        FakeCall.made.append(self)

    def Stop(self):
        self.stopped = True

    def fire(self):
        assert not self.stopped
        self.fn(*self.args)


class FakeRack:
    def labels(self):
        return [f"Slot_{i + 1:02d}" for i in range(16)]


class Key:
    def __init__(self, key, ctrl=False, alt=False, shift=False):
        self.key, self.ctrl, self.alt, self.shift, self.skipped = key, ctrl, alt, shift, False

    def GetKeyCode(self):  return self.key
    def ControlDown(self): return self.ctrl
    def AltDown(self):     return self.alt
    def ShiftDown(self):   return self.shift
    def Skip(self):        self.skipped = True


class Evt:
    def __init__(self, obj=None):
        self.obj, self.skipped = obj, False

    def GetEventObject(self): return self.obj
    def Skip(self):           self.skipped = True


def _bank_info(slot, ch, msb=None, lsb=None):
    """Slot Banque : le canal impose son instrument (programme = canal)."""
    if slot != BANK:
        return None
    return {"names": [f"C{ch + 1}P{p}" for p in range(128)], "program": ch,
            "msb": 0, "lsb": 0, "drums": False, "gs": False}


@pytest.fixture
def make(monkeypatch):
    monkeypatch.setattr(FakeCall, "made", [])
    monkeypatch.setattr(dialogs_properties.wx, "CallLater", FakeCall)
    made = []

    def make_dlg(slot=BANK, channel=3, rack=False, **kw):
        frame = wx.Frame(None)
        received = []
        extra = {}
        if rack:
            extra = dict(rack_slot_of=lambda ch: ch,
                         slot_gm_tuning=lambda s: (s, None))
        dlg = TrackPropertiesDialog(
            frame, 0, FakeRack(), slot, 100, 0, False, False,
            on_change=lambda *a: received.append(a), channel=channel,
            slot_program=lambda s: ("synth", s), bank_info=_bank_info, **extra, **kw)
        dlg.received = received
        made.append((frame, dlg))
        return dlg
    yield make_dlg
    for frame, dlg in made:
        dlg.Destroy()
        frame.Destroy()


def _pending():
    return [c for c in FakeCall.made if not c.stopped]


def _change(dlg, channel):
    dlg._channels.SetSelection(channel)
    dlg._on_channel_change(Evt())


def test_delay():
    assert dialogs_properties.CHANNEL_FOLLOW_MS == 250


def test_channel_changes_alone_then_follows_once(make):
    dlg = make()
    assert dlg._programs.GetString(0) == "0 - C4P0"
    event = Evt()
    dlg._channels.SetSelection(6)
    dlg._on_channel_change(event)
    assert event.skipped and dlg.get_channel() == 6
    assert dlg._programs.GetString(0) == "0 - C4P0" and dlg.received == []   # rien d'autre
    calls = _pending()
    assert len(calls) == 1 and calls[0].ms == 250
    calls[0].fire()
    assert dlg._programs.GetString(0) == "0 - C7P0" and dlg.get_program() == 6
    assert len(dlg.received) == 1 and dlg.received[0][5:7] == (6, 6)
    assert dlg._channel_follow is None


def test_scrolling_restarts_the_delay(make):
    dlg = make()
    for ch in (4, 5, 6):
        _change(dlg, ch)
    assert len(FakeCall.made) == 3 and len(_pending()) == 1
    _pending()[0].fire()
    assert len(dlg.received) == 1 and dlg.get_program() == 6


def test_non_bank_slot_only_previews(make):
    dlg = make(slot=2)
    _change(dlg, 7)
    _pending()[0].fire()
    assert dlg._programs.GetString(0) == "0 - Acoustic Grand Piano"
    assert len(dlg.received) == 1 and dlg.received[0][5] == 7


def test_rack_mode_slot_and_gm_settings_follow(make):
    dlg = make(slot=3, channel=3, rack=True)
    _change(dlg, 8)
    assert dlg._slots.GetSelection() == 3 and dlg._transpose.GetValue() == 3
    _pending()[0].fire()
    assert dlg._slots.GetSelection() == 8 and dlg._transpose.GetValue() == 8
    assert dlg.received[-1][0] == 8


@pytest.mark.parametrize("key, mods", [
    (wx.WXK_UP, {}), (wx.WXK_DOWN, {}), (wx.WXK_HOME, {}), (wx.WXK_END, {}),
    (wx.WXK_PAGEUP, {}), (wx.WXK_PAGEDOWN, {}),
])
def test_navigation_keys_on_the_list_keep_waiting(make, monkeypatch, key, mods):
    dlg = make()
    monkeypatch.setattr(dlg._channels, "HasFocus", lambda: True)
    _change(dlg, 6)
    dlg._on_key(Key(key, **mods))
    assert len(_pending()) == 1 and dlg.received == []


@pytest.mark.parametrize("key, mods, focused", [
    (wx.WXK_TAB, {}, True), (ord('A'), {}, True), (wx.WXK_DOWN, {"shift": True}, True),
    (wx.WXK_DOWN, {"ctrl": True}, True), (wx.WXK_DOWN, {"alt": True}, True),
    (wx.WXK_DOWN, {}, False),
])
def test_other_keys_follow_at_once(make, monkeypatch, key, mods, focused):
    dlg = make()
    monkeypatch.setattr(dlg._channels, "HasFocus", lambda: focused)
    _change(dlg, 6)
    dlg._on_key(Key(key, **mods))
    assert _pending() == [] and len(dlg.received) == 1 and dlg.get_program() == 6


def test_ctrl_p_still_plays(make, monkeypatch):
    played = []
    dlg = make(on_play_toggle=lambda: played.append(1))
    _change(dlg, 6)
    event = Key(ord('P'), ctrl=True)
    dlg._on_key(event)
    assert played == [1] and _pending() == [] and not event.skipped


def test_leaving_the_list_follows(make):
    dlg = make()
    _change(dlg, 6)
    event = Evt()
    dlg._on_channels_leave(event)
    assert event.skipped and _pending() == [] and len(dlg.received) == 1


def test_another_setting_follows_first(make):
    dlg = make()
    _change(dlg, 6)
    dlg._vol.SetValue(40)
    dlg._on_widget_change(Evt())
    assert _pending() == []
    assert [(a[5], a[1]) for a in dlg.received] == [(6, 40), (6, 40)]
    assert dlg.get_program() == 6


def test_end_modal_follows(make, monkeypatch):
    ended = []
    monkeypatch.setattr(wx.Dialog, "EndModal", lambda self, code: ended.append(code))
    dlg = make()
    _change(dlg, 6)
    dlg.EndModal(wx.ID_OK)
    assert ended == [wx.ID_OK] and _pending() == [] and dlg.get_program() == 6


def test_flush_without_pending_does_nothing(make):
    dlg = make()
    dlg._channel_follow_flush()
    assert dlg.received == []


def test_destroy_stops_the_pending_follow(make):
    dlg = make()
    _change(dlg, 6)
    call = _pending()[0]
    dlg.Destroy()
    assert call.stopped


def test_follow_after_destroy_does_nothing(make, monkeypatch):
    dlg = make()
    _change(dlg, 6)
    monkeypatch.setattr(TrackPropertiesDialog, "__bool__", lambda self: False)
    dlg._channel_follow_now()
    assert dlg.received == []


@pytest.mark.skipif(not GTK, reason="curseur GTK")
def test_unfocused_lists_get_the_selection_only(make):
    dlg = make(slot=3, channel=3, rack=True)
    assert cursor_row(dlg._slots) == 3
    _change(dlg, 9)
    _pending()[0].fire()
    assert dlg._slots.GetSelection() == 9 and cursor_row(dlg._slots) == 3
    dlg._show_cursor(Evt(dlg._slots))
    assert cursor_row(dlg._slots) == 9


@pytest.mark.skipif(not GTK, reason="curseur GTK")
def test_focused_list_gets_the_cursor(make, monkeypatch):
    dlg = make()
    monkeypatch.setattr(dlg._programs, "HasFocus", lambda: True)
    _change(dlg, 6)
    _pending()[0].fire()
    assert cursor_row(dlg._programs) == 6


def test_show_cursor_without_selection(make):
    dlg = make(slot=0)
    dlg._programs.SetSelection(wx.NOT_FOUND)
    event = Evt(dlg._programs)
    dlg._show_cursor(event)
    assert event.skipped
