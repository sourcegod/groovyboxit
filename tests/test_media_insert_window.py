#python3
"""
    File: tests/test_media_insert_window.py
    Insérer un media dans l'appli (Phase 9 étape 21g1, tests de 21f1 et
    21f2, docs/DESIGN.md § Phase 9 étape 21a1 M1-M12, avenant 21f2) — vraie
    fenêtre principale, projet dans un dossier temporaire, navigateur et
    dialogue MIDI factices (jamais de vraie boîte modale) :
    - menu Insertion (premier élément, fenêtre principale) et élément Media
      de l'Explorateur, focus relevé avant l'Explorateur ;
    - navigateur : arguments (dossier de départ, types, formats, titre,
      bouton, case, filtre), choix gardés pour la session même après
      Annuler ; MP3 retiré si libsndfile ne le lit pas ;
    - Entrée : piste courante (audio sur piste audio, MIDI sur piste MIDI
      avec son canal), sinon nouvelles pistes après elle ; bouton Insérer :
      nouvelles pistes (noms, canaux, slot : Banque du Rack ou slot de la
      courante) ; un media par piste ou bout à bout ;
    - dialogue MIDI : médias passés, case gardée pour la session, Annuler ;
      tempo du fichier inséré (player et store) ou non ;
    - copie WAV dans Audios, pattern allongé, annonce (position, tempo,
      allongement, signature et mix ignorés), titre d'Undo, Ctrl+Z ;
    - refus : ligne Master, enregistrement, piste courante gelée, maximum
      de pistes, fichier illisible, copie ratée (copies retirées), projet
      sans nom (Enregistrer sous annulé) ; lecture arrêtée avant ;
    - MidiInsertDialog et midi_summary.
    Date: Sun, 13/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import mido
import numpy as np
import pytest
import soundfile as sf
import wx

import ui.mw_media as mw_media
import ui.mw_pads as mw_pads
from audio import audio_takes
from mediabrowser import MediaBrowserDialog, listing
from midi.midi_import import read_midi_file
from pattern import ETYPE_AUDIO, ETYPE_GRID, ETYPE_PATCH, ETYPE_PGM, TapeEvent
from test_add_tracks_window import _main_window, win, _store          # noqa: F401
from ui import menu_bar
from ui.dialogs_media import MidiInsertDialog, midi_summary

pytestmark = pytest.mark.gui

SR = 44100


# ----------------------------------------------------------------------
# Fichiers et faux dialogues
# ----------------------------------------------------------------------

def _wav(path, seconds=1.0, channels=1, sr=SR):
    sf.write(str(path), np.zeros((int(seconds * sr), channels)), sr, subtype="PCM_16")
    return str(path)


def _mid(path, notes=((0, 40, 1920),), channel=1, bpm=None, tracks=None,
         signature=None, cc7=None):
    """.mid de type 1, 480 PPQ ; notes (début, note, durée) en ticks ;
    tracks : [(canal, nom, notes)] pour plusieurs pistes."""
    mid = mido.MidiFile(ticks_per_beat=480)
    meta = mido.MidiTrack()
    mid.tracks.append(meta)
    if bpm is not None:
        meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
    if signature is not None:
        meta.append(mido.MetaMessage("time_signature", numerator=signature[0],
                                     denominator=signature[1], time=0))
    for ch, name, nts in (tracks or [(channel, None, notes)]):
        tr = mido.MidiTrack()
        mid.tracks.append(tr)
        if name:
            tr.append(mido.MetaMessage("track_name", name=name, time=0))
        if cc7 is not None:
            tr.append(mido.Message("control_change", control=7, value=cc7, channel=ch, time=0))
        evs = []
        for start, note, dur in nts:
            evs.append((start, 1, mido.Message("note_on", note=note, velocity=100, channel=ch)))
            evs.append((start + dur, 0, mido.Message("note_off", note=note, velocity=0,
                                                     channel=ch)))
        now = 0
        for t, _o, msg in sorted(evs, key=lambda e: (e[0], e[1])):
            tr.append(msg.copy(time=t - now))
            now = t
    mid.save(str(path))
    return str(path)


class FakeBrowser:
    """Navigateur factice : réponse donnée (classe), arguments notés."""
    seen = []
    answer = {}

    def __init__(self, parent, **kw):
        self.kw = kw
        FakeBrowser.seen.append(kw)
        a = FakeBrowser.answer
        self._dir = a.get("dir", kw["start"])
        self._filter = a.get("filter", kw["filter_label"] or "Medias (Audio, MIDI)")
        self._sort = a.get("sort", (kw["sort"], kw["descending"]))      # 23h1
        self._option = a.get("option", kw["option"])

    def ShowModal(self):
        return wx.ID_OK if FakeBrowser.answer.get("ok", True) else wx.ID_CANCEL

    def get_dir(self):     return self._dir
    def get_filter_label(self):  return self._filter
    def get_filter(self):  return 0 if self._filter == "Medias (Audio, MIDI)" else 1
    def get_sort(self):    return self._sort
    def get_option(self):  return self._option
    def get_mode(self):    return FakeBrowser.answer.get("mode", MediaBrowserDialog.ENTER)
    def get_autoplay(self):  return FakeBrowser.answer.get("autoplay", self.kw.get("autoplay"))
    def get_loop(self):      return FakeBrowser.answer.get("loop", self.kw.get("loop"))
    def get_volume_db(self): return FakeBrowser.answer.get("volume_db", self.kw.get("volume_db"))

    def get_entries(self):
        return [listing.Entry(os.path.basename(p), p, listing.kind_of(p))
                for p in FakeBrowser.answer.get("paths", [])]

    def Destroy(self):     pass


class FakeMidiDialog:
    """Dialogue MIDI factice : réponse donnée, médias et case notés."""
    seen = []
    ok, tempo = True, False

    def __init__(self, parent, media, with_tempo):
        FakeMidiDialog.seen.append(([m.name for m in media], with_tempo))

    def ShowModal(self):      return wx.ID_OK if FakeMidiDialog.ok else wx.ID_CANCEL
    def get_with_tempo(self): return FakeMidiDialog.tempo
    def Destroy(self):        pass


@pytest.fixture
def media(win, tmp_path, monkeypatch):
    """Projet nommé dans tmp_path/proj ; fichiers sources dans tmp_path/src ;
    pattern de 2 mesures de 16 pas, 100 BPM ; piste 3 (indice 2) avec une
    frappe ; navigateur et dialogue MIDI factices ; choix de session remis."""
    proj = tmp_path / "proj"
    src = tmp_path / "src"
    proj.mkdir()
    src.mkdir()
    monkeypatch.setattr(win, "_project_path", str(proj / "p.gvp"))
    monkeypatch.setattr(win, "_audio_dir", "")
    monkeypatch.setattr(win, "_media_browser_factory", FakeBrowser)
    monkeypatch.setattr(win, "_midi_insert_dialog_factory", FakeMidiDialog)
    cfg = win._cfg                    # préférences à part : dossier et réglages écrits (22j1)
    monkeypatch.setattr(cfg, "_prefs_path", str(tmp_path / "preferences.json"))
    monkeypatch.setattr(cfg, "_prefs", {})
    monkeypatch.setattr(cfg, "_data", dict(cfg._data))
    for name, value in (("_media_dir", None),
                        ("_media_separate", True), ("_media_with_tempo", False)):
        monkeypatch.setattr(win, name, value, raising=False)
    monkeypatch.setattr(FakeBrowser, "seen", [])
    monkeypatch.setattr(FakeBrowser, "answer", {})
    monkeypatch.setattr(FakeMidiDialog, "seen", [])
    monkeypatch.setattr(FakeMidiDialog, "ok", True)
    monkeypatch.setattr(FakeMidiDialog, "tempo", False)
    win.refocused = []
    monkeypatch.setattr(win, "_reader_refocus",
                        lambda window=None, before=None: win.refocused.append(before))
    win._resize_live_pattern(2, 16)
    win._player._pattern._tape[2].append(
        TapeEvent(ETYPE_GRID, payload={"pad": 1, "vel": 100}, time=4))
    win._player._resume_offset = 0.0
    return src


def _audio_track(win, t):
    """Piste t audio partout (routeur, pattern joué, store)."""
    for pat in (win._player._pattern, _store(win)):
        kinds = list(pat._track_kinds)
        kinds[t] = "audio"
        pat._track_kinds = kinds
    win._router._track_kinds[t] = "audio"


def _clips(win, t):
    return [e for e in win._player._pattern._tape[t] if e.etype == ETYPE_AUDIO]


def _notes(win, t):
    return [e for e in win._player._pattern._tape[t] if e.etype == ETYPE_PATCH]


def _undo_count(win):
    return len(win._undo.history_list())


# ----------------------------------------------------------------------
# Menu et Explorateur (M1)
# ----------------------------------------------------------------------

def test_menu_item_first_of_insertion_main_window_only():
    title, letter, items = next(m for m in menu_bar.MENUS if m[0] == "Insertion")
    first = items[0]
    assert first.label == "Insérer un &media…"
    assert first.call == "_insert_media_dialog"
    assert first.windows == (menu_bar.MAIN,)
    assert not first.accel


def test_explorer_media_dispatches_with_focus_taken_before(win, media, monkeypatch):
    """Essai de 21f1 : le focus est relevé avant l'Explorateur (après lui,
    il n'y avait plus de widget et le focus allait à la grille)."""
    focus = {"w": win._track_list}
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: focus["w"]))

    class FakeExplorer:
        def __init__(self, parent):
            pass

        def ShowModal(self):
            focus["w"] = None                     # l'Explorateur fermé : plus de focus
            return wx.ID_OK

        def get_selection(self):
            return "Media"

        def Destroy(self):
            pass
    monkeypatch.setattr(mw_pads, "ExplorerDialog", FakeExplorer)
    FakeBrowser.answer = {"paths": [_wav(media / "voix.wav")], "mode": MediaBrowserDialog.ACTION}
    win._open_explorer()
    assert len(FakeBrowser.seen) == 1
    assert win.refocused == [win._track_list]


def test_menu_path_takes_focus_itself(win, media, monkeypatch):
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: win._track_list))
    FakeBrowser.answer = {"paths": [_wav(media / "voix.wav")], "mode": MediaBrowserDialog.ACTION}
    assert win._insert_media_dialog() == [1]
    assert win.refocused == [win._track_list]


# ----------------------------------------------------------------------
# Navigateur : arguments et choix de session (M2, M12, 21f2)
# ----------------------------------------------------------------------

def test_browser_arguments_first_time(win, media):
    FakeBrowser.answer = {"ok": False}
    assert win._insert_media_dialog() == []
    kw = FakeBrowser.seen[0]
    assert kw["start"] == os.path.dirname(win._project_path)
    assert kw["title"] == "Insérer un media"
    assert kw["action_label"] == "&Insérer"
    assert kw["option_label"] == "&Un media par piste"
    assert kw["option"] is True and kw["filter_label"] is None             # première ligne (23h1)
    assert (kw["sort"], kw["descending"]) == ("name", False)
    assert kw["kinds"][".mid"] == listing.MIDI and kw["kinds"][".wav"] == listing.AUDIO
    assert kw["formats"] == listing.AUDIO_FORMATS
    assert win.statuses[-1] == "Insertion de media annulée"


def test_session_choices_kept_even_after_cancel(win, media):
    FakeBrowser.answer = {"ok": False, "dir": str(media), "filter": "MIDI", "option": False,
                          "sort": ("size", True)}
    win._insert_media_dialog()
    FakeBrowser.answer = {"ok": False}
    win._insert_media_dialog()
    kw = FakeBrowser.seen[1]
    assert (kw["start"], kw["filter_label"], kw["option"]) == (str(media), "MIDI", False)
    assert (kw["sort"], kw["descending"]) == ("size", True)                # préférences (23h1)


def test_vanished_session_dir_falls_back_to_project_dir(win, media):
    win._media_dir = str(media / "parti")
    FakeBrowser.answer = {"ok": False}
    win._insert_media_dialog()
    assert FakeBrowser.seen[0]["start"] == os.path.dirname(win._project_path)


def test_ok_without_entries_is_cancel(win, media):
    FakeBrowser.answer = {"paths": []}
    n = _undo_count(win)
    assert win._insert_media_dialog() == []
    assert win.statuses[-1] == "Insertion de media annulée" and _undo_count(win) == n


def test_browser_types_without_mp3(monkeypatch):
    assert ".mp3" in mw_media.browser_types()[0]
    monkeypatch.setattr(mw_media.sf, "available_formats", lambda: {"WAV": "", "FLAC": ""})
    assert not mw_media.mp3_readable()
    kinds, formats = mw_media.browser_types()
    assert ".mp3" not in kinds and ".wav" in kinds and ".mid" in kinds
    assert [f[0] for f in formats] == ["AIFF", "FLAC", "OGG", "WAV"]

    def broken():
        raise RuntimeError("libsndfile")
    monkeypatch.setattr(mw_media.sf, "available_formats", broken)
    assert not mw_media.mp3_readable()


def test_browser_without_mp3_passed_to_dialog(win, media, monkeypatch):
    monkeypatch.setattr(mw_media.sf, "available_formats", lambda: {"WAV": ""})
    FakeBrowser.answer = {"ok": False}
    win._insert_media_dialog()
    kw = FakeBrowser.seen[0]
    assert ".mp3" not in kw["kinds"] and "MP3" not in [f[0] for f in kw["formats"]]


def test_mode_and_option_of_the_browser_used(win, media):
    a, b = _wav(media / "a.wav", 1.2), _wav(media / "b.wav", 1.2)   # 1,2 s = 8 pas à 100 BPM
    FakeBrowser.answer = {"paths": [a, b], "mode": MediaBrowserDialog.ACTION, "option": False}
    assert win._insert_media_dialog() == [1]                  # bout à bout, une piste
    assert [c.time for c in _clips(win, 1)] == [0, 8]


def test_enter_in_browser_puts_media_on_current_track(win, media):
    _audio_track(win, 0)
    FakeBrowser.answer = {"paths": [_wav(media / "a.wav")], "mode": MediaBrowserDialog.ENTER}
    assert win._insert_media_dialog() == [0]
    FakeBrowser.answer["mode"] = MediaBrowserDialog.ACTION
    assert win._insert_media_dialog() == [1]


# ----------------------------------------------------------------------
# Audio (M5, M6, M7)
# ----------------------------------------------------------------------

def test_audio_enter_on_audio_track(win, media):
    _audio_track(win, 0)
    win._player._resume_offset = 16.0                         # 2:1:1
    n = win._router.num_tracks
    assert win._insert_media([_wav(media / "voix.wav", 2.0)],
                             on_current=True) == [0]
    assert win._router.num_tracks == n
    clip, = _clips(win, 0)
    assert clip.time == 16 and clip.payload["file"] == "Audios/voix.wav"
    assert clip.payload["length"] == 2 * SR
    assert os.path.isfile(os.path.join(os.path.dirname(win._project_path), "Audios", "voix.wav"))
    assert win._undo.last_entry().title == "Insertion de 'voix.wav' : piste 1"
    assert win.statuses[-1].startswith("Insertion de 'voix.wav' : piste 1, à 2:1:1")
    assert _clips(win, 0) == [e for e in _store(win)._tape[0] if e.etype == ETYPE_AUDIO]


def test_audio_flac_copied_as_wav(win, media):
    _audio_track(win, 0)
    src = str(media / "voix.flac")
    sf.write(src, np.zeros((SR, 2)), SR, subtype="PCM_24")
    win._insert_media([src])
    clip, = _clips(win, 0)
    assert clip.payload["file"] == "Audios/voix.wav"
    path = os.path.join(os.path.dirname(win._project_path), clip.payload["file"])
    info = sf.info(path)
    assert (info.format, info.subtype, info.channels) == ("WAV", "PCM_24", 2)


def test_audio_enter_on_midi_track_goes_to_new_track_after(win, media):
    win._player._cur_track = 1
    n = win._router.num_tracks
    old_hit = list(win._player._pattern._tape[2])
    assert win._insert_media([_wav(media / "voix.wav")]) == [2]
    r, live = win._router, win._player._pattern
    assert r.num_tracks == n + 1 and live._track_kinds[2] == "audio" == r._track_kinds[2]
    assert live._track_names[2] == "voix"
    assert _clips(win, 2)[0].time == 0
    assert live._tape[3] == old_hit                           # piste 3 décalée en 4
    assert win._player._cur_track == 2
    assert win._undo.last_entry().title == "Insertion de 'voix.wav' : piste 3"


def test_audio_button_new_track_even_on_audio_track(win, media):
    _audio_track(win, 0)
    assert win._insert_media([_wav(media / "voix.wav")], on_current=False) == [1]
    assert not _clips(win, 0) and len(_clips(win, 1)) == 1


def test_audio_lengthens_pattern(win, media):
    _audio_track(win, 0)
    win._insert_media([_wav(media / "long.wav", 6.0)])        # 6 s à 100 BPM = 10 temps
    assert win._player._pattern._num_bars == 3 == _store(win)._num_bars
    # position à la fin du media, comme Reaper (essai de Phase 9 étape 30d1)
    assert win.statuses[-1].endswith("pattern allongé à 3 mesures ; position 3:3:1")
    assert win._player._current_offset() == 40                 # 10 temps


def test_separate_media_each_on_its_track(win, media):
    a, b = _wav(media / "a.wav"), _wav(media / "b.wav")
    assert win._insert_media([a, b], on_current=False, separate=True) == [1, 2]
    assert _clips(win, 1)[0].time == 0 == _clips(win, 2)[0].time
    assert win._undo.last_entry().title == "Insertion de 2 medias : pistes 2 à 3"
    assert win.statuses[-1].startswith("Insertion de 2 medias : pistes 2 à 3, à 1:1:1")


def test_chained_media_on_one_track(win, media):
    a, b = _wav(media / "a.wav", 1.2), _wav(media / "b.wav")   # 1,2 s = 8 pas à 100 BPM
    assert win._insert_media([a, b], on_current=False, separate=False) == [1]
    assert [c.time for c in _clips(win, 1)] == [0, 8]


def test_same_source_twice_numbered_copies(win, media):
    _audio_track(win, 0)
    a = _wav(media / "a.wav")
    win._insert_media([a])
    win._insert_media([a])
    assert sorted(c.payload["file"] for c in _clips(win, 0)) == ["Audios/a.wav", "Audios/a_2.wav"]


def test_one_undo_restores_everything_copy_kept(win, media):
    a, b = _wav(media / "a.wav"), _wav(media / "b.wav", 6.0)
    n, bars = win._router.num_tracks, win._player._pattern._num_bars
    tape2 = list(win._player._pattern._tape[2])
    win._insert_media([a, b], on_current=False)
    win._undo_action()
    live = win._player._pattern
    assert win._router.num_tracks == n and len(live._tape) == n
    assert live._num_bars == bars and live._tape[2] == tape2
    assert not _clips(win, 1)
    assert os.path.isfile(os.path.join(os.path.dirname(win._project_path), "Audios", "a.wav"))


# ----------------------------------------------------------------------
# MIDI (M5, M6, M8)
# ----------------------------------------------------------------------

def test_midi_enter_on_current_track_with_its_channel(win, media):
    """Canal de la piste = celui du routeur (21f3 : le pattern joué garde
    un canal périmé, ici 3 au lieu de 10 pour un kit)."""
    win._player._cur_track = 3
    win._router._track_channels[3] = 5
    path = _mid(media / "basse.mid", channel=9)
    assert win._insert_media([path]) == [3]
    note, = _notes(win, 3)
    assert note.channel == 5 and note.payload["note"] == 40 and note.time == 0
    assert note.dur == 2400                                    # 4 noires à 100 BPM
    assert FakeMidiDialog.seen == [(["basse"], False)]
    assert win._undo.last_entry().title == "Insertion de 'basse.mid' : piste 4"


def test_midi_on_kit_track_takes_router_channel_10(win, media):
    win._player._cur_track = 3
    assert win._router._track_channels[3] == 9 != win._player._pattern._track_channels[3]
    win._insert_media([_mid(media / "basse.mid")])
    assert _notes(win, 3)[0].channel == 9


def test_midi_dialog_cancel_changes_nothing(win, media):
    FakeMidiDialog.ok = False
    n = _undo_count(win)
    assert win._insert_media([_mid(media / "basse.mid")]) == []
    assert win.statuses[-1] == "Insertion de media annulée"
    assert _undo_count(win) == n and not _notes(win, 0)


def test_midi_one_dialog_for_all_midi_files(win, media):
    a, b = _mid(media / "a.mid"), _mid(media / "b.mid")
    w = _wav(media / "w.wav")
    win._insert_media([a, w, b], on_current=False)
    assert FakeMidiDialog.seen == [(["a", "b"], False)]


def test_midi_tempo_not_inserted_by_default(win, media):
    win._insert_media([_mid(media / "basse.mid", bpm=90)])
    assert win._player.bpm == 100 and win._player._pattern._tempo_changes == []
    assert "tempo" not in win.statuses[-1]


def test_midi_tempo_inserted_and_kept_for_the_session(win, media):
    FakeMidiDialog.tempo = True
    win._insert_media([_mid(media / "basse.mid", bpm=90)])
    p, store = win._player, _store(win)
    assert p.bpm == 90 and p._pattern._tempo_changes == [(16.0, 100)]   # fin du media
    assert (store._bpm, store._tempo_changes) == (90, [(16.0, 100)])
    assert "tempo du fichier inséré" in win.statuses[-1]
    win._insert_media([_mid(media / "b.mid")])
    assert FakeMidiDialog.seen[-1][1] is True
    win._undo_action()
    win._undo_action()
    assert p.bpm == 100 and p._pattern._tempo_changes == []


def test_midi_tempo_at_position(win, media):
    FakeMidiDialog.tempo = True
    win._player._resume_offset = 16.0
    win._insert_media([_mid(media / "basse.mid", bpm=90)])
    p = win._player
    assert p.bpm == 100 and p._pattern._tempo_changes == [(16.0, 90), (32.0, 100)]


def test_midi_button_one_track_per_file_track(win, media):
    path = _mid(media / "duo.mid", tracks=[(0, "Basse", [(0, 40, 480)]),
                                           (2, "Lead", [(480, 72, 480)])])
    assert win._insert_media([path], on_current=False) == [1, 2]
    live, r = win._player._pattern, win._router
    assert live._track_names[1:3] == ["Basse", "Lead"]
    assert live._track_channels[1:3] == [0, 2] == r._track_channels[1:3]
    assert r._track_kinds[1:3] == ["midi", "midi"]
    assert [n.time for n in _notes(win, 2)] == [4]
    assert win._undo.last_entry().title == "Insertion de 'duo.mid' : pistes 2 à 3"


def test_new_midi_tracks_take_current_slot_without_bank(win, media):
    win._router._track_slots[0] = 2
    win._insert_media([_mid(media / "a.mid")], on_current=False)
    assert win._router._track_slots[1] == 2


def test_new_midi_tracks_take_the_rack_bank_slot(win, media, monkeypatch):
    monkeypatch.setattr(win, "_import_bank_slot", lambda: (4, 0, False))
    win._insert_media([_mid(media / "a.mid")], on_current=False)
    assert win._router._track_slots[1] == 4
    assert win._player._pattern._track_slots[1] == 4 == _store(win)._track_slots[1]


def test_slot_never_created(win, media, monkeypatch):
    monkeypatch.setattr(win, "_import_bank_slot", lambda: (5, 0, True))
    before = [win._rack.get_slot(i).type for i in range(win._rack.NUM_SLOTS)]
    win._insert_media([_mid(media / "a.mid")], on_current=False)
    assert win._router._track_slots[1] == win._router._track_slots[0]
    assert [win._rack.get_slot(i).type for i in range(win._rack.NUM_SLOTS)] == before


def test_midi_report_signature_mix_header(win, media):
    path = _mid(media / "valse.mid", signature=(3, 4), cc7=90)
    win._insert_media([path])
    msg = win.statuses[-1]
    assert "signature 3/4 du fichier ignorée" in msg
    assert "volume et pan du fichier ignorés" in msg


def test_midi_moved_notes_announced(win, media):
    path = _mid(media / "fin.mid", notes=((50, 40, 480), (70, 41, 480)))
    win._insert_media([path])
    assert "2 notes déplacées au pas" in win.statuses[-1]


def test_midi_lengthens_pattern(win, media):
    path = _mid(media / "long.mid", notes=((0, 40, 480 * 10),))
    win._insert_media([path])
    assert win._player._pattern._num_bars == 3
    assert "pattern allongé à 3 mesures" in win.statuses[-1]


def test_new_midi_track_takes_header_volume_and_pan(win, media):
    path = str(media / "mix.mid")
    mid = mido.MidiFile(ticks_per_beat=480)
    tr = mido.MidiTrack()
    mid.tracks.append(tr)
    tr.append(mido.Message("control_change", control=7, value=64, channel=0, time=0))
    tr.append(mido.Message("control_change", control=10, value=127, channel=0, time=0))
    tr.append(mido.Message("note_on", note=40, velocity=100, channel=0, time=0))
    tr.append(mido.Message("note_off", note=40, velocity=0, channel=0, time=480))
    mid.save(path)
    win._insert_media([path], on_current=False)
    r, live = win._router, win._player._pattern
    assert (r._track_volumes[1], r._track_pans[1]) == (50, 100)
    assert (live._track_volumes[1], live._track_pans[1]) == (50, 100)
    assert "ignorés" not in win.statuses[-1]


def test_cut_at_max_bars_announced(win, media, monkeypatch):
    import pattern
    monkeypatch.setattr(pattern.Pattern, "MAX_BARS", 3)
    path = _mid(media / "long.mid", notes=((0, 40, 480), (480 * 16, 41, 480)))
    win._insert_media([path])
    assert win._player._pattern._num_bars == 3
    # fin coupée : position bornée à la fin du pattern (essai de 30d1)
    assert win.statuses[-1].endswith("fin coupée à 3 mesures, 1 événement perdu ; position 4:1:1")
    win._undo_action()
    assert win._player._current_offset() == 0      # Ctrl+Z : au point d'insertion (30d1)
    path = _mid(media / "long2.mid", notes=((0, 40, 480), (480 * 16, 41, 480), (480 * 17, 42, 480)))
    win._insert_media([path])
    assert win.statuses[-1].endswith("fin coupée à 3 mesures, 2 événements perdus ; position 4:1:1")


def test_nothing_to_insert(win, media):
    path = str(media / "vide.mid")
    mid = mido.MidiFile(ticks_per_beat=480)
    mid.tracks.append(mido.MidiTrack([mido.MetaMessage("end_of_track", time=0)]))
    mid.save(path)
    n = _undo_count(win)
    assert win._insert_media([path], on_current=False) == []
    assert win.statuses[-1] == "Insertion de media : rien à insérer" and win.beeps
    assert _undo_count(win) == n


def test_midi_header_program_at_position(win, media):
    path = str(media / "pgm.mid")
    mid = mido.MidiFile(ticks_per_beat=480)
    tr = mido.MidiTrack()
    mid.tracks.append(tr)
    tr.append(mido.Message("program_change", program=33, channel=0, time=0))
    tr.append(mido.Message("note_on", note=40, velocity=100, channel=0, time=0))
    tr.append(mido.Message("note_off", note=40, velocity=0, channel=0, time=480))
    mid.save(path)
    win._player._resume_offset = 8.0
    win._insert_media([path])
    pgm = [e for e in win._player._pattern._tape[0] if e.etype == ETYPE_PGM]
    assert len(pgm) == 1 and pgm[0].time == 8 and pgm[0].payload["program"] == 33


def test_midi_only_no_save_as_on_unnamed_project(win, media, monkeypatch):
    monkeypatch.setattr(win, "_project_path",
                        os.path.join(os.path.dirname(win._project_path), "noname_007.gvp"))
    monkeypatch.setattr(win, "_save_project_as", lambda: pytest.fail("Enregistrer sous"))
    assert win._insert_media([_mid(media / "a.mid")]) == [0]


# ----------------------------------------------------------------------
# Refus et erreurs (M4, M6)
# ----------------------------------------------------------------------

def _nothing_inserted(win, n_undo, n_tracks):
    assert _undo_count(win) == n_undo and win._router.num_tracks == n_tracks
    assert not any(_clips(win, t) for t in range(win._router.num_tracks))


def _freeze(win, monkeypatch, t):
    frozen = list(win._router._track_frozen)
    frozen[t] = {"kind": win._router._track_kinds[t]}
    monkeypatch.setattr(win._router, "_track_frozen", frozen)


def _max_tracks(win, monkeypatch, n):
    monkeypatch.setattr(type(win._cfg), "max_tracks", property(lambda self: n))


def test_refused_on_master_line(win, media, monkeypatch):
    monkeypatch.setattr(win, "_on_master_line", lambda: True)
    n, t = _undo_count(win), win._router.num_tracks
    assert win._insert_media_dialog() == []
    assert win._insert_media([_wav(media / "a.wav")]) == []
    assert FakeBrowser.seen == [] and win.statuses[-1] == "Master : sans objet"
    assert win.beeps
    _nothing_inserted(win, n, t)


def test_refused_while_recording(win, media):
    win._player.recording = True
    n, t = _undo_count(win), win._router.num_tracks
    assert win._insert_media_dialog() == []
    assert FakeBrowser.seen == []
    assert win.statuses[-1] == "Insertion de media : impossible pendant l'enregistrement"
    win._player.recording = False
    _nothing_inserted(win, n, t)


def test_refused_on_frozen_current_track(win, media, monkeypatch):
    _audio_track(win, 0)
    _freeze(win, monkeypatch, 0)
    n, t = _undo_count(win), win._router.num_tracks
    assert win._insert_media([_wav(media / "a.wav")]) == []
    assert win.statuses[-1] == "Insertion de media : piste 1 gelée" and win.beeps
    _nothing_inserted(win, n, t)
    assert not os.path.isdir(os.path.join(os.path.dirname(win._project_path), "Audios"))


def test_frozen_current_track_allowed_when_media_goes_to_new_tracks(win, media, monkeypatch):
    _freeze(win, monkeypatch, 0)
    assert win._insert_media([_wav(media / "a.wav")], on_current=False) == [1]


def test_refused_beyond_max_tracks(win, media, monkeypatch):
    _max_tracks(win, monkeypatch, win._router.num_tracks + 1)
    path = _mid(media / "trio.mid", tracks=[(0, "A", [(0, 40, 480)]), (1, "B", [(0, 41, 480)]),
                                            (2, "C", [(0, 42, 480)])])
    n, t = _undo_count(win), win._router.num_tracks
    assert win._insert_media([path], on_current=False) == []
    assert win.statuses[-1] == ("Insertion de media impossible : 3 nouvelles pistes, "
                                f"maximum {t + 1} pistes, 1 possible")
    _nothing_inserted(win, n, t)
    _max_tracks(win, monkeypatch, t)
    win._insert_media([_wav(media / "a.wav")], on_current=False)
    assert win.statuses[-1] == ("Insertion de media impossible : 1 nouvelle piste, "
                                f"maximum {t} pistes, aucune possible")


def test_unreadable_file_inserts_nothing(win, media):
    bad = media / "faux.wav"
    bad.write_text("pas un son")
    good = _wav(media / "a.wav")
    n, t = _undo_count(win), win._router.num_tracks
    assert win._insert_media([good, str(bad)], on_current=False) == []
    assert win.statuses[-1].startswith("Insertion de media : fichier illisible, faux.wav (")
    assert FakeMidiDialog.seen == []
    _nothing_inserted(win, n, t)


def test_unreadable_midi(win, media):
    bad = media / "faux.mid"
    bad.write_bytes(b"MThd pas du tout")
    assert win._insert_media([str(bad)]) == []
    assert "fichier illisible, faux.mid" in win.statuses[-1]


def test_failed_copy_removes_previous_copies(win, media, monkeypatch):
    real = audio_takes.import_media
    calls = []

    def flaky(src, project, audio_dir=""):
        calls.append(src)
        if len(calls) == 2:
            raise OSError("disque plein")
        return real(src, project, audio_dir)
    monkeypatch.setattr(audio_takes, "import_media", flaky)
    a, b = _wav(media / "a.wav"), _wav(media / "b.wav")
    n, t = _undo_count(win), win._router.num_tracks
    assert win._insert_media([a, b], on_current=False) == []
    assert win.statuses[-1] == "Insertion de media : copie impossible, b (disque plein)"
    assert os.listdir(os.path.join(os.path.dirname(win._project_path), "Audios")) == []
    _nothing_inserted(win, n, t)


def test_unnamed_project_save_as_cancelled(win, media, monkeypatch):
    monkeypatch.setattr(win, "_project_path",
                        os.path.join(os.path.dirname(win._project_path), "noname_007.gvp"))
    monkeypatch.setattr(win, "_save_project_as", lambda: False)
    n, t = _undo_count(win), win._router.num_tracks
    assert win._insert_media([_wav(media / "a.wav")], on_current=False) == []
    assert win.statuses[-1] == "Insertion de media annulée : projet sans nom"
    assert "Premier media audio : choisir le nom du projet" in win.statuses
    _nothing_inserted(win, n, t)


def test_unnamed_project_save_as_then_inserted(win, media, monkeypatch):
    folder = os.path.dirname(win._project_path)
    monkeypatch.setattr(win, "_project_path", os.path.join(folder, "noname_007.gvp"))

    def save_as():
        win._project_path = os.path.join(folder, "chanson.gvp")
        return True
    monkeypatch.setattr(win, "_save_project_as", save_as)
    assert win._insert_media([_wav(media / "a.wav")], on_current=False) == [1]
    assert os.path.isfile(os.path.join(folder, "Audios", "a.wav"))


def test_playback_stopped_first_position_kept(win, media, monkeypatch):
    stopped = []
    monkeypatch.setattr(win, "_stop_playback_for_render", lambda: stopped.append(1))
    win._player._resume_offset = 16.0
    win._insert_media([_wav(media / "a.wav")], on_current=False)
    assert stopped == [1] and _clips(win, 1)[0].time == 16


def test_selection_shifted_with_new_tracks(win, media):
    win._track_editor._sel_tracks = {0, 2}
    win._insert_media([_wav(media / "a.wav"), _wav(media / "b.wav")], on_current=False)
    assert win._track_editor._sel_tracks == {0, 4}


# ----------------------------------------------------------------------
# Textes
# ----------------------------------------------------------------------

def test_tracks_text():
    assert mw_media._tracks_text([2]) == "piste 3"
    assert mw_media._tracks_text([4, 2, 3]) == "pistes 3 à 5"
    assert mw_media._tracks_text([1, 4]) == "pistes 2, 5"


def test_midi_summary_and_dialog(win, tmp_path):
    one = read_midi_file(_mid(tmp_path / "basse.mid", bpm=90))
    two = read_midi_file(_mid(tmp_path / "duo.mid", tracks=[(0, "A", [(0, 40, 480)]),
                                                            (1, "B", [(0, 41, 240)])]))
    assert midi_summary([one]) == "basse : 1 piste, 4 noires, 90 BPM"
    assert midi_summary([two]) == "duo : 2 pistes, 1 noire, 120 BPM"
    dlg = MidiInsertDialog(win, [one])
    try:
        assert dlg.GetTitle() == "Insérer 'basse'"
        assert dlg._tempo.GetLabel() == "Insérer aussi le &tempo du fichier"
        assert dlg.get_with_tempo() is False
        assert dlg.get_summary() == "basse : 1 piste, 4 noires, 90 BPM"
        assert dlg.GetDefaultItem() is dlg.FindWindowById(wx.ID_OK)
    finally:
        dlg.Destroy()
    dlg = MidiInsertDialog(win, [one, two], with_tempo=True)
    try:
        assert dlg.GetTitle() == "Insérer 2 fichiers MIDI"
        assert dlg._tempo.GetLabel() == "Insérer aussi le &tempo des fichiers"
        assert dlg.get_with_tempo() is True
        assert dlg.get_summary().split("\n") == ["basse : 1 piste, 4 noires, 90 BPM",
                                                 "duo : 2 pistes, 1 noire, 120 BPM"]
    finally:
        dlg.Destroy()


def test_midi_summary_tempo_changes(tmp_path):
    path = str(tmp_path / "t.mid")
    mid = mido.MidiFile(ticks_per_beat=480)
    tr = mido.MidiTrack()
    mid.tracks.append(tr)
    tr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(80), time=0))
    tr.append(mido.Message("note_on", note=40, velocity=100, channel=0, time=0))
    tr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(100), time=480))
    tr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120), time=480))
    tr.append(mido.Message("note_off", note=40, velocity=0, channel=0, time=480))
    mid.save(path)
    assert midi_summary([read_midi_file(path)]) == \
        "t : 1 piste, 3 noires, 80 BPM puis 2 changements de tempo"
    del tr[-2]
    tr[-1] = tr[-1].copy(time=960)
    mid.save(path)
    assert midi_summary([read_midi_file(path)]) == \
        "t : 1 piste, 3 noires, 80 BPM puis 1 changement de tempo"
