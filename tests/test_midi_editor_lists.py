#python3
"""
    File: tests/test_midi_editor_lists.py
    Éditeur MIDI, étape 25 (Phase 9 étape 25c1, tests de 25b1 à 25b4 ;
    docs/DESIGN.md § 25a1, Avenants 25b2, 25b3, 25b4), sur la vraie fenêtre
    principale et son vrai éditeur :
    - Insérer des mesures vides depuis l'éditeur (25b1) : piste de l'éditeur
      seule, dialogue posé sur l'éditeur, annonces (annulée, refus, compte
      rendu) sur sa ligne d'état, ligne Master de la principale ignorée,
      élément du menu Insertion ;
    - liste lue par Orca (25b2) : vrai curseur GTK tout de suite, ligne
      d'état après NAV_ANNOUNCE_MS sans autre mouvement, une seule fois,
      annulée à la fermeture ;
    - bips aux bornes (25b3) : Haut / Bas natifs (Tous les événements,
      clavier virtuel), premier / dernier groupe, bout de l'accord ;
    - Shift+flèches (25b3, modèle de l'utilisateur) : 1re frappe ou
      changement de sens sur la ligne du curseur sans bouger, sélection ou
      retrait ; même sens, le curseur avance ; groupes, notes de l'accord,
      événements ; sélection d'avant gardée ; suite oubliée (flèche sans
      Shift, sélection changée) ; limiteurs ; marque « * » (25b4) ;
    - Shift+Espace (25b3) ; Ctrl+1 / Ctrl+2 effacent la sélection et ses
      limiteurs (régression vue à l'essai de 25b3).
    Date: Sat, 19/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import time_insert
import ui.mew_navigation as mew_navigation
from menukeys.keys import key_event
from pattern import ETYPE_CC, ETYPE_PATCH, TapeEvent
from ui import menu_bar
from ui.gtk_listbox import cursor_row
from test_add_tracks_window import _main_window, win, _store          # noqa: F401
from test_insert_time_window import FakeDialog

pytestmark = pytest.mark.gui

GTK = "__WXGTK__" in wx.PlatformInfo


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


class ParentDialog(FakeDialog):
    """FakeDialog qui note sa fenêtre parente."""
    parents = []

    def __init__(self, parent, *args, **kw):
        ParentDialog.parents.append(parent)
        super().__init__(parent, *args, **kw)


def _note(time, note, dur=1):
    return TapeEvent(ETYPE_PATCH, dur=dur, payload={"note": note, "vel": 100}, time=time)


# piste 1 : accord de 3 notes au pas 0, une note aux pas 4 et 8, accord de
# 2 notes au pas 12 → indices 0-2, 3, 4, 5-6 en mode Notes
TAPE = [(0, 60), (0, 64), (0, 67), (4, 62), (8, 65), (12, 60), (12, 72)]


@pytest.fixture
def ed(win, monkeypatch):
    """Vrai éditeur MIDI de la vraie fenêtre, mode Notes, sur la piste 1 ;
    CallLater factice ; bips, ligne d'état et notes jouées notés."""
    win._resize_live_pattern(4, 16)
    live = win._player._pattern
    live._tape[0] = [_note(t, n) for t, n in TAPE]
    live._tape[1] = [_note(20, 50)]
    _store(win).copy_from(live)
    te = win._track_editor
    te._lim_left = te._lim_right = None
    monkeypatch.setattr(FakeCall, "made", [])
    monkeypatch.setattr(mew_navigation.wx, "CallLater", FakeCall)
    bells = []
    monkeypatch.setattr(wx, "Bell", lambda: bells.append(1))
    win._midi_editor_view_mode = 0
    win._open_midi_editor_window()
    e = win._midi_editor_window
    e.statuses, e.bells, e.played = [], bells, []
    monkeypatch.setattr(e, "_set_status", e.statuses.append)
    monkeypatch.setattr(e, "_play_group_at", lambda i: e.played.append(("group", i)))
    monkeypatch.setattr(e, "_play_single_at", lambda i: e.played.append(("note", i)))
    e._navigate_to(0)
    e._group_entry = False
    yield e
    e._announce_cancel()
    e.Destroy()
    win._midi_editor_window = None    # sinon la fixture suivante reprend un éditeur détruit
    win._midi_editor_view_mode = 0


def _key(e, accel):
    evt = key_event(accel)
    e._on_key(evt)
    return evt


def _cur(e):
    return e._midi_editor._cur_idx


def _sel(e):
    return sorted(e._selected_indices)


def _pending(e):
    return [c for c in FakeCall.made if not c.stopped]


def _all_mode(e):
    _key(e, "Ctrl+2")
    for call in [c for c in FakeCall.made if c.fn == e._show_mode_cursor]:
        call.fire()                                # curseur différé du mode (26b4)
        FakeCall.made.remove(call)
    e._navigate_to(0)
    e.statuses.clear()


# ----------------------------------------------------------------------
# Insérer des mesures vides depuis l'éditeur (25b1)
# ----------------------------------------------------------------------

@pytest.fixture
def ins(ed, win, monkeypatch):
    monkeypatch.setattr(win, "_insert_time_dialog_factory", ParentDialog)
    monkeypatch.setattr(ParentDialog, "parents", [])
    monkeypatch.setattr(FakeDialog, "seen", [])
    monkeypatch.setattr(FakeDialog, "answer", {})
    win.statuses.clear()
    return ed


def _times(pat, t):
    return [ev.time for ev in pat._tape[t]]


def test_insert_on_the_editor_track_only(ins, win):
    win._track_editor._sel_tracks = {0, 1}              # sélection de la principale ignorée
    assert ins._insert_time_dialog() is True
    for pat in (win._player._pattern, _store(win)):
        assert _times(pat, 0) == [0, 0, 0, 4, 8, 12, 12]   # avant le pas 16
        assert _times(pat, 1) == [20]                       # piste non visée
        assert pat._num_bars == 6
    assert ins.statuses[-1].startswith("2 mesures vides insérées à 2:1:1 : piste 1")
    assert win.statuses == [] and ParentDialog.parents == [ins]


def test_insert_shifts_the_editor_list(ins, win):
    win._player._pattern._tape[0].append(_note(20, 55))
    ins._refresh()
    assert ins._insert_time_dialog() is True
    assert max(e["offset"] for e in ins._events) == 52


def test_cancel_said_in_the_editor(ins, win):
    FakeDialog.answer = {"ok": False}
    assert ins._insert_time_dialog() is False
    assert ins.statuses == ["Insertion de mesures vides annulée"] and win.statuses == []


def test_refused_while_recording_in_the_editor(ins, win):
    win._player.recording = True
    assert ins._insert_time_dialog() is False and FakeDialog.seen == []
    assert ins.statuses == ["Insertion de mesures vides : impossible pendant l'enregistrement"]
    assert win.statuses == []


def test_refused_frozen_track_in_the_editor(ins, win, monkeypatch):
    monkeypatch.setattr(win, "_frozen_tracks", lambda tracks: list(tracks))
    assert ins._insert_time_dialog() is False
    assert ins.statuses == ["Insertion de mesures vides : piste 1 gelée"]
    assert win.statuses == []


def test_master_line_of_the_main_window_ignored(ins, win, monkeypatch):
    monkeypatch.setattr(win, "_on_master_line", lambda: True)
    assert ins._insert_time_dialog() is True
    assert win.statuses == []


def test_menu_item_runs_in_the_editor(ins, win):
    FakeDialog.answer = {"ok": False}
    item = [i for i in win._menu_items.values() if i.text() == "Insérer des mesures vides…"][0]
    menu_bar.run(ins, item)
    assert ParentDialog.parents == [ins]
    assert ins.statuses == ["Insertion de mesures vides annulée"]


# ----------------------------------------------------------------------
# Liste lue par Orca : annonce différée, vrai curseur (25b2)
# ----------------------------------------------------------------------

def test_move_puts_the_cursor_now_and_the_status_later(ed):
    _key(ed, "Droite")
    assert _cur(ed) == 3 and ed.played == [("group", 3)]
    if GTK:
        assert cursor_row(ed._event_lb) == 3
    assert ed.statuses == []                            # rien d'autre pendant le défilement
    (call,) = _pending(ed)
    assert call.ms == mew_navigation.NAV_ANNOUNCE_MS == 250   # comme la liste des pistes (24d4)
    call.fire()
    assert len(ed.statuses) == 1 and ed.statuses[0].startswith("1:2:1  (")


def test_only_the_last_move_is_said(ed):
    _key(ed, "Droite")
    _key(ed, "Droite")
    _key(ed, "Droite")
    assert len(FakeCall.made) == 3 and len(_pending(ed)) == 1
    _pending(ed)[0].fire()
    assert len(ed.statuses) == 1 and ed.statuses[0].startswith("1:4:1  2 notes")


def test_close_cancels_the_pending_announce(ed, win):
    _key(ed, "Droite")
    call = _pending(ed)[0]
    ed._on_close(wx.CloseEvent(wx.wxEVT_CLOSE_WINDOW))
    assert call.stopped and ed._announce_call is None
    win._midi_editor_window = ed                        # pour le démontage de la fixture


def test_native_move_in_all_events_is_said_later(ed):
    _all_mode(ed)
    ed._event_lb.SetSelection(2)
    ed._on_listbox_select(None)
    assert _cur(ed) == 2 and ed.played == [("note", 2)] and ed.statuses == []
    _pending(ed)[0].fire()
    assert len(ed.statuses) == 1


def test_programmatic_move_not_said_twice(ed):
    ed._navigate_to(4)
    assert ed._skip_listbox_announce is False and _pending(ed) == []


# ----------------------------------------------------------------------
# Bips aux bornes (25b3)
# ----------------------------------------------------------------------

def test_native_up_down_bell_at_the_ends_in_all_events(ed):
    _all_mode(ed)
    n = ed._event_lb.GetCount()
    evt = _key(ed, "Haut")
    assert ed.bells == [1] and not evt.GetSkipped()
    evt = _key(ed, "Bas")
    assert ed.bells == [1] and evt.GetSkipped()         # GTK descend lui-même
    ed._navigate_to(n - 1)
    evt = _key(ed, "Bas")
    assert ed.bells == [1, 1] and not evt.GetSkipped()


def test_virtual_keyboard_bell_at_the_ends(ed, monkeypatch):
    monkeypatch.setattr(ed._vk_lb, "HasFocus", lambda: True)
    ed._vk_lb.SetSelection(0)
    evt = _key(ed, "Haut")
    assert ed.bells == [1] and not evt.GetSkipped()
    ed._vk_lb.SetSelection(ed._vk_lb.GetCount() - 1)
    assert not _key(ed, "Bas").GetSkipped() and ed.bells == [1, 1]
    ed._vk_lb.SetSelection(3)
    assert _key(ed, "Bas").GetSkipped() and ed.bells == [1, 1]


def test_first_and_last_group_bell_with_their_message(ed):
    _key(ed, "Gauche")
    assert ed.bells == [1] and ed.statuses == ["Premier groupe"] and _cur(ed) == 0
    ed._navigate_to(5)
    _key(ed, "Droite")
    assert ed.bells == [1, 1] and ed.statuses[-1] == "Dernier groupe" and _cur(ed) == 5


def test_chord_ends_bell_without_replaying(ed):
    _key(ed, "Haut")                                    # première note de l'accord
    assert ed.bells == [1] and ed.played == [] and _cur(ed) == 0
    _key(ed, "Bas")
    _key(ed, "Bas")
    assert _cur(ed) == 2 and ed.played == [("note", 1), ("note", 2)]
    _key(ed, "Bas")                                     # dernière : bip, pas rejouée
    assert ed.bells == [1, 1] and ed.played == [("note", 1), ("note", 2)] and _cur(ed) == 2


def test_empty_list_bells(ed, win):
    win._player._pattern._tape[0] = []
    ed._refresh()
    for accel in ("Shift+Droite", "Shift+Bas", "Shift+Espace"):
        _key(ed, accel)
    assert ed.bells == [1, 1, 1] and _sel(ed) == []


# ----------------------------------------------------------------------
# Shift+flèches (25b3) : groupes, notes, événements
# ----------------------------------------------------------------------

def test_groups_forward_then_back(ed):
    _key(ed, "Shift+Droite")                            # sans bouger : le groupe du curseur
    assert _sel(ed) == [0, 1, 2] and _cur(ed) == 0 and ed.played == [("group", 0)]
    _key(ed, "Shift+Droite")
    _key(ed, "Shift+Droite")
    assert _sel(ed) == [0, 1, 2, 3, 4] and _cur(ed) == 4
    _key(ed, "Shift+Gauche")                            # sens changé : retiré sur place
    assert _sel(ed) == [0, 1, 2, 3] and _cur(ed) == 4
    _key(ed, "Shift+Gauche")
    assert _sel(ed) == [0, 1, 2] and _cur(ed) == 3
    _key(ed, "Shift+Gauche")
    assert _sel(ed) == [] and _cur(ed) == 0 and ed.bells == []


def test_groups_bell_at_the_end(ed):
    ed._navigate_to(5)
    _key(ed, "Shift+Droite")
    assert _sel(ed) == [5, 6]
    _key(ed, "Shift+Droite")
    assert ed.bells == [1] and _sel(ed) == [5, 6] and _cur(ed) == 5


def test_group_announce_and_chord_entry(ed):
    _key(ed, "Shift+Droite")
    assert ed._group_entry is True
    _pending(ed)[0].fire()
    assert ed.statuses == ["1:1:1  3 notes  [3 sél.]"]


def test_notes_of_the_chord(ed):
    _key(ed, "Shift+Bas")
    assert _sel(ed) == [0] and _cur(ed) == 0 and ed.played == [("note", 0)]
    _key(ed, "Shift+Bas")
    _key(ed, "Shift+Bas")
    assert _sel(ed) == [0, 1, 2] and _cur(ed) == 2
    _key(ed, "Shift+Bas")                               # bout de l'accord
    assert ed.bells == [1] and _sel(ed) == [0, 1, 2]
    _key(ed, "Shift+Haut")                              # sens changé
    assert _sel(ed) == [0, 1] and _cur(ed) == 2
    _key(ed, "Shift+Haut")
    assert _sel(ed) == [0] and _cur(ed) == 1
    _pending(ed)[0].fire()
    assert ed.statuses[-1].endswith("[1 sél.]")


def test_notes_stay_in_the_chord(ed):
    ed._navigate_to(3)                                  # note seule
    _key(ed, "Shift+Bas")
    _key(ed, "Shift+Bas")
    assert _sel(ed) == [3] and ed.bells == [1]


def test_events_in_all_events_user_scenario(ed):
    _all_mode(ed)
    ed._navigate_to(1)
    for _ in range(3):
        _key(ed, "Shift+Bas")
    assert _sel(ed) == [1, 2, 3] and _cur(ed) == 3
    _key(ed, "Shift+Haut")                              # la 4e retirée, sans bouger
    assert _sel(ed) == [1, 2] and _cur(ed) == 3
    _key(ed, "Shift+Haut")
    assert _sel(ed) == [1] and _cur(ed) == 2
    _key(ed, "Shift+Haut")
    assert _sel(ed) == [] and _cur(ed) == 1
    assert ed.played == [("note", i) for i in (1, 2, 3, 3, 2, 1)]


def test_events_bell_at_the_ends(ed):
    _all_mode(ed)
    _key(ed, "Shift+Haut")
    _key(ed, "Shift+Haut")
    assert ed.bells == [1] and _sel(ed) == [0] and _cur(ed) == 0


def test_change_of_sense_at_the_end_does_not_bell(ed):
    _all_mode(ed)
    _key(ed, "Shift+Haut")
    _key(ed, "Shift+Bas")                               # sens changé : retrait sur place
    assert ed.bells == [] and _sel(ed) == [] and _cur(ed) == 0


def test_start_on_a_selected_line_removes(ed):
    _all_mode(ed)
    ed._apply_selection({1, 2, 5}, 1)
    _key(ed, "Shift+Bas")
    assert _sel(ed) == [2, 5] and _cur(ed) == 1
    _key(ed, "Shift+Bas")
    assert _sel(ed) == [5] and _cur(ed) == 2            # 5, d'avant, gardée
    _key(ed, "Shift+Bas")
    assert _sel(ed) == [5] and _cur(ed) == 3            # déjà libre : reste libre


def test_selection_made_before_is_kept(ed):
    _all_mode(ed)
    ed._apply_selection({5}, 0)
    _key(ed, "Shift+Bas")
    _key(ed, "Shift+Bas")
    assert _sel(ed) == [0, 1, 5]


def test_plain_arrow_forgets_the_suite(ed):
    _all_mode(ed)
    _key(ed, "Shift+Bas")
    _key(ed, "Shift+Bas")                               # 0, 1 ; curseur sur 1
    _key(ed, "Bas")                                     # natif (Skip) : suite oubliée
    assert ed._sel_anchor is None
    ed._navigate_to(1)
    _key(ed, "Shift+Bas")                               # nouvelle suite : 1 retirée
    assert _sel(ed) == [0] and _cur(ed) == 1


def test_suite_forgotten_when_the_selection_changed(ed):
    _all_mode(ed)
    _key(ed, "Shift+Bas")
    _key(ed, "Shift+Bas")                               # 0, 1 ; curseur sur 1, sens Bas
    _key(ed, "Ctrl+A")
    _key(ed, "Shift+Bas")                               # nouvelle suite sur 1 : retrait
    assert 1 not in _sel(ed) and _cur(ed) == 1 and len(_sel(ed)) == len(ed._events) - 1


def test_suite_forgotten_when_the_cursor_moved(ed):
    _all_mode(ed)
    _key(ed, "Shift+Bas")                               # 0, sens Bas
    ed._navigate_to(4)                                  # autre déplacement (clic, Aller à…)
    _key(ed, "Shift+Bas")                               # nouvelle suite : 4, sans bouger
    assert _sel(ed) == [0, 4] and _cur(ed) == 4


def test_shift_space_announce_of_a_cc_in_all_events(ed, win):
    win._player._pattern._tape[0].append(
        TapeEvent(ETYPE_CC, payload={"cc_num": 1, "value": 90}, time=2))
    _all_mode(ed)
    row = next(i for i, e in enumerate(ed._events) if e["type"] == "cc")
    ed._navigate_to(row)
    _key(ed, "Shift+Espace")
    _pending(ed)[0].fire()
    assert ed.statuses[-1] == "Cc:90  1:1:3  [1 sél.]"


def test_suite_forgotten_when_the_kind_changed(ed):
    _key(ed, "Shift+Bas")                               # notes : 0
    _key(ed, "Shift+Droite")                            # groupes : nouvelle suite, groupe 0
    assert _sel(ed) == [0, 1, 2] and _cur(ed) == 0


def test_labels_marked_and_cursor_on_the_line(ed):
    _all_mode(ed)
    _key(ed, "Shift+Bas")
    _key(ed, "Shift+Bas")
    assert ed._event_lb.GetString(0).startswith("* ")
    assert ed._event_lb.GetString(1).startswith("* ")
    assert ed._event_lb.GetString(2).startswith("  ") and not ed._event_lb.GetString(2).startswith("* ")
    if GTK:
        assert cursor_row(ed._event_lb) == 1
    _key(ed, "Ctrl+1")
    ed._apply_selection({0}, 0)
    assert ed._event_lb.GetString(0).startswith("* ") and "[" not in ed._event_lb.GetString(0)[:3]


def test_selection_leaves_the_limiters(ed, win):
    """La sélection ne pose plus les limiteurs (Phase 9 étape 29c1, essai de
    l'utilisateur ; avant : ils suivaient son étendue)."""
    te = win._track_editor
    te._lim_left, te._lim_right = 8, 12
    _key(ed, "Shift+Droite")
    _key(ed, "Shift+Droite")
    assert _sel(ed) and (te._lim_left, te._lim_right) == (8, 12)
    _key(ed, "Shift+Gauche")
    _key(ed, "Shift+Gauche")
    assert _sel(ed) == [] and (te._lim_left, te._lim_right) == (8, 12)


# ----------------------------------------------------------------------
# Shift+Espace (25b3)
# ----------------------------------------------------------------------

def test_shift_space_toggles_the_cursor_line(ed, win, monkeypatch):
    transport = []
    monkeypatch.setattr(win._key_manager, "handle_transport",
                        lambda evt: transport.append(evt) or True)
    ed._navigate_to(1)
    _key(ed, "Shift+Espace")
    assert _sel(ed) == [1] and _cur(ed) == 1 and ed._sel_anchor is None
    assert ed._event_lb.GetString(1).startswith("* ") and transport == []
    _pending(ed)[0].fire()
    assert ed.statuses[-1].endswith("[1 sél.]")
    _key(ed, "Shift+Espace")
    assert _sel(ed) == [] and ed._event_lb.GetString(1).startswith("  ")


def test_shift_space_non_adjacent_lines(ed):
    _all_mode(ed)
    _key(ed, "Shift+Espace")
    ed._navigate_to(3)
    _key(ed, "Shift+Espace")
    ed._navigate_to(5)
    _key(ed, "Shift+Espace")
    assert _sel(ed) == [0, 3, 5]
    _pending(ed)[0].fire()
    assert ed.statuses[-1].endswith("[3 sél.]")


def test_shift_space_ends_the_suite(ed):
    _all_mode(ed)
    _key(ed, "Shift+Bas")
    _key(ed, "Shift+Bas")                               # 0, 1 ; curseur sur 1
    _key(ed, "Shift+Espace")                            # 1 retirée
    _key(ed, "Shift+Bas")                               # nouvelle suite : 1 reprise, sans bouger
    assert _sel(ed) == [0, 1] and _cur(ed) == 1


def test_shift_space_left_to_the_virtual_keyboard(ed, monkeypatch):
    monkeypatch.setattr(ed._vk_lb, "HasFocus", lambda: True)
    _key(ed, "Shift+Espace")
    assert _sel(ed) == []


def test_plain_space_still_plays(ed, win, monkeypatch):
    transport = []
    monkeypatch.setattr(win._key_manager, "handle_transport",
                        lambda evt: transport.append(evt.GetKeyCode()) or True)
    _key(ed, "Espace")
    assert transport == [wx.WXK_SPACE] and _sel(ed) == []


# ----------------------------------------------------------------------
# Ctrl+1 / Ctrl+2 : sélection et ses limiteurs effacés (25b3)
# ----------------------------------------------------------------------

def test_mode_switch_clears_the_selection_and_its_limiters(ed, win):
    _all_mode(ed)
    _key(ed, "Shift+Bas")
    _key(ed, "Shift+Bas")
    _key(ed, "Ctrl+1")
    te = win._track_editor
    assert _sel(ed) == [] and (te._lim_left, te._lim_right) == (None, None)
    assert len(ed._events) == len(TAPE) and ed._sel_anchor is None
    assert ed.statuses[-1] == "Mode : Notes de la piste courante, sélection effacée"
    _key(ed, "Shift+Droite")
    _key(ed, "Ctrl+2")
    assert _sel(ed) == [] and ed.statuses[-1] == "Mode : Tous les événements MIDI, sélection effacée"
    assert ed._view_mode == ed.MODE_ALL and win._midi_editor_view_mode == ed.MODE_ALL


def test_mode_switch_keeps_the_user_limiters(ed, win):
    te = win._track_editor
    te._lim_left, te._lim_right = 4, 8
    _key(ed, "Ctrl+2")
    assert (te._lim_left, te._lim_right) == (4, 8)
    assert ed.statuses[-1] == "Mode : Tous les événements MIDI"
    # la liste montre tout le pattern, quels que soient les limiteurs (29c1)
    assert {e["offset"] for e in ed._events if e["type"] == "note"} == {0, 4, 8, 12}
