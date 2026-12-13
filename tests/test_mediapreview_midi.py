#python3
"""
    File: tests/test_mediapreview_midi.py
    Fichiers MIDI du paquet mediapreview (Phase 9 étape 22e1, tests de
    22d1, docs/DESIGN.md § Phase 9 étape 22a1 P1, P2) — sans wx :
    - read_events : images au tempo par défaut et aux tempos du fichier,
      messages de canal seuls, pistes fusionnées, types 0 / 1, type 2 et
      fichier illisible refusés ;
    - MidiSource avec un faux synthé qui note chaque message et l'image où
      il arrive : préparation, événements à leur image exacte dans le bloc,
      tous les messages, queue et fin, boucle sans queue, fichier vide,
      saut (état des canaux rejoué, notes non relancées), fermeture ;
    - Preview et MIDI : un synthé au premier MIDI, réutilisé, recréé si la
      soundfont change, refus lisibles, audio après MIDI, fermeture ;
    - vrai FluidSynth (s'il est là) : Synth, soundfont absente ou illisible,
      son rendu, voix coupées, bibliothèque introuvable ; find_soundfont ;
    - démonstration : --soundfont, soundfont du système, prompt « -> ».
    Date: Sun, 13/12/2026
    Author: Coolbrother
"""
import io
import os

import mido
import numpy as np
import pytest
import soundfile as sf

import mediapreview.__main__ as demo
from mediapreview import core, fluidsynth
from mediapreview.core import PLAYING, STOPPED, Preview
from mediapreview.fluidsynth import FluidSynthUnavailable, Synth, find_soundfont
from mediapreview.midi_source import TAIL_SECONDS, MidiFileError, MidiSource, read_events

SR = 44100
TPB = 480                    # ticks par noire ; 120 BPM par défaut : une noire = 0,5 s
Q = SR // 2                  # une noire en images à 120 BPM


# ----------------------------------------------------------------------
# Outils
# ----------------------------------------------------------------------

def _mid(path, *tracks, type_=1, tpb=TPB):
    """tracks : listes de (ticks depuis le précédent, message mido)."""
    mid = mido.MidiFile(type=type_, ticks_per_beat=tpb)
    for events in tracks:
        tr = mido.MidiTrack()
        for dt, msg in events:
            tr.append(msg.copy(time=dt))
        mid.tracks.append(tr)
    mid.save(str(path))
    return str(path)


def on(note, ch=0, vel=100):
    return mido.Message("note_on", note=note, velocity=vel, channel=ch)


def off(note, ch=0):
    return mido.Message("note_off", note=note, velocity=0, channel=ch)


def cc(control, value, ch=0):
    return mido.Message("control_change", control=control, value=value, channel=ch)


def pc(program, ch=0):
    return mido.Message("program_change", program=program, channel=ch)


def tempo(bpm):
    return mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm))


class FakeSynth:
    """Faux synthé : note (message, arguments, image) ; render_into remplit
    de 0.5 et avance l'image."""
    made = []

    def __init__(self, soundfont=None, samplerate=SR):
        self.soundfont, self.samplerate = soundfont, samplerate
        self.log, self.frame, self.closed = [], 0, False
        FakeSynth.made.append(self)

    def _note(self, *what):
        self.log.append(what + (self.frame,))

    def note_on(self, ch, note, vel):       self._note("on", ch, note, vel)
    def note_off(self, ch, note):           self._note("off", ch, note)
    def cc(self, ch, c, v):                 self._note("cc", ch, c, v)
    def program(self, ch, p):               self._note("pc", ch, p)
    def pitch_bend(self, ch, v):            self._note("bend", ch, v)
    def channel_pressure(self, ch, v):      self._note("press", ch, v)
    def key_pressure(self, ch, n, v):       self._note("keypress", ch, n, v)
    def sounds_off(self):                   self._note("sounds_off")
    def reset(self):                        self._note("reset")

    def render_into(self, out):
        out[:] = 0.5
        self.frame += len(out)
        self.log.append(("render", len(out)))

    def close(self):
        self.closed = True

    def messages(self):
        return [e for e in self.log if e[0] not in ("render",)]


@pytest.fixture
def synth():
    return FakeSynth()


@pytest.fixture(autouse=True)
def _made(monkeypatch):
    monkeypatch.setattr(FakeSynth, "made", [])


# ----------------------------------------------------------------------
# read_events
# ----------------------------------------------------------------------

def test_events_at_default_tempo(tmp_path):
    path = _mid(tmp_path / "a.mid", [(0, on(60)), (TPB, off(60)), (TPB, on(62)), (TPB * 2, off(62))])
    events, frames = read_events(path, SR)
    assert [(f, m.type) for f, m in events] == [(0, "note_on"), (Q, "note_off"),
                                                 (2 * Q, "note_on"), (4 * Q, "note_off")]
    assert frames == 4 * Q


def test_events_follow_the_tempo_map(tmp_path):
    path = _mid(tmp_path / "t.mid", [(0, tempo(60)), (0, on(60)), (TPB, off(60)),
                                     (0, tempo(240)), (TPB, on(61)), (TPB, off(61))])
    events, frames = read_events(path, SR)
    assert [f for f, _m in events] == [0, SR, SR + SR // 4, SR + SR // 2]
    assert frames == SR + SR // 2


def test_only_channel_messages_kept_tracks_merged(tmp_path):
    path = _mid(tmp_path / "m.mid",
                [(0, tempo(120)), (0, mido.MetaMessage("track_name", name="x")),
                 (0, mido.Message("sysex", data=[1, 2, 3]))],
                [(0, pc(5, ch=1)), (TPB, on(60, ch=1)), (TPB, off(60, ch=1))],
                [(TPB // 2, cc(7, 90, ch=2))])
    events, _frames = read_events(path, SR)
    assert [(f, m.type, m.channel) for f, m in events] == [
        (0, "program_change", 1), (Q // 2, "control_change", 2), (Q, "note_on", 1),
        (2 * Q, "note_off", 1)]


def test_type_0(tmp_path):
    path = _mid(tmp_path / "z.mid", [(0, on(60)), (TPB, off(60))], type_=0)
    events, frames = read_events(path, SR)
    assert len(events) == 2 and frames == Q


def test_type_2_refused(tmp_path):
    path = _mid(tmp_path / "two.mid", [(0, on(60)), (TPB, off(60))], [(0, on(61))], type_=2)
    with pytest.raises(MidiFileError, match="^fichier MIDI de type 2 non pris en charge$"):
        read_events(path, SR)


def test_unreadable_file(tmp_path, monkeypatch):
    bad = tmp_path / "bad.mid"
    bad.write_bytes(b"MThd pas du tout")
    with pytest.raises(MidiFileError, match="^fichier MIDI illisible : .+"):
        read_events(str(bad), SR)

    def raise_empty(path):
        raise OSError()
    monkeypatch.setattr(mido, "MidiFile", raise_empty)
    with pytest.raises(MidiFileError, match="^fichier MIDI illisible : OSError$"):
        read_events(str(bad), SR)


# ----------------------------------------------------------------------
# MidiSource (faux synthé)
# ----------------------------------------------------------------------

def _source(tmp_path, synth, events=None, **kw):
    path = _mid(tmp_path / "s.mid", events or [(0, on(60)), (TPB, off(60))])
    return MidiSource(path, synth, **kw)


def test_attributes_and_prepare(tmp_path, synth):
    s = _source(tmp_path, synth)
    assert (s.samplerate, s.frames, s.seekable, s.underruns, s.channels) == (SR, Q, True, 0, 2)
    assert s.position == 0 and not s.finished and synth.log == []
    s.prepare()
    assert synth.messages() == [("sounds_off", 0), ("reset", 0)]


def test_events_played_at_their_exact_frame(tmp_path, synth):
    s = _source(tmp_path, synth, [(0, on(60)), (TPB, off(60)), (TPB // 2, on(62)),
                                  (TPB // 2, off(62))])
    out, got = s.read(Q + Q // 4)
    assert got == Q + Q // 4 and np.all(out == 0.5)
    assert synth.messages() == [("on", 0, 60, 100, 0), ("off", 0, 60, Q)]
    s.read(Q)
    assert synth.messages()[2:] == [("on", 0, 62, 100, Q + Q // 2), ("off", 0, 62, 2 * Q)]
    assert s.position == 2 * Q == s.frames


def test_block_split_around_events(tmp_path, synth):
    s = _source(tmp_path, synth, [(0, on(60)), (TPB, off(60))])
    s.read(Q // 2)
    s.read(Q)                                       # l'événement tombe dans ce bloc
    renders = [e[1] for e in synth.log if e[0] == "render"]
    assert renders == [Q // 2, Q - Q // 2, Q // 2]
    assert synth.messages()[-1] == ("off", 0, 60, Q)


def test_all_messages_dispatched(tmp_path, synth):
    s = _source(tmp_path, synth, [
        (0, on(60, ch=3, vel=0)), (0, off(61, ch=3)), (0, cc(10, 20, ch=3)), (0, pc(7, ch=3)),
        (0, mido.Message("pitchwheel", pitch=-8192, channel=3)),
        (0, mido.Message("aftertouch", value=33, channel=3)),
        (0, mido.Message("polytouch", note=64, value=44, channel=3)), (TPB, off(60, ch=3))])
    s.read(10)
    assert synth.messages()[:7] == [("on", 3, 60, 0, 0), ("off", 3, 61, 0), ("cc", 3, 10, 20, 0),
                                    ("pc", 3, 7, 0), ("bend", 3, -8192, 0), ("press", 3, 33, 0),
                                    ("keypress", 3, 64, 44, 0)]


def test_tail_then_finished(tmp_path, synth):
    s = _source(tmp_path, synth)
    tail = int(TAIL_SECONDS * SR)
    out, got = s.read(Q + tail + 1000)
    assert got == Q + tail and np.all(out[:got] == 0.5) and not out[got:].any()
    assert s.finished and s.position == Q
    assert synth.messages()[-1] == ("off", 0, 60, Q)               # fin du fichier jouée
    out, got = s.read(100)
    assert got == 0 and not out.any()


def test_tail_length_given(tmp_path, synth):
    s = _source(tmp_path, synth, tail_seconds=0.1)
    assert s.read(Q + SR)[1] == Q + SR // 10


def test_out_array_given(tmp_path, synth):
    s = _source(tmp_path, synth)
    buf = np.zeros((300, 2), dtype=np.float32)
    out, got = s.read(200, buf)
    assert out is buf and np.all(buf[:200] == 0.5) and not buf[200:].any()


def test_loop_restarts_without_tail(tmp_path, synth):
    s = _source(tmp_path, synth, loop=True)
    out, got = s.read(2 * Q + 100)
    assert got == 2 * Q + 100 and not s.finished
    msgs = synth.messages()
    assert ("sounds_off", Q) in msgs and ("reset", Q) in msgs
    assert msgs.count(("on", 0, 60, 100, 0)) == 1
    assert ("on", 0, 60, 100, Q) in msgs and ("on", 0, 60, 100, 2 * Q) in msgs
    assert s.position == 100


def test_empty_file_never_loops_forever(tmp_path, synth):
    path = _mid(tmp_path / "e.mid", [(0, mido.MetaMessage("end_of_track"))])
    s = MidiSource(path, synth, loop=True, tail_seconds=0.01)
    assert s.frames == 0
    out, got = s.read(1000)
    assert got == SR // 100 and s.finished


def test_seek_chases_channel_state_not_notes(tmp_path, synth):
    s = _source(tmp_path, synth, [
        (0, pc(40)), (0, cc(0, 1)), (0, on(60)), (TPB // 2, mido.Message("pitchwheel", pitch=100)),
        (0, mido.Message("aftertouch", value=5)), (0, mido.Message("polytouch", note=60, value=9)),
        (TPB // 2, off(60)), (0, on(62)), (TPB, off(62))])
    assert s.seek(Q + 10)
    assert synth.messages() == [("sounds_off", 0), ("reset", 0), ("pc", 0, 40, 0),
                                ("cc", 0, 0, 1, 0), ("bend", 0, 100, 0), ("press", 0, 5, 0)]
    assert s.position == Q + 10
    synth.log.clear()
    s.read(Q)
    assert synth.messages()[0] == ("off", 0, 62, Q - 10)          # suivant : à son image


def test_seek_on_an_event_plays_it_on_read(tmp_path, synth):
    s = _source(tmp_path, synth, [(0, on(60)), (TPB, off(60)), (0, on(62)), (TPB, off(62))])
    s.seek(Q)
    assert ("off", 0, 60, 0) not in synth.messages()
    synth.log.clear()
    s.read(10)
    assert [m[:3] for m in synth.messages()] == [("off", 0, 60), ("on", 0, 62)]


def test_seek_bounded_rewind_and_closed(tmp_path, synth):
    s = _source(tmp_path, synth)
    assert s.seek(10 ** 9) and s.position == s.frames
    assert s.seek(-5) and s.position == 0
    s.read(1000)
    assert s.rewind() and s.position == 0
    s.close()
    n = len(synth.log)
    assert s.seek(10) is False
    out, got = s.read(50)
    assert got == 0 and not out.any() and len(synth.log) == n      # synthé pas touché


def test_after_finished_seek_plays_again(tmp_path, synth):
    s = _source(tmp_path, synth, tail_seconds=0.01)
    s.read(SR)
    assert s.finished
    s.seek(0)
    assert not s.finished and s.read(100)[1] == 100


def test_event_frames_are_rounded(tmp_path):
    # un tick à 120 BPM, 480 par noire : 44100 / 960 = 45,94 images → 46
    path = _mid(tmp_path / "r.mid", [(0, on(60)), (1, off(60))])
    events, frames = read_events(path, SR)
    assert [f for f, _m in events] == [0, 46] and frames == 46


def test_event_at_block_end_waits_for_next_block(tmp_path, synth):
    s = _source(tmp_path, synth, [(0, on(60)), (TPB, off(60)), (TPB, on(61))])
    s.read(Q)
    assert synth.messages() == [("on", 0, 60, 100, 0)]           # l'image Q est au bloc suivant
    s.read(1)
    assert synth.messages()[-1] == ("off", 0, 60, Q)


def test_event_one_frame_ahead_rendered_first(tmp_path, synth):
    s = _source(tmp_path, synth, [(0, on(60)), (1, off(60))])  # off à l'image 46
    s.seek(45)
    synth.frame = 0
    s.read(10)
    assert synth.messages()[-1] == ("off", 0, 60, 1)


def test_tail_end_zeroes_the_rest_of_a_given_array(tmp_path, synth):
    s = _source(tmp_path, synth, tail_seconds=0.01)
    buf = np.full((Q + SR, 2), 9.0, dtype=np.float32)
    out, got = s.read(Q + SR, buf)
    assert got == Q + SR // 100 and not buf[got:].any()
    buf[:] = 9.0
    assert s.read(10, buf)[1] == 0 and not buf[:10].any()


def test_seek_past_the_end_still_plays_the_tail(tmp_path, synth):
    s = _source(tmp_path, synth, tail_seconds=0.01)
    s.seek(10 ** 9)
    assert not s.finished and s.read(SR)[1] == SR // 100 and s.finished


def test_read_never_spins_without_progress(tmp_path, synth, monkeypatch):
    # garde de 22d2 : un tour qui ne peut plus avancer rend la main
    s = _source(tmp_path, synth, loop=True)
    monkeypatch.setattr(MidiSource, "_restart", lambda self: None)   # boucle cassée
    buf = np.full((2 * Q, 2), 9.0, dtype=np.float32)
    out, got = s.read(2 * Q, buf)
    assert got == Q and not buf[Q:].any()
    assert len(synth.log) < 10


# ----------------------------------------------------------------------
# Preview et MIDI
# ----------------------------------------------------------------------

@pytest.fixture
def midi(tmp_path):
    return _mid(tmp_path / "p.mid", [(0, on(60)), (TPB * 4, off(60))])


def _preview(soundfont="gm.sf2"):
    return Preview(SR, soundfont=soundfont, synth_factory=FakeSynth)


def test_midi_loaded_with_one_synth(tmp_path, midi):
    p = _preview()
    assert p.load(midi) and isinstance(p._stream, MidiSource)
    syn, = FakeSynth.made
    assert (syn.soundfont, syn.samplerate) == ("gm.sf2", SR)
    assert syn.messages() == [("sounds_off", 0), ("reset", 0)]          # préparé
    other = _mid(tmp_path / "o.MIDI", [(0, on(61)), (TPB, off(61))])
    assert p.load(other) and len(FakeSynth.made) == 1
    assert p.duration == pytest.approx(0.5) and p.name == "o.MIDI"
    p.close()
    assert syn.closed and p._synth is None


def test_midi_transport(midi):
    p = _preview()
    p.load(midi)
    assert p.status_text() == "Arrêt : p.mid, 0:00 / 0:02"
    p.play()
    y = p.render(SR)
    assert np.all(y == 0.5) and p.position == pytest.approx(1.0)
    assert p.forward() and p.position == pytest.approx(2.0)
    p.render(SR + 100)                                   # queue d'une seconde, puis fin
    assert p.ended and p.state == STOPPED
    p.play()
    assert p.position == 0.0 and p.state == PLAYING
    assert p.back() is False
    p.close()


def test_midi_loop_from_preview(midi):
    p = _preview()
    p.set_loop(True)
    p.load(midi)
    assert p._stream.loop
    p.play()
    p.render(3 * SR)
    assert p.state == PLAYING and p.position == pytest.approx(1.0)
    p.close()


def test_soundfont_changed_recreates_synth(tmp_path, midi):
    p = _preview("a.sf2")
    p.load(midi)
    first = FakeSynth.made[0]
    p.soundfont = "b.sf2"
    assert p.load(midi)
    assert first.closed and len(FakeSynth.made) == 2
    assert FakeSynth.made[1].soundfont == "b.sf2" and p._stream._synth is FakeSynth.made[1]
    p.close()


def test_soundfont_change_failing_drops_the_midi_only(tmp_path, midi):
    made = []

    def factory(soundfont, samplerate):
        if soundfont == "bad.sf2":
            raise FluidSynthUnavailable("soundfont illisible : bad.sf2")
        made.append(FakeSynth(soundfont, samplerate))
        return made[-1]
    p = Preview(SR, soundfont="a.sf2", synth_factory=factory)
    p.load(midi)
    p.play()
    p.soundfont = "bad.sf2"
    assert p.load(midi) is False
    assert p._stream is None and p.state == STOPPED and made[0].closed  # pas d'ancien synthé fermé joué
    wav = str(tmp_path / "a.wav")
    sf.write(wav, np.zeros((1000, 2)), SR)
    p.soundfont = "a.sf2"
    p.load(midi)
    p.load(wav)
    p.soundfont = "bad.sf2"
    assert p.load(midi) is False and p.name == "a.wav" and p.loaded   # l'audio reste
    p.close()


def test_midi_unavailable_keeps_previous(tmp_path, midi):
    wav = str(tmp_path / "a.wav")
    sf.write(wav, np.zeros((1000, 2)), SR)

    def broken(soundfont, samplerate):
        raise FluidSynthUnavailable("aucune soundfont")
    p = Preview(SR, soundfont=None, synth_factory=broken)
    assert p.load(wav)
    assert p.load(midi) is False
    assert p.error == "pré-écoute MIDI indisponible (aucune soundfont)"
    assert p.name == "a.wav" and p.loaded
    p.close()


def test_unreadable_midi_in_preview(tmp_path):
    bad = tmp_path / "x.mid"
    bad.write_bytes(b"rien")
    p = _preview()
    assert p.load(str(bad)) is False and p.error.startswith("fichier MIDI illisible : ")
    p.close()


def test_audio_after_midi_silences_the_synth(tmp_path, midi):
    wav = str(tmp_path / "a.wav")
    sf.write(wav, np.zeros((1000, 2)), SR)
    p = _preview()
    p.load(midi)
    syn = FakeSynth.made[0]
    syn.log.clear()
    p.load(wav)
    assert syn.messages() == [("sounds_off", 0)]
    p.close()


def test_unload_silences_the_synth(midi):
    p = _preview()
    p.load(midi)
    syn = FakeSynth.made[0]
    syn.log.clear()
    p.unload()
    assert syn.messages() == [("sounds_off", 0)] and not syn.closed
    p.close()
    assert syn.closed


def test_midi_extensions():
    assert core.MIDI_EXTENSIONS == (".mid", ".midi")


# ----------------------------------------------------------------------
# Vrai FluidSynth
# ----------------------------------------------------------------------

def _real_available():
    try:
        fluidsynth.load_library()
    except FluidSynthUnavailable:
        return False
    return find_soundfont() is not None


real = pytest.mark.skipif(not _real_available(), reason="libfluidsynth ou soundfont GM absente")


def test_find_soundfont(tmp_path):
    a, b = tmp_path / "a.sf2", tmp_path / "b.sf2"
    b.write_bytes(b"x")
    assert find_soundfont((str(a), None, str(b))) == str(b)
    assert find_soundfont((str(a),)) is None
    assert fluidsynth.SOUNDFONT_CANDIDATES[0] == "/usr/share/sounds/sf2/FluidR3_GM.sf2"


def test_library_not_found(monkeypatch):
    monkeypatch.setattr(fluidsynth, "_lib", None)
    monkeypatch.setattr(fluidsynth.ctypes.util, "find_library", lambda name: None)

    def no_lib(name):
        raise OSError("absente")
    monkeypatch.setattr(fluidsynth.ctypes, "CDLL", no_lib)
    with pytest.raises(FluidSynthUnavailable, match="^libfluidsynth introuvable$"):
        fluidsynth.load_library()


@real
def test_library_loaded_once():
    assert fluidsynth.load_library() is fluidsynth.load_library()


@real
def test_synth_soundfont_refused(tmp_path):
    with pytest.raises(FluidSynthUnavailable, match="^aucune soundfont$"):
        Synth(None)
    with pytest.raises(FluidSynthUnavailable, match="^soundfont introuvable : /nulle/part.sf2$"):
        Synth("/nulle/part.sf2")
    bad = tmp_path / "bad.sf2"
    bad.write_bytes(b"pas une soundfont")
    with pytest.raises(FluidSynthUnavailable, match="^soundfont illisible : "):
        Synth(str(bad))


@real
def test_real_synth_plays_and_stops():
    s = Synth(find_soundfont(), SR)
    try:
        assert s.samplerate == SR and fluidsynth.GAIN == 0.8
        out = np.zeros((4410, 2), dtype=np.float32)
        s.render_into(out)
        assert np.abs(out).max() < 1e-6                  # au repos : bruit infime seul
        s.program(0, 0)
        s.note_on(0, 60, 100)
        s.render_into(out)
        assert np.abs(out).max() > 0.01
        assert not np.array_equal(out[:, 0], np.zeros(4410))
        playing = np.abs(out).max()
        s.sounds_off()                                   # voix coupées ; la réverbération s'éteint
        s.render_into(out)
        assert np.abs(out).max() < playing
        for _ in range(10):                              # une seconde
            s.render_into(out)
        assert np.abs(out).max() < 1e-3
        s.note_on(0, 60, 100)
        s.note_on(0, 60, 0)                              # vélocité 0 : arrêt
        for _ in range(30):
            s.render_into(out)
        assert np.abs(out).max() < 1e-2
        s.render_into(out[:0])                           # bloc vide : rien
        s.close()
        s = Synth(find_soundfont(), SR)
        for ch in (0, 5, 15):                            # sounds_off : les 16 canaux
            s.note_on(ch, 60, 100)
        s.render_into(out)
        assert np.abs(out[:, 1]).max() > 0.01            # voie droite rendue aussi
        assert not np.array_equal(out[:, 0], out[:, 1])
        s.sounds_off()
        for _ in range(11):
            s.render_into(out)
        assert np.abs(out).max() < 1e-3
        for call in (lambda: s.cc(0, 7, 100), lambda: s.pitch_bend(0, 8191),
                     lambda: s.channel_pressure(0, 10), lambda: s.key_pressure(0, 60, 10),
                     lambda: s.note_off(0, 60), s.reset):
            call()
    finally:
        s.close()
        s.close()


def _note_with(bend=None):
    s = Synth(find_soundfont(), SR)
    try:
        if bend is not None:
            s.pitch_bend(0, bend)
        s.note_on(0, 69, 100)
        out = np.zeros((8820, 2), dtype=np.float32)
        s.render_into(out)
        return out
    finally:
        s.close()


@real
def test_real_pitch_bend_centre_is_zero():
    plain = _note_with()
    assert np.allclose(_note_with(0), plain, atol=1e-6)     # 0 = au centre (mido)
    assert not np.allclose(_note_with(-8192), plain, atol=1e-3)


@real
def test_real_preview_of_a_midi_file(tmp_path):
    path = _mid(tmp_path / "r.mid", [(0, pc(0)), (0, on(60)), (TPB, off(60))])
    p = Preview(SR, soundfont=find_soundfont())
    try:
        assert p.load(path)
        p.play()
        y = np.concatenate([p.render(512) for _ in range(40)])
        assert np.abs(y).max() > 0.01
    finally:
        p.close()


# ----------------------------------------------------------------------
# Démonstration
# ----------------------------------------------------------------------

class FakeOut:
    def __init__(self, render, samplerate, device=None):
        self.render = render

    def start(self):
        pass

    def stop(self):
        pass


def test_demo_soundfont_given_or_found(monkeypatch, midi):
    seen = []
    real_preview = demo.Preview

    def spy(samplerate, soundfont):
        seen.append(soundfont)
        return real_preview(samplerate, soundfont=soundfont, synth_factory=FakeSynth)
    monkeypatch.setattr(demo, "Preview", spy)
    monkeypatch.setattr(demo, "find_soundfont", lambda: "/sys/gm.sf2")
    assert demo.main([midi, "--soundfont", "mon.sf2"], inp=io.StringIO("q\n"),
                     out=io.StringIO(), output_factory=FakeOut) == 0
    assert demo.main([midi], inp=io.StringIO("q\n"), out=io.StringIO(),
                     output_factory=FakeOut) == 0
    assert seen == ["mon.sf2", "/sys/gm.sf2"]


def test_demo_midi_unavailable(monkeypatch, midi):
    monkeypatch.setattr(demo, "find_soundfont", lambda: None)
    out = io.StringIO()
    assert demo.main([midi], inp=io.StringIO(""), out=out, output_factory=FakeOut) == 1
    assert out.getvalue() == "Fichier illisible : pré-écoute MIDI indisponible (aucune soundfont)\n"


class Tty(io.StringIO):
    def isatty(self):
        return True


def test_demo_prompt(tmp_path):
    wav = str(tmp_path / "a.wav")
    sf.write(wav, np.zeros((SR * 3, 2)), SR)
    out = io.StringIO()
    demo.main([wav], inp=Tty("\nq\n"), out=out, output_factory=FakeOut)
    text = out.getvalue()
    assert demo.PROMPT == "-> "
    assert text.endswith("Lecture : a.wav, 0:00 / 0:03\n-> Pause : a.wav, 0:00 / 0:03\n-> ")
    out = io.StringIO()
    demo.main([wav], inp=io.StringIO("\nq\n"), out=out, output_factory=FakeOut)
    assert "->" not in out.getvalue()                     # pas un terminal : sans prompt
    out = io.StringIO()
    demo.main([wav], inp=io.StringIO("q\n"), out=out, output_factory=FakeOut, prompt="> ")
    assert out.getvalue().endswith("0:03\n> ")
