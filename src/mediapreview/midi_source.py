#python3
"""
    File: src/mediapreview/midi_source.py
    Fichier MIDI joué par FluidSynth pour la pré-écoute (Phase 9 étape
    22d1, docs/DESIGN.md § Phase 9 étape 22a1 P1, P2) : MidiSource a la
    même interface que stream.AudioStream (read, seek, position, frames,
    finished, loop…) pour que Preview les joue de la même façon.

    - Le fichier (petit) est lu d'un coup par mido en événements datés en
      images à la fréquence de sortie (carte de tempo du fichier) ; le son
      est fabriqué au fil de l'écoute : read(n) joue les événements du bloc
      à leur image exacte puis fait rendre FluidSynth entre deux
      événements ; rien n'est calculé d'avance.
    - Saut : voix coupées, remise à zéro MIDI, puis état des canaux rejoué
      jusqu'à la position (programmes, contrôleurs dont banque, pitch bend,
      pression) — les notes en cours au point d'arrivée ne sont pas
      relancées (comme la plupart des lecteurs).
    - Fin : après la dernière image du fichier, une seconde de queue
      (relâchement, réverbération) ; boucle : reprise au début sans queue.
    - Types 0 et 1 ; type 2 refusé (pistes indépendantes).
    Sans wx ni rien de GroovyboxIt.
    Date: Sun, 13/12/2026
    Author: Coolbrother
"""
import mido
import numpy as np

TAIL_SECONDS = 1.0
_CHASED = ("control_change", "program_change", "pitchwheel", "aftertouch")


class MidiFileError(Exception):
    """Fichier MIDI illisible ou non pris en charge : message lisible."""


DEFAULT_BPM = 120.0


def read_events(path, samplerate):
    """[(image, message)] triés, messages de canal seulement, et la durée
    du fichier en images. MidiFileError si illisible ou de type 2."""
    events, frames, _bpm = read_midi(path, samplerate)
    return events, frames


def read_midi(path, samplerate):
    """(événements, durée en images, tempo de départ en BPM : le premier
    tempo du fichier, 120 sans tempo)."""
    try:
        mid = mido.MidiFile(path)
    except Exception as e:                       # mido, disque
        raise MidiFileError(f"fichier MIDI illisible : {str(e) or e.__class__.__name__}") from e
    if mid.type == 2:
        raise MidiFileError("fichier MIDI de type 2 non pris en charge")
    events, t, bpm = [], 0.0, None
    for msg in mid:                              # temps en secondes, tempos compris
        t += msg.time
        if not msg.is_meta and hasattr(msg, "channel"):
            events.append((int(round(t * samplerate)), msg))
        elif bpm is None and msg.type == "set_tempo":
            bpm = mido.tempo2bpm(msg.tempo)
    return events, int(round(t * samplerate)), bpm or DEFAULT_BPM


class MidiSource:
    """path : fichier MIDI ; synth : fluidsynth.Synth à la fréquence de
    sortie (partagé : la soundfont n'est chargée qu'une fois) ; loop.
    Attributs comme AudioStream : samplerate, frames (durée du fichier),
    position, seekable (toujours), finished, underruns (toujours 0),
    error, loop."""

    seekable = True
    underruns = 0
    error = None
    channels = 2

    def __init__(self, path, synth, loop=False, tail_seconds=TAIL_SECONDS):
        self.path = path
        self.samplerate = synth.samplerate
        self._synth = synth
        self._file_events, self._file_frames, self.base_bpm = read_midi(path, self.samplerate)
        self.rate = 1.0                # tempo joué / tempo du fichier (22f1)
        self._retime()
        self._tail = int(tail_seconds * self.samplerate)
        self.loop = bool(loop)
        self._next = 0                 # prochain événement à jouer
        self._pos = 0                  # image courante (queue comprise)
        self._closed = False

    def _retime(self):
        """Images de sortie des événements et durée, au tempo joué."""
        r = self.rate
        self._events = [(int(round(f / r)), m) for f, m in self._file_events]
        self.frames = int(round(self._file_frames / r))

    @property
    def bpm(self):
        """Tempo joué (le premier tempo du fichier × rate)."""
        return self.base_bpm * self.rate

    def set_rate(self, rate):
        """Tous les tempos du fichier × rate, en gardant la place dans le
        morceau (comme ( / ) de GroovyboxIt) ; appelé par Preview sous son
        verrou. Les événements déjà joués ne sont pas rejoués."""
        rate = float(rate)
        if rate <= 0:
            return False
        if self._pos > self.frames:                  # dans la queue : gardée
            tail = self._pos - self.frames
            self.rate = rate
            self._retime()
            self._pos = self.frames + tail
        else:
            place = self._pos * self.rate            # en images du fichier
            self.rate = rate
            self._retime()
            self._pos = min(int(round(place / rate)), self.frames)
        return True

    def prepare(self):
        """Synthé remis à zéro avant de jouer ce fichier : appelé par Preview
        sous son verrou (le synthé est partagé avec le fil audio)."""
        self._synth.sounds_off()
        self._synth.reset()

    @property
    def _looping(self):
        return self.loop and self.frames > 0        # fichier vide : pas de boucle sans fin

    # ------------------------------------------------------------------

    @property
    def position(self):
        return min(self._pos, self.frames)

    @property
    def finished(self):
        return not self._looping and self._pos >= self.frames + self._tail

    def read(self, n, out=None):
        """n images float32 (n, 2) : événements à leur image, FluidSynth
        entre deux. Retourne (tableau, images rendues)."""
        n = int(n)
        if out is None:
            out = np.zeros((n, 2), dtype=np.float32)
        if self._closed or self.finished:
            out[:n] = 0.0
            return out, 0
        done = 0
        while done < n:
            looping = self._looping
            if looping and self._pos >= self.frames:
                self._restart()
            end_here = self.frames if looping else self.frames + self._tail
            stop = min(self._pos + (n - done), end_here)
            if stop <= self._pos:                    # rien à rendre : jamais de boucle sans fin
                out[done:n] = 0.0                    # dans le fil audio (22d2)
                break
            # événements dus avant stop : rendre jusqu'à chacun, puis le jouer
            while self._next < len(self._events) and self._events[self._next][0] < stop:
                at = self._events[self._next][0]
                if at > self._pos:
                    k = at - self._pos
                    self._synth.render_into(out[done:done + k])
                    done += k
                    self._pos = at
                self._play(self._events[self._next][1])
                self._next += 1
            k = stop - self._pos
            if k > 0:
                self._synth.render_into(out[done:done + k])
                done += k
                self._pos = stop
        return out, done

    def seek(self, frame):
        """Saut à l'image frame (bornée à la durée) : voix coupées, état des
        canaux rejoué jusque-là."""
        if self._closed:
            return False
        frame = max(0, min(int(frame), self.frames))
        s = self._synth
        s.sounds_off()
        s.reset()
        i = 0
        while i < len(self._events) and self._events[i][0] < frame:
            msg = self._events[i][1]
            if msg.type in _CHASED:
                self._play(msg)
            i += 1
        self._next = i
        self._pos = frame
        return True

    def rewind(self):
        return self.seek(0)

    def close(self):
        """Le synthé n'est pas touché ici (Preview le coupe sous son verrou)."""
        self._closed = True

    # ------------------------------------------------------------------

    def _restart(self):
        """Boucle : retour au début, voix coupées (pas de queue)."""
        self.seek(0)

    def _play(self, msg):
        s, t = self._synth, msg.type
        if t == "note_on":
            s.note_on(msg.channel, msg.note, msg.velocity)
        elif t == "note_off":
            s.note_off(msg.channel, msg.note)
        elif t == "control_change":
            s.cc(msg.channel, msg.control, msg.value)
        elif t == "program_change":
            s.program(msg.channel, msg.program)
        elif t == "pitchwheel":
            s.pitch_bend(msg.channel, msg.pitch)
        elif t == "aftertouch":
            s.channel_pressure(msg.channel, msg.value)
        elif t == "polytouch":
            s.key_pressure(msg.channel, msg.note, msg.value)
