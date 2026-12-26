#python3
"""
    File: tests/test_midi_editor_cut_window.py
    Tests de la Phase 9 étape 29c3 (tests de 29c1 et 29c2) : Couper avec silence
    (Ctrl+X), Couper sans silence (Ctrl+D), Effacer sans presse-papier
    (Ctrl+Suppr), Copier (Ctrl+C), Coller (Ctrl+V) et Coller par fusion
    (Shift+V) dans le vrai éditeur MIDI de la vraie fenêtre principale, par
    les vraies touches (docs/DESIGN.md § Phase 9 étape 29a1, Y1-Y11) :
    - lignes sélectionnées d'abord (même séparées, sans limiteurs), sinon la
      plage des limiteurs sur les pistes de l'éditeur (mode Notes : la
      courante ; mode Tous : les sélectionnées) ;
    - Ctrl+D sur une sélection : la plage qu'elle couvre, refusé si un
      événement non sélectionné y commence (entête de banque non comptée) ;
    - Coller au pas de la ligne du curseur, Ctrl+V remplace, Shift+V
      fusionne ; copie de la fenêtre principale ; Shift+V de la principale
      fusionne une copie de l'éditeur ;
    - refus (lecture, enregistrement, piste gelée sauf Ctrl+C, piste audio,
      lignes Tempo, presse-papier vide), bips, annonces, titres d'Undo,
      Undo ;
    - décisions de l'essai : Suppr sans sélection = la ligne du curseur
      seule, la sélection ne pose pas les limiteurs ;
    - rien à coller dans le pattern : la plage d'arrivée gardée (correctif
      de 29c2) ;
    - éléments du menu Edition de l'éditeur.
    Date: Wed, 23/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import ui.mew_navigation as mew_navigation
from menukeys.keys import key_event
from pattern import ETYPE_CC, ETYPE_PATCH, ETYPE_PGM, TapeEvent
from ui import menu_bar
from test_add_tracks_window import _main_window, win, _store, _key as _main_key  # noqa: F401
from test_menu_items import _find

pytestmark = pytest.mark.gui


def N(t, note=60):
    return TapeEvent(ETYPE_PATCH, dur=200, payload={"note": note, "vel": 100}, time=t)


def CC(t, value=90):
    return TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": value}, time=t)


class _NoCall:
    """CallLater factice : rien n'est différé dans ces tests."""
    def __init__(self, ms, fn, *args):
        pass

    def Stop(self):
        pass

    def IsRunning(self):
        return False


@pytest.fixture
def ed(win, monkeypatch):
    """Vrai éditeur MIDI, mode Tous les événements, 2 mesures de 16 pas.
    Piste 1 : notes aux pas 0, 4, 8, 12 et un CC au pas 5,5 ; piste 2 :
    notes aux pas 20 et 22. Sans limiteurs, presse-papiers vides."""
    win._resize_live_pattern(2, 16)
    live = win._player._pattern
    for t in range(win._router.num_tracks):
        live._tape[t] = []
    live._tape[0] = [N(0), N(4, 62), CC(5.5), N(8, 64), N(12, 65)]
    live._tape[1] = [N(20, 50), N(22, 51)]
    _store(win).copy_from(live)
    te = win._track_editor
    te._lim_left = te._lim_right = None
    te._clipboard = te._event_clipboard = None
    monkeypatch.setattr(mew_navigation.wx, "CallLater", _NoCall)
    win._midi_editor_view_mode = 1
    win._open_midi_editor_window()
    e = win._midi_editor_window
    e.statuses = []
    monkeypatch.setattr(e, "_set_status", e.statuses.append)
    yield e
    p = win._player
    p.playing = p.recording = False
    te._lim_left = te._lim_right = None
    te._clipboard = te._event_clipboard = None
    e.Destroy()
    win._midi_editor_window = None
    win._midi_editor_view_mode = 0


def _k(e, accel):
    e._on_key(key_event(accel))


def _row(e, offset, track=0, kind=None):
    return [i for i, x in enumerate(e._events) if x["offset"] == offset
            and x.get("track") == track and (kind is None or x["type"] == kind)][0]


def _select(e, *offsets, track=0):
    """Lignes sélectionnées par la vraie touche Shift+Espace."""
    for off in offsets:
        e._navigate_to(_row(e, off, track))
        _k(e, "Shift+Espace")


def _times(win, t=0):
    return sorted(x.time for x in win._player._pattern._tape[t])


def _title(win):
    return win._undo.last_entry().title


def _undos(win):
    return len(win._undo.history_list())


def _lims(win):
    te = win._track_editor
    return te._lim_left, te._lim_right


def _notes_mode(e, win, track):
    win._player._cur_track = track
    _k(e, "Ctrl+1")
    e.statuses.clear()


# ---------------------------------------------------------------------------
# Lignes sélectionnées (Y1, Y2, Y4, Y5)
# ---------------------------------------------------------------------------

def test_ctrl_x_cuts_the_selected_lines_only(ed, win):
    _select(ed, 4, 5.5)
    _k(ed, "Ctrl+X")
    assert _times(win) == [0, 8, 12]
    assert ed.statuses[-1] == "Coupé avec silence : 2 événements, piste 1"
    assert _title(win) == "Couper avec silence 2 événements, piste 1"
    te = win._track_editor
    assert te._clipboard is None and len(te._event_clipboard.events) == 2
    win._undo_action()
    assert _times(win) == [0, 4, 5.5, 8, 12]


def test_separated_lines_cut_without_limiters(ed, win):
    """Lignes séparées par Shift+Espace : elles seules, les limiteurs ne
    bougent pas (essai de 29c1)."""
    _select(ed, 0, 12)
    assert _lims(win) == (None, None)
    _k(ed, "Ctrl+X")
    assert _times(win) == [4, 5.5, 8]
    assert _lims(win) == (None, None)


def test_selection_leaves_user_limiters(ed, win):
    win._track_editor._lim_left, win._track_editor._lim_right = 2, 10
    _select(ed, 0, 12)
    _k(ed, "Ctrl+A")
    assert _lims(win) == (2, 10)


def test_ctrl_c_copies_the_selection_without_change(ed, win):
    before = _undos(win)
    _select(ed, 4, 8)
    _k(ed, "Ctrl+C")
    assert _times(win) == [0, 4, 5.5, 8, 12] and _undos(win) == before
    assert ed.statuses[-1] == "Copié : 2 événements, piste 1"
    cb = win._track_editor._event_clipboard
    assert [round(x["rel_offset"], 1) for x in cb.events] == [0, 4]


def test_ctrl_suppr_erases_and_keeps_the_clipboard(ed, win):
    _select(ed, 12)
    _k(ed, "Ctrl+C")
    cb = win._track_editor._event_clipboard
    _k(ed, "Ctrl+A")
    ed._selected_indices.clear()
    _select(ed, 0, 8)
    _k(ed, "Ctrl+Suppr")
    assert _times(win) == [4, 5.5, 12]
    assert win._track_editor._event_clipboard is cb
    assert ed.statuses[-1] == "Effacé : 2 événements, piste 1"
    assert _title(win) == "Effacer sans presse-papier 2 événements, piste 1"


def test_tempo_lines_alone_are_not_copied(ed, win):
    ed._navigate_to(0)
    assert ed._events[0]["type"] == "tempo"
    _k(ed, "Shift+Espace")
    _k(ed, "Ctrl+C")
    assert win.beeps and ed.statuses[-1] == "Copier : les lignes Tempo ne se copient pas"
    assert win._track_editor._event_clipboard is None


def test_tempo_line_left_out_of_a_mixed_selection(ed, win):
    ed._navigate_to(0)
    _k(ed, "Shift+Espace")
    _select(ed, 4)
    _k(ed, "Ctrl+X")
    assert _times(win) == [0, 5.5, 8, 12]
    assert ed.statuses[-1] == "Coupé avec silence : 1 événement, piste 1"


# ---------------------------------------------------------------------------
# Ctrl+D sur une sélection (Y3)
# ---------------------------------------------------------------------------

def test_ctrl_d_selection_closes_the_range_it_covers(ed, win):
    _select(ed, 4, 5.5)
    _k(ed, "Ctrl+D")
    # plage 4 à 6 (fin exclue) : la suite recule de 2 pas
    assert _times(win) == [0, 6, 10]
    assert ed.statuses[-1].startswith("Coupé sans silence : 2 événements, piste 1 de ")
    assert "suite reculée" in ed.statuses[-1]
    assert len(win._track_editor._event_clipboard.events) == 2
    win._undo_action()
    assert _times(win) == [0, 4, 5.5, 8, 12]


def test_ctrl_d_refused_with_an_unselected_event_inside(ed, win):
    before = _undos(win)
    _select(ed, 4, 8)                       # le CC de 5,5 n'est pas sélectionné
    _k(ed, "Ctrl+D")
    assert win.beeps and _undos(win) == before
    assert ed.statuses[-1] == "Couper sans silence : 1 événement non sélectionné dans la plage"
    assert _times(win) == [0, 4, 5.5, 8, 12]


def test_ctrl_d_plural_of_unselected(ed, win):
    _select(ed, 0, 8)
    _k(ed, "Ctrl+D")
    assert ed.statuses[-1] == "Couper sans silence : 2 événements non sélectionnés dans la plage"


def test_ctrl_d_bank_header_not_counted(ed, win):
    """L'entête de banque (Program Change au pas 0) n'est pas un événement
    non sélectionné ; elle reste."""
    pat = win._player._pattern
    pat._tape[0].insert(0, TapeEvent(ETYPE_PGM, payload={"program": 5}, time=0))
    ed._refresh()
    _select(ed, 0)
    _k(ed, "Ctrl+D")
    assert not win.beeps
    assert [(x.etype, x.time) for x in pat._tape[0]][0] == (ETYPE_PGM, 0)
    assert sorted(x.time for x in pat._tape[0] if x.etype == ETYPE_PATCH) == [3, 7, 11]


def test_ctrl_d_other_track_not_counted_in_notes_mode(ed, win):
    """Mode Notes : seule la piste courante compte."""
    win._player._pattern._tape[1] = [N(5)]
    _notes_mode(ed, win, 0)
    _select(ed, 4)                           # plage 4 à 5 : le CC de 5,5 hors
    _k(ed, "Ctrl+D")
    assert not win.beeps and _times(win) == [0, 4.5, 7, 11]
    assert _times(win, 1) == [5]


# ---------------------------------------------------------------------------
# Plage des limiteurs, sans sélection (Y2-Y5)
# ---------------------------------------------------------------------------

def test_ctrl_x_range_of_the_limiters(ed, win):
    win._track_editor._lim_left, win._track_editor._lim_right = 4, 9
    _k(ed, "Ctrl+X")
    assert _times(win) == [0, 12]
    assert ed.statuses[-1].startswith("Coupé avec silence : piste 1 de ")
    assert _title(win).startswith("Couper avec silence piste 1 de ")
    assert len(win._track_editor._event_clipboard.events) == 3
    # la liste garde tout le pattern
    assert {x["offset"] for x in ed._events if x["type"] == "note"} == {0, 12}


def test_no_limiters_is_the_whole_pattern(ed, win):
    _k(ed, "Ctrl+Suppr")
    assert _times(win) == []
    assert win._track_editor._event_clipboard is None


def test_ctrl_d_range_moves_the_rest(ed, win):
    # limiteur droit au pas 7 : plage 4 à 8, fin exclue (règles de l'étape 28)
    win._track_editor._lim_left, win._track_editor._lim_right = 4, 7
    _k(ed, "Ctrl+D")
    assert _times(win) == [0, 4, 8]
    assert "suite reculée" in ed.statuses[-1]


def test_ctrl_c_range_copies_without_change(ed, win):
    """Ctrl+C sur la plage : copie au presse-papier des événements, rien ne
    change, pas d'Undo."""
    win._track_editor._lim_left, win._track_editor._lim_right = 4, 8
    before = _undos(win)
    _k(ed, "Ctrl+C")
    assert _times(win) == [0, 4, 5.5, 8, 12] and _undos(win) == before
    assert ed.statuses[-1].startswith("Copié : piste 1 de ")
    assert len(win._track_editor._event_clipboard.events) == 3


def test_ctrl_c_empty_range_beeps(ed, win):
    # la note du pas 12 (200 ms) déborde sur le pas 13 : plage 14 à 16
    win._track_editor._lim_left, win._track_editor._lim_right = 14, 15
    before = _undos(win)
    _k(ed, "Ctrl+C")
    assert win.beeps and _undos(win) == before
    assert ed.statuses[-1].startswith("Copier : rien sur la piste 1 de ")
    assert win._track_editor._event_clipboard is None


def test_left_after_right_refused(ed, win):
    win._track_editor._lim_left, win._track_editor._lim_right = 10, 4
    _k(ed, "Ctrl+X")
    assert win.beeps
    assert ed.statuses[-1] == "Couper avec silence : limiteur gauche après le limiteur droit"
    assert _times(win) == [0, 4, 5.5, 8, 12]


def test_notes_mode_targets_the_current_track_only(ed, win):
    win._track_editor.toggle_track(0)
    win._track_editor.toggle_track(1)
    _notes_mode(ed, win, 0)
    _k(ed, "Ctrl+Suppr")
    assert _times(win) == [] and _times(win, 1) == [20, 22]


def test_all_mode_targets_the_selected_tracks(ed, win):
    win._track_editor.toggle_track(0)
    win._track_editor.toggle_track(1)
    ed._refresh()
    _k(ed, "Ctrl+Suppr")
    assert _times(win) == [] and _times(win, 1) == []
    assert ed.statuses[-1].startswith("Effacé : pistes 1, 2 de ")


# ---------------------------------------------------------------------------
# Coller (Y6, Y7)
# ---------------------------------------------------------------------------

def _copy_4_and_cc(ed):
    _select(ed, 4, 5.5)
    _k(ed, "Ctrl+C")
    ed._selected_indices.clear()


def test_ctrl_v_at_the_cursor_step_replaces(ed, win):
    _copy_4_and_cc(ed)
    _notes_mode(ed, win, 1)
    ed._navigate_to(_row(ed, 20, track=1))
    _k(ed, "Ctrl+V")
    # plage d'arrivée 20 à 22 (fin exclue) : la note de 20 remplacée
    pat = win._player._pattern
    assert sorted((x.time, x.etype) for x in pat._tape[1]) == [
        (20, ETYPE_PATCH), (21.5, ETYPE_CC), (22, ETYPE_PATCH)]
    assert [x.payload["note"] for x in pat._tape[1] if x.time == 20] == [62]
    assert ed.statuses[-1] == "Collé : 2 événements, piste 2 à 2:2:1"
    assert _title(win) == "Coller 2 événements, piste 2 à 2:2:1"
    win._undo_action()
    assert _times(win, 1) == [20, 22]


def test_shift_v_merges(ed, win):
    _copy_4_and_cc(ed)
    _notes_mode(ed, win, 1)
    ed._navigate_to(_row(ed, 20, track=1))
    _k(ed, "Shift+V")
    assert _times(win, 1) == [20, 20, 21.5, 22]
    assert ed.statuses[-1] == "Mélangé : 2 événements, piste 2 à 2:2:1"
    assert _title(win) == "Coller par fusion 2 événements, piste 2 à 2:2:1"


def test_paste_beyond_the_pattern_beeps(ed, win):
    """Plage copiée des pas 0 à 31 dont la seule note est au pas 30 : collée
    au pas 20, elle tombe hors du pattern ; bip, pas d'Undo."""
    win._player._pattern._tape[2] = [N(30)]
    _notes_mode(ed, win, 2)
    win._track_editor._lim_left, win._track_editor._lim_right = 0, 31
    _k(ed, "Ctrl+C")
    win._track_editor._lim_left = win._track_editor._lim_right = None
    _notes_mode(ed, win, 1)
    ed._navigate_to(_row(ed, 20, track=1))
    before = _undos(win)
    _k(ed, "Ctrl+V")
    assert win.beeps and ed.statuses[-1] == "Coller : hors du pattern"
    assert _undos(win) == before and _times(win, 1) == [20, 22]     # 29c2


def test_empty_clipboard_beeps(ed, win):
    before = _undos(win)
    _k(ed, "Ctrl+V")
    assert win.beeps and ed.statuses[-1] == "Presse-papier vide" and _undos(win) == before


def test_empty_list_pastes_at_the_left_limiter(ed, win):
    _copy_4_and_cc(ed)
    win._player._pattern._tape[2] = []
    _notes_mode(ed, win, 2)
    assert ed._events == [] or all(x["type"] == "tempo" for x in ed._events)
    win._track_editor._lim_left = 16
    ed._events = []
    _k(ed, "Ctrl+V")
    assert _times(win, 2) == [16, 17.5]


def test_track_clipboard_pasted_at_the_cursor_line(ed, win, monkeypatch):
    """Copie de la fenêtre principale : collée à ses règles, au pas de la
    ligne du curseur (essai de Phase 9 étape 30d1 ; avant : à sa mesure) ;
    annonce sur la ligne d'état de l'éditeur."""
    te = win._track_editor
    te._lim_left, te._lim_right = 0, 15
    _main_key(win, monkeypatch, ord('C'), ctrl=True, focus=win._cells[0][0])
    assert te.has_clipboard() and te._event_clipboard is None
    te._lim_left = te._lim_right = None
    _notes_mode(ed, win, 1)
    ed._navigate_to(_row(ed, 20, track=1))
    n = len(win.statuses)
    _k(ed, "Ctrl+V")
    # mesure 1 de la piste 1 collée au pas 20 ; ce qui commençait à 20 et après remplacé
    assert _times(win, 1) == [20, 24, 25.5, 28, 32]
    assert ed.statuses and len(win.statuses) == n


def test_main_shift_v_merges_an_editor_copy(ed, win, monkeypatch):
    _copy_4_and_cc(ed)
    win._player._cur_track = 1
    win._player._resume_offset = 0.0
    _main_key(win, monkeypatch, ord('V'), shift=True, focus=win._cells[0][0])
    assert _times(win, 1) == [0, 1.5, 20, 22]
    assert win.statuses[-1].startswith("Mélangé : 2 événements, piste 2 à ")


# ---------------------------------------------------------------------------
# Refus (Y8)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("accel", ["Ctrl+X", "Ctrl+D", "Ctrl+Suppr"])
def test_refused_during_playback_without_stopping(ed, win, accel):
    _select(ed, 4)
    win._player.playing = True
    _k(ed, accel)
    assert win._player.playing and win.beeps
    assert ed.statuses[-1].endswith(": impossible pendant la lecture")
    assert _times(win) == [0, 4, 5.5, 8, 12]


def test_copy_allowed_during_playback(ed, win):
    _select(ed, 4)
    win._player.playing = True
    _k(ed, "Ctrl+C")
    assert ed.statuses[-1] == "Copié : 1 événement, piste 1" and win._player.playing


def test_paste_refused_during_recording(ed, win):
    _copy_4_and_cc(ed)
    win._player.recording = True
    _k(ed, "Ctrl+V")
    assert win._player.recording and win.beeps
    assert ed.statuses[-1].startswith("Coller : impossible pendant")
    assert _times(win) == [0, 4, 5.5, 8, 12]


def _freeze(win, monkeypatch, *tracks):
    frozen = list(win._router._track_frozen)
    for t in tracks:
        frozen[t] = {"events": [], "effects": None}
    monkeypatch.setattr(win._router, "_track_frozen", frozen)


def test_frozen_track_refused_but_copy_allowed(ed, win, monkeypatch):
    _freeze(win, monkeypatch, 0)
    _notes_mode(ed, win, 0)
    _select(ed, 4)
    _k(ed, "Ctrl+X")
    assert win.beeps and ed.statuses[-1] == "Couper avec silence : piste 1 gelée"
    assert _times(win) == [0, 4, 5.5, 8, 12]
    _k(ed, "Ctrl+C")
    assert ed.statuses[-1] == "Copié : 1 événement, piste 1"


def test_frozen_arrival_refused(ed, win, monkeypatch):
    _copy_4_and_cc(ed)
    _freeze(win, monkeypatch, 1)
    _notes_mode(ed, win, 1)
    _k(ed, "Shift+V")
    assert win.beeps and ed.statuses[-1] == "Coller par fusion : piste 2 gelée"
    assert _times(win, 1) == [20, 22]


def test_audio_track_refused(ed, win, monkeypatch):
    kinds = list(win._router._track_kinds)
    kinds[0] = "audio"
    monkeypatch.setattr(win._router, "_track_kinds", kinds)
    _k(ed, "Ctrl+C")
    assert win.beeps and ed.statuses[-1] == "Copier : piste 1 audio"
    assert win._track_editor._event_clipboard is None


def test_paste_on_audio_track_refused(ed, win, monkeypatch):
    _copy_4_and_cc(ed)
    kinds = list(win._router._track_kinds)
    kinds[1] = "audio"
    monkeypatch.setattr(win._router, "_track_kinds", kinds)
    _notes_mode(ed, win, 1)
    _k(ed, "Ctrl+V")
    assert win.beeps
    assert ed.statuses[-1] == "Coller impossible : événements MIDI sur la piste 2 audio"
    assert _times(win, 1) == [20, 22]


# ---------------------------------------------------------------------------
# Suppr (décisions de l'essai de 29c1)
# ---------------------------------------------------------------------------

def test_suppr_without_selection_removes_the_cursor_note_only(ed, win):
    win._player._pattern._tape[0].append(N(8, 67))
    ed._refresh()
    i = _row(ed, 8)
    gone = ed._events[i]["pad"]
    ed._navigate_to(i)
    _k(ed, "Suppr")
    notes8 = [x.payload["note"] for x in win._player._pattern._tape[0] if x.time == 8]
    assert len(notes8) == 1 and gone not in notes8
    assert ed.statuses[-1] == "Note supprimée"


def test_suppr_removes_separated_selected_lines(ed, win):
    _select(ed, 0, 12)
    _k(ed, "Suppr")
    assert _times(win) == [4, 5.5, 8] and _lims(win) == (None, None)


# ---------------------------------------------------------------------------
# Menu Edition de l'éditeur (Y10)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["Couper sans silence", "Coller par fusion",
                                  "Effacer sans presse-papier"])
def test_edit_items_available_in_the_editor(text):
    assert menu_bar.MIDI in _find(text).windows


def test_menu_item_runs_in_the_editor(ed, win):
    _select(ed, 4, 5.5)
    menu_bar.run(ed, _find("Couper sans silence"))
    assert _times(win) == [0, 6, 10]
