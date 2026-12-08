#python3
"""
    File: tests/test_apply_effects.py
    Appliquer les effets aux clips audio (Phase 9 étape 12i1, tests de
    12h1, docs/DESIGN.md § Phase 9 étape 12a B5, B6, B7) :
    - audio_process.effect_chain : effets en bypass laissés de côté,
      paramètres refusés ;
    - render_effects : chaîne appliquée au passage, gain du clip compris,
      mono → stéréo, queue des échos jusqu'à −60 dBFS (au-delà de la fin du
      clip, ou dans ce qui suit entre limiteurs), plafond de la queue ;
    - effects_changes : un nouveau fichier par clip, au gain 1, longueur
      de la queue comprise ; paramètres refusés : aucun fichier écrit ;
    - EffectsMixin._menu_apply_effects sur une fenêtre factice (vrai
      Pattern, vrai TrackEditor) : piste courante ou sélectionnées, un seul
      point d'Undo, chaîne retirée ensuite, pistes non audio annoncées,
      rien d'entendu, prise en cours, fichiers introuvables, erreurs ;
    - menu Effets : Appliquer, puis Activer / retirer ;
    - vraie fenêtre principale (gui) : l'élément du menu, puis Ctrl+Z.
    Date: Sun, 06/12/2026
    Author: Coolbrother
"""
import os

import numpy as np
import pytest
import soundfile as sf

import track_effects as tfx
from audio import audio_process, audio_takes
from pattern import ETYPE_AUDIO
from ui import menu_bar
from ui.mw_effects import EffectsMixin
from test_audio_process import SR, _Win as ProcessWin, _clip, _ramp, _wav

FLOOR = audio_process.FX_TAIL_FLOOR


def _fx(*effects, active=True, bypass=False):
    """effects : noms, ou (nom, paramètres, bypass)."""
    fx = tfx.default()
    for e in effects:
        name, params, off = (e, None, False) if isinstance(e, str) else e
        new = tfx.new_effect(name, params)
        new["bypass"] = off
        fx["effects"].append(new)
    fx["active"], fx["bypass"] = active, bypass
    return fx


AMP6 = _fx(("amplifier", {"db": 6.0}, False))
F6 = np.float32(10 ** (6 / 20))


def _impulse(frames, at=0, value=0.5, channels=2):
    data = np.zeros((frames, channels), np.float32)
    data[at] = value
    return data if channels > 1 else data[:, 0]


def _job(base, data, sr=SR, gain=1.0, a=None, b=None, secs=None):
    """Un clip au pas 0 sur la piste 0, fichier écrit en float 32 bits."""
    _wav(str(base / "Audios" / "c.wav"), data, sr, subtype="FLOAT")
    clips = [(0, _clip("Audios/c.wav", gain=gain))]
    jobs, missing = audio_process.clip_jobs(
        clips, secs or (lambda step: step * 0.125),
        lambda rel: os.path.join(str(base), rel), a, b)
    assert missing == [] and len(jobs) == 1
    return jobs[0]


# ----------------------------------------------------------------------
# audio_process : chaîne et rendu
# ----------------------------------------------------------------------

def test_effect_chain_leaves_bypassed_effects_out():
    chain = audio_process.effect_chain(
        _fx("delay", ("chorus", None, True), "amplifier"), SR)
    assert chain.names() == ["delay", "amplifier"]
    assert chain.channels == 2 and chain.samplerate == SR


def test_effect_chain_refuses_bad_params():
    fx = _fx("delay")
    fx["effects"][0]["params"]["mix"] = 500.0
    with pytest.raises(ValueError):
        audio_process.effect_chain(fx, SR)


def test_render_applies_the_chain_with_the_clip_gain(tmp_path):
    data = _ramp(SR)
    out = audio_process.render_effects(_job(tmp_path, data, gain=0.5), AMP6)
    assert out.dtype == np.float32 and out.shape == (SR, 2)          # sans écho : pas de queue
    assert np.allclose(out, data * 0.5 * F6, atol=1e-5)


def test_render_mono_becomes_stereo(tmp_path):
    data = _ramp(1000, channels=1)
    out = audio_process.render_effects(_job(tmp_path, data), AMP6)
    assert out.shape == (1000, 2)
    assert np.allclose(out[:, 0], data * F6, atol=1e-5) and np.array_equal(out[:, 0], out[:, 1])


def test_render_adds_the_echo_tail_past_the_end(tmp_path):
    """Delay de 100 ms, réinjection 50 % : les échos dépassent la fin du
    clip, jusqu'au dernier au-dessus de −60 dBFS."""
    fx = _fx(("delay", {"time_ms": 100.0, "feedback": 50.0, "mix": 100.0}, False))
    frames = SR // 10
    out = audio_process.render_effects(_job(tmp_path, _impulse(frames)), fx)
    assert len(out) > frames
    loud = np.flatnonzero(np.max(np.abs(out), axis=1) > FLOOR)
    assert loud[-1] == len(out) - 1                                  # coupée au dernier écho audible
    assert len(out) <= frames + audio_process.FX_TAIL_MAX_S * SR
    step = int(0.1 * SR)                                              # échos tous les 100 ms
    assert np.max(np.abs(out[step - 5:step + 5])) > 0.1
    assert np.max(np.abs(out[2 * step - 5:2 * step + 5])) > 0.05


def test_render_stops_after_the_effects_memory(tmp_path, monkeypatch):
    """Après le dernier écho entendu (100 ms), on n'attend en silence que la
    mémoire des effets (Delay de 100 ms), pas le plafond de 5 s."""
    fx = _fx(("delay", {"time_ms": 100.0, "feedback": 0.0, "mix": 100.0}, False))
    frames = []
    real = audio_process.effects.Chain.process

    def count(self, buf):
        frames.append(len(buf))
        return real(self, buf)
    monkeypatch.setattr(audio_process.effects.Chain, "process", count)
    audio_process.render_effects(_job(tmp_path, _impulse(1000)), fx)
    after = sum(frames) - 1000
    block = audio_process.FX_BLOCK                                    # comptée par blocs
    assert 0.2 * SR - 2 * block <= after <= 0.2 * SR + 2 * block


def test_render_tail_has_a_ceiling(tmp_path, monkeypatch):
    monkeypatch.setattr(audio_process, "FX_TAIL_MAX_S", 0.3)
    fx = _fx(("delay", {"time_ms": 50.0, "feedback": 95.0, "mix": 100.0}, False))
    out = audio_process.render_effects(_job(tmp_path, _impulse(1000)), fx)
    assert 1000 < len(out) <= 1000 + int(0.3 * SR) + audio_process.FX_BLOCK
    assert np.max(np.abs(out[-2000:])) > FLOOR                        # encore audible : plafond


def test_render_between_limiters_tail_goes_into_what_follows(tmp_path):
    """Limiteurs [pas 4, pas 8[ (0,5 s à 1 s) : avant, rien de changé ;
    passage traité ; après, le reste du clip avec les échos ajoutés."""
    data = _impulse(2 * SR, at=int(0.5 * SR))
    data[int(0.2 * SR)] = 0.25                                         # avant le passage
    fx = _fx(("delay", {"time_ms": 600.0, "feedback": 0.0, "mix": 100.0}, False))
    job = _job(tmp_path, data, a=4, b=8)
    assert (job.first, job.last) == (int(0.5 * SR), SR)
    out = audio_process.render_effects(job, fx)
    assert len(out) == 2 * SR                                          # la queue tient dans le clip
    assert np.array_equal(out[:job.first], data[:job.first])
    echo = int(1.1 * SR)                                               # 0,5 s + 600 ms : après le passage
    assert abs(out[echo, 0] - 0.5) < 1e-3
    assert np.max(np.abs(out[job.first:job.last])) < 1e-6             # mix 100 % : rien de sec


def test_effects_changes_new_files_gain_one(tmp_path):
    fx = _fx(("delay", {"time_ms": 100.0, "feedback": 30.0, "mix": 50.0}, False))
    job = _job(tmp_path, _impulse(SR // 10), gain=0.5)
    written = []

    def next_file(j):
        rel = "Audios/n%d.wav" % len(written)
        written.append(rel)
        return os.path.join(str(tmp_path), rel), rel
    done, count = audio_process.effects_changes([job], {0: fx}, next_file, "FLOAT")
    assert count == 1 and written == ["Audios/n0.wav"]
    ch = done[0]
    data, sr = sf.read(str(tmp_path / "Audios" / "n0.wav"), dtype="float32")
    assert sr == SR and data.shape[1] == 2 and len(data) > SR // 10
    assert ch.track == 0 and ch.ev is job.ev and ch.time == job.ev.time
    assert ch.payload == {"file": "Audios/n0.wav", "gain": 1.0, "length": len(data)}
    assert np.allclose(data, audio_process.render_effects(job, fx), atol=1e-6)


def test_effects_changes_bad_params_write_nothing(tmp_path):
    ok, bad = _fx("amplifier"), _fx("delay")
    bad["effects"][0]["params"]["feedback"] = 500.0
    jobs = [_job(tmp_path, _impulse(100))]
    jobs[0].track = 1
    jobs.insert(0, _job(tmp_path, _impulse(100)))                      # piste 0 : correcte
    calls = []
    with pytest.raises(ValueError):
        audio_process.effects_changes(jobs, {0: ok, 1: bad},
                                      lambda j: calls.append(j) or ("x", "x"))
    assert calls == []


# ----------------------------------------------------------------------
# EffectsMixin._menu_apply_effects (fenêtre factice)
# ----------------------------------------------------------------------

class _Win(EffectsMixin, ProcessWin):
    def __init__(self, base):
        ProcessWin.__init__(self, base)
        self._init_effects()
        self._router._track_effects = [tfx.default() for _ in self._router._track_kinds]
        self.synced = 0

    def _sync_effects_chain(self):
        self.synced += 1


@pytest.fixture
def win(tmp_path):
    _wav(str(tmp_path / "Audios" / "a.wav"), _ramp(SR // 2))
    w = _Win(tmp_path)
    for t in (0, 1, 2):
        w._router._track_kinds[t] = "audio"
    return w


def _file(win, ev):
    return os.path.join(os.path.dirname(win._project_path), ev.payload["file"])


def test_apply_on_the_current_track(win):
    ev = win.add_clip(0, gain=0.5)
    win._router._track_effects[0] = AMP6
    assert win._menu_apply_effects() == 1
    assert ev.payload == {"file": "Audios/p_pattern01_piste01_take_001.wav", "gain": 1.0,
                          "length": SR // 2}
    data, _ = sf.read(_file(win, ev), dtype="float32")
    assert np.allclose(data, _ramp(SR // 2) * 0.5 * F6, atol=1e-5)
    assert win.undo == ["Effets appliqués aux clips : piste 1"]
    assert win.status == ["Effets appliqués : 1 clip traité, piste 1 ; effets retirés de la piste"]
    fx = win._router._track_effects[0]
    assert fx["active"] is False and fx["effects"] == AMP6["effects"]      # retirée, gardée
    assert AMP6["active"] is True                                         # état de l'Undo intact
    assert win.synced == 1 and win._player._wakeup.is_set() and win.beeps == 0
    assert os.path.exists(os.path.join(os.path.dirname(win._project_path), "Audios", "a.wav"))


def test_apply_on_selected_tracks_one_undo(win):
    evs = {t: win.add_clip(t) for t in (0, 1, 2)}
    for t in (0, 1, 2):
        win._router._track_effects[t] = AMP6
    win._track_editor.select_one(1)
    win._track_editor.toggle_track(2)
    assert win._menu_apply_effects() == 2
    assert evs[0].payload["file"] == "Audios/a.wav"
    assert evs[1].payload["file"].endswith("piste02_take_001.wav")
    assert evs[2].payload["file"].endswith("piste03_take_001.wav")
    assert win.undo == ["Effets appliqués aux clips : pistes 2, 3"]
    assert win.status[-1] == ("Effets appliqués : 2 clips traités, pistes 2, 3 ; "
                              "effets retirés des pistes")
    assert [win._router._track_effects[t]["active"] for t in (0, 1, 2)] == [True, False, False]


def test_midi_tracks_announced_for_freezing(win):
    win.add_clip(0)
    win._router._track_effects[0] = AMP6
    win._router._track_effects[4] = AMP6                                 # piste 5 : MIDI
    win._track_editor.select_one(0)
    win._track_editor.toggle_track(4)
    assert win._menu_apply_effects() == 1
    assert win.status[-1].endswith("; piste 5 non audio : à faire avec Geler les pistes")
    assert win._router._track_effects[4]["active"] is True
    win._track_editor.clear_selection()
    win._player._cur_track = 4
    assert win._menu_apply_effects() == 0
    assert win.beeps == 1 and win.undo == ["Effets appliqués aux clips : piste 1"]
    assert win.status[-1] == ("Appliquer les effets : piste 5 non audio — "
                              "à faire avec Geler les pistes")


@pytest.mark.parametrize("fx", [
    tfx.default(),                                              # aucun effet
    _fx("amplifier", active=False),                             # chaîne retirée
    _fx("amplifier", bypass=True),                              # Bypass de la chaîne
    _fx(("amplifier", None, True)),                             # seul effet en bypass
])
def test_nothing_heard_nothing_done(win, fx):
    ev = win.add_clip(0)
    win._router._track_effects[0] = fx
    assert win._menu_apply_effects() == 0
    assert win.beeps == 1 and win.undo == [] and ev.payload["file"] == "Audios/a.wav"
    assert win.status == ["Appliquer les effets : aucun effet entendu sur les pistes visées"]
    assert win._router._track_effects[0] is fx


def test_bypassed_effect_left_out_of_the_file(win):
    ev = win.add_clip(0)
    win._router._track_effects[0] = _fx(("amplifier", {"db": -20.0}, True),
                                        ("amplifier", {"db": 6.0}, False))
    win._menu_apply_effects()
    data, _ = sf.read(_file(win, ev), dtype="float32")
    assert np.allclose(data, _ramp(SR // 2) * F6, atol=1e-5)


def test_refused_during_an_audio_take(win):
    ev = win.add_clip(0)
    win._router._track_effects[0] = AMP6
    win._audio_rec = {"track": 0}
    assert win._menu_apply_effects() == 0
    assert win.beeps == 1 and win.undo == [] and ev.payload["file"] == "Audios/a.wav"
    assert win.status == ["Appliquer les effets : impossible pendant une prise audio"]


def test_no_clip_and_missing_files(win):
    win._router._track_effects[0] = AMP6
    assert win._menu_apply_effects() == 0
    assert win.status[-1] == "Appliquer les effets : aucun clip audio à traiter"
    win.add_clip(0, rel="Audios/x.wav")
    assert win._menu_apply_effects() == 0
    assert win.status[-1] == ("Appliquer les effets : aucun clip audio à traiter "
                              "(1 fichier(s) introuvable(s))")
    win.add_clip(0)
    assert win._menu_apply_effects() == 1
    assert win.status[-1].endswith("; 1 fichier(s) introuvable(s)")
    assert win.beeps == 2 and len(win.undo) == 1


def test_bad_params_and_disk_error_change_nothing(win, monkeypatch):
    ev = win.add_clip(0)
    fx = _fx("delay")
    fx["effects"][0]["params"]["time_ms"] = -5.0
    win._router._track_effects[0] = fx
    assert win._menu_apply_effects() == 0
    assert win.status[-1].startswith("ERREUR Appliquer les effets : ")
    win._router._track_effects[0] = AMP6

    def full(*a, **k):
        raise OSError("disque plein")
    monkeypatch.setattr(audio_takes, "next_take", full)
    assert win._menu_apply_effects() == 0
    assert win.status[-1] == "ERREUR Appliquer les effets : disque plein"
    assert win.beeps == 2 and win.undo == [] and ev.payload["file"] == "Audios/a.wav"
    assert win._router._track_effects[0]["active"] is True


def test_limiters_limit_the_passage(win):
    """Limiteurs aux pas 1 et 2 : [0,125 s, 0,375 s[ traité, le reste tel quel."""
    ev = win.add_clip(0)
    win._router._track_effects[0] = AMP6
    win._track_editor.set_lim_left(1)
    win._track_editor.set_lim_right(2)
    assert win._menu_apply_effects() == 1
    data, _ = sf.read(_file(win, ev), dtype="float32")
    src = _ramp(SR // 2)
    a, b = round(0.125 * SR), round(0.375 * SR)              # demi-échantillons arrondis
    assert np.allclose(data[:a], src[:a], atol=1e-6) and np.allclose(data[b:], src[b:], atol=1e-6)
    assert np.allclose(data[a:b], src[a:b] * F6, atol=1e-5)


def test_undo_taken_before_the_tape_changes(win):
    ev = win.add_clip(0)
    win._router._track_effects[0] = AMP6
    seen = []
    win._add_undo = lambda title: seen.append(
        (ev.payload["file"], win._router._track_effects[0]["active"]))
    win._menu_apply_effects()
    assert seen == [("Audios/a.wav", True)]


def test_effets_menu_items():
    effets = dict((t, i) for t, _l, i in menu_bar.MENUS)["Effets"]
    calls = [(it.label, it.call) for it in effets if it is not None and hasattr(it, "call")]
    assert ("Appli&quer les effets", "_menu_apply_effects") in calls
    assert ("Acti&ver / retirer les effets", "_menu_toggle_effects") in calls
    names = [c for _l, c in calls]
    assert names.index("_menu_apply_effects") < names.index("_menu_toggle_effects")


# ----------------------------------------------------------------------
# Vraie fenêtre principale
# ----------------------------------------------------------------------

@pytest.fixture(scope="module")
def main_win():
    from ui.main_window import MainWindow
    w = MainWindow()
    # projet neuf : sans Préférences, la fenêtre ouvre project_01.gvp du
    # vrai dossier des projets (Phase 9 étape 16g1 : un projet enregistré à
    # l'essai de 16f1, avec un écho sur la piste 2, faisait échouer ce test)
    w._project_modified = False
    w._new_project()
    yield w
    w._router.wait_loaded()
    w._close_midi_devices()
    w._audio_driver.close()
    w.Destroy()


@pytest.mark.gui
def test_real_window_apply_then_undo(main_win, tmp_path, monkeypatch):
    w = main_win
    _wav(str(tmp_path / "Audios" / "a.wav"), _ramp(SR // 4))
    monkeypatch.setattr(w, "_project_path", str(tmp_path / "p.gvp"))
    monkeypatch.setattr(w, "_alert_beep", lambda: None)
    status = []
    monkeypatch.setattr(w, "_show_status", status.append)
    t = 1
    kind = w._router._track_kinds[t]
    w._router._track_kinds[t] = "audio"
    w._player._cur_track = t
    w._track_editor.clear_selection()
    w._track_editor.reset_lims()
    ev = _clip("Audios/a.wav")
    w._player._pattern._tape[t].append(ev)
    try:
        w._menu_add_effect("amplifier")
        item = [it for it in dict((ti, i) for ti, _l, i in menu_bar.MENUS)["Effets"]
                if it is not None and getattr(it, "call", None) == "_menu_apply_effects"][0]
        menu_bar.run(w, item)
        clips = [e for e in w._player._pattern._tape[t] if e.etype == ETYPE_AUDIO]
        assert [c.payload["file"] for c in clips] == ["Audios/p_pattern01_piste02_take_001.wav"]
        assert status[-1].startswith("Effets appliqués : 1 clip traité, piste 2")
        assert w._router._track_effects[t]["active"] is False
        assert w._undo.last_entry().title == "Effets appliqués aux clips : piste 2"
        w._undo_action()
        clips = [e for e in w._player._pattern._tape[t] if e.etype == ETYPE_AUDIO]
        assert [c.payload["file"] for c in clips] == ["Audios/a.wav"]
        assert w._router._track_effects[t]["active"] is True
        assert [e["name"] for e in w._router._track_effects[t]["effects"]] == ["amplifier"]
    finally:
        w._player._pattern._tape[t] = [e for e in w._player._pattern._tape[t]
                                       if e.etype != ETYPE_AUDIO]
        w._router._track_effects[t] = tfx.default()
        w._sync_effects_chain()
        w._router._track_kinds[t] = kind
