#python3
"""
    File: tests/test_master_stage.py
    Étage Master du Mixer et pan global en balance (Phase 9 étape 14c1,
    tests de 14b1, docs/DESIGN.md § Phase 9 étape 14a, M5, M6) :
    - Mixer : neutre par défaut (son identique, aucun tampon de plus),
      chaîne Master puis balance puis volume global, chaîne contournée ou
      vide, échos qui continuent, rampe de la balance, réglage sans rampe
      (aussi pendant une rampe), retour au neutre, bornes ;
    - bips, sons de test, métronome (play_on_master) : hors de la chaîne et
      de la balance, avec le volume global ;
    - TrackRouter.set_master_pan → pilote ; pads joués en direct : pan du
      pad seul ;
    - export : balance dès le premier échantillon, pan passé au rendu,
      écoute intacte.
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import pytest

import effects
from audio import audio_export as ax
from audio.mixer_buses import play_on_master
from audio.sound_device_driver import Mixer, SdSound, pan_gains
from player.dp_live import LivePlayMixin
from test_audio_export import Live, SR, _grid, _pattern, _render        # noqa: F401

RAMP = int(Mixer.GAIN_RAMP_MS / 1000 * SR)          # 441 échantillons


def _mix(m, frames=256):
    out = np.zeros((frames, 2), np.float32)
    m.mix(out)
    return out


def _const_source(value):
    def fn(mix):
        mix += value
    return fn


def _chain(*specs):
    chain = effects.Chain(SR, 2)
    chain.load([{"name": n, "params": p} for n, p in specs])
    return chain


def _const(value=0.5, n=SR):
    return SdSound(np.full((n, 2), value, np.float32), SR)


# ----------------------------------------------------------------------
# Mixer : neutre par défaut
# ----------------------------------------------------------------------

def test_neutral_by_default():
    m = Mixer(SR)
    assert m.master_pan == 0 and m.master_chain is None and not m._master_active()


def test_neutral_stage_changes_nothing_and_allocates_nothing():
    m = Mixer(SR)
    m.play(_const(0.3), 0.8, -40)
    m.add_render_source(_const_source(0.1))
    out = _mix(m)
    ref = Mixer(SR)
    ref.play(_const(0.3), 0.8, -40)
    ref.add_render_source(_const_source(0.1))
    assert np.array_equal(out, _mix(ref))
    assert len(m._direct_buf) == 0


# ----------------------------------------------------------------------
# Chaîne Master → balance → volume global (M5, M6)
# ----------------------------------------------------------------------

def test_chain_then_balance_then_volume():
    m = Mixer(SR)
    m.add_render_source(_const_source(0.5))
    m.set_master_chain(_chain(("amplifier", {"db": -6.0206})))     # × 0,5
    m.set_master_pan(50, ramp=False)
    m.set_master_volume(200)
    out = _mix(m)
    assert np.allclose(out[:, 0], 0.5 * 0.5 * 0.5 * 2, atol=1e-4)
    assert np.allclose(out[:, 1], 0.5 * 0.5 * 2, atol=1e-4)


def test_volume_and_balance_come_after_a_nonlinear_chain():
    """Distortion : le volume global et la balance ne changent pas la
    saturation (ils viennent après la chaîne)."""
    def run(vol, pan):
        m = Mixer(SR)
        m.add_render_source(_const_source(0.6))
        m.set_master_chain(_chain(("distortion", {})))
        m.set_master_pan(pan, ramp=False)
        m.set_master_volume(vol)
        return _mix(m, 2048)
    full = run(100, 0)
    assert not np.allclose(full, 0.6)                              # la chaîne agit
    assert np.allclose(run(50, 0), full * 0.5, atol=1e-6)
    hard_right = run(100, 100)
    assert np.allclose(hard_right[:, 0], 0.0) and np.allclose(hard_right[:, 1], full[:, 1])


@pytest.mark.parametrize("chain", ["empty", "bypass"])
def test_silent_chain_is_identity(chain):
    m = Mixer(SR)
    m.add_render_source(_const_source(0.4))
    c = effects.Chain(SR, 2) if chain == "empty" else _chain(("amplifier", {"db": -20}))
    m.set_master_chain(c)
    if chain == "bypass":
        c.set_bypass(True)
        _mix(m, 8192)                              # fondu du bypass
        assert c.silent()
    assert np.allclose(_mix(m), 0.4)


def test_master_echoes_continue_after_the_source():
    m = Mixer(SR)
    m.set_master_chain(_chain(("delay", {"time_ms": 2, "feedback": 0, "mix": 100})))
    once = {"done": False}

    def impulse(mix):
        if not once["done"]:
            mix[0] += 1.0
            once["done"] = True
    m.add_render_source(impulse)
    out = _mix(m, 256)
    lag = round(0.002 * SR)
    assert abs(out[0, 0]) < 1e-6 and out[lag, 0] == pytest.approx(1.0, abs=1e-3)


def test_chain_removed_back_to_neutral():
    m = Mixer(SR)
    m.add_render_source(_const_source(0.5))
    m.set_master_chain(_chain(("amplifier", {"db": -20})))
    m.set_master_chain(None)
    assert not m._master_active() and np.allclose(_mix(m), 0.5)


# ----------------------------------------------------------------------
# Balance : loi, rampe, sans rampe, bornes
# ----------------------------------------------------------------------

@pytest.mark.parametrize("pan", [-100, -50, 30, 100])
def test_balance_law_is_the_voices_law(pan):
    m = Mixer(SR)
    m.add_render_source(_const_source(1.0))
    m.set_master_pan(pan, ramp=False)
    out = _mix(m)
    l, r = pan_gains(1.0, pan)
    assert np.allclose(out[:, 0], l) and np.allclose(out[:, 1], r)


def test_balance_ramps_over_ten_ms():
    m = Mixer(SR)
    m.add_render_source(_const_source(1.0))
    m.set_master_pan(100)
    out = np.concatenate([_mix(m, 128) for _ in range(5)])
    k = np.arange(1, RAMP + 1)
    assert np.allclose(out[:RAMP, 0], 1.0 - k / RAMP, atol=1e-5)
    assert np.all(out[RAMP:, 0] == 0.0) and np.allclose(out[:, 1], 1.0)


def test_balance_without_ramp_drops_a_ramp_under_way():
    m = Mixer(SR)
    m.add_render_source(_const_source(1.0))
    m.set_master_pan(100)
    _mix(m, 100)
    m.set_master_pan(-50, ramp=False)
    out = _mix(m, 600)
    assert np.allclose(out[:, 0], 1.0) and np.allclose(out[:, 1], 0.5)


def test_balance_back_to_zero_ends_neutral():
    m = Mixer(SR)
    m.add_render_source(_const_source(1.0))
    m.set_master_pan(60, ramp=False)
    _mix(m)
    m.set_master_pan(0)
    assert m._master_active()                      # rampe à faire
    _mix(m, 1024)
    assert not m._master_active() and np.allclose(_mix(m), 1.0)


@pytest.mark.parametrize("pan, expected", [(150, 100), (-300, -100), (12.7, 12)])
def test_balance_bounded_and_whole(pan, expected):
    m = Mixer(SR)
    m.set_master_pan(pan)
    assert m.master_pan == expected


# ----------------------------------------------------------------------
# Bips, sons de test, métronome : hors de l'étage Master
# ----------------------------------------------------------------------

def test_master_bus_voices_skip_chain_and_balance_but_keep_volume():
    m = Mixer(SR)
    m.set_master_chain(_chain(("amplifier", {"db": -20})))
    m.set_master_pan(100, ramp=False)
    m.set_master_volume(50)
    play_on_master(m, _const(0.4), 1.0, 0)
    out = _mix(m)
    assert np.allclose(out, 0.4 * 0.5)


def test_master_bus_voices_and_track_mix_together():
    m = Mixer(SR)
    m.set_master_pan(-100, ramp=False)
    m.add_render_source(_const_source(0.2))       # le mix : à gauche seulement
    play_on_master(m, _const(0.3), 1.0, 0)        # bip : des deux côtés
    out = _mix(m)
    assert np.allclose(out[:, 0], 0.5) and np.allclose(out[:, 1], 0.3)


def test_master_bus_voices_unchanged_when_the_stage_is_neutral():
    m = Mixer(SR)
    m.set_master_volume(150)
    play_on_master(m, _const(0.4), 1.0, -50)
    out = _mix(m)
    l, r = pan_gains(1.0, -50)
    assert np.allclose(out[:, 0], 0.4 * l * 1.5) and np.allclose(out[:, 1], 0.4 * r * 1.5)


def test_track_bus_goes_through_the_master_stage():
    m = Mixer(SR)
    m.set_bus(2)
    m.add_bus_source(2, lambda buf: buf.__iadd__(0.5))
    m.set_master_pan(100, ramp=False)
    out = _mix(m)
    assert np.allclose(out[:, 0], 0.0) and np.allclose(out[:, 1], 0.5)


# ----------------------------------------------------------------------
# Routeur, pads en direct
# ----------------------------------------------------------------------

def test_router_master_pan_reaches_the_driver(tmp_path):
    live = Live(tmp_path)
    live.router.set_master_pan(40)
    assert live.router.master_pan == 40 and live.driver.master_pan == 40
    fader = live.driver._master_fader
    assert fader.target == pytest.approx(pan_gains(1.0, 40)) and fader.target != fader.applied
    live.router.set_master_pan(-130, ramp=False)
    assert live.driver.master_pan == -100 and fader.ramp == 0


def test_router_master_pan_without_driver(tmp_path):
    live = Live(tmp_path)
    live.router._driver = None
    live.router.set_master_pan(30)
    assert live.router.master_pan == 30


def test_router_master_pan_never_on_the_voices(tmp_path):
    live = Live(tmp_path)
    r = live.router
    r.set_master_pan(70)
    for post in (True, False):
        r._track_post_fader[0] = post
        assert r.voice_master_pan(0) == 0 and r._note_pan(0) == (0 if post else r._track_pans[0])
        assert r.bus_fader(0)[1] == (r._track_pans[0] if post else 0)


def test_bank_cc10_set_after_a_master_pan_has_no_master_pan():
    """CC10 envoyé après un pan global non nul : le pan de piste seul."""
    from test_bank_slot import _make_router, BANK_A
    from midi.midi_export import pan_to_cc10
    router, eng, *_ = _make_router()
    router._track_post_fader[2] = False
    router.assign_slot(2, BANK_A)
    router.set_master_pan(50)
    router.set_track_pan(2, 30)
    assert eng.ccs(2, 10)[-1] == ("cc", 2, 10, pan_to_cc10(30))


@pytest.mark.parametrize("pad, expected", [(-30, -30), (0, 0), (150, 100), (-140, -100)])
def test_live_pad_pan_is_the_pad_pan(pad, expected):
    player = SimpleNamespace(pan=60)
    assert LivePlayMixin._mix_pan(player, pad) == expected


# ----------------------------------------------------------------------
# Export
# ----------------------------------------------------------------------

def test_export_balance_from_the_first_sample(tmp_path):
    live = Live(tmp_path)
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    _grid(pat, 0, 1, 4)
    centre = _render(pat, live).data
    right = _render(pat, live, master_pan=100).data
    assert np.allclose(right[:, 0], 0.0)
    assert np.allclose(right[:, 1], centre[:, 1]) and np.abs(centre[0]).max() > 0


def test_export_uses_the_pan_given_to_the_render_and_leaves_the_live_alone(tmp_path):
    live = Live(tmp_path)
    pat = _pattern()
    _grid(pat, 0, 1, 0)
    live.router.set_master_pan(-60)
    data = _render(pat, live, master_pan=50).data
    l, r = pan_gains(1.0, 50)
    peak = np.flatnonzero(np.abs(data[:, 1]) > 1e-6)[0]
    assert data[peak, 0] == pytest.approx(data[peak, 1] * l / r, abs=1e-5)
    assert live.router.master_pan == -60 and live.driver.master_pan == -60


def test_export_session_sets_the_balance_without_ramp(tmp_path):
    live = Live(tmp_path)
    s = ax._Session(live.router, SR, 1.0, master_pan=-40)
    try:
        fader = s.mixer._master_fader
        assert s.mixer.master_pan == -40 and s.router.master_pan == -40
        assert fader.ramp == 0 and (fader.gain_l, fader.gain_r) == pytest.approx(pan_gains(1.0, -40))
    finally:
        s.close()
    s = ax._Session(live.router, SR, 1.0)          # sans pan donné : celui du routeur
    try:
        assert s.mixer.master_pan == live.router.master_pan
    finally:
        s.close()
