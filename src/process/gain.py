#python3
"""
    File: src/process/gain.py
    Traitement Gain… (et +3 dB, −3 dB) : multiplie le signal par un gain
    donné en dB (Phase 9 étape 6b1, docs/DESIGN.md § Phase 9 étape 6a, T1).

    Règles de src/process/ (portage C/C++) :
    - n'importe que numpy (ni wx, ni module de l'appli) ;
    - process(data, samplerate, params) -> data, fonction pure : data =
      tableau float32 (échantillons, canaux) ou (échantillons,), jamais
      modifié sur place ;
    - paramètres = nombres ou choix énumérés, décrits en données (PARAMS) ;
      le dialogue se construit à partir de cette description.

    Signature C équivalente :
        typedef struct { float db; } GainParams;
        void gain_process(const float *in, float *out, size_t frames,
                          int channels, int samplerate, const GainParams *p);
        /* out[i] = in[i] * powf(10.0f, p->db / 20.0f) ; pas d'écrêtage */

    Date: Thu, 26/11/2026
    Author: Coolbrother
"""
import numpy as np

NAME = "gain"
LABEL = "Gain"
PARAMS = [
    {"name": "db", "label": "Gain", "type": "float", "min": -60.0, "max": 24.0,
     "step": 0.1, "default": 0.0, "unit": "dB"},
]
# Éléments directs du menu (sans dialogue) : mêmes paramètres, valeurs fixes.
PRESETS = {
    "+3 dB": {"db": 3.0},
    "−3 dB": {"db": -3.0},
}


def factor(db):
    """Facteur linéaire d'un gain en dB."""
    return float(10.0 ** (float(db) / 20.0))


def process(data, samplerate, params):
    """Copie de data multipliée par le gain params["db"] ; pas d'écrêtage
    (fichiers float 32 bits, T4)."""
    data = np.asarray(data, dtype=np.float32)
    return (data * np.float32(factor(params["db"]))).astype(np.float32)
