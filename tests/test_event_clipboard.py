#python3
"""
    File: tests/test_event_clipboard.py
    Tests de la Phase 9 étape 29b2 (tests de 29b1) : presse-papier des
    événements de l'éditeur MIDI, sans fenêtre (TrackEditor, docs/DESIGN.md
    § Phase 9 étape 29a1 Y6, Y7) :
    - copy_events : tous les types MIDI sauf Tempo, copie de l'événement
      réel (durée propre, fraction de pas, payload, event_idx), ancre,
      longueur, pistes, lignes sans pattern (presse-papier d'avant) ;
    - copy_plan_events : plage d'un plan de time_remove (ancre G, longueur,
      pistes, entête de banque, clips laissés) ;
    - paste_events : Ctrl+V remplace la plage d'arrivée (entête gardée, fin
      exclue, pistes d'arrivée), Shift+V fusionne (vélocité la plus forte),
      fraction de pas, hors du pattern ;
    - un presse-papier à la fois (copies, Undo) ; paramètre tracks de plan,
      copy et remove ; export audio des notes.
    Les lignes viennent du vrai MidiEditor, comme dans l'éditeur.
    Date: Wed, 23/12/2026
    Author: Coolbrother
"""
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from audio import audio_export
from midi.midi_editor import MidiEditor
from pattern import (ETYPE_AUDIO, ETYPE_BEND, ETYPE_CC, ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH,
                     ETYPE_PGM, Pattern, TapeEvent)
from track_editor import TrackEditor, _ClipboardData, _EventClipboard


def _pattern(bars=2):
    p = Pattern()
    p.resize(bars, 16)
    return p


def N(t, note=60, dur=300, vel=90, channel=0):
    return TapeEvent(ETYPE_PATCH, dur=dur, channel=channel,
                     payload={"note": note, "vel": vel}, time=t)


def G(t, pad=1, vel=90, dur=0):
    return TapeEvent(ETYPE_GRID, dur=dur, payload={"pad": pad, "vel": vel}, time=t)


def CC(t, num=7, value=80, channel=0):
    return TapeEvent(ETYPE_CC, channel=channel, payload={"cc_num": num, "value": value}, time=t)


def PGM(t, program=3):
    return TapeEvent(ETYPE_PGM, payload={"program": program}, time=t)


def BEND(t, value=9000):
    return TapeEvent(ETYPE_BEND, payload={"value": value}, time=t)


def _lines(p, tracks, left=None, right=None):
    """Lignes de l'éditeur MIDI (mode Tous) des pistes, entre les limiteurs."""
    return MidiEditor().get_all_events(p, tracks, left, right)


def _tape(p, t):
    return sorted(((e.etype, e.time, e.payload.get("note", e.payload.get("pad",
                    e.payload.get("cc_num", e.payload.get("program", e.payload.get("value"))))))
                   for e in p._tape[t]), key=lambda x: (x[1], x[0], str(x[2])))


# ---------------------------------------------------------------------------
# copy_events (Y6)
# ---------------------------------------------------------------------------

def test_every_midi_type_copied_with_the_real_event():
    p = _pattern()
    p._tape[0] = [N(4, dur=420, channel=2), CC(5.4), PGM(6), BEND(7.25)]
    te = TrackEditor()
    assert te.copy_events(_lines(p, [0]), pattern=p) == 4
    got = {e["etype"]: e for e in te._event_clipboard.events}
    assert set(got) == {ETYPE_PATCH, ETYPE_CC, ETYPE_PGM, ETYPE_BEND}
    note = got[ETYPE_PATCH]["tape"]
    assert (note.dur, note.channel, note.payload, note.time) == (420, 2, {"note": 60, "vel": 90}, 4)
    assert note is not p._tape[0][0] and note.payload is not p._tape[0][0].payload
    assert got[ETYPE_CC]["tape"].time == 5.4 and got[ETYPE_CC]["rel_offset"] == 5.4 - 4
    assert got[ETYPE_CC]["type"] == "cc" and got[ETYPE_PGM]["type"] == "pgm"
    assert got[ETYPE_BEND]["type"] == "bend"


def test_tempo_lines_are_not_copied():
    te = TrackEditor()
    te.copy_events([{"type": "note", "etype": ETYPE_PATCH, "track": 0, "offset": 2,
                     "pad": 60, "vel": 90, "dur": 100}])
    before = te._event_clipboard
    assert te.copy_events([{"type": "tempo", "track": -1, "offset": 0, "bpm": 90}]) == 0
    assert te._event_clipboard is before


def test_grid_note_keeps_its_own_duration():
    p = _pattern()
    p._tape[0] = [G(3, pad=2, dur=250)]
    te = TrackEditor()
    te.copy_events(_lines(p, [0]), pattern=p)
    tape = te._event_clipboard.events[0]["tape"]
    assert (tape.etype, tape.dur, tape.payload) == (ETYPE_GRID, 250, {"pad": 2, "vel": 90})


def test_event_idx_finds_the_right_event_at_the_same_time():
    p = _pattern()
    p._tape[0] = [N(4, note=60), N(4, note=64), N(4, note=67)]
    te = TrackEditor()
    line = [e for e in _lines(p, [0]) if e.get("pad") == 64]
    te.copy_events(line, pattern=p)
    assert te._event_clipboard.events[0]["tape"].payload["note"] == 64


def test_anchor_from_the_first_event_or_given():
    p = _pattern()
    p._tape[0] = [N(5), N(9)]
    te = TrackEditor()
    te.copy_events(_lines(p, [0]), pattern=p)
    cb = te._event_clipboard
    assert sorted(e["rel_offset"] for e in cb.events) == [0, 4] and cb.length == 5
    te.copy_events(_lines(p, [0]), pattern=p, anchor=4, length=8)
    cb = te._event_clipboard
    assert sorted(e["rel_offset"] for e in cb.events) == [1, 5] and cb.length == 8


def test_default_length_covers_a_fraction():
    p = _pattern()
    p._tape[0] = [N(4), CC(5.4)]
    te = TrackEditor()
    te.copy_events(_lines(p, [0]), pattern=p)
    assert te._event_clipboard.length == 2


def test_tracks_given_set_rel_track_and_their_count():
    p = _pattern()
    p._tape[3] = [N(4)]
    te = TrackEditor()
    te.copy_events(_lines(p, [3]), pattern=p, tracks=[2, 3, 4])
    cb = te._event_clipboard
    assert [e["rel_track"] for e in cb.events] == [1] and cb.num_tracks == 3
    te.copy_events(_lines(p, [3]), pattern=p)
    cb = te._event_clipboard
    assert [e["rel_track"] for e in cb.events] == [0] and cb.num_tracks == 1


def test_lines_without_pattern_keep_their_fields():
    """Sans pattern (ou presse-papier d'avant) : les champs de la ligne."""
    te = TrackEditor()
    line = {"type": "cc", "etype": ETYPE_CC, "track": 1, "offset": 3, "cc_num": 10,
            "value": 64, "channel": 0}
    assert te.copy_events([line]) == 1
    e = te._event_clipboard.events[0]
    assert "tape" not in e and (e["rel_track"], e["rel_offset"], e["cc_num"]) == (0, 0, 10)


# ---------------------------------------------------------------------------
# Un presse-papier à la fois (Y6)
# ---------------------------------------------------------------------------

def test_copying_events_empties_the_track_clipboard():
    p = _pattern()
    p._tape[0] = [N(4)]
    te = TrackEditor()
    te.copy(p, 0)
    assert te.has_clipboard()
    te.copy_events(_lines(p, [0]), pattern=p)
    assert te.has_event_clipboard() and not te.has_clipboard()


def test_copying_tracks_empties_the_event_clipboard():
    p = _pattern()
    p._tape[0] = [N(4)]
    te = TrackEditor()
    te.copy_events(_lines(p, [0]), pattern=p)
    te.copy(p, 0)
    assert te.has_clipboard() and not te.has_event_clipboard()


def test_copying_a_plan_empties_the_track_clipboard():
    p = _pattern()
    p._tape[0] = [N(4)]
    te = TrackEditor()
    te.copy(p, 0)
    assert te.copy_plan_events(te.plan(p, 0, tracks=[0])) == 1
    assert te.has_event_clipboard() and not te.has_clipboard()


def test_cutting_tracks_empties_the_event_clipboard():
    p = _pattern()
    p._tape[0] = [N(4)]
    te = TrackEditor()
    te.copy_events(_lines(p, [0]), pattern=p)
    te.remove(p, 0)
    assert te.has_clipboard() and not te.has_event_clipboard()


def test_nothing_copied_keeps_the_other_clipboard():
    p = _pattern()
    p._tape[0] = [N(4)]
    te = TrackEditor()
    te.copy(p, 0)
    cb = te._clipboard
    assert te.copy_events([]) == 0
    assert te.copy_plan_events(_empty_plan(te, p)) == 0
    assert te._clipboard is cb


def test_erase_without_clipboard_keeps_the_event_clipboard():
    p = _pattern()
    p._tape[0] = [N(4)]
    te = TrackEditor()
    te.copy_events(_lines(p, [0]), pattern=p)
    ecb = te._event_clipboard
    te.remove(p, 0, to_clipboard=False)
    assert te._event_clipboard is ecb and not te.has_clipboard()


def _undo_win(te):
    return types.SimpleNamespace(_track_editor=te)


def test_undo_restoring_track_clipboard_empties_the_event_clipboard():
    from ui.mw_project import ProjectMixin
    p = _pattern()
    p._tape[0] = [N(4)]
    te = TrackEditor()
    te.copy(p, 0)
    d = ProjectMixin._clipboard_to_dict(_undo_win(te))
    te.copy_events(_lines(p, [0]), pattern=p)
    ProjectMixin._clipboard_from_dict(_undo_win(te), d)
    assert te.has_clipboard() and not te.has_event_clipboard()


def test_undo_without_track_clipboard_keeps_the_event_clipboard():
    from ui.mw_project import ProjectMixin
    p = _pattern()
    p._tape[0] = [N(4)]
    te = TrackEditor()
    te.copy_events(_lines(p, [0]), pattern=p)
    ecb = te._event_clipboard
    ProjectMixin._clipboard_from_dict(_undo_win(te), None)
    assert te._event_clipboard is ecb


# ---------------------------------------------------------------------------
# copy_plan_events (plage de l'éditeur, Y2, Y3)
# ---------------------------------------------------------------------------

def _empty_plan(te, p):
    te.set_lim_left(20)
    te.set_lim_right(23)
    plan = te.plan(p, 0, tracks=[0])
    te.reset_lims()
    return plan


def test_plan_events_anchor_length_and_tracks():
    p = _pattern()
    p._tape[1] = [N(2), N(5), CC(6.5)]
    p._tape[2] = [N(6, note=70), N(12)]                   # dernier copié avant la fin
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(7)
    plan = te.plan(p, 0, tracks=[1, 2])
    assert te.copy_plan_events(plan) == 3
    cb = te._event_clipboard
    assert cb.length == 4 and cb.num_tracks == 2
    assert sorted((e["rel_track"], e["rel_offset"], e["etype"]) for e in cb.events) == [
        (0, 1, ETYPE_PATCH), (0, 2.5, ETYPE_CC), (1, 2, ETYPE_PATCH)]
    assert all(e["tape"] is not ev for e in cb.events for ev in p._tape[1] + p._tape[2])
    assert not te.has_clipboard()


def test_plan_events_take_the_bank_header_from_the_start():
    p = _pattern()
    p._tape[0] = [PGM(0), CC(0, num=0, value=1), N(1)]
    te = TrackEditor()
    te.set_lim_left(0)
    te.set_lim_right(3)
    te.copy_plan_events(te.plan(p, 0, tracks=[0]))
    assert sorted(e["etype"] for e in te._event_clipboard.events) == [
        ETYPE_CC, ETYPE_PATCH, ETYPE_PGM]


def test_plan_events_leave_the_clips():
    p = _pattern()
    p._tape[0] = [N(5), TapeEvent(ETYPE_AUDIO, payload={"file": "a.wav", "gain": 1.0}, time=6)]
    te = TrackEditor()
    te.set_lim_left(4)
    te.set_lim_right(7)
    assert te.copy_plan_events(te.plan(p, 0, tracks=[0])) == 1
    assert [e["etype"] for e in te._event_clipboard.events] == [ETYPE_PATCH]


def test_tracks_parameter_of_plan_copy_and_remove():
    """tracks (pistes de l'éditeur, Y1) passe avant la sélection."""
    p = _pattern()
    p._tape[0], p._tape[1] = [N(4)], [N(5)]
    te = TrackEditor()
    te._sel_tracks = {0}
    assert te.plan(p, 0, tracks=[1]).asked == [1]
    assert te.plan(p, 0).asked == [0]
    te.copy(p, 0, tracks=[1])
    assert te._clipboard.tracks == [1]
    te.remove(p, 0, tracks=[1])
    assert p._tape[1] == [] and len(p._tape[0]) == 1


# ---------------------------------------------------------------------------
# paste_events : Ctrl+V remplace, Shift+V fusionne (Y7)
# ---------------------------------------------------------------------------

def _copied(p, source, left, right, **kw):
    te = TrackEditor()
    te.copy_events(_lines(p, source, left, right), pattern=p, **kw)
    return te


def test_ctrl_v_replaces_the_arrival_range():
    p = _pattern()
    p._tape[0] = [N(4), CC(5.4)]
    p._tape[1] = [PGM(0), N(19, note=50), N(20, note=51), G(21), BEND(22.5),
                  CC(23.9), N(24, note=52)]
    te = _copied(p, [0], 4, 7, anchor=4, length=4, tracks=[0])
    assert te.paste_events(p, 1, 20) == 2
    assert _tape(p, 1) == [(ETYPE_PGM, 0, 3), (ETYPE_PATCH, 19, 50), (ETYPE_PATCH, 20, 60),
                           (ETYPE_CC, 21.4, 7), (ETYPE_PATCH, 24, 52)]


def test_ctrl_v_clears_every_arrival_track_even_without_copied_events():
    p = _pattern()
    p._tape[0] = [N(4)]
    p._tape[2] = [N(5, note=70)]
    p._tape[3] = [N(5, note=71), N(9, note=72)]
    te = _copied(p, [0, 1], 4, 7, anchor=4, length=4, tracks=[0, 1])
    te.paste_events(p, 2, 4)
    assert _tape(p, 2) == [(ETYPE_PATCH, 4, 60)]
    assert _tape(p, 3) == [(ETYPE_PATCH, 9, 72)]              # rien copié, plage vidée


def test_ctrl_v_nothing_to_paste_removes_nothing():
    """Rien ne tombe dans le pattern : la plage d'arrivée n'est pas vidée
    (Phase 9 étape 29c2, correctif ; testé en 29c3)."""
    p = _pattern()
    p._tape[0] = [N(30)]
    p._tape[1] = [N(20, note=50), N(22, note=51)]
    te = _copied(p, [0], 0, 31, anchor=0, length=32, tracks=[0])
    assert te.paste_events(p, 1, 20) == 0
    assert _tape(p, 1) == [(ETYPE_PATCH, 20, 50), (ETYPE_PATCH, 22, 51)]
    assert te.paste_events(p, 1, 20, merge=True) == 0
    assert _tape(p, 1) == [(ETYPE_PATCH, 20, 50), (ETYPE_PATCH, 22, 51)]


def test_ctrl_v_pad_off_the_grid_alone_removes_nothing():
    p = _pattern()
    p._tape[0] = [G(4)]
    p._tape[1] = [N(4, note=50)]
    te = _copied(p, [0], 4, 4, anchor=4, length=1, tracks=[0])
    te._event_clipboard.events[0]["tape"].payload["pad"] = p._num_pads
    assert te.paste_events(p, 1, 4) == 0
    assert _tape(p, 1) == [(ETYPE_PATCH, 4, 50)]


def test_ctrl_v_leaves_other_tracks():
    p = _pattern()
    p._tape[0] = [N(4)]
    p._tape[2] = [N(5, note=70)]
    te = _copied(p, [0], 4, 7, anchor=4, length=4, tracks=[0])
    te.paste_events(p, 1, 4)
    assert _tape(p, 2) == [(ETYPE_PATCH, 5, 70)]


def test_ctrl_v_keeps_the_arrival_bank_header():
    p = _pattern()
    p._tape[0] = [N(1)]
    p._tape[1] = [PGM(0, program=9), CC(0, num=0, value=2), CC(0, num=32, value=1),
                  CC(0, num=7, value=50), N(0, note=40)]
    te = _copied(p, [0], 0, 3, anchor=0, length=4, tracks=[0])
    te.paste_events(p, 1, 0)
    assert _tape(p, 1) == [(ETYPE_CC, 0, 0), (ETYPE_CC, 0, 32), (ETYPE_PGM, 0, 9),
                           (ETYPE_PATCH, 1, 60)]                 # CC#7 et la note retirés


def test_shift_v_merges_nothing_removed():
    p = _pattern()
    p._tape[0] = [N(4)]
    p._tape[1] = [N(20, note=51), CC(21)]
    te = _copied(p, [0], 4, 7, anchor=4, length=4, tracks=[0])
    te.paste_events(p, 1, 20, merge=True)
    assert _tape(p, 1) == [(ETYPE_PATCH, 20, 51), (ETYPE_PATCH, 20, 60), (ETYPE_CC, 21, 7)]


def test_shift_v_grid_same_cell_keeps_the_loudest():
    p = _pattern()
    p._tape[0] = [G(3, pad=1, vel=100), G(3, pad=2, vel=30)]
    p._tape[1] = [G(8, pad=1, vel=40), G(8, pad=2, vel=110), G(8, pad=3, vel=60)]
    te = _copied(p, [0], None, None, tracks=[0])
    te.paste_events(p, 1, 8, merge=True)
    cells = sorted((e.payload["pad"], e.payload["vel"]) for e in p._tape[1])
    assert cells == [(1, 100), (2, 110), (3, 60)]                # une note par case


def test_fraction_of_step_kept_at_paste():
    p = _pattern()
    p._tape[0] = [N(4), BEND(5.25)]
    te = _copied(p, [0], 4, 7, anchor=4, length=4, tracks=[0])
    te.paste_events(p, 2, 10)
    assert sorted(e.time for e in p._tape[2]) == [10, 11.25]


def test_out_of_the_pattern_ignored():
    p = _pattern()                                          # 32 pas, 16 pistes
    p._tape[0] = [N(4), N(9)]
    p._tape[1] = [N(4)]
    te = _copied(p, [0, 1], 4, 9, anchor=4, length=6, tracks=[0, 1])
    last = p._num_tracks - 1
    assert te.paste_events(p, last, 30) == 1                 # 9 → 35 et piste 1 → hors
    assert _tape(p, last) == [(ETYPE_PATCH, 30, 60)]


def test_grid_pad_out_of_the_grid_ignored():
    p = _pattern()
    te = TrackEditor()
    te._event_clipboard = _EventClipboard([
        {"type": "note", "etype": ETYPE_GRID, "track": 0, "offset": 0, "rel_track": 0,
         "rel_offset": 0, "pad": p._num_pads, "vel": 90},
        {"type": "note", "etype": ETYPE_GRID, "track": 0, "offset": 0, "rel_track": 0,
         "rel_offset": 1, "pad": 0, "vel": 90}])
    assert te.paste_events(p, 0, 4) == 1
    assert [(e.time, e.payload["pad"]) for e in p._tape[0]] == [(5, 0)]


def test_empty_event_clipboard_pastes_nothing():
    p = _pattern()
    assert TrackEditor().paste_events(p, 0, 0) == 0


def test_pasted_events_are_copies():
    p = _pattern()
    p._tape[0] = [N(4)]
    te = _copied(p, [0], 4, 7, anchor=4, length=4, tracks=[0])
    te.paste_events(p, 1, 0)
    te.paste_events(p, 2, 0)
    a, b = p._tape[1][0], p._tape[2][0]
    a.payload["vel"] = 1
    assert b.payload["vel"] == 90 and te._event_clipboard.events[0]["tape"].payload["vel"] == 90


def test_old_entries_without_tape_pasted_by_type():
    p = _pattern()
    entries = [
        {"type": "note", "etype": ETYPE_GRID, "pad": 2, "vel": 70, "dur_override": 120},
        {"type": "note", "etype": ETYPE_KIT, "pad": 5, "vel": 80, "dur": 200},
        {"type": "cc", "etype": ETYPE_CC, "cc_num": 11, "value": 33},
        {"type": "pgm", "etype": ETYPE_PGM, "program": 4},
        {"type": "bend", "etype": ETYPE_BEND, "value": 1234},
    ]
    te = TrackEditor()
    te._event_clipboard = _EventClipboard([dict(e, track=0, offset=i, rel_track=0,
                                                rel_offset=i, channel=1)
                                           for i, e in enumerate(entries)])
    assert te.paste_events(p, 0, 4) == 5
    got = {e.etype: e for e in p._tape[0]}
    assert (got[ETYPE_GRID].dur, got[ETYPE_GRID].payload) == (120, {"pad": 2, "vel": 70})
    assert (got[ETYPE_KIT].dur, got[ETYPE_KIT].payload) == (200, {"note": 5, "vel": 80})
    assert got[ETYPE_CC].payload == {"cc_num": 11, "value": 33}
    assert got[ETYPE_PGM].payload == {"program": 4}
    assert got[ETYPE_BEND].payload == {"value": 1234}
    assert all(e.channel == 1 for e in p._tape[0])
    assert sorted(e.time for e in p._tape[0]) == [4, 5, 6, 7, 8]


def test_default_clipboard_length_and_tracks():
    cb = _EventClipboard([{"rel_track": 2, "rel_offset": 3.5}])
    assert (cb.length, cb.num_tracks) == (4, 3)
    cb = _EventClipboard([], length=8, num_tracks=2)
    assert (cb.length, cb.num_tracks) == (8, 2)


# ---------------------------------------------------------------------------
# Export audio des notes : les entrées nouvelles servent comme avant
# ---------------------------------------------------------------------------

def test_export_of_the_event_clipboard_notes_only():
    p = _pattern()
    p._tape[0] = [G(3, pad=2, vel=70, dur=150), N(20), CC(21)]
    te = _copied(p, [0], None, None, tracks=[0])
    pat = audio_export.event_clipboard_pattern(te._event_clipboard.events, p)
    assert pat._num_bars == 2
    got = sorted((e.etype, e.time, e.dur) for e in pat._tape[0])
    assert got == [(ETYPE_GRID, 3, 150), (ETYPE_PATCH, 20, 300)]


def test_track_clipboard_class_unchanged():
    """_ClipboardData garde sa forme (pistes, plage) : rien n'y bouge en 29b1."""
    cb = _ClipboardData(1, 1, 16, {}, tracks=[2], range=(4, 8))
    assert (cb.tracks, cb.range) == ([2], (4, 8))
