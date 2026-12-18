#python3
"""
    Paquet effects — effets en temps réel de GroovyboxIt (Phase 9 étape
    11b1, docs/DESIGN.md § Phase 9 étape 11a, E2, E3).

    Paquet AUTONOME : il n'importe rien de GroovyboxIt ni de wx ; numpy
    seul ; écrit pour être porté tel quel en C/C++ :
    - un fichier par effet (amplifier.py, delay.py, distortion.py,
      chorus.py), avec NAME, LABEL, KIND ("audio" ; "midi" plus tard),
      PARAMS (même description que src/process/ : le dialogue de l'appli se
      construit à partir d'elle) et cinq fonctions, comme une interface C :
        open(samplerate, channels, params) -> état   (toute la mémoire ici)
        process(état, inp, out)   blocs float32 (trames, canaux) ; out peut
                                  être inp (sur place) ; en C, aucune
                                  allocation par bloc
        set_param(état, nom, valeur)   pris au bloc suivant, gains lissés
        reset(état)               vide les mémoires (lignes à retard…)
        close(état)
    - EffectType regroupe ces fonctions ; les effets internes et les effets
      EXTERNES passent par lui : register(EffectType(…)) avec des fonctions
      passées en paramètres (bibliothèque C par ctypes, hôte LADSPA / LV2,
      VST plus tard), sans rien changer à la chaîne. Équivalent C :
        typedef struct {
            const char *name, *label; int kind;
            const ParamDesc *params; int n_params;
            void *(*open)(double sr, int channels, const double *params);
            void  (*process)(void *st, const float *in, float *out,
                             int frames, int channels);
            void  (*set_param)(void *st, int index, double value);
            void  (*reset)(void *st);
            void  (*close)(void *st);
        } EffectType;
    - Chain : effets en série d'une piste, chacun avec son bypass, plus le
      bypass de la chaîne ; bascules de bypass par un fondu de FADE_MS.

    Usage :
        import effects
        chain = effects.Chain(44100, 2)
        chain.insert("delay", {"time_ms": 250})
        chain.process(bloc)              # bloc (trames, 2) float32, sur place
        effects.names("audio")           # ["amplifier", "delay", …]

    python3 -m effects : une chaîne appliquée à un fichier WAV, bloc par
    bloc (seul __main__.py lit et écrit les fichiers, par soundfile).

    Fils d'exécution : process() tourne dans le thread de la carte son ;
    insert, remove, load remplacent la liste entière des effets (lecture
    sans verrou dans le callback) ; set_param et les bypass changent des
    nombres de l'état, pris au bloc suivant. En C/C++, il faudra un échange
    sans verrou et une fermeture différée des effets retirés.

    Date: Tue, 01/12/2026
    Author: Coolbrother
"""
import numpy as np

from . import amplifier, chorus, delay, distortion
from ._params import check_params as _check_params
from ._params import check_value as _check_value
from ._params import find as _find

__all__ = ["EffectType", "register", "unregister", "names", "get", "label_of",
           "params_of", "defaults", "check_params", "check_value", "Chain", "FADE_MS",
           "KINDS"]

KINDS = ("audio", "midi")
MEMORY_S = 2.0                  # effet externe sans memory()
FADE_MS = 10.0                  # fondu des bascules de bypass et de l'ajout


class EffectType:
    """Type d'effet : nom, libellé, genre, description des paramètres et
    fonctions open / process / set_param / reset / close. set_param absent :
    l'effet est rouvert avec les nouveaux paramètres (mémoires perdues) ;
    reset absent : rouvert aussi ; close absent : rien. memory(params) ->
    secondes (Phase 9 étape 12f1) : le plus long silence possible entre ce
    qui entre et ce qui en ressort (temps d'un Delay) ; un rendu attend
    cette durée de silence avant de croire les queues finies ; absent :
    MEMORY_S."""
    __slots__ = ("name", "label", "kind", "params", "open", "process",
                 "set_param", "reset", "close", "memory")

    def __init__(self, name, label, kind, params, open, process,
                 set_param=None, reset=None, close=None, memory=None):
        if kind not in KINDS:
            raise ValueError("%s : genre d'effet inconnu : %r" % (name, kind))
        if not callable(open) or not callable(process):
            raise ValueError("%s : open et process doivent être des fonctions" % name)
        self.name, self.label, self.kind = str(name), str(label), kind
        self.params = [dict(p) for p in params]
        self.open, self.process = open, process
        self.set_param, self.reset, self.close = set_param, reset, close
        self.memory = memory

    @classmethod
    def from_module(cls, m):
        """Type d'un module d'effet interne (NAME, LABEL, KIND, PARAMS et
        les cinq fonctions)."""
        return cls(m.NAME, m.LABEL, m.KIND, m.PARAMS, m.open, m.process,
                   m.set_param, m.reset, m.close, getattr(m, "memory", None))


_BUILTIN = (amplifier, delay, distortion, chorus)      # ordre du menu
_REGISTRY = {}


def register(effect_type, replace=False):
    """Ajoute un type d'effet (interne ou externe) au registre ; ValueError
    si le nom est déjà pris (sauf replace=True)."""
    if not isinstance(effect_type, EffectType):
        raise ValueError("register attend un EffectType")
    if effect_type.name in _REGISTRY and not replace:
        raise ValueError("effet déjà enregistré : %r" % effect_type.name)
    _REGISTRY[effect_type.name] = effect_type
    return effect_type


def unregister(name):
    """Retire un type d'effet du registre (rien s'il est absent)."""
    _REGISTRY.pop(name, None)


for _m in _BUILTIN:
    register(EffectType.from_module(_m))


def names(kind=None):
    """Noms des effets enregistrés, dans l'ordre d'enregistrement ; kind :
    "audio" ou "midi" pour ne garder que ce genre."""
    return [n for n, t in _REGISTRY.items() if kind is None or t.kind == kind]


def get(name):
    """Type de l'effet name ; KeyError s'il est inconnu."""
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError("effet inconnu : %r" % (name,)) from None


def label_of(name):
    return get(name).label


def params_of(name):
    """Description des paramètres (copie)."""
    return [dict(p) for p in get(name).params]


def defaults(name):
    return {p["name"]: p["default"] for p in get(name).params}


def check_params(name, params=None):
    """Paramètres complets et vérifiés de l'effet name (défauts pour les
    absents) ; ValueError pour un nom inconnu ou une valeur refusée."""
    return _check_params(name, get(name).params, params)


def check_value(name, param, value):
    """Valeur vérifiée du paramètre param de l'effet name (dialogue
    « Paramètres des Effets… », Phase 9 étape 11h1) ; ValueError si le
    paramètre est inconnu ou la valeur refusée."""
    desc = get(name).params
    return _check_value(name, _find(name, desc, param), value)


# ----------------------------------------------------------------------
# Chaîne d'effets en série
# ----------------------------------------------------------------------

class _Slot:
    """Un effet de la chaîne. etype None : effet inconnu (au chargement d'un
    projet), gardé pour la sauvegarde mais muet. cur / tgt : part de l'effet
    entendue (0 = contourné, 1 = entendu), fondu de l'un à l'autre."""
    __slots__ = ("name", "etype", "params", "bypass", "state", "cur", "tgt")

    def __init__(self, name, etype, params, bypass, state):
        self.name, self.etype, self.params = name, etype, params
        self.bypass, self.state = bypass, state
        self.cur = self.tgt = 0.0 if bypass else 1.0


class Chain:
    """Effets en série d'une piste. process(bloc) traite sur place un bloc
    float32 (trames, channels)."""

    def __init__(self, samplerate=44100, channels=2):
        self.samplerate = int(samplerate)
        self.channels = int(channels)
        self._slots = ()
        self._bypass = False
        self._cur = self._tgt = 1.0                       # part de la chaîne entendue
        self._fade_step = 1.0 / max(1.0, self.samplerate * FADE_MS / 1000.0)
        self._dry = np.zeros((1024, self.channels), dtype=np.float32)
        self._dry2 = np.zeros((1024, self.channels), dtype=np.float32)

    # -- contenu ---------------------------------------------------------

    def __len__(self):
        return len(self._slots)

    def names(self):
        return [s.name for s in self._slots]

    def describe(self):
        """Contenu sauvegardable : [{"name", "params", "bypass"}…]."""
        return [{"name": s.name, "params": dict(s.params), "bypass": s.bypass}
                for s in self._slots]

    def missing(self):
        """Noms des effets inconnus du registre (muets)."""
        return [s.name for s in self._slots if s.etype is None]

    def _make(self, name, params, bypass, fade_in):
        etype = _REGISTRY.get(name)
        if etype is None:
            return _Slot(name, None, dict(params or {}), bool(bypass), None)
        params = check_params(name, params)
        slot = _Slot(name, etype, params, bool(bypass),
                     etype.open(self.samplerate, self.channels, dict(params)))
        if fade_in and not bypass:
            slot.cur = 0.0
        return slot

    def load(self, desc):
        """Remplace toute la chaîne par desc ([{"name", "params", "bypass"}…]) ;
        ValueError pour des paramètres refusés (rien n'est changé)."""
        new = tuple(self._make(d["name"], d.get("params"), d.get("bypass", False), False)
                    for d in desc or ())
        old, self._slots = self._slots, new
        self._close(old)

    def insert(self, name, params=None, index=None, bypass=False):
        """Ajoute l'effet name (KeyError s'il est inconnu) à la position
        index (None : à la fin), avec un fondu d'entrée ; rend sa position."""
        get(name)
        slot = self._make(name, params, bypass, True)
        slots = list(self._slots)
        index = len(slots) if index is None else max(0, min(len(slots), int(index)))
        slots.insert(index, slot)
        self._slots = tuple(slots)
        return index

    def remove(self, index):
        """Retire l'effet index ; rend sa description."""
        slots = list(self._slots)
        slot = slots.pop(index)
        self._slots = tuple(slots)
        self._close((slot,))
        return {"name": slot.name, "params": dict(slot.params), "bypass": slot.bypass}

    def params(self, index):
        return dict(self._slots[index].params)

    def set_param(self, index, name, value):
        """Change un paramètre de l'effet index (vérifié), pris au bloc
        suivant ; rend la valeur gardée."""
        slot = self._slots[index]
        if slot.etype is None:
            raise ValueError("%s : effet inconnu, paramètres figés" % slot.name)
        value = _check_value(slot.name, _find(slot.name, slot.etype.params, name), value)
        slot.params[name] = value
        if slot.etype.set_param is not None:
            slot.etype.set_param(slot.state, name, value)
        else:
            self._reopen(slot)
        return value

    def _reopen(self, slot):
        old = slot.state
        slot.state = slot.etype.open(self.samplerate, self.channels, dict(slot.params))
        if slot.etype.close is not None:
            slot.etype.close(old)

    # -- bypass ------------------------------------------------------------

    def effect_bypass(self, index):
        return self._slots[index].bypass

    def set_effect_bypass(self, index, flag):
        """Bypass de l'effet index seulement, avec un fondu ; un effet qui
        revient après un contournement complet repart de mémoires vides."""
        slot = self._slots[index]
        flag = bool(flag)
        if not flag and slot.cur == 0.0 and slot.etype is not None:
            self._reset_slot(slot)
        slot.bypass = flag
        slot.tgt = 0.0 if flag else 1.0

    @property
    def bypass(self):
        return self._bypass

    def set_bypass(self, flag):
        """Bypass de toute la chaîne, avec un fondu."""
        flag = bool(flag)
        if not flag and self._cur == 0.0:
            self.reset()
        self._bypass = flag
        self._tgt = 0.0 if flag else 1.0

    # -- état ----------------------------------------------------------------

    def _reset_slot(self, slot):
        if slot.etype.reset is not None:
            slot.etype.reset(slot.state)
        else:
            self._reopen(slot)

    def reset(self):
        """Vide les mémoires de tous les effets (queues de Delay, Chorus…)."""
        for slot in self._slots:
            if slot.etype is not None:
                self._reset_slot(slot)

    def close(self):
        old, self._slots = self._slots, ()
        self._close(old)

    @staticmethod
    def _close(slots):
        for slot in slots:
            if slot.etype is not None and slot.etype.close is not None:
                slot.etype.close(slot.state)
            slot.state = None

    def memory(self):
        """Secondes de silence après lesquelles plus rien ne peut ressortir
        de la chaîne (somme des effets en série, Phase 9 étape 12f1)."""
        return sum(MEMORY_S if s.etype.memory is None else float(s.etype.memory(s.params))
                   for s in self._slots if s.etype is not None)

    def silent(self):
        """Vrai si rien ne s'entend (chaîne vide ou contournée)."""
        return not self._slots or (self._cur == 0.0 and self._tgt == 0.0)

    # -- traitement ------------------------------------------------------------

    def _scratch(self, attr, frames):
        buf = getattr(self, attr)
        if len(buf) < frames:                       # bloc plus long : agrandi une fois
            buf = np.zeros((frames, self.channels), dtype=np.float32)
            setattr(self, attr, buf)
        return buf[:frames]

    def _fade(self, cur, tgt, frames):
        """Courbe (frames, 1) de cur vers tgt au pas du fondu ; nouvelle valeur."""
        step = self._fade_step if tgt > cur else -self._fade_step
        g = cur + step * np.arange(1, frames + 1, dtype=np.float32)
        g = np.clip(g, min(cur, tgt), max(cur, tgt))
        return g[:, None], float(g[-1])

    def process(self, block):
        """Traite sur place block (trames, channels) float32."""
        slots = self._slots
        if not slots or (self._cur == 0.0 and self._tgt == 0.0):
            return
        frames = len(block)
        chain_fading = self._cur != self._tgt
        if chain_fading:
            dry = self._scratch("_dry", frames)
            dry[:] = block
        for slot in slots:
            # état lu une fois : le fil de l'interface peut remplacer la
            # chaîne (load, remove, close) pendant ce bloc et fermer les
            # anciens effets (état None) ; un effet fermé est sauté pour ce
            # bloc (Phase 9 étape 23i3). En C : libérer les anciens effets
            # seulement après le bloc en cours.
            state = slot.state
            if slot.etype is None or state is None or (slot.cur == 0.0 and slot.tgt == 0.0):
                continue
            if slot.cur == slot.tgt:
                slot.etype.process(state, block, block)
                continue
            dry2 = self._scratch("_dry2", frames)
            dry2[:] = block
            slot.etype.process(state, block, block)
            g, slot.cur = self._fade(slot.cur, slot.tgt, frames)
            block[:] = dry2 + (block - dry2) * g
        if chain_fading:
            g, self._cur = self._fade(self._cur, self._tgt, frames)
            block[:] = dry + (block - dry) * g
