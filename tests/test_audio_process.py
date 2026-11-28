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

from audio import audio_process, audio_takes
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
    (e1, p1), (e2, p2) = done
    assert (e1, e2) == (ev1, ev2) and e1 is ev1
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
        ("+&3 dB", "Ctrl++", "_menu_audio_direct", ("+3 dB",), menu_bar.P),
        ("−3 &dB", "Ctrl+-", "_menu_audio_direct", ("−3 dB",), menu_bar.P),
        ("&Inverser", None, "_menu_audio_direct", ("Inverser",), menu_bar.P),
    ]
    assert not hasattr(menu_bar.MenuBarMixin, "_menu_no_audio_process")


# ----------------------------------------------------------------------
# Vraie fenêtre principale
# ----------------------------------------------------------------------

@pytest.fixture(scope="module")
def main_win():
    from ui.main_window import MainWindow
    win = MainWindow()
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
    menu_bar.run(w, _audio_items()[2])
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
