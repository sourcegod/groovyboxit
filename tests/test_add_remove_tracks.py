#python3
"""
    File: tests/test_add_remove_tracks.py
    Ajout et suppression de pistes, couche des données (Phase 9 étape 15c1,
    tests de 15b1, docs/DESIGN.md § Phase 9 étape 15a, D1, D2, D5, D11) :
    - Pattern.new_track_values : réglages d'une piste ajoutée, canal 1 ;
    - Pattern.insert_tracks : place, pistes déplacées avec leurs réglages
      et leurs événements (clips audio compris), type, listes reconstruites,
      effets indépendants, bornes de at, n < 1 ;
    - Pattern.remove_tracks : pistes suivantes remontées, indices hors du
      pattern et doublons, au moins une piste (ValueError) ;
    - from_dict : nombre de pistes enregistré gardé (1, 3, 120), au moins 1,
      assez pour les événements lus ;
    - TrackRouter.insert_tracks / remove_tracks : 14 listes décalées (13 avant 16d1)
      ensemble, listes remplacées, canal courant, Post-Fader par défaut du
      routeur, pistes déplacées ou retirées coupées (notes, clips, voix
      suivies), pistes d'avant intactes ; pattern et routeur alignés.
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np
import pytest

import track_effects as tfx
from audio.sound_device_driver import Mixer, SdSound
from pattern import (Pattern, TapeEvent, ETYPE_GRID, ETYPE_AUDIO, TRACK_MIDI,
                     TRACK_AUDIO, clip_payload)
from rack import Rack
from track_router import TrackRouter

SR = 44100


class _Snd:
    pad_notes, gm_note_map = [], {}

    def __getattr__(self, name):
        return lambda *a, **k: None

    def render_copy(self, driver):
        return _Snd()


def _router():
    return TrackRouter(Rack(), "/fake", _Snd(), lambda msg: None, driver=Mixer(SR),
                       schedule=lambda *a: None)


def _hit(pad=0):
    return TapeEvent(ETYPE_GRID, payload={"pad": pad, "vel": 100}, time=0)


def _marked_pattern():
    """Pattern à 16 pistes : piste t à volume 10 + t, pan t, canal t, une
    frappe sur le pad t (repères pour suivre les pistes déplacées)."""
    p = Pattern()
    for t in range(16):
        p._track_volumes[t] = 10 + t
        p._track_pans[t] = t
        p._track_names[t] = f"P{t + 1}"
        p._tape[t].append(_hit(t))
    return p


def _marks(p):
    return [p._track_names[t] for t in range(p._num_tracks)]


def _assert_aligned(p):
    assert len(p._tape) == p._num_tracks
    for name in Pattern.TRACK_LISTS:
        assert len(getattr(p, name)) == p._num_tracks, name


# ---------------------------------------------------------------------------
# Pattern.new_track_values (D5)
# ---------------------------------------------------------------------------

def test_new_track_values_cover_every_track_list():
    assert set(Pattern.new_track_values()) == set(Pattern.TRACK_LISTS)


def test_new_track_values_defaults_channel_1():
    v = Pattern.new_track_values()
    assert (v["_track_slots"], v["_track_volumes"], v["_track_pans"]) == (0, 100, 0)
    assert v["_track_mutes"] is False and v["_track_solos"] is False
    assert v["_track_channels"] == 0                   # canal 1, pas default_channel
    assert v["_track_midi_ins"] == v["_track_midi_outs"] == ""
    assert v["_track_audio_ins"] == v["_track_names"] == ""
    assert v["_track_effects"] == tfx.default()
    assert v["_track_post_fader"] is True
    assert v["_track_kinds"] == TRACK_MIDI


@pytest.mark.parametrize("kind, expected", [
    (TRACK_AUDIO, TRACK_AUDIO), (TRACK_MIDI, TRACK_MIDI), ("autre", TRACK_MIDI)])
def test_new_track_values_kind(kind, expected):
    assert Pattern.new_track_values(kind)["_track_kinds"] == expected


# ---------------------------------------------------------------------------
# Pattern.insert_tracks (D4, D5, D11)
# ---------------------------------------------------------------------------

def test_insert_after_current_track():
    p = _marked_pattern()
    assert p.insert_tracks(3, 2) == [3, 4]             # après la piste 3 (indice 2)
    assert p._num_tracks == 18
    _assert_aligned(p)
    assert _marks(p)[:6] == ["P1", "P2", "P3", "", "", "P4"]
    assert _marks(p)[-1] == "P16"


def test_inserted_tracks_empty_with_new_track_values():
    p = _marked_pattern()
    p.insert_tracks(5, 3)
    v = Pattern.new_track_values()
    for t in (5, 6, 7):
        assert p._tape[t] == []
        for name in Pattern.TRACK_LISTS:
            assert getattr(p, name)[t] == v[name], (t, name)


def test_moved_tracks_keep_settings_and_events():
    p = _marked_pattern()
    p._track_channels[9] = 9
    p.insert_tracks(2, 4)
    for old in range(2, 16):
        new = old + 4
        assert p._track_volumes[new] == 10 + old
        assert p._track_pans[new] == old
        assert [ev.payload["pad"] for ev in p._tape[new]] == [old]
    assert p._track_channels[13] == 9                  # canal gardé (D5)
    assert p._track_volumes[:2] == [10, 11]            # pistes d'avant intactes


def test_audio_clip_moves_with_its_track():
    p = Pattern()
    p._track_kinds[4] = TRACK_AUDIO
    p._tape[4].append(TapeEvent(ETYPE_AUDIO, payload=clip_payload("prise.wav"), time=0))
    p.insert_tracks(0, 1)
    assert p.audio_clips() == [(5, p._tape[5][0])]
    assert p.is_audio_track(5) and not p.is_audio_track(4)


def test_insert_audio_tracks_all_channel_1():
    p = Pattern()
    p.insert_tracks(16, 3, TRACK_AUDIO)
    assert p._track_kinds[16:] == [TRACK_AUDIO] * 3
    assert p._track_channels[16:] == [0] * 3
    assert p.is_audio_track(18)


def test_inserted_effects_are_separate_objects():
    p = Pattern()
    p.insert_tracks(0, 3)
    fx = p._track_effects[:3]
    assert len({id(f) for f in fx}) == 3
    fx[0]["bypass"] = True
    assert p._track_effects[1]["bypass"] is False


def test_insert_rebuilds_lists():
    p = Pattern()
    before = {name: getattr(p, name) for name in Pattern.TRACK_LISTS}
    tape = p._tape
    p.insert_tracks(1, 1)
    for name, lst in before.items():
        assert getattr(p, name) is not lst, name
        assert len(lst) == 16, name                     # l'ancienne liste n'a pas bougé
    assert p._tape is not tape and len(tape) == 16


@pytest.mark.parametrize("at, first", [(0, 0), (16, 16), (-3, 0), (40, 16)])
def test_insert_position_bounded(at, first):
    p = _marked_pattern()
    assert p.insert_tracks(at, 1) == [first]
    assert p._track_names[first] == ""


@pytest.mark.parametrize("n", [0, -2])
def test_insert_nothing_below_1(n):
    p = _marked_pattern()
    assert p.insert_tracks(3, n) == []
    assert p._num_tracks == 16 and _marks(p)[3] == "P4"


def test_insert_completes_a_short_tape_first():
    p = Pattern()
    p._tape = p._tape[:10]                             # tape plus courte (ancien chemin)
    p.insert_tracks(16, 1)
    assert len(p._tape) == p._num_tracks == 17


# ---------------------------------------------------------------------------
# Pattern.remove_tracks (D6, D7, D11)
# ---------------------------------------------------------------------------

def test_remove_tracks_next_ones_move_up():
    p = _marked_pattern()
    assert p.remove_tracks([1, 4]) == [1, 4]
    assert p._num_tracks == 14
    _assert_aligned(p)
    assert _marks(p)[:4] == ["P1", "P3", "P4", "P6"]
    assert p._track_volumes[3] == 15
    assert [ev.payload["pad"] for ev in p._tape[3]] == [5]


def test_remove_ignores_outside_and_duplicates_and_sorts():
    p = _marked_pattern()
    assert p.remove_tracks([7, 2, 2, 16, -1, 99]) == [2, 7]
    assert p._num_tracks == 14


def test_remove_nothing_valid_changes_nothing():
    p = _marked_pattern()
    assert p.remove_tracks([16, 30]) == []
    assert p._num_tracks == 16


def test_remove_down_to_one_track():
    p = _marked_pattern()
    p.remove_tracks(range(1, 16))
    assert p._num_tracks == 1 and _marks(p) == ["P1"]
    _assert_aligned(p)


def test_remove_all_tracks_refused_nothing_removed():
    p = _marked_pattern()
    with pytest.raises(ValueError):
        p.remove_tracks(range(16))
    assert p._num_tracks == 16 and _marks(p)[15] == "P16"
    q = Pattern()
    q.remove_tracks(range(1, 16))
    with pytest.raises(ValueError):
        q.remove_tracks([0])                           # la dernière piste (D7)


def test_remove_then_insert_round_trip_of_lists():
    p = _marked_pattern()
    p.remove_tracks([0])
    p.insert_tracks(0, 1)
    assert _marks(p)[1:] == [f"P{t + 1}" for t in range(1, 16)]
    _assert_aligned(p)


# ---------------------------------------------------------------------------
# from_dict : nombre de pistes gardé (D1, D2)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("n", [1, 3, 17, 120])
def test_track_count_saved_and_read_back(n):
    p = Pattern()
    if n < 16:
        p.remove_tracks(range(n, 16))
    else:
        p.insert_tracks(16, n - 16)
    p._track_names[n - 1] = "dernière"
    q = Pattern()
    q.from_dict(p.to_dict())
    assert q._num_tracks == n
    _assert_aligned(q)
    assert q._track_names[n - 1] == "dernière"


def test_from_dict_at_least_one_track():
    d = Pattern().to_dict()
    d["num_tracks"], d["tape_v2"] = 0, []
    q = Pattern()
    q.from_dict(d)
    assert q._num_tracks == 1
    _assert_aligned(q)


def test_from_dict_enough_tracks_for_the_events():
    """num_tracks plus petit que la tape lue : aucune piste d'événements perdue."""
    p = Pattern()
    p._tape[12].append(_hit(3))
    d = p.to_dict()
    d["num_tracks"] = 4
    q = Pattern()
    q.from_dict(d)
    assert q._num_tracks == 16
    _assert_aligned(q)
    assert [ev.payload["pad"] for ev in q._tape[12]] == [3]


def test_from_dict_longer_lists_cut_to_track_count():
    p = Pattern()
    p.remove_tracks(range(3, 16))
    d = p.to_dict()
    d["track_volumes"] = [50] * 16                     # liste plus longue (script)
    q = Pattern()
    q.from_dict(d)
    assert q._track_volumes == [50] * 3
    _assert_aligned(q)


# ---------------------------------------------------------------------------
# TrackRouter.insert_tracks / remove_tracks (D11)
# ---------------------------------------------------------------------------

def _marked_router():
    r = _router()
    for t in range(16):
        r._track_volumes[t] = 10 + t
        r._track_channels[t] = t % 16
        r._track_cur_channels[t] = t % 16
    return r


def _assert_router_aligned(r):
    for name in TrackRouter.TRACK_LISTS:
        assert len(getattr(r, name)) == r.num_tracks, name


def test_router_track_lists_are_the_14_lists():
    r = _router()
    assert len(TrackRouter.TRACK_LISTS) == 14                  # + _track_frozen (16d1)
    assert "_track_cur_channels" in TrackRouter.TRACK_LISTS
    assert "_track_frozen" in TrackRouter.TRACK_LISTS
    for name in TrackRouter.TRACK_LISTS:
        assert len(getattr(r, name)) == 16, name


def test_router_insert_shifts_every_list():
    r = _marked_router()
    assert r.insert_tracks(3, 2, "audio") == [3, 4]
    assert r.num_tracks == 18
    _assert_router_aligned(r)
    assert r._track_volumes[:6] == [10, 11, 12, 100, 100, 13]
    assert r._track_kinds[3:5] == ["audio"] * 2 and r._track_kinds[5] == "midi"
    assert r._track_channels[3:5] == [0, 0] and r._track_cur_channels[3:5] == [0, 0]
    assert r._track_channels[5] == 3 and r._track_cur_channels[5] == 3
    assert r._track_effects[3] == tfx.default()
    assert r._track_effects[3] is not r._track_effects[4]


def test_router_new_track_post_fader_follows_router_default(monkeypatch):
    r = _router()
    monkeypatch.setattr(TrackRouter, "DEFAULT_POST_FADER", False)
    r.insert_tracks(0, 1)
    assert r._track_post_fader[0] is False


def test_router_lists_replaced_not_changed_in_place():
    r = _router()
    before = {name: getattr(r, name) for name in TrackRouter.TRACK_LISTS}
    r.insert_tracks(0, 1)
    r.remove_tracks([5])
    for name, lst in before.items():
        assert getattr(r, name) is not lst and len(lst) == 16, name


def test_router_remove_moves_next_ones_up():
    r = _marked_router()
    assert r.remove_tracks([0, 2, 40]) == [0, 2]
    assert r.num_tracks == 14
    _assert_router_aligned(r)
    assert r._track_volumes[:3] == [11, 13, 14]
    assert r._track_cur_channels[:3] == [1, 3, 4]


def test_router_remove_all_refused():
    r = _marked_router()
    with pytest.raises(ValueError):
        r.remove_tracks(range(16))
    assert r.num_tracks == 16 and r._track_volumes[0] == 10
    assert r.remove_tracks([]) == [] and r.insert_tracks(2, 0) == []


@pytest.mark.parametrize("op, first", [
    (lambda r: r.insert_tracks(5, 2), 5),
    (lambda r: r.remove_tracks([9, 5]), 5),
    (lambda r: r.insert_tracks(16, 1), 16),
])
def test_router_cuts_moved_or_removed_tracks_only(monkeypatch, op, first):
    r = _router()
    cut, forgot = [], []
    monkeypatch.setattr(r, "cut_track_notes", cut.append)
    monkeypatch.setattr(r, "forget_track_voices", forgot.append)
    op(r)
    assert cut == list(range(first, 16))
    assert forgot == cut


def test_router_real_cut_stops_clips_and_forgets_voices():
    """Vrai chemin : clips des pistes déplacées arrêtés au pilote, voix
    suivies oubliées ; ceux des pistes d'avant gardés."""
    r = _router()
    r._track_kinds[1] = r._track_kinds[6] = "audio"
    driver = r._driver
    snd = SdSound(np.zeros((SR, 2), dtype=np.float32), SR)
    before = driver.play(snd)
    after = driver.play(snd)
    r._clip_voices = {"a": (1, before), "b": (6, after)}
    r._live_voices = {1: ["v1"], 6: ["v6"]}
    r.insert_tracks(4, 1)
    assert r._clip_voices == {"a": (1, before)}
    assert any(v is before for v in driver._voices)
    assert not any(v is after for v in driver._voices)
    assert r._live_voices == {1: ["v1"]}


# ---------------------------------------------------------------------------
# Pattern et routeur alignés
# ---------------------------------------------------------------------------

def test_pattern_and_router_same_shift():
    p, r = _marked_pattern(), _marked_router()
    for obj in (p, r):
        obj.insert_tracks(2, 3, TRACK_AUDIO)
        obj.remove_tracks([0, 7])
    assert p._num_tracks == r.num_tracks == 17
    assert p._track_volumes == r._track_volumes
    assert p._track_kinds == r._track_kinds
    assert p._track_channels == r._track_channels
    assert p._track_channels[:4] == [1, 0, 0, 0]       # piste 2 d'origine, puis 3 ajoutées (canal 1)
