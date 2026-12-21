#python3
"""
    File: src/mediabrowser/filedialogs.py
    Partie wx des commandes de fichiers du navigateur (Phase 9 étape 22h1,
    docs/DESIGN.md § Phase 9 étape 22a1 P6-P9) :
    - CollisionDialog : « 'voix.wav' existe déjà dans <dossier> » —
      Remplacer, Garder les deux, Ignorer, Annuler, case « Pour tous les
      suivants » ;
    - RenameDialog : champ avec le nom, le nom sans l'extension sélectionné ;
    - FileDialogsUI : confirm / collision / ask_name (remplacé en test).
    Pas de crochet clavier sur ces dialogues : Entrée active le bouton qui a
    le focus (GTK).
    Date: Mon, 14/12/2026
    Author: Coolbrother
"""
import os

import wx

from . import fileops
from . import gtk_alert


class CollisionDialog(wx.Dialog):
    """Nom déjà pris : ShowModal rend l'id du bouton ; get_choice() →
    fileops.REPLACE / KEEP_BOTH / SKIP / CANCEL ; get_for_all()."""

    def __init__(self, parent, name, folder, is_dir=False):
        super().__init__(parent, title="Nom déjà pris")
        what = "Le dossier" if is_dir else "Le fichier"
        text = wx.StaticText(self, label=f"{what} « {name} » existe déjà dans {folder}.")
        self._for_all = wx.CheckBox(self, label="Pour &tous les suivants")
        self._buttons = {}
        row = wx.BoxSizer(wx.HORIZONTAL)
        replace = "&Fusionner" if is_dir else "&Remplacer"
        for choice, label in ((fileops.REPLACE, replace), (fileops.KEEP_BOTH, "&Garder les deux"),
                              (fileops.SKIP, "&Ignorer"), (fileops.CANCEL, "Annuler")):
            btn = wx.Button(self, wx.ID_CANCEL if choice == fileops.CANCEL else wx.ID_ANY, label)
            btn.Bind(wx.EVT_BUTTON, lambda e, c=choice: self._end(c))
            self._buttons[choice] = btn
            row.Add(btn, 0, wx.RIGHT, 6)
        self._choice = fileops.CANCEL
        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(text, 0, wx.ALL, 10)
        vbox.Add(self._for_all, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        vbox.Add(row, 0, wx.ALIGN_RIGHT | wx.ALL, 8)
        self.SetSizer(vbox)
        self.Fit()
        self.Centre()
        self._buttons[fileops.REPLACE].SetDefault()
        # rôle « alerte » et message à la suite du titre : Orca lit
        # « … existe déjà dans … » avant le bouton Remplacer (Phase 9
        # étape 27c2 ; sinon le titre seul)
        gtk_alert.as_alert(self, text.GetLabel())
        self._buttons[fileops.REPLACE].SetFocus()

    def _end(self, choice):
        self._choice = choice
        if self.IsModal():
            self.EndModal(wx.ID_CANCEL if choice == fileops.CANCEL else wx.ID_OK)

    def get_choice(self):
        return self._choice

    def get_for_all(self):
        return self._for_all.GetValue()


class RenameDialog(wx.Dialog):
    """F2 : champ « Nouveau nom » ; get_name()."""

    def __init__(self, parent, name):
        super().__init__(parent, title=f"Renommer « {name} »")
        label = wx.StaticText(self, label="&Nouveau nom :")      # avant son champ
        self._text = wx.TextCtrl(self, value=name, size=(360, -1))
        ok = wx.Button(self, wx.ID_OK, "Ok")
        cancel = wx.Button(self, wx.ID_CANCEL, "Annuler")
        ok.SetDefault()
        buttons = wx.StdDialogButtonSizer()
        buttons.AddButton(ok)
        buttons.AddButton(cancel)
        buttons.Realize()
        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
        vbox.Add(self._text, 0, wx.EXPAND | wx.ALL, 10)
        vbox.Add(buttons, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(vbox)
        self.Fit()
        self.Centre()
        self._text.SetFocus()
        stem = os.path.splitext(name)[0] if not name.startswith(".") else name
        end = len(stem) if stem else len(name)
        self._text.SetSelection(0, end)
        wx.CallAfter(self._select, end)          # GTK resélectionne tout au focus

    def _select(self, end):
        if self and self._text:
            self._text.SetSelection(0, end)

    def get_name(self):
        return self._text.GetValue()


class FileDialogsUI:
    """Questions des commandes de fichiers, par de vrais dialogues ; un
    objet de même interface les remplace en test."""

    def __init__(self, parent):
        self._parent = parent

    def confirm(self, message, title, default_yes):
        style = wx.YES_NO | wx.ICON_QUESTION | (wx.YES_DEFAULT if default_yes else wx.NO_DEFAULT)
        dlg = wx.MessageDialog(self._parent, message, title, style)
        dlg.SetYesNoLabels("&Oui", "&Non")
        try:
            return dlg.ShowModal() == wx.ID_YES
        finally:
            dlg.Destroy()

    def collision(self, src, dst):
        dlg = CollisionDialog(self._parent, os.path.basename(dst), os.path.dirname(dst),
                              is_dir=os.path.isdir(src) and os.path.isdir(dst))
        try:
            dlg.ShowModal()
            return dlg.get_choice(), dlg.get_for_all()
        finally:
            dlg.Destroy()

    def ask_name(self, name):
        dlg = RenameDialog(self._parent, name)
        try:
            return dlg.get_name() if dlg.ShowModal() == wx.ID_OK else None
        finally:
            dlg.Destroy()
