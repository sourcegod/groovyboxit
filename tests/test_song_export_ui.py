#python3
"""
    File: tests/test_song_export_ui.py
    Interface de l'export d'un song, Phase 8 étape 2g1 (tests de 2f1,
    docs/DESIGN.md § 2a E9, E15) : nom de fichier proposé, réglages de
    chaque pattern d'après son état figé (_song_midi_params) et cohérence
    avec ceux du pattern courant, _export_song_midi (dialogue simulé : Ok,
    Annuler, extension, erreur, song vide, dossier créé, compte rendu,
    notes de kit non converties), modifications non rangées du pattern
    courant, état propre à chaque pattern dans le fichier, règle
    TrackRouter.track_audible, raccourci Alt+Shift+E de la fenêtre Songs.
    Export audio du song, Phase 8 étape 2k1 (tests de 2j1, § 2a E2, E11,
    E15) : parcours fichier puis paramètres, nom, fin proposée d'après la
    boucle du song et non gardée pour les patterns, libellé « Song +
    résonance », render_song et ses paramètres, annulations, song vide,
    pause, export déjà en cours, compte rendu, raccourci Alt+Shift+W, rendu
    réel jusqu'au fichier. Stems d'un song (Phase 8 étape 2m1) : une piste
    par rendu, nom du slot du premier pattern où elle joue. Piste kit d'un
    pattern créé sans réglage au canal 10 dans le song (Phase 8 étape 2p3).
    Choix « Pattern courant / Song courant » d'Alt+Shift+E et Alt+Shift+W
    dans la fenêtre principale et l'éditeur MIDI (Phase 8 étape 4c1, § 4a
    X1-X8) : libellés, dialogue, pattern ou song, choix gardé et partagé,
    annulation, export en cours, song vide, de bout en bout.
    Date: Sat, 31/10/2026
    Author: Coolbrother
"""
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import mido
import numpy as np
import pytest
import soundfile as sf
import wx

from pattern import Pattern, TapeEvent, ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH
from rack import InstrumentType
from song import Song
from audio.synth_engine import scale_midi_notes
from track_router import TrackRouter
from ui.mw_songs import SongMixin
from ui.mw_patterns import PatternMixin
from ui.song_window import SongWindow
from audio import audio_export
import ui.mw_project as mwp
from ui.dialogs import AudioExportDialog
from audio.sound_device_driver import Mixer
from audio.sound_manager import SoundManager
from rack import Rack
from test_key_manager import FakeEvent
from test_midi_export_ui import _ExportWindow, _fake_file_dialog, KIT, PIANO, ORGAN
from test_audio_export_ui import Dialogs, _wait
from track_editor import TrackEditor


# ---------------------------------------------------------------------------
# Fenêtre factice : celle des tests de l'export MIDI (vrais ProjectMixin,
# TrackRouter, Rack, VoiceManager) + vrai SongMixin et vrai rangement
# ---------------------------------------------------------------------------

BANK = 5

class _SongWindow(_ExportWindow, SongMixin):
    _flush_pattern_to_store = PatternMixin._flush_pattern_to_store

    def __init__(self, exports_dir, sequence=(0, 1), name=""):
        super().__init__(exports_dir)
        song = Song(0)
        song._name, song._sequence = name, list(sequence)
        self._song_list = [song, Song(1), Song(2)]
        self._song_list[2]._sequence = [1]
        # Pattern 2 du store : « Pont », orgue à 50, 60 BPM, gamme mineure
        b = self._pattern_list[1]
        b._name, b._bpm = "Pont", 60
        b._track_slots[0]   = ORGAN
        b._track_volumes[0] = 50
        b._track_pans[0]    = 30
        b._kb_scale, b._kb_root_midi = "minor", 50
        b._tape[0].append(TapeEvent(ETYPE_PATCH, dur=500, payload={"note": 64, "vel": 90}, time=0))


def _export(win, path, song_idx=0, result=wx.ID_OK, **kw):
    seen = {}
    with patch("ui.mw_project.wx.FileDialog", _fake_file_dialog(result, path, seen)):
        win._export_song_midi(song_idx, **kw)
    return seen


def _abs(track):
    out, now = [], 0
    for m in track:
        now += m.time
        out.append((now, m))
    return out


# ---------------------------------------------------------------------------
# Nom proposé
# ---------------------------------------------------------------------------

def test_song_export_filename(tmp_path):
    win = _SongWindow(str(tmp_path))
    assert win._song_export_filename(0) == "Song_01.mid"
    win._song_list[2]._name = "Mon song: final!"
    assert win._song_export_filename(2) == "Song_03_Mon_song_final.mid"
    assert win._song_export_filename(2, ".wav") == "Song_03_Mon_song_final.wav"
    print("  nom proposé : Song_NN[_nom], nom nettoyé, extension : OK")


# ---------------------------------------------------------------------------
# Réglages de chaque pattern d'après son état figé (E9)
# ---------------------------------------------------------------------------

def test_song_midi_params_come_from_frozen_pattern(tmp_path):
    win = _SongWindow(str(tmp_path))
    seg = win._song_segments(0)[1]                       # « Pont »
    p = win._song_midi_params(seg)
    assert p["name"] == "Pont" and p["bpm"] == 60
    assert p["track_names"][0] == "DrawbarOrgan"         # slot de Pont, pas celui du routeur
    assert p["track_programs"][0] == 18
    assert p["track_is_synth"][0] is True
    assert p["track_volumes"][0] == 50 and p["track_pans"][0] == 30
    # Pistes sur le kit (slot 0) au canal 10, les autres à leur canal (2p2)
    assert p["track_channels"] == [9 if slot == KIT else ch for slot, ch in
                                   zip(seg.pattern._track_slots, seg.pattern._track_channels)]
    assert p["track_channels"] is not seg.pattern._track_channels      # copies
    assert p["synth_grid_notes"] == scale_midi_notes("minor", 50, TrackRouter.KB_NUMPAD_NOTES)
    assert p["kit_pad_notes"] == list(range(44, 60)) and p["kit_gm_map"] == {46: 56}
    print("  réglages du segment : état figé de son pattern, Rack et kit du projet : OK")

def test_song_midi_params_voices_and_audible(tmp_path):
    win = _SongWindow(str(tmp_path))
    b = win._pattern_list[1]
    b._voices[3].update(volume=40, duration_ms=750)
    b._voices[5]["mute"] = True
    b._track_solos[2] = True
    b._track_solos[4] = True
    b._track_mutes[2] = True                             # mute l'emporte sur solo
    p = win._song_midi_params(win._song_segments(0)[1])
    assert p["pad_volumes"][3] == 40 and p["voice_durations"][3] == 750
    assert p["pad_audible"][5] is False and p["pad_audible"].count(False) == 1
    assert [t for t, a in enumerate(p["track_audible"]) if a] == [4]
    print("  réglages du segment : voix des pads, mute et solo des pistes : OK")

def test_song_params_of_current_pattern_match_live_params(tmp_path):
    """Le pattern courant, rangé puis figé, donne les mêmes réglages que
    l'export du pattern seul (nom mis à part)."""
    win = _SongWindow(str(tmp_path))
    win._router.toggle_track_mute(2)
    win._player.voice_manager.set_volume(4, 60)
    live = win._midi_export_params()
    song = win._song_midi_params(win._song_segments(0)[0])
    live.pop("name"), song.pop("name")
    assert song == live
    print("  pattern courant : mêmes réglages que l'export du pattern : OK")

def test_song_midi_params_bank_track_named_after_slot(tmp_path):
    win = _SongWindow(str(tmp_path))
    win._rack.set_slot(BANK, InstrumentType.BANK, "Orchestre", {})
    win._pattern_list[1]._track_slots[3] = BANK
    p = win._song_midi_params(win._song_segments(0)[1])
    assert p["track_is_bank"][3] is True and p["track_names"][3] == "Orchestre"
    assert p["track_programs"][3] is None
    print("  piste en Banque dans un song : nom de son slot : OK")

def test_track_audible_rule():
    mutes, solos = [False, True, False], [False, False, False]
    assert [TrackRouter.track_audible(mutes, solos, t) for t in range(3)] == [True, False, True]
    solos = [False, True, True]
    assert [TrackRouter.track_audible(mutes, solos, t) for t in range(3)] == [False, False, True]
    print("  TrackRouter.track_audible : mute, solo, mute prioritaire : OK")


# ---------------------------------------------------------------------------
# _export_song_midi (E15)
# ---------------------------------------------------------------------------

def test_export_song_writes_file_and_reports(tmp_path):
    win = _SongWindow(str(tmp_path), name="Mon song")
    path = str(tmp_path / "s.mid")
    seen = _export(win, path)
    assert seen["title"] == "Exporter le song en MIDI…"
    assert seen["defaultDir"] == str(tmp_path)
    assert seen["defaultFile"] == "Song_01_Mon_song.mid"
    assert seen["wildcard"] == "Fichiers MIDI (*.mid)|*.mid"
    assert seen["parent"] is win and seen["destroyed"]
    assert win.statuses == ["Song 01 exporté : s.mid (2 patterns)"]
    mid = mido.MidiFile(path)
    assert mid.tracks[0].name == "Mon song"
    assert [m.text for m in mid.tracks[0] if m.type == "marker"] == ["Pat_01", "Pont"]
    print("  export du song : dialogue, fichier, marqueurs, compte rendu : OK")

def test_export_song_singular_and_default_name(tmp_path):
    win = _SongWindow(str(tmp_path))
    path = str(tmp_path / "one.mid")
    _export(win, path, song_idx=2)
    assert win.statuses == ["Song 03 exporté : one.mid (1 pattern)"]
    assert mido.MidiFile(path).tracks[0].name == "Song_03"
    print("  un seul pattern : singulier ; song sans nom : Song_NN : OK")

def test_export_song_parent_and_status_of_song_window(tmp_path):
    win = _SongWindow(str(tmp_path))
    said, parent = [], object()
    seen = _export(win, str(tmp_path / "s.mid"), parent=parent, status=said.append)
    assert seen["parent"] is parent
    assert said == ["Song 01 exporté : s.mid (2 patterns)"] and win.statuses == []
    print("  parent et statut transmis (fenêtre Songs) : OK")

def test_export_song_cancelled(tmp_path):
    win = _SongWindow(str(tmp_path))
    win._player._pattern._tape[3].append(
        TapeEvent(ETYPE_PATCH, dur=100, payload={"note": 60, "vel": 90}, time=0))
    _export(win, str(tmp_path / "s.mid"), result=wx.ID_CANCEL)
    assert win.statuses == ["Export MIDI annulé"]
    assert not os.path.exists(str(tmp_path / "s.mid"))
    assert not win._pattern_list[0]._tape[3]             # rien rangé
    print("  annulé : rien d'écrit, pattern courant pas rangé : OK")

def test_export_song_extension_added(tmp_path):
    win = _SongWindow(str(tmp_path))
    _export(win, str(tmp_path / "sans_ext"))
    assert os.path.exists(str(tmp_path / "sans_ext.mid"))
    assert win.statuses == ["Song 01 exporté : sans_ext.mid (2 patterns)"]
    print("  extension .mid ajoutée : OK")

def test_export_empty_song_refused_without_dialog(tmp_path):
    win = _SongWindow(str(tmp_path), sequence=())
    seen = _export(win, str(tmp_path / "s.mid"))
    assert seen == {}
    assert win.statuses == ["Song vide — ajoutez des patterns dans la fenêtre Songs"]
    print("  song vide : refusé, sans dialogue : OK")

def test_export_song_error_reported(tmp_path):
    win = _SongWindow(str(tmp_path))
    with patch("ui.mw_project.export_song", side_effect=OSError("disque plein")):
        _export(win, str(tmp_path / "s.mid"))
    assert win.statuses == ["ERREUR export MIDI : disque plein"]
    print("  erreur d'écriture : annoncée au statut : OK")

def test_export_song_creates_exports_dir(tmp_path):
    exports = tmp_path / "EXPORTS"
    win = _SongWindow(str(exports))
    _export(win, str(exports / "s.mid"))
    assert exports.is_dir() and (exports / "s.mid").exists()
    print("  dossier EXPORTS créé : OK")

def test_export_song_reports_unmapped_kit_notes(tmp_path):
    win = _SongWindow(str(tmp_path))
    win._pattern_list[1]._track_slots[1] = KIT
    win._pattern_list[1]._tape[1].append(
        TapeEvent(ETYPE_KIT, payload={"note": 46, "vel": 100}, time=0))   # Cowbell → GM 56
    win._pattern_list[1]._tape[1].append(
        TapeEvent(ETYPE_KIT, payload={"note": 47, "vel": 100}, time=4))   # sans équivalent
    _export(win, str(tmp_path / "s.mid"))
    assert win.statuses == ["Song 01 exporté : s.mid (2 patterns) — non converti en GM : Note 47 (47)"]
    print("  notes de kit non converties : au compte rendu : OK")


# ---------------------------------------------------------------------------
# Contenu : pattern courant et état propre à chaque pattern
# ---------------------------------------------------------------------------

def test_export_song_includes_unsaved_edits_of_current_pattern(tmp_path):
    win = _SongWindow(str(tmp_path))
    win._player._pattern._tape[3].append(
        TapeEvent(ETYPE_PATCH, dur=100, payload={"note": 72, "vel": 90}, time=0))
    win._router.assign_slot_by_user(3, PIANO)
    win._player.bpm = 140
    path = str(tmp_path / "s.mid")
    _export(win, path)
    mid = mido.MidiFile(path)
    tempos = [round(mido.tempo2bpm(m.tempo)) for m in mid.tracks[0] if m.type == "set_tempo"]
    assert tempos == [140, 60]
    notes = [m.note for tr in mid.tracks[1:] for m in tr if m.type == "note_on"]
    assert 72 in notes
    assert win._pattern_list[0]._bpm == 140              # rangé dans le store
    print("  modifications non rangées du pattern courant : exportées : OK")

def test_export_song_state_of_each_pattern(tmp_path):
    """Piste 1 : piano à 45 dans le pattern courant, orgue à 50 et pan 30
    dans « Pont » : programme, volume et pan réécrits au début de Pont."""
    win = _SongWindow(str(tmp_path))
    path = str(tmp_path / "s.mid")
    _export(win, path)
    track = mido.MidiFile(path).tracks[1]
    at_pont = [(m.type, getattr(m, "control", None), getattr(m, "program", None),
                getattr(m, "value", None))
               for at, m in _abs(track) if at == 4 * 480 and m.type != "note_on"]
    assert ("program_change", None, 18, None) in at_pont
    assert ("control_change", 7, None, 64) in at_pont            # volume 50
    assert ("control_change", 10, None, 83) in at_pont           # pan 30
    print("  état propre à chaque pattern : réécrit au début de Pont : OK")


# ---------------------------------------------------------------------------
# Raccourci de la fenêtre Songs
# ---------------------------------------------------------------------------

def _song_window_stub():
    calls = []
    parent = SimpleNamespace(
        _export_song_midi=lambda idx, **kw: calls.append((idx, kw)),
        _export_song_audio=lambda idx, **kw: calls.append(("W", idx, kw)),
        _key_manager=SimpleNamespace(handle_transport=lambda evt: False))
    stub = SimpleNamespace(_parent=parent, _cur_song_idx=4, _set_status=lambda m: None)
    return stub, calls

def test_song_window_alt_shift_e_exports_current_song():
    stub, calls = _song_window_stub()
    SongWindow._on_key(stub, FakeEvent(key=ord('E'), alt=True, shift=True))
    assert calls == [(4, {"parent": stub, "status": stub._set_status})]
    SongWindow._on_key(stub, FakeEvent(key=ord('E'), ukey=ord('e'), alt=True, shift=True))
    assert len(calls) == 2
    print("  fenêtre Songs : Alt+Shift+E exporte le song courant : OK")

def test_song_window_other_e_combinations_do_not_export():
    stub, calls = _song_window_stub()
    for evt in (FakeEvent(key=ord('E'), alt=True),
                FakeEvent(key=ord('E'), shift=True),
                FakeEvent(key=ord('E'), ctrl=True, alt=True, shift=True)):
        SongWindow._on_key(stub, evt)
        assert evt.skipped
    assert calls == []
    print("  fenêtre Songs : Alt+E, Shift+E, Ctrl+Alt+Shift+E n'exportent pas : OK")



# ---------------------------------------------------------------------------
# Export audio du song (Phase 8 étape 2k1, docs/DESIGN.md § 2a E2, E11, E15)
# ---------------------------------------------------------------------------

SR = 44100

class _AudioSongWindow(_SongWindow):
    """_SongWindow avec ce que l'export audio lit du player."""
    from ui.mw_limiters import LimitersMixin        # libellé de la source Boucle (14h1)
    _lim_bbt, _lim_end_bbt = LimitersMixin._lim_bbt, LimitersMixin._lim_end_bbt

    def __init__(self, exports_dir, playing=False, **kw):
        super().__init__(exports_dir, **kw)
        p = self._player
        p.playing, p.paused, p.pan, p.volume = playing, 0, -20, 80
        def pause():
            p.paused += 1
            p.playing = False
        p.pause_pattern = pause
        self._audio_export_opts = (1, 0, False, 2, -14)
        self._track_editor = TrackEditor()          # pistes sélectionnées, limiteurs (15b1)


@pytest.fixture
def audio(monkeypatch):
    """Dialogues factices, wx.CallAfter synchrone, render_song et write_wav
    simulés (paramètres notés) ; render_pattern ne doit pas servir."""
    rendered, written = [], []

    def install(dialogs):
        monkeypatch.setattr(mwp.wx, "FileDialog", dialogs.FileDlg)
        monkeypatch.setattr(mwp, "AudioExportDialog", dialogs.OptsDlg)
        return dialogs

    def fake_render(**kw):
        rendered.append(kw)
        kw["progress"](0.5)
        return audio_export.RenderResult(np.zeros((SR, 2), np.float32), SR, SR,
                                         SR // 2, False, 1)

    def fake_write(path, res, subtype, normalize=False, measure="lufs", level=-14,
                   rng=None, gain=None):
        written.append((path, subtype, normalize, measure, level))
        return 0.0, 0.0

    def no_pattern(**kw):
        raise AssertionError("render_pattern appelé pour un song")

    monkeypatch.setattr(mwp.wx, "CallAfter", lambda fn, *a, **k: fn(*a, **k))
    monkeypatch.setattr(audio_export, "render_song", fake_render)
    monkeypatch.setattr(audio_export, "render_pattern", no_pattern)
    monkeypatch.setattr(audio_export, "write_wav", fake_write)
    return SimpleNamespace(install=install, rendered=rendered, written=written)


def test_song_audio_options_then_file(tmp_path, audio):
    d = audio.install(Dialogs(path=str(tmp_path / "s.wav")))
    win = _AudioSongWindow(str(tmp_path / "EXPORTS"), name="Mon song")
    win._export_song_audio(0)
    _wait(win)
    assert d.order == ["paramètres", "fichier"]              # 15b1
    assert d.file_kw["title"] == "Exporter le song en WAV…"
    assert d.file_kw["defaultFile"] == "Song_01_Mon_song.wav"
    assert d.file_kw["defaultDir"] == str(tmp_path / "EXPORTS")
    assert d.file_kw["wildcard"] == "Fichiers WAV (*.wav)|*.wav"
    assert d.file_kw["parent"] is win
    assert (tmp_path / "EXPORTS").is_dir()
    assert d.opts_args[2]["source_idx"] == AudioExportDialog.SOURCE_SONG
    assert d.opts_args[2]["source_labels"][1] == "Song courant (Song_01 Mon song, 2 patterns)"

@pytest.mark.parametrize("looping, proposed", [(True, 0), (False, 1)])
def test_song_audio_end_proposed_from_song_loop(tmp_path, audio, looping, proposed):
    """E2 : boucle exacte proposée si le song boucle, sinon song + résonance,
    quelle que soit la fin retenue pour les patterns."""
    d = audio.install(Dialogs(path=str(tmp_path / "s.wav")))
    win = _AudioSongWindow(str(tmp_path))
    win._song_list[0]._looping = looping
    win._audio_export_opts = (1 - proposed, 2, True, 0, -9)
    win._export_song_audio(0)
    _wait(win)
    assert d.opts_args[1] == (proposed, 2, True, 0, -9)
    print("  fin proposée d'après la boucle du song, autres options gardées : OK")

def test_song_audio_end_not_kept_for_patterns(tmp_path, audio):
    audio.install(Dialogs(path=str(tmp_path / "s.wav"), opts=(0, 2, True, 1, -10)))
    win = _AudioSongWindow(str(tmp_path))
    win._export_song_audio(0)
    _wait(win)
    assert win._audio_export_opts == (1, 2, True, 1, -10)
    assert audio.written == [(str(tmp_path / "s.wav"), "FLOAT", True, "rms", -10)]
    print("  fin du song non gardée pour les patterns ; format et niveau gardés : OK")

def test_song_audio_renders_song_segments(tmp_path, audio):
    audio.install(Dialogs(path=str(tmp_path / "s.wav"), opts=(0, 0, False, 2, -14)))
    win = _AudioSongWindow(str(tmp_path), sequence=(1, 0, 1))
    win._export_song_audio(0)
    _wait(win)
    kw, = audio.rendered
    assert [seg.pattern_idx for seg in kw["segments"]] == [1, 0, 1]
    assert kw["end"] == audio_export.END_LOOP
    assert kw["router"] is win._router and kw["voice_manager"] is win._player.voice_manager
    assert (kw["master_pan"], kw["master_volume"]) == (-20, 80)
    assert "pattern" not in kw and "window" not in kw
    print("  render_song : segments du song, fin, routeur, voix, pan et volume globaux : OK")

def test_song_audio_includes_unsaved_edits(tmp_path, audio):
    audio.install(Dialogs(path=str(tmp_path / "s.wav")))
    win = _AudioSongWindow(str(tmp_path))
    win._player._pattern._tape[4].append(
        TapeEvent(ETYPE_GRID, payload={"pad": 1, "vel": 100}, time=2))
    win._player.bpm = 133
    win._export_song_audio(0)
    _wait(win)
    cur = audio.rendered[0]["segments"][0].pattern
    assert cur._bpm == 133 and [e.time for e in cur._tape[4]] == [2]
    print("  modifications non rangées du pattern courant : rendues : OK")

def test_song_audio_report(tmp_path, audio):
    audio.install(Dialogs(path=str(tmp_path / "s.wav"), opts=(1, 0, False, 2, -14)))
    win = _AudioSongWindow(str(tmp_path))
    win._export_song_audio(0)
    _wait(win)
    assert win.statuses[:2] == ["Export audio : 0 %", "Export audio : 50 %"]
    assert win.statuses[-1] == ("Song 01 exporté en WAV : s.wav (2 patterns) — 1,00 s, "
                                "song + résonance (0,50 s), 16 bits")
    print("  compte rendu : song, nombre de patterns, song + résonance : OK")

def test_song_audio_parent_and_status_of_song_window(tmp_path, audio):
    d = audio.install(Dialogs(path=str(tmp_path / "s.wav")))
    win = _AudioSongWindow(str(tmp_path), sequence=(1,))
    said, parent = [], object()
    win._export_song_audio(0, parent=parent, status=said.append)
    _wait(win)
    assert d.file_kw["parent"] is parent and d.opts_args[0] is parent
    assert said[-1].startswith("Song 01 exporté en WAV : s.wav (1 pattern)")
    assert win.statuses == []
    print("  parent et statut de la fenêtre Songs ; « 1 pattern » : OK")

@pytest.mark.parametrize("file_ok, opts_ok", [(False, True), (True, False)])
def test_song_audio_cancelled(tmp_path, audio, file_ok, opts_ok):
    d = audio.install(Dialogs(path=str(tmp_path / "s.wav"), file_ok=file_ok, opts_ok=opts_ok))
    win = _AudioSongWindow(str(tmp_path))
    win._player._pattern._tape[4].append(
        TapeEvent(ETYPE_GRID, payload={"pad": 1, "vel": 100}, time=2))
    win._export_song_audio(0)
    _wait(win)
    assert win.statuses == ["Export audio annulé"]
    assert audio.rendered == [] and not win._pattern_list[0]._tape[4]   # rien rangé
    assert win._audio_export_opts == (1, 0, False, 2, -14)
    print("  annulé (fichier ou paramètres) : rien rendu, rien rangé : OK")

def test_song_audio_empty_song_refused(tmp_path, audio):
    """Source choisie dans le dialogue (15b1) : un song vide est refusé
    après lui, sans dialogue du fichier."""
    d = audio.install(Dialogs(path=str(tmp_path / "s.wav")))
    win = _AudioSongWindow(str(tmp_path), sequence=())
    win._export_song_audio(0)
    assert d.order == ["paramètres"] and audio.rendered == []
    assert win.statuses == ["Song vide — ajoutez des patterns dans la fenêtre Songs"]

def test_song_audio_pauses_playback(tmp_path, audio):
    audio.install(Dialogs(path=str(tmp_path / "s.wav")))
    win = _AudioSongWindow(str(tmp_path), playing=True)
    win._export_song_audio(0)
    _wait(win)
    assert win._player.paused == 1 and len(audio.rendered) == 1
    print("  lecture en pause pendant l'export : OK")

def test_song_audio_already_running(tmp_path, audio):
    d = audio.install(Dialogs(path=str(tmp_path / "s.wav")))
    win = _AudioSongWindow(str(tmp_path))
    win._audio_export_thread = SimpleNamespace(is_alive=lambda: True)
    win._export_song_audio(0)
    assert d.order == [] and win.statuses == ["Export audio déjà en cours"]
    print("  export déjà en cours : refusé : OK")

def test_song_audio_extension_added(tmp_path, audio):
    audio.install(Dialogs(path=str(tmp_path / "sans_ext")))
    win = _AudioSongWindow(str(tmp_path))
    win._export_song_audio(0)
    _wait(win)
    assert audio.written[0][0] == str(tmp_path / "sans_ext.wav")
    print("  extension .wav ajoutée : OK")

def test_song_audio_render_error_reported(tmp_path, audio, monkeypatch):
    audio.install(Dialogs(path=str(tmp_path / "s.wav")))
    def boom(**kw):
        raise RuntimeError("panne")
    monkeypatch.setattr(audio_export, "render_song", boom)
    win = _AudioSongWindow(str(tmp_path))
    win._export_song_audio(0)
    _wait(win)
    assert win.statuses[-1] == "ERREUR export audio : panne"
    print("  erreur de rendu : annoncée : OK")

def test_audio_report_unit_and_detail_defaults(tmp_path):
    """Sans unit ni detail : le compte rendu d'un pattern, inchangé."""
    win = _AudioSongWindow(str(tmp_path))
    res = audio_export.RenderResult(np.zeros((SR, 2), np.float32), SR, SR, 0, False, 1)
    assert win._audio_export_report("Pattern 02", "/x/p.wav", res, 1, 0, 0.0, 0.0, []) == \
        "Pattern 02 exporté en WAV : p.wav — 1,00 s, pattern + résonance (aucune), 16 bits"
    assert win._audio_export_report("Song 01", "/x/s.wav", res, 1, 0, 0.0, 0.0, [],
                                    unit="song", detail="3 patterns") == \
        "Song 01 exporté en WAV : s.wav (3 patterns) — 1,00 s, song + résonance (aucune), 16 bits"
    print("  compte rendu : unité et précision, pattern inchangé : OK")

@pytest.fixture
def wx_app_alive():
    """test_midi_export_ui.py, qui passe avant ce fichier, détruit la wx.App
    de session (make_km / teardown) : en recréer une au besoin, gardée
    dans le module (sans référence, elle serait aussitôt libérée), sans la
    détruire ensuite."""
    global _APP
    if wx.GetApp() is None:
        _APP = wx.App(False)
    yield


_APP = None


def test_audio_dialog_end_label_for_song(wx_app_alive):
    for kw, label in (({}, "Fin : Pattern + résonance"),
                      ({"source_idx": AudioExportDialog.SOURCE_SONG}, "Fin : Song + résonance")):
        dlg = AudioExportDialog(None, 1, **kw)
        try:
            assert dlg._end_lb.GetString(0) == "Fin : Boucle exacte (résonance repliée)"
            assert dlg._end_lb.GetString(1) == label
            assert dlg.get_end_idx() == 1
        finally:
            dlg.Destroy()
    print("  dialogue : « Song + résonance » pour un song, pattern inchangé : OK")

def test_song_window_alt_shift_w_exports_song_audio():
    stub, calls = _song_window_stub()
    SongWindow._on_key(stub, FakeEvent(key=ord('W'), alt=True, shift=True))
    SongWindow._on_key(stub, FakeEvent(key=ord('W'), ukey=ord('w'), alt=True, shift=True))
    assert calls == [("W", 4, {"parent": stub, "status": stub._set_status})] * 2
    for evt in (FakeEvent(key=ord('W'), alt=True),
                FakeEvent(key=ord('W'), shift=True)):
        SongWindow._on_key(stub, evt)
        assert evt.skipped
    assert len(calls) == 2
    print("  fenêtre Songs : Alt+Shift+W exporte le song en audio ; Alt+W, Shift+W non : OK")

def test_song_audio_real_render_to_file(tmp_path, monkeypatch):
    """Vrai routeur, vrai rendu, vrai fichier : pattern courant (2 s à
    120 BPM) puis un pattern à 60 BPM (4 s)."""
    monkeypatch.setattr(mwp.wx, "CallAfter", lambda fn, *a, **k: fn(*a, **k))
    wav = str(tmp_path / "imp.wav")
    x = np.zeros(2000, np.float32)
    x[0] = 0.5
    sf.write(wav, x, SR)
    drv = Mixer()
    snd = SoundManager([wav] * 16, wav, wav, driver=drv)
    snd.load_sounds()
    rack = Rack()
    rack.set_slot(0, InstrumentType.KIT, "Kit", {})
    d = Dialogs(path=str(tmp_path / "song"), opts=(1, 2, False, 2, -14))
    monkeypatch.setattr(mwp.wx, "FileDialog", d.FileDlg)
    monkeypatch.setattr(mwp, "AudioExportDialog", d.OptsDlg)
    win = _AudioSongWindow(str(tmp_path))
    win._router = TrackRouter(rack, str(tmp_path), snd, lambda m: None, driver=drv)
    win._router.set_playback_kb("major", 48)
    win._player.volume, win._player.pan, win._player.bpm = 100, 0, 120
    live = win._player._pattern
    live._tape = [[] for _ in live._tape]
    live._tape[0].append(TapeEvent(ETYPE_GRID, payload={"pad": 0, "vel": 100}, time=4))
    b = win._pattern_list[1]
    b._tape = [[] for _ in b._tape]
    b._track_slots = [0] * len(b._track_slots)
    b._tape[0].append(TapeEvent(ETYPE_GRID, payload={"pad": 0, "vel": 100}, time=8))
    win._export_song_audio(0)
    _wait(win)
    y, sr = sf.read(str(tmp_path / "song.wav"), dtype="float32")
    assert sf.info(str(tmp_path / "song.wav")).subtype == "FLOAT"
    assert len(y) == 6 * SR
    assert list(np.flatnonzero(np.abs(y[:, 0]) > 1e-3)) == [round(0.5 * SR), 4 * SR]
    assert win.statuses[-1].startswith("Song 01 exporté en WAV : song.wav (2 patterns) — 6,00 s")
    print("  rendu réel jusqu'au fichier : longueur et positions : OK")



def test_song_selected_tracks_mutes_and_solos(tmp_path, audio):
    """Source Song (15b1, X6, X7) : pistes sélectionnées appliquées à chaque
    pattern, Mutes / Solos transmis au rendu."""
    audio.install(Dialogs(path=str(tmp_path / "s.wav"), only=True, mutes=False, solos=False))
    win = _AudioSongWindow(str(tmp_path))
    win._player._cur_track = 0
    win._track_editor._sel_tracks = {0, 6}
    win._export_song_audio(0)
    _wait(win)
    kw, = audio.rendered
    assert kw["tracks"] == {0, 6}
    assert (kw["use_mutes"], kw["use_solos"]) == (False, False)


def test_song_all_tracks_by_default(tmp_path, audio):
    audio.install(Dialogs(path=str(tmp_path / "s.wav")))
    win = _AudioSongWindow(str(tmp_path))
    win._export_song_audio(0)
    _wait(win)
    kw, = audio.rendered
    assert kw["tracks"] is None and (kw["use_mutes"], kw["use_solos"]) == (True, True)


def test_song_window_song_used_not_the_current_one(tmp_path, audio):
    d = audio.install(Dialogs(path=str(tmp_path / "s.wav")))
    win = _AudioSongWindow(str(tmp_path))
    win._cur_song_idx = 0
    win._export_song_audio(2)                                 # song de la fenêtre Songs
    _wait(win)
    assert d.file_kw["defaultFile"] == "Song_03.wav"
    assert d.opts_args[2]["source_labels"][1] == "Song courant (Song_03, 1 pattern)"
    assert [seg.pattern_idx for seg in audio.rendered[0]["segments"]] == [1]


def test_song_stems_per_track_named_from_first_pattern(tmp_path, audio, monkeypatch):
    """Stems d'un song (2m1, E3) : render_song par piste ; nom du slot du
    premier pattern où la piste n'est pas vide."""
    audio.install(Dialogs(path=str(tmp_path / "Song_01.wav"), output=1))
    rendered = []
    def render(**kw):
        rendered.append(kw.get("tracks"))
        return audio_export.RenderResult(np.full((SR, 2), 0.1, np.float32), SR, SR, 0,
                                         False, 1)
    monkeypatch.setattr(audio_export, "render_song", render)
    win = _AudioSongWindow(str(tmp_path))
    pont = win._pattern_list[1]
    pont._track_slots[6] = KIT
    pont._tape[6].append(TapeEvent(ETYPE_KIT, payload={"note": 36, "vel": 100}, time=0))
    win._export_song_audio(0)
    _wait(win)
    assert rendered == [None, {0}, {1}, {2}, {6}]
    assert [os.path.basename(w[0]) for w in audio.written] == [
        "Song_01_01_Piano_1.wav", "Song_01_02_TR-707.wav", "Song_01_03_DrawbarOrgan.wav",
        "Song_01_07_TR-707.wav"]
    assert all(os.path.dirname(w[0]) == str(tmp_path / "Song_01") for w in audio.written)
    assert win.statuses[-1].startswith(
        "Song 01 exporté en WAV : 4 pistes séparées dans Song_01/ (2 patterns) — 1,00 s")
    print("  stems d'un song : une piste par rendu, nom du premier pattern où elle joue : OK")



def test_song_kit_tracks_of_default_pattern_on_channel_10(tmp_path):
    """Cas signalé à l'essai : un pattern créé sans réglage (toutes ses
    pistes sur le kit du slot 0, canaux 1, 2, 3…) jouait sa batterie sur un
    instrument mélodique. Dans le song, ses pistes kit sortent au canal 10,
    celles des autres patterns gardent leur canal."""
    win = _SongWindow(str(tmp_path))
    pont = win._pattern_list[1]
    pont._track_slots = [KIT] * len(pont._track_slots)
    pont._track_channels = [Pattern.default_channel(t) for t in range(len(pont._track_channels))]
    pont._tape = [[] for _ in pont._tape]
    pont._tape[0].append(TapeEvent(ETYPE_GRID, payload={"pad": 0, "vel": 100}, time=0))
    pont._tape[2].append(TapeEvent(ETYPE_GRID, payload={"pad": 1, "vel": 100}, time=4))
    path = str(tmp_path / "s.mid")
    _export(win, path)
    mid = mido.MidiFile(path)
    by_name = {}
    for tr in mid.tracks[1:]:
        by_name[tr.name] = [(at, m.channel) for at, m in _abs(tr) if m.type == "note_on"]
    pont_start = 4 * 480
    piano = by_name["Piano 1"]                      # piste 1 : piano dans Pat_01, kit dans Pont
    assert all(ch == 0 for at, ch in piano if at < pont_start)
    assert [ch for at, ch in piano if at >= pont_start] == [9]
    organ = by_name["DrawbarOrgan"]                 # piste 3 : orgue dans Pat_01, kit dans Pont
    assert all(ch == 2 for at, ch in organ if at < pont_start)
    assert [ch for at, ch in organ if at >= pont_start] == [9]
    print("  song : pistes kit d'un pattern créé sans réglage au canal 10 : OK")



# ---------------------------------------------------------------------------
# Choix « Pattern courant / Song courant » (Phase 8 étape 4c1, § 4a X1-X8)
# ---------------------------------------------------------------------------

from ui.dialogs import ExportTargetDialog


class _TargetDlg:
    """Faux ExportTargetDialog : note ses ouvertures, rend target (ou Annuler)."""
    opened = []

    def __init__(self, target=0, ok=True):
        self.target, self.ok = target, ok

    def install(self, monkeypatch):
        fake = self
        class Dlg:
            TARGET_PATTERN, TARGET_SONG = 0, 1
            def __init__(self, parent, title, pattern_label, song_label, target_idx=0):
                _TargetDlg.opened.append(dict(parent=parent, title=title, pattern=pattern_label,
                                              song=song_label, target_idx=target_idx))
            def ShowModal(self):      return wx.ID_OK if fake.ok else wx.ID_CANCEL
            def get_target_idx(self): return fake.target
            def Destroy(self):        pass
        _TargetDlg.opened = []
        monkeypatch.setattr(mwp, "ExportTargetDialog", Dlg)
        return self


def _target_window(tmp_path, **kw):
    win = _AudioSongWindow(str(tmp_path), **kw)
    win._cur_song_idx = 0
    win.exports = []
    win._export_midi       = lambda parent=None, status=None: win.exports.append(("midi", parent, status))
    win._export_audio      = lambda parent=None, status=None: win.exports.append(("wav", parent, status))
    win._export_song_midi  = lambda idx, parent=None, status=None: win.exports.append(("song midi", idx, parent, status))
    win._export_song_audio = lambda idx, parent=None, status=None: win.exports.append(("song wav", idx, parent, status))
    return win


def test_target_labels(tmp_path):
    win = _AudioSongWindow(str(tmp_path), name="Mon song")
    win._cur_song_idx = 0
    assert win._export_target_labels() == ("Pat_01", "Song_01 Mon song, 2 patterns")
    win._pattern_list[0]._name = "Intro"
    win._cur_song_idx = 2                                 # un pattern
    assert win._export_target_labels() == ("Pat_01 Intro", "Song_03, 1 pattern")
    win._cur_song_idx = 1                                 # vide
    assert win._export_target_labels()[1] == "Song_02, vide"
    print("  libellés : pattern courant, song courant (patterns, vide) : OK")


def test_target_dialog(wx_app_alive):
    dlg = ExportTargetDialog(None, "Exporter en MIDI", "Pat_02 Intro", "Song_01, 3 patterns", 1)
    ended = []
    dlg.EndModal = ended.append
    try:
        assert dlg.GetTitle() == "Exporter en MIDI"
        assert [dlg._target_lb.GetString(i) for i in range(2)] == [
            "Exporter : Pattern courant (Pat_02 Intro)", "Exporter : Song courant (Song_01, 3 patterns)"]
        assert dlg.get_target_idx() == ExportTargetDialog.TARGET_SONG
        dlg._target_lb.SetSelection(0)
        assert dlg.get_target_idx() == ExportTargetDialog.TARGET_PATTERN
        dlg._target_lb.ProcessEvent(wx.CommandEvent(wx.EVT_LISTBOX_DCLICK.typeId,
                                                    dlg._target_lb.GetId()))
        assert ended == [wx.ID_OK]
    finally:
        dlg.Destroy()
    dlg = ExportTargetDialog(None, "Exporter en WAV", "p", "s", 7)
    try:
        assert dlg.get_target_idx() == 1                  # borné
    finally:
        dlg.Destroy()
    print("  dialogue : titre, lignes, sélection, Entrée valide, bornes : OK")


@pytest.mark.parametrize("target, expected", [(0, "midi"), (1, "song midi")])
def test_midi_choose_dispatches(tmp_path, monkeypatch, target, expected):
    _TargetDlg(target).install(monkeypatch)
    win = _target_window(tmp_path)
    win._cur_song_idx = 2
    said, parent = [], object()
    win._export_midi_choose(parent=parent, status=said.append)
    opened, = _TargetDlg.opened
    assert opened["title"] == "Exporter en MIDI" and opened["parent"] is parent
    assert opened["target_idx"] == 0                      # premier export : pattern
    kind, *rest = win.exports[0]
    assert kind == expected and rest[-2:] == [parent, said.append]
    if target == 1:
        assert rest[0] == 2                               # song courant
    print("  Alt+Shift+E : pattern ou song courant, parent et statut transmis : OK")


def test_audio_choose_no_longer_asks_pattern_or_song(tmp_path, monkeypatch):
    """15b1 (X1) : Alt+Shift+W ouvre directement le dialogue d'export audio
    (source dedans) ; le choix ne sert plus qu'à Alt+Shift+E."""
    _TargetDlg(1).install(monkeypatch)
    win = _target_window(tmp_path)
    opened = []
    win._export_audio_dialog = lambda source, parent=None, status=None, editor=False: \
        opened.append((source, parent, status, editor))
    said, parent = [], object()
    win._export_audio_choose(parent=parent, status=said.append)
    assert _TargetDlg.opened == []
    assert opened == [(win._audio_src, parent, said.append, False)]


def test_midi_choice_kept_and_not_touched_by_wav(tmp_path, monkeypatch):
    _TargetDlg(1).install(monkeypatch)
    win = _target_window(tmp_path)
    win._export_audio_dialog = lambda *a, **k: None
    win._export_midi_choose()
    win._export_audio_choose()
    win._export_midi_choose()
    assert [o["target_idx"] for o in _TargetDlg.opened] == [0, 1]   # gardé pour le MIDI
    assert win._export_target == 1


def test_choose_cancelled(tmp_path, monkeypatch):
    _TargetDlg(1, ok=False).install(monkeypatch)
    win = _target_window(tmp_path)
    win._export_target = 0
    win._export_midi_choose()
    assert win.exports == []
    assert win.statuses == ["Export MIDI annulé"]
    assert win._export_target == 0                        # inchangé


def test_audio_choose_refused_while_export_running(tmp_path, monkeypatch):
    _TargetDlg(0).install(monkeypatch)
    win = _target_window(tmp_path)
    win._audio_export_thread = SimpleNamespace(is_alive=lambda: True)
    win._export_audio_choose()
    assert _TargetDlg.opened == [] and win.exports == []
    assert win.statuses == ["Export audio déjà en cours"]
    print("  export audio en cours : refusé avant la question : OK")


def test_choose_empty_song_refused(tmp_path, monkeypatch):
    """X8 : le song courant vide reste proposé ; le choisir donne le refus
    habituel, sans dialogue de fichier (MIDI : dialogue de choix ; audio :
    source Song du dialogue d'export, 15b1)."""
    _TargetDlg(1).install(monkeypatch)
    d = Dialogs(source=AudioExportDialog.SOURCE_SONG)
    monkeypatch.setattr(mwp, "AudioExportDialog", d.OptsDlg)
    win = _AudioSongWindow(str(tmp_path))
    win._cur_song_idx = 1
    opened = []
    monkeypatch.setattr(mwp.wx, "FileDialog", lambda *a, **k: opened.append(a))
    win._export_midi_choose()
    win._export_audio_choose()
    assert _TargetDlg.opened[0]["song"] == "Song_02, vide"
    assert d.opts_args[2]["source_labels"][1] == "Song courant (Song_02, vide)"
    assert opened == []
    assert win.statuses == ["Song vide — ajoutez des patterns dans la fenêtre Songs"] * 2
    print("  song courant vide : proposé, puis refusé : OK")


def test_choose_song_end_to_end_writes_song_midi(tmp_path, monkeypatch):
    """De bout en bout : Alt+Shift+E, « Song courant », vrai export du song."""
    _TargetDlg(1).install(monkeypatch)
    win = _AudioSongWindow(str(tmp_path), name="Mon song")
    win._cur_song_idx = 0
    path = str(tmp_path / "s.mid")
    seen = {}
    monkeypatch.setattr(mwp.wx, "FileDialog", _fake_file_dialog(wx.ID_OK, path, seen))
    win._export_midi_choose()
    assert seen["title"] == "Exporter le song en MIDI…"
    assert win.statuses == ["Song 01 exporté : s.mid (2 patterns)"]
    assert [m.text for m in mido.MidiFile(path).tracks[0] if m.type == "marker"] == ["Pat_01", "Pont"]
    print("  de bout en bout : Alt+Shift+E puis Song courant, fichier du song écrit : OK")


def test_choose_pattern_end_to_end_writes_pattern_midi(tmp_path, monkeypatch):
    _TargetDlg(0).install(monkeypatch)
    win = _AudioSongWindow(str(tmp_path))
    win._cur_song_idx = 0
    path = str(tmp_path / "p.mid")
    seen = {}
    monkeypatch.setattr(mwp.wx, "FileDialog", _fake_file_dialog(wx.ID_OK, path, seen))
    win._export_midi_choose()
    assert seen["title"] == "Exporter le pattern en MIDI…"
    assert win.statuses == ["Pattern 01 exporté : p.mid"]
    assert not [m for m in mido.MidiFile(path).tracks[0] if m.type == "marker"]
    print("  de bout en bout : Alt+Shift+E puis Pattern courant, fichier du pattern écrit : OK")
