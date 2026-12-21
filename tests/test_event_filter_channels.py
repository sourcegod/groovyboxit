#python3
"""
    File: tests/test_event_filter_channels.py
    Tests — canaux et listes nommées (Phase 9 étape 26c1, tests des avenants
    26b1 et 26b3, docs/DESIGN.md § 26a1 F1-F5, § Avenant 26b3) :
    - libellés : canaux 1 à 16, numéros de CC « 7 - Channel Volume »,
      programmes au numéro réel « 0 - Acoustic Grand Piano », kits au
      canal 10 ;
    - MidiEditor.filter_events : critère canal, tous types, ligne Tempo ;
    - EventFilterDialog : liste Canal (état gardé, Effacer le filtre, ordre
      de Tab), listes Numéro CC et Program, curseur posé au focus ;
    - dialogues d'édition : liste Program nommée (canal 10 : kits), liste
      Contrôleur qui change le numéro du CC (edit_cc_event(new_cc_num=)),
      titre nommé ; _tab_order : focus sur le premier champ, libellés
      emmenés, chacun relié à son champ dans GTK (nom lu par Orca).
    Date: Sun, 20/12/2026
    Author: Coolbrother
"""
import ctypes
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import ui.mew_editing as mew_editing
from midi.midi_editor import MidiEditor
from pattern import ETYPE_CC, ETYPE_PATCH, Pattern, TapeEvent
from ui.dialogs import EventFilterDialog
from ui.dialogs_temporal import CC_NUMBER_LABELS, CHANNEL_LABELS, PROGRAM_LABELS
from ui.gtk_listbox import cursor_row
from ui.midi_editor_dialogs import (DRUM_CHANNEL, _CcEventEditDialog, _MidiEventEditDialog,
                                    _NoteEditDialog, _tab_order, program_labels)
from test_cc_event_edit_dialog import _FakeEditWindow

GTK = "__WXGTK__" in wx.PlatformInfo


# ----------------------------------------------------------------------
# Libellés
# ----------------------------------------------------------------------

def test_channel_labels():
    assert CHANNEL_LABELS[0] == "Tous les canaux"
    assert CHANNEL_LABELS[1:] == [f"Canal {c}" for c in range(1, 17)]


def test_cc_number_labels():
    assert len(CC_NUMBER_LABELS) == 128
    assert CC_NUMBER_LABELS[7] == "7 - Channel Volume"
    assert CC_NUMBER_LABELS[0] == "0 - Bank Select"
    assert CC_NUMBER_LABELS[3] == "3"                         # sans nom
    assert CC_NUMBER_LABELS[127].startswith("127 - ")


def test_program_labels_real_number():
    assert PROGRAM_LABELS[0] == "0 - Acoustic Grand Piano"
    assert PROGRAM_LABELS[127] == "127 - Gunshot" and len(PROGRAM_LABELS) == 128
    assert program_labels(False) == PROGRAM_LABELS


def test_program_labels_drum_kits():
    kits = program_labels(True)
    assert len(kits) == 128 and DRUM_CHANNEL == 9
    assert kits[0] == "0 - Standard Kit" and kits[25] == "25 - TR-808 Kit"
    assert kits[1] == "1"                                     # kit sans nom


# ----------------------------------------------------------------------
# MidiEditor.filter_events : critère canal (F1)
# ----------------------------------------------------------------------

EVENTS = [
    {"type": "note", "offset": 0, "pad": 60, "vel": 100, "channel": 0},
    {"type": "note", "offset": 1, "pad": 62, "vel": 100, "channel": 3},
    {"type": "cc", "offset": 2, "cc_num": 7, "value": 90, "channel": 3},
    {"type": "bend", "offset": 3, "value": 10, "channel": 5},
    {"type": "pgm", "offset": 4, "program": 4, "channel": 3},
    {"type": "tempo", "offset": 5, "bpm": 120.0},               # sans canal
]


@pytest.mark.parametrize("channel, expected", [
    (None, {0, 1, 2, 3, 4, 5}), (3, {1, 2, 4}), (0, {0}), (5, {3}), (15, set()),
])
def test_filter_by_channel(channel, expected):
    crit = {"active": True, "etype_filter": "all", "channel": channel}
    assert MidiEditor().filter_events(EVENTS, crit) == expected


def test_channel_combined_with_type_and_inverted():
    me = MidiEditor()
    assert me.filter_events(EVENTS, {"etype_filter": "note", "channel": 3}) == {1}
    assert me.filter_events(EVENTS, {"etype_filter": "all", "channel": 3, "invert": True}) \
        == {0, 3, 5}


def test_channel_ignored_when_the_filter_is_off():
    crit = {"active": False, "channel": 3}
    assert MidiEditor().filter_events(EVENTS, crit) == set(range(6))


# ----------------------------------------------------------------------
# EventFilterDialog
# ----------------------------------------------------------------------

@pytest.fixture
def make_filter():
    made = []

    def make(state=None, view_mode=1):
        frame = wx.Frame(None)
        d = EventFilterDialog(frame, list(EVENTS), 2, 4, 16, view_mode=view_mode, state=state)
        made.append((frame, d))
        return d
    yield make
    for frame, d in made:
        d.Destroy()
        frame.Destroy()


def test_channel_list_all_by_default(make_filter):
    d = make_filter()
    assert d._channel_lb.GetSelection() == 0 and d._channel_lb.GetName() == "Canal"
    assert list(d._channel_lb.GetStrings()) == CHANNEL_LABELS
    assert d.get_criteria()["channel"] is None


def test_channel_chosen_in_the_criteria(make_filter):
    d = make_filter()
    d._channel_lb.SetSelection(4)
    assert d.get_criteria()["channel"] == 3
    d._channel_lb.SetSelection(16)
    assert d.get_criteria()["channel"] == 15


def test_channel_state_kept(make_filter):
    d = make_filter(state={"channel": 3})
    assert d._channel_lb.GetSelection() == 4 and d.get_criteria()["channel"] == 3


def test_channel_list_enabled_for_every_type(make_filter):
    d = make_filter()
    for idx in range(d._type_lb.GetCount()):
        d._type_lb.SetSelection(idx)
        d._update_group_enabled()
        assert d._channel_lb.IsEnabled()


def test_clear_filter_resets_channel_and_lists(make_filter):
    d = make_filter(state={"channel": 3, "cc_num_lo": 5, "cc_num_hi": 9, "pgm_lo": 2,
                           "pgm_hi": 3})
    d._on_clear_filter(None)
    c = d.get_criteria()
    assert (c["channel"], c["cc_num_lo"], c["cc_num_hi"], c["pgm_lo"], c["pgm_hi"]) == \
        (None, 0, 127, 0, 127)


def test_cc_and_program_lists_named_and_read(make_filter):
    d = make_filter(state={"cc_num_lo": 7, "cc_num_hi": 10, "pgm_lo": 40, "pgm_hi": 41})
    assert d._cc_num_lo_lb.GetStringSelection() == "7 - Channel Volume"
    assert d._cc_num_hi_lb.GetStringSelection() == "10 - Pan"
    assert d._pgm_lo_lb.GetStringSelection() == "40 - Violin"
    c = d.get_criteria()
    assert (c["cc_num_lo"], c["cc_num_hi"], c["pgm_lo"], c["pgm_hi"]) == (7, 10, 40, 41)


def test_lists_without_choice_read_as_bounds(make_filter):
    d = make_filter()
    for lb in (d._cc_num_lo_lb, d._cc_num_hi_lb, d._pgm_lo_lb, d._pgm_hi_lb):
        lb.SetSelection(wx.NOT_FOUND)
    c = d.get_criteria()
    assert (c["cc_num_lo"], c["cc_num_hi"], c["pgm_lo"], c["pgm_hi"]) == (0, 127, 0, 127)


def test_channel_list_second_in_tab_order(make_filter):
    d = make_filter()
    order = d._tab_order_full
    assert order[:2] == [d._type_lb, d._channel_lb]
    assert order.index(d._pgm_lo_lb) == order.index(d._cc_val_hi_spin) + 1


@pytest.mark.skipif(not GTK, reason="curseur GTK")
@pytest.mark.parametrize("name", ["_channel_lb", "_cc_num_lo_lb", "_cc_num_hi_lb",
                                  "_pgm_lo_lb", "_pgm_hi_lb"])
def test_filter_list_cursor_on_focus(make_filter, name):
    d = make_filter()
    lb = getattr(d, name)
    lb.SetSelection(9)
    event = wx.FocusEvent(wx.wxEVT_SET_FOCUS)
    event.SetEventObject(lb)
    lb.GetEventHandler().ProcessEvent(event)
    assert cursor_row(lb) == 9


# ----------------------------------------------------------------------
# Dialogue d'édition d'un CC ou d'un Program Change (26b3)
# ----------------------------------------------------------------------

def _pattern():
    p = Pattern()
    p.resize(2, 16)
    return p


def _ev(kind, **kw):
    ev = {"type": kind, "track": 0, "bar": 0, "step": 0, "offset": 0, "channel": 0,
          "event_idx": 0}
    ev.update({"cc": {"cc_num": 7, "value": 90}, "pgm": {"program": 41},
               "bend": {"value": 0}}[kind])
    ev.update(kw)
    return ev


@pytest.fixture
def edit_dlg():
    made = []

    def make(ev):
        frame = wx.Frame(None)
        d = _CcEventEditDialog(frame, ev, _pattern())
        made.append((frame, d))
        return d
    yield make
    for frame, d in made:
        d.Destroy()
        frame.Destroy()


def test_program_list_and_value(edit_dlg):
    d = edit_dlg(_ev("pgm"))
    assert d._val_sp is None and d._cc_lb is None
    assert d._pgm_lb.GetStringSelection() == "41 - Viola" and d.get_value() == 41
    d._pgm_lb.SetSelection(0)
    assert d.get_value() == 0 and d.get_cc_num() is None


def test_program_list_kits_on_channel_10(edit_dlg):
    d = edit_dlg(_ev("pgm", program=25, channel=9))
    assert d._pgm_lb.GetStringSelection() == "25 - TR-808 Kit"


def test_program_list_follows_the_channel_field(edit_dlg):
    d = edit_dlg(_ev("pgm", program=25))
    d._chan_sp.SetValue(10)
    d._on_pgm_channel(wx.CommandEvent())
    assert d._pgm_lb.GetStringSelection() == "25 - TR-808 Kit"
    d._chan_sp.SetValue(1)
    d._on_pgm_channel(wx.CommandEvent())
    assert d._pgm_lb.GetStringSelection() == "25 - Acoustic Guitar (steel)"
    assert d.get_value() == 25


def test_cc_title_named(edit_dlg):
    assert edit_dlg(_ev("cc")).GetTitle() == "Éditer CC #7 Channel Volume"
    assert edit_dlg(_ev("cc", cc_num=3)).GetTitle() == "Éditer CC #3"


def test_cc_controller_list(edit_dlg):
    d = edit_dlg(_ev("cc", cc_num=10))
    assert d._cc_lb.GetName() == "Contrôleur" and d._cc_lb.GetCount() == 128
    assert d._cc_lb.GetStringSelection() == "10 - Pan" and d.get_cc_num() == 10
    d._cc_lb.SetSelection(74)
    assert d.get_cc_num() == 74
    assert d._val_sp.GetName() == "Valeur du CC (0..127)"


def test_bend_has_neither_list(edit_dlg):
    d = edit_dlg(_ev("bend"))
    assert d._cc_lb is None and d._pgm_lb is None and d.get_cc_num() is None


def _children(d):
    return [w for w in d.GetChildren() if not isinstance(w, wx.StaticText)]


def _names(d):
    return [w.GetLabel() if isinstance(w, wx.Button) else w.GetName() for w in _children(d)]


def test_cc_dialog_tab_order_and_focus(edit_dlg):
    d = edit_dlg(_ev("cc"))
    names = _names(d)
    assert names[:3] == ["Contrôleur", "Valeur du CC (0..127)", "Canal"]
    assert names[3:6] == ["Bar", "Beat", "Tick"] and names[-2:] == ["Annuler", "Ok"]          # ordre de GTK (27b1)


def test_pgm_and_bend_tab_order(edit_dlg):
    assert _names(edit_dlg(_ev("pgm")))[:3] == ["Program", "Canal", "Bar"]
    assert _names(edit_dlg(_ev("bend")))[:2] == ["Bend (-8192..8191)", "Bar"]


@pytest.mark.skipif(not GTK, reason="curseur GTK")
def test_edit_list_cursor_on_focus(edit_dlg):
    d = edit_dlg(_ev("cc", cc_num=74))
    event = wx.FocusEvent(wx.wxEVT_SET_FOCUS)
    event.SetEventObject(d._cc_lb)
    d._on_list_focus(event)
    assert cursor_row(d._cc_lb) == 74


# ----------------------------------------------------------------------
# Changer le numéro d'un CC (edit_cc_event, _edit_cc_dialog)
# ----------------------------------------------------------------------

def _cc_pattern():
    p = _pattern()
    p._tape[0].append(TapeEvent(ETYPE_CC, channel=2, payload={"cc_num": 74, "value": 90},
                                time=p._bar_step_to_time(0, 4)))
    return p


def _cc_ev(me, p):
    return [e for e in me.get_cc_pgm_events(p, 0) if e["type"] == "cc"][0]


@pytest.mark.parametrize("asked, stored", [(10, 10), (300, 127), (-4, 0), (None, 74)])
def test_edit_cc_event_new_number(asked, stored):
    me, p = MidiEditor(), _cc_pattern()
    res = me.edit_cc_event(p, _cc_ev(me, p), new_cc_num=asked)
    assert res["cc_num"] == stored and res["value"] == 90 and res["channel"] == 2
    assert p._tape[0][0].payload == {"cc_num": stored, "value": 90}


class _CcStub:
    """Dialogue d'édition remplacé : valide avec le CC 10."""
    def __init__(self, parent, ev, pattern):
        self.ev = ev

    def ShowModal(self):   return wx.ID_OK
    def get_value(self):   return 33
    def get_bar(self):     return self.ev["bar"]
    def get_step(self):    return self.ev["step"]
    def get_channel(self): return None
    def get_cc_num(self):  return 10
    def Destroy(self):     pass


def test_edit_dialog_changes_the_controller(monkeypatch):
    monkeypatch.setattr(mew_editing, "_CcEventEditDialog", _CcStub)
    p = _cc_pattern()
    win = _FakeEditWindow(p)
    win._edit_cc_dialog(_cc_ev(win._midi_editor, p))
    assert p._tape[0][0].payload == {"cc_num": 10, "value": 33}
    assert win.undos == ["Éditer CC #74 Tr1 B1:S5"]
    assert win.status.startswith("CC #10 modifié → ") and win.status.endswith("Valeur:33")


# ----------------------------------------------------------------------
# _tab_order : libellés emmenés, reliés à leur champ dans GTK (26b4)
# ----------------------------------------------------------------------

def test_tab_order_moves_each_label_with_its_field():
    frame = wx.Frame(None)
    d = wx.Dialog(frame)
    try:
        la, a = wx.StaticText(d, label="A :"), wx.SpinCtrl(d)
        lb, b = wx.StaticText(d, label="B :"), wx.SpinCtrl(d)
        c = wx.Button(d, label="C")                          # sans libellé
        _tab_order(c, b, a)
        assert list(d.GetChildren()) == [c, lb, b, la, a]
        assert wx.Window.FindFocus() in (c, None)
    finally:
        d.Destroy()
        frame.Destroy()


def test_tab_order_skips_none():
    frame = wx.Frame(None)
    d = wx.Dialog(frame)
    try:
        a, b = wx.SpinCtrl(d), wx.SpinCtrl(d)
        _tab_order(None, b, None, a)
        assert list(d.GetChildren()) == [b, a]
    finally:
        d.Destroy()
        frame.Destroy()


def _gtk():
    lib = ctypes.CDLL("libgtk-3.so.0")
    lib.gtk_label_get_mnemonic_widget.restype = ctypes.c_void_p
    lib.gtk_label_get_mnemonic_widget.argtypes = [ctypes.c_void_p]
    gobject = ctypes.CDLL("libgobject-2.0.so.0")
    gobject.g_type_name_from_instance.restype = ctypes.c_char_p
    gobject.g_type_name_from_instance.argtypes = [ctypes.c_void_p]
    return lib, gobject


def _links(d):
    """{libellé: nom du champ relié} lus dans GTK (int(GetGtkWidget()),
    jamais GetHandle : identifiant X, erreur de segmentation)."""
    lib, gobject = _gtk()
    d.Show()
    wx.Yield()
    fields = {int(w.GetGtkWidget()): w for w in d.GetChildren()}
    links = {}
    for w in d.GetChildren():
        if isinstance(w, wx.StaticText):
            handle = int(w.GetGtkWidget())
            if gobject.g_type_name_from_instance(handle) == b"GtkLabel":
                target = fields.get(lib.gtk_label_get_mnemonic_widget(handle))
                links[w.GetLabel()] = target.GetName() if target else None
    d.Hide()
    return links


@pytest.mark.skipif(not GTK, reason="liens de libellés GTK")
def test_gtk_links_of_the_cc_edit_dialog(edit_dlg):
    links = _links(edit_dlg(_ev("cc")))
    assert links["Contrôleur :"] == "Contrôleur"
    assert links["Valeur du CC (0..127) :"] == "Valeur du CC (0..127)"
    assert links["Canal (1..16) :"] == "Canal"
    assert (links["Bar"], links["Beat"], links["Tick"]) == ("Bar", "Beat", "Tick")


@pytest.mark.skipif(not GTK, reason="liens de libellés GTK")
def test_gtk_links_of_the_note_edit_dialogs():
    frame = wx.Frame(None)
    frame._dialog_note_choices = lambda ev, pat: ([str(n) for n in range(128)], 60)
    ev = {"type": "note", "track": 0, "bar": 0, "step": 0, "offset": 0, "pad": 60, "vel": 100,
          "dur": 500, "channel": 0, "etype": ETYPE_PATCH, "event_idx": 0}
    try:
        d = _MidiEventEditDialog(frame, ev, _pattern())
        links = _links(d)
        d.Destroy()
        assert (links["Bar"], links["Beat"], links["Tick"]) == ("Bar", "Beat", "Tick")
        assert links["Canal (1..16) :"] == "Canal"
        d = _NoteEditDialog(frame, ev, _pattern(), ["a"] * 16)
        links = _links(d)
        d.Destroy()
        assert links["Canal (1..16) :"] == "Canal"
        assert all(target is not None for label, target in links.items()
                   if label != "Position :")
    finally:
        frame.Destroy()


@pytest.mark.skipif(not GTK, reason="liens de libellés GTK")
def test_gtk_links_of_the_insert_event_dialog():
    from ui.dialogs_insert_event import InsertEventDialog
    frame = wx.Frame(None)
    d = InsertEventDialog(frame, 4, 4, 16, 0, ["a", "b"])
    try:
        links = _links(d)
        assert links == {f"{w.GetName()} :": w.GetName() for w in d._labels}
        assert len(links) == 13
    finally:
        d.Destroy()
        frame.Destroy()
