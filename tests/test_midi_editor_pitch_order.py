#python3
"""
    File: tests/test_midi_editor_pitch_order.py
    Tests de la Phase 9 étape 29d2 (tests de 29d1) dans le vrai éditeur MIDI
    de la vraie fenêtre principale (docs/DESIGN.md § Phase 9 étape 29a1 Y12
    et Avancement 29d1) :
    - Ctrl+U insère une note sans avancer le playhead, curseur sur elle ;
      Ctrl+I avance ; Alt+I n'insère plus (menu Insertion) ;
    - correctif de l'essai : les notes d'un même pas rangées par la note
      jouée (une note MIDI insérée dans un accord de notes de grille d'une
      piste à notes se range à sa hauteur), en mode Notes et en mode Tous
      (Tempo en tête, notes, puis CC du pas ; autres pistes) ; piste de kit
      et pistes sans note de grille inchangées ; Haut / Bas dans l'accord.
    Date: Wed, 23/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

import ui.mew_navigation as mew_navigation
from menukeys.keys import key_event
from pattern import ETYPE_CC, ETYPE_GRID, ETYPE_PATCH, TapeEvent
from ui import menu_bar
from test_add_tracks_window import _main_window, win, _store          # noqa: F401
from test_midi_editor_cut_window import _NoCall
from test_menu_items import _find

pytestmark = pytest.mark.gui


def G(t, pad):
    return TapeEvent(ETYPE_GRID, payload={"pad": pad, "vel": 85}, time=t)


def P(t, note):
    return TapeEvent(ETYPE_PATCH, dur=200, payload={"note": note, "vel": 100}, time=t)


def CC(t):
    return TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 1}, time=t)


def _open(win, monkeypatch, mode, notes=True):
    """Éditeur ouvert ; piste 1 à notes (notes=True : la ligne de grille p
    joue 48 + p), note du clavier virtuel insérée par Ctrl+I / Ctrl+U en
    note MIDI brute."""
    _store(win).copy_from(win._player._pattern)
    monkeypatch.setattr(mew_navigation.wx, "CallLater", _NoCall)
    win._midi_editor_view_mode = mode
    win._open_midi_editor_window()
    e = win._midi_editor_window
    monkeypatch.setattr(e, "_grid_plays_notes", lambda t: notes)
    monkeypatch.setattr(win._router, "grid_play_note", lambda t, p: 48 + p)
    monkeypatch.setattr(e, "_insert_target", lambda: (ETYPE_PATCH, e._vk_note))
    monkeypatch.setattr(e, "_play_single_at", lambda i: None)
    e.statuses = []
    monkeypatch.setattr(e, "_set_status", e.statuses.append)
    e._refresh()
    return e


@pytest.fixture
def chord(win, monkeypatch):
    """Piste 1 : accord de grille aux lignes 7, 9, 11 (notes jouées 55, 57,
    59) au pas 0, un CC au pas 0, une note de grille au pas 8 ; playhead au
    pas 0."""
    win._resize_live_pattern(2, 16)
    pat = win._player._pattern
    for t in range(win._router.num_tracks):
        pat._tape[t] = []
    pat._tape[0] = [CC(0), G(0, 7), G(0, 9), G(0, 11), G(8, 7)]
    win._player._cur_track = 0
    win._player._resume_offset = 0.0
    win._track_editor._lim_left = win._track_editor._lim_right = None
    yield win
    e = win._midi_editor_window
    if e:
        e.Destroy()
    win._midi_editor_window = None
    win._midi_editor_view_mode = 0


def _rows(e):
    return [(x["type"], x["offset"], x.get("track"), x.get("pad"), x.get("etype"))
            for x in e._events]


def _pitches(e, offset=0):
    return [e._pitch_of(x) for x in e._events if x["type"] == "note" and x["offset"] == offset]


# ---------------------------------------------------------------------------
# Ctrl+U, Ctrl+I, Alt+I (Y12)
# ---------------------------------------------------------------------------

def test_ctrl_u_inserts_without_moving_the_playhead(chord, monkeypatch):
    e = _open(chord, monkeypatch, 0)
    e._vk_note = 36
    before = chord._player._current_offset()
    e._on_key(key_event("Ctrl+U"))
    assert chord._player._current_offset() == before
    notes = [x.payload["note"] for x in chord._player._pattern._tape[0] if x.etype == ETYPE_PATCH]
    assert notes == [36]
    assert e._events[e._midi_editor._cur_idx]["pad"] == 36
    assert e.statuses[-1] == "Inséré (C2)"


def test_ctrl_i_still_moves_the_playhead(chord, monkeypatch):
    e = _open(chord, monkeypatch, 0)
    e._vk_note = 36
    e._on_key(key_event("Ctrl+I"))
    assert chord._player._current_offset() > 0
    assert e.statuses[-1].endswith("→ avancé")


def test_alt_i_no_longer_inserts(chord, monkeypatch):
    e = _open(chord, monkeypatch, 0)
    opened = []
    monkeypatch.setattr(menu_bar, "open_menu", lambda w, letter: opened.append(letter) or True)
    e._on_key(key_event("Alt+I"))
    assert opened == ["i"]
    assert not any(x.etype == ETYPE_PATCH for x in chord._player._pattern._tape[0])


def test_menu_item_shows_ctrl_u():
    item = _find("Insérer une note sans avancer")
    assert item.accel == "Ctrl+U" and item.windows == (menu_bar.MIDI,)


# ---------------------------------------------------------------------------
# Notes d'un pas rangées par la note jouée (correctif de l'essai de 29d1)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("note, place", [(36, 0), (56, 1), (58, 2), (72, 3)])
def test_inserted_note_takes_its_pitch_place(chord, monkeypatch, note, place):
    e = _open(chord, monkeypatch, 0)
    e._vk_note = note
    e._on_key(key_event("Ctrl+U"))
    assert _pitches(e) == sorted([55, 57, 59, note])
    rows = [x for x in e._events if x["offset"] == 0]
    assert rows[place]["etype"] == ETYPE_PATCH
    assert e._midi_editor._cur_idx == place          # curseur sur la note insérée


def test_all_mode_tempo_first_then_notes_then_cc(chord, monkeypatch):
    e = _open(chord, monkeypatch, 1)
    e._vk_note = 36
    e._on_key(key_event("Ctrl+U"))
    kinds = [x["type"] for x in e._events if x["offset"] == 0]
    assert kinds == ["tempo", "note", "note", "note", "note", "cc"]
    assert _pitches(e) == [36, 55, 57, 59]
    assert e._events[e._midi_editor._cur_idx]["pad"] == 36


def test_all_mode_tracks_stay_apart(chord, monkeypatch):
    """Mode Tous, deux pistes au même pas : chaque piste garde son bloc,
    rangé à sa hauteur ; la piste 1 avant la piste 2."""
    pat = chord._player._pattern
    pat._tape[1] = [P(0, 30), P(0, 90)]
    chord._track_editor.toggle_track(0)
    chord._track_editor.toggle_track(1)
    try:
        e = _open(chord, monkeypatch, 1)
        rows = [(x["track"], e._pitch_of(x)) for x in e._events
                if x["type"] == "note" and x["offset"] == 0]
        assert rows == [(0, 55), (0, 57), (0, 59), (1, 30), (1, 90)]
    finally:
        chord._track_editor.clear_selection()


def test_raw_notes_and_grid_lines_mixed_without_insert(chord, monkeypatch):
    chord._player._pattern._tape[0] += [P(0, 58), P(0, 40)]
    e = _open(chord, monkeypatch, 0)
    assert _pitches(e) == [40, 55, 57, 58, 59]


def test_kit_track_keeps_the_pad_order(chord, monkeypatch):
    """Piste de kit : les lignes de grille restent rangées par pad (pas de
    note jouée)."""
    chord._player._pattern._tape[0] = [G(0, 11), G(0, 2), G(0, 7)]
    e = _open(chord, monkeypatch, 0, notes=False)
    # une note jouée qui descend : sans effet sur une piste de kit
    monkeypatch.setattr(chord._router, "grid_play_note", lambda t, p: 100 - p)
    e._refresh()
    assert [x["pad"] for x in e._events] == [2, 7, 11]


def test_pitch_order_differs_from_line_order(chord, monkeypatch):
    """La note jouée fait foi, même quand elle ne suit pas le numéro de
    ligne (ici : ligne 2 → 70, ligne 9 → 50)."""
    chord._player._pattern._tape[0] = [G(0, 2), G(0, 9)]
    e = _open(chord, monkeypatch, 0)
    monkeypatch.setattr(chord._router, "grid_play_note", lambda t, p: {2: 70, 9: 50}[p])
    e._refresh()
    assert [x["pad"] for x in e._events] == [9, 2]


def test_grid_line_without_a_note_keeps_its_number(chord, monkeypatch):
    """Ligne hors de la gamme jouée (note None) : rangée par son numéro."""
    chord._player._pattern._tape[0] = [G(0, 15), G(0, 3)]
    e = _open(chord, monkeypatch, 0)
    monkeypatch.setattr(chord._router, "grid_play_note", lambda t, p: None if p == 15 else 60)
    e._refresh()
    assert [x["pad"] for x in e._events] == [15, 3]          # 15 (sans note) avant 60


def test_up_down_walk_the_chord_low_to_high(chord, monkeypatch):
    e = _open(chord, monkeypatch, 0)
    e._vk_note = 36
    e._on_key(key_event("Ctrl+U"))
    seen = [e._pitch_of(e._events[e._midi_editor._cur_idx])]
    for _ in range(3):
        e._on_key(key_event("Bas"))
        seen.append(e._pitch_of(e._events[e._midi_editor._cur_idx]))
    assert seen == [36, 55, 57, 59]
