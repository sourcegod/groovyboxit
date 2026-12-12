#python3
"""
    File: tests/test_media_insert.py
    Insertion de medias, données (Phase 9 étape 21e1, tests de 21d1 ;
    docs/DESIGN.md § Phase 9 étape 21a1 M5 à M12, Avancement 21d1) :
    - midi_import.read_midi_media / read_midi_file : noires exactes (PPQ
      impair, triolets), tempos (départ en 0, défaut 120), entête avant la
      première note (le dernier l'emporte), notes triées et non fermées,
      fin du fichier, signature et changements, pistes par canal, type 0,
      fusion au-delà de 16, type 2 refusé ;
    - audio_takes.import_media : copie WAV (données, fréquence, canaux,
      sous-types gardés ou PCM_24), noms numérotés, dossier des fichiers
      audios, par blocs, source illisible, écriture ratée sans reste ;
    - media_insert : merge_tempos ; plan_insert (piste courante ou
      nouvelles pistes, séparés ou bout à bout, types mêlés, entête, CC7 /
      CC10, canal, notes arrondies, durées au tempo final, tempos du
      fichier, longueur et coupure, signatures, pattern intact) ;
      apply_plan.
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import os
from fractions import Fraction

import mido
import numpy as np
import pytest
import soundfile as sf

import media_insert
from audio import audio_takes
from media_insert import AudioMedia, apply_plan, merge_tempos, plan_insert
from midi.midi_import import MidiMedia, read_midi_file, read_midi_media
from pattern import (Pattern, ETYPE_AUDIO, ETYPE_BEND, ETYPE_CC, ETYPE_PATCH, ETYPE_PGM,
                     TRACK_AUDIO, TRACK_MIDI)

PPQ = 480


# ----------------------------------------------------------------------
# Fichiers MIDI construits avec mido
# ----------------------------------------------------------------------

def _track(events, name=None, end=None):
    track = mido.MidiTrack()
    if name is not None:
        track.append(mido.MetaMessage("track_name", name=name, time=0))
    now = 0
    for at, msg in sorted(events, key=lambda e: e[0]):
        track.append(msg.copy(time=at - now))
        now = at
    track.append(mido.MetaMessage("end_of_track", time=max(0, (end or now) - now)))
    return track


def _mid(*tracks, type=1, ppq=PPQ):
    mid = mido.MidiFile(type=type, ticks_per_beat=ppq)
    mid.tracks.extend(tracks)
    return mid


def _note(start, stop, note=60, vel=100, ch=0):
    return [(start, mido.Message("note_on", channel=ch, note=note, velocity=vel)),
            (stop, mido.Message("note_off", channel=ch, note=note, velocity=0))]


def _cc(tick, control, value, ch=0):
    return (tick, mido.Message("control_change", channel=ch, control=control, value=value))


def _pgm(tick, program, ch=0):
    return (tick, mido.Message("program_change", channel=ch, program=program))


def _bend(tick, value, ch=0):
    return (tick, mido.Message("pitchwheel", channel=ch, pitch=value))


def _tempo(tick, bpm):
    return (tick, mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm)))


def _sig(tick, num, den):
    return (tick, mido.MetaMessage("time_signature", numerator=num, denominator=den))


def _media(*tracks, name="fichier", **kw):
    return read_midi_media(_mid(*tracks, **kw), name=name)


def _f(*quarters):
    return tuple(Fraction(q) for q in quarters)


# ----------------------------------------------------------------------
# read_midi_media
# ----------------------------------------------------------------------

def test_read_type_2_refused():
    with pytest.raises(ValueError):
        read_midi_media(mido.MidiFile(type=2))


def test_read_notes_in_exact_quarters():
    m = _media(_track(_note(0, 480, 60, 90) + _note(480, 2400, 64, 80)), ppq=480)
    assert isinstance(m, MidiMedia) and m.kind == "midi" and m.name == "fichier"
    assert m.tracks[0].notes == [(0, 1, 60, 90), (1, 5, 64, 80)]
    assert all(isinstance(x, Fraction) for n in m.tracks[0].notes for x in n[:2])


def test_read_odd_ppq_and_triplets_stay_exact():
    m = _media(_track(_note(32, 64)), ppq=96)              # croche de triolet
    assert m.tracks[0].notes == [(Fraction(1, 3), Fraction(2, 3), 60, 100)]


def test_read_notes_sorted_and_unclosed_closed_at_end_of_track():
    ev = _note(960, 1440, 62) + [(0, mido.Message("note_on", note=60, velocity=70))]
    m = _media(_track(ev, end=1920))
    assert m.tracks[0].notes == [(0, 4, 60, 70), (2, 3, 62, 100)]


def test_read_end_of_file_after_last_note():
    m = _media(_track(_note(0, 480), end=3840))
    assert m.end == 8
    assert _media(_track(_note(0, 720))).end == Fraction(3, 2)


def test_read_tempos_start_and_changes():
    m = _media(_track([_tempo(0, 90), _tempo(960, 140)] + _note(0, 480)))
    assert m.tempos == [(0, 90), (2, 140)]
    assert _media(_track(_note(0, 480))).tempos == [(0, 120)]
    m2 = _media(_track([_tempo(480, 100)] + _note(0, 480)))
    assert m2.tempos == [(0, 120), (1, 100)]


def test_read_header_before_first_note_last_wins():
    ev = [_pgm(0, 5), _pgm(0, 7), _cc(0, 0, 1), _cc(0, 32, 2), _cc(0, 7, 100),
          _cc(0, 10, 20)] + _note(480, 960) + [_cc(960, 7, 50), _pgm(960, 9), _bend(720, 300),
                                               _cc(600, 1, 64)]
    t = _media(_track(ev)).tracks[0]
    assert {k: (m.type, getattr(m, "program", getattr(m, "value", None)))
            for k, m in t.header.items()} == {
        ("pgm", None): ("program_change", 7), ("cc", 0): ("control_change", 1),
        ("cc", 32): ("control_change", 2), ("cc", 7): ("control_change", 100),
        ("cc", 10): ("control_change", 20)}
    assert [(q, m.type) for q, m in t.others] == [
        (Fraction(5, 4), "control_change"), (Fraction(3, 2), "pitchwheel"),
        (2, "control_change"), (2, "program_change")]


def test_read_header_on_a_track_without_notes():
    t = _media(_track([_pgm(960, 3), _cc(1920, 7, 64)])).tracks[0]
    assert set(t.header) == {("pgm", None), ("cc", 7)} and t.others == [] and t.notes == []


def test_read_signature_and_changes():
    m = _media(_track([_sig(0, 3, 4), _sig(1440, 6, 8), _sig(2880, 6, 8)] + _note(0, 480)))
    assert m.signature == (3, 4) and m.report.signature_changes == 1
    assert m.report.time_signature == (3, 4)
    assert _media(_track(_note(0, 480))).signature == (4, 4)


def test_read_tracks_by_channel_and_names():
    t1 = _track(_note(0, 480, ch=0) + _note(0, 480, ch=9), name="Piano")
    t2 = _track(_note(0, 480, ch=1), name="Basse")
    m = _media(t1, t2)
    assert [(t.channel, t.name) for t in m.tracks] == [(0, "Piano"), (9, "Piano"), (1, "Basse")]
    assert m.report.num_tracks == 3 and m.report.track_names == ["Piano", "Piano", "Basse"]


def test_read_type_0_has_no_track_names():
    m = _media(_track(_note(0, 480, ch=0) + _note(0, 480, ch=2), name="Morceau"), type=0)
    assert [t.name for t in m.tracks] == ["", ""]


def test_read_more_than_16_tracks_merged_by_channel():
    tracks = [_track(_note(0, 480, ch=i % 4), name=f"T{i}") for i in range(20)]
    m = _media(*tracks)
    assert m.report.merged and len(m.tracks) == 4
    assert len(m.tracks[0].notes) == 5


def test_read_midi_file_name_from_path(tmp_path):
    path = tmp_path / "ma basse.mid"
    _mid(_track(_note(0, 480))).save(str(path))
    m = read_midi_file(str(path))
    assert m.name == "ma basse" and m.tracks[0].notes == [(0, 1, 60, 100)]


# ----------------------------------------------------------------------
# audio_takes.import_media
# ----------------------------------------------------------------------

def _wav(path, frames=1000, channels=2, sr=44100, subtype="PCM_16", fmt=None):
    rng = np.random.default_rng(1)
    data = (rng.uniform(-0.5, 0.5, (frames, channels))).astype(np.float32)
    sf.write(str(path), data, sr, subtype=subtype, format=fmt)
    return data


def test_import_media_copies_into_audios(tmp_path):
    src = tmp_path / "src" / "voix.flac"
    src.parent.mkdir()
    _wav(src, frames=3000, channels=1, sr=48000, subtype="PCM_24", fmt="FLAC")
    proj = tmp_path / "p" / "chanson.gvp"
    path, rel, frames, sr = audio_takes.import_media(str(src), str(proj))
    assert path == str(tmp_path / "p" / "Audios" / "voix.wav") and rel == "Audios/voix.wav"
    assert (frames, sr) == (3000, 48000)
    info = sf.info(path)
    assert (info.format, info.subtype, info.channels, info.frames, info.samplerate) == \
        ("WAV", "PCM_24", 1, 3000, 48000)
    a, _ = sf.read(str(src), dtype="int32")
    b, _ = sf.read(path, dtype="int32")
    assert np.array_equal(a, b)                         # sans perte


@pytest.mark.parametrize("subtype", ["PCM_16", "PCM_24", "PCM_32", "FLOAT", "PCM_U8"])
def test_import_media_keeps_wav_subtypes(tmp_path, subtype):
    src = tmp_path / "a.wav"
    _wav(src, subtype=subtype)
    path, _rel, _n, _sr = audio_takes.import_media(str(src), str(tmp_path / "p" / "x.gvp"))
    assert sf.info(path).subtype == subtype
    a, _ = sf.read(str(src), dtype="float64")
    b, _ = sf.read(path, dtype="float64")
    assert np.array_equal(a, b)


def test_import_media_double_kept(tmp_path):
    src = tmp_path / "a.wav"
    _wav(src, subtype="DOUBLE")
    path = audio_takes.import_media(str(src), str(tmp_path / "x.gvp"))[0]
    assert sf.info(path).subtype == "DOUBLE"


@pytest.mark.parametrize("fmt,subtype,ext", [("OGG", "VORBIS", "ogg"),
                                              ("FLAC", "PCM_16", "flac")])
def test_import_media_other_formats(tmp_path, fmt, subtype, ext):
    src = tmp_path / f"a.{ext}"
    _wav(src, frames=4000, fmt=fmt, subtype=subtype)
    path, rel, frames, sr = audio_takes.import_media(str(src), str(tmp_path / "x.gvp"))
    info = sf.info(path)
    assert rel == "Audios/a.wav" and info.format == "WAV"
    assert info.subtype == ("PCM_24" if subtype == "VORBIS" else "PCM_16")
    assert frames == info.frames and sr == 44100


def test_import_media_mp3(tmp_path):
    if "MP3" not in sf.available_formats():
        pytest.skip("libsndfile sans MP3")
    src = tmp_path / "a.mp3"
    _wav(src, frames=20000, fmt="MP3", subtype="MPEG_LAYER_III")
    path, _rel, frames, _sr = audio_takes.import_media(str(src), str(tmp_path / "x.gvp"))
    info = sf.info(path)
    assert info.subtype == "PCM_24" and info.frames == frames > 0


def test_import_media_names_numbered(tmp_path):
    src = tmp_path / "kick.wav"
    _wav(src)
    proj = str(tmp_path / "x.gvp")
    rels = [audio_takes.import_media(str(src), proj)[1] for _ in range(3)]
    assert rels == ["Audios/kick.wav", "Audios/kick_2.wav", "Audios/kick_3.wav"]


def test_media_wav_name(tmp_path):
    assert audio_takes.media_wav_name(str(tmp_path), "/a/b/son.final.mp3") == \
        str(tmp_path / "son.final.wav")
    assert audio_takes.media_wav_name(str(tmp_path), "/a/.wav") == str(tmp_path / ".wav.wav")
    (tmp_path / "x.wav").touch()
    (tmp_path / "x_2.wav").touch()
    assert audio_takes.media_wav_name(str(tmp_path), "x.ogg") == str(tmp_path / "x_3.wav")


def test_import_media_into_given_audio_dir(tmp_path):
    src = tmp_path / "a.wav"
    _wav(src)
    path, rel, _n, _sr = audio_takes.import_media(str(src), str(tmp_path / "p" / "x.gvp"),
                                                 audio_dir="Sons")
    assert path == str(tmp_path / "p" / "Sons" / "a.wav") and rel == "Sons/a.wav"


def test_import_media_in_blocks(tmp_path, monkeypatch):
    monkeypatch.setattr(audio_takes, "COPY_BLOCK", 7)
    src = tmp_path / "a.wav"
    _wav(src, frames=100, subtype="FLOAT")
    path, _rel, frames, _sr = audio_takes.import_media(str(src), str(tmp_path / "x.gvp"))
    a, _ = sf.read(str(src))
    b, _ = sf.read(path)
    assert frames == 100 and np.array_equal(a, b)


def test_import_media_unreadable_source(tmp_path):
    src = tmp_path / "faux.wav"
    src.write_bytes(b"pas du son")
    with pytest.raises((RuntimeError, OSError, sf.LibsndfileError)):
        audio_takes.import_media(str(src), str(tmp_path / "x.gvp"))
    assert not (tmp_path / "Audios" / "faux.wav").exists()


def test_import_media_failed_write_leaves_nothing(tmp_path, monkeypatch):
    src = tmp_path / "a.wav"
    _wav(src, frames=50)

    def boom(self, data):
        raise OSError("disque plein")

    monkeypatch.setattr(sf.SoundFile, "write", boom)
    with pytest.raises(OSError):
        audio_takes.import_media(str(src), str(tmp_path / "x.gvp"))
    assert os.listdir(tmp_path / "Audios") == []


# ----------------------------------------------------------------------
# merge_tempos
# ----------------------------------------------------------------------

def test_merge_tempos_in_the_middle_restores_after():
    assert merge_tempos(120, [], 16, 32, [(0, 90), (8, 100)]) == \
        (120, [(16, 90), (24, 100), (32, 120)])


def test_merge_tempos_at_start_sets_the_start_tempo():
    assert merge_tempos(120, [], 0, 16, [(0, 90)]) == (90, [(16, 120)])


def test_merge_tempos_replaces_changes_inside_and_restores_the_right_one():
    start, changes = merge_tempos(120, [(8, 100), (20, 130), (40, 80)], 16, 32, [(0, 90)])
    assert (start, changes) == (120, [(8, 100), (16, 90), (32, 130), (40, 80)])


def test_merge_tempos_change_at_end_kept_without_duplicate():
    assert merge_tempos(120, [(32, 150)], 16, 32, [(0, 90)]) == (120, [(16, 90), (32, 150)])


def test_merge_tempos_ignores_file_tempos_past_the_end_and_equal_tempos():
    assert merge_tempos(120, [], 16, 32, [(0, 120), (16, 60), (20, 70)]) == (120, [])


# ----------------------------------------------------------------------
# plan_insert / apply_plan
# ----------------------------------------------------------------------

def _pattern(bars=1, steps=16, bpm=120):
    pat = Pattern()
    pat._num_bars, pat._num_steps, pat._bpm = bars, steps, bpm
    return pat


def _audio(name="voix", seconds=1.0, sr=1000):
    return AudioMedia(name, f"Audios/{name}.wav", int(seconds * sr), sr)


def _bass(ch=2, name="Basse"):
    """Une piste : entête PGM 33 + CC7 127 + CC10 64, deux notes, un CC."""
    ev = [_pgm(0, 33, ch), _cc(0, 7, 127, ch), _cc(0, 10, 64, ch)] + \
         _note(0, 480, 40, 100, ch) + _note(480, 2400, 43, 90, ch) + [_cc(720, 1, 64, ch)]
    return _media(_track(ev, name=name), name="basse")


def _two_tracks():
    return _media(_track(_note(0, 960, 60, ch=0), name="Piano"),
                  _track(_note(0, 960, 36, ch=9), name="Batterie"), name="duo")


def _times(lane, etype=None):
    return [ev.time for ev in lane.events if etype is None or ev.etype == etype]


def test_audio_media_seconds():
    assert AudioMedia("a", "f", 22050, 44100).seconds() == 0.5
    assert AudioMedia("a", "f", 100, 0).seconds() == 0.0


def test_plan_leaves_the_pattern_unchanged():
    pat = _pattern()
    before = pat.to_dict()
    plan_insert(pat, [_bass(), _audio()], 8, on_current=True, current_kind=TRACK_MIDI,
                with_tempo=True)
    assert pat.to_dict() == before


def test_empty_media_list():
    plan = plan_insert(_pattern(), [], 4, on_current=True, current_kind=TRACK_MIDI)
    assert plan.current is None and plan.new_lanes == [] and plan.is_empty()
    assert plan.num_bars == 1 and not plan.lengthened


def test_audio_on_current_audio_track():
    plan = plan_insert(_pattern(), [_audio()], 4, on_current=True, current_kind=TRACK_AUDIO)
    assert plan.new_lanes == [] and plan.current.current
    (ev,) = plan.current.events
    assert ev.etype == ETYPE_AUDIO and ev.time == 4
    assert ev.payload == {"file": "Audios/voix.wav", "gain": 1.0, "length": 1000}
    assert not plan.is_empty()


def test_audio_enter_on_midi_track_goes_to_a_new_track():
    plan = plan_insert(_pattern(), [_audio("chœur")], 4, on_current=True,
                       current_kind=TRACK_MIDI)
    assert plan.current is None
    (lane,) = plan.new_lanes
    assert (lane.kind, lane.name, lane.current) == (TRACK_AUDIO, "chœur", False)


def test_action_puts_audio_on_a_new_track_even_on_audio_track():
    plan = plan_insert(_pattern(), [_audio()], 0, on_current=False, current_kind=TRACK_AUDIO)
    assert plan.current is None and len(plan.new_lanes) == 1


def test_fractional_position_kept_for_clips_and_events():
    plan = plan_insert(_pattern(), [_audio()], 2.5, on_current=True, current_kind=TRACK_AUDIO)
    assert plan.current.events[0].time == 2.5


def test_midi_on_current_midi_track_merged():
    plan = plan_insert(_pattern(), [_two_tracks()], 4, on_current=True,
                       current_kind=TRACK_MIDI, current_channel=5)
    assert plan.new_lanes == []
    lane = plan.current
    assert [(ev.time, ev.payload["note"], ev.channel) for ev in lane.events] == \
        [(4, 60, 5), (4, 36, 5)]


def test_midi_on_current_header_at_position_and_mix_ignored():
    plan = plan_insert(_pattern(), [_bass()], 8, on_current=True, current_kind=TRACK_MIDI,
                       current_channel=3)
    lane = plan.current
    pgm = [ev for ev in lane.events if ev.etype == ETYPE_PGM]
    assert [(ev.time, ev.channel, ev.payload) for ev in pgm] == [(8, 3, {"program": 33})]
    assert not any(ev.etype == ETYPE_CC and ev.payload["cc_num"] in (7, 10)
                   for ev in lane.events)
    assert plan.mix_ignored == 2 and lane.volume is None and lane.pan is None


def test_midi_events_times_and_durations():
    plan = plan_insert(_pattern(steps=16), [_bass()], 8, on_current=True,
                       current_kind=TRACK_MIDI)
    lane = plan.current
    notes = [(ev.time, ev.dur, ev.payload) for ev in lane.events if ev.etype == ETYPE_PATCH]
    # 120 BPM, 4 pas par noire : une noire = 500 ms
    assert notes == [(8, 500, {"note": 40, "vel": 100}), (12, 2000, {"note": 43, "vel": 90})]
    cc = [ev for ev in lane.events if ev.etype == ETYPE_CC]
    assert [(ev.time, ev.payload) for ev in cc] == [(14, {"cc_num": 1, "value": 64})]
    assert _times(lane) == sorted(_times(lane))


def test_midi_events_in_another_resolution_and_float_times():
    pat = _pattern(steps=32)                            # 8 pas par noire
    m = _media(_track(_note(240, 480) + [_bend(120, 100)]))
    plan = plan_insert(pat, [m], 1, on_current=True, current_kind=TRACK_MIDI)
    lane = plan.current
    assert _times(lane, ETYPE_PATCH) == [5] and _times(lane, ETYPE_BEND) == [3]
    m2 = _media(_track(_note(0, 480) + [_bend(100, 1)]))
    lane2 = plan_insert(_pattern(), [m2], 0.5, on_current=True,
                        current_kind=TRACK_MIDI).current
    bend = [ev.time for ev in lane2.events if ev.etype == ETYPE_BEND][0]
    assert bend == pytest.approx(0.5 + 100 / 480 * 4) and isinstance(bend, float)


def test_notes_rounded_to_the_step_and_counted():
    m = _media(_track(_note(100, 480) + _note(480, 960)))  # 100 ticks : 0,83 pas
    plan = plan_insert(_pattern(), [m], 0, on_current=True, current_kind=TRACK_MIDI)
    assert _times(plan.current, ETYPE_PATCH) == [1, 4] and plan.moved_notes == 1
    plan2 = plan_insert(_pattern(), [m], 0.5, on_current=True, current_kind=TRACK_MIDI)
    assert plan2.moved_notes == 2


def test_midi_on_new_tracks_one_per_file_track():
    plan = plan_insert(_pattern(), [_two_tracks(), _bass()], 0, on_current=False,
                       current_kind=TRACK_MIDI)
    assert plan.current is None
    assert [(lane.kind, lane.name, lane.channel) for lane in plan.new_lanes] == \
        [(TRACK_MIDI, "Piano", 0), (TRACK_MIDI, "Batterie", 9), (TRACK_MIDI, "Basse", 2)]
    bass = plan.new_lanes[2]
    assert (bass.volume, bass.pan) == (100, 0)
    assert all(ev.channel == 2 for ev in bass.events)
    assert plan.mix_ignored == 0


def test_new_track_named_after_the_file_without_track_name():
    m = _media(_track(_note(0, 480)), name="ma boucle")
    plan = plan_insert(_pattern(), [m], 0, on_current=False, current_kind=TRACK_MIDI)
    assert plan.new_lanes[0].name == "ma boucle"


def test_header_pan_and_volume_conversion():
    m = _media(_track([_cc(0, 7, 0), _cc(0, 10, 0)] + _note(0, 480)))
    lane = plan_insert(_pattern(), [m], 0, on_current=False,
                       current_kind=TRACK_AUDIO).new_lanes[0]
    assert (lane.volume, lane.pan) == (0, -100)
    m2 = _media(_track([_cc(0, 10, 127)] + _note(0, 480)))
    assert plan_insert(_pattern(), [m2], 0, on_current=False,
                       current_kind=TRACK_MIDI).new_lanes[0].pan == 100


def test_separate_first_on_current_others_on_new_tracks():
    plan = plan_insert(_pattern(), [_audio("a"), _audio("b"), _bass()], 4, on_current=True,
                       current_kind=TRACK_AUDIO, separate=True)
    assert _times(plan.current) == [4]
    assert [(lane.kind, lane.name) for lane in plan.new_lanes] == \
        [(TRACK_AUDIO, "b"), (TRACK_MIDI, "Basse")]
    assert _times(plan.new_lanes[0]) == [4]
    assert min(_times(plan.new_lanes[1])) == 4


def test_separate_first_of_other_kind_all_on_new_tracks():
    plan = plan_insert(_pattern(), [_bass(), _audio("a")], 0, on_current=True,
                       current_kind=TRACK_AUDIO, separate=True)
    assert plan.current is None and [lane.kind for lane in plan.new_lanes] == \
        [TRACK_MIDI, TRACK_AUDIO]


def test_chain_audio_end_to_end_on_current():
    # 120 BPM, 4 pas par noire : 8 pas par seconde
    plan = plan_insert(_pattern(bars=4), [_audio("a", 1.0), _audio("b", 0.5), _audio("c")], 2,
                       on_current=True, current_kind=TRACK_AUDIO, separate=False)
    assert plan.new_lanes == [] and _times(plan.current) == [2, 10, 14]


def test_chain_audio_on_one_new_track():
    plan = plan_insert(_pattern(bars=4), [_audio("a"), _audio("b")], 0, on_current=False,
                       current_kind=TRACK_AUDIO, separate=False)
    (lane,) = plan.new_lanes
    assert lane.name == "a" and _times(lane) == [0, 8]


def test_chain_midi_files_one_after_the_other():
    m1 = _media(_track(_note(0, 480)), name="un")         # 1 noire
    m2 = _media(_track(_note(0, 480, 62)), name="deux")
    plan = plan_insert(_pattern(), [m1, m2], 4, on_current=True, current_kind=TRACK_MIDI,
                       separate=False)
    assert _times(plan.current, ETYPE_PATCH) == [4, 8]


def test_chain_midi_new_tracks_by_index_and_header_of_the_first():
    m1 = _two_tracks()                                   # 2 noires, 2 pistes
    m2 = _media(_track([_pgm(0, 99)] + _note(0, 480, 70)),
                _track(_note(0, 480, 38, ch=9)), _track(_note(0, 480, 50, ch=4), name="Cor"),
                name="trio")
    plan = plan_insert(_pattern(bars=2), [m1, m2], 0, on_current=False,
                       current_kind=TRACK_MIDI, separate=False)
    assert [lane.name for lane in plan.new_lanes] == ["Piano", "Batterie", "Cor"]
    piano, drums, horn = plan.new_lanes
    assert [(ev.time, ev.payload.get("note")) for ev in piano.events] == [(0, 60), (8, 70)]
    assert not any(ev.etype == ETYPE_PGM for ev in piano.events)   # entête du 2ᵉ : non reprise
    assert _times(drums) == [0, 8] and _times(horn) == [8]
    assert all(ev.channel == 0 for ev in piano.events)


def test_chain_mixed_kinds_each_from_the_position():
    plan = plan_insert(_pattern(bars=4), [_audio("a"), _bass(), _audio("b")], 4,
                       on_current=False, current_kind=TRACK_MIDI, separate=False)
    audio, midi = plan.new_lanes
    assert audio.kind == TRACK_AUDIO and _times(audio) == [4, 12]
    assert midi.kind == TRACK_MIDI and min(_times(midi)) == 4


def test_no_tempo_inserted_by_default():
    m = _media(_track([_tempo(0, 60)] + _note(0, 480)))
    plan = plan_insert(_pattern(), [m], 0, on_current=True, current_kind=TRACK_MIDI)
    assert not plan.tempo_inserted and plan.start_bpm is None and plan.tempo_changes is None
    assert plan.current.events[0].dur == 500            # tempo du pattern


def test_tempo_inserted_and_durations_at_the_final_tempo():
    m = _media(_track([_tempo(0, 60), _tempo(480, 240)] + _note(0, 480) + _note(480, 960)))
    plan = plan_insert(_pattern(bars=2), [m], 8, on_current=True, current_kind=TRACK_MIDI,
                       with_tempo=True)
    assert plan.tempo_inserted
    assert (plan.start_bpm, plan.tempo_changes) == (120, [(8.0, 60), (12.0, 240), (16.0, 120)])
    assert [ev.dur for ev in plan.current.events] == [1000, 250]


def test_tempo_at_position_zero_changes_the_start():
    m = _media(_track([_tempo(0, 90)] + _note(0, 1920)))
    plan = plan_insert(_pattern(), [m], 0, on_current=True, current_kind=TRACK_MIDI,
                       with_tempo=True)
    assert plan.start_bpm == 90 and plan.tempo_changes == [(16.0, 120)]


def test_tempo_separate_first_midi_only():
    m1 = _media(_track([_tempo(0, 90)] + _note(0, 960)))
    m2 = _media(_track([_tempo(0, 60)] + _note(0, 1920)))
    plan = plan_insert(_pattern(), [m1, m2], 4, on_current=False, current_kind=TRACK_MIDI,
                       separate=True, with_tempo=True)
    assert plan.tempo_changes == [(4.0, 90), (12.0, 120)]


def test_tempo_chain_each_file_at_its_place():
    m1 = _media(_track([_tempo(0, 90)] + _note(0, 480)))
    m2 = _media(_track([_tempo(0, 60)] + _note(0, 480)))
    plan = plan_insert(_pattern(), [m1, m2], 0, on_current=True, current_kind=TRACK_MIDI,
                       separate=False, with_tempo=True)
    assert (plan.start_bpm, plan.tempo_changes) == (90, [(4.0, 60), (8.0, 120)])
    assert [ev.dur for ev in plan.current.events] == [667, 1000]


def test_tempo_ignored_for_audio_only_and_empty_midi():
    plan = plan_insert(_pattern(), [_audio()], 0, on_current=True, current_kind=TRACK_AUDIO,
                       with_tempo=True)
    assert not plan.tempo_inserted
    empty = _media(_track([]))
    assert empty.end == 0
    plan2 = plan_insert(_pattern(), [empty], 0, on_current=True, current_kind=TRACK_MIDI,
                        with_tempo=True)
    assert not plan2.tempo_inserted and plan2.is_empty()


def test_audio_chain_follows_an_inserted_tempo():
    m = _media(_track([_tempo(0, 60)] + _note(0, 1920)))   # 16 pas à 60 BPM
    plan = plan_insert(_pattern(bars=4), [m, _audio("a", 1.0), _audio("b", 1.0)], 0,
                       on_current=False, current_kind=TRACK_MIDI, separate=False,
                       with_tempo=True)
    audio = [lane for lane in plan.new_lanes if lane.kind == TRACK_AUDIO][0]
    assert _times(audio) == [0, 4]                      # 4 pas par seconde à 60 BPM


def test_pattern_lengthened_to_the_end_of_the_media():
    plan = plan_insert(_pattern(bars=1), [_audio(seconds=3.0)], 8, on_current=True,
                       current_kind=TRACK_AUDIO)
    assert plan.num_bars == 2 and plan.lengthened and not plan.cut   # fin à 32 pas
    plan2 = plan_insert(_pattern(bars=1), [_audio(seconds=3.1)], 8, on_current=True,
                        current_kind=TRACK_AUDIO)
    assert plan2.num_bars == 3


def test_pattern_not_shortened():
    plan = plan_insert(_pattern(bars=8), [_audio(seconds=0.1)], 0, on_current=True,
                       current_kind=TRACK_AUDIO)
    assert plan.num_bars == 8 and not plan.lengthened


def test_midi_end_of_file_lengthens():
    m = _media(_track(_note(0, 480), end=1920 * 3))
    plan = plan_insert(_pattern(), [m], 0, on_current=True, current_kind=TRACK_MIDI)
    assert plan.num_bars == 3


def test_cut_at_max_bars(monkeypatch):
    monkeypatch.setattr(Pattern, "MAX_BARS", 2)
    m = _media(_track(_note(0, 480) + _note(1920, 2400) + _note(3840, 4320)
                      + [_cc(4000, 1, 2)]))
    plan = plan_insert(_pattern(), [m], 0, on_current=True, current_kind=TRACK_MIDI)
    assert plan.cut and plan.num_bars == 2 and plan.lost_events == 2
    assert _times(plan.current) == [0, 16]
    plan2 = plan_insert(_pattern(), [_audio(seconds=10)], 40, on_current=True,
                        current_kind=TRACK_AUDIO)
    assert plan2.cut and plan2.current.events == [] and plan2.lost_events == 1


def test_signatures_that_differ():
    m34 = _media(_track([_sig(0, 3, 4)] + _note(0, 480)))
    m44 = _media(_track(_note(0, 480)))
    plan = plan_insert(_pattern(), [m34, m44, _audio()], 0, on_current=False,
                       current_kind=TRACK_MIDI)
    assert plan.signatures == [(3, 4)]


def test_apply_plan_on_current_and_new_tracks():
    pat = _pattern()
    pat._tape[0] = [media_insert.TapeEvent(ETYPE_PATCH, dur=100, time=6,
                                           payload={"note": 50, "vel": 1})]
    plan = plan_insert(pat, [_two_tracks(), _bass()], 4, on_current=True,
                       current_kind=TRACK_MIDI, current_channel=0, separate=True)
    n = pat._num_tracks
    added = apply_plan(pat, plan, 0)
    assert added == [1] and pat._num_tracks == n + 1
    assert [(ev.time, ev.payload["note"]) for ev in pat._tape[0]] == [(4, 60), (4, 36), (6, 50)]
    assert pat._track_names[1] == "Basse" and pat._track_channels[1] == 2
    assert (pat._track_volumes[1], pat._track_pans[1]) == (100, 0)
    assert pat._track_kinds[1] == TRACK_MIDI
    assert [ev.time for ev in pat._tape[1]] == [4, 4, 8, 10]       # PGM, notes, CC1


def test_apply_plan_new_tracks_at_given_index_and_defaults_kept():
    pat = _pattern()
    pat._tape[3] = [media_insert.TapeEvent(ETYPE_PATCH, dur=1, time=0, payload={"note": 1})]
    m = _media(_track(_note(0, 480), name="Sans mix"))
    plan = plan_insert(pat, [_audio("a"), m], 0, on_current=False, current_kind=TRACK_MIDI)
    added = apply_plan(pat, plan, 2)
    assert added == [3, 4]
    assert pat._track_kinds[3:5] == [TRACK_AUDIO, TRACK_MIDI]
    assert pat._track_names[3:5] == ["a", "Sans mix"]
    assert (pat._track_volumes[4], pat._track_pans[4]) == (100, 0)
    assert pat._tape[5][0].payload == {"note": 1}       # piste décalée avec ses notes
    assert apply_plan(_pattern(), plan_insert(_pattern(), [_audio()], 0, on_current=False,
                                              current_kind=TRACK_MIDI), 0, at=0) == [0]


def test_apply_plan_tempos_and_bars():
    pat = _pattern(bars=1)
    m = _media(_track([_tempo(0, 90)] + _note(0, 480), end=1920 * 2))
    plan = plan_insert(pat, [m], 8, on_current=True, current_kind=TRACK_MIDI, with_tempo=True)
    apply_plan(pat, plan, 0)
    assert pat._bpm == 120 and pat._tempo_changes == [(8.0, 90), (40.0, 120)]
    assert pat._num_bars == 3


def test_apply_plan_without_tempo_keeps_the_map():
    pat = _pattern(bars=4)
    pat.set_tempo_changes([(16, 100)])
    plan = plan_insert(pat, [_audio()], 0, on_current=True, current_kind=TRACK_AUDIO)
    apply_plan(pat, plan, 0)
    assert pat._bpm == 120 and pat._tempo_changes == [(16, 100)] and pat._num_bars == 4
    assert pat._tape[0][0].etype == ETYPE_AUDIO


def test_header_from_any_track_of_the_first_media_on_a_merged_lane():
    m = _media(_track(_note(0, 480, ch=0)), _track([_pgm(0, 12, 1)] + _note(0, 480, ch=1)))
    plan = plan_insert(_pattern(), [m, m], 0, on_current=True, current_kind=TRACK_MIDI,
                       separate=False, current_channel=4)
    pgm = [(ev.time, ev.channel) for ev in plan.current.events if ev.etype == ETYPE_PGM]
    assert pgm == [(0, 4)]                              # pas de second à la 2ᵉ copie


def test_chain_on_current_of_the_other_kind_goes_to_new_tracks():
    plan = plan_insert(_pattern(), [_bass()], 0, on_current=True, current_kind=TRACK_AUDIO,
                       separate=False)
    assert plan.current is None and [lane.kind for lane in plan.new_lanes] == [TRACK_MIDI]
    plan2 = plan_insert(_pattern(), [_audio()], 0, on_current=True, current_kind=TRACK_MIDI,
                        separate=False)
    assert plan2.current is None and [lane.kind for lane in plan2.new_lanes] == [TRACK_AUDIO]
