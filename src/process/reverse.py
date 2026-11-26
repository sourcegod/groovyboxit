#python3
"""
    File: src/process/reverse.py
    Traitement Inverser : le signal joué à l'envers (Phase 9 étape 6b1,
    docs/DESIGN.md § Phase 9 étape 6a). Aucun paramètre.

    Règles de src/process/ : voir gain.py (numpy seul, fonction pure,
    paramètres décrits en données).

    Signature C équivalente :
        void reverse_process(const float *in, float *out, size_t frames,
                             int channels, int samplerate);
        /* out[i][c] = in[frames − 1 − i][c] */

    Date: Thu, 26/11/2026
    Author: Coolbrother
"""
import numpy as np

NAME = "reverse"
LABEL = "Inverser"
PARAMS = []


def process(data, samplerate, params):
    """Copie de data, échantillons dans l'ordre inverse (canaux gardés)."""
    data = np.asarray(data, dtype=np.float32)
    return np.ascontiguousarray(data[::-1]).astype(np.float32)
