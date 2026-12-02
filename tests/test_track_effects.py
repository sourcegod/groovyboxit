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
from ui.mw_effects import EffectsMixin, ONLY_MONITOR, tracks_text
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
                             _track_effects=router_fx)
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
        self._router._track_effects = tfx.normalize_list(None, 16)
        self._track_editor = SimpleNamespace(sel=[])
        self._track_editor.get_effective_tracks = \
            lambda cur: sorted(self._track_editor.sel) or [cur]
        self.modified = 0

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


def test_add_effect_on_a_midi_track_says_only_the_monitor(win):
    win._player._cur_track = 3
    win._menu_add_effect("chorus")
    assert win.statuses[-1] == f"Effet ajouté : Chorus, piste 4 — {ONLY_MONITOR}"
    assert win._router._track_effects[3]["effects"][0]["name"] == "chorus"


def test_effect_heard_by_the_monitor_at_once(win):
    _on(win)
    win._menu_add_effect("amplifier")
    assert win._monitor.chain is win._fx_chain
    assert win._fx_chain.names() == ["amplifier"]


def test_apply_effects_toggles_with_undo(win):
    win._menu_apply_effects()
    assert win._router._track_effects[0]["active"] is False
    assert win.undos == ["Effets retirés : piste 1"]
    assert win.statuses[-1] == "Effets retirés : piste 1"
    win._menu_apply_effects()
    assert win._router._track_effects[0]["active"] is True
    assert win.undos[-1] == "Effets appliqués : piste 1"


def test_apply_effects_on_selected_tracks_follows_the_current_one(win):
    win._router._track_effects[2] = _fx(active=False)
    win._track_editor.sel = [1, 2]
    win._menu_apply_effects()                          # courante (1) appliquée → retirées
    assert [win._router._track_effects[t]["active"] for t in (0, 1, 2)] == [True, False, False]
    assert win.statuses[-1] == "Effets retirés : pistes 2, 3"


def test_f9_bypass_without_undo_marks_modified(win):
    win._toggle_effects_bypass()
    assert win._router._track_effects[0]["bypass"] is True
    assert win.undos == [] and win.modified == 1
    assert win.statuses[-1] == "Effets piste 1 : bypass"
    win._toggle_effects_bypass()
    assert win._router._track_effects[0]["bypass"] is False
    assert win.statuses[-1] == "Effets piste 1 : actifs"


def test_f9_on_selected_tracks(win):
    win._track_editor.sel = [1, 2]
    win._toggle_effects_bypass()
    assert [win._router._track_effects[t]["bypass"] for t in (0, 1, 2)] == [False, True, True]
    assert win.statuses[-1] == "Effets pistes 2, 3 : bypass"


def test_f9_and_apply_reach_the_heard_chain(win):
    _on(win)
    win._menu_add_effect("delay")
    win._toggle_effects_bypass()
    assert win._fx_chain.bypass
    win._toggle_effects_bypass()
    win._menu_apply_effects()
    assert win._fx_chain.bypass


def test_monitor_refresh_follows_an_undo(win):
    _on(win)
    win._menu_add_effect("delay")
    chain = win._fx_chain
    win._router._track_effects[0] = tfx.default()     # Ctrl+Z : routeur rétabli
    win._update_monitor()
    assert win._fx_chain is chain and chain.names() == []


def test_other_track_gets_a_new_chain(win):
    win._router._track_kinds[1] = TRACK_AUDIO
    win._router._track_effects[1] = _fx("chorus")
    _on(win)
    win._menu_add_effect("delay")
    first = win._fx_chain
    win._player._cur_track = 1
    win._update_monitor()
    assert win._fx_chain is not first and win._fx_chain.names() == ["chorus"]
    assert win._monitor.chain is win._fx_chain
    win._player._cur_track = 0
    win._update_monitor()
    assert win._fx_chain.names() == ["delay"]
    assert not win._fx_chain._slots[0].state.buf.any()       # mémoires vides


def test_monitor_closed_drops_the_chain(win):
    _on(win)
    win._menu_add_effect("delay")
    win._apply_record_options(dict(win._record_options, monitor=False))
    assert win._monitor is None and win._fx_chain is None
    win._sync_effects_chain()                                # sans monitoring : rien
    assert win._fx_chain is None


def test_damaged_chain_announced_and_emptied(win):
    win._router._track_effects[0] = {"effects": [{"name": "delay", "params": {"mix": 500},
                                                  "bypass": False}],
                                     "active": True, "bypass": False}
    _on(win)
    assert win._fx_chain.names() == []
    assert any(s.startswith("Effets de la piste 1 : delay : mix hors de") for s in win.statuses)


def test_params_shortcut_announces_what_is_coming(win):
    """Ctrl+F : dialogue de la Phase 9 étape 11h1 ; Ctrl+Shift+F ouvre le
    dialogue « Ajouter un effet… » depuis 11f1 (tests de 11g1)."""
    win._router._track_effects[0] = _fx("delay", "chorus")
    win._router._track_effects[0]["effects"].append({"name": "reverb", "params": {},
                                                     "bypass": False})
    win._effect_params_dialog()
    assert win.statuses[-1] == ("Paramètres des Effets… : dialogue à venir ; effets de la "
                                "piste 1 : Simple Delay, Chorus, reverb")
    win._router._track_effects[0] = tfx.default()
    win._effect_params_dialog()
    assert win.statuses[-1].endswith("effets de la piste 1 : aucun")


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
    from test_key_manager import FakeEvent
    fake, km, seen = _km_calls("_toggle_effects_bypass")
    km.handle(FakeEvent(key=wx.WXK_F9))
    assert seen == ["_toggle_effects_bypass"]
    for mods in ({"ctrl": True}, {"shift": True}, {"alt": True}):
        km.handle(FakeEvent(key=wx.WXK_F9, **mods))
    assert seen == ["_toggle_effects_bypass"]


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
    assert texts == ["Audio", "Midi", None, "Ajouter un effet…", "Paramètres des effets…",
                     None, "Appliquer les effets", "Bypass des effets"]
    accels = {it.text(): getattr(it, "accel", None) for it in items if it is not menu_bar.SEP}
    assert accels["Ajouter un effet…"] == "Ctrl+Shift+F"
    assert accels["Paramètres des effets…"] == "Ctrl+F" and accels["Bypass des effets"] == "F9"
    assert all(it.windows == (menu_bar.MAIN,) for it in items
               if it is not menu_bar.SEP and it.text() != "Midi")


def test_audio_submenu_lists_the_registered_effects():
    audio = _effects_menu()[0]
    assert [it.text() for it in audio.items] == [effects.label_of(n) for n in effects.names("audio")]
    assert [it.args for it in audio.items] == [(n,) for n in effects.names("audio")]
    assert {it.call for it in audio.items} == {"_menu_add_effect"}


def test_midi_submenu_is_a_waiting_item():
    (only,) = _effects_menu()[1].items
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
                 "F9               Bypass des effets", "Ctrl+H           Doubler le pattern",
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
    asked = []
    d, _seen = _dlg(frame, _fx("delay", "chorus"),
                    on_params=lambda i: asked.append(i) or f"paramètres de {i}")
    try:
        d._used.SetSelection(1)
        _click(_button(d, "Pa&ramètres…"))
        d._used.SetSelection(0)
        _dclick(d._used)
        assert asked == [1, 0] and d.note() == "paramètres de 0"
        assert d.history() == []
    finally:
        d.Destroy()


def test_params_without_effect_or_message(frame):
    asked = []
    d, _seen = _dlg(frame, on_params=asked.append)
    try:
        d.open_params()
        assert asked == [] and d.note() == "Aucun effet choisi"
        d.add("delay")
        d.open_params()                                        # rien à écrire : note gardée
        assert asked == [0] and d.note() == "Ajouté : Simple Delay, position 1"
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
    assert undo_win._monitor.chain is undo_win._fx_chain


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


def test_ok_on_a_midi_track_says_only_the_monitor(undo_win):
    undo_win._player._cur_track = 4
    _run_add(undo_win, ["+chorus"])
    assert undo_win.statuses[-1] == ("Effets de la piste 5 : 1 changement — entendus "
                                     "seulement sur l'entrée monitorée pour l'instant")


def test_ok_on_a_midi_track_left_empty_says_nothing_more(undo_win):
    undo_win._player._cur_track = 4
    undo_win._router._track_effects[4] = _fx("chorus")
    _run_add(undo_win, ["-0"])
    assert undo_win.statuses[-1] == "Effets de la piste 5 : 1 changement"


def test_params_button_announces_the_coming_dialog(undo_win):
    d = _run_add(undo_win, [], wx.ID_CANCEL)
    assert "Paramètres… : dialogue à venir" in d.on_params(0)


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
