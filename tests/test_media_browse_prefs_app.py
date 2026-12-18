#python3
"""
    File: tests/test_media_browse_prefs_app.py
    Tri et type de fichiers du navigateur de medias gardés dans l'appli
    (Phase 9 étape 23i1, tests de 23h1 ; docs/DESIGN.md § Phase 9 étape
    23a1 W7, Avancement 23h1) :
    - AppConfig : media_sort (valeurs du paquet, inconnue ou d'un autre
      type : name ; espaces ôtés), media_sort_descending (booléen seul),
      media_filter (texte seul, espaces ôtés) ; MEDIA_SORTS = critères de
      mediabrowser.listing ;
    - Insérer un media, navigateur factice : arguments donnés par les
      préférences (filtre vide → None) ; écrits à la fermeture s'ils ont
      changé, seuls ceux qui ont changé, rien sinon ; première ligne du
      filtre écrite "" ; même sans pré-écoute, même après Ok ;
    - vrai navigateur (ShowModal remplacé) : choix faits dans le dialogue
      écrits, repris à l'ouverture suivante et au lancement suivant ;
      libellé inconnu (format plus proposé) : première ligne, puis ""
      écrit ; rien d'écrit si rien n'a changé.
    Date: Fri, 18/12/2026
    Author: Coolbrother
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

from app_config import AppConfig
from mediabrowser import MediaBrowserDialog, listing
from test_add_tracks_window import _main_window, win, _store          # noqa: F401
from test_media_insert_window import FakeBrowser, FakeMidiDialog, _wav, media   # noqa: F401

pytestmark = pytest.mark.gui

FIRST = "Medias (Audio, MIDI)"          # première ligne de Type de fichiers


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
    assert (cfg.media_sort, cfg.media_sort_descending, cfg.media_filter) == ("name", False, "")


def test_config_sorts_are_the_package_ones():
    assert AppConfig.MEDIA_SORTS == tuple(key for key, _label in listing.SORTS)


@pytest.mark.parametrize("sort", ["name", "size", "date", "ext"])
def test_config_sort_values(tmp_path, sort):
    cfg = _cfg(tmp_path, {"media_sort": sort, "media_sort_descending": True,
                          "media_filter": "MIDI (*.mid, *.midi)"})
    assert (cfg.media_sort, cfg.media_sort_descending, cfg.media_filter) \
        == (sort, True, "MIDI (*.mid, *.midi)")


@pytest.mark.parametrize("value, kept", [("taille", "name"), ("", "name"), (3, "name"),
                                         (None, "name"), ("SIZE", "name"), ([], "name"),
                                         (" size ", "size")])
def test_config_bad_sort(tmp_path, value, kept):
    assert _cfg(tmp_path, {"media_sort": value}).media_sort == kept


@pytest.mark.parametrize("value", ["oui", 1, "true", None])
def test_config_bad_descending(tmp_path, value):
    assert _cfg(tmp_path, {"media_sort_descending": value}).media_sort_descending is False


@pytest.mark.parametrize("value, kept", [(5, ""), (None, ""), (["MIDI"], ""),
                                         ("  MIDI  ", "MIDI")])
def test_config_filter_text_only(tmp_path, value, kept):
    assert _cfg(tmp_path, {"media_filter": value}).media_filter == kept


# ----------------------------------------------------------------------
# Insérer un media, navigateur factice
# ----------------------------------------------------------------------

@pytest.fixture
def app(win, media, monkeypatch):
    """Fenêtre sans pilote (pas de pré-écoute) ; préférences à part
    (fixture media) ; écritures notées dans app.writes."""
    monkeypatch.setattr(win, "_audio_driver", None)
    cfg = win._cfg
    real = cfg.save_preferences
    win.writes = []
    monkeypatch.setattr(cfg, "save_preferences",
                        lambda values: (win.writes.append(dict(values)), real(values)))
    return win


def _written(app):
    with open(app._cfg.prefs_path, encoding="utf-8") as f:
        return json.load(f)


def test_first_time_arguments(app):
    FakeBrowser.answer = {"ok": False}
    app._insert_media_dialog()
    kw = FakeBrowser.seen[0]
    assert (kw["sort"], kw["descending"], kw["filter_label"]) == ("name", False, None)
    assert "filter_index" not in kw                    # le libellé fait foi (23h1)


def test_arguments_from_preferences(app):
    app._cfg.save_preferences({"media_sort": "date", "media_sort_descending": True,
                               "media_filter": "MIDI"})
    FakeBrowser.answer = {"ok": False}
    app._insert_media_dialog()
    kw = FakeBrowser.seen[0]
    assert (kw["sort"], kw["descending"], kw["filter_label"]) == ("date", True, "MIDI")


def test_choices_written_when_changed(app, media):
    FakeBrowser.answer = {"ok": False, "dir": str(media), "sort": ("size", True),
                          "filter": "MIDI"}
    app._insert_media_dialog()
    assert app.writes == [{"media_browser_dir": str(media), "media_sort": "size",
                           "media_sort_descending": True, "media_filter": "MIDI"}]
    cfg = app._cfg
    assert (cfg.media_sort, cfg.media_sort_descending, cfg.media_filter) == ("size", True, "MIDI")


def test_nothing_written_when_unchanged(app, media):
    FakeBrowser.answer = {"ok": False, "dir": str(media)}
    app._insert_media_dialog()                           # dossier seul la première fois
    app.writes.clear()
    app._insert_media_dialog()
    assert app.writes == []


@pytest.mark.parametrize("answer, written", [
    ({"sort": ("date", False)}, {"media_sort": "date"}),
    ({"sort": ("name", True)}, {"media_sort_descending": True}),
    ({"filter": "Audio"}, {"media_filter": "Audio"}),
])
def test_only_changed_choice_written(app, media, answer, written):
    FakeBrowser.answer = {"ok": False, "dir": str(media)}
    app._insert_media_dialog()
    app.writes.clear()
    FakeBrowser.answer = dict(answer, ok=False, dir=str(media))
    app._insert_media_dialog()
    assert app.writes == [written]


def test_back_to_first_filter_line_written_empty(app, media):
    app._cfg.save_preferences({"media_browser_dir": str(media), "media_filter": "MIDI"})
    app.writes.clear()
    FakeBrowser.answer = {"ok": False, "dir": str(media), "filter": FIRST}
    app._insert_media_dialog()
    assert app.writes == [{"media_filter": ""}]
    assert _written(app)["media_filter"] == "" and app._cfg.media_filter == ""


def test_written_after_ok_with_insertion(app, media):
    path = _wav(media / "voix.wav")
    FakeBrowser.answer = {"dir": str(media), "paths": [path], "sort": ("ext", True)}
    assert app._insert_media_dialog() != []
    assert (app._cfg.media_sort, app._cfg.media_sort_descending) == ("ext", True)


def test_written_with_preview_settings(app, media, monkeypatch):
    """Avec pré-écoute : un seul enregistrement, réglages et tri ensemble."""
    class Preview:
        def unload(self): pass
        def mix_into(self, mix): pass

    class Driver:
        samplerate = 48000
        def add_render_source(self, fn): pass
        def remove_render_source(self, fn): pass

    monkeypatch.setattr(app, "_audio_driver", Driver())
    monkeypatch.setattr(app, "_media_preview", Preview())
    FakeBrowser.answer = {"ok": False, "dir": str(media), "loop": True, "sort": ("size", False)}
    app._insert_media_dialog()
    assert app.writes == [{"media_browser_dir": str(media), "media_loop": True,
                           "media_sort": "size"}]


# ----------------------------------------------------------------------
# Vrai navigateur
# ----------------------------------------------------------------------

class RealBrowser(MediaBrowserDialog):
    """Vrai navigateur ; ShowModal : choix faits par act(dlg), valeurs
    notées, puis Annuler."""
    act = None
    seen = []

    def ShowModal(self):
        if RealBrowser.act is not None:
            RealBrowser.act(self)
        RealBrowser.seen.append((self.get_sort(), self.get_filter(), self.get_filter_label()))
        return wx.ID_CANCEL


@pytest.fixture
def real(app, monkeypatch):
    monkeypatch.setattr(app, "_media_browser_factory", RealBrowser)
    monkeypatch.setattr(RealBrowser, "act", None)
    monkeypatch.setattr(RealBrowser, "seen", [])
    return app


def _choose(sort, descending, filter_start):
    def act(dlg):
        dlg.set_sort(next(i for i, (k, d, _l) in enumerate(dlg._sorts)
                          if k == sort and d == descending))
        dlg.set_filter(next(i for i, f in enumerate(dlg._filters) if f[0].startswith(filter_start)))
    return act


def test_real_browser_first_line_nothing_written(real):
    real._insert_media_dialog()
    (sort, index, label), = RealBrowser.seen
    assert (sort, index, label) == (("name", False), 0, FIRST)
    assert all("media_sort" not in w and "media_filter" not in w for w in real.writes)


def test_real_browser_choices_kept_then_at_next_start(real, tmp_path):
    RealBrowser.act = _choose("size", True, "MIDI")
    real._insert_media_dialog()
    midi = RealBrowser.seen[0][2]
    assert midi.startswith("MIDI")
    prefs = _written(real)
    assert (prefs["media_sort"], prefs["media_sort_descending"], prefs["media_filter"]) \
        == ("size", True, midi)
    RealBrowser.act = None
    real._insert_media_dialog()                          # rouvert : repris
    assert RealBrowser.seen[1] == (("size", True), RealBrowser.seen[0][1], midi)
    nxt = AppConfig(str(tmp_path / "base"), prefs_path=real._cfg.prefs_path)   # lancement suivant
    assert (nxt.media_sort, nxt.media_sort_descending, nxt.media_filter) == ("size", True, midi)


def test_real_browser_back_to_name_and_first_line(real):
    RealBrowser.act = _choose("date", False, "MIDI")
    real._insert_media_dialog()
    RealBrowser.act = _choose("name", False, FIRST)
    real._insert_media_dialog()
    prefs = _written(real)
    assert (prefs["media_sort"], prefs["media_filter"]) == ("name", "")
    assert "media_sort_descending" not in prefs          # jamais changé : jamais écrit
    RealBrowser.act = None
    real._insert_media_dialog()
    assert RealBrowser.seen[2] == (("name", False), 0, FIRST)


def test_real_browser_unknown_label_gives_first_line(real):
    real._cfg.save_preferences({"media_filter": "WMA (*.wma)", "media_sort": "ext"})
    real.writes.clear()
    real._insert_media_dialog()
    assert RealBrowser.seen[0] == (("ext", False), 0, FIRST)     # format plus proposé
    assert {"media_filter": ""}.items() <= real.writes[-1].items()
    assert "media_sort" not in real.writes[-1]
