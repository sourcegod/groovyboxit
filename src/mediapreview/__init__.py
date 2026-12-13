#python3
"""
    File: src/mediapreview/__init__.py
    Paquet AUTONOME de pré-écoute de medias (Phase 9 étape 22b1,
    docs/DESIGN.md § Phase 9 étape 22a1 P1-P3) : il n'importe rien de
    GroovyboxIt ni de wx et peut être copié dans un autre projet, comme
    menukeys et mediabrowser. Orienté C/C++.

    Les medias se jouent en streaming (flux continu) : jamais chargés
    entiers en mémoire. stream.AudioStream est la brique réutilisable (un
    fil de lecture pour tous les flux, début gardé en mémoire en option,
    fenêtre start / length), prévue pour le futur streaming de toute
    l'appli.

    Usage sans hôte :
        from mediapreview import Preview, SoundDeviceOutput
        p = Preview(samplerate=44100)
        out = SoundDeviceOutput(p.render, 44100, device=None)
        out.start()
        p.load("voix.wav"); p.play()
        ...  p.toggle(), p.forward(), p.back(), p.set_loop(True)
        out.stop(); p.close()
    Avec un hôte qui mixe lui-même : brancher p.mix_into(mix) dans son
    callback, sans SoundDeviceOutput.
    Fichiers MIDI (étape 22d1) : Preview(soundfont="…/FluidR3_GM.sf2") ;
    joués par un FluidSynth du paquet (libfluidsynth 2 ou 3, ctypes), comme
    VLC ; find_soundfont() cherche une soundfont GM du système.
    Démonstration : python3 -m mediapreview fichier [--device n] [--loop]
    [--soundfont f.sf2]

    Dépendances : numpy, soundfile (libsndfile ; MP3 : 1.1.0 et plus), mido
    et libfluidsynth (MIDI seul), sounddevice (sortie seule).
"""
from .core import MIDI_EXTENSIONS, PAUSED, PLAYING, SEEK_STEP, STOPPED, Preview, format_time
from .fluidsynth import FluidSynthUnavailable, find_soundfont
from .midi_source import MidiFileError, MidiSource
from .output import SoundDeviceOutput
from .stream import AudioStream, StreamReader, default_reader

__all__ = ["Preview", "SoundDeviceOutput", "AudioStream", "StreamReader", "default_reader",
           "MidiSource", "MidiFileError", "FluidSynthUnavailable", "find_soundfont",
           "format_time", "PLAYING", "PAUSED", "STOPPED", "SEEK_STEP", "MIDI_EXTENSIONS"]
