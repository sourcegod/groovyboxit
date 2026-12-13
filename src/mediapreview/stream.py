#python3
"""
    File: src/mediapreview/stream.py
    Lecture d'un fichier audio en streaming (flux continu) (Phase 9 étape
    22b1, docs/DESIGN.md § Phase 9 étape 22a1 P2, P3) : le fichier n'est
    jamais chargé entier en mémoire.

    - AudioStream : un fichier (ou une fenêtre start / length du fichier,
      comme les clips des pistes audio), lu par petits blocs dans une
      réserve circulaire préallouée (~1 s) ; read() ne lit que cette
      réserve, jamais le disque : il peut être appelé dans le callback
      audio. Échantillons rendus en float32 stéréo (images, 2), à la
      fréquence du fichier (mono → les deux côtés ; plus de 2 canaux : les
      deux premiers).
    - StreamReader : UN fil de lecture pour tous les flux (pas un fil par
      fichier) ; default_reader() : celui du module, démarré au premier
      besoin.
    - head (option, pour le futur streaming de l'appli, § 22a1 P3) : les
      premières ms gardées en mémoire ; rewind() est alors sûr dans le
      callback : le début est joué depuis la mémoire pendant que le fil de
      lecture reprend la suite.

    Verrous : _file_lock entre le fil de lecture et le fil qui commande
    (ouverture, seek) — jamais pris par read() ; _ptr_lock, très court,
    pour les indices de la réserve (read() le prend le temps d'une copie).
    Sans wx ni rien de GroovyboxIt ; interface simple, pour une réécriture
    C/C++ avec le moteur audio.
    Date: Sun, 13/12/2026
    Author: Coolbrother
"""
import threading

import numpy as np
import soundfile as sf

BLOCK = 4096                 # images lues à la fois par le fil de lecture
RESERVE_SECONDS = 1.0        # taille de la réserve
WAKE_SECONDS = 0.02          # le fil de lecture repasse au moins à ce rythme


class StreamReader:
    """Fil de lecture partagé par des AudioStream : remplit leurs réserves.
    Démarré par start() (ou au premier add()) ; close() l'arrête."""

    def __init__(self):
        self._streams = []
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = False
        self._thread = None

    def add(self, stream):
        with self._lock:
            if stream not in self._streams:
                self._streams = self._streams + [stream]
        self.start()
        self.wake()

    def remove(self, stream):
        with self._lock:
            self._streams = [s for s in self._streams if s is not stream]

    def streams(self):
        return list(self._streams)

    def wake(self):
        self._wake.set()

    def start(self):
        if self._thread is None or not self._thread.is_alive():
            self._stop = False
            self._thread = threading.Thread(target=self._run, name="mediapreview-reader",
                                            daemon=True)
            self._thread.start()

    def close(self):
        self._stop = True
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._thread = None

    def is_alive(self):
        return self._thread is not None and self._thread.is_alive()

    def _run(self):
        while not self._stop:
            busy = False
            for s in self._streams:
                try:
                    busy = s.fill_step() or busy
                except Exception as e:             # garde-fou : le fil ne meurt pas
                    s._fail(e)
            if not busy:
                self._wake.wait(WAKE_SECONDS)
                self._wake.clear()


_DEFAULT = None
_DEFAULT_LOCK = threading.Lock()


def default_reader():
    """Fil de lecture du module, partagé par tous les flux sans reader."""
    global _DEFAULT
    with _DEFAULT_LOCK:
        if _DEFAULT is None:
            _DEFAULT = StreamReader()
        return _DEFAULT


class AudioStream:
    """Fichier audio lu en streaming. path : le fichier ; start, length :
    fenêtre en images du fichier (length None : jusqu'à la fin) ; loop :
    reprise au début de la fenêtre sans fin ; head_ms : début gardé en
    mémoire (0 : aucun) ; reader : fil de lecture (défaut : celui du
    module) ; reserve_seconds, block : réserve et taille d'un bloc lu.
    OSError / RuntimeError (soundfile) si le fichier ne s'ouvre pas.

    Attributs lus : samplerate, channels, frames (de la fenêtre ; 0 si
    inconnue), seekable, position (images jouées depuis le début de la
    fenêtre), finished (fin atteinte et réserve vide), underruns (réserve
    vide pendant la lecture), error (texte, ou None)."""

    def __init__(self, path, start=0, length=None, loop=False, head_ms=0, reader=None,
                 reserve_seconds=RESERVE_SECONDS, block=BLOCK):
        self.path = path
        self._file = sf.SoundFile(path)             # entête seul
        f = self._file
        self.samplerate = int(f.samplerate)
        self.channels = int(f.channels)
        self.seekable = bool(f.seekable())
        total = max(0, int(f.frames)) if f.frames and f.frames > 0 else 0
        self.start = max(0, int(start)) if self.seekable else 0
        if total:
            self.start = min(self.start, total)
            avail = total - self.start
            self.frames = avail if length is None else max(0, min(int(length), avail))
        else:
            self.frames = 0 if length is None else max(0, int(length))
        self.loop = bool(loop)
        self.block = max(64, int(block))
        cap = max(self.block * 2, int(reserve_seconds * self.samplerate))
        self._ring = np.zeros((cap, 2), dtype=np.float32)    # préallouée
        self._cap = cap
        self._r = 0              # indice de lecture (images lues depuis la remise à zéro)
        self._w = 0              # indice d'écriture
        self._file_pos = 0       # prochaine image à lire (relative à la fenêtre)
        self._eof = False
        self._pending = None     # reprise demandée au fil de lecture (rewind)
        self._file_lock = threading.Lock()
        self._ptr_lock = threading.Lock()
        self._closed = False
        self.position = 0
        self.underruns = 0
        self.error = None
        self._head = None
        self._head_pos = None    # lecture dans head (None : dans la réserve)
        if self.seekable and self.start:
            f.seek(self.start)
        if head_ms and self.seekable:
            n = int(self.samplerate * head_ms / 1000.0)
            if self.frames:
                n = min(n, self.frames)
            self._head = self._stereo(f.read(n, dtype="float32", always_2d=True))
            self._head_pos = 0
            self._file_pos = len(self._head)
        if self.frames == 0 and (total or length is not None):
            self._eof = True                       # fenêtre vide (0 = durée inconnue sinon)
        with self._file_lock:
            self._fill_locked(self._cap // 2)      # amorce : pas de silence au départ
        self._reader = reader or default_reader()
        self._reader.add(self)

    # ------------------------------------------------------------------
    # Côté du callback audio (jamais de disque)
    # ------------------------------------------------------------------

    def available(self):
        """Images prêtes dans la réserve."""
        return self._w - self._r

    @property
    def finished(self):
        return self._eof and self._head_pos is None and self.available() == 0 \
            and self._pending is None

    def read(self, n, out=None):
        """n images (float32 (n, 2)) ; out : tableau donné (rempli, sinon
        alloué). Ce qui manque est du silence : fin du fichier, ou réserve
        vide (compté dans underruns). Retourne (tableau, images lues)."""
        n = int(n)
        if out is None:
            out = np.zeros((n, 2), dtype=np.float32)
        else:
            out[:n] = 0.0
        got = 0
        if self._head_pos is not None:                  # début gardé en mémoire
            h = self._head
            k = min(n, len(h) - self._head_pos)
            out[:k] = h[self._head_pos:self._head_pos + k]
            self._head_pos += k
            got = k
            if self._head_pos >= len(h):
                self._head_pos = None
        if got < n and self._pending is None:
            with self._ptr_lock:
                k = min(n - got, self._w - self._r)
                if k > 0:
                    i = self._r % self._cap
                    first = min(k, self._cap - i)
                    out[got:got + first] = self._ring[i:i + first]
                    if k > first:
                        out[got + first:got + k] = self._ring[:k - first]
                    self._r += k
                    got += k
        if got < n and not (self._eof and self.available() == 0 and self._pending is None):
            self.underruns += 1
        self.position += got
        if self.loop and self.frames:
            self.position %= self.frames
        if self.available() < self._cap // 2:
            self._reader.wake()
        return out, got

    def rewind(self):
        """Retour au début, sûr dans le callback s'il y a un head (le début
        est joué depuis la mémoire, le fil de lecture reprend la suite) ;
        sans head : comme seek(0) (False si impossible)."""
        if self._head is None:
            return self.seek(0)
        self._pending = len(self._head)
        self._head_pos = 0
        self.position = 0
        self._reader.wake()
        return True

    # ------------------------------------------------------------------
    # Côté de celui qui commande (pas le callback : prend le verrou du
    # fichier)
    # ------------------------------------------------------------------

    def seek(self, frame):
        """Place la lecture à l'image frame de la fenêtre (bornée) ; la
        réserve est vidée puis réamorcée tout de suite (pas de silence).
        False si le fichier ne permet pas de se placer."""
        if not self.seekable or self._closed:
            return False
        frame = max(0, int(frame))
        if self.frames:
            frame = min(frame, self.frames)
        with self._file_lock:
            self._file.seek(self.start + frame)
            self._file_pos = frame
            self._eof = False
            self._pending = None
            with self._ptr_lock:
                self._r = self._w = 0
                self._head_pos = None
                self.position = frame
            self._fill_locked(self._cap // 2)
        self._reader.wake()
        return True

    def close(self):
        """Retire le flux du fil de lecture et ferme le fichier."""
        if self._closed:
            return
        self._closed = True
        self._reader.remove(self)
        with self._file_lock:
            try:
                self._file.close()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Côté du fil de lecture
    # ------------------------------------------------------------------

    def fill_step(self):
        """Un pas du fil de lecture : reprise demandée, puis un bloc si la
        réserve a de la place. Vrai s'il reste du travail."""
        if self._closed:
            return False
        with self._file_lock:
            if self._closed:
                return False
            pending = self._pending
            if pending is not None:
                self._file.seek(self.start + pending)
                self._file_pos = pending
                self._eof = False
                with self._ptr_lock:
                    self._r = self._w = 0
                self._fill_locked(self.block)
                self._pending = None
                return True
            if self._eof or self._cap - (self._w - self._r) < self.block:
                return False
            self._fill_locked(self.block)
            return self._cap - (self._w - self._r) >= self.block and not self._eof

    def _fill_locked(self, n):
        """Lit jusqu'à n images dans la réserve (verrou du fichier tenu)."""
        while n > 0 and not self._eof:
            space = self._cap - (self._w - self._r)
            want = min(n, space, self.block)
            if self.frames:
                want = min(want, self.frames - self._file_pos)
            if want <= 0:
                if self.frames and self._file_pos >= self.frames:
                    if not self._wrap():
                        break
                    continue
                break
            data = self._file.read(want, dtype="float32", always_2d=True)
            k = len(data)
            if k == 0:                                 # fin réelle du fichier
                if not self.frames:
                    self.frames = self._file_pos       # durée apprise
                if not self._wrap():
                    break
                continue
            self._commit(self._stereo(data))
            self._file_pos += k
            n -= k

    def _wrap(self):
        """Fin de la fenêtre : reprise au début (boucle) ou fin."""
        if self.loop and self.seekable and self.frames:
            self._file.seek(self.start)
            self._file_pos = 0
            return True
        self._eof = True
        return False

    def _commit(self, data):
        k = len(data)
        with self._ptr_lock:
            i = self._w % self._cap
            first = min(k, self._cap - i)
            self._ring[i:i + first] = data[:first]
            if k > first:
                self._ring[:k - first] = data[first:]
            self._w += k

    def _stereo(self, data):
        if data.shape[1] == 1:
            return np.repeat(data, 2, axis=1)
        return data[:, :2]

    def _fail(self, error):
        self.error = str(error)
        self._eof = True
