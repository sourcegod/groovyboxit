#python3
"""
    File: src/process/normalize.py
    Traitement Normaliser… : amène la crête du signal (tous canaux
    confondus) à une valeur cible en dBFS (Phase 9 étape 6b1,
    docs/DESIGN.md § Phase 9 étape 6a, T1 et T5). L'appli l'applique clip
    par clip (crête propre à chaque clip), comme Sonar.

    Règles de src/process/ : voir gain.py (numpy seul, fonction pure,
    paramètres décrits en données).

    Signature C équivalente :
        typedef struct { float peak_db; } NormalizeParams;
        void normalize_process(const float *in, float *out, size_t frames,
                               int channels, int samplerate,
                               const NormalizeParams *p);
        /* peak = max |in[i]| ; peak == 0 → copie ;
           sinon out[i] = in[i] * powf(10, p->peak_db / 20) / peak */

    Date: Thu, 26/11/2026
    Author: Coolbrother
"""
import numpy as np

NAME = "normalize"
LABEL = "Normaliser"
PARAMS = [
    {"name": "peak_db", "label": "Crête visée", "type": "float", "min": -60.0,
     "max": 0.0, "step": 0.1, "default": -0.1, "unit": "dBFS"},
]


def peak(data):
    """Crête absolue de data (0.0 pour un tableau vide)."""
    data = np.asarray(data, dtype=np.float32)
    if data.size == 0:
        return 0.0
    return float(np.max(np.abs(data)))


def scaled(data, top, peak_db):
    """Copie de data multipliée pour qu'une crête top devienne peak_db dBFS
    (top = crête de data, ou d'un ensemble dont data fait partie : un seul
    gain pour plusieurs clips, Phase 9 étape 6f1, essai) ; top nul : copie.
    C : float normalize_factor(float top, float peak_db);"""
    data = np.asarray(data, dtype=np.float32)
    if top <= 0.0:
        return data.copy()
    target = 10.0 ** (float(peak_db) / 20.0)
    return (data * np.float32(target / float(top))).astype(np.float32)


def process(data, samplerate, params):
    """Copie de data dont la crête vaut params["peak_db"] dBFS ; un signal
    silencieux (crête nulle) est rendu tel quel."""
    return scaled(data, peak(data), params["peak_db"])
