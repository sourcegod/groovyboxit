#python3
"""
    File: tests/test_process.py
    Paquet autonome process — traitements audio du menu Traitement > Audio
    (Phase 9 étape 6c1, tests de 6b1, docs/DESIGN.md § Phase 9 étape 6a) :
    - autonomie : chaque traitement n'importe que numpy, le paquet rien de
      l'appli ; seul __main__.py lit et écrit les fichiers (soundfile) ;
    - registre : names, get, label_of, params_of, defaults ; description
      des paramètres bien formée ;
    - check_params et run : défauts, bornes, choix, paramètre inconnu,
      données jamais modifiées, float32, formes acceptées ;
    - gain (+3 dB, −3 dB), normalize, fade (6 types), reverse ;
    - ligne de commande python3 -m process (--list, fichiers float 32 bits,
      codes de retour).
    Date: Thu, 26/11/2026
    Author: Coolbrother
"""
import ast
import os

import numpy as np
import pytest
import soundfile as sf

import process
from process import fade, gain, normalize, reverse
from process import __main__ as cli

PKG = os.path.join(os.path.dirname(__file__), "..", "src", "process")
SR = 44100
PROCESS_FILES = ("gain.py", "normalize.py", "fade.py", "reverse.py")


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


def _stereo(n=1000, amp=0.5):
    t = np.arange(n) / SR
    left = amp * np.sin(2 * np.pi * 440 * t)
    right = 0.5 * amp * np.sin(2 * np.pi * 220 * t)
    return np.stack([left, right], axis=1).astype(np.float32)


# ----------------------------------------------------------------------
# Autonomie
# ----------------------------------------------------------------------

@pytest.mark.parametrize("name", PROCESS_FILES)
def test_each_process_file_imports_only_numpy(name):
    assert _imports(name) == {"numpy"}


def test_package_imports_nothing_from_the_app():
    assert _imports("__init__.py") <= {"numpy", "."}
    assert _imports("__main__.py") <= {"argparse", "sys", "process", "soundfile"}
    files = {n for n in os.listdir(PKG) if n.endswith(".py")}
    assert files == set(PROCESS_FILES) | {"__init__.py", "__main__.py"}


@pytest.mark.parametrize("module", [gain, normalize, fade, reverse])
def test_each_process_documents_its_c_signature(module):
    assert "Signature C" in module.__doc__
    assert "%s_process(" % module.NAME in module.__doc__


# ----------------------------------------------------------------------
# Registre et description des paramètres
# ----------------------------------------------------------------------

def test_names_in_menu_order():
    assert process.names() == ["gain", "normalize", "fade", "reverse"]


def test_get_and_labels():
    assert process.get("fade") is fade
    assert [process.label_of(n) for n in process.names()] == \
        ["Gain", "Normaliser", "Fondu / Enveloppe", "Inverser"]
    with pytest.raises(KeyError):
        process.get("chorus")


def test_params_of_returns_a_copy():
    desc = process.params_of("gain")
    desc[0]["max"] = 1000.0
    desc.append({"name": "x"})
    assert gain.PARAMS[0]["max"] == 24.0
    assert len(process.params_of("gain")) == 1


def test_defaults():
    assert process.defaults("gain") == {"db": 0.0}
    assert process.defaults("normalize") == {"peak_db": -0.1}
    assert process.defaults("fade") == {"shape": "in_linear", "curve": 5.0}   # 7b1
    assert process.defaults("reverse") == {}


@pytest.mark.parametrize("name", ["gain", "normalize", "fade", "reverse"])
def test_param_descriptions_are_well_formed(name):
    for p in process.params_of(name):
        assert p["name"].isidentifier() and p["label"]
        if p["type"] == "choice":
            assert len(p["choices"]) == len(p["labels"]) == len(set(p["choices"]))
            assert p["default"] in p["choices"]
            assert all(c.isidentifier() for c in p["choices"])
        else:
            assert p["type"] in ("float", "int")
            assert p["min"] <= p["default"] <= p["max"]
            assert p["step"] > 0 and isinstance(p["unit"], str)
            assert p["unit"] or not p.get("dialog", True)          # raideur : sans unité
        assert p.get("dialog", True) in (True, False)


def test_param_ranges_of_the_plan():
    g, = gain.PARAMS
    assert (g["min"], g["max"], g["step"], g["unit"]) == (-60.0, 24.0, 0.1, "dB")
    n, = normalize.PARAMS
    assert (n["default"], n["unit"]) == (-0.1, "dBFS")


# ----------------------------------------------------------------------
# check_params et run
# ----------------------------------------------------------------------

def test_check_params_fills_defaults():
    assert process.check_params("gain") == {"db": 0.0}
    assert process.check_params("fade", {}) == {"shape": "in_linear", "curve": 5.0}
    assert process.check_params("reverse", None) == {}


def test_check_params_converts_numbers():
    out = process.check_params("gain", {"db": "3"})
    assert out == {"db": 3.0} and isinstance(out["db"], float)
    assert process.check_params("gain", {"db": 2})["db"] == 2.0


@pytest.mark.parametrize("db", [-60.0, 24.0])
def test_check_params_bounds_are_inclusive(db):
    assert process.check_params("gain", {"db": db}) == {"db": db}


@pytest.mark.parametrize("params", [
    {"db": 24.01}, {"db": -60.5}, {"db": float("nan")}, {"db": float("inf")},
    {"db": "fort"}, {"db": None}, {"gain": 3.0},
])
def test_check_params_refuses_bad_gain(params):
    with pytest.raises(ValueError):
        process.check_params("gain", params)


def test_check_params_refuses_bad_choice_and_unknown_name():
    with pytest.raises(ValueError, match="shape"):
        process.check_params("fade", {"shape": "in_cosine"})
    with pytest.raises(ValueError, match="db"):
        process.check_params("reverse", {"db": 3})
    with pytest.raises(ValueError, match="peak"):
        process.check_params("normalize", {"peak_db": 1.0})
    with pytest.raises(KeyError):
        process.check_params("chorus")


def test_check_params_int_type(monkeypatch):
    monkeypatch.setattr(gain, "PARAMS", [
        {"name": "n", "label": "N", "type": "int", "min": 1, "max": 8,
         "step": 1, "default": 2, "unit": "x"}])
    out = process.check_params("gain", {"n": "5"})
    assert out == {"n": 5} and isinstance(out["n"], int)
    with pytest.raises(ValueError):
        process.check_params("gain", {"n": 9})


def test_check_params_unknown_type(monkeypatch):
    monkeypatch.setattr(gain, "PARAMS", [
        {"name": "s", "label": "S", "type": "text", "default": "a"}])
    with pytest.raises(ValueError, match="type"):
        process.check_params("gain")


@pytest.mark.parametrize("name, params", [
    ("gain", {"db": 6.0}), ("normalize", {}), ("fade", {"shape": "out_exp"}),
    ("reverse", {}),
])
def test_run_never_modifies_data(name, params):
    data = _stereo()
    keep = data.copy()
    out = process.run(name, data, SR, params)
    assert np.array_equal(data, keep)
    assert out is not data and not np.shares_memory(out, data)
    assert out.dtype == np.float32 and out.shape == data.shape


@pytest.mark.parametrize("name", ["gain", "normalize", "fade", "reverse"])
def test_run_accepts_mono_1d_and_lists(name):
    mono = _stereo()[:, 0]
    out = process.run(name, mono, SR)
    assert out.shape == mono.shape and out.dtype == np.float32
    out = process.run(name, [0.1, -0.2, 0.3], SR)
    assert out.shape == (3,) and out.dtype == np.float32


def test_run_converts_float64_and_refuses_bad_shapes():
    out = process.run("gain", _stereo().astype(np.float64), SR, {"db": 0.0})
    assert out.dtype == np.float32
    with pytest.raises(ValueError):
        process.run("gain", np.zeros((4, 2, 2), np.float32), SR)
    with pytest.raises(ValueError):
        process.run("gain", np.float32(0.5), SR)


def test_run_checks_params():
    with pytest.raises(ValueError):
        process.run("gain", _stereo(), SR, {"db": 99})


# ----------------------------------------------------------------------
# Gain
# ----------------------------------------------------------------------

def test_gain_factor():
    assert gain.factor(0) == 1.0
    assert gain.factor(20) == pytest.approx(10.0)
    assert gain.factor(-6) == pytest.approx(0.501187, rel=1e-5)


@pytest.mark.parametrize("db", [3.0, -3.0, -60.0, 24.0, 0.0])
def test_gain_multiplies_every_sample(db):
    data = _stereo()
    out = process.run("gain", data, SR, {"db": db})
    assert np.allclose(out, data * 10 ** (db / 20), atol=1e-6)


def test_gain_does_not_clip_above_full_scale():
    out = process.run("gain", np.array([0.9, -0.9], np.float32), SR, {"db": 12.0})
    assert out[0] == pytest.approx(0.9 * 10 ** 0.6, rel=1e-6)
    assert out[1] < -1.0


def test_gain_presets_are_valid_params():
    assert gain.PRESETS == {"+3 dB": {"db": 3.0}, "−3 dB": {"db": -3.0}}
    data = _stereo()
    up = process.run("gain", data, SR, gain.PRESETS["+3 dB"])
    down = process.run("gain", up, SR, gain.PRESETS["−3 dB"])
    assert np.abs(up).max() == pytest.approx(np.abs(data).max() * 1.41254, rel=1e-4)
    assert np.allclose(down, data, atol=1e-6)


# ----------------------------------------------------------------------
# Normaliser
# ----------------------------------------------------------------------

@pytest.mark.parametrize("peak_db", [-0.1, -6.0, 0.0, -60.0])
def test_normalize_reaches_the_target_peak(peak_db):
    data = _stereo(amp=0.3)
    out = process.run("normalize", data, SR, {"peak_db": peak_db})
    assert np.abs(out).max() == pytest.approx(10 ** (peak_db / 20), rel=1e-5)
    ratio = out[data != 0] / data[data != 0]
    assert np.allclose(ratio, ratio[0], rtol=1e-5)          # un seul gain


def test_normalize_peak_over_all_channels_and_signs():
    data = np.array([[0.1, -0.25], [0.2, 0.05]], np.float32)
    assert normalize.peak(data) == pytest.approx(0.25)
    out = process.run("normalize", data, SR, {"peak_db": 0.0})
    assert out[0, 1] == pytest.approx(-1.0)
    assert out[0, 0] == pytest.approx(0.4)


def test_normalize_raises_a_loud_signal_down():
    data = np.array([2.0, -1.0], np.float32)                 # float au-dessus de 0 dBFS
    out = process.run("normalize", data, SR, {"peak_db": 0.0})
    assert np.allclose(out, [1.0, -0.5])


def test_normalize_leaves_silence_and_empty_alone():
    silence = np.zeros((100, 2), np.float32)
    out = process.run("normalize", silence, SR)
    assert np.array_equal(out, silence) and out is not silence
    empty = np.zeros((0, 2), np.float32)
    assert normalize.peak(empty) == 0.0
    assert process.run("normalize", empty, SR).shape == (0, 2)


# ----------------------------------------------------------------------
# Fondu / Enveloppe
# ----------------------------------------------------------------------

def test_fade_shapes_and_french_labels():
    assert [s for s, _ in fade.SHAPES] == ["in_linear", "out_linear", "in_exp",
                                           "out_exp", "in_invexp", "out_invexp"]
    assert dict(fade.SHAPES)["out_invexp"] == "Fade Out exponentiel inverse"
    assert dict(fade.SHAPES)["in_exp"] == "Fade In exponentiel"
    assert fade.PARAMS[0]["labels"][0] == "Fade In linéaire"


@pytest.mark.parametrize("shape", [s for s, _ in fade.SHAPES])
def test_fade_envelope_ends_and_monotony(shape):
    g = fade.envelope(shape, 1001)
    assert g.dtype == np.float32 and g.shape == (1001,)
    d = np.diff(g.astype(np.float64))
    if shape.startswith("in_"):
        assert g[0] == pytest.approx(0.0, abs=1e-7) and g[-1] == pytest.approx(1.0)
        assert np.all(d >= 0)
    else:
        assert g[0] == pytest.approx(1.0) and g[-1] == pytest.approx(0.0, abs=1e-7)
        assert np.all(d <= 0)
    assert np.all((g >= 0) & (g <= 1.0 + 1e-6))


def test_fade_curve_shapes_at_the_middle():
    mid = 500
    lin = fade.envelope("in_linear", 1001)[mid]
    exp = fade.envelope("in_exp", 1001)[mid]
    inv = fade.envelope("in_invexp", 1001)[mid]
    assert lin == pytest.approx(0.5)
    assert exp < 0.15 < 0.85 < inv                          # K = 5 : départ lent / rapide
    assert exp == pytest.approx(np.expm1(2.5) / np.expm1(5.0), rel=1e-5)
    assert inv == pytest.approx(1 - exp, rel=1e-5)          # symétriques


@pytest.mark.parametrize("kind", ["linear", "exp", "invexp"])
def test_fade_out_mirrors_fade_in(kind):
    g_in = fade.envelope("in_" + kind, 777)
    g_out = fade.envelope("out_" + kind, 777)
    assert np.allclose(g_out, g_in[::-1], atol=1e-6)


def test_fade_applies_to_every_channel():
    data = np.ones((5, 2), np.float32)
    data[:, 1] = -0.5
    out = process.run("fade", data, SR, {"shape": "in_linear"})
    assert np.allclose(out[:, 0], [0, 0.25, 0.5, 0.75, 1.0])
    assert np.allclose(out[:, 1], [0, -0.125, -0.25, -0.375, -0.5])


def test_fade_short_lengths():
    assert fade.envelope("in_linear", 0).shape == (0,)
    assert fade.envelope("in_linear", 1).tolist() == [0.0]
    assert fade.envelope("out_linear", 1).tolist() == [1.0]
    assert process.run("fade", np.zeros((0, 2), np.float32), SR).shape == (0, 2)


def test_fade_unknown_shape():
    with pytest.raises(ValueError):
        fade.envelope("in_cosine", 10)
    with pytest.raises(ValueError):
        fade._curve("cosine", np.zeros(3))


# ----------------------------------------------------------------------
# Inverser
# ----------------------------------------------------------------------

def test_reverse_keeps_channels():
    data = np.array([[1, 10], [2, 20], [3, 30]], np.float32)
    out = process.run("reverse", data, SR)
    assert out.tolist() == [[3, 30], [2, 20], [1, 10]]
    assert out.flags["C_CONTIGUOUS"]


def test_reverse_twice_is_identity():
    data = _stereo()
    out = process.run("reverse", process.run("reverse", data, SR), SR)
    assert np.array_equal(out, data)


def test_reverse_empty():
    assert process.run("reverse", np.zeros((0, 2), np.float32), SR).shape == (0, 2)


# ----------------------------------------------------------------------
# Ligne de commande
# ----------------------------------------------------------------------

@pytest.fixture
def wav(tmp_path):
    path = tmp_path / "entree.wav"
    sf.write(str(path), _stereo(4410, amp=0.5), SR, subtype="PCM_24")
    return path


def test_cli_list(capsys):
    assert cli.main(["--list"]) == 0
    text = capsys.readouterr().out
    for line in ("gain — Gain", "--db -60..24 dB", "--peak-db -60..0 dBFS",
                 "--shape {in_linear,out_linear", "reverse — Inverser"):
        assert line in text
    assert cli.main([]) == 0
    assert cli.main(["--help"]) == 0


def test_cli_gain_writes_float_wav(wav, tmp_path, capsys):
    out = tmp_path / "sortie.wav"
    assert cli.main(["gain", str(wav), str(out), "--db", "3"]) == 0
    assert sf.info(str(out)).subtype == "FLOAT"
    src, _ = sf.read(str(wav), dtype="float32")
    res, sr = sf.read(str(out), dtype="float32")
    assert sr == SR and res.shape == src.shape
    assert np.allclose(res, src * 10 ** (3 / 20), atol=1e-6)
    assert "Gain" in capsys.readouterr().out


def test_cli_normalize_fade_reverse(wav, tmp_path):
    out = tmp_path / "n.wav"
    assert cli.main(["normalize", str(wav), str(out), "--peak-db", "-1"]) == 0
    res, _ = sf.read(str(out), dtype="float32")
    assert np.abs(res).max() == pytest.approx(10 ** (-1 / 20), rel=1e-5)
    assert cli.main(["fade", str(wav), str(out), "--shape", "out_exp"]) == 0
    res, _ = sf.read(str(out), dtype="float32")
    assert np.all(res[-1] == 0.0)
    assert cli.main(["reverse", str(wav), str(out)]) == 0
    src, _ = sf.read(str(wav), dtype="float32")
    res, _ = sf.read(str(out), dtype="float32")
    assert np.array_equal(res, src[::-1])


def test_cli_mono_file_stays_mono(tmp_path):
    src = tmp_path / "mono.wav"
    sf.write(str(src), _stereo(441)[:, 0], SR)
    out = tmp_path / "out.wav"
    assert cli.main(["reverse", str(src), str(out)]) == 0
    assert sf.info(str(out)).channels == 1


def test_cli_errors(wav, tmp_path, capsys):
    out = tmp_path / "x.wav"
    assert cli.main(["chorus", str(wav), str(out)]) == 2
    assert cli.main(["gain", str(wav), str(out), "--db", "99"]) == 1
    assert cli.main(["gain", str(tmp_path / "absent.wav"), str(out)]) == 1
    assert not out.exists()
    with pytest.raises(SystemExit):
        cli.main(["fade", str(wav), str(out), "--shape", "in_cosine"])
    with pytest.raises(SystemExit):
        cli.main(["gain", str(wav)])
    capsys.readouterr()


# ----------------------------------------------------------------------
# Traitement d'ensemble (Phase 9 étape 6g1, tests de 6f1)
# ----------------------------------------------------------------------

@pytest.mark.parametrize("shape", [s for s, _ in fade.SHAPES])
def test_fade_gains_at_matches_the_envelope(shape):
    t = np.linspace(0.0, 1.0, 501)
    assert np.allclose(fade.gains_at(shape, t), fade.envelope(shape, 501), atol=1e-7)
    assert fade.gains_at(shape, t).dtype == np.float32


def test_fade_gains_at_any_positions_bounded():
    g = fade.gains_at("in_linear", [-0.5, 0.25, 0.5, 2.0])
    assert np.allclose(g, [0.0, 0.25, 0.5, 1.0])                 # bornées à [0, 1]
    assert np.allclose(fade.gains_at("out_linear", [0.0, 0.75]), [1.0, 0.25])
    with pytest.raises(ValueError):
        fade.gains_at("in_cosine", [0.5])
    assert "fade_gain" in fade.gains_at.__doc__                  # signature C


def test_normalize_scaled_with_an_outside_peak():
    data = np.array([0.1, -0.2], np.float32)
    out = normalize.scaled(data, 0.4, 0.0)                        # crête d'un ensemble
    assert np.allclose(out, [0.25, -0.5]) and out.dtype == np.float32
    assert np.array_equal(normalize.scaled(data, 0.0, -1.0), data)
    assert normalize.scaled(data, 0.0, -1.0) is not data
    assert np.allclose(normalize.scaled(data, 0.2, -6.0), data / 0.2 * 10 ** (-6 / 20))
    assert np.allclose(normalize.process(data, SR, {"peak_db": 0.0}),
                       normalize.scaled(data, 0.2, 0.0))


# ----------------------------------------------------------------------
# Raideur des fondus (Phase 9 étape 7c1, tests de 7b1)
# ----------------------------------------------------------------------

def test_fade_curve_description():
    shape, curve = fade.PARAMS
    assert curve == {"name": "curve", "label": "Raideur des fondus exponentiels",
                     "type": "float", "min": 1.0, "max": 10.0, "step": 1.0,
                     "default": 5.0, "unit": "", "dialog": False}
    assert fade.CURVE_K == 5.0 and "dialog" not in shape
    assert "float curve" in fade.__doc__ and "fade_gain(FadeShape shape, float t, float curve)" \
        in fade.gains_at.__doc__                                    # signatures C


def test_dialog_params_leave_out_the_hidden_ones():
    assert [p["name"] for p in process.dialog_params("fade")] == ["shape"]
    assert [p["name"] for p in process.params_of("fade")] == ["shape", "curve"]
    for name in ("gain", "normalize", "reverse"):
        assert process.dialog_params(name) == process.params_of(name)
    d = process.dialog_params("fade")
    d[0]["label"] = "x"
    assert fade.PARAMS[0]["label"] == "Type"                       # copie
    assert "dialog_params" in process.__all__


@pytest.mark.parametrize("curve", [1.0, 5.0, 10.0])
def test_fade_curve_bounds_accepted(curve):
    assert process.check_params("fade", {"curve": curve})["curve"] == curve


@pytest.mark.parametrize("curve", [0.5, 10.5, float("nan"), "raide"])
def test_fade_curve_refused(curve):
    with pytest.raises(ValueError):
        process.check_params("fade", {"curve": curve})


def test_fade_curve_changes_the_exponential_shapes():
    t = np.linspace(0.0, 1.0, 1001)
    mids = [float(fade.gains_at("in_exp", t, k)[500]) for k in (1.0, 5.0, 10.0)]
    assert mids[0] > mids[1] > mids[2]                              # plus raide : départ plus lent
    for k in (1.0, 5.0, 10.0):
        assert fade.gains_at("in_exp", t, k)[500] == pytest.approx(np.expm1(k / 2) / np.expm1(k),
                                                                     rel=1e-5)
        inv = fade.gains_at("in_invexp", t, k)
        assert inv[0] == 0.0 and inv[-1] == pytest.approx(1.0)
        assert inv[500] == pytest.approx(1 - fade.gains_at("in_exp", t, k)[500], rel=1e-5)
    assert np.array_equal(fade.gains_at("in_linear", t, 1.0), fade.gains_at("in_linear", t, 10.0))


def test_fade_curve_default_is_the_old_curve():
    t = np.linspace(0.0, 1.0, 101)
    assert np.array_equal(fade.gains_at("out_exp", t), fade.gains_at("out_exp", t, 5.0))
    assert np.array_equal(fade.envelope("in_invexp", 101), fade.envelope("in_invexp", 101, 5.0))


def test_fade_process_uses_the_curve():
    data = np.ones((1001, 2), np.float32)
    soft = process.run("fade", data, SR, {"shape": "in_exp", "curve": 1.0})
    steep = process.run("fade", data, SR, {"shape": "in_exp", "curve": 10.0})
    assert soft[500, 0] == pytest.approx(np.expm1(0.5) / np.expm1(1.0), rel=1e-5)
    assert steep[500, 0] < 0.01 < soft[500, 0]
    plain = fade.process(data, SR, {"shape": "in_exp"})            # sans curve : 5
    assert np.array_equal(plain, process.run("fade", data, SR, {"shape": "in_exp"}))


def test_cli_curve(wav, tmp_path, capsys):
    assert cli.main(["--list"]) == 0
    assert "--curve 1..10 (défaut 5, Préférences de l'appli)" in capsys.readouterr().out
    out = tmp_path / "f.wav"
    assert cli.main(["fade", str(wav), str(out), "--shape", "in_exp", "--curve", "8"]) == 0
    src, _ = sf.read(str(wav), dtype="float32")
    res, _ = sf.read(str(out), dtype="float32")
    g = fade.envelope("in_exp", len(src), 8.0)
    assert np.allclose(res, src * g[:, None], atol=1e-6)
    assert cli.main(["fade", str(wav), str(out), "--curve", "11"]) == 1
    capsys.readouterr()

