#python3
"""
    File: tests/test_render_background.py
    Rendu en tâche de fond dans l'appli (Phase 9 étape 20e1, tests de 20d1,
    docs/DESIGN.md § Phase 9 étape 20a1 T3) — vraie fenêtre, projet dans un
    dossier temporaire :
    - vrai RenderProgressDialog (Xvfb) : travail lancé par ShowModal, fin
      normale (ID_OK), Annuler et Échap (vraie touche GDK) : annulation
      demandée, « Annulation… », bouton désactivé, fermé seulement à la fin
      du fil (ID_CANCEL), aucun fil restant ; erreur (ID_CANCEL) ;
      pourcentage affiché ;
    - commandes (faux dialogue synchrone de conftest) : un dialogue par
      commande, titre = action ; annulation à mi-rendu (stems, gel, rendu
      en une seule piste) : ni piste, ni Undo, ni fichier, bip, « … annulé » ;
      erreur de rendu annoncée, rien de changé ; annulation arrivée après
      la fin du travail (fichier supprimé) ; lecture arrêtée avant le rendu
      (position gardée, voix coupées), rien si à l'arrêt ; focus rendu au
      widget du lancement.
    Date: Fri, 11/12/2026
    Author: Coolbrother
"""
import ctypes
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

from audio import audio_export
from audio.audio_export import RenderCancelled
from audio.render_job import RenderJob
from ui.dialogs import RenderProgressDialog
from gtk_keys import send_real_key
from test_add_tracks_window import _main_window, win, _store          # noqa: F401
from test_freeze_window import proj                                    # noqa: F401
import test_render_single_window as single

pytestmark = pytest.mark.gui


def _wavs(tmp_path):
    folder = tmp_path / "Audios"
    if not folder.is_dir():
        return []
    return sorted(f for f in os.listdir(folder) if f.endswith(".wav"))


def _render_threads():
    return [t for t in threading.enumerate() if t.name == "groovyboxit-render"]


# ---------------------------------------------------------------------------
# Vrai dialogue d'avancement
# ---------------------------------------------------------------------------

def _slow(seconds, fail=False):
    def work(progress, cancelled):
        t0 = time.time()
        while time.time() - t0 < seconds:
            if cancelled():
                raise RenderCancelled()
            progress((time.time() - t0) / seconds)
            time.sleep(0.01)
        if fail:
            raise ValueError("patch introuvable")
        return "fini"
    return work


@pytest.fixture
def frame():
    if wx.GetApp() is None:
        wx.App(False)
    f = wx.Frame(None)
    f.Show()
    yield f
    f.Destroy()


def _show(frame, job, action=None, after_ms=150):
    """ShowModal borné : un garde-fou ferme le dialogue après 10 s."""
    dlg = RenderProgressDialog(frame, "Rendu en stems stéréo", job)
    seen = {}
    if action is not None:
        wx.CallLater(after_ms, lambda: action(dlg, seen))
    guard = wx.CallLater(10000, lambda: dlg.IsModal() and dlg.EndModal(-1))
    t0 = time.time()
    try:
        code = dlg.ShowModal()
    finally:
        guard.Stop()
        dlg.Destroy()
    return code, time.time() - t0, seen


def test_real_dialog_done(frame):
    job = RenderJob(_slow(0.3))
    code, _dt, seen = _show(frame, job, lambda d, s: s.update(
        title=d.GetTitle(), focus=wx.Window.FindFocus() is d._cancel_btn,
        text=d._text.GetLabel(), gauge=d._gauge.GetValue()))
    assert code == wx.ID_OK and job.state == "done" and job.result == "fini"
    assert seen["title"] == "Rendu en stems stéréo"
    assert 0 < seen["gauge"] < 100
    assert seen["text"] == f"Rendu en cours : {seen['gauge']} %"         # suit la jauge
    assert _render_threads() == []


def _press_cancel(dlg, seen):
    dlg._cancel_btn.Command(wx.CommandEvent(wx.EVT_BUTTON.typeId, wx.ID_CANCEL))
    seen.update(text=dlg._text.GetLabel(), enabled=dlg._cancel_btn.IsEnabled(),
                modal=dlg.IsModal())


def test_real_dialog_cancel_button(frame):
    job = RenderJob(_slow(5))
    code, dt, seen = _show(frame, job, _press_cancel)
    assert code == wx.ID_CANCEL and job.state == "cancelled" and dt < 3
    assert seen == dict(text="Annulation…", enabled=False, modal=True)
    assert job.done and _render_threads() == []


def test_real_dialog_escape(frame):
    job = RenderJob(_slow(5))

    def esc(dlg, seen):
        dlg._cancel_btn.SetFocus()
        w = ctypes.c_void_p(int(dlg._cancel_btn.GetGtkWidget()))
        send_real_key(w, 8, 0xff1b)
        send_real_key(w, 9, 0xff1b)
    code, dt, _seen = _show(frame, job, esc)
    assert code == wx.ID_CANCEL and job.state == "cancelled" and dt < 3


def test_real_dialog_close_cancels(frame):
    job = RenderJob(_slow(5))
    code, dt, _seen = _show(frame, job, lambda d, s: d.Close())
    assert code == wx.ID_CANCEL and job.state == "cancelled" and dt < 3


def test_real_dialog_waits_for_the_thread(frame):
    """Annuler ne ferme pas tout de suite : le travail finit son pas."""
    def work(progress, cancelled):
        while not cancelled():
            time.sleep(0.01)
        time.sleep(0.4)                                  # pas en cours
        raise RenderCancelled()
    job = RenderJob(work)
    code, dt, _seen = _show(frame, job, _press_cancel)
    assert code == wx.ID_CANCEL and dt >= 0.5 and job.done


def test_real_dialog_error(frame):
    job = RenderJob(_slow(0.1, fail=True))
    code, _dt, _seen = _show(frame, job)
    assert code == wx.ID_CANCEL and job.state == "failed"


# ---------------------------------------------------------------------------
# Commandes : stems, gel
# ---------------------------------------------------------------------------

def test_one_dialog_per_command_titled_by_the_action(win, proj, sync_render_progress):
    win._render_stems()
    win._freeze_tracks(mono=True)
    assert sync_render_progress.opened == ["Rendu en stems stéréo", "Gel mono"]


@pytest.mark.parametrize("command, action", [
    (lambda w: w._render_stems(), "Rendu en stems stéréo"),
    (lambda w: w._freeze_tracks(), "Gel stéréo"),
])
def test_cancel_half_way_changes_nothing(win, proj, sync_render_progress, command, action):
    win._track_editor._sel_tracks = {1, 3}
    sync_render_progress.cancel_at = 0.5                 # après la première piste écrite
    before = [e.title for e in win._undo.history_list()]
    assert command(win) == []
    assert win.statuses[-1] == f"{action} annulé" and win.beeps == [1]
    assert [e.title for e in win._undo.history_list()] == before
    r = win._router
    assert r.num_tracks == 16 and not r.is_frozen(1) and r._track_mutes[1] is False
    assert _wavs(proj) == []                              # fichier de la piste 2 supprimé
    assert win._track_editor._sel_tracks == {1, 3}


def test_error_is_announced_and_changes_nothing(win, proj, monkeypatch):
    def boom(*a, **k):
        raise ValueError("patch introuvable")
    monkeypatch.setattr(audio_export, "render_track", boom)
    assert win._render_stems() == []
    assert win.statuses[-1] == "Rendu en stems stéréo : erreur de rendu (patch introuvable)"
    assert win.beeps == [1] and win._router.num_tracks == 16 and _wavs(proj) == []
    assert win._undo.history_list() == [] or all(
        "Rendu" not in e.title for e in win._undo.history_list())


def test_error_after_a_written_file_removes_it(win, proj, monkeypatch):
    real, calls = audio_export.render_track, []

    def second_fails(*a, **k):
        calls.append(1)
        if len(calls) == 2:
            raise OSError("disque plein")
        return real(*a, **k)
    monkeypatch.setattr(audio_export, "render_track", second_fails)
    win._track_editor._sel_tracks = {1, 3}
    assert win._freeze_tracks() == []
    assert len(calls) == 2 and _wavs(proj) == [] and not win._router.is_frozen(1)
    assert win.statuses[-1] == "Gel stéréo : erreur de rendu (disque plein)"


def test_cancel_arriving_after_the_work_removes_the_files(win, proj, monkeypatch):
    import ui.mw_freeze as mw_freeze
    real_job = mw_freeze.RenderJob

    class LateCancel(real_job):
        def _run(self):
            work = self._work

            def late(progress, cancelled):
                result = work(progress, cancelled)
                self.cancel()                            # Annuler juste après la fin
                return result
            self._work = late
            super()._run()
    monkeypatch.setattr(mw_freeze, "RenderJob", LateCancel)
    assert win._render_stems() == []
    assert win.statuses[-1] == "Rendu en stems stéréo annulé"
    assert _wavs(proj) == [] and win._router.num_tracks == 16


def _late_cancel_job(monkeypatch):
    """RenderJob dont l'annulation arrive juste après la fin du travail."""
    import ui.mw_freeze as mw_freeze
    real_job = mw_freeze.RenderJob

    class LateCancel(real_job):
        def _run(self):
            work = self._work

            def late(progress, cancelled):
                result = work(progress, cancelled)
                self.cancel()
                return result
            self._work = late
            super()._run()
    monkeypatch.setattr(mw_freeze, "RenderJob", LateCancel)


def test_progress_adds_up_over_the_tracks(win, proj, monkeypatch):
    import ui.mw_freeze as mw_freeze
    real_job, real_render = mw_freeze.RenderJob, audio_export.render_track
    sent = []

    class Watched(real_job):
        def _set_progress(self, fraction):
            sent.append(fraction)
            super()._set_progress(fraction)

    def half_then_render(*a, progress=None, **k):
        progress(0.5)
        return real_render(*a, **k)
    monkeypatch.setattr(mw_freeze, "RenderJob", Watched)
    monkeypatch.setattr(audio_export, "render_track", half_then_render)
    win._track_editor._sel_tracks = {1, 3}
    win._render_stems()
    assert sent == [0.25, 0.5, 0.75, 1.0]           # (piste + part de la piste) / 2


def test_done_keeps_the_files(win, proj):
    win._track_editor._sel_tracks = {1, 3}
    assert win._render_stems() == [2, 5]
    assert len(_wavs(proj)) == 2 and win.beeps == []


# ---------------------------------------------------------------------------
# Rendu en une seule piste
# ---------------------------------------------------------------------------

@pytest.fixture
def single_proj(win, tmp_path, monkeypatch):
    monkeypatch.setattr(win, "_project_path", str(tmp_path / "p.gvp"))
    monkeypatch.setattr(win, "_audio_dir", "")
    monkeypatch.setattr(win, "_render_single_dialog_factory", single.FakeDialog)
    monkeypatch.setattr(single.FakeDialog, "answer", dict(ok=True, dest=None, sources=[1, 3],
                                                          mono=False, mute=True))
    monkeypatch.setattr(single.FakeDialog, "seen", [])
    from pattern import TapeEvent, ETYPE_GRID
    live = win._player._pattern
    for t in (1, 3):
        live._tape[t].append(TapeEvent(ETYPE_GRID, payload={"pad": 1, "vel": 100}, time=2))
    win._player._cur_track = 1
    return tmp_path


def test_single_cancelled_changes_nothing(win, single_proj, sync_render_progress):
    sync_render_progress.cancel_at = 0.0
    assert win._render_single_track() is None
    assert sync_render_progress.opened == ["Rendu en une seule piste"]
    assert win.statuses[-1] == "Rendu en une seule piste annulé" and win.beeps == [1]
    assert win._router.num_tracks == 16 and win._router._track_mutes[1] is False
    assert _wavs(single_proj) == [] and win._undo.history_list() == []


def test_single_error(win, single_proj, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("moteur arrêté")
    monkeypatch.setattr(audio_export, "render_tracks", boom)
    assert win._render_single_track() is None
    assert win.statuses[-1] == "Rendu en une seule piste : erreur de rendu (moteur arrêté)"
    assert _wavs(single_proj) == [] and win._router.num_tracks == 16


def test_single_cancel_arriving_after_the_work_removes_the_file(win, single_proj,
                                                                 monkeypatch):
    _late_cancel_job(monkeypatch)
    assert win._render_single_track() is None
    assert win.statuses[-1] == "Rendu en une seule piste annulé"
    assert _wavs(single_proj) == [] and win._router.num_tracks == 16


def test_single_done(win, single_proj):
    assert win._render_single_track() == 4
    assert len(_wavs(single_proj)) == 1 and win._router.num_tracks == 17


# ---------------------------------------------------------------------------
# Lecture arrêtée, focus rendu
# ---------------------------------------------------------------------------

def test_playback_stopped_before_the_render(win, proj, monkeypatch):
    calls = []
    p = win._player
    monkeypatch.setattr(p, "playing", True)

    def pause():
        calls.append(("pause", p.playing))
        p.playing = False
    monkeypatch.setattr(p, "pause_pattern", pause)
    monkeypatch.setattr(win._router, "stop_all_synth_voices", lambda: calls.append("voix"))
    real = audio_export.render_track

    def render(*a, **k):
        calls.append(("rendu", p.playing))
        return real(*a, **k)
    monkeypatch.setattr(audio_export, "render_track", render)
    win._render_stems()
    assert calls[:3] == [("pause", True), "voix", ("rendu", False)]


def test_nothing_stopped_when_not_playing(win, proj, monkeypatch):
    calls = []
    monkeypatch.setattr(win._player, "playing", False)
    monkeypatch.setattr(win._player, "pause_pattern", lambda: calls.append("pause"))
    monkeypatch.setattr(win._router, "stop_all_synth_voices", lambda: calls.append("voix"))
    win._render_stems()
    assert calls == []


@pytest.mark.parametrize("cancel", [False, True])
def test_focus_given_back_to_the_widget_of_the_start(win, proj, monkeypatch,
                                                     sync_render_progress, cancel):
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: win._track_list))
    seen = []
    monkeypatch.setattr(win, "_reader_refocus", lambda *a: seen.append(a))
    if cancel:
        sync_render_progress.cancel_at = 0.0
    win._freeze_tracks()
    assert seen == [(win, win._track_list)]
