#python3
"""
    File: tests/test_render_job.py
    Rendu en tâche de fond, sans interface (Phase 9 étape 20e1, tests de
    20d1, docs/DESIGN.md § Phase 9 étape 20a1 T3) — audio.render_job :
    fin normale (résultat, avancement à 1, état), avancement borné et qui
    ne recule pas, annulation (RenderCancelled, travail qui s'arrête de
    lui-même, annulation arrivée après la fin : résultat écarté et discard
    appelé, erreur de discard gardée), erreur (FAILED, error), erreur
    pendant une annulation (CANCELLED), lancement en double refusé, vrai
    fil (start / wait) et fil appelant (run_here), états.
    Date: Fri, 11/12/2026
    Author: Coolbrother
"""
import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

from audio import render_job
from audio.audio_export import RenderCancelled
from audio.render_job import RenderJob, PENDING, RUNNING, DONE, CANCELLED, FAILED


def test_states_are_named():
    assert (PENDING, RUNNING, DONE, CANCELLED, FAILED) == (
        "pending", "running", "done", "cancelled", "failed")


def test_new_job_is_pending():
    job = RenderJob(lambda p, c: 1)
    assert job.state == PENDING and not job.done and job.progress == 0.0
    assert job.result is None and job.error is None and not job.cancel_requested


def test_done_in_the_calling_thread():
    seen = []

    def work(progress, cancelled):
        seen.append(threading.current_thread())
        progress(0.5)
        return "fini"
    job = RenderJob(work)
    job.run_here()
    assert seen == [threading.current_thread()]
    assert job.state == DONE and job.done and job.result == "fini"
    assert job.progress == 1.0 and job.error is None


def test_done_in_a_thread():
    seen, go = [], threading.Event()

    def work(progress, cancelled):
        go.wait(2)
        seen.append(threading.current_thread())
        return 42
    job = RenderJob(work)
    job.start()
    assert job.state == RUNNING and not job.done
    go.set()
    assert job.wait(2)
    assert job.state == DONE and job.result == 42
    assert seen and seen[0] is not threading.current_thread()
    assert seen[0].daemon and seen[0].name == "groovyboxit-render"


def test_progress_is_bounded_and_never_goes_back():
    values = []

    def work(progress, cancelled):
        for f in (0.3, 0.1, -2, 0.6, 7):
            progress(f)
            values.append(job.progress)
        return None
    job = RenderJob(work)
    job.run_here()
    assert values == [0.3, 0.3, 0.3, 0.6, 1.0]


def test_cancel_by_render_cancelled():
    def work(progress, cancelled):
        job.cancel()
        if cancelled():
            raise RenderCancelled()
        return "jamais"
    job = RenderJob(work)
    job.run_here()
    assert job.state == CANCELLED and job.result is None and job.error is None
    assert job.cancel_requested and job.done


def test_cancel_in_a_thread():
    started = threading.Event()

    def work(progress, cancelled):
        started.set()
        while not cancelled():
            threading.Event().wait(0.01)
        raise RenderCancelled()
    job = RenderJob(work)
    job.start()
    assert started.wait(2)
    job.cancel()
    assert job.wait(2) and job.state == CANCELLED


def test_cancel_after_the_work_discards_the_result():
    discarded = []

    def work(progress, cancelled):
        job.cancel()                                   # trop tard : travail fini
        return ["a.wav"]
    job = RenderJob(work, discard=discarded.append)
    job.run_here()
    assert job.state == CANCELLED and job.result is None
    assert discarded == [["a.wav"]]
    assert job.progress < 1.0


def test_discard_error_is_kept():
    def work(progress, cancelled):
        job.cancel()
        return 1

    def discard(result):
        raise OSError("disque")
    job = RenderJob(work, discard=discard)
    job.run_here()
    assert job.state == CANCELLED and isinstance(job.error, OSError)


def test_no_discard_when_done_or_failed():
    discarded = []
    job = RenderJob(lambda p, c: 1, discard=discarded.append)
    job.run_here()

    def boom(p, c):
        raise ValueError("x")
    bad = RenderJob(boom, discard=discarded.append)
    bad.run_here()
    assert discarded == [] and job.state == DONE and bad.state == FAILED


def test_error_is_failed():
    def work(progress, cancelled):
        raise ValueError("patch introuvable")
    job = RenderJob(work)
    job.run_here()
    assert job.state == FAILED and job.done and job.result is None
    assert isinstance(job.error, ValueError) and str(job.error) == "patch introuvable"


def test_error_while_cancelling_is_cancelled():
    def work(progress, cancelled):
        job.cancel()
        raise OSError("fichier coupé")
    job = RenderJob(work)
    job.run_here()
    assert job.state == CANCELLED and isinstance(job.error, OSError)


@pytest.mark.parametrize("first, second", [("start", "start"), ("start", "run_here"),
                                           ("run_here", "start"), ("run_here", "run_here")])
def test_started_twice_is_refused(first, second):
    job = RenderJob(lambda p, c: 1)
    getattr(job, first)()
    job.wait(2)
    with pytest.raises(RuntimeError):
        getattr(job, second)()


def test_wait_with_timeout():
    go = threading.Event()
    job = RenderJob(lambda p, c: go.wait(2))
    job.start()
    assert job.wait(0.01) is False
    go.set()
    assert job.wait(2) is True


def test_module_has_no_wx():
    with open(render_job.__file__, encoding="utf-8") as f:
        text = f.read()
    assert "import wx" not in text and "from ui" not in text
