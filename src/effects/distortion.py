#python3
"""
    File: src/effects/distortion.py
    Effet Distortion : gain d'entrée, saturation douce (tanh) ou dure
    (écrêtage à ±1), tonalité (passe-bas à un pôle), niveau, mélange (Phase 9
    étape 11b1, docs/DESIGN.md § Phase 9 étape 11a, E3). Gains lissés sur un
    bloc quand ils changent. Règles de src/effects/ : voir amplifier.py.

    Signature C équivalente :
        typedef enum { DIST_SOFT, DIST_HARD } DistShape;
        typedef struct { DistShape shape; float drive, level, mix, a;
                         float z[2]; } Distortion;
        void distortion_process(Distortion *s, const float *in, float *out,
                                int frames, int channels);
        /* y = shape(in * drive) ; z += a * (y - z) ;
           out = in * (1 - mix) + z * level * mix */

    Date: Tue, 01/12/2026
    Author: Coolbrother
"""
import numpy as np

from ._dsp import db_to_factor, one_pole, one_pole_coef, ramp

NAME = "distortion"
LABEL = "Distortion"
KIND = "audio"
PARAMS = [
    {"name": "shape", "label": "Type", "type": "choice", "default": "soft",
     "choices": ["soft", "hard"],
     "labels": ["Saturation douce (tanh)", "Saturation dure (écrêtage)"]},
    {"name": "drive_db", "label": "Gain d'entrée", "type": "float", "min": 0.0, "max": 40.0,
     "step": 0.5, "default": 12.0, "unit": "dB"},
    {"name": "tone_hz", "label": "Tonalité", "type": "float", "min": 500.0, "max": 20000.0,
     "step": 100.0, "default": 8000.0, "unit": "Hz"},
    {"name": "level_db", "label": "Niveau", "type": "float", "min": -40.0, "max": 6.0,
     "step": 0.5, "default": -6.0, "unit": "dB"},
    {"name": "mix", "label": "Mélange", "type": "float", "min": 0.0, "max": 100.0,
     "step": 1.0, "default": 100.0, "unit": "%"},
]


class State:
    __slots__ = ("sr", "shape", "drive", "drive_tgt", "level", "level_tgt", "mix", "a", "z")

    def __init__(self, samplerate, channels):
        self.sr = int(samplerate)
        self.shape = "soft"
        self.drive = self.drive_tgt = 1.0
        self.level = self.level_tgt = 1.0
        self.mix = 1.0
        self.a = 1.0
        self.z = np.zeros(channels, dtype=np.float64)


def open(samplerate, channels, params):
    state = State(samplerate, channels)
    for name, value in params.items():
        set_param(state, name, value)
    state.drive, state.level = state.drive_tgt, state.level_tgt
    return state


def process(state, inp, out):
    frames = len(inp)
    y = inp * ramp(state.drive, state.drive_tgt, frames)
    if state.shape == "hard":
        np.clip(y, -1.0, 1.0, out=y)
    else:
        np.tanh(y, out=y)
    y = one_pole(y, state.a, state.z)
    y *= ramp(state.level, state.level_tgt, frames)
    mix = np.float32(state.mix)
    out[:] = inp * (1 - mix) + y * mix
    state.drive, state.level = state.drive_tgt, state.level_tgt


def set_param(state, name, value):
    if name == "shape":
        state.shape = value
    elif name == "drive_db":
        state.drive_tgt = db_to_factor(value)
    elif name == "tone_hz":
        state.a = one_pole_coef(value, state.sr)
    elif name == "level_db":
        state.level_tgt = db_to_factor(value)
    elif name == "mix":
        state.mix = float(value) / 100.0


def reset(state):
    state.z[:] = 0.0
    state.drive, state.level = state.drive_tgt, state.level_tgt


def close(state):
    pass


def memory(params):
    """Secondes (filtre de tonalité) : voir EffectType."""
    return 0.01
