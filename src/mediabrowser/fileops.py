#python3
"""
    File: src/mediabrowser/fileops.py
    Commandes de fichiers du navigateur de medias, sans wx (Phase 9 étape
    22h1, docs/DESIGN.md § Phase 9 étape 22a1 P6-P9, P11) : copier,
    déplacer, corbeille, supprimer, renommer, nom numéroté, refus ;
    presse-papier interne. Python seul (os, shutil), portable ; interface
    simple (chaînes, listes, un rappel) pour une réécriture C/C++.

    - transfer(chemins, dossier, move, ask) : copie ou déplacement dans
      dossier ; un nom déjà pris est demandé à ask(source, destination) →
      (REPLACE | KEEP_BOTH | SKIP | CANCEL, pour_tous) ; coller dans son
      propre dossier (copie) : demandé aussi, avec source = destination
      (Phase 9 étape 27c3, demande de l'utilisateur ; Remplacer y vaut
      Ignorer : un élément ne se remplace pas lui-même) ; un
      dossier remplacé est fusionné (ses fichiers un à un, même question) ;
      dossier dans lui-même ou un de ses sous-dossiers : refusé ; une erreur
      arrête l'opération, ce qui est fait reste (Result) ;
    - trash(chemins) : corbeille par le paquet send2trash s'il est installé
      (Windows, macOS, Linux), sinon sous Linux par la règle freedesktop
      écrite ici (~/.local/share/Trash : files/ + info/*.trashinfo) ;
    - delete(chemins) : suppression définitive ;
    - rename(chemin, nom) : refus (vide, « / », nom pris) ;
    - unique_name(dossier, nom) : « voix_2.wav », « voix_3.wav »… ;
    - Clipboard, CLIPBOARD : presse-papier interne (chemins, couper ou
      copier), partagé par toutes les ouvertures du navigateur du même
      programme (essai de 22h1 : pas de presse-papier du système, pour la
      portabilité).
    Pas d'Undo (la corbeille rend Suppr réparable).
    Date: Mon, 14/12/2026
    Author: Coolbrother
"""
import os
import shutil
import sys
import time
from urllib.parse import quote

REPLACE, KEEP_BOTH, SKIP, CANCEL = "replace", "keep_both", "skip", "cancel"


class FileOpError(Exception):
    """Refus ou échec lisible (« nom déjà pris », « disque plein »…)."""


class Result:
    """Bilan d'une opération : done (chemins créés ou traités), skipped
    (ignorés), total (éléments demandés), error (texte de l'erreur qui a
    arrêté l'opération, sinon None), cancelled."""

    def __init__(self, total):
        self.total, self.done, self.skipped = total, [], []
        self.error, self.cancelled = None, False

    @property
    def ok(self):
        return self.error is None and not self.cancelled


# ----------------------------------------------------------------------
# Noms
# ----------------------------------------------------------------------

def unique_name(folder, name):
    """Nom libre dans folder : name s'il l'est, sinon « voix_2.wav »,
    « voix_3.wav »… (un dossier : « Drums_2 »)."""
    if not os.path.lexists(os.path.join(folder, name)):
        return name
    stem, ext = os.path.splitext(name)
    if os.path.isdir(os.path.join(folder, name)):
        stem, ext = name, ""
    n = 2
    while os.path.lexists(os.path.join(folder, f"{stem}_{n}{ext}")):
        n += 1
    return f"{stem}_{n}{ext}"


def same_path(a, b):
    """Même élément (chemins réels) : copie dans son propre dossier (27c3)."""
    return os.path.realpath(a) == os.path.realpath(b)


def is_inside(path, folder):
    """Vrai si path est folder ou dans un de ses sous-dossiers."""
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def check_name(name):
    """Nom refusé : FileOpError (vide, « / », « . », « .. »)."""
    if not name or not name.strip():
        raise FileOpError("nom vide")
    if "/" in name or "\0" in name:
        raise FileOpError("« / » interdit dans un nom")
    if name in (".", ".."):
        raise FileOpError("nom réservé")


# ----------------------------------------------------------------------
# Copier, déplacer
# ----------------------------------------------------------------------

def transfer(paths, folder, move=False, ask=None):
    """Copie (move=False) ou déplace les chemins dans folder ; ask : voir
    l'en-tête (None : Ignorer). Rend un Result."""
    result = Result(len(paths))
    state = {"all": None}

    def decide(src, dst):
        if state["all"] is not None:
            return state["all"]
        choice, for_all = ask(src, dst) if ask else (SKIP, False)
        if for_all and choice != CANCEL:
            state["all"] = choice
        return choice

    try:
        for src in paths:
            src = os.path.abspath(src)
            if os.path.isdir(src) and is_inside(folder, src):
                raise FileOpError(f"« {os.path.basename(src)} » ne peut pas aller dans "
                                  "lui-même ou un de ses sous-dossiers")
            same = os.path.realpath(os.path.dirname(src)) == os.path.realpath(folder)
            if same and move:
                result.skipped.append(src)               # déjà là
                continue
            name = os.path.basename(src)
            dst = os.path.join(folder, name)
            # coller dans son dossier : dst = src, demandé comme un nom pris (27c3)
            if not _put(src, dst, move, decide, result):
                break
    except (OSError, shutil.Error, FileOpError) as e:
        result.error = _reason(e)
    return result


def _put(src, dst, move, decide, result):
    """Un élément ; False si Annuler."""
    if os.path.lexists(dst):
        choice = decide(src, dst)
        if choice == CANCEL:
            result.cancelled = True
            return False
        if choice == SKIP or (choice == REPLACE and same_path(src, dst)):
            result.skipped.append(src)                   # jamais remplacé par lui-même (27c3)
            return True
        if choice == KEEP_BOTH:
            folder = os.path.dirname(dst)
            dst = os.path.join(folder, unique_name(folder, os.path.basename(dst)))
        elif os.path.isdir(src) and os.path.isdir(dst) and not os.path.islink(dst):
            return _merge(src, dst, move, decide, result)          # Remplacer un dossier : fusion
        else:
            _remove(dst)
    if move:
        shutil.move(src, dst)
    elif os.path.isdir(src) and not os.path.islink(src):
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst, follow_symlinks=False)
    result.done.append(dst)
    return True


def _merge(src, dst, move, decide, result):
    """Dossier src fusionné dans dst existant : ses éléments un à un."""
    for name in sorted(os.listdir(src)):
        sub = Result(0)
        if not _put(os.path.join(src, name), os.path.join(dst, name), move, decide, sub):
            result.cancelled = True
            return False
        result.skipped.extend(sub.skipped)
    if move:
        try:
            os.rmdir(src)                                # vide si rien n'a été ignoré
        except OSError:
            pass
    result.done.append(dst)
    return True


def _remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    else:
        os.remove(path)


def _reason(error):
    if isinstance(error, FileOpError):
        return str(error)
    if isinstance(error, OSError) and error.strerror:
        return error.strerror.lower() if error.strerror[:1].isupper() else error.strerror
    return str(error) or error.__class__.__name__


# ----------------------------------------------------------------------
# Corbeille, suppression, renommage
# ----------------------------------------------------------------------

def trash(paths, backend=None):
    """Met les chemins à la corbeille ; Result (error : « corbeille
    impossible : … » au premier échec). backend(chemin) : remplacé en test
    (défaut : default_trash_backend())."""
    result = Result(len(paths))
    backend = backend or default_trash_backend()
    if backend is None:
        result.error = "corbeille indisponible (installer send2trash)"
        return result
    for path in paths:
        try:
            backend(path)
        except Exception as e:                           # OSError, erreurs de send2trash
            result.error = f"corbeille impossible : {_trash_reason(e)}"
            break
        result.done.append(path)
    return result


def default_trash_backend():
    """send2trash.send2trash s'il est installé ; sinon, sous Linux (et
    autres Unix libres), trash_freedesktop ; sinon None."""
    try:
        from send2trash import send2trash
        return send2trash
    except ImportError:
        pass
    if sys.platform.startswith(("linux", "freebsd", "openbsd", "netbsd")):
        return trash_freedesktop
    return None


def _trash_reason(error):
    """Raison lisible ; autre disque sans corbeille : « pas de corbeille
    sur ce disque »."""
    if isinstance(error, OSError) and error.errno == 18:
        return "pas de corbeille sur ce disque"
    msg = _reason(error)
    if msg == error.__class__.__name__:                  # sans texte : nom gardé tel quel
        return msg
    return msg[:1].lower() + msg[1:]


def trash_dir():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "Trash")


def trash_freedesktop(path, home_trash=None):
    """Règle freedesktop, corbeille du dossier personnel seulement : le
    fichier va dans files/, sa fiche (chemin d'origine, date) dans info/ ;
    autre disque : OSError."""
    home_trash = home_trash or trash_dir()
    files, info = os.path.join(home_trash, "files"), os.path.join(home_trash, "info")
    os.makedirs(files, exist_ok=True)
    os.makedirs(info, exist_ok=True)
    path = os.path.abspath(path)
    if os.stat(path, follow_symlinks=False).st_dev != os.stat(files).st_dev:
        raise OSError(18, "autre disque que la corbeille")
    name = os.path.basename(path)
    stem, ext = os.path.splitext(name)
    n, target = 1, name
    while True:
        try:
            fd = os.open(os.path.join(info, target + ".trashinfo"),
                         os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            break
        except FileExistsError:
            n += 1
            target = f"{stem}.{n}{ext}"
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("[Trash Info]\n"
                f"Path={quote(path)}\n"
                f"DeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
    try:
        os.rename(path, os.path.join(files, target))
    except OSError:
        os.remove(os.path.join(info, target + ".trashinfo"))
        raise
    return os.path.join(files, target)


def delete(paths):
    """Suppression définitive ; Result."""
    result = Result(len(paths))
    for path in paths:
        try:
            _remove(path)
        except OSError as e:
            result.error = _reason(e)
            break
        result.done.append(path)
    return result


def rename(path, new_name):
    """Renomme path en new_name (même dossier) ; rend le nouveau chemin
    (path si inchangé) ; FileOpError si refusé."""
    check_name(new_name)
    if new_name == os.path.basename(path):
        return path
    dst = os.path.join(os.path.dirname(path), new_name)
    if os.path.lexists(dst) and os.path.normcase(dst) != os.path.normcase(path):
        raise FileOpError(f"« {new_name} » existe déjà")
    try:
        os.rename(path, dst)
    except OSError as e:
        raise FileOpError(_reason(e)) from e
    return dst


# ----------------------------------------------------------------------
# Presse-papier interne
# ----------------------------------------------------------------------

class Clipboard:
    """Presse-papier du navigateur : set(chemins, cut), get() → (cut,
    chemins), clear()."""

    def __init__(self):
        self._cut, self._paths = False, []

    def set(self, paths, cut=False):
        self._cut, self._paths = bool(cut), [os.path.abspath(p) for p in paths]
        return True

    def get(self):
        return self._cut, list(self._paths)

    def clear(self):
        self._cut, self._paths = False, []


CLIPBOARD = Clipboard()               # partagé par toutes les ouvertures du navigateur
