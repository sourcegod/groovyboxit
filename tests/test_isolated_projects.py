#python3
"""
    File: tests/test_isolated_projects.py
    Dossier des projets imposé par GROOVYBOXIT_PROJECTS (Phase 9 étape 20c1,
    tests de 20b1, docs/DESIGN.md § Phase 9 étape 20a1 T1) :
    - AppConfig.projects_dir : la variable passe avant config.json et les
      préférences ; chemin rendu absolu (~, relatif) ; vide ou blancs :
      ignorée ; dossiers rangés à côté (EXPORTS, banques de l'utilisateur,
      ancien media/sfz, ancien PRESETS de 20b2) qui la suivent ; clé
      explicite de ces dossiers gardée ;
    - garde-fou de la session : la variable posée par conftest désigne un
      dossier temporaire, jamais le vrai PROJECTS ; fixture
      default_projects_dir : la retire pour un test, remise après ;
    - vraie fenêtre principale : dossier des projets et projet de départ
      dans le dossier temporaire.
    Date: Thu, 10/12/2026
    Author: Coolbrother
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

from app_config import AppConfig

ENV = "GROOVYBOXIT_PROJECTS"
REAL_PROJECTS = "/home/com/groovybox/PROJECTS"


def _cfg(tmp_path, data=None, prefs=None):
    os.makedirs(tmp_path / "data", exist_ok=True)
    (tmp_path / "data" / "config.json").write_text(json.dumps(data or {}), encoding="utf-8")
    prefs_path = tmp_path / "prefs.json"
    if prefs is not None:
        prefs_path.write_text(json.dumps(prefs), encoding="utf-8")
    return AppConfig(str(tmp_path), prefs_path=str(prefs_path))


# ---------------------------------------------------------------------------
# AppConfig.projects_dir
# ---------------------------------------------------------------------------

def test_variable_wins_over_config_and_preferences(tmp_path, monkeypatch):
    forced = tmp_path / "forced" / "PROJECTS"
    monkeypatch.setenv(ENV, str(forced))
    cfg = _cfg(tmp_path, {"projects_dir": "/data/a/PROJECTS"},
               {"projects_dir": "/data/b/PROJECTS"})
    assert cfg.projects_dir == str(forced)


def test_without_variable_preferences_then_config(tmp_path, monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    assert _cfg(tmp_path / "1", {"projects_dir": "/data/a/PROJECTS"},
                {"projects_dir": "/data/b/PROJECTS"}).projects_dir == "/data/b/PROJECTS"
    assert _cfg(tmp_path / "2", {"projects_dir": "/data/a/PROJECTS"}).projects_dir \
        == "/data/a/PROJECTS"


def test_home_in_variable_is_expanded(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv(ENV, "~/P")
    assert _cfg(tmp_path).projects_dir == str(tmp_path / "home" / "P")


def test_relative_variable_made_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(ENV, "rel/PROJECTS")
    assert _cfg(tmp_path).projects_dir == str(tmp_path / "rel" / "PROJECTS")


def test_variable_is_stripped(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, f"  {tmp_path / 'P'}  ")
    assert _cfg(tmp_path).projects_dir == str(tmp_path / "P")


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_variable_is_ignored(tmp_path, monkeypatch, value):
    monkeypatch.setenv(ENV, value)
    assert _cfg(tmp_path, {"projects_dir": "/data/a/PROJECTS"}).projects_dir \
        == "/data/a/PROJECTS"


def test_neighbour_folders_follow_the_variable(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, str(tmp_path / "gb" / "PROJECTS"))
    cfg = _cfg(tmp_path, {"projects_dir": "/data/a/PROJECTS"})
    assert cfg.exports_dir == str(tmp_path / "gb" / "EXPORTS")
    assert cfg.user_banks_dir == str(tmp_path / "gb")
    assert cfg.sfz_dir == str(tmp_path / "gb" / "media" / "sfz")       # sans banks/sfz


def test_old_presets_folder_follows_the_variable(tmp_path, monkeypatch):
    # 20b2 : l'ancien preset_01.json, repris sans project_01.gvp
    monkeypatch.setenv(ENV, str(tmp_path / "gb" / "PROJECTS"))
    cfg = _cfg(tmp_path, {"presets_dir": "/data/a/PRESETS"})
    assert cfg.presets_dir == str(tmp_path / "gb" / "PRESETS")


def test_old_presets_folder_without_variable(tmp_path, monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    assert _cfg(tmp_path, {"presets_dir": "/data/a/PRESETS"}).presets_dir == "/data/a/PRESETS"


def test_explicit_neighbour_keys_are_kept(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, str(tmp_path / "gb" / "PROJECTS"))
    cfg = _cfg(tmp_path, {"exports_dir": "/data/x/EXPORTS", "user_banks_dir": "/data/y"})
    assert cfg.exports_dir == "/data/x/EXPORTS"
    assert cfg.user_banks_dir == "/data/y"


# ---------------------------------------------------------------------------
# Garde-fou de la session (conftest)
# ---------------------------------------------------------------------------

def test_session_variable_is_a_temporary_folder(isolated_projects):
    value = os.environ.get(ENV, "")
    assert value == str(isolated_projects)
    assert os.path.realpath(value).startswith(os.path.realpath(tempfile.gettempdir()))
    assert os.path.normpath(value) != REAL_PROJECTS


def test_session_config_never_gives_the_real_folder(tmp_path):
    cfg = _cfg(tmp_path, {"projects_dir": REAL_PROJECTS}, {"projects_dir": REAL_PROJECTS})
    assert cfg.projects_dir == os.environ[ENV]
    assert not cfg.projects_dir.startswith("/home/com/groovybox")
    assert not cfg.user_banks_dir.startswith("/home/com/groovybox")
    assert not cfg.presets_dir.startswith("/home/com/groovybox")


@pytest.mark.usefixtures("default_projects_dir")
def test_default_projects_dir_fixture_removes_the_variable(tmp_path):
    assert ENV not in os.environ
    assert _cfg(tmp_path).projects_dir == REAL_PROJECTS                 # défaut, lu seulement


def test_variable_is_back_after_the_fixture(isolated_projects):
    assert os.environ.get(ENV) == str(isolated_projects)


# ---------------------------------------------------------------------------
# Vraie fenêtre principale
# ---------------------------------------------------------------------------

@pytest.mark.gui
def test_main_window_starts_in_the_temporary_folder(isolated_projects, monkeypatch, tmp_path):
    # préférences neuves : celles de la session peuvent tenir un dernier
    # projet enregistré par un autre test du même processus
    # (test_record_options ; trouvé à l'avenant Phase 9 étape 21f2)
    monkeypatch.setenv("GROOVYBOXIT_PREFS", str(tmp_path / "preferences.json"))
    import wx
    from test_add_tracks_window import _main_window                    # noqa: F401
    if wx.GetApp() is None:
        wx.App(False)
    import ui.main_window as main_window
    w = main_window.MainWindow(no_fluidsynth=True, no_sfizz=True)
    try:
        w._router.wait_loaded()
        assert w._projects_dir == str(isolated_projects)
        path = w._resolve_project_path()
        assert os.path.dirname(path) == str(isolated_projects)
        assert not path.startswith("/home/com/groovybox")
        assert os.path.dirname(w._presets_dir) == os.path.dirname(str(isolated_projects))
    finally:
        w._router.wait_loaded()
        w._midi.close()
        w._audio_driver.close()
        w.Destroy()
