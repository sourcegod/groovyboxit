#python3
"""
    File: src/mediabrowser/listing.py
    Contenu d'un dossier pour le navigateur de medias (Phase 9 étape 21b1,
    docs/DESIGN.md § Phase 9 étape 21a1 M2, M3).

    Sans wx ni rien de GroovyboxIt, et sans Python particulier dans son
    interface (chaînes, listes, booléens) : réécrit tel quel en C/C++ si
    besoin.
    - list_dir(chemin, kinds, all_files) : dossiers d'abord, puis les
      medias dont l'extension est dans kinds ({".wav": "audio", ".mid":
      "midi"…}) ; all_files : aussi les autres fichiers (type FILE, filtre
      « Tous les fichiers (*.*) ») ; fichiers et dossiers cachés (« . »)
      laissés de côté ; tri naturel sans casse (« prise 2 » avant « prise
      10 ») ; OSError si le dossier ne se lit pas ; sort, descending :
      tri par nom, taille, date ou extension (Phase 9 étape 23b1, § 23a1
      W6 ; sort_entries, SORTS ; par Taille, la taille totale des dossiers
      est calculée, sous-dossiers compris : dir_sizes, essai de 23b1) ;
    - size_text(octets) : « 5,2 Go » ;
    - is_empty(chemin) : rien de visible dans le dossier (« Dossier vide ») ;
    - parent_dir(chemin) : dossier parent, None à la racine ;
    - start_dir(candidats) : premier dossier existant, sinon le dossier
      personnel ;
    - AUDIO_FORMATS : formats audio proposés un par un dans « Type de
      fichiers » (Phase 9 étape 21f2) ; without(kinds, formats, exts) :
      les mêmes sans des extensions (MP3 non lu par la libsndfile installée :
      c'est l'appli qui le sait).
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import os
import re
import shutil
import subprocess

DIR = "dir"
AUDIO = "audio"
MIDI = "midi"
FILE = "file"        # fichier qui n'est pas un media (filtre « Tous les fichiers »)

# Tris (Phase 9 étape 23b1, § 23a1 W6) : critère et libellé
NAME, SIZE, DATE, EXT = "name", "size", "date", "ext"
SORTS = ((NAME, "Nom"), (SIZE, "Taille"), (DATE, "Date"), (EXT, "Extension"))

# Formats lus par libsndfile (soundfile ; MP3 : 1.1.0 et plus) et fichiers
# MIDI : réglage par défaut
AUDIO_EXTENSIONS = (".wav", ".wave", ".flac", ".ogg", ".oga", ".mp3",
                    ".aif", ".aiff", ".aifc", ".au", ".caf", ".w64", ".rf64")

# Formats audio proposés un par un dans le filtre (libellé, extensions ;
# Phase 9 étape 21f2)
AUDIO_FORMATS = (
    ("AIFF", (".aif", ".aiff", ".aifc")),
    ("FLAC", (".flac",)),
    ("MP3", (".mp3",)),
    ("OGG", (".ogg", ".oga")),
    ("WAV", (".wav", ".wave", ".w64", ".rf64")),
)
MIDI_EXTENSIONS = (".mid", ".midi")
DEFAULT_KINDS = {**{e: AUDIO for e in AUDIO_EXTENSIONS},
                 **{e: MIDI for e in MIDI_EXTENSIONS}}


def without(kinds, formats, exts):
    """(kinds, formats) sans les extensions exts (Phase 9 étape 21f2) ; un
    format qui n'en a plus est retiré."""
    exts = {e.lower() for e in exts}
    kinds = {e: k for e, k in kinds.items() if e not in exts}
    formats = tuple((label, tuple(e for e in ex if e not in exts))
                    for label, ex in formats)
    return kinds, tuple(f for f in formats if f[1])


class Entry:
    """Ligne du navigateur : name (nom du fichier ou du dossier), path
    (chemin complet), kind (DIR, ou le type donné par kinds) ; size
    (octets ; un dossier : 0, sauf par Taille où c'est sa taille totale)
    et mtime (date de modification, secondes)
    pour le tri (23b1 ; 0 si illisibles)."""

    __slots__ = ("name", "path", "kind", "size", "mtime")

    def __init__(self, name, path, kind, size=0, mtime=0.0):
        self.name, self.path, self.kind = name, path, kind
        self.size, self.mtime = size, mtime

    @property
    def is_dir(self):
        return self.kind == DIR

    def __repr__(self):
        return f"Entry({self.name!r}, {self.kind!r})"


def natural_key(name):
    """Clé de tri naturel sans casse : les nombres comparés comme nombres."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part)
            for part in re.split(r"(\d+)", name.casefold()) if part]


def kind_of(name, kinds=None):
    """Type d'un fichier d'après son extension (sans casse), ou None."""
    kinds = DEFAULT_KINDS if kinds is None else kinds
    return kinds.get(os.path.splitext(name)[1].lower())


def extension(name):
    """Extension sans casse (« .wav »), « » sans extension."""
    return os.path.splitext(name)[1].casefold()


def sort_entries(entries, sort=NAME, descending=False):
    """Entrées triées (nouvelle liste) : dossiers en tête (comme Caja) ;
    par Nom, Date et Taille (taille totale, essai de 23b1), les dossiers
    suivent le critère et le sens ; par Extension, ils restent par nom
    croissant ; à égalité, tri naturel du nom (dans le sens demandé).
    Critère inconnu : Nom."""
    def name_key(e):
        return natural_key(e.name)

    dirs = [e for e in entries if e.is_dir]
    files = [e for e in entries if not e.is_dir]
    if sort in (DATE, SIZE):
        key = ((lambda e: (e.mtime, name_key(e))) if sort == DATE
               else (lambda e: (e.size, name_key(e))))
        dirs.sort(key=key, reverse=descending)
    elif sort == EXT:
        dirs.sort(key=name_key)
        key = lambda e: (extension(e.name), name_key(e))
    else:
        key = name_key
        dirs.sort(key=key, reverse=descending)
    files.sort(key=key, reverse=descending)
    return dirs + files


def dir_sizes(paths):
    """{chemin: taille totale en octets} des dossiers paths, sous-dossiers
    et fichiers cachés compris (essai de 23b1). Un seul appel à « du -s -b »
    (rapide, demande de l'utilisateur ; liens non suivis, lien dur compté
    une fois) ; du absent ou qui échoue (Windows, macOS sans -b) : calcul
    en Python (_walk_size). Un dossier qui ne se lit pas : ce qui se lit."""
    paths = list(paths)
    if not paths:
        return {}
    sizes = _du_sizes(paths)
    for path in paths:
        if path not in sizes:
            sizes[path] = _walk_size(path)
    return sizes


def _du_sizes(paths):
    du = shutil.which("du")
    if du is None:
        return {}
    try:
        out = subprocess.run([du, "-s", "-b", "--", *paths], capture_output=True,
                             text=True, errors="surrogateescape").stdout
    except OSError:
        return {}
    sizes = {}
    for row in out.splitlines():
        size, _tab, path = row.partition("\t")
        if size.isdigit() and path:
            sizes[path] = int(size)
    return sizes


def _walk_size(path):
    """Repli sans du : somme des tailles, liens non suivis."""
    total, stack = 0, [path]
    while stack:
        try:
            it = os.scandir(stack.pop())
        except OSError:
            continue
        with it:
            for de in it:
                try:
                    if de.is_dir(follow_symlinks=False):
                        stack.append(de.path)
                    elif de.is_file(follow_symlinks=False):
                        total += de.stat(follow_symlinks=False).st_size
                except OSError:
                    continue
    return total


SIZE_UNITS = ("o", "Ko", "Mo", "Go", "To")


def size_text(n):
    """« 512 o », « 5,2 Go », « 120 Mo » (une décimale sous 100, virgule)."""
    n, unit = float(n), 0
    while n >= 1024 and unit < len(SIZE_UNITS) - 1:
        n, unit = n / 1024, unit + 1
    if unit == 0 or n >= 100:
        return f"{int(round(n))} {SIZE_UNITS[unit]}"
    return f"{n:.1f}".replace(".", ",") + f" {SIZE_UNITS[unit]}"


def _stat(de):
    """(taille, date) d'une entrée de scandir ; illisible : (0, 0.0)."""
    try:
        st = de.stat()                      # suit les liens
    except OSError:
        return 0, 0.0
    return st.st_size, st.st_mtime


def list_dir(path, kinds=None, all_files=False, sort=NAME, descending=False):
    """Entrées du dossier path : dossiers, puis medias de kinds (all_files :
    puis tous les autres fichiers, de type FILE, mêlés aux medias dans le
    tri) ; triées par sort_entries(sort, descending) ; lève OSError
    (dossier absent, illisible)."""
    kinds = DEFAULT_KINDS if kinds is None else kinds
    dirs, media = [], []
    with os.scandir(path) as it:
        for de in it:
            if de.name.startswith("."):
                continue
            try:
                is_dir = de.is_dir()            # suit les liens
            except OSError:
                continue
            if is_dir:
                dirs.append(Entry(de.name, de.path, DIR, 0, _stat(de)[1]))
                continue
            kind = kind_of(de.name, kinds)
            if kind is None and all_files:
                kind = FILE
            if kind is not None:
                media.append(Entry(de.name, de.path, kind, *_stat(de)))
    if sort == SIZE:
        sizes = dir_sizes([e.path for e in dirs])
        for e in dirs:
            e.size = sizes.get(e.path, 0)
    return sort_entries(dirs + media, sort, descending)


def is_empty(path):
    """Vrai si le dossier path n'a rien de visible (ni dossier ni fichier
    hors des cachés) ; lève OSError."""
    with os.scandir(path) as it:
        return not any(not de.name.startswith(".") for de in it)


def parent_dir(path):
    """Dossier parent de path, ou None à la racine."""
    path = os.path.abspath(path)
    up = os.path.dirname(path)
    return None if up == path else up


def start_dir(candidates=()):
    """Premier dossier existant de candidates, sinon le dossier personnel."""
    for path in candidates:
        if path and os.path.isdir(path):
            return os.path.abspath(path)
    return os.path.expanduser("~")
