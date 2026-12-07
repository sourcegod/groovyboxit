#python3
"""
    File: src/track_effects.py
    Chaîne d'effets d'une piste, côté données (Phase 9 étape 11d1,
    docs/DESIGN.md § Phase 9 étape 11a, E4, E5, E6) : sans wx.
    - une piste : {"effects": [{"name", "params", "bypass"}…], "active":
      chaîne appliquée (Effets > Appliquer les effets, avec Undo),
      "bypass": F9 (réglage d'écoute, sauvegardé, sans Undo propre)} ;
    - gardée par piste du pattern (clé "track_effects" du .gvp), et en
      direct dans le routeur (TrackRouter._track_effects), comme les autres
      réglages de piste ;
    - sync_chain met une effects.Chain au niveau de la description, en
      gardant les mémoires des effets restés en place (ajout ou retrait
      d'un seul effet : les autres ne sont pas rouverts).
    Date: Wed, 02/12/2026
    Author: Coolbrother
"""
import copy

import effects


# Cible « Master » des effets (Phase 9 étape 14f1, § 14a M4) : la chaîne
# Master, à la place d'un numéro de piste
MASTER = "master"


def fx_name(track):
    """« piste 3 », ou « Master »."""
    return "Master" if track == MASTER else f"piste {track + 1}"


def fx_of(track):
    """« de la piste 3 », ou « du Master »."""
    return "du Master" if track == MASTER else f"de la piste {track + 1}"


def default():
    """Piste sans effet : chaîne vide, appliquée, sans bypass."""
    return {"effects": [], "active": True, "bypass": False}


def normalize(fx):
    """Description propre d'une piste lue d'un fichier ou d'un ancien
    projet (None ou mal formée → défaut) ; copie, jamais l'original."""
    if not isinstance(fx, dict):
        return default()
    out = default()
    out["active"] = fx.get("active", True) is not False
    out["bypass"] = fx.get("bypass") is True
    for e in fx.get("effects") or ():
        if isinstance(e, dict) and isinstance(e.get("name"), str):
            params = e.get("params")
            out["effects"].append({"name": e["name"],
                                   "params": dict(params) if isinstance(params, dict) else {},
                                   "bypass": e.get("bypass") is True})
    return out


def normalize_list(lst, n):
    """n descriptions de pistes (complétées par des défauts)."""
    lst = list(lst or ())[:n] if lst else []
    return [normalize(fx) for fx in lst] + [default() for _ in range(n - len(lst))]


def copy_list(lst):
    """Copie profonde (état de l'Undo, pattern du store)."""
    return copy.deepcopy(list(lst))


def heard(fx):
    """Vrai si la chaîne s'entend : appliquée et sans bypass."""
    return bool(fx["active"]) and not fx["bypass"]


def new_effect(name, params=None):
    """Effet ajouté : paramètres complets et vérifiés (défauts)."""
    return {"name": name, "params": effects.check_params(name, params), "bypass": False}


def sync_chain(chain, fx):
    """Met chain au niveau de fx : un effet ajouté ou retiré seul l'est
    tel quel (fondu d'entrée, mémoires des autres gardées) ; sinon la chaîne
    est rechargée ; puis paramètres, bypass de chaque effet, bypass de la
    chaîne (non entendue si retirée ou en bypass). ValueError si un
    paramètre est refusé au rechargement (chaîne inchangée)."""
    want = fx["effects"]
    have = chain.describe()
    hn, wn = [d["name"] for d in have], [d["name"] for d in want]
    if hn != wn:
        i = _one_more(hn, wn)
        j = None if i is not None else _one_more(wn, hn)
        if i is not None and want[i]["name"] in effects.names():
            w = want[i]
            chain.insert(w["name"], w["params"], index=i, bypass=w["bypass"])
        elif j is not None:
            chain.remove(j)
        else:
            chain.load(want)
        have = chain.describe()
    missing = set(chain.missing())
    for i, (h, w) in enumerate(zip(have, want)):
        if h["name"] not in missing:
            for k, v in w["params"].items():
                if h["params"].get(k) != v:
                    chain.set_param(i, k, v)
        if h["bypass"] != w["bypass"]:
            chain.set_effect_bypass(i, w["bypass"])
    off = not heard(fx)
    if chain.bypass != off:
        chain.set_bypass(off)


def _one_more(short, long):
    """Position i telle que long sans son élément i = short, sinon None."""
    if len(long) != len(short) + 1:
        return None
    for i in range(len(long)):
        if long[:i] + long[i + 1:] == short:
            return i
    return None
