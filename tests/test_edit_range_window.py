#python3
"""
    File: tests/test_edit_range_window.py
    Tests de la Phase 9 étape 28d2 (tests de 28d1) : édition d'une plage de
    pistes dans la vraie fenêtre principale (ui/mw_edit_range.py,
    docs/DESIGN.md § Phase 9 étape 28a1 X6 à X10, X14) — Copier (Ctrl+C),
    Couper avec silence (Ctrl+X), Couper sans silence (Ctrl+D), Effacer sans
    presse-papier (Ctrl+Suppr), Coller (Ctrl+V), Coller par fusion
    (Shift+V), par les vraies touches (KeyManager.handle) :
    - plage annoncée, fin exclue, et titres d'Undo ; Undo rend tout ;
    - rien dans la plage : bip, pas d'Undo, presse-papier gardé ;
    - refus pendant la lecture et l'enregistrement (rien n'est arrêté), sur
      la ligne Master, piste d'arrivée gelée ;
    - Coller : plage copiée seule remplacée, fusion, presse-papier vide,
      audio vers MIDI et MIDI vers audio refusés ;
    - clips : coupés aux limiteurs, collés dans un autre projet (fichier
      copié), projet sans nom, copie impossible ;
    - export audio du presse-papier limité à la plage copiée.
    Date: Tue, 22/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np
import pytest
import soundfile as sf
import wx

from audio import audio_takes
from pattern import ETYPE_AUDIO, ETYPE_CC, ETYPE_PATCH, ETYPE_PGM, TapeEvent
from track_editor import _EventClipboard
from ui import menu_bar
from test_add_tracks_window import _main_window, win, _key          # noqa: F401
from test_menu_items import _find

pytestmark = pytest.mark.gui

SR = 48000


def N(t, dur=100, note=60):
    return TapeEvent(ETYPE_PATCH, dur=dur, payload={"note": note, "vel": 100}, time=t)


@pytest.fixture
def ed(win, monkeypatch):
    """Fenêtre prête : 1 mesure de 16 pas, presse-papier vide, sans
    limiteurs ; pistes 1 et 2 vides."""
    te = win._track_editor
    te._clipboard = te._event_clipboard = None
    te._lim_left = te._lim_right = None
    te.clear_selection()
    p = win._player
    p._resume_offset = 0.0
    for t in range(win._router.num_tracks):
        p._pattern._tape[t] = []
    win.statuses.clear()
    win.beeps.clear()
    win.saved_as = []                       # jamais de vraie boîte « Enregistrer sous »
    monkeypatch.setattr(win, "_save_project_as", lambda: win.saved_as.append(1) or False)
    yield win
    p.playing = p.recording = False
    p._count_in = 0
    p._resume_offset = 0.0
    te._clipboard = te._event_clipboard = None
    te._lim_left = te._lim_right = None


def _k(win, mp, key, **kw):
    """Vraie touche, focus sur la grille."""
    return _key(win, mp, key, focus=win._cells[0][0], **kw)


def _times(win, t=0):
    return [e.time for e in win._player._pattern._tape[t]]


def _lims(win, left, right):
    win._track_editor._lim_left, win._track_editor._lim_right = left, right


def _title(win):
    return win._undo.last_entry().title


def _undos(win):
    return len(win._undo.history_list())


KEYS = {
    "C": (ord('C'), dict(ctrl=True)),
    "X": (ord('X'), dict(ctrl=True)),
    "D": (ord('D'), dict(ctrl=True)),
    "Del": (wx.WXK_DELETE, dict(ctrl=True)),
    "V": (ord('V'), dict(ctrl=True)),
    "ShiftV": (ord('V'), dict(shift=True)),
}


def _audio(win, mp, *tracks):
    """Pistes audio le temps du test (liste des types du routeur rendue)."""
    kinds = list(win._router._track_kinds)
    for t in tracks:
        kinds[t] = "audio"
    mp.setattr(win._router, "_track_kinds", kinds)


def _press(win, mp, name):
    key, kw = KEYS[name]
    return _k(win, mp, key, **kw)


# ---------------------------------------------------------------------------
# Couper avec silence, sans silence, effacer, copier (X2, X3, X4, X6, X9)
# ---------------------------------------------------------------------------

def test_ctrl_x_leaves_a_silence(ed, monkeypatch):
    ed._player._pattern._tape[0] = [N(0), N(4), N(8), N(12)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "X")
    assert _times(ed) == [0, 8, 12]                       # la suite ne bouge pas
    assert ed.statuses[-1] == "Coupé avec silence : piste 1 de 1:2:1 à 1:3:1"
    assert _title(ed) == "Couper avec silence piste 1 de 1:2:1 à 1:3:1"
    assert ed._track_editor.has_clipboard()
    ed._undo_action()
    assert _times(ed) == [0, 4, 8, 12]


def test_ctrl_d_closes_the_gap(ed, monkeypatch):
    ed._player._pattern._tape[0] = [N(0), N(4), N(8), N(12)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "D")
    assert _times(ed) == [0, 4, 8]
    assert ed.statuses[-1] == ("Coupé sans silence : piste 1 de 1:2:1 à 1:3:1 ; "
                               "suite reculée de 4 ticks")
    assert _title(ed) == "Couper sans silence piste 1 de 1:2:1 à 1:3:1"
    ed._undo_action()
    assert _times(ed) == [0, 4, 8, 12]


def test_ctrl_d_one_tick_singular(ed, monkeypatch):
    ed._player._pattern._tape[0] = [N(4), N(8)]
    _lims(ed, 4, 4)
    _press(ed, monkeypatch, "D")
    assert ed.statuses[-1].endswith("; suite reculée de 1 tick")
    assert _times(ed) == [7]


def test_ctrl_d_nothing_in_range_but_after(ed, monkeypatch):
    """Rien dans la plage, une suite : elle recule quand même (point d'Undo)."""
    ed._player._pattern._tape[0] = [N(12)]
    _lims(ed, 4, 7)
    before = _undos(ed)
    _press(ed, monkeypatch, "D")
    assert _times(ed) == [8]
    assert ed.statuses[-1] == ("Coupé sans silence : piste 1 de 1:2:1 à 1:3:1 ; "
                               "rien dans la plage ; suite reculée de 4 ticks")
    assert _undos(ed) == before + 1 and not ed.beeps
    assert not ed._track_editor.has_clipboard()


def test_ctrl_delete_keeps_the_clipboard(ed, monkeypatch):
    p = ed._player._pattern
    p._tape[0] = [N(0), N(4)]
    _lims(ed, 0, 3)
    _press(ed, monkeypatch, "C")
    cb = ed._track_editor._clipboard
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "Del")
    assert _times(ed) == [0]
    assert ed.statuses[-1] == "Effacé : piste 1 de 1:2:1 à 1:3:1"
    assert _title(ed) == "Effacer sans presse-papier piste 1 de 1:2:1 à 1:3:1"
    assert ed._track_editor._clipboard is cb


def test_ctrl_c_copies_without_change_or_undo(ed, monkeypatch):
    ed._player._pattern._tape[0] = [N(0), N(4)]
    _lims(ed, 4, 7)
    before = _undos(ed)
    _press(ed, monkeypatch, "C")
    assert ed.statuses[-1] == "Copié : piste 1 de 1:2:1 à 1:3:1"
    assert _times(ed) == [0, 4] and _undos(ed) == before and not ed.beeps
    assert ed._track_editor._clipboard.range == (4, 8)


def test_without_limiters_the_whole_pattern(ed, monkeypatch):
    ed._player._pattern._tape[0] = [N(0), N(15)]
    _press(ed, monkeypatch, "X")
    assert _times(ed) == []
    assert ed.statuses[-1] == "Coupé avec silence : piste 1 de 1:1:1 à 2:1:1"


@pytest.mark.parametrize("left, right, text", [
    (4, None, "de 1:2:1 à 2:1:1"),                 # un seul : l'autre à la fin
    (None, 7, "de 1:1:1 à 1:3:1"),                 # … ou au début
])
def test_one_limiter(ed, monkeypatch, left, right, text):
    ed._player._pattern._tape[0] = [N(0), N(4), N(12)]
    _lims(ed, left, right)
    _press(ed, monkeypatch, "C")
    assert ed.statuses[-1] == f"Copié : piste 1 {text}"


def test_selected_tracks_announced(ed, monkeypatch):
    p = ed._player._pattern
    p._tape[0], p._tape[2] = [N(4)], [N(5)]
    ed._track_editor._sel_tracks = {0, 2}
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "X")
    assert ed.statuses[-1] == "Coupé avec silence : pistes 1, 3 de 1:2:1 à 1:3:1"
    assert p._tape[0] == [] and p._tape[2] == []


def test_note_shortened_announced(ed, monkeypatch):
    """Note commencée avant la plage : s'arrête au limiteur gauche."""
    p = ed._player._pattern
    p._tape[0] = [N(2, dur=5000)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "X")
    assert ed.statuses[-1] == ("Coupé avec silence : piste 1 de 1:2:1 à 1:3:1 ; "
                               "1 note raccourcie")
    assert 0 < p._tape[0][0].dur < 5000


def test_two_notes_shortened_plural(ed, monkeypatch):
    p = ed._player._pattern
    p._tape[0] = [N(1, dur=5000), N(2, dur=5000, note=62)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "Del")
    assert ed.statuses[-1].endswith("; 2 notes raccourcies")


@pytest.mark.parametrize("name, action", [
    ("C", "Copier"), ("X", "Couper avec silence"),
    ("D", "Couper sans silence"), ("Del", "Effacer sans presse-papier"),
])
def test_nothing_in_range_beeps(ed, monkeypatch, name, action):
    """Rien dans la plage (et rien après pour Ctrl+D) : bip, annonce,
    aucun point d'Undo, presse-papier gardé (essai de 28d1)."""
    p = ed._player._pattern
    p._tape[0] = [N(0)]
    _press(ed, monkeypatch, "C")
    cb = ed._track_editor._clipboard
    ed.beeps.clear()
    _lims(ed, 4, 7)
    before = _undos(ed)
    _press(ed, monkeypatch, name)
    assert ed.statuses[-1] == f"{action} : rien sur la piste 1 de 1:2:1 à 1:3:1"
    assert ed.beeps and _undos(ed) == before
    assert ed._track_editor._clipboard is cb and _times(ed) == [0]


def test_nothing_on_two_tracks_plural(ed, monkeypatch):
    ed._track_editor._sel_tracks = {0, 1}
    _press(ed, monkeypatch, "X")
    assert ed.statuses[-1] == "Couper avec silence : rien sur les pistes 1, 2 de 1:1:1 à 2:1:1"


def test_left_after_right_refused(ed, monkeypatch):
    ed._player._pattern._tape[0] = [N(4)]
    _lims(ed, 8, 4)
    for name, action in (("C", "Copier"), ("X", "Couper avec silence")):
        ed.beeps.clear()
        _press(ed, monkeypatch, name)
        assert ed.statuses[-1] == f"{action} : limiteur gauche après le limiteur droit"
        assert ed.beeps
    assert _times(ed) == [4] and not ed._track_editor.has_clipboard()


# ---------------------------------------------------------------------------
# Refus : lecture, enregistrement, Master (X8)
# ---------------------------------------------------------------------------

REFUSED = [("X", "Couper avec silence"), ("D", "Couper sans silence"),
           ("Del", "Effacer sans presse-papier"), ("V", "Coller"),
           ("ShiftV", "Coller par fusion")]


@pytest.mark.parametrize("name, action", REFUSED)
def test_refused_while_playing_without_stopping(ed, monkeypatch, name, action):
    p = ed._player
    p._pattern._tape[0] = [N(4)]
    _press(ed, monkeypatch, "C")
    ed.beeps.clear()
    before = _undos(ed)
    p.playing = True
    _press(ed, monkeypatch, name)
    assert p.playing is True                                  # rien n'est arrêté
    assert ed.statuses[-1] == f"{action} : impossible pendant la lecture"
    assert ed.beeps and _undos(ed) == before and _times(ed) == [4]


@pytest.mark.parametrize("how", ["recording", "count_in"])
@pytest.mark.parametrize("name, action", REFUSED)
def test_refused_while_recording_without_stopping(ed, monkeypatch, how, name, action):
    p = ed._player
    p._pattern._tape[0] = [N(4)]
    _press(ed, monkeypatch, "C")
    if how == "recording":
        p.recording = True
    else:
        p._count_in = 2
    _press(ed, monkeypatch, name)
    assert ed.statuses[-1] == f"{action} : impossible pendant l'enregistrement"
    assert (p.recording if how == "recording" else p._count_in == 2)
    assert _times(ed) == [4]


def test_refused_while_recording_audio(ed, monkeypatch):
    ed._player._pattern._tape[0] = [N(4)]
    monkeypatch.setattr(ed, "_audio_rec", object(), raising=False)
    _press(ed, monkeypatch, "X")
    assert ed.statuses[-1] == "Couper avec silence : impossible pendant l'enregistrement"
    assert _times(ed) == [4]


def test_copy_allowed_while_playing(ed, monkeypatch):
    p = ed._player
    p._pattern._tape[0] = [N(4)]
    p.playing = True
    _press(ed, monkeypatch, "C")
    assert ed.statuses[-1] == "Copié : piste 1 de 1:1:1 à 2:1:1"
    assert p.playing and ed._track_editor.has_clipboard()


@pytest.mark.parametrize("name", list(KEYS))
def test_master_line_refused(ed, monkeypatch, name):
    ed._player._pattern._tape[0] = [N(4)]
    monkeypatch.setattr(ed, "_on_master_line", lambda: True)
    _press(ed, monkeypatch, name)
    assert ed.statuses[-1] == "Master : sans objet" and ed.beeps
    assert _times(ed) == [4]


# ---------------------------------------------------------------------------
# Coller (X5)
# ---------------------------------------------------------------------------

def test_paste_at_the_position(ed, monkeypatch):
    """Collage au pas près (essai de Phase 9 étape 30d1 ; avant : à la
    mesure de la position) : le début de la plage copiée arrive à la
    position."""
    p = ed._player
    p._pattern.resize(2, 16)
    p._pattern._tape[0] = [N(5)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "C")
    p._cur_track, p._resume_offset = 1, 18.0                 # 2:1:3
    _press(ed, monkeypatch, "V")
    # position à la fin du collage, Ctrl+Z la ramène (essai de 30d1)
    assert ed.statuses[-1] == "Collé à partir de la Piste 2, 2:1:3 ; position 2:2:3"
    assert _title(ed) == "Coller piste 2, 2:1:3"
    assert _times(ed, 1) == [19]                             # 1 pas après le début de la plage
    assert p._current_offset() == 22
    ed._undo_action()
    assert _times(ed, 1) == []
    assert p._current_offset() == 18


def test_paste_replaces_only_the_copied_range(ed, monkeypatch):
    p = ed._player
    p._pattern._tape[0] = [N(5)]
    p._pattern._tape[1] = [N(1), N(6, note=70), N(10)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "C")
    p._cur_track, p._resume_offset = 1, 4.0
    _press(ed, monkeypatch, "V")
    got = sorted((e.time, e.payload["note"]) for e in p._pattern._tape[1])
    assert got == [(1, 60), (5, 60), (10, 60)]


def test_paste_range_end_excluded_and_at_the_arrival_bar(ed, monkeypatch):
    """La plage vidée à l'arrivée commence à la position, fin exclue : un
    événement pile au bout de la plage reste, la plage copiée aussi."""
    p = ed._player
    p._pattern.resize(2, 16)
    p._pattern._tape[0] = [N(5)]
    p._pattern._tape[1] = [N(6, note=71), N(22, note=72), N(24, note=73)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "C")
    p._cur_track, p._resume_offset = 1, 20.0                 # plage d'arrivée [20, 24[
    _press(ed, monkeypatch, "V")
    got = sorted((e.time, e.payload["note"]) for e in p._pattern._tape[1])
    assert got == [(6, 71), (21, 60), (24, 73)]               # 22 retiré, 24 (= F) gardé


def test_paste_keeps_the_bank_header_of_the_arrival(ed, monkeypatch):
    """Plage du début : l'entête de banque (1.1.1) de la piste d'arrivée
    reste, le reste de la plage est remplacé (correctif 28d2)."""
    p = ed._player
    pgm = TapeEvent(ETYPE_PGM, payload={"program": 5}, time=0)
    p._pattern._tape[0] = [N(2)]
    p._pattern._tape[1] = [pgm, N(0, note=70), N(3, note=71)]
    _lims(ed, 0, 7)
    _press(ed, monkeypatch, "C")
    p._cur_track = 1
    _press(ed, monkeypatch, "V")
    tape = p._pattern._tape[1]
    assert pgm in tape
    assert sorted((e.time, e.payload["note"]) for e in tape if e.etype == ETYPE_PATCH) == [(2, 60)]


def test_paste_removes_a_clip_starting_in_the_range(ed, monkeypatch):
    p = ed._player
    monkeypatch.setattr(ed, "_project_needs_name", lambda: False)
    _audio(ed, monkeypatch, 0, 1)
    p._pattern._tape[0] = [_clip(t=5)]
    p._pattern._tape[1] = [_clip(t=6, file="Audios/autre.wav"), _clip(t=12, file="Audios/fin.wav")]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "C")
    p._cur_track, p._resume_offset = 1, 4.0
    _press(ed, monkeypatch, "V")
    assert sorted((e.time, e.payload["file"]) for e in p._pattern._tape[1]) == [
        (5, "Audios/voix.wav"), (12, "Audios/fin.wav")]


def test_merge_keeps_the_events(ed, monkeypatch):
    p = ed._player
    p._pattern._tape[0] = [N(5)]
    p._pattern._tape[1] = [N(6, note=70)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "C")
    p._cur_track, p._resume_offset = 1, 4.0
    _press(ed, monkeypatch, "ShiftV")
    assert ed.statuses[-1] == "Mélangé à partir de la Piste 2, 1:2:1 ; position 1:3:1"
    assert _title(ed) == "Mélanger coller piste 2, 1:2:1"
    assert sorted(_times(ed, 1)) == [5, 6]


@pytest.mark.parametrize("name", ["V", "ShiftV"])
def test_empty_clipboard_beeps(ed, monkeypatch, name):
    before = _undos(ed)
    _press(ed, monkeypatch, name)
    assert ed.statuses[-1] == "Presse-papier vide"
    assert ed.beeps and _undos(ed) == before


def test_paste_on_a_frozen_arrival_track_refused(ed, monkeypatch):
    ed._player._pattern._tape[0] = [N(4)]
    _press(ed, monkeypatch, "C")
    monkeypatch.setattr(ed, "_frozen_tracks", lambda tracks: [t for t in tracks if t == 1])
    ed._player._cur_track = 1
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1] == "Coller : piste 2 gelée" and _times(ed, 1) == []


def test_paste_of_two_tracks_refused_if_the_second_arrival_is_frozen(ed, monkeypatch):
    p = ed._player
    p._pattern._tape[0], p._pattern._tape[1] = [N(4)], [N(5)]
    ed._track_editor._sel_tracks = {0, 1}
    _press(ed, monkeypatch, "C")
    monkeypatch.setattr(ed, "_frozen_tracks", lambda tracks: [t for t in tracks if t == 4])
    p._cur_track = 3                                   # arrivée : pistes 4 et 5
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1] == "Coller : piste 5 gelée"
    assert _times(ed, 3) == [] and _times(ed, 4) == []


def test_event_clipboard_pasted_first(ed, monkeypatch):
    """Ctrl+V : les notes de l'éditeur MIDI d'abord ; Shift+V : les pistes."""
    te = ed._track_editor
    te._event_clipboard = _EventClipboard([dict(rel_track=0, rel_offset=0, etype=ETYPE_PATCH, pad=64,
                                                vel=90, dur=100, channel=0)])
    ed._player._cur_track = 1
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1] == "Collé : 1 événement, piste 2 à 1:1:1 ; position 1:1:2"   # 29c1, 30d1
    assert _title(ed) == "Coller 1 événement, piste 2 à 1:1:1"


# ---------------------------------------------------------------------------
# Audio vers MIDI, MIDI vers audio (essai de 28d1)
# ---------------------------------------------------------------------------

def _clip(t=4, file="Audios/voix.wav"):
    return TapeEvent(ETYPE_AUDIO, payload={"file": file, "gain": 1.0}, time=t)


def test_clip_onto_a_midi_track_refused(ed, monkeypatch):
    p = ed._player
    _audio(ed, monkeypatch, 0)
    p._pattern._tape[0] = [_clip()]
    _press(ed, monkeypatch, "C")
    ed.beeps.clear()
    p._cur_track = 1
    before = _undos(ed)
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1] == "Coller impossible : clip audio sur la piste 2 MIDI"
    assert ed.beeps and _times(ed, 1) == [] and _undos(ed) == before
    assert ed.saved_as == []                         # refusé avant de demander le nom


def test_clips_onto_two_midi_tracks_plural(ed, monkeypatch):
    p = ed._player
    for t in (0, 1):
        _audio(ed, monkeypatch, t)
        p._pattern._tape[t] = [_clip()]
    ed._track_editor._sel_tracks = {0, 1}
    _press(ed, monkeypatch, "C")
    p._cur_track = 4
    _press(ed, monkeypatch, "ShiftV")
    assert ed.statuses[-1] == ("Coller par fusion impossible : clips audio sur "
                               "les pistes 5, 6 MIDI")


def test_midi_onto_an_audio_track_refused(ed, monkeypatch):
    p = ed._player
    p._pattern._tape[0] = [N(4), TapeEvent(ETYPE_CC, payload={"cc": 7, "value": 90}, time=5)]
    _press(ed, monkeypatch, "C")
    _audio(ed, monkeypatch, 2)
    p._cur_track = 2
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1] == "Coller impossible : événements MIDI sur la piste 3 audio"
    assert _times(ed, 2) == []


def test_both_directions_announced(ed, monkeypatch):
    p = ed._player
    _audio(ed, monkeypatch, 0)
    p._pattern._tape[0] = [_clip()]
    p._pattern._tape[1] = [N(4)]
    ed._track_editor._sel_tracks = {0, 1}
    _press(ed, monkeypatch, "C")
    _audio(ed, monkeypatch, 6)
    p._cur_track = 5                                  # clip → 6 (MIDI), note → 7 (audio)
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1] == ("Coller impossible : clip audio sur la piste 6 MIDI ; "
                               "événements MIDI sur la piste 7 audio")


def test_notes_of_the_editor_onto_an_audio_track_refused(ed, monkeypatch):
    ed._track_editor._event_clipboard = _EventClipboard(
        [dict(rel_track=0, rel_offset=0, etype=ETYPE_PATCH, pad=64, vel=90, dur=100,
              channel=0)])
    _audio(ed, monkeypatch, 3)
    ed._player._cur_track = 3
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1] == "Coller impossible : événements MIDI sur la piste 4 audio"


def test_clips_beyond_the_last_track_ignored(ed, monkeypatch):
    """Les pistes du presse-papier au-delà de la dernière ne comptent pas."""
    p = ed._player
    last = p._pattern._num_tracks - 1
    monkeypatch.setattr(ed, "_project_needs_name", lambda: False)   # pas de boîte
    p._pattern._tape[0] = [N(4)]
    _audio(ed, monkeypatch, 1)
    p._pattern._tape[1] = [_clip()]
    ed._track_editor._sel_tracks = {0, 1}
    _press(ed, monkeypatch, "C")
    p._cur_track = last                                # le clip tomberait hors du pattern
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1].startswith("Collé à partir de la Piste")


# ---------------------------------------------------------------------------
# Clips : coupés, collés dans un autre projet (X14)
# ---------------------------------------------------------------------------

@pytest.fixture
def projects(ed, monkeypatch, tmp_path):
    """Projet A avec Audios/voix.wav (4 s à 48 kHz), projet B vide ; la
    fenêtre dans A, piste 1 audio."""
    a, b = tmp_path / "A", tmp_path / "B"
    (a / "Audios").mkdir(parents=True)
    b.mkdir()
    sf.write(str(a / "Audios" / "voix.wav"), np.zeros((SR * 4, 1), np.float32), SR)
    monkeypatch.setattr(ed, "_project_path", str(a / "projA.gvp"))
    monkeypatch.setattr(ed, "_project_needs_name", lambda: False)
    _audio(ed, monkeypatch, 0)
    _audio(ed, monkeypatch, 1)
    ed._player._pattern._bpm = ed._player.bpm
    return a, b


def test_clip_cut_at_the_limiters(ed, monkeypatch, projects):
    a, _b = projects
    p = ed._player._pattern
    p._tape[0] = [_clip(t=2)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "X")
    assert ed.statuses[-1] == "Coupé avec silence : piste 1 de 1:2:1 à 1:3:1 ; 1 clip coupé"
    head, tail = p._tape[0]
    assert (head.time, tail.time) == (2, 8)
    assert head.payload["start"] == 0 and tail.payload["start"] == head.payload["length"] * 3
    clip = [e for evs in ed._track_editor._clipboard.tape.values() for e in evs][0]
    assert clip.payload["start"] == head.payload["length"]
    assert clip.payload["src_path"] == str(a / "Audios" / "voix.wav")
    assert "src_path" not in head.payload and "src_path" not in tail.payload


def test_two_clips_cut_plural(ed, monkeypatch, projects):
    p = ed._player._pattern
    p._tape[0], p._tape[1] = [_clip(t=2)], [_clip(t=3)]
    ed._track_editor._sel_tracks = {0, 1}
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "D")
    assert ed.statuses[-1].endswith("; 2 clips coupés")


def test_paste_in_the_same_project_copies_nothing(ed, monkeypatch, projects):
    a, _b = projects
    p = ed._player
    p._pattern._tape[0] = [_clip(t=4)]
    _press(ed, monkeypatch, "C")
    p._cur_track = 1
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1] == "Collé à partir de la Piste 2, 1:1:1 ; position 2:1:1"
    pasted = [e.payload for e in p._pattern._tape[1]]
    assert [(pl["file"], pl["start"]) for pl in pasted] == [("Audios/voix.wav", 0)]
    assert "src_path" not in pasted[0]
    assert os.listdir(a / "Audios") == ["voix.wav"]


def test_paste_in_another_project_copies_the_file(ed, monkeypatch, projects):
    _a, b = projects
    p = ed._player
    p._pattern._tape[0] = [_clip(t=4), _clip(t=10)]          # même fichier : copié une fois
    _press(ed, monkeypatch, "C")
    monkeypatch.setattr(ed, "_project_path", str(b / "projB.gvp"))
    p._cur_track = 1
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1] == ("Collé à partir de la Piste 2, 1:1:1 ; "
                               "1 fichier audio copié dans le projet ; position 2:1:1")
    pasted = [e.payload for e in p._pattern._tape[1]]
    assert len(pasted) == 2 and all("src_path" not in pl for pl in pasted)
    assert os.path.isfile(audio_takes.resolve(str(b / "projB.gvp"), pasted[0]["file"]))
    assert os.listdir(b / "Audios") == ["voix.wav"]


def test_two_files_copied_plural(ed, monkeypatch, projects):
    a, b = projects
    sf.write(str(a / "Audios" / "piano.wav"), np.zeros((SR, 1), np.float32), SR)
    p = ed._player
    p._pattern._tape[0] = [_clip(t=4), _clip(t=10, file="Audios/piano.wav")]
    _press(ed, monkeypatch, "C")
    monkeypatch.setattr(ed, "_project_path", str(b / "projB.gvp"))
    p._cur_track = 1
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1].endswith("; 2 fichiers audio copiés dans le projet ; position 2:1:1")
    assert sorted(os.listdir(b / "Audios")) == ["piano.wav", "voix.wav"]


def test_unnamed_project_asks_its_name_first(ed, monkeypatch, projects):
    _a, _b = projects
    p = ed._player
    p._pattern._tape[0] = [_clip(t=4)]
    _press(ed, monkeypatch, "C")
    monkeypatch.setattr(ed, "_project_needs_name", lambda: True)
    asked = []
    monkeypatch.setattr(ed, "_save_project_as", lambda: asked.append(1) or False)
    before = _undos(ed)
    p._cur_track = 1
    _press(ed, monkeypatch, "V")
    assert asked == [1] and ed.statuses[-1] == "Coller annulé : projet sans nom"
    assert _times(ed, 1) == [] and _undos(ed) == before


def test_unnamed_project_named_then_pasted(ed, monkeypatch, projects):
    _a, b = projects
    p = ed._player
    p._pattern._tape[0] = [_clip(t=4)]
    _press(ed, monkeypatch, "C")
    monkeypatch.setattr(ed, "_project_needs_name", lambda: True)

    def name():
        ed._project_path = str(b / "projB.gvp")
        return True
    monkeypatch.setattr(ed, "_save_project_as", name)
    p._cur_track = 1
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1].endswith("; 1 fichier audio copié dans le projet ; position 2:1:1")
    assert os.listdir(b / "Audios") == ["voix.wav"]


def test_copy_of_the_file_impossible(ed, monkeypatch, projects):
    _a, b = projects
    p = ed._player
    p._pattern._tape[0] = [_clip(t=4)]
    _press(ed, monkeypatch, "C")
    monkeypatch.setattr(ed, "_project_path", str(b / "projB.gvp"))

    def boom(*a, **k):
        raise OSError("disque plein")
    monkeypatch.setattr(audio_takes, "import_media", boom)
    ed.beeps.clear()
    before = _undos(ed)
    p._cur_track = 1
    _press(ed, monkeypatch, "V")
    assert ed.statuses[-1] == "Coller : copie du clip impossible (disque plein)"
    assert ed.beeps and _times(ed, 1) == [] and _undos(ed) == before


# ---------------------------------------------------------------------------
# Export audio du presse-papier : la plage copiée seule
# ---------------------------------------------------------------------------

def test_export_job_window_is_the_copied_range(ed, monkeypatch):
    ed._player._pattern._tape[0] = [N(2), N(5), N(9)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "C")
    job = ed._clipboard_job(False)
    assert job["window"] == (4, 8)
    assert job["label"] == "Presse-papier (1 piste, 4 ticks)"
    assert [e.time for e in job["pattern"]._tape[0]] == [5]


def test_export_job_one_tick_and_whole_bars(ed, monkeypatch):
    p = ed._player._pattern
    p.resize(2, 16)
    p._tape[0] = [N(4), N(20)]
    _lims(ed, 4, 4)
    _press(ed, monkeypatch, "C")
    assert ed._clipboard_job(False)["label"] == "Presse-papier (1 piste, 1 tick)"
    _lims(ed, None, None)
    _press(ed, monkeypatch, "C")
    job = ed._clipboard_job(False)
    assert job["window"] == (0, 32)
    assert job["label"] == "Presse-papier (1 piste, 2 mesures)"


def test_export_job_of_the_editor_notes_has_no_window(ed, monkeypatch):
    """Presse-papier des notes de l'éditeur MIDI : rendu inchangé, sans
    fenêtre, même si celui des pistes a une plage."""
    ed._player._pattern._tape[0] = [N(5)]
    _lims(ed, 4, 7)
    _press(ed, monkeypatch, "C")
    ed._track_editor._event_clipboard = _EventClipboard([dict(
        rel_track=0, rel_offset=0, track=0, offset=5, etype=ETYPE_PATCH, pad=64, vel=90,
        dur=100, channel=0)])
    job = ed._clipboard_job(True)
    assert job["window"] is None


def test_export_job_old_clipboard_without_range(ed, monkeypatch):
    ed._player._pattern._tape[0] = [N(4)]
    _press(ed, monkeypatch, "C")
    ed._track_editor._clipboard.range = None
    job = ed._clipboard_job(False)
    assert job["window"] is None and job["label"] == "Presse-papier (1 piste, 1 mesure)"


# ---------------------------------------------------------------------------
# Menu Edition : les éléments rejouent les touches (X10)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("item, done", [
    ("Couper avec silence", "Coupé avec silence"),
    ("Couper sans silence", "Coupé sans silence"),
    ("Effacer sans presse-papier", "Effacé"),
])
def test_menu_items_do_the_same(ed, monkeypatch, item, done):
    ed._player._pattern._tape[0] = [N(4)]
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: ed._cells[0][0]))
    menu_bar.run(ed, _find(item))
    assert ed.statuses[-1] == f"{done} : piste 1 de 1:1:1 à 2:1:1"
    assert _times(ed) == []
