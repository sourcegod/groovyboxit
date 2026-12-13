#python3
"""
    File: src/mediapreview/output.py
    Sortie audio de la pré-écoute sans hôte (Phase 9 étape 22b1,
    docs/DESIGN.md § Phase 9 étape 22a1 P1, P13) : SoundDeviceOutput ouvre
    un flux sounddevice sur le périphérique donné (None : celui par
    défaut) et y joue render(n). Seul module du paquet qui ouvre un flux ;
    un hôte qui a déjà sa sortie (l'appli) branche Preview.mix_into dans
    son mixage à la place. Le périphérique est un paramètre dès maintenant
    pour le futur bouton « Sortie Matériel » (P13).
    Date: Sun, 13/12/2026
    Author: Coolbrother
"""


class SoundDeviceOutput:
    """render : fonction n → float32 (n, 2) ; samplerate ; device : nom ou
    numéro sounddevice (None : défaut) ; blocksize : 0 = au choix du
    pilote. OSError (PortAudio) si le flux ne s'ouvre pas."""

    def __init__(self, render, samplerate=44100, device=None, blocksize=0):
        self._render = render
        self.samplerate = int(samplerate)
        self.device = device
        self.blocksize = int(blocksize)
        self._stream = None

    def start(self):
        import sounddevice as sd
        if self._stream is not None:
            return
        try:
            self._stream = sd.OutputStream(samplerate=self.samplerate, channels=2,
                                           dtype="float32", device=self.device,
                                           blocksize=self.blocksize,
                                           callback=self._callback)
            self._stream.start()
        except Exception as e:
            self._stream = None
            raise OSError(f"sortie audio impossible : {e}") from e

    def _callback(self, outdata, frames, _time, _status):
        try:
            outdata[:] = self._render(frames)
        except Exception:                       # jamais d'exception dans PortAudio
            outdata[:] = 0.0

    def stop(self):
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None

    close = stop

    @property
    def running(self):
        return self._stream is not None
