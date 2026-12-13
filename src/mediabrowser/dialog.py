#python3
"""
    File: src/mediabrowser/dialog.py
    Dialogue du navigateur de medias (Phase 9 étape 21b1, docs/DESIGN.md
    § Phase 9 étape 21a1 M2, M3, M12).

    En haut, le dossier courant ; une liste : les dossiers (« Dossier :
    Drums »), puis les fichiers (« * » devant une ligne sélectionnée) ; un
    dossier sans rien de visible montre « Dossier vide », un dossier sans
    fichier du type choisi « Aucun fichier de ce type ». Au clavier, sur la
    liste :
    - Entrée : ouvre le dossier ; sur un media, valide (mode ENTER) ;
    - Retour arrière : dossier parent, curseur sur le dossier quitté ;
    - Shift+Espace : sélectionne / désélectionne la ligne du curseur,
      dossier ou fichier, comme un navigateur de fichiers (select_beep à
      l'ajout, comme la sélection des pistes de GroovyboxIt) ;
    - Ctrl+A : toutes les lignes ; Ctrl+Shift+A : aucune ;
    - changer de dossier vide la sélection.
    Liste « Type de fichiers » (essai de 21b1) : tous les medias, chaque
    type de media, ou « Tous les fichiers (*.*) ». Bouton d'action
    (action_label, par exemple « &Insérer ») : valide en mode ACTION ; case
    à cocher facultative (option_label) ; Annuler, Échap.
    Les medias rendus : les medias de la sélection (ni dossiers ni autres
    fichiers), dans l'ordre de la liste ; sans media sélectionné, celui du
    curseur. Le dialogue n'agit pas lui-même : l'appelant lit get_paths(),
    get_mode(), get_option() ; get_selected() rend toute la sélection
    (dossiers compris, pour de futures commandes de fichiers).

    Entrée sur une ListBox GTK n'arrive pas à EVT_CHAR_HOOK : elle passe par
    EVT_LISTBOX_DCLICK (comme le double clic). EVT_CHAR_HOOK est posé sur la
    liste seule : sur le dialogue, il casserait sous GTK l'activation des
    boutons par Entrée.
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import os

import wx

from . import listing
from .gtk_cursor import select_with_cursor

TYPE_LABELS = {listing.AUDIO: "Audio", listing.MIDI: "MIDI"}


class MediaBrowserDialog(wx.Dialog):
    ENTER = "enter"          # Entrée sur un media
    ACTION = "action"        # bouton d'action
    EMPTY_DIR = "Dossier vide"
    NO_MATCH = "Aucun fichier de ce type"
    DIR_PREFIX = "Dossier : "
    ALL_FILES = "Tous les fichiers (*.*)"

    def __init__(self, parent, start=None, kinds=None, formats=None, title="Medias",
                 action_label="&Insérer", option_label=None, option=False,
                 filter_index=0, bell=None, select_beep=None):
        """start : dossier de départ (absent : dossier personnel) ; kinds :
        {extension: type} des medias (listing.DEFAULT_KINDS) ; formats :
        [(libellé, extensions)] proposés un par un dans le filtre
        (listing.AUDIO_FORMATS) ; action_label :
        bouton d'action (None : pas de bouton) ; option_label, option : case
        à cocher et sa valeur (None : pas de case) ; filter_index : ligne de
        la liste Type de fichiers ; bell : bip d'une touche sans effet ;
        select_beep : bip d'une ligne sélectionnée (wx.Bell par défaut)."""
        super().__init__(parent, title=title,
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self._base_title = title
        self._kinds = listing.DEFAULT_KINDS if kinds is None else dict(kinds)
        self._formats = listing.AUDIO_FORMATS if formats is None else tuple(formats)
        self._filters = self._make_filters()
        self._bell = bell or wx.Bell
        self._select_beep = select_beep or wx.Bell
        self._dir = None
        self._entries = []           # entrées de la liste (vide : ligne d'état)
        self._empty_line = self.EMPTY_DIR
        self._selected = set()       # chemins sélectionnés (dossiers compris)
        self._mode = None
        self._result = []

        self._dir_text = wx.StaticText(self, label="")
        self._list = wx.ListBox(self, style=wx.LB_SINGLE, size=(460, 300))
        self._list.Bind(wx.EVT_CHAR_HOOK, self._on_list_key)
        self._list.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.activate(self._list.GetSelection()))

        filter_label = wx.StaticText(self, label="&Type de fichiers :")   # avant sa liste
        self._filter = wx.Choice(self, choices=[label for label, _k, _a in self._filters])
        self._filter.SetSelection(max(0, min(int(filter_index), len(self._filters) - 1)))
        self._filter.Bind(wx.EVT_CHOICE, lambda e: self.set_filter(self._filter.GetSelection()))

        self._option = None
        if option_label is not None:
            self._option = wx.CheckBox(self, label=option_label)
            self._option.SetValue(bool(option))

        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self._action_btn = None
        if action_label is not None:
            self._action_btn = wx.Button(self, wx.ID_ANY, action_label)
            self._action_btn.Bind(wx.EVT_BUTTON, lambda e: self.do_action())
            btn_sizer.Add(self._action_btn, 0, wx.RIGHT, 6)
        cancel = wx.Button(self, wx.ID_CANCEL, "Annuler")
        btn_sizer.Add(cancel, 0)

        filter_box = wx.BoxSizer(wx.HORIZONTAL)
        filter_box.Add(filter_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        filter_box.Add(self._filter, 1)
        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(self._dir_text, 0, wx.EXPAND | wx.ALL, 8)
        vbox.Add(self._list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        vbox.Add(filter_box, 0, wx.EXPAND | wx.ALL, 8)
        if self._option is not None:
            vbox.Add(self._option, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        vbox.Add(btn_sizer, 0, wx.ALIGN_RIGHT | wx.ALL, 8)
        self.SetSizer(vbox)
        self.Fit()
        self.Centre()

        self.open_dir(listing.start_dir([start]))
        self._list.SetFocus()

    # ------------------------------------------------------------------
    # Filtre
    # ------------------------------------------------------------------

    def _make_filters(self):
        """[(libellé, kinds, all_files)] : tous les medias, chaque type de
        media (s'il y en a plusieurs) suivi de ses formats (« MP3 (*.mp3) »,
        Phase 9 étape 21f2 ; par ordre alphabétique, essai de 21f2 ; un
        format qui couvre tout son type n'est pas répété), tous les
        fichiers."""
        types = list(dict.fromkeys(self._kinds.values()))
        names = [TYPE_LABELS.get(t, t) for t in types]
        filters = [(f"Medias ({', '.join(names)})", self._kinds, False)]
        for t, name in zip(types, names):
            of_type = {e: k for e, k in self._kinds.items() if k == t}
            if len(types) > 1:
                filters.append((name, of_type, False))
            for label, exts in sorted(self._formats, key=lambda f: f[0].lower()):
                kinds = {e: of_type[e] for e in exts if e in of_type}
                if kinds and len(kinds) < len(of_type):
                    pattern = ", ".join("*" + e for e in kinds)
                    filters.append((f"{label} ({pattern})", kinds, False))
        filters.append((self.ALL_FILES, self._kinds, True))
        return filters

    def set_filter(self, index):
        """Choisit la ligne index de Type de fichiers ; dossier relu, la
        sélection gardée pour les lignes encore montrées, curseur sur la
        même ligne si elle l'est encore."""
        index = max(0, min(int(index), len(self._filters) - 1))
        if self._filter.GetSelection() != index:
            self._filter.SetSelection(index)
        entry = self._entry(self._list.GetSelection())
        keep = set(self._selected)
        if self.open_dir(self._dir, focus_name=entry.name if entry else None):
            shown = {e.path for e in self._entries}
            self._selected = keep & shown
            self._relabel()
        return True

    def get_filter(self):
        """Ligne de Type de fichiers (à retenir pour la prochaine ouverture)."""
        return self._filter.GetSelection()

    # ------------------------------------------------------------------
    # Dossier
    # ------------------------------------------------------------------

    def open_dir(self, path, focus_name=None):
        """Montre le dossier path, curseur sur focus_name (sinon la première
        ligne) ; sélection vidée. Dossier illisible : bip, rien de changé
        (sauf au premier dossier : liste vide). Rend vrai si ouvert."""
        _label, kinds, all_files = self._filters[self._filter.GetSelection()]
        try:
            entries = listing.list_dir(path, kinds, all_files)
            empty = not entries and listing.is_empty(path)
        except OSError:
            self._bell()
            if self._dir is None:            # premier dossier : rien à garder
                self._dir = os.path.abspath(path)
                self._entries = []
                self._empty_line = self.EMPTY_DIR
                self._refresh(0)
            return False
        self._dir = os.path.abspath(path)
        self._entries = entries
        self._empty_line = self.EMPTY_DIR if empty else self.NO_MATCH
        self._selected = set()
        row = next((i for i, e in enumerate(entries) if e.name == focus_name), 0)
        self._refresh(row)
        return True

    def go_up(self):
        """Retour arrière : dossier parent, curseur sur le dossier quitté ;
        à la racine : bip. Rend vrai si changé."""
        up = listing.parent_dir(self._dir)
        if up is None:
            self._bell()
            return False
        return self.open_dir(up, focus_name=os.path.basename(self._dir))

    def _refresh(self, row):
        name = os.path.basename(self._dir) or self._dir
        self._dir_text.SetLabel(f"Dossier courant : {self._dir}")
        self.SetTitle(f"{self._base_title} — {name}")
        self._list.Set(self.lines())
        select_with_cursor(self._list, max(0, min(row, self._list.GetCount() - 1)))

    def line(self, entry):
        mark = "* " if entry.path in self._selected else "  "
        return mark + (self.DIR_PREFIX + entry.name if entry.is_dir else entry.name)

    def lines(self):
        return [self.line(e) for e in self._entries] or [self._empty_line]

    # ------------------------------------------------------------------
    # Clavier de la liste
    # ------------------------------------------------------------------

    def _on_list_key(self, event):
        key = event.GetKeyCode()
        ctrl, shift, alt = event.ControlDown(), event.ShiftDown(), event.AltDown()
        if key == wx.WXK_SPACE and shift and not ctrl and not alt:
            self.toggle(self._list.GetSelection())
            return
        if key == ord("A") and ctrl and not alt:
            if shift:
                self.clear_selection()
            else:
                self.select_all()
            return
        if key == wx.WXK_BACK and not (ctrl or shift or alt):
            self.go_up()
            return
        event.Skip()

    def _entry(self, row):
        return self._entries[row] if 0 <= row < len(self._entries) else None

    def _is_media(self, entry):
        return entry is not None and entry.kind not in (listing.DIR, listing.FILE)

    def toggle(self, row):
        """Shift+Espace : sélectionne / désélectionne la ligne row (dossier
        ou fichier) ; ligne d'état : bip. Rend vrai si changé."""
        entry = self._entry(row)
        if entry is None:
            self._bell()
            return False
        if entry.path in self._selected:
            self._selected.discard(entry.path)
        else:
            self._selected.add(entry.path)
            self._select_beep()
        self._list.SetString(row, self.line(entry))
        select_with_cursor(self._list, row)
        return True

    def select_all(self):
        """Ctrl+A : toutes les lignes du dossier ; dossier vide : bip."""
        if not self._entries:
            self._bell()
            return False
        self._selected = {e.path for e in self._entries}
        self._select_beep()
        self._relabel()
        return True

    def clear_selection(self):
        """Ctrl+Shift+A : plus aucune ligne sélectionnée."""
        self._selected = set()
        self._relabel()
        return True

    def _relabel(self):
        row = self._list.GetSelection()
        for i, entry in enumerate(self._entries):
            text = self.line(entry)
            if self._list.GetString(i) != text:
                self._list.SetString(i, text)
        if row != wx.NOT_FOUND:
            select_with_cursor(self._list, row)

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def _chosen(self, row):
        """Medias rendus : les medias sélectionnés, dans l'ordre de la
        liste ; sans media sélectionné, le media de la ligne row ; [] sinon."""
        chosen = [e for e in self._entries if e.path in self._selected and self._is_media(e)]
        if chosen:
            return chosen
        entry = self._entry(row)
        return [entry] if self._is_media(entry) else []

    def activate(self, row):
        """Entrée (ou double clic) sur la ligne row : ouvre un dossier ; sur
        un media, valide en mode ENTER ; ailleurs (autre fichier sans media
        sélectionné, ligne d'état) : bip."""
        entry = self._entry(row)
        if entry is not None and entry.is_dir:
            return self.open_dir(entry.path)
        chosen = self._chosen(row) if entry is not None else []
        if not chosen:
            self._bell()
            return False
        return self._finish(self.ENTER, chosen)

    def do_action(self):
        """Bouton d'action : valide en mode ACTION ; aucun media : bip."""
        chosen = self._chosen(self._list.GetSelection())
        if not chosen:
            self._bell()
            self._list.SetFocus()
            return False
        return self._finish(self.ACTION, chosen)

    def _finish(self, mode, entries):
        self._mode, self._result = mode, list(entries)
        if self.IsModal():
            self.EndModal(wx.ID_OK)
        return True

    # ------------------------------------------------------------------
    # Résultat
    # ------------------------------------------------------------------

    def get_mode(self):
        """ENTER, ACTION, ou None (annulé)."""
        return self._mode

    def get_entries(self):
        """Medias choisis (listing.Entry : name, path, kind)."""
        return list(self._result)

    def get_paths(self):
        return [e.path for e in self._result]

    def get_option(self):
        """Valeur de la case à cocher (None sans case)."""
        return None if self._option is None else self._option.GetValue()

    def get_dir(self):
        """Dossier courant (à retenir pour la prochaine ouverture)."""
        return self._dir

    def get_selected(self):
        """Chemins sélectionnés (dossiers et fichiers), dans l'ordre de la liste."""
        return [e.path for e in self._entries if e.path in self._selected]
