#python3
"""
    File: src/effects/delay.py
    Effet Simple Delay : ligne à retard circulaire avec réinjection (Phase 9
    étape 11b1, docs/DESIGN.md § Phase 9 étape 11a, E3).
    - temps 1 à 2000 ms ; la ligne de 2 s est allouée à l'ouverture ;
    - réinjection 0 à 95 % : ce qui ressort de la ligne y repart, atténué ;
    - mélange 0 à 100 % : 0 = signal d'origine seul, 100 = écho seul ;
    - un changement de temps est pris au bloc suivant (saut de lecture).
    Règles de src/effects/ : voir amplifier.py.

    Signature C équivalente :
        typedef struct { float *buf; int cap, pos, delay; float fb, mix; } Delay;
        void delay_process(Delay *s, const float *in, float *out,
                           int frames, int channels);
        /* par échantillon : d = buf[pos - delay] ;
           buf[pos] = in + fb * d ; out = in * (1 - mix) + d * mix ; pos++ */

    Python : traité par morceaux d'au plus « delay » échantillons, pour que
    ce qui est lu dans la ligne soit toujours déjà écrit (calcul vectoriel).

    Date: Tue, 01/12/2026
    Author: Coolbrother
"""
import numpy as np

NAME = "delay"
LABEL = "Simple Delay"
KIND = "audio"
MAX_MS = 2000.0
PARAMS = [
    {"name": "time_ms", "label": "Temps", "type": "float", "min": 1.0, "max": MAX_MS,
     "step": 1.0, "default": 350.0, "unit": "ms"},
    {"name": "feedback", "label": "Réinjection", "type": "float", "min": 0.0, "max": 95.0,
     "step": 1.0, "default": 35.0, "unit": "%"},
    {"name": "mix", "label": "Mélange", "type": "float", "min": 0.0, "max": 100.0,
     "step": 1.0, "default": 30.0, "unit": "%"},
]


class State:
    __slots__ = ("sr", "buf", "cap", "pos", "delay", "fb", "mix")

    def __init__(self, samplerate, channels):
        self.sr = int(samplerate)
        self.cap = int(self.sr * MAX_MS / 1000.0) + 1
        self.buf = np.zeros((self.cap, channels), dtype=np.float32)
        self.pos = 0
        self.delay = 1
        self.fb = 0.0
        self.mix = 0.0


def open(samplerate, channels, params):
    state = State(samplerate, channels)
    for name, value in params.items():
        set_param(state, name, value)
    return state


def process(state, inp, out):
    frames = len(inp)
    d, cap, buf = state.delay, state.cap, state.buf
    fb, mix = np.float32(state.fb), np.float32(state.mix)
    start = 0
    while start < frames:
        n = min(d, frames - start)
        idx = np.arange(state.pos, state.pos + n)
        x = inp[start:start + n]
        delayed = buf[(idx - d) % cap]
        buf[idx % cap] = x + fb * delayed
        out[start:start + n] = x * (1 - mix) + delayed * mix
        state.pos = (state.pos + n) % cap
        start += n


def set_param(state, name, value):
    if name == "time_ms":
        state.delay = max(1, min(state.cap - 1, int(round(float(value) * state.sr / 1000.0))))
    elif name == "feedback":
        state.fb = float(value) / 100.0
    elif name == "mix":
        state.mix = float(value) / 100.0


def reset(state):
    state.buf[:] = 0.0
    state.pos = 0


def close(state):
    pass


def memory(params):
    """Secondes (un écho revient après « temps ») : voir EffectType."""
    return params["time_ms"] / 1000.0
