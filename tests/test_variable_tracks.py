#python3
"""
    File: tests/test_variable_tracks.py
    Nombre de pistes variable (Phase 9 étape 14e1, tests de 14d1,
    docs/DESIGN.md § Phase 9 étape 14a2, P1-P6 ; revu en Phase 9 étape
    15c1 : un nombre par pattern, § 15a D1, D2, D12) :
    - Pattern : bornes, pattern à 24 pistes (chargement, aller-retour),
      au-delà de 99 (gardées), _truncate_tracks ;
    - TrackRouter : num_tracks, set_num_tracks (défauts des pistes ajoutées,
      pistes retirées coupées), boucles sur toutes les pistes, render_copy ;
    - export : le pattern porte le routeur du rendu à son nombre de pistes ;
    - VoiceManager.get_name hors des pads ;
    - import MIDI : fusion par canal toujours au-delà de 16 pistes ;
    - vraie fenêtre : un nombre par pattern (changement de pattern, Ctrl+O,
      Ctrl+N, Undo, avance du song), rien d'ignoré au-delà de 99, pattern
      neuf non complété, pattern à 3 pistes enregistré et relu, liste des
      pistes refaite, volume de la piste 21.
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import os
import sys
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx
from conftest import main_thread_call_after

import track_effects as tfx
from audio import audio_export as ax
from audio.sound_device_driver import Mixer
from pattern import Pattern, TapeEvent, ETYPE_GRID
from rack import Rack
from track_router import TrackRouter
from voice_manager import VoiceManager

SR = 44100


class _Snd:
    pad_notes, gm_note_map = [], {}

    def __getattr__(self, name):
        return lambda *a, **k: None

    def render_copy(self, driver):
        return _Snd()


def _router():
    return TrackRouter(Rack(), "/fake", _Snd(), lambda msg: None, driver=Mixer(SR),
                       schedule=lambda *a: None)


def _wide_dict(n, base=None):
    """Dict de pattern à n pistes (comme un .gvp écrit par un script) :
    piste 21 à volume 42, piste 23 nommée, une frappe sur la piste n."""
    d = (base or Pattern()).to_dict()
    d = json.loads(json.dumps(d))
    nt = len(d["tape_v2"])
    d["tape_v2"] += [[] for _ in range(n - nt)]
    d["tape_v2"][n - 1].append([0.0, ETYPE_GRID, 0, 0, {"pad": 1, "vel": 100}])
    d["num_tracks"] = n
    d["track_volumes"] = d["track_volumes"] + [100] * (n - nt)
    d["track_volumes"][20] = 42
    d["track_names"] = (d.get("track_names") or [""] * nt) + [""] * (n - nt)
    d["track_names"][22] = "Vingt-trois"
    return d


def _wide_pattern(n):
    p = Pattern()
    p.from_dict(_wide_dict(n))
    return p


# ---------------------------------------------------------------------------
# Pattern (P2)
# ---------------------------------------------------------------------------

def test_bounds():
    # Phase 9 étape 15b1 (§ 15a D2) : au moins 1 piste, plus de plafond fixe
    assert Pattern.MIN_TRACKS == 1
    assert not hasattr(Pattern, "MAX_TRACKS")
    assert Pattern.DEFAULT_NUM_TRACKS == 16
    assert Pattern()._num_tracks == 16


def test_pattern_with_24_tracks_loaded():
    p = _wide_pattern(24)
    assert p._num_tracks == 24 and len(p._tape) == 24
    assert not hasattr(p, "tracks_cut")                 # retiré en 15b1 (D2)
    for name in Pattern.TRACK_LISTS:
        assert len(getattr(p, name)) == 24, name
    assert p._track_volumes[20] == 42
    assert p._track_names[22] == "Vingt-trois"
    assert [ev.etype for ev in p._tape[23]] == [ETYPE_GRID]
    # pistes ajoutées : défauts (canal 16 au-delà de la 16e)
    assert p._track_channels[16:] == [15] * 8
    assert p._track_effects[20] == tfx.default()


def test_pattern_24_tracks_round_trip():
    p = _wide_pattern(24)
    q = Pattern()
    q.from_dict(p.to_dict())
    assert q._num_tracks == 24
    assert q._track_volumes[20] == 42 and q._track_names[22] == "Vingt-trois"
    assert [ev.etype for ev in q._tape[23]] == [ETYPE_GRID]


def test_pattern_beyond_99_tracks_kept():
    # Phase 9 étape 15b1 (§ 15a D2) : le maximum ne coupe jamais au chargement
    p = _wide_pattern(120)
    assert p._num_tracks == 120 and len(p._tape) == 120
    for name in Pattern.TRACK_LISTS:
        assert len(getattr(p, name)) == 120, name
    assert [ev.etype for ev in p._tape[119]] == [ETYPE_GRID]   # frappe de la piste 120 gardée


def test_pattern_at_99_tracks_kept():
    p = _wide_pattern(99)
    assert p._num_tracks == 99
    assert [ev.etype for ev in p._tape[98]] == [ETYPE_GRID]


def test_truncate_tracks_rebuilds_lists():
    p = _wide_pattern(24)
    vols = p._track_volumes
    p._truncate_tracks(18)
    assert p._num_tracks == 18 and len(p._tape) == 18
    assert all(len(getattr(p, n)) == 18 for n in Pattern.TRACK_LISTS)
    assert len(vols) == 24                   # liste d'origine intacte (reconstruite)


def test_extend_then_count_kept():
    p = Pattern()
    p._extend_tracks(30)
    assert p._num_tracks == 30
    assert all(len(getattr(p, n)) == 30 for n in Pattern.TRACK_LISTS)
    assert p._track_post_fader[29] is True   # piste neuve : Post-Fader


# ---------------------------------------------------------------------------
# TrackRouter (P3)
# ---------------------------------------------------------------------------

ROUTER_LISTS = ("_track_slots", "_track_mutes", "_track_solos", "_track_volumes",
                "_track_pans", "_track_channels", "_track_cur_channels", "_track_kinds",
                "_track_audio_ins", "_track_effects", "_track_post_fader",
                "_track_midi_outs", "_track_midi_ins")


def test_router_default_sixteen():
    r = _router()
    assert r.num_tracks == TrackRouter.NUM_TRACKS == 16
    assert all(len(getattr(r, n)) == 16 for n in ROUTER_LISTS)


def test_router_extended_with_defaults():
    r = _router()
    r._track_volumes[3] = 55
    r.set_num_tracks(24)
    assert r.num_tracks == 24
    for n in ROUTER_LISTS:
        assert len(getattr(r, n)) == 24, n
    assert r._track_volumes[3] == 55                 # pistes gardées
    assert r._track_volumes[16:] == [100] * 8
    assert r._track_pans[16:] == [0] * 8
    assert r._track_channels[16:] == [15] * 8        # canal 16 au-delà
    assert r._track_cur_channels[16:] == [15] * 8
    assert r._track_kinds[16:] == ["midi"] * 8
    assert r._track_effects[20] == tfx.default()
    assert r._track_post_fader[16:] == [TrackRouter.DEFAULT_POST_FADER] * 8
    assert r._track_midi_outs[16:] == [""] * 8


def test_router_lists_replaced_not_changed_in_place():
    r = _router()
    vols = r._track_volumes
    r.set_num_tracks(20)
    assert len(vols) == 16 and r._track_volumes is not vols


def test_router_shrink_cuts_removed_tracks(monkeypatch):
    r = _router()
    r.set_num_tracks(24)
    r._track_volumes[23] = 7
    cut = []
    monkeypatch.setattr(r, "cut_track_notes", cut.append)
    r.set_num_tracks(18)
    assert r.num_tracks == 18
    assert cut == list(range(18, 24))
    assert all(len(getattr(r, n)) == 18 for n in ROUTER_LISTS)
    r.set_num_tracks(24)                              # retour : défauts, pas l'ancien 7
    assert r._track_volumes[23] == 100


def test_router_same_count_does_nothing(monkeypatch):
    r = _router()
    vols = r._track_volumes
    monkeypatch.setattr(r, "cut_track_notes", lambda t: pytest.fail("rien à couper"))
    r.set_num_tracks(16)
    assert r._track_volumes is vols


def test_router_track_24_mix_and_unmute_all():
    r = _router()
    r.set_num_tracks(24)
    r.set_track_volume(20, 42)
    assert r.get_track_volume(20) == 42
    r.toggle_track_mute(23)
    r.toggle_track_solo(22)
    assert r._track_mutes[23] and r._track_solos[22]
    assert r._track_is_audible(22) and not r._track_is_audible(0)
    r.unmute_all_tracks()
    r.unsolo_all_tracks()
    assert r._track_mutes == [False] * 24 and r._track_solos == [False] * 24


def test_render_copy_keeps_count_and_ports():
    r = _router()
    r.set_num_tracks(24)
    r._track_volumes[22] = 33
    r._track_midi_outs[21] = "Port X"
    r._track_midi_ins[20] = "Entrée Y"
    c = r.render_copy(Mixer(SR))
    assert c.num_tracks == 24
    assert c._track_volumes[22] == 33
    assert c._track_midi_outs[21] == "Port X" and c._track_midi_ins[20] == "Entrée Y"
    assert all(len(getattr(c, n)) == 24 for n in ROUTER_LISTS)


def test_export_state_sets_render_router_count():
    r = _router()
    p = _wide_pattern(24)
    ax._PatternState(p, p._tape).apply(r)
    assert r.num_tracks == 24
    assert r._track_volumes[20] == 42
    q = Pattern()
    ax._PatternState(q, q._tape).apply(r)            # pattern suivant à 16 pistes
    assert r.num_tracks == 16


# ---------------------------------------------------------------------------
# VoiceManager, import MIDI
# ---------------------------------------------------------------------------

def test_pad_name_beyond_pads_is_empty():
    vm = VoiceManager()
    vm.set_name(15, "Caisse")
    assert vm.get_name(15) == "Caisse"
    assert vm.get_name(16) == "" and vm.get_name(98) == ""
    assert vm.get_name(-1) == ""


def test_midi_import_still_merges_beyond_16_tracks():
    import mido
    from midi.midi_import import build_pattern_from_midi
    mid = mido.MidiFile(type=1, ticks_per_beat=480)
    for i in range(17):
        t = mido.MidiTrack()
        t.append(mido.Message("note_on", channel=i % 2, note=40 + i, velocity=90, time=0))
        t.append(mido.Message("note_off", channel=i % 2, note=40 + i, velocity=0, time=10))
        mid.tracks.append(t)
    pat, rep = build_pattern_from_midi(mid, name="x")
    assert rep.merged and rep.num_tracks == 2


# ---------------------------------------------------------------------------
# Vraie fenêtre (P1, P4)
# ---------------------------------------------------------------------------

_APP = None


@pytest.fixture(scope="module")
def _main_window():
    global _APP
    if wx.GetApp() is None:
        _APP = wx.App(False)
    import ui.main_window as main_window
    w = main_window.MainWindow(no_fluidsynth=True, no_sfizz=True)
    w._router.wait_loaded()
    yield w
    w._router.wait_loaded()
    w._midi.close()
    w._audio_driver.close()
    w.Destroy()


@pytest.fixture
def win(_main_window, monkeypatch, tmp_path):
    import ui.main_window as main_window
    w = _main_window
    monkeypatch.setattr(main_window.wx, "CallAfter", main_thread_call_after())
    w.statuses = []
    monkeypatch.setattr(w, "_show_status", w.statuses.append)
    # Ctrl+S des tests : pas de « dernier projet » dans les préférences de la
    # session (la fenêtre d'un autre fichier l'ouvrirait au démarrage)
    monkeypatch.setattr(w, "_remember_project", lambda: None)
    w._project_modified = False
    w._new_project()                                  # 16 pistes au départ
    yield w
    w._project_modified = False
    w._new_project()
    w._router.wait_loaded()


def _gvp(win, tmp_path, n, name="p.gvp"):
    """Projet enregistré par la fenêtre puis élargi à n pistes (pattern 1)."""
    src = str(tmp_path / "src.gvp")
    win._project_path = src
    win._save_project()
    d = json.load(open(src))
    d["patterns"][0] = _wide_dict(n, _pattern_from(d["patterns"][0]))
    path = str(tmp_path / name)
    json.dump(d, open(path, "w"))
    return path


def _pattern_from(d):
    p = Pattern()
    p.from_dict(d)
    return p


def _open(win, path):
    win._project_path = path
    win._load_project()



@pytest.mark.gui
def test_open_24_tracks_project(win, tmp_path):
    _open(win, _gvp(win, tmp_path, 24))
    assert win._router.num_tracks == 24
    assert win._pattern_list[0]._num_tracks == 24
    # un nombre par pattern (Phase 9 étape 15b1, D1) : les autres gardent 16
    assert all(p._num_tracks == 16 for p in win._pattern_list[1:])
    assert win._track_list.GetCount() == 24
    assert win._router._track_volumes[20] == 42
    assert "Track_23 (Vingt-trois)" in win._track_list.GetString(22)
    assert win._track_list.GetString(23).strip().startswith("Track_24 - ")
    assert "ignorée" not in win._project_loaded_msg()


@pytest.mark.gui
def test_open_120_tracks_project_loaded_whole(win, tmp_path):
    # au-delà de 99 : rien n'est coupé ni annoncé (15b1, D2)
    _open(win, _gvp(win, tmp_path, 120))
    assert win._router.num_tracks == 120
    assert win._track_list.GetCount() == 120
    assert "ignorée" not in win._project_loaded_msg()


@pytest.mark.gui
def test_fit_project_tracks_removed(win):
    assert not hasattr(win, "_fit_project_tracks")
    assert not hasattr(win, "_fit_tracks_if_any")


@pytest.mark.gui
def test_ctrl_n_back_to_16_with_current_track_kept_in_range(win, tmp_path):
    _open(win, _gvp(win, tmp_path, 24))
    win._player._cur_track = 23
    win._track_list.SetSelection(23)
    win._new_project()
    assert win._router.num_tracks == 16
    assert win._track_list.GetCount() == 16
    assert win._player._cur_track == 15
    assert win._track_list.GetSelection() == 15


@pytest.mark.gui
def test_switch_pattern_follows_its_track_count(win, tmp_path):
    _open(win, _gvp(win, tmp_path, 24))
    win._player._cur_track = 22
    win._switch_pattern(1)                             # pattern à 16 pistes
    assert win._pattern_list[1]._num_tracks == 16      # pas complété (D1)
    assert win._router.num_tracks == 16
    assert win._track_list.GetCount() == 16
    assert win._player._cur_track == 15                # ramenée dans le pattern
    win._switch_pattern(0)
    assert win._router.num_tracks == 24
    assert win._track_list.GetCount() == 24
    assert win._router._track_volumes[20] == 42


@pytest.mark.gui
def test_new_pattern_not_completed(win, tmp_path):
    _open(win, _gvp(win, tmp_path, 24))
    fresh = Pattern()
    win._apply_pattern_from_store(fresh)
    assert fresh._num_tracks == 16
    assert win._router.num_tracks == 16
    for n in ROUTER_LISTS:
        assert len(getattr(win._router, n)) == 16, n


@pytest.mark.gui
def test_pattern_with_3_tracks_round_trip_through_project(win, tmp_path):
    pat = win._pattern_list[win._cur_pattern_idx]
    pat.remove_tracks(range(3, 16))
    win._apply_pattern_from_store(pat)
    path = str(tmp_path / "trois.gvp")
    win._project_path = path
    win._save_project()
    win._new_project()
    _open(win, path)
    assert win._pattern_list[0]._num_tracks == 3
    assert win._router.num_tracks == 3
    win._refresh_track_list()
    assert win._track_list.GetCount() == 3


@pytest.mark.gui
def test_undo_restores_track_count(win):
    state = win._capture_state()                       # projet à 16 pistes
    pat = win._pattern_list[win._cur_pattern_idx]
    pat._extend_tracks(20)
    win._apply_pattern_from_store(pat)
    win._refresh_track_list()
    assert win._track_list.GetCount() == 20
    win._restore_state(state)
    win._refresh_track_list()
    assert win._router.num_tracks == 16
    assert win._track_list.GetCount() == 16


@pytest.mark.gui
def test_track_21_volume_step(win, tmp_path):
    _open(win, _gvp(win, tmp_path, 24))
    win._player._cur_track = 20
    win._key_manager.track_volume_step(5)
    assert win.statuses[-1] == "Piste 21: Volume 47"
    assert win._router.get_track_volume(20) == 47


@pytest.mark.gui
def test_song_advance_follows_pattern_track_count(win, tmp_path):
    # D12 : le routeur suit le pattern joué, la liste des pistes est refaite
    _open(win, _gvp(win, tmp_path, 24))
    win._refresh_track_list()
    win._player._cur_track = 20
    win._pattern_list[3] = Pattern()                   # pattern neuf à 16 pistes
    win._on_song_advance(3)
    assert win._pattern_list[3]._num_tracks == 16
    assert win._router.num_tracks == 16
    for n in ROUTER_LISTS:
        assert len(getattr(win._router, n)) == 16, n
    assert win._track_list.GetCount() == 16
    assert win._player._cur_track == 15
    win._on_song_advance(0)
    assert win._router.num_tracks == 24
    assert win._track_list.GetCount() == 24


def test_ext_chase_reaches_tracks_beyond_16(monkeypatch):
    r = _router()
    r.set_num_tracks(24)
    seen = []
    monkeypatch.setattr(r, "_ext_port", lambda t: ("X", object()) if t == 20 else None)
    monkeypatch.setattr(r, "_ext_cc", lambda *a: None)
    monkeypatch.setattr(r, "ext_program", lambda t, prog: seen.append(t))
    monkeypatch.setattr(r, "ext_mix", lambda t: None)
    r.ext_chase()
    assert seen == [20]


def test_midi_editor_bank_sync_on_track_beyond_16(monkeypatch):
    from types import SimpleNamespace
    from ui.mew_editing import EditingMixin
    r = _router()
    r.set_num_tracks(24)
    calls = []
    monkeypatch.setattr(r, "_chan_slot_of", lambda t: 0)
    monkeypatch.setattr(r, "set_track_channel", lambda t, ch: calls.append((t, ch)))
    monkeypatch.setattr(r, "chase", lambda tape, off: calls.append("chase"))
    parent = SimpleNamespace(_router=r, _refresh_track_list=lambda: None,
                             _player=SimpleNamespace(_pattern=Pattern(),
                                                     _current_offset=lambda: 0.0))
    EditingMixin._sync_bank_after_edit(SimpleNamespace(_parent=parent),
                                       {"track": 20, "type": "pgm", "offset": 0, "channel": 4})
    assert calls == [(20, 4), "chase"]
