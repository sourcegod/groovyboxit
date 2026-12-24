#python3
"""
    File: tests/test_midi_editor_range_only.py
    Tests de la Phase 9 étape 29e2 (tests de 29e1) : Affichage > Afficher
    seulement la plage des limiteurs (Ctrl+H) dans le vrai éditeur MIDI de
    la vraie fenêtre principale (docs/DESIGN.md § Phase 9 étape 29a1,
    avenant Y13) :
    - décochée : tout le pattern, quels que soient les limiteurs ;
    - cochée par Ctrl+H ou par le menu : ce qui commence entre les
      limiteurs, le droit exclu ; sans limiteurs, tout le pattern ; un seul
      limiteur ; deux modes (Notes, Tous) ;
    - la liste suit les limiteurs posés (i, o, Shift+I, Shift+O, Ctrl+Début),
      une coupe et son Undo ;
    - curseur gardé sur sa ligne, sinon la plus proche ; annonces ;
    - état de session (éditeur fermé puis rouvert), case du menu, élément
      de l'éditeur seul (Ctrl+H de la principale reste Doubler) ;
    - insertion hors de la liste annoncée ;
    - Phase 9 étape 30b2 (tests de 30b1, R1 du plan 30a1) : après i, o,
      Shift+I, Shift+O, Ctrl+Shift+I, curseur gardé sur sa ligne (aussi sa
      note d'un accord, mode Tous), sinon la plus proche (première note
      d'un accord), position de lecture inchangée ; o refusé ; Ctrl+Début ;
      case décochée.
    Date: Thu, 24/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import ui.mew_navigation as mew_navigation
from menukeys.keys import key_event
from pattern import ETYPE_CC, ETYPE_PATCH, TapeEvent
from ui import menu_bar
from test_add_tracks_window import _main_window, win, _store, _key as _main_key  # noqa: F401
from test_midi_editor_cut_window import _NoCall
from test_menu_items import _find

pytestmark = pytest.mark.gui

ITEM = "Afficher seulement la plage des limiteurs"


def N(t, note=60):
    return TapeEvent(ETYPE_PATCH, dur=200, payload={"note": note, "vel": 100}, time=t)


@pytest.fixture
def ed(win, monkeypatch):
    """Vrai éditeur, mode Notes, 2 mesures de 16 pas ; piste 1 : notes aux
    pas 0, 4, 8, 12, 20 et un CC au pas 9 ; sans limiteurs ; case
    décochée ; CallAfter et CallLater sans délai."""
    win._resize_live_pattern(2, 16)
    pat = win._player._pattern
    for t in range(win._router.num_tracks):
        pat._tape[t] = []
    pat._tape[0] = [N(0), N(4), N(8), N(12), N(20),
                    TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 1}, time=9)]
    _store(win).copy_from(pat)
    te = win._track_editor
    te._lim_left = te._lim_right = None
    te._clipboard = te._event_clipboard = None
    win._player._cur_track = 0
    win._player._resume_offset = 0.0
    win._midi_editor_range_only = False
    win._midi_editor_view_mode = 0
    monkeypatch.setattr(mew_navigation.wx, "CallLater", _NoCall)
    monkeypatch.setattr(wx, "CallAfter", lambda f, *a, **k: f(*a, **k))
    e = _open(win, monkeypatch)
    yield e
    e = win._midi_editor_window
    if e:
        e.Destroy()
    win._midi_editor_window = None
    win._midi_editor_view_mode = 0
    win._midi_editor_range_only = False
    te._lim_left = te._lim_right = None


def _open(win, monkeypatch):
    win._open_midi_editor_window()
    e = win._midi_editor_window
    e.statuses = []
    monkeypatch.setattr(e, "_set_status", e.statuses.append)
    return e


def _k(e, accel):
    e._on_key(key_event(accel))


def _shown(e):
    return [x["offset"] for x in e._events if x["type"] == "note"]


def _cur(e):
    return e._events[e._midi_editor._cur_idx]["offset"]


def _lims(win, left, right):
    win._track_editor._lim_left, win._track_editor._lim_right = left, right


# ---------------------------------------------------------------------------
# Décochée, cochée
# ---------------------------------------------------------------------------

def test_unchecked_shows_the_whole_pattern(ed, win):
    _lims(win, 4, 8)
    ed._refresh()
    assert not ed._range_only_shown()
    assert _shown(ed) == [0, 4, 8, 12, 20]


def test_ctrl_h_shows_the_range_only_right_excluded(ed, win):
    _lims(win, 4, 8)                         # plage 4 à 9, fin exclue
    _k(ed, "Ctrl+H")
    assert win._midi_editor_range_only is True
    assert _shown(ed) == [4, 8]
    assert ed.statuses[-1] == "Plage des limiteurs seule : de 1:2:1 à 1:3:2"


def test_ctrl_h_again_shows_everything(ed, win):
    _lims(win, 4, 8)
    _k(ed, "Ctrl+H")
    _k(ed, "Ctrl+H")
    assert win._midi_editor_range_only is False
    assert _shown(ed) == [0, 4, 8, 12, 20]
    assert ed.statuses[-1] == "Tout le pattern"


def test_without_limiters_the_whole_pattern(ed, win):
    _k(ed, "Ctrl+H")
    assert _shown(ed) == [0, 4, 8, 12, 20]
    assert ed.statuses[-1] == "Plage des limiteurs seule : tout le pattern (aucun limiteur)"


def test_left_limiter_alone(ed, win):
    _lims(win, 8, None)
    _k(ed, "Ctrl+H")
    assert _shown(ed) == [8, 12, 20]
    assert ed.statuses[-1] == "Plage des limiteurs seule : de 1:3:1 à 3:1:1"


def test_right_limiter_alone(ed, win):
    _lims(win, None, 11)
    _k(ed, "Ctrl+H")
    assert _shown(ed) == [0, 4, 8]
    assert ed.statuses[-1].startswith("Plage des limiteurs seule : de 1:1:1 à ")


def test_empty_range_said(ed, win):
    _lims(win, 13, 15)
    _k(ed, "Ctrl+H")
    assert ed._events == [] or _shown(ed) == []
    assert ed.statuses[-1].endswith(", liste vide")


def test_all_mode_keeps_the_range_and_the_cc(ed, win):
    _lims(win, 8, 9)
    _k(ed, "Ctrl+H")
    _k(ed, "Ctrl+2")
    kinds = [(x["type"], x["offset"]) for x in ed._events]
    assert kinds == [("note", 8), ("cc", 9)]


def test_menu_item_toggles_and_is_checked(ed, win):
    item = _find(ITEM)
    assert item.accel == "Ctrl+H" and item.windows == (menu_bar.MIDI,)
    assert item.check == "_range_only_shown"
    _lims(win, 4, 8)
    menu_bar.run(ed, item)
    assert win._midi_editor_range_only is True and _shown(ed) == [4, 8]
    menu_bar.run(ed, item)
    assert win._midi_editor_range_only is False


def test_main_window_ctrl_h_still_doubles(ed, win, monkeypatch):
    doubled = []
    monkeypatch.setattr(win, "_double_pattern", lambda *a, **k: doubled.append(1),
                        raising=False)
    before = win._player._pattern._num_bars
    _main_key(win, monkeypatch, ord('H'), ctrl=True, focus=win._cells[0][0])
    assert win._midi_editor_range_only is False
    assert doubled or win._player._pattern._num_bars == 2 * before
    assert menu_bar.run(win, _find(ITEM)) is None
    assert win._midi_editor_range_only is False


# ---------------------------------------------------------------------------
# La liste suit les limiteurs
# ---------------------------------------------------------------------------

def test_list_follows_the_limiter_keys(ed, win):
    _k(ed, "Ctrl+H")
    win._player._resume_offset = 8.0
    _k(ed, "i")
    assert _shown(ed) == [8, 12, 20]
    win._player._resume_offset = 13.0
    _k(ed, "o")                                     # droit exclu au pas 13
    assert _shown(ed) == [8, 12]
    _k(ed, "Shift+I")
    assert _shown(ed) == [0, 4, 8, 12]
    _k(ed, "Shift+O")
    assert _shown(ed) == [0, 4, 8, 12, 20]
    _lims(win, 4, 4)
    ed._refresh()
    assert _shown(ed) == [4]
    _k(ed, "Ctrl+Début")
    assert _shown(ed) == [0, 4, 8, 12, 20]


def test_cut_and_undo_refresh_the_range(ed, win):
    _lims(win, 4, 8)
    _k(ed, "Ctrl+H")
    _k(ed, "Ctrl+X")
    assert _shown(ed) == []
    win._undo_action()
    ed._refresh()
    assert _shown(ed) == [4, 8]


# ---------------------------------------------------------------------------
# Curseur, session, insertion
# ---------------------------------------------------------------------------

def test_cursor_keeps_its_line(ed, win):
    _lims(win, 4, 8)
    ed._navigate_to(2)                              # ligne du pas 8
    _k(ed, "Ctrl+H")
    assert _cur(ed) == 8
    _k(ed, "Ctrl+H")
    assert _cur(ed) == 8


def test_cursor_keeps_its_note_in_a_chord(ed, win):
    """Accord au pas 8 : le curseur reste sur sa note (la 2e), pas sur la
    première ligne du pas."""
    win._player._pattern._tape[0].append(N(8, 64))
    ed._refresh()
    _lims(win, 4, 8)
    i = [j for j, x in enumerate(ed._events) if x["offset"] == 8 and x["pad"] == 64][0]
    ed._navigate_to(i)
    _k(ed, "Ctrl+H")
    assert ed._events[ed._midi_editor._cur_idx]["pad"] == 64
    _k(ed, "Ctrl+H")
    assert ed._events[ed._midi_editor._cur_idx]["pad"] == 64


def test_cursor_goes_to_the_nearest_line(ed, win):
    _lims(win, 4, 8)
    ed._navigate_to(3)                              # pas 12, hors de la plage
    _k(ed, "Ctrl+H")
    assert _cur(ed) == 8


def test_session_state_survives_closing_the_editor(ed, win, monkeypatch):
    _lims(win, 4, 8)
    _k(ed, "Ctrl+H")
    ed.Destroy()
    win._midi_editor_window = None
    e = _open(win, monkeypatch)
    assert e._range_only_shown() and _shown(e) == [4, 8]


def test_inserted_event_outside_the_range_said(ed, win, monkeypatch):
    _lims(win, 4, 8)
    _k(ed, "Ctrl+H")
    msg = ed._show_inserted_event({"type": "note", "track": 0, "offset": 20,
                                    "pad": 61, "etype": ETYPE_PATCH})
    assert msg == " — hors de la liste (plage des limiteurs ou pistes sélectionnées)"
    _k(ed, "Ctrl+H")
    msg = ed._show_inserted_event({"type": "note", "track": 5, "offset": 20,
                                    "pad": 61, "etype": ETYPE_PATCH})
    assert msg == " — hors de la liste (pistes sélectionnées)"


# ---------------------------------------------------------------------------
# Phase 9 étape 30b2 (tests de 30b1, correctif R1 du plan 30a1) : après i,
# o, Shift+I, Shift+O, Ctrl+Shift+I, le curseur garde sa ligne (sinon la
# plus proche) et la position de lecture ne bouge pas
# ---------------------------------------------------------------------------

def _pos(win):
    return win._player._current_offset()


def test_i_keeps_the_cursor_line(ed, win):
    _k(ed, "Ctrl+H")
    ed._navigate_to(2)                              # pas 8, 3e ligne
    _k(ed, "i")
    assert _shown(ed) == [8, 12, 20]
    assert _cur(ed) == 8 and ed._event_lb.GetSelection() == ed._midi_editor._cur_idx == 0
    assert _pos(win) == 8


def test_o_on_the_cursor_line_goes_to_the_nearest(ed, win):
    """o exclut le pas du curseur : la ligne la plus proche encore
    montrée ; la position de lecture reste au pas de o."""
    _k(ed, "Ctrl+H")
    ed._navigate_to(3)                              # pas 12
    _k(ed, "o")
    assert _shown(ed) == [0, 4, 8]
    assert _cur(ed) == 8 and ed._event_lb.GetSelection() == 2
    assert _pos(win) == 12


def test_o_after_the_cursor_keeps_its_line(ed, win):
    _k(ed, "Ctrl+H")
    _lims(win, 4, None)
    ed._refresh()
    ed._navigate_to(1)                              # pas 8 (liste 4, 8, 12, 20)
    win._player._resume_offset = 20.0               # position de lecture avancée
    _k(ed, "o")
    assert _shown(ed) == [4, 8, 12]
    assert _cur(ed) == 8 and _pos(win) == 20


def test_shift_i_and_shift_o_keep_the_line(ed, win):
    _lims(win, 8, 12)
    _k(ed, "Ctrl+H")
    ed._navigate_to(1)                              # pas 12 (liste 8, 12)
    _k(ed, "Shift+I")
    assert _shown(ed) == [0, 4, 8, 12] and _cur(ed) == 12
    _k(ed, "Shift+O")
    assert _shown(ed) == [0, 4, 8, 12, 20] and _cur(ed) == 12
    assert _pos(win) == 12


def test_keeps_its_note_in_a_chord(ed, win):
    """Accord au pas 8 : après i, le curseur reste sur sa note (la 2e)."""
    win._player._pattern._tape[0].append(N(8, 64))
    _k(ed, "Ctrl+H")
    i = [j for j, x in enumerate(ed._events) if x["offset"] == 8 and x["pad"] == 64][0]
    ed._navigate_to(i)
    _k(ed, "i")
    assert ed._events[ed._midi_editor._cur_idx]["pad"] == 64
    assert ed._event_lb.GetSelection() == ed._midi_editor._cur_idx == 1


def test_mode_all_keeps_the_line(ed, win):
    _k(ed, "Ctrl+2")
    _k(ed, "Ctrl+H")
    j = [k for k, x in enumerate(ed._events) if x["type"] == "cc"][0]
    ed._navigate_to(j)                              # CC du pas 9
    _k(ed, "i")
    assert ed._events[ed._midi_editor._cur_idx]["type"] == "cc"


def test_limiter_dialog_keeps_the_line(ed, win, monkeypatch):
    def fake(parent=None, status=None):
        _lims(win, 8, None)
        return True
    monkeypatch.setattr(win, "_limiter_select_dialog", fake)
    _k(ed, "Ctrl+H")
    ed._navigate_to(3)                              # pas 12
    _k(ed, "Ctrl+Shift+I")
    assert _shown(ed) == [8, 12, 20] and _cur(ed) == 12


def test_refused_o_changes_nothing(ed, win, monkeypatch):
    monkeypatch.setattr("ui.ui_beep.alert", lambda w: None)
    _lims(win, 8, None)
    _k(ed, "Ctrl+H")
    ed._navigate_to(0)                              # pas 8 = limiteur gauche
    _k(ed, "o")
    assert win._track_editor._lim_right is None and _cur(ed) == 8


def test_ctrl_home_still_goes_to_the_first_event(ed, win):
    _lims(win, 8, 12)
    _k(ed, "Ctrl+H")
    ed._navigate_to(1)
    _k(ed, "Ctrl+Début")
    assert _shown(ed) == [0, 4, 8, 12, 20] and ed._midi_editor._cur_idx == 0


def test_without_ctrl_h_the_cursor_stays(ed, win):
    ed._navigate_to(3)
    _k(ed, "i")
    _k(ed, "o")
    assert _shown(ed) == [0, 4, 8, 12, 20] and _cur(ed) == 12


def test_o_after_a_chord_goes_to_its_first_note(ed, win):
    """Ligne du curseur exclue par o, accord juste avant : la plus proche
    est la première note de l'accord (comme Ctrl+H), pas la dernière ligne
    de la liste."""
    win._player._pattern._tape[0].append(N(8, 64))
    _k(ed, "Ctrl+H")
    ed._navigate_to(4)                              # pas 12 (liste 0, 4, 8, 8, 12, 20)
    assert _cur(ed) == 12
    _k(ed, "o")
    assert _shown(ed) == [0, 4, 8, 8]
    assert ed._midi_editor._cur_idx == 2 and ed._events[2]["pad"] == 60
