#python3
"""
    File: tests/test_track_freeze.py
    Gel des pistes, données et rendu (Phase 9 étape 16e1, tests de 16d1,
    docs/DESIGN.md § Phase 9 étape 16a G5-G8, G10, G12) :
    - track_freeze : réglages d'une piste gelée, normalize (valeurs abîmées
      du .gvp), listes, copie, clips mis de côté, repointés sans changer en
      place ;
    - Pattern : liste _track_frozen, gel (contenu mis de côté, piste audio
      sans effet en Effets Pré-Fader, volume / pan / Mute / Solo / nom
      gardés, refus), dégel, listes et _tape remplacées, .gvp, pistes
      ajoutées et retirées, fichiers des clips mis de côté ;
    - TrackRouter : liste, set_num_tracks, render_copy, set_track_values ;
      recopies routeur ↔ pattern (store, song) ;
    - rendu d'une piste : pré-fader (volume, pan, Mute, Solo, pan global
      ignorés), post-fader, la piste seule, régime établi, mono ; routeur de
      l'écoute inchangé ; volume 100 / pan 0 aux frontières d'un song ;
    - audio_takes : noms gel / rendu, WAV float 32 ;
    - une piste gelée puis rejouée depuis son clip sonne comme avant.
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np
import pytest
import soundfile as sf

import track_effects
import track_freeze as tf
from audio import audio_export as ax
from audio import audio_takes as at
from pattern import Pattern, TapeEvent, ETYPE_AUDIO, ETYPE_GRID, ETYPE_PATCH, clip_payload
from song import frozen_pattern
from track_router import TrackRouter
from ui.mw_patterns import PatternMixin
from test_audio_export import Live, SR, _grid, _pattern          # noqa: F401
from test_export_effects import _delay


def _fx(*names):
    fx = track_effects.default()
    fx["effects"] = [track_effects.new_effect(n) for n in names]
    return fx


def _clip(rel="Audios/p_pattern01_piste03_gel_001.wav", length=1000):
    return TapeEvent(ETYPE_AUDIO, payload=clip_payload(rel, 1.0, 0, length), time=0)


def _note(t=0, note=60):
    return TapeEvent(ETYPE_PATCH, dur=4, payload={"note": note, "vel": 100}, time=t)


def _set(p, name, t, value):
    lst = list(getattr(p, name))
    lst[t] = value
    setattr(p, name, lst)


def _midi_track(p, t=2):
    """Piste MIDI réglée de partout, avec deux événements."""
    _set(p, "_track_slots", t, 3)
    _set(p, "_track_channels", t, 5)
    _set(p, "_track_midi_ins", t, "Clavier")
    _set(p, "_track_midi_outs", t, "Synthé")
    _set(p, "_track_effects", t, _fx("amplifier", "delay"))
    _set(p, "_track_post_fader", t, False)
    _set(p, "_track_volumes", t, 70)
    _set(p, "_track_pans", t, -20)
    _set(p, "_track_mutes", t, True)
    _set(p, "_track_solos", t, True)
    _set(p, "_track_names", t, "Basse")
    p._tape[t].extend([_note(0, 40), _note(8, 43)])
    return p


# ---------------------------------------------------------------------------
# track_freeze
# ---------------------------------------------------------------------------

def test_frozen_values_are_track_lists():
    vals = tf.frozen_values()
    assert set(vals) <= set(Pattern.TRACK_LISTS)
    assert vals["_track_kinds"] == "audio" and vals["_track_post_fader"] is True
    assert vals["_track_effects"] == track_effects.default()
    assert vals["_track_midi_ins"] == vals["_track_midi_outs"] == vals["_track_audio_ins"] == ""
    assert "_track_slots" not in vals and "_track_channels" not in vals


def test_saved_lists_cover_what_unfreeze_restores():
    assert set(tf.SAVED_LISTS.values()) <= set(Pattern.TRACK_LISTS)
    assert set(tf.SAVED_LISTS.values()) <= set(TrackRouter.TRACK_LISTS)
    for kept in ("_track_volumes", "_track_pans", "_track_mutes", "_track_solos",
                 "_track_names"):
        assert kept not in tf.SAVED_LISTS.values()


@pytest.mark.parametrize("value", [None, 3, "x", [], {}, {"events": "x"}, {"kind": "midi"}])
def test_normalize_refuses_without_events(value):
    assert tf.normalize(value) is None


def test_normalize_fills_missing_and_damaged_values():
    saved = tf.normalize({"events": [], "kind": "synthé", "slot": True, "channel": "3",
                          "midi_in": 4, "effects": "x", "post_fader": 0})
    assert saved == {"kind": "midi", "slot": 0, "channel": 0, "midi_in": "", "midi_out": "",
                     "audio_in": "", "effects": track_effects.default(), "post_fader": True,
                     "events": []}


def test_normalize_keeps_good_values_and_only_false_post_fader():
    good = {"kind": "audio", "slot": 4, "channel": 9, "midi_in": "A", "midi_out": "B",
            "audio_in": "pipewire", "effects": _fx("amplifier"), "post_fader": False,
            "events": [[0, "PATCH", 4, 0, {"note": 60}]]}
    assert tf.normalize(good) == good
    assert tf.normalize(dict(good, post_fader="non"))["post_fader"] is True


def test_normalize_drops_damaged_events_and_copies_payloads():
    payload = {"file": "a.wav"}
    raw = {"events": [[0, "AUDIO", 0, 0, payload], [1, "PATCH"], "x",
                      [True, "PATCH", 0, 0, {}], [0, 5, 0, 0, {}], [0, "PATCH", 0, 0, []]]}
    saved = tf.normalize(raw)
    assert saved["events"] == [[0, "AUDIO", 0, 0, {"file": "a.wav"}]]
    assert saved["events"][0][4] is not payload


def test_normalize_list_length_and_damage():
    good = {"events": []}
    out = tf.normalize_list([None, good, "abîmé"], 5)
    assert out[0] is None and out[1]["events"] == [] and out[2:] == [None, None, None]
    assert tf.normalize_list("x", 2) == [None, None]
    assert len(tf.normalize_list([good] * 4, 2)) == 2


def test_copy_list_is_deep():
    saved = tf.normalize({"events": [[0, "PATCH", 0, 0, {"note": 1}]]})
    copied = tf.copy_list([saved, None])
    copied[0]["events"][0][4]["note"] = 99
    assert saved["events"][0][4]["note"] == 1 and copied[1] is None


def test_clip_files_only_audio_with_a_file():
    saved = tf.normalize({"events": [[0, "AUDIO", 0, 0, {"file": "Audios/a.wav"}],
                                     [0, "AUDIO", 0, 0, {"file": ""}],
                                     [0, "PATCH", 0, 0, {"file": "b.wav"}]]})
    assert tf.clip_files(saved) == ["Audios/a.wav"]
    assert tf.clip_files(None) == []


def test_repointed_never_changes_in_place():
    saved = tf.normalize({"events": [[0, "AUDIO", 0, 0, {"file": "a.wav", "gain": 0.5}],
                                     [2, "PATCH", 0, 0, {"note": 1}]]})
    assert tf.repointed(saved, {"x.wav": "y.wav"}) is saved
    assert tf.repointed(saved, {"a.wav": "a.wav"}) is saved
    new = tf.repointed(saved, {"a.wav": "Audios/b.wav"})
    assert new is not saved and new["events"][0] == [0, "AUDIO", 0, 0,
                                                     {"file": "Audios/b.wav", "gain": 0.5}]
    assert saved["events"][0][4]["file"] == "a.wav"
    assert new["events"][1] is saved["events"][1]
    assert tf.repointed(None, {"a.wav": "b.wav"}) is None


# ---------------------------------------------------------------------------
# Pattern : gel et dégel (G10, G12)
# ---------------------------------------------------------------------------

def test_pattern_default_not_frozen():
    p = Pattern()
    assert "_track_frozen" in Pattern.TRACK_LISTS and len(Pattern.TRACK_LISTS) == 14
    assert p._track_frozen == [None] * 16 and not p.is_frozen(0)
    assert Pattern.new_track_values()["_track_frozen"] is None
    assert not p.is_frozen(-1) and not p.is_frozen(16)


def test_freeze_puts_the_content_aside():
    p = _midi_track(Pattern())
    clip = _clip()
    saved = p.freeze_track(2, clip)
    assert p.is_frozen(2) and p._track_frozen[2] is saved
    assert {k: saved[k] for k in tf.SAVED_LISTS} == {
        "kind": "midi", "slot": 3, "channel": 5, "midi_in": "Clavier", "midi_out": "Synthé",
        "audio_in": "", "effects": _fx("amplifier", "delay"), "post_fader": False}
    assert saved["events"] == [[0, ETYPE_PATCH, 4, 0, {"note": 40, "vel": 100}],
                               [8, ETYPE_PATCH, 4, 0, {"note": 43, "vel": 100}]]


def test_frozen_track_becomes_an_audio_track_with_its_clip():
    p = _midi_track(Pattern())
    clip = _clip()
    p.freeze_track(2, clip)
    assert p._tape[2] == [clip]
    assert p._track_kinds[2] == "audio" and p._track_effects[2] == track_effects.default()
    assert p._track_post_fader[2] is True                          # Effets Pré-Fader (G6)
    assert p._track_midi_ins[2] == p._track_midi_outs[2] == p._track_audio_ins[2] == ""
    assert (p._track_slots[2], p._track_channels[2]) == (3, 5)     # gardés


def test_freeze_keeps_volume_pan_mute_solo_name():
    p = _midi_track(Pattern())
    p.freeze_track(2, _clip())
    assert (p._track_volumes[2], p._track_pans[2], p._track_mutes[2], p._track_solos[2],
            p._track_names[2]) == (70, -20, True, True, "Basse")


def test_freeze_leaves_other_tracks():
    p = _midi_track(Pattern())
    p._tape[3].append(_note())
    before = [p.track_values(t) for t in (1, 3)]
    p.freeze_track(2, _clip())
    assert [p.track_values(t) for t in (1, 3)] == before
    assert len(p._tape[3]) == 1 and not p.is_frozen(3)


def test_freeze_replaces_lists_and_tape():
    """L'état de l'Undo peut partager les listes du pattern (from_dict)."""
    p = _midi_track(Pattern())
    lists = {name: getattr(p, name) for name in Pattern.TRACK_LISTS}
    copies = {name: list(lst) for name, lst in lists.items()}
    tape, track = p._tape, p._tape[2]
    p.freeze_track(2, _clip())
    for name, lst in lists.items():
        assert lst == copies[name], name
    assert p._tape is not tape and tape[2] is track and len(track) == 2


@pytest.mark.parametrize("track", [-1, 16])
def test_freeze_refuses_a_track_outside(track):
    p = Pattern()
    with pytest.raises(ValueError, match="hors du pattern"):
        p.freeze_track(track, _clip())


def test_freeze_refuses_a_frozen_track():
    p = Pattern()
    p.freeze_track(1, _clip())
    with pytest.raises(ValueError, match="piste 2 déjà gelée"):
        p.freeze_track(1, _clip())
    assert len(p._tape[1]) == 1


def test_freeze_copies_events_payloads():
    p = _midi_track(Pattern())
    ev = p._tape[2][0]
    saved = p.freeze_track(2, _clip())
    ev.payload["note"] = 0
    assert saved["events"][0][4]["note"] == 40


def test_freeze_an_audio_track_puts_its_clips_aside():
    p = Pattern()
    _set(p, "_track_kinds", 4, "audio")
    _set(p, "_track_audio_ins", 4, "pipewire")
    p._tape[4] = [_clip("Audios/take_001.wav"), _clip("Audios/take_002.wav")]
    saved = p.freeze_track(4, _clip("Audios/gel_001.wav"))
    assert saved["kind"] == "audio" and saved["audio_in"] == "pipewire"
    assert tf.clip_files(saved) == ["Audios/take_001.wav", "Audios/take_002.wav"]
    assert [ev.payload["file"] for ev in p._tape[4]] == ["Audios/gel_001.wav"]


def test_unfreeze_restores_the_content():
    p = _midi_track(Pattern())
    before = p.track_values(2)
    clip = _clip()
    p.freeze_track(2, clip)
    removed = p.unfreeze_track(2)
    assert removed == [clip] and not p.is_frozen(2)
    assert p.track_values(2) == before
    assert [(e.time, e.etype, e.dur, e.payload) for e in p._tape[2]] == \
        [(0, ETYPE_PATCH, 4, {"note": 40, "vel": 100}), (8, ETYPE_PATCH, 4, {"note": 43, "vel": 100})]


def test_unfreeze_keeps_the_mix_of_the_moment():
    p = _midi_track(Pattern())
    p.freeze_track(2, _clip())
    for name, value in (("_track_volumes", 40), ("_track_pans", 30), ("_track_mutes", False),
                        ("_track_solos", False), ("_track_names", "Basse gelée")):
        _set(p, name, 2, value)
    p.unfreeze_track(2)
    assert (p._track_volumes[2], p._track_pans[2], p._track_mutes[2], p._track_solos[2],
            p._track_names[2]) == (40, 30, False, False, "Basse gelée")
    assert p._track_kinds[2] == "midi" and p._track_post_fader[2] is False


def test_unfreeze_gives_new_events_and_copies():
    p = _midi_track(Pattern())
    saved = p.freeze_track(2, _clip())
    p.unfreeze_track(2)
    p._tape[2][0].payload["note"] = 0
    p._track_effects[2]["effects"].clear()
    assert saved["events"][0][4]["note"] == 40 and len(saved["effects"]["effects"]) == 2
    assert all(isinstance(ev, TapeEvent) for ev in p._tape[2])


def test_unfreeze_replaces_lists_and_tape():
    p = _midi_track(Pattern())
    p.freeze_track(2, _clip())
    kinds, frozen, tape = p._track_kinds, p._track_frozen, p._tape
    p.unfreeze_track(2)
    assert kinds[2] == "audio" and frozen[2] is not None and len(tape[2]) == 1


def test_unfreeze_refuses_a_track_not_frozen():
    p = Pattern()
    with pytest.raises(ValueError, match="piste 4 non gelée"):
        p.unfreeze_track(3)
    with pytest.raises(ValueError):
        p.unfreeze_track(99)


def test_freeze_again_after_unfreeze():
    p = _midi_track(Pattern())
    p.freeze_track(2, _clip())
    p.unfreeze_track(2)
    saved = p.freeze_track(2, _clip("Audios/gel_002.wav"))
    assert saved["kind"] == "midi" and len(saved["events"]) == 2


def test_track_values_are_copies():
    p = _midi_track(Pattern())
    vals = p.track_values(2)
    assert set(vals) == set(Pattern.TRACK_LISTS)
    vals["_track_effects"]["effects"].clear()
    assert len(p._track_effects[2]["effects"]) == 2


# ---------------------------------------------------------------------------
# Pattern : .gvp, pistes ajoutées et retirées, fichiers
# ---------------------------------------------------------------------------

def _round_trip(p):
    q = Pattern()
    q.from_dict(json.loads(json.dumps(p.to_dict())))
    return q


def test_gvp_round_trip():
    p = _midi_track(Pattern())
    saved = p.freeze_track(2, _clip())
    q = _round_trip(p)
    assert q._track_frozen[2] == saved and q._track_frozen.count(None) == 15
    assert [e.etype for e in q._tape[2]] == [ETYPE_AUDIO]
    q.unfreeze_track(2)
    assert q._track_kinds[2] == "midi" and len(q._tape[2]) == 2


def test_to_dict_is_a_deep_copy():
    p = _midi_track(Pattern())
    p.freeze_track(2, _clip())
    d = p.to_dict()
    d["track_frozen"][2]["events"].clear()
    assert len(p._track_frozen[2]["events"]) == 2


def test_gvp_before_16d1_has_no_frozen_track():
    d = Pattern().to_dict()
    del d["track_frozen"]
    q = Pattern()
    q.from_dict(d)
    assert q._track_frozen == [None] * 16


def test_gvp_damaged_frozen_values():
    d = Pattern().to_dict()
    d["track_frozen"] = ["x", {"events": []}, {"kind": "midi"}]
    q = Pattern()
    q.from_dict(d)
    assert q._track_frozen[0] is None and q._track_frozen[1]["events"] == []
    assert q._track_frozen[2:] == [None] * 14


def test_inserted_and_removed_tracks_move_the_frozen_content():
    p = Pattern()
    saved = p.freeze_track(5, _clip())
    p.insert_tracks(2, 2)
    assert p._track_frozen[7] is saved and p._track_frozen[2:4] == [None, None]
    p.remove_tracks([0, 7])
    assert p._track_frozen.count(None) == 16 and len(p._track_frozen) == 16


def test_frozen_audio_files_and_repoint():
    p = Pattern()
    p._tape[1] = [_clip("Audios/take_001.wav")]
    _set(p, "_track_kinds", 1, "audio")
    p.freeze_track(1, _clip("Audios/gel_001.wav"))
    assert p.frozen_audio_files() == ["Audios/take_001.wav"]
    old = p._track_frozen
    p.repoint_frozen_files({"Audios/take_001.wav": "../Prises/take_001.wav"})
    assert p.frozen_audio_files() == ["../Prises/take_001.wav"]
    assert tf.clip_files(old[1]) == ["Audios/take_001.wav"]


def test_song_frozen_pattern_copies_the_list():
    p = Pattern()
    p.freeze_track(3, _clip())
    out = frozen_pattern(p)
    assert out._track_frozen == p._track_frozen and out._track_frozen is not p._track_frozen


# ---------------------------------------------------------------------------
# TrackRouter
# ---------------------------------------------------------------------------

@pytest.fixture
def live(tmp_path):
    return Live(tmp_path)


def test_router_list_and_set_num_tracks(live):
    r = live.router
    assert r._track_frozen == [None] * 16 and "_track_frozen" in TrackRouter.TRACK_LISTS
    r._track_frozen[15] = {"events": []}
    r.set_num_tracks(20)
    assert r._track_frozen[15] == {"events": []} and r._track_frozen[16:] == [None] * 4
    r.set_num_tracks(10)
    assert len(r._track_frozen) == 10
    assert r.is_frozen(15) is False


def test_router_is_frozen_and_insert(live):
    r = live.router
    r._track_frozen[4] = {"events": []}
    assert r.is_frozen(4) and not r.is_frozen(3) and not r.is_frozen(99)
    r.insert_tracks(0, 1)
    assert r.is_frozen(5) and r._track_frozen[0] is None
    r.remove_tracks([5])
    assert not any(r._track_frozen)


def test_router_render_copy_keeps_the_list(live):
    r = live.router
    r._track_frozen[2] = {"events": []}
    copy = r.render_copy(live.driver)
    assert copy._track_frozen == r._track_frozen and copy._track_frozen is not r._track_frozen


def test_set_track_values_from_the_pattern(live, monkeypatch):
    r = live.router
    cut = []
    monkeypatch.setattr(r, "cut_track_notes", lambda t: cut.append(("notes", t)))
    monkeypatch.setattr(r, "forget_track_voices", lambda t: cut.append(("voices", t)))
    p = _midi_track(Pattern())
    p.freeze_track(2, _clip())
    r._track_cur_channels[2] = 11
    r.set_track_values(2, p.track_values(2))
    assert cut == [("notes", 2), ("voices", 2)]
    assert r._track_kinds[2] == "audio" and r.is_frozen(2) and r._track_post_fader[2] is True
    assert (r._track_volumes[2], r._track_channels[2], r._track_cur_channels[2]) == (70, 5, 5)
    assert r._track_effects[2] == track_effects.default()


def test_set_track_values_ignores_unknown_and_played_channel(live):
    r = live.router
    r._track_cur_channels[1] = 7
    r.set_track_values(1, {"_track_names": "x", "_track_cur_channels": 3, "_track_volumes": 20})
    assert r._track_cur_channels[1] == 7 and r._track_volumes[1] == 20
    assert not hasattr(r, "_track_names")


@pytest.mark.parametrize("track", [-1, 16])
def test_set_track_values_outside_does_nothing(live, track):
    r = live.router
    before = list(r._track_volumes)
    r.set_track_values(track, {"_track_volumes": 5})
    assert r._track_volumes == before


def test_flush_and_apply_carry_the_frozen_list():
    """Recopies de mw_patterns (vers le store et depuis le store)."""
    frozen = [None] * 16
    frozen[3] = {"events": []}
    router = SimpleNamespace(
        _track_slots=[0] * 16, _track_mutes=[False] * 16, _track_solos=[False] * 16,
        _track_volumes=[100] * 16, _track_pans=[0] * 16, _track_channels=[0] * 16,
        _track_midi_outs=[""] * 16, _track_midi_ins=[""] * 16, _track_kinds=["midi"] * 16,
        _track_audio_ins=[""] * 16, _track_effects=track_effects.normalize_list(None, 16),
        _track_post_fader=[True] * 16, _track_frozen=frozen)
    win = SimpleNamespace(_router=router, _player=SimpleNamespace(_pattern=Pattern(), bpm=120))
    out = Pattern()
    PatternMixin._flush_pattern_to_store(win, out)
    assert out._track_frozen == frozen and out._track_frozen is not frozen


# ---------------------------------------------------------------------------
# Rendu d'une piste (G5-G7)
# ---------------------------------------------------------------------------

def _echo_pattern(live):
    pat = _pattern()
    _grid(pat, 0, 1, 12)                       # frappe à 1,5 s, pattern de 2 s
    live.router._track_effects[0] = _delay(600)  # écho à 2,1 s : replié à 0,1 s
    return pat


def _track(pat, live, track=0, **kw):
    return ax.render_track(pat, pat.tempo_map(), live.router, live.vm, track, **kw)


def test_pre_fader_ignores_volume_pan_mute_solo_and_global_pan(live):
    pat = _echo_pattern(live)
    ref = _track(pat, live)
    r = live.router
    r._track_volumes[0], r._track_pans[0] = 40, 70
    r._track_mutes[0], r._track_solos[5] = True, True
    r.master_pan = -60
    res = _track(pat, live)
    assert res.data.any() and np.allclose(res.data, ref.data)


def test_pre_fader_keeps_the_effects(live):
    pat = _echo_pattern(live)
    wet = _track(pat, live)
    live.router._track_effects[0] = track_effects.default()
    dry = _track(pat, live)
    assert not np.allclose(wet.data, dry.data)
    assert wet.data[:SR].any() and not dry.data[:SR].any()       # écho replié au début


def test_post_fader_applies_volume_and_pan(live):
    pat = _echo_pattern(live)
    ref = _track(pat, live, pre_fader=False)
    live.router._track_volumes[0] = 50
    low = _track(pat, live, pre_fader=False)
    assert 0 < np.abs(low.data).max() < 0.5 * np.abs(ref.data).max()
    live.router._track_volumes[0], live.router._track_pans[0] = 100, 100
    right = _track(pat, live, pre_fader=False)
    assert not right.data[:, 0].any() and right.data[:, 1].any()


def test_post_fader_ignores_mute_and_global_pan(live):
    pat = _echo_pattern(live)
    ref = _track(pat, live, pre_fader=False)
    live.router._track_mutes[0], live.router.master_pan = True, 80
    assert np.allclose(_track(pat, live, pre_fader=False).data, ref.data)


def test_only_the_track_is_rendered(live):
    pat = _echo_pattern(live)
    _grid(pat, 1, 2, 4)
    alone = _track(pat, live)
    pat._tape[1].clear()
    assert np.allclose(alone.data, _track(pat, live).data)
    assert not _track(pat, live, track=1).data.any()


def test_length_is_the_pattern_and_loops(live):
    pat = _echo_pattern(live)
    res = _track(pat, live)
    assert len(res.data) == res.pattern_samples == 2 * SR and res.looped


def test_mono_is_the_mean_of_both_channels(live):
    pat = _echo_pattern(live)
    live.router._track_pans[0] = 60
    stereo = _track(pat, live, pre_fader=False)
    mono = _track(pat, live, pre_fader=False, mono=True)
    assert mono.data.shape == (len(stereo.data), 1) and mono.data.dtype == np.float32
    assert np.allclose(mono.data[:, 0], stereo.data.mean(axis=1), atol=1e-6)
    assert mono.pattern_samples == stereo.pattern_samples


def test_live_router_untouched(live):
    pat = _echo_pattern(live)
    r = live.router
    r._track_volumes[0], r._track_pans[0], r._track_mutes[0] = 40, 70, True
    _track(pat, live)
    assert (r._track_volumes[0], r._track_pans[0], r._track_mutes[0]) == (40, 70, True)
    assert not hasattr(r, "_render_neutral") or r._render_neutral == ()


def test_neutral_mix_only_the_given_tracks():
    r = SimpleNamespace(_track_volumes=[50, 60], _track_pans=[10, 20], _render_neutral=(1, 7))
    ax._neutral_mix(r)
    assert r._track_volumes == [50, 100] and r._track_pans == [10, 0]
    plain = SimpleNamespace(_track_volumes=[50], _track_pans=[10])
    ax._neutral_mix(plain)
    assert plain._track_volumes == [50]


def test_neutral_mix_at_a_song_boundary(live):
    """_PatternState.apply remet le volume du pattern, puis le neutre."""
    pat = _pattern()
    pat._track_volumes = list(pat._track_volumes)
    pat._track_volumes[0], pat._track_pans[0] = 30, -40
    r = live.router.render_copy(live.driver)
    r._render_neutral = (0,)
    ax._PatternState(pat, ax._snapshot(pat)).apply(r)
    assert (r._track_volumes[0], r._track_pans[0]) == (100, 0)


def test_mono_data_shapes():
    assert ax.mono_data(np.ones(4)).shape == (4, 1)
    out = ax.mono_data(np.array([[1.0, 0.0], [0.5, 0.5]]))
    assert out.dtype == np.float32 and out[:, 0].tolist() == [0.5, 0.5]
    assert out.flags["C_CONTIGUOUS"]


# ---------------------------------------------------------------------------
# audio_takes (G8)
# ---------------------------------------------------------------------------

def test_names_of_freeze_and_render_files(tmp_path):
    proj = str(tmp_path / "Chanson.gvp")
    assert at.take_name(proj, 0, 2, 1) == "Chanson_pattern01_piste03_take_001.wav"
    assert at.take_name(proj, 0, 2, 1, at.FREEZE) == "Chanson_pattern01_piste03_gel_001.wav"
    assert at.take_name(proj, 1, 0, 12, at.RENDER) == "Chanson_pattern02_piste01_rendu_012.wav"


def test_next_freeze_file_counts_its_own_kind(tmp_path):
    proj = str(tmp_path / "Chanson.gvp")
    path, rel = at.next_take(proj, 0, 2, what=at.FREEZE)
    assert rel == "Audios/Chanson_pattern01_piste03_gel_001.wav"
    at.write_take(path, np.zeros(10, np.float32), SR)
    assert at.next_take(proj, 0, 2, what=at.FREEZE)[1].endswith("_gel_002.wav")
    assert at.next_take(proj, 0, 2)[1].endswith("_take_001.wav")
    assert at.next_take(proj, 0, 2, what=at.RENDER)[1].endswith("_rendu_001.wav")


def test_float_file_is_not_clipped(tmp_path):
    path = str(tmp_path / "Audios" / "g.wav")
    data = np.array([[1.8, -2.5], [0.25, 0.0]], np.float32)
    at.write_take(path, data, SR, subtype=at.FLOAT_SUBTYPE)
    back, sr = sf.read(path, dtype="float32")
    assert sf.info(path).subtype == "FLOAT" and sr == SR and np.array_equal(back, data)
    at.write_take(path, data, SR)
    assert sf.info(path).subtype == "PCM_24"


# ---------------------------------------------------------------------------
# Une piste gelée sonne comme avant (G6, G10)
# ---------------------------------------------------------------------------

def _heard(pat, live):
    """La piste 0 telle qu'on l'entend : son volume, son pan, ses effets,
    en régime établi."""
    return ax.render_pattern(pat, pat.tempo_map(), live.router, live.vm,
                             end=ax.END_LOOP, tracks=[0])


def _freeze(pat, live, tmp_path, mono=False):
    """Gel de la piste 0 par les fonctions de 16d1, comme le fera l'appli."""
    r = live.router
    res = _track(pat, live, mono=mono)
    path = str(tmp_path / "Audios" / "gel.wav")
    at.write_take(path, res.data, SR, subtype=at.FLOAT_SUBTYPE)
    r.audio_resolver = lambda rel: str(tmp_path / rel)
    for name in Pattern.TRACK_LISTS:                        # pattern = état du routeur
        if name in TrackRouter.TRACK_LISTS:
            setattr(pat, name, list(getattr(r, name))[:pat._num_tracks])
    clip = TapeEvent(ETYPE_AUDIO, payload=clip_payload("Audios/gel.wav", 1.0, 0, len(res.data)),
                     time=0)
    pat.freeze_track(0, clip)
    r.set_track_values(0, pat.track_values(0))
    return res


def test_frozen_track_sounds_the_same(live, tmp_path):
    """Piste MIDI (kit) à volume 60, pan -30, avec un écho : son volume suit
    la courbe GM ; gelée, elle devient une piste audio et doit sonner
    pareil."""
    pat = _echo_pattern(live)
    r = live.router
    r._track_volumes[0], r._track_pans[0] = 60, -30
    before = _heard(pat, live)
    _freeze(pat, live, tmp_path)
    after = _heard(pat, live)
    assert r._track_kinds[0] == "audio" and before.data.any()
    assert np.allclose(after.data, before.data, atol=2e-4)


def test_frozen_track_follows_its_volume(live, tmp_path):
    pat = _echo_pattern(live)
    _freeze(pat, live, tmp_path)
    full = _heard(pat, live)
    live.router._track_volumes[0] = 50
    half = _heard(pat, live)
    assert 0 < np.abs(half.data).max() < np.abs(full.data).max()


def test_bus_fader_curve_of_the_original_kind(live):
    """Défaut trouvé en 16e1 : gelée, une piste MIDI passait à la courbe
    linéaire des pistes audio (1,67 fois plus fort à volume 60)."""
    r = live.router
    r._track_volumes[0] = r._track_volumes[1] = 60
    r._track_kinds[0] = r._track_kinds[1] = "audio"
    r._track_frozen[0] = tf.normalize({"kind": "midi", "events": []})
    r._track_frozen[1] = tf.normalize({"kind": "audio", "events": []})
    assert r.bus_fader(0)[0] == pytest.approx(0.36)        # courbe GM gardée
    assert r.bus_fader(1)[0] == pytest.approx(0.6)         # piste audio gelée : linéaire
    r._track_frozen[0] = None
    assert r.bus_fader(0)[0] == pytest.approx(0.6)         # vraie piste audio


def test_unfreeze_copies_nested_payload_values():
    """TapeEvent ne copie que le premier niveau du payload."""
    p = Pattern()
    p._tape[1].append(TapeEvent(ETYPE_PATCH, dur=4, time=0,
                                payload={"note": 60, "vel": 100, "extra": {"a": 1}}))
    saved = p.freeze_track(1, _clip())
    p.unfreeze_track(1)
    p._tape[1][0].payload["extra"]["a"] = 2
    assert saved["events"][0][4]["extra"] == {"a": 1}


def test_tracks_added_by_a_longer_tape_are_not_frozen():
    """from_dict : plus de listes d'événements que de pistes déclarées
    (_extend_tracks complète les listes)."""
    d = Pattern().to_dict()
    d["tape_v2"] = d["tape_v2"] + [[], [], []]
    q = Pattern()
    q.from_dict(d)
    assert q._num_tracks == 19 and q._track_frozen == [None] * 19
    assert not any(q.is_frozen(t) for t in range(19))
