#python3
"""
    File: src/ui/dialogs_effects.py
    Dialogue « Ajouter un effet… » (Ctrl+Shift+F, Phase 9 étape 11f1,
    docs/DESIGN.md § Phase 9 étape 11a, E7), comme dans Reaper ; interface
    provisoire :
    - liste des effets disponibles (registre du paquet effects, genre
      audio) ; Ajouter (bouton, Entrée ou double-clic sur la liste) met
      l'effet à la fin de la chaîne de la piste ;
    - liste des effets de la piste ; Supprimer (bouton ou Suppr sur la
      liste) ; Paramètres… (bouton, Entrée ou double-clic sur la liste :
      dialogue « Paramètres des Effets… », 11h1) ;
    - chaque ajout ou suppression s'entend tout de suite : apply(fx) reçoit
      la nouvelle description de la piste ;
    - Ok : history() donne les opérations dans l'ordre (titre, description
      après l'opération), la fenêtre pose un point d'Undo pour chacune ;
      Annuler ou Échap : la fenêtre remet la chaîne de l'ouverture.
    Accessibilité : libellé créé AVANT son champ (Orca) ; le résultat de
    chaque action s'écrit dans une ligne « Dernière action » (le focus ne
    bouge pas) ; lignes des listes changées sur place (Orca suit) ; Entrée
    hors de la liste des disponibles valide (Ok, bouton par défaut).
    Date: Wed, 02/12/2026
    Author: Coolbrother
"""
import wx

import effects
import track_effects
from .gtk_listbox import select_with_cursor


def effect_label(name):
    """Libellé d'un effet ; son nom s'il est inconnu du registre."""
    return effects.label_of(name) if name in effects.names() else f"{name} (inconnu)"


class AddEffectDialog(wx.Dialog):
    """Chaîne de la piste track (fx : description de l'ouverture). apply :
    appelé à chaque changement avec la nouvelle description ; on_params :
    appelé par Paramètres… avec la position de l'effet choisi."""

    def __init__(self, parent, track, fx, apply=None, on_params=None, kind="audio"):
        super().__init__(parent, title=f"Ajouter un effet — piste {track + 1}")
        self._track = track
        self._fx = track_effects.normalize(fx)
        self._apply, self._on_params = apply, on_params
        self._names = effects.names(kind)
        self._history = []

        avail_lbl = wx.StaticText(self, label="Effets &disponibles :")
        self._avail = wx.ListBox(self, choices=[effects.label_of(n) for n in self._names],
                                 style=wx.LB_SINGLE, size=(320, 140))
        self._avail.SetName("Effets disponibles")
        add_btn = wx.Button(self, label="&Ajouter")
        used_lbl = wx.StaticText(self, label=f"Effets de la &piste {track + 1} :")
        self._used = wx.ListBox(self, choices=[], style=wx.LB_SINGLE, size=(320, 140))
        self._used.SetName(f"Effets de la piste {track + 1}")
        remove_btn = wx.Button(self, label="&Supprimer")
        params_btn = wx.Button(self, label="Pa&ramètres…")
        note_lbl = wx.StaticText(self, label="Dernière action :")
        self._note = wx.TextCtrl(self, style=wx.TE_READONLY, size=(320, -1), value="aucune")
        self._note.SetName("Dernière action")

        sizer = wx.StdDialogButtonSizer()
        ok = wx.Button(self, wx.ID_OK, "OK")
        ok.SetDefault()
        sizer.AddButton(ok)
        sizer.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        sizer.Realize()

        box = wx.BoxSizer(wx.VERTICAL)
        for w in (avail_lbl, self._avail, add_btn, used_lbl, self._used):
            box.Add(w, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 6)
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(remove_btn, 0, wx.RIGHT, 6)
        row.Add(params_btn, 0)
        box.Add(row, 0, wx.LEFT | wx.RIGHT | wx.TOP, 6)
        for w in (note_lbl, self._note):
            box.Add(w, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 6)
        box.Add(sizer, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizerAndFit(box)

        add_btn.Bind(wx.EVT_BUTTON, lambda e: self.add_selected())
        self._avail.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.add_selected())
        remove_btn.Bind(wx.EVT_BUTTON, lambda e: self.remove_selected())
        params_btn.Bind(wx.EVT_BUTTON, lambda e: self.open_params())
        self._used.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.open_params())
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)

        if self._names:
            select_with_cursor(self._avail, 0)
        self._refresh(0 if self._fx["effects"] else None)
        self._avail.SetFocus()

    # ------------------------------------------------------------------
    # État
    # ------------------------------------------------------------------

    def fx(self):
        """Description courante de la piste (copie)."""
        return track_effects.normalize(self._fx)

    def history(self):
        """Opérations dans l'ordre : [(titre d'Undo, description après)]."""
        return list(self._history)

    def note(self):
        return self._note.GetValue()

    def _labels(self):
        return [effect_label(e["name"]) for e in self._fx["effects"]]

    def _refresh(self, select=None):
        """Lignes de la liste de la piste changées sur place (SetString,
        Append, Delete : Orca suit le changement)."""
        labels = self._labels()
        while self._used.GetCount() > len(labels):
            self._used.Delete(self._used.GetCount() - 1)
        while self._used.GetCount() < len(labels):
            self._used.Append("")
        for i, text in enumerate(labels):
            if self._used.GetString(i) != text:
                self._used.SetString(i, text)
        if select is not None and labels:
            select_with_cursor(self._used, max(0, min(len(labels) - 1, select)))

    def _changed(self, title, note):
        self._history.append((title, self.fx()))
        self._note.SetValue(note)
        if self._apply is not None:
            self._apply(self.fx())

    def selected_effect(self):
        i = self._used.GetSelection()
        return i if 0 <= i < len(self._fx["effects"]) else None

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def add(self, name):
        """Ajoute l'effet name à la fin de la chaîne ; rend sa position."""
        self._fx["effects"].append(track_effects.new_effect(name))
        index = len(self._fx["effects"]) - 1
        self._refresh(index)
        label = effects.label_of(name)
        self._changed(f"Effet ajouté : {label}, piste {self._track + 1}",
                      f"Ajouté : {label}, position {index + 1}")
        return index

    def add_selected(self):
        sel = self._avail.GetSelection()
        if 0 <= sel < len(self._names):
            return self.add(self._names[sel])
        return None

    def remove_selected(self):
        """Retire l'effet choisi dans la liste de la piste ; rend son nom."""
        i = self.selected_effect()
        if i is None:
            self._note.SetValue("Aucun effet à supprimer")
            return None
        effect = self._fx["effects"].pop(i)
        count = len(self._fx["effects"])
        self._refresh(min(i, count - 1) if count else None)
        label = effect_label(effect["name"])
        self._changed(f"Effet supprimé : {label}, piste {self._track + 1}",
                      f"Supprimé : {label}")
        return effect["name"]

    def open_params(self):
        """Paramètres… : on_params(position de l'effet choisi)."""
        i = self.selected_effect()
        if i is None:
            self._note.SetValue("Aucun effet choisi")
            return
        if self._on_params is not None:
            msg = self._on_params(i)
            if msg:
                self._note.SetValue(msg)

    def _on_char_hook(self, event):
        """Suppr sur la liste de la piste : Supprimer ; toute autre touche
        suit son chemin (Entrée de la liste des disponibles : double-clic)."""
        if event.GetKeyCode() in (wx.WXK_DELETE, wx.WXK_NUMPAD_DELETE) \
                and not (event.ControlDown() or event.AltDown() or event.ShiftDown()) \
                and wx.Window.FindFocus() is self._used:
            self.remove_selected()
            return
        event.Skip()
