#python3
"""
    File: src/mediabrowser/dialog.py
    Dialogue du navigateur de medias (Phase 9 étape 21b1, docs/DESIGN.md
    § Phase 9 étape 21a1 M2, M3, M12).

    En haut, le dossier courant ; une liste : les dossiers (« Drums/ » ;
    essai de 22f1 : « Dossier : » répété par Orca à chaque ligne gênait),
    puis les fichiers (« * » devant une ligne sélectionnée) ; un
    dossier sans rien de visible montre « Dossier vide », un dossier sans
    fichier du type choisi « Aucun fichier de ce type ». Au clavier, sur la
    liste :
    - Entrée : ouvre le dossier ; sur un media, valide (mode ENTER) ;
    - Retour arrière : dossier parent, curseur sur le dossier quitté ;
    - Shift+Espace : sélectionne / désélectionne la ligne du curseur,
      dossier ou fichier, comme un navigateur de fichiers (select_beep à
      l'ajout, comme la sélection des pistes de GroovyboxIt) ;
    - Shift+Haut / Shift+Bas (23d1, § 23a1 W4) : lignes qui se suivent ;
      la première sélectionne la ligne du curseur (sans bouger), les
      suivantes avancent en sélectionnant, revenir en arrière désélectionne
      (jusqu'à la ligne de départ comprise) ; une autre touche ou un
      changement de dossier recommence ;
    - lettre (Shift ou non) ou Shift+chiffre (23d1, W3) : ligne suivante
      dont le nom commence par ce qui est tapé, sans casse ; lettres à
      moins d'une seconde : le début s'allonge ; même lettre répétée :
      ligne suivante ;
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

    Pré-écoute (Phase 9 étape 22f1, § 22a1 P4, P10, P12) : avec un objet de
    pré-écoute (previewer=, par exemple mediapreview.Preview ; le paquet ne
    l'importe pas), dans tous les champs du dialogue (pas sur les boutons :
    un crochet clavier y casserait Entrée sous GTK) — essai de 22f1 :
    - Espace (Phase 9 étape 23d1, § 23a1 W2 ; liste, ligne d'état, Trier
      par et Type de fichiers ; ailleurs il reste aux cases, au Volume et
      aux boutons) : Lecture / Pause du media au curseur (un autre media
      que celui chargé : chargé et joué depuis le début) ; Ctrl+Espace :
      depuis le début ; Ctrl+P : Lecture / Arrêt (les touches de Winamp,
      essayées en 23d1, faisaient doublon : retirées) ; hors d'un media
      (dossier, autre fichier, ligne d'état), Espace et Ctrl+P agissent
      sur le media chargé qui joue ou est en pause (avenant 23f2) ;
    - Droite / Gauche : ±1 s, Ctrl+Droite / Gauche : ±5 s (bip au bout ;
      pas dans la ligne d'état, où elles lisent le texte) ;
    - < / > : media précédent / suivant parmi les medias sélectionnés (sans
      sélection : ceux de la liste), le curseur le suit, il est joué ;
    - ( / ) : tempo ±5 BPM d'un fichier MIDI (les audios : plus tard) ;
    - Ctrl+B : case « Lecture automatique » : en lecture ou en pause, le
      media atteint par le curseur est joué après 300 ms sans autre
      mouvement (sur un dossier, le media en cours continue) ; à l'arrêt,
      rien ; Ctrl+L : case « Boucler » ;
    - champ Volume en liste (« Volume −6 dB », Bas = plus fort ; essai de
      22d1) ; ligne d'état en lecture seule (« Play: 0:05 / 0:11 ») ;
      annonces (« Fin », tempo, refus) par le rappel announce de l'hôte.
    La pré-écoute continue en changeant de dossier (Entrée, Retour arrière ;
    essai de 22f1) et s'arrête en fermant le dialogue. Sans previewer : ni cases ni volume, touches de transport :
    bip. Bouton Ok (22f1) : comme Entrée sur la ligne du curseur.

    Commandes de fichiers (Phase 9 étape 22h1, § 22a1 P6-P9 ; filecmds.py,
    fileops.py, filedialogs.py), sur la liste : Ctrl+C / Ctrl+X / Ctrl+V par
    un presse-papier interne (fileops.CLIPBOARD), Suppr : corbeille, Shift+Suppr : suppression définitive (comme sous Windows),
    F2 : renommer ; un nom déjà pris est demandé (Remplacer, Garder les
    deux, Ignorer, Pour tous).

    Tri et relecture (Phase 9 étape 23b1, § 23a1 W5-W7) : liste « Trier
    par » avant la liste des fichiers (Nom, Taille, Date, Extension,
    croissant / décroissant ; dossiers en tête ; par Taille, taille
    totale des dossiers calculée par du, tailles montrées, « Drums/ (5,2
    Go) », « voix.wav (3,2 Mo) ») ; après un changement de dossier, la
    ligne du curseur rendue à Orca (reannounce) ; F5, dans la liste et les
    autres champs : dossier relu (« Liste relue : 12 éléments »), sélection
    et curseur gardés ; tri (sort=, descending=, get_sort()) et filtre
    (filter_label=, get_filter_label() : gardé par son libellé, la liste
    des filtres changeant avec les formats lus) donnés et rendus à l'hôte.

    Champ « Nom du fichier » (Phase 9 étape 23f1, § 23a1 W8), après la
    liste : on tape puis Entrée — nom d'un dossier de la liste (sans
    casse), « .. » ou chemin vers un dossier (« / » dedans, « ~ » au
    début ; relatif : depuis le dossier courant) : ouvert, champ vidé ;
    nom d'un fichier, ou début de nom : curseur dessus, focus à la liste ;
    motif avec * ? [ (fnmatch, sans casse) : les lignes qui y répondent
    deviennent la sélection, curseur sur la première (« 3 éléments
    sélectionnés ») ; rien : bip, « Aucun fichier : voix », texte gardé.
    Dans ce champ, les touches restent au texte, sauf Ctrl+Espace, Ctrl+P,
    Ctrl+B, Ctrl+L et F5.

    Entrée sur une ListBox GTK n'arrive pas à EVT_CHAR_HOOK : elle passe par
    EVT_LISTBOX_DCLICK (comme le double clic). EVT_CHAR_HOOK est posé sur la
    liste seule : sur le dialogue, il casserait sous GTK l'activation des
    boutons par Entrée.
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import fnmatch
import os
import time

import wx

from . import listing
from .filecmds import FileCommandsMixin
from . import fileops
from .filedialogs import FileDialogsUI
from .gtk_cursor import select_with_cursor

TYPE_LABELS = {listing.AUDIO: "Audio", listing.MIDI: "MIDI"}
VOLUME_DB = tuple(range(-40, 13))            # lignes du champ Volume (dB)
SEARCH_DELAY = 1.0                           # Shift+lettre : le début s'allonge (s, 23d1)
AUTOPLAY_MS = 300                            # Lecture automatique : délai sans mouvement
STATUS_MS = 200                              # ligne d'état et fin du media sondées
REANNOUNCE_MS = 250                          # ligne du curseur rendue à Orca après un changement de dossier (23b1)


def volume_line(db):
    """« Volume −6 dB », « Volume 0 dB », « Volume +6 dB »."""
    db = int(db)
    return f"Volume {'−' if db < 0 else '+' if db > 0 else ''}{abs(db)} dB"


class MediaBrowserDialog(FileCommandsMixin, wx.Dialog):
    ENTER = "enter"          # Entrée sur un media
    ACTION = "action"        # bouton d'action
    EMPTY_DIR = "Dossier vide"
    NO_MATCH = "Aucun fichier de ce type"
    DIR_SUFFIX = "/"                       # « Drums/ » (essai de 22f1)
    STOPPED_MODE, PLAYING_MODE, PAUSED_MODE = "stopped", "playing", "paused"
    ALL_FILES = "Tous les fichiers (*.*)"

    def __init__(self, parent, start=None, kinds=None, formats=None, title="Medias",
                 action_label="&Insérer", option_label=None, option=False,
                 filter_index=0, bell=None, select_beep=None, ok_label="&Ok",
                 previewer=None, autoplay=False, loop=False, volume_db=0, announce=None,
                 file_commands=True, clipboard=None, file_ui=None,
                 sort=listing.NAME, descending=False, filter_label=None):
        """start : dossier de départ (absent : dossier personnel) ; kinds :
        {extension: type} des medias (listing.DEFAULT_KINDS) ; formats :
        [(libellé, extensions)] proposés un par un dans le filtre
        (listing.AUDIO_FORMATS) ; action_label :
        bouton d'action (None : pas de bouton) ; option_label, option : case
        à cocher et sa valeur (None : pas de case) ; filter_index : ligne de
        la liste Type de fichiers ; bell : bip d'une touche sans effet ;
        select_beep : bip d'une ligne sélectionnée (wx.Bell par défaut) ;
        ok_label : bouton Ok (None : sans) ; previewer : objet de pré-écoute
        (load, play, toggle, toggle_stop, play_from_start, forward, back,
        stop, unload, set_loop, set_volume_db, change_tempo, transport_text,
        path, loaded, state, ended, error ;
        None : sans pré-écoute) ; autoplay, loop, volume_db : valeurs des
        cases et du volume (l'hôte les garde) ; announce(texte) : annonce de
        l'hôte (barre d'état…) ; file_commands : commandes de fichiers
        (22h1 ; False : leurs touches passent à GTK) ; clipboard, file_ui :
        presse-papier et questions (remplacés en test) ; sort, descending :
        tri (listing.SORTS ; inconnu : Nom croissant) ; filter_label :
        ligne de Type de fichiers donnée par son libellé (inconnu ou None :
        filter_index) — 23b1."""
        super().__init__(parent, title=title,
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self._base_title = title
        self._kinds = listing.DEFAULT_KINDS if kinds is None else dict(kinds)
        self._formats = listing.AUDIO_FORMATS if formats is None else tuple(formats)
        self._filters = self._make_filters()
        self._sorts = [(key, desc, f"{label} ({'décroissant' if desc else 'croissant'})")
                       for key, label in listing.SORTS for desc in (False, True)]
        self._bell = bell or wx.Bell
        self._select_beep = select_beep or wx.Bell
        self._dir = None
        self._entries = []           # entrées de la liste (vide : ligne d'état)
        self._empty_line = self.EMPTY_DIR
        self._selected = set()       # chemins sélectionnés (dossiers compris)
        self._mode = None
        self._result = []
        self._previewer = previewer
        self._announce = announce or (lambda text: None)
        self._autoplay_call = None
        self._reannounce_call = None          # essai de 23b1
        self._timer = None
        self._play_mode = self.STOPPED_MODE   # état retenu (Lecture automatique)
        self._file_commands = bool(file_commands)
        self._clipboard = clipboard or fileops.CLIPBOARD
        self._note = None                     # résultat d'une opération de fichiers (22h1)
        self._anchor = None                   # Shift+Haut/Bas : (ligne, sélection d'avant, sens) — 23d1
        self._search = ""                     # Shift+lettre : début tapé (23d1)
        self._search_time = 0.0
        self._ui = file_ui or FileDialogsUI(self)

        self._dir_text = wx.StaticText(self, label="")
        sort_label = wx.StaticText(self, label="T&rier par :")       # avant sa liste et la liste (23b1)
        self._sort = wx.Choice(self, choices=[label for _k, _d, label in self._sorts])
        self._sort.SetSelection(next((i for i, (k, d, _l) in enumerate(self._sorts)
                                      if k == sort and d == bool(descending)), 0))
        self._sort.Bind(wx.EVT_CHOICE, lambda e: self.set_sort(self._sort.GetSelection()))
        self._sort.Bind(wx.EVT_CHAR_HOOK, self._on_choice_key)
        self._list = wx.ListBox(self, style=wx.LB_SINGLE, size=(460, 300))
        self._list.Bind(wx.EVT_CHAR_HOOK, self._on_list_key)
        self._list.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.activate(self._list.GetSelection()))
        self._list.Bind(wx.EVT_LISTBOX, lambda e: self._cursor_moved())

        self._status = self._autoplay = self._loop = self._volume = None
        if previewer is not None:
            status_label = wx.StaticText(self, label="&État :")       # court pour Orca (essai 22h1)
            self._status = wx.TextCtrl(self, value="Aucun media", style=wx.TE_READONLY)
            self._status.Bind(wx.EVT_SET_FOCUS, self._on_status_focus)
            self._status.Bind(wx.EVT_CHAR_HOOK, lambda e: self._on_field_key(e, status=True))
            self._autoplay = wx.CheckBox(self, label="Lecture &automatique (Ctrl+B)")
            self._autoplay.SetValue(bool(autoplay))
            self._autoplay.Bind(wx.EVT_CHECKBOX, lambda e: self._autoplay_changed())
            self._loop = wx.CheckBox(self, label="&Boucler (Ctrl+L)")
            self._loop.SetValue(bool(loop))
            self._loop.Bind(wx.EVT_CHECKBOX, lambda e: previewer.set_loop(self._loop.GetValue()))
            for field in (self._autoplay, self._loop):
                field.Bind(wx.EVT_CHAR_HOOK, self._on_field_key)
            volume_label = wx.StaticText(self, label="&Volume :")      # avant sa liste
            self._volume = wx.ListBox(self, choices=[volume_line(d) for d in VOLUME_DB],
                                      style=wx.LB_SINGLE, size=(-1, 80))
            db = max(VOLUME_DB[0], min(int(round(volume_db)), VOLUME_DB[-1]))
            select_with_cursor(self._volume, VOLUME_DB.index(db))
            self._volume.Bind(wx.EVT_LISTBOX, lambda e: self._volume_changed())
            self._volume.Bind(wx.EVT_CHAR_HOOK, self._on_field_key)
            previewer.set_loop(bool(loop))
            previewer.set_volume_db(db)
            self._autoplay_changed()          # cochée : les flèches jouent dès l'ouverture

        name_caption = wx.StaticText(self, label="&Nom du fichier :")      # après la liste (23f1)
        self._name = wx.TextCtrl(self, style=wx.TE_PROCESS_ENTER)
        self._name.Bind(wx.EVT_TEXT_ENTER, lambda e: self.go_to_name(self._name.GetValue()))
        self._name.Bind(wx.EVT_CHAR_HOOK, self._on_name_key)
        filter_caption = wx.StaticText(self, label="&Type de fichiers :")   # avant sa liste
        self._filter = wx.Choice(self, choices=[label for label, _k, _a in self._filters])
        labels = [label for label, _k, _a in self._filters]
        if filter_label in labels:
            filter_index = labels.index(filter_label)
        self._filter.SetSelection(max(0, min(int(filter_index), len(self._filters) - 1)))
        self._filter.Bind(wx.EVT_CHOICE, lambda e: self.set_filter(self._filter.GetSelection()))
        self._filter.Bind(wx.EVT_CHAR_HOOK, self._on_choice_key)
        name_caption.MoveAfterInTabOrder(self._list)      # liste, Nom du fichier (23f1),
        self._name.MoveAfterInTabOrder(name_caption)
        filter_caption.MoveAfterInTabOrder(self._name)    # puis le filtre (essai 22h1)
        self._filter.MoveAfterInTabOrder(filter_caption)

        self._option = None
        if option_label is not None:
            self._option = wx.CheckBox(self, label=option_label)
            self._option.SetValue(bool(option))
            self._option.Bind(wx.EVT_CHAR_HOOK, self._on_field_key)

        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self._ok_btn = None
        if ok_label is not None:
            self._ok_btn = wx.Button(self, wx.ID_ANY, ok_label)      # pas wx.ID_OK : mode à poser
            self._ok_btn.Bind(wx.EVT_BUTTON, lambda e: self.do_ok())
            btn_sizer.Add(self._ok_btn, 0, wx.RIGHT, 6)
        self._action_btn = None
        if action_label is not None:
            self._action_btn = wx.Button(self, wx.ID_ANY, action_label)
            self._action_btn.Bind(wx.EVT_BUTTON, lambda e: self.do_action())
            btn_sizer.Add(self._action_btn, 0, wx.RIGHT, 6)
        cancel = wx.Button(self, wx.ID_CANCEL, "Annuler")
        cancel.Bind(wx.EVT_BUTTON, self._on_cancel)                 # Échap aussi
        btn_sizer.Add(cancel, 0)
        self.Bind(wx.EVT_CLOSE, self._on_cancel)
        self.Bind(wx.EVT_WINDOW_DESTROY, self._on_destroy)

        name_box = wx.BoxSizer(wx.HORIZONTAL)
        name_box.Add(name_caption, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        name_box.Add(self._name, 1)
        filter_box = wx.BoxSizer(wx.HORIZONTAL)
        filter_box.Add(filter_caption, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        filter_box.Add(self._filter, 1)
        sort_box = wx.BoxSizer(wx.HORIZONTAL)
        sort_box.Add(sort_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        sort_box.Add(self._sort, 1)
        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(self._dir_text, 0, wx.EXPAND | wx.ALL, 8)
        vbox.Add(sort_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)   # avant la liste (23b1)
        vbox.Add(self._list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        vbox.Add(name_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)      # après la liste (23f1)
        vbox.Add(filter_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)   # après la liste (essai 22h1)
        if previewer is not None:
            status_box = wx.BoxSizer(wx.HORIZONTAL)
            status_box.Add(status_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
            status_box.Add(self._status, 1)
            vbox.Add(status_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)
            checks = wx.BoxSizer(wx.HORIZONTAL)
            checks.Add(self._autoplay, 0, wx.RIGHT, 12)
            checks.Add(self._loop, 0)
            vbox.Add(checks, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
            volume_box = wx.BoxSizer(wx.HORIZONTAL)
            volume_box.Add(volume_label, 0, wx.ALIGN_TOP | wx.RIGHT, 6)
            volume_box.Add(self._volume, 1)
            vbox.Add(volume_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)
        if self._option is not None:
            vbox.Add(self._option, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
        vbox.Add(btn_sizer, 0, wx.ALIGN_RIGHT | wx.ALL, 8)
        self.SetSizer(vbox)
        self.Fit()
        self.Centre()

        self.open_dir(listing.start_dir([start]))
        self._list.SetFocus()
        if previewer is not None:
            self._timer = wx.Timer(self)
            self.Bind(wx.EVT_TIMER, lambda e: self.poll_preview(), self._timer)
            self._timer.Start(STATUS_MS)
            self.update_status()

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
        self._reopen()
        return True

    def get_filter(self):
        """Ligne de Type de fichiers (à retenir pour la prochaine ouverture)."""
        return self._filter.GetSelection()

    def get_filter_label(self):
        """Libellé de la ligne de Type de fichiers (gardé par l'hôte, 23b1)."""
        return self._filters[self._filter.GetSelection()][0]

    # ------------------------------------------------------------------
    # Tri et relecture (Phase 9 étape 23b1)
    # ------------------------------------------------------------------

    def set_sort(self, index):
        """Choisit la ligne index de Trier par ; liste retriée, sélection et
        curseur gardés."""
        index = max(0, min(int(index), len(self._sorts) - 1))
        if self._sort.GetSelection() != index:
            self._sort.SetSelection(index)
        self._reopen()
        return True

    def get_sort(self):
        """(critère, décroissant) : listing.NAME, SIZE, DATE ou EXT."""
        key, desc, _label = self._sorts[self._sort.GetSelection()]
        return key, desc

    def reload(self):
        """F5 : dossier relu, sélection gardée pour les lignes encore là,
        curseur sur le même nom (sinon la même ligne, bornée) ; annoncé.
        Dossier devenu illisible : bip."""
        if not self._reopen(same_row=True):
            return False
        n = len(self._entries)
        self._announce(f"Liste relue : {n} élément{'s' if n > 1 else ''}")
        return True

    def _reopen(self, same_row=False):
        """Dossier courant relu (filtre ou tri changé, F5) : sélection
        gardée pour les lignes encore montrées, curseur sur le même nom,
        sinon sur la première ligne (same_row, F5 : la même ligne,
        bornée). Rend vrai si relu."""
        row = self._list.GetSelection()
        entry = self._entry(row)
        keep = set(self._selected)
        if not self.open_dir(self._dir, focus_name=entry.name if entry else None):
            return False
        self._selected = keep & {e.path for e in self._entries}
        if same_row and entry is not None and all(e.name != entry.name for e in self._entries):
            select_with_cursor(self._list, max(0, min(row, self._list.GetCount() - 1)))
        self._relabel()
        return True

    # ------------------------------------------------------------------
    # Dossier
    # ------------------------------------------------------------------

    def open_dir(self, path, focus_name=None):
        """Montre le dossier path, curseur sur focus_name (sinon la première
        ligne) ; sélection vidée. Dossier illisible : bip, rien de changé
        (sauf au premier dossier : liste vide). Rend vrai si ouvert."""
        _label, kinds, all_files = self._filters[self._filter.GetSelection()]
        try:
            sort, descending = self.get_sort()
            entries = listing.list_dir(path, kinds, all_files, sort, descending)
            empty = not entries and listing.is_empty(path)
        except OSError:
            self._bell()
            if self._dir is None:            # premier dossier : rien à garder
                self._dir = os.path.abspath(path)
                self._entries = []
                self._empty_line = self.EMPTY_DIR
                self._refresh(0)
            return False
        if self._autoplay_call is not None:  # le son continue (troisième essai de 22f1)
            self._autoplay_call.Stop()
            self._autoplay_call = None
        moved = self._dir is not None and os.path.abspath(path) != self._dir
        self._dir = os.path.abspath(path)
        self._entries = entries
        self._empty_line = self.EMPTY_DIR if empty else self.NO_MATCH
        self._selected = set()
        self._anchor = None
        row = next((i for i, e in enumerate(entries) if e.name == focus_name), 0)
        self._refresh(row)
        if moved:
            self._schedule_reannounce()
        return True

    def _schedule_reannounce(self):
        """Essai de 23b1 : après Entrée ou Retour arrière sur un dossier,
        Orca lisait le titre de la fenêtre (changé) et pas la ligne du
        curseur ; REANNOUNCE_MS plus tard, la ligne lui est rendue."""
        if self._reannounce_call is not None:
            self._reannounce_call.Stop()
        self._reannounce_call = wx.CallLater(REANNOUNCE_MS, self.reannounce)

    def reannounce(self):
        """Curseur porté sur une ligne voisine puis ramené (GTK n'annonce pas
        un curseur remis sur la même ligne) ; seulement si la liste a le
        focus et au moins deux lignes. Rend vrai si fait."""
        self._reannounce_call = None
        row, count = self._list.GetSelection(), self._list.GetCount()
        if row == wx.NOT_FOUND or count < 2 or not self._list.HasFocus():
            return False
        select_with_cursor(self._list, row + 1 if row + 1 < count else row - 1)
        select_with_cursor(self._list, row)
        return True

    PATTERN_CHARS = "*?["

    def go_to_name(self, text):
        """Entrée dans « Nom du fichier » (§ 23a1 W8) ; rend vrai si
        quelque chose a été trouvé."""
        text = text.strip()
        if not text:
            return self._refuse()
        if text == "..":
            if not self.go_up():
                return False
            self._name_done(clear=True)
            return True
        if os.sep in text or "/" in text or text.startswith("~"):
            path = os.path.join(self._dir, os.path.expanduser(text))
            if os.path.isdir(path) and self.open_dir(os.path.normpath(path)):
                self._name_done(clear=True)
                return True
            return self._name_missing(text)
        if any(c in text for c in self.PATTERN_CHARS):
            return self._select_pattern(text)
        wanted = text.casefold()
        exact = next((i for i, e in enumerate(self._entries) if e.name.casefold() == wanted), None)
        if exact is not None and self._entries[exact].is_dir:
            if not self.open_dir(self._entries[exact].path):
                return False
            self._name_done(clear=True)
            return True
        if exact is None:
            exact = next((i for i, e in enumerate(self._entries)
                          if e.name.casefold().startswith(wanted)), None)
        if exact is None:
            return self._name_missing(text)
        self._anchor = None
        select_with_cursor(self._list, exact)
        self._cursor_moved()
        self._name_done()
        return True

    def _select_pattern(self, pattern):
        """Motif (fnmatch, sans casse) : les lignes qui y répondent
        deviennent la sélection, curseur sur la première, annoncé."""
        pattern = pattern.casefold()
        rows = [i for i, e in enumerate(self._entries)
                if fnmatch.fnmatchcase(e.name.casefold(), pattern)]
        if not rows:
            return self._name_missing(pattern)
        self._anchor = None
        self._selected = {self._entries[i].path for i in rows}
        self._select_beep()
        self._relabel()
        select_with_cursor(self._list, rows[0])
        self._cursor_moved()
        n = len(rows)
        self._announce(f"{n} élément{'s' if n > 1 else ''} sélectionné{'s' if n > 1 else ''}")
        self._name_done()
        return True

    def _name_missing(self, text):
        return self._refuse(f"Aucun fichier : {text}")

    def _name_done(self, clear=False):
        """Trouvé : champ vidé (dossier ouvert) et focus à la liste."""
        if clear:
            self._name.ChangeValue("")
        self._list.SetFocus()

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
        """« * Drums/ » ; tri par Taille : « Drums/ (5,2 Go) » (taille
        totale), « voix.wav (3,2 Mo) » (essais de 23b1)."""
        mark = "* " if entry.path in self._selected else "  "
        text = mark + entry.name + (self.DIR_SUFFIX if entry.is_dir else "")
        if self.get_sort()[0] == listing.SIZE:          # fichiers aussi (second essai de 23b1)
            text += f" ({listing.size_text(entry.size)})"
        return text

    def lines(self):
        return [self.line(e) for e in self._entries] or [self._empty_line]

    # ------------------------------------------------------------------
    # Clavier de la liste
    # ------------------------------------------------------------------

    MODIFIER_KEYS = (wx.WXK_SHIFT, wx.WXK_CONTROL, wx.WXK_ALT, wx.WXK_RAW_CONTROL,
                     wx.WXK_WINDOWS_LEFT, wx.WXK_WINDOWS_RIGHT, wx.WXK_CAPITAL)

    def _on_list_key(self, event):
        key = event.GetKeyCode()
        ctrl, shift, alt = event.ControlDown(), event.ShiftDown(), event.AltDown()
        if key in (wx.WXK_UP, wx.WXK_DOWN) and shift and not ctrl and not alt:
            self.extend_selection(-1 if key == wx.WXK_UP else +1)
            return
        if key not in self.MODIFIER_KEYS:
            self._anchor = None               # toute autre touche oublie l'ancre (W4)
        if not ctrl and not alt and self._search_char(key, shift) is not None:
            self.search(self._search_char(key, shift))
            return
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
        if key == wx.WXK_F5 and not (ctrl or shift or alt):
            self.reload()
            return
        if not alt and self._file_commands and self._file_key(key, ctrl, shift):
            return
        if not alt and self._transport_key(event, key, ctrl, shift, space=True):
            return
        event.Skip()

    @staticmethod
    def _search_char(key, shift):
        """Caractère cherché : lettre (avec ou sans Shift), chiffre avec
        Shift (sans Shift, la touche 5 est la parenthesis « ( » du tempo en
        AZERTY) ; en minuscule ; None sinon."""
        if ord("A") <= key <= ord("Z") or (shift and ord("0") <= key <= ord("9")):
            return chr(key).lower()
        return None

    NAME_CTRL_KEYS = (wx.WXK_SPACE, ord("P"), ord("B"), ord("L"))

    def _on_name_key(self, event):
        """Crochet de « Nom du fichier » (23f1) : les touches restent au
        texte (lettres, Espace, flèches, Ctrl+flèches, Retour arrière…),
        sauf F5 et les Ctrl de pré-écoute (Ctrl+Espace, Ctrl+P, Ctrl+B,
        Ctrl+L)."""
        key = event.GetKeyCode()
        ctrl, shift, alt = event.ControlDown(), event.ShiftDown(), event.AltDown()
        if key == wx.WXK_F5 and not (ctrl or shift or alt):
            self.reload()
        elif not (ctrl and not shift and not alt and key in self.NAME_CTRL_KEYS
                  and self._transport_key(event, key, ctrl, shift)):
            event.Skip()

    def _on_choice_key(self, event):
        """Crochet de Trier par et de Type de fichiers : comme les autres
        champs, Espace en plus (Lecture / Pause, essai de 23d1)."""
        self._on_field_key(event, space=True)

    def _on_field_key(self, event, status=False, space=False):
        """Crochet clavier des autres champs (pas des boutons) : touches de
        pré-écoute et F5 ; status : la ligne d'état garde ses flèches."""
        if (event.GetKeyCode() == wx.WXK_F5 and not (event.AltDown() or event.ControlDown()
                                                       or event.ShiftDown())):
            self.reload()
            return
        if event.AltDown() or not self._transport_key(
                event, event.GetKeyCode(), event.ControlDown(), event.ShiftDown(), status,
                space=status or space):
            event.Skip()

    def _transport_key(self, event, key, ctrl, shift, status=False, space=False):
        """Touches de pré-écoute (§ 22a1 P4, essai de 22f1 ; § 23a1 W2) ;
        space : Espace pris (liste, ligne d'état, Trier par, Type de
        fichiers) ; vrai si la touche est prise."""
        uni = event.GetUnicodeKey()
        if key == wx.WXK_SPACE and ctrl and not shift:
            self.preview_start()
        elif key == wx.WXK_SPACE and space and not ctrl and not shift:
            self.preview_toggle()
        elif key == ord("P") and ctrl and not shift:
            self.preview_toggle_stop()
        elif key in (wx.WXK_RIGHT, wx.WXK_LEFT) and not shift and not status:
            self.preview_seek(key == wx.WXK_RIGHT, 5.0 if ctrl else 1.0)
        elif ctrl:
            return self._ctrl_key(key, shift)
        elif uni == ord("(") or key == ord("(") or (not shift and key == ord("5")):
            self.preview_tempo(+5)
        elif uni == ord(")") or key == ord(")"):
            self.preview_tempo(-5)
        elif uni == ord(">") or (uni == ord("<") and shift):
            self.preview_step(+1)
        elif uni == ord("<"):
            self.preview_step(-1)
        else:
            return False
        return True

    def _ctrl_key(self, key, shift):
        if key == ord("B") and not shift:
            self.toggle_autoplay()
        elif key == ord("L") and not shift:
            self.toggle_loop()
        else:
            return False
        return True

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

    def extend_selection(self, direction):
        """Shift+Haut / Shift+Bas (direction -1 / +1 ; § 23a1 W4, essai de
        23d1). La première sélectionne la ligne du curseur sans bouger (Orca
        la relit avec son « * ») et retient le sens ; dans ce sens, le
        curseur avance et la ligne atteinte est sélectionnée ; dans l'autre,
        la ligne du curseur est désélectionnée et le curseur recule, jusqu'à
        la ligne de départ, dont la désélection termine la plage. La
        sélection d'avant la plage est gardée. Bip au bout de la liste ou
        sur la ligne d'état ; select_beep à chaque ligne ajoutée. Rend vrai
        si quelque chose a changé."""
        cur = self._list.GetSelection()
        if not self._entries or not 0 <= cur < len(self._entries):
            self._bell()
            return False
        if self._anchor is None:
            self._anchor = (cur, set(self._selected), direction)
            return self._set_range(cur, cur, cur)
        start, base, sense = self._anchor
        if direction == sense:
            new = cur + direction
            if not 0 <= new < len(self._entries):
                self._bell()
                return False
            return self._set_range(start, new, new)
        if cur == start:                       # retour sur la ligne de départ
            self._anchor = None
            before = self._selected
            self._selected = set(base)
            changed = before != self._selected
            self._list.SetString(cur, self.line(self._entries[cur]))
            select_with_cursor(self._list, cur)
            return changed
        return self._set_range(start, cur + direction, cur + direction)

    def _set_range(self, start, end, cursor):
        """Sélection = celle d'avant la plage + les lignes start..end ;
        curseur sur cursor (Lecture automatique s'il a bougé)."""
        base = self._anchor[1]
        lo, hi = min(start, end), max(start, end)
        before = self._selected
        self._selected = base | {e.path for e in self._entries[lo:hi + 1]}
        if self._selected - before:
            self._select_beep()
        moved = cursor != self._list.GetSelection()
        self._relabel()
        select_with_cursor(self._list, cursor)
        if moved:
            self._cursor_moved()
        return True

    def search(self, char, now=None):
        """Shift+lettre (§ 23a1 W3) : ligne suivante (après le curseur, en
        reprenant au début) dont le nom commence par le début tapé, sans
        casse ; à moins de SEARCH_DELAY de la précédente, la lettre allonge
        le début, sauf la même lettre répétée qui passe à la ligne suivante
        qui commence par elle. Aucune : bip. Rend vrai si trouvé."""
        now = time.monotonic() if now is None else now
        if now - self._search_time > SEARCH_DELAY:
            self._search = ""
        self._search_time = now
        self._search += char.casefold()
        n = len(self._entries)
        cur = self._list.GetSelection()
        cur = 0 if cur == wx.NOT_FOUND else cur
        if len(set(self._search)) == 1:          # une lettre, ou la même répétée
            prefix, start = self._search[0], cur + 1
        else:
            prefix, start = self._search, cur
        for k in range(n):
            row = (start + k) % n
            if self._entries[row].name.casefold().startswith(prefix):
                select_with_cursor(self._list, row)
                self._cursor_moved()
                return True
        self._bell()
        return False

    def _relabel(self):
        row = self._list.GetSelection()
        for i, entry in enumerate(self._entries):
            text = self.line(entry)
            if self._list.GetString(i) != text:
                self._list.SetString(i, text)
        if row != wx.NOT_FOUND:
            select_with_cursor(self._list, row)

    # ------------------------------------------------------------------
    # Pré-écoute (Phase 9 étape 22f1)
    # ------------------------------------------------------------------

    def _cursor_media(self):
        entry = self._entry(self._list.GetSelection())
        return entry if self._is_media(entry) else None

    def _refuse(self, text=None):
        self._bell()
        if text:
            self._announce(text)
        return False

    def _load_cursor(self):
        """Media au curseur chargé s'il ne l'est pas déjà ; None si pas de
        media au curseur ou refus (bip, raison annoncée) ; sinon vrai si
        nouvellement chargé."""
        p = self._previewer
        entry = self._cursor_media()
        if p is None or entry is None:
            self._refuse()
            return None
        if p.path == entry.path and p.loaded:
            return False
        if not p.load(entry.path):
            self._refuse(p.error)
            self.update_status()
            return None
        return True

    def _after_command(self, ok):
        """État retenu = celui de la pré-écoute après une commande."""
        self._play_mode = self._previewer.state
        self._note = None
        self.update_status()
        return ok

    def _loaded_sounding(self):
        """Avenant 23f2 : la pré-écoute a un media chargé, en lecture ou en
        pause, alors que le curseur n'est pas sur un media (dossier, autre
        fichier, ligne d'état)."""
        p = self._previewer
        return (p is not None and self._cursor_media() is None and p.loaded
                and p.state != self.STOPPED_MODE)

    def preview_toggle(self):
        """Espace : Lecture / Pause du media au curseur ; hors d'un media,
        Lecture / Pause du media chargé s'il joue ou est en pause (avenant
        23f2 : couper le son de n'importe où pour mieux entendre le lecteur
        d'écran)."""
        if self._loaded_sounding():
            return self._after_command(self._previewer.toggle())
        new = self._load_cursor()
        if new is None:
            return False
        return self._after_command(self._previewer.play() if new else self._previewer.toggle())

    def preview_toggle_stop(self):
        """Ctrl+P : Lecture / Arrêt ; hors d'un media, arrêt du media chargé
        s'il joue ou est en pause (avenant 23f2)."""
        if self._loaded_sounding():
            return self._after_command(self._previewer.stop())
        new = self._load_cursor()
        if new is None:
            return False
        return self._after_command(self._previewer.play() if new
                                   else self._previewer.toggle_stop())

    def preview_start(self):
        """Ctrl+Espace : lecture depuis le début (23d1 ; avant : Shift+W)."""
        if self._load_cursor() is None:
            return False
        return self._after_command(self._previewer.play_from_start())

    def preview_seek(self, forward, seconds=1.0):
        """Droite / Gauche (±1 s), Ctrl+Droite / Gauche (±5 s) dans le
        media chargé ; bip au bout."""
        p = self._previewer
        if p is None or not p.loaded:
            return self._refuse()
        p.error = None
        if not (p.forward(seconds) if forward else p.back(seconds)):
            return self._refuse(p.error)
        self.update_status()
        return True

    def preview_tempo(self, delta):
        """( / ) : tempo ±5 BPM du fichier MIDI chargé, annoncé ; audio,
        rien de chargé ou borne : bip."""
        p = self._previewer
        if p is None or not p.loaded:
            return self._refuse()
        bpm = p.change_tempo(delta)
        if bpm is None:
            return self._refuse(p.error)
        self._announce(f"BPM: {bpm}")
        self.update_status()
        return True

    def _step_rows(self):
        """Lignes parcourues par < / > : medias sélectionnés, sinon tous les
        medias de la liste."""
        rows = [i for i, e in enumerate(self._entries)
                if e.path in self._selected and self._is_media(e)]
        return rows or [i for i, e in enumerate(self._entries) if self._is_media(e)]

    def preview_step(self, direction):
        """< / > : media précédent / suivant (direction -1 / +1), le curseur
        le suit, il est joué depuis le début ; aucun : bip."""
        if self._previewer is None:
            return self._refuse()
        cur = self._list.GetSelection()
        rows = self._step_rows()
        after = [r for r in rows if r > cur] if direction > 0 else [r for r in rows if r < cur]
        if not after:
            return self._refuse()
        row = after[0] if direction > 0 else after[-1]
        select_with_cursor(self._list, row)
        return self.preview_start()

    def toggle_autoplay(self):
        """Ctrl+B : case Lecture automatique."""
        if self._autoplay is None:
            return self._refuse()
        self._autoplay.SetValue(not self._autoplay.GetValue())
        self._autoplay_changed()
        self._announce("Lecture automatique : " + ("oui" if self._autoplay.GetValue() else "non"))
        return True

    def _autoplay_changed(self):
        """Case cochée (Ctrl+B, Espace, ouverture) : à l'arrêt, l'état retenu
        passe en lecture — le media atteint par les flèches est joué sans
        attendre Ctrl+Espace (essai de 22j1) ; un arrêt demandé ensuite
        (Ctrl+P) l'arrête de nouveau."""
        if self._autoplay.GetValue() and self._play_mode == self.STOPPED_MODE:
            self._play_mode = self.PLAYING_MODE

    def _autoplay_on(self):
        return self._autoplay is not None and self._autoplay.GetValue()

    def toggle_loop(self):
        """Ctrl+L : case Boucler."""
        if self._loop is None:
            return self._refuse()
        self._loop.SetValue(not self._loop.GetValue())
        self._previewer.set_loop(self._loop.GetValue())
        self._announce("Boucler : " + ("oui" if self._loop.GetValue() else "non"))
        return True

    def _volume_changed(self):
        row = self._volume.GetSelection()
        if row != wx.NOT_FOUND:
            self._previewer.set_volume_db(VOLUME_DB[row])

    def _cursor_moved(self):
        """Curseur déplacé sur la liste : avec Lecture automatique, le media
        atteint est joué après AUTOPLAY_MS sans autre mouvement."""
        if self._autoplay is None or not self._autoplay.GetValue():
            return
        if self._autoplay_call is not None:
            self._autoplay_call.Stop()
        self._autoplay_call = wx.CallLater(AUTOPLAY_MS, self.autoplay_now)

    def autoplay_now(self):
        """Lecture automatique : en lecture ou en pause (état retenu), joue le
        media au curseur s'il n'est pas déjà joué ; sur un dossier, le media
        en cours continue (second essai de 22f1) ; à l'arrêt : rien."""
        self._autoplay_call = None
        p = self._previewer
        if p is None or self._play_mode == self.STOPPED_MODE:
            return False
        entry = self._cursor_media()
        if entry is None:
            return False
        if p.path == entry.path and p.loaded and p.state == "playing":
            return False
        return self.preview_start()

    def stop_preview(self):
        """Arrête la pré-écoute (fermeture, validation)."""
        p = self._previewer
        if p is not None and p.loaded:
            p.stop()
        if self._autoplay_call is not None:
            self._autoplay_call.Stop()
            self._autoplay_call = None

    def poll_preview(self):
        """Minuterie : fin du media (arrêt au début, « Fin » annoncé) et
        ligne d'état."""
        p = self._previewer
        if p is None:
            return
        if p.ended:
            p.ended = False
            p.stop()
            if not self._autoplay_on():       # Lecture automatique : le suivant jouera (22j1)
                self._play_mode = self.STOPPED_MODE
            self._note = None
            self._announce("Fin")
        self.update_status()

    def update_status(self, force=False):
        """Ligne d'état ; pas changée sous le focus (Orca la relirait sans
        cesse), relue en y entrant."""
        if self._status is None:
            return
        text = self._note if self._note is not None else self._previewer.transport_text()
        if self._status.GetValue() != text and (force or not self._status.HasFocus()):
            self._status.ChangeValue(text)

    def show_note(self, text):
        """Résultat d'une opération de fichiers dans la ligne d'état,
        jusqu'à la prochaine commande de pré-écoute (sans pré-écoute :
        annonce seule)."""
        self._note = text
        self.update_status()

    def _on_status_focus(self, event):
        self.update_status(force=True)
        event.Skip()

    def _on_cancel(self, event):
        self.stop_preview()
        event.Skip()

    def _shutdown(self):
        """Minuterie, Lecture automatique en attente et pré-écoute arrêtées
        (une fois)."""
        if self._timer is not None:
            self._timer.Stop()
            self._timer = None
        if self._reannounce_call is not None:
            self._reannounce_call.Stop()
            self._reannounce_call = None
        self.stop_preview()

    def Destroy(self):
        """Arrêt immédiat avant la destruction : wx ne détruit un dialogue
        qu'au prochain temps mort, et la minuterie ou la Lecture automatique
        visaient sinon un dialogue à moitié détruit (plantage trouvé par les
        tests de 22g1 ; correctif 22f2)."""
        self._shutdown()
        return super().Destroy()

    def _on_destroy(self, event):
        if event.GetEventObject() is self:
            self._shutdown()
        event.Skip()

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

    def do_ok(self):
        """Bouton Ok : comme Entrée sur la ligne du curseur ; le focus
        revient à la liste si le dialogue reste ouvert."""
        ok = self.activate(self._list.GetSelection())
        if self._mode is None:
            self._list.SetFocus()
        return ok

    def do_action(self):
        """Bouton d'action : valide en mode ACTION ; aucun media : bip."""
        chosen = self._chosen(self._list.GetSelection())
        if not chosen:
            self._bell()
            self._list.SetFocus()
            return False
        return self._finish(self.ACTION, chosen)

    def _finish(self, mode, entries):
        self.stop_preview()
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

    def get_autoplay(self):
        """Case Lecture automatique (None sans pré-écoute)."""
        return None if self._autoplay is None else self._autoplay.GetValue()

    def get_loop(self):
        """Case Boucler (None sans pré-écoute)."""
        return None if self._loop is None else self._loop.GetValue()

    def get_volume_db(self):
        """Volume de la pré-écoute en dB (None sans pré-écoute)."""
        if self._volume is None:
            return None
        row = self._volume.GetSelection()
        return VOLUME_DB[row] if row != wx.NOT_FOUND else 0

    def get_option(self):
        """Valeur de la case à cocher (None sans case)."""
        return None if self._option is None else self._option.GetValue()

    def get_dir(self):
        """Dossier courant (à retenir pour la prochaine ouverture)."""
        return self._dir

    def get_selected(self):
        """Chemins sélectionnés (dossiers et fichiers), dans l'ordre de la liste."""
        return [e.path for e in self._entries if e.path in self._selected]
