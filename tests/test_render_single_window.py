#python3
"""
    File: tests/test_render_single_window.py
    Rendu en une seule piste dans la fenêtre principale (Phase 9 étape 18e1,
    tests de 18d1, docs/DESIGN.md § Phase 9 étape 18a R1-R10) — vraie
    fenêtre, projet dans un dossier temporaire, faux dialogue :
    - menu : Piste > Rendu / Gel des pistes, après les rendus, avant les
      gels, sans raccourci (essai de 18d1) ;
    - dialogue : toutes les pistes rendables, « * » devant les sources,
      Espace ajoute / retire (dernière source gardée), destinations (pistes
      audio permises : ni MIDI, ni source, ni gelée, puis « Nouvelle piste »
      à la fin, première ligne choisie), mode, case, focus sur les sources ;
      sources changées dans le dialogue ;
    - nouvelle piste : juste après la dernière source, nom, volume 100 /
      pan 0 / sans effet, clip au début, fichier float 32 nommé d'après la
      destination, mono, post-fader = somme de ce qu'on entend ;
    - piste audio existante : contenu remplacé, nom / volume / pan / effets
      gardés ;
    - originales mutées ou non ; sélection vidée ; piste courante ; annonce
      aux numéros d'après l'insertion ; un point d'Undo ;
    - refus : ligne Master, enregistrement, aucune source (vides, sortie
      MIDI externe), maximum des Préférences (sans fichier), annulé, rendu
      silencieux ; piste gelée source.
    Date: Wed, 09/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np
import pytest
import soundfile as sf
import wx

import track_effects
import track_freeze
from audio import audio_export
from pattern import TapeEvent, ETYPE_AUDIO, ETYPE_GRID, clip_payload
from ui import menu_bar
from ui.dialogs import RenderSingleTrackDialog
from test_add_tracks_window import (_main_window, win, _store, _aligned,   # noqa: F401
                                    _max_tracks)

pytestmark = pytest.mark.gui


class FakeDialog:
    """Dialogue remplacé : relève ce qu'il reçoit, rend les choix donnés
    (sources=None : celles reçues ; dest=None : nouvelle piste)."""
    answer = dict(ok=True, dest=None, sources=None, mono=False, mute=True)
    seen = []

    def __init__(self, parent, tracks, chosen, audio, mono=False, mute=True):
        self.chosen = list(chosen)
        FakeDialog.seen.append((list(tracks), list(chosen), list(audio), mono, mute))

    def get_sources(self):
        return self.answer["sources"] if self.answer["sources"] is not None else self.chosen

    def ShowModal(self):
        return wx.ID_OK if self.answer["ok"] else wx.ID_CANCEL

    def get_destination(self):
        return self.answer["dest"]

    def get_mono(self):
        return self.answer["mono"]

    def get_mute(self):
        return self.answer["mute"]

    def Destroy(self):
        pass


@pytest.fixture
def proj(win, tmp_path, monkeypatch):
    """Projet dans tmp_path ; pistes 2 et 4 (indices 1 et 3) jouent une
    frappe ; piste 2 avec un écho et à volume 60 ; faux dialogue."""
    monkeypatch.setattr(win, "_project_path", str(tmp_path / "p.gvp"))
    monkeypatch.setattr(win, "_audio_dir", "")
    monkeypatch.setattr(win, "_render_single_dialog_factory", FakeDialog)
    monkeypatch.setattr(FakeDialog, "answer", dict(ok=True, dest=None, sources=None, mono=False,
                                                    mute=True))
    monkeypatch.setattr(FakeDialog, "seen", [])
    live = win._player._pattern
    for t in (1, 3):
        live._tape[t].append(TapeEvent(ETYPE_GRID, payload={"pad": 1, "vel": 100}, time=2))
    fx = track_effects.default()
    fx["effects"] = [track_effects.new_effect("delay")]
    win._router._track_effects[1] = fx
    win._router._track_volumes[1] = 60
    win._sync_effects_chain()
    win._player._cur_track = 1
    return tmp_path


def _audios(tmp_path):
    folder = tmp_path / "Audios"
    return sorted(os.listdir(folder)) if folder.is_dir() else []


def _heard(win, tracks):
    p = win._player
    return audio_export.render_pattern(p._pattern, p.tempo_map(), win._router,
                                       p.voice_manager, end=audio_export.END_LOOP,
                                       tracks=tracks, use_mutes=False, use_solos=False)


def _make_audio(win, t, name="", clip=True):
    """Piste t en piste audio (nom F2, un ancien clip)."""
    from pattern import TRACK_AUDIO
    for target in (win._router, _store(win), win._player._pattern):
        kinds = list(target._track_kinds)
        kinds[t] = TRACK_AUDIO
        target._track_kinds = kinds
    store = _store(win)
    names = list(store._track_names)
    names[t] = name
    store._track_names = names
    if clip:
        win._player._pattern._tape[t].append(
            TapeEvent(ETYPE_AUDIO, payload=clip_payload("Audios/old.wav", 1.0, 0, 100), time=4))


# ---------------------------------------------------------------------------
# Menu (R1)
# ---------------------------------------------------------------------------

def _item():
    piste = dict((ti, items) for ti, _l, items in menu_bar.MENUS)["Piste"]
    return piste[-1].items[2]


def test_after_the_stems_before_the_freezes():
    piste = dict((ti, items) for ti, _l, items in menu_bar.MENUS)["Piste"]
    calls = [it.call for it in piste[-1].items]
    assert calls == ["_render_stems", "_render_stems", "_render_single_track",
                     "_freeze_tracks", "_freeze_tracks", "_unfreeze_tracks"]
    it = _item()
    assert (it.label, it.args, it.accel) == ("Rendu en une seule &piste…", (), None)


def test_menu_item_runs_the_command(win, proj, monkeypatch):
    called = []
    monkeypatch.setattr(win, "_render_single_track", lambda: called.append(1))
    menu_bar.run(win, _item())
    assert called == [1]


# ---------------------------------------------------------------------------
# Dialogue (R2-R5, R10)
# ---------------------------------------------------------------------------

def test_dialog_receives_sources_and_audio_destinations(win, proj):
    _make_audio(win, 5, "Voix")
    _make_audio(win, 7, "")
    _make_audio(win, 3, "Choeur")                     # source : jamais destination
    _store(win)._track_names[1] = "Basse"
    win._track_editor._sel_tracks = {1, 3}
    win._render_single_track()
    tracks, chosen, audio, mono, mute = FakeDialog.seen[-1]
    assert tracks == [(1, "Piste 2 - Basse"), (3, "Piste 4 - Choeur"), (5, "Piste 6 - Voix"),
                      (7, "Piste 8")]                # pistes qui ont un contenu
    assert chosen == [1, 3]
    assert audio == [(3, "Piste 4 - Choeur"), (5, "Piste 6 - Voix"), (7, "Piste 8")]
    assert (mono, mute) == (False, True)


def test_frozen_audio_track_is_not_a_destination(win, proj):
    _make_audio(win, 5, "Voix")
    win._router._track_frozen[5] = track_freeze.normalize({"events": []})
    win._render_single_track()
    assert FakeDialog.seen[-1][2] == []


def _rows(lb):
    return [lb.GetString(i) for i in range(lb.GetCount())]


def _dialog(win, **kw):
    return RenderSingleTrackDialog(
        win, [(1, "Piste 2 - Basse"), (3, "Piste 4"), (5, "Piste 6 - Voix")], [1, 3],
        [(3, "Piste 4"), (5, "Piste 6 - Voix")], **kw)


def test_real_dialog_lists_and_defaults(win):
    dlg = _dialog(win)
    try:
        assert _rows(dlg._sources) == ["* Piste 2 - Basse", "* Piste 4", "  Piste 6 - Voix"]
        assert _rows(dlg._dest) == ["Piste 6 - Voix", "Nouvelle piste"]   # sources retirées
        assert _rows(dlg._mode) == ["Rendu stéréo", "Rendu mono"]
        assert dlg._sources.GetSelection() == 0 and dlg._dest.GetSelection() == 0
        assert dlg.get_sources() == [1, 3] and dlg.get_destination() == 5
        assert dlg.get_mono() is False and dlg.get_mute() is True
        assert wx.Window.FindFocus() in (dlg._sources, None)
    finally:
        dlg.Destroy()


def test_real_dialog_toggle_sources_refreshes_destinations(win):
    dlg = _dialog(win)
    try:
        dlg._dest.SetSelection(1)                       # Nouvelle piste
        assert dlg.toggle_source(1)                     # piste 4 retirée
        assert _rows(dlg._sources)[1] == "  Piste 4" and dlg.get_sources() == [1]
        assert _rows(dlg._dest) == ["Piste 4", "Piste 6 - Voix", "Nouvelle piste"]
        assert dlg.get_destination() is None            # choix gardé
        dlg._dest.SetSelection(1)                       # piste 6
        assert dlg.toggle_source(2)                     # piste 6 devient source
        assert dlg.get_sources() == [1, 5] and _rows(dlg._dest) == ["Piste 4", "Nouvelle piste"]
        assert dlg.get_destination() == 3               # première ligne
    finally:
        dlg.Destroy()


def test_real_dialog_last_source_kept(win, monkeypatch):
    from ui import ui_beep
    beeps = []
    monkeypatch.setattr(ui_beep, "alert", lambda w=None: beeps.append(1))
    dlg = _dialog(win)
    try:
        assert dlg.toggle_source(0) and not dlg.toggle_source(1)
        assert dlg.get_sources() == [3] and beeps == [1]
        assert not dlg.toggle_source(9)
    finally:
        dlg.Destroy()


def test_real_dialog_space_on_the_sources(win):
    dlg = _dialog(win)
    try:
        evt = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
        evt.SetKeyCode(wx.WXK_SPACE)
        dlg._sources.SetSelection(2)
        dlg._on_sources_key(evt)
        assert dlg.get_sources() == [1, 3, 5]
    finally:
        dlg.Destroy()


def test_real_dialog_cursor_stays_on_the_toggled_row(win):
    from ui.gtk_listbox import cursor_row
    dlg = _dialog(win)
    try:
        dlg._sources.SetSelection(2)
        dlg.toggle_source(2)
        assert dlg._sources.GetSelection() == 2
        assert cursor_row(dlg._sources) in (2, None)       # None : sans GTK
    finally:
        dlg.Destroy()


def test_real_dialog_mono_and_mute_given(win):
    dlg = _dialog(win, mono=True, mute=False)
    try:
        assert dlg.get_mono() is True and dlg.get_mute() is False
    finally:
        dlg.Destroy()


def test_sources_changed_in_the_dialog(win, proj):
    win._track_editor._sel_tracks = {1, 3}
    FakeDialog.answer.update(sources=[3])
    assert win._render_single_track() == 4
    assert win._router._track_mutes[1] is False and win._router._track_mutes[3] is True
    assert win.statuses[-1] == "Rendu de la piste 4 dans la piste 5 ; originales mutées"


# ---------------------------------------------------------------------------
# Nouvelle piste (R6, R7, R9)
# ---------------------------------------------------------------------------

def test_new_track_after_the_last_source(win, proj):
    win._track_editor._sel_tracks = {1, 3}
    heard = _heard(win, [1, 3])
    assert win._render_single_track() == 4
    r, store, live = win._router, _store(win), win._player._pattern
    assert r.num_tracks == 17 and _aligned(win) == 17
    assert r._track_kinds[4] == "audio" and store._track_names[4] == "Rendu des pistes 2, 4"
    assert (r._track_volumes[4], r._track_pans[4]) == (100, 0)
    assert r._track_effects[4] == track_effects.default()
    clips = [e.payload["file"] for e in live._tape[4]]
    assert clips == ["Audios/p_pattern01_piste05_rendu_001.wav"] and live._tape[4][0].time == 0
    assert _audios(proj) == ["p_pattern01_piste05_rendu_001.wav"]
    info = sf.info(str(proj / "Audios" / "p_pattern01_piste05_rendu_001.wav"))
    assert info.channels == 2 and info.subtype == "FLOAT"
    data, _ = sf.read(str(proj / "Audios" / "p_pattern01_piste05_rendu_001.wav"), dtype="float32")
    assert np.allclose(data, heard.data, atol=2e-4)           # post-fader, effets compris
    assert [r._track_mutes[t] for t in (1, 3, 4)] == [True, True, False]
    assert [store._track_mutes[t] for t in (1, 3)] == [True, True]
    assert win._player._cur_track == 4 and win._track_editor._sel_tracks == set()
    assert win.statuses[-1] == "Rendu des pistes 2, 4 dans la piste 5 ; originales mutées"
    assert win._undo.last_entry().title == "Rendu des pistes 2, 4 dans une nouvelle piste"


def test_one_source_name_and_current_track(win, proj):
    _store(win)._track_names[1] = "Batterie"
    assert win._render_single_track() == 2
    assert _store(win)._track_names[2] == "Batterie (rendu)"
    win._track_editor._sel_tracks = {4}                 # l'ancienne piste 4, décalée
    assert win._render_single_track() == 5
    assert _store(win)._track_names[5] == "Track_05 (rendu)"


def test_mono_and_not_muted(win, proj):
    FakeDialog.answer.update(mono=True, mute=False)
    win._render_single_track()
    info = sf.info(str(proj / "Audios" / "p_pattern01_piste03_rendu_001.wav"))
    assert info.channels == 1
    assert win._router._track_mutes[1] is False
    assert win.statuses[-1] == "Rendu de la piste 2 dans la piste 3"


def test_left_tracks_announced_after_insertion(win, proj):
    win._track_editor._sel_tracks = {1, 3, 5}         # piste 6 vide
    assert win._render_single_track() == 4
    assert win.statuses[-1] == ("Rendu des pistes 2, 4 dans la piste 5 ; originales mutées ; "
                                "laissées : piste 7 vide")


def test_undo_restores_everything(win, proj):
    win._track_editor._sel_tracks = {1, 3}
    win._render_single_track()
    win._undo_action()
    r = win._router
    assert r.num_tracks == 16 and _aligned(win) == 16
    assert r._track_mutes[1] is False and r._track_kinds[4] == "midi"
    assert _audios(proj) == ["p_pattern01_piste05_rendu_001.wav"]       # fichier gardé


def test_over_the_maximum_no_file(win, proj, monkeypatch):
    _max_tracks(monkeypatch, 16)
    assert win._render_single_track() is None
    assert win.beeps and "maximum 16 pistes" in win.statuses[-1]
    assert _audios(proj) == [] and win._router.num_tracks == 16


# ---------------------------------------------------------------------------
# Piste audio existante (R8)
# ---------------------------------------------------------------------------

def test_existing_audio_track_content_replaced(win, proj):
    _make_audio(win, 7, "Voix")
    win._router._track_volumes[7], win._router._track_pans[7] = 45, -30
    fx = track_effects.default()
    fx["effects"] = [track_effects.new_effect("amplifier")]
    win._router._track_effects[7] = fx
    win._track_editor._sel_tracks = {1, 3}
    FakeDialog.answer.update(dest=7)
    assert win._render_single_track() == 7
    r, live = win._router, win._player._pattern
    assert r.num_tracks == 16
    assert [e.payload["file"] for e in live._tape[7]] == ["Audios/p_pattern01_piste08_rendu_001.wav"]
    assert _store(win)._track_names[7] == "Voix"
    assert (r._track_volumes[7], r._track_pans[7]) == (45, -30) and r._track_effects[7] == fx
    assert win.statuses[-1] == "Rendu des pistes 2, 4 dans la piste 8 ; originales mutées"
    assert win._undo.last_entry().title == "Rendu des pistes 2, 4 dans la piste 8"
    win._undo_action()
    assert [e.payload["file"] for e in win._player._pattern._tape[7]] == ["Audios/old.wav"]


# ---------------------------------------------------------------------------
# Refus (R2)
# ---------------------------------------------------------------------------

def test_no_source_refused_without_dialog(win, proj):
    win._router._track_midi_outs = list(win._router._track_midi_outs)
    win._router._track_midi_outs[3] = "Synthé"
    win._track_editor._sel_tracks = {3, 5}
    assert win._render_single_track() is None
    assert FakeDialog.seen == [] and win.beeps
    assert win.statuses[-1] == ("Rendu en une seule piste : aucune piste — piste 4 : sortie MIDI "
                                "externe ; piste 6 vide")


def test_cancelled(win, proj):
    FakeDialog.answer.update(ok=False)
    assert win._render_single_track() is None
    assert win.statuses[-1] == "Rendu en une seule piste annulé"
    assert _audios(proj) == [] and win._router.num_tracks == 16


def test_silent_render_refused(win, proj, monkeypatch):
    monkeypatch.setattr(audio_export, "is_silent", lambda res: True)
    assert win._render_single_track() is None
    assert win.beeps and "rendu silencieux" in win.statuses[-1]
    assert _audios(proj) == []


def test_master_line_refused(win, proj, monkeypatch):
    monkeypatch.setattr(win, "_on_master_line", lambda: True)
    assert win._render_single_track() is None
    assert FakeDialog.seen == [] and win.statuses[-1] == "Master : sans objet"


def test_recording_refused(win, proj, monkeypatch):
    monkeypatch.setattr(win._player, "recording", True)
    assert win._render_single_track() is None
    assert FakeDialog.seen == [] and "pendant l'enregistrement" in win.statuses[-1]


def test_frozen_track_can_be_a_source(win, proj):
    win._track_editor._sel_tracks = {1}
    win._freeze_tracks()
    assert win._render_single_track() == 2
