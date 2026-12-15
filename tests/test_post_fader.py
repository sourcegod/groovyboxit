#python3
"""
    File: tests/test_post_fader.py
    Volume Pré-Fader / Post-Fader par piste (Phase 9 étape 13e1, tests de
    13d1 et 13d3, docs/DESIGN.md § Phase 9 étape 13a, F1-F8) :
    - TrackRouter : défaut, voice_volume / voice_pan / voice_master_pan,
      bus_fader (courbe GM ou linéaire, pan de piste + pan global, muette
      ou hors solo), sync_bus_gains, mises à jour immédiates (volume, pan,
      pan global, Mute / Solo), set_post_fader ;
    - voix : grille (pan du pad gardé, pan global retiré), clips audio,
      suivi en temps réel, monitoring ;
    - banques : CC7 / CC10 au neutre, canal partagé (la piste du bus décide) ;
    - données : Pattern (pattern neuf, clé absente, liste abîmée, pistes
      ajoutées), copies (pattern figé du song, render_copy) ;
    - export : même niveau qu'en Pré-Fader, sans rampe au début, bus des
      pistes en Post-Fader, fermés ensuite ; échos baissés avec le volume ;
    - Mixer > Effets Pré-Fader (« Volume Post-Fader » jusqu'à la Phase 9
      étape 16b1, mots de Reaper) : bascule, pistes visées, Undo, annonce ;
    - source « Boucle » de l'export audio (13d3) ;
    - canal de banque partagé, Solo et Mute (Phase 9 étape 22k1, tests de
      22j2) : le bus de la première piste reste ouvert tant qu'une piste du
      canal est entendue, fermé sinon ; notes de la piste muette écartées.
    Date: Sun, 06/12/2026
    Author: Coolbrother
"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import pytest

import track_effects as tfx
from audio import audio_export as ax
from audio.sound_device_driver import Mixer, pan_gains
from audio.track_live_mix import LiveVoice
from midi.midi_constants import gm_gain
from midi.midi_export import volume_to_cc7, pan_to_cc10
from pattern import Pattern
from song import frozen_pattern
from track_router import TrackRouter
from ui.mw_effects import EffectsMixin
from test_audio_export import Live, SR, _grid, _pattern, _render        # noqa: F401
from test_audio_clips_playback import env, _level                        # noqa: F401
from test_bank_slot import _make_router, BANK_A


@pytest.fixture
def live(tmp_path):
    return Live(tmp_path)


def _peaks(data, floor=1e-5):
    idx = np.flatnonzero(np.abs(data[:, 0]) > floor)
    return {int(i): round(float(data[i, 0]), 4) for i in idx}


def _gain(driver, t):
    return tuple(round(g, 6) for g in driver.bus_gain(t))


def _fader(vol, pan):
    return tuple(round(g, 6) for g in pan_gains(vol, pan))


# ----------------------------------------------------------------------
# Réglage et défaut (F1, F2)
# ----------------------------------------------------------------------

def test_new_router_and_new_pattern_are_post_fader(live):
    assert live.router._track_post_fader == [True] * TrackRouter.NUM_TRACKS
    assert Pattern()._track_post_fader == [True] * Pattern()._num_tracks


def test_default_can_be_set_for_the_tests(monkeypatch, tmp_path):
    monkeypatch.setattr(TrackRouter, "DEFAULT_POST_FADER", False)
    assert not any(Live(tmp_path).router._track_post_fader)


def test_post_fader_out_of_range_or_missing_list(live):
    r = live.router
    assert r.post_fader(0) and not r.post_fader(-1) and not r.post_fader(16)
    r._track_post_fader = []
    assert not r.post_fader(0)


def test_what_the_voices_carry(live):
    r = live.router
    r._track_volumes[2], r._track_pans[2], r.master_pan = 40, 30, -20
    assert (r.voice_volume(2), r.voice_pan(2), r.voice_master_pan(2)) == (100, 0, 0)
    r._track_post_fader[2] = False
    # pan global : balance du mix, jamais sur les voix (Phase 9 étape 14b1)
    assert (r.voice_volume(2), r.voice_pan(2), r.voice_master_pan(2)) == (40, 30, 0)


# ----------------------------------------------------------------------
# Étage de volume du bus (F4, F6)
# ----------------------------------------------------------------------

def test_bus_fader_neutral_in_pre_fader(live):
    r = live.router
    r._track_post_fader[0] = False
    r._track_volumes[0], r._track_pans[0], r._track_mutes[0] = 10, 50, True
    assert r.bus_fader(0) == (1.0, 0)


@pytest.mark.parametrize("kind, vol, expected", [
    ("midi", 50, 0.25), ("midi", 100, 1.0), ("midi", 0, 0.0),
    ("audio", 50, 0.5), ("audio", 80, 0.8)])
def test_bus_fader_law_by_track_kind(live, kind, vol, expected):
    r = live.router
    r._track_kinds[3] = kind
    r._track_volumes[3] = vol
    assert r.bus_fader(3) == (pytest.approx(expected), 0)


@pytest.mark.parametrize("track_pan, master, expected", [
    (-40, 0, -40), (30, 20, 30), (80, 60, 80), (-90, -50, -90)])
def test_bus_fader_pan_is_the_track_pan(live, track_pan, master, expected):
    """Pan de piste seul ; le pan global est la balance du mix (14b1)."""
    r = live.router
    r._track_pans[1], r.master_pan = track_pan, master
    assert r.bus_fader(1)[1] == expected


def test_bus_fader_silent_when_muted_or_outside_solo(live):
    r = live.router
    r._track_mutes[0] = True
    assert r.bus_fader(0) == (0.0, 0)
    r._track_mutes[0] = False
    r._track_solos[5] = True
    assert r.bus_fader(0) == (0.0, 0) and r.bus_fader(5) == (1.0, 0)


def test_sync_bus_gains_sets_post_tracks_and_neutral_pre_buses(live):
    r, d = live.router, live.driver
    d.set_bus(4)                                   # bus d'effets d'une piste Pré
    r._track_post_fader[4] = False
    r._track_volumes[4] = r._track_volumes[0] = 50
    d.set_bus_gain(4, 0.3, 0)
    r.sync_bus_gains(d)
    assert _gain(d, 4) == (1.0, 1.0)               # Pré : neutre
    assert _gain(d, 0) == _fader(0.25, 0)          # Post : bus créé, courbe GM
    assert sorted(d.bus_ids()) == list(range(16))


def test_sync_bus_gains_without_driver_is_harmless(live):
    r = live.router
    r.sync_bus_gains(SimpleNamespace())            # pilote sans bus
    r._snd = SimpleNamespace()                     # pas de pilote
    r.sync_bus_gains()


def test_sync_bus_gains_without_ramp(live):
    r, d = live.router, live.driver
    r._track_volumes[0] = 50
    r.sync_bus_gains(d, ramp=False)
    fader = d._buses[0].fader
    assert (fader.gain_l, fader.gain_r) == pytest.approx((0.25, 0.25)) and fader.ramp == 0


def test_set_bus_gain_without_ramp_applies_from_the_first_sample():
    m = Mixer(SR)
    m.set_bus(0)
    m.set_bus_gain(0, 0.5, 0, ramp=False)
    m.add_bus_source(0, lambda out: out.__iadd__(1.0))
    out = np.zeros((64, 2), np.float32)
    m.mix(out)
    assert np.allclose(out, 0.5)


def test_set_bus_gain_without_ramp_drops_a_ramp_under_way():
    """Une rampe en cours puis un réglage sans rampe : le gain est tout de
    suite le nouveau, sans le reste de l'ancienne rampe."""
    m = Mixer(SR)
    m.set_bus(0)
    m.add_bus_source(0, lambda out: out.__iadd__(1.0))
    m.set_bus_gain(0, 0.0, 0)                      # rampe de 441 échantillons
    m.mix(np.zeros((100, 2), np.float32))
    m.set_bus_gain(0, 0.5, 0, ramp=False)
    out = np.zeros((600, 2), np.float32)
    m.mix(out)
    assert np.allclose(out, 0.5)


@pytest.mark.parametrize("change", [
    lambda r: r.set_track_volume(0, 50),
    lambda r: r.set_track_pan(0, -40),
    lambda r: r.toggle_track_mute(0),
    lambda r: r.toggle_track_solo(1)])
def test_router_changes_reach_the_bus_at_once(live, change):
    r, d = live.router, live.driver
    change(r)
    assert _gain(d, 0) == _fader(*r.bus_fader(0))
    assert d.bus_gain(0) != (1.0, 1.0)


def test_unmute_and_unsolo_all_restore_the_bus(live):
    r, d = live.router, live.driver
    r.toggle_track_mute(0)
    r.toggle_track_solo(2)
    r.unmute_all_tracks()
    assert _gain(d, 0) == (0.0, 0.0)               # encore hors solo
    r.unsolo_all_tracks()
    assert _gain(d, 0) == (1.0, 1.0)


def test_set_post_fader_switches_bus_and_bank_mix(live):
    r, d = live.router, live.driver
    r._track_volumes[0], r._track_pans[0] = 50, 100
    r.sync_bus_gains(d)                            # bus de la piste créé
    r.set_post_fader(0, False)
    assert r._track_post_fader[0] is False and _gain(d, 0) == (1.0, 1.0)
    r.set_post_fader(0, True)
    assert _gain(d, 0) == _fader(0.25, 100)


def test_render_copy_keeps_the_setting(live):
    r = live.router
    r._track_post_fader[3] = False
    copy = r.render_copy(Mixer(SR))
    assert copy._track_post_fader == r._track_post_fader
    assert copy._track_post_fader is not r._track_post_fader


# ----------------------------------------------------------------------
# Voix (F4)
# ----------------------------------------------------------------------

def _voice(live, track):
    entries = live.router._live_voices.get(track, [])
    return entries[-1].voice


@pytest.mark.parametrize("post", [True, False])
def test_grid_voice_keeps_the_pad_pan_and_drops_the_master_in_post(live, post):
    r = live.router
    r._track_post_fader[0] = post
    r._track_volumes[0], r._track_pans[0], r.master_pan = 50, -40, 20
    r.on_play(0, 0, 1.0, 20 + 30)                  # pan reçu = pad (30) + global (20)
    v = _voice(live, 0)
    if post:
        assert (v.tgt_l, v.tgt_r) == pytest.approx(pan_gains(gm_gain(1.0), 30))
    else:
        assert (v.tgt_l, v.tgt_r) == pytest.approx(pan_gains(gm_gain(0.5), 30 - 40))


def test_live_refresh_follows_post_fader(live):
    r = live.router
    r._track_volumes[0] = 50
    r.on_play(0, 0, 1.0, 0)
    v = _voice(live, 0)
    r.set_track_volume(0, 20)                      # Post : la voix ne bouge pas
    assert (v.tgt_l, v.tgt_r) == pytest.approx((1.0, 1.0))
    r.set_post_fader(0, False)                     # Pré : la voix prend le volume
    assert (v.tgt_l, v.tgt_r) == pytest.approx((gm_gain(0.2),) * 2)


def test_clip_voice_neutral_in_post(env):
    r = env.r
    r._track_volumes[1], r._track_pans[1], r.master_pan = 50, -100, 40
    v = r.on_audio_clip(1, "voix.wav", 0.8, clip_id=1)
    assert _level(v) == pytest.approx((0.8, 0.8))
    r._track_post_fader[1] = False
    v = r.on_audio_clip(1, "voix.wav", 0.8, clip_id=2)
    assert _level(v) == pytest.approx(pan_gains(0.4, -100))    # sans pan global (14b1)


class _MonWin:
    from ui.mw_audio_monitor import AudioMonitorMixin
    _monitor_gain = AudioMonitorMixin._monitor_gain

    def __init__(self, router):
        self._router = router


def test_monitor_gain(live):
    r = live.router
    r._track_volumes[0], r._track_pans[0], r.master_pan = 50, -40, 10
    w = _MonWin(r)
    assert w._monitor_gain(0) == (1.0, 0)
    r._track_post_fader[0] = False
    assert w._monitor_gain(0) == (0.5, -40)                # sans pan global (14b1)
    r._track_mutes[0] = True
    assert w._monitor_gain(0) == (0.0, 0)


# ----------------------------------------------------------------------
# Banques : CC7 / CC10 (F5)
# ----------------------------------------------------------------------

def test_bank_mix_neutral_in_post():
    router, eng, *_ = _make_router()
    router.assign_slot(2, BANK_A)
    router.set_track_volume(2, 50)
    router.set_track_pan(2, -40)
    assert eng.ccs(2, 7)[-1] == ("cc", 2, 7, volume_to_cc7(100))
    assert eng.ccs(2, 10)[-1] == ("cc", 2, 10, pan_to_cc10(0))
    router.set_post_fader(2, False)
    assert eng.ccs(2, 7)[-1] == ("cc", 2, 7, volume_to_cc7(50))
    assert eng.ccs(2, 10)[-1] == ("cc", 2, 10, pan_to_cc10(-40))


def test_shared_channel_follows_the_track_of_the_bus():
    """Deux pistes sur le même canal : la première (piste du bus, B2)
    décide ; la seconde en Pré-Fader n'y remet pas son CC7."""
    router, eng, *_ = _make_router()
    router.assign_slot(1, BANK_A)
    router.assign_slot(4, BANK_A)
    router.program_change(1, 0, channel=6)
    router.program_change(4, 0, channel=6)
    assert router.channel_owner(6) == 1
    router._track_post_fader[4] = False
    router.set_track_volume(4, 30)
    assert eng.ccs(6, 7)[-1] == ("cc", 6, 7, volume_to_cc7(100))
    router._track_post_fader[1] = False
    router.set_track_volume(4, 30)
    assert eng.ccs(6, 7)[-1] == ("cc", 6, 7, volume_to_cc7(30))


# ----------------------------------------------------------------------
# Données (F1, F2)
# ----------------------------------------------------------------------

def test_pattern_round_trip():
    p = Pattern()
    p._track_post_fader[2] = False
    q = Pattern()
    q.from_dict(p.to_dict())
    assert q._track_post_fader == p._track_post_fader


@pytest.mark.parametrize("value", [None, "oui", 3])
def test_old_project_or_damaged_key_is_pre_fader(value):
    d = Pattern().to_dict()
    if value is None:
        del d["track_post_fader"]
    else:
        d["track_post_fader"] = value
    p = Pattern()
    p.from_dict(d)
    assert p._track_post_fader == [False] * p._num_tracks


def test_short_or_odd_list_padded_with_pre_fader():
    d = Pattern().to_dict()
    d["track_post_fader"] = [True, 1, "x", True]
    p = Pattern()
    p.from_dict(d)
    assert p._track_post_fader[:4] == [True, False, False, True]
    assert p._track_post_fader[4:] == [False] * (p._num_tracks - 4)


def test_to_dict_is_a_copy():
    p = Pattern()
    d = p.to_dict()
    d["track_post_fader"][0] = False
    assert p._track_post_fader[0] is True


def test_frozen_pattern_keeps_the_setting():
    p = Pattern()
    p._track_post_fader[7] = False
    out = frozen_pattern(p)
    assert out._track_post_fader == p._track_post_fader
    p._track_post_fader[7] = True
    assert out._track_post_fader[7] is False


# ----------------------------------------------------------------------
# Export (F7)
# ----------------------------------------------------------------------

def _set_all(live, pat, post):
    live.router._track_post_fader[:] = [post] * 16
    pat._track_post_fader[:] = [post] * len(pat._track_post_fader)


def test_export_same_level_as_pre_fader(live):
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    _grid(pat, 0, 1, 4)
    r = live.router
    r._track_volumes[0], r._track_pans[0], r.master_pan = 50, -40, 10
    _set_all(live, pat, False)
    pre = _render(pat, live, master_pan=10)        # l'appli passe player.pan = master_pan
    _set_all(live, pat, True)
    post = _render(pat, live, master_pan=10)
    assert np.allclose(post.data, pre.data, atol=1e-6)
    assert _peaks(post.data)                       # pas silencieux


def test_export_post_fader_has_no_ramp_at_the_start(live):
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    live.router._track_volumes[0] = 50
    _set_all(live, pat, True)
    data = _render(pat, live).data
    first = _peaks(data)[0]
    assert first == pytest.approx(0.5 * 0.25, abs=1e-4)      # niveau plein dès 0


def test_export_post_fader_lowers_the_echoes_with_the_volume(live):
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    fx = dict(tfx.default())
    fx["effects"] = [tfx.new_effect("delay", {"time_ms": 250, "feedback": 0, "mix": 50})]
    live.router._track_effects[0] = fx
    _set_all(live, pat, True)
    full = _peaks(_render(pat, live).data)
    live.router._track_volumes[0] = 50
    half = _peaks(_render(pat, live).data)
    assert full.keys() == half.keys() and len(full) == 2
    for k in full:
        assert half[k] == pytest.approx(full[k] * 0.25, abs=1e-4)


def test_export_session_buses_follow_post_fader_and_close(live):
    pat = _pattern()
    r = live.router
    r._track_post_fader[:] = [False] * 16
    r._track_post_fader[3] = True
    r._track_volumes[3] = 50
    s = ax._Session(r, SR, 1.0)
    s.sync_buses()
    assert s.mixer.bus_ids() == [3] and s.mixer.bus_chain(3) is None
    assert _gain(s.mixer, 3) == _fader(0.25, 0)
    assert s.mixer._buses[3].fader.ramp == 0
    s.close()
    assert s.mixer.bus_ids() == []
    assert pat._track_post_fader == [True] * len(pat._track_post_fader)


# ----------------------------------------------------------------------
# Mixer > Effets Pré-Fader (F3 ; mots de Reaper depuis 16b1, § 16a G1)
# ----------------------------------------------------------------------

class PfWin(EffectsMixin):
    def __init__(self, live):
        self._router, self._audio_driver = live.router, live.driver
        self._player = SimpleNamespace(_cur_track=0)
        self.sel = []
        self._track_editor = SimpleNamespace(
            get_effective_tracks=lambda cur: sorted(self.sel) or [cur])
        self.undos, self.statuses = [], []

    def _add_undo(self, title):     self.undos.append(title)
    def _show_status(self, msg):    self.statuses.append(msg)
    def _sync_effects_chain(self):  self._router.sync_bus_gains(self._audio_driver)


def test_menu_toggle_current_track(live):
    w = PfWin(live)
    live.router._track_volumes[0] = 50
    w._sync_effects_chain()
    assert w._fx_menu_post_fader() is True
    w._menu_toggle_post_fader()
    assert live.router._track_post_fader[0] is False and w._fx_menu_post_fader() is False
    assert w.undos == ["Effets Post-Fader : piste 1"]     # effets après le volume
    assert w.statuses == ["Effets piste 1 : Post-Fader"]
    assert _gain(live.driver, 0) == (1.0, 1.0)
    w._menu_toggle_post_fader()
    assert w.statuses[-1] == "Effets piste 1 : Pré-Fader"     # chaîne avant le volume
    assert w.undos[-1] == "Effets Pré-Fader : piste 1"
    assert _gain(live.driver, 0) == _fader(0.25, 0)


def test_menu_toggle_selected_tracks_from_the_current_state(live):
    w = PfWin(live)
    w.sel = [1, 2, 5]
    w._player._cur_track = 2
    live.router._track_post_fader[1] = False       # état mêlé : la courante décide
    w._menu_toggle_post_fader()
    assert [live.router._track_post_fader[t] for t in (1, 2, 5)] == [False] * 3
    assert live.router._track_post_fader[0] is True
    assert w.undos == ["Effets Post-Fader : pistes 2, 3, 6"]
    assert w.statuses == ["Effets pistes 2, 3, 6 : Post-Fader"]


def test_menu_check_without_post_fader_router():
    w = PfWin(SimpleNamespace(router=SimpleNamespace(), driver=None))
    assert w._fx_menu_post_fader() is False


# ----------------------------------------------------------------------
# Source « Boucle » de l'export audio (13d3)
# ----------------------------------------------------------------------

class LoopWin:
    from ui.mw_project import ProjectMixin
    from ui.mw_limiters import LimitersMixin
    _loop_export_window = ProjectMixin._loop_export_window
    _audio_source_labels = ProjectMixin._audio_source_labels
    _audio_export_job = ProjectMixin._audio_export_job
    _selection_job = ProjectMixin._selection_job
    _lim_bbt = LimitersMixin._lim_bbt
    _lim_end_bbt = LimitersMixin._lim_end_bbt

    def __init__(self):
        from track_editor import TrackEditor
        from song import Song
        pat = _pattern(bars=4)
        self._player = SimpleNamespace(_pattern=pat, _cur_track=0, tempo_map=pat.tempo_map)
        self._track_editor = TrackEditor.__new__(TrackEditor)
        self._track_editor.get_effective_tracks = lambda cur: [cur]
        self._track_editor.fmt_bbt = TrackEditor.fmt_bbt
        self._cur_pattern_idx, self._pattern_list = 0, [pat]
        self._song_list = [Song()]
        self.beeps = 0

    def _midi_export_filename(self, suffix):
        return "Pat_01" + suffix


@pytest.fixture
def loop_win(monkeypatch):
    from ui import ui_beep
    w = LoopWin()
    monkeypatch.setattr(ui_beep, "alert", lambda win: setattr(w, "beeps", w.beeps + 1))
    return w


def test_loop_source_without_loop_points(loop_win):
    """Boucle désactivée et sans points : aucune boucle (Phase 9 étape 14h1 :
    boucle active sans points = le pattern entier)."""
    from ui.dialogs import AudioExportDialog as D
    statuses = []
    loop_win._player._pattern._looping = False
    assert loop_win._loop_export_window() is None
    assert loop_win._audio_source_labels(0)[D.SOURCE_LOOP] == "Boucle (aucune boucle posée)"
    job, title, name = loop_win._audio_export_job(D.SOURCE_LOOP, False, None, False, 0,
                                                  statuses.append)
    assert job is None and loop_win.beeps == 1
    assert statuses == ["Aucune boucle posée — Ctrl+L, Shift+L ou Ctrl+Shift+L pour la poser"]


def test_loop_source_active_without_points_is_the_whole_pattern(loop_win):
    """Boucle active sur tout le pattern (Ctrl+Shift+L la range sans points :
    essai de 14h1) : la source Boucle exporte le pattern entier."""
    from ui.dialogs import AudioExportDialog as D
    pat = loop_win._player._pattern
    pat._looping, pat._loop_start, pat._loop_end = True, None, None
    assert loop_win._loop_export_window() == (0, 63)
    assert loop_win._audio_source_labels(0)[D.SOURCE_LOOP] == "Boucle (1:1:1 à 5:1:1)"
    job, *_ = loop_win._audio_export_job(D.SOURCE_LOOP, False, None, False, 0, lambda m: None)
    assert job["window"] == (0, 64) and loop_win.beeps == 0


@pytest.mark.parametrize("start, end, window, label", [
    (16, 48, (16, 48), "2:1:1 à 4:1:1"),
    (16, None, (16, 64), "2:1:1 à 5:1:1"),          # fin absente : fin du pattern
    (None, 32, (0, 32), "1:1:1 à 3:1:1")])
def test_loop_source_window_and_label(loop_win, start, end, window, label):
    from ui.dialogs import AudioExportDialog as D
    pat = loop_win._player._pattern
    pat._loop_start, pat._loop_end = start, end
    assert loop_win._audio_source_labels(0)[D.SOURCE_LOOP] == f"Boucle ({label})"
    job, title, name = loop_win._audio_export_job(D.SOURCE_LOOP, False, None, False, 0,
                                                  lambda m: None)
    assert job["window"] == window and job["tracks"] is None
    assert job["label"] == f"Boucle (toutes les pistes ; {label})"
    assert (job["unit"], job["verb"]) == ("boucle", "exportée")
    assert (title, name) == ("Exporter la boucle en WAV…", "Pat_01_boucle.wav")


def test_loop_source_with_selected_tracks(loop_win):
    from ui.dialogs import AudioExportDialog as D
    pat = loop_win._player._pattern
    pat._loop_start, pat._loop_end = 0, 16
    loop_win._player._cur_track = 2
    job, *_ = loop_win._audio_export_job(D.SOURCE_LOOP, True, None, False, 0, lambda m: None)
    assert job["tracks"] == {2} and job["label"] == "Boucle (piste 3 ; 1:1:1 à 2:1:1)"


# ----------------------------------------------------------------------
# Canal de banque partagé : Solo et Mute (Phase 9 étape 22k1, tests de 22j2)
# ----------------------------------------------------------------------

def _shared(channel=6):
    """Pistes 2 et 5 (indices 1 et 4) sur le canal channel d'une banque."""
    router, eng, *_ = _make_router()
    for t in (1, 4):
        router.assign_slot(t, BANK_A)
        router.program_change(t, 0, channel=channel)
    assert router.channel_tracks(channel) == [1, 4] and router.channel_owner(channel) == 1
    return router, eng


@pytest.mark.parametrize("mutes, solos, open_", [
    ({}, {4}, True),                 # Solo de la seconde : le canal passe toujours
    ({1}, set(), True),              # Mute de la première seule
    ({1, 4}, set(), False),          # les deux muettes
    ({}, {0}, False),                # Solo d'une piste hors du canal
    ({4}, {4}, False),               # la seconde en Solo mais muette
    ({}, {1}, True),                 # Solo de la première
])
def test_shared_channel_bus_of_the_first_track(mutes, solos, open_):
    router, _eng = _shared()
    router._track_mutes = [t in mutes for t in range(len(router._track_mutes))]
    router._track_solos = [t in solos for t in range(len(router._track_solos))]
    router.set_track_volume(1, 50)
    router.set_track_pan(1, 20)
    vol, pan = router.bus_fader(1)
    if open_:
        assert vol > 0 and pan == 20                 # volume et pan de la piste du bus (B2)
    else:
        assert (vol, pan) == (0.0, 0)


def test_shared_channel_second_track_bus_follows_its_own_rule():
    router, _eng = _shared()
    router._track_mutes[4] = True                    # son bus ne reçoit pas le canal
    assert router.bus_fader(4) == (0.0, 0) and router.bus_fader(1)[0] > 0
    router._track_mutes[4] = False
    router._track_solos[1] = True
    assert router.bus_fader(4) == (0.0, 0)


def test_unshared_muted_tracks_stay_closed():
    router, _eng = _shared()
    router._track_solos[4] = True
    assert router.bus_fader(0) == (0.0, 0)           # pas de banque
    router.assign_slot(2, BANK_A)
    router.program_change(2, 0, channel=3)           # banque, canal à elle seule
    assert router.bus_fader(2) == (0.0, 0)
    assert router._bus_audible(2) is False and router._bus_audible(1) is True


def test_shared_channel_owner_changes_with_the_channel():
    router, _eng = _shared()
    router._track_solos[4] = True
    router.program_change(1, 0, channel=7)           # la piste 2 quitte le canal 7
    assert router.channel_owner(6) == 4
    assert router.bus_fader(1) == (0.0, 0) and router.bus_fader(4)[0] > 0


def test_shared_channel_pre_fader_untouched():
    router, _eng = _shared()
    router._track_post_fader[1] = False
    router._track_solos[4] = True
    assert router.bus_fader(1) == (1.0, 0)


def test_shared_channel_gains_synced_to_the_driver():
    router, _eng = _shared()
    seen = {}
    driver = SimpleNamespace(set_bus_gain=lambda t, v, p, ramp=True: seen.__setitem__(t, v),
                             bus_ids=lambda: [1, 4])
    router._track_solos[4] = True
    router.sync_bus_gains(driver, ramp=False)
    assert seen[1] > 0 and seen[4] > 0 and seen[0] == 0.0


def test_muted_first_track_notes_still_not_played():
    router, eng = _shared()
    router._track_solos[4] = True
    eng.calls.clear()
    router.on_patch_tape(1, 60, 100, 200)            # hors solo : rien
    assert eng.of("note_on") == []
    router.on_patch_tape(4, 62, 100, 200)
    assert [c[1:3] for c in eng.of("note_on")] == [(6, 62)]
