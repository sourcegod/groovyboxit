#python3
"""
    File: src/effects/_params.py
    Vérification des paramètres d'un effet à partir de leur description
    (PARAMS), même format que src/process/ (Phase 9 étape 11b1,
    docs/DESIGN.md § Phase 9 étape 11a, E2) : nom, libellé, type "float",
    "int" ou "choice", min, max, pas, défaut, unité, choix et libellés.
    Recopié de process.check_params pour que le paquet reste autonome.
    Date: Tue, 01/12/2026
    Author: Coolbrother
"""
import math


def check_value(effect, p, value):
    """Valeur vérifiée du paramètre décrit par p ; ValueError hors bornes,
    choix absent ou type inconnu."""
    kind = p["type"]
    if kind == "choice":
        if value not in p["choices"]:
            raise ValueError("%s : %s doit valoir %s (reçu %r)"
                             % (effect, p["name"], ", ".join(p["choices"]), value))
        return value
    if kind in ("float", "int"):
        try:
            value = float(value) if kind == "float" else int(value)
        except (TypeError, ValueError):
            raise ValueError("%s : %s n'est pas un nombre (reçu %r)"
                             % (effect, p["name"], value)) from None
        if not math.isfinite(value) or not p["min"] <= value <= p["max"]:
            raise ValueError("%s : %s hors de [%g, %g] (reçu %r)"
                             % (effect, p["name"], p["min"], p["max"], value))
        return value
    raise ValueError("%s : type de paramètre inconnu : %r" % (effect, kind))


def check_params(effect, desc, params=None):
    """Paramètres complets et vérifiés : les absents prennent leur défaut ;
    ValueError pour un nom inconnu ou une valeur refusée."""
    params = dict(params or {})
    known = {p["name"] for p in desc}
    extra = sorted(set(params) - known)
    if extra:
        raise ValueError("%s : paramètre inconnu : %s" % (effect, ", ".join(extra)))
    return {p["name"]: check_value(effect, p, params.get(p["name"], p["default"]))
            for p in desc}


def find(effect, desc, name):
    """Description du paramètre name ; ValueError s'il est inconnu."""
    for p in desc:
        if p["name"] == name:
            return p
    raise ValueError("%s : paramètre inconnu : %s" % (effect, name))
