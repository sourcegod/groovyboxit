#python3
"""
    File: tests/test_controller_series.py
    Série de contrôleurs, données (Phase 9 étape 26e1, tests de 26d1 ;
    docs/DESIGN.md § Phase 9 étape 26a1 S2 à S10, Avancement 26d1) :
    - tick_steps : 480 ticks par noire, selon la signature ;
    - curve_x : bornes, Linéaire, Exponentielle lente puis rapide,
      Logarithmique son inverse, courbe inconnue ;
    - series_points : première valeur au début, dernière exactement à la
      fin, valeurs dans l'ordre, chaque valeur au tick où la courbe
      l'atteint, au plus un point par tick (la plus avancée l'emporte, la
      première et la dernière restent), plage courte, valeurs égales,
      séries décroissantes ; palier (0, 10… 120, 127, décroissant, plus
      grand que l'écart) ;
    - plan_series : refus avant tout changement (type, courbe, numéro,
      canal, valeurs, palier, plage, pistes), pistes filtrées et triées,
      remplacés comptés (type, canal, numéro, bornes incluses), entête de
      banque signalée ;
    - apply_series : refusé sans effet, événements remplacés, autres
      gardés, payload par type, piste triée, nouvelles listes, autres
      pistes intactes, même plan sur deux patterns, entête remplacée.
    Date: Sun, 20/12/2026
    Author: Coolbrother
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

import controller_series as cs
from controller_series import (BEND, CC, EXPONENTIAL, LINEAR, LOGARITHMIC, PGM, apply_series,
                               curve_x, plan_series, series_points, tick_steps)
from pattern import (ETYPE_BEND, ETYPE_CC, ETYPE_PATCH, ETYPE_PGM, Pattern, TapeEvent,
                     bank_header)

TICK = 4 / 480                              # 4/4, 16 pas : une noire = 4 pas


def _pattern(bars=2, steps=16, tracks=None):
    p = Pattern()
    p.resize(bars, steps)
    if tracks is not None:
        p._ensure_track_count(tracks)
    return p


def _values(points):
    return [v for _t, v in points]


def _times(points):
    return [t for t, _v in points]


# ----------------------------------------------------------------------
# tick_steps, curve_x
# ----------------------------------------------------------------------

def test_constants():
    assert cs.TICKS_PER_QUARTER == 480 and cs.CURVE_K == 4.0
    assert cs.KINDS == (CC, BEND, PGM) and cs.CURVES == (LINEAR, EXPONENTIAL, LOGARITHMIC)
    assert cs.VALUE_RANGES == {CC: (0, 127), BEND: (-8192, 8191), PGM: (0, 127)}
    assert cs.ETYPES == {CC: ETYPE_CC, BEND: ETYPE_BEND, PGM: ETYPE_PGM}


def test_tick_steps():
    assert tick_steps(_pattern()) == pytest.approx(TICK)
    p = _pattern(steps=32)
    assert tick_steps(p) == pytest.approx(8 / 480)
    p = _pattern(steps=12)
    p.set_signature(6, 8)
    assert tick_steps(p) == pytest.approx(p.steps_per_quarter() / 480)


@pytest.mark.parametrize("curve", [LINEAR, EXPONENTIAL, LOGARITHMIC])
def test_curve_ends(curve):
    assert curve_x(curve, 0) == pytest.approx(0)
    assert curve_x(curve, 1) == pytest.approx(1)


def test_linear_is_identity():
    assert [curve_x(LINEAR, y) for y in (0.1, 0.5, 0.9)] == [0.1, 0.5, 0.9]


def test_exponential_slow_then_fast():
    """Lente puis rapide : la moitié des valeurs est atteinte tard."""
    span = math.exp(4) - 1
    assert curve_x(EXPONENTIAL, 0.5) == pytest.approx(math.log(1 + 0.5 * span) / 4)
    assert curve_x(EXPONENTIAL, 0.5) > 0.8


def test_logarithmic_fast_then_slow():
    assert curve_x(LOGARITHMIC, 0.5) == pytest.approx((math.exp(2) - 1) / (math.exp(4) - 1))
    assert curve_x(LOGARITHMIC, 0.5) < 0.2


@pytest.mark.parametrize("y", [0.1, 0.37, 0.8])
def test_logarithmic_is_the_inverse(y):
    x = curve_x(EXPONENTIAL, y)
    assert curve_x(LOGARITHMIC, x) == pytest.approx(y)


@pytest.mark.parametrize("curve", [LINEAR, EXPONENTIAL, LOGARITHMIC])
def test_curves_increase(curve):
    xs = [curve_x(curve, k / 20) for k in range(21)]
    assert xs == sorted(xs) and len(set(xs)) == 21


def test_unknown_curve():
    with pytest.raises(ValueError):
        curve_x("sine", 0.5)


# ----------------------------------------------------------------------
# series_points
# ----------------------------------------------------------------------

def test_linear_one_bar():
    pts = series_points(0, 16, 0, 127, LINEAR, TICK)
    assert _values(pts) == list(range(128))
    assert pts[0] == (0, 0) and pts[-1] == (16, 127)
    for k, (t, v) in enumerate(pts[1:-1], 1):
        assert t == pytest.approx(round(k / 127 * 16 / TICK) * TICK)


def test_starts_and_ends_exactly():
    pts = series_points(3.5, 9.25, 10, 90, EXPONENTIAL, TICK)
    assert pts[0] == (3.5, 10) and pts[-1] == (9.25, 90)


def test_points_on_ticks_from_the_start():
    for t, _v in series_points(2.5, 7, 0, 127, LOGARITHMIC, TICK)[:-1]:
        idx = (t - 2.5) / TICK
        assert idx == pytest.approx(round(idx))


@pytest.mark.parametrize("curve", [LINEAR, EXPONENTIAL, LOGARITHMIC])
def test_ordered_and_at_most_one_per_tick(curve):
    pts = series_points(0, 1, 0, 127, curve, TICK)
    times = _times(pts)
    assert all(b - a > TICK / 2 for a, b in zip(times, times[1:]))
    values = _values(pts)
    assert values == sorted(values) and len(set(values)) == len(values)


def test_more_values_than_ticks_keeps_the_most_advanced():
    """8 ticks pour 128 valeurs : le plus avancé de chaque tick."""
    pts = series_points(0, 8 * TICK, 0, 127, LINEAR, TICK)
    assert len(pts) == 9
    assert pts[0] == (0, 0) and pts[-1] == (8 * TICK, 127)
    for t, v in pts[1:-1]:
        k = round(t / TICK)
        assert v == max(j for j in range(128) if round(j / 127 * 8) == k)


def test_shorter_than_a_tick():
    """Toutes les valeurs sur le premier tick ou la fin : 2 points."""
    assert series_points(0, TICK / 3, 0, 127, LINEAR, TICK) == [(0, 0), (TICK / 3, 127)]


def test_first_value_never_overwritten():
    pts = series_points(0, 2 * TICK, 0, 127, LOGARITHMIC, TICK)
    assert pts[0] == (0, 0)


def test_last_value_wins_the_end_tick():
    pts = series_points(0, 2 * TICK, 0, 127, LINEAR, TICK)
    # 32 à 95 tombent sur le tick 1 : 95 l'emporte ; 96 à 126 sur la fin
    assert pts == [(0, 0), (pytest.approx(TICK), 95), (2 * TICK, 127)]


def test_end_between_two_ticks():
    end = 3.5 * TICK
    pts = series_points(0, end, 0, 127, LINEAR, TICK)
    assert pts[-1] == (end, 127) and all(t < end for t in _times(pts[:-1]))


@pytest.mark.parametrize("ticks", [3.4, 3.5, 7.2, 100.3])
def test_end_value_only_once(ticks):
    """Fin juste après un tick : la valeur d'arrivée n'est posée qu'à la
    fin, jamais aussi sur le tick d'avant."""
    end = ticks * TICK
    for step in (1, 10):
        pts = series_points(0, end, 0, 127, LINEAR, TICK, step)
        assert _values(pts).count(127) == 1 and pts[-1] == (end, 127)


def test_equal_values_one_at_each_end():
    assert series_points(4, 8, 64, 64, LINEAR, TICK) == [(4, 64), (8, 64)]


def test_one_apart():
    assert series_points(0, 16, 10, 11, LINEAR, TICK) == [(0, 10), (16, 11)]


def test_decreasing_series():
    pts = series_points(0, 16, 127, 0, LINEAR, TICK)
    assert _values(pts) == list(range(127, -1, -1))
    assert _times(pts) == _times(series_points(0, 16, 0, 127, LINEAR, TICK))


def test_decreasing_keeps_the_curve_shape():
    up = series_points(0, 16, 0, 127, EXPONENTIAL, TICK)
    down = series_points(0, 16, 127, 0, EXPONENTIAL, TICK)
    assert _times(up) == _times(down)
    assert _values(down) == [127 - v for v in _values(up)]


def test_exponential_changes_late_logarithmic_early():
    exp = series_points(0, 16, 0, 127, EXPONENTIAL, TICK)
    log = series_points(0, 16, 0, 127, LOGARITHMIC, TICK)
    half = lambda pts: [v for t, v in pts if t <= 8]           # noqa: E731
    assert max(half(exp)) < 30 and max(half(log)) > 100


def test_pitch_bend_one_per_tick():
    pts = series_points(0, 4, 8191, -8192, LINEAR, TICK)
    assert len(pts) == 481
    assert pts[0] == (0, 8191) and pts[-1] == (4, -8192)


# ----------------------------------------------------------------------
# Palier
# ----------------------------------------------------------------------

def test_step_ten():
    pts = series_points(0, 16, 0, 127, LINEAR, TICK, step=10)
    assert _values(pts) == [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 127]
    for t, v in pts[1:-1]:
        assert t == pytest.approx(round(v / 127 * 16 / TICK) * TICK)


def test_step_ten_decreasing():
    pts = series_points(0, 16, 127, 0, LINEAR, TICK, step=10)
    assert _values(pts) == [127, 117, 107, 97, 87, 77, 67, 57, 47, 37, 27, 17, 7, 0]


def test_step_dividing_the_span():
    assert _values(series_points(0, 16, 0, 100, LINEAR, TICK, step=25)) == [0, 25, 50, 75, 100]


def test_step_larger_than_the_gap():
    assert series_points(0, 16, 0, 5, LINEAR, TICK, step=10) == [(0, 0), (16, 5)]


def test_step_one_is_the_default():
    assert series_points(0, 16, 0, 127, EXPONENTIAL, TICK, step=1) == \
        series_points(0, 16, 0, 127, EXPONENTIAL, TICK)


def test_step_follows_the_curve():
    pts = series_points(0, 16, 0, 120, EXPONENTIAL, TICK, step=60)
    assert _values(pts) == [0, 60, 120]
    assert pts[1][0] == pytest.approx(round(curve_x(EXPONENTIAL, 0.5) * 16 / TICK) * TICK)


# ----------------------------------------------------------------------
# plan_series : refus
# ----------------------------------------------------------------------

def _plan(p=None, kind=CC, start=0, end=16, v_from=0, v_to=127, tracks=(0,), **kw):
    p = p or _pattern(tracks=1)
    kw.setdefault("number", 7 if kind == CC else None)
    return plan_series(p, kind, start, end, v_from, v_to, list(tracks), **kw)


@pytest.mark.parametrize("args, message", [
    (dict(kind="at"), "Type d'événement inconnu"),
    (dict(curve="sine"), "Courbe inconnue"),
    (dict(number=128), "Numéro de contrôleur hors de 0 à 127"),
    (dict(number=-1), "Numéro de contrôleur hors de 0 à 127"),
    (dict(number=None), "Numéro de contrôleur hors de 0 à 127"),
    (dict(number=7.0), "Numéro de contrôleur hors de 0 à 127"),
    (dict(channel=16), "Canal hors de 1 à 16"),
    (dict(channel=-1), "Canal hors de 1 à 16"),
    (dict(channel=True), "Canal hors de 1 à 16"),
    (dict(v_to=128), "Valeurs hors de 0 à 127"),
    (dict(v_from=-1), "Valeurs hors de 0 à 127"),
    (dict(v_from=1.0), "Valeurs hors de 0 à 127"),
    (dict(kind=BEND, v_from=-8193), "Valeurs hors de -8192 à 8191"),
    (dict(kind=BEND, v_to=8192), "Valeurs hors de -8192 à 8191"),
    (dict(kind=PGM, v_to=128), "Valeurs hors de 0 à 127"),
    (dict(step=0), "Palier hors de 1 à 127"),
    (dict(step=128), "Palier hors de 1 à 127"),
    (dict(step=2.0), "Palier hors de 1 à 127"),
    (dict(kind=BEND, v_from=0, v_to=0, step=16384), "Palier hors de 1 à 16383"),
    (dict(start=8, end=8), "Début à la fin ou après"),
    (dict(start=9, end=8), "Début à la fin ou après"),
    (dict(start=-1), "Plage hors du pattern"),
    (dict(end=33), "Plage hors du pattern"),
    (dict(tracks=()), "Aucune piste"),
    (dict(tracks=(99, -1)), "Aucune piste"),
])
def test_refusals(args, message):
    p = _pattern(tracks=1)
    p._tape[0].append(TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 1}, time=4))
    before = list(p._tape[0])
    plan = _plan(p, **args)
    assert plan.refused == message and plan.points == [] and plan.replaced == 0
    assert apply_series(p, plan) is False and p._tape[0] == before


def test_accepted_limits():
    p = _pattern(tracks=1)
    assert _plan(p, number=0, channel=15, v_from=127, v_to=0, step=127).refused is None
    assert _plan(p, kind=BEND, v_from=-8192, v_to=8191, step=16383).refused is None
    assert _plan(p, start=0, end=32).refused is None                 # fin du pattern
    assert _plan(p, kind=PGM, number=999).refused is None             # numéro ignoré


def test_plan_records_the_request():
    plan = _plan(_pattern(tracks=4), start=2, end=10, v_from=5, v_to=50, tracks=(3, 1, 99, 1),
                 number=74, channel=4, curve=LOGARITHMIC, step=5)
    assert (plan.kind, plan.number, plan.channel, plan.start, plan.end) == (CC, 74, 4, 2, 10)
    assert (plan.v_from, plan.v_to, plan.step, plan.curve) == (5, 50, 5, LOGARITHMIC)
    assert plan.tracks == [1, 3] and plan.refused is None
    assert plan.points == series_points(2, 10, 5, 50, LOGARITHMIC, TICK, 5)


def test_number_only_for_cc():
    assert _plan(kind=BEND, v_from=0, v_to=10).number is None
    assert _plan(kind=PGM).number is None


def test_plan_changes_nothing():
    p = _pattern(tracks=1)
    p._tape[0].append(TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 1}, time=4))
    tape = p._tape
    events = list(p._tape[0])
    _plan(p)
    assert p._tape is tape and p._tape[0] == events


# ----------------------------------------------------------------------
# Remplacés et entête
# ----------------------------------------------------------------------

def _cc(time, num=7, channel=0, value=1):
    return TapeEvent(ETYPE_CC, channel=channel, payload={"cc_num": num, "value": value},
                     time=time)


def _full_pattern():
    p = _pattern(tracks=3)
    p._tape[0] = [
        _cc(1.9),                                          # avant
        _cc(2), _cc(5.5), _cc(10),                         # bornes et dedans
        _cc(10.01),                                        # après
        _cc(5, num=10),                                    # autre numéro
        _cc(5, channel=3),                                 # autre canal
        TapeEvent(ETYPE_BEND, payload={"value": 4}, time=5),
        TapeEvent(ETYPE_PGM, payload={"program": 4}, time=5),
        TapeEvent(ETYPE_PATCH, dur=3, payload={"note": 60, "vel": 90}, time=6),
    ]
    p._tape[1] = [_cc(6), TapeEvent(ETYPE_BEND, payload={"value": 4}, time=6)]
    p._tape[2] = [_cc(6)]
    return p


def test_replaced_counts_same_cc_range_any_channel():
    """CC 7 : le canal de l'événement ne compte pas (il sonne sur celui de
    la piste, avenant 26f2) — le CC 7 du canal 4 est remplacé aussi."""
    p = _full_pattern()
    assert _plan(p, start=2, end=10, tracks=(0,)).replaced == 4
    assert _plan(p, start=2, end=10, tracks=(0, 1)).replaced == 5
    assert _plan(p, start=2, end=10, tracks=(0,), channel=3).replaced == 4
    assert _plan(p, start=2, end=10, tracks=(0,), channel=None).replaced == 4
    assert _plan(p, start=2, end=10, tracks=(0,), number=10).replaced == 1
    assert _plan(p, start=2, end=10, tracks=(0,), number=11).replaced == 0


@pytest.mark.parametrize("kind, number, matters", [
    (CC, 0, True), (CC, 32, True), (CC, 7, False), (CC, 1, False), (BEND, None, False),
    (PGM, None, True),
])
def test_channel_matters(kind, number, matters):
    assert cs.channel_matters(kind, number) is matters


def test_bank_select_and_program_compare_the_channel():
    p = _pattern(tracks=1)
    p._tape[0] = [_cc(5, num=0, channel=3), _cc(5, num=0, channel=0),
                  TapeEvent(ETYPE_PGM, channel=3, payload={"program": 1}, time=5),
                  TapeEvent(ETYPE_PGM, channel=0, payload={"program": 1}, time=5)]
    assert _plan(p, number=0, channel=3).replaced == 1
    assert _plan(p, kind=PGM, channel=3).replaced == 1
    assert _plan(p, kind=PGM, channel=None, track_channels={0: 0}).replaced == 1


def test_bend_replaced_on_any_channel():
    p = _pattern(tracks=1)
    p._tape[0] = [TapeEvent(ETYPE_BEND, channel=c, payload={"value": 1}, time=5)
                  for c in (0, 3, 9)]
    assert _plan(p, kind=BEND, v_from=0, v_to=10, channel=3).replaced == 3


# ----------------------------------------------------------------------
# Canal de chaque piste (avenant 26f2)
# ----------------------------------------------------------------------

def test_each_track_its_own_channel():
    p = _pattern(tracks=3)
    plan = _plan(p, tracks=(0, 2), channel=None, track_channels={0: 4, 2: 9, 1: 7})
    assert plan.refused is None and plan.channel is None
    assert plan.channels == {0: 4, 2: 9}
    apply_series(p, plan)
    assert {ev.channel for ev in p._tape[0]} == {4} and {ev.channel for ev in p._tape[2]} == {9}
    assert p._tape[1] == []


def test_each_track_channel_missing_is_zero():
    plan = _plan(_pattern(tracks=2), tracks=(0, 1), channel=None, track_channels={1: 5})
    assert plan.channels == {0: 0, 1: 5}
    assert _plan(_pattern(tracks=1), channel=None).channels == {0: 0}


@pytest.mark.parametrize("bad", [16, -1, None, 2.0, True])
def test_each_track_channel_out_of_range_refused(bad):
    plan = _plan(_pattern(tracks=1), channel=None, track_channels={0: bad})
    assert plan.refused == "Canal hors de 1 à 16" and plan.points == []


def test_one_channel_for_every_track():
    plan = _plan(_pattern(tracks=3), tracks=(0, 1), channel=6, track_channels={0: 1, 1: 2})
    assert plan.channels == {0: 6, 1: 6}


def test_each_track_program_replaces_its_own_channel():
    """Program Change, canal de chaque piste : le Program Change de chaque
    piste sur son canal est remplacé, pas celui d'un autre canal."""
    p = _pattern(tracks=2)
    p._tape[0] = [TapeEvent(ETYPE_PGM, channel=2, payload={"program": 40}, time=0)]
    p._tape[1] = [TapeEvent(ETYPE_PGM, channel=5, payload={"program": 40}, time=0),
                  TapeEvent(ETYPE_PGM, channel=2, payload={"program": 40}, time=0)]
    plan = _plan(p, kind=PGM, start=0, end=8, v_from=10, v_to=12, tracks=(0, 1),
                 channel=None, track_channels={0: 2, 1: 5})
    assert plan.replaced == 2 and plan.header
    apply_series(p, plan)
    assert bank_header(p._tape[0])[:2] == (2, 10)
    assert any(ev.channel == 2 and ev.payload["program"] == 40 for ev in p._tape[1])
    assert {ev.channel for ev in p._tape[1] if ev.payload["program"] != 40} == {5}


def test_replaced_bend_and_program_ignore_the_number():
    p = _full_pattern()
    assert _plan(p, kind=BEND, start=2, end=10, v_from=0, v_to=10, tracks=(0, 1)).replaced == 2
    assert _plan(p, kind=PGM, start=2, end=10, tracks=(0, 1, 2)).replaced == 1


@pytest.mark.parametrize("args, header", [
    (dict(kind=PGM), True), (dict(number=0), True), (dict(number=32), True),
    (dict(number=7), False), (dict(kind=BEND, v_from=0, v_to=5), False),
    (dict(kind=PGM, start=1), False), (dict(number=0, start=1), False),
])
def test_header_flag(args, header):
    assert _plan(**args).header is header


# ----------------------------------------------------------------------
# apply_series
# ----------------------------------------------------------------------

def test_apply_replaces_and_keeps_the_rest():
    p = _full_pattern()
    kept = [ev for i, ev in enumerate(p._tape[0]) if i not in (1, 2, 3, 6)]   # 6 : CC 7 canal 4
    other = list(p._tape[2])
    plan = _plan(p, start=2, end=10, v_from=0, v_to=127, tracks=(0, 1), step=10)
    assert apply_series(p, plan) is True
    track = p._tape[0]
    series = [ev for ev in track if ev.etype == ETYPE_CC and ev.channel == 0
              and ev.payload["cc_num"] == 7 and 2 <= ev.time <= 10]
    assert [(ev.time, ev.payload["value"]) for ev in series] == plan.points
    assert all(any(ev is k for ev in track) for k in kept)
    assert len(track) == len(kept) + len(plan.points)
    assert [ev.time for ev in track] == sorted(ev.time for ev in track)
    assert len(p._tape[2]) == 1 and p._tape[2][0] is other[0]
    track1 = p._tape[1]
    assert len(track1) == 1 + len(plan.points)                  # CC 6 remplacé, bend gardé


@pytest.mark.parametrize("kind, payload_key, args", [
    (CC, "value", dict(number=74, channel=5)),
    (BEND, "value", dict(v_from=-100, v_to=100, channel=5)),
    (PGM, "program", dict(v_from=3, v_to=6, channel=5)),
])
def test_payload_and_channel_by_type(kind, payload_key, args):
    p = _pattern(tracks=1)
    plan = _plan(p, kind=kind, **args)
    apply_series(p, plan)
    events = p._tape[0]
    assert [ev.etype for ev in events] == [cs.ETYPES[kind]] * len(plan.points)
    assert all(ev.channel == 5 and ev.dur == 0 for ev in events)
    assert [(ev.time, ev.payload[payload_key]) for ev in events] == plan.points
    if kind == CC:
        assert all(ev.payload == {"cc_num": 74, "value": ev.payload["value"]} for ev in events)
    else:
        assert all(set(ev.payload) == {payload_key} for ev in events)


def test_apply_new_lists():
    """Listes neuves posées d'un coup (lecture en cours) ; événements des
    autres pistes : les mêmes objets."""
    p = _full_pattern()
    tape, track2 = p._tape, p._tape[2]
    apply_series(p, _plan(p, tracks=(0,)))
    assert p._tape is not tape and p._tape[2] is not track2
    assert p._tape[2] == track2 and p._tape[2][0] is track2[0]
    assert len(tape[0]) == 10                                  # ancienne liste intacte


def test_same_plan_on_two_patterns():
    p1, p2 = _full_pattern(), _full_pattern()
    plan = _plan(p1, start=2, end=10, tracks=(0, 1))
    apply_series(p1, plan)
    apply_series(p2, plan)
    assert [(ev.time, ev.etype, ev.payload) for ev in p1._tape[0]] == \
        [(ev.time, ev.etype, ev.payload) for ev in p2._tape[0]]


def test_track_missing_from_the_pattern_skipped():
    p1 = _pattern(tracks=3)
    plan = _plan(p1, tracks=(0, 2))
    p2 = _pattern()
    p2._tape = [[]]
    assert apply_series(p2, plan) is True
    assert len(p2._tape) == 1 and len(p2._tape[0]) == len(plan.points)


def test_series_replaces_the_bank_header():
    p = _pattern(tracks=1)
    p._tape[0] = [TapeEvent(ETYPE_PGM, channel=2, payload={"program": 40}, time=0),
                  TapeEvent(ETYPE_PATCH, dur=4, channel=2, payload={"note": 60, "vel": 90},
                            time=0)]
    plan = _plan(p, kind=PGM, start=0, end=8, v_from=10, v_to=12, channel=2)
    assert plan.header and plan.replaced == 1
    apply_series(p, plan)
    assert bank_header(p._tape[0])[:2] == (2, 10)
    assert sum(ev.etype == ETYPE_PGM for ev in p._tape[0]) == 3


def test_header_on_another_channel_kept():
    p = _pattern(tracks=1)
    p._tape[0] = [TapeEvent(ETYPE_PGM, channel=2, payload={"program": 40}, time=0)]
    apply_series(p, _plan(p, kind=PGM, start=0, end=8, v_from=10, v_to=12, channel=0))
    assert any(ev.channel == 2 and ev.payload["program"] == 40 for ev in p._tape[0])


def test_apply_under_the_lock():
    p = _pattern(tracks=1)
    held = []

    class Lock:
        def __enter__(self):
            held.append(True)

        def __exit__(self, *a):
            held.append(False)
    p._lock = Lock()
    apply_series(p, _plan(p))
    assert held == [True, False]
