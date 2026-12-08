#python3
"""
    File: tests/test_audio_process.py
    Traitements audio dans l'appli (Phase 9 étape 6e1, tests de 6d1, 6d2 et
    6d3, docs/DESIGN.md § Phase 9 étape 6a T2, T3, T7) :
    - audio/audio_process.py : fichiers, portée des clips (fenêtre bornée
      par le fichier, passage entre limiteurs, carte de tempo), rendu du
      seul passage, nouveaux fichiers WAV float 32 bits, clips intacts ;
    - mixin mw_audio_process par une fenêtre factice (vrai Pattern, vrai
      TrackEditor) : type de piste lu dans le routeur (bug 6d2), pistes
      sélectionnées ou courante, limiteurs, Undo unique, comptes rendus,
      fichiers introuvables, prise en cours, erreur de disque ;
    - menu Traitement > Audio (données) ;
    - vraie fenêtre principale (gui) : élément du menu, Ctrl++ / Ctrl+- par
      le clavier, Ctrl+« + » / « - » du pavé aux pads (6d3), Ctrl+Z.
    Date: Sat, 28/11/2026
    Author: Coolbrother
"""
import os
import threading

import numpy as np
import pytest
import soundfile as sf
import wx

from audio import audio_preview, audio_process, audio_takes
from menukeys.keys import key_event
from pattern import ETYPE_AUDIO, Pattern, TapeEvent, clip_payload
from tempo_map import TempoMap
from track_editor import TrackEditor
from ui import menu_bar
from ui import mw_audio_process
from ui.mw_audio_process import AudioProcessMixin

SR = 44100
STEP = 0.125                       # 120 BPM, 4 pas par noire : 0,125 s par pas


def secs(step):
    return step * STEP


def _wav(path, data, sr=SR, subtype="PCM_24"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sf.write(path, data, sr, subtype=subtype)
    return path


def _ramp(frames, channels=2):
    """Rampe 0..0,5 (valeurs distinctes : positions vérifiables)."""
    col = np.linspace(0.0, 0.5, frames, dtype=np.float32)
    return col if channels == 1 else np.column_stack([col] * channels)


def _clip(rel, time=0, gain=1.0, start=0, length=None):
    return TapeEvent(ETYPE_AUDIO, payload=clip_payload(rel, gain, start, length), time=time)


# ----------------------------------------------------------------------
# audio_process : fichiers et portée
# ----------------------------------------------------------------------

def test_file_info(tmp_path):
    p = _wav(str(tmp_path / "a.wav"), _ramp(1000), sr=48000)
    assert audio_process.file_info(p) == (1000, 48000)
    assert audio_process.file_info(str(tmp_path / "absent.wav")) is None
    bad = tmp_path / "texte.wav"
    bad.write_text("pas un son")
    assert audio_process.file_info(str(bad)) is None


@pytest.fixture
def files(tmp_path):
    """Dossier du projet : a.wav (2 s stéréo, rampe)."""
    _wav(str(tmp_path / "Audios" / "a.wav"), _ramp(2 * SR))
    return tmp_path


def _resolver(base):
    return lambda rel: os.path.join(str(base), rel)


def test_whole_clips_windows(files):
    clips = [(1, _clip("Audios/a.wav")),
             (1, _clip("Audios/a.wav", start=1000, length=500)),
             (2, _clip("Audios/a.wav", start=2 * SR - 100, length=1000)),   # bornée au fichier
             (2, _clip("Audios/a.wav", start=3 * SR, length=10))]           # au-delà : écarté
    jobs, missing = audio_process.clip_jobs(clips, secs, _resolver(files))
    assert missing == []
    assert [(j.track, j.start, j.length, j.first, j.last) for j in jobs] == [
        (1, 0, 2 * SR, 0, 2 * SR), (1, 1000, 500, 0, 500), (2, 2 * SR - 100, 100, 0, 100)]
    assert all(j.whole() and j.samplerate == SR for j in jobs)
    assert jobs[0].path == os.path.join(str(files), "Audios/a.wav") and jobs[0].ev is clips[0][1]


def test_missing_files_listed_once(files):
    clips = [(0, _clip("Audios/x.wav")), (1, _clip("Audios/x.wav")), (1, _clip("Audios/a.wav"))]
    jobs, missing = audio_process.clip_jobs(clips, secs, _resolver(files))
    assert missing == ["Audios/x.wav"] and len(jobs) == 1


def test_passage_between_limiters(files):
    """Clip de 2 s au pas 4 (0,5 s) : couvre [0,5 s, 2,5 s[."""
    ev = _clip("Audios/a.wav", time=4)
    jobs, _ = audio_process.clip_jobs([(0, ev)], secs, _resolver(files), 8, 12)
    j, = jobs
    assert (j.first, j.last) == (int(0.5 * SR), int(1.0 * SR)) and not j.whole()
    jobs, _ = audio_process.clip_jobs([(0, ev)], secs, _resolver(files), 0, 8)       # à cheval à gauche
    assert (jobs[0].first, jobs[0].last) == (0, int(0.5 * SR))
    jobs, _ = audio_process.clip_jobs([(0, ev)], secs, _resolver(files), 16, 64)     # à cheval à droite
    assert (jobs[0].first, jobs[0].last) == (int(1.5 * SR), 2 * SR)
    jobs, _ = audio_process.clip_jobs([(0, ev)], secs, _resolver(files), 0, 64)      # entier
    assert jobs[0].whole()


@pytest.mark.parametrize("a, b", [(0, 4), (20, 30), (0, 0)])
def test_clip_outside_the_passage_skipped(files, a, b):
    ev = _clip("Audios/a.wav", time=4)                # [pas 4, pas 20[
    assert audio_process.clip_jobs([(0, ev)], secs, _resolver(files), a, b) == ([], [])


def test_one_limiter_only_means_whole_clips(files):
    ev = _clip("Audios/a.wav", time=4)
    for a, b in ((8, None), (None, 12)):
        jobs, _ = audio_process.clip_jobs([(0, ev)], secs, _resolver(files), a, b)
        assert jobs[0].whole()


def test_passage_follows_the_tempo_map(files):
    """60 BPM jusqu'au pas 8 (0,25 s par pas), puis 120 BPM : le pas 8 est
    à 2 s, le pas 12 à 2,5 s ; clip au pas 4 (1 s) : passage de 1 s à 1,5 s
    du clip (au tempo unique de 60 BPM, il irait jusqu'à 2 s)."""
    tm = TempoMap(60, [(8, 120)], 4)
    assert tm.secs(8) == pytest.approx(2.0) and tm.secs(12) == pytest.approx(2.5)
    ev = _clip("Audios/a.wav", time=4)
    jobs, _ = audio_process.clip_jobs([(0, ev)], tm.secs, _resolver(files), 8, 12)
    assert (jobs[0].first, jobs[0].last) == (SR, int(1.5 * SR))


def test_samples_counted_at_the_file_rate(tmp_path):
    _wav(str(tmp_path / "b.wav"), _ramp(48000), sr=48000)
    jobs, _ = audio_process.clip_jobs([(0, _clip("b.wav"))], secs, _resolver(tmp_path), 0, 4)
    assert (jobs[0].first, jobs[0].last, jobs[0].samplerate) == (0, 24000, 48000)


# ----------------------------------------------------------------------
# audio_process : rendu et nouveaux fichiers
# ----------------------------------------------------------------------

def test_render_only_the_passage(files):
    ev = _clip("Audios/a.wav", start=1000, length=4000)
    job, = audio_process.clip_jobs([(0, ev)], secs, _resolver(files))[0]
    job.first, job.last = 1000, 3000
    src = _ramp(2 * SR)[1000:5000]
    out = audio_process.render(job, "gain", {"db": 6.0})
    assert out.shape == (4000, 2) and out.dtype == np.float32
    assert np.allclose(out[:1000], src[:1000], atol=1e-6)
    assert np.allclose(out[3000:], src[3000:], atol=1e-6)
    assert np.allclose(out[1000:3000], src[1000:3000] * 10 ** 0.3, atol=1e-5)
    rev = audio_process.render(job, "reverse", {})
    assert np.allclose(rev[1000:3000], src[1000:3000][::-1], atol=1e-6)


def test_process_jobs_writes_new_float_files(files):
    ev1, ev2 = _clip("Audios/a.wav", gain=0.7), _clip("Audios/a.wav", time=4, start=SR, length=SR)
    before = (dict(ev1.payload), dict(ev2.payload))
    orig = open(files / "Audios" / "a.wav", "rb").read()
    jobs, _ = audio_process.clip_jobs([(2, ev1), (2, ev2)], secs, _resolver(files))
    proj = str(files / "p.gvp")
    seen = []

    def next_file(job):
        seen.append(job.track)
        return audio_takes.next_take(proj, 0, job.track)
    done = audio_process.process_jobs(jobs, "gain", {"db": 3.0}, next_file)
    assert seen == [2, 2]
    assert (ev1.payload, ev2.payload) == before                     # clips intacts
    assert open(files / "Audios" / "a.wav", "rb").read() == orig     # original intact
    c1, c2 = done                                                   # Change (6f1)
    assert (c1.ev, c2.ev) == (ev1, ev2) and c1.ev is ev1 and c2.ev is ev2
    assert (c1.track, c1.time, c1.extras, c2.time) == (2, 0, [], 4)  # place gardée
    p1, p2 = c1.payload, c2.payload
    assert p1 == {"file": "Audios/p_pattern01_piste03_take_001.wav", "gain": 0.7, "length": 2 * SR}
    assert p2 == {"file": "Audios/p_pattern01_piste03_take_002.wav", "gain": 1.0, "length": SR}
    for p, src in ((p1, _ramp(2 * SR)), (p2, _ramp(2 * SR)[SR:])):
        path = str(files / p["file"])
        assert sf.info(path).subtype == "FLOAT"
        data, sr = sf.read(path, dtype="float32")
        assert sr == SR and np.allclose(data, src * 10 ** (3 / 20), atol=1e-5)


def test_no_clipping_above_full_scale(files):
    jobs, _ = audio_process.clip_jobs([(0, _clip("Audios/a.wav"))], secs, _resolver(files))
    out = files / "out.wav"
    audio_process.process_jobs(jobs, "gain", {"db": 12.0}, lambda j: (str(out), "out.wav"))
    data, _ = sf.read(str(out), dtype="float32")
    assert data.max() > 1.5                                          # 0,5 × 4 : float, pas d'écrêtage


def test_mono_file_stays_mono(tmp_path):
    _wav(str(tmp_path / "m.wav"), _ramp(1000, channels=1))
    jobs, _ = audio_process.clip_jobs([(0, _clip("m.wav"))], secs, _resolver(tmp_path))
    audio_process.process_jobs(jobs, "reverse", {},
                               lambda j: (str(tmp_path / "r.wav"), "r.wav"))
    assert sf.info(str(tmp_path / "r.wav")).channels == 1


def test_bad_params_write_nothing(files):
    jobs, _ = audio_process.clip_jobs([(0, _clip("Audios/a.wav"))], secs, _resolver(files))
    called = []
    with pytest.raises(ValueError):
        audio_process.process_jobs(jobs, "gain", {"db": 99}, lambda j: called.append(j))
    assert called == []


def test_write_creates_the_folder(tmp_path):
    p = str(tmp_path / "x" / "y" / "f.wav")
    audio_process.write(p, np.zeros((10, 2), np.float32), SR)
    assert sf.info(p).subtype == "FLOAT"


# ----------------------------------------------------------------------
# Mixin, fenêtre factice
# ----------------------------------------------------------------------

class _Player:
    def __init__(self, pat):
        self._pattern = pat
        self._cur_track = 0
        self._wakeup = threading.Event()
        self.playing = False

    def tempo_map(self):
        return self._pattern.tempo_map(start_bpm=120)


class _Router:
    def __init__(self, n):
        self._track_kinds = ["midi"] * n


class _Win(AudioProcessMixin):
    def __init__(self, base):
        self._player = _Player(Pattern())
        self._router = _Router(self._player._pattern._num_tracks)
        self._track_editor = TrackEditor()
        self._project_path = str(base / "p.gvp")
        self._audio_dir = ""
        self._cur_pattern_idx = 0
        self._audio_rec = None
        self.undo, self.status, self.beeps = [], [], 0

    def _alert_beep(self):
        self.beeps += 1

    def _show_status(self, msg):
        self.status.append(msg)

    def _add_undo(self, title):
        self.undo.append(title)

    def _update_title(self):
        pass

    def _refresh_track_list(self):
        pass

    def add_clip(self, track, rel="Audios/a.wav", **kw):
        ev = _clip(rel, **kw)
        self._player._pattern._tape[track].append(ev)
        return ev


@pytest.fixture
def win(files):
    return _Win(files)


def test_track_kind_read_in_the_router(win):
    """Bug 6d2 : le type de piste du pattern n'est recopié qu'à
    l'enregistrement du pattern ; le routeur fait foi."""
    ev = win.add_clip(2)
    win._player._cur_track = 2
    win._router._track_kinds[2] = "audio"
    assert win._player._pattern._track_kinds[2] == "midi"
    assert win._menu_audio_direct("Inverser") == 1
    assert ev.payload["file"] == "Audios/p_pattern01_piste03_take_001.wav"
    assert win.undo == ["Traitement : Inverser"] and win.status == ["Inverser : 1 clip traité"]
    assert win._player._wakeup.is_set()


def test_midi_track_nothing_to_process(win):
    ev = win.add_clip(2)
    win._player._cur_track = 2
    win._player._pattern._track_kinds[2] = "audio"        # le pattern seul ne compte pas
    assert win._menu_audio_direct("+3 dB") == 0
    assert win.beeps == 1 and win.status == ["Aucun clip audio à traiter"] and win.undo == []
    assert ev.payload["file"] == "Audios/a.wav"
    assert not os.path.exists(os.path.join(os.path.dirname(win._project_path), "Audios",
                                           "p_pattern01_piste03_take_001.wav"))


def test_selected_tracks_else_current(win):
    for t in (1, 2, 3):
        win._router._track_kinds[t] = "audio"
    evs = {t: win.add_clip(t) for t in (1, 2, 3, 4)}          # piste 5 (indice 4) : MIDI
    win._player._cur_track = 1
    win._track_editor.select_one(2)
    win._track_editor.toggle_track(4)
    assert win._menu_audio_direct("−3 dB") == 1
    assert evs[2].payload["file"].endswith("piste03_take_001.wav")
    assert all(evs[t].payload["file"] == "Audios/a.wav" for t in (1, 3, 4))
    win._track_editor.clear_selection()
    assert win._menu_audio_direct("−3 dB") == 1                    # piste courante
    assert evs[1].payload["file"].endswith("piste02_take_001.wav")
    win._track_editor.select_all(win._player._pattern._num_tracks)
    assert win._menu_audio_direct("+3 dB") == 3
    assert win.status[-1] == "+3 dB : 3 clips traités"
    assert win.undo == ["Traitement : −3 dB"] * 2 + ["Traitement : +3 dB"]


def test_limiters_right_excluded(win):
    """Limiteurs aux pas 4 et 7 (droit inclus en interne) : [pas 4, pas 8[."""
    win._router._track_kinds[0] = "audio"
    ev = win.add_clip(0)
    win._track_editor.set_lim_left(4)
    win._track_editor.set_lim_right(7)
    assert win._audio_process_range() == (4, 8)
    win._menu_audio_direct("+3 dB")
    data, _ = sf.read(os.path.join(os.path.dirname(win._project_path), ev.payload["file"]),
                      dtype="float32")
    src = _ramp(2 * SR)
    a, b = int(0.5 * SR), int(1.0 * SR)
    assert np.allclose(data[:a], src[:a], atol=1e-6) and np.allclose(data[b:], src[b:], atol=1e-6)
    assert np.allclose(data[a:b], src[a:b] * 10 ** (3 / 20), atol=1e-5)
    win._track_editor.set_lim_left(None)
    assert win._audio_process_range() == (None, None)


def test_one_undo_for_several_clips_and_original_kept(win, files):
    win._router._track_kinds[0] = "audio"
    evs = [win.add_clip(0), win.add_clip(0, time=16)]
    orig = open(files / "Audios" / "a.wav", "rb").read()
    assert win._menu_audio_direct("Inverser") == 2
    assert win.undo == ["Traitement : Inverser"]
    assert win.status == ["Inverser : 2 clips traités"]
    assert evs[0].payload["file"] != evs[1].payload["file"]
    assert open(files / "Audios" / "a.wav", "rb").read() == orig


def test_missing_files_reported(win):
    win._router._track_kinds[0] = "audio"
    win.add_clip(0, rel="Audios/x.wav")
    assert win._menu_audio_direct("Inverser") == 0
    assert win.status == ["Aucun clip audio à traiter (1 fichier(s) introuvable(s))"]
    win.add_clip(0)
    assert win._menu_audio_direct("Inverser") == 1
    assert win.status[-1] == "Inverser : 1 clip traité ; 1 fichier(s) introuvable(s)"


def test_refused_during_an_audio_take(win):
    win._router._track_kinds[0] = "audio"
    ev = win.add_clip(0)
    win._audio_rec = {"track": 0}
    assert win._menu_audio_direct("+3 dB") == 0
    assert win.beeps == 1 and win.undo == [] and ev.payload["file"] == "Audios/a.wav"
    assert win.status == ["+3 dB : impossible pendant une prise audio"]


def test_disk_error_changes_nothing(win, monkeypatch):
    win._router._track_kinds[0] = "audio"
    ev = win.add_clip(0)

    def full(*a, **k):
        raise OSError("disque plein")
    monkeypatch.setattr(audio_takes, "next_take", full)
    assert win._menu_audio_direct("+3 dB") == 0
    assert win.beeps == 1 and win.undo == [] and ev.payload["file"] == "Audios/a.wav"
    assert win.status == ["ERREUR +3 dB : disque plein"]


def test_payloads_set_under_the_pattern_lock(win, monkeypatch):
    win._router._track_kinds[0] = "audio"
    ev = win.add_clip(0)
    pat = win._player._pattern
    held = []
    real = audio_process.process_jobs

    def spy(*a, **k):
        held.append(("calcul", pat._lock._is_owned()))
        return real(*a, **k)
    monkeypatch.setattr(audio_process, "process_jobs", spy)
    win._add_undo = lambda title: held.append(("undo", ev.payload["file"]))
    win._menu_audio_direct("Inverser")
    assert held == [("calcul", False), ("undo", "Audios/a.wav")]    # Undo de l'état d'avant


def test_direct_items_and_counts():
    assert mw_audio_process.DIRECT == {"+3 dB": ("gain", {"db": 3.0}),
                                       "−3 dB": ("gain", {"db": -3.0}),
                                       "Inverser": ("reverse", {})}
    assert mw_audio_process.clips_text(1) == "1 clip traité"
    assert mw_audio_process.clips_text(0) == "0 clips traités"
    assert mw_audio_process.clips_text(4) == "4 clips traités"


# ----------------------------------------------------------------------
# Menu Traitement > Audio (données)
# ----------------------------------------------------------------------

def _audio_items():
    treat = dict((t, i) for t, _l, i in menu_bar.MENUS)["Traitement"]
    return [s for s in treat if s is not None and s.text() == "Audio"][0].items


def test_audio_menu_items():
    items = _audio_items()
    assert [(it.label, it.accel, it.call, it.args, it.windows) for it in items] == [
        ("&Gain…", None, "_menu_audio_dialog", ("gain",), menu_bar.P),
        ("+&3 dB", "Ctrl++", "_menu_audio_direct", ("+3 dB",), menu_bar.P),
        ("−3 &dB", "Ctrl+-", "_menu_audio_direct", ("−3 dB",), menu_bar.P),
        ("&Normaliser…", "Shift+N", "_menu_audio_dialog", ("normalize",), menu_bar.P),
        ("&Fondu / Enveloppe…", None, "_menu_audio_dialog", ("fade",), menu_bar.P),
        ("&Inverser", None, "_menu_audio_direct", ("Inverser",), menu_bar.P),
    ]                                                               # ordre de Sonar (6f1)
    assert not hasattr(menu_bar.MenuBarMixin, "_menu_no_audio_process")


# ----------------------------------------------------------------------
# Vraie fenêtre principale
# ----------------------------------------------------------------------

@pytest.fixture(scope="module")
def main_win():
    from ui.main_window import MainWindow
    win = MainWindow()
    # projet neuf : sans Préférences, la fenêtre ouvre project_01.gvp du
    # vrai dossier des projets (Phase 9 étape 16g1, voir test_apply_effects)
    win._project_modified = False
    win._new_project()
    yield win
    win._router.wait_loaded()
    win._close_midi_devices()
    win._audio_driver.close()
    win.Destroy()


@pytest.fixture
def live(main_win, tmp_path, monkeypatch):
    """Piste 2 rendue audio par le routeur seul (comme le dialogue des
    propriétés), un clip au pas 0, projet dans tmp_path."""
    w = main_win
    _wav(str(tmp_path / "Audios" / "a.wav"), _ramp(SR))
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
    w.status = status
    yield w, ev
    w._player._pattern._tape[t] = [e for e in w._player._pattern._tape[t]
                                   if e.etype != ETYPE_AUDIO]
    w._router._track_kinds[t] = kind


def _clip_files(w):
    return [e.payload["file"] for e in w._player._pattern._tape[1] if e.etype == ETYPE_AUDIO]


@pytest.mark.gui
def test_menu_item_runs_in_the_main_window(live):
    w, ev = live
    assert w._player._pattern._track_kinds[1] == "midi"
    menu_bar.run(w, [it for it in _audio_items() if it.text() == "Inverser"][0])
    assert _clip_files(w) == ["Audios/p_pattern01_piste02_take_001.wav"]
    assert w.status[-1] == "Inverser : 1 clip traité"
    assert w._undo.last_entry().title == "Traitement : Inverser"


@pytest.mark.gui
@pytest.mark.parametrize("accel, title", [("Ctrl++", "+3 dB"), ("Ctrl+-", "−3 dB")])
def test_ctrl_plus_minus_keys(live, accel, title):
    w, ev = live
    w._key_manager.handle(key_event(accel))
    assert w.status[-1] == f"{title} : 1 clip traité"
    w._undo_action()
    assert _clip_files(w) == ["Audios/a.wav"]                         # Ctrl+Z : ancien fichier


def _key(code, uni, ctrl=True, shift=False):
    evt = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    evt.SetKeyCode(code)
    evt.SetUnicodeKey(uni)
    evt.SetControlDown(ctrl)
    evt.SetRawControlDown(ctrl)
    evt.SetShiftDown(shift)
    return evt


@pytest.mark.gui
@pytest.mark.parametrize("code, uni, shift, title", [
    (ord("="), ord("+"), True, "+3 dB"),          # Shift+= du clavier français
    (ord("="), ord("="), False, "+3 dB"),
    (ord("6"), ord("-"), False, "−3 dB"),         # « - » sur la touche 6
    (ord("6"), 0, False, "−3 dB"),                # touche 6, code seul (sans caractère)
    (ord("-"), 0, False, "−3 dB"),
])
def test_french_keyboard_variants(live, code, uni, shift, title):
    w, ev = live
    w._key_manager.handle(_key(code, uni, shift=shift))
    assert w.status[-1] == f"{title} : 1 clip traité"


@pytest.mark.gui
@pytest.mark.parametrize("code", [wx.WXK_NUMPAD_ADD, wx.WXK_NUMPAD_SUBTRACT])
def test_numpad_plus_minus_stay_with_the_pads(live, code, monkeypatch):
    """6d3 : Ctrl+« + » / « - » du pavé numérique garde son rôle d'avant."""
    w, ev = live
    monkeypatch.setattr(w, "_input_mode", "pad")
    monkeypatch.setattr(w, "_shift_pad", 0 if code == wx.WXK_NUMPAD_ADD else 8)
    uni = ord("+") if code == wx.WXK_NUMPAD_ADD else ord("-")
    w._key_manager.handle(_key(code, uni))
    assert _clip_files(w) == ["Audios/a.wav"]
    assert w._shift_pad == (8 if code == wx.WXK_NUMPAD_ADD else 0)
    assert not any("clip" in m for m in w.status)


# ----------------------------------------------------------------------
# Traitement d'ensemble (Phase 9 étape 6g1, tests de 6f1)
# ----------------------------------------------------------------------

def _const(base, name, value, seconds):
    _wav(str(base / "Audios" / name), np.full((int(seconds * SR), 2), value, np.float32))
    return "Audios/" + name


@pytest.fixture
def abc(tmp_path):
    """A 0-4 s (0,5), B 6-8 s (0,25), C 10-12 s (0,1), en pas de 0,125 s."""
    clips = [(0, _clip(_const(tmp_path, "a.wav", 0.5, 4), time=0)),
             (0, _clip(_const(tmp_path, "b.wav", 0.25, 2), time=48)),
             (0, _clip(_const(tmp_path, "c.wav", 0.1, 2), time=80))]
    return tmp_path, clips


def _ctx(jobs, name, a=None, b=None):
    return audio_process.context(jobs, name, secs, lambda s: s / STEP, a, b)


def _numbered(base):
    names = iter(range(1000))

    def next_file(job):
        rel = f"Audios/out_{next(names)}.wav"
        return str(base / rel), rel
    return next_file


def _data(base, payload):
    return sf.read(str(base / payload["file"]), dtype="float32")[0][:, 0]


def test_passage_of_limiters_or_clip_extents(abc):
    base, clips = abc
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base))
    assert audio_process.passage_of(jobs, secs) == (0.0, 12.0)
    assert audio_process.passage_of(jobs, secs, 16, 56) == (2.0, 7.0)
    assert audio_process.passage_of(jobs[1:], secs) == (6.0, 12.0)
    assert audio_process.passage_of(jobs, secs, 16, None) == (0.0, 12.0)
    ctx = _ctx(jobs, "fade")
    assert ctx.passage == (0.0, 12.0) and ctx.steps(1.0) == 8


def test_job_span_and_read_once(abc):
    base, clips = abc
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base), 16, 56)
    assert [j.span() for j in jobs] == [(2.0, 4.0), (6.0, 7.0)]
    assert jobs[0].secs0 == 0.0 and jobs[1].secs0 == 6.0
    assert jobs[0].read() is jobs[0].read()


def test_fade_over_the_whole_passage(abc):
    """Un seul Fade In de 0 à 12 s : chaque clip en reçoit sa part."""
    base, clips = abc
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base))
    done = audio_process.process_jobs(jobs, "fade", {"shape": "in_linear"}, _numbered(base),
                                      _ctx(jobs, "fade"))
    edges = [(_data(base, c.payload)[0], _data(base, c.payload)[-1]) for c in done]
    expect = [(0.0, 0.5 * 4 / 12), (0.25 * 6 / 12, 0.25 * 8 / 12), (0.1 * 10 / 12, 0.1)]
    for (a, b), (ea, eb) in zip(edges, expect):
        assert a == pytest.approx(ea, abs=2e-4) and b == pytest.approx(eb, abs=2e-4)
    assert [c.time for c in done] == [0, 48, 80] and all(c.extras == [] for c in done)


def test_fade_clip_by_clip_without_context(abc):
    base, clips = abc
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base))
    done = audio_process.process_jobs(jobs, "fade", {"shape": "in_linear"}, _numbered(base))
    assert all(_data(base, c.payload)[0] == 0.0 for c in done)       # chacun repart de 0


def test_fade_over_the_passage_between_limiters(abc):
    """Limiteurs 2-7 s : fondu de 0 à 1 sur ces 5 s, reste des clips intact."""
    base, clips = abc
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base), 16, 56)
    done = audio_process.process_jobs(jobs, "fade", {"shape": "in_linear"}, _numbered(base),
                                      _ctx(jobs, "fade", 16, 56))
    a, b = _data(base, done[0].payload), _data(base, done[1].payload)
    assert a[2 * SR - 1] == pytest.approx(0.5) and a[2 * SR] == pytest.approx(0.0, abs=1e-6)
    assert a[-1] == pytest.approx(0.5 * 2 / 5, abs=2e-4)
    assert b[0] == pytest.approx(0.25 * 4 / 5, abs=2e-4) and b[SR - 1] == pytest.approx(0.25, abs=2e-4)
    assert b[SR] == pytest.approx(0.25)                              # après le passage


def test_normalize_clip_by_clip_same_level(abc):
    """Normaliser : chaque clip à la crête visée (essai de 6f1)."""
    base, clips = abc
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base))
    done = audio_process.process_jobs(jobs, "normalize", {"peak_db": -1.0}, _numbered(base),
                                      _ctx(jobs, "normalize"))
    for c in done:
        assert np.abs(_data(base, c.payload)).max() == pytest.approx(10 ** (-1 / 20), rel=1e-5)
    assert not hasattr(_ctx(jobs, "normalize"), "peaks")


def test_reverse_mirrors_the_passage(abc):
    """C passe à 0 s, B à 4 s, A à 8 s, chacun retourné."""
    base, clips = abc
    _wav(str(base / "Audios" / "a.wav"), _ramp(4 * SR))                # contenu orienté
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base))
    done = audio_process.process_jobs(jobs, "reverse", {}, _numbered(base), _ctx(jobs, "reverse"))
    assert [c.time for c in done] == [64, 32, 0]                    # 8 s, 4 s, 0 s
    a = _data(base, done[0].payload)
    assert np.allclose(a, _ramp(4 * SR)[::-1, 0], atol=1e-6)
    assert [c.payload["length"] for c in done] == [4 * SR, 2 * SR, 2 * SR]
    assert all(c.extras == [] and c.payload.get("start", 0) == 0 for c in done)


def test_reverse_between_limiters_keeps_the_rest_in_place(abc):
    """Limiteurs 2-7 s : A [2, 4[ → [5, 7[ ; B [6, 7[ → [2, 3[ ; le début de A
    et la fin de B restent en place, sur leur ancien fichier."""
    base, clips = abc
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base), 16, 56)
    ca, cb = audio_process.process_jobs(jobs, "reverse", {}, _numbered(base),
                                        _ctx(jobs, "reverse", 16, 56))
    assert (ca.time, ca.payload["length"]) == (40, 2 * SR)
    assert ca.extras == [({"file": "Audios/a.wav", "gain": 1.0, "length": 2 * SR}, 0)]
    assert (cb.time, cb.payload["length"]) == (16, SR)
    assert cb.extras == [({"file": "Audios/b.wav", "gain": 1.0, "start": SR, "length": SR}, 56)]


def test_reverse_keeps_the_clip_gain(abc):
    base, clips = abc
    clips[0][1].payload["gain"] = 0.6
    jobs, _ = audio_process.clip_jobs(clips[:1], secs, _resolver(base), 16, 64)
    c, = audio_process.process_jobs(jobs, "reverse", {}, _numbered(base),
                                    _ctx(jobs, "reverse", 16, 64))
    assert c.payload["gain"] == 0.6 and c.extras[0][0]["gain"] == 0.6


def test_apply_changes(abc):
    base, clips = abc
    tape = [[ev for _t, ev in clips]]
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base), 16, 56)
    done = audio_process.process_jobs(jobs, "reverse", {}, _numbered(base),
                                      _ctx(jobs, "reverse", 16, 56))
    made = []

    def make(payload, time):
        made.append((payload, time))
        return _clip(payload["file"], time=time)
    audio_process.apply_changes(tape, done, make)
    assert clips[0][1].time == 40 and clips[0][1].payload == done[0].payload
    assert len(tape[0]) == 5 and len(made) == 2
    assert sorted(ev.time for ev in tape[0]) == [0, 16, 40, 56, 80]


def test_render_pattern_clips_under_way():
    """render_pattern(clips_under_way) : un clip commencé avant la fenêtre
    sonne depuis son milieu, à t = 0 (préécoute, 6f1) ; défaut : absent."""
    from audio import audio_export
    from player import tape_events as te
    pat = Pattern()
    tm = TempoMap(120, [], 4)
    tape = [[] for _ in range(pat._num_tracks)]
    tape[1] = [_clip("x.wav", time=0), _clip("y.wav", time=8)]
    plain = audio_export._pattern_events(tape, pat, tm, SR, (4, 12))
    assert [ev[1][2][1] for ev in plain] == ["y.wav"]
    under = audio_export._pattern_events(tape, pat, tm, SR, (4, 12), clips_under_way=True)
    got = sorted((at, ev[2][1], ev[2][4]) for at, ev in under if ev[1] == te.AUDIO_TAPE_EVENT)
    assert got == [(0, "x.wav", pytest.approx(0.5)), (int(0.5 * SR), "y.wav", 0.0)]
    assert audio_export._pattern_events(tape, pat, tm, SR, (0, 12), clips_under_way=True) \
        == audio_export._pattern_events(tape, pat, tm, SR, (0, 12))


# ----------------------------------------------------------------------
# Mixin : traitement d'ensemble, dialogues, préécoute sans rendu
# ----------------------------------------------------------------------

def test_mixin_fade_synchronous_across_tracks(win, files):
    """Deux pistes visées : un seul passage, le fondu est synchrone."""
    for t in (0, 1):
        win._router._track_kinds[t] = "audio"
    base = files
    e0 = win.add_clip(0, rel=_const(base, "p.wav", 0.5, 2), time=0)
    e1 = win.add_clip(1, rel=_const(base, "q.wav", 0.5, 2), time=16)    # 2-4 s
    win._track_editor.select_all(2)
    assert win._audio_process("fade", {"shape": "in_linear"}, "Fade In linéaire") == 2
    d0, d1 = _data(base, e0.payload), _data(base, e1.payload)
    assert d0[-1] == pytest.approx(0.25, abs=2e-4) and d1[0] == pytest.approx(0.25, abs=2e-4)
    assert win.undo == ["Traitement : Fade In linéaire"]


def test_mixin_reverse_adds_the_kept_parts(win, files):
    win._router._track_kinds[0] = "audio"
    ev = win.add_clip(0)                                            # 2 s au pas 0
    win._track_editor.set_lim_left(4)
    win._track_editor.set_lim_right(11)                             # [0,5 s ; 1,5 s[
    assert win._menu_audio_direct("Inverser") == 1
    tape = win._player._pattern._tape[0]
    assert len(tape) == 3 and win.undo == ["Traitement : Inverser"]
    kept = sorted((e.time, e.payload.get("start", 0), e.payload["length"])
                  for e in tape if e is not ev)
    assert kept == [(0, 0, SR // 2), (12, int(1.5 * SR), SR // 2)]
    assert ev.time == pytest.approx(4) and ev.payload["length"] == SR


@pytest.mark.parametrize("name, params, title", [
    ("gain", {"db": 3.0}, "Gain +3,0 dB"), ("gain", {"db": -12.5}, "Gain −12,5 dB"),
    ("gain", {"db": 0.0}, "Gain +0,0 dB"),
    ("normalize", {"peak_db": -0.1}, "Normaliser −0,1 dBFS"),
    ("normalize", {"peak_db": 0.0}, "Normaliser 0,0 dBFS"),
    ("fade", {"shape": "out_invexp"}, "Fade Out exponentiel inverse"),
    ("reverse", {}, "Inverser"),
])
def test_process_titles(name, params, title):
    assert mw_audio_process.process_title(name, params) == title


class _Dialog:
    """Dialogue factice : rend ok et params, note ce qu'il a reçu."""
    made = []

    def __init__(self, parent, name, values, preview, ok=True, params=None):
        self.args = (name, values, preview)
        self.ok, self.params = ok, params
        self.destroyed = False
        _Dialog.made.append(self)

    def ShowModal(self):
        return wx.ID_OK if self.ok else wx.ID_CANCEL

    def get_params(self):
        return self.params

    def Destroy(self):
        self.destroyed = True


def _factory(ok, params):
    return lambda parent, name, values, preview: _Dialog(parent, name, values, preview,
                                                         ok, params)


def test_dialog_ok_applies_and_remembers(win):
    win._router._track_kinds[0] = "audio"
    ev = win.add_clip(0)
    _Dialog.made.clear()
    win._audio_dialog_factory = _factory(True, {"db": 6.0})
    assert win._menu_audio_dialog("gain") == 1
    d = _Dialog.made[-1]
    assert d.args[0] == "gain" and d.args[1] is None and d.destroyed
    assert isinstance(d.args[2], mw_audio_process.AudioPreview) and d.args[2]._tmp is None
    assert win.undo == ["Traitement : Gain +6,0 dB"] and win.status[-1] == "Gain +6,0 dB : 1 clip traité"
    assert ev.payload["file"] != "Audios/a.wav"
    win._audio_dialog_factory = _factory(False, {"db": 1.0})
    win._menu_audio_dialog("gain")
    assert _Dialog.made[-1].args[1] == {"db": 6.0}                  # derniers réglages
    assert win._audio_params_last == {"gain": {"db": 6.0}}          # Annuler : gardés


@pytest.mark.parametrize("ok", [True, False])
def test_dialog_preview_closed_after(win, monkeypatch, ok):
    """Ok ou Annuler : la préécoute est arrêtée et ses fichiers effacés."""
    win._router._track_kinds[0] = "audio"
    win.add_clip(0)
    closed = []
    monkeypatch.setattr(mw_audio_process.AudioPreview, "close", lambda self: closed.append(self))
    win._audio_dialog_factory = _factory(ok, {"db": 1.0})
    win._menu_audio_dialog("gain")
    assert closed == [_Dialog.made[-1].args[2]]


def test_dialog_cancel_changes_nothing(win):
    win._router._track_kinds[0] = "audio"
    ev = win.add_clip(0)
    win._audio_dialog_factory = _factory(False, {"peak_db": -3.0})
    assert win._menu_audio_dialog("normalize") == 0
    assert win.undo == [] and ev.payload["file"] == "Audios/a.wav"
    assert win.status == ["Normaliser : annulé"] and _Dialog.made[-1].destroyed


def test_dialog_not_opened_without_clip_or_during_a_take(win):
    _Dialog.made.clear()
    win._audio_dialog_factory = _factory(True, {"db": 6.0})
    assert win._menu_audio_dialog("gain") == 0
    assert win.beeps == 1 and win.status == ["Aucun clip audio à traiter"] and not _Dialog.made
    win._router._track_kinds[0] = "audio"
    win.add_clip(0)
    win._audio_rec = {"track": 0}
    assert win._menu_audio_dialog("fade") == 0
    assert win.status[-1] == "Fondu / Enveloppe : impossible pendant une prise audio"
    assert not _Dialog.made


class _KeyManager:
    def __init__(self, win):
        self.win = win

    def toggle_loop(self):
        self.win.undo.append("Boucle")
        pat = self.win._player._pattern
        pat._looping = not pat._looping


@pytest.fixture
def pwin(win):
    """Fenêtre factice, piste 1 audio, un clip au pas 0 ; de quoi préécouter
    sans rendu (pilote factice)."""
    win._router._track_kinds[0] = "audio"
    win.ev = win.add_clip(0)
    win._audio_driver = type("D", (), {"samplerate": SR,
                                       "add_render_source": lambda s, f: None,
                                       "remove_render_source": lambda s, f: None})()
    win._key_manager = _KeyManager(win)
    win._reset_mute_solo = lambda: win.undo.append("Réinitialiser Mute / Solo")
    return win


def test_preview_window_follows_the_pattern_loop(pwin):
    pat = pwin._player._pattern
    pv = mw_audio_process.AudioPreview(pwin, "gain")
    jobs, _ = pwin._audio_process_jobs()
    total = pat._num_bars * pat._num_steps
    pat._looping, pat._loop_start, pat._loop_end = True, None, None
    assert pv.window(jobs) == ((0, total), True)                    # tout le pattern
    pat._loop_start, pat._loop_end = 4, 12
    assert pv.window(jobs) == ((4, 12), True)                       # fin exclue
    pat._looping = False
    assert pv.window(jobs) == ((0, 16), False)                      # le clip (2 s), une fois
    pwin._track_editor.set_lim_left(2)
    pwin._track_editor.set_lim_right(5)
    assert pv.window(jobs) == ((2, 6), False)


def test_preview_stem_gains(pwin):
    pv = mw_audio_process.AudioPreview(pwin, "gain")
    O, R, X = mw_audio_process.ORIGINAL, mw_audio_process.RESULT, mw_audio_process.OTHERS
    cases = {(False, False, False): {X: 1, O: 0, R: 1}, (True, False, False): {X: 1, O: 1, R: 0},
             (False, True, False): {X: 1, O: 0, R: 0}, (False, False, True): {X: 0, O: 0, R: 1},
             (True, True, False): {X: 1, O: 0, R: 0},          # Bypass + F3 : muettes
             (True, False, True): {X: 0, O: 1, R: 0}}
    for states, gains in cases.items():
        pv.set_states(*states)
        assert pv.gains() == gains
    pv.player = audio_preview.StemPlayer({k: np.zeros((10, 2)) for k in (X, O, R)}, SR)
    pv.set_states(True, False, False)
    assert {k: pv.player.gain(k) for k in (X, O, R)} == {X: 1, O: 1, R: 0}


def test_preview_result_tape_is_what_ok_applies(pwin, files):
    """Préécoute = Ok (6f1) : mêmes changements, sur des fichiers temporaires."""
    pwin.add_clip(0, rel=_const(files, "z.wav", 0.2, 1), time=24)
    pwin._track_editor.set_lim_left(4)
    pwin._track_editor.set_lim_right(27)
    pv = mw_audio_process.AudioPreview(pwin, "reverse")
    jobs, _ = pwin._audio_process_jobs()
    before = [(e.time, dict(e.payload)) for e in pwin._player._pattern._tape[0]]
    tape = pv._result_tape(jobs, {})
    assert [(e.time, e.payload) for e in pwin._player._pattern._tape[0]] == before  # intact

    def content(ev):
        p = ev.payload
        path = p["file"] if os.path.isabs(p["file"]) else str(files / p["file"])
        data = sf.read(path, dtype="float32")[0]
        start = p.get("start", 0)
        return round(ev.time, 6), data[start:start + p["length"]].round(6).tobytes()
    preview = sorted(content(e) for e in tape[0])
    tmp = pv._tmp.name
    assert all(e.payload["file"].startswith(tmp) for e in tape[0] if e.payload["file"].endswith(".wav")
               and os.path.isabs(e.payload["file"]))
    pwin._menu_audio_direct("Inverser")
    assert sorted(content(e) for e in pwin._player._pattern._tape[0]) == preview
    pv.close()
    assert not os.path.exists(tmp) and pv._tmp is None


def test_preview_looping_follows_the_pattern(pwin):
    """Case « Boucle du pattern » des dialogues (avenant 11h2)."""
    pv = mw_audio_process.AudioPreview(pwin, "gain")
    pwin._player._pattern._looping = True
    assert pv.looping is True
    pwin._player._pattern._looping = 0
    assert pv.looping is False


def test_preview_ctrl_l_and_f5(pwin):
    pv = mw_audio_process.AudioPreview(pwin, "gain")
    pat = pwin._player._pattern
    pat._looping = True
    assert pv.toggle_loop({"db": 0.0}) == "Boucle : Off" and pat._looping is False
    assert pv.toggle_loop({"db": 0.0}) == "Boucle : On"
    pv._cache = {"clé": None}
    assert pv.reset_mute_solo({"db": 0.0}) == "Mute et Solo des pistes réinitialisés"
    assert pv._cache == {} and pwin.undo == ["Boucle", "Boucle", "Réinitialiser Mute / Solo"]


def test_preview_restarts_when_playing(pwin, monkeypatch):
    pv = mw_audio_process.AudioPreview(pwin, "gain")
    pv.player = audio_preview.StemPlayer({"x": np.zeros((100, 2))}, SR, loop=True)
    started = []
    monkeypatch.setattr(pv, "start", lambda params: started.append(params) or "en boucle")
    assert pv.toggle_loop({"db": 1.0}) == "Boucle : Off ; en boucle"
    assert started == [{"db": 1.0}] and pv.player is None           # arrêtée puis relancée


def test_preview_no_clip_and_errors(pwin, monkeypatch):
    pv = mw_audio_process.AudioPreview(pwin, "gain")
    pwin._player._pattern._tape[0].clear()
    assert pv.toggle({"db": 0.0}) == "aucun clip audio à traiter" and pwin.beeps == 1
    pwin.add_clip(0)

    def boom(*a, **k):
        raise RuntimeError("rendu impossible")
    monkeypatch.setattr(pv, "_render", boom)
    assert pv.toggle({"db": 0.0}) == "erreur : rendu impossible"
    assert pwin.beeps == 2 and pv.player is None


def test_preview_poll_and_stop(pwin):
    removed = []
    pwin._audio_driver.remove_render_source = lambda f: removed.append(f)
    pv = mw_audio_process.AudioPreview(pwin, "gain")
    pv.player = sp = audio_preview.StemPlayer({"x": np.zeros((4, 2))}, SR)
    assert pv.playing and pv.poll()
    sp(np.zeros((8, 2), np.float32))
    assert not pv.playing and not pv.poll() and removed == [sp]


# ----------------------------------------------------------------------
# Vraie fenêtre : préécoute rendue, Shift+N, Ctrl+L / F5 avec Undo
# ----------------------------------------------------------------------

@pytest.mark.gui
def test_real_preview_renders_three_stems(live):
    w, ev = live
    pat = w._player._pattern
    keep = (pat._looping, pat._loop_start, pat._loop_end)
    added = []
    real_add = w._audio_driver.add_render_source
    try:
        w._audio_driver.add_render_source = lambda f: added.append(f)
        pat._looping, pat._loop_start, pat._loop_end = True, 0, 16
        pv = mw_audio_process.AudioPreview(w, "gain")
        msg = pv.toggle({"db": 6.0})
        assert msg.startswith("en boucle,") and msg.endswith("Gain +6,0 dB")
        sp = pv.player
        assert added == [sp] and sp.loop
        n = pv._length((0, 16))
        assert set(sp.stems) == {"others", "original", "result"}
        assert all(len(v) == n for v in sp.stems.values())
        o, r = sp.stems["original"], sp.stems["result"]
        # la piste 2 du projet neuf joue aussi des notes : seule la part du
        # clip diffère, de (×2 − ×1) × la rampe (0..0,5) ; au-delà du clip (1 s), rien
        diff = np.abs(r - o)
        clip = int(w._audio_driver.samplerate)
        assert 0.2 < diff[:clip].max() < 0.6 and diff[clip + 10:].max() < 1e-6
        assert pv.toggle({"db": 6.0}) == "arrêtée"
        pat._looping = False
        assert pv.toggle({"db": 6.0}).startswith("en cours,") and not pv.player.loop
        pv.close()
        assert _clip_files(w) == ["Audios/a.wav"]                     # rien d'appliqué
    finally:
        w._audio_driver.add_render_source = real_add
        pat._looping, pat._loop_start, pat._loop_end = keep


@pytest.mark.gui
def test_real_shift_n_opens_normalize(live, monkeypatch):
    w, ev = live
    _Dialog.made.clear()
    monkeypatch.setattr(w, "_audio_dialog_factory", _factory(True, {"peak_db": -6.0}))
    w._key_manager.handle(_key(ord("N"), ord("N"), ctrl=False, shift=True))
    assert _Dialog.made and _Dialog.made[-1].args[0] == "normalize"
    assert w.status[-1] == "Normaliser −6,0 dBFS : 1 clip traité"


@pytest.mark.gui
def test_real_ctrl_l_and_f5_with_undo(live):
    w, ev = live
    pat = w._player._pattern
    r = w._router
    looping = pat._looping
    r._track_mutes[0] = True
    pv = mw_audio_process.AudioPreview(w, "gain")
    pv.toggle_loop({"db": 0.0})
    assert pat._looping is not looping and w._undo.last_entry().title.startswith("Boucle")
    pv.reset_mute_solo({"db": 0.0})
    assert not any(r._track_mutes) and w._undo.last_entry().title == "Réinitialiser Mute / Solo"
    w._undo_action()
    w._undo_action()
    assert pat._looping is looping
    pv.close()


# ----------------------------------------------------------------------
# Raideur des fondus (Phase 9 étape 7c1, tests de 7b1)
# ----------------------------------------------------------------------

@pytest.mark.parametrize("curve", [1.0, 10.0])
def test_fade_over_the_passage_uses_the_curve(abc, curve):
    """Fondu d'ensemble : la raideur des paramètres, sur tout le passage."""
    base, clips = abc
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base))
    done = audio_process.process_jobs(jobs, "fade", {"shape": "in_exp", "curve": curve},
                                      _numbered(base), _ctx(jobs, "fade"))
    b = _data(base, done[1].payload)                                # B : 6 à 8 s sur 0-12 s
    expect = 0.25 * np.expm1(curve * 6 / 12) / np.expm1(curve)
    assert b[0] == pytest.approx(expect, rel=2e-3)


def test_fade_curve_defaults_to_five_in_the_app(win, files):
    """Sans Préférences (avant 7f1) : check_params donne la raideur 5."""
    win._router._track_kinds[0] = "audio"
    ev = win.add_clip(0, rel=_const(files, "f.wav", 1.0, 1), time=0)
    win._audio_process("fade", {"shape": "in_exp"}, "Fade In exponentiel")
    d = _data(files, ev.payload)
    assert d[len(d) // 2] == pytest.approx(np.expm1(2.5) / np.expm1(5.0), rel=2e-3)


# ----------------------------------------------------------------------
# Réglages de l'onglet Traitement (Phase 9 étape 7g1, tests de 7f1)
# ----------------------------------------------------------------------

from types import SimpleNamespace          # noqa: E402

PREF_KEYS = ("process_merge_clips", "process_reverse_separately",
             "process_normalize_one_gain", "process_file_format", "process_fade_curve")


def _cfg(**kw):
    vals = {"process_merge_clips": False, "process_reverse_separately": False,
            "process_normalize_one_gain": False, "process_file_format": "float",
            "process_fade_curve": 5}
    vals.update(kw)
    return SimpleNamespace(**vals)


def test_options_defaults_and_format():
    o = audio_process.Options()
    assert (o.merge, o.reverse_separately, o.normalize_one_gain, o.file_format) == \
        (False, False, False, "float")
    assert o.subtype == "FLOAT" and audio_process.Options(file_format="pcm24").subtype == "PCM_24"
    assert audio_process.Options(file_format="mp3").file_format == "float"
    assert audio_process.Options(merge=1).merge is True


@pytest.mark.parametrize("name, opts, notes", [
    ("gain", {}, []),
    ("gain", {"merge": True}, ["clips fusionnés"]),
    ("reverse", {"reverse_separately": True}, ["chaque clip inversé"]),
    ("gain", {"reverse_separately": True, "normalize_one_gain": True}, []),
    ("normalize", {"normalize_one_gain": True, "merge": True}, ["clips fusionnés", "un seul gain"]),
    ("fade", {"file_format": "pcm24"}, []),
])
def test_options_notes(name, opts, notes):
    assert audio_process.Options(**opts).notes(name) == notes


def test_write_in_24_bits(tmp_path):
    p = str(tmp_path / "x.wav")
    audio_process.write(p, np.full((10, 2), 2.0, np.float32), SR, "PCM_24")
    assert sf.info(p).subtype == "PCM_24"
    assert sf.read(p, dtype="float32")[0].max() <= 1.0                # écrêté
    audio_process.write(p, np.zeros((10, 2), np.float32), SR)
    assert sf.info(p).subtype == "FLOAT"


def test_context_peak_for_one_gain(abc):
    base, clips = abc
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base))
    one = audio_process.Options(normalize_one_gain=True)
    assert audio_process.context(jobs, "normalize", secs, lambda s: s, options=one).peak == 0.5
    assert audio_process.context(jobs, "normalize", secs, lambda s: s).peak is None
    assert audio_process.context(jobs, "gain", secs, lambda s: s, options=one).peak is None
    assert isinstance(audio_process.context(jobs, "gain", secs, lambda s: s).options,
                      audio_process.Options)


def _plan(base, clips, name, params, a=None, b=None, **opts):
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base), a, b)
    return audio_process.plan(jobs, name, params, _numbered(base), secs, lambda s: s / STEP,
                              a, b, audio_process.Options(**opts))


def test_normalize_with_one_gain(abc):
    base, clips = abc
    changes, n = _plan(base, clips, "normalize", {"peak_db": 0.0}, normalize_one_gain=True)
    assert n == 3
    assert [round(float(np.abs(_data(base, c.payload)).max()), 4) for c in changes] == \
        [1.0, 0.5, 0.2]                                             # un seul gain ×2


def test_normalize_one_gain_across_tracks(tmp_path):
    clips = [(0, _clip(_const(tmp_path, "p.wav", 0.4, 1), time=0)),
             (3, _clip(_const(tmp_path, "q.wav", 0.1, 1), time=0))]
    changes, _ = _plan(tmp_path, clips, "normalize", {"peak_db": 0.0}, normalize_one_gain=True)
    assert [round(float(_data(tmp_path, c.payload).max()), 4) for c in changes] == [1.0, 0.25]


def test_reverse_each_clip_in_place(abc):
    base, clips = abc
    _wav(str(base / "Audios" / "a.wav"), _ramp(4 * SR))
    changes, n = _plan(base, clips, "reverse", {}, reverse_separately=True)
    assert [c.time for c in changes] == [0, 48, 80] and all(c.extras == [] for c in changes)
    assert np.allclose(_data(base, changes[0].payload), _ramp(4 * SR)[::-1, 0], atol=1e-6)


def test_reverse_separately_between_limiters_keeps_the_window(abc):
    """Inverser séparé entre limiteurs : seule la partie couverte est
    retournée, dans la fenêtre entière du clip, à sa place."""
    base, clips = abc
    _wav(str(base / "Audios" / "a.wav"), _ramp(4 * SR))
    (c,), _ = _plan(base, clips[:1], "reverse", {}, 16, 32, reverse_separately=True)
    d = _data(base, c.payload)
    src = _ramp(4 * SR)[:, 0]
    assert c.time == 0 and len(d) == 4 * SR
    assert np.allclose(d[:2 * SR], src[:2 * SR], atol=1e-6)
    assert np.allclose(d[2 * SR:], src[2 * SR:][::-1], atol=1e-6)


def test_files_in_24_bits(abc):
    base, clips = abc
    changes, _ = _plan(base, clips, "gain", {"db": 12.0}, file_format="pcm24")
    for c in changes:
        p = str(base / c.payload["file"])
        assert sf.info(p).subtype == "PCM_24"
    assert _data(base, changes[0].payload).max() <= 1.0              # 0,5 × 4 écrêté


@pytest.fixture
def overlap(tmp_path):
    """A 0-4 s stéréo (0,5) ; B 3-5 s mono (0,25, gain 0,5) ; C 8-9 s (0,1)."""
    _wav(str(tmp_path / "Audios" / "b.wav"), np.full((2 * SR, 1), 0.25, np.float32))
    clips = [(0, _clip(_const(tmp_path, "a.wav", 0.5, 4), time=0)),
             (0, _clip("Audios/b.wav", time=24, gain=0.5)),
             (0, _clip(_const(tmp_path, "c.wav", 0.1, 1), time=64))]
    return tmp_path, clips


def test_merge_mixes_the_parts_in_place(overlap):
    base, clips = overlap
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base))
    (m,), cuts = audio_process.merge(jobs, lambda s: s / STEP)
    d = m.read()
    assert (m.track, m.path, m.samplerate, m.secs0, m.length) == (0, None, SR, 0.0, 9 * SR)
    assert d.shape == (9 * SR, 2)                                   # stéréo
    assert d[SR, 0] == pytest.approx(0.5) and d[int(3.5 * SR), 1] == pytest.approx(0.625)
    assert d[int(4.5 * SR), 0] == pytest.approx(0.125)              # B seul, gain appliqué
    assert d[int(6 * SR), 0] == 0.0 and d[int(8.5 * SR), 0] == pytest.approx(0.1)
    assert m.ev.payload == {"file": "", "gain": 1.0, "length": 9 * SR} and m.ev.time == 0
    assert [c.kind for c in cuts] == ["remove"] * 3


def test_merge_resamples_to_the_first_part(tmp_path):
    """Partie à 48 kHz (rampe 0 → 0,5 sur 1 s) dans une piste à 44,1 kHz : à
    2,5 s, la rampe est à mi-course (0,25) une fois rééchantillonnée."""
    _wav(str(tmp_path / "Audios" / "h.wav"), _ramp(48000), sr=48000)
    clips = [(0, _clip(_const(tmp_path, "a.wav", 0.5, 1), time=0)),
             (0, _clip("Audios/h.wav", time=16))]                    # 1 s à 48 kHz, à 2 s
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(tmp_path))
    (m,), _ = audio_process.merge(jobs, lambda s: s / STEP)
    assert m.samplerate == SR and m.length == 3 * SR
    assert m.read()[int(2.5 * SR), 0] == pytest.approx(0.25, abs=1e-3)
    assert m.read()[3 * SR - 1, 0] == pytest.approx(0.5, abs=1e-3)


def test_merge_stereo_when_a_later_part_is(tmp_path):
    """Première partie mono, suivante stéréo : clip fusionné stéréo, mono
    dupliqué."""
    _wav(str(tmp_path / "Audios" / "m.wav"), np.full((SR, 1), 0.3, np.float32))
    st = np.column_stack([np.full(SR, 0.1), np.full(SR, 0.2)]).astype(np.float32)
    _wav(str(tmp_path / "Audios" / "s.wav"), st)
    clips = [(0, _clip("Audios/m.wav", time=0)), (0, _clip("Audios/s.wav", time=8))]
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(tmp_path))
    (m,), _ = audio_process.merge(jobs, lambda s: s / STEP)
    d = m.read()
    assert d.shape[1] == 2
    assert d[SR // 2].tolist() == pytest.approx([0.3, 0.3])
    assert d[int(1.5 * SR)].tolist() == pytest.approx([0.1, 0.2])   # stéréo gardé


def test_merge_cuts_with_limiters(overlap):
    """Limiteurs 1-4,5 s : reste de A [0, 1[ (événement raccourci), reste
    de B [4,5, 5[ (déplacé : B n'a pas de reste avant), C hors passage."""
    base, clips = overlap
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(base), 8, 36)
    (m,), cuts = audio_process.merge(jobs, lambda s: s / STEP)
    a, b = cuts
    assert (a.kind, a.time, a.payload, a.extras) == \
        ("set", 0, {"file": "Audios/a.wav", "gain": 1.0, "length": SR}, [])
    assert (b.kind, b.time, b.payload) == \
        ("set", 36, {"file": "Audios/b.wav", "gain": 0.5, "start": int(1.5 * SR),
                     "length": SR // 2})
    assert m.secs0 == 1.0 and m.length == int(3.5 * SR)


def test_merge_cut_on_both_sides(tmp_path):
    clips = [(0, _clip(_const(tmp_path, "a.wav", 0.5, 4), time=0))]
    jobs, _ = audio_process.clip_jobs(clips, secs, _resolver(tmp_path), 8, 16)
    _merged, (c,) = audio_process.merge(jobs, lambda s: s / STEP)
    assert c.payload["length"] == SR and c.time == 0
    assert c.extras == [({"file": "Audios/a.wav", "gain": 1.0, "start": 2 * SR,
                          "length": 2 * SR}, 16)]


def test_plan_merge_then_process(overlap):
    base, clips = overlap
    changes, n = _plan(base, clips, "gain", {"db": 6.0}, merge=True)
    assert n == 1 and [c.kind for c in changes] == ["remove", "remove", "remove", "add"]
    add = changes[-1]
    d = _data(base, add.payload)
    assert add.payload["gain"] == 1.0 and add.time == 0
    assert d[int(3.5 * SR)] == pytest.approx(0.625 * 10 ** 0.3, rel=1e-4)


def test_plan_merge_and_reverse_mirror(overlap):
    base, clips = overlap
    changes, _ = _plan(base, clips, "reverse", {}, merge=True)
    add = changes[-1]
    assert add.kind == "add" and add.time == 0 and add.extras == []  # seul clip : miroir = place
    assert _data(base, add.payload)[int(0.5 * SR)] == pytest.approx(0.1)   # C au début


def test_apply_changes_remove_and_add(overlap):
    base, clips = overlap
    tape = [[ev for _t, ev in clips], []]
    changes, _ = _plan(base, clips, "gain", {"db": 0.0}, 8, 36, merge=True)
    audio_process.apply_changes(tape, changes, lambda p, t: _clip(p["file"], time=t))
    assert clips[2][1] in tape[0]                                   # C hors passage : gardé
    assert len(tape[0]) == 4
    added = changes[-1].ev
    assert added in tape[0] and added.payload == changes[-1].payload and added.time == 8


def test_changed_tape_leaves_the_events_alone(overlap):
    base, clips = overlap
    tape = [[ev for _t, ev in clips]]
    keep = [(ev.time, dict(ev.payload)) for ev in tape[0]]
    changes, _ = _plan(base, clips, "gain", {"db": 0.0}, 8, 36, merge=True)
    made = lambda p, t: _clip(p["file"], time=t)                    # noqa: E731
    out = audio_process.changed_tape(tape, changes, made)
    assert [(ev.time, ev.payload) for ev in tape[0]] == keep and len(tape[0]) == 3
    assert out[0][0] is not clips[0][1] and clips[2][1] in out[0]
    assert sorted(e.time for e in out[0]) == [0, 8, 36, 64]
    assert changes[-1].ev not in out[0]                             # copie du clip fusionné
    # sans limiteurs : les trois clips retirés, seule la copie du clip fusionné
    changes, _ = _plan(base, clips, "gain", {"db": 0.0}, merge=True)
    out = audio_process.changed_tape(tape, changes, made)
    assert len(out[0]) == 1 and out[0][0].payload["file"] == changes[-1].payload["file"]
    assert len(tape[0]) == 3


# --- mixin ---------------------------------------------------------------

def test_mixin_options_from_the_preferences(win):
    assert win._audio_process_options().merge is False              # sans _cfg
    win._cfg = _cfg(process_merge_clips=True, process_file_format="pcm24")
    o = win._audio_process_options()
    assert (o.merge, o.file_format) == (True, "pcm24")


def test_mixin_params_add_the_fade_curve(win):
    assert win._audio_process_params("fade", {"shape": "in_exp"}) == {"shape": "in_exp"}
    win._cfg = _cfg(process_fade_curve=8)
    assert win._audio_process_params("fade", {"shape": "in_exp"}) == \
        {"shape": "in_exp", "curve": 8.0}
    assert win._audio_process_params("fade", {"shape": "in_exp", "curve": 2.0})["curve"] == 2.0
    assert win._audio_process_params("gain", {"db": 3.0}) == {"db": 3.0}


def test_mixin_fade_uses_the_preferred_curve(win, files):
    win._router._track_kinds[0] = "audio"
    ev = win.add_clip(0, rel=_const(files, "f.wav", 1.0, 1), time=0)
    win._cfg = _cfg(process_fade_curve=1)
    win._audio_process("fade", {"shape": "in_exp"}, "Fade In exponentiel")
    d = _data(files, ev.payload)
    assert d[len(d) // 2] == pytest.approx(np.expm1(0.5) / np.expm1(1.0), rel=2e-3)


def test_mixin_merge_and_notes(win, overlap):
    base, clips = overlap
    win._project_path = str(base / "p.gvp")
    win._router._track_kinds[0] = "audio"
    win._player._pattern._tape[0] = [ev for _t, ev in clips]
    win._cfg = _cfg(process_merge_clips=True)
    assert win._audio_process("gain", {"db": 0.0}, "Gain +0,0 dB") == 1
    tape = win._player._pattern._tape[0]
    assert len(tape) == 1 and tape[0].payload["gain"] == 1.0
    assert win.undo == ["Traitement : Gain +0,0 dB"]
    assert win.status == ["Gain +0,0 dB : 1 clip traité (clips fusionnés)"]


@pytest.mark.parametrize("prefs, name, params, note", [
    ({"process_reverse_separately": True}, "reverse", {}, " (chaque clip inversé)"),
    ({"process_normalize_one_gain": True}, "normalize", {"peak_db": 0.0}, " (un seul gain)"),
    ({"process_normalize_one_gain": True}, "gain", {"db": 1.0}, ""),
])
def test_mixin_status_notes(win, prefs, name, params, note):
    win._router._track_kinds[0] = "audio"
    win.add_clip(0)
    win._cfg = _cfg(**prefs)
    win._audio_process(name, params, "T")
    assert win.status == ["T : 1 clip traité" + note]


def test_preview_with_merge_is_what_ok_applies(pwin, overlap):
    base, clips = overlap
    pwin._project_path = str(base / "p.gvp")
    pwin._player._pattern._tape[0] = [ev for _t, ev in clips]
    pwin._track_editor.set_lim_left(8)
    pwin._track_editor.set_lim_right(35)
    pwin._cfg = _cfg(process_merge_clips=True, process_file_format="pcm24")
    pv = mw_audio_process.AudioPreview(pwin, "gain")
    jobs, _ = pwin._audio_process_jobs()
    tape = pv._result_tape(jobs, {"db": 3.0})

    def content(ev):
        p = ev.payload
        path = p["file"] if os.path.isabs(p["file"]) else str(base / p["file"])
        data = sf.read(path, dtype="float32")[0]
        start, n = p.get("start", 0), p.get("length")              # C : fichier entier
        stop = None if n is None else start + n
        return round(ev.time, 6), data[start:stop].round(5).tobytes()
    preview = sorted(content(e) for e in tape[0])
    assert all(sf.info(e.payload["file"]).subtype == "PCM_24" for e in tape[0]
               if os.path.isabs(e.payload["file"]))
    pwin._audio_process("gain", {"db": 3.0}, "Gain +3,0 dB")
    assert sorted(content(e) for e in pwin._player._pattern._tape[0]) == preview
    pv.close()


def test_preview_message_has_the_notes(pwin, monkeypatch):
    pwin._cfg = _cfg(process_merge_clips=True)
    pv = mw_audio_process.AudioPreview(pwin, "gain")
    monkeypatch.setattr(pv, "_render", lambda window, tracks, tape=None:
                        np.zeros((pv._length(window), 2), np.float32))
    assert pv.toggle({"db": 0.0}).endswith("Gain +0,0 dB (clips fusionnés)")
    pv.close()


@pytest.mark.gui
def test_real_window_reads_the_preferences(live):
    """Vraie fenêtre : réglages écrits dans les Préférences (fichier isolé
    de la session de tests), lus au traitement."""
    w, ev = live
    cfg = w._cfg
    assert "GROOVYBOXIT_PREFS" in os.environ and cfg.prefs_path == os.environ["GROOVYBOXIT_PREFS"]
    try:
        cfg.save_preferences({"process_file_format": "pcm24", "process_merge_clips": True})
        w._menu_audio_direct("+3 dB")
        assert w.status[-1] == "+3 dB : 1 clip traité (clips fusionnés)"
        (clip,) = [e for e in w._player._pattern._tape[1] if e.etype == ETYPE_AUDIO]
        assert clip is not ev and clip.payload["gain"] == 1.0
        path = os.path.join(os.path.dirname(w._project_path), clip.payload["file"])
        assert sf.info(path).subtype == "PCM_24"
        w._undo_action()
        assert _clip_files(w) == ["Audios/a.wav"]
    finally:
        cfg.save_preferences({k: None for k in PREF_KEYS})


# ----------------------------------------------------------------------
# Annuler d'un dialogue de traitement (Phase 9 étape 11i1, tests de
# l'avenant 11h2) : boucle et F5 du dialogue défaits
# ----------------------------------------------------------------------

def test_dialog_cancel_or_ok_with_the_window_revert(pwin):
    """La fenêtre qui sait défaire (EffectsMixin) : repère pris avant le
    dialogue, défait à l'Annuler seulement."""
    calls = []
    pwin._fx_actions_mark = lambda: calls.append("mark") or "repère"
    pwin._fx_actions_revert = lambda mark: calls.append(("revert", mark))
    pwin._audio_dialog_factory = _factory(False, {"db": 1.0})
    pwin._menu_audio_dialog("gain")
    assert calls == ["mark", ("revert", "repère")]
    assert pwin.status[-1] == "Gain : annulé"
    calls.clear()
    pwin._audio_dialog_factory = _factory(True, {"db": 1.0})
    pwin._menu_audio_dialog("gain")
    assert calls == ["mark"]


def test_dialog_cancel_undoes_loop_and_f5_for_real(pwin):
    """Avec le vrai mécanisme d'EffectsMixin et un vrai UndoManager."""
    from undo_manager import UndoManager
    from ui.mw_effects import EffectsMixin
    pat = pwin._player._pattern
    pwin._undo = UndoManager()
    pwin._mix_undo_last = None
    pwin.mutes = []

    def add_undo(title):
        pwin.undo.append(title)
        pwin._undo.add(title, {"looping": pat._looping, "mutes": list(pwin.mutes)})
    pwin._add_undo = add_undo

    def restore(state):
        pat._looping = state["looping"]
        pwin.mutes = state["mutes"]
    pwin._restore_state = restore
    pwin._key_manager.toggle_loop = lambda: (add_undo("Boucle"),
                                             setattr(pat, "_looping", not pat._looping))
    pwin.mutes = [2]
    pwin._reset_mute_solo = lambda: (add_undo("Réinitialiser Mute / Solo"),
                                     setattr(pwin, "mutes", []))
    pwin._play_toggle = lambda: None
    pwin._fx_actions_mark = EffectsMixin._fx_actions_mark.__get__(pwin)
    pwin._fx_actions_revert = EffectsMixin._fx_actions_revert.__get__(pwin)

    class _D(_Dialog):
        def ShowModal(self):
            pv = self.args[2]
            pv.toggle_loop({"db": 1.0})
            pv.reset_mute_solo({"db": 1.0})
            return wx.ID_OK if self.ok else wx.ID_CANCEL
    pat._looping = False
    pwin._audio_dialog_factory = lambda parent, name, values, preview: _D(
        parent, name, values, preview, False, {"db": 1.0})
    pwin._menu_audio_dialog("gain")
    assert pat._looping is False and pwin.mutes == [2] and pwin._undo.last_entry() is None
    pwin._audio_dialog_factory = lambda parent, name, values, preview: _D(
        parent, name, values, preview, True, {"db": 1.0})
    pwin._menu_audio_dialog("gain")
    assert pat._looping is True and pwin.mutes == []
    assert [e.title for e in reversed(pwin._undo.history_list())][:2] == \
        ["Boucle", "Réinitialiser Mute / Solo"]
