#python3
"""
    File: src/effects/amplifier.py
    Effet Amplifier : gain en dB, lissé sur un bloc quand il change (Phase 9
    étape 11b1, docs/DESIGN.md § Phase 9 étape 11a, E3).

    Règles de src/effects/ (portage C/C++) :
    - n'importe que numpy (ni wx, ni module de l'appli) ;
    - open(samplerate, channels, params) -> état (toute la mémoire ici) ;
      process(état, inp, out) : blocs float32 (trames, canaux), out peut
      être inp ; set_param(état, nom, valeur) pris au bloc suivant ;
      reset(état) vide les mémoires ; close(état) ;
    - paramètres décrits en données (PARAMS), comme src/process/.

    Signature C équivalente :
        typedef struct { float cur, tgt; } Amplifier;
        Amplifier *amplifier_open(double sr, int channels, const double *params);
        void amplifier_process(Amplifier *s, const float *in, float *out,
                               int frames, int channels);
        /* g va de cur à tgt sur le bloc ; out[i] = in[i] * g */

    Date: Tue, 01/12/2026
    Author: Coolbrother
"""
import numpy as np

from ._dsp import db_to_factor, ramp

NAME = "amplifier"
LABEL = "Amplifier"
KIND = "audio"
PARAMS = [
    {"name": "db", "label": "Gain", "type": "float", "min": -60.0, "max": 24.0,
     "step": 0.1, "default": 0.0, "unit": "dB"},
]


class State:
    __slots__ = ("cur", "tgt")

    def __init__(self, factor):
        self.cur = self.tgt = factor


def open(samplerate, channels, params):
    return State(db_to_factor(params["db"]))


def process(state, inp, out):
    g = ramp(state.cur, state.tgt, len(inp))
    np.multiply(inp, g, out=out)
    state.cur = state.tgt


def set_param(state, name, value):
    if name == "db":
        state.tgt = db_to_factor(value)


def reset(state):
    state.cur = state.tgt


def close(state):
    pass


def memory(params):
    """Secondes (sans mémoire) : voir EffectType."""
    return 0.0
