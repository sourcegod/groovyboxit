#python3
"""
    File: tests/test_insert_event.py
    Tests — Insertion > Insérer un événement… (Phase 9 étape 26c1, tests de
    l'avenant 26b4, docs/DESIGN.md § Avenant 26b4) :
    - MidiEditor.insert_cc / insert_bend / insert_pgm (bornes, refus hors du
      pattern, event_idx) ;
    - InsertEventDialog seul : valeurs de départ, champs grisés selon le
      type, ordre de Tab, libellés à gauche des champs, position (champ ou
      Bar / Beat / Tick), refus d'une position ou d'une durée invalide, noms
      des kits au canal 10 ;
    - vraie fenêtre principale : Ctrl+Shift+E, piste de kit (pads, durée
      grisée), canal de la piste, un Undo, Annuler, dernières valeurs,
      refus (Master, audio, gelée, enregistrement), piste Banque ;
    - vrai éditeur MIDI : dialogue posé sur l'éditeur, curseur sur
      l'événement inséré, compléments d'annonce, note du clavier virtuel ;
    - menus (Insertion, Traitement > Midi) ; curseur posé après
      MODE_CURSOR_MS à Ctrl+1 / Ctrl+2 (essai de 26b4) ; banque SFZ 0-127.
    Date: Sun, 20/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import ui.mw_insert_event as mw_insert_event
from midi.midi_editor import MidiEditor
from pattern import ETYPE_BEND, ETYPE_CC, ETYPE_GRID, ETYPE_PATCH, ETYPE_PGM, Pattern
from ui import menu_bar
from ui.dialogs_insert_event import BEND, CC, NOTE, PGM, TYPES, InsertEventDialog
from ui.gtk_listbox import cursor_row
from test_add_tracks_window import _main_window, win, _key as _main_key   # noqa: F401
from test_midi_editor_lists import ed, FakeCall, _key, _all_mode, _cur   # noqa: F401

GTK = "__WXGTK__" in wx.PlatformInfo


@pytest.fixture(autouse=True)
def _no_message_box(monkeypatch):
    """Jamais de vraie boîte de message (bloquerait le passage) : notée."""
    shown = []
    monkeypatch.setattr(wx, "MessageBox", lambda m, *a, **k: shown.append(m))
    return shown


@pytest.fixture(autouse=True)
def _fresh_session(request, monkeypatch):
    """Fenêtre principale partagée entre les tests : dernières valeurs
    insérées remises à zéro, piste 1 jouée comme une piste de kit à pads,
    canal 1 (le nouveau projet joue des notes de kit au canal 10)."""
    if "win" in request.fixturenames:
        w = request.getfixturevalue("win")
        monkeypatch.setattr(w, "_insert_event_last", None)
        monkeypatch.setattr(w, "_insert_event_note_kind",
                            lambda t: (ETYPE_GRID, [f"Pad {p + 1}" for p in range(16)]))
        monkeypatch.setattr(w._router, "track_channel_now", lambda t: 0)


# ----------------------------------------------------------------------
# MidiEditor.insert_cc / insert_bend / insert_pgm
# ----------------------------------------------------------------------

def _pattern():
    p = Pattern()
    p.resize(2, 16)
    return p


def test_insert_cc_bend_pgm_in_the_tape():
    me, p = MidiEditor(), _pattern()
    cc = me.insert_cc(p, 0, 1, 3, 7, 90, channel=4)
    assert cc == {"type": "cc", "etype": ETYPE_CC, "track": 0, "bar": 1, "step": 3,
                  "offset": p._bar_step_to_time(1, 3), "channel": 4, "event_idx": 0,
                  "cc_num": 7, "value": 90}
    bend = me.insert_bend(p, 0, 1, 3, -300, channel=4)
    pgm = me.insert_pgm(p, 0, 1, 3, 25, channel=9)
    assert (bend["type"], bend["value"], bend["event_idx"]) == ("bend", -300, 1)
    assert (pgm["type"], pgm["program"], pgm["event_idx"], pgm["channel"]) == ("pgm", 25, 2, 9)
    assert [(e.etype, e.channel, e.payload) for e in p._tape[0]] == [
        (ETYPE_CC, 4, {"cc_num": 7, "value": 90}), (ETYPE_BEND, 4, {"value": -300}),
        (ETYPE_PGM, 9, {"program": 25})]


def test_insert_values_and_channel_are_clamped():
    me, p = MidiEditor(), _pattern()
    assert me.insert_cc(p, 0, 0, 0, 200, -5, channel=20)["cc_num"] == 127
    assert p._tape[0][-1].payload == {"cc_num": 127, "value": 0} and p._tape[0][-1].channel == 15
    assert me.insert_cc(p, 0, 0, 0, -1, 300)["cc_num"] == 0
    assert p._tape[0][-1].payload["value"] == 127
    assert me.insert_bend(p, 0, 0, 0, 9000)["value"] == 8191
    assert me.insert_bend(p, 0, 0, 0, -9000)["value"] == -8192
    assert me.insert_pgm(p, 0, 0, 0, 128)["program"] == 127
    assert me.insert_pgm(p, 0, 0, 0, -1, channel=-3)["channel"] == 0


@pytest.mark.parametrize("track, bar, step", [(-1, 0, 0), (99, 0, 0), (0, -1, 0), (0, 2, 0),
                                              (0, 0, -1), (0, 0, 16)])
def test_insert_out_of_the_pattern_refused(track, bar, step):
    me, p = MidiEditor(), _pattern()
    assert me.insert_cc(p, track, bar, step, 7, 1) is None
    assert me.insert_bend(p, track, bar, step, 1) is None
    assert me.insert_pgm(p, track, bar, step, 1) is None
    assert all(not events for events in p._tape)


# ----------------------------------------------------------------------
# Le dialogue seul
# ----------------------------------------------------------------------

NOTES = [f"{n:3d}  N{n}" for n in range(128)]


@pytest.fixture
def dlg():
    frame = wx.Frame(None)
    d = InsertEventDialog(frame, 4, 4, 16, 21, NOTES)
    yield d
    d.Destroy()
    frame.Destroy()


def _dialog(**kw):
    frame = wx.Frame(None)
    args = dict(num_bars=4, num_beats=4, num_steps=16, cur_step=0, note_choices=NOTES)
    args.update(kw)
    return frame, InsertEventDialog(frame, **args)


def _type(d, kind):
    d._type_lb.SetSelection([k for k, _l in TYPES].index(kind))
    d._update_enabled()


def test_types_in_order():
    assert [label for _k, label in TYPES] == ["Note", "Contrôleur (CC)", "Pitch Bend",
                                              "Program Change"]


def test_first_use_defaults(dlg):
    assert dlg.GetTitle() == "Insérer un événement"
    assert dlg.get_values() == {"type": NOTE, "note": 60, "vel": 100, "dur_steps": 1,
                                "cc_num": 7, "cc_value": 100, "bend": 0, "program": 0,
                                "channel": 0, "pos": 21}
    assert dlg._pos_txt.GetValue() == "2:2:2" and dlg._dur_txt.GetValue() == "0:0:1"
    assert wx.Window.FindFocus() in (dlg._type_lb, None)      # focus : le type


def test_given_values_shown():
    values = {"type": PGM, "note": 64, "vel": 80, "dur_steps": 20, "cc_num": 10,
              "cc_value": 3, "bend": -50, "program": 25, "channel": 9}
    frame, d = _dialog(cur_step=63, values=values)
    try:
        assert d.get_values() == {**values, "pos": 63}
        assert d._dur_txt.GetValue() == "1:1:0"               # 16 + 4 pas
        assert d._pgm_lb.GetString(25) == "25 - TR-808 Kit"   # canal 10 : kits
        assert d._chan_sp.GetValue() == 10
    finally:
        d.Destroy()
        frame.Destroy()


@pytest.mark.parametrize("kind, enabled", [
    (NOTE, {"_note_lb", "_vel_sp", "_dur_txt"}),
    (CC, {"_cc_lb", "_cc_sp"}),
    (BEND, {"_bend_sp"}),
    (PGM, {"_pgm_lb"}),
])
def test_fields_of_the_other_types_greyed(dlg, kind, enabled):
    _type(dlg, kind)
    fields = ("_note_lb", "_vel_sp", "_dur_txt", "_cc_lb", "_cc_sp", "_bend_sp", "_pgm_lb")
    assert {f for f in fields if getattr(dlg, f).IsEnabled()} == enabled
    for always in (dlg._type_lb, dlg._chan_sp, dlg._bar_sp, dlg._pos_txt):
        assert always.IsEnabled()
    assert dlg.get_values()["type"] == kind


def test_type_change_by_the_list_event(dlg):
    dlg._type_lb.SetSelection(1)
    dlg._on_type(wx.CommandEvent())
    assert dlg._cc_lb.IsEnabled() and not dlg._note_lb.IsEnabled()


def test_grid_note_duration_stays_greyed():
    frame, d = _dialog(note_label="Pad", with_dur=False, note_choices=["a", "b"])
    try:
        assert d._note_lb.IsEnabled() and not d._dur_txt.IsEnabled()
        assert d._labels[d._note_lb].GetLabel() == "Pad :"
        assert d.get_values()["note"] == 1                    # borné aux pads
        d._dur_txt.SetValue("x")
        assert d._validate()                                  # durée grisée : pas lue
        assert d.get_values()["dur_steps"] == 1
    finally:
        d.Destroy()
        frame.Destroy()


def test_tab_order(dlg):
    order = [w for w in dlg.GetChildren() if not isinstance(w, wx.StaticText)]
    names = [w.GetLabel() if isinstance(w, wx.Button) else w.GetName() for w in order]
    assert names == ["Type d'événement", "Note", "Vélocité", "Durée (mes:batt:tck)",
                     "Contrôleur", "Valeur du CC (0..127)", "Pitch Bend (-8192..8191)",
                     "Program", "Canal (1..16)", "Bar", "Beat", "Tick",
                     "Position (bar:batt:tck)", "Annuler", "Ok"]   # 27b1


def test_each_label_just_before_its_field(dlg):
    """wxGTK relie un libellé au champ qui le suit (nom lu par Orca, 26b4)."""
    children = list(dlg.GetChildren())
    for field, label in dlg._labels.items():
        assert children[children.index(field) - 1] is label
        assert label.GetLabel() == field.GetName() + " :"


def test_field_labels_on_the_left_lists_above(dlg):
    for field, label in dlg._labels.items():
        lp, fp = label.GetPosition(), field.GetPosition()
        if isinstance(field, wx.ListBox):
            assert lp.y < fp.y, field.GetName()
        else:
            assert lp.x < fp.x and abs(lp.y - fp.y) < 20, field.GetName()


def test_cc_and_program_lists_named(dlg):
    assert dlg._cc_lb.GetString(7) == "7 - Channel Volume"
    assert dlg._pgm_lb.GetString(0) == "0 - Acoustic Grand Piano"
    assert dlg._pgm_lb.GetCount() == dlg._cc_lb.GetCount() == 128


def test_channel_10_kits_and_back(dlg):
    dlg._pgm_lb.SetSelection(25)
    dlg._chan_sp.SetValue(10)
    dlg._on_channel(wx.CommandEvent())
    assert dlg._pgm_lb.GetString(25) == "25 - TR-808 Kit" and dlg._pgm_lb.GetSelection() == 25
    assert dlg._pgm_lb.GetString(1) == "1"                    # kit sans nom
    dlg._chan_sp.SetValue(11)
    dlg._on_channel(wx.CommandEvent())
    assert dlg._pgm_lb.GetString(25) == "25 - Acoustic Guitar (steel)"
    assert dlg._pgm_lb.GetSelection() == 25
    assert dlg.get_values()["channel"] == 10


def test_channel_without_kit_change_keeps_the_list(dlg, monkeypatch):
    sets = []
    monkeypatch.setattr(dlg._pgm_lb, "Set", sets.append)
    dlg._chan_sp.SetValue(3)
    dlg._on_channel(wx.CommandEvent())
    assert sets == []


def test_position_from_the_spins(dlg):
    dlg._bar_sp.SetValue(3)
    dlg._beat_sp.SetValue(4)
    dlg._tick_sp.SetValue(2)
    dlg._on_pos_spin(wx.CommandEvent())
    assert dlg._pos_txt.GetValue() == "3:4:2" and dlg.get_position() == 2 * 16 + 3 * 4 + 1


def test_position_typed_in_the_field_wins(dlg):
    dlg._pos_txt.SetValue("4:1:3")
    assert dlg.get_position() == 3 * 16 + 2
    dlg._on_pos_leave(wx.FocusEvent())
    assert [sp.GetValue() for sp in (dlg._bar_sp, dlg._beat_sp, dlg._tick_sp)] == [4, 1, 3]


@pytest.mark.parametrize("text", ["5:1:1", "0:1:1", "1:5:1", "1:0:1", "1:1:5", "1:1:0",
                                  "1:1", "a:b:c", "", "1:1:1:1"])
def test_invalid_position(dlg, text):
    dlg._pos_txt.SetValue(text)
    assert dlg.get_position() is None


def test_invalid_position_field_left_alone(dlg):
    dlg._pos_txt.SetValue("9:9:9")
    dlg._on_pos_leave(wx.FocusEvent())
    assert dlg._bar_sp.GetValue() == 2 and dlg._pos_txt.GetValue() == "9:9:9"


@pytest.mark.parametrize("text, steps", [("0:0:1", 1), ("0:1:0", 4), ("1:0:0", 16),
                                         ("2:3:1", 45), ("0:0:0", None), ("0:-1:5", None),
                                         ("1:0", None), ("x", None)])
def test_duration(dlg, text, steps):
    dlg._dur_txt.SetValue(text)
    assert dlg.get_dur_steps() == steps


@pytest.fixture
def refusals(dlg, monkeypatch):
    msgs, bells, ended = [], [], []
    monkeypatch.setattr(wx, "MessageBox", lambda m, *a: msgs.append(m))
    dlg._bell = lambda: bells.append(1)
    monkeypatch.setattr(dlg, "EndModal", ended.append)
    return msgs, bells, ended


def test_ok_with_a_bad_position_refused(dlg, refusals):
    msgs, bells, ended = refusals
    dlg._pos_txt.SetValue("9:1:1")
    dlg._on_ok()
    assert ended == [] and bells == [1] and msgs[0].startswith("Position invalide")


def test_ok_with_a_bad_duration_refused(dlg, refusals):
    msgs, bells, ended = refusals
    dlg._dur_txt.SetValue("0:0:0")
    dlg._on_ok()
    assert ended == [] and bells == [1] and msgs[0].startswith("Durée invalide")


def test_bad_duration_ignored_for_a_cc(dlg, refusals):
    _msgs, _bells, ended = refusals
    _type(dlg, CC)
    dlg._dur_txt.SetValue("0:0:0")
    dlg._on_ok()
    assert ended == [wx.ID_OK]


def test_ok_accepted(dlg, refusals):
    msgs, bells, ended = refusals
    dlg._on_ok()
    assert ended == [wx.ID_OK] and msgs == bells == []


@pytest.mark.skipif(not GTK, reason="curseur GTK")
def test_list_cursor_set_on_focus(dlg):
    dlg._cc_lb.SetSelection(74)
    event = wx.FocusEvent(wx.wxEVT_SET_FOCUS)
    event.SetEventObject(dlg._cc_lb)
    dlg._show_list_cursor(event)
    assert cursor_row(dlg._cc_lb) == 74


# ----------------------------------------------------------------------
# Vraie fenêtre principale
# ----------------------------------------------------------------------

class Seen:
    """ShowModal du vrai dialogue remplacé : act(dlg), puis Ok par _on_ok
    (vraie validation) ou code rendu tel quel."""

    def __init__(self, monkeypatch, act=None, code=wx.ID_OK):
        self.dialogs = []
        seen = self

        def show(dlg):
            seen.dialogs.append(dlg)
            seen.parent, seen.first = dlg.GetParent(), dlg.get_values()
            seen.note_label = dlg._labels[dlg._note_lb].GetLabel()
            seen.with_dur = dlg._with_dur
            if act is not None:
                act(dlg)
            if code != wx.ID_OK:
                return code
            ended = []
            dlg.EndModal = ended.append
            dlg._on_ok()
            return ended[0] if ended else wx.ID_CANCEL
        monkeypatch.setattr(InsertEventDialog, "ShowModal", show)


def _undos(win):
    return len(win._undo.history_list())


def _tape(win, etype, t=0):
    return [e for e in win._player._pattern._tape[t] if e.etype == etype]


def test_ctrl_shift_e_opens_it_in_the_main_window(win, monkeypatch):
    called = []
    monkeypatch.setattr(win, "_insert_event_dialog", lambda: called.append(1))
    _main_key(win, monkeypatch, ord('E'), ctrl=True, shift=True)
    assert called == [1]


def test_cc_inserted_on_the_track_channel(win, monkeypatch):
    monkeypatch.setattr(win._router, "track_channel_now", lambda t: 4 if t == 0 else 0)
    win._player._go_to_offset(5.0)
    seen = Seen(monkeypatch, lambda d: _type(d, CC))
    undos = _undos(win)
    new_ev = win._insert_event_dialog()
    assert seen.parent is win and seen.first["channel"] == 4 and seen.first["pos"] == 5
    assert [(e.channel, e.payload, e.time) for e in _tape(win, ETYPE_CC)] == \
        [(4, {"cc_num": 7, "value": 100}, 5)]
    assert new_ev["type"] == "cc" and _undos(win) == undos + 1
    assert win._undo.history_list()[0].title == "Insérer CC #7"
    assert win.statuses[-1] == "CC #7 Channel Volume inséré, valeur 100, 1:2:2"


def test_one_undo_takes_it_back(win, monkeypatch):
    Seen(monkeypatch, lambda d: _type(d, BEND))
    win._insert_event_dialog()
    assert len(_tape(win, ETYPE_BEND)) == 1
    win._undo_action()
    assert _tape(win, ETYPE_BEND) == []


def test_cancel_inserts_nothing(win, monkeypatch):
    Seen(monkeypatch, lambda d: _type(d, PGM), code=wx.ID_CANCEL)
    undos = _undos(win)
    assert win._insert_event_dialog() is None
    assert _tape(win, ETYPE_PGM) == [] and _undos(win) == undos
    assert win.statuses[-1] == "Insertion d'événement annulée"


@pytest.mark.parametrize("kind, said", [
    (BEND, "Pitch Bend inséré, valeur -300, 1:1:1"),
    (PGM, "Program Change inséré, 40 Violin, 1:1:1"),
])
def test_bend_and_program_announced(win, monkeypatch, kind, said):
    def act(d):
        _type(d, kind)
        d._bend_sp.SetValue(-300)
        d._pgm_lb.SetSelection(40)
    Seen(monkeypatch, act)
    win._insert_event_dialog()
    assert win.statuses[-1] == said
    assert win._undo.history_list()[0].title == \
        ("Insérer Pitch Bend" if kind == BEND else "Insérer Program Change")


def test_drum_program_named_on_channel_10(win, monkeypatch):
    def act(d):
        _type(d, PGM)
        d._chan_sp.SetValue(10)
        d._on_channel(wx.CommandEvent())
        d._pgm_lb.SetSelection(25)
    Seen(monkeypatch, act)
    win._insert_event_dialog()
    assert win.statuses[-1].startswith("Program Change inséré, 25 TR-808 Kit")
    assert _tape(win, ETYPE_PGM)[0].channel == 9


def test_kit_track_inserts_a_pad(win, monkeypatch):
    """Piste de kit à pads : pads, le dernier joué ; durée grisée."""
    win._player.last_played_pad = 3
    seen = Seen(monkeypatch)
    win._insert_event_dialog()
    assert seen.note_label == "Pad :" and seen.with_dur is False and seen.first["note"] == 3
    grid = _tape(win, ETYPE_GRID)
    assert len(grid) == 1 and grid[0].payload["pad"] == 3
    assert win.statuses[-1].startswith("Note ") and "vélocité 100" in win.statuses[-1]


def test_note_track_inserts_a_note_with_its_duration(win, monkeypatch):
    monkeypatch.setattr(win, "_insert_event_note_kind",
                        lambda t: (ETYPE_PATCH, [str(n) for n in range(128)]))

    def act(d):
        d._note_lb.SetSelection(64)
        d._vel_sp.SetValue(77)
        d._dur_txt.SetValue("0:1:0")
    seen = Seen(monkeypatch, act)
    win._insert_event_dialog()
    assert seen.note_label == "Note :" and seen.with_dur is True
    note = _tape(win, ETYPE_PATCH)[0]
    ms = win._player._pattern.ms_per_step_at(0)
    assert note.payload == {"note": 64, "vel": 77} and note.dur == round(4 * ms)
    assert win.statuses[-1] == "Note E4 insérée, vélocité 77, 1:1:1"


def test_last_values_proposed_again(win, monkeypatch):
    def act(d):
        _type(d, CC)
        d._cc_lb.SetSelection(10)
        d._cc_sp.SetValue(33)
    Seen(monkeypatch, act)
    win._insert_event_dialog()
    seen = Seen(monkeypatch, code=wx.ID_CANCEL)
    win._insert_event_dialog()
    assert (seen.first["type"], seen.first["cc_num"], seen.first["cc_value"]) == (CC, 10, 33)


def test_pad_not_kept_as_a_note(win, monkeypatch):
    """Pad d'une piste de kit : pas repris comme note ailleurs."""
    win._player.last_played_pad = 5
    Seen(monkeypatch)
    win._insert_event_dialog()
    assert "note" not in win._insert_event_last and "dur_steps" not in win._insert_event_last


def test_bank_synced_after_a_cc_not_after_a_note(win, monkeypatch):
    synced = []
    monkeypatch.setattr(mw_insert_event, "sync_bank_after_edit",
                        lambda main, ev: synced.append(ev["type"]))
    Seen(monkeypatch, lambda d: _type(d, PGM))
    win._insert_event_dialog()
    Seen(monkeypatch, lambda d: _type(d, NOTE))
    win._insert_event_dialog()
    assert synced == ["pgm"] and len(_tape(win, ETYPE_GRID)) == 1


def test_out_of_the_pattern_pops_the_undo(win, monkeypatch):
    monkeypatch.setattr(MidiEditor, "insert_cc", lambda *a, **k: None)
    Seen(monkeypatch, lambda d: _type(d, CC))
    undos = _undos(win)
    assert win._insert_event_dialog() is None
    assert _undos(win) == undos
    assert win.statuses[-1] == "Insertion d'événement annulée (hors limites)"


def _refused(win, monkeypatch, said):
    opened = []
    monkeypatch.setattr(InsertEventDialog, "ShowModal", lambda d: opened.append(d))
    undos = _undos(win)
    assert win._insert_event_dialog() is None
    assert opened == [] and _undos(win) == undos
    assert win.statuses[-1] == said


def test_refused_on_the_master_line(win, monkeypatch):
    monkeypatch.setattr(win, "_on_master_line", lambda: True)
    _refused(win, monkeypatch, "Master : sans objet")
    assert win.beeps


def test_master_line_ignored_from_the_editor(win, monkeypatch):
    monkeypatch.setattr(win, "_on_master_line", lambda: True)
    seen = Seen(monkeypatch, code=wx.ID_CANCEL)
    frame = wx.Frame(None)
    try:
        win._insert_event_dialog(parent=frame, status=win.statuses.append)
    finally:
        frame.Destroy()
    assert len(seen.dialogs) == 1


def test_refused_on_an_audio_track(win, monkeypatch):
    monkeypatch.setattr(win._router, "_track_kinds",
                        ["audio"] + list(win._router._track_kinds[1:]))
    _refused(win, monkeypatch, "Insertion d'événement impossible sur une piste audio")
    assert win.beeps


def test_refused_on_a_frozen_track(win, monkeypatch):
    monkeypatch.setattr(win, "_frozen_tracks", lambda tracks: [0])
    _refused(win, monkeypatch, "Insertion d'événement : piste 1 gelée")


def test_refused_while_recording(win, monkeypatch):
    win._player.recording = True
    _refused(win, monkeypatch, "Insertion d'événement : impossible pendant l'enregistrement")


# ----------------------------------------------------------------------
# Vrai éditeur MIDI
# ----------------------------------------------------------------------

def _editor_insert(ed, monkeypatch, act):
    seen = Seen(monkeypatch, act)
    _key(ed, "Ctrl+Shift+E")
    return seen


def test_editor_dialog_on_the_editor_cursor_on_the_event(ed, win, monkeypatch):
    _all_mode(ed)
    for kind in (CC, BEND, PGM, NOTE):
        def act(d, kind=kind):
            _type(d, kind)
            d._pos_txt.SetValue("1:2:3")
        seen = _editor_insert(ed, monkeypatch, act)
        assert seen.parent is ed
        cur = ed._events[_cur(ed)]
        assert cur["type"] == kind and cur["offset"] == 6
        assert not ed.statuses[-1].endswith(")")              # pas de complément
    assert win.statuses == [] or "inséré" not in win.statuses[-1]   # ligne d'état de l'éditeur


def test_editor_announce_on_its_status_line(ed, win, monkeypatch):
    _all_mode(ed)
    _editor_insert(ed, monkeypatch, lambda d: _type(d, CC))
    assert ed.statuses[-1].startswith("CC #7 Channel Volume inséré, valeur 100, ")


def test_cc_in_notes_mode_said_visible_in_all_events(ed, monkeypatch):
    cur = _cur(ed)
    _editor_insert(ed, monkeypatch, lambda d: _type(d, CC))
    assert ed.statuses[-1].endswith(" — visible en Tous les événements (Ctrl+2)")
    assert _cur(ed) == cur


def test_event_outside_the_limiters_in_the_list(ed, win, monkeypatch):
    """La liste montre tout le pattern, quels que soient les limiteurs
    (Phase 9 étape 29c1, essai) : un événement inséré hors des limiteurs y
    est, le curseur va dessus."""
    _all_mode(ed)
    win._track_editor._lim_left, win._track_editor._lim_right = 0, 3
    ed._refresh()

    def act(d):
        _type(d, BEND)
        d._pos_txt.SetValue("2:1:1")
    _editor_insert(ed, monkeypatch, act)
    assert "hors de la liste" not in ed.statuses[-1]
    assert ed._events[ed._midi_editor._cur_idx]["type"] == "bend"


def test_editor_proposes_the_virtual_keyboard_note(ed, win, monkeypatch):
    monkeypatch.setattr(win, "_insert_event_note_kind",
                        lambda t: (ETYPE_PATCH, [str(n) for n in range(128)]))
    ed._vk_note = 50
    ed._insert_last_vel = 64

    def act(d):
        _type(d, NOTE)
        d._vel_sp.SetValue(90)
    seen = _editor_insert(ed, monkeypatch, act)
    assert (seen.first["note"], seen.first["vel"]) == (50, 64)
    assert ed._insert_last_vel == 90


def test_editor_refused_on_an_audio_track(ed, win, monkeypatch):
    monkeypatch.setattr(win._router, "_track_kinds",
                        ["audio"] + list(win._router._track_kinds[1:]))
    monkeypatch.setattr(InsertEventDialog, "ShowModal", lambda d: pytest.fail("ouvert"))
    assert ed._insert_event_dialog() is None
    assert ed.statuses[-1] == "Insertion d'événement impossible sur une piste audio"


# ----------------------------------------------------------------------
# Ctrl+1 / Ctrl+2 : curseur posé après MODE_CURSOR_MS (essai de 26b4)
# ----------------------------------------------------------------------

def _mode_calls():
    return [c for c in FakeCall.made if c.fn.__name__ == "_show_mode_cursor"]


def test_mode_switch_cursor_later(ed):
    _key(ed, "Ctrl+2")
    calls = _mode_calls()
    assert len(calls) == 1 and calls[0].ms == ed.MODE_CURSOR_MS == 200
    assert calls[0].args == (ed.MODE_ALL,)


@pytest.mark.skipif(not GTK, reason="curseur GTK")
def test_mode_cursor_set_on_the_current_row(ed):
    _key(ed, "Ctrl+2")
    ed._midi_editor._cur_idx = 3
    _mode_calls()[0].fire()
    assert cursor_row(ed._event_lb) == 3 and ed._skip_listbox_announce is False


def test_mode_cursor_skipped_after_another_switch(ed, monkeypatch):
    _key(ed, "Ctrl+2")
    first = _mode_calls()[0]
    _key(ed, "Ctrl+1")
    moved = []
    monkeypatch.setattr("ui.mew_keymap.select_with_cursor", lambda *a: moved.append(a))
    first.fire()
    assert moved == []
    _mode_calls()[-1].fire()
    assert len(moved) == 1


def test_mode_cursor_skipped_without_events(ed, monkeypatch):
    _key(ed, "Ctrl+2")
    ed._events = []
    moved = []
    monkeypatch.setattr("ui.mew_keymap.select_with_cursor", lambda *a: moved.append(a))
    _mode_calls()[0].fire()
    assert moved == []


# ----------------------------------------------------------------------
# Menus et touches
# ----------------------------------------------------------------------

def _item(menu, text):
    for title, _l, items in menu_bar.MENUS:
        stack = list(items)
        while stack:
            it = stack.pop(0)
            if it is menu_bar.SEP:
                continue
            if isinstance(it, menu_bar.Submenu):
                stack[:0] = it.items
            elif it.text() == text:
                return title, it
    return None, None


def test_insertion_item_both_windows():
    title, it = _item(menu_bar.MENUS, "Insérer un événement…")
    assert title == "Insertion" and it.accel == "Ctrl+Shift+E" and it.call is None
    assert set(it.windows) == {menu_bar.MAIN, menu_bar.MIDI}


def test_generate_a_motif_in_treatment_midi():
    title, it = _item(menu_bar.MENUS, "Générer un motif sur une ligne…")
    assert title == "Traitement" and it.accel is None and it.call == "_gen_row_dialog"
    assert tuple(it.windows) == (menu_bar.MAIN,)
    assert all(i.accel != "Ctrl+Shift+E" for _t, i in
               [_item(menu_bar.MENUS, t) for t in ("Quantiser", "Quantiser avec dialogue…")])
