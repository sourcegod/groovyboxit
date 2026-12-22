#python3
"""
    File: tests/test_time_remove.py
    Couper avec / sans silence, effacer et copier une plage, données (Phase 9
    étape 28c2, tests de 28c1 ; docs/DESIGN.md § Phase 9 étape 28a1 X1 à X5,
    X12, Avancement 28c1) :
    - range_of : aucun limiteur, un seul, les deux, gauche après droit,
      plage d'un pas ;
    - plan_remove : refus (plage vide, aucune piste), pattern intact, pistes
      hors du pattern ignorées, numéros relatifs gardés ;
    - effacement : tous les types qui commencent dans [G, F[ (fraction de pas,
      F exclue), avant et après intacts (même objet), notes d'avant
      raccourcies en ms, note commencée dans la plage effacée en entier,
      entête de banque gardée et copiée quand G = 0 ;
    - recul (close) : suite reculée de F − G, notes raccourcies non
      déplacées, autres pistes intactes, sans suite = sans silence ;
    - clips : coupés en fenêtres (tête, milieu copié, reste à F ou reculé à
      G), sans trou ni doublon, carte de tempo, fini avant G, commencé à F,
      dans la plage en entier, sans clip_info ou en erreur ;
    - apply_remove : refusé sans effet, listes neuves, même plan sur deux
      patterns ; clipboard_parts : clés depuis la mesure de G, plage,
      mesures, copies ;
    - TrackEditor : copy et remove à la plage exacte, presse-papier gardé si
      rien dans la plage, plage refusée, paste qui ne vide que la plage ;
    - presse-papier de l'Undo (ProjectMixin) : clips, durée des notes de
      grille, plage ; ancien format relu.
    Date: Tue, 22/12/2026
    Author: Coolbrother
"""
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

import time_remove as tr
from pattern import (ETYPE_AUDIO, ETYPE_BEND, ETYPE_CC, ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH,
                     ETYPE_PGM, Pattern, TapeEvent)
from track_editor import TrackEditor, _ClipboardData

SR = 48000
STEP = 7200                                         # trames par pas à 100 BPM (0,15 s)


def _pattern(bars=4, steps=16, bpm=100, tracks=4):
    p = Pattern()
    p.resize(bars, steps)
    p._bpm = bpm
    p._tape = [[] for _ in range(tracks)]
    return p


def _note(time, dur=100, note=60, etype=ETYPE_PATCH):
    return TapeEvent(etype, dur=dur, payload={"note": note, "vel": 100}, time=time)


def _grid(time, pad=0, dur=0):
    return TapeEvent(ETYPE_GRID, dur=dur, payload={"pad": pad, "vel": 100}, time=time)


def _clip(time, **window):
    return TapeEvent(ETYPE_AUDIO, payload=dict({"file": "a.wav", "gain": 1.0}, **window),
                     time=time)


def _info(frames=10 * SR, rate=SR):
    return lambda payload: (frames, rate)


def _rows(events):
    return [(ev.etype, ev.time, ev.dur) for ev in events]


def _plan(p, left, end, tracks=(0,), **kw):
    plan = tr.plan_remove(p, left, end, list(tracks), **kw)
    assert plan.refused is None, plan.refused
    return plan


def _apply(p, left, end, tracks=(0,), **kw):
    plan = _plan(p, left, end, tracks, **kw)
    assert tr.apply_remove(p, plan) is True
    return plan


# ----------------------------------------------------------------------
# range_of (X1)
# ----------------------------------------------------------------------

@pytest.mark.parametrize("left, right, expected", [
    (None, None, (0, 64)), (8, None, (8, 64)), (None, 7, (0, 8)), (4, 7, (4, 8)),
    (5, 5, (5, 6)), (0, 63, (0, 64)), (6, 5, None), (9, 3, None), (-3, 7, (0, 8))])
def test_range_of(left, right, expected):
    assert tr.range_of(left, right, 64) == expected


# ----------------------------------------------------------------------
# plan_remove : refus, pattern intact, pistes
# ----------------------------------------------------------------------

@pytest.mark.parametrize("left, end", [(4, 4), (8, 4), (-1, 4)])
def test_refused_empty_range(left, end):
    plan = tr.plan_remove(_pattern(), left, end, [0])
    assert plan.refused == "Plage vide" and plan.tapes == {}
    assert tr.apply_remove(_pattern(), plan) is False


def test_refused_no_track():
    p = _pattern(tracks=2)
    plan = tr.plan_remove(p, 0, 16, [5, 9])
    assert plan.refused == "Aucune piste" and plan.asked == [5, 9]


def test_plan_leaves_pattern_alone():
    p = _pattern()
    events = [_note(2), _note(6), _clip(4)]
    p._tape[0] = list(events)
    tape = p._tape
    plan = _plan(p, 4, 8, clip_info=_info())
    assert p._tape is tape and p._tape[0] == events
    assert [e.time for e in p._tape[0]] == [2, 6, 4]
    assert plan.removed == 1 and plan.clips_cut == 1


def test_tracks_sorted_filtered_relative_numbers_kept():
    p = _pattern(tracks=3)
    p._tape[2] = [_note(4)]
    plan = _plan(p, 0, 16, tracks=(2, 7, 2, 0))
    assert plan.asked == [0, 2, 7] and plan.tracks == [0, 2]
    num_bars, tape, rng = tr.clipboard_parts(p, plan)
    assert list(tape) == [(1, 0, 4)]                # piste 2 = rang 1 des pistes demandées


# ----------------------------------------------------------------------
# Effacement (X2)
# ----------------------------------------------------------------------

def test_all_types_starting_in_range_removed_and_copied():
    p = _pattern()
    inside = [_note(4), _note(5, etype=ETYPE_KIT), _grid(6, dur=300),
              TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 1}, time=6.5),
              TapeEvent(ETYPE_PGM, payload={"program": 3}, time=7),
              TapeEvent(ETYPE_BEND, payload={"value": 100}, time=7.9)]
    p._tape[0] = list(inside)
    plan = _apply(p, 4, 8)
    assert p._tape[0] == [] and plan.removed == 6
    assert plan.copied[0] == sorted(inside, key=lambda e: e.time)


def test_before_and_after_kept_same_objects():
    p = _pattern()
    before, after = _note(3), _note(8)
    cc = TapeEvent(ETYPE_CC, payload={"cc_num": 1, "value": 3}, time=3.9)
    p._tape[0] = [before, cc, _note(4), after]
    _apply(p, 4, 8)
    assert p._tape[0][0] is before and p._tape[0][1] is cc and p._tape[0][2] is after


def test_end_excluded_fraction_before_end_included():
    p = _pattern()
    p._tape[0] = [TapeEvent(ETYPE_CC, payload={"cc_num": 1, "value": 3}, time=7.99), _note(8)]
    _apply(p, 4, 8)
    assert _rows(p._tape[0]) == [(ETYPE_PATCH, 8, 100)]


def test_note_before_range_shortened_in_ms():
    """100 BPM : 0,15 s par pas ; note au pas 2, G = 4 : 300 ms."""
    p = _pattern()
    p._tape[0] = [_note(2, dur=1000), _note(1, dur=450), _note(3, dur=0)]
    plan = _apply(p, 4, 8)
    assert _rows(p._tape[0]) == [(ETYPE_PATCH, 1, 450), (ETYPE_PATCH, 2, 300),
                                 (ETYPE_PATCH, 3, 150)]
    assert plan.notes_cut == 2 and plan.copied[0] == []


def test_shortened_note_is_a_new_event():
    p = _pattern()
    note = _note(2, dur=1000)
    p._tape[0] = [note]
    _apply(p, 4, 8)
    assert p._tape[0][0] is not note and note.dur == 1000


@pytest.mark.parametrize("etype", [ETYPE_KIT, ETYPE_GRID])
def test_grid_and_kit_without_duration_not_shortened(etype):
    p = _pattern()
    ev = _note(3, dur=0, etype=etype)
    p._tape[0] = [ev]
    plan = _apply(p, 4, 8)
    assert p._tape[0] == [ev] and p._tape[0][0] is ev and plan.notes_cut == 0


def test_note_starting_in_range_removed_whole():
    p = _pattern()
    long_note = _note(6, dur=5000)
    p._tape[0] = [long_note]
    plan = _apply(p, 4, 8)
    assert p._tape[0] == [] and plan.copied[0] == [long_note] and long_note.dur == 5000


def test_bank_header_kept_and_copied_from_start():
    p = _pattern()
    header = [TapeEvent(ETYPE_CC, payload={"cc_num": 0, "value": 1}, time=0),
              TapeEvent(ETYPE_CC, payload={"cc_num": 32, "value": 2}, time=0),
              TapeEvent(ETYPE_PGM, payload={"program": 5}, time=0)]
    other = TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 90}, time=0)
    p._tape[0] = header + [other, _note(0)]
    plan = _apply(p, 0, 8)
    assert p._tape[0] == header and all(a is b for a, b in zip(p._tape[0], header))
    assert len(plan.copied[0]) == 5 and plan.removed == 2


def test_program_change_inside_range_removed():
    p = _pattern()
    p._tape[0] = [TapeEvent(ETYPE_PGM, payload={"program": 5}, time=4)]
    plan = _apply(p, 4, 8)
    assert p._tape[0] == [] and plan.removed == 1


def test_other_tracks_untouched_lists_new():
    p = _pattern()
    for t in range(3):
        p._tape[t] = [_note(4), _note(12)]
    old_tape, old_one = p._tape, p._tape[1]
    _apply(p, 4, 8, tracks=(0, 2), close=True)
    assert p._tape is not old_tape and p._tape[1] == old_one
    assert all(a is b for a, b in zip(p._tape[1], old_one))
    assert [[e.time for e in p._tape[t]] for t in range(3)] == [[8], [4, 12], [8]]


def test_is_empty():
    p = _pattern()
    p._tape[0] = [_note(0), _note(12)]
    assert _plan(p, 4, 8).is_empty()
    p._tape[0] = [_note(2, dur=1000)]
    assert not _plan(p, 4, 8).is_empty()            # une note raccourcie
    p._tape[0] = [_clip(2)]
    assert not _plan(p, 4, 8, clip_info=_info()).is_empty()


# ----------------------------------------------------------------------
# Recul (X3)
# ----------------------------------------------------------------------

def test_close_moves_following_events_back():
    p = _pattern()
    p._tape[0] = [_note(0), _note(2, dur=2000), _note(5), _note(8), _note(12.5),
                  TapeEvent(ETYPE_BEND, payload={"value": 9}, time=63.5)]
    plan = _apply(p, 4, 8, close=True)
    assert [(e.time, e.dur) for e in p._tape[0]] == [(0, 100), (2, 300), (4, 100),
                                                     (8.5, 100), (59.5, 0)]
    assert (plan.steps, plan.moved, plan.removed, plan.notes_cut) == (4, 3, 1, 1)


def test_close_keeps_pattern_length_tempos_loop():
    p = _pattern()
    p.set_tempo_changes([(32, 140)])
    p._loop_start, p._loop_end = 16, 48
    p._tape[0] = [_note(40)]
    _apply(p, 0, 16, close=True)
    assert p._num_bars == 4 and p._tempo_changes == [(32, 140)]
    assert (p._loop_start, p._loop_end) == (16, 48) and p._tape[0][0].time == 24


def test_without_close_nothing_moves():
    p = _pattern()
    p._tape[0] = [_note(12)]
    plan = _apply(p, 4, 8)
    assert plan.steps == 0 and plan.moved == 0 and p._tape[0][0].time == 12


def test_close_without_anything_after_same_as_erase():
    p, q = _pattern(), _pattern()
    for x in (p, q):
        x._tape[0] = [_note(2), _note(20), _note(40)]
    _apply(p, 16, 64, close=True)
    _apply(q, 16, 64)
    assert _rows(p._tape[0]) == _rows(q._tape[0]) == [(ETYPE_PATCH, 2, 100)]


def test_events_sorted_after_close():
    p = _pattern()
    p._tape[0] = [_note(9), _clip(2), _note(1)]
    _apply(p, 4, 8, close=True, clip_info=_info())
    times = [e.time for e in p._tape[0]]
    assert times == sorted(times)


# ----------------------------------------------------------------------
# Clips (X2, X4)
# ----------------------------------------------------------------------

def _windows(events):
    return [(e.time, e.payload.get("start"), e.payload.get("length")) for e in events]


def test_clip_across_range_cut_in_three():
    p = _pattern()
    p._tape[0] = [_clip(2)]
    plan = _apply(p, 4, 8, clip_info=_info())
    assert _windows(p._tape[0]) == [(2, 0, 2 * STEP), (8, 6 * STEP, 10 * SR - 6 * STEP)]
    assert _windows(plan.copied[0]) == [(4, 2 * STEP, 4 * STEP)]
    assert plan.clips_cut == 1 and plan.removed == 0


def test_clip_rest_moved_back_with_close():
    p = _pattern()
    p._tape[0] = [_clip(2)]
    _apply(p, 4, 8, close=True, clip_info=_info())
    assert _windows(p._tape[0]) == [(2, 0, 2 * STEP), (4, 6 * STEP, 10 * SR - 6 * STEP)]


def test_clip_parts_without_gap_or_overlap():
    p = _pattern(bpm=97)
    p._tape[0] = [_clip(3, start=1000, length=200000)]
    plan = _apply(p, 5, 9, clip_info=_info())
    head, rest = p._tape[0]
    mid = plan.copied[0][0]
    for a, b in ((head, mid), (mid, rest)):
        assert a.payload["start"] + a.payload["length"] == b.payload["start"]
    total = sum(e.payload["length"] for e in (head, mid, rest))
    assert head.payload["start"] == 1000 and total == 200000


def test_clip_starting_in_range_rest_kept_at_end():
    p = _pattern()
    p._tape[0] = [_clip(6, length=4 * STEP)]
    plan = _apply(p, 4, 8, clip_info=_info())
    assert _windows(p._tape[0]) == [(8, 2 * STEP, 2 * STEP)]
    assert _windows(plan.copied[0]) == [(6, 0, 2 * STEP)] and plan.clips_cut == 1


def test_clip_inside_range_removed_whole():
    p = _pattern()
    clip = _clip(5, length=STEP)
    p._tape[0] = [clip]
    plan = _apply(p, 4, 8, clip_info=_info())
    assert p._tape[0] == [] and _windows(plan.copied[0]) == [(5, 0, STEP)]
    assert plan.removed == 1 and plan.clips_cut == 0


def test_clip_ending_before_range_kept():
    p = _pattern()
    clip = _clip(0, length=4 * STEP)                 # finit pile à G
    p._tape[0] = [clip]
    plan = _apply(p, 4, 8, clip_info=_info())
    assert p._tape[0][0] is clip and plan.is_empty()


def test_clip_head_ending_in_range():
    p = _pattern()
    p._tape[0] = [_clip(2, length=3 * STEP)]
    plan = _apply(p, 4, 8, clip_info=_info())
    assert _windows(p._tape[0]) == [(2, 0, 2 * STEP)]
    assert _windows(plan.copied[0]) == [(4, 2 * STEP, STEP)] and plan.clips_cut == 1


def test_clip_starting_at_end_kept_or_moved():
    p = _pattern()
    clip = _clip(8)
    p._tape[0] = [clip]
    _apply(p, 4, 8, clip_info=_info())
    assert p._tape[0][0] is clip
    _apply(p, 4, 8, close=True, clip_info=_info())
    assert _windows(p._tape[0]) == [(4, None, None)]


def test_clip_cut_with_tempo_change():
    """Tempo doublé au pas 4 : 2 pas à 7 200 trames, puis 3 600 par pas."""
    p = _pattern()
    p.set_tempo_changes([(4, 200)])
    p._tape[0] = [_clip(2)]
    plan = _apply(p, 4, 8, clip_info=_info())
    assert _windows(plan.copied[0]) == [(4, 2 * STEP, 4 * 3600)]
    assert p._tape[0][1].payload["start"] == 2 * STEP + 4 * 3600


@pytest.mark.parametrize("info", [None, "error"])
def test_clip_without_size_taken_whole(info):
    def boom(payload):
        raise OSError("absent")
    info = boom if info == "error" else None
    p = _pattern()
    before, inside, at_end = _clip(2), _clip(5), _clip(8)
    p._tape[0] = [before, inside, at_end]
    plan = _apply(p, 4, 8, clip_info=info)
    assert p._tape[0] == [before, at_end] and p._tape[0][0] is before
    assert p._tape[0][1] is at_end                  # F exclue
    assert plan.copied[0] == [inside] and plan.removed == 1 and plan.clips_cut == 0


def test_clip_with_start_without_length_cut_to_end_of_file():
    """Fenêtre qui commence à 1 s sans longueur : jusqu'à la fin du fichier."""
    p = _pattern()
    p._tape[0] = [_clip(2, start=SR)]
    plan = _apply(p, 4, 8, clip_info=_info())
    assert _windows(p._tape[0]) == [(2, SR, 2 * STEP),
                                    (8, SR + 6 * STEP, 10 * SR - SR - 6 * STEP)]
    assert _windows(plan.copied[0]) == [(4, SR + 2 * STEP, 4 * STEP)]


def test_clip_payload_keeps_file_and_gain():
    p = _pattern()
    p._tape[0] = [_clip(2)]
    p._tape[0][0].payload["gain"] = 0.5
    plan = _apply(p, 4, 8, clip_info=_info())
    for ev in p._tape[0] + plan.copied[0]:
        assert ev.payload["file"] == "a.wav" and ev.payload["gain"] == 0.5


# ----------------------------------------------------------------------
# apply_remove, clipboard_parts
# ----------------------------------------------------------------------

def test_same_plan_on_two_patterns():
    store, live = _pattern(), _pattern()
    for x in (store, live):
        x._tape[0] = [_note(2, dur=1000), _note(5), _note(9)]
    plan = _plan(store, 4, 8, close=True)
    tr.apply_remove(store, plan)
    tr.apply_remove(live, plan)
    assert _rows(store._tape[0]) == _rows(live._tape[0]) == [
        (ETYPE_PATCH, 2, 300), (ETYPE_PATCH, 5, 100)]
    assert store._tape[0] is not live._tape[0]


def test_clipboard_parts_from_bar_of_left():
    p = _pattern()
    p._tape[0] = [_note(20), _note(21.0), TapeEvent(ETYPE_CC, payload={"cc_num": 1,
                                                                         "value": 2}, time=33.5)]
    plan = _plan(p, 20, 36)
    num_bars, tape, rng = tr.clipboard_parts(p, plan)
    assert rng == (4, 20) and num_bars == 2
    assert sorted(tape) == [(0, 0, 4), (0, 0, 5), (0, 1, 1)]
    cc = tape[(0, 1, 1)][0]
    assert cc.time == 33.5 and cc is not plan.copied[0][2]


@pytest.mark.parametrize("left, end, bars", [(0, 16, 1), (0, 17, 2), (15, 16, 1), (15, 17, 2),
                                             (0, 64, 4)])
def test_clipboard_parts_whole_bars_covered(left, end, bars):
    p = _pattern()
    assert tr.clipboard_parts(p, _plan(p, left, end))[0] == bars


def test_clipboard_parts_copies_payload():
    p = _pattern()
    note = _note(4)
    p._tape[0] = [note]
    _n, tape, _r = tr.clipboard_parts(p, _plan(p, 0, 8))
    copy = tape[(0, 0, 4)][0]
    copy.payload["vel"] = 1
    assert note.payload["vel"] == 100


# ----------------------------------------------------------------------
# TrackEditor : copy, remove, paste
# ----------------------------------------------------------------------

def test_copy_exact_range_mid_bar():
    p = _pattern(bars=2)
    p._tape[0] = [_note(0), _note(4), _note(8), _note(12)]
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(7)
    assert te.copy(p, 0) is True
    cb = te._clipboard
    assert sorted(cb.tape) == [(0, 0, 4)] and cb.range == (4, 8) and cb.num_bars == 1
    assert cb.tracks == [0] and [e.time for e in p._tape[0]] == [0, 4, 8, 12]


def test_copy_refused_when_left_after_right():
    te = TrackEditor()
    te.set_lim_left(9)
    te.set_lim_right(3)
    assert te.copy(_pattern(), 0) is False and te._clipboard is None


def test_copy_with_one_limiter():
    p = _pattern(bars=2)
    p._tape[0] = [_note(2), _note(20)]
    te = TrackEditor()
    te.set_lim_left(16)
    te.copy(p, 0)
    assert sorted(te._clipboard.tape) == [(0, 0, 4)] and te._clipboard.range == (0, 16)


def test_remove_cuts_and_sets_clipboard():
    p = _pattern()
    p._tape[0] = [_note(2), _note(5), _note(12)]
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(7)
    plan = te.remove(p, 0, close=True)
    assert [e.time for e in p._tape[0]] == [2, 8] and plan.moved == 1
    assert sorted(te._clipboard.tape) == [(0, 0, 5)]


def test_remove_keeps_clipboard_when_range_empty():
    p = _pattern()
    p._tape[0] = [_note(5)]
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(7)
    te.copy(p, 0)
    before = te._clipboard
    p._tape[0] = [_note(12)]
    plan = te.remove(p, 0, close=True)
    assert te._clipboard is before and plan.is_empty()
    assert [e.time for e in p._tape[0]] == [8]      # le vide est refermé quand même


def test_remove_without_clipboard():
    p = _pattern()
    p._tape[0] = [_note(5)]
    te = TrackEditor()
    te.remove(p, 0, to_clipboard=False)
    assert te._clipboard is None and p._tape[0] == []


def test_remove_refused_range_changes_nothing():
    p = _pattern()
    p._tape[0] = [_note(5)]
    te = TrackEditor()
    te.set_lim_left(9)
    te.set_lim_right(3)
    assert te.remove(p, 0) is None and len(p._tape[0]) == 1 and te._clipboard is None


def test_remove_on_selected_tracks():
    p = _pattern()
    for t in range(3):
        p._tape[t] = [_note(5)]
    te = TrackEditor()
    te.select_one(0)
    te.toggle_track(2)
    te.remove(p, 1)
    assert [len(p._tape[t]) for t in range(3)] == [0, 1, 0]
    assert sorted(te._clipboard.tape) == [(0, 0, 5), (1, 0, 5)]
    assert te._clipboard.tracks == [0, 2]


def test_remove_passes_clip_info_and_tempo():
    p = _pattern(bpm=100)
    p._tape[0] = [_clip(2), _note(2, dur=5000)]
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(7)
    plan = te.remove(p, 0, clip_info=_info(), start_bpm=200)
    assert plan.clips_cut == 1
    assert [e.dur for e in p._tape[0] if e.etype == ETYPE_PATCH] == [150]   # 2 pas à 200 BPM


def _grid_times(p, t=0):
    return sorted((e.time, e.payload["pad"]) for e in p._tape[t] if e.etype == ETYPE_GRID)


def test_paste_replaces_only_copied_range():
    src, dst = _pattern(bars=2), _pattern(bars=2)
    src._tape[0] = [_grid(6, pad=1)]
    dst._tape[0] = [_grid(t) for t in (16, 21, 26)]
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(7)
    te.copy(src, 0)
    te.paste(dst, 0, dest_bar=1)
    assert _grid_times(dst) == [(16, 0), (22, 1), (26, 0)]


def test_paste_range_bounds():
    src, dst = _pattern(bars=2), _pattern(bars=2)
    src._tape[0] = [_grid(5, pad=1)]
    dst._tape[0] = [_grid(t) for t in (3, 4, 7, 8)]
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(7)
    te.copy(src, 0)
    te.paste(dst, 0, dest_bar=0)
    assert _grid_times(dst) == [(3, 0), (5, 1), (8, 0)]


def test_paste_old_clipboard_clears_whole_bars():
    dst = _pattern(bars=2)
    dst._tape[0] = [_grid(t) for t in (0, 15, 16)]
    te = TrackEditor()
    te._clipboard = _ClipboardData(1, 1, 16, {(0, 0, 4): [_grid(4, pad=1)]})
    assert te._clipboard.range is None
    te.paste(dst, 0, dest_bar=0)
    assert _grid_times(dst) == [(4, 1), (16, 0)]


def test_paste_merge_ignores_range():
    src, dst = _pattern(bars=2), _pattern(bars=2)
    src._tape[0] = [_grid(6, pad=1)]
    dst._tape[0] = [_grid(5)]
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(7)
    te.copy(src, 0)
    te.paste(dst, 0, dest_bar=0, merge=True)
    assert _grid_times(dst) == [(5, 0), (6, 1)]


def test_paste_clip_from_clipboard():
    src, dst = _pattern(), _pattern()
    src._tape[0] = [_clip(2)]
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(7)
    te.remove(src, 0, clip_info=_info())
    te.paste(dst, 1, dest_bar=2)
    assert _windows(dst._tape[1]) == [(36, 2 * STEP, 4 * STEP)]


# ----------------------------------------------------------------------
# Presse-papier dans l'état de l'Undo (ProjectMixin)
# ----------------------------------------------------------------------

def _roundtrip(cb):
    from ui.mw_project import ProjectMixin
    win = types.SimpleNamespace(_track_editor=types.SimpleNamespace(_clipboard=cb))
    d = ProjectMixin._clipboard_to_dict(win)
    win._track_editor._clipboard = None
    ProjectMixin._clipboard_from_dict(win, d)
    return d, win._track_editor._clipboard


def test_undo_state_keeps_clip_grid_duration_and_range():
    clip = _clip(4.0, start=100, length=900)
    clip.payload["gain"] = 0.7
    cb = _ClipboardData(1, 1, 16, {(0, 0, 4): [clip], (0, 0, 5): [_grid(5.25, pad=2, dur=330)]},
                        tracks=[3], range=(4, 8))
    d, back = _roundtrip(cb)
    assert d["range"] == [4, 8] and back.range == (4, 8) and back.tracks == [3]
    (c,) = back.tape[(0, 0, 4)]
    assert (c.etype, c.payload, c.time) == (ETYPE_AUDIO, clip.payload, 0.0)
    assert c.payload is not clip.payload
    (g,) = back.tape[(0, 0, 5)]
    assert (g.etype, g.dur, g.payload, g.time) == (ETYPE_GRID, 330, {"pad": 2, "vel": 100}, 0.25)


def test_undo_state_old_format_read():
    from ui.mw_project import ProjectMixin
    win = types.SimpleNamespace(_track_editor=types.SimpleNamespace(_clipboard=None))
    ProjectMixin._clipboard_from_dict(win, {
        "num_tracks": 1, "num_bars": 1, "num_steps": 16,
        "tape": [[ETYPE_GRID, 0, 0, 3, 1, 90, 0, 0.0]]})
    cb = win._track_editor._clipboard
    assert cb.range is None and cb.tracks == [0]
    (g,) = cb.tape[(0, 0, 3)]
    assert g.dur == 0 and g.payload == {"pad": 1, "vel": 90}


def test_undo_state_empty_clipboard():
    d, back = _roundtrip(None)
    assert d is None and back is None


def test_remove_on_last_track_of_pattern():
    p = _pattern(tracks=4)
    p._tape[3] = [_note(5), _note(12)]
    _apply(p, 4, 8, tracks=(3,), close=True)
    assert [e.time for e in p._tape[3]] == [8]
