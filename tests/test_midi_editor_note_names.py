#python3
"""
    File: tests/test_midi_editor_note_names.py
    Tests de la Phase 9 étape 29f3 (tests de 29f2) dans le vrai éditeur MIDI
    de la vraie fenêtre principale (docs/DESIGN.md § Phase 9 étape 29f1,
    avenant Y14, et Avancement 29f2) :
    - Z1 : note de grille d'une piste à notes nommée par la note jouée ;
      ligne hors de la gamme ; piste de kit par son pad ;
    - Z2, Z3 : libellé « 36: C2 » (60 = C4) dans la liste (mode Notes,
      mode Tous), le clavier virtuel (liste, annonce), le filtre, la boîte
      d'édition d'une note, Insérer un événement ; annonces au nom seul ;
    - Z4 : clavier virtuel, Entrée (boîte d'insertion, curseur sur la note
      insérée, annulée sans rien), Ctrl+Entrée, Shift+Entrée, par le clavier
      de l'éditeur et par « row-activated » (EVT_LISTBOX_DCLICK) ; Entrée
      de la liste des événements édite toujours la ligne ;
    - Numpad 0 : sélection, sinon accord ou note du curseur, sans bouger.
    Date: Thu, 24/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import ui.mew_editing as mew_editing
import ui.mew_navigation as mew_navigation
from audio.synth_engine import note_label
from menukeys.keys import key_event
from pattern import ETYPE_GRID, ETYPE_PATCH, TapeEvent
from ui.dialogs_temporal import EventFilterDialog
from ui.midi_editor_dialogs import _NoteEditDialog
from test_add_tracks_window import _main_window, win, _store          # noqa: F401
from test_key_manager import FakeEvent
from test_midi_editor_cut_window import _NoCall

pytestmark = pytest.mark.gui


def G(t, pad, vel=85):
    return TapeEvent(ETYPE_GRID, payload={"pad": pad, "vel": vel}, time=t)


def P(t, note):
    return TapeEvent(ETYPE_PATCH, dur=200, payload={"note": note, "vel": 100}, time=t)


class FakeInsertDialog:
    """Boîte d'insertion (Ctrl+Shift+N) sans fenêtre : réponse et valeurs
    données par le test."""
    answer, values, made = wx.ID_OK, {}, []

    def __init__(self, parent, ev, pattern, pad_names, title=""):
        FakeInsertDialog.made.append(dict(ev))

    def ShowModal(self):
        return FakeInsertDialog.answer

    def get_bar(self):     return self.values.get("bar", 1)
    def get_step(self):    return self.values.get("step", 4)
    def get_inst(self):    return self.values.get("note", 40)
    def get_vel(self):     return self.values.get("vel", 77)
    def get_dur(self):     return self.values.get("dur", 300)
    def get_channel(self): return 0
    def Destroy(self):     pass


@pytest.fixture
def ed(win, monkeypatch):
    """Vrai éditeur, mode Notes, 2 mesures de 16 pas ; piste 1 « à notes »
    (la ligne de grille p joue 29 + p : ligne 8 → 36, C2 ; ligne 16 hors
    de la gamme), insertions en note MIDI brute (synthé) ; piste 1 : note
    de grille ligne 8 et note 60 au pas 0, note 64 au pas 0, note 62 au
    pas 4."""
    win._resize_live_pattern(2, 16)
    pat = win._player._pattern
    for t in range(win._router.num_tracks):
        pat._tape[t] = []
    pat._tape[0] = [G(0, 7), P(0, 60), P(0, 64), P(4, 62)]
    _store(win).copy_from(pat)
    win._player._cur_track = 0
    win._player._resume_offset = 0.0
    te = win._track_editor
    te._lim_left = te._lim_right = None
    win._midi_editor_view_mode = 0
    monkeypatch.setattr(mew_navigation.wx, "CallLater", _NoCall)
    monkeypatch.setattr(wx, "CallAfter", lambda f, *a, **k: f(*a, **k))
    monkeypatch.setattr(mew_editing, "_NoteEditDialog", FakeInsertDialog)
    FakeInsertDialog.answer, FakeInsertDialog.values = wx.ID_OK, {}
    monkeypatch.setattr(FakeInsertDialog, "made", [])
    monkeypatch.setattr(win._router, "grid_play_note",
                        lambda t, p: 29 + p if p < 15 else None)
    win._open_midi_editor_window()
    e = win._midi_editor_window
    monkeypatch.setattr(e, "_grid_plays_notes", lambda t: True)
    monkeypatch.setattr(e, "_insert_target", lambda: (ETYPE_PATCH, e._vk_note))
    e.statuses, e.played = [], []
    monkeypatch.setattr(e, "_set_status", e.statuses.append)
    monkeypatch.setattr(e, "_play_event", lambda ev: e.played.append(ev["pad"]) or 200)
    e._refresh()
    yield e
    e.Destroy()
    win._midi_editor_window = None
    win._midi_editor_view_mode = 0


def _labels(e):
    return [e._event_lb.GetString(i) for i in range(e._event_lb.GetCount())]


def _vk_focus(e, monkeypatch, on=True):
    monkeypatch.setattr(e._vk_lb, "HasFocus", lambda: on)


def _notes(win, t=0):
    return sorted((x.time, x.payload.get("note", x.payload.get("pad")))
                  for x in win._player._pattern._tape[t])


# ---------------------------------------------------------------------------
# Z1, Z3 : libellés de la liste
# ---------------------------------------------------------------------------

def test_notes_mode_labels(ed):
    labels = _labels(ed)
    assert labels[0] == "  1:1:1  Tr01  36: C2  Pad 8  Vel: 85"
    assert labels[1].startswith("  1:1:1  Tr01  60: C4  Vel:100  Dur:200ms")
    assert labels[3].startswith("  1:2:1  Tr01  62: D4  Vel:100")


def test_all_mode_labels(ed):
    ed._on_key(key_event("Ctrl+2"))
    labels = _labels(ed)
    assert labels[1] == "  2: 1:1:1, Canal 1, Note, 36: C2, Pad 8, Durée 500ms, Vel 85"
    assert labels[2].startswith("  3: 1:1:1, Canal 1, Note, 60: C4, Durée 200ms")


def test_grid_line_outside_the_played_range(ed, win):
    win._player._pattern._tape[0] = [G(0, 15)]
    ed._refresh()
    assert _labels(ed) == ["  1:1:1  Tr01  Pad 16  Vel: 85"]
    assert ed._event_note_name(ed._events[0]) == "Pad 16"


def test_grid_note_announced_by_its_name_only(ed):
    assert ed._event_note_name(ed._events[0]) == "C2"
    ed._vk_note = 36
    ed._on_key(key_event("Ctrl+U"))
    assert ed.statuses[-1] == "Inséré (C2)"


def test_kit_track_shows_the_pad(ed, win, monkeypatch):
    monkeypatch.setattr(ed, "_grid_plays_notes", lambda t: False)
    monkeypatch.setattr(ed, "_pad_name", lambda p: "Snare" if p == 1 else f"Pad_{p + 1:02d}")
    win._player._pattern._tape[0] = [G(0, 1), G(4, 7)]
    ed._refresh()
    assert _labels(ed) == ["  1:1:1  Tr01  Pad 2: Snare  Vel: 85",
                           "  1:2:1  Tr01  Pad 8  Vel: 85"]
    assert ed._event_note_name(ed._events[0]) == "Snare"


# ---------------------------------------------------------------------------
# Z2, Z3 : listes de notes
# ---------------------------------------------------------------------------

def test_virtual_keyboard_list_and_announce(ed):
    assert ed._vk_lb.GetCount() == 128
    assert ed._vk_lb.GetString(60) == "60: C4" and ed._vk_lb.GetString(36) == "36: C2"
    ed._vk_note = 36
    ed._vk_move(1)
    assert ed.statuses[-1] == "Clavier virtuel: (37: C#2)"
    assert ed._vk_lb.GetString(37) == "37: C#2"


def test_filter_dialog_notes(ed):
    d = EventFilterDialog(ed, [], 2, 4, 16)
    try:
        assert d._note_lo_lb.GetString(36) == "36: C2"
        assert d._note_hi_lb.GetString(60) == "60: C4"
    finally:
        d.Destroy()


def test_edit_dialog_choices(ed):
    choices, sel = ed._dialog_note_choices(ed._events[1], ed._parent._player._pattern)
    assert choices[60] == "60: C4" and sel == 60
    choices, sel = ed._dialog_note_choices(ed._events[0], ed._parent._player._pattern)
    assert choices[36] == "36: C2" and sel == 36                     # note jouée de la ligne 8


def test_note_edit_dialog_of_a_raw_note(ed):
    ev = {"etype": ETYPE_PATCH, "pad": 36, "bar": 0, "step": 0, "dur": 200, "vel": 100}
    d = _NoteEditDialog(ed, ev, ed._parent._player._pattern, [])
    try:
        assert d._inst_lb.GetString(36) == "36: C2" and d._inst_lb.GetSelection() == 36
    finally:
        d.Destroy()


def test_insert_event_notes(win, monkeypatch):
    """Insertion > Insérer un événement… sur une piste à notes."""
    from types import SimpleNamespace
    monkeypatch.setattr(win._router, "_eff_slot",
                        lambda t: (0, SimpleNamespace(plays_notes=True)))
    etype, notes = win._insert_event_note_kind(0)
    assert etype == ETYPE_PATCH and len(notes) == 128
    assert notes[36] == "36: C2" and notes[60] == "60: C4" == note_label(60)


# ---------------------------------------------------------------------------
# Z4 : Entrée, Ctrl+Entrée, Shift+Entrée du clavier virtuel
# ---------------------------------------------------------------------------

def test_enter_opens_the_insert_dialog_and_follows_the_note(ed, win, monkeypatch):
    _vk_focus(ed, monkeypatch)
    ed._vk_note = 40
    ed._navigate_to(0)
    evt = key_event("Entrée")
    ed._on_key(evt)
    assert not evt.GetSkipped()                     # prise : pas de row-activated ensuite
    assert FakeInsertDialog.made[-1]["pad"] == 40   # note du clavier virtuel proposée
    assert (20, 40) in _notes(win)                  # mesure 2, pas 5
    cur = ed._events[ed._midi_editor._cur_idx]
    assert (cur["offset"], cur["pad"]) == (20, 40)
    assert ed._insert_last_vel == 77 and ed._insert_last_dur == 300


def test_enter_cancelled_inserts_nothing(ed, win, monkeypatch):
    _vk_focus(ed, monkeypatch)
    FakeInsertDialog.answer = wx.ID_CANCEL
    before = _notes(win)
    ed._navigate_to(2)
    ed._on_key(key_event("Entrée"))
    assert _notes(win) == before and ed._midi_editor._cur_idx == 2


def test_ctrl_enter_inserts_without_moving(ed, win, monkeypatch):
    _vk_focus(ed, monkeypatch)
    ed._vk_note = 50
    ed._on_key(key_event("Ctrl+Entrée"))
    assert (0, 50) in _notes(win) and win._player._current_offset() == 0
    assert ed._events[ed._midi_editor._cur_idx]["pad"] == 50


def test_shift_enter_inserts_then_moves(ed, win, monkeypatch):
    _vk_focus(ed, monkeypatch)
    ed._vk_note = 50
    ed._on_key(key_event("Shift+Entrée"))
    assert (0, 50) in _notes(win) and win._player._current_offset() > 0


@pytest.mark.parametrize("ctrl, shift, expected", [
    (False, False, "dialog"), (True, False, ("ins", False)), (False, True, ("ins", True))])
def test_row_activated_reads_the_modifiers(ed, monkeypatch, ctrl, shift, expected):
    calls = []
    monkeypatch.setattr(ed, "_quick_insert", lambda adv: calls.append(("ins", adv)))
    monkeypatch.setattr(ed, "_insert_dialog", lambda follow=False: calls.append(
        "dialog" if follow else "sans suivre"))
    monkeypatch.setattr(wx, "GetKeyState", lambda k: (k == wx.WXK_CONTROL and ctrl)
                        or (k == wx.WXK_SHIFT and shift))
    ed._vk_lb.ProcessEvent(wx.CommandEvent(wx.wxEVT_LISTBOX_DCLICK, ed._vk_lb.GetId()))
    assert calls == [expected]


def test_ctrl_shift_enter_does_nothing(ed, win, monkeypatch):
    _vk_focus(ed, monkeypatch)
    before = _notes(win)
    ed._vk_enter(True, True)
    assert _notes(win) == before and FakeInsertDialog.made == []


def test_enter_on_the_event_list_still_edits_the_line(ed, monkeypatch):
    _vk_focus(ed, monkeypatch, on=False)
    edited = []
    monkeypatch.setattr(ed, "_edit_note_dialog", lambda: edited.append(1))
    ed._on_key(key_event("Entrée"))
    assert edited == [1] and FakeInsertDialog.made == []


def test_ctrl_shift_n_keeps_the_cursor(ed, win, monkeypatch):
    _vk_focus(ed, monkeypatch, on=False)
    ed._navigate_to(2)
    ed._on_key(key_event("Ctrl+Shift+N"))
    assert (20, 40) in _notes(win) and ed._midi_editor._cur_idx == 2


# ---------------------------------------------------------------------------
# Numpad 0
# ---------------------------------------------------------------------------

def _np0(e, key=wx.WXK_NUMPAD0, **kw):
    e._on_key(FakeEvent(key=key, **kw))


def test_numpad0_plays_the_chord_without_moving(ed):
    ed._navigate_to(1)
    ed._group_entry = True
    _np0(ed)
    assert sorted(ed.played) == [7, 60, 64] and ed._midi_editor._cur_idx == 1


def test_numpad0_plays_the_single_note(ed):
    ed._navigate_to(2)
    ed._group_entry = False
    _np0(ed)
    assert ed.played == [64] and ed._midi_editor._cur_idx == 2


def test_numpad0_plays_the_selection(ed):
    ed._navigate_to(0)
    ed._selected_indices = {1, 3}
    _np0(ed)
    assert ed.played == [60, 62] and ed._midi_editor._cur_idx == 0


def test_numpad0_plays_only_the_selected_notes(ed):
    """Mode Tous : la ligne Tempo sélectionnée n'est pas jouée."""
    ed._on_key(key_event("Ctrl+2"))
    assert ed._events[0]["type"] == "tempo"
    ed._selected_indices = {0, 2}
    _np0(ed)
    assert ed.played == [ed._events[2]["pad"]]


def test_numpad0_with_num_lock_off(ed):
    ed._navigate_to(2)
    ed._group_entry = False
    _np0(ed, key=wx.WXK_NUMPAD_INSERT)
    assert ed.played == [64]


def test_numpad0_empty_list_beeps(ed, win, monkeypatch):
    bells = []
    monkeypatch.setattr(wx, "Bell", lambda: bells.append(1))
    win._player._pattern._tape[0] = []
    ed._refresh()
    _np0(ed)
    assert bells == [1] and ed.played == []


def test_ctrl_numpad0_is_not_play(ed):
    ed._navigate_to(2)
    _np0(ed, ctrl=True)
    assert ed.played == []
