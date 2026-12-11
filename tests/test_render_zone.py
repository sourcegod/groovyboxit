#python3
"""
    File: tests/test_render_zone.py
    Rendu d'une zone de temps dans l'appli (Phase 9 étape 20g1, tests de
    20f1, docs/DESIGN.md § Phase 9 étape 20a1 T4) — vraie fenêtre, projet
    dans un dossier temporaire, pattern de 4 mesures de 16 pas :
    - zone prise : aucun limiteur, les deux, gauche seul, droit seul, tout
      le pattern, gauche après droit ; texte « de 2:1:1 à 4:1:1 » (droit
      exclu) ;
    - stems de la zone : clip au début de la zone, fichier = rendu de la
      zone (résonance comprise), note d'avant la zone absente, annonce et
      titre d'Undo avec la zone, Ctrl+Z ; zone sans note : refus ;
    - rendu en une seule piste de la zone : clip au début de la zone,
      annonce et titre d'Undo ;
    - gel : tout le pattern, limiteurs ignorés.
    Date: Fri, 11/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np
import pytest
import soundfile as sf

from audio import audio_export
from pattern import TapeEvent, ETYPE_GRID
from test_add_tracks_window import _main_window, win, _store          # noqa: F401
from test_freeze_window import proj                                    # noqa: F401
import test_render_single_window as single

pytestmark = pytest.mark.gui

BARS, STEPS = 4, 16
TOTAL = BARS * STEPS


@pytest.fixture
def zoned(win, proj):
    """4 mesures ; pistes 2 et 4 (indices 1 et 3) : frappe au pas 2 (du
    fixture proj) et au pas 20 ; piste 2 (écho) : frappe aussi au pas 46,
    son écho dépasse la zone [16, 48) ; piste 6 (indice 5) : frappe au pas
    2 seulement (avant la zone) ; limiteurs effacés."""
    win._resize_live_pattern(BARS, STEPS)
    live = win._player._pattern
    for t in (1, 3):
        live._tape[t].append(TapeEvent(ETYPE_GRID, payload={"pad": 1, "vel": 100}, time=20))
    live._tape[1].append(TapeEvent(ETYPE_GRID, payload={"pad": 1, "vel": 100}, time=46))
    live._tape[5].append(TapeEvent(ETYPE_GRID, payload={"pad": 1, "vel": 100}, time=2))
    te = win._track_editor
    te._lim_left = te._lim_right = None
    return proj


def _lims(win, left, right):
    te = win._track_editor
    te._lim_left, te._lim_right = left, right


def _clip(win, track):
    clips = win._player._pattern._tape[track]
    assert len(clips) == 1
    return clips[0]


def _file(proj, clip):
    data, _sr = sf.read(str(proj / clip.payload["file"]), dtype="float32", always_2d=True)
    return data


# ---------------------------------------------------------------------------
# Zone prise
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("left, right, zone", [
    (None, None, None),
    (16, 47, (16, 47)),
    (32, None, (32, TOTAL - 1)),
    (None, 31, (0, 31)),
    (0, TOTAL - 1, None),                    # tout le pattern
    (None, TOTAL - 1, None),
    (0, None, None),
    (40, 20, None),                          # gauche après droit
])
def test_zone_from_the_limiters(win, zoned, left, right, zone):
    _lims(win, left, right)
    assert win._render_zone() == zone


def test_zone_text(win, zoned):
    assert win._zone_text(None) == ""
    assert win._zone_text((16, 47)) == " de 2:1:1 à 4:1:1"         # droit exclu (4d1)
    assert win._zone_text((32, TOTAL - 1)) == " de 3:1:1 à 5:1:1"


# ---------------------------------------------------------------------------
# Stems
# ---------------------------------------------------------------------------

def test_stems_of_the_zone(win, zoned):
    _lims(win, 16, 47)
    win._track_editor._sel_tracks = {1, 3}
    assert win._render_stems() == [2, 5]
    for t in (2, 5):
        assert _clip(win, t).time == 16                            # début de la zone
    assert win.statuses[-1] == ("Rendu en stems stéréo de 2:1:1 à 4:1:1 : pistes 3, 6 ; "
                                "originales mutées : pistes 2, 5")
    assert win._undo.last_entry().title == \
        "Rendu en stems stéréo des pistes 2, 4 de 2:1:1 à 4:1:1"


def test_stem_file_is_the_render_of_the_zone(win, zoned):
    _lims(win, 16, 47)
    p = win._player
    ref = audio_export.render_track(p._pattern, p.tempo_map(), win._router, p.voice_manager,
                                    1, pre_fader=False,
                                    samplerate=win._audio_driver.samplerate,
                                    window=audio_export.selection_window(16, 47))
    win._render_stems()
    clip = _clip(win, 2)
    data = _file(zoned, clip)
    assert clip.payload["length"] == len(ref.data) == len(data)
    assert np.allclose(data, ref.data, atol=1e-6)
    zone = round(p.tempo_map().secs(48) - p.tempo_map().secs(16), 6)
    assert len(data) > round(zone * win._audio_driver.samplerate)   # résonance gardée


def test_note_before_the_zone_is_not_rendered(win, zoned):
    _lims(win, 16, 47)
    win._track_editor._sel_tracks = {1, 5}
    assert win._render_stems() == [2]
    assert win.statuses[-1].endswith("laissées : piste 7 vide")     # piste 6 → 7


def test_zone_without_notes_is_refused(win, zoned):
    _lims(win, 48, None)                                          # 4:1:1 à la fin : rien
    assert win._render_stems() == []
    assert win.beeps == [1] and win._router.num_tracks == 16
    assert win.statuses[-1] == "Rendu en stems stéréo : aucune piste — piste 2 vide"


def test_undo_of_the_stems_of_a_zone(win, zoned):
    _lims(win, 16, 47)
    win._track_editor._sel_tracks = {1, 3}
    win._render_stems()
    win._undo_action()
    assert win._router.num_tracks == 16 and win._router._track_mutes[1] is False


def test_whole_pattern_when_the_limiters_cover_it(win, zoned):
    _lims(win, 0, TOTAL - 1)
    assert win._render_stems() == [2]
    assert _clip(win, 2).time == 0
    assert " de " not in win.statuses[-1].split(":")[0]


# ---------------------------------------------------------------------------
# Rendu en une seule piste
# ---------------------------------------------------------------------------

@pytest.fixture
def single_dialog(win, monkeypatch):
    monkeypatch.setattr(win, "_render_single_dialog_factory", single.FakeDialog)
    monkeypatch.setattr(single.FakeDialog, "answer", dict(ok=True, dest=None, sources=[1, 3],
                                                          mono=False, mute=True))
    monkeypatch.setattr(single.FakeDialog, "seen", [])


def test_single_track_of_the_zone(win, zoned, single_dialog):
    _lims(win, 16, 47)
    assert win._render_single_track() == 4
    assert _clip(win, 4).time == 16
    assert win.statuses[-1] == ("Rendu des pistes 2, 4 de 2:1:1 à 4:1:1 dans la piste 5 ; "
                                "originales mutées")
    assert win._undo.last_entry().title == \
        "Rendu des pistes 2, 4 de 2:1:1 à 4:1:1 dans une nouvelle piste"
    p = win._player
    ref = audio_export.render_tracks(p._pattern, p.tempo_map(), win._router, p.voice_manager,
                                     [1, 3], samplerate=win._audio_driver.samplerate,
                                     window=audio_export.selection_window(16, 47))
    assert _clip(win, 4).payload["length"] == len(ref.data)


def test_single_track_without_zone(win, zoned, single_dialog):
    assert win._render_single_track() == 4
    assert _clip(win, 4).time == 0
    assert win.statuses[-1].startswith("Rendu des pistes 2, 4 dans la piste 5")


# ---------------------------------------------------------------------------
# Gel : tout le pattern
# ---------------------------------------------------------------------------

def test_freeze_ignores_the_limiters(win, zoned):
    _lims(win, 16, 47)
    assert win._freeze_tracks() == [1]
    clip = _clip(win, 1)
    p = win._player
    whole = round(p.tempo_map().secs(TOTAL) * win._audio_driver.samplerate)
    assert clip.time == 0 and clip.payload["length"] == whole
    assert win.statuses[-1] == "Gel stéréo de la piste 2"
