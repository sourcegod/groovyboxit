#python3
"""
    File: tests/test_mixer_buses.py
    Bus du Mixer et sorties par canal des moteurs de banque (Phase 9 étape
    12c1, tests de 12b1, docs/DESIGN.md § Phase 9 étape 12a, B1, B10) :
    - bus : création, chaîne, sortie (mix ou bus de groupe), retrait,
      boucles d'envois refusées sans rien changer, ordre des envois ;
    - voix : play(…, bus=), set_voice_bus, bus absent → mix général, voix
      bouclantes ; volume global après les bus ;
    - sources par bus (add_bus_source crée le bus) et par canal MIDI
      (add_channel_source, set_channel_bus) ; tampons remis à zéro ;
    - chaîne : traitée sur le bus seulement, contournée, silencieuse ;
    - FluidSynth : canal → sa paire, somme sans outs, outs partiels ;
    - sfizz : instance du canal rendue dans son tampon ;
    - sans bus, mix() comme avant.
    Date: Thu, 03/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import pytest

import effects
from audio.mixer_buses import MixerBusesMixin, NUM_CHANNELS
from audio.sound_device_driver import Mixer, SdSound

SR = 44100


def _mix(m, frames=256):
    out = np.zeros((frames, 2), np.float32)
    m.mix(out)
    return out


def _const(value=0.5, n=4000):
    return SdSound(np.full((n, 2), value, np.float32), SR)


def _gain_chain(db):
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "amplifier", "params": {"db": db}}])
    return chain


def _source(value):
    """Source qui ajoute value à tout son tampon ; note les appels."""
    calls = []

    def fn(buf):
        calls.append(len(buf))
        buf += value
    fn.calls = calls
    return fn


# ----------------------------------------------------------------------
# Bus : création, sortie, ordre
# ----------------------------------------------------------------------

def test_mixer_has_buses_mixin():
    m = Mixer(SR)
    assert isinstance(m, MixerBusesMixin)
    assert m.bus_ids() == [] and m._channel_bus == (None,) * NUM_CHANNELS


def test_set_bus_and_queries():
    m = Mixer(SR)
    chain = _gain_chain(0)
    m.set_bus(3, chain=chain)
    assert m.bus_ids() == [3] and m.bus_chain(3) is chain and m.bus_output(3) is None
    m.set_bus(3, output=7)
    assert m.bus_chain(3) is None and m.bus_output(3) == 7
    assert m.bus_chain(9) is None and m.bus_output(9) is None


def test_set_bus_keeps_sources():
    m = Mixer(SR)
    src = _source(0.1)
    m.add_bus_source(2, src)
    m.set_bus(2, chain=_gain_chain(0))
    assert m._buses[2].sources == (src,)


def test_remove_bus():
    m = Mixer(SR)
    m.set_bus(1)
    m.remove_bus(1)
    m.remove_bus(1)                                     # absent : rien
    assert m.bus_ids() == [] and m._bus_order == ()


def test_loop_refused_without_change():
    m = Mixer(SR)
    m.set_bus(1, output=2)
    m.set_bus(2)
    before = (dict(m._buses), m._bus_order)
    with pytest.raises(ValueError, match="1 → 2 → 1|2 → 1 → 2"):
        m.set_bus(2, output=1)
    assert (m._buses, m._bus_order) == before


def test_self_send_refused():
    m = Mixer(SR)
    with pytest.raises(ValueError, match="lui-même"):
        m.set_bus(4, output=4)
    assert m.bus_ids() == []


def test_order_senders_before_receivers():
    m = Mixer(SR)
    m.set_bus(9)                                        # groupe final
    m.set_bus(5, output=9)                              # sous-groupe
    m.set_bus(1, output=5)
    m.set_bus(2, output=5)
    m.set_bus(3)
    order = [b.bus_id for b in m._bus_order]
    assert set(order) == {1, 2, 3, 5, 9}
    assert order.index(1) < order.index(5) < order.index(9)
    assert order.index(2) < order.index(5)


def test_output_to_a_missing_bus_goes_to_the_mix():
    m = Mixer(SR)
    m.set_bus(1, output=8)
    m.add_bus_source(1, _source(0.25))
    assert np.allclose(_mix(m), 0.25)


# ----------------------------------------------------------------------
# Voix
# ----------------------------------------------------------------------

def test_voice_in_its_bus_through_the_chain():
    m = Mixer(SR)
    m.set_bus(0, chain=_gain_chain(6))
    m.play(_const(0.25), 1.0, 0, bus=0)
    assert np.allclose(_mix(m), 0.25 * effects._dsp.db_to_factor(6), atol=1e-5)


def test_voice_without_bus_or_missing_bus_goes_to_the_mix():
    m = Mixer(SR)
    m.set_bus(0, chain=_gain_chain(-60))
    v1 = m.play(_const(0.25), 1.0, 0)
    v2 = m.play(_const(0.25), 1.0, 0, bus=7)
    assert v1.bus is None and v2.bus == 7
    assert np.allclose(_mix(m), 0.5)


def test_set_voice_bus_moves_a_playing_voice():
    m = Mixer(SR)
    m.set_bus(0, chain=_gain_chain(-60))
    v = m.play(_const(0.25), 1.0, 0)
    assert np.allclose(_mix(m), 0.25)
    m.set_voice_bus(v, 0)
    assert np.allclose(_mix(m), 0.25 * 0.001, atol=1e-6)
    m.set_voice_bus(None, 0)                            # sans voix : rien


def test_loop_voice_in_its_bus():
    m = Mixer(SR)
    data = np.full((6000, 2), 0.3, np.float32)
    snd = m.make_loop_sound(data, SR, 1000, 5000)
    m.set_bus(2, chain=_gain_chain(-60))
    v = m.play(snd, 1.0, 0, bus=2)
    assert v.bus == 2 and m.loop_voice_count() == 1
    assert np.max(np.abs(_mix(m))) < 0.01


def test_master_volume_after_the_buses():
    m = Mixer(SR)
    m.set_bus(0)
    m.play(_const(0.25), 1.0, 0, bus=0)
    m.set_master_volume(50)
    assert np.allclose(_mix(m), 0.125)


def test_two_voices_share_their_bus():
    m = Mixer(SR)
    m.set_bus(0, chain=_gain_chain(0))
    m.play(_const(0.1), 1.0, 0, bus=0)
    m.play(_const(0.2), 1.0, 0, bus=0)
    assert np.allclose(_mix(m), 0.3, atol=1e-6)


# ----------------------------------------------------------------------
# Sources, tampons, chaîne
# ----------------------------------------------------------------------

def test_add_bus_source_creates_the_bus_and_ignores_twice():
    m = Mixer(SR)
    src = _source(0.1)
    m.add_bus_source(6, src)
    m.add_bus_source(6, src)
    assert m.bus_ids() == [6] and m._buses[6].sources == (src,)
    assert np.allclose(_mix(m, 128), 0.1) and src.calls == [128]


def test_remove_bus_source():
    m = Mixer(SR)
    src = _source(0.1)
    m.add_bus_source(6, src)
    m.remove_bus_source(6, src)
    m.remove_bus_source(6, src)                         # absente : rien
    m.remove_bus_source(9, src)                         # bus absent : rien
    assert not _mix(m).any() and m.bus_ids() == [6]


def test_bus_buffers_cleared_each_block_and_resized():
    m = Mixer(SR)
    m.add_bus_source(1, _source(0.1))
    _mix(m, 256)
    assert np.allclose(_mix(m, 256), 0.1)               # pas d'accumulation
    assert np.allclose(_mix(m, 100), 0.1) and len(m._buses[1].buf) == 100


def test_group_bus_chain_applies_to_what_it_receives():
    m = Mixer(SR)
    m.set_bus(9, chain=_gain_chain(-60))                # groupe
    m.set_bus(1, chain=_gain_chain(6), output=9)
    m.add_bus_source(1, _source(0.1))
    m.add_bus_source(9, _source(0.2))
    expected = (0.1 * effects._dsp.db_to_factor(6) + 0.2) * 0.001
    assert np.allclose(_mix(m), expected, atol=1e-6)


def test_bypassed_or_silent_chain_leaves_the_bus_dry():
    m = Mixer(SR)
    chain = _gain_chain(-60)
    chain.set_bypass(True)
    chain._cur = 0.0
    m.set_bus(1, chain=chain)
    m.add_bus_source(1, _source(0.2))
    assert np.allclose(_mix(m), 0.2)
    m.set_bus(1, chain=effects.Chain(SR, 2))            # chaîne vide
    assert np.allclose(_mix(m), 0.2)


def test_chain_processed_only_on_its_bus():
    m = Mixer(SR)
    m.set_bus(1, chain=_gain_chain(-60))
    m.add_bus_source(1, _source(0.2))
    m.add_render_source(lambda mix: mix.__iadd__(0.3))  # source du mix : sèche
    assert np.allclose(_mix(m), 0.3 + 0.2 * 0.001, atol=1e-6)


def test_tails_continue_on_a_silent_bus():
    m = Mixer(SR)
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "delay", "params": {"time_ms": 2, "feedback": 0, "mix": 100}}])
    m.set_bus(1, chain=chain)
    impulse = {"done": False}

    def once(buf):
        if not impulse["done"]:
            buf[0] += 1.0
            impulse["done"] = True
    m.add_bus_source(1, once)
    first = _mix(m, 64)
    second = _mix(m, 64)                                # la source ne donne plus rien
    d = int(round(0.002 * SR))                          # 88 : dans le second bloc
    assert not first.any()
    assert second[d - 64, 0] == pytest.approx(1.0)
    assert np.count_nonzero(second[:, 0]) == 1


# ----------------------------------------------------------------------
# Sources par canal MIDI
# ----------------------------------------------------------------------

def _channel_source(values):
    """Moteur factice : le canal c ajoute values[c] (0 = rien)."""
    seen = []

    def fn(mix, outs):
        seen.append([o is not None for o in outs])
        for c, v in enumerate(values):
            if v:
                (outs[c] if outs[c] is not None else mix)[:] += v
    fn.seen = seen
    return fn


def test_channel_source_routes_each_channel():
    m = Mixer(SR)
    m.set_bus(4, chain=_gain_chain(-60))
    m.set_channel_bus(2, 4)
    values = [0.0] * NUM_CHANNELS
    values[2], values[9] = 0.5, 0.1
    src = _channel_source(values)
    m.add_channel_source(src)
    m.add_channel_source(src)                           # deux fois : une seule
    assert m.channel_bus(2) == 4 and m.channel_bus(9) is None
    assert np.allclose(_mix(m), 0.1 + 0.5 * 0.001, atol=1e-6)
    assert src.seen[-1][2] and not src.seen[-1][9] and len(src.seen) == 1


def test_channel_to_a_missing_bus_goes_to_the_mix():
    m = Mixer(SR)
    m.set_channel_bus(0, 3)                             # bus 3 jamais créé
    values = [0.0] * NUM_CHANNELS
    values[0] = 0.2
    m.add_channel_source(_channel_source(values))
    assert np.allclose(_mix(m), 0.2)


def test_two_channels_into_one_bus_add_up():
    m = Mixer(SR)
    m.set_bus(1)
    m.set_channel_bus(0, 1)
    m.set_channel_bus(1, 1)
    values = [0.0] * NUM_CHANNELS
    values[0], values[1] = 0.1, 0.2
    m.add_channel_source(_channel_source(values))
    assert np.allclose(_mix(m), 0.3)


def test_remove_channel_source_and_unmap():
    m = Mixer(SR)
    values = [0.3] + [0.0] * (NUM_CHANNELS - 1)
    src = _channel_source(values)
    m.add_channel_source(src)
    m.set_channel_bus(0, 1)
    m.set_channel_bus(0, None)
    assert m.channel_bus(0) is None
    m.remove_channel_source(src)
    assert not _mix(m).any() and src.seen == []


def test_without_buses_mix_is_unchanged():
    """Sans bus ni source par canal : rien de ce chantier ne tourne."""
    m = Mixer(SR)
    m.play(_const(0.25), 0.5, 0)
    calls = []
    m._mix_buses = lambda *a: calls.append(a)
    assert np.allclose(_mix(m), 0.125) and calls == []


# ----------------------------------------------------------------------
# FluidSynth
# ----------------------------------------------------------------------

from test_fluidsynth_engine import SF2, needs_fluidsynth     # noqa: E402


@pytest.fixture
def fluid():
    from audio.engines.fluidsynth_engine import FluidSynthEngine
    e = FluidSynthEngine(SR)
    assert e.load(0, SF2)
    e.select(0, 0, 0, 0)
    e.select(3, 0, 0, 40)
    yield e
    e.close()


def _fluid_render(e, outs=None, frames=512, blocks=6):
    out = np.zeros((frames * blocks, 2), np.float32)
    for i in range(blocks):
        e.render(out[i * frames:(i + 1) * frames],
                 None if outs is None else [o[i * frames:(i + 1) * frames] if o is not None
                                            else None for o in outs])
    return out


@needs_fluidsynth
def test_fluid_each_channel_to_its_buffer(fluid):
    fluid.note_on(0, 60, 100)
    fluid.note_on(3, 64, 100)
    n = 512 * 6
    outs = [None] * NUM_CHANNELS
    outs[3] = np.zeros((n, 2), np.float32)
    out = _fluid_render(fluid, outs)
    assert np.abs(out).sum() > 1 and np.abs(outs[3]).sum() > 1


@needs_fluidsynth
def test_fluid_channel_buffer_holds_only_its_channel(fluid):
    fluid.note_on(3, 64, 100)                           # canal 0 muet
    n = 512 * 6
    outs = [None] * NUM_CHANNELS
    outs[3] = np.zeros((n, 2), np.float32)
    out = _fluid_render(fluid, outs)
    assert not out.any() and np.abs(outs[3]).sum() > 1


@needs_fluidsynth
def test_fluid_sum_without_outs_equals_the_channels():
    from audio.engines.fluidsynth_engine import FluidSynthEngine
    a, b = FluidSynthEngine(SR), FluidSynthEngine(SR)
    try:
        for e in (a, b):
            assert e.load(0, SF2)
            e.select(0, 0, 0, 0)
            e.select(5, 0, 0, 24)
            e.note_on(0, 60, 100)
            e.note_on(5, 67, 90)
        n = 512 * 6
        whole = _fluid_render(a)
        outs = [np.zeros((n, 2), np.float32) for _ in range(NUM_CHANNELS)]
        rest = _fluid_render(b, outs)
        assert not rest.any()
        assert np.allclose(whole, sum(outs), atol=1e-6)
    finally:
        a.close()
        b.close()


@needs_fluidsynth
def test_fluid_adds_to_its_buffers(fluid):
    fluid.note_on(0, 60, 100)
    out = np.full((512, 2), 0.25, np.float32)
    fluid.render(out)
    out2 = np.zeros((512, 2), np.float32)
    assert np.abs(out - 0.25).sum() > 0                 # le son s'ajoute
    fluid.render(out2)
    assert np.abs(out2).sum() > 0


@needs_fluidsynth
def test_fluid_buffers_cleared_each_block(fluid):
    """fluid_synth_process ajoute : sans remise à zéro, l'ancien son
    resterait dans les tampons après « tous les sons coupés »."""
    fluid.note_on(0, 60, 100)
    _fluid_render(fluid, blocks=4)
    fluid.all_sounds_off()
    _fluid_render(fluid, blocks=2)                      # extinction
    assert not _fluid_render(fluid, blocks=3).any()


@needs_fluidsynth
def test_fluid_planar_buffers_follow_the_block_size(fluid):
    fluid.render(np.zeros((256, 2), np.float32))
    assert fluid._planar.shape == (32, 256)
    fluid.render(np.zeros((100, 2), np.float32))
    assert fluid._planar.shape == (32, 100)


@needs_fluidsynth
def test_fluid_through_a_mixer_bus(fluid):
    m = Mixer(SR)
    m.set_bus(0, chain=_gain_chain(-60))
    m.set_channel_bus(0, 0)
    m.add_channel_source(fluid.render)
    fluid.note_on(0, 60, 100)
    quiet = np.concatenate([_mix(m, 512) for _ in range(6)])
    m.set_bus(0)                                        # chaîne retirée
    loud = np.concatenate([_mix(m, 512) for _ in range(6)])
    assert np.abs(loud).max() > 100 * np.abs(quiet).max() > 0


# ----------------------------------------------------------------------
# sfizz
# ----------------------------------------------------------------------

from test_sfizz_engine import needs_sfizz, sfz, eng, _loaded, _rms, SR as SFZ_SR  # noqa: E402,F401


@needs_sfizz
def test_sfizz_channel_to_its_buffer(eng, sfz):
    _loaded(eng, sfz, channel=2)
    eng.note_on(2, 69, 100)
    frames = 4096
    out = np.zeros((frames, 2), np.float32)
    outs = [None] * NUM_CHANNELS
    outs[2] = np.zeros((frames, 2), np.float32)
    for i in range(0, frames, 512):
        eng.render(out[i:i + 512], [o[i:i + 512] if o is not None else None for o in outs])
    assert _rms(outs[2]) > 0.01 and not out.any()


@needs_sfizz
def test_sfizz_without_outs_renders_into_out(eng, sfz):
    _loaded(eng, sfz, channel=2)
    eng.note_on(2, 69, 100)
    out = np.zeros((4096, 2), np.float32)
    for i in range(0, 4096, 512):
        eng.render(out[i:i + 512])
    assert _rms(out) > 0.01


@needs_sfizz
def test_sfizz_other_channels_stay_in_out(eng, sfz):
    _loaded(eng, sfz, channel=1)
    eng.note_on(1, 69, 100)
    frames = 4096
    out = np.zeros((frames, 2), np.float32)
    outs = [None] * NUM_CHANNELS
    outs[2] = np.zeros((frames, 2), np.float32)         # un autre canal a un bus
    for i in range(0, frames, 512):
        eng.render(out[i:i + 512], [o[i:i + 512] if o is not None else None for o in outs])
    assert _rms(out) > 0.01 and not outs[2].any()


# ----------------------------------------------------------------------
# Étage de volume des bus (Phase 9 étape 13c1, tests de 13b1 ; docs/DESIGN.md
# § Phase 9 étape 13a F4) : gain et balance après la chaîne, rampe
# ----------------------------------------------------------------------

RAMP = int(Mixer.GAIN_RAMP_MS / 1000 * SR)          # 441 échantillons


def _held(m, bus, value=0.5):
    """Voix constante de 2 s sur le bus."""
    m.set_bus(bus) if bus not in m.bus_ids() else None
    m.play(SdSound(np.full((2 * SR, 2), value, np.float32), SR), 1.0, 0, bus=bus)


class _Clip:
    """« Chaîne » non linéaire : écrête à ±0,3 (montre où vient le gain)."""
    def silent(self):
        return False

    def process(self, buf):
        np.clip(buf, -0.3, 0.3, out=buf)


def test_pan_gains_shared_with_the_voices():
    from audio import mixer_buses, sound_device_driver
    assert sound_device_driver.pan_gains is mixer_buses.pan_gains
    assert mixer_buses.pan_gains(0.5, 0) == (0.5, 0.5)
    assert mixer_buses.pan_gains(0.5, 100) == (0.0, 0.5)
    assert mixer_buses.pan_gains(0.5, -50) == (0.5, 0.25)
    assert mixer_buses.pan_gains(1.0, 300) == (0.0, 1.0)            # borné


def test_bus_gain_default_and_creation():
    m = Mixer(SR)
    assert m.bus_gain(4) is None
    m.set_bus(4)
    assert m.bus_gain(4) == (1.0, 1.0)
    m.set_bus_gain(6, 0.5, -50)                                     # crée le bus
    assert m.bus_ids() == [4, 6] and m.bus_gain(6) == (0.5, 0.25)
    assert m.bus_chain(6) is None and m.bus_output(6) is None
    m.set_bus_gain(6, -2.0)
    assert m.bus_gain(6) == (0.0, 0.0)                              # jamais négatif


def test_neutral_stage_leaves_the_sound_alone():
    a, b = Mixer(SR), Mixer(SR)
    for m in (a, b):
        _held(m, 2, 0.37)
        m.set_bus(2, chain=_gain_chain(3))
    b.set_bus_gain(2, 1.0, 0)
    for _ in range(3):
        assert np.array_equal(_mix(a, 512), _mix(b, 512))


def test_gain_and_balance_after_the_ramp():
    m = Mixer(SR)
    _held(m, 1)
    m.set_bus_gain(1, 0.5, 100)
    _mix(m, 512)
    out = _mix(m, 512)
    assert np.allclose(out[:, 0], 0.0) and np.allclose(out[:, 1], 0.25)
    m.set_bus_gain(1, 0.5, -50)
    _mix(m, 512)
    out = _mix(m, 512)
    assert np.allclose(out[:, 0], 0.25) and np.allclose(out[:, 1], 0.125)


def test_ramp_is_linear_over_ten_ms_across_blocks():
    m = Mixer(SR)
    _held(m, 1)
    m.set_bus_gain(1, 0.0)
    out = np.concatenate([_mix(m, 256), _mix(m, 256)])
    left = out[:, 0]
    expected = 0.5 * (1.0 - np.minimum(np.arange(1, 513), RAMP) / RAMP)
    assert np.allclose(left, expected, atol=1e-5)
    assert left[RAMP - 1] == 0.0 and not left[RAMP:].any()          # exact au bout
    assert np.all(np.diff(left[:RAMP]) < 0)


def test_ramp_length_follows_the_samplerate():
    m = Mixer(48000)
    m.set_bus(0)
    m.play(SdSound(np.full((48000, 2), 0.5, np.float32), 48000), 1.0, 0, bus=0)
    m.set_bus_gain(0, 0.0)
    out = np.zeros((1024, 2), np.float32)
    m.mix(out)
    assert out[478, 0] > 0 and not out[480:].any()                  # 480 échantillons


def test_new_target_during_a_ramp_starts_from_where_it_is():
    m = Mixer(SR)
    _held(m, 1)
    m.set_bus_gain(1, 0.0)
    first = _mix(m, 200)[:, 0]
    m.set_bus_gain(1, 1.0)
    second = _mix(m, 600)[:, 0]
    jump = abs(second[0] - first[-1])
    assert jump < 0.5 / RAMP * 2                                    # pas de saut
    assert np.allclose(second[RAMP:], 0.5)


def test_gain_comes_after_the_chain():
    """Chaîne qui écrête à 0,3, voix à 0,5, volume 0,5 : 0,15 (après) et
    non 0,25 (avant la chaîne)."""
    m = Mixer(SR)
    _held(m, 1)
    m.set_bus(1, chain=_Clip())
    m.set_bus_gain(1, 0.5)
    _mix(m, 512)
    assert np.allclose(_mix(m, 512), 0.15)


def test_zero_gain_silences_the_tails_too():
    """Piste muette en Post-Fader (F6) : les échos en cours se taisent."""
    m = Mixer(SR)
    m.set_bus(1, chain=effects.Chain(SR, 2))
    m.bus_chain(1).load([{"name": "delay", "params": {"time_ms": 20.0, "feedback": 80.0,
                                                       "mix": 100.0}}])
    m.play(SdSound(np.full((256, 2), 0.5, np.float32), SR), 1.0, 0, bus=1)
    _mix(m, 512)
    assert np.abs(_mix(m, 512)).max() > 0.05                        # échos qui sonnent
    m.set_bus_gain(1, 0.0)
    _mix(m, 512)
    assert not _mix(m, 4096).any()
    m.set_bus_gain(1, 1.0)
    _mix(m, 512)
    assert np.abs(_mix(m, 512)).max() > 0.0                         # la chaîne a continué


@pytest.mark.parametrize("change", ["set_bus", "add_source", "remove_source"])
def test_gain_kept_when_the_bus_changes(change):
    m = Mixer(SR)
    src = _source(0.0)
    m.add_bus_source(1, src)
    m.set_bus_gain(1, 0.25, 30)
    target = m.bus_gain(1)
    if change == "set_bus":
        m.set_bus(1, chain=_gain_chain(0), output=None)
    elif change == "add_source":
        m.add_bus_source(1, _source(0.0))
    else:
        m.remove_bus_source(1, src)
    assert m.bus_gain(1) == target
    m.remove_bus(1)
    m.set_bus(1)
    assert m.bus_gain(1) == (1.0, 1.0)                              # bus neuf : neutre


def test_gain_applies_before_the_group_bus():
    m = Mixer(SR)
    m.set_bus(9)                                                    # bus de groupe
    m.set_bus(1, output=9)
    m.set_bus(9, chain=_Clip())
    _held(m, 1)
    m.set_bus_gain(1, 0.4)                                          # 0,2 : sous l'écrêtage
    _mix(m, 512)
    assert np.allclose(_mix(m, 512), 0.2)
    m.set_bus_gain(9, 0.5)
    _mix(m, 512)
    assert np.allclose(_mix(m, 512), 0.1)


def test_master_volume_after_the_bus_gain():
    m = Mixer(SR)
    _held(m, 1)
    m.set_bus_gain(1, 0.5)
    m.set_master_volume(50)
    _mix(m, 512)
    assert np.allclose(_mix(m, 512), 0.125)


def test_other_buses_and_the_mix_untouched():
    m = Mixer(SR)
    _held(m, 1)
    _held(m, 2, 0.25)
    m.play(SdSound(np.full((2 * SR, 2), 0.125, np.float32), SR), 1.0, 0, bus=None)
    m.live_bus = None
    m.set_bus_gain(1, 0.0)
    _mix(m, 512)
    assert np.allclose(_mix(m, 512), 0.375)                         # bus 2 + mix
