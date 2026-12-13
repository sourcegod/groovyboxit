#python3
"""
    File: src/mediapreview/core.py
    Pré-écoute d'un media (Phase 9 étape 22b1, docs/DESIGN.md § Phase 9
    étape 22a1 P1, P2) : Preview — un media chargé (AudioStream, en
    streaming), transport (lecture, pause, arrêt, saut, boucle) et
    render(n) / mix_into(mix) : float32 (n, 2) à la fréquence de sortie
    (rééchantillonnage linéaire). render est appelé par la sortie du paquet
    (output.SoundDeviceOutput) ou par un hôte qui mixe lui-même (l'appli :
    son Mixer). MIDI : étape 22d1.

    Les commandes (load, play, pause, seek…) viennent du fil de l'interface ;
    render, du callback audio : il ne lit que la réserve du flux.
    Sans wx ni rien de GroovyboxIt.
    Date: Sun, 13/12/2026
    Author: Coolbrother
"""
import math
import os
import threading

import numpy as np

from .stream import AudioStream

STOPPED, PLAYING, PAUSED = "stopped", "playing", "paused"
SEEK_STEP = 5.0                       # secondes de Droite / Gauche (§ 22a1 P4)


def format_time(seconds):
    """« 0:05 », « 3:20 », « 1:02:03 »."""
    s = int(max(0.0, seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


class Preview:
    """samplerate : fréquence de sortie ; reader : fil de lecture des flux
    (défaut : celui du module stream). Attributs lus : state, name (du
    media chargé), error (dernier refus, texte), ended (vrai une fois la
    fin atteinte sans boucle, remis à False par l'hôte ou à la commande
    suivante)."""

    def __init__(self, samplerate=44100, reader=None):
        self.samplerate = int(samplerate)
        self._reader = reader
        self._stream = None
        self._lock = threading.Lock()          # échange du flux (très court)
        self.state = STOPPED
        self.loop = False
        self.name = ""
        self.path = None
        self.error = None
        self.ended = False
        self._phase = 0.0                      # position fractionnaire (rééchantillonnage)
        self._carry = np.zeros((0, 2), dtype=np.float32)   # images lues pas encore passées

    # ------------------------------------------------------------------
    # Chargement
    # ------------------------------------------------------------------

    def load(self, path):
        """Charge le media path (arrêté, au début). False si le fichier ne
        s'ouvre pas (error : la raison) ; le media précédent est alors
        gardé."""
        try:
            stream = AudioStream(path, loop=self.loop, reader=self._reader)
        except Exception as e:                 # soundfile, disque
            self.error = str(e)
            return False
        with self._lock:
            old, self._stream = self._stream, stream
            self.state = STOPPED
            self._reset_phase()
        if old is not None:
            old.close()
        self.path, self.name = path, os.path.basename(path)
        self.error = None
        self.ended = False
        return True

    def unload(self):
        with self._lock:
            old, self._stream = self._stream, None
            self.state = STOPPED
        if old is not None:
            old.close()
        self.path, self.name = None, ""

    def close(self):
        self.unload()

    @property
    def loaded(self):
        return self._stream is not None

    # ------------------------------------------------------------------
    # Transport
    # ------------------------------------------------------------------

    def play(self):
        """Lecture (depuis la position) ; après la fin : depuis le début."""
        s = self._stream
        if s is None:
            return False
        if s.finished:
            self._seek_frames(0)
        self.ended = False
        self.state = PLAYING
        return True

    def pause(self):
        if self.state == PLAYING:
            self.state = PAUSED
            return True
        return False

    def toggle(self):
        """Espace : Lecture / Pause."""
        return self.pause() if self.state == PLAYING else self.play()

    def stop(self):
        """Arrêt : position au début."""
        if self._stream is None:
            return False
        self.state = STOPPED
        self._seek_frames(0)
        return True

    def toggle_stop(self):
        """Ctrl+P : Lecture / Arrêt."""
        return self.stop() if self.state == PLAYING else self.play()

    def play_from_start(self):
        """Ctrl+Espace : lecture depuis le début."""
        if self._stream is None or not self._seek_frames(0):
            return False
        return self.play()

    def set_loop(self, loop):
        self.loop = bool(loop)
        if self._stream is not None:
            self._stream.loop = self.loop

    def seek(self, seconds):
        """Position en secondes (bornée à la durée). False si le fichier ne
        permet pas de se placer."""
        s = self._stream
        if s is None:
            return False
        if not s.seekable:
            self.error = "saut impossible dans ce fichier"
            return False
        return self._seek_frames(int(round(max(0.0, seconds) * s.samplerate)))

    def forward(self, seconds=SEEK_STEP):
        """Droite : avance ; False (bip de l'hôte) déjà à la fin, ou sans
        saut possible."""
        s = self._stream
        if s is None or not s.seekable:
            if s is not None:
                self.error = "saut impossible dans ce fichier"
            return False
        dur = self.duration
        pos = self.position
        if dur and pos >= dur - 1e-6:
            return False
        target = pos + seconds
        if dur and target >= dur:
            if self.loop:
                target = target - dur
            else:
                target = dur
        return self.seek(target)

    def back(self, seconds=SEEK_STEP):
        """Gauche : recule ; False déjà au début."""
        s = self._stream
        if s is None or not s.seekable:
            if s is not None:
                self.error = "saut impossible dans ce fichier"
            return False
        pos = self.position
        if pos <= 1e-6:
            return False
        return self.seek(max(0.0, pos - seconds))

    def _seek_frames(self, frame):
        s = self._stream
        if s is None:
            return False
        with self._lock:
            ok = s.seek(frame)
            if ok:
                self._reset_phase()
                self.ended = False
        return ok

    def _reset_phase(self):
        self._phase = 0.0
        self._carry = np.zeros((0, 2), dtype=np.float32)

    # ------------------------------------------------------------------
    # État
    # ------------------------------------------------------------------

    @property
    def duration(self):
        """Durée en secondes (0.0 : inconnue)."""
        s = self._stream
        return s.frames / s.samplerate if s is not None and s.frames else 0.0

    @property
    def position(self):
        s = self._stream
        return s.position / s.samplerate if s is not None else 0.0

    @property
    def seekable(self):
        return self._stream is not None and self._stream.seekable

    @property
    def underruns(self):
        return self._stream.underruns if self._stream is not None else 0

    def status_text(self):
        """« Lecture : voix.wav, 0:05 / 3:20 » (Pause, Arrêt)."""
        if self._stream is None:
            return "Aucun media"
        word = {PLAYING: "Lecture", PAUSED: "Pause", STOPPED: "Arrêt"}[self.state]
        dur = self.duration
        total = f" / {format_time(dur)}" if dur else ""
        return f"{word} : {self.name}, {format_time(self.position)}{total}"

    # ------------------------------------------------------------------
    # Rendu (callback audio)
    # ------------------------------------------------------------------

    def render(self, n):
        """n images float32 (n, 2) à la fréquence de sortie (silence hors
        lecture)."""
        out = np.zeros((int(n), 2), dtype=np.float32)
        self._render_into(out)
        return out

    def mix_into(self, mix):
        """Ajoute la pré-écoute au tampon mix (float32 (n, 2)) : source de
        rendu d'un hôte (Mixer.add_render_source de l'appli)."""
        if self.state != PLAYING:
            return
        out = np.zeros_like(mix)
        self._render_into(out)
        mix += out

    def _render_into(self, out):
        if self.state != PLAYING:
            return
        with self._lock:
            s = self._stream
            if s is None:
                return
            n = len(out)
            ratio = s.samplerate / self.samplerate
            if ratio == 1.0 and self._phase == 0.0:
                _data, _got = s.read(n, out)
            else:
                self._resample(s, out, ratio)
            if s.finished:                 # fin sans boucle : play() reprend au début
                self.state = STOPPED
                self.ended = True

    def _resample(self, s, out, ratio):
        """Rééchantillonnage linéaire : out[i] = x(phase + i·ratio) ; x
        commence par les images lues au bloc précédent et pas encore
        dépassées (_carry), puis la suite du flux."""
        n = len(out)
        p = self._phase
        need = int(math.floor(p + (n - 1) * ratio)) + 2      # images de x
        carry = self._carry
        k = len(carry)
        x = np.empty((max(need, k), 2), dtype=np.float32)
        x[:k] = carry
        if need > k:
            more, _got = s.read(need - k)
            x[k:need] = more
        idx = p + np.arange(n) * ratio
        i0 = np.floor(idx).astype(np.int64)
        frac = (idx - i0)[:, None].astype(np.float32)
        out[:] = x[i0] * (1.0 - frac) + x[i0 + 1] * frac
        end = p + n * ratio
        used = int(math.floor(end))
        self._carry = x[used:].copy()
        self._phase = end - used
