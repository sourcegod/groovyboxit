#python3
"""
    File: tests/test_track_effects.py
    Effets en temps réel dans l'appli (Phase 9 étape 11e1, tests de 11d1,
    docs/DESIGN.md § Phase 9 étape 11a, E4 à E6, E9) :
    - track_effects : défaut, normalize (fichier abîmé, ancien projet),
      listes, copie profonde, new_effect ;
    - sync_chain : ajout ou retrait d'un seul effet sans rouvrir les autres,
      rechargement sinon, paramètres, bypass d'un effet et de la chaîne ;
    - Pattern (track_effects du .gvp, copie dans to_dict, ancien projet,
      pistes ajoutées), TrackRouter, recopie routeur ↔ pattern ;
    - InputMonitor.set_chain : avant le gain, queues quand l'entrée se tait,
      chaîne contournée = rien de changé ;
    - EffectsMixin sur une fenêtre factice avec le vrai AudioMonitorMixin :
      Effets > Audio, Appliquer les effets, F9, chaîne de la piste
      monitorée (Undo, autre piste, monitoring coupé, fichier abîmé) ;
    - touches F9, Ctrl+F, Ctrl+Shift+F, Alt+Shift+F par le KeyManager ;
      menu Effets ;
    - une vraie fenêtre principale (gui) : ajout, F9, Undo, duplication,
      enregistrement et réouverture du projet.
    Date: Wed, 02/12/2026
    Author: Coolbrother
"""
import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import pytest
import wx

import effects
import track_effects as tfx
from audio.input_monitor import InputMonitor
from conftest import main_thread_call_after
from pattern import Pattern, TRACK_AUDIO
from ui import menu_bar
from ui.mw_effects import EffectsMixin, tracks_text
from ui.mw_patterns import PatternMixin
from test_input_monitor import Win as MonitorWin, FakeStream, _on, DEVICES
import ui.mw_audio_monitor as mam
import ui.mw_audio_rec as mar

SR = 44100


def _fx(*names, active=True, bypass=False):
    fx = tfx.default()
    fx["effects"] = [tfx.new_effect(n) for n in names]
    fx["active"], fx["bypass"] = active, bypass
    return fx


# ----------------------------------------------------------------------
# track_effects : données
# ----------------------------------------------------------------------

def test_default():
    assert tfx.default() == {"effects": [], "active": True, "bypass": False}
    assert tfx.default() is not tfx.default()


@pytest.mark.parametrize("value", [None, 3, "x", [], {"effects": "non"}])
def test_normalize_bad_values_give_the_default(value):
    assert tfx.normalize(value) == tfx.default()


def test_normalize_keeps_good_fields_and_drops_bad_effects():
    fx = {"effects": [{"name": "delay", "params": {"mix": 10}, "bypass": True},
                      {"params": {}}, "chorus", {"name": 5},
                      {"name": "reverb", "params": "rien"}],
          "active": False, "bypass": True}
    assert tfx.normalize(fx) == {
        "effects": [{"name": "delay", "params": {"mix": 10}, "bypass": True},
                    {"name": "reverb", "params": {}, "bypass": False}],
        "active": False, "bypass": True}


def test_normalize_only_strict_booleans():
    fx = tfx.normalize({"active": 0, "bypass": 1, "effects": [{"name": "delay", "bypass": "oui"}]})
    assert fx["active"] is True and fx["bypass"] is False
    assert fx["effects"][0]["bypass"] is False


def test_normalize_is_a_copy():
    src = {"effects": [{"name": "delay", "params": {"mix": 10}}]}
    out = tfx.normalize(src)
    out["effects"][0]["params"]["mix"] = 99
    assert src["effects"][0]["params"]["mix"] == 10


def test_normalize_list_pads_and_cuts():
    assert tfx.normalize_list(None, 3) == [tfx.default()] * 3
    lst = tfx.normalize_list([_fx("delay"), None, _fx(), _fx()], 2)
    assert len(lst) == 2 and lst[0]["effects"][0]["name"] == "delay" and lst[1] == tfx.default()


def test_copy_list_is_deep():
    lst = [_fx("delay")]
    cp = tfx.copy_list(lst)
    cp[0]["effects"][0]["params"]["mix"] = 1.0
    assert lst[0]["effects"][0]["params"]["mix"] == 30.0


def test_heard():
    assert tfx.heard(_fx())
    assert not tfx.heard(_fx(active=False))
    assert not tfx.heard(_fx(bypass=True))


def test_new_effect():
    assert tfx.new_effect("delay", {"mix": 50}) == {
        "name": "delay", "params": {"time_ms": 350.0, "feedback": 35.0, "mix": 50.0},
        "bypass": False}
    with pytest.raises(ValueError):
        tfx.new_effect("delay", {"mix": 500})
    with pytest.raises(KeyError):
        tfx.new_effect("reverb")


# ----------------------------------------------------------------------
# sync_chain
# ----------------------------------------------------------------------

def _states(chain):
    return [s.state for s in chain._slots]


def test_sync_from_empty():
    chain = effects.Chain(SR, 2)
    tfx.sync_chain(chain, _fx("delay", "chorus"))
    assert chain.names() == ["delay", "chorus"] and not chain.bypass


def test_sync_one_added_keeps_the_others():
    chain = effects.Chain(SR, 2)
    tfx.sync_chain(chain, _fx("delay", "chorus"))
    before = _states(chain)
    tfx.sync_chain(chain, _fx("delay", "amplifier", "chorus"))
    assert chain.names() == ["delay", "amplifier", "chorus"]
    after = _states(chain)
    assert after[0] is before[0] and after[2] is before[1]
    assert chain._slots[1].cur == 0.0                    # fondu d'entrée


def test_sync_one_removed_keeps_the_others():
    chain = effects.Chain(SR, 2)
    tfx.sync_chain(chain, _fx("delay", "amplifier", "chorus"))
    before = _states(chain)
    tfx.sync_chain(chain, _fx("delay", "chorus"))
    after = _states(chain)
    assert chain.names() == ["delay", "chorus"]
    assert after[0] is before[0] and after[1] is before[2]


def test_sync_other_change_reloads():
    chain = effects.Chain(SR, 2)
    tfx.sync_chain(chain, _fx("delay", "chorus"))
    before = _states(chain)
    tfx.sync_chain(chain, _fx("chorus", "delay"))
    assert chain.names() == ["chorus", "delay"]
    assert not set(map(id, _states(chain))) & set(map(id, before))


def test_sync_params_and_effect_bypass():
    chain = effects.Chain(SR, 2)
    fx = _fx("delay", "amplifier")
    tfx.sync_chain(chain, fx)
    st = _states(chain)
    fx["effects"][0]["params"]["time_ms"] = 20.0
    fx["effects"][1]["bypass"] = True
    tfx.sync_chain(chain, fx)
    assert _states(chain) == st                          # rien de rouvert
    assert chain.params(0)["time_ms"] == 20.0 and chain._slots[0].state.delay == 882
    assert chain.effect_bypass(1) and not chain.effect_bypass(0)


@pytest.mark.parametrize("active, bypass, off", [(True, False, False), (False, False, True),
                                                 (True, True, True), (False, True, True)])
def test_sync_chain_bypass(active, bypass, off):
    chain = effects.Chain(SR, 2)
    tfx.sync_chain(chain, _fx("delay", active=active, bypass=bypass))
    assert chain.bypass is off
    tfx.sync_chain(chain, _fx("delay"))
    assert chain.bypass is False


def test_sync_unknown_effect_reloads_and_stays_silent():
    chain = effects.Chain(SR, 2)
    tfx.sync_chain(chain, _fx("delay"))
    fx = _fx("delay")
    fx["effects"].append({"name": "reverb", "params": {"size": 2}, "bypass": False})
    tfx.sync_chain(chain, fx)
    assert chain.missing() == ["reverb"]
    tfx.sync_chain(chain, fx)                            # paramètres figés : pas d'erreur


def test_sync_refused_params_raise_and_leave_the_chain():
    chain = effects.Chain(SR, 2)
    tfx.sync_chain(chain, _fx("chorus"))
    bad = {"effects": [{"name": "delay", "params": {"mix": 500}, "bypass": False}],
           "active": True, "bypass": False}
    with pytest.raises(ValueError):
        tfx.sync_chain(chain, bad)
    assert chain.names() == ["chorus"]


# ----------------------------------------------------------------------
# Pattern, routeur, recopie
# ----------------------------------------------------------------------

def test_pattern_default_and_round_trip_through_json():
    p = Pattern()
    assert p._track_effects == [tfx.default()] * p._num_tracks
    p._track_effects[2] = _fx("delay", bypass=True)
    d = json.loads(json.dumps(p.to_dict()))
    q = Pattern()
    q.from_dict(d)
    assert q._track_effects == p._track_effects


def test_pattern_to_dict_is_a_deep_copy():
    p = Pattern()
    p._track_effects[0] = _fx("delay")
    d = p.to_dict()
    p._track_effects[0]["effects"][0]["params"]["mix"] = 99.0
    assert d["track_effects"][0]["effects"][0]["params"]["mix"] == 30.0


def test_old_project_without_effects():
    p = Pattern()
    d = p.to_dict()
    del d["track_effects"]
    p._track_effects[1] = _fx("chorus")
    p.from_dict(d)
    assert p._track_effects == [tfx.default()] * p._num_tracks


def test_damaged_effects_normalized_on_load():
    p = Pattern()
    d = p.to_dict()
    d["track_effects"] = [{"effects": [{"name": "delay"}], "bypass": "oui"}, "x"]
    p.from_dict(d)
    assert p._track_effects[0] == {"effects": [{"name": "delay", "params": {}, "bypass": False}],
                                   "active": True, "bypass": False}
    assert p._track_effects[1] == tfx.default()
    assert len(p._track_effects) == p._num_tracks


def test_added_tracks_get_no_effect():
    p = Pattern()
    n = p._num_tracks
    p._track_effects[0] = _fx("delay")
    p._extend_tracks(n + 2)
    assert len(p._track_effects) == n + 2
    assert p._track_effects[0]["effects"][0]["name"] == "delay"
    assert p._track_effects[-1] == tfx.default()


def test_router_has_one_chain_per_track():
    from track_router import TrackRouter
    assert hasattr(TrackRouter, "render_copy")
    src = open(os.path.join(os.path.dirname(__file__), "..", "src", "track_router.py"),
               encoding="utf-8").read()
    assert "self._track_effects   = track_effects.normalize_list(None, self.NUM_TRACKS)" in src
    assert "r._track_effects      = track_effects.copy_list(self._track_effects)" in src


def _flush_win(router_fx):
    n = len(router_fx)
    router = SimpleNamespace(_track_slots=[0] * n, _track_mutes=[False] * n,
                             _track_solos=[False] * n, _track_volumes=[100] * n,
                             _track_pans=[0] * n, _track_channels=[0] * n,
                             _track_midi_outs=[""] * n, _track_midi_ins=[""] * n,
                             _track_kinds=["midi"] * n, _track_audio_ins=[""] * n,
                             _track_effects=router_fx, _track_post_fader=[True] * n,
                             _track_frozen=[None] * n)          # 16d1
    return SimpleNamespace(_router=router, _player=SimpleNamespace(_pattern=Pattern(), bpm=120))


def test_flush_copies_the_router_effects_into_the_pattern():
    fx = tfx.normalize_list(None, 16)
    fx[4] = _fx("distortion")
    win = _flush_win(fx)
    out = Pattern()
    PatternMixin._flush_pattern_to_store(win, out)
    assert out._track_effects[4]["effects"][0]["name"] == "distortion"
    fx[4]["effects"][0]["params"]["mix"] = 1.0                   # copie profonde
    assert out._track_effects[4]["effects"][0]["params"]["mix"] == 100.0


# ----------------------------------------------------------------------
# InputMonitor.set_chain
# ----------------------------------------------------------------------

def _mon(gain=1.0):
    mon = InputMonitor(SR, stream_factory=lambda **kw: FakeStream(**kw))
    mon.set_gain(gain, 0)
    mon._gain.vol_l = mon._gain.vol_r = mon._gain.tgt_l
    mon._gain.ramp = 0
    return mon


def _render(mon, frames=512):
    mix = np.zeros((frames, 2), np.float32)
    mon.render(mix)
    return mix


def _chain(*desc):
    chain = effects.Chain(SR, 2)
    chain.load(list(desc))
    return chain


def test_set_chain_and_property():
    mon = _mon()
    assert mon.chain is None
    chain = _chain()
    mon.set_chain(chain)
    assert mon.chain is chain
    mon.set_chain(None)
    assert mon.chain is None


def test_chain_applied_before_the_gain():
    mon = _mon(gain=0.5)
    mon.set_chain(_chain({"name": "amplifier", "params": {"db": 20}}))
    mon.feed(np.full((512, 1), 0.1, np.float32))
    mix = _render(mon)
    assert np.allclose(mix, 0.1 * 10 * 0.5, atol=1e-5)


def test_tails_continue_when_the_input_stops():
    mon = _mon()
    mon.set_chain(_chain({"name": "delay", "params": {"time_ms": 20, "feedback": 50,
                                                      "mix": 50}}))
    imp = np.zeros((256, 1), np.float32)
    imp[0] = 1.0
    mon.feed(imp)
    out = np.concatenate([_render(mon)[:, 0] for _ in range(10)])
    peaks = np.nonzero(np.abs(out) > 1e-4)[0]
    assert list(peaks[:5]) == [0, 882, 1764, 2646, 3528]
    assert np.allclose(out[peaks[1:5]], [0.5, 0.25, 0.125, 0.0625], atol=1e-4)
    assert mon.pending() == 0


def test_without_chain_silence_while_starved():
    mon = _mon()
    assert not _render(mon).any()


def test_silent_chain_changes_nothing():
    a, b = _mon(), _mon()
    chain = _chain({"name": "amplifier", "params": {"db": 20}})
    chain.set_bypass(True)
    chain._cur = 0.0                                  # fondu fini
    b.set_chain(chain)
    block = (np.random.default_rng(3).uniform(-0.5, 0.5, (600, 1))).astype(np.float32)
    a.feed(block)
    b.feed(block)
    assert np.array_equal(_render(a), _render(b))
    assert np.array_equal(_render(a), _render(b))     # reste de 88 échantillons
    assert not _render(b).any()                       # vide : rien, comme sans chaîne


def test_partial_block_then_silence_through_the_chain():
    mon = _mon()
    mon.set_chain(_chain({"name": "amplifier", "params": {"db": 0}}))
    mon.feed(np.full((300, 1), 0.2, np.float32))
    mix = _render(mon)
    assert np.allclose(mix[:300], 0.2) and not mix[300:].any()


def test_large_block_grows_the_work_buffer():
    mon = _mon()
    mon.set_chain(_chain({"name": "amplifier"}))
    mon.feed(np.full((3000, 1), 0.1, np.float32))
    mix = _render(mon, frames=3000)
    assert len(mon._work) >= 3000 and np.isfinite(mix).all()


# ----------------------------------------------------------------------
# EffectsMixin sur une fenêtre factice (vrai AudioMonitorMixin)
# ----------------------------------------------------------------------

class FxWin(EffectsMixin, MonitorWin):
    def __init__(self):
        self._init_effects()
        super().__init__()
        from audio.sound_device_driver import Mixer
        self._audio_driver = Mixer(SR)         # vrai Mixer : bus par piste (12d1)
        self._router._track_effects = tfx.normalize_list(None, 16)
        self._track_editor = SimpleNamespace(sel=[])
        self._track_editor.get_effective_tracks = \
            lambda cur: sorted(self._track_editor.sel) or [cur]
        self.modified = 0
        from undo_manager import UndoManager
        self._undo = UndoManager()          # repère des dialogues d'effets (11h1)
        self._mix_undo_last = None
        self._player.playing = False
        self.toggled = 0

    def _play_toggle(self):
        self.toggled += 1
        self._player.playing = not self._player.playing

    def _mark_modified(self):
        self.modified += 1


@pytest.fixture
def win(monkeypatch):
    monkeypatch.setattr(mar.audio_devices, "find_device",
                        lambda name, api, kind: DEVICES.get(name))
    monkeypatch.setattr(mar.audio_devices, "default_device", lambda api, kind: "Défaut")
    monkeypatch.setattr(mar.audio_devices, "default_hostapi", lambda: "ALSA")
    monkeypatch.setattr(mam.audio_devices, "input_channels", lambda idx: 1)
    w = FxWin()
    w._router._track_kinds[0] = TRACK_AUDIO
    return w


def test_tracks_text():
    assert tracks_text([1]) == "piste 2"
    assert tracks_text([1, 2]) == "pistes 2, 3"


def test_add_effect_from_the_menu(win):
    win._menu_add_effect("delay")
    fx = win._router._track_effects[0]
    assert fx["effects"] == [tfx.new_effect("delay")]
    assert win.undos == ["Effet ajouté : Simple Delay, piste 1"]
    assert win.statuses[-1] == "Effet ajouté : Simple Delay, piste 1"


def test_add_effect_appends_at_the_end_with_a_new_description(win):
    win._menu_add_effect("delay")
    first = win._router._track_effects[0]
    win._menu_add_effect("chorus")
    assert [e["name"] for e in win._router._track_effects[0]["effects"]] == ["delay", "chorus"]
    assert [e["name"] for e in first["effects"]] == ["delay"]       # état de l'Undo intact


def test_add_effect_on_a_midi_track(win):
    """Depuis la Phase 9 étape 12d1, une piste MIDI entend ses effets (bus) :
    plus de remarque « entendu seulement sur l'entrée monitorée »."""
    win._player._cur_track = 3
    win._menu_add_effect("chorus")
    assert win.statuses[-1] == "Effet ajouté : Chorus, piste 4"
    assert win._router._track_effects[3]["effects"][0]["name"] == "chorus"
    assert win._audio_driver.bus_chain(3) is win._fx_chain


def test_effect_heard_by_the_monitor_at_once(win):
    _on(win)
    win._menu_add_effect("amplifier")
    assert win._audio_driver.bus_chain(0) is win._fx_chain          # bus de la piste (12d1)
    assert win._monitor.render in win._audio_driver._buses[0].sources
    assert win._fx_chain.names() == ["amplifier"]


def test_toggle_effects_with_undo(win):
    """Activer / retirer les effets (ce que faisait « Appliquer les effets »
    avant la Phase 9 étape 12h1) ; sur une chaîne qui a des effets (12i4)."""
    win._router._track_effects[0] = _fx("delay")
    win._menu_toggle_effects()
    assert win._router._track_effects[0]["active"] is False
    assert win.undos == ["Effets retirés : piste 1"]
    assert win.statuses[-1] == "Effets retirés : piste 1"
    win._menu_toggle_effects()
    assert win._router._track_effects[0]["active"] is True
    assert win.undos[-1] == "Effets activés : piste 1"


def test_apply_effects_on_selected_tracks_follows_the_current_one(win):
    """Courante (piste 1) sans effet, hors sélection (12i4) : état pris sur
    la première piste visée qui a des effets (piste 2, appliquée)."""
    win._router._track_effects[1] = _fx("delay")
    win._router._track_effects[2] = _fx("delay", active=False)
    win._track_editor.sel = [1, 2]
    win._menu_toggle_effects()                         # piste 2 appliquée → retirées
    assert [win._router._track_effects[t]["active"] for t in (0, 1, 2)] == [True, False, False]
    assert win.statuses[-1] == "Effets retirés : pistes 2, 3"


def test_f9_bypass_without_undo_marks_modified(win):
    win._toggle_effects_bypass()
    assert win._router._track_effects[0]["bypass"] is True
    assert win.undos == [] and win.modified == 1
    assert win.statuses[-1] == "Chaîne piste 1 : bypass"
    win._toggle_effects_bypass()
    assert win._router._track_effects[0]["bypass"] is False
    assert win.statuses[-1] == "Chaîne piste 1 : active"


def test_f9_on_selected_tracks(win):
    win._track_editor.sel = [1, 2]
    win._toggle_effects_bypass()
    assert [win._router._track_effects[t]["bypass"] for t in (0, 1, 2)] == [False, True, True]
    assert win.statuses[-1] == "Chaîne pistes 2, 3 : bypass"


def test_f9_and_apply_reach_the_heard_chain(win):
    _on(win)
    win._menu_add_effect("delay")
    win._toggle_effects_bypass()
    assert win._fx_chain.bypass
    win._toggle_effects_bypass()
    win._menu_toggle_effects()
    assert win._fx_chain.bypass


def test_monitor_refresh_follows_an_undo(win):
    _on(win)
    win._menu_add_effect("delay")
    chain = win._fx_chain
    win._router._track_effects[0] = tfx.default()     # Ctrl+Z : routeur rétabli
    win._update_monitor()
    assert win._fx_chain is chain and chain.names() == []


def test_each_track_keeps_its_own_chain(win):
    """12d1 : une chaîne par piste, sur son bus, gardée au changement de
    piste (mémoires et queues continuent) ; le monitoring suit la piste."""
    win._router._track_kinds[1] = TRACK_AUDIO
    win._router._track_effects[1] = _fx("chorus")
    _on(win)
    win._menu_add_effect("delay")
    first = win._fx_chain
    win._player._cur_track = 1
    win._update_monitor()
    assert win._fx_chain is not first and win._fx_chain.names() == ["chorus"]
    assert win._monitor.render in win._audio_driver._buses[1].sources
    assert win._monitor.render not in win._audio_driver._buses[0].sources
    win._player._cur_track = 0
    win._update_monitor()
    assert win._fx_chain is first and win._audio_driver.bus_chain(0) is first


def test_monitor_closed_leaves_the_track_chain(win):
    _on(win)
    win._menu_add_effect("delay")
    mon = win._monitor
    chain = win._fx_chain
    win._apply_record_options(dict(win._record_options, monitor=False))
    assert win._monitor is None and win._monitor_bus is None
    assert mon.render not in win._audio_driver._buses[0].sources
    assert mon.render not in win._audio_driver._render_sources
    win._sync_effects_chain()                                # chaîne de la piste gardée
    assert win._fx_chain is chain and win._audio_driver.bus_chain(0) is chain


def test_damaged_chain_announced_and_emptied(win):
    win._router._track_effects[0] = {"effects": [{"name": "delay", "params": {"mix": 500},
                                                  "bypass": False}],
                                     "active": True, "bypass": False}
    _on(win)
    assert win._fx_chain.names() == []
    assert any(s.startswith("Effets de la piste 1 : delay : mix hors de") for s in win.statuses)


def test_params_shortcut_without_effect(win):
    """Ctrl+F sur une piste sans effet : rien d'ouvert (le dialogue lui-même :
    tests de 11i1)."""
    win._effect_params_dialog()
    assert win.statuses[-1] == "Aucun effet sur la piste 1 (Ctrl+Shift+F pour en ajouter)"


# ----------------------------------------------------------------------
# Touches (KeyManager), menu Effets
# ----------------------------------------------------------------------

def _km_calls(*names):
    from test_key_manager import make_km
    app, fake, km = make_km()
    seen = []
    for n in names:
        setattr(fake, n, lambda n=n: seen.append(n))
    return fake, km, seen


def test_f9_through_key_manager():
    """F9 : Bypass de la chaîne ; Ctrl+F9 : Bypass des effets (12i3)."""
    from test_key_manager import FakeEvent
    fake, km, seen = _km_calls("_toggle_effects_bypass", "_toggle_all_effects_bypass")
    km.handle(FakeEvent(key=wx.WXK_F9))
    km.handle(FakeEvent(key=wx.WXK_F9, ctrl=True))
    assert seen == ["_toggle_effects_bypass", "_toggle_all_effects_bypass"]
    for mods in ({"shift": True}, {"alt": True}, {"ctrl": True, "shift": True}):
        km.handle(FakeEvent(key=wx.WXK_F9, **mods))
    assert seen == ["_toggle_effects_bypass", "_toggle_all_effects_bypass"]


def test_ctrl_f_and_ctrl_shift_f_open_the_effect_dialogs():
    from test_key_manager import FakeEvent
    fake, km, seen = _km_calls("_effect_params_dialog", "_add_effect_dialog")
    km.handle(FakeEvent(key=ord('F'), ctrl=True))
    km.handle(FakeEvent(key=ord('F'), ctrl=True, shift=True))
    assert seen == ["_effect_params_dialog", "_add_effect_dialog"]
    assert "double_pattern" not in fake._player.calls


def test_alt_shift_f_opens_the_event_filter():
    from test_key_manager import FakeEvent
    fake, km, seen = _km_calls("_open_midi_editor_window")
    fake._midi_editor_window = SimpleNamespace(_filter_dialog=lambda: seen.append("filtre"))
    km.handle(FakeEvent(key=ord('F'), alt=True, shift=True))
    assert seen == ["_open_midi_editor_window", "filtre"]


def test_shift_f_is_free():
    from test_key_manager import FakeEvent
    fake, km, seen = _km_calls()
    km.handle(FakeEvent(key=ord('F'), shift=True))
    assert "halve_pattern" not in fake._player.calls


def _effects_menu():
    return dict((t, i) for t, _l, i in menu_bar.MENUS)["Effets"]


def test_effects_menu_layout():
    items = _effects_menu()
    texts = [None if it is menu_bar.SEP else it.text() for it in items]
    assert texts == ["Appliquer les effets", None, "Audio", "Midi", None, "Ajouter un effet…",
                     "Paramètres des effets…", None, "Activer / retirer les effets",
                     "Bypass de la chaîne", "Bypass des effets"]       # 12i3
    accels = {it.text(): getattr(it, "accel", None) for it in items if it is not menu_bar.SEP}
    assert accels["Ajouter un effet…"] == "Ctrl+Shift+F"
    assert accels["Paramètres des effets…"] == "Ctrl+F"
    assert accels["Bypass de la chaîne"] == "F9" and accels["Bypass des effets"] == "Ctrl+F9"
    checks = {it.text(): getattr(it, "check", None) for it in items if it is not menu_bar.SEP}
    assert {t: c for t, c in checks.items() if c} == {
        "Activer / retirer les effets": "_fx_menu_active",
        "Bypass de la chaîne": "_fx_menu_chain_bypass",
        "Bypass des effets": "_fx_menu_all_bypass"}
    assert all(it.windows == (menu_bar.MAIN,) for it in items
               if it is not menu_bar.SEP and it.text() != "Midi")


def test_audio_submenu_lists_the_registered_effects():
    audio = _effects_menu()[2]
    assert [it.text() for it in audio.items] == [effects.label_of(n) for n in effects.names("audio")]
    assert [it.args for it in audio.items] == [(n,) for n in effects.names("audio")]
    assert {it.call for it in audio.items} == {"_menu_add_effect"}


def test_midi_submenu_is_a_waiting_item():
    (only,) = _effects_menu()[3].items
    assert only.text() == "Aucun effet MIDI pour l'instant"
    assert only.windows == () and only.call is None and only.accel is None


def test_moved_shortcuts_in_the_menus():
    found = {}
    for _t, _l, items in menu_bar.MENUS:
        stack = list(items)
        while stack:
            it = stack.pop()
            if isinstance(it, menu_bar.Submenu):
                stack.extend(it.items)
            elif it is not menu_bar.SEP:
                found[it.text()] = it.accel
    assert found["Doubler"] == "Ctrl+H" and found["Diviser"] == "Shift+H"
    assert found["Filtre des événements…"] == "Alt+Shift+F"


def test_help_lists_the_effects_shortcuts():
    doc = open(os.path.join(os.path.dirname(__file__), "..", "docs", "shortcuts.md"),
               encoding="utf-8").read()
    assert "--- Effets en temps réel" in doc
    for text in ("Ctrl+Shift+F     Ajouter un effet", "Ctrl+F           Paramètres des effets",
                 "F9               Bypass de la chaîne", "Ctrl+F9          Bypass des effets",
                 "Ctrl+H           Doubler le pattern",
                 "Shift+H          Diviser le pattern",
                 "Alt+Shift+F      Ouvrir l'éditeur MIDI"):
        assert text in doc, text


# ----------------------------------------------------------------------
# Vraie fenêtre principale
# ----------------------------------------------------------------------

@pytest.mark.gui
def test_real_main_window_effects(isolated_preferences, tmp_path, monkeypatch):
    """Une seule vraie MainWindow (clients ALSA) : ajout par le menu, F9 par
    le clavier, Undo, duplication du pattern, enregistrement et réouverture."""
    from ui.main_window import MainWindow
    from test_key_manager import FakeEvent
    monkeypatch.setattr(wx, "CallAfter", main_thread_call_after())
    win = None
    try:
        win = MainWindow(no_fluidsynth=True, no_sfizz=True)
        win._player._cur_track = 2
        win._menu_add_effect("delay")
        win._menu_add_effect("chorus")
        assert [e["name"] for e in win._router._track_effects[2]["effects"]] == ["delay", "chorus"]
        win._key_manager.handle(FakeEvent(key=wx.WXK_F9))
        assert win._router._track_effects[2]["bypass"] is True
        win._undo_action()                                       # retire Chorus
        assert [e["name"] for e in win._router._track_effects[2]["effects"]] == ["delay"]
        # duplication (Ctrl+Shift+W) : le pattern du store reçoit les effets
        win._flush_pattern_to_store(win._pattern_list[5])
        win._switch_pattern(5)
        assert win._router._track_effects[2]["effects"][0]["name"] == "delay"
        win._switch_pattern(0)
        path = str(tmp_path / "Fx" / "Fx.gvp")
        os.makedirs(os.path.dirname(path))
        win._project_path = path
        win._save_project()
        data = json.load(open(path, encoding="utf-8"))
        saved = data["patterns"][0]["track_effects"][2] if "patterns" in data else None
        assert saved is not None and saved["effects"][0]["name"] == "delay"
        win._router._track_effects[2] = tfx.default()
        win._load_project()
        fx = win._router._track_effects[2]
        assert [e["name"] for e in fx["effects"]] == ["delay"]
    finally:
        if win is not None:
            win._router.wait_loaded()
            win._close_midi_devices()
            win._audio_driver.close()
            win.Destroy()


# ----------------------------------------------------------------------
# Dialogue « Ajouter un effet… » (Phase 9 étape 11g1, tests de 11f1)
# ----------------------------------------------------------------------

from ui.dialogs_effects import AddEffectDialog, effect_label     # noqa: E402


@pytest.fixture
def frame():
    app = wx.GetApp() or wx.App(False)          # wx.App de la session (17b1)
    f = wx.Frame(None)
    yield f
    f.Destroy()


def _dlg(frame, fx=None, track=1, **kw):
    seen = []
    d = AddEffectDialog(frame, track, fx if fx is not None else tfx.default(),
                        apply=kw.pop("apply", seen.append), **kw)
    return d, seen


def _used(d):
    return [d._used.GetString(i) for i in range(d._used.GetCount())]


def _button(d, label):
    for w in d.GetChildren():
        if isinstance(w, wx.Button) and w.GetLabel() == label:
            return w
    raise KeyError(label)


def _click(button):
    evt = wx.CommandEvent(wx.wxEVT_BUTTON, button.GetId())
    evt.SetEventObject(button)
    button.GetEventHandler().ProcessEvent(evt)


def _dclick(listbox):
    evt = wx.CommandEvent(wx.wxEVT_LISTBOX_DCLICK, listbox.GetId())
    evt.SetEventObject(listbox)
    listbox.GetEventHandler().ProcessEvent(evt)


def _char_hook(d, key, **mods):
    evt = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    evt.SetKeyCode(key)
    evt.SetControlDown(mods.get("ctrl", False))
    evt.SetShiftDown(mods.get("shift", False))
    evt.SetAltDown(mods.get("alt", False))
    d._on_char_hook(evt)
    return evt


def test_effect_label():
    assert effect_label("delay") == "Simple Delay"
    assert effect_label("reverb") == "reverb (inconnu)"


def test_dialog_title_lists_and_start(frame):
    d, seen = _dlg(frame, _fx("delay"), track=1)
    try:
        assert d.GetTitle() == "Ajouter un effet — piste 2"
        assert [d._avail.GetString(i) for i in range(d._avail.GetCount())] == \
            ["Amplifier", "Simple Delay", "Distortion", "Chorus"]
        assert d._avail.GetSelection() == 0
        assert _used(d) == ["Simple Delay"] and d._used.GetSelection() == 0
        assert d._used.GetName() == "Effets de la piste 2"
        assert d.note() == "aucune" and d.history() == [] and seen == []
    finally:
        d.Destroy()


def test_dialog_empty_track_has_no_selection(frame):
    d, _seen = _dlg(frame)
    try:
        assert _used(d) == [] and d.selected_effect() is None
    finally:
        d.Destroy()


def test_dialog_labels_created_before_their_fields_and_tab_order(frame):
    """Libellé avant son champ (Orca) ; l'ordre de création fait celui de Tab."""
    d, _seen = _dlg(frame)
    try:
        names = []
        for w in d.GetChildren():
            if isinstance(w, wx.StaticText):
                names.append("lbl:" + w.GetLabel().replace("&", ""))
            elif isinstance(w, wx.ListBox):
                names.append("list:" + w.GetName())
            elif isinstance(w, wx.Button):
                names.append("btn:" + w.GetLabel().replace("&", ""))
            elif isinstance(w, wx.TextCtrl):
                names.append("text:" + w.GetName())
        assert names == ["lbl:Effets disponibles :", "list:Effets disponibles", "btn:Ajouter",
                         "lbl:Effets de la piste 2 :", "list:Effets de la piste 2",
                         "btn:Supprimer", "btn:Paramètres…", "lbl:Dernière action :",
                         "text:Dernière action", "btn:Annuler", "btn:OK"]   # ordre GTK
        ok = d.FindWindow(wx.ID_OK)
        assert ok.IsThisEnabled() and d.GetDefaultItem() is ok
    finally:
        d.Destroy()


def test_dialog_mnemonics(frame):
    d, _seen = _dlg(frame)
    try:
        labels = [w.GetLabel() for w in d.GetChildren()
                  if isinstance(w, (wx.Button, wx.StaticText))]
        for text in ("Effets &disponibles :", "&Ajouter", "Effets de la &piste 2 :",
                     "&Supprimer", "Pa&ramètres…"):
            assert text in labels, text
    finally:
        d.Destroy()


def test_add_by_button_enter_and_double_click(frame):
    d, seen = _dlg(frame)
    try:
        _click(_button(d, "&Ajouter"))                        # Amplifier (sélection 0)
        d._avail.SetSelection(1)
        _dclick(d._avail)                                     # Entrée ou double-clic
        assert _used(d) == ["Amplifier", "Simple Delay"]
        assert d._used.GetSelection() == 1
        assert d.note() == "Ajouté : Simple Delay, position 2"
        assert [[e["name"] for e in fx["effects"]] for fx in seen] == \
            [["amplifier"], ["amplifier", "delay"]]
        assert seen[-1]["effects"][1] == tfx.new_effect("delay")
    finally:
        d.Destroy()


def test_add_appends_at_the_end_whatever_the_selection(frame):
    d, _seen = _dlg(frame, _fx("delay", "chorus"))
    try:
        d._used.SetSelection(0)
        assert d.add("amplifier") == 2
        assert _used(d) == ["Simple Delay", "Chorus", "Amplifier"]
    finally:
        d.Destroy()


def test_add_selected_without_selection(frame):
    d, seen = _dlg(frame)
    try:
        d._avail.SetSelection(wx.NOT_FOUND)
        assert d.add_selected() is None and seen == [] and d.history() == []
    finally:
        d.Destroy()


def test_remove_by_button_and_delete_key(frame, monkeypatch):
    d, seen = _dlg(frame, _fx("delay", "chorus", "amplifier"))
    try:
        d._used.SetSelection(1)
        _click(_button(d, "&Supprimer"))
        assert _used(d) == ["Simple Delay", "Amplifier"]
        assert d.note() == "Supprimé : Chorus" and d._used.GetSelection() == 1
        monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: d._used))
        evt = _char_hook(d, wx.WXK_DELETE)
        assert not evt.GetSkipped()
        assert _used(d) == ["Simple Delay"] and d._used.GetSelection() == 0
        assert [[e["name"] for e in fx["effects"]] for fx in seen] == \
            [["delay", "amplifier"], ["delay"]]
    finally:
        d.Destroy()


def test_remove_last_effect_and_nothing_to_remove(frame):
    d, seen = _dlg(frame, _fx("delay"))
    try:
        assert d.remove_selected() == "delay"
        assert _used(d) == [] and d.selected_effect() is None
        assert d.remove_selected() is None
        assert d.note() == "Aucun effet à supprimer" and len(seen) == 1
    finally:
        d.Destroy()


def test_delete_key_elsewhere_or_with_modifiers_follows_its_way(frame, monkeypatch):
    d, seen = _dlg(frame, _fx("delay"))
    try:
        monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: d._avail))
        assert _char_hook(d, wx.WXK_DELETE).GetSkipped()
        monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: d._used))
        assert _char_hook(d, wx.WXK_DELETE, shift=True).GetSkipped()
        assert _char_hook(d, wx.WXK_RETURN).GetSkipped()
        assert _used(d) == ["Simple Delay"] and seen == []
        assert not _char_hook(d, wx.WXK_NUMPAD_DELETE).GetSkipped()
        assert _used(d) == []
    finally:
        d.Destroy()


def test_unknown_effect_shown_and_removable(frame):
    fx = tfx.default()
    fx["effects"].append({"name": "reverb", "params": {"size": 2}, "bypass": False})
    d, seen = _dlg(frame, fx)
    try:
        assert _used(d) == ["reverb (inconnu)"]
        d.remove_selected()
        assert d.note() == "Supprimé : reverb (inconnu)"
        assert d.history()[0][0] == "Effet supprimé : reverb (inconnu), piste 2"
    finally:
        d.Destroy()


def test_params_by_button_and_enter(frame):
    """Paramètres… (11h1 : on_params(position, description) → None si rien
    de gardé)."""
    asked = []
    d, _seen = _dlg(frame, _fx("delay", "chorus"),
                    on_params=lambda i, fx: asked.append((i, len(fx["effects"]))))
    try:
        d._used.SetSelection(1)
        _click(_button(d, "Pa&ramètres…"))
        d._used.SetSelection(0)
        _dclick(d._used)
        assert asked == [(1, 2), (0, 2)] and d.note() == "Paramètres inchangés"
        assert d.history() == []
    finally:
        d.Destroy()


def test_params_without_effect(frame):
    asked = []
    d, _seen = _dlg(frame, on_params=lambda i, fx: asked.append(i))
    try:
        d.open_params()
        assert asked == [] and d.note() == "Aucun effet choisi"
    finally:
        d.Destroy()


def test_history_titles_and_states_in_order(frame):
    d, _seen = _dlg(frame, _fx("chorus"), track=3)
    try:
        d.add("delay")
        d._used.SetSelection(0)
        d.remove_selected()
        hist = d.history()
        assert [t for t, _fx in hist] == ["Effet ajouté : Simple Delay, piste 4",
                                          "Effet supprimé : Chorus, piste 4"]
        assert [[e["name"] for e in f["effects"]] for _t, f in hist] == \
            [["chorus", "delay"], ["delay"]]
    finally:
        d.Destroy()


def test_dialog_never_touches_the_given_description(frame):
    fx = _fx("delay")
    d, _seen = _dlg(frame, fx)
    try:
        d.add("chorus")
        d.remove_selected()
        assert fx == _fx("delay")
        d.fx()["effects"].clear()
        assert len(d.fx()["effects"]) == 1
    finally:
        d.Destroy()


def test_dialog_keeps_active_and_bypass(frame):
    d, seen = _dlg(frame, _fx("delay", active=False, bypass=True))
    try:
        d.add("chorus")
        assert seen[-1]["active"] is False and seen[-1]["bypass"] is True
    finally:
        d.Destroy()


def test_dialog_without_apply(frame):
    d = AddEffectDialog(frame, 0, tfx.default())
    try:
        d.add("delay")
        assert len(d.history()) == 1
    finally:
        d.Destroy()


# -- Fenêtre : Ctrl+Shift+F ----------------------------------------------------

class FakeAddDialog:
    """Remplace AddEffectDialog : joue ops (« +nom », « -position ») puis
    rend result."""
    last = None

    def __init__(self, parent, track, fx, apply=None, on_params=None):
        FakeAddDialog.last = self
        self.track, self.start, self.apply, self.on_params = track, fx, apply, on_params
        self.fx_ = tfx.normalize(fx)
        self.hist = []
        self.destroyed = False

    def play(self, ops):
        for op in ops:
            if op.startswith("+"):
                self.fx_["effects"].append(tfx.new_effect(op[1:]))
                title = "ajout " + op[1:]
            else:
                e = self.fx_["effects"].pop(int(op[1:]))
                title = "retrait " + e["name"]
            self.hist.append((title, tfx.normalize(self.fx_)))
            self.apply(tfx.normalize(self.fx_))

    def ShowModal(self):
        self.play(self.ops)
        return self.result

    def history(self):
        return list(self.hist)

    def Destroy(self):
        self.destroyed = True


def _run_add(win, ops, result=wx.ID_OK, during=None):
    class D(FakeAddDialog):
        pass
    D.ops, D.result = ops, result
    if during is not None:
        def show(self, _orig=D.ShowModal):
            r = _orig(self)
            during(self)
            return r
        D.ShowModal = show
    win._add_effect_dialog_class = D
    win._add_effect_dialog()
    return FakeAddDialog.last


def _names(win, t=0):
    return [e["name"] for e in win._router._track_effects[t]["effects"]]


@pytest.fixture
def undo_win(win):
    """Chaîne de la piste 0 relevée à chaque point d'Undo."""
    win.undo_chains = []

    def add_undo(title):
        win.undos.append(title)
        win.undo_chains.append(_names(win))
    win._add_undo = add_undo
    return win


def test_dialog_opened_on_the_current_track(undo_win):
    undo_win._router._track_effects[0] = _fx("chorus")
    d = _run_add(undo_win, [], wx.ID_CANCEL)
    assert d.track == 0 and [e["name"] for e in d.start["effects"]] == ["chorus"]
    assert d.destroyed


def test_each_change_heard_at_once(undo_win):
    _on(undo_win)
    heard = []
    _run_add(undo_win, ["+delay", "+chorus"],
             during=lambda d: heard.append(undo_win._fx_chain.names()))
    assert heard == [["delay", "chorus"]]
    assert undo_win._audio_driver.bus_chain(0) is undo_win._fx_chain


def test_ok_posts_one_undo_per_operation_with_the_chain_before_it(undo_win):
    undo_win._router._track_effects[0] = _fx("amplifier")
    _run_add(undo_win, ["+delay", "+chorus", "-0"])
    assert undo_win.undos == ["ajout delay", "ajout chorus", "retrait amplifier"]
    assert undo_win.undo_chains == [["amplifier"], ["amplifier", "delay"],
                                    ["amplifier", "delay", "chorus"]]
    assert _names(undo_win) == ["delay", "chorus"]
    assert undo_win.statuses[-1] == "Effets de la piste 1 : 3 changements"


def test_ok_one_change_singular(undo_win):
    _run_add(undo_win, ["+delay"])
    assert undo_win.statuses[-1] == "Effets de la piste 1 : 1 changement"


def test_ok_final_chain_heard(undo_win):
    _on(undo_win)
    _run_add(undo_win, ["+delay", "+chorus", "-1"])
    assert undo_win._fx_chain.names() == ["delay"]


def test_cancel_restores_the_chain_without_undo(undo_win):
    _on(undo_win)
    undo_win._router._track_effects[0] = _fx("amplifier")
    _run_add(undo_win, ["+delay", "-0"], wx.ID_CANCEL)
    assert _names(undo_win) == ["amplifier"] and undo_win.undos == []
    assert undo_win._fx_chain.names() == ["amplifier"]
    assert undo_win.statuses[-1] == "Effets de la piste 1 : rien de changé"


def test_ok_without_change_posts_nothing(undo_win):
    _run_add(undo_win, [])
    assert undo_win.undos == []
    assert undo_win.statuses[-1] == "Effets de la piste 1 : rien de changé"


def test_ok_on_a_midi_track(undo_win):
    undo_win._player._cur_track = 4
    _run_add(undo_win, ["+chorus"])
    assert undo_win.statuses[-1] == "Effets de la piste 5 : 1 changement"     # 12d1


def test_ok_on_a_midi_track_left_empty_says_nothing_more(undo_win):
    undo_win._player._cur_track = 4
    undo_win._router._track_effects[4] = _fx("chorus")
    _run_add(undo_win, ["-0"])
    assert undo_win.statuses[-1] == "Effets de la piste 5 : 1 changement"


def test_dialog_destroyed_even_on_error(undo_win):
    class Boom(FakeAddDialog):
        def ShowModal(self):
            raise RuntimeError("boum")
    undo_win._add_effect_dialog_class = Boom
    with pytest.raises(RuntimeError):
        undo_win._add_effect_dialog()
    assert FakeAddDialog.last.destroyed


def test_real_dialog_in_the_window(undo_win, frame):
    """Le vrai AddEffectDialog (parent : un vrai cadre), ShowModal remplacé
    par des gestes."""
    class Real(AddEffectDialog):
        def __init__(self, parent, *args, **kw):
            super().__init__(frame, *args, **kw)

        def ShowModal(self):
            self._avail.SetSelection(1)
            self.add_selected()                                 # Simple Delay
            self.add("chorus")
            self._used.SetSelection(0)
            self.remove_selected()
            return wx.ID_OK
    undo_win._add_effect_dialog_class = Real
    undo_win._add_effect_dialog()
    assert undo_win.undos == ["Effet ajouté : Simple Delay, piste 1",
                              "Effet ajouté : Chorus, piste 1",
                              "Effet supprimé : Simple Delay, piste 1"]
    assert undo_win.undo_chains == [[], ["delay"], ["delay", "chorus"]]
    assert _names(undo_win) == ["chorus"]


def test_ctrl_shift_f_help_describes_the_dialog():
    doc = open(os.path.join(os.path.dirname(__file__), "..", "docs", "shortcuts.md"),
               encoding="utf-8").read()
    assert "Ctrl+Shift+F     Ajouter un effet… : liste des effets disponibles" in doc
    assert "dialogue à venir)" not in doc.split("Ctrl+Shift+F     Ajouter un effet")[1][:80]


# ----------------------------------------------------------------------
# Dialogue « Paramètres des effets… » (Phase 9 étape 11i1, tests de 11h1
# et de l'avenant 11h2)
# ----------------------------------------------------------------------

from ui.dialogs_effects import (EffectParamsDialog, number_text, step_digits,   # noqa: E402
                                value_text)


def _pdlg(frame, fx, index=0, track=0, actions=None):
    seen = []
    d = EffectParamsDialog(frame, track, fx, index, apply=seen.append, actions=actions)
    return d, seen


def _lines(lb):
    return [lb.GetString(i) for i in range(lb.GetCount())]


def test_number_and_value_text():
    assert number_text(0.8) == "0,8" and number_text(-6.0) == "−6" and number_text(350.0) == "350"
    p = {d["name"]: d for d in effects.params_of("distortion")}
    assert value_text(p["level_db"], -6.0) == "−6 dB"
    assert value_text(p["shape"], "hard") == "Saturation dure (écrêtage)"
    assert value_text(p["shape"], "??") == "??"
    assert step_digits({"step": 0.05}) == 2 and step_digits({"step": 1.0}) == 0


def test_params_dialog_title_lists_and_start(frame):
    d, seen = _pdlg(frame, _fx("delay", "distortion"), index=1, track=2)
    try:
        assert d.GetTitle() == "Paramètres des effets — piste 3"
        assert _lines(d._effects) == ["Simple Delay", "Distortion"]
        assert d.effect_index() == 1 and d.param_index() == 0
        assert _lines(d._params) == ["Type : Saturation douce (tanh)", "Gain d'entrée : 12 dB",
                                     "Tonalité : 8000 Hz", "Niveau : −6 dB", "Mélange : 100 %"]
        assert d._choice.IsShown() and not d._spin.IsShown() and not d._text.IsEnabled()
        assert d._choice.GetStringSelection() == "Saturation douce (tanh)"
        assert seen == []
    finally:
        d.Destroy()


def test_params_dialog_index_bounded(frame):
    d, _seen = _pdlg(frame, _fx("delay", "chorus"), index=9)
    try:
        assert d.effect_index() == 1
    finally:
        d.Destroy()


def test_params_dialog_labels_before_fields(frame):
    d, _seen = _pdlg(frame, _fx("delay"))
    try:
        kids = list(d.GetChildren())
        for ctrl, text in ((d._effects, "&Effets de la piste 1 :"), (d._params, "&Paramètres :"),
                           (d._spin, "&Valeur :"), (d._text, "Valeur en &texte :"),
                           (d._state, "État :")):
            assert kids[kids.index(ctrl) - 1].GetLabel() == text
        assert kids.index(d._choice) == kids.index(d._spin) + 1        # à la place de Valeur
        labels = [w.GetLabel() for w in kids if isinstance(w, (wx.CheckBox, wx.Button))]
        for text in ("&Bypass de l'effet (Ctrl+B)", "Bypass de la &chaîne (F9)",
                     "B&oucle du pattern (Ctrl+L)", "&Lecture / Arrêt (Ctrl+P ou F2)"):
            assert text in labels
        assert isinstance(d._loop, wx.CheckBox)
        assert d.GetDefaultItem() is d.FindWindow(wx.ID_OK)
    finally:
        d.Destroy()


def test_value_field_follows_each_param(frame):
    d, _seen = _pdlg(frame, _fx("delay", "chorus"))
    try:
        assert d._spin.IsShown() and not d._choice.IsShown()
        assert (d._spin.GetMin(), d._spin.GetMax(), d._spin.GetIncrement(), d._spin.GetValue()) \
            == (1.0, 2000.0, 1.0, 350.0)
        assert d._spin.GetName() == "Temps, en ms (1 à 2000)" and d._text.GetValue() == "350"
        d.select_param(1)
        assert d._spin.GetName() == "Réinjection, en % (0 à 95)" and d._spin.GetValue() == 35.0
        d.select_effect(1)
        assert d.param_index() == 0
        assert (d._spin.GetMin(), d._spin.GetMax(), d._spin.GetDigits()) == (0.05, 5.0, 2)
        assert d._spin.GetName() == "Vitesse, en Hz (0,05 à 5)" and d._text.GetValue() == "0,8"
    finally:
        d.Destroy()


def test_list_selection_events_change_effect_and_param(frame):
    d, _seen = _pdlg(frame, _fx("delay", "chorus"))
    try:
        d._effects.SetSelection(1)
        d._effects.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.wxEVT_LISTBOX, d._effects.GetId()))
        assert _lines(d._params)[0].startswith("Vitesse")
        d._params.SetSelection(2)
        d._params.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.wxEVT_LISTBOX, d._params.GetId()))
        assert d._spin.GetName().startswith("Retard de base")
    finally:
        d.Destroy()


def test_set_value_updates_list_fields_and_sound(frame):
    d, seen = _pdlg(frame, _fx("delay"))
    try:
        assert d.set_value(120.0) == 120.0
        assert _lines(d._params)[0] == "Temps : 120 ms" and d._spin.GetValue() == 120.0
        assert d._text.GetValue() == "120" and d.state() == "Temps : 120 ms"
        assert seen[-1]["effects"][0]["params"]["time_ms"] == 120.0
        assert d.fx()["effects"][0]["params"]["time_ms"] == 120.0
    finally:
        d.Destroy()


def test_spin_change_sends_the_value(frame):
    d, seen = _pdlg(frame, _fx("chorus"))
    try:
        d._spin.SetValue(1.25)
        d._on_spin()
        assert seen[-1]["effects"][0]["params"]["rate_hz"] == 1.25
    finally:
        d.Destroy()


def test_choice_param(frame):
    d, seen = _pdlg(frame, _fx("distortion"))
    try:
        d._choice.SetSelection(1)
        d._on_choice()
        assert seen[-1]["effects"][0]["params"]["shape"] == "hard"
        assert _lines(d._params)[0] == "Type : Saturation dure (écrêtage)"
        assert d.set_value("soft") == "soft" and d._choice.GetSelection() == 0
    finally:
        d.Destroy()


@pytest.mark.parametrize("typed, kept", [("120", 120.0), ("120,7", 121.0), ("1.4", 1.0),
                                          (" 2000 ", 2000.0)])
def test_text_value_rounded_to_the_step(frame, typed, kept):
    d, seen = _pdlg(frame, _fx("delay"))
    try:
        d._text.SetValue(typed)
        assert d.apply_text() == kept and d._spin.GetValue() == kept
        assert seen[-1]["effects"][0]["params"]["time_ms"] == kept
    finally:
        d.Destroy()


def test_text_value_with_decimals_and_minus(frame):
    d, seen = _pdlg(frame, _fx("distortion"))
    try:
        d.select_param(3)                                     # Niveau, pas 0,5
        d._text.SetValue("−12,5")
        assert d.apply_text() == -12.5 and _lines(d._params)[3] == "Niveau : −12,5 dB"
    finally:
        d.Destroy()


@pytest.mark.parametrize("typed", ["5000", "0", "vite", ""])
def test_text_value_refused(frame, monkeypatch, typed):
    bells = []
    monkeypatch.setattr(wx, "Bell", lambda: bells.append(1))
    d, seen = _pdlg(frame, _fx("delay"))
    try:
        d._text.SetValue(typed)
        assert d.apply_text() is None and bells == [1] and seen == []
        assert d.state() == "Valeur refusée : de 1 à 2000"
        assert d.fx()["effects"][0]["params"]["time_ms"] == 350.0
    finally:
        d.Destroy()


def test_text_enter_event_applies(frame):
    d, seen = _pdlg(frame, _fx("delay"))
    try:
        d._text.SetValue("200")
        d._text.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.wxEVT_TEXT_ENTER, d._text.GetId()))
        assert seen[-1]["effects"][0]["params"]["time_ms"] == 200.0
    finally:
        d.Destroy()


def test_effect_bypass_ctrl_b(frame):
    d, seen = _pdlg(frame, _fx("delay", "chorus"))
    try:
        assert not _char_hook(d, ord("B"), ctrl=True).GetSkipped()
        assert _lines(d._effects) == ["Simple Delay (bypass)", "Chorus"]
        assert d._bypass.GetValue() and d.state() == "Simple Delay : bypass"
        assert seen[-1]["effects"][0]["bypass"] and not seen[-1]["bypass"]
        d.select_effect(1)
        assert not d._bypass.GetValue()
        d.select_effect(0)
        assert d._bypass.GetValue()
        d.toggle_effect_bypass()
        assert _lines(d._effects)[0] == "Simple Delay" and d.state() == "Simple Delay : actif"
    finally:
        d.Destroy()


def test_chain_bypass_f9(frame):
    d, seen = _pdlg(frame, _fx("delay"), track=1)
    try:
        assert not d._chain_bypass.GetValue()
        assert not _char_hook(d, wx.WXK_F9).GetSkipped()
        assert d._chain_bypass.GetValue() and seen[-1]["bypass"] is True
        assert d.state() == "Effets de la piste 2 : bypass"
        d.toggle_chain_bypass()
        assert d.state() == "Effets de la piste 2 : actifs"
    finally:
        d.Destroy()


def test_bypass_boxes_by_click(frame):
    d, seen = _pdlg(frame, _fx("delay", bypass=True))
    try:
        assert d._chain_bypass.GetValue()
        d._bypass.SetValue(True)
        d._bypass.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.wxEVT_CHECKBOX, d._bypass.GetId()))
        d._chain_bypass.SetValue(False)
        d._chain_bypass.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.wxEVT_CHECKBOX, d._chain_bypass.GetId()))
        assert seen[-1]["effects"][0]["bypass"] is True and seen[-1]["bypass"] is False
    finally:
        d.Destroy()


def _actions(log, looping=None):
    acts = {n: (lambda n=n: log.append(n) or f"fait : {n}")
            for n in ("play", "loop", "mute", "solo", "reset")}
    if looping is not None:
        acts["looping"] = looping
    return acts


@pytest.mark.parametrize("key, ctrl, name", [
    (ord("P"), True, "play"), (wx.WXK_F2, False, "play"), (ord("L"), True, "loop"),
    (wx.WXK_F3, False, "mute"), (wx.WXK_F4, False, "solo"), (wx.WXK_F5, False, "reset")])
def test_action_keys(frame, key, ctrl, name):
    log = []
    d, seen = _pdlg(frame, _fx("delay"), actions=_actions(log))
    try:
        assert not _char_hook(d, key, ctrl=ctrl).GetSkipped()
        assert log == [name] and d.state() == f"fait : {name}" and seen == []
    finally:
        d.Destroy()


@pytest.mark.parametrize("key, mods", [
    (ord("B"), {}), (ord("P"), {"ctrl": True, "shift": True}), (wx.WXK_F9, {"alt": True}),
    (wx.WXK_F3, {"shift": True}), (ord("L"), {}), (wx.WXK_RETURN, {}), (wx.WXK_TAB, {})])
def test_other_keys_follow_their_way(frame, key, mods):
    log = []
    d, seen = _pdlg(frame, _fx("delay"), actions=_actions(log))
    try:
        assert _char_hook(d, key, **mods).GetSkipped()
        assert log == [] and seen == []
    finally:
        d.Destroy()


def test_play_button_and_loop_box(frame):
    log, state = [], {"on": True}

    def loop():
        state["on"] = not state["on"]
        log.append("loop")
        return f"Boucle : {'On' if state['on'] else 'Off'}"
    acts = _actions(log, looping=lambda: state["on"])
    acts["loop"] = loop
    d, _seen = _pdlg(frame, _fx("delay"), actions=acts)
    try:
        assert d._loop.IsEnabled() and d._loop.GetValue()           # état de la boucle
        _click(d._play)
        d._loop.SetValue(False)
        d._loop.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.wxEVT_CHECKBOX, d._loop.GetId()))
        assert log == ["play", "loop"] and not d._loop.GetValue()
        _char_hook(d, ord("L"), ctrl=True)
        assert d._loop.GetValue() and d.state() == "Boucle : On"
    finally:
        d.Destroy()


def test_without_actions(frame):
    d, seen = _pdlg(frame, _fx("delay"))
    try:
        assert not d._loop.IsEnabled() and not d._loop.GetValue()
        _char_hook(d, ord("P"), ctrl=True)
        d.action("inconnue")
        assert d.state() == "" and seen == []
    finally:
        d.Destroy()


def test_unknown_effect_frozen(frame):
    fx = _fx("delay")
    fx["effects"].append({"name": "reverb", "params": {"size": 2}, "bypass": False})
    d, seen = _pdlg(frame, fx, index=1)
    try:
        assert _lines(d._effects)[1] == "reverb (inconnu)"
        assert _lines(d._params) == [] and d.param_index() is None
        assert d.state() == "reverb (inconnu) : paramètres figés"
        assert not d._spin.IsEnabled() and not d._text.IsEnabled()
        with pytest.raises(ValueError):
            d.set_value(3)
        d.toggle_effect_bypass()                               # permis
        assert seen[-1]["effects"][1]["bypass"] is True
    finally:
        d.Destroy()


def test_no_effect_on_the_track(frame):
    d, _seen = _pdlg(frame, tfx.default())
    try:
        assert d.effect_index() is None and d.state() == "Aucun effet sur la piste"
        assert not d._bypass.IsEnabled()
        d.toggle_effect_bypass()
        d._text.SetValue("3")
        assert d.apply_text() is None
    finally:
        d.Destroy()


def test_params_dialog_never_touches_the_given_description(frame):
    fx = _fx("delay")
    d, _seen = _pdlg(frame, fx)
    try:
        d.set_value(100.0)
        d.toggle_chain_bypass()
        assert fx == _fx("delay")
    finally:
        d.Destroy()


# -- Fenêtre : Ctrl+F, actions, Annuler -------------------------------------------

class _Undoable(FxWin):
    """Fenêtre factice avec un vrai UndoManager : état = boucle, mode exclusif
    et chaîne de la piste 0 ; actions de la fenêtre comme dans la vraie."""

    def __init__(self):
        super().__init__()
        self._player._pattern = SimpleNamespace(_looping=False)
        self._exclusive = None
        self.restored = 0
        self._key_manager = SimpleNamespace(toggle_loop=self._toggle_loop)

    def _state(self):
        return {"looping": self._player._pattern._looping, "exclusive": self._exclusive,
                "fx": tfx.copy_list(self._router._track_effects[:1])}

    def _add_undo(self, title):
        self.undos.append(title)
        self._undo.add(title, self._state())

    def _restore_state(self, state):
        self.restored += 1
        self._player._pattern._looping = state["looping"]
        self._exclusive = state["exclusive"]
        self._router._track_effects[0] = state["fx"][0]

    def _update_title(self):
        pass

    def _toggle_loop(self):
        self._add_undo("Boucle")
        self._player._pattern._looping = not self._player._pattern._looping

    def _toggle_exclusive(self, mode):
        self._add_undo(f"exclusif {mode}")
        self._exclusive = None if self._exclusive == mode else mode

    def _reset_mute_solo(self):
        self._add_undo("Réinitialiser Mute / Solo")
        self._exclusive = None


@pytest.fixture
def uwin(monkeypatch):
    monkeypatch.setattr(mar.audio_devices, "find_device",
                        lambda name, api, kind: DEVICES.get(name))
    monkeypatch.setattr(mar.audio_devices, "default_device", lambda api, kind: "Défaut")
    monkeypatch.setattr(mar.audio_devices, "default_hostapi", lambda: "ALSA")
    monkeypatch.setattr(mam.audio_devices, "input_channels", lambda idx: 1)
    w = _Undoable()
    w._router._track_kinds[0] = TRACK_AUDIO
    w._router._track_effects[0] = _fx("delay")
    return w


def _params_class(script, result=wx.ID_OK):
    """Faux dialogue des paramètres : script(dlg) pendant ShowModal."""
    class P:
        last = None

        def __init__(self, parent, track, fx, index, apply=None, actions=None, note=""):
            P.last = self
            self.parent, self.track, self.index = parent, track, index
            self.start, self.f = fx, tfx.normalize(fx)
            self.apply, self.actions = apply, actions
            self.destroyed = False

        def set(self, k, v):
            self.f["effects"][self.index]["params"][k] = v
            self.apply(tfx.normalize(self.f))

        def ShowModal(self):
            script(self)
            return result

        def fx(self):
            return tfx.normalize(self.f)

        def Destroy(self):
            self.destroyed = True
    return P


def _mix(w):
    return w._router._track_effects[0]["effects"][0]["params"]["mix"]


def test_ctrl_f_opens_on_the_first_effect_of_the_current_track(uwin):
    uwin._router._track_effects[0] = _fx("delay", "chorus")
    P = _params_class(lambda d: None, wx.ID_CANCEL)
    uwin._params_dialog_class = P
    uwin._effect_params_dialog()
    assert P.last.parent is uwin and P.last.track == 0 and P.last.index == 0
    assert [e["name"] for e in P.last.start["effects"]] == ["delay", "chorus"]
    assert P.last.destroyed


def test_ctrl_f_ok_one_undo_point(uwin):
    _on(uwin)
    heard = []
    uwin._params_dialog_class = _params_class(
        lambda d: (d.set("mix", 80.0), d.set("feedback", 10.0),
                   heard.append(uwin._fx_chain.params(0)["mix"])))
    uwin._effect_params_dialog()
    assert heard == [80.0]                                    # entendu tout de suite
    assert uwin.undos == ["Paramètres des effets, piste 1"]
    assert uwin._undo.last_entry().state["fx"][0]["effects"][0]["params"]["mix"] == 30.0
    assert _mix(uwin) == 80.0 and uwin._fx_chain.params(0)["feedback"] == 10.0
    assert uwin.statuses[-1] == "Paramètres des effets de la piste 1 : gardés"


def test_ctrl_f_cancel_restores_params_and_bypass(uwin):
    _on(uwin)

    def script(d):
        d.set("mix", 80.0)
        d.f["bypass"] = True
        d.f["effects"][0]["bypass"] = True
        d.apply(tfx.normalize(d.f))
    uwin._params_dialog_class = _params_class(script, wx.ID_CANCEL)
    uwin._effect_params_dialog()
    fx = uwin._router._track_effects[0]
    assert _mix(uwin) == 30.0 and not fx["bypass"] and not fx["effects"][0]["bypass"]
    assert not uwin._fx_chain.bypass and not uwin._fx_chain.effect_bypass(0)
    assert uwin.undos == []
    assert uwin.statuses[-1] == "Paramètres des effets de la piste 1 : rien de changé"


def test_ctrl_f_ok_without_change_posts_nothing(uwin):
    uwin._params_dialog_class = _params_class(lambda d: None)
    uwin._effect_params_dialog()
    assert uwin.undos == []
    assert uwin.statuses[-1] == "Paramètres des effets de la piste 1 : rien de changé"


def test_actions_undo_points_keep_the_chain_of_before(uwin):
    def script(d):
        d.set("mix", 80.0)
        assert d.actions["loop"]() == "Boucle : On"
        assert d.actions["mute"]() == "Mute exclusif activé"
        assert d.actions["solo"]() == "Solo exclusif activé"
        assert d.actions["reset"]() == "Mute et Solo des pistes réinitialisés"
        assert _mix(uwin) == 80.0                             # réglage en cours rendu
    uwin._params_dialog_class = _params_class(script)
    uwin._effect_params_dialog()
    entries = uwin._undo.history_list()
    assert [e.title for e in reversed(entries)] == [
        "Boucle", "exclusif mute", "exclusif solo", "Réinitialiser Mute / Solo",
        "Paramètres des effets, piste 1"]
    assert all(e.state["fx"][0]["effects"][0]["params"]["mix"] == 30.0 for e in entries)
    assert uwin._player._pattern._looping is True and _mix(uwin) == 80.0       # Ok : gardés


def test_play_action_and_looping(uwin):
    msgs = []

    def script(d):
        assert d.actions["looping"]() is False
        msgs.append(d.actions["play"]())
        msgs.append(d.actions["play"]())
    uwin._params_dialog_class = _params_class(script, wx.ID_OK)
    uwin._effect_params_dialog()
    assert msgs == ["Lecture", "Arrêt"] and uwin.toggled == 2


def test_cancel_undoes_the_actions_and_their_undo_points(uwin):
    uwin._add_undo("avant")
    before = uwin._undo.last_entry()

    def script(d):
        d.set("mix", 80.0)
        d.actions["loop"]()
        d.actions["mute"]()
    uwin._params_dialog_class = _params_class(script, wx.ID_CANCEL)
    uwin._effect_params_dialog()
    assert uwin._undo.last_entry() is before and uwin.restored == 1
    assert uwin._player._pattern._looping is False and uwin._exclusive is None
    assert _mix(uwin) == 30.0


def test_cancel_stops_the_playback_even_started_before(uwin):
    uwin._play_toggle()                                        # lecture avant le dialogue
    uwin._params_dialog_class = _params_class(lambda d: None, wx.ID_CANCEL)
    uwin._effect_params_dialog()
    assert uwin._player.playing is False and uwin.toggled == 2
    uwin._params_dialog_class = _params_class(lambda d: None, wx.ID_CANCEL)
    uwin._effect_params_dialog()
    assert uwin.toggled == 2                                   # arrêtée : rien à faire


def test_ok_keeps_the_playback(uwin):
    uwin._params_dialog_class = _params_class(lambda d: d.actions["play"]())
    uwin._effect_params_dialog()
    assert uwin._player.playing is True


def test_cancel_without_actions_restores_nothing(uwin):
    uwin._params_dialog_class = _params_class(lambda d: d.set("mix", 70.0), wx.ID_CANCEL)
    uwin._effect_params_dialog()
    assert uwin.restored == 0


def test_mark_cuts_the_mix_undo_grouping(uwin):
    uwin._mix_undo_last = ("vol", None, 0.0)
    uwin._fx_actions_mark()
    assert uwin._mix_undo_last is None


def test_mark_and_revert_without_undo_history(win):
    del win._undo
    assert win._fx_actions_mark() is None
    win._play_toggle()
    win._fx_actions_revert(None)
    assert win._player.playing is False


def test_params_from_the_add_dialog_count_as_one_operation(uwin):
    """Paramètres… du dialogue d'ajout : le vrai on_params de la fenêtre."""
    P = _params_class(lambda d: d.set("mix", 60.0))
    uwin._params_dialog_class = P

    class A(FakeAddDialog):
        def ShowModal(self):
            new = self.on_params(0, tfx.normalize(self.fx_))
            self.fx_ = tfx.normalize(new)
            self.hist.append(("Paramètres des effets, piste 1", tfx.normalize(new)))
            self.apply(tfx.normalize(new))
            return wx.ID_OK
    uwin._add_effect_dialog_class = A
    uwin._add_effect_dialog()
    assert P.last.parent is FakeAddDialog.last and P.last.index == 0
    assert uwin.undos == ["Paramètres des effets, piste 1"] and _mix(uwin) == 60.0


def test_params_cancelled_from_the_add_dialog_returns_none(uwin):
    got = []
    uwin._params_dialog_class = _params_class(lambda d: d.set("mix", 60.0), wx.ID_CANCEL)

    class A(FakeAddDialog):
        def ShowModal(self):
            got.append(self.on_params(0, tfx.normalize(self.fx_)))
            return wx.ID_CANCEL
    uwin._add_effect_dialog_class = A
    uwin._add_effect_dialog()
    assert got == [None] and _mix(uwin) == 30.0 and uwin.undos == []


def test_add_dialog_cancel_undoes_actions_of_a_validated_params_dialog(uwin):
    def script(d):
        d.actions["loop"]()
        d.set("mix", 60.0)
    uwin._params_dialog_class = _params_class(script)

    class A(FakeAddDialog):
        def ShowModal(self):
            self.on_params(0, tfx.normalize(self.fx_))
            return wx.ID_CANCEL
    uwin._add_effect_dialog_class = A
    uwin._play_toggle()
    uwin._add_effect_dialog()
    assert uwin._player._pattern._looping is False and uwin._undo.last_entry() is None
    assert _mix(uwin) == 30.0 and uwin._player.playing is False


def test_add_dialog_ok_keeps_actions_of_the_params_dialog(uwin):
    uwin._params_dialog_class = _params_class(lambda d: d.actions["loop"]())

    class A(FakeAddDialog):
        def ShowModal(self):
            self.on_params(0, tfx.normalize(self.fx_))
            return wx.ID_OK
    uwin._add_effect_dialog_class = A
    uwin._add_effect_dialog()
    assert uwin._player._pattern._looping is True and uwin.undos == ["Boucle"]


def test_add_dialog_on_params_with_the_real_dialog(frame):
    """AddEffectDialog.open_params : description gardée par le dialogue des
    paramètres → une opération ; None → « Paramètres inchangés »."""
    got = []
    d, seen = _dlg(frame, _fx("delay"), track=0,
                   on_params=lambda i, fx: got.append(i) or _fx("delay", bypass=True))
    try:
        d.open_params()
        assert got == [0] and d.note() == "Paramètres changés : Simple Delay"
        assert d.history()[-1][0] == "Paramètres des effets, piste 1"
        assert seen[-1]["bypass"] is True
    finally:
        d.Destroy()


def test_add_dialog_params_cancelled_applies_its_own_chain(frame):
    d, seen = _dlg(frame, _fx("delay"), on_params=lambda i, fx: None)
    try:
        d.open_params()
        assert d.note() == "Paramètres inchangés" and d.history() == []
        assert seen == [d.fx()]                               # sa chaîne refait entendre
    finally:
        d.Destroy()


def test_ctrl_f_help_describes_the_dialog():
    doc = open(os.path.join(os.path.dirname(__file__), "..", "docs", "shortcuts.md"),
               encoding="utf-8").read()
    assert "Ctrl+F           Paramètres des effets… : liste des effets de la piste" in doc
    assert "Ctrl+L case Boucle du pattern" in doc
    assert "joue (aussi à l'Annuler d'Ajouter un effet…)" in doc


# ----------------------------------------------------------------------
# Avenant du menu Effets (Phase 9 étape 12j1, tests de 12i3 et 12i4) :
# Ctrl+F9, cases à cocher, Activer / retirer sans effet
# ----------------------------------------------------------------------

def _bypasses(win, t):
    return [e["bypass"] for e in win._router._track_effects[t]["effects"]]


def test_ctrl_f9_bypasses_every_effect_then_restores(win):
    win._router._track_effects[0] = _fx("delay", "chorus")
    before = win._router._track_effects[0]
    win._toggle_all_effects_bypass()
    assert _bypasses(win, 0) == [True, True]
    assert win._router._track_effects[0]["bypass"] is False        # chaîne inchangée
    assert win.statuses[-1] == "Effets piste 1 : tous en bypass"
    assert win.undos == [] and win.modified == 1
    assert _bypasses(win, 0) and before["effects"][0]["bypass"] is False   # nouvelle description
    win._toggle_all_effects_bypass()
    assert _bypasses(win, 0) == [False, False]
    assert win.statuses[-1] == "Effets piste 1 : tous actifs" and win.modified == 2


def test_ctrl_f9_with_some_effects_bypassed_bypasses_all(win):
    win._router._track_effects[0] = _fx("delay", ("chorus"))
    win._router._track_effects[0]["effects"][1]["bypass"] = True
    win._toggle_all_effects_bypass()
    assert _bypasses(win, 0) == [True, True]


def test_ctrl_f9_on_selected_tracks_skips_empty_chains(win):
    win._router._track_effects[1] = _fx("delay")
    win._router._track_effects[3] = _fx("chorus")
    win._track_editor.sel = [1, 2, 3]
    win._toggle_all_effects_bypass()                   # courante (1) sans effet : bypass
    assert _bypasses(win, 1) == [True] and _bypasses(win, 3) == [True]
    assert win._router._track_effects[2] == tfx.default()
    assert win.statuses[-1] == "Effets pistes 2, 4 : tous en bypass"


def test_ctrl_f9_without_effects_beeps(win):
    win._toggle_all_effects_bypass()
    assert win.beeps == 1 and win.modified == 0
    assert win.statuses[-1] == "Bypass des effets : aucun effet, piste 1"
    assert win._router._track_effects[0] == tfx.default()


def test_ctrl_f9_reaches_the_heard_chain(win):
    win._menu_add_effect("delay")
    chain = win._audio_driver.bus_chain(0)
    win._toggle_all_effects_bypass()
    assert win._audio_driver.bus_chain(0) is chain
    assert chain.names() == ["delay"] and chain.effect_bypass(0)
    win._toggle_all_effects_bypass()
    assert not chain.effect_bypass(0)


@pytest.mark.parametrize("fx, active, chain, every", [
    (tfx.default(), False, False, False),                     # sans effet : rien coché (12i4)
    (_fx(active=False, bypass=True), False, True, False),
    (_fx("delay"), True, False, False),
    (_fx("delay", active=False), False, False, False),
    (_fx("delay", bypass=True), True, True, False),
    (_fx(("delay"), "chorus"), True, False, False),
])
def test_menu_check_states(win, fx, active, chain, every):
    win._router._track_effects[0] = fx
    assert (win._fx_menu_active(), win._fx_menu_chain_bypass(),
            win._fx_menu_all_bypass()) == (active, chain, every)


def test_menu_check_all_bypass_needs_every_effect(win):
    win._router._track_effects[0] = _fx("delay", "chorus")
    win._router._track_effects[0]["effects"][0]["bypass"] = True
    assert not win._fx_menu_all_bypass()
    win._router._track_effects[0]["effects"][1]["bypass"] = True
    assert win._fx_menu_all_bypass()


def test_menu_checks_follow_the_current_track(win):
    win._router._track_effects[2] = _fx("delay", bypass=True)
    assert not win._fx_menu_active()
    win._player._cur_track = 2
    assert win._fx_menu_active() and win._fx_menu_chain_bypass()


def test_toggle_without_effects_beeps_and_changes_nothing(win):
    """12i4 : piste sans effet, rien à activer ni retirer."""
    win._menu_toggle_effects()
    assert win.beeps == 1 and win.undos == []
    assert win.statuses[-1] == "Activer / retirer les effets : aucun effet, piste 1"
    assert win._router._track_effects[0] == tfx.default()


def test_toggle_skips_empty_chains_and_follows_the_current_one(win):
    win._router._track_effects[0] = _fx("delay", active=False)
    win._router._track_effects[1] = _fx("chorus")
    win._track_editor.sel = [0, 1, 2]
    win._menu_toggle_effects()                         # courante retirée → activées
    assert [win._router._track_effects[t]["active"] for t in (0, 1)] == [True, True]
    assert win._router._track_effects[2] == tfx.default()
    assert win.undos == ["Effets activés : pistes 1, 2"]


def test_sync_refreshes_the_menu_checks(win, monkeypatch):
    seen = []
    monkeypatch.setattr(menu_bar, "refresh_checks", lambda w: seen.append(w))
    win._sync_effects_chain()
    assert seen == []                                  # pas de barre : rien
    win._menu_items = {1: menu_bar.Item("x")}
    win._menu_add_effect("delay")
    win._toggle_effects_bypass()
    win._toggle_all_effects_bypass()
    assert seen == [win, win, win]


def test_toggle_current_without_effects_follows_the_first_with_some(win):
    """Courante (piste 1) sans effet, piste 2 retirée : activée (12i4)."""
    win._router._track_effects[1] = _fx("delay", active=False)
    win._track_editor.sel = [1]
    win._menu_toggle_effects()
    assert win._router._track_effects[1]["active"] is True
    assert win.statuses[-1] == "Effets activés : piste 2"


class _CheckFrame(wx.Frame):
    """Petite fenêtre avec la vraie barre (menu_bar.install) et l'état des
    cases donné par le test."""
    def __init__(self, kind=menu_bar.MAIN, on=False):
        super().__init__(None)
        self.state = {"_fx_menu_active": on, "_fx_menu_chain_bypass": False,
                      "_fx_menu_all_bypass": on,
                      "_fx_menu_post_fader": False,                  # menu Mixer (13d1)
                      "_master_menu_shown": False,                   # Affichage (Phase 9 étape 14f1)
                      "_range_only_shown": False}                    # éditeur MIDI (29e1)
        for name in self.state:
            setattr(self, name, lambda n=name: self.state[n])
        menu_bar.install(self, kind)

    def checks(self):
        bar = self.GetMenuBar()
        return {it.text(): bar.FindItemById(mid).IsChecked()
                for mid, it in self._menu_items.items() if it.check}

    def kinds(self):
        bar = self.GetMenuBar()
        return {it.text(): bar.FindItemById(mid).GetKind()
                for mid, it in self._menu_items.items() if it.text().startswith(("Bypass", "Acti"))}


def test_check_items_are_check_menu_items():
    frame = _CheckFrame()
    try:
        assert frame.kinds() == {"Activer / retirer les effets": wx.ITEM_CHECK,
                                 "Bypass de la chaîne": wx.ITEM_CHECK,
                                 "Bypass des effets": wx.ITEM_CHECK}
        normal = [mid for mid, it in frame._menu_items.items() if not it.check]
        assert all(frame.GetMenuBar().FindItemById(m).GetKind() == wx.ITEM_NORMAL for m in normal)
    finally:
        frame.Destroy()


def test_checks_set_when_the_bar_is_built():
    frame = _CheckFrame(on=True)
    try:
        assert frame.checks() == {"Activer / retirer les effets": True,
                                  "Bypass de la chaîne": False, "Bypass des effets": True,
                                  "Effets Pré-Fader": False,
                                  "Afficher la piste Master": False,
                                  "Afficher seulement la plage des limiteurs": False}
    finally:
        frame.Destroy()


def test_refresh_checks_follows_the_window_state():
    frame = _CheckFrame()
    try:
        assert set(frame.checks().values()) == {False}
        frame.state.update(_fx_menu_active=True, _fx_menu_all_bypass=True)
        menu_bar.refresh_checks(frame)
        assert frame.checks() == {"Activer / retirer les effets": True,
                                  "Bypass de la chaîne": False, "Bypass des effets": True,
                                  "Effets Pré-Fader": False,
                                  "Afficher la piste Master": False,
                                  "Afficher seulement la plage des limiteurs": False}
        frame.state["_fx_menu_active"] = False
        frame.ProcessEvent(wx.MenuEvent(wx.wxEVT_MENU_OPEN, 0, None))      # ouverture d'un menu
        assert frame.checks()["Activer / retirer les effets"] is False
    finally:
        frame.Destroy()


def test_refresh_checks_unavailable_window_and_no_bar():
    frame = _CheckFrame(menu_bar.SONGS)                 # éléments indisponibles : non cochés
    try:
        frame.state = {n: True for n in frame.state}
        menu_bar.refresh_checks(frame)
        assert set(frame.checks().values()) == {False}
    finally:
        frame.Destroy()
    menu_bar.refresh_checks(SimpleNamespace())          # sans barre : rien
    menu_bar.refresh_checks(SimpleNamespace(_menu_items={}, GetMenuBar=lambda: None))
