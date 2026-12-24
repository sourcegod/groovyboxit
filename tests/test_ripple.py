#python3
"""
    File: tests/test_ripple.py
    Mode Ripple, données (Phase 9 étape 30c2, tests de 30c1 ; docs/DESIGN.md
    § Phase 9 étape 30a1 R2, R3, R5-R8, R10, R12, R13, Avancement 30c1) :
    - modes : normalize, label, mode_index ;
    - targets : Sur une piste, Sur toutes les pistes, hors Ripple (Ctrl+D),
      sélection, whole (toutes les pistes, une seule piste) ;
    - bar_round, shrunk_bars ;
    - plan_cut : refus, pattern intact, une partie des pistes (longueur,
      tempos, boucle, limiteurs inchangés), toutes les pistes (pattern
      raccourci à la mesure, tempos, tempo de départ, boucle, limiteurs) ;
      apply_cut ;
    - plan_push / apply_push : toutes les pistes (comme Insérer des mesures
      vides), une partie (allongé seulement si besoin, MAX_BARS) ;
    - time_insert.plan_insert_time(grow=False) ;
    - plages poussées par Ctrl+V (presse-papier des pistes, des événements) ;
    - TrackEditor.paste / paste_events(max_tracks=) ;
    - Pattern._ripple : défaut, .gvp (to_dict / from_dict, absent, inconnu),
      copy_from.
    Date: Thu, 24/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

import ripple
from pattern import ETYPE_CC, ETYPE_GRID, ETYPE_PATCH, Pattern, TapeEvent
from time_insert import plan_insert_time
from track_editor import TrackEditor, _ClipboardData, _EventClipboard


def N(t, note=60, dur=100):
    return TapeEvent(ETYPE_PATCH, dur=dur, payload={"note": note, "vel": 100}, time=t)


def _pat(bars=4, tracks=2):
    """Pattern de bars mesures de 16 pas, tracks pistes vides, 100 BPM."""
    p = Pattern()
    p._num_bars, p._num_steps, p._bpm = bars, 16, 100
    p._num_tracks = tracks
    p._tape = [[] for _ in range(tracks)]
    return p


def _times(p, t=0):
    return [ev.time for ev in p._tape[t]]


ALL_TRACKS = [0, 1]


# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------

def test_modes_and_labels():
    assert [m for m, _l in ripple.MODES] == [ripple.OFF, ripple.TRACK, ripple.ALL]
    assert ripple.label(ripple.OFF) == "Désactivé"
    assert ripple.label(ripple.TRACK) == "Sur une piste"
    assert ripple.label(ripple.ALL) == "Sur toutes les pistes"
    assert [ripple.mode_index(m) for m in ("off", "track", "all")] == [0, 1, 2]


@pytest.mark.parametrize("value", [None, "", "toutes", 1, "ALL"])
def test_normalize_unknown_is_off(value):
    assert ripple.normalize(value) == ripple.OFF
    assert ripple.label(value) == "Désactivé" and ripple.mode_index(value) == 0


def test_normalize_known():
    assert ripple.normalize("track") == "track" and ripple.normalize("all") == "all"


# ---------------------------------------------------------------------------
# targets
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("mode, sel, tracks, whole", [
    ("track", [], [1], False),
    ("track", [0, 1, 2], [1], False),                 # Sur une piste : la courante
    ("all", [], [0, 1, 2], True),
    ("all", [0, 2], [0, 2], False),
    ("all", [2, 0, 1], [0, 1, 2], True),
    ("off", [], [1], False),                           # Ctrl+D hors Ripple
    ("off", [0, 2], [0, 2], False),
    ("off", [0, 1, 2], [0, 1, 2], True),
    ("inconnu", [], [1], False),
])
def test_targets(mode, sel, tracks, whole):
    assert ripple.targets(mode, 1, sel, 3) == (tracks, whole)


def test_targets_single_track_pattern_is_whole():
    for mode in ("off", "track", "all"):
        assert ripple.targets(mode, 0, [], 1) == ([0], True)


def test_targets_ignores_tracks_outside_the_pattern():
    assert ripple.targets("all", 0, [1, 5, -1], 3) == ([1], False)


# ---------------------------------------------------------------------------
# Longueurs
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("steps, out", [(1, 16), (16, 16), (17, 32), (0, 16), (40, 48)])
def test_bar_round(steps, out):
    assert ripple.bar_round(steps, 16) == out


@pytest.mark.parametrize("total, removed, bars", [
    (64, 16, 3), (64, 8, 4), (64, 17, 3), (64, 63, 1), (64, 64, 1), (16, 16, 1)])
def test_shrunk_bars(total, removed, bars):
    assert ripple.shrunk_bars(total, removed, 16) == bars


# ---------------------------------------------------------------------------
# plan_cut
# ---------------------------------------------------------------------------

def test_plan_cut_refused_changes_nothing():
    p = _pat()
    p._tape[0] = [N(0), N(20)]
    plan = ripple.plan_cut(p, 8, 8, ALL_TRACKS, whole=True)
    assert plan.refused == "Plage vide"
    assert not ripple.apply_cut(p, plan)
    assert _times(p) == [0, 20] and p._num_bars == 4


def test_plan_cut_changes_nothing_before_apply():
    p = _pat()
    p._tape[0] = [N(0), N(20), N(40)]
    p.set_tempo_changes([(40, 120)])
    p._loop_start, p._loop_end = 16, 48
    ripple.plan_cut(p, 16, 32, ALL_TRACKS, whole=True, limiters=(16, 31))
    assert _times(p) == [0, 20, 40] and p._num_bars == 4
    assert p._tempo_changes == [(40, 120)] and (p._loop_start, p._loop_end) == (16, 48)


def test_partial_cut_keeps_length_tempos_loop_limiters():
    p = _pat()
    p._tape[0] = [N(0), N(20), N(40)]
    p._tape[1] = [N(40)]
    p.set_tempo_changes([(40, 120)])
    p._loop_start, p._loop_end = 16, 48
    plan = ripple.plan_cut(p, 16, 32, [0], whole=False, limiters=(16, 31))
    assert plan.refused is None and not plan.whole
    assert plan.num_bars == 4 and plan.shrunk == 0
    assert plan.tempo_changes is None and plan.bpm is None
    assert plan.loop == (16, 48) and plan.limiters == (16, 31)
    assert ripple.apply_cut(p, plan)
    assert _times(p, 0) == [0, 24] and _times(p, 1) == [40]   # suite reculée, autre piste intacte
    assert p._num_bars == 4 and p._tempo_changes == [(40, 120)]
    assert (p._loop_start, p._loop_end) == (16, 48)


def test_whole_cut_shrinks_the_pattern():
    p = _pat()
    p._tape[0] = [N(0), N(16), N(32), N(48)]
    p._tape[1] = [N(20), N(50)]
    plan = ripple.plan_cut(p, 16, 32, ALL_TRACKS, whole=True)
    assert plan.whole and plan.num_bars == 3 and plan.shrunk == 1
    ripple.apply_cut(p, plan)
    assert p._num_bars == 3
    assert _times(p, 0) == [0, 16, 32] and _times(p, 1) == [34]


def test_whole_cut_rounds_to_whole_bars():
    """8 pas coupés d'un pattern de 4 mesures : rien ne sort, longueur
    gardée (arrondie à la mesure entière)."""
    p = _pat()
    p._tape[0] = [N(60)]
    plan = ripple.plan_cut(p, 16, 24, ALL_TRACKS, whole=True)
    assert plan.num_bars == 4 and plan.shrunk == 0
    ripple.apply_cut(p, plan)
    assert _times(p) == [52] and p._num_bars == 4


def test_whole_cut_never_below_one_bar():
    p = _pat(bars=1)
    p._tape[0] = [N(4)]
    plan = ripple.plan_cut(p, 0, 16, ALL_TRACKS, whole=True)
    assert plan.num_bars == 1
    ripple.apply_cut(p, plan)
    assert p._num_bars == 1 and _times(p) == []


def test_whole_cut_tempos():
    """Avant G : gardé ; dans la plage : retiré, le dernier revient à G ;
    après F : reculé."""
    p = _pat()
    p.set_tempo_changes([(8, 90), (20, 120), (24, 130), (40, 80)])
    plan = ripple.plan_cut(p, 16, 32, ALL_TRACKS, whole=True)
    assert plan.tempo_changes == [(8, 90), (16, 130), (24, 80)] and plan.bpm is None
    ripple.apply_cut(p, plan)
    assert p._tempo_changes == [(8, 90), (16, 130), (24, 80)] and p._bpm == 100


def test_whole_cut_drops_a_tempo_already_past_the_end():
    p = _pat()
    p.set_tempo_changes([(8, 90), (80, 120)])       # au-delà des 64 pas
    plan = ripple.plan_cut(p, 16, 32, ALL_TRACKS, whole=True)
    assert plan.tempo_changes == [(8, 90)]


def test_whole_cut_tempo_already_at_g_is_kept():
    p = _pat()
    p.set_tempo_changes([(20, 120), (32, 90)])
    plan = ripple.plan_cut(p, 16, 32, ALL_TRACKS, whole=True)
    assert plan.tempo_changes == [(16, 90)]


def test_whole_cut_without_tempo_in_the_range():
    p = _pat()
    p.set_tempo_changes([(8, 90), (40, 120)])
    plan = ripple.plan_cut(p, 16, 32, ALL_TRACKS, whole=True)
    assert plan.tempo_changes == [(8, 90), (24, 120)]


def test_whole_cut_from_the_start_sets_the_start_tempo():
    p = _pat()
    p.set_tempo_changes([(4, 140), (40, 80)])
    plan = ripple.plan_cut(p, 0, 16, ALL_TRACKS, whole=True)
    assert plan.bpm == 140 and plan.tempo_changes == [(24, 80)]
    ripple.apply_cut(p, plan)
    assert p._bpm == 140 and p._tempo_changes == [(24, 80)]


@pytest.mark.parametrize("loop, after", [
    ((None, None), (None, None)),
    ((8, 40), (8, 24)),                   # fin après la plage : reculée
    ((20, 40), (16, 24)),                 # début dans la plage : à G
    ((40, 56), (24, 40)),                 # après la plage : reculée
    ((4, 12), (4, 12)),                   # avant : gardée
    ((16, 32), (None, None)),             # la plage elle-même : vide, retirée
    ((20, 28), (None, None)),             # dans la plage : vide
    ((0, 40), (None, 24)),                # début 0 = None
    ((8, None), (8, None)),               # fin du pattern : gardée
    ((40, None), (24, None)),
])
def test_whole_cut_loop(loop, after):
    p = _pat()
    p._loop_start, p._loop_end = loop
    plan = ripple.plan_cut(p, 16, 32, ALL_TRACKS, whole=True)
    assert plan.loop == after
    ripple.apply_cut(p, plan)
    assert (p._loop_start, p._loop_end) == after


def test_whole_cut_loop_end_at_the_new_end_becomes_none():
    p = _pat()
    p._loop_start, p._loop_end = 8, 64
    assert ripple.plan_cut(p, 16, 32, ALL_TRACKS, whole=True).loop == (8, None)


@pytest.mark.parametrize("lims, after", [
    ((None, None), (None, None)),
    ((16, 31), (None, None)),             # la plage coupée : vide, retirée
    ((8, 39), (8, 23)),
    ((20, 39), (16, 23)),                 # gauche dans la plage : à G
    ((40, 47), (24, 31)),
    ((4, 11), (4, 11)),
    ((40, None), (24, None)),
    ((None, 39), (None, 23)),
    ((None, 15), (None, 15)),
    ((8, 63), (8, 47)),                   # droit à la fin : à la nouvelle fin
    ((8, 70), (8, None)),                 # droit déjà hors du pattern : la fin
    ((8, 64), (8, None)),                 # juste après la fin : à la nouvelle fin, la fin
])
def test_whole_cut_limiters(lims, after):
    p = _pat()
    assert ripple.plan_cut(p, 16, 32, ALL_TRACKS, whole=True, limiters=lims).limiters == after


def test_whole_cut_right_limiter_inside_from_the_start():
    """Plage depuis 1:1:1, limiteur droit seul dedans : plus de plage."""
    p = _pat()
    assert ripple.plan_cut(p, 0, 16, ALL_TRACKS, whole=True, limiters=(None, 7)).limiters \
        == (None, None)


def test_whole_cut_left_limiter_stays_in_the_shorter_pattern():
    p = _pat(bars=2)
    plan = ripple.plan_cut(p, 0, 16, ALL_TRACKS, whole=True, limiters=(31, None))
    assert plan.num_bars == 1 and plan.limiters == (15, None)


def test_whole_cut_left_limiter_already_outside_is_removed():
    p = _pat(bars=2)
    plan = ripple.plan_cut(p, 0, 16, ALL_TRACKS, whole=True, limiters=(40, None))
    assert plan.limiters == (None, None)


def test_cut_counts_come_from_time_remove():
    p = _pat()
    p._tape[0] = [N(10, dur=5000), N(20), N(40)]
    plan = ripple.plan_cut(p, 16, 32, [0], whole=False)
    assert plan.remove.removed == 1 and plan.remove.notes_cut == 1
    assert plan.remove.moved == 1 and plan.remove.steps == 16


# ---------------------------------------------------------------------------
# plan_push
# ---------------------------------------------------------------------------

def test_whole_push_is_insert_time():
    p = _pat()
    p._tape[0] = [N(0), N(20)]
    p._tape[1] = [N(40)]
    p.set_tempo_changes([(20, 120)])
    p._loop_start, p._loop_end = 16, 48
    plan = ripple.plan_push(p, 16, 8, ALL_TRACKS, whole=True, limiters=(16, 31))
    assert plan.refused is None and plan.num_bars == 5
    assert plan.limiters == (24, 39) and plan.loop == (24, 56)
    assert ripple.apply_push(p, plan)
    assert _times(p, 0) == [0, 28] and _times(p, 1) == [48]
    assert p._num_bars == 5 and p._tempo_changes == [(28, 120)]
    assert (p._loop_start, p._loop_end) == (24, 56)


def test_partial_push_grows_only_if_needed():
    p = _pat()
    p._tape[0] = [N(0), N(20)]
    p.set_tempo_changes([(20, 120)])
    p._loop_start, p._loop_end = 16, 48
    plan = ripple.plan_push(p, 16, 8, [0], whole=False, limiters=(16, 31))
    assert plan.num_bars == 4                       # 28 < 64 : pas allongé
    assert plan.limiters == (16, 31) and plan.loop == (16, 48)
    ripple.apply_push(p, plan)
    assert _times(p) == [0, 28] and p._num_bars == 4
    assert p._tempo_changes == [(20, 120)] and (p._loop_start, p._loop_end) == (16, 48)


def test_partial_push_grows_to_keep_the_pushed_data():
    p = _pat()
    p._tape[0] = [N(60)]
    p._tape[1] = [N(63)]                            # piste non visée : sans effet
    plan = ripple.plan_push(p, 16, 8, [0], whole=False)
    assert plan.num_bars == 5                       # 68 : 5e mesure
    ripple.apply_push(p, plan)
    assert _times(p) == [68] and p._num_bars == 5 and _times(p, 1) == [63]


def test_partial_push_to_the_first_step_of_a_bar():
    """Note poussée pile au pas 64 (1re de la 5e mesure) : 5 mesures."""
    p = _pat()
    p._tape[0] = [N(60)]
    assert ripple.plan_push(p, 16, 4, [0], whole=False).num_bars == 5
    assert ripple.plan_push(p, 16, 3, [0], whole=False).num_bars == 4


def test_partial_push_counts_only_data_at_or_after_the_point():
    p = _pat()
    p._tape[0] = [N(60)]
    assert ripple.plan_push(p, 62, 8, [0], whole=False).num_bars == 4


def test_partial_push_without_data_after_the_point():
    p = _pat()
    p._tape[0] = [N(4)]
    plan = ripple.plan_push(p, 16, 64, [0], whole=False)
    assert plan.refused is None and plan.num_bars == 4


def test_partial_push_not_refused_by_the_length_of_the_push():
    """Près de MAX_BARS : grow faux ne compte que la suite poussée."""
    p = _pat(bars=Pattern.MAX_BARS - 1)
    p._tape[0] = [N(0)]
    plan = ripple.plan_push(p, 16, 32, [0], whole=False)
    assert plan.refused is None and plan.num_bars == Pattern.MAX_BARS - 1
    assert ripple.plan_push(p, 16, 32, ALL_TRACKS, whole=True).refused is not None


def test_partial_push_beyond_max_bars_is_refused():
    p = _pat(bars=Pattern.MAX_BARS)
    p._tape[0] = [N(Pattern.MAX_BARS * 16 - 1)]
    plan = ripple.plan_push(p, 0, 16, [0], whole=False)
    assert plan.refused == "Plus de %d mesures" % Pattern.MAX_BARS
    assert not ripple.apply_push(p, plan)


def test_insert_time_grow_true_is_unchanged():
    p = _pat()
    assert plan_insert_time(p, 16, 8, [0]).num_bars == 5
    assert plan_insert_time(p, 16, 8, [0], grow=False).num_bars == 4


# ---------------------------------------------------------------------------
# Plages poussées par Ctrl+V
# ---------------------------------------------------------------------------

def test_track_paste_span_with_a_range():
    cb = _ClipboardData(1, 2, 16, {}, range=(4, 20))
    assert ripple.track_paste_span(cb, 3, 16) == (52, 16)


def test_track_paste_span_whole_bars():
    cb = _ClipboardData(1, 2, 16, {})
    assert ripple.track_paste_span(cb, 1, 16) == (16, 32)


def test_event_paste_span():
    cb = _EventClipboard([{"rel_track": 0, "rel_offset": 3}], length=10)
    assert ripple.event_paste_span(cb, 12.0) == (12, 10)


# ---------------------------------------------------------------------------
# Collage limité à des pistes (Sur une piste, R7)
# ---------------------------------------------------------------------------

def test_paste_max_tracks():
    p = _pat(tracks=3)
    te = TrackEditor()
    te._clipboard = _ClipboardData(2, 1, 16, {(0, 0, 2): [N(2)], (1, 0, 3): [N(3)]},
                                   range=(0, 16))
    te.paste(p, 0, dest_bar=1, max_tracks=1)
    assert _times(p, 0) == [18] and _times(p, 1) == []
    q = _pat(tracks=3)
    te.paste(q, 0, dest_bar=1)
    assert _times(q, 0) == [18] and _times(q, 1) == [19]


def test_paste_events_max_tracks():
    p = _pat(tracks=3)
    p._tape[1] = [N(5)]
    te = TrackEditor()
    te._event_clipboard = _EventClipboard(
        [{"rel_track": 0, "rel_offset": 0, "tape": N(0)},
         {"rel_track": 1, "rel_offset": 1, "tape": N(1)}], length=4)
    assert te.paste_events(p, 0, 4, max_tracks=1) == 1
    assert _times(p, 0) == [4] and _times(p, 1) == [5]   # 2e piste : rien retiré ni posé
    q = _pat(tracks=3)
    q._tape[1] = [N(5)]
    assert te.paste_events(q, 0, 4) == 2
    assert _times(q, 1) == [5]                      # retiré [4, 8[ puis posé à 5


# ---------------------------------------------------------------------------
# Pattern._ripple (R3)
# ---------------------------------------------------------------------------

def test_pattern_default_is_off():
    assert Pattern()._ripple == ripple.OFF


@pytest.mark.parametrize("mode", ["off", "track", "all"])
def test_pattern_saved_and_read(mode):
    p = Pattern()
    p._ripple = mode
    d = p.to_dict()
    assert d["ripple"] == mode
    q = Pattern()
    q.from_dict(d)
    assert q._ripple == mode


@pytest.mark.parametrize("value", [None, "toutes", 3])
def test_pattern_absent_or_unknown_is_off(value):
    d = Pattern().to_dict()
    if value is None:
        del d["ripple"]
    else:
        d["ripple"] = value
    q = Pattern()
    q._ripple = "all"
    q.from_dict(d)
    assert q._ripple == ripple.OFF


def test_copy_from_does_not_copy_the_mode():
    src, dst = Pattern(), Pattern()
    src._ripple = "all"
    dst.copy_from(src)
    assert dst._ripple == ripple.OFF


def test_grid_and_cc_follow_the_cut():
    """Tous les types reculent (time_remove)."""
    p = _pat(tracks=1)
    p._tape[0] = [TapeEvent(ETYPE_GRID, payload={"pad": 0, "vel": 100}, time=40),
                  TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 1}, time=40.5)]
    plan = ripple.plan_cut(p, 16, 32, [0], whole=True)
    ripple.apply_cut(p, plan)
    assert _times(p) == [24, 24.5] and p._num_bars == 3
