#python3
"""
    File: tests/test_time_insert.py
    Insérer des mesures vides, données (Phase 9 étape 24c1, tests de 24b1 ;
    docs/DESIGN.md § Phase 9 étape 24a1 I3 à I9, Avancement 24b1) :
    - steps_for : Mesures, Battements (signature), Ticks, Secondes et Frames
      par la carte de tempo depuis le point (changement de tempo dans la
      durée), arrondis, au moins 1 ; unité inconnue, nombre < 1 ;
    - plan_insert_time : refus (nombre nul, position hors du pattern, rien à
      décaler, aucune piste, plus de 999 mesures) sans rien changer ;
      longueur en mesures entières ; pistes hors du pattern ignorées ;
      comptes ; pattern intact ;
    - événements : à P ou après décalés (tous les types, fraction gardée),
      avant P gardés (même objet), notes qui traversent raccourcies, note
      finie à P intacte, entête de banque gardée à 1.1.1 quand P = 0 et
      décalée sinon, autres pistes intactes, listes triées, nouvelles
      listes ;
    - clips : coupés en deux fenêtres (fichier entier ou fenêtre, tempo
      changé), sans trou ni doublon, clip fini avant P intact, clip_info
      absent ou en erreur, clip trop court ;
    - tempos, boucle, limiteurs selon les cases (bornes, fins absentes) ;
    - apply_insert_time : refusé sans effet, même plan sur deux patterns,
      événements partagés décalés une seule fois, tempos et boucle posés ;
    - durées des notes en ms (Phase 9 étape 28b3, tests des correctifs 28b1
      et 28b2, docs/DESIGN.md § Phase 9 étape 28a1 X11) : note_ms par type
      (PATCH sans durée : 500 ms ; grille et kit sans durée : None ; CC,
      Program Change, Pitch Bend, clips : None), cut_note_ms (place par la
      carte de tempo, changement de tempo entre, note finie pile au point,
      arrondi, au moins 1 ms), grille et kit sans durée jamais raccourcis,
      tempo de départ du player, régression de l'étape 24.
    Date: Sat, 19/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

import time_insert as ti
from pattern import (ETYPE_AUDIO, ETYPE_BEND, ETYPE_CC, ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH,
                     ETYPE_PGM, Pattern, TapeEvent)

SR = 48000


def _pattern(bars=4, steps=16, bpm=100):
    p = Pattern()
    p.resize(bars, steps)
    p._bpm = bpm
    return p


def _note(time, dur=1, note=60, etype=ETYPE_PATCH):
    return TapeEvent(etype, dur=dur, payload={"note": note, "vel": 100}, time=time)


def _clip(time, **window):
    return TapeEvent(ETYPE_AUDIO, payload=dict({"file": "a.wav", "gain": 1.0}, **window),
                     time=time)


def _info(frames=10 * SR, rate=SR):
    return lambda payload: (frames, rate)


def _times(events):
    return [(ev.etype, ev.time, ev.dur) for ev in events]


def _apply(p, pos, steps, tracks=(0,), **kw):
    plan = ti.plan_insert_time(p, pos, steps, list(tracks), **kw)
    assert plan.refused is None, plan.refused
    assert ti.apply_insert_time(p, plan) is True
    return plan


# ----------------------------------------------------------------------
# steps_for
# ----------------------------------------------------------------------

def test_units_list():
    assert ti.UNITS == ("measures", "beats", "ticks", "seconds", "frames")
    assert ti.FRAMES_PER_SECOND == 30


@pytest.mark.parametrize("unit, count, steps", [
    (ti.MEASURES, 1, 16), (ti.MEASURES, 3, 48), (ti.BEATS, 1, 4), (ti.BEATS, 3, 12),
    (ti.TICKS, 1, 1), (ti.TICKS, 7, 7)])
def test_steps_for_grid_units(unit, count, steps):
    assert ti.steps_for(_pattern(), unit, count) == steps


def test_steps_for_fractions_rounded():
    p = _pattern()
    assert ti.steps_for(p, ti.TICKS, 1.6) == 2
    assert ti.steps_for(p, ti.MEASURES, 1.04) == 17          # 16,64 pas


def test_steps_for_beats_follow_the_signature():
    p = _pattern(steps=12)
    p._num_beats = 6                                   # 6/8 : 2 pas par croche
    assert ti.steps_for(p, ti.BEATS, 3) == 6
    assert ti.steps_for(p, ti.MEASURES, 2) == 24


def test_steps_for_seconds_and_frames():
    p = _pattern(bpm=100)                              # 0,15 s par pas
    assert ti.steps_for(p, ti.SECONDS, 3) == 20
    assert ti.steps_for(p, ti.SECONDS, 2) == 13        # 13,3 arrondi
    assert ti.steps_for(p, ti.FRAMES, 30) == 7         # 1 s = 6,7 pas
    assert ti.steps_for(p, ti.FRAMES, 1) == 1          # 0,2 pas : au moins 1


def test_steps_for_seconds_from_the_point_with_tempo_change():
    p = _pattern(bpm=100)
    p.set_tempo_changes([(16, 200)])                   # 0,075 s par pas après 16
    assert ti.steps_for(p, ti.SECONDS, 3, pos=0) == 24   # 2,4 s à 100, puis 0,6 s à 200
    assert ti.steps_for(p, ti.SECONDS, 3, pos=16) == 40
    assert ti.steps_for(p, ti.SECONDS, 3, pos=12) == 36  # 0,6 s à 100, puis 2,4 s à 200
    assert ti.steps_for(p, ti.SECONDS, 3, pos=0, start_bpm=200) == 40


@pytest.mark.parametrize("unit, count", [("minutes", 1), (ti.MEASURES, 0),
                                         (ti.SECONDS, 0.5), (ti.TICKS, -2),
                                         (ti.TICKS, float("nan"))])
def test_steps_for_refused(unit, count):
    with pytest.raises(ValueError):
        ti.steps_for(_pattern(), unit, count)


# ----------------------------------------------------------------------
# plan : refus, longueur, comptes
# ----------------------------------------------------------------------

@pytest.mark.parametrize("pos, steps, tracks, kw, message", [
    (0, 0, [0], {}, "Nombre à insérer nul"),
    (-1, 4, [0], {}, "Position hors du pattern"),
    (65, 4, [0], {}, "Position hors du pattern"),
    (0, 4, [0], {"events": False}, "Rien à décaler"),
    (0, 4, [], {}, "Aucune piste"),
    (0, 4, [99, -1], {}, "Aucune piste"),
    (0, 996 * 16, [0], {}, "Plus de 999 mesures"),
])
def test_plan_refused_changes_nothing(pos, steps, tracks, kw, message):
    p = _pattern()
    p._tape[0] = [_note(4)]
    plan = ti.plan_insert_time(p, pos, steps, tracks, **kw)
    assert plan.refused == message
    assert ti.apply_insert_time(p, plan) is False
    assert _times(p._tape[0]) == [(ETYPE_PATCH, 4, 1)] and p._num_bars == 4


def test_plan_no_track_but_only_marks_is_fine():
    p = _pattern()
    plan = ti.plan_insert_time(p, 0, 4, [], events=False, shift_marks=True)
    assert plan.refused is None


def test_plan_max_bars_exactly_allowed():
    p = _pattern()
    plan = ti.plan_insert_time(p, 64, 995 * 16, [0])
    assert plan.refused is None and plan.num_bars == 999


@pytest.mark.parametrize("steps, bars", [(16, 5), (1, 5), (4, 5), (17, 6), (32, 6)])
def test_plan_length_in_whole_bars(steps, bars):
    assert ti.plan_insert_time(_pattern(), 0, steps, [0]).num_bars == bars


def test_plan_counts_and_leaves_the_pattern_alone():
    p = _pattern()
    events = [_note(2), _note(10, dur=1000), _note(16), TapeEvent(ETYPE_CC, time=20.5,
              payload={"cc_num": 1, "value": 3}), _clip(8)]
    p._tape[0] = list(events)
    plan = ti.plan_insert_time(p, 16, 16, [0], clip_info=_info())
    assert (plan.moved, plan.notes_cut, plan.clips_cut) == (2, 1, 1)
    assert p._tape[0] == events and [e.time for e in p._tape[0]] == [2, 10, 16, 20.5, 8]
    assert (plan.pos, plan.steps, plan.tracks) == (16, 16, [0])


def test_plan_tracks_sorted_and_filtered():
    p = _pattern()
    plan = ti.plan_insert_time(p, 0, 4, [3, 1, 3, 99])
    assert plan.tracks == [1, 3]


# ----------------------------------------------------------------------
# Événements
# ----------------------------------------------------------------------

def test_events_at_or_after_point_shifted_all_types():
    p = _pattern()
    p._tape[0] = [
        _note(16), _note(20, etype=ETYPE_KIT), TapeEvent(ETYPE_GRID, payload={"pad": 1}, time=17),
        TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 1}, time=16.25),
        TapeEvent(ETYPE_PGM, payload={"program": 3}, time=30),
        TapeEvent(ETYPE_BEND, payload={"value": 100}, time=63.5)]
    _apply(p, 16, 8)
    assert [ev.time for ev in p._tape[0]] == [24, 24.25, 25, 28, 38, 71.5]
    assert p._tape[0][0].payload == {"note": 60, "vel": 100}


def test_events_before_point_kept_as_is():
    p = _pattern()
    before = _note(3)
    cc = TapeEvent(ETYPE_CC, payload={"cc_num": 1, "value": 3}, time=15.9)
    p._tape[0] = [before, cc, _note(16)]
    _apply(p, 16, 4)
    assert p._tape[0][0] is before and p._tape[0][1] is cc
    assert p._tape[0][2].time == 20 and p._tape[0][2].id not in (before.id, cc.id)


def test_note_across_point_shortened():
    p = _pattern()
    # durées en ms, 0,15 s par pas à 100 BPM (correctif 28b1, X11)
    p._tape[0] = [_note(10, dur=1000), _note(12, dur=600), _note(14, dur=400)]
    _apply(p, 16, 4)
    assert _times(p._tape[0]) == [(ETYPE_PATCH, 10, 900), (ETYPE_PATCH, 12, 600),
                                  (ETYPE_PATCH, 14, 300)]


def test_note_ending_at_point_untouched():
    p = _pattern()
    note = _note(12, dur=600)                         # finit au pas 16 pile
    p._tape[0] = [note]
    plan = _apply(p, 16, 4)
    assert p._tape[0][0] is note and plan.notes_cut == 0


def test_bank_header_kept_at_start_when_inserting_at_zero():
    p = _pattern()
    header = [TapeEvent(ETYPE_CC, payload={"cc_num": 0, "value": 1}, time=0),
              TapeEvent(ETYPE_CC, payload={"cc_num": 32, "value": 2}, time=0),
              TapeEvent(ETYPE_PGM, payload={"program": 5}, time=0)]
    other = TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 90}, time=0)
    p._tape[0] = header + [other, _note(0)]
    _apply(p, 0, 16)
    assert [(e.etype, e.time) for e in p._tape[0]] == [
        (ETYPE_CC, 0), (ETYPE_CC, 0), (ETYPE_PGM, 0), (ETYPE_CC, 16), (ETYPE_PATCH, 16)]
    assert p._tape[0][3].payload["cc_num"] == 7


def test_program_change_shifted_when_not_inserting_at_zero():
    p = _pattern()
    p._tape[0] = [TapeEvent(ETYPE_PGM, payload={"program": 5}, time=0)]
    _apply(p, 0, 4, events=True)
    assert p._tape[0][0].time == 0
    q = _pattern()
    q._tape[0] = [TapeEvent(ETYPE_PGM, payload={"program": 5}, time=8)]
    _apply(q, 8, 4)
    assert q._tape[0][0].time == 12


def test_other_tracks_untouched_and_lists_new():
    p = _pattern()
    p._tape[0] = [_note(20)]
    p._tape[1] = [_note(20)]
    p._tape[2] = [_note(20)]
    old_tape, old_one = p._tape, p._tape[1]
    _apply(p, 16, 4, tracks=(0, 2))
    assert [e.time for t in (0, 1, 2) for e in p._tape[t]] == [24, 20, 24]
    assert p._tape is not old_tape and p._tape[1] == old_one


def test_events_sorted_after_insert():
    p = _pattern()
    p._tape[0] = [_note(17), _clip(8), _note(15)]
    _apply(p, 16, 32, clip_info=_info())
    times = [e.time for e in p._tape[0]]
    assert times == sorted(times)


def test_events_unchecked_leaves_tracks():
    p = _pattern()
    p._tape[0] = [_note(20)]
    _apply(p, 16, 4, events=False, shift_tempos=True)
    assert p._tape[0][0].time == 20 and p._num_bars == 5


def test_insert_at_pattern_end_only_lengthens():
    p = _pattern()
    p._tape[0] = [_note(63, dur=1)]
    _apply(p, 64, 32)
    assert _times(p._tape[0]) == [(ETYPE_PATCH, 63, 1)] and p._num_bars == 6


# ----------------------------------------------------------------------
# Clips
# ----------------------------------------------------------------------

def test_clip_across_point_cut_in_two_windows():
    p = _pattern(bpm=100)                              # 0,15 s par pas
    p._tape[0] = [_clip(8)]
    plan = _apply(p, 16, 32, clip_info=_info())
    head, tail = p._tape[0]
    assert (head.time, tail.time) == (8, 48)
    assert head.payload == {"file": "a.wav", "gain": 1.0, "start": 0, "length": 57600}
    assert tail.payload == {"file": "a.wav", "gain": 1.0, "start": 57600, "length": 422400}
    assert plan.clips_cut == 1


def test_clip_window_cut_without_gap_or_overlap():
    p = _pattern(bpm=100)
    p._tape[0] = [_clip(10, start=1000, length=100000)]
    _apply(p, 16, 4, clip_info=_info())
    head, tail = p._tape[0]
    assert head.payload["start"] == 1000 and tail.payload["start"] == 1000 + head.payload["length"]
    assert head.payload["length"] + tail.payload["length"] == 100000
    assert head.payload["length"] == round(6 * 0.15 * SR)


def test_clip_cut_follows_tempo_map():
    p = _pattern(bpm=100)
    p.set_tempo_changes([(12, 200)])                   # 4 pas à 0,15 s puis 4 à 0,075 s
    p._tape[0] = [_clip(8)]
    _apply(p, 16, 4, clip_info=_info())
    assert p._tape[0][0].payload["length"] == round((4 * 0.15 + 4 * 0.075) * SR)


def test_clip_finished_before_point_kept():
    p = _pattern(bpm=100)
    clip = _clip(0, length=SR)                         # 1 s = 6,7 pas
    p._tape[0] = [clip]
    _apply(p, 16, 4, clip_info=_info())
    assert p._tape[0] == [clip] and p._tape[0][0] is clip


def test_clip_ending_exactly_at_point_kept():
    p = _pattern(bpm=100)
    clip = _clip(8, length=int(8 * 0.15 * SR))
    p._tape[0] = [clip]
    plan = _apply(p, 16, 4, clip_info=_info())
    assert p._tape[0][0] is clip and plan.clips_cut == 0


def test_clip_just_before_point_not_cut_into_empty_head():
    p = _pattern(bpm=100)
    clip = _clip(15.99999)                             # 0,07 trame avant le point
    p._tape[0] = [clip]
    plan = _apply(p, 16, 4, clip_info=_info())
    assert p._tape[0] == [clip] and plan.clips_cut == 0


def test_clip_at_point_shifted_not_cut():
    p = _pattern()
    p._tape[0] = [_clip(16)]
    plan = _apply(p, 16, 4, clip_info=_info())
    assert len(p._tape[0]) == 1 and p._tape[0][0].time == 20
    assert "length" not in p._tape[0][0].payload and plan.clips_cut == 0


@pytest.mark.parametrize("info", [None, "error"])
def test_clip_not_cut_without_info(info):
    def broken(payload):
        raise OSError("absent")
    p = _pattern()
    clip = _clip(8)
    p._tape[0] = [clip]
    plan = _apply(p, 16, 4, clip_info=broken if info else None)
    assert p._tape[0] == [clip] and p._tape[0][0] is clip and plan.clips_cut == 0


def test_clip_too_short_or_bad_rate_not_cut():
    p = _pattern()
    p._tape[0] = [_clip(8, length=1)]
    assert ti.plan_insert_time(p, 16, 4, [0], clip_info=_info()).clips_cut == 0
    p._tape[0] = [_clip(8)]
    assert ti.plan_insert_time(p, 16, 4, [0], clip_info=_info(rate=0)).clips_cut == 0


def test_clip_whole_file_rest_ending_before_point_not_cut():
    p = _pattern(bpm=100)
    clip = _clip(8, start=SR)                          # 1 s restante = 6,7 pas : fini à 14,7
    p._tape[0] = [clip]
    plan = _apply(p, 16, 4, clip_info=_info(frames=2 * SR))
    assert p._tape[0] == [clip] and plan.clips_cut == 0


def test_clip_whole_file_uses_info_frames():
    p = _pattern(bpm=100)
    p._tape[0] = [_clip(8, start=SR)]                  # du 2e seconde à la fin
    _apply(p, 16, 4, clip_info=_info(frames=3 * SR))
    head, tail = p._tape[0]
    assert head.payload["length"] + tail.payload["length"] == 2 * SR
    assert tail.payload["start"] == SR + head.payload["length"]


# ----------------------------------------------------------------------
# Tempos, boucle, limiteurs
# ----------------------------------------------------------------------

def test_tempos_shifted_only_when_checked():
    p = _pattern()
    p.set_tempo_changes([(8, 120), (16, 140), (40, 90)])
    assert ti.plan_insert_time(p, 16, 4, [0]).tempo_changes is None
    _apply(p, 16, 4, shift_tempos=True)
    assert p._tempo_changes == [(8, 120), (20, 140), (44, 90)] and p._bpm == 100


def test_tempos_unchecked_unchanged():
    p = _pattern()
    p.set_tempo_changes([(16, 140)])
    _apply(p, 0, 4)
    assert p._tempo_changes == [(16, 140)]


def test_marks_unchecked_loop_and_limiters_unchanged():
    p = _pattern()
    p._loop_start, p._loop_end = 16, 32
    plan = _apply(p, 0, 16, limiters=(20, 30))
    assert (p._loop_start, p._loop_end) == (16, 32) and plan.limiters == (20, 30)


@pytest.mark.parametrize("loop, pos, after", [
    ((16, 32), 16, (20, 36)),        # début au point : décalé
    ((16, 32), 17, (16, 36)),        # dans la boucle : la fin seule
    ((16, 32), 32, (16, 32)),        # fin exclue au point : gardée
    ((16, 32), 40, (16, 32)),        # après : rien
    ((None, 32), 0, (4, 36)),        # début du pattern au point 0
    ((None, 32), 8, (None, 36)),
    ((8, None), 16, (8, 68)),        # fin du pattern décalée de 4 pas (pattern de 80)
    ((8, None), 64, (8, 68)),
])
def test_marks_loop(loop, pos, after):
    p = _pattern()
    p._loop_start, p._loop_end = loop
    _apply(p, pos, 4, shift_marks=True)
    assert (p._loop_start, p._loop_end) == after


def test_marks_loop_start_zero_given_as_pattern_start():
    p = _pattern()
    p._loop_start, p._loop_end = 0, 32
    assert ti.plan_insert_time(p, 8, 4, [0], shift_marks=True).loop == (None, 36)


def test_marks_loop_end_at_pattern_end_stays_none_for_whole_bars():
    p = _pattern()
    p._loop_end = None
    assert ti.plan_insert_time(p, 16, 32, [0], shift_marks=True).loop == (None, None)
    assert ti.plan_insert_time(p, 0, 4, [0], shift_marks=True).loop == (4, 68)  # 5 mesures


@pytest.mark.parametrize("lims, pos, after", [
    ((4, 10), 4, (8, 14)), ((4, 10), 5, (4, 14)), ((4, 10), 10, (4, 14)),
    ((4, 10), 11, (4, 10)), ((None, None), 0, (None, None)), ((0, 63), 0, (4, 67))])
def test_marks_limiters(lims, pos, after):
    assert ti.plan_insert_time(_pattern(), pos, 4, [0], shift_marks=True,
                               limiters=lims).limiters == after


# ----------------------------------------------------------------------
# apply_insert_time
# ----------------------------------------------------------------------

def test_same_plan_on_store_and_live_pattern():
    store, live = _pattern(), _pattern()
    for p in (store, live):
        p._tape[0] = [_note(4), _note(12, dur=1000), _note(20)]
    plan = ti.plan_insert_time(store, 16, 16, [0])
    ti.apply_insert_time(store, plan)
    ti.apply_insert_time(live, plan)
    assert _times(store._tape[0]) == _times(live._tape[0]) == [
        (ETYPE_PATCH, 4, 1), (ETYPE_PATCH, 12, 600), (ETYPE_PATCH, 36, 1)]
    assert store._num_bars == live._num_bars == 5


def test_shared_events_shifted_once():
    store, live = _pattern(), _pattern()
    ev = _note(20)
    store._tape[0] = [ev]
    live._tape[0] = [ev]                               # même objet dans les deux
    plan = ti.plan_insert_time(store, 16, 4, [0])
    ti.apply_insert_time(store, plan)
    ti.apply_insert_time(live, plan)
    assert ev.time == 20
    assert store._tape[0][0].time == live._tape[0][0].time == 24


def test_apply_sets_length_never_shortens():
    p = _pattern(bars=4)
    plan = ti.plan_insert_time(p, 0, 4, [0])
    p.set_bar_count(9)                                  # allongé entre-temps
    ti.apply_insert_time(p, plan)
    assert p._num_bars == 9


# ----------------------------------------------------------------------
# Durées des notes en ms (correctif de la Phase 9 étape 28b1, X11)
# ----------------------------------------------------------------------

def _tm(bpm=100, changes=()):
    p = _pattern(bpm=bpm)                              # 16 pas, 4/4 : 4 pas par noire
    p.set_tempo_changes(list(changes))
    return p.tempo_map()


@pytest.mark.parametrize("etype", [ETYPE_PATCH, ETYPE_KIT, ETYPE_GRID])
def test_note_ms_own_duration(etype):
    assert ti.note_ms(_note(4, dur=320, etype=etype)) == 320


@pytest.mark.parametrize("etype, ms", [(ETYPE_PATCH, 500), (ETYPE_KIT, None),
                                       (ETYPE_GRID, None)])
def test_note_ms_without_duration(etype, ms):
    """PATCH sans durée : 500 ms, comme le routeur ; grille et kit : la durée
    de la voix ou du son, inconnue des données."""
    assert ti.note_ms(_note(4, dur=0, etype=etype)) == ms
    assert ti.DEFAULT_NOTE_MS == 500


def test_note_ms_negative_duration_is_no_duration():
    assert ti.note_ms(_note(4, dur=-5)) == 500
    assert ti.note_ms(_note(4, dur=-5, etype=ETYPE_KIT)) is None


@pytest.mark.parametrize("ev", [
    TapeEvent(ETYPE_CC, dur=900, payload={"cc_num": 1, "value": 3}, time=4),
    TapeEvent(ETYPE_PGM, dur=900, payload={"program": 3}, time=4),
    TapeEvent(ETYPE_BEND, dur=900, payload={"value": 10}, time=4),
    TapeEvent(ETYPE_AUDIO, dur=900, payload={"file": "a.wav"}, time=4)])
def test_note_ms_none_for_non_notes(ev):
    assert ti.note_ms(ev) is None and ti.cut_note_ms(ev, 5, _tm()) is None


def test_cut_note_ms_room_by_tempo():
    """100 BPM : 0,15 s par pas ; note au pas 10, point au pas 16 : 900 ms."""
    tm = _tm()
    assert ti.cut_note_ms(_note(10, dur=1000), 16, tm) == 900
    assert ti.cut_note_ms(_note(10, dur=901), 16, tm) == 900


@pytest.mark.parametrize("dur", [900, 899, 1])
def test_cut_note_ms_note_ending_at_or_before_point(dur):
    assert ti.cut_note_ms(_note(10, dur=dur), 16, _tm()) is None


@pytest.mark.parametrize("time", [16, 17, 16.5])
def test_cut_note_ms_note_at_or_after_point(time):
    assert ti.cut_note_ms(_note(time, dur=100000), 16, _tm()) is None


def test_cut_note_ms_tempo_change_between():
    """Tempo doublé au pas 12 : 2 pas à 150 ms puis 4 à 75 ms = 600 ms."""
    tm = _tm(changes=[(12, 200)])
    assert ti.cut_note_ms(_note(10, dur=5000), 16, tm) == 600
    assert ti.cut_note_ms(_note(10, dur=600), 16, tm) is None


def test_cut_note_ms_rounded_and_at_least_one():
    tm = _tm(bpm=97)                                   # 60000 / (97 × 4) ≈ 154,64 ms par pas
    assert ti.cut_note_ms(_note(15, dur=1000), 16, tm) == 155
    assert ti.cut_note_ms(_note(15.999, dur=1000), 16, tm) == 1


def test_cut_note_ms_patch_without_duration():
    """PATCH sans durée (500 ms) : raccourci s'il dépasse, pas sinon."""
    tm = _tm()
    assert ti.cut_note_ms(_note(14, dur=0), 16, tm) == 300
    assert ti.cut_note_ms(_note(12, dur=0), 16, tm) is None


@pytest.mark.parametrize("etype", [ETYPE_KIT, ETYPE_GRID])
def test_grid_and_kit_without_duration_never_cut(etype):
    p = _pattern()
    note = _note(15, dur=0, etype=etype)
    p._tape[0] = [note]
    plan = _apply(p, 16, 4)
    assert p._tape[0][0] is note and plan.notes_cut == 0


@pytest.mark.parametrize("etype", [ETYPE_KIT, ETYPE_GRID])
def test_grid_and_kit_with_own_duration_cut(etype):
    p = _pattern()
    p._tape[0] = [_note(14, dur=1000, etype=etype)]
    plan = _apply(p, 16, 4)
    assert _times(p._tape[0]) == [(etype, 14, 300)] and plan.notes_cut == 1


def test_regression_step_24_notes_far_before_point_untouched():
    """Le défaut de l'étape 24 : time (pas) + dur (ms) > point raccourcissait
    presque toute note avant le point (400 ms au pas 0 → 32 ms)."""
    p = _pattern()
    early = [_note(0, dur=400), _note(8, dur=400)]
    p._tape[0] = early + [_note(31, dur=400)]
    plan = _apply(p, 32, 16)
    assert p._tape[0][:2] == early and [e.id for e in p._tape[0][:2]] == [e.id for e in early]
    assert _times(p._tape[0]) == [(ETYPE_PATCH, 0, 400), (ETYPE_PATCH, 8, 400),
                                  (ETYPE_PATCH, 31, 150)]
    assert plan.notes_cut == 1


def test_cut_uses_player_start_tempo():
    """La carte du plan prend le tempo de départ donné (celui du player)."""
    p = _pattern(bpm=100)
    p._tape[0] = [_note(12, dur=5000)]
    plan = ti.plan_insert_time(p, 16, 4, [0], start_bpm=200)
    ti.apply_insert_time(p, plan)
    assert _times(p._tape[0]) == [(ETYPE_PATCH, 12, 300)]
