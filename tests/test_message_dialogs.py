#python3
"""
    File: tests/test_message_dialogs.py
    Tests — dialogues de message lus en entier par Orca et dialogue Nom déjà
    pris (Phase 9 étape 27c4, tests de 27c2 et 27c3 ; docs/DESIGN.md
    § Phase 9 étape 27c2 A1-A5, § 27c3 N1-N5) : gtk_alert (rôle ATK
    « alert », nom accessible « titre : message », spoken, rien hors d'un
    vrai wx.Dialog ; copie autonome du navigateur identique) ; demande
    d'enregistrer par le vrai chemin (Quitter, Nouveau projet, Ouvrir un
    projet) ; CollisionDialog (boutons proposés, premier au focus et par
    défaut, case Pour tous, Fusionner et « Le dossier », message lu) ;
    FileDialogsUI.collision (sans Remplacer pour un même élément) et
    rename_collision (Garder les deux, Annuler, sans case).
    Date: Mon, 21/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

from mediabrowser import filedialogs, fileops
from mediabrowser import gtk_alert as mb_alert
from mediabrowser.filedialogs import CollisionDialog
from ui import gtk_alert
from ui.dialogs_simple import SaveConfirmDialog
from test_add_tracks_window import _main_window, win   # noqa: F401  (vraie fenêtre)

GTK = "__WXGTK__" in wx.PlatformInfo
pytestmark = pytest.mark.skipif(not GTK, reason="ATK de GTK")

MODULES = [gtk_alert, mb_alert]
MESSAGE = "Le projet a été modifié.\nEnregistrer avant de quitter ?"


@pytest.fixture
def frame():
    f = wx.Frame(None)
    made = []
    f.made = made
    yield f
    for d in made:
        if d:
            d.Destroy()
    f.Destroy()


def _keep(frame, d):
    frame.made.append(d)
    return d


def _labels(d):
    return [w.GetLabel() for w in d.GetChildren() if isinstance(w, wx.Button)]


# ----------------------------------------------------------------------
# gtk_alert
# ----------------------------------------------------------------------

@pytest.mark.parametrize("mod", MODULES)
def test_spoken(mod):
    assert mod.spoken("Quitter", MESSAGE) == \
        "Quitter : Le projet a été modifié. Enregistrer avant de quitter ?"
    assert mod.spoken("", "a\n  b") == "a b"
    assert mod.spoken("T", "  x\n") == "T : x"


@pytest.mark.parametrize("mod", MODULES)
def test_plain_dialog_is_a_frame(frame, mod):
    """Le constat de 27c2 : sans rien, un wx.Dialog n'est qu'une fenêtre."""
    d = _keep(frame, wx.Dialog(frame, title="Titre"))
    assert mod.role(d) == "frame" and mod.name(d) == "Titre"


@pytest.mark.parametrize("mod", MODULES)
def test_as_alert_role_and_name(frame, mod):
    d = _keep(frame, wx.Dialog(frame, title="Quitter"))
    assert mod.as_alert(d, MESSAGE) is True
    assert mod.role(d) == "alert"
    assert mod.name(d) == "Quitter : Le projet a été modifié. Enregistrer avant de quitter ?"
    assert d.GetTitle() == "Quitter"                                  # titre visible inchangé


@pytest.mark.parametrize("mod", MODULES)
def test_as_alert_holds_when_shown(frame, mod):
    d = _keep(frame, wx.Dialog(frame, title="Quitter"))
    mod.as_alert(d, MESSAGE)
    d.Show()
    wx.Yield()
    d.Hide()
    d.Show()
    wx.Yield()
    assert mod.role(d) == "alert" and mod.name(d).startswith("Quitter : Le projet")
    d.Hide()


@pytest.mark.parametrize("mod", MODULES)
def test_as_alert_without_message_keeps_the_title(frame, mod):
    d = _keep(frame, wx.Dialog(frame, title="Titre"))
    assert mod.as_alert(d) is True
    assert mod.role(d) == "alert" and mod.name(d) == "Titre"


@pytest.mark.parametrize("mod", MODULES)
def test_nothing_outside_a_real_dialog(frame, mod):
    """Une fenêtre ordinaire ou un faux objet : rien (jamais d'adresse
    donnée à GTK sans vrai wx.Dialog)."""
    class Fake:
        def GetGtkWidget(self):
            return 1234
    for obj in (frame, Fake(), None):
        assert mod.as_alert(obj, MESSAGE) is False
        assert mod.role(obj) is None and mod.name(obj) is None


@pytest.mark.parametrize("mod", MODULES)
def test_nothing_without_gtk(frame, mod, monkeypatch):
    monkeypatch.setattr(mod, "_libs", False)
    d = _keep(frame, wx.Dialog(frame, title="Titre"))
    assert mod.as_alert(d, MESSAGE) is False and mod.role(d) is None


def test_copy_of_the_browser_is_the_same():
    """Copie autonome : mêmes fonctions, même corps."""
    def body(mod):
        text = open(mod.__file__).read()
        return text[text.index('    Sous wxGTK'):]
    assert body(gtk_alert) == body(mb_alert)


# ----------------------------------------------------------------------
# Demande d'enregistrer : rôle et message, par le vrai chemin
# ----------------------------------------------------------------------

def test_save_confirm_dialog(frame):
    d = _keep(frame, SaveConfirmDialog(frame, MESSAGE, "Quitter"))
    assert gtk_alert.role(d) == "alert"
    assert gtk_alert.name(d) == "Quitter : Le projet a été modifié. Enregistrer avant de quitter ?"
    assert _labels(d) == ["Non", "Annuler", "Oui"]


@pytest.mark.parametrize("call, title, end", [
    ("_new_project", "Nouveau projet", "de créer un nouveau projet ?"),
    ("_open_project", "Ouvrir un projet", "d'ouvrir un autre projet ?"),
])
def test_real_path_new_and_open(win, monkeypatch, call, title, end):
    seen = []

    def show(self):
        seen.append((gtk_alert.role(self), gtk_alert.name(self), self.GetTitle()))
        return wx.ID_CANCEL
    monkeypatch.setattr(SaveConfirmDialog, "ShowModal", show)
    monkeypatch.setattr(SaveConfirmDialog, "Destroy", lambda self: wx.Dialog.Destroy(self))
    win._project_modified = True
    try:
        getattr(win, call)()
    finally:
        win._project_modified = False
    assert seen == [("alert", f"{title} : Le projet a été modifié. Enregistrer avant {end}",
                     title)]


def test_real_path_quit(win, monkeypatch):
    seen = []

    def show(self):
        seen.append((gtk_alert.role(self), gtk_alert.name(self)))
        return wx.ID_CANCEL
    monkeypatch.setattr(SaveConfirmDialog, "ShowModal", show)

    class Close:
        vetoed = False

        def Veto(self):
            Close.vetoed = True
    win._project_modified = True
    try:
        win._on_close(Close())
    finally:
        win._project_modified = False
    assert seen == [("alert", "Quitter : Le projet a été modifié. Enregistrer avant de quitter ?")]
    assert Close.vetoed


# ----------------------------------------------------------------------
# Nom déjà pris
# ----------------------------------------------------------------------

def _focus(d):
    d.Show()
    wx.Yield()
    f = wx.Window.FindFocus()
    d.Hide()
    return f.GetLabel() if f else None


def test_collision_all_buttons(frame):
    d = _keep(frame, CollisionDialog(frame, "a.wav", "/x"))
    assert _labels(d) == ["&Remplacer", "&Garder les deux", "&Ignorer", "Annuler"]
    assert d.GetDefaultItem().GetLabel() == "&Remplacer" and _focus(d) == "&Remplacer"
    assert mb_alert.role(d) == "alert"
    assert mb_alert.name(d) == "Nom déjà pris : Le fichier « a.wav » existe déjà dans /x."
    assert d._for_all is not None and d.get_for_all() is False


def test_collision_folder(frame):
    d = _keep(frame, CollisionDialog(frame, "Kits", "/x", is_dir=True))
    assert _labels(d)[0] == "&Fusionner"
    assert mb_alert.name(d) == "Nom déjà pris : Le dossier « Kits » existe déjà dans /x."


def test_collision_without_replace(frame):
    d = _keep(frame, CollisionDialog(frame, "a.wav", "/x",
                                     choices=(fileops.KEEP_BOTH, fileops.SKIP, fileops.CANCEL)))
    assert _labels(d) == ["&Garder les deux", "&Ignorer", "Annuler"]
    assert d.GetDefaultItem().GetLabel() == "&Garder les deux" and _focus(d) == "&Garder les deux"


def test_collision_rename_choices(frame):
    d = _keep(frame, CollisionDialog(frame, "a.wav", "/x",
                                     choices=(fileops.CANCEL, fileops.KEEP_BOTH), for_all=False))
    assert _labels(d) == ["&Garder les deux", "Annuler"]                   # ordre fixe
    assert d._for_all is None and d.get_for_all() is False
    assert not [w for w in d.GetChildren() if isinstance(w, wx.CheckBox)]


@pytest.mark.parametrize("label, choice", [("&Garder les deux", fileops.KEEP_BOTH),
                                           ("Annuler", fileops.CANCEL)])
def test_collision_buttons_answer(frame, label, choice):
    d = _keep(frame, CollisionDialog(frame, "a.wav", "/x",
                                     choices=(fileops.KEEP_BOTH, fileops.CANCEL), for_all=False))
    btn = [w for w in d.GetChildren() if isinstance(w, wx.Button) and w.GetLabel() == label][0]
    btn.GetEventHandler().ProcessEvent(wx.CommandEvent(wx.EVT_BUTTON.typeId, btn.GetId()))
    assert d.get_choice() == choice


@pytest.fixture
def shown(monkeypatch):
    """ShowModal remplacé : boutons, case, focus et nom lu notés ; répond
    par shown.answer."""
    seen = []

    def show(self):
        foc = _focus(self)
        seen.append({"buttons": _labels(self), "for_all": self._for_all is not None,
                     "focus": foc, "name": mb_alert.name(self)})
        self._choice = show.answer
        return wx.ID_OK
    show.answer = fileops.KEEP_BOTH
    show.seen = seen
    monkeypatch.setattr(CollisionDialog, "ShowModal", show)
    return show


def test_ui_collision_same_element_without_replace(frame, tmp_path, shown):
    a = tmp_path / "a.wav"
    a.write_text("x")
    ui = filedialogs.FileDialogsUI(frame)
    assert ui.collision(str(a), str(a)) == (fileops.KEEP_BOTH, False)
    assert shown.seen == [{"buttons": ["&Garder les deux", "&Ignorer", "Annuler"],
                           "for_all": True, "focus": "&Garder les deux",
                           "name": f"Nom déjà pris : Le fichier « a.wav » existe déjà dans {tmp_path}."}]


def test_ui_collision_same_folder_without_merge(frame, tmp_path, shown):
    sub = tmp_path / "Sub"
    sub.mkdir()
    filedialogs.FileDialogsUI(frame).collision(str(sub), str(sub))
    assert shown.seen[0]["buttons"] == ["&Garder les deux", "&Ignorer", "Annuler"]


def test_ui_collision_elsewhere_keeps_four_buttons(frame, tmp_path, shown):
    a = tmp_path / "a.wav"
    a.write_text("x")
    other = tmp_path / "d"
    other.mkdir()
    (other / "a.wav").write_text("y")
    filedialogs.FileDialogsUI(frame).collision(str(a), str(other / "a.wav"))
    assert shown.seen[0]["buttons"] == ["&Remplacer", "&Garder les deux", "&Ignorer", "Annuler"]
    assert shown.seen[0]["focus"] == "&Remplacer"


@pytest.mark.parametrize("answer", [fileops.KEEP_BOTH, fileops.CANCEL])
def test_ui_rename_collision(frame, tmp_path, shown, answer):
    (tmp_path / "a.wav").write_text("x")
    shown.answer = answer
    got = filedialogs.FileDialogsUI(frame).rename_collision(str(tmp_path / "b.wav"), "a.wav")
    assert got == answer
    assert shown.seen == [{"buttons": ["&Garder les deux", "Annuler"], "for_all": False,
                           "focus": "&Garder les deux",
                           "name": f"Nom déjà pris : Le fichier « a.wav » existe déjà dans {tmp_path}."}]


def test_ui_rename_collision_folder(frame, tmp_path, shown):
    (tmp_path / "Kits").mkdir()
    filedialogs.FileDialogsUI(frame).rename_collision(str(tmp_path / "Old"), "Kits")
    assert shown.seen[0]["name"].startswith("Nom déjà pris : Le dossier « Kits »")
