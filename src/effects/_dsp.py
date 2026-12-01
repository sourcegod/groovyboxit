#python3
"""
    File: src/effects/_dsp.py
    Briques de calcul communes aux effets (Phase 9 étape 11b1,
    docs/DESIGN.md § Phase 9 étape 11a, E2). numpy seul ; en C/C++, ce sont
    de simples boucles par échantillon.
    Date: Tue, 01/12/2026
    Author: Coolbrother
"""
import math

import numpy as np


def db_to_factor(db):
    """Facteur linéaire d'un gain en dB."""
    return float(10.0 ** (float(db) / 20.0))


def ramp(cur, tgt, frames):
    """Gain d'un bloc qui va de cur à tgt (atteint au dernier échantillon) :
    un réel si cur == tgt, sinon un tableau (frames, 1) prêt à multiplier un
    bloc (frames, canaux). Lissage des gains : pas de « zipper »."""
    if cur == tgt or frames <= 0:
        return np.float32(tgt)
    g = np.linspace(cur, tgt, frames + 1, dtype=np.float32)[1:]
    return g[:, None]


def one_pole_coef(cutoff_hz, samplerate):
    """Coefficient a du passe-bas à un pôle y[n] = y[n-1] + a (x[n] - y[n-1]) ;
    la coupure est bornée à 0,45 × la fréquence d'échantillonnage."""
    fc = min(float(cutoff_hz), 0.45 * samplerate)
    return 1.0 - math.exp(-2.0 * math.pi * fc / samplerate)


def one_pole(x, a, z):
    """Passe-bas à un pôle sur x (trames, canaux), mémoire z (canaux,) mise à
    jour ; rend le bloc filtré (float32).
    Forme close par morceaux, sans boucle Python par échantillon :
    y[n] = r^(n+1) z + a Σ_{k≤n} r^(n-k) x[k], r = 1 - a, morceaux assez
    courts pour que r^-n reste petit (exposant ≤ 30).
    C : for (n…) { z += a * (x[n] - z); y[n] = z; }"""
    r = 1.0 - a
    frames = len(x)
    out = np.empty(x.shape, dtype=np.float32)
    if r <= 0.0:
        out[:] = x
        if frames:
            z[:] = x[-1]
        return out
    chunk = max(1, int(30.0 / -math.log(r))) if r < 1.0 else frames or 1
    start = 0
    while start < frames:
        n = min(chunk, frames - start)
        k = np.arange(n, dtype=np.float64)
        rk = r ** k                              # r^k
        seg = x[start:start + n].astype(np.float64)
        acc = np.cumsum(seg / rk[:, None], axis=0)   # Σ r^-k x[k]
        y = a * acc * rk[:, None] + (r * rk)[:, None] * z[None, :]
        out[start:start + n] = y
        z[:] = y[-1]
        start += n
    return out
