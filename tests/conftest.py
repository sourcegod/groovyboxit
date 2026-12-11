import sys
import os

# Accessibilité coupée pour TOUT lancement de pytest, pas seulement par
# tools/tests.sh (Phase 9 étape 12i2) : lancées directement, les fenêtres et
# menus de test se déclaraient sur le bus d'accessibilité du bureau et Orca
# montait à 100 % du processeur (trois fois pendant 12h2-12i1, Orca à
# relancer). Avant tout import de wx / GTK.
os.environ.setdefault("NO_AT_BRIDGE", "1")
os.environ.setdefault("GTK_A11Y", "none")

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


@pytest.fixture(scope="session", autouse=True)
def wx_app():
    """Une seule wx.App pour toute la session de tests."""
    import wx
    app = wx.App(False)
    yield app
    app.Destroy()


_APPS = []        # wx.App recréées : gardées (sans référence, elles seraient libérées)


@pytest.fixture(autouse=True)
def wx_app_alive():
    """Une wx.App avant chaque test (Phase 8 étape 17b1) : certains fichiers
    détruisent celle de la session (make_km / teardown, export MIDI) ; les
    tests à vraie fenêtre en recréaient une au passage, si bien qu'en les
    écartant (niveau Intermédiaire) les suivants échouaient (PyNoAppError).
    Chaque test trouve désormais une wx.App, quel que soit l'ordre."""
    import wx
    if wx.GetApp() is None:
        _APPS.append(wx.App(False))
    yield


def _top_windows():
    """Fenêtres lourdes ouvertes : celles qui portent un pilote audio (vraie
    fenêtre principale : moteurs, sons) ; les dialogues sont légers."""
    import wx
    if wx.GetApp() is None:
        return set()
    return {id(w) for w in wx.GetTopLevelWindows() if hasattr(w, "_audio_driver")}


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    item._gbx_windows_before = _top_windows()


@pytest.hookimpl(trylast=True)
def pytest_runtest_teardown(item, nextitem):
    """Fenêtres détruites vraiment supprimées après chaque test (Phase 8
    étape 20e3) : Destroy() ne supprime une fenêtre de premier niveau qu'au
    repos de la boucle d'événements, que pytest ne fait jamais tourner ; la
    vraie fenêtre principale, FluidSynth, sfizz et les sons restaient en
    mémoire jusqu'à la fin du processus (suite en série : 2,6 Go au lieu de
    0,6 Go ; 4 processus en parallèle ont bloqué la machine, 20e2).
    Seulement si le test a laissé une fenêtre lourde (pilote audio) qui
    n'existait pas avant lui :
    un SafeYield par test rallongeait la suite de 51 s à 4 min 30, et les
    fenêtres gardées d'un test à l'autre (fixtures de module) n'ont rien à
    supprimer. (IsBeingDeleted() ne repère pas toutes les fenêtres détruites.)"""
    import gc
    import wx
    if _top_windows() - getattr(item, "_gbx_windows_before", set()):
        wx.SafeYield()
        gc.collect()


@pytest.fixture(scope="session", autouse=True)
def isolated_preferences(tmp_path_factory):
    """Préférences de l'utilisateur hors de ~/.config pendant les tests
    (Phase 8 étape 10b1) : un fichier absent, dans un dossier temporaire."""
    path = tmp_path_factory.mktemp("prefs") / "preferences.json"
    old = os.environ.get("GROOVYBOXIT_PREFS")
    os.environ["GROOVYBOXIT_PREFS"] = str(path)
    yield path
    if old is None:
        os.environ.pop("GROOVYBOXIT_PREFS", None)
    else:
        os.environ["GROOVYBOXIT_PREFS"] = old


@pytest.fixture(scope="session", autouse=True)
def isolated_projects(tmp_path_factory):
    """Dossier des projets hors du vrai PROJECTS pendant les tests (Phase 9
    étape 20b1, § 20a1 T1) : sans lui, une vraie fenêtre qui ne part pas
    d'un projet neuf ouvrait le vrai project_01.gvp de l'utilisateur. Les
    dossiers rangés à côté (EXPORTS…) suivent : sous le même parent."""
    path = tmp_path_factory.mktemp("groovybox") / "PROJECTS"
    old = os.environ.get("GROOVYBOXIT_PROJECTS")
    os.environ["GROOVYBOXIT_PROJECTS"] = str(path)
    yield path
    if old is None:
        os.environ.pop("GROOVYBOXIT_PROJECTS", None)
    else:
        os.environ["GROOVYBOXIT_PROJECTS"] = old


class SyncRenderProgress:
    """Faux dialogue d'avancement du rendu en tâche de fond (Phase 9 étape
    20d1) : le travail tourne dans le fil du test, sans boîte modale (une
    vraie boîte bloquait pytest, 9/14g1). cancel_at : fraction d'avancement
    à laquelle le faux appuie sur Annuler (None : jamais)."""
    cancel_at = None
    opened = []

    def __init__(self, parent, title, job):
        self.title, self.job = title, job
        SyncRenderProgress.opened.append(title)

    def ShowModal(self):
        import wx
        job, at = self.job, SyncRenderProgress.cancel_at
        if at is not None:
            work = job._work

            def watched(progress, cancelled):
                def prog(f):
                    progress(f)
                    if f >= at:
                        job.cancel()
                return work(prog, cancelled)
            job._work = watched
        job.run_here()
        return wx.ID_OK if job.state == "done" else wx.ID_CANCEL

    def Destroy(self):
        pass


@pytest.fixture(autouse=True)
def sync_render_progress(monkeypatch):
    """Jamais de vrai dialogue d'avancement modal dans les tests (20d1)."""
    SyncRenderProgress.cancel_at = None
    SyncRenderProgress.opened = []
    mod = sys.modules.get("ui.mw_freeze")
    if mod is None:
        try:
            import ui.mw_freeze as mod
        except Exception:
            mod = None
    if mod is not None:
        monkeypatch.setattr(mod.TrackFreezeMixin, "_render_progress_factory",
                            SyncRenderProgress)
    yield SyncRenderProgress


@pytest.fixture
def default_projects_dir(monkeypatch):
    """Sans GROOVYBOXIT_PROJECTS, pour un test qui vérifie les dossiers par
    défaut calculés depuis le dossier des projets (Phase 9 étape 20c1) ; le
    test ne doit rien écrire dans ces dossiers."""
    monkeypatch.delenv("GROOVYBOXIT_PROJECTS", raising=False)


# ---------------------------------------------------------------------------
# Garde-fou des tests lents non marqués (Phase 8 étape 17b1, § 17a T7) :
# --slow-guard (niveau Avancé) signale en fin de suite tout test sans marque
# slow / audio / gui qui a pris au moins SLOW_GUARD_SECS (préparation +
# exécution) — il ralentirait le niveau Intermédiaire sans qu'on le voie.
# ---------------------------------------------------------------------------

SLOW_GUARD_SECS = 0.3
# en parallèle (pytest-xdist), les processus se disputent la machine et tout
# s'allonge : seuil plus haut, pour ne signaler que les tests vraiment lents
# (Phase 8 étape 17c1)
SLOW_GUARD_SECS_PARALLEL = 1.0
LEVEL_MARKS = ("slow", "audio", "gui")


def pytest_addoption(parser):
    parser.addoption("--slow-guard", action="store_true", default=False,
                     help="signaler les tests non marqués slow / audio / gui de plus de "
                          f"{SLOW_GUARD_SECS} s")


class SlowGuard:
    """Greffon actif avec --slow-guard : durées lues dans les comptes rendus
    (avec pytest-xdist, ce sont eux qui reviennent des processus vers le
    processus principal, Phase 8 étape 17c1), résumé en fin de suite."""

    def __init__(self, threshold=SLOW_GUARD_SECS):
        self.secs = {}
        self.threshold = threshold

    def pytest_runtest_logreport(self, report):
        if report.when not in ("setup", "call"):
            return
        if any(m in report.keywords for m in LEVEL_MARKS):
            return
        self.secs[report.nodeid] = self.secs.get(report.nodeid, 0.0) + report.duration

    def pytest_terminal_summary(self, terminalreporter):
        slow = sorted(((secs, nid) for nid, secs in self.secs.items()
                       if secs >= self.threshold), reverse=True)
        if not slow:
            return
        terminalreporter.section("Tests lents non marqués (slow / audio / gui)")
        for secs, nid in slow:
            terminalreporter.write_line(f"{secs:5.2f} s  {nid}")
        terminalreporter.write_line(
            f"{len(slow)} test(s) de plus de {self.threshold} s sans marque : les marquer, "
            "ou les accélérer (docs/SPECS.md, Tests).")


def pytest_configure(config):
    if config.getoption("--slow-guard"):
        try:
            parallel = bool(config.getoption("numprocesses"))     # pytest-xdist
        except ValueError:
            parallel = False
        threshold = SLOW_GUARD_SECS_PARALLEL if parallel else SLOW_GUARD_SECS
        config.pluginmanager.register(SlowGuard(threshold), "groovyboxit-slow-guard")


def main_thread_call_after():
    """wx.CallAfter de remplacement pour les tests à vraie fenêtre principale
    (Phase 9 étape 1e2) : synchrone dans le fil principal, comme avant ;
    venu d'un autre fil (chargement du routeur, moteurs), remis au vrai
    CallAfter. Synchrone partout, un fil appelait GTK (barre d'état) hors
    du fil principal : « Fatal Python error: Aborted » au hasard
    (test_audio_tracks_data, niveau Avancé de 1e1).
    Usage : monkeypatch.setattr(wx, "CallAfter", main_thread_call_after())"""
    import threading
    import wx
    real = wx.CallAfter

    def call_after(fn, *a, **k):
        if threading.current_thread() is threading.main_thread():
            return fn(*a, **k)
        return real(fn, *a, **k)
    return call_after
