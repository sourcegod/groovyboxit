#python3
"""
    File: src/mediabrowser/filecmds.py
    Commandes de fichiers de la liste du navigateur (Phase 9 étape 22h1,
    docs/DESIGN.md § Phase 9 étape 22a1 P6-P9) — mixin de
    MediaBrowserDialog :
    - Ctrl+C / Ctrl+X : la sélection (sinon la ligne du curseur, dossiers
      compris) au presse-papier interne (fileops.CLIPBOARD) ; Ctrl+V : collée dans le
      dossier courant (couper → déplacer, presse-papier vidé ensuite) ;
    - Suppr : à la corbeille (confirmation, Oui par défaut) ; Shift+Suppr :
      suppression définitive (confirmation, Non par défaut ; Shift+Suppr
      comme sous Windows et dans Caja) ;
    - F2 : renommer la ligne du curseur.
    La pré-écoute est déchargée avant une commande qui touche son media.
    Annonces par le rappel announce de l'hôte ; refus : bip.
    Date: Mon, 14/12/2026
    Author: Coolbrother
"""
import os

import wx

from . import fileops
from .gtk_cursor import select_with_cursor

# verbe : (singulier, pluriel, ligne d'état)
VERBS = {"copy": ("copié", "copiés", "Copié"), "cut": ("coupé", "coupés", "Coupé"),
         "paste": ("collé", "collés", "Collé"), "move": ("déplacé", "déplacés", "Déplacé"),
         "trash": ("mis à la corbeille", "mis à la corbeille", "Mis à la corbeille"),
         "delete": ("supprimé", "supprimés", "Supprimé")}


def count_text(n, verb):
    """« 1 élément copié », « 3 éléments copiés » (verb : clé de VERBS)."""
    one, many = VERBS[verb][:2]
    return f"{n} élément {one}" if n == 1 else f"{n} éléments {many}"


def note_text(paths, verb):
    """Ligne d'état après une opération : « Copié : voix.wav »,
    « Collé : 3 éléments »."""
    what = os.path.basename(paths[0]) if len(paths) == 1 else f"{len(paths)} éléments"
    return f"{VERBS[verb][2]} : {what}"


def subject(paths):
    """« « voix.wav » » pour un seul élément, « 3 éléments » sinon."""
    return f"« {os.path.basename(paths[0])} »" if len(paths) == 1 else f"{len(paths)} éléments"


class FileCommandsMixin:
    """Attend de MediaBrowserDialog : _entries, _selected, _list, _dir,
    _bell, _announce, _previewer, open_dir, _entry, _clipboard, _ui,
    show_note."""

    def _tell(self, text, note=None, refused=False):
        """Annonce, et résultat dans la ligne d'état (note, sinon le texte)."""
        if refused:
            self._bell()
        self._announce(text)
        self.show_note(note or text)

    def _file_key(self, key, ctrl, shift):
        """Touches des commandes de fichiers sur la liste ; vrai si prise."""
        if ctrl and not shift and key in (ord("C"), ord("X")):
            self.copy_to_clipboard(cut=key == ord("X"))
        elif ctrl and not shift and key == ord("V"):
            self.paste()
        elif key in (wx.WXK_DELETE, wx.WXK_NUMPAD_DELETE) and not ctrl:
            self.delete_targets(permanent=shift)
        elif key == wx.WXK_F2 and not (ctrl or shift):
            self.rename_current()
        else:
            return False
        return True

    def _targets(self):
        """Chemins visés : la sélection dans l'ordre de la liste, sinon la
        ligne du curseur (dossier compris) ; [] sur la ligne d'état."""
        chosen = [e.path for e in self._entries if e.path in self._selected]
        if chosen:
            return chosen
        entry = self._entry(self._list.GetSelection())
        return [entry.path] if entry is not None else []

    def _release_preview(self, paths):
        """Pré-écoute déchargée si son media est l'un des chemins ou dedans."""
        p = self._previewer
        if p is None or not getattr(p, "path", None):
            return False
        if any(fileops.is_inside(p.path, path) for path in paths):
            p.unload()
            self._play_mode = self.STOPPED_MODE
            self.update_status()
            return True
        return False

    def _reload(self, focus_name=None, row=None):
        """Dossier relu (sélection vidée), curseur sur focus_name, sinon sur
        la ligne row (bornée)."""
        self.open_dir(self._dir, focus_name=focus_name)
        if focus_name is None and row is not None and self._entries:
            select_with_cursor(self._list, max(0, min(row, len(self._entries) - 1)))

    # ------------------------------------------------------------------

    def copy_to_clipboard(self, cut=False):
        """Ctrl+C / Ctrl+X."""
        paths = self._targets()
        if not paths:
            self._bell()
            return False
        self._clipboard.set(paths, cut)
        verb = "cut" if cut else "copy"
        self._tell(count_text(len(paths), verb), note_text(paths, verb))
        return True

    def paste(self):
        """Ctrl+V : colle dans le dossier courant."""
        cut, paths = self._clipboard.get()
        paths = [p for p in paths if os.path.lexists(p)]
        if not paths:
            self._tell("rien à coller", "Coller : rien à coller", refused=True)
            return False
        names = [os.path.join(self._dir, os.path.basename(p)) for p in paths]
        current = self._entry(self._list.GetSelection())
        self._release_preview((paths if cut else []) + names)
        result = fileops.transfer(paths, self._dir, move=cut, ask=self._ui.collision)
        if cut and result.done:
            self._clipboard.clear()                      # comme Caja
        here = [d for d in result.done if os.path.dirname(d) == os.path.abspath(self._dir)]
        # rien de collé ici (Ignorer, Annuler) : le curseur reste sur sa
        # ligne, pas en haut du dossier (essai de 27c3)
        keep = current.name if current is not None else None
        self._reload(focus_name=os.path.basename(here[0]) if here else keep)
        return self._report(result, "move" if cut else "paste")

    def _report(self, result, verb):
        n = len(result.done)
        if result.error is not None:
            done = f"{n} sur {result.total} {VERBS[verb][1]} : " if n else ""
            self._tell(done + result.error, "Erreur : " + done + result.error, refused=True)
            return False
        if result.cancelled:
            self._tell(f"Annulé : {count_text(n, verb)}")
            return n > 0
        text = count_text(n, verb)
        if result.skipped:
            text += f", {len(result.skipped)} ignoré" + ("s" if len(result.skipped) > 1 else "")
        self._tell(text, note_text(result.done, verb) if n == result.total and n else text)
        return n > 0

    def delete_targets(self, permanent=False):
        """Suppr : corbeille ; Shift+Suppr : suppression définitive."""
        paths = self._targets()
        if not paths:
            self._bell()
            return False
        if permanent:
            ok = self._ui.confirm(f"Supprimer définitivement {subject(paths)} ? "
                                  "Impossible à annuler.", "Supprimer", default_yes=False)
        else:
            ok = self._ui.confirm(f"Mettre {subject(paths)} à la corbeille ?",
                                  "Corbeille", default_yes=True)
        if not ok:
            return False
        rows = [i for i, e in enumerate(self._entries) if e.path in paths]
        self._release_preview(paths)
        result = (fileops.delete if permanent else fileops.trash)(paths)
        self._reload(row=min(rows) if rows else 0)
        if result.error is not None and not permanent:
            result.error += " ; Shift+Suppr pour supprimer définitivement"
        return self._report(result, "delete" if permanent else "trash")

    def rename_current(self):
        """F2 : renomme la ligne du curseur."""
        entry = self._entry(self._list.GetSelection())
        if entry is None:
            self._bell()
            return False
        name = self._ui.ask_name(entry.name)
        if name is None or name == entry.name:
            return False
        try:
            fileops.check_name(name)
            if os.path.lexists(os.path.join(self._dir, name)):
                # nom pris : Garder les deux (nom numéroté) ou Annuler (27c3)
                if self._ui.rename_collision(entry.path, name) != fileops.KEEP_BOTH:
                    self._tell("Renommer annulé")
                    return False
                name = fileops.unique_name(self._dir, name)
            self._release_preview([entry.path])
            new = fileops.rename(entry.path, name)
        except fileops.FileOpError as e:
            self._tell(f"Renommer : {e}", refused=True)
            return False
        self._reload(focus_name=os.path.basename(new))
        self._tell(f"Renommé en « {name} »", f"Renommé : {entry.name} → {name}")
        return True
