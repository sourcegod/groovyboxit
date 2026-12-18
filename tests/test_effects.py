#python3
"""
    File: tests/test_effects.py
    Paquet autonome effects — effets en temps réel (Phase 9 étape 11c1,
    tests de 11b1, docs/DESIGN.md § Phase 9 étape 11a, E2, E3) :
    - autonomie : chaque effet n'importe que numpy et math, le paquet rien
      de l'appli ; seul __main__.py lit et écrit les fichiers ; signature C ;
    - registre, description des paramètres (plages du plan), check_params ;
    - EffectType, register / unregister (effets externes) ;
    - briques _dsp : dB, rampe, passe-bas à un pôle (égal à la boucle) ;
    - Amplifier, Simple Delay, Distortion, Chorus : comportement, sur place,
      indépendance de la taille des blocs, set_param, reset ;
    - Chain : insert (fondu d'entrée), load / describe, remove, set_param,
      bypass d'un effet et de la chaîne (fondus), effets inconnus muets,
      effets externes (rouverts sans set_param / reset, close) ;
    - ligne de commande python3 -m effects.
    Date: Wed, 02/12/2026
    Author: Coolbrother
"""
import ast
import math
import os

import numpy as np
import pytest
import soundfile as sf

import effects
from effects import _dsp, amplifier, chorus, delay, distortion
from effects import __main__ as cli

PKG = os.path.join(os.path.dirname(__file__), "..", "src", "effects")
SR = 44100
EFFECT_FILES = ("amplifier.py", "delay.py", "distortion.py", "chorus.py")
MODULES = (amplifier, delay, distortion, chorus)
FADE = int(SR * effects.FADE_MS / 1000)


def _imports(name):
    """Racines importées par un fichier du paquet ; "." pour un import relatif."""
    tree = ast.parse(open(os.path.join(PKG, name), encoding="utf-8").read())
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            roots.add("." if node.level else node.module.split(".")[0])
    return roots


def _stereo(n=2000, amp=0.5, seed=1):
    rng = np.random.default_rng(seed)
    return (amp * rng.uniform(-1, 1, (n, 2))).astype(np.float32)


def _run(module, data, params=None, block=256, sr=SR):
    """Effet appliqué bloc par bloc à une copie de data."""
    params = effects.check_params(module.NAME, params)
    state = module.open(sr, data.shape[1], params)
    out = np.empty_like(data)
    for s in range(0, len(data), block):
        module.process(state, data[s:s + block], out[s:s + block])
    return out


def _chain_run(chain, data, block=256):
    out = data.copy()
    for s in range(0, len(out), block):
        chain.process(out[s:s + block])
    return out


@pytest.fixture
def registry():
    """Registre remis comme avant après un test qui y ajoute des effets."""
    saved = dict(effects._REGISTRY)
    yield effects
    effects._REGISTRY.clear()
    effects._REGISTRY.update(saved)


# ----------------------------------------------------------------------
# Autonomie
# ----------------------------------------------------------------------

@pytest.mark.parametrize("name", EFFECT_FILES)
def test_each_effect_file_imports_only_numpy_math_and_the_package(name):
    assert _imports(name) <= {"numpy", "math", "."}
    assert "numpy" in _imports(name)


def test_package_imports_nothing_from_the_app():
    assert _imports("__init__.py") <= {"numpy", "."}
    assert _imports("_params.py") <= {"math"}
    assert _imports("_dsp.py") <= {"math", "numpy"}
    assert _imports("__main__.py") <= {"argparse", "sys", "numpy", "effects", "soundfile"}
    files = {n for n in os.listdir(PKG) if n.endswith(".py")}
    assert files == set(EFFECT_FILES) | {"__init__.py", "__main__.py", "_dsp.py", "_params.py"}


@pytest.mark.parametrize("module", MODULES)
def test_each_effect_documents_its_c_signature(module):
    assert "Signature C" in module.__doc__
    assert "%s_process(" % module.NAME in module.__doc__


def test_package_documents_the_c_effect_type():
    assert "typedef struct" in effects.__doc__
    assert "EffectType" in effects.__doc__


# ----------------------------------------------------------------------
# Registre et description des paramètres
# ----------------------------------------------------------------------

def test_names_in_menu_order():
    assert effects.names() == ["amplifier", "delay", "distortion", "chorus"]
    assert effects.names("audio") == effects.names()
    assert effects.names("midi") == []


def test_labels():
    assert [effects.label_of(n) for n in effects.names()] == \
        ["Amplifier", "Simple Delay", "Distortion", "Chorus"]


def test_get_unknown_raises_key_error():
    with pytest.raises(KeyError):
        effects.get("reverb")


def test_params_of_is_a_copy():
    p = effects.params_of("delay")
    p[0]["max"] = 1
    assert effects.params_of("delay")[0]["max"] == 2000.0


@pytest.mark.parametrize("module", MODULES)
def test_params_well_formed(module):
    assert module.KIND == "audio"
    names = [p["name"] for p in module.PARAMS]
    assert len(names) == len(set(names))
    for p in module.PARAMS:
        assert p["label"]
        if p["type"] == "choice":
            assert p["default"] in p["choices"]
            assert len(p["labels"]) == len(p["choices"])
        else:
            assert p["type"] in ("float", "int")
            assert p["min"] <= p["default"] <= p["max"]
            assert p["step"] > 0


PLAN = {
    ("amplifier", "db"): (-60.0, 24.0, 0.0),
    ("delay", "time_ms"): (1.0, 2000.0, 350.0),
    ("delay", "feedback"): (0.0, 95.0, 35.0),
    ("delay", "mix"): (0.0, 100.0, 30.0),
    ("distortion", "drive_db"): (0.0, 40.0, 12.0),
    ("distortion", "tone_hz"): (500.0, 20000.0, 8000.0),
    ("distortion", "level_db"): (-40.0, 6.0, -6.0),
    ("distortion", "mix"): (0.0, 100.0, 100.0),
    ("chorus", "rate_hz"): (0.05, 5.0, 0.8),
    ("chorus", "depth_ms"): (0.0, 10.0, 3.0),
    ("chorus", "delay_ms"): (5.0, 30.0, 12.0),
    ("chorus", "mix"): (0.0, 100.0, 50.0),
}


@pytest.mark.parametrize("key", sorted(PLAN))
def test_ranges_of_the_plan(key):
    name, param = key
    p = {d["name"]: d for d in effects.params_of(name)}[param]
    assert (p["min"], p["max"], p["default"]) == PLAN[key]


def test_distortion_shape_choices():
    p = effects.params_of("distortion")[0]
    assert (p["name"], p["choices"], p["default"]) == ("shape", ["soft", "hard"], "soft")


def test_defaults():
    assert effects.defaults("delay") == {"time_ms": 350.0, "feedback": 35.0, "mix": 30.0}


def test_check_params_fills_defaults_and_converts():
    assert effects.check_params("delay", {"time_ms": "120"}) == \
        {"time_ms": 120.0, "feedback": 35.0, "mix": 30.0}


@pytest.mark.parametrize("params", [
    {"time_ms": 0.5}, {"time_ms": 2001}, {"time_ms": float("nan")},
    {"time_ms": float("inf")}, {"time_ms": "vite"}, {"tempo": 1},
])
def test_check_params_refuses(params):
    with pytest.raises(ValueError):
        effects.check_params("delay", params)


def test_check_params_choice():
    assert effects.check_params("distortion", {"shape": "hard"})["shape"] == "hard"
    with pytest.raises(ValueError):
        effects.check_params("distortion", {"shape": "fuzz"})


def test_check_value_int_and_unknown_type():
    from effects._params import check_value
    assert check_value("x", {"name": "n", "type": "int", "min": 0, "max": 9}, "3") == 3
    with pytest.raises(ValueError):
        check_value("x", {"name": "n", "type": "bool"}, True)


# ----------------------------------------------------------------------
# EffectType, effets externes
# ----------------------------------------------------------------------

def _external(name="ext", log=None, **kw):
    log = log if log is not None else []

    def _open(sr, ch, params):
        log.append(("open", dict(params)))
        return {"gain": params.get("g", 1.0)}

    def _process(st, inp, out):
        np.multiply(inp, st["gain"], out=out)

    params = [{"name": "g", "label": "G", "type": "float", "min": 0.0, "max": 4.0,
               "step": 0.1, "default": 2.0}]
    return effects.EffectType(name, "Externe", "audio", params, _open, _process, **kw), log


def test_effect_type_refuses_unknown_kind():
    with pytest.raises(ValueError):
        effects.EffectType("x", "X", "video", [], lambda *a: None, lambda *a: None)


def test_effect_type_refuses_non_callables():
    with pytest.raises(ValueError):
        effects.EffectType("x", "X", "audio", [], None, lambda *a: None)
    with pytest.raises(ValueError):
        effects.EffectType("x", "X", "audio", [], lambda *a: None, "process")


def test_effect_type_copies_params():
    params = [{"name": "a", "label": "A", "type": "float", "min": 0, "max": 1,
               "step": 0.1, "default": 0}]
    t = effects.EffectType("x", "X", "audio", params, lambda *a: None, lambda *a: None)
    params[0]["max"] = 9
    assert t.params[0]["max"] == 1


def test_from_module_takes_the_five_functions():
    t = effects.EffectType.from_module(delay)
    assert (t.name, t.label, t.kind) == ("delay", "Simple Delay", "audio")
    assert (t.open, t.process, t.set_param, t.reset, t.close) == \
        (delay.open, delay.process, delay.set_param, delay.reset, delay.close)


def test_register_external_effect(registry):
    t, _log = _external()
    effects.register(t)
    assert effects.names()[-1] == "ext"
    assert effects.label_of("ext") == "Externe"
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "ext"}])
    block = np.ones((8, 2), np.float32)
    chain.process(block)
    assert np.allclose(block, 2.0)


def test_register_refuses_a_taken_name_unless_replace(registry):
    t, _log = _external(name="delay")
    with pytest.raises(ValueError):
        effects.register(t)
    effects.register(t, replace=True)
    assert effects.label_of("delay") == "Externe"


def test_register_refuses_other_objects(registry):
    with pytest.raises(ValueError):
        effects.register(delay)


def test_unregister(registry):
    t, _log = _external()
    effects.register(t)
    effects.unregister("ext")
    effects.unregister("ext")                       # absent : rien
    assert "ext" not in effects.names()


def test_midi_kind_listed_apart(registry):
    effects.register(effects.EffectType("transpose", "Transposer", "midi", [],
                                        lambda *a: None, lambda *a: None))
    assert effects.names("midi") == ["transpose"]
    assert "transpose" not in effects.names("audio")


# ----------------------------------------------------------------------
# Briques _dsp
# ----------------------------------------------------------------------

def test_db_to_factor():
    assert _dsp.db_to_factor(0) == 1.0
    assert _dsp.db_to_factor(20) == pytest.approx(10.0)
    assert _dsp.db_to_factor(-6) == pytest.approx(0.501, abs=1e-3)


def test_ramp_constant_is_a_scalar():
    g = _dsp.ramp(0.5, 0.5, 64)
    assert np.ndim(g) == 0 and g == pytest.approx(0.5)


def test_ramp_reaches_target_on_last_sample():
    g = _dsp.ramp(0.0, 1.0, 4)
    assert g.shape == (4, 1)
    assert np.allclose(g[:, 0], [0.25, 0.5, 0.75, 1.0])


def _one_pole_loop(x, a):
    z = np.zeros(x.shape[1])
    y = np.empty_like(x)
    for n in range(len(x)):
        z += a * (x[n] - z)
        y[n] = z
    return y


@pytest.mark.parametrize("cutoff", [500.0, 3000.0, 8000.0, 20000.0])
def test_one_pole_equals_the_sample_loop(cutoff):
    x = _stereo(1500)
    a = _dsp.one_pole_coef(cutoff, SR)
    z = np.zeros(2)
    y = _dsp.one_pole(x, a, z)
    ref = _one_pole_loop(x.astype(np.float64), a)
    assert np.max(np.abs(y - ref)) < 1e-5
    assert np.allclose(z, ref[-1], atol=1e-5)


def test_one_pole_continues_across_blocks():
    x = _stereo(1000)
    a = _dsp.one_pole_coef(1000, SR)
    whole = _dsp.one_pole(x, a, np.zeros(2))
    z = np.zeros(2)
    halves = np.concatenate([_dsp.one_pole(x[:333], a, z), _dsp.one_pole(x[333:], a, z)])
    assert np.allclose(whole, halves, atol=1e-6)


def test_one_pole_coef_bounded_and_dc_passes():
    assert _dsp.one_pole_coef(30000, SR) == _dsp.one_pole_coef(0.45 * SR, SR)
    y = _dsp.one_pole(np.ones((5000, 1), np.float32), _dsp.one_pole_coef(500, SR), np.zeros(1))
    assert y[-1, 0] == pytest.approx(1.0, abs=1e-4)


# ----------------------------------------------------------------------
# Amplifier
# ----------------------------------------------------------------------

def test_amplifier_zero_db_is_identity():
    x = _stereo()
    assert np.array_equal(_run(amplifier, x), x)


def test_amplifier_gain():
    x = _stereo()
    assert np.allclose(_run(amplifier, x, {"db": 6.0}), x * _dsp.db_to_factor(6), atol=1e-6)


def test_amplifier_change_is_ramped_over_one_block():
    st = amplifier.open(SR, 1, {"db": 0.0})
    amplifier.set_param(st, "db", -60.0)
    x = np.ones((100, 1), np.float32)
    out = np.empty_like(x)
    amplifier.process(st, x, out)
    assert out[0, 0] > 0.9 and out[-1, 0] == pytest.approx(0.001, abs=1e-6)
    assert np.all(np.diff(out[:, 0]) < 0)
    amplifier.process(st, x, out)
    assert np.allclose(out, 0.001, atol=1e-6)


def test_amplifier_in_place_and_reset():
    st = amplifier.open(SR, 2, {"db": 20.0})
    x = np.ones((10, 2), np.float32)
    amplifier.process(st, x, x)
    assert np.allclose(x, 10.0)
    amplifier.set_param(st, "db", 0.0)
    amplifier.reset(st)                              # plus de rampe
    y = np.ones((10, 2), np.float32)
    amplifier.process(st, y, y)
    assert np.allclose(y, 1.0)


# ----------------------------------------------------------------------
# Simple Delay
# ----------------------------------------------------------------------

def _impulse(n, channels=2):
    x = np.zeros((n, channels), np.float32)
    x[0] = 1.0
    return x


def test_delay_echoes_fade_by_the_feedback():
    out = _run(delay, _impulse(2000), {"time_ms": 10, "feedback": 50, "mix": 50})
    taps = np.nonzero(out[:, 0])[0]
    assert list(taps[:4]) == [0, 441, 882, 1323]
    assert np.allclose(out[taps[:4], 0], [0.5, 0.5, 0.25, 0.125])
    assert np.array_equal(out[:, 0], out[:, 1])


def test_delay_mix_zero_is_identity():
    x = _stereo()
    assert np.allclose(_run(delay, x, {"mix": 0}), x)


def test_delay_mix_full_feedback_zero_is_a_pure_delay():
    x = _stereo(3000)
    out = _run(delay, x, {"time_ms": 20, "feedback": 0, "mix": 100})
    d = 882
    assert np.allclose(out[:d], 0)
    assert np.allclose(out[d:], x[:-d])


@pytest.mark.parametrize("block", [1, 37, 256, 4096])
def test_delay_independent_of_block_size(block):
    x = _stereo(5000)
    params = {"time_ms": 3, "feedback": 70, "mix": 40}
    assert np.allclose(_run(delay, x, params, block=block), _run(delay, x, params, block=5000),
                       atol=1e-6)


def test_delay_in_place_equals_separate_output():
    x = _stereo(3000)
    params = effects.check_params("delay", {"time_ms": 2})
    st = delay.open(SR, 2, params)
    y = x.copy()
    for s in range(0, len(y), 256):
        delay.process(st, y[s:s + 256], y[s:s + 256])
    assert np.allclose(y, _run(delay, x, {"time_ms": 2}))


def test_delay_time_change_and_reset():
    st = delay.open(SR, 1, effects.check_params("delay", {"feedback": 0, "mix": 100}))
    delay.set_param(st, "time_ms", 1)
    assert st.delay == 44
    delay.set_param(st, "time_ms", 2000)
    assert st.delay == st.cap - 1
    x = _impulse(10, 1)
    delay.process(st, x, np.empty_like(x))
    delay.reset(st)
    assert not st.buf.any() and st.pos == 0


def test_delay_buffer_allocated_at_open():
    st = delay.open(SR, 2, effects.defaults("delay"))
    assert st.buf.shape == (int(SR * 2.0) + 1, 2)


# ----------------------------------------------------------------------
# Distortion
# ----------------------------------------------------------------------

def _dc(n=6000, value=0.5, channels=2):
    return np.full((n, channels), value, np.float32)


def test_distortion_hard_clips_to_the_level():
    out = _run(distortion, _dc(), {"shape": "hard", "drive_db": 20, "level_db": 0,
                                   "tone_hz": 20000})
    assert out[-1, 0] == pytest.approx(1.0, abs=1e-4)


def test_distortion_soft_is_tanh():
    out = _run(distortion, _dc(value=0.1), {"drive_db": 0, "level_db": 0, "tone_hz": 20000})
    assert out[-1, 0] == pytest.approx(math.tanh(0.1), abs=1e-4)


def test_distortion_soft_and_hard_differ():
    x = _stereo(3000, amp=0.4)
    soft = _run(distortion, x, {"shape": "soft", "drive_db": 6})
    hard = _run(distortion, x, {"shape": "hard", "drive_db": 6})
    assert not np.allclose(soft, hard)


def test_distortion_output_bounded_by_the_level():
    x = _stereo(5000, amp=1.0)
    out = _run(distortion, x, {"drive_db": 40, "level_db": -6})
    assert np.max(np.abs(out)) <= _dsp.db_to_factor(-6) + 1e-5


def test_distortion_mix_zero_is_identity():
    x = _stereo()
    assert np.allclose(_run(distortion, x, {"mix": 0}), x)


def test_distortion_tone_softens_highs():
    x = _stereo(5000, amp=0.05)
    dark = _run(distortion, x, {"drive_db": 0, "level_db": 0, "tone_hz": 500})
    bright = _run(distortion, x, {"drive_db": 0, "level_db": 0, "tone_hz": 20000})
    assert np.std(np.diff(dark[:, 0])) < 0.5 * np.std(np.diff(bright[:, 0]))


@pytest.mark.parametrize("block", [1, 64, 300])
def test_distortion_independent_of_block_size(block):
    x = _stereo(2000)
    assert np.allclose(_run(distortion, x, block=block), _run(distortion, x, block=2000),
                       atol=1e-5)


def test_distortion_drive_change_is_ramped_and_reset_clears_the_filter():
    st = distortion.open(SR, 1, effects.check_params("distortion", {"tone_hz": 20000,
                                                                    "level_db": 0}))
    x = _dc(200, 0.01, 1)
    out = np.empty_like(x)
    distortion.process(st, x, out)
    distortion.set_param(st, "drive_db", 40)
    distortion.process(st, x, out)
    assert out[5, 0] < 0.2 < out[-1, 0]
    distortion.reset(st)
    assert not st.z.any()


# ----------------------------------------------------------------------
# Chorus
# ----------------------------------------------------------------------

def test_chorus_mix_zero_is_identity():
    x = _stereo()
    assert np.allclose(_run(chorus, x, {"mix": 0}), x)


def test_chorus_depth_zero_is_a_pure_delay_of_the_base():
    out = _run(chorus, _impulse(1000), {"depth_ms": 0, "delay_ms": 5, "mix": 100}, sr=48000)
    assert np.nonzero(out[:, 0])[0].tolist() == [240]
    assert out[240, 0] == pytest.approx(1.0)


def test_chorus_reads_between_two_samples():
    out = _run(chorus, _impulse(1000), {"depth_ms": 0, "delay_ms": 5, "mix": 100})
    assert np.nonzero(out[:, 0])[0].tolist() == [220, 221]       # 5 ms = 220,5 échantillons
    assert np.allclose(out[220:222, 0], [0.5, 0.5])


def test_chorus_keeps_a_constant_signal():
    out = _run(chorus, _dc(8000), {"mix": 100})
    assert np.allclose(out[3000:], 0.5, atol=1e-6)


def test_chorus_left_and_right_differ_by_the_lfo():
    x = _stereo(6000)
    x[:, 1] = x[:, 0]
    out = _run(chorus, x, {"mix": 100, "depth_ms": 8})
    assert not np.allclose(out[:, 0], out[:, 1])


def test_chorus_mono():
    x = _stereo(3000)[:, :1].copy()
    out = _run(chorus, x)
    assert out.shape == x.shape and np.isfinite(out).all()


@pytest.mark.parametrize("block", [1, 100, 9000])
def test_chorus_independent_of_block_size(block):
    # blocs de 1 : 3000 échantillons suffisent (Phase 9 étape 20b1 : 9000
    # appels de process prenaient ≈ 0,45 s)
    x = _stereo(3000 if block == 1 else 9000)
    assert np.allclose(_run(chorus, x, block=block), _run(chorus, x, block=256), atol=1e-5)


def test_chorus_delay_stays_between_base_and_base_plus_depth():
    st = chorus.open(SR, 2, effects.check_params("chorus", {"delay_ms": 5, "depth_ms": 10}))
    assert st.base == pytest.approx(220.5) and st.depth == pytest.approx(441.0)
    assert st.cap > st.base + st.depth + chorus.CHUNK


def test_chorus_reset():
    st = chorus.open(SR, 2, effects.defaults("chorus"))
    x = _stereo(500)
    chorus.process(st, x, np.empty_like(x))
    chorus.reset(st)
    assert not st.buf.any() and st.pos == 0 and st.phase == 0.0


# ----------------------------------------------------------------------
# Chain
# ----------------------------------------------------------------------

def test_empty_chain_changes_nothing():
    chain = effects.Chain(SR, 2)
    x = _stereo()
    assert np.array_equal(_chain_run(chain, x), x)
    assert len(chain) == 0 and chain.silent()


def test_insert_positions_and_names():
    chain = effects.Chain(SR, 2)
    assert chain.insert("delay") == 0
    assert chain.insert("chorus") == 1
    assert chain.insert("amplifier", index=0) == 0
    assert chain.insert("distortion", index=99) == 3
    assert chain.names() == ["amplifier", "delay", "chorus", "distortion"]


def test_insert_unknown_raises_and_bad_params_refused():
    chain = effects.Chain(SR, 2)
    with pytest.raises(KeyError):
        chain.insert("reverb")
    with pytest.raises(ValueError):
        chain.insert("delay", {"time_ms": 0})
    assert len(chain) == 0


def test_insert_fades_in_over_ten_ms():
    chain = effects.Chain(SR, 1)
    chain.insert("amplifier", {"db": -60})
    out = _chain_run(chain, np.ones((2 * FADE, 1), np.float32))
    assert out[0, 0] > 0.99
    assert out[FADE + 5, 0] == pytest.approx(0.001, abs=1e-5)


def test_load_has_no_fade_and_describe_round_trips():
    chain = effects.Chain(SR, 1)
    desc = [{"name": "amplifier", "params": {"db": -60.0}, "bypass": False},
            {"name": "delay", "params": {"time_ms": 100.0, "feedback": 0.0, "mix": 0.0},
             "bypass": True}]
    chain.load(desc)
    assert chain.describe() == desc
    out = _chain_run(chain, np.ones((10, 1), np.float32))
    assert np.allclose(out, 0.001, atol=1e-6)


def test_load_fills_defaults():
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "delay"}])
    assert chain.describe() == [{"name": "delay", "params": effects.defaults("delay"),
                                 "bypass": False}]


def test_load_refused_leaves_the_chain_unchanged():
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "chorus"}])
    with pytest.raises(ValueError):
        chain.load([{"name": "amplifier"}, {"name": "delay", "params": {"mix": 300}}])
    assert chain.names() == ["chorus"]


def test_remove_returns_the_description():
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "amplifier", "params": {"db": 3}}, {"name": "delay"}])
    assert chain.remove(0) == {"name": "amplifier", "params": {"db": 3.0}, "bypass": False}
    assert chain.names() == ["delay"]


def test_set_param_checks_applies_and_returns():
    chain = effects.Chain(SR, 1)
    chain.load([{"name": "amplifier"}])
    assert chain.set_param(0, "db", "20") == 20.0
    assert chain.params(0) == {"db": 20.0}
    _chain_run(chain, np.ones((10, 1), np.float32))          # rampe passée
    out = _chain_run(chain, np.ones((10, 1), np.float32))
    assert np.allclose(out, 10.0)
    with pytest.raises(ValueError):
        chain.set_param(0, "db", 99)
    with pytest.raises(ValueError):
        chain.set_param(0, "volume", 1)
    assert chain.params(0) == {"db": 20.0}


def test_params_returns_a_copy():
    chain = effects.Chain(SR, 1)
    chain.load([{"name": "amplifier"}])
    chain.params(0)["db"] = 9
    assert chain.params(0) == {"db": 0.0}


def test_series_order_matters():
    x = _stereo(2000, amp=0.3)
    a = effects.Chain(SR, 2)
    a.load([{"name": "amplifier", "params": {"db": 12}}, {"name": "distortion"}])
    b = effects.Chain(SR, 2)
    b.load([{"name": "distortion"}, {"name": "amplifier", "params": {"db": 12}}])
    assert not np.allclose(_chain_run(a, x), _chain_run(b, x))


def test_chain_equals_the_effects_one_after_the_other():
    x = _stereo(3000)
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "distortion"}, {"name": "delay", "params": {"time_ms": 5}}])
    expected = _run(delay, _run(distortion, x), {"time_ms": 5})
    assert np.allclose(_chain_run(chain, x), expected, atol=1e-5)


def test_effect_bypass_fades_to_the_dry_signal():
    chain = effects.Chain(SR, 1)
    chain.load([{"name": "amplifier", "params": {"db": -60}}])
    chain.set_effect_bypass(0, True)
    assert chain.effect_bypass(0)
    out = _chain_run(chain, np.ones((2 * FADE, 1), np.float32))
    assert out[0, 0] < 0.01
    assert np.allclose(out[FADE + 1:], 1.0)
    assert chain.describe()[0]["bypass"] is True


def test_bypassed_effect_not_processed():
    chain = effects.Chain(SR, 1)
    chain.load([{"name": "delay", "bypass": True}])
    st = chain._slots[0].state
    x = _stereo(100)[:, :1].copy()
    chain.process(x)
    assert st.pos == 0


def test_effect_back_from_full_bypass_starts_empty():
    chain = effects.Chain(SR, 1)
    chain.load([{"name": "delay", "params": {"time_ms": 100, "mix": 100}}])
    _chain_run(chain, np.ones((1000, 1), np.float32))
    chain.set_effect_bypass(0, True)
    _chain_run(chain, np.ones((2 * FADE, 1), np.float32))
    chain.set_effect_bypass(0, False)
    assert not chain._slots[0].state.buf.any()


def test_chain_bypass_fades_and_silent():
    chain = effects.Chain(SR, 1)
    chain.load([{"name": "amplifier", "params": {"db": -60}}])
    assert not chain.silent()
    chain.set_bypass(True)
    assert chain.bypass
    out = _chain_run(chain, np.ones((2 * FADE, 1), np.float32))
    assert out[0, 0] < 0.01 and np.allclose(out[FADE + 1:], 1.0)
    assert chain.silent()
    chain.set_bypass(False)
    out = _chain_run(chain, np.ones((2 * FADE, 1), np.float32))
    assert out[0, 0] > 0.99 and np.allclose(out[FADE + 1:], 0.001, atol=1e-5)


def test_chain_back_from_full_bypass_resets_memories():
    chain = effects.Chain(SR, 1)
    chain.load([{"name": "delay"}])
    _chain_run(chain, np.ones((1000, 1), np.float32))
    chain.set_bypass(True)
    _chain_run(chain, np.ones((2 * FADE, 1), np.float32))
    chain.set_bypass(False)
    assert not chain._slots[0].state.buf.any()


def test_unknown_effect_kept_silent_and_frozen():
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "reverb", "params": {"size": 3}}, {"name": "amplifier",
                                                           "params": {"db": 20}}])
    assert chain.missing() == ["reverb"]
    assert chain.describe()[0] == {"name": "reverb", "params": {"size": 3}, "bypass": False}
    out = _chain_run(chain, np.ones((4, 2), np.float32))
    assert np.allclose(out, 10.0)
    with pytest.raises(ValueError):
        chain.set_param(0, "size", 4)
    chain.set_effect_bypass(0, True)                 # permis, sans effet audible


def test_reset_clears_all_memories():
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "delay"}, {"name": "chorus"}, {"name": "distortion"}])
    _chain_run(chain, _stereo(3000))
    chain.reset()
    assert not chain._slots[0].state.buf.any()
    assert not chain._slots[1].state.buf.any()
    assert not chain._slots[2].state.z.any()


def test_long_block_grows_the_scratch_buffers():
    chain = effects.Chain(SR, 2)
    chain.insert("chorus")                            # fondu : tampons de travail
    x = _stereo(5000)
    out = x.copy()
    chain.process(out)
    assert len(chain._dry2) >= 5000 and np.isfinite(out).all()


def test_external_without_set_param_or_reset_is_reopened(registry):
    t, log = _external()
    effects.register(t)
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "ext"}])
    chain.set_param(0, "g", 3.0)
    chain.reset()
    assert log == [("open", {"g": 2.0}), ("open", {"g": 3.0}), ("open", {"g": 3.0})]
    block = np.ones((4, 2), np.float32)
    chain.process(block)
    assert np.allclose(block, 3.0)


def test_external_set_param_reset_close_called(registry):
    calls = []
    t, _log = _external(set_param=lambda st, n, v: calls.append(("set", n, v)),
                        reset=lambda st: calls.append("reset"),
                        close=lambda st: calls.append("close"))
    effects.register(t)
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "ext"}, {"name": "ext"}])
    chain.set_param(1, "g", 1.5)
    chain.reset()
    chain.remove(0)
    chain.close()
    assert calls == [("set", "g", 1.5), "reset", "reset", "close", "close"]
    assert len(chain) == 0


def test_load_closes_the_old_effects(registry):
    closed = []
    t, _log = _external(close=lambda st: closed.append(st))
    effects.register(t)
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "ext"}])
    chain.load([{"name": "delay"}])
    assert len(closed) == 1


# ----------------------------------------------------------------------
# Ligne de commande
# ----------------------------------------------------------------------

@pytest.fixture
def wav(tmp_path):
    path = tmp_path / "entree.wav"
    sf.write(str(path), _stereo(4410), SR, subtype="FLOAT")
    return path


def test_cli_list(capsys):
    assert cli.main(["--list"]) == 0
    text = capsys.readouterr().out
    for name in effects.names():
        assert name in text
    assert "time_ms 1..2000 ms" in text and "shape {soft,hard}" in text


def test_parse_effect():
    assert cli.parse_effect("delay:time_ms=300, mix=40") == \
        ("delay", {"time_ms": "300", "mix": "40"})
    assert cli.parse_effect("chorus") == ("chorus", {})
    with pytest.raises(ValueError):
        cli.parse_effect("reverb")
    with pytest.raises(ValueError):
        cli.parse_effect("delay:time_ms")


def test_cli_chain_writes_float_wav(wav, tmp_path, capsys):
    out = tmp_path / "sortie.wav"
    assert cli.main([str(wav), str(out), "distortion:shape=hard", "delay:time_ms=20",
                     "--tail", "0.5"]) == 0
    data, sr = sf.read(str(out), dtype="float32", always_2d=True)
    assert sf.info(str(out)).subtype == "FLOAT"
    assert sr == SR and data.shape == (4410 + SR // 2, 2)
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "distortion", "params": {"shape": "hard"}},
                {"name": "delay", "params": {"time_ms": 20.0}}])
    src = np.concatenate([_stereo(4410), np.zeros((SR // 2, 2), np.float32)])
    assert np.allclose(data, cli.run_chain(chain, src), atol=1e-6)
    assert "Distortion → Simple Delay" in capsys.readouterr().out


def test_cli_mono_stays_mono(tmp_path):
    src, out = tmp_path / "m.wav", tmp_path / "o.wav"
    sf.write(str(src), _stereo(1000)[:, 0], SR)
    assert cli.main([str(src), str(out), "chorus"]) == 0
    assert sf.info(str(out)).channels == 1


@pytest.mark.parametrize("effect", ["reverb", "delay:time_ms=5000", "delay:tempo=3",
                                    "delay:time_ms"])
def test_cli_errors_return_one(wav, tmp_path, effect, capsys):
    assert cli.main([str(wav), str(tmp_path / "o.wav"), effect]) == 1
    assert capsys.readouterr().err
    assert not (tmp_path / "o.wav").exists()


def test_run_chain_does_not_touch_its_input():
    x = _stereo(1000)
    keep = x.copy()
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "amplifier", "params": {"db": 6}}])
    cli.run_chain(chain, x, block=100)
    assert np.array_equal(x, keep)


# ----------------------------------------------------------------------
# check_value (Phase 9 étape 11i1, tests de 11h1)
# ----------------------------------------------------------------------

def test_check_value_one_param():
    assert effects.check_value("delay", "time_ms", "120") == 120.0
    assert effects.check_value("distortion", "shape", "hard") == "hard"
    for name, param, value in (("delay", "time_ms", 5000), ("delay", "tempo", 1),
                               ("distortion", "shape", "fuzz"), ("delay", "mix", "x")):
        with pytest.raises(ValueError):
            effects.check_value(name, param, value)
    with pytest.raises(KeyError):
        effects.check_value("reverb", "size", 1)
    assert "check_value" in effects.__all__


# ----------------------------------------------------------------------
# Chaîne remplacée pendant un bloc (Phase 9 étape 23i4, tests de 23i3 ; course trouvée au
# niveau Avancé : AttributeError dans amplifier.process au callback audio)
# ----------------------------------------------------------------------

def _replacing_effect(chain, desc):
    """Effet externe dont process remplace toute la chaîne (comme le fil de
    l'interface : track_effects.sync_chain → chain.load) au milieu d'un bloc
    que le fil audio traite."""
    def _process(st, inp, out):
        if not st["done"]:
            st["done"] = True
            chain.load(desc)
        out[:] = inp
    return effects.EffectType("remplace", "Remplace", "audio", [],
                              lambda sr, ch, p: {"done": False}, _process)


@pytest.mark.parametrize("fading", [False, True])
def test_chain_replaced_during_a_block_skips_closed_effects(fading):
    chain = effects.Chain(SR, 1)
    effects.register(_replacing_effect(chain, [{"name": "amplifier", "params": {"db": 6.0}}]),
                     replace=True)
    try:
        chain.load([{"name": "remplace"}, {"name": "amplifier", "params": {"db": -6.0}}])
        if fading:
            chain.set_effect_bypass(1, True)               # fondu en cours sur l'Amplifier
        old_amp = chain._slots[1]
        x = np.ones((64, 1), np.float32)
        chain.process(x)                                   # sans AttributeError
        assert old_amp.state is None                       # fermé par load
        assert np.allclose(x, 1.0)                         # effet fermé : sauté pour ce bloc
        assert chain.names() == ["amplifier"]
        y = np.ones((64, 1), np.float32)
        chain.process(y)                                   # bloc suivant : la nouvelle chaîne
        assert np.allclose(y, 10 ** (6 / 20), atol=1e-4)
    finally:
        effects.unregister("remplace")
