#python3
"""
    File: tests/test_export_effects.py
    Export audio avec les effets des pistes (Phase 9 étape 12g1, tests de
    12f1, docs/DESIGN.md § Phase 9 étape 12a, B2, B4), sur des impulsions :
    place et niveau des échos à l'échantillon près.
    - pattern : effet de la piste seule, sans fondu d'entrée ; Bypass, chaîne
      retirée, effet contourné ou abîmé = fichier sans effet à l'identique ;
    - fins : résonance (échos tardifs, −80 dBFS, plafond de 30 s), boucle
      (échos repliés), END_CUT ;
    - pistes séparées, song (effets de chaque pattern à sa frontière) ;
    - banques : canal vers le bus de sa piste, canal partagé, changement de
      canal ; mémoire des effets ; préécoute des Traitements.
    Date: Fri, 04/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import pytest

import effects
import track_effects as tfx
from audio import audio_export as ax
from pattern import ETYPE_PATCH, TapeEvent
from song import frozen_pattern
from test_audio_export import (FakeBank, Live, SR, _bank_live, _fake_timer,    # noqa: F401
                               _fold, _grid, _pattern, _render, _render_song)


def step(n):
    """Échantillon du pas n (120 BPM)."""
    return round(n * 0.125 * SR)


def _fx(*specs, **flags):
    fx = dict(tfx.default(), **flags)
    fx["effects"] = [tfx.new_effect(n, p) for n, p in specs]
    return fx


def _delay(ms=250, feedback=0, mix=50, **flags):
    return _fx(("delay", {"time_ms": ms, "feedback": feedback, "mix": mix}), **flags)


def _amp(db):
    return _fx(("amplifier", {"db": db}))


def _peaks(data, floor=1e-5):
    idx = np.flatnonzero(np.abs(data[:, 0]) > floor)
    return {int(i): round(float(data[i, 0]), 4) for i in idx}


@pytest.fixture
def live(tmp_path):
    return Live(tmp_path)


# ----------------------------------------------------------------------
# Pattern
# ----------------------------------------------------------------------

def test_only_the_track_with_effects_changes(live):
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    _grid(pat, 1, 1, 4)
    live.router._track_effects[0] = _delay(250)
    res = _render(pat, live)
    assert _peaks(res.data) == {0: 0.25, step(2): 0.25, step(4): 0.5}      # sans fondu


@pytest.mark.parametrize("fx", [
    _delay(bypass=True), _delay(active=False), tfx.default(),
    {"effects": [{"name": "delay", "params": {"mix": 500}, "bypass": False}],
     "active": True, "bypass": False}])
def test_silent_or_damaged_chain_gives_the_dry_file(live, fx):
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    dry = _render(pat, live)
    live.router._track_effects[0] = fx
    res = _render(pat, live)
    assert np.array_equal(res.data, dry.data) and res.tail_samples == dry.tail_samples


def test_bypassed_effect_of_a_heard_chain(live):
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    fx = _fx(("delay", {"time_ms": 250, "mix": 100}), ("amplifier", {"db": -20}))
    fx["effects"][0]["bypass"] = True
    live.router._track_effects[0] = fx
    assert _peaks(_render(pat, live).data) == {0: 0.05}


def test_live_router_and_descriptions_untouched(live):
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    fx = live.router._track_effects[0] = _delay()
    _render(pat, live, end=ax.END_LOOP)
    assert live.router._track_effects[0] is fx and fx == _delay()
    assert live.driver.bus_ids() == []


def test_no_bus_without_effects(live):
    """Pré-Fader : aucun bus sans effet (le rendu d'avant) ; Post-Fader
    (Phase 9 étape 13d1) : un bus par piste, sans chaîne, pour son étage de
    volume."""
    live.router._track_post_fader[:] = [False] * len(live.router._track_post_fader)
    s = ax._Session(live.router, SR, 1.0)
    s.sync_buses()
    assert s.mixer.bus_ids() == [] and s.fx_memory() == 0
    s.close()
    live.router._track_post_fader[:] = [True] * len(live.router._track_post_fader)
    s = ax._Session(live.router, SR, 1.0)
    s.sync_buses()
    assert sorted(s.mixer.bus_ids()) == list(range(16)) and s.fx_memory() == 0
    assert all(s.mixer.bus_chain(t) is None for t in range(16))
    s.close()


# ----------------------------------------------------------------------
# Fins du fichier
# ----------------------------------------------------------------------

def test_tail_waits_for_a_late_echo(live):
    """Écho seul (mélange 100 %), 1,9 s après une frappe en fin de mesure :
    tout est silencieux entre les deux."""
    pat = _pattern()
    _grid(pat, 0, 1, 15)
    live.router._track_effects[0] = _delay(1900, mix=100)
    res = _render(pat, live)
    at = step(15) + round(1.9 * SR)
    (pos, value), = _peaks(res.data).items()
    assert abs(pos - at) <= 8 and value == 0.5
    assert len(res.data) == pos + 1 and not res.tail_cut


def test_two_late_echoes_in_series(live):
    pat = _pattern()
    _grid(pat, 0, 1, 15)
    d = ("delay", {"time_ms": 1500, "feedback": 0, "mix": 100})
    live.router._track_effects[0] = _fx(d, d)
    (pos, value), = _peaks(_render(pat, live).data).items()
    assert abs(pos - (step(15) + 3 * SR)) <= 8 and value == 0.5


def test_tail_ends_at_the_last_audible_echo(live):
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    live.router._track_effects[0] = _delay(1000, feedback=10, mix=50)
    res = _render(pat, live)
    assert abs(res.data[-1, 0]) > ax.FX_FLOOR
    assert list(_peaks(res.data, ax.FX_FLOOR)) == [0, SR, 2 * SR, 3 * SR, 4 * SR]


def test_tail_capped(live, monkeypatch):
    monkeypatch.setattr(ax, "TAIL_MAX_S", 3.0)
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    live.router._track_effects[0] = _delay(500, feedback=95)
    res = _render(pat, live)
    assert res.tail_cut and res.tail_samples == 3 * SR


@pytest.mark.slow           # ≈ 0,7 s, plus de 1 s en parallèle (Phase 9 étape 20b1)
def test_loop_folds_the_echoes(live):
    pat = _pattern()
    _grid(pat, 0, 1, 12)
    live.router._track_effects[0] = _delay(1500, feedback=40)
    tail, loop = _render(pat, live), _render(pat, live, end=ax.END_LOOP)
    assert len(loop.data) == loop.pattern_samples == 2 * SR and loop.passes > 2
    assert np.allclose(loop.data, _fold(tail), atol=3 * ax.FX_FLOOR)
    assert loop.data[SR, 0] == pytest.approx(0.25, abs=0.02)          # écho revenu au début


def test_end_cut_has_the_exact_length(live):
    pat = _pattern()
    _grid(pat, 0, 1, 15)
    live.router._track_effects[0] = _delay(200)
    res, full = _render(pat, live, end=ax.END_CUT), _render(pat, live)
    assert len(res.data) == 2 * SR and res.tail_samples == 0 and res.passes == 1
    assert len(full.data) > 2 * SR and np.array_equal(res.data, full.data[:2 * SR])


# ----------------------------------------------------------------------
# Pistes séparées, song
# ----------------------------------------------------------------------

def test_stems_add_up_to_the_mix(live):
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    _grid(pat, 1, 2, 4)
    live.router._track_effects[0] = _delay()
    live.router._track_effects[1] = _amp(-6)
    mix = _render(pat, live)
    stems = [ax.fit_length(_render(pat, live, tracks={t}), len(mix.data)).data for t in (0, 1)]
    assert list(_peaks(stems[0])) == [0, step(2)] and list(_peaks(stems[1])) == [step(4)]
    assert np.allclose(stems[0] + stems[1], mix.data, atol=1e-6)


def test_stem_makes_only_the_chains_it_needs(live):
    live.router._track_effects[0] = _delay()
    live.router._track_effects[1] = _amp(-6)
    s = ax._Session(live.router, SR, 1.0, tracks={1})
    s.sync_buses()
    # Post-Fader (13d1) : toutes les pistes ont leur bus ; une seule chaîne
    assert [t for t in s.mixer.bus_ids() if s.mixer.bus_chain(t) is not None] == [1]
    s.close()
    assert s.mixer.bus_ids() == []


def test_frozen_pattern_keeps_its_effects():
    pat = _pattern()
    pat._track_effects[2] = _amp(-6)
    out = frozen_pattern(pat)
    pat._track_effects[2]["effects"][0]["params"]["db"] = 0.0
    assert out._track_effects[2] == _amp(-6)


def test_song_patterns_keep_their_own_effects(live):
    a, b, c = _pattern(), _pattern(), _pattern()
    for p in (a, b, c):
        _grid(p, 0, 1, 0)
        _grid(p, 0, 1, 8)
    a._track_effects[0], b._track_effects[0] = _amp(-20), _amp(6)
    live.router._track_effects[0] = _delay()                 # état de l'écoute : ignoré
    data = _render_song([a, b, c], live).data
    peaks = _peaks(data)
    assert sorted(peaks) == [k * SR for k in range(6)]
    level = lambda k: peaks[k * SR]                                          # noqa: E731
    assert level(0) == level(1) == pytest.approx(0.05, abs=1e-3)
    assert level(3) == pytest.approx(0.5 * 10 ** 0.3, abs=1e-2)
    assert level(5) == pytest.approx(0.5, abs=1e-3)          # pattern sans effet


def test_song_echo_crosses_the_boundary(live):
    a, b = _pattern(), _pattern()
    _grid(a, 0, 1, 15)
    a._track_effects[0] = b._track_effects[0] = _delay(500)
    assert list(_peaks(_render_song([a, b], live).data)) == [step(15), step(15) + SR // 2]


# ----------------------------------------------------------------------
# Banques : un canal, un bus
# ----------------------------------------------------------------------

@pytest.fixture
def bank(tmp_path, monkeypatch):
    """Piste 2 (slot Banque) ; chaque canal tenu sort 0,1 dans son tampon."""
    def render(self, out, outs=None):
        for ch in {c for c, _n in self.held}:
            target = outs[ch] if outs is not None and outs[ch] is not None else out
            target += 0.1
    monkeypatch.setattr(FakeBank, "render", render)
    return _bank_live(tmp_path)[0]


def _note(pat, track, time, dur=500, channel=None):
    ch = pat._track_channels[track] if channel is None else channel
    pat._tape[track].append(TapeEvent(ETYPE_PATCH, dur=dur, channel=ch,
                                      payload={"note": 60, "vel": 100}, time=time))


def test_bank_channel_goes_through_the_track_chain(bank):
    pat = _pattern()
    _note(pat, 1, 0)
    assert _render(pat, bank).data[100, 0] == pytest.approx(0.1)
    bank.router._track_effects[1] = _amp(-20)
    assert _render(pat, bank).data[100, 0] == pytest.approx(0.01)


def test_shared_channel_takes_the_first_track_chain_even_in_a_stem(bank):
    r = bank.router
    r.assign_slot(4, 2)
    r._track_channels[4] = r._track_cur_channels[4] = r._track_cur_channels[1]
    r._track_effects[1], r._track_effects[4] = _amp(-20), _amp(6)
    pat = _pattern()
    _note(pat, 4, 0)
    for tracks in (None, {4}):
        assert _render(pat, bank, tracks=tracks).data[100, 0] == pytest.approx(0.01)


def test_channel_table_follows_a_channel_change(bank):
    bank.router._track_effects[1] = _amp(-20)
    s = ax._Session(bank.router, SR, 1.0)
    s.sync_buses()
    c = s.router._track_cur_channels[1]
    assert s.mixer.channel_bus(c) == 1
    s.router._track_cur_channels[1] = 12
    s.sync_buses()
    assert s.mixer.channel_bus(c) is None and s.mixer.channel_bus(12) == 1
    s.close()


# ----------------------------------------------------------------------
# Mémoire des effets, préécoute
# ----------------------------------------------------------------------

def test_memory_of_each_effect_and_of_a_chain():
    def mem(name, **p):
        return effects.get(name).memory(effects.check_params(name, p))
    assert mem("amplifier") == 0 and mem("delay", time_ms=800) == 0.8
    assert mem("chorus", delay_ms=20, depth_ms=5) == 0.025 and 0 < mem("distortion") < 0.1
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "delay", "params": {"time_ms": 800}}, {"name": "inconnu"},
                {"name": "chorus"}])
    assert chain.memory() == pytest.approx(0.815)


def test_external_effect_without_memory():
    t = effects.EffectType("muet", "Muet", "audio", [], lambda *a: None, lambda *a: None)
    effects.register(t)
    try:
        chain = effects.Chain(SR, 2)
        chain.load([{"name": "muet"}])
        assert t.memory is None and chain.memory() == effects.MEMORY_S
    finally:
        effects.unregister("muet")


def test_process_preview_renders_the_exact_length(monkeypatch):
    from types import SimpleNamespace
    from ui import mw_audio_process as m
    seen = []
    monkeypatch.setattr(m.audio_export, "render_pattern", lambda *a, **k: seen.append(k["end"]) or
                        SimpleNamespace(data=np.zeros((SR, 2), np.float32)))
    tm = SimpleNamespace(secs=lambda s: s * 0.125)
    w = SimpleNamespace(_audio_driver=SimpleNamespace(samplerate=SR), _router=None,
                        _player=SimpleNamespace(_pattern=None, tempo_map=lambda: tm, pan=0,
                                                voice_manager=None))
    assert len(m.AudioPreview(w, "gain")._render((0, 8), [1])) == SR
    assert seen == [ax.END_CUT]
