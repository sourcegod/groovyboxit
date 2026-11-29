#python3
"""
    File: src/process/fade.py
    Traitement Fondu / Enveloppe… : fondu d'entrée ou de sortie sur toute
    la longueur du signal, de forme linéaire, exponentielle ou exponentielle
    inverse (Phase 9 étape 6b1, docs/DESIGN.md § Phase 9 étape 6a, T5).

    Courbes, t allant de 0 (premier échantillon) à 1 (dernier) :
    - linéaire : g(t) = t ;
    - exponentielle (départ lent, fin rapide) :
          g(t) = (exp(K t) − 1) / (exp(K) − 1) ;
    - exponentielle inverse (départ rapide, fin lente) :
          g(t) = (1 − exp(−K t)) / (1 − exp(−K)) ;
    K = raideur (paramètre "curve", 1 à 10, défaut CURVE_K = 5 ; Phase 9
    étape 7b1 : réglée par les Préférences, absente du dialogue — "dialog":
    False). Un Fade In vaut g(t) ; un Fade Out vaut g(1 − t), son miroir
    dans le temps. Le Fade In part de 0, le Fade Out finit à 0.

    Règles de src/process/ : voir gain.py (numpy seul, fonction pure,
    paramètres décrits en données).

    Signature C équivalente :
        typedef enum { FADE_IN_LINEAR, FADE_OUT_LINEAR, FADE_IN_EXP,
                       FADE_OUT_EXP, FADE_IN_INVEXP, FADE_OUT_INVEXP
                     } FadeShape;           /* ordre de SHAPES */
        typedef struct { FadeShape shape; float curve; } FadeParams;
        void fade_process(const float *in, float *out, size_t frames,
                          int channels, int samplerate, const FadeParams *p);

    Date: Thu, 26/11/2026
    Author: Coolbrother
"""
import numpy as np

NAME = "fade"
LABEL = "Fondu / Enveloppe"
CURVE_K = 5.0

# Choix énuméré : identifiant (ordre = enum C) et libellé de la liste.
SHAPES = [
    ("in_linear", "Fade In linéaire"),
    ("out_linear", "Fade Out linéaire"),
    ("in_exp", "Fade In exponentiel"),
    ("out_exp", "Fade Out exponentiel"),
    ("in_invexp", "Fade In exponentiel inverse"),
    ("out_invexp", "Fade Out exponentiel inverse"),
]
PARAMS = [
    {"name": "shape", "label": "Type", "type": "choice",
     "choices": [s[0] for s in SHAPES], "labels": [s[1] for s in SHAPES],
     "default": "in_linear"},
    # raideur des fondus exponentiels (7b1) : Préférences, pas le dialogue
    {"name": "curve", "label": "Raideur des fondus exponentiels", "type": "float",
     "min": 1.0, "max": 10.0, "step": 1.0, "default": CURVE_K, "unit": "",
     "dialog": False},
]


def _curve(kind, t, k=CURVE_K):
    """Fondu d'entrée de forme kind ("linear", "exp", "invexp") en t ∈ [0, 1],
    raideur k (formes exponentielles)."""
    if kind == "linear":
        return t
    k = float(k)
    if kind == "exp":
        return np.expm1(k * t) / np.expm1(k)
    if kind == "invexp":
        return -np.expm1(-k * t) / -np.expm1(-k)
    raise ValueError("forme de fondu inconnue : %r" % kind)


def gains_at(shape, t, curve=CURVE_K):
    """Gains (float32) du fondu shape aux positions t ∈ [0, 1] (bornées) :
    0 = début du fondu, 1 = sa fin ; curve : raideur des formes
    exponentielles (7b1). Sert au fondu d'ensemble de plusieurs clips
    (Phase 9 étape 6f1, essai) : chaque clip reçoit la partie du fondu qui
    tombe sur lui.
    C : float fade_gain(FadeShape shape, float t, float curve);"""
    ids = [s[0] for s in SHAPES]
    if shape not in ids:
        raise ValueError("type de fondu inconnu : %r" % shape)
    direction, kind = shape.split("_", 1)
    t = np.clip(np.asarray(t, dtype=np.float64), 0.0, 1.0)
    if direction == "out":
        t = 1.0 - t
    return _curve(kind, t, curve).astype(np.float32)


def envelope(shape, frames, curve=CURVE_K):
    """Gains (float32, longueur frames) du fondu shape sur toute la
    longueur (premier échantillon t = 0, dernier t = 1), raideur curve."""
    return gains_at(shape, np.linspace(0.0, 1.0, int(frames), dtype=np.float64), curve)


def process(data, samplerate, params):
    """Copie de data multipliée par l'enveloppe du fondu params["shape"],
    raideur params["curve"] (CURVE_K si absente)."""
    data = np.asarray(data, dtype=np.float32)
    g = envelope(params["shape"], data.shape[0], params.get("curve", CURVE_K))
    if data.ndim == 2:
        g = g[:, None]
    return (data * g).astype(np.float32)
