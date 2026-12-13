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
      10 ») ; OSError si le dossier ne se lit pas ;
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

DIR = "dir"
AUDIO = "audio"
MIDI = "midi"
FILE = "file"        # fichier qui n'est pas un media (filtre « Tous les fichiers »)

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
    (chemin complet), kind (DIR, ou le type donné par kinds)."""

    __slots__ = ("name", "path", "kind")

    def __init__(self, name, path, kind):
        self.name, self.path, self.kind = name, path, kind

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


def list_dir(path, kinds=None, all_files=False):
    """Entrées du dossier path : dossiers, puis medias de kinds (all_files :
    puis tous les autres fichiers, de type FILE, mêlés aux medias dans le
    tri) ; lève OSError (dossier absent, illisible)."""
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
                dirs.append(Entry(de.name, de.path, DIR))
                continue
            kind = kind_of(de.name, kinds)
            if kind is None and all_files:
                kind = FILE
            if kind is not None:
                media.append(Entry(de.name, de.path, kind))
    dirs.sort(key=lambda e: natural_key(e.name))
    media.sort(key=lambda e: natural_key(e.name))
    return dirs + media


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
