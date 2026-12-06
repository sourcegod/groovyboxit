#python3
"""
    File: src/audio/sound_device_driver.py
    Moteur de playback audio polyphonique via sounddevice (PortAudio).
    Driver audio principal de l'application (remplace pygame.mixer).
    Le mélange des voix est dans Mixer, utilisable sans carte son (rendu
    hors temps réel, Phase 8 étape 1b1) ; SoundDeviceDriver y ajoute le
    flux PortAudio.

    Deux types de voix :
      _Voice     : lecture one-shot d'un buffer pré-rendu
      _LoopVoice : boucle temps réel style FluidSynth — crossfade de quelques
                   samples au point de boucle, sans pre-rendu de buffer de sustain

    Date: Thu, 28/05/2026
    Author: Coolbrother
"""

import math
import threading
import numpy as np
import soundfile as sf
import sounddevice as sd

from audio.live_limiter import LiveLimiter
from audio.mixer_buses import MixerBusesMixin, pan_gains, MASTER   # loi du pan : 13b1


# ---------------------------------------------------------------------------
# SdSound — sample chargé en mémoire
# ---------------------------------------------------------------------------

class SdSound:
    """
    Sample audio résidant en mémoire sous forme de tableau numpy float32 stéréo.
    Si loop_start / loop_end sont renseignés, le driver crée une _LoopVoice
    (boucle temps réel) au lieu d'une _Voice (one-shot).
    """
    __slots__ = ("data", "samplerate", "loop_start", "loop_end", "xf_samples")

    def __init__(self, data: np.ndarray, samplerate: int,
                 loop_start: int = None, loop_end: int = None,
                 xf_samples: int = 8):
        self.data        = data          # shape (N, 2), dtype float32
        self.samplerate  = samplerate
        self.loop_start  = loop_start    # en échantillons (None = one-shot)
        self.loop_end    = loop_end      # en échantillons
        self.xf_samples  = xf_samples    # longueur crossfade en échantillons


# ---------------------------------------------------------------------------
# _Voice — lecture one-shot
# ---------------------------------------------------------------------------

class _Voice:
    """Une voix active (lecture one-shot avec interpolation linéaire).
    phase_incr=1.0 → lecture normale ; >1.0 → plus aigu ; <1.0 → plus grave.
    Modifiable depuis le thread principal (GIL garantit l'atomicité float)."""
    __slots__ = ("data", "pos", "vol_l", "vol_r", "phase_incr",
                 "lfo_depth", "lfo_phase", "lfo_freq",
                 "tgt_l", "tgt_r", "step_l", "step_r", "ramp", "bus")

    def __init__(self, data: np.ndarray, vol_l: float, vol_r: float,
                 phase_incr: float = 1.0, lfo_depth: float = 0.0,
                 lfo_freq: float = 5.0):
        self.data        = data
        self.pos         = 0.0       # position flottante dans data
        self.vol_l       = vol_l
        self.vol_r       = vol_r
        self.phase_incr  = phase_incr
        self.lfo_depth   = lfo_depth  # amplitude LFO (0=off) ; modifiable depuis thread principal
        self.lfo_phase   = 0.0        # phase LFO courante (radians)
        self.lfo_freq    = lfo_freq   # fréquence LFO en Hz
        self.bus         = None       # bus de la piste (12b1) ; None : mix général
        _init_ramp(self)


def _init_ramp(v):
    """Gain visé d'une voix (Phase 8 étape 18b1, V5) : vol_l / vol_r est le
    gain courant ; Mixer.set_voice_gain pose tgt_l / tgt_r, et le mixage y
    va en ramp échantillons (pas step_l / step_r par échantillon)."""
    v.tgt_l  = v.vol_l
    v.tgt_r  = v.vol_r
    v.step_l = 0.0
    v.step_r = 0.0
    v.ramp   = 0


def _block_gains(v, frames):
    """Gains (gauche, droite) d'une voix pour un bloc de frames échantillons :
    deux réels sans rampe en cours ; sinon deux tableaux qui vont du gain
    courant au gain visé puis le gardent. Le gain courant avance."""
    if v.ramp <= 0:
        return v.vol_l, v.vol_r
    n = min(v.ramp, frames)
    k = np.arange(1, frames + 1, dtype=np.float32)
    k[n:] = n
    gl = (v.vol_l + v.step_l * k).astype(np.float32)
    gr = (v.vol_r + v.step_r * k).astype(np.float32)
    v.ramp -= n
    if v.ramp <= 0:
        gl[n - 1:] = v.tgt_l
        gr[n - 1:] = v.tgt_r
        v.vol_l, v.vol_r = v.tgt_l, v.tgt_r
    else:
        v.vol_l = float(gl[-1])
        v.vol_r = float(gr[-1])
    return gl, gr


# ---------------------------------------------------------------------------
# _LoopVoice — boucle temps réel (style FluidSynth)
# ---------------------------------------------------------------------------

class _LoopVoice:
    """
    Voix bouclante FluidSynth-style.

    Lecture :
      - De pos=0 jusqu'à pos=le (attaque + déclin avant le point de boucle)
      - Puis boucle indéfiniment sur [ls, le)

    Crossfade au point de boucle :
      - Dans les xf derniers échantillons avant le (zone [le-xf, le)),
        on blende la position courante avec la position correspondante dans
        le cycle PRÉCÉDENT (pos - loop_len), soit data[ls-N:ls].
      - À pos=le-1 : output ≈ data[ls-1] → saut à data[ls] = enchaînement normal.

    Release :
      - Déclenché par stop_sound() → releasing=True
      - Fondu linéaire sur rel_len échantillons, puis la voix est retirée.
    """
    __slots__ = ("data", "pos", "ls", "le", "xf", "loop_len", "vol_l", "vol_r",
                 "releasing", "rel_pos", "rel_len", "phase_incr",
                 "lfo_depth", "lfo_phase", "lfo_freq",
                 "tgt_l", "tgt_r", "step_l", "step_r", "ramp", "bus")

    def __init__(self, data: np.ndarray, ls: int, le: int,
                 xf: int, vol_l: float, vol_r: float,
                 phase_incr: float = 1.0, lfo_depth: float = 0.0,
                 lfo_freq: float = 5.0):
        self.data       = data
        self.pos        = 0.0        # position flottante dans data
        self.ls         = float(ls)
        self.le         = float(le)
        self.xf         = float(max(2, xf))
        self.loop_len   = float(le - ls)
        self.vol_l      = vol_l
        self.vol_r      = vol_r
        self.releasing  = False
        self.rel_pos    = 0
        self.rel_len    = 0
        self.phase_incr = phase_incr
        self.lfo_depth  = lfo_depth  # amplitude LFO (0=off) ; modifiable depuis thread principal
        self.lfo_phase  = 0.0        # phase LFO courante (radians)
        self.lfo_freq   = lfo_freq   # fréquence LFO en Hz
        self.bus        = None       # bus de la piste (12b1) ; None : mix général
        _init_ramp(self)


# ---------------------------------------------------------------------------
# Mixer — mélange des voix, sans carte son
# ---------------------------------------------------------------------------

class Mixer(MixerBusesMixin):
    """
    Mélange polyphonique des voix, sans flux audio (Phase 8 étape 1b1,
    docs/DESIGN.md § Phase 8 étape 1a, W7) : sert tel quel au rendu hors
    temps réel de l'export WAV ; SoundDeviceDriver l'envoie à la carte son.
    Prototype, cible C/C++ : mix(out) remplit un tampon float32 (frames, 2).

    Paramètres audio
    ----------------
    SAMPLERATE : 44 100 Hz
    BLOCKSIZE  : 512 échantillons (~11.6 ms de latence)
    CHANNELS   : 2 (stéréo)
    DTYPE      : float32

    Méthodes
    --------
    load(wav_path)                    → SdSound
    make_silent()                     → SdSound silencieux
    make_sound_from_array(data, sr)   → SdSound one-shot
    make_loop_sound(data, sr, ls, le) → SdSound bouclant
    play(sound, vol, pan)             → _Voice ou _LoopVoice selon sound
    stop_all()
    stop_sound(sound)
    set_master_volume(vol)            entier : % (0..200) ; réel : rapport (0..2)
    add_render_source(fn) / remove_render_source(fn)
    set_bus, add_bus_source, add_channel_source, set_channel_bus
                                      bus par piste et chaîne d'effets
                                      (mixer_buses, Phase 9 étape 12b1)
    set_bus_gain(id, vol, pan)        volume et balance d'un bus, après sa
                                      chaîne (Post-Fader, Phase 9 étape 13b1)
    mix(out)                          → mélange de frames, sans écrêtage
    voice_count()
    """

    SAMPLERATE    = 44100
    BLOCKSIZE     = 512
    CHANNELS      = 2
    DTYPE         = "float32"
    END_FADE_MS   = 20    # fondu de fin baked dans les sons one-shot (ms)
    RELEASE_MS    = 80    # durée du release des voix bouclantes après stop() (ms)
    LFO_DEPTH_MAX = 2.0 ** (2.0 / 12.0) - 1.0  # ±2 semitones à mod_wheel=127
    GAIN_RAMP_MS  = 10    # rampe d'un changement de gain d'une voix (18b1, V3)

    def __init__(self, samplerate: int = SAMPLERATE):
        self._sr          = samplerate
        self._voices: list[_Voice]     = []
        self._loop_voices: list[_LoopVoice] = []
        self._lock        = threading.Lock()
        self._master_vol  = 1.0
        # Sources de rendu externes (moteur de banque FluidSynth, Phase 7
        # étape 17b1) : fn(mix) ajoute ses échantillons au mixage. Liste
        # remplacée en bloc (copie), lue sans verrou par mix().
        self._render_sources = ()
        self._init_buses()                 # bus par piste (12b1)

    # ------------------------------------------------------------------
    # Mélange
    # ------------------------------------------------------------------

    def mix(self, out: np.ndarray):
        """Remplit out (float32, shape (frames, 2)) du mélange de toutes les
        voix actives et des sources externes, volume global appliqué, sans
        écrêtage. Les voix avancent de frames échantillons."""
        frames = len(out)
        mix = np.zeros((frames, 2), dtype=np.float32)
        order = self._bus_order                  # bus de ce bloc (12b1)
        bufs = self._bus_buffers(order, frames) if order else {}
        # Étage Master (Phase 9 étape 14b1) : les voix du bus MASTER (bips,
        # métronome) à part, hors de la chaîne Master et de la balance
        direct = self._direct_buffer(frames) if self._master_active() else None
        if direct is not None:
            bufs = dict(bufs)
            bufs[MASTER] = direct

        with self._lock:
            # ── Voix one-shot (interpolation linéaire vectorisée) ──────
            alive = []
            for v in self._voices:
                self._mix_voice(v, bufs.get(v.bus, mix) if bufs else mix, frames)
                if v.pos < len(v.data):
                    alive.append(v)
            self._voices = alive

            # ── Voix bouclantes (FluidSynth-style) ────────────────────
            alive_lv = []
            for v in self._loop_voices:
                self._mix_loop_voice(v, bufs.get(v.bus, mix) if bufs else mix, frames)
                if not v.releasing or v.rel_pos < v.rel_len:
                    alive_lv.append(v)
            self._loop_voices = alive_lv

        # ── Sources de rendu externes, hors du verrou des voix ─────────
        for fn in self._render_sources:
            fn(mix)
        if order or self._channel_sources:      # sources des bus, chaînes, sorties
            self._mix_buses(mix, order, bufs)
        if direct is not None:                  # chaîne Master, balance (14b1)
            self._master_stage(mix, direct)

        np.multiply(mix, self._master_vol, out=out)

    def _mix_voice(self, v: _Voice, mix: np.ndarray, frames: int):
        """Mélange une _Voice dans mix (vectorisé, interp linéaire, phase_incr variable)."""
        n_src = len(v.data)
        if n_src < 2:
            return
        # LFO vibrato : valeur constante sur le bloc (LFO ≈5 Hz << sr, approximation correcte)
        lfo_val  = v.lfo_depth * math.sin(v.lfo_phase)
        eff_incr = v.phase_incr * (1.0 + lfo_val)
        v.lfo_phase = (v.lfo_phase + 2.0 * math.pi * v.lfo_freq * frames / self._sr) % (2.0 * math.pi)
        # positions source pour chaque frame de sortie
        src = v.pos + np.arange(frames, dtype=np.float64) * eff_incr
        ip  = src.astype(np.int32)
        valid = (ip >= 0) & (ip < n_src - 1)
        if not np.any(valid):
            v.pos = float(src[-1]) + eff_incr
            return
        ip_c  = np.where(valid, ip, 0)
        ip_c1 = np.minimum(ip_c + 1, n_src - 1)
        frac  = (src - ip).astype(np.float32)
        frac  = np.where(valid, frac, 0.0).astype(np.float32)
        sl = v.data[ip_c, 0] + (v.data[ip_c1, 0] - v.data[ip_c, 0]) * frac
        sr = v.data[ip_c, 1] + (v.data[ip_c1, 1] - v.data[ip_c, 1]) * frac
        sl[~valid] = 0.0
        sr[~valid] = 0.0
        gl, gr = _block_gains(v, frames)          # rampe de gain (18b1)
        mix[:, 0] += sl * gl
        mix[:, 1] += sr * gr
        v.pos = float(src[-1]) + eff_incr

    def _mix_loop_voice(self, v: _LoopVoice,
                        mix: np.ndarray, frames: int):
        """Mélange une _LoopVoice dans mix (per-sample, interp linéaire, phase_incr variable)."""
        data        = v.data
        n_data      = len(data)
        ls          = v.ls
        le          = v.le
        llen        = v.loop_len
        xf          = v.xf
        pos         = v.pos        # float
        phase_incr  = v.phase_incr # float, modifiable depuis le thread principal
        vl          = v.vol_l
        vr          = v.vol_r
        ramp        = v.ramp       # rampe de gain (18b1)
        step_l      = v.step_l
        step_r      = v.step_r
        releasing   = v.releasing
        rel_pos     = v.rel_pos
        rel_len     = v.rel_len
        lfo_depth   = v.lfo_depth  # float, modifiable depuis le thread principal
        lfo_phase   = v.lfo_phase
        lfo_incr    = 2.0 * math.pi * v.lfo_freq / self._sr
        use_lfo     = lfo_depth != 0.0

        for i in range(frames):
            if releasing and rel_pos >= rel_len:
                break

            # Interpolation linéaire à position flottante
            ip   = int(pos)
            frac = pos - ip
            if ip + 1 < n_data:
                sl = data[ip, 0] + (data[ip + 1, 0] - data[ip, 0]) * frac
                sr = data[ip, 1] + (data[ip + 1, 1] - data[ip, 1]) * frac
            elif ip < n_data:
                sl = data[ip, 0]
                sr = data[ip, 1]
            else:
                sl = sr = 0.0

            # Crossfade : zone [le-xf, le)
            dist = le - pos
            if 0 < dist <= xf:
                alpha = 1.0 - dist / xf
                prev  = pos - llen
                ip_p  = int(prev)
                fr_p  = prev - ip_p
                if ip_p + 1 < n_data and ip_p >= 0:
                    pl = data[ip_p, 0] + (data[ip_p + 1, 0] - data[ip_p, 0]) * fr_p
                    pr = data[ip_p, 1] + (data[ip_p + 1, 1] - data[ip_p, 1]) * fr_p
                    sl = sl * (1.0 - alpha) + pl * alpha
                    sr = sr * (1.0 - alpha) + pr * alpha

            # Enveloppe de release
            if releasing:
                gain     = 1.0 - rel_pos / rel_len
                rel_pos += 1
            else:
                gain = 1.0

            if ramp > 0:
                ramp -= 1
                if ramp:
                    vl += step_l
                    vr += step_r
                else:
                    vl, vr = v.tgt_l, v.tgt_r
            mix[i, 0] += sl * vl * gain
            mix[i, 1] += sr * vr * gain

            # LFO vibrato : modulation per-sample (qualité maximale)
            if use_lfo:
                eff_incr   = phase_incr * (1.0 + lfo_depth * math.sin(lfo_phase))
                lfo_phase += lfo_incr
            else:
                eff_incr = phase_incr

            pos += eff_incr
            if pos >= le:
                # wrap avec gestion du dépassement (phase_incr > 1 possible)
                pos = ls + (pos - le) % llen

        v.pos      = pos
        v.rel_pos  = rel_pos
        v.vol_l, v.vol_r, v.ramp = vl, vr, ramp
        if use_lfo:
            v.lfo_phase = lfo_phase % (2.0 * math.pi)

    # ------------------------------------------------------------------
    # Chargement
    # ------------------------------------------------------------------

    @staticmethod
    def _apply_end_fade(data: np.ndarray, fade_ms: float, sr: int) -> np.ndarray:
        """Fondu de sortie linéaire baked sur les dernières fade_ms ms du buffer."""
        n = min(int(fade_ms / 1000 * sr), len(data))
        if n < 2:
            return data
        data = data.copy()
        data[-n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32)[:, np.newaxis]
        return data

    def load(self, wav_path: str) -> SdSound:
        """Charge un fichier WAV en mémoire (float32 stéréo, resample si besoin)."""
        data, sr = sf.read(wav_path, dtype="float32", always_2d=True)
        if data.shape[1] == 1:
            data = np.repeat(data, 2, axis=1)
        if sr != self._sr:
            data = self._resample(data, sr, self._sr)
        data = self._apply_end_fade(data, self.END_FADE_MS, self._sr)
        return SdSound(data, self._sr)

    def _resample(self, data: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
        """Resample par interpolation linéaire."""
        ratio = sr_out / sr_in
        n_out = int(len(data) * ratio)
        x_in  = np.linspace(0, len(data) - 1, n_out)
        cols  = [
            np.interp(x_in, np.arange(len(data)), data[:, c])
            for c in range(data.shape[1])
        ]
        return np.column_stack(cols).astype(np.float32)

    def make_silent(self, duration_samples: int = 2) -> SdSound:
        """Crée un SdSound silencieux."""
        return SdSound(np.zeros((duration_samples, 2), dtype=np.float32), self._sr)

    def make_sound_from_array(self, data: np.ndarray, sr: int) -> SdSound:
        """Convertit un tableau numpy en SdSound one-shot (normalisation + stéréo)."""
        data = data.astype(np.float32)
        peak = np.max(np.abs(data))
        if peak > 0:
            data = data / peak * 0.5
        if data.ndim == 1:
            data = np.column_stack([data, data])
        elif data.shape[1] == 1:
            data = np.column_stack([data[:, 0], data[:, 0]])
        elif data.shape[1] > 2:
            data = data[:, :2]
        if sr != self._sr:
            data = self._resample(data, sr, self._sr)
        data = self._apply_end_fade(data, self.END_FADE_MS, self._sr)
        return SdSound(data, self._sr)

    def make_loop_sound(self, data: np.ndarray, sr: int,
                         loop_start: int, loop_end: int,
                         xf_samples: int = 8) -> SdSound:
        """Convertit un tableau numpy en SdSound bouclant (pour _LoopVoice).

        Paramètres
        ----------
        loop_start : int   premier échantillon de la zone de boucle
        loop_end   : int   dernier échantillon exclu (le)
        xf_samples : int   longueur du crossfade en échantillons (défaut 8)
        """
        data = data.astype(np.float32)
        peak = np.max(np.abs(data))
        if peak > 0:
            data = (data / peak * 0.5).astype(np.float32)
        if data.ndim == 1:
            data = np.column_stack([data, data])
        elif data.shape[1] == 1:
            data = np.column_stack([data[:, 0], data[:, 0]])
        elif data.shape[1] > 2:
            data = data[:, :2]
        if sr != self._sr:
            ratio      = self._sr / sr
            data       = self._resample(data, sr, self._sr)
            loop_start = int(loop_start * ratio)
            loop_end   = int(loop_end   * ratio)
        return SdSound(data, self._sr,
                       loop_start=loop_start,
                       loop_end=loop_end,
                       xf_samples=xf_samples)

    # ------------------------------------------------------------------
    # Lecture
    # ------------------------------------------------------------------

    def play(self, sound: SdSound, vol: float = 1.0, pan: int = 0,
             phase_incr: float = 1.0, lfo_depth: float = 0.0, bus=None):
        """Lance la lecture d'un SdSound. Retourne la voix créée (_Voice ou _LoopVoice).

        phase_incr : vitesse de lecture (1.0=normal, 2^(1/12)≈1.0595 = +1 demi-ton).
        lfo_depth  : amplitude LFO vibrato (0=off, LFO_DEPTH_MAX=±0.5 st à 5 Hz).
        La voix retournée permet de modifier phase_incr/lfo_depth après coup.
        bus        : bus de la piste (12b1) ; None : celui de voice_bus (12d1),
                     sinon le mix général ; bus absent : mix général.
        """
        if sound is None or len(sound.data) == 0:
            return None
        vol_l, vol_r = pan_gains(vol, pan)
        with self._lock:
            if sound.loop_start is not None:
                voice = _LoopVoice(sound.data, sound.loop_start, sound.loop_end,
                                   sound.xf_samples, vol_l, vol_r, phase_incr, lfo_depth)
                self._loop_voices.append(voice)
            else:
                voice = _Voice(sound.data, vol_l, vol_r, phase_incr, lfo_depth)
                self._voices.append(voice)
            voice.bus = bus if bus is not None else self.default_voice_bus()
        return voice

    # ------------------------------------------------------------------
    # Contrôle
    # ------------------------------------------------------------------

    def stop_all(self):
        """Stoppe toutes les voix (one-shot et bouclantes)."""
        with self._lock:
            self._voices.clear()
            self._loop_voices.clear()

    def stop_sound(self, sound: SdSound):
        """Stoppe un SdSound par correspondance de données (compatibilité SoundManager)."""
        with self._lock:
            self._voices = [v for v in self._voices
                            if v.data is not sound.data]
            rel_len = int(self.RELEASE_MS / 1000 * self._sr)
            for v in self._loop_voices:
                if v.data is sound.data and not v.releasing:
                    v.releasing = True
                    v.rel_pos   = 0
                    v.rel_len   = rel_len

    def stop_voice(self, voice):
        """Stoppe une voix par référence directe (utilisé par SynthEngine)."""
        with self._lock:
            if isinstance(voice, _Voice):
                self._voices = [v for v in self._voices if v is not voice]
            elif isinstance(voice, _LoopVoice) and not voice.releasing:
                rel_len        = int(self.RELEASE_MS / 1000 * self._sr)
                voice.releasing = True
                voice.rel_pos   = 0
                voice.rel_len   = rel_len

    def set_voice_gain(self, voice, vol: float, pan: int = 0):
        """Nouveau volume et pan d'une voix qui sonne (Phase 8 étape 18b1, V5) :
        même loi que play() ; le mixage y va en GAIN_RAMP_MS (pas de clic).
        Sans effet sur une voix déjà finie."""
        if voice is None:
            return
        tl, tr = pan_gains(vol, pan)
        n = max(1, int(self.GAIN_RAMP_MS / 1000 * self._sr))
        with self._lock:
            if tl == voice.tgt_l and tr == voice.tgt_r:
                return
            voice.tgt_l, voice.tgt_r = tl, tr
            voice.step_l = (tl - voice.vol_l) / n
            voice.step_r = (tr - voice.vol_r) / n
            voice.ramp   = n

    def live_voice_ids(self):
        """id des voix qui sonnent encore (one-shot et bouclantes), pour que
        les registres de voix oublient les autres (18b1, V4)."""
        with self._lock:
            return {id(v) for v in self._voices} | {id(v) for v in self._loop_voices}

    def set_sound_volume(self, sound, vol_norm: float):
        """No-op : le volume est appliqué au moment de play()."""
        pass

    MASTER_MAX = 2.0    # volume global jusqu'à 200 % (+6 dB, Phase 8 étape 8c1, L4)

    def set_master_volume(self, vol):
        """Volume global : un entier est un pourcentage (0..200), un réel un
        rapport (0.0..2.0). Phase 8 étape 8c1 (L7) : avant, toute valeur ≤ 1
        était un rapport, si bien qu'un volume de 1 % donnait ×1."""
        if isinstance(vol, (int, np.integer)) and not isinstance(vol, bool):
            v = vol / 100.0
        else:
            v = float(vol)
        self._master_vol = max(0.0, min(self.MASTER_MAX, v))

    @property
    def samplerate(self) -> int:
        return self._sr

    def add_render_source(self, fn):
        """Branche fn(mix) dans le callback : fn ajoute ses échantillons au
        mixage (float32, (frames, 2)) avant le volume global."""
        if fn not in self._render_sources:
            self._render_sources = self._render_sources + (fn,)

    def remove_render_source(self, fn):
        self._render_sources = tuple(f for f in self._render_sources if f != fn)

    def voice_count(self) -> int:
        """Nombre total de voix actives (one-shot + bouclantes)."""
        with self._lock:
            return len(self._voices) + len(self._loop_voices)

    def loop_voice_count(self) -> int:
        """Nombre de voix bouclantes actives (utile pour les tests)."""
        with self._lock:
            return len(self._loop_voices)


# ---------------------------------------------------------------------------
# SoundDeviceDriver
# ---------------------------------------------------------------------------

class SoundDeviceDriver(Mixer):
    """
    Moteur de playback polyphonique via sounddevice : le Mixer, envoyé à la
    carte son par un flux PortAudio.

    Usage minimal
    -------------
    drv = SoundDeviceDriver()
    snd = drv.load("kick.wav")
    drv.play(snd, vol=0.9, pan=-20)
    drv.stop_all()
    drv.close()

    Méthodes en plus de Mixer
    -------------------------
    close()
    set_device(device)              sortie changée en cours de route (11b1)
    stop_stream() / start_stream()  flux arrêté le temps de relire PortAudio
    """

    def __init__(self, samplerate: int = Mixer.SAMPLERATE,
                 blocksize: int = Mixer.BLOCKSIZE, limiter: bool = True,
                 device=None):
        """limiter : limiteur du mix à l'écoute (Phase 8 étape 8c1, L3, L6),
        à la place de l'écrêtage ; False = écrêtage seul (clé
        "live_limiter" de config.json). device : périphérique de sortie
        (indice PortAudio, None = défaut ; Phase 8 étape 11b1, H2)."""
        super().__init__(samplerate)
        self._blocksize = blocksize
        self._limiter   = LiveLimiter(samplerate) if limiter else None
        self._device    = device
        self._stream    = None
        self.start_stream()

    # ------------------------------------------------------------------
    # Flux PortAudio et périphérique (Phase 8 étape 11b1, § 11a H2, H5)
    # ------------------------------------------------------------------

    @property
    def device(self):
        """Périphérique de sortie (indice PortAudio), None = défaut."""
        return self._device

    def _open(self, device):
        stream = sd.OutputStream(
            samplerate = self._sr,
            blocksize  = self._blocksize,
            channels   = self.CHANNELS,
            dtype      = self.DTYPE,
            callback   = self._callback,
            device     = device,
        )
        stream.start()
        return stream

    def start_stream(self, device=...):
        """Ouvre et démarre le flux (sur device si donné, sinon le
        périphérique courant) ; sans effet s'il tourne déjà."""
        if device is not ...:
            self._device = device
        if self._stream is None:
            self._stream = self._open(self._device)

    def stop_stream(self):
        """Arrête et ferme le flux ; les voix et les sources de rendu restent
        (le mix reprend à start_stream)."""
        stream, self._stream = self._stream, None
        if stream is not None:
            stream.stop()
            stream.close()

    def set_device(self, device):
        """Sortie changée en cours de route : flux rouvert sur device. Échec
        (périphérique occupé ou absent) : flux rouvert sur le périphérique
        précédent, puis l'erreur de PortAudio est relevée."""
        previous = self._device
        self.stop_stream()
        try:
            self._stream = self._open(device)
            self._device = device
        except (sd.PortAudioError, ValueError):
            self._stream = self._open(previous)
            self._device = previous
            raise

    # ------------------------------------------------------------------
    # Callback audio (thread PortAudio)
    # ------------------------------------------------------------------

    def _callback(self, outdata: np.ndarray, frames: int, time_info, status):
        """Mélange toutes les voix actives dans outdata (float32, shape
        (frames, 2)), limite le mix (seuil −0,3 dBFS, sans anticipation),
        puis écrête à ±1 par sécurité (sans effet après le limiteur)."""
        self.mix(outdata)
        limiter = self._limiter
        if limiter is not None:
            limiter.process(outdata)
        np.clip(outdata, -1.0, 1.0, out=outdata)

    def set_limiter(self, on):
        """Limiteur du mix à l'écoute actif (True) ou écrêtage seul (False)."""
        if on and self._limiter is None:
            self._limiter = LiveLimiter(self._sr)
        elif not on:
            self._limiter = None

    @property
    def limiter(self):
        """Le LiveLimiter du pilote, ou None (écrêtage seul)."""
        return self._limiter

    @property
    def output_latency(self):
        """Latence de sortie du flux en secondes (0 sans flux) : ce qu'on
        entend sort d'autant après le mix (compensation de l'enregistrement
        audio, Phase 8 étape 14f1)."""
        stream = self._stream
        try:
            return float(stream.latency) if stream is not None else 0.0
        except (AttributeError, TypeError, ValueError):
            return 0.0

    def close(self):
        """Ferme le flux PortAudio."""
        self.stop_stream()
