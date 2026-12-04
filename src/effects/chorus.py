#python3
"""
    File: src/effects/chorus.py
    Effet Chorus : ligne à retard modulée par un LFO sinusoïdal (Phase 9
    étape 11b1, docs/DESIGN.md § Phase 9 étape 11a, E3).
    - retard = retard de base + profondeur × (1 + sin) / 2 : de 5 à 40 ms ;
    - LFO déphasé de 90° entre gauche et droite (largeur stéréo) ;
    - lecture entre deux échantillons par interpolation linéaire ;
    - mélange 0 à 100 % : 0 = signal d'origine seul.
    Sans réinjection : le bloc est écrit dans la ligne, puis lu (calcul
    vectoriel). Règles de src/effects/ : voir amplifier.py.

    Signature C équivalente :
        typedef struct { float *buf; int cap, pos; double phase, inc;
                         float base, depth, mix; } Chorus;
        void chorus_process(Chorus *s, const float *in, float *out,
                            int frames, int channels);
        /* buf[pos] = in ; d = base + depth * (1 + sin(phase + c·π/2)) / 2 ;
           w = lecture interpolée à pos - d ; out = in (1 - mix) + w mix */

    Date: Tue, 01/12/2026
    Author: Coolbrother
"""
import math

import numpy as np

NAME = "chorus"
LABEL = "Chorus"
KIND = "audio"
CHUNK = 4096                    # bloc plus long : traité par morceaux
PARAMS = [
    {"name": "rate_hz", "label": "Vitesse", "type": "float", "min": 0.05, "max": 5.0,
     "step": 0.05, "default": 0.8, "unit": "Hz"},
    {"name": "depth_ms", "label": "Profondeur", "type": "float", "min": 0.0, "max": 10.0,
     "step": 0.1, "default": 3.0, "unit": "ms"},
    {"name": "delay_ms", "label": "Retard de base", "type": "float", "min": 5.0, "max": 30.0,
     "step": 0.5, "default": 12.0, "unit": "ms"},
    {"name": "mix", "label": "Mélange", "type": "float", "min": 0.0, "max": 100.0,
     "step": 1.0, "default": 50.0, "unit": "%"},
]


class State:
    __slots__ = ("sr", "buf", "cap", "pos", "phase", "inc", "base", "depth", "mix")

    def __init__(self, samplerate, channels):
        self.sr = int(samplerate)
        longest = int(self.sr * 0.041) + 2           # 30 + 10 ms, et la marge
        self.cap = longest + CHUNK
        self.buf = np.zeros((self.cap, channels), dtype=np.float32)
        self.pos = 0
        self.phase = 0.0
        self.inc = 0.0
        self.base = self.depth = 0.0
        self.mix = 0.0


def open(samplerate, channels, params):
    state = State(samplerate, channels)
    for name, value in params.items():
        set_param(state, name, value)
    return state


def process(state, inp, out):
    frames = len(inp)
    start = 0
    while start < frames:
        n = min(CHUNK, frames - start)
        _process_chunk(state, inp[start:start + n], out[start:start + n])
        start += n


def _process_chunk(state, x, out):
    n, channels = x.shape
    cap, buf = state.cap, state.buf
    t = np.arange(n)
    idx = state.pos + t
    buf[idx % cap] = x
    wet = np.empty(x.shape, dtype=np.float32)
    phase = state.phase + state.inc * t
    for c in range(channels):
        lfo = 0.5 * (1.0 + np.sin(phase + c * math.pi / 2))
        d = state.base + state.depth * lfo                 # en échantillons
        r = idx - d
        i0 = np.floor(r).astype(np.int64)
        frac = (r - i0).astype(np.float32)
        wet[:, c] = buf[i0 % cap, c] * (1 - frac) + buf[(i0 + 1) % cap, c] * frac
    mix = np.float32(state.mix)
    out[:] = x * (1 - mix) + wet * mix
    state.pos = (state.pos + n) % cap
    state.phase = (state.phase + state.inc * n) % (2 * math.pi)


def set_param(state, name, value):
    if name == "rate_hz":
        state.inc = 2 * math.pi * float(value) / state.sr
    elif name == "depth_ms":
        state.depth = float(value) * state.sr / 1000.0
    elif name == "delay_ms":
        state.base = float(value) * state.sr / 1000.0
    elif name == "mix":
        state.mix = float(value) / 100.0


def reset(state):
    state.buf[:] = 0.0
    state.pos = 0
    state.phase = 0.0


def close(state):
    pass


def memory(params):
    """Secondes (retard le plus long) : voir EffectType."""
    return (params["delay_ms"] + params["depth_ms"]) / 1000.0
