#python3
"""
    File: tests/test_track_editor.py
    Tests unitaires — TrackEditor (sélection multi-pistes + copier/couper/coller/effacer)
    Date: Mon, 15/06/2026
    Author: Coolbrother
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from pattern import Pattern, TapeEvent, ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH, ETYPE_CC, ETYPE_PGM, ETYPE_BEND
from track_editor import TrackEditor
from tape_test_utils import tape_at, has_tape_at, set_tape_at, add_tape_at


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pattern(num_tracks=4, num_bars=2, num_steps=16):
    p = Pattern()
    p._num_tracks = num_tracks
    p._num_bars   = num_bars
    p._num_steps  = num_steps
    p._tape      = [[] for _ in range(num_tracks)]
    return p


def _fill_track(pattern, track_idx, value=100):
    """Met toutes les cellules d'une piste à `value`."""
    for pad in range(pattern._num_pads):
        for bar in range(pattern._num_bars):
            for step in range(pattern._num_steps):
                pattern.set_cell(track_idx, pad, bar, step, value)


def _track_sum(pattern, track_idx):
    return sum(vel for _, _, _, _, vel in pattern.iter_grid(track=track_idx))


def _bar_sum(pattern, track_idx, bar_idx):
    return sum(
        pattern.get_cell(track_idx, pad, bar_idx, step)
        for pad in range(pattern._num_pads)
        for step in range(pattern._num_steps)
    )


def _bars_sum(pattern, track_idx, bars):
    return sum(_bar_sum(pattern, track_idx, b) for b in bars)


def _clip_cell(cb, rel_track, pad, bar, step):
    """Vélocité d'une note G dans le presse-papier (clipboard.tape)."""
    for ev in cb.tape.get((rel_track, bar, step), []):
        if ev.etype == ETYPE_GRID and ev.payload.get("pad") == pad:
            return ev.payload.get("vel")
    return 0


# ---------------------------------------------------------------------------
# Tests sélection
# ---------------------------------------------------------------------------

def test_select_all():
    te = TrackEditor()
    te.select_all(4)
    assert te._sel_tracks == {0, 1, 2, 3}


def test_select_all_then_clear():
    te = TrackEditor()
    te.select_all(3)
    te.clear_selection()
    assert te._sel_tracks == set()


def test_select_one():
    te = TrackEditor()
    te.select_one(2)
    assert te._sel_tracks == {2}


def test_clear_selection():
    te = TrackEditor()
    te.select_one(1)
    te.clear_selection()
    assert te._sel_tracks == set()


def test_toggle_track_add_remove():
    te = TrackEditor()
    te.toggle_track(3)
    assert 3 in te._sel_tracks
    te.toggle_track(3)
    assert 3 not in te._sel_tracks


def test_is_selected():
    te = TrackEditor()
    te.select_one(0)
    assert te.is_selected(0)
    assert not te.is_selected(1)


def test_has_multi_selection():
    te = TrackEditor()
    assert not te.has_multi_selection()
    te.select_one(0)
    assert not te.has_multi_selection()
    te.toggle_track(1)
    assert te.has_multi_selection()


def test_extend_up_first_press_selects_current_without_moving():
    te = TrackEditor()
    assert te.extend(2, -1, 4) == (2, True)
    assert te._sel_tracks == {2}
    assert te.extend(2, -1, 4) == (1, True)
    assert te._sel_tracks == {1, 2}


def test_extend_up_at_top():
    te = TrackEditor()
    te.extend(0, -1, 4)
    assert te.extend(0, -1, 4) == (0, False)
    assert te._sel_tracks == {0}


def test_extend_down_basic():
    te = TrackEditor()
    te.extend(1, 1, 4)
    assert te.extend(1, 1, 4) == (2, True)
    assert te._sel_tracks == {1, 2}


def test_extend_down_at_bottom():
    te = TrackEditor()
    te.extend(3, 1, 4)
    assert te.extend(3, 1, 4) == (3, False)
    assert te._sel_tracks == {3}


def test_get_effective_tracks_empty():
    te = TrackEditor()
    assert te.get_effective_tracks(2) == [2]


def test_get_effective_tracks_multi():
    te = TrackEditor()
    te.select_one(0)
    te.toggle_track(2)
    assert te.get_effective_tracks(0) == [0, 2]


# ---------------------------------------------------------------------------
# Tests copier / coller
# ---------------------------------------------------------------------------

def test_copy_single_track():
    te = TrackEditor()
    p  = _make_pattern()
    _fill_track(p, 0, 99)

    te.copy(p, 0)
    assert te.has_clipboard()
    assert te._clipboard.num_tracks == 1
    assert _clip_cell(te._clipboard, 0, 0, 0, 0) == 99


def test_copy_with_lims_extracts_limited_range():
    """Ctrl+C avec limiteurs : clipboard limité à la plage, barres relatives."""
    te = TrackEditor()
    p  = _make_pattern(num_bars=4, num_steps=16)
    _fill_track(p, 0, 3)

    # Limite sur les mesures 1-2 (steps 16..47, bars 1-2)
    te.set_lim_left(16)
    te.set_lim_right(47)
    te.copy(p, 0)

    assert te._clipboard.num_bars == 2        # 2 mesures copiées
    assert _clip_cell(te._clipboard, 0, 0, 0, 0) == 3  # 1re mesure relative (bar 1 source)
    assert _track_sum(p, 0) > 0              # pattern non modifié


def test_copy_does_not_modify_pattern():
    te = TrackEditor()
    p  = _make_pattern()
    _fill_track(p, 0, 77)

    te.copy(p, 0)
    assert _track_sum(p, 0) > 0   # toujours remplie


def test_paste_single_track():
    te = TrackEditor()
    src = _make_pattern()
    dst = _make_pattern()
    _fill_track(src, 0, 50)

    te.copy(src, 0)
    te.paste(dst, 1)

    assert _track_sum(dst, 1) > 0
    assert _track_sum(dst, 0) == 0   # piste 0 intacte


def test_paste_multi_track():
    te = TrackEditor()
    src = _make_pattern(num_tracks=4)
    dst = _make_pattern(num_tracks=4)
    _fill_track(src, 0, 11)
    _fill_track(src, 1, 22)

    te.select_one(0)
    te.toggle_track(1)
    te.copy(src, 0)
    te.paste(dst, 2)

    assert _track_sum(dst, 2) > 0
    assert _track_sum(dst, 3) > 0
    assert _track_sum(dst, 0) == 0
    assert _track_sum(dst, 1) == 0


def test_paste_empty_clipboard():
    te = TrackEditor()
    p  = _make_pattern()
    assert not te.paste(p, 0)


def test_paste_truncates_to_destination():
    te  = TrackEditor()
    src = _make_pattern(num_tracks=4)
    dst = _make_pattern(num_tracks=2)
    for t in range(4):
        _fill_track(src, t, 1)

    te.select_one(0)
    for t in range(1, 4):
        te.toggle_track(t)
    te.copy(src, 0)
    te.paste(dst, 1)   # seule piste 1 disponible

    assert _track_sum(dst, 1) > 0


def test_copy_includes_tape_events():
    te = TrackEditor()
    p  = _make_pattern()
    ev = TapeEvent(ETYPE_KIT, payload={"note": 36, "vel": 100})
    set_tape_at(p, 0, 0, 3, [ev])

    te.copy(p, 0)
    assert (0, 0, 3) in te._clipboard.tape


def test_paste_restores_tape_events():
    te  = TrackEditor()
    src = _make_pattern()
    dst = _make_pattern()
    ev  = TapeEvent(ETYPE_KIT, payload={"note": 42, "vel": 80})
    set_tape_at(src, 0, 1, 5, [ev])

    te.copy(src, 0)
    te.paste(dst, 0)

    assert has_tape_at(dst, 0, 1, 5)


# ---------------------------------------------------------------------------
# Tests couper / effacer
# ---------------------------------------------------------------------------

def test_erase_grid_fills_clipboard_zeros_steps():
    te = TrackEditor()
    p  = _make_pattern()
    _fill_track(p, 0, 44)
    ev = TapeEvent(ETYPE_KIT, payload={"note": 36, "vel": 100})
    set_tape_at(p, 0, 0, 3, [ev])

    te.remove(p, 0)

    assert te.has_clipboard()
    assert _track_sum(p, 0) == 0          # grille effacée
    assert not has_tape_at(p, 0, 0, 3)    # tout le contenu, sans limiteurs (28c1, X2)
    assert (0, 0, 3) in te._clipboard.tape


def test_erase_grid_without_limiters_clears_tape_too():
    """Ctrl+X sans limiteurs : tout le contenu de la piste, plus seulement la
    grille (Phase 9 étape 28c1, § 28a1 X2)."""
    te = TrackEditor()
    p  = _make_pattern()
    _fill_track(p, 0, 10)
    set_tape_at(p, 0, 1, 7, [TapeEvent(ETYPE_KIT, payload={"note": 42, "vel": 80})])

    te.remove(p, 0)

    assert p.is_empty()


def test_cut_fills_clipboard_and_clears():
    te = TrackEditor()
    p  = _make_pattern()
    _fill_track(p, 0, 33)

    te.remove(p, 0, close=True)

    assert te.has_clipboard()
    assert _track_sum(p, 0) == 0


def test_erase_clears_without_clipboard():
    te = TrackEditor()
    p  = _make_pattern()
    _fill_track(p, 0, 55)

    te.remove(p, 0, to_clipboard=False)

    assert not te.has_clipboard()
    assert _track_sum(p, 0) == 0


def test_erase_multi_tracks():
    te = TrackEditor()
    p  = _make_pattern(num_tracks=4)
    _fill_track(p, 0, 10)
    _fill_track(p, 2, 20)
    _fill_track(p, 3, 30)

    te.select_one(0)
    te.toggle_track(2)
    te.remove(p, 0, to_clipboard=False)

    assert _track_sum(p, 0) == 0
    assert _track_sum(p, 2) == 0
    assert _track_sum(p, 3) > 0   # non sélectionnée → intacte


# ---------------------------------------------------------------------------
# Test presse-papier cross-pattern
# ---------------------------------------------------------------------------

def test_clipboard_survives_pattern_change():
    te   = TrackEditor()
    src  = _make_pattern()
    dst  = _make_pattern()
    _fill_track(src, 0, 7)

    te.copy(src, 0)
    # On "change" de pattern (nouveau objet) — le clipboard reste dans te
    te.paste(dst, 0)

    assert _track_sum(dst, 0) > 0


# ---------------------------------------------------------------------------
# Limiteurs temporels
# ---------------------------------------------------------------------------

def test_lims_initially_none():
    te = TrackEditor()
    assert te._lim_left  is None
    assert te._lim_right is None


def test_set_lim_left():
    te = TrackEditor()
    te.set_lim_left(8)
    assert te._lim_left == 8
    assert te._lim_right is None


def test_set_lim_right():
    te = TrackEditor()
    te.set_lim_right(31)
    assert te._lim_right == 31
    assert te._lim_left is None


def test_set_full_range():
    te = TrackEditor()
    te.set_full_range(64)
    assert te._lim_left  == 0
    assert te._lim_right == 63


def test_set_full_range_one_step():
    te = TrackEditor()
    te.set_full_range(1)
    assert te._lim_left  == 0
    assert te._lim_right == 0


def test_reset_lims():
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(20)
    te.reset_lims()
    assert te._lim_left  is None
    assert te._lim_right is None


def test_reset_lims_already_none():
    te = TrackEditor()
    te.reset_lims()
    assert te._lim_left  is None
    assert te._lim_right is None


# ---------------------------------------------------------------------------
# fmt_bbt()
# ---------------------------------------------------------------------------

# Paramètres : 4 mesures × 16 steps, 4 beats/mesure → steps_per_beat=4, total=64

NUM_STEPS      = 16
NUM_BEATS      = 4
STEPS_PER_BEAT = NUM_STEPS // NUM_BEATS   # 4
TOTAL_STEPS    = 4 * NUM_STEPS            # 64


def test_fmt_bbt_origin():
    assert TrackEditor.fmt_bbt(0, NUM_STEPS, STEPS_PER_BEAT, TOTAL_STEPS) == "1:1:1"


def test_fmt_bbt_last():
    assert TrackEditor.fmt_bbt(63, NUM_STEPS, STEPS_PER_BEAT, TOTAL_STEPS) == "4:4:4"


def test_fmt_bbt_step8():
    assert TrackEditor.fmt_bbt(8, NUM_STEPS, STEPS_PER_BEAT, TOTAL_STEPS) == "1:3:1"


def test_fmt_bbt_start_bar2():
    assert TrackEditor.fmt_bbt(NUM_STEPS, NUM_STEPS, STEPS_PER_BEAT, TOTAL_STEPS) == "2:1:1"


def test_fmt_bbt_clamps_below_zero():
    assert TrackEditor.fmt_bbt(-5, NUM_STEPS, STEPS_PER_BEAT, TOTAL_STEPS) == "1:1:1"


def test_fmt_bbt_beyond_total():
    """Un step au-delà de total_steps s'affiche normalement (navigation après la fin)."""
    # TOTAL_STEPS=64 → step 64 = 5:1:1, step 74 = 5:3:3 (rem=10, beat=2, tick=2)
    assert TrackEditor.fmt_bbt(TOTAL_STEPS, NUM_STEPS, STEPS_PER_BEAT, TOTAL_STEPS) == "5:1:1"


# ---------------------------------------------------------------------------
# erase_grid et _erase_tracks — respect des limiteurs
# ---------------------------------------------------------------------------
# Pattern : 2 mesures × 16 steps = 32 steps au total (0..31)

def test_erase_grid_no_lims_clears_all():
    """Sans limiteurs, erase_grid efface toute la grille (comportement existant)."""
    te = TrackEditor()
    p  = _make_pattern(num_tracks=2, num_bars=2, num_steps=16)
    _fill_track(p, 0, 1)
    te.remove(p, 0)
    assert _track_sum(p, 0) == 0


def test_erase_grid_with_lims_clears_only_range():
    """Avec limiteurs, erase_grid n'efface que les steps dans [lim_left, lim_right]."""
    te = TrackEditor()
    p  = _make_pattern(num_tracks=2, num_bars=2, num_steps=16)
    _fill_track(p, 0, 1)
    total_before = _track_sum(p, 0)

    # Limite sur la 2e mesure (steps 16..31)
    te.set_lim_left(16)
    te.set_lim_right(31)
    te.remove(p, 0)

    # 1re mesure (steps 0..15) doit rester intacte
    sum_bar0 = _bar_sum(p, 0, 0)
    sum_bar1 = _bar_sum(p, 0, 1)
    assert sum_bar0 > 0, "La 1re mesure ne devrait pas être effacée"
    assert sum_bar1 == 0, "La 2e mesure devrait être effacée"


def test_erase_grid_with_lims_fills_clipboard_limited_range():
    """Avec limiteurs, le clipboard ne contient que la plage limitée."""
    te = TrackEditor()
    p  = _make_pattern(num_tracks=2, num_bars=2, num_steps=16)
    _fill_track(p, 0, 5)
    # Limite sur la 1re mesure seulement (steps 0..15 = bar 0)
    te.set_lim_left(0)
    te.set_lim_right(15)
    te.remove(p, 0)
    assert te.has_clipboard()
    assert te._clipboard.num_bars == 1   # une seule mesure copiée, pas deux


def test_erase_tracks_no_lims_clears_all():
    """Sans limiteurs, cut efface tout le track."""
    te = TrackEditor()
    p  = _make_pattern(num_tracks=2, num_bars=2, num_steps=16)
    _fill_track(p, 0, 1)
    te.remove(p, 0, to_clipboard=False)
    assert _track_sum(p, 0) == 0


def test_erase_tracks_with_lims_clears_only_range():
    """Avec limiteurs, cut n'efface que les steps dans [lim_left, lim_right]."""
    te = TrackEditor()
    p  = _make_pattern(num_tracks=2, num_bars=2, num_steps=16)
    _fill_track(p, 0, 1)

    # Limite sur la 1re mesure uniquement (steps 0..15)
    te.set_lim_left(0)
    te.set_lim_right(15)
    te.remove(p, 0, to_clipboard=False)

    sum_bar0 = _bar_sum(p, 0, 0)
    sum_bar1 = _bar_sum(p, 0, 1)
    assert sum_bar0 == 0, "La 1re mesure devrait être effacée"
    assert sum_bar1 > 0, "La 2e mesure ne devrait pas être effacée"


def test_paste_merge_grid():
    """Shift+V : max() sur la grille — les notes existantes ne sont pas écrasées."""
    te  = TrackEditor()
    src = _make_pattern(num_bars=1, num_steps=16)
    dst = _make_pattern(num_bars=1, num_steps=16)

    # dst : step 0 vaut 80, step 1 vaut 0
    dst.set_cell(0, 0, 0, 0, 80)
    # src : step 0 vaut 50, step 1 vaut 90
    src.set_cell(0, 0, 0, 0, 50)
    src.set_cell(0, 0, 0, 1, 90)

    te.copy(src, 0)
    te.paste(dst, 0, merge=True)

    assert dst.get_cell(0, 0, 0, 0) == 80   # max(80, 50) = 80 (dst conservé)
    assert dst.get_cell(0, 0, 0, 1) == 90   # max(0, 90)  = 90 (src ajouté)


def test_paste_replace_clears_the_whole_copied_range():
    """Collage en remplacement (Phase 9 étape 28d2, correctif de X5) : tout
    ce qui commence dans la plage copiée est remplacé, grille et tape K/P,
    même aux pas où le presse-papier n'a rien (avant : la tape K/P n'était
    remplacée que sur les clés du presse-papier) ; hors de la plage, rien
    ne change."""
    te  = TrackEditor()
    src = _make_pattern(num_bars=1, num_steps=16)
    dst = _make_pattern(num_bars=1, num_steps=16)
    src.set_cell(0, 0, 0, 2, 100)   # seule note G de la source, à step=2
    dst.set_cell(0, 0, 0, 2, 50)    # G existant à la même position (sera écrasé)
    add_tape_at(dst, 0, 0, 5, TapeEvent(ETYPE_KIT, payload={"note": 36, "vel": 90}))
    add_tape_at(dst, 0, 0, 9, TapeEvent(ETYPE_KIT, payload={"note": 38, "vel": 90}))

    te.set_lim_left(0)
    te.set_lim_right(7)
    te.copy(src, 0)
    te.paste(dst, 0)   # remplacement (merge=False)

    assert dst.get_cell(0, 0, 0, 2) == 100      # G écrasé par la source
    assert [ev for ev in tape_at(dst, 0, 0, 5) if ev.etype == ETYPE_KIT] == []   # dans la plage
    kp_at_9 = [ev for ev in tape_at(dst, 0, 0, 9) if ev.etype == ETYPE_KIT]
    assert len(kp_at_9) == 1 and kp_at_9[0].payload.get("note") == 38   # hors de la plage


def test_paste_merge_tape():
    """Shift+V : les événements tape sont fusionnés, non remplacés."""
    te  = TrackEditor()
    src = _make_pattern(num_bars=1, num_steps=16)
    dst = _make_pattern(num_bars=1, num_steps=16)
    ev_dst = TapeEvent(ETYPE_KIT, payload={"note": 36, "vel": 100})
    ev_src = TapeEvent(ETYPE_KIT, payload={"note": 42, "vel": 80})
    set_tape_at(dst, 0, 0, 3, [ev_dst])
    set_tape_at(src, 0, 0, 3, [ev_src])

    te.copy(src, 0)
    te.paste(dst, 0, merge=True)

    assert len(tape_at(dst, 0, 0, 3)) == 2   # les deux événements coexistent


def test_paste_no_extension_when_fits():
    """Règle 1 : si source ≤ place restante, paste ne rallonge pas le pattern."""
    te  = TrackEditor()
    src = _make_pattern(num_bars=2, num_steps=16)
    dst = _make_pattern(num_bars=4, num_steps=16)
    _fill_track(src, 0, 1)

    te.copy(src, 0)
    te.paste(dst, 0, dest_bar=2)   # 2 + 2 = 4 == num_bars → pas d'extension

    assert dst._num_bars == 4, "Le pattern ne doit pas être étendu"


def test_paste_extends_when_overflow():
    """Règle 2 : si source dépasse la fin, le pattern est rallongé avec des mesures vides."""
    te  = TrackEditor()
    src = _make_pattern(num_bars=3, num_steps=16)
    dst = _make_pattern(num_bars=4, num_steps=16)
    _fill_track(src, 0, 1)

    te.copy(src, 0)
    te.paste(dst, 0, dest_bar=3)   # 3 + 3 = 6 > 4 → extension

    assert dst._num_bars == 6, "Le pattern doit être étendu à 6 mesures"
    # Les 3 premières mesures restent vides (mesures 0-2)
    sum_bars_0_2 = _bars_sum(dst, 0, range(3))
    assert sum_bars_0_2 == 0, "Mesures 0-2 doivent rester vides"


def test_paste_at_dest_bar():
    """paste(dest_bar=2) colle à partir de la mesure 2 sans écraser les premières."""
    te  = TrackEditor()
    src = _make_pattern(num_bars=2, num_steps=16)
    dst = _make_pattern(num_bars=4, num_steps=16)
    _fill_track(src, 0, 7)

    te.copy(src, 0)
    te.paste(dst, 0, dest_bar=2)

    # Mesures 0-1 de dst intactes (vides)
    sum_bar0 = _bar_sum(dst, 0, 0)
    sum_bar2 = _bar_sum(dst, 0, 2)
    assert sum_bar0 == 0, "Mesure 0 ne doit pas être modifiée"
    assert sum_bar2 > 0,  "Mesure 2 doit contenir les données collées"


def test_erase_grid_then_paste_at_bar5():
    """Scénario complet : erase_grid sur 4 mesures, coller à partir de la mesure 4 (0-based)."""
    te  = TrackEditor()
    # Pattern 4 mesures, rempli
    p = _make_pattern(num_bars=4, num_steps=16)
    _fill_track(p, 0, 9)

    # Ctrl+X : on efface toute la plage (mesures 0-3, steps 0-63)
    te.set_lim_left(0)
    te.set_lim_right(63)
    te.remove(p, 0)

    assert _track_sum(p, 0) == 0, "Grille doit être vide après erase_grid"
    assert te._clipboard.num_bars == 4

    # On déplace le limiteur gauche à la mesure 4 (step 64)
    te.set_lim_left(64)
    te.set_lim_right(127)
    dest_bar = te._lim_left // p._num_steps   # 64 // 16 = 4

    te.paste(p, 0, dest_bar=dest_bar)

    assert p._num_bars == 8, "Pattern doit être étendu à 8 mesures"

    # Mesures 0-3 vides, mesures 4-7 remplies
    sum_bars_0_3 = _bars_sum(p, 0, range(4))
    sum_bars_4_7 = _bars_sum(p, 0, range(4, 8))
    assert sum_bars_0_3 == 0, "Mesures 0-3 doivent rester vides"
    assert sum_bars_4_7 > 0,  "Mesures 4-7 doivent contenir les données collées"


# ---------------------------------------------------------------------------
# _EventClipboard — copy_events / paste_events / has_event_clipboard
# ---------------------------------------------------------------------------

def _make_note(track, pad, bar, step, vel=100, etype=ETYPE_GRID, dur=200,
               num_steps=16, channel=0):
    return {
        "type":    "note",
        "etype":   etype,
        "track":   track,
        "pad":     pad,
        "bar":     bar,
        "step":    step,
        "offset":  bar * num_steps + step,
        "vel":     vel,
        "dur":     dur,
        "channel": channel,
    }


def test_copy_events_empty_returns_zero():
    te = TrackEditor()
    assert te.copy_events([]) == 0
    assert not te.has_event_clipboard()


def test_copy_events_takes_every_midi_type_but_tempo():
    """Phase 9 étape 29b1 (§ 29a1 Y6) : CC, Program Change et Pitch Bend
    copiés comme les notes (avant : ignorés) ; les lignes Tempo, non."""
    te = TrackEditor()
    ev = {"type": "bend", "etype": "BEND", "track": 0, "offset": 0, "value": 100}
    assert te.copy_events([ev]) == 1 and te.has_event_clipboard()
    tempo = {"type": "tempo", "track": -1, "offset": 0, "bpm": 90}
    te2 = TrackEditor()
    assert te2.copy_events([tempo]) == 0 and not te2.has_event_clipboard()


def test_copy_events_single_note():
    te = TrackEditor()
    ev = _make_note(0, 2, 0, 4, vel=80)
    assert te.copy_events([ev]) == 1
    assert te.has_event_clipboard()
    entry = te._event_clipboard.events[0]
    assert entry["rel_track"]  == 0
    assert entry["rel_offset"] == 0


def test_copy_events_rel_offsets():
    te  = TrackEditor()
    ev0 = _make_note(0, 0, 0, 2)   # offset=2
    ev1 = _make_note(0, 1, 0, 5)   # offset=5
    te.copy_events([ev0, ev1])
    entries = te._event_clipboard.events
    assert entries[0]["rel_offset"] == 0
    assert entries[1]["rel_offset"] == 3


def test_copy_events_multi_track_rel():
    te  = TrackEditor()
    ev0 = _make_note(2, 0, 0, 0)   # track=2 (anchor)
    ev1 = _make_note(4, 1, 0, 0)   # track=4
    te.copy_events([ev0, ev1])
    entries = {e["rel_track"] for e in te._event_clipboard.events}
    assert entries == {0, 2}


def test_paste_events_grid_correct_cell():
    te  = TrackEditor()
    p   = _make_pattern(num_tracks=2, num_bars=2, num_steps=16)
    ev  = _make_note(0, 3, 0, 4, vel=90)
    te.copy_events([ev])
    n = te.paste_events(p, 0, 8)   # colle à offset=8 → bar=0, step=8
    assert n == 1
    assert p.get_cell(0, 3, 0, 8) == 90


def test_paste_events_preserves_rel_offset():
    te  = TrackEditor()
    p   = _make_pattern(num_tracks=1, num_bars=2, num_steps=16)
    ev0 = _make_note(0, 0, 0, 0, vel=64)   # offset=0
    ev1 = _make_note(0, 1, 0, 4, vel=96)   # offset=4
    te.copy_events([ev0, ev1])
    te.paste_events(p, 0, 8)   # cible offset=8 → 8+0=8, 8+4=12
    assert p.get_cell(0, 0, 0, 8)  == 64
    assert p.get_cell(0, 1, 0, 12) == 96


def test_paste_events_multi_track():
    te  = TrackEditor()
    p   = _make_pattern(num_tracks=4, num_bars=2, num_steps=16)
    ev0 = _make_note(0, 0, 0, 0, vel=70)   # rel_track=0
    ev1 = _make_note(2, 0, 0, 0, vel=80)   # rel_track=2
    te.copy_events([ev0, ev1])
    te.paste_events(p, 1, 4)   # piste cible=1 → 1+0=1, 1+2=3
    assert p.get_cell(1, 0, 0, 4) == 70
    assert p.get_cell(3, 0, 0, 4) == 80


def test_paste_events_skips_out_of_bounds_track():
    te  = TrackEditor()
    p   = _make_pattern(num_tracks=2, num_bars=2, num_steps=16)
    ev0 = _make_note(0, 0, 0, 0, vel=50)   # rel_track=0 → piste 1 (dans les limites)
    ev1 = _make_note(3, 0, 0, 0, vel=60)   # rel_track=3 → piste 4 (hors limites)
    te.copy_events([ev0, ev1])
    n = te.paste_events(p, 1, 0)
    assert n == 1   # seul ev0 collé


def test_paste_events_skips_out_of_bounds_offset():
    te  = TrackEditor()
    p   = _make_pattern(num_tracks=1, num_bars=1, num_steps=16)
    ev  = _make_note(0, 0, 0, 0)
    te.copy_events([ev])
    n = te.paste_events(p, 0, 16)   # bar=1 hors limites (num_bars=1)
    assert n == 0


def test_paste_events_tape_kp():
    te  = TrackEditor()
    p   = _make_pattern(num_tracks=1, num_bars=2, num_steps=16)
    ev  = _make_note(0, 60, 0, 2, vel=100, etype=ETYPE_PATCH, dur=300)
    te.copy_events([ev])
    n = te.paste_events(p, 0, 8)
    assert n == 1
    assert has_tape_at(p, 0, 0, 8)
    te_ev = tape_at(p, 0, 0, 8)[0]
    assert te_ev.etype == ETYPE_PATCH
    assert te_ev.payload.get("note") == 60
    assert te_ev.payload == {"note": 60, "vel": 100}   # sans bend (Phase 7 étape 7h1)


def test_paste_events_no_clipboard_returns_zero():
    te = TrackEditor()
    p  = _make_pattern()
    assert te.paste_events(p, 0, 0) == 0


def test_paste_events_grid_preserves_channel():
    te  = TrackEditor()
    p   = _make_pattern(num_tracks=1, num_bars=1, num_steps=16)
    ev  = _make_note(0, 3, 0, 4, vel=90, channel=7)
    te.copy_events([ev])
    te.paste_events(p, 0, 8)
    assert tape_at(p, 0, 0, 8)[0].channel == 7


def test_paste_events_tape_kp_preserves_channel():
    te  = TrackEditor()
    p   = _make_pattern(num_tracks=1, num_bars=2, num_steps=16)
    ev  = _make_note(0, 60, 0, 2, vel=100, etype=ETYPE_PATCH, dur=300, channel=12)
    te.copy_events([ev])
    te.paste_events(p, 0, 8)
    assert tape_at(p, 0, 0, 8)[0].channel == 12


def test_copy_events_overwrites_previous():
    te  = TrackEditor()
    ev0 = _make_note(0, 0, 0, 0, vel=10)
    ev1 = _make_note(0, 0, 0, 1, vel=20)
    te.copy_events([ev0])
    te.copy_events([ev1])
    assert len(te._event_clipboard.events) == 1
    assert te._event_clipboard.events[0]["vel"] == 20


# ---------------------------------------------------------------------------
# Presse-papier et CC générique / Program Change (Phase 7 étape 4p)
# ---------------------------------------------------------------------------

class _FakeClipboardWindow:
    """Objet minimal exposant les vraies (de)sérialisations du presse-papier
    TrackEditor de ProjectMixin (mw_project.py)."""
    def __init__(self, track_editor):
        from ui.mw_project import ProjectMixin
        self._track_editor      = track_editor
        self._clipboard_to_dict = ProjectMixin._clipboard_to_dict.__get__(self)
        self._clipboard_from_dict = ProjectMixin._clipboard_from_dict.__get__(self)


def _pattern_with_cc_pgm_range():
    """Piste 0 : une note GRID, un CC et un Program Change dans la mesure 0."""
    p = _make_pattern()
    p.set_cell(0, 2, 0, 4, 100)
    add_tape_at(p, 0, 0, 4, TapeEvent(ETYPE_CC,  channel=1,
                                      payload={"cc_num": 74, "value": 90}))
    add_tape_at(p, 0, 0, 8, TapeEvent(ETYPE_PGM, channel=9,
                                      payload={"program": 42}))
    return p


def test_copy_paste_preserves_cc_and_pgm():
    """_extract/paste recopient tous les etypes : un CC/PGM de la plage copiée
    se retrouve tel quel sur la piste de destination."""
    te = TrackEditor()
    p  = _pattern_with_cc_pgm_range()
    te.copy(p, 0)
    te.paste(p, 1)
    cc  = [e for e in tape_at(p, 1, 0, 4) if e.etype == ETYPE_CC]
    pgm = [e for e in tape_at(p, 1, 0, 8) if e.etype == ETYPE_PGM]
    assert cc  and cc[0].payload  == {"cc_num": 74, "value": 90}
    assert cc[0].channel == 1
    assert pgm and pgm[0].payload == {"program": 42}
    assert pgm[0].channel == 9


def test_clipboard_roundtrip_preserves_cc_and_pgm():
    """Sauvegarde/relecture .gvp du presse-papier : un CC/PGM n'est plus
    dégradé en ETYPE_PATCH (piège else→PATCH corrigé en 4o)."""
    te = TrackEditor()
    p  = _pattern_with_cc_pgm_range()
    te.copy(p, 0)
    win = _FakeClipboardWindow(te)

    d = win._clipboard_to_dict()
    etypes = sorted({rec[0] for rec in d["tape"]})
    assert etypes == sorted([ETYPE_CC, ETYPE_GRID, ETYPE_PGM])

    te._clipboard = None
    win._clipboard_from_dict(d)
    cb = te._clipboard
    assert cb is not None
    events = [ev for evs in cb.tape.values() for ev in evs]
    cc  = [e for e in events if e.etype == ETYPE_CC][0]
    pgm = [e for e in events if e.etype == ETYPE_PGM][0]
    assert cc.payload  == {"cc_num": 74, "value": 90}
    assert cc.channel  == 1
    assert cc.dur      == 0
    assert pgm.payload == {"program": 42}
    assert pgm.channel == 9
    assert pgm.dur     == 0


def test_clipboard_roundtrip_still_preserves_notes():
    """Non-régression : GRID/KIT/PATCH traversent toujours la sérialisation."""
    te = TrackEditor()
    p  = _make_pattern()
    p.set_cell(0, 2, 0, 4, 100)
    add_tape_at(p, 0, 0, 4, TapeEvent(ETYPE_KIT, dur=500, channel=2,
                                      payload={"note": 60, "vel": 80}))
    add_tape_at(p, 0, 0, 6, TapeEvent(ETYPE_PATCH, dur=300, channel=3,
                                      payload={"note": 64, "vel": 70}))
    te.copy(p, 0)
    win = _FakeClipboardWindow(te)

    win._clipboard_from_dict(win._clipboard_to_dict())
    events = [ev for evs in te._clipboard.tape.values() for ev in evs]
    kit   = [e for e in events if e.etype == ETYPE_KIT][0]
    patch = [e for e in events if e.etype == ETYPE_PATCH][0]
    grid  = [e for e in events if e.etype == ETYPE_GRID][0]
    assert (kit.payload, kit.dur, kit.channel)     == ({"note": 60, "vel": 80}, 500, 2)
    assert patch.payload == {"note": 64, "vel": 70}
    assert (patch.dur, patch.channel)              == (300, 3)
    assert grid.payload == {"pad": 2, "vel": 100}


def test_clipboard_to_dict_skips_unknown_etype():
    """Un etype inattendu est ignoré à la sérialisation plutôt que corrompu en
    PATCH (comportement du correctif 4o)."""
    te = TrackEditor()
    p  = _make_pattern()
    add_tape_at(p, 0, 0, 4, TapeEvent("MYSTERY", payload={"x": 1}))
    te.copy(p, 0)
    win = _FakeClipboardWindow(te)
    assert win._clipboard_to_dict()["tape"] == []


# ---------------------------------------------------------------------------
# Fraction de temps — CC en temps flottant (Phase 7 étape 5e)
# ---------------------------------------------------------------------------

def _frac_times(events, etype=ETYPE_CC):
    return sorted(round(ev.time, 6) for ev in events if ev.etype == etype)


def test_paste_preserves_cc_fractional_time():
    """Deux CC du même pas source (3.4, 3.7) doivent rester distincts après
    collage, pas plaqués sur le pas entier de destination (5d)."""
    te = TrackEditor()
    p  = _make_pattern()
    p._tape[0].append(TapeEvent(ETYPE_CC, channel=1, payload={"cc_num": 1, "value": 90}, time=3.4))
    p._tape[0].append(TapeEvent(ETYPE_CC, channel=1, payload={"cc_num": 1, "value": 20}, time=3.7))

    te.copy(p, 0)
    te.paste(p, 1)

    assert _frac_times(p._tape[1]) == [3.4, 3.7]


def test_paste_fractional_cc_offset_by_destination_bar():
    """La fraction suit la position de destination, pas seulement le pas source."""
    te = TrackEditor()
    p  = _make_pattern()
    p._tape[0].append(TapeEvent(ETYPE_CC, payload={"cc_num": 1, "value": 64}, time=3.4))

    te.copy(p, 0)
    te.paste(p, 1, dest_bar=1)   # mesure 1 → pas 16+3 = 19

    times = [ev.time for ev in p._tape[1] if ev.etype == ETYPE_CC]
    assert len(times) == 1
    assert round(times[0], 6) == 19.4


def test_paste_replace_cleans_fractional_cc_at_destination():
    """Remplace : un CC fractionnaire déjà présent au pas ciblé à destination
    doit être nettoyé, pas laissé en résidu (piège trouvé en vérifiant 5d —
    comparaison par pas entier, pas par égalité exacte de .time)."""
    te = TrackEditor()
    p  = _make_pattern()
    p.set_cell(0, 2, 0, 3, 100)   # source : note GRID au pas 3
    p._tape[1].append(TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 55}, time=3.9))

    te.copy(p, 0)
    te.paste(p, 1)   # replace (défaut) sur la piste 1

    assert [ev for ev in p._tape[1] if ev.etype == ETYPE_CC] == []
    assert has_tape_at(p, 1, 0, 3)


def test_paste_merge_keeps_both_fractional_cc_at_same_step():
    """Fusion (Shift+V) : un CC fractionnaire existant et un CC fractionnaire
    collé au même pas entier coexistent (union), aucun n'écrase l'autre."""
    te = TrackEditor()
    p  = _make_pattern()
    p._tape[0].append(TapeEvent(ETYPE_CC, payload={"cc_num": 1, "value": 10}, time=3.2))
    p._tape[1].append(TapeEvent(ETYPE_CC, payload={"cc_num": 1, "value": 99}, time=3.8))

    te.copy(p, 0)
    te.paste(p, 1, merge=True)

    assert _frac_times(p._tape[1]) == [3.2, 3.8]


def test_clipboard_roundtrip_preserves_cc_fraction():
    """Sérialisation .gvp du presse-papier : la fraction de temps d'un CC
    survit (champ `frac` ajouté en 5d)."""
    te = TrackEditor()
    p  = _make_pattern()
    p._tape[0].append(TapeEvent(ETYPE_CC, channel=1, payload={"cc_num": 1, "value": 90}, time=3.4))
    p._tape[0].append(TapeEvent(ETYPE_CC, channel=1, payload={"cc_num": 1, "value": 20}, time=3.7))
    te.copy(p, 0)
    win = _FakeClipboardWindow(te)

    win._clipboard_from_dict(win._clipboard_to_dict())
    events = [ev for evs in te._clipboard.tape.values() for ev in evs]
    assert _frac_times(events) == [0.4, 0.7]


def test_clipboard_roundtrip_notes_have_zero_fraction():
    """GRID/KIT/PATCH n'ont jamais de fraction (notes au pas entier)."""
    te = TrackEditor()
    p  = _pattern_with_cc_pgm_range()
    te.copy(p, 0)
    win = _FakeClipboardWindow(te)

    win._clipboard_from_dict(win._clipboard_to_dict())
    events = [ev for evs in te._clipboard.tape.values() for ev in evs]
    grid = [ev for ev in events if ev.etype == ETYPE_GRID][0]
    pgm  = [ev for ev in events if ev.etype == ETYPE_PGM][0]
    assert grid.time == 0.0
    assert pgm.time   == 0.0


def test_clipboard_from_dict_old_format_without_frac_defaults_to_zero():
    """Presse-papier .gvp sauvé avant 5d (sans champ `frac`) : relu à
    l'identique, fraction 0.0 — pour les cinq etypes."""
    te = TrackEditor()
    old_records = [
        [ETYPE_GRID,  0, 0, 1, 3, 100, 0],                    # 7 champs
        [ETYPE_KIT,   0, 0, 2, 60, 90, 500, 1],                # 8 champs
        [ETYPE_PATCH, 0, 0, 3, 64, 80, 300, 1234, 2],          # 9 champs
        [ETYPE_CC,    0, 0, 4, 74, 90, 3],                     # 7 champs
        [ETYPE_PGM,   0, 0, 5, 41, 4],                         # 6 champs
    ]
    d = {"num_tracks": 1, "num_bars": 1, "num_steps": 16, "tape": old_records}
    win = _FakeClipboardWindow(te)
    win._clipboard_from_dict(d)
    events = [ev for evs in te._clipboard.tape.values() for ev in evs]
    assert len(events) == 5
    assert all(ev.time == 0.0 for ev in events)
    by_etype = {ev.etype: ev for ev in events}
    assert by_etype[ETYPE_GRID].payload  == {"pad": 3, "vel": 100}
    assert by_etype[ETYPE_KIT].payload   == {"note": 60, "vel": 90}
    # rec[7] (ancien bend par note) ignoré depuis la Phase 7 étape 7h1
    assert by_etype[ETYPE_PATCH].payload == {"note": 64, "vel": 80}
    assert by_etype[ETYPE_PATCH].channel == 2
    assert by_etype[ETYPE_CC].payload    == {"cc_num": 74, "value": 90}
    assert by_etype[ETYPE_PGM].payload   == {"program": 41}



# ---------------------------------------------------------------------------
# Presse-papier et Pitch Bend (ETYPE_BEND dans _tape, Phase 7 étape 6g1)
# ---------------------------------------------------------------------------

def _bends(events):
    return sorted((round(ev.time, 6), ev.payload["value"], ev.channel)
                  for ev in events if ev.etype == ETYPE_BEND)


def _pattern_with_bends():
    """Piste 0 : une note GRID au pas 3 et deux bends du même pas (3.4, 3.7)."""
    p = _make_pattern()
    p.set_cell(0, 2, 0, 3, 100)
    p._tape[0].append(TapeEvent(ETYPE_BEND, channel=2, payload={"value": 4000},  time=3.4))
    p._tape[0].append(TapeEvent(ETYPE_BEND, channel=2, payload={"value": -1000}, time=3.7))
    return p


def test_copy_paste_preserves_bends():
    """Ctrl+C/Ctrl+V de piste : les bends suivent (valeur, canal, fraction) —
    ils étaient perdus tant qu'ils vivaient dans _bend_tape."""
    te = TrackEditor()
    p  = _pattern_with_bends()
    te.copy(p, 0)
    te.paste(p, 1)
    assert _bends(p._tape[1]) == [(3.4, 4000, 2), (3.7, -1000, 2)]


def test_paste_bend_offset_by_destination_bar():
    te = TrackEditor()
    p  = _pattern_with_bends()
    te.copy(p, 0)
    te.paste(p, 1, dest_bar=1)   # mesure 1 → 16 + 3.x
    assert [t for t, _, _ in _bends(p._tape[1])] == [19.4, 19.7]


def test_erase_grid_with_limiters_moves_bends_to_clipboard():
    """Ctrl+X avec limiteurs : les bends de la plage sont effacés ET mis dans
    le presse-papier (bug 2 du plan 6a1 : ils étaient effacés sans être
    copiés), puis recollés à l'identique."""
    te = TrackEditor()
    p  = _pattern_with_bends()
    te.set_lim_left(2)
    te.set_lim_right(4)
    te.remove(p, 0)

    assert _bends(p._tape[0]) == []
    clip = [ev for evs in te._clipboard.tape.values() for ev in evs]
    assert [(v, c) for _, v, c in _bends(clip)] == [(4000, 2), (-1000, 2)]

    te.reset_lims()
    te.paste(p, 0)
    assert _bends(p._tape[0]) == [(3.4, 4000, 2), (3.7, -1000, 2)]


def test_erase_with_limiters_keeps_bends_outside_range():
    te = TrackEditor()
    p  = _pattern_with_bends()
    p._tape[0].append(TapeEvent(ETYPE_BEND, payload={"value": 7}, time=10.5))
    te.set_lim_left(2)
    te.set_lim_right(4)
    te.remove(p, 0, to_clipboard=False)
    assert _bends(p._tape[0]) == [(10.5, 7, 0)]


def test_paste_replace_cleans_fractional_bend_at_destination():
    """Remplace : un bend fractionnaire présent au pas ciblé est nettoyé."""
    te = TrackEditor()
    p  = _make_pattern()
    p.set_cell(0, 2, 0, 3, 100)
    p._tape[1].append(TapeEvent(ETYPE_BEND, payload={"value": 55}, time=3.9))
    te.copy(p, 0)
    te.paste(p, 1)
    assert _bends(p._tape[1]) == []


def test_clipboard_roundtrip_preserves_bends():
    """Sauvegarde/relecture .gvp du presse-papier (branches ETYPE_BEND de
    6f1) : valeur, canal et fraction conservés, dur=0."""
    te = TrackEditor()
    p  = _pattern_with_bends()
    te.copy(p, 0)
    win = _FakeClipboardWindow(te)

    d = win._clipboard_to_dict()
    recs = sorted((r for r in d["tape"] if r[0] == ETYPE_BEND), key=lambda r: r[-1])
    assert [r[:6] for r in recs] == [[ETYPE_BEND, 0, 0, 3, 4000, 2],
                                     [ETYPE_BEND, 0, 0, 3, -1000, 2]]
    assert [round(r[6], 6) for r in recs] == [0.4, 0.7]

    te._clipboard = None
    win._clipboard_from_dict(d)
    events = [ev for evs in te._clipboard.tape.values() for ev in evs]
    assert _bends(events) == [(0.4, 4000, 2), (0.7, -1000, 2)]
    assert all(ev.dur == 0 for ev in events if ev.etype == ETYPE_BEND)


def test_clipboard_from_dict_bend_not_read_as_note():
    """Un enregistrement BEND n'est plus relu comme KIT/PATCH par la branche
    `else` ; channel/frac absents → 0."""
    te  = TrackEditor()
    d   = {"num_tracks": 1, "num_bars": 1, "num_steps": 16,
           "tape": [[ETYPE_BEND, 0, 0, 5, -8192]]}
    win = _FakeClipboardWindow(te)
    win._clipboard_from_dict(d)
    events = [ev for evs in te._clipboard.tape.values() for ev in evs]
    assert len(events) == 1
    ev = events[0]
    assert ev.etype   == ETYPE_BEND
    assert ev.payload == {"value": -8192}
    assert (ev.channel, ev.time, ev.dur) == (0, 0.0, 0)



# ---------------------------------------------------------------------------
# Limiteur droit inclusif sur le pas entier (Phase 7 étape 6g2)
# ---------------------------------------------------------------------------

def test_erase_with_limiters_includes_fraction_of_right_step():
    """Limiteur droit sur le pas 5 : un CC/bend à 5.4 est effacé (avant 6g2,
    5.4 <= 5 étant faux, il survivait) ; un CC au pas 6 pile est gardé."""
    te = TrackEditor()
    p  = _make_pattern()
    p._tape[0].append(TapeEvent(ETYPE_BEND, payload={"value": 1}, time=5.4))
    p._tape[0].append(TapeEvent(ETYPE_CC, payload={"cc_num": 1, "value": 2}, time=5.4))
    p._tape[0].append(TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 3}, time=6))
    te.set_lim_left(2)
    te.set_lim_right(5)
    te.remove(p, 0, to_clipboard=False)
    assert [(ev.etype, ev.time) for ev in p._tape[0]] == [(ETYPE_CC, 6)]


def test_erase_with_limiters_left_bound_unchanged():
    """Limiteur gauche inchangé : un événement à 1.9 (pas 1) reste hors plage
    [2, 5]."""
    te = TrackEditor()
    p  = _make_pattern()
    p._tape[0].append(TapeEvent(ETYPE_BEND, payload={"value": 1}, time=1.9))
    te.set_lim_left(2)
    te.set_lim_right(5)
    te.remove(p, 0, to_clipboard=False)
    assert [ev.time for ev in p._tape[0]] == [1.9]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  OK  {fn.__name__}")
            passed += 1
        except Exception as exc:
            print(f"FAIL  {fn.__name__}: {exc}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")



# ---------------------------------------------------------------------------
# Presse-papier : ancienne colonne bend des notes PATCH (Phase 7 étape 7i1)
# ---------------------------------------------------------------------------

def test_clipboard_to_dict_patch_keeps_column_layout_with_zero_bend():
    """Position rec[7] gardée (écrite à 0) : canal en rec[8], fraction en rec[9]."""
    te = TrackEditor()
    p  = _make_pattern()
    add_tape_at(p, 0, 0, 6, TapeEvent(ETYPE_PATCH, dur=300, channel=3,
                                      payload={"note": 64, "vel": 70}))
    te.copy(p, 0)
    recs = [r for r in _FakeClipboardWindow(te)._clipboard_to_dict()["tape"]
            if r[0] == ETYPE_PATCH]
    assert recs == [[ETYPE_PATCH, 0, 0, 6, 64, 70, 300, 0, 3, 0]]


def test_clipboard_from_dict_ignores_old_patch_bend_with_frac():
    te  = TrackEditor()
    win = _FakeClipboardWindow(te)
    win._clipboard_from_dict({"num_tracks": 1, "num_bars": 1, "num_steps": 16,
                              "tape": [[ETYPE_PATCH, 0, 0, 3, 64, 80, 300, -4096, 5, 0.0]]})
    ev = [e for evs in te._clipboard.tape.values() for e in evs][0]
    assert (ev.payload, ev.channel, ev.dur) == ({"note": 64, "vel": 80}, 5, 300)
