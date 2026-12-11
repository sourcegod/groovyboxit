#python3
"""
    File: tests/test_render_single_track.py
    Rendu en une seule piste (Phase 9 étape 18, docs/DESIGN.md § 18a R6) :
    - audio_export.render_tracks (18c1, tests de 18b1) : plusieurs pistes
      mélangées dans un seul fichier, post-fader par défaut (somme des
      pistes rendues seules, effets, volume et pan de chacune), pré-fader
      sur demande ; Mutes, Solos et pan global ignorés ; les autres pistes
      absentes ; doublons et ordre sans effet ; liste vide ou piste hors du
      pattern refusées ; mono ; longueur du pattern, régime établi ; routeur
      de l'écoute inchangé ; render_track passe par lui (pré-fader du gel).
    - zone de temps (Phase 9 étape 20g1, tests de 20f1) : window = notes de
      la zone seules, suivies de la résonance (bornée), sans repli ; sans
      zone, régime établi inchangé ; render_track transmet la zone.
    Date: Wed, 09/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np
import pytest

import track_effects
from audio import audio_export as ax
from test_audio_export import Live, SR, _grid, _pattern          # noqa: F401
from test_export_effects import _delay


@pytest.fixture
def live(tmp_path):
    lv = Live(tmp_path)
    for t in range(3):                         # trois pistes sur le kit (slot 0)
        lv.router._track_slots[t] = 0
    return lv


def _three(live):
    """Piste 0 : frappe à 1,5 s et écho replié au début ; piste 1 : frappe
    à 0,5 s ; piste 2 : frappe à 1 s (jamais source)."""
    pat = _pattern()
    _grid(pat, 0, 1, 12)
    live.router._track_effects[0] = _delay(600)
    _grid(pat, 1, 2, 4)
    _grid(pat, 2, 3, 8)
    return pat


def _tracks(pat, live, tracks, **kw):
    return ax.render_tracks(pat, pat.tempo_map(), live.router, live.vm, tracks, **kw)


def _one(pat, live, track, **kw):
    return ax.render_track(pat, pat.tempo_map(), live.router, live.vm, track, **kw)


# ---------------------------------------------------------------------------
# Mélange
# ---------------------------------------------------------------------------

def test_mix_is_the_sum_of_the_tracks_rendered_alone(live):
    pat = _three(live)
    live.router._track_volumes[0], live.router._track_pans[1] = 60, -50
    a = _one(pat, live, 0, pre_fader=False)
    b = _one(pat, live, 1, pre_fader=False)
    assert a.data.any() and b.data.any()
    mix = _tracks(pat, live, [0, 1])
    assert np.allclose(mix.data, a.data + b.data, atol=1e-6)


def test_post_fader_by_default(live):
    pat = _three(live)
    ref = _tracks(pat, live, [0, 1])
    live.router._track_volumes[1] = 30
    assert not np.allclose(_tracks(pat, live, [0, 1]).data, ref.data)
    live.router._track_volumes[1], live.router._track_pans[0] = 100, 100
    panned = _tracks(pat, live, [0, 1])
    assert np.allclose(panned.data[:, 0], _one(pat, live, 1, pre_fader=False).data[:, 0],
                       atol=1e-6)                          # piste 0 tout à droite


def test_effects_of_each_track_are_kept(live):
    pat = _three(live)
    wet = _tracks(pat, live, [0, 1])
    live.router._track_effects[0] = track_effects.default()
    dry = _tracks(pat, live, [0, 1])
    assert wet.data[:SR // 4].any() and not dry.data[:SR // 4].any()   # écho replié


def test_pre_fader_ignores_volume_and_pan(live):
    pat = _three(live)
    ref = _tracks(pat, live, [0, 1], pre_fader=True)
    r = live.router
    r._track_volumes[0], r._track_pans[0], r._track_volumes[1], r._track_pans[1] = 40, 70, 20, -90
    res = _tracks(pat, live, [0, 1], pre_fader=True)
    assert res.data.any() and np.allclose(res.data, ref.data)
    a = _one(pat, live, 0)
    b = _one(pat, live, 1)
    assert np.allclose(res.data, a.data + b.data, atol=1e-6)


def test_mutes_solos_and_global_pan_ignored(live):
    pat = _three(live)
    ref = _tracks(pat, live, [0, 1])
    r = live.router
    r._track_mutes[0], r._track_solos[2], r.master_pan, r.master_volume = True, True, -70, 0.3
    assert np.allclose(_tracks(pat, live, [0, 1]).data, ref.data)


def test_only_the_given_tracks(live):
    pat = _three(live)
    mix = _tracks(pat, live, [0, 1])
    pat._tape[2].clear()
    assert np.allclose(mix.data, _tracks(pat, live, [0, 1]).data)
    assert not _tracks(pat, live, [2]).data.any()


def test_track_two_alone_is_heard_when_given(live):
    pat = _three(live)
    assert _tracks(pat, live, [2]).data.any()
    assert not np.allclose(_tracks(pat, live, [0, 1, 2]).data, _tracks(pat, live, [0, 1]).data)


def test_duplicates_order_and_iterables_do_not_matter(live):
    pat = _three(live)
    ref = _tracks(pat, live, [0, 1])
    for tracks in ([1, 0, 1, 1], iter((1, 0))):
        assert np.allclose(_tracks(pat, live, tracks).data, ref.data)


# ---------------------------------------------------------------------------
# Refus
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("tracks", [[], (), set()])
def test_empty_list_refused(live, tracks):
    with pytest.raises(ValueError, match="aucune piste"):
        _tracks(_three(live), live, tracks)


@pytest.mark.parametrize("bad", [-1, 16, 99])
def test_track_outside_the_pattern_refused(live, bad):
    pat = _three(live)
    with pytest.raises(ValueError, match=f"piste {bad + 1} hors du pattern \\(16 pistes\\)"):
        _tracks(pat, live, [0, bad])


def test_last_track_of_a_pattern_accepted(live):
    pat = _three(live)
    _grid(pat, 15, 1, 0)
    live.router._track_slots[15] = 0
    assert _tracks(pat, live, [15]).data.any()


def test_refusal_before_any_rendering(live, monkeypatch):
    called = []
    monkeypatch.setattr(ax, "render_pattern", lambda *a, **k: called.append(1))
    with pytest.raises(ValueError):
        _tracks(_three(live), live, [3, 40])
    assert called == []


# ---------------------------------------------------------------------------
# Forme du résultat
# ---------------------------------------------------------------------------

def test_length_is_the_pattern_and_loops(live):
    res = _tracks(_three(live), live, [0, 1])
    assert len(res.data) == res.pattern_samples == 2 * SR and res.looped
    assert res.data.shape[1] == 2 and res.data.dtype == np.float32


def test_mono_is_the_mean_of_both_channels(live):
    pat = _three(live)
    live.router._track_pans[0], live.router._track_pans[1] = 80, -30
    stereo = _tracks(pat, live, [0, 1])
    mono = _tracks(pat, live, [0, 1], mono=True)
    assert mono.data.shape == (len(stereo.data), 1) and mono.data.dtype == np.float32
    assert np.allclose(mono.data[:, 0], stereo.data.mean(axis=1), atol=1e-6)


def test_not_clipped(live):
    pat = _three(live)
    for t in range(3):
        live.router._track_volumes[t] = 200
        _grid(pat, t, 1, 4)                    # trois frappes ensemble à 0,5 s
    res = _tracks(pat, live, [0, 1, 2])
    assert np.abs(res.data).max() > 1.0


def test_live_router_untouched(live):
    pat = _three(live)
    r = live.router
    r._track_volumes[0], r._track_pans[1], r._track_mutes[0] = 40, 70, True
    _tracks(pat, live, [0, 1], pre_fader=True)
    assert (r._track_volumes[0], r._track_pans[1], r._track_mutes[0]) == (40, 70, True)
    assert not hasattr(r, "_render_neutral") or r._render_neutral == ()


# ---------------------------------------------------------------------------
# render_track passe par render_tracks
# ---------------------------------------------------------------------------

def test_render_track_delegates_with_one_track(live, monkeypatch):
    seen = []
    real = ax.render_tracks
    monkeypatch.setattr(ax, "render_tracks",
                        lambda *a, **k: (seen.append((a[4], k["pre_fader"], k["mono"])),
                                         real(*a, **k))[1])
    pat = _three(live)
    _one(pat, live, 1)
    _one(pat, live, 0, pre_fader=False, mono=True)
    assert seen == [([1], True, False), ([0], False, True)]


def test_render_track_stays_pre_fader_by_default(live):
    pat = _three(live)
    ref = _one(pat, live, 0)
    live.router._track_volumes[0] = 30
    assert np.allclose(_one(pat, live, 0).data, ref.data)
    assert np.allclose(_tracks(pat, live, [0], pre_fader=True).data, ref.data)
    assert not np.allclose(_tracks(pat, live, [0]).data, ref.data)


# ---------------------------------------------------------------------------
# Zone de temps (Phase 9 étape 20g1, tests de 20f1, § 20a1 T4)
# ---------------------------------------------------------------------------

def _zoned(live):
    """Deux mesures (32 pas, 4 s) ; piste 0 : frappe au pas 4 (avant la
    zone) et au pas 30 (à 1,75 s dans la zone : son écho de 600 ms la
    dépasse) ; zone [16, 32)."""
    pat = _pattern(bars=2)
    _grid(pat, 0, 1, 4)
    _grid(pat, 0, 1, 30)
    live.router._track_effects[0] = _delay(600)
    return pat, ax.selection_window(16, 31)


def _first(data):
    idx = np.flatnonzero(np.abs(data[:, 0]) > 1e-5)
    return int(idx[0]) if len(idx) else None


def test_zone_renders_only_its_notes(live):
    pat, window = _zoned(live)
    res = _tracks(pat, live, [0], window=window)
    assert _first(res.data) == round(14 * 0.125 * SR)        # pas 30 = 1,75 s dans la zone


def test_zone_keeps_the_tail_of_the_effects(live):
    pat, window = _zoned(live)
    res = _tracks(pat, live, [0], window=window)
    zone = 2 * SR                                              # 16 pas à 120 BPM
    assert res.pattern_samples == zone and len(res.data) > zone
    assert res.tail_samples == len(res.data) - zone and res.tail_samples > 0
    assert np.abs(res.data[zone:, 0]).max() > 1e-3            # l'écho après la zone
    assert not res.looped and res.passes == 1


def test_zone_tail_is_not_folded_to_the_start(live):
    pat, window = _zoned(live)
    res = _tracks(pat, live, [0], window=window)
    assert not np.abs(res.data[:round(14 * 0.125 * SR) - 1]).any()


def test_zone_tail_is_bounded(live, monkeypatch):
    monkeypatch.setattr(ax, "TAIL_MAX_S", 0.25)
    pat, window = _zoned(live)
    live.router._track_effects[0] = _delay(500, feedback=95)
    res = _tracks(pat, live, [0], window=window)
    assert res.tail_cut and res.tail_samples == SR // 4


def test_without_zone_nothing_changes(live):
    pat, _window = _zoned(live)
    ref = _tracks(pat, live, [0])
    res = _tracks(pat, live, [0], window=None)
    assert np.array_equal(res.data, ref.data) and res.looped
    assert len(res.data) == 4 * SR


def test_render_track_passes_the_zone(live):
    pat, window = _zoned(live)
    one = _one(pat, live, 0, window=window, pre_fader=False)
    assert np.array_equal(one.data, _tracks(pat, live, [0], window=window).data)


def test_zone_mono_and_pre_fader(live):
    pat, window = _zoned(live)
    live.router._track_volumes[0] = 50
    post = _tracks(pat, live, [0], window=window)
    pre = _tracks(pat, live, [0], window=window, pre_fader=True, mono=True)
    assert pre.data.shape[1] == 1 and len(pre.data) == len(post.data)
    assert np.abs(pre.data).max() > np.abs(post.data).max()
