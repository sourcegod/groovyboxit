#python3
"""
    File: src/audio/track_audio_clips.py
    Mixin TrackRouter — lecture des clips audio des pistes audio (Phase 8
    étape 14d1, docs/DESIGN.md § Phase 8 étape 14a A8, A9, A13).
    Un clip (ETYPE_AUDIO) est rejoué à vitesse réelle depuis son pas de
    départ, comme une voix one-shot du Mixer (même chemin à l'écoute et au
    rendu WAV) ; volume, pan, Mute et Solo de la piste ; commencé au bon
    endroit quand la lecture part du milieu du clip.
    - audio_resolver(chemin relatif) → chemin absolu, fourni par la fenêtre
      (dossier du .gvp) ; None : chemins pris tels quels ;
    - fichiers lus une fois (cache par chemin et date de modification) ;
    - un clip est une fenêtre (start, length, en échantillons du fichier)
      sur son fichier (Phase 8 étape 14e3) : vue sans copie sur le tampon ;
    - un clip qui sonne n'est pas relancé par un événement « en cours »
      (décalage > 0) ; un départ normal (décalage 0, nouveau passage de
      boucle) coupe l'ancienne voix du même clip ;
    - Stop, Mute / Solo, changement de type de piste, Panic : voix coupées.
    Date: Sun, 15/11/2026
    Author: Coolbrother
"""
import os

import numpy as np
import soundfile as sf

from audio.sound_device_driver import SdSound

TRACK_AUDIO = "audio"


class TrackAudioMixin:

    def _init_audio_clips(self):
        self.audio_resolver = None
        self._clip_cache    = {}      # chemin absolu → (date, SdSound, fréquence du fichier)
        self._clip_voices   = {}      # id du clip → (piste, voix)
        self.audio_status   = []      # fichiers introuvables déjà signalés
        self._clip_pins     = {}      # (fichier, start, length) → SdSound en mémoire (14g2)

    # ------------------------------------------------------------------
    # Fichiers
    # ------------------------------------------------------------------

    def _clip_path(self, rel):
        resolver = getattr(self, "audio_resolver", None)
        return resolver(rel) if resolver is not None else rel

    def clip_sound(self, rel, start=0, length=None):
        """SdSound du clip (stéréo float32, à la fréquence du pilote) : la
        fenêtre [start, start + length[ du fichier, en échantillons du
        fichier (Phase 8 étape 14e3 ; length None = jusqu'à la fin) — vue
        sans copie ; fichier lu une fois ; None si le fichier manque ou est
        illisible (signalé une fois)."""
        pinned = getattr(self, "_clip_pins", {}).get((rel, start, length))
        if pinned is not None:                 # passage d'une prise en cours (14g2)
            return pinned
        loaded = self._clip_file(rel)
        if loaded is None:
            return None
        sound, file_sr = loaded
        if not start and length is None:
            return sound
        ratio = sound.samplerate / file_sr
        a = min(len(sound.data), int(round(max(0, start) * ratio)))
        b = len(sound.data) if length is None else \
            min(len(sound.data), a + max(0, int(round(length * ratio))))
        return SdSound(sound.data[a:b], sound.samplerate)

    def pin_clip(self, rel, start, length, data):
        """Passage d'une prise en boucle encore en cours d'écriture (Phase 8
        étape 14g2) : joué depuis data (stéréo float32, à la fréquence du
        pilote — celle de la prise), au lieu du fichier pas encore fermé."""
        self._clip_pins[(rel, start, length)] = SdSound(data, self._clip_samplerate())

    def unpin_clips(self, rel):
        """Fichier fermé : ses passages sont relus dans le fichier (les voix
        qui sonnent gardent leur tableau)."""
        for key in [k for k in self._clip_pins if k[0] == rel]:
            del self._clip_pins[key]

    def clip_file_info(self, rel):
        """(échantillons du fichier, fréquence du fichier) d'une prise, ou None
        (découpe de Remplacer, 14g2)."""
        loaded = self._clip_file(rel)
        if loaded is None:
            return None
        sound, file_sr = loaded
        return int(round(len(sound.data) * file_sr / float(sound.samplerate))), file_sr

    def _clip_file(self, rel):
        """(SdSound du fichier entier à la fréquence du pilote, fréquence du
        fichier) ; lu une fois, relu si sa date change."""
        path = self._clip_path(rel)
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            self._clip_missing(rel)
            return None
        cached = self._clip_cache.get(path)
        if cached is not None and cached[0] == mtime:
            return cached[1], cached[2]
        try:
            data, sr = sf.read(path, dtype="float32", always_2d=True)
        except (RuntimeError, OSError, sf.LibsndfileError):
            self._clip_missing(rel)
            return None
        if data.shape[1] == 1:
            data = np.repeat(data, 2, axis=1)
        data = np.ascontiguousarray(data[:, :2])
        target = self._clip_samplerate()
        if sr != target and len(data):
            n_out = max(1, int(round(len(data) * target / sr)))
            x = np.linspace(0, len(data) - 1, n_out)
            data = np.column_stack([np.interp(x, np.arange(len(data)), data[:, c])
                                    for c in range(2)]).astype(np.float32)
        sound = SdSound(data, target)
        self._clip_cache[path] = (mtime, sound, sr)
        return sound, sr

    def _clip_samplerate(self):
        driver = getattr(self, "_driver", None)
        return getattr(driver, "samplerate", 44100) if driver is not None else 44100

    def _clip_missing(self, rel):
        if rel not in self.audio_status:
            self.audio_status.append(rel)
            if self._status_cb:
                self._status_cb(f"Prise audio introuvable : {rel}")

    # ------------------------------------------------------------------
    # Lecture
    # ------------------------------------------------------------------

    def on_audio_clip(self, track_idx, rel, gain=1.0, clip_id=None, offset=0.0,
                      start=0, length=None, until=None):
        """Joue le clip (Phase 8 étape 14d1) ; offset : secondes déjà passées
        du clip (lecture partie du milieu) ; start / length : fenêtre sur le
        fichier, en échantillons du fichier (14e3) ; until : secondes du clip
        jouables depuis son début, jusqu'à la fin de la boucle (Phase 9
        étape 6g2 : un clip qui dépasse la fin de la boucle s'arrête au
        retour, comme dans la préécoute ; None = jusqu'au bout). Rien sur
        une piste qui n'est pas audio, muette ou hors solo, ni sans pilote."""
        driver = getattr(self, "_driver", None)
        if driver is None or not self._track_is_audible(track_idx):
            return None
        kinds = getattr(self, "_track_kinds", None)
        if not kinds or kinds[track_idx] != TRACK_AUDIO:
            return None
        playing = self._clip_voices.get(clip_id)
        if offset > 0 and playing is not None and self._voice_alive(playing[1]):
            return None                       # déjà en train de sonner
        sound = self.clip_sound(rel, start, length)
        if sound is None:
            return None
        if until is not None:                 # borné à la fin de la boucle (6g2)
            end = max(0, int(round(until * sound.samplerate)))
            if end < len(sound.data):
                sound = SdSound(sound.data[:end], sound.samplerate)
        first = int(round(offset * sound.samplerate))
        if first >= len(sound.data):
            return None                       # clip déjà fini à cette position
        if playing is not None:               # nouveau départ : l'ancienne voix s'arrête
            driver.stop_voice(playing[1])
        factor = max(0.0, float(gain))
        if hasattr(self, "voice_volume"):                # Post-Fader : sur le bus (13d1)
            vol = factor * self.voice_volume(track_idx) / 100.0
            pan = self.voice_pan(track_idx) + self.voice_master_pan(track_idx)
        else:
            vol = factor * self._track_volumes[track_idx] / 100.0
            pan = self._track_pans[track_idx] + getattr(self, "master_pan", 0)   # 18b1, V2
        pan = max(-100, min(100, pan))
        voice_bus = getattr(driver, "voice_bus", None)       # bus de la piste (12d1)
        if voice_bus is not None:
            with voice_bus(track_idx):
                voice = driver.play(sound, vol, pan)
        else:
            voice = driver.play(sound, vol, pan)
        if voice is None:
            return None
        voice.pos = float(first)
        self._clip_voices[clip_id] = (track_idx, voice)
        track_voice = getattr(self, "_track_voice", None)
        if track_voice is not None:                      # suivi en temps réel (18b1)
            track_voice(track_idx, driver, voice, factor, master_ref=0, gm=False)
        return voice

    def _voice_alive(self, voice):
        driver = getattr(self, "_driver", None)
        voices = getattr(driver, "_voices", None)
        if voices is None:
            return voice.pos < len(voice.data)
        return any(v is voice for v in voices)

    def stop_audio_clips(self, track_idx=None):
        """Coupe les clips qui sonnent — d'une piste, ou de toutes."""
        driver = getattr(self, "_driver", None)
        voices = getattr(self, "_clip_voices", None) or {}
        for clip_id, (t, voice) in list(voices.items()):
            if track_idx is None or t == track_idx:
                if driver is not None:
                    driver.stop_voice(voice)
                del voices[clip_id]

    def clip_duration_secs(self, rel, start=0, length=None):
        """Durée du clip en secondes : sa fenêtre sur le fichier, bornée par
        la fin du fichier (14e3) ; 0 si introuvable."""
        sound = self.clip_sound(rel, start, length)
        return len(sound.data) / sound.samplerate if sound is not None else 0.0
