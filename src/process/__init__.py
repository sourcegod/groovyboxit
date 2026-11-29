#python3
"""
    Paquet process — traitements audio hors temps réel du menu
    Traitement > Audio (GroovyboxIt, Phase 9 étape 6b1, docs/DESIGN.md
    § Phase 9 étape 6a, T1).

    Paquet AUTONOME : il n'importe rien de GroovyboxIt ; chaque traitement
    n'importe que numpy et s'écrit pour être porté tel quel en C/C++ :
    - un fichier par traitement (gain.py, normalize.py, fade.py,
      reverse.py), avec NAME, LABEL, PARAMS et une fonction pure
      process(data, samplerate, params) -> data ;
    - data = tableau float32 (échantillons, canaux) ou (échantillons,),
      jamais modifié sur place ;
    - PARAMS décrit les paramètres en données (nom, libellé, type "float",
      "int" ou "choice", min, max, pas, défaut, unité, choix et libellés ;
      "dialog": False pour un paramètre réglé ailleurs — Préférences —, absent
      du dialogue, Phase 9 étape 7b1) : le dialogue de l'appli se construit
      à partir de cette description ;
      les futurs effets en temps réel garderont la même description.

    Usage :
        import process
        out = process.run("gain", data, 44100, {"db": 3.0})
        process.names()            # ["gain", "normalize", "fade", "reverse"]
        process.params_of("fade")  # description des paramètres

    python3 -m process : traitement d'un fichier WAV en ligne de commande
    (seul __main__.py lit et écrit les fichiers, par soundfile).

    Date: Thu, 26/11/2026
    Author: Coolbrother
"""
import numpy as np

from . import fade, gain, normalize, reverse

__all__ = ["names", "get", "label_of", "params_of", "dialog_params", "defaults",
           "check_params", "run"]

_MODULES = (gain, normalize, fade, reverse)
_REGISTRY = {m.NAME: m for m in _MODULES}


def names():
    """Noms des traitements, dans l'ordre du menu."""
    return [m.NAME for m in _MODULES]


def get(name):
    """Module du traitement name ; KeyError s'il est inconnu."""
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError("traitement inconnu : %r" % (name,)) from None


def label_of(name):
    """Libellé du traitement (« Gain », « Normaliser »…)."""
    return get(name).LABEL


def params_of(name):
    """Description des paramètres du traitement (copie)."""
    return [dict(p) for p in get(name).PARAMS]


def dialog_params(name):
    """Description des paramètres que le dialogue montre (sans ceux marqués
    "dialog": False), copie."""
    return [p for p in params_of(name) if p.get("dialog", True)]


def defaults(name):
    """Paramètres par défaut du traitement {nom: valeur}."""
    return {p["name"]: p["default"] for p in get(name).PARAMS}


def check_params(name, params=None):
    """Paramètres complets et vérifiés du traitement : les absents prennent
    leur défaut ; ValueError pour un nom inconnu, une valeur hors bornes ou
    un choix absent de la liste."""
    params = dict(params or {})
    desc = get(name).PARAMS
    known = {p["name"] for p in desc}
    extra = sorted(set(params) - known)
    if extra:
        raise ValueError("%s : paramètre inconnu : %s" % (name, ", ".join(extra)))
    out = {}
    for p in desc:
        value = params.get(p["name"], p["default"])
        kind = p["type"]
        if kind == "choice":
            if value not in p["choices"]:
                raise ValueError("%s : %s doit valoir %s (reçu %r)"
                                 % (name, p["name"], ", ".join(p["choices"]), value))
        elif kind in ("float", "int"):
            try:
                value = float(value) if kind == "float" else int(value)
            except (TypeError, ValueError):
                raise ValueError("%s : %s n'est pas un nombre (reçu %r)"
                                 % (name, p["name"], value)) from None
            if not np.isfinite(value) or not p["min"] <= value <= p["max"]:
                raise ValueError("%s : %s hors de [%g, %g] (reçu %r)"
                                 % (name, p["name"], p["min"], p["max"], value))
        else:
            raise ValueError("%s : type de paramètre inconnu : %r" % (name, kind))
        out[p["name"]] = value
    return out


def run(name, data, samplerate, params=None):
    """Résultat du traitement name sur data (float32, jamais modifié), après
    vérification des paramètres."""
    module = get(name)
    data = np.asarray(data, dtype=np.float32)
    if data.ndim not in (1, 2):
        raise ValueError("data : tableau (échantillons,) ou (échantillons, canaux) attendu")
    return module.process(data, int(samplerate), check_params(name, params))
