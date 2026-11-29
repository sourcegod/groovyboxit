#python3
"""
    File: src/audio/audio_preview.py
    Préécoute des traitements audio (Phase 9 étape 6f1, docs/DESIGN.md
    § Phase 9 étape 6a, T6) : StemPlayer joue ensemble plusieurs rendus de
    même début (stems), alignés à l'échantillon, branché comme source de
    rendu du pilote (Mixer.add_render_source : appelé dans le callback, avant
    le volume global). Le gain de chaque stem se change en direct, avec une
    rampe de RAMP_MS (pas de clic) : Bypass (original / résultat), Mute ou
    Solo des pistes visées sans recalcul ni saut de position.
    Prototype, cible C/C++ : aucune dépendance à wx ; tableaux float32
    (échantillons, 2), boucles simples.
    Date: Sat, 28/11/2026
    Author: Coolbrother
"""
import numpy as np

RAMP_MS = 10.0


class StemPlayer:
    """stems : {nom: tableau float32 (échantillons, 2)}, tous à samplerate ;
    gains : {nom: gain de départ} (1.0 par défaut). Appelé avec le tampon de
    mixage d'un bloc : y ajoute la suite de chaque stem. finished : vrai une
    fois le plus long stem joué jusqu'au bout. loop (essai de 6f1) : la
    lecture reprend au début, sans fin, jusqu'à l'arrêt ; laps : nombre de
    reprises."""

    def __init__(self, stems, samplerate, gains=None, loop=False):
        self.samplerate = int(samplerate)
        self.stems = {k: np.ascontiguousarray(v, dtype=np.float32) for k, v in stems.items()}
        self.length = max((len(v) for v in self.stems.values()), default=0)
        self.pos = 0
        self.loop = bool(loop) and self.length > 0
        self.laps = 0
        gains = gains or {}
        self._gain = {k: float(gains.get(k, 1.0)) for k in self.stems}   # gain courant
        self._target = dict(self._gain)
        self._step = {k: 0.0 for k in self.stems}       # pas par échantillon
        self._left = {k: 0 for k in self.stems}         # échantillons de rampe restants
        self._ramp = max(1, int(RAMP_MS / 1000.0 * self.samplerate))

    @property
    def finished(self):
        return self.pos >= self.length

    def seconds(self):
        """Position en secondes."""
        return self.pos / float(self.samplerate)

    def gain(self, name):
        """Gain visé du stem."""
        return self._target[name]

    def set_gain(self, name, value):
        """Nouveau gain visé, atteint en RAMP_MS depuis le gain courant."""
        value = float(value)
        if value == self._target[name]:
            return
        self._target[name] = value
        self._step[name] = (value - self._gain[name]) / self._ramp
        self._left[name] = self._ramp

    def _envelope(self, name, n):
        """Gains des n échantillons du bloc (réel sans rampe en cours) ; le
        gain courant avance."""
        left = self._left[name]
        if left <= 0:
            return self._gain[name]
        k = min(n, left)
        env = np.full(n, self._target[name], dtype=np.float32)
        env[:k] = self._gain[name] + self._step[name] * np.arange(1, k + 1, dtype=np.float32)
        self._left[name] = left - k
        self._gain[name] = self._target[name] if self._left[name] <= 0 else float(env[k - 1])
        return env[:, None]

    def __call__(self, mix):
        if not self.loop:
            self._play(mix)
            return
        done = 0                                 # boucle : le bloc peut passer la fin
        while done < len(mix):
            n = min(len(mix) - done, self.length - self.pos)
            self._play(mix[done:done + n])
            done += n
            if self.pos >= self.length:
                self.pos = 0
                self.laps += 1

    def _play(self, mix):
        frames = len(mix)
        a = self.pos
        if a >= self.length:
            return
        for name, data in self.stems.items():
            if a >= len(data):
                continue
            n = min(frames, len(data) - a)
            g = self._envelope(name, n)
            if isinstance(g, float):
                if g != 0.0:
                    mix[:n] += data[a:a + n] * np.float32(g)
            else:
                mix[:n] += data[a:a + n] * g
        self.pos = a + frames
