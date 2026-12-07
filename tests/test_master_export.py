#python3
"""
    File: tests/test_master_export.py
    Export via le Master (Phase 9 étape 14i1, tests de 14h1, docs/DESIGN.md
    § Phase 9 étape 14a, M7) :
    - rendu : mix par la chaîne Master (dès le premier échantillon, avant le
      volume global), rien sans effet ni en bypass, effets en bypass
      chacun, description abîmée, échos dans la résonance, pistes séparées
      par leur propre chaîne Master, chaîne fermée et retirée, écoute
      intacte, song ;
    - fenêtre : chaîne Master passée au rendu (copie), pistes séparées avec
      ou sans elle selon la case, choix gardé pour la session, Annuler ;
    - dialogue : case « Pistes séparées via le Master » (défaut, active avec
      les pistes séparées seulement, ordre de tabulation) ;
    - suites de l'essai : nom de dossier pour les pistes séparées seules,
      source Boucle sur tout le pattern, retour du focus.
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np
import pytest
import wx

import track_effects
from audio import audio_export as ax
from pattern import Pattern
from ui.dialogs import AudioExportDialog
from test_audio_export import Live, _pattern, _grid, _render, _fake_timer   # noqa: F401
from test_audio_export_ui import _Window, Dialogs, env, _wait, SOURCES      # noqa: F401
from test_audio_export_ui import stems_env, _stems_window as _ui_stems_window  # noqa: F401
import ui.mw_project as mwp


def _fx(*names_params, bypass=False, active=True):
    fx = track_effects.default()
    for name, params in names_params:
        fx["effects"].append(track_effects.new_effect(name, params))
    fx["bypass"], fx["active"] = bypass, active
    return fx


def _amp(db=-6.0, **kw):
    return _fx(("amplifier", {"db": db}), **kw)


def _peak(res, a=0, b=None):
    return float(np.abs(res.data[a:b]).max())


@pytest.fixture
def live(tmp_path):
    return Live(tmp_path)


@pytest.fixture
def pat():
    p = _pattern()
    _grid(p, 0, 0, 0)
    _grid(p, 1, 1, 4)
    return p


# ---------------------------------------------------------------------------
# Rendu
# ---------------------------------------------------------------------------

def test_without_master_fx_unchanged(live, pat):
    dry = _render(pat, live)
    for fx in (None, track_effects.default(), {}):
        assert np.array_equal(_render(pat, live, master_fx=fx).data, dry.data)


def test_mix_through_master_chain_from_first_sample(live, pat):
    dry = _render(pat, live)
    wet = _render(pat, live, master_fx=_amp(-6.0))
    assert _peak(wet, 0, 200) == pytest.approx(_peak(dry, 0, 200) * 10 ** (-6 / 20), rel=1e-3)
    assert _peak(wet) == pytest.approx(_peak(dry) * 10 ** (-6 / 20), rel=1e-3)
    assert len(wet.data) == len(dry.data)


@pytest.mark.parametrize("fx", [
    _amp(-6.0, bypass=True),                         # chaîne en bypass (F9)
    _amp(-6.0, active=False),                        # effets retirés
    _fx(("amplifier", {"db": -6.0}), ("distortion", {})),
])
def test_bypassed_master_chain_unchanged(live, pat, fx):
    if len(fx["effects"]) == 2:                      # tous les effets en bypass (Ctrl+F9)
        for e in fx["effects"]:
            e["bypass"] = True
    dry = _render(pat, live)
    assert np.array_equal(_render(pat, live, master_fx=fx).data, dry.data)


def test_one_effect_bypassed_other_heard(live, pat):
    fx = _fx(("amplifier", {"db": -6.0}), ("amplifier", {"db": -6.0}))
    fx["effects"][0]["bypass"] = True
    dry = _render(pat, live)
    wet = _render(pat, live, master_fx=fx)
    assert _peak(wet) == pytest.approx(_peak(dry) * 10 ** (-6 / 20), rel=1e-3)


def test_damaged_master_fx_renders_without_effect(live, pat):
    fx = {"effects": [{"name": "amplifier", "params": {"db": "beaucoup"}, "bypass": False}],
          "active": True, "bypass": False}
    dry = _render(pat, live)
    assert np.array_equal(_render(pat, live, master_fx=fx).data, dry.data)


def test_master_echoes_in_the_tail(live):
    p = _pattern()
    _grid(p, 0, 0, 0)
    dry = _render(p, live, end=ax.END_TAIL)
    wet = _render(p, live, end=ax.END_TAIL,
                  master_fx=_fx(("delay", {"time_ms": 400.0, "feedback": 50.0, "mix": 50.0})))
    assert wet.tail_samples > dry.tail_samples
    assert len(wet.data) > len(dry.data)
    assert _peak(wet, len(dry.data)) > 1e-3          # échos après la fin du son sec


def test_master_chain_after_track_mix_before_volume(live, pat):
    """Volume global après la chaîne : −6 dB de la chaîne et volume 50 %
    s'ajoutent, quel que soit l'ordre (amplificateur linéaire) ; mais une
    distorsion entend le niveau d'avant le volume global."""
    dist = _fx(("distortion", {}))
    loud = _render(pat, live, master_fx=dist, master_volume=1.0)
    soft = _render(pat, live, master_fx=dist, master_volume=0.5)
    assert np.allclose(soft.data, loud.data * 0.5, atol=1e-5)


def test_stem_through_its_own_master_chain(live, pat):
    stem = _render(pat, live, tracks={0}, master_fx=_amp(-6.0))
    plain = _render(pat, live, tracks={0})
    assert _peak(stem) == pytest.approx(_peak(plain) * 10 ** (-6 / 20), rel=1e-3)


def test_live_driver_untouched(live, pat):
    _render(pat, live, master_fx=_amp(-6.0))
    assert live.driver.master_chain is None


def test_session_closes_master_chain(live):
    fx = _amp(-6.0)
    s = ax._Session(live.router, 44100, 1.0, master_fx=fx)
    chain = s._master_chain
    assert s.mixer.master_chain is chain and chain is not None
    assert s.fx_memory() >= 1
    s.close()
    assert s.mixer.master_chain is None and s._master_chain is None


def test_session_without_effect_has_no_master_chain(live):
    s = ax._Session(live.router, 44100, 1.0, master_fx=track_effects.default())
    try:
        assert s._master_chain is None and s.mixer.master_chain is None
        assert s.fx_memory() == 0
    finally:
        s.close()


def test_steady_state_loop_through_master_chain(live, pat):
    """Fin « Boucle » (régime établi, END_LOOP) : passages rendus par une
    session à part, elle aussi par la chaîne Master."""
    dry = _render(pat, live, end=ax.END_LOOP)
    wet = _render(pat, live, end=ax.END_LOOP, master_fx=_amp(-6.0))
    assert wet.looped and wet.passes == dry.passes
    assert _peak(wet) == pytest.approx(_peak(dry) * 10 ** (-6 / 20), rel=1e-3)


@pytest.mark.parametrize("fx", [
    _fx(("amplifier", {"db": -6.0}), ("distortion", {})),        # tous en bypass
    {"effects": [{"name": "amplifier", "params": {"db": "beaucoup"}, "bypass": False}],
     "active": True, "bypass": False},                            # description abîmée
])
def test_session_without_heard_effect_has_no_master_chain(live, fx):
    if len(fx["effects"]) == 2:
        for e in fx["effects"]:
            e["bypass"] = True
    s = ax._Session(live.router, 44100, 1.0, master_fx=fx)
    try:
        assert s._master_chain is None and s.mixer.master_chain is None
    finally:
        s.close()


def test_song_through_master_chain(live, pat):
    from test_audio_export import _render_song
    dry = _render_song([pat], live)
    wet = _render_song([pat], live, master_fx=_amp(-6.0))
    assert _peak(wet) == pytest.approx(_peak(dry) * 10 ** (-6 / 20), rel=1e-3)


# ---------------------------------------------------------------------------
# Fenêtre : paramètres du rendu
# ---------------------------------------------------------------------------

def _stems_window(tmp_path):
    """Fenêtre de test_audio_export_ui à pistes 0 et 2 non vides, chaîne
    Master à −6 dB."""
    win = _ui_stems_window(tmp_path, tracks=(0, 2))
    win._master_fx = _amp(-6.0)
    return win


def test_master_fx_passed_as_a_copy(tmp_path, env):
    env.install(Dialogs(path=str(tmp_path / "a.wav")))
    win = _stems_window(tmp_path)
    win._export_audio()
    _wait(win)
    fx = env.rendered[0]["master_fx"]
    assert fx == win._master_fx and fx is not win._master_fx


def test_window_without_master_passes_no_effect(tmp_path, env):
    env.install(Dialogs(path=str(tmp_path / "a.wav")))
    win = _Window(str(tmp_path))
    win._export_audio()
    _wait(win)
    assert env.rendered[0]["master_fx"] == track_effects.default()


@pytest.mark.parametrize("via, expected", [(True, "chaîne"), (False, None)])
def test_stems_with_or_without_master(tmp_path, stems_env, via, expected):
    env = stems_env
    env.install(Dialogs(path=str(tmp_path / "a.wav"), output=2, stems_master=via))
    win = _stems_window(tmp_path)
    win._export_audio()
    _wait(win)
    mix, *stems = env.rendered
    assert mix["master_fx"] == win._master_fx                 # le mix : toujours
    assert [s["tracks"] for s in stems] == [{0}, {2}]
    for s in stems:
        assert (s["master_fx"] == win._master_fx) if expected else s["master_fx"] is None


def test_stems_choice_kept_for_the_session(tmp_path, stems_env):
    env = stems_env
    d = env.install(Dialogs(path=str(tmp_path / "a.wav"), output=1, stems_master=False))
    win = _stems_window(tmp_path)
    assert win._audio_stems_master is True                     # défaut
    win._export_audio()
    _wait(win)
    assert win._audio_stems_master is False
    env.install(Dialogs(path=str(tmp_path / "b.wav")))
    win._export_audio()
    _wait(win)
    assert d.opts_args is not None


def test_stems_choice_passed_to_the_dialog(tmp_path, env):
    d = env.install(Dialogs(path=str(tmp_path / "a.wav")))
    win = _stems_window(tmp_path)
    win._audio_stems_master = False
    win._export_audio()
    _wait(win)
    assert d.opts_args[2]["stems_via_master"] is False


def test_stems_choice_not_kept_when_cancelled(tmp_path, env):
    env.install(Dialogs(file_ok=False, output=1, stems_master=False))
    win = _stems_window(tmp_path)
    win._export_audio()
    assert win._audio_stems_master is True


# ---------------------------------------------------------------------------
# Dialogue : case « Pistes séparées via le Master »
# ---------------------------------------------------------------------------

def _dialog(**kw):
    kw.setdefault("source_labels", SOURCES)
    return AudioExportDialog(None, **kw)


def test_checkbox_default_and_value():
    dlg = _dialog()
    try:
        cb = dlg._stems_master_cb
        assert cb.GetLabel() == "Pistes séparées via le Master"
        assert dlg.get_stems_via_master() is True
        assert not cb.IsEnabled()                              # Sortie : Mix
    finally:
        dlg.Destroy()
    dlg = _dialog(stems_via_master=False, output_idx=1)
    try:
        assert dlg.get_stems_via_master() is False
        assert dlg._stems_master_cb.IsEnabled()
    finally:
        dlg.Destroy()


@pytest.mark.parametrize("output, enabled", [(0, False), (1, True), (2, True)])
def test_checkbox_follows_the_output(output, enabled):
    dlg = _dialog()
    try:
        dlg._output_lb.SetSelection(output)
        ev = wx.CommandEvent(wx.wxEVT_LISTBOX, dlg._output_lb.GetId())
        ev.SetInt(output)
        dlg._output_lb.GetEventHandler().ProcessEvent(ev)
        assert dlg._stems_master_cb.IsEnabled() is enabled
    finally:
        dlg.Destroy()


def test_checkbox_after_the_output_in_tab_order():
    dlg = _dialog()
    try:
        kids = [c for c in dlg.GetChildren() if not isinstance(c, wx.StaticText)]
        i = kids.index(dlg._output_lb)
        assert kids[i + 1] is dlg._stems_master_cb and kids[i + 2] is dlg._normalize_cb
    finally:
        dlg.Destroy()


# ---------------------------------------------------------------------------
# Suites de l'essai : dossier des pistes, source Boucle, focus
# ---------------------------------------------------------------------------

class _FileDlg:
    seen = {}

    def __init__(self, parent, title, defaultDir="", defaultFile="", wildcard="", style=0):
        _FileDlg.seen = dict(title=title, file=defaultFile, wildcard=wildcard, style=style)
    def ShowModal(self): return wx.ID_OK
    def GetPath(self):   return _FileDlg.path
    def Destroy(self):   pass


@pytest.mark.parametrize("folder", [False, True])
def test_ask_path_file_or_folder(tmp_path, monkeypatch, folder):
    monkeypatch.setattr(mwp.wx, "FileDialog", _FileDlg)
    _FileDlg.path = str(tmp_path / "Pat_01")
    win = _Window(str(tmp_path))
    path = win._ask_audio_export_path(None, "Titre", "Pat_01.wav", folder=folder)
    assert path == str(tmp_path / "Pat_01.wav")                # .wav gardé dans le chemin
    seen = _FileDlg.seen
    if folder:
        assert seen["file"] == "Pat_01" and seen["wildcard"].endswith("|*")
        assert not seen["style"] & wx.FD_OVERWRITE_PROMPT
    else:
        assert seen["file"] == "Pat_01.wav" and seen["wildcard"].endswith("*.wav")
        assert seen["style"] & wx.FD_OVERWRITE_PROMPT
    assert ax.stem_folder(path) == str(tmp_path / "Pat_01")


@pytest.mark.parametrize("output, folder", [(0, False), (1, True), (2, False)])
def test_folder_only_for_stems_alone(tmp_path, monkeypatch, stems_env, output, folder):
    env = stems_env
    env.install(Dialogs(path=str(tmp_path / "a.wav"), output=output))
    asked = []
    win = _stems_window(tmp_path)
    monkeypatch.setattr(win, "_ask_audio_export_path",
                        lambda parent, title, filename, folder=False:
                        asked.append((title, folder)) or str(tmp_path / "a.wav"))
    win._export_audio()
    _wait(win)
    title, got = asked[0]
    assert got is folder
    assert title.endswith(": nom du dossier des pistes…") is folder


@pytest.mark.parametrize("looping, start, end, window", [
    (True, None, None, (0, 63)),                     # boucle sur tout le pattern
    (False, None, None, None),                       # désactivée, sans points
    (False, 16, 32, (0, 63)),                        # désactivée : comme l'écoute
    (True, 16, 32, (16, 31)),
])
def test_loop_window(tmp_path, looping, start, end, window):
    win = _Window(str(tmp_path))
    pat = win._player._pattern
    pat._looping, pat._loop_start, pat._loop_end = looping, start, end
    assert win._loop_export_window() == window


class _Spy:
    def __init__(self):
        self.calls = []


@pytest.fixture
def frames(monkeypatch):
    """Deux vraies fenêtres (principale, Songs), CallLater / CallAfter
    immédiats, SetFocus notés."""
    spy = _Spy()
    main = wx.Frame(None)
    songs = wx.Frame(None)
    main_lb, songs_lb = wx.ListBox(main), wx.ListBox(songs)
    for name, w in (("main", main), ("songs", songs), ("main_lb", main_lb),
                    ("songs_lb", songs_lb)):
        w.SetFocus = (lambda n: lambda: spy.calls.append(n))(name)
    songs.Raise = lambda: spy.calls.append("raise songs")
    monkeypatch.setattr(mwp.wx, "CallLater", lambda ms, fn, *a: fn(*a))
    monkeypatch.setattr(mwp.wx, "CallAfter", lambda fn, *a: fn(*a))
    monkeypatch.setattr(mwp.wx, "IsMainThread", lambda: True)
    yield spy, main, songs, main_lb, songs_lb
    main.Destroy()
    songs.Destroy()


def test_refocus_gives_focus_back_to_the_widget_before(tmp_path, monkeypatch, frames):
    spy, main, songs, main_lb, songs_lb = frames
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: main_lb))
    win = _Window(str(tmp_path))
    win._reader_refocus(songs, songs_lb)
    assert spy.calls == ["raise songs", "songs", "songs_lb"]


def test_refocus_window_activated_even_without_widget(tmp_path, monkeypatch, frames):
    spy, main, songs, main_lb, songs_lb = frames
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: main_lb))
    win = _Window(str(tmp_path))
    win._reader_refocus(songs, main_lb)                # widget d'une autre fenêtre
    assert spy.calls == ["raise songs", "songs"]


def test_refocus_current_focus_kept_without_before(tmp_path, monkeypatch, frames):
    spy, main, songs, main_lb, songs_lb = frames
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: songs_lb))
    win = _Window(str(tmp_path))
    win._reader_refocus(songs)
    assert spy.calls == ["raise songs", "songs", "songs_lb"]


def test_export_remembers_the_focus_before_the_dialogs(tmp_path, monkeypatch, env):
    env.install(Dialogs(path=str(tmp_path / "a.wav")))
    win = _Window(str(tmp_path))
    marker = object()
    monkeypatch.setattr(mwp.wx.Window, "FindFocus", staticmethod(lambda: marker))
    got = []
    monkeypatch.setattr(win, "_reader_refocus", lambda window=None, before=None: got.append(before))
    win._export_audio()
    _wait(win)
    assert got == [marker]
