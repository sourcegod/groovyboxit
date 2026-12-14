#python3
"""
    Paquet mediabrowser — navigateur de medias (audio, MIDI) accessible au
    clavier pour wxPython (GroovyboxIt, Phase 9 étape 21b1, docs/DESIGN.md
    § Phase 9 étape 21a1 M2, M3, M12).

    Paquet AUTONOME : il n'importe rien de GroovyboxIt et peut être copié
    tel quel dans une autre application wxPython. Dépendances : wxPython ;
    ctypes et GTK 3 pour le curseur de la liste (sans GTK : sans effet).

    Usage :

        from mediabrowser import MediaBrowserDialog
        dlg = MediaBrowserDialog(parent, start="~/Musique", title="Insérer un media",
                                 action_label="&Insérer",
                                 option_label="&Un media par piste",
                                 option=True)
        if dlg.ShowModal() == wx.ID_OK:
            dlg.get_mode()      # MediaBrowserDialog.ENTER ou .ACTION
            dlg.get_paths()     # medias choisis, dans l'ordre de la liste
            dlg.get_filter()    # ligne de Type de fichiers, à retenir
            dlg.get_option()    # case à cocher
        last_dir = dlg.get_dir()
        dlg.Destroy()

    Clavier de la liste : Entrée ouvre un dossier ou valide un media,
    Retour arrière remonte, Shift+Espace sélectionne / désélectionne une
    ligne (dossier ou fichier), Ctrl+A toutes, Ctrl+Shift+A aucune ; seuls
    les medias sélectionnés sont rendus ; liste Type de fichiers (medias,
    chaque type, Tous les fichiers (*.*)) ; Échap annule.

    - mediabrowser.listing : contenu d'un dossier, sans wx (portable C/C++) ;
    - mediabrowser.dialog : le dialogue ;
    - pré-écoute (Phase 9 étape 22f1) : MediaBrowserDialog(previewer=…)
      reçoit un objet de pré-écoute (mediapreview.Preview, paquet à part
      que mediabrowser n'importe pas) : Espace, Ctrl+P, Ctrl+Espace,
      Droite / Gauche, < / >, cases Lecture automatique (Ctrl+B) et
      Boucler (Ctrl+L), Volume, ligne d'état ; get_autoplay(), get_loop(),
      get_volume_db() à garder par l'hôte ; announce= pour les annonces ;
    - commandes de fichiers (Phase 9 étape 22h1) : Ctrl+C / X / V par un
      presse-papier interne, Suppr (corbeille : send2trash s'il est
      installé, sinon la règle freedesktop sous Linux), Shift+Suppr
      (définitif), F2 (renommer) ; mediabrowser.fileops : les opérations,
      Python seul, sans wx (portable C/C++) ;
    - python3 -m mediabrowser [dossier] [--soundfont f.sf2] [--device n] :
      démonstration, avec la pré-écoute de mediapreview.

    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
from .dialog import MediaBrowserDialog
from .listing import AUDIO, DEFAULT_KINDS, DIR, MIDI, Entry, list_dir, parent_dir, start_dir

__all__ = ["MediaBrowserDialog", "Entry", "list_dir", "parent_dir", "start_dir",
           "DEFAULT_KINDS", "AUDIO", "MIDI", "DIR"]
