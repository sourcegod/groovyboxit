#python3
"""
    File: src/audio/render_job.py
    Rendu en tâche de fond (Phase 9 étape 20d1, docs/DESIGN.md § Phase 9
    étape 20a1 T3) : un travail long (rendu, écriture des fichiers) dans un
    fil, son avancement et son annulation lus par l'interface.

    Sans wx ni rien de l'appli, pour être porté tel quel en C/C++ avec le
    moteur audio (cible du prototype Python) :
    - RenderJob(work, discard=None) : work(progress, cancelled) -> résultat ;
      progress(fraction 0..1) publie l'avancement, cancelled() -> bool dit
      si l'annulation est demandée (le travail lève alors RenderCancelled,
      ou s'arrête de lui-même) ; discard(résultat) est appelé si
      l'annulation arrive après la fin du travail (résultat écarté :
      fichiers écrits à supprimer) ;
    - start() lance le fil ; cancel() demande l'annulation ; l'interface
      lit progress, done, state, result, error (sondage, jamais de rappel
      dans le fil de l'interface) ;
    - en C++ : std::thread, std::atomic<float> pour progress,
      std::atomic<bool> pour l'annulation et la fin, résultat et erreur
      publiés avant la fin (ordre mémoire release / acquire) ;
    - états : PENDING, RUNNING, DONE, CANCELLED, FAILED.
    Date: Fri, 11/12/2026
    Author: Coolbrother
"""

import threading

from audio.audio_export import RenderCancelled

PENDING, RUNNING, DONE, CANCELLED, FAILED = (
    "pending", "running", "done", "cancelled", "failed")


class RenderJob:

    def __init__(self, work, discard=None):
        self._work = work
        self._discard = discard
        self._progress = 0.0
        self._cancel = threading.Event()
        self._finished = threading.Event()
        self._state = PENDING
        self.result = None
        self.error = None
        self._thread = None

    # --- côté travail (fil du rendu) ----------------------------------

    def _set_progress(self, fraction):
        self._progress = max(self._progress, min(1.0, max(0.0, float(fraction))))

    def _run(self):
        try:
            result = self._work(self._set_progress, self._cancel.is_set)
        except RenderCancelled:
            self._state = CANCELLED
        except Exception as e:                       # erreur rapportée à l'interface
            self.error = e
            self._state = CANCELLED if self._cancel.is_set() else FAILED
        else:
            if self._cancel.is_set():               # annulation arrivée trop tard
                self._state = CANCELLED
                if self._discard is not None:
                    try:
                        self._discard(result)
                    except Exception as e:
                        self.error = e
            else:
                self.result = result
                self._progress = 1.0
                self._state = DONE
        finally:
            self._finished.set()

    # --- côté interface ------------------------------------------------

    def start(self):
        if self._thread is not None:
            raise RuntimeError("travail déjà lancé")
        self._state = RUNNING
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="groovyboxit-render")
        self._thread.start()

    def run_here(self):
        """Le travail dans le fil appelant (tests, ou sans fil possible)."""
        if self._thread is not None:
            raise RuntimeError("travail déjà lancé")
        self._state = RUNNING
        self._thread = threading.current_thread()
        self._run()

    def cancel(self):
        """Demande l'annulation ; le travail s'arrête à son prochain point
        de contrôle."""
        self._cancel.set()

    def wait(self, timeout=None):
        """Vrai si le travail est fini (dans le délai)."""
        return self._finished.wait(timeout)

    @property
    def progress(self):
        return self._progress

    @property
    def cancel_requested(self):
        return self._cancel.is_set()

    @property
    def done(self):
        return self._finished.is_set()

    @property
    def state(self):
        return self._state
