#python3
"""
    File: tests/test_media_preview_app.py
    Pré-écoute et réglages du navigateur de medias dans l'appli (Phase 9
    étape 22k1, tests de 22j1 ; docs/DESIGN.md § Phase 9 étape 22a1 P10,
    P14, Avancement 22j1 et son essai) :
    - AppConfig : media_autoplay, media_loop, media_volume_db (bornes),
      media_browser_dir, media_dir inchangé ;
    - make_preview : soundfont donnée, absente → celle du système ;
    - _media_previewer : sans pilote, paquet en échec, créée une fois puis
      gardée, soundfont changée aux Préférences ; _media_preview_close ;
    - Insérer un media (vraie fenêtre, navigateur et pré-écoute factices) :
      lecture du pattern arrêtée avant, arguments du navigateur (pré-écoute,
      réglages, annonce), pré-écoute branchée sur le pilote pendant le
      dialogue seulement et déchargée, même en cas d'erreur ; réglages et
      dossier écrits dans les préférences s'ils ont changé, sinon rien,
      erreur d'écriture ignorée ; dossier gardé au démarrage suivant ;
      sans pré-écoute : dossier seul.
    Date: Tue, 15/12/2026
    Author: Coolbrother
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import mediapreview
import ui.mw_media as mw_media
from app_config import AppConfig
from mediabrowser import MediaBrowserDialog
from test_add_tracks_window import _main_window, win, _store          # noqa: F401
from test_media_insert_window import FakeBrowser, FakeMidiDialog, _wav, media   # noqa: F401

pytestmark = pytest.mark.gui


# ----------------------------------------------------------------------
# AppConfig
# ----------------------------------------------------------------------

def _cfg(tmp_path, prefs=None):
    path = tmp_path / "preferences.json"
    if prefs is not None:
        path.write_text(json.dumps(prefs), encoding="utf-8")
    return AppConfig(str(tmp_path / "base"), prefs_path=str(path))


def test_config_defaults(tmp_path):
    cfg = _cfg(tmp_path)
    assert (cfg.media_autoplay, cfg.media_loop, cfg.media_volume_db, cfg.media_browser_dir) \
        == (False, False, 0, "")


def test_config_values(tmp_path):
    cfg = _cfg(tmp_path, {"media_autoplay": True, "media_loop": True, "media_volume_db": -6,
                          "media_browser_dir": "~/sons", "media_dir": "/autre"})
    assert (cfg.media_autoplay, cfg.media_loop, cfg.media_volume_db) == (True, True, -6)
    assert cfg.media_browser_dir == os.path.expanduser("~/sons")
    assert cfg.media_dir == "/autre"                     # clé de l'appli, distincte


@pytest.mark.parametrize("value, kept", [(-100, -40), (50, 12), ("fort", 0), (True, 0), (3, 3)])
def test_config_volume_bounded(tmp_path, value, kept):
    assert _cfg(tmp_path, {"media_volume_db": value}).media_volume_db == kept


def test_config_keys_apart(tmp_path):
    cfg = _cfg(tmp_path, {"media_autoplay": True, "media_loop": False})
    assert (cfg.media_autoplay, cfg.media_loop) == (True, False)
    cfg = _cfg(tmp_path, {"media_autoplay": False, "media_loop": True})
    assert (cfg.media_autoplay, cfg.media_loop) == (False, True)


def test_config_bad_booleans(tmp_path):
    cfg = _cfg(tmp_path, {"media_autoplay": "oui", "media_loop": 1})
    assert cfg.media_autoplay is False and cfg.media_loop is False


# ----------------------------------------------------------------------
# make_preview, _media_previewer
# ----------------------------------------------------------------------

def test_make_preview_soundfont(tmp_path, monkeypatch):
    sf2 = tmp_path / "gm.sf2"
    sf2.write_bytes(b"x")
    monkeypatch.setattr(mediapreview, "find_soundfont", lambda: "/systeme.sf2")
    p = mw_media.make_preview(48000, str(sf2))
    assert p.samplerate == 48000 and p.soundfont == str(sf2)
    assert mw_media.make_preview(44100, str(tmp_path / "absente.sf2")).soundfont == "/systeme.sf2"
    assert mw_media.make_preview(44100, None).soundfont == "/systeme.sf2"


class FakePreview:
    def __init__(self, samplerate, soundfont):
        self.samplerate, self.soundfont, self.calls = samplerate, soundfont, []

    def unload(self):
        self.calls.append("unload")

    def mix_into(self, mix):
        pass

    def close(self):
        self.calls.append("close")


class FakeDriver:
    samplerate = 48000

    def __init__(self):
        self.sources, self.log = [], []

    def add_render_source(self, fn):
        self.sources.append(fn)
        self.log.append("add")

    def remove_render_source(self, fn):
        self.sources = [f for f in self.sources if f != fn]
        self.log.append("remove")


@pytest.fixture
def app(win, media, monkeypatch, tmp_path):
    """Fenêtre avec pilote et pré-écoute factices ; préférences à part
    (fixture media) ; FakeBrowser lit les réglages qu'on lui donne."""
    made = []

    def factory(sr, sf):
        made.append(FakePreview(sr, sf))
        return made[-1]

    driver = FakeDriver()
    monkeypatch.setattr(win, "_audio_driver", driver)
    monkeypatch.setattr(win, "_media_preview_factory", factory)
    monkeypatch.setattr(win, "_media_preview", None)
    sf2 = tmp_path / "gm.sf2"
    sf2.write_bytes(b"x")
    monkeypatch.setattr(win, "_gm_soundfont", str(sf2))
    win.made, win.driver = made, driver
    return win


def test_previewer_without_driver(app, monkeypatch):
    monkeypatch.setattr(app, "_audio_driver", None)
    assert app._media_previewer() is None and app.made == []


def test_previewer_kept_but_not_given_without_driver(app, monkeypatch):
    app._media_previewer()
    monkeypatch.setattr(app, "_audio_driver", None)
    assert app._media_previewer() is None


def test_previewer_created_once_and_kept(app):
    p = app._media_previewer()
    assert p is app.made[0] and (p.samplerate, p.soundfont) == (48000, app._gm_soundfont)
    assert app._media_previewer() is p and len(app.made) == 1


def test_previewer_soundfont_changed(app, tmp_path):
    p = app._media_previewer()
    other = tmp_path / "autre.sf2"
    other.write_bytes(b"x")
    app._gm_soundfont = str(other)
    assert app._media_previewer() is p and p.soundfont == str(other)
    app._gm_soundfont = str(tmp_path / "absente.sf2")             # absente : gardée
    app._media_previewer()
    assert p.soundfont == str(other)


def test_previewer_factory_failure(app, monkeypatch):
    def broken(sr, sf):
        raise ImportError("pas de mediapreview")
    monkeypatch.setattr(app, "_media_preview_factory", broken)
    assert app._media_previewer() is None and app._media_preview is None


def test_preview_close(app):
    p = app._media_previewer()
    app._media_preview_close()
    assert p.calls == ["close"] and app._media_preview is None
    app._media_preview_close()                                   # rien à fermer


# ----------------------------------------------------------------------
# Insérer un media : pré-écoute et réglages
# ----------------------------------------------------------------------

def test_dialog_arguments_and_preview_plugged(app, monkeypatch):
    order = []
    monkeypatch.setattr(app, "_stop_playback_for_render", lambda: order.append("stop"))
    seen = {}

    def show(self):
        order.append("show")
        seen["sources"] = list(app.driver.sources)
        return wx.ID_CANCEL

    monkeypatch.setattr(FakeBrowser, "ShowModal", show)
    app._insert_media_dialog()
    kw = FakeBrowser.seen[0]
    p = app.made[0]
    assert order == ["stop", "show"]                             # pattern arrêté avant
    assert kw["previewer"] is p
    assert (kw["autoplay"], kw["loop"], kw["volume_db"]) == (False, False, 0)
    assert kw["announce"] == app._show_status
    assert seen["sources"] == [p.mix_into]                       # branchée pendant le dialogue
    assert app.driver.sources == [] and app.driver.log == ["add", "remove"]
    assert p.calls == ["unload", "unload"]                       # avant et après


def test_dialog_given_saved_settings(app):
    app._cfg.save_preferences({"media_autoplay": True, "media_loop": False,
                               "media_volume_db": -12})
    FakeBrowser.answer = {"ok": False}
    app._insert_media_dialog()
    kw = FakeBrowser.seen[0]
    assert (kw["autoplay"], kw["loop"], kw["volume_db"]) == (True, False, -12)
    app._cfg.save_preferences({"media_autoplay": False, "media_loop": True})
    app._insert_media_dialog()
    kw = FakeBrowser.seen[1]
    assert (kw["autoplay"], kw["loop"]) == (False, True)


def test_preview_unplugged_even_on_error(app, monkeypatch):
    def show(self):
        raise RuntimeError("boum")
    monkeypatch.setattr(FakeBrowser, "ShowModal", show)
    with pytest.raises(RuntimeError):
        app._insert_media_dialog()
    assert app.driver.sources == [] and app.made[0].calls == ["unload", "unload"]


def test_browser_factory_error_unplugs(app, monkeypatch):
    def broken(*a, **kw):
        raise RuntimeError("navigateur")
    monkeypatch.setattr(app, "_media_browser_factory", broken)
    with pytest.raises(RuntimeError):
        app._insert_media_dialog()
    assert app.driver.sources == []


def test_settings_and_dir_written_when_changed(app, media):
    folder = media / "Sons"
    folder.mkdir()
    FakeBrowser.answer = {"ok": False, "autoplay": True, "loop": True, "volume_db": -6,
                          "dir": str(folder)}
    app._insert_media_dialog()
    cfg = app._cfg
    assert (cfg.media_autoplay, cfg.media_loop, cfg.media_volume_db) == (True, True, -6)
    assert cfg.media_browser_dir == str(folder)
    with open(cfg.prefs_path, encoding="utf-8") as f:
        written = json.load(f)
    assert written == {"media_autoplay": True, "media_loop": True, "media_volume_db": -6,
                       "media_browser_dir": str(folder)}


def test_only_changed_settings_written(app, media, monkeypatch):
    app._cfg.save_preferences({"media_browser_dir": str(media)})
    writes = []
    real = app._cfg.save_preferences
    monkeypatch.setattr(app._cfg, "save_preferences", lambda v: (writes.append(dict(v)), real(v)))
    FakeBrowser.answer = {"ok": False, "dir": str(media)}
    app._insert_media_dialog()
    assert writes == []                                          # rien de changé
    FakeBrowser.answer = {"ok": False, "dir": str(media), "loop": True}
    app._insert_media_dialog()
    assert writes == [{"media_loop": True}]


def test_write_error_ignored(app, monkeypatch, media):
    def fail(values):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(app._cfg, "save_preferences", fail)
    FakeBrowser.answer = {"ok": False, "loop": True}
    assert app._insert_media_dialog() == []


def test_without_preview_dir_only(app, media, monkeypatch):
    monkeypatch.setattr(app, "_audio_driver", None)
    FakeBrowser.answer = {"ok": False, "dir": str(media)}
    app._insert_media_dialog()
    assert FakeBrowser.seen[0]["previewer"] is None
    with open(app._cfg.prefs_path, encoding="utf-8") as f:
        assert json.load(f) == {"media_browser_dir": str(media)}


def test_saved_dir_used_at_next_start(app, media, monkeypatch):
    folder = media / "Gardé"
    folder.mkdir()
    app._cfg.save_preferences({"media_browser_dir": str(folder)})
    monkeypatch.setattr(app, "_media_dir", None)                 # nouveau lancement
    FakeBrowser.answer = {"ok": False}
    app._insert_media_dialog()
    assert FakeBrowser.seen[0]["start"] == str(folder)
    session = media / "Session"
    session.mkdir()
    app._media_dir = str(session)                                # la session l'emporte
    app._insert_media_dialog()
    assert FakeBrowser.seen[1]["start"] == str(session)


def test_saved_dir_vanished_falls_back_to_project(app, media, monkeypatch):
    app._cfg.save_preferences({"media_browser_dir": str(media / "Parti")})
    monkeypatch.setattr(app, "_media_dir", None)
    FakeBrowser.answer = {"ok": False}
    app._insert_media_dialog()
    assert FakeBrowser.seen[0]["start"] == os.path.dirname(app._project_path)


def test_insertion_still_works_with_preview(app, media):
    FakeBrowser.answer = {"paths": [_wav(media / "voix.wav")],
                          "mode": MediaBrowserDialog.ACTION}
    assert app._insert_media_dialog() == [1]
    assert app.driver.sources == []


def test_refused_before_any_preview(app, monkeypatch):
    monkeypatch.setattr(app, "_media_refused", lambda: True)
    assert app._insert_media_dialog() == []
    assert FakeBrowser.seen == [] and app.made == [] and app.driver.log == []
