#python3
"""
    File: src/mediapreview/fluidsynth.py
    Liaison ctypes minimale de libfluidsynth pour la pré-écoute des
    fichiers MIDI (Phase 9 étape 22d1, docs/DESIGN.md § Phase 9 étape 22a1
    P1, P2) : un synthé sans pilote audio, rendu bloc par bloc par
    write_float (tiré par Preview.render), une soundfont chargée une fois.
    Comme VLC, qui embarque FluidSynth. libfluidsynth 2 ou 3.
    Indépendante de la liaison de l'appli (src/audio/engines) : le paquet
    reste autonome.
    Date: Sun, 13/12/2026
    Author: Coolbrother
"""
import ctypes
import ctypes.util
import os

import numpy as np

LIB_NAMES = ("libfluidsynth.so.3", "libfluidsynth.so.2", "libfluidsynth.so",
             "libfluidsynth-3.dll", "libfluidsynth-2.dll", "libfluidsynth.dylib")

# Soundfonts GM cherchées quand aucune n'est donnée (démonstration)
SOUNDFONT_CANDIDATES = ("/usr/share/sounds/sf2/FluidR3_GM.sf2",
                        "/usr/share/sounds/sf2/default-GM.sf2",
                        "/usr/share/sounds/sf2/GeneralUser_GS.sf2",
                        "/usr/share/sounds/sf2/TimGM6mb.sf2",
                        "/usr/share/soundfonts/FluidR3_GM.sf2",
                        "/usr/share/soundfonts/default.sf2")

GAIN = 0.8                      # 0.4 + 6 dB (essai de 22d1 : « très bas » à 0.4)

_lib = None


class FluidSynthUnavailable(Exception):
    """libfluidsynth absente ou soundfont illisible : message lisible."""


def _declare(lib):
    vp, ci, cs, cd = ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_double
    sigs = {
        "new_fluid_settings":          ([], vp),
        "delete_fluid_settings":       ([vp], None),
        "fluid_settings_setnum":       ([vp, cs, cd], ci),
        "fluid_settings_setint":       ([vp, cs, ci], ci),
        "new_fluid_synth":             ([vp], vp),
        "delete_fluid_synth":          ([vp], None),
        "fluid_synth_sfload":          ([vp, cs, ci], ci),
        "fluid_synth_noteon":          ([vp, ci, ci, ci], ci),
        "fluid_synth_noteoff":         ([vp, ci, ci], ci),
        "fluid_synth_cc":              ([vp, ci, ci, ci], ci),
        "fluid_synth_pitch_bend":      ([vp, ci, ci], ci),
        "fluid_synth_program_change":  ([vp, ci, ci], ci),
        "fluid_synth_channel_pressure": ([vp, ci, ci], ci),
        "fluid_synth_key_pressure":    ([vp, ci, ci, ci], ci),
        "fluid_synth_all_sounds_off":  ([vp, ci], ci),
        "fluid_synth_system_reset":    ([vp], ci),
        "fluid_synth_write_float":     ([vp, ci, vp, ci, ci, vp, ci, ci], ci),
    }
    for name, (args, res) in sigs.items():
        fn = getattr(lib, name)
        fn.argtypes = args
        fn.restype = res


def load_library():
    """libfluidsynth chargée une fois ; FluidSynthUnavailable sinon."""
    global _lib
    if _lib is not None:
        return _lib
    for name in (ctypes.util.find_library("fluidsynth"),) + LIB_NAMES:
        if not name:
            continue
        try:
            lib = ctypes.CDLL(name)
            _declare(lib)
        except (OSError, AttributeError):
            continue
        _lib = lib
        return lib
    raise FluidSynthUnavailable("libfluidsynth introuvable")


def find_soundfont(candidates=SOUNDFONT_CANDIDATES):
    """Première soundfont GM présente, ou None."""
    return next((p for p in candidates if p and os.path.isfile(p)), None)


class Synth:
    """Synthé FluidSynth à samplerate, gain 0.8 par défaut (FluidSynthUnavailable
    sinon). render_into(out) remplit out (float32 (n, 2), contigu)."""

    def __init__(self, soundfont, samplerate=44100, gain=GAIN):
        lib = load_library()
        if not soundfont or not os.path.isfile(soundfont):
            raise FluidSynthUnavailable("aucune soundfont" if not soundfont
                                        else f"soundfont introuvable : {soundfont}")
        self._lib = lib
        self.samplerate = int(samplerate)
        self.soundfont = soundfont
        s = lib.new_fluid_settings()
        if not s:
            raise FluidSynthUnavailable("new_fluid_settings a échoué")
        lib.fluid_settings_setnum(s, b"synth.sample-rate", float(samplerate))
        lib.fluid_settings_setnum(s, b"synth.gain", float(gain))
        self._settings = s
        self._synth = lib.new_fluid_synth(s)
        if not self._synth:
            lib.delete_fluid_settings(s)
            raise FluidSynthUnavailable("new_fluid_synth a échoué")
        if lib.fluid_synth_sfload(self._synth, os.fsencode(soundfont), 1) < 0:
            self.close()
            raise FluidSynthUnavailable(f"soundfont illisible : {soundfont}")

    # Messages MIDI (canal 0-15)
    def note_on(self, ch, note, vel):
        if vel > 0:
            self._lib.fluid_synth_noteon(self._synth, ch, note, vel)
        else:
            self._lib.fluid_synth_noteoff(self._synth, ch, note)

    def note_off(self, ch, note):
        self._lib.fluid_synth_noteoff(self._synth, ch, note)

    def cc(self, ch, control, value):
        self._lib.fluid_synth_cc(self._synth, ch, control, value)

    def program(self, ch, program):
        self._lib.fluid_synth_program_change(self._synth, ch, program)

    def pitch_bend(self, ch, value):
        """value : -8192..8191 (mido) ; FluidSynth : 0..16383."""
        self._lib.fluid_synth_pitch_bend(self._synth, ch, int(value) + 8192)

    def channel_pressure(self, ch, value):
        self._lib.fluid_synth_channel_pressure(self._synth, ch, value)

    def key_pressure(self, ch, note, value):
        self._lib.fluid_synth_key_pressure(self._synth, ch, note, value)

    def sounds_off(self):
        """Toutes les voix coupées net (saut, arrêt)."""
        for ch in range(16):
            self._lib.fluid_synth_all_sounds_off(self._synth, ch)

    def reset(self):
        """Remise à zéro MIDI (programmes, contrôleurs, pitch bend)."""
        self._lib.fluid_synth_system_reset(self._synth)

    def render_into(self, out):
        n = len(out)
        if n == 0:
            return
        ptr = out.ctypes.data_as(ctypes.c_void_p)
        self._lib.fluid_synth_write_float(self._synth, n, ptr, 0, 2, ptr, 1, 2)

    def close(self):
        if getattr(self, "_synth", None):
            self._lib.delete_fluid_synth(self._synth)
            self._synth = None
        if getattr(self, "_settings", None):
            self._lib.delete_fluid_settings(self._settings)
            self._settings = None
