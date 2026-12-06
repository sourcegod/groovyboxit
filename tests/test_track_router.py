#python3
"""
    File: tests/test_track_router.py
    Tests unitaires de TrackRouter : routing piste→slot, gestion des SynthEngines,
    dispatch sonore et play_kit_pitched.
    Date: Mon, 18/05/2026
    Author: Coolbrother
"""
import sys
import os
import threading
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from unittest.mock import patch
from rack import Rack, InstrumentType
from track_router import TrackRouter

NUM_TRACKS = TrackRouter.NUM_TRACKS   # 16 depuis la Phase 7 étape 10d1
from audio.synth_engine import scale_midi_notes


@pytest.fixture(autouse=True)
def _pre_fader(monkeypatch):
    """Ces tests décrivent le volume et le pan de piste portés par les voix
    et le CC7 / CC10 : le Pré-Fader (avant la Phase 9 étape 13d1, qui met
    les pistes neuves en Post-Fader ; Post-Fader : test_post_fader.py)."""
    monkeypatch.setattr(TrackRouter, "DEFAULT_POST_FADER", False)



# ---------------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------------

class FakeSynthEngine:
    """Remplace SynthEngine — aucun fichier audio chargé."""

    def __init__(self, synths_dir=None, driver=None):
        self._loaded                   = False
        self._cache                    = {}
        self._played                   = []   # (midi, vol, pan)
        self._precomputed              = []
        self.stop_all_voices_called    = 0
        self.reset_all_controls_called = 0
        self.sustain                   = False
        self._sustained_notes          = set()
        self.release_sustain_called    = 0
        self.mod_wheel_value           = None

    def is_loaded(self):
        return self._loaded

    def load_patch(self, patch_name):
        self._loaded = True
        self._cache  = {60: b""}

    def load_single_sample(self, wav_path, root_midi=60):
        self._loaded = True

    def precompute(self, notes):
        self._precomputed = notes[:]

    def play(self, midi, vol=1.0, pan=0, duration_ms=0):
        self._played.append((midi, vol, pan))

    def stop_all_voices(self):
        self.stop_all_voices_called += 1

    def reset_all_controls(self):
        self.reset_all_controls_called += 1

    def has_full_range(self):
        return True

    def stop(self, midi_note):
        pass

    def release_sustain(self):
        self.release_sustain_called += 1
        self._sustained_notes.clear()

    def set_mod_wheel(self, value):
        self.mod_wheel_value = value


class FakeSoundManager:
    def __init__(self):
        self.played          = []   # (pad_idx, vol, pan)
        self.stop_all_called = 0

    def play_sound(self, pad_idx, vol, pan):
        self.played.append((pad_idx, vol, pan))

    def stop_all(self):
        self.stop_all_called += 1


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_rack():
    rack = Rack()
    rack.set_slot(0, InstrumentType.KIT,   "Default Kit", {})
    rack.set_slot(1, InstrumentType.SYNTH, "Piano",       {"patch": "piano_1"})
    rack.set_slot(2, InstrumentType.SYNTH, "Guitar",      {"patch": "guitar_1"})
    return rack


def _make_router():
    rack     = _make_rack()
    snd      = FakeSoundManager()
    statuses = []
    router   = TrackRouter(rack, "/fake/synths", snd, lambda msg: statuses.append(msg))
    router.update_kb_notes("major", 48)
    router.set_playback_kb("major", 48)   # initialise _kb_notes_play (requis par on_play SYNTH)
    return router, snd, statuses


# ---------------------------------------------------------------------------
# État initial
# ---------------------------------------------------------------------------

def test_initial_state():
    router, _, _ = _make_router()
    assert router._track_slots == [0] * NUM_TRACKS
    assert router._slot_synths == {}
    assert router._synth is None
    assert router._kit_synth is None
    assert router.kb_last_midi is None
    assert router.kb_notes != []
    print("  initial_state : OK")


# ---------------------------------------------------------------------------
# update_kb_notes
# ---------------------------------------------------------------------------

def test_update_kb_notes_major():
    router, _, _ = _make_router()
    router.update_kb_notes("major", 60)
    assert router.kb_notes == scale_midi_notes("major", 60, router.KB_MIDI_NOTES)
    assert router._kb_scale     == "major"
    assert router._kb_root_midi == 60
    print("  update_kb_notes (major, C4) : OK")


def test_update_kb_notes_minor():
    router, _, _ = _make_router()
    router.update_kb_notes("minor_nat", 48)
    assert router.kb_notes == scale_midi_notes("minor_nat", 48, router.KB_MIDI_NOTES)
    print("  update_kb_notes (minor, C3) : OK")


def test_precompute_async_noop_when_no_synth():
    """precompute_async ne doit pas lever si _synth est None."""
    router, _, _ = _make_router()
    router.precompute_async()   # ne doit pas lever
    assert router._synth is None
    print("  precompute_async (pas de synth) : OK")


def test_precompute_async_noop_when_not_loaded():
    router, _, _ = _make_router()
    router._synth = FakeSynthEngine()   # _loaded = False
    router.precompute_async()           # ne doit pas lever
    assert router._synth._precomputed == []
    print("  precompute_async (non chargé) : OK")


# ---------------------------------------------------------------------------
# slot_for_track / slot_name
# ---------------------------------------------------------------------------

def test_slot_for_track_defaults_to_zero():
    router, _, _ = _make_router()
    for t in range(NUM_TRACKS):
        assert router.slot_for_track(t) == 0
    print("  slot_for_track (défaut 0) : OK")


def test_slot_name_follows_track_slots():
    router, _, _ = _make_router()
    assert router.slot_name(0) == "Default Kit"
    router._track_slots[3] = 1
    assert router.slot_name(3) == "Piano"
    print("  slot_name : OK")


# ---------------------------------------------------------------------------
# assign_slot
# ---------------------------------------------------------------------------

@patch("track_router.SynthEngine", FakeSynthEngine)
def test_assign_slot_kit_no_synth_created():
    """Un slot KIT ne doit pas déclencher de création de SynthEngine."""
    router, _, _ = _make_router()
    router.assign_slot(0, 0)   # slot 0 = KIT
    assert router._track_slots[0] == 0
    assert 0 not in router._slot_synths
    print("  assign_slot KIT (pas de SynthEngine) : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_assign_slot_synth_anchors_loaded_preview():
    """Si _synth est déjà chargé pour ce slot, assign_slot l'ancre dans _slot_synths."""
    router, _, _ = _make_router()
    fake = FakeSynthEngine()
    fake._loaded = True
    router._synth          = fake
    router._synth_slot_idx = 1
    router.assign_slot(0, 1)   # slot 1 = SYNTH "Piano"
    assert router._slot_synths.get(1) is fake, "Le moteur chargé doit être ancré"
    print("  assign_slot SYNTH ancrage preview chargée : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_assign_slot_synth_creates_engine_when_preview_absent():
    """Sans preview chargée, _ensure_slot_synth réserve immédiatement une place."""
    router, _, _ = _make_router()
    router.assign_slot(0, 1)
    assert 1 in router._slot_synths, "_ensure_slot_synth doit réserver la place"
    assert isinstance(router._slot_synths[1], FakeSynthEngine)
    print("  assign_slot SYNTH _ensure_slot_synth : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_assign_slot_synth_idempotent():
    """Assigner deux fois le même slot commis ne recrée pas le moteur."""
    router, _, _ = _make_router()
    router.assign_slot(0, 1)
    engine1 = router._slot_synths.get(1)
    router.assign_slot(1, 1)   # même slot, autre piste
    engine2 = router._slot_synths.get(1)
    assert engine1 is engine2, "Le moteur ne doit pas être remplacé"
    print("  assign_slot SYNTH idempotent : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_assign_slot_updates_track_slots():
    router, _, _ = _make_router()
    router.assign_slot(3, 2)
    assert router._track_slots[3] == 2
    print("  assign_slot met à jour _track_slots : OK")


# ---------------------------------------------------------------------------
# load_slot_preview
# ---------------------------------------------------------------------------

@patch("track_router.SynthEngine", FakeSynthEngine)
def test_load_slot_preview_kit_is_noop():
    router, _, _ = _make_router()
    router.load_slot_preview(0)   # slot 0 = KIT
    assert router._synth is None
    print("  load_slot_preview KIT (noop) : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_load_slot_preview_reuses_committed_engine():
    """Si le slot est déjà commis, load_slot_preview réutilise son moteur."""
    router, _, _ = _make_router()
    router.assign_slot(0, 1)
    committed = router._slot_synths[1]
    router.load_slot_preview(1)
    assert router._synth is committed
    assert router._synth_slot_idx == 1
    print("  load_slot_preview réutilise moteur commis : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_load_slot_preview_creates_preview_engine():
    """Slot non commis → crée un moteur de preview sans commiter."""
    router, _, _ = _make_router()
    router.load_slot_preview(1)
    assert router._synth is not None
    assert router._synth_slot_idx == 1
    assert 1 not in router._slot_synths, "Preview seule ≠ commit"
    print("  load_slot_preview crée moteur preview : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_load_slot_preview_does_not_clobber_committed():
    """Changer de preview ne doit pas écraser un moteur déjà commis."""
    router, _, _ = _make_router()
    router.assign_slot(0, 1)
    committed = router._slot_synths[1]
    router.load_slot_preview(2)          # browse slot 2
    assert router._slot_synths.get(1) is committed
    assert router._synth is not committed
    print("  load_slot_preview ne clobbe pas moteur commis : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_load_slot_preview_replaces_stale_committed_synth():
    """Si _synth pointe sur un moteur commis, on crée un nouveau pour la preview."""
    router, _, _ = _make_router()
    router.assign_slot(0, 1)
    # _synth est None ici ; on y met le moteur commis manuellement
    router._synth = router._slot_synths[1]
    router.load_slot_preview(2)           # slot 2 = Guitar, non commis
    # _synth doit être un nouveau moteur, pas celui du slot 1
    assert router._synth is not router._slot_synths[1]
    print("  load_slot_preview remplace _synth commis par preview fraîche : OK")


# ---------------------------------------------------------------------------
# Préchargement — wait_loaded / _load_threads
# ---------------------------------------------------------------------------

def test_wait_loaded_empty_no_op():
    """wait_loaded sur liste vide ne doit pas lever."""
    router, _, _ = _make_router()
    assert router._load_threads == []
    router.wait_loaded()
    assert router._load_threads == []
    print("  wait_loaded (liste vide) : OK")


def test_wait_loaded_clears_finished_threads():
    """wait_loaded sur threads déjà terminés vide la liste."""
    router, _, _ = _make_router()
    t = threading.Thread(target=lambda: None, daemon=True)
    t.start()
    t.join()
    router._load_threads = [t]
    router.wait_loaded()
    assert router._load_threads == []
    print("  wait_loaded (threads terminés) : OK")


def test_wait_loaded_waits_for_running_thread():
    """wait_loaded doit attendre la fin d'un thread encore actif."""
    router, _, _ = _make_router()
    done = []
    def slow():
        time.sleep(0.08)
        done.append(1)
    t = threading.Thread(target=slow, daemon=True)
    router._load_threads = [t]
    t.start()
    router.wait_loaded()
    assert done == [1], "wait_loaded n'a pas attendu la fin du thread"
    assert router._load_threads == []
    print("  wait_loaded (thread en cours) : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_ensure_slot_synth_appends_load_thread():
    """assign_slot SYNTH doit enregistrer son thread dans _load_threads."""
    router, _, _ = _make_router()
    router.assign_slot(0, 1)   # slot 1 = SYNTH → _ensure_slot_synth
    assert len(router._load_threads) == 1
    router.wait_loaded()
    assert router._load_threads == []
    print("  _ensure_slot_synth enregistre thread dans _load_threads : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_load_slot_preview_appends_load_thread():
    """load_slot_preview doit enregistrer son thread dans _load_threads."""
    router, _, _ = _make_router()
    router.load_slot_preview(1)   # slot 1 = SYNTH non commis → nouveau thread
    assert len(router._load_threads) == 1
    router.wait_loaded()
    assert router._load_threads == []
    print("  load_slot_preview enregistre thread dans _load_threads : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_multiple_load_threads_all_tracked():
    """Plusieurs assign_slot SYNTH → tous les threads sont trackés et attendus."""
    router, _, _ = _make_router()
    router.assign_slot(0, 1)   # slot 1 → thread 1
    router.assign_slot(1, 2)   # slot 2 → thread 2
    assert len(router._load_threads) == 2
    router.wait_loaded()
    assert router._load_threads == []
    print("  plusieurs slots → threads tous trackés et attendus : OK")


# ---------------------------------------------------------------------------
# reset_kit_pad
# ---------------------------------------------------------------------------

def test_reset_kit_pad():
    router, _, _ = _make_router()
    router._kb_kit_pad = 5
    router.reset_kit_pad()
    assert router._kb_kit_pad is None
    print("  reset_kit_pad : OK")


# ---------------------------------------------------------------------------
# synth_ready
# ---------------------------------------------------------------------------

def test_synth_ready_false_when_none():
    router, _, _ = _make_router()
    assert not router.synth_ready()
    print("  synth_ready (None) : OK")


def test_synth_ready_false_when_not_loaded():
    router, _, _ = _make_router()
    router._synth = FakeSynthEngine()   # _loaded = False
    assert not router.synth_ready()
    print("  synth_ready (non chargé) : OK")


def test_synth_ready_true_when_loaded():
    router, _, _ = _make_router()
    fake = FakeSynthEngine()
    fake._loaded = True
    router._synth = fake
    assert router.synth_ready()
    print("  synth_ready (chargé) : OK")


# ---------------------------------------------------------------------------
# on_play
# ---------------------------------------------------------------------------

def test_on_play_kit_dispatches_to_sound_manager():
    router, snd, _ = _make_router()
    router._track_slots[0] = 0   # KIT
    router.on_play(0, 3, 0.8, 10)
    assert snd.played == [(3, 0.8, 10)]
    print("  on_play KIT → SoundManager : OK")


def test_on_play_synth_uses_committed_engine():
    router, snd, _ = _make_router()
    fake = FakeSynthEngine()
    fake._loaded = True
    router._slot_synths[1] = fake
    router._track_slots[0] = 1   # piste 0 → slot 1 SYNTH
    router.on_play(0, 0, 1.0, 0)
    expected_midi = router.kb_notes[0]
    assert len(fake._played) == 1
    assert fake._played[0][0] == expected_midi
    assert snd.played == [], "SoundManager ne doit pas être appelé pour SYNTH"
    print("  on_play SYNTH → moteur commis : OK")


def test_on_play_synth_silent_when_not_committed():
    """Pas de moteur commis → silence, pas de crash."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 1   # SYNTH mais pas dans _slot_synths
    router.on_play(0, 0, 1.0, 0)
    assert snd.played == []
    print("  on_play SYNTH non commis → silence : OK")


def test_on_play_synth_silent_when_not_loaded():
    router, snd, _ = _make_router()
    fake = FakeSynthEngine()    # _loaded = False
    router._slot_synths[1] = fake
    router._track_slots[0] = 1
    router.on_play(0, 0, 1.0, 0)
    assert fake._played == []
    print("  on_play SYNTH non chargé → silence : OK")


def test_on_play_two_synth_tracks_independent():
    """Deux pistes SYNTH avec des moteurs différents jouent leurs propres notes."""
    router, snd, _ = _make_router()
    fake1 = FakeSynthEngine(); fake1._loaded = True
    fake2 = FakeSynthEngine(); fake2._loaded = True
    router._slot_synths[1] = fake1
    router._slot_synths[2] = fake2
    router._track_slots[0] = 1
    router._track_slots[1] = 2
    router.on_play(0, 0, 1.0, 0)
    router.on_play(1, 0, 1.0, 0)
    assert len(fake1._played) == 1
    assert len(fake2._played) == 1
    assert fake1._played[0][0] == router.kb_notes[0]
    assert fake2._played[0][0] == router.kb_notes[0]
    print("  on_play deux pistes SYNTH indépendantes : OK")


# ---------------------------------------------------------------------------
# Mute / Solo par piste
# ---------------------------------------------------------------------------

def test_initial_mute_solo_state():
    router, _, _ = _make_router()
    assert router._track_mutes == [False] * NUM_TRACKS
    assert router._track_solos == [False] * NUM_TRACKS
    print("  mute/solo état initial : OK")


# --- toggle_track_mute ---

def test_toggle_track_mute_on():
    router, _, _ = _make_router()
    result = router.toggle_track_mute(2)
    assert result is True
    assert router._track_mutes[2] is True
    assert all(not router._track_mutes[i] for i in range(NUM_TRACKS) if i != 2)
    print("  toggle_track_mute (activer) : OK")


def test_toggle_track_mute_off():
    router, _, _ = _make_router()
    router._track_mutes[2] = True
    result = router.toggle_track_mute(2)
    assert result is False
    assert router._track_mutes[2] is False
    print("  toggle_track_mute (désactiver) : OK")


def test_toggle_track_mute_twice_restores():
    router, _, _ = _make_router()
    router.toggle_track_mute(5)
    router.toggle_track_mute(5)
    assert router._track_mutes[5] is False
    print("  toggle_track_mute aller-retour : OK")


# --- unmute_all_tracks ---

def test_unmute_all_tracks():
    router, _, _ = _make_router()
    router._track_mutes = [True] * NUM_TRACKS
    router.unmute_all_tracks()
    assert router._track_mutes == [False] * NUM_TRACKS
    print("  unmute_all_tracks : OK")


def test_unmute_all_tracks_noop_when_clear():
    router, _, _ = _make_router()
    router.unmute_all_tracks()   # ne doit pas lever
    assert router._track_mutes == [False] * NUM_TRACKS
    print("  unmute_all_tracks (déjà vide) : OK")


# --- toggle_track_solo ---

def test_toggle_track_solo_on():
    router, _, _ = _make_router()
    result = router.toggle_track_solo(1)
    assert result is True
    assert router._track_solos[1] is True
    assert all(not router._track_solos[i] for i in range(NUM_TRACKS) if i != 1)
    print("  toggle_track_solo (activer) : OK")


def test_toggle_track_solo_off():
    router, _, _ = _make_router()
    router._track_solos[1] = True
    result = router.toggle_track_solo(1)
    assert result is False
    assert router._track_solos[1] is False
    print("  toggle_track_solo (désactiver) : OK")


def test_toggle_track_solo_twice_restores():
    router, _, _ = _make_router()
    router.toggle_track_solo(3)
    router.toggle_track_solo(3)
    assert router._track_solos[3] is False
    print("  toggle_track_solo aller-retour : OK")


def test_multiple_solos_independent():
    """Plusieurs pistes peuvent être en solo simultanément."""
    router, _, _ = _make_router()
    router.toggle_track_solo(0)
    router.toggle_track_solo(3)
    assert router._track_solos[0] is True
    assert router._track_solos[3] is True
    assert all(not router._track_solos[i] for i in range(NUM_TRACKS) if i not in (0, 3))
    print("  toggle_track_solo solos multiples : OK")


# --- unsolo_all_tracks ---

def test_unsolo_all_tracks():
    router, _, _ = _make_router()
    router._track_solos = [True] * NUM_TRACKS
    router.unsolo_all_tracks()
    assert router._track_solos == [False] * NUM_TRACKS
    print("  unsolo_all_tracks : OK")


# --- _track_is_audible ---

def test_audible_by_default():
    router, _, _ = _make_router()
    for t in range(NUM_TRACKS):
        assert router._track_is_audible(t) is True
    print("  _track_is_audible (défaut) : OK")


def test_muted_track_not_audible():
    router, _, _ = _make_router()
    router._track_mutes[4] = True
    assert router._track_is_audible(4) is False
    print("  _track_is_audible (muté) : OK")


def test_non_muted_tracks_still_audible():
    router, _, _ = _make_router()
    router._track_mutes[4] = True
    for t in range(NUM_TRACKS):
        if t != 4:
            assert router._track_is_audible(t) is True
    print("  _track_is_audible (autres non-mutés) : OK")


def test_solo_makes_other_tracks_inaudible():
    router, _, _ = _make_router()
    router._track_solos[2] = True
    assert router._track_is_audible(2) is True
    for t in range(NUM_TRACKS):
        if t != 2:
            assert router._track_is_audible(t) is False
    print("  _track_is_audible solo → autres silencieux : OK")


def test_mute_overrides_solo():
    """Une piste mutée en solo reste silencieuse (mute gagne)."""
    router, _, _ = _make_router()
    router._track_mutes[1] = True
    router._track_solos[1] = True
    assert router._track_is_audible(1) is False
    print("  _track_is_audible mute > solo : OK")


def test_multiple_solos_all_audible():
    """Avec plusieurs solos actifs, toutes les pistes en solo sont audibles."""
    router, _, _ = _make_router()
    router._track_solos[0] = True
    router._track_solos[5] = True
    assert router._track_is_audible(0) is True
    assert router._track_is_audible(5) is True
    assert router._track_is_audible(3) is False
    print("  _track_is_audible solos multiples : OK")


# --- on_play avec mute/solo ---

def test_on_play_muted_track_silent():
    """on_play ne dispatche pas pour une piste mutée."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0   # KIT
    router._track_mutes[0] = True
    router.on_play(0, 3, 0.8, 0)
    assert snd.played == [], "Piste mutée doit être silencieuse"
    print("  on_play piste mutée → silence : OK")


def test_on_play_solo_silences_other_tracks():
    """Seule la piste en solo joue ; les autres restent silencieuses."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0   # KIT
    router._track_slots[1] = 0   # KIT
    router._track_solos[1] = True   # piste 1 en solo
    router.on_play(0, 0, 1.0, 0)   # piste 0 → silence
    router.on_play(1, 1, 1.0, 0)   # piste 1 → joue
    assert snd.played == [(1, 1.0, 0)], "Seule la piste en solo doit jouer"
    print("  on_play solo → seule piste active joue : OK")


def test_on_play_after_unmute_all_plays():
    """Après unmute_all, toutes les pistes jouent à nouveau."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0
    router._track_mutes[0] = True
    router.unmute_all_tracks()
    router.on_play(0, 3, 1.0, 0)
    assert snd.played == [(3, 1.0, 0)]
    print("  on_play après unmute_all : OK")


def test_on_play_after_unsolo_all_plays():
    """Après unsolo_all, toutes les pistes jouent à nouveau."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0
    router._track_slots[1] = 0
    router._track_solos[1] = True
    router.unsolo_all_tracks()
    router.on_play(0, 0, 1.0, 0)
    router.on_play(1, 1, 1.0, 0)
    assert len(snd.played) == 2
    print("  on_play après unsolo_all : OK")


def test_on_play_synth_muted_silent():
    """Piste SYNTH mutée → le SynthEngine n'est pas appelé."""
    router, snd, _ = _make_router()
    fake = FakeSynthEngine()
    fake._loaded = True
    router._slot_synths[1] = fake
    router._track_slots[0] = 1   # SYNTH
    router._track_mutes[0] = True
    router.on_play(0, 0, 1.0, 0)
    assert fake._played == [], "SynthEngine ne doit pas jouer si piste mutée"
    print("  on_play SYNTH muté → silence : OK")


# ---------------------------------------------------------------------------
# Volume / Pan par piste
# ---------------------------------------------------------------------------

def test_initial_volume_pan_state():
    router, _, _ = _make_router()
    assert router._track_volumes == [100] * NUM_TRACKS
    assert router._track_pans    == [0]   * NUM_TRACKS
    print("  volume/pan état initial : OK")


# --- get / set track volume ---

def test_set_get_track_volume():
    router, _, _ = _make_router()
    router.set_track_volume(3, 75)
    assert router.get_track_volume(3) == 75
    assert all(router.get_track_volume(i) == 100 for i in range(NUM_TRACKS) if i != 3)
    print("  set/get_track_volume : OK")


def test_set_track_volume_clamp_min():
    router, _, _ = _make_router()
    router.set_track_volume(0, -10)
    assert router.get_track_volume(0) == 0
    print("  set_track_volume clamp min (0) : OK")


def test_set_track_volume_clamp_max():
    router, _, _ = _make_router()
    router.set_track_volume(0, 150)
    assert router.get_track_volume(0) == 100
    print("  set_track_volume clamp max (100) : OK")


def test_set_track_volume_boundary_zero():
    router, _, _ = _make_router()
    router.set_track_volume(1, 0)
    assert router.get_track_volume(1) == 0
    print("  set_track_volume limite basse (0) : OK")


def test_set_track_volume_boundary_max():
    router, _, _ = _make_router()
    router.set_track_volume(1, 100)
    assert router.get_track_volume(1) == 100
    print("  set_track_volume limite haute (100) : OK")


# --- get / set track pan ---

def test_set_get_track_pan():
    router, _, _ = _make_router()
    router.set_track_pan(5, -40)
    assert router.get_track_pan(5) == -40
    assert all(router.get_track_pan(i) == 0 for i in range(NUM_TRACKS) if i != 5)
    print("  set/get_track_pan : OK")


def test_set_track_pan_clamp_left():
    router, _, _ = _make_router()
    router.set_track_pan(0, -200)
    assert router.get_track_pan(0) == -100
    print("  set_track_pan clamp gauche (-100) : OK")


def test_set_track_pan_clamp_right():
    router, _, _ = _make_router()
    router.set_track_pan(0, 200)
    assert router.get_track_pan(0) == 100
    print("  set_track_pan clamp droite (+100) : OK")


def test_set_track_pan_boundary_left():
    router, _, _ = _make_router()
    router.set_track_pan(2, -100)
    assert router.get_track_pan(2) == -100
    print("  set_track_pan limite gauche (-100) : OK")


def test_set_track_pan_boundary_right():
    router, _, _ = _make_router()
    router.set_track_pan(2, 100)
    assert router.get_track_pan(2) == 100
    print("  set_track_pan limite droite (+100) : OK")


# --- on_play : application volume piste ---

def test_on_play_track_volume_scales_vol_factor():
    """Volume piste 50 % → vol_factor divisé par 2."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0        # KIT
    router.set_track_volume(0, 50)
    router.on_play(0, 1, 1.0, 0)
    assert len(snd.played) == 1
    _, vol, _ = snd.played[0]
    assert abs(vol - 0.5) < 1e-9
    print("  on_play volume piste 50 % → vol×0.5 : OK")


def test_on_play_track_volume_zero_silent():
    """Volume piste 0 → silence (vol_factor == 0 mais son quand même dispatché)."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0
    router.set_track_volume(0, 0)
    router.on_play(0, 2, 1.0, 0)
    assert len(snd.played) == 1
    _, vol, _ = snd.played[0]
    assert vol == 0.0
    print("  on_play volume piste 0 → vol_factor=0 : OK")


def test_on_play_track_volume_combines_with_pad_vol():
    """Volume piste × volume pad → produit des deux facteurs."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0
    router.set_track_volume(0, 50)    # piste 50 %
    router.on_play(0, 0, 0.8, 0)     # pad vol_factor 0.8
    _, vol, _ = snd.played[0]
    assert abs(vol - 0.4) < 1e-9     # 0.8 × 0.5
    print("  on_play volume piste × volume pad : OK")


def test_on_play_track_volume_100_unchanged():
    """Volume piste 100 (défaut) ne modifie pas vol_factor."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0
    router.on_play(0, 0, 0.7, 0)
    _, vol, _ = snd.played[0]
    assert abs(vol - 0.7) < 1e-9
    print("  on_play volume piste 100 (défaut) → vol inchangé : OK")


# --- on_play : application pan piste ---

def test_on_play_track_pan_offsets_pad_pan():
    """Pan piste s'additionne au pan pad."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0
    router.set_track_pan(0, 20)
    router.on_play(0, 0, 1.0, 10)    # pan pad = 10
    _, _, pan = snd.played[0]
    assert pan == 30                  # 10 + 20
    print("  on_play pan piste + pad : OK")


def test_on_play_track_pan_clamps_positive():
    """Pan combiné > 100 est ramené à 100."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0
    router.set_track_pan(0, 80)
    router.on_play(0, 0, 1.0, 60)    # 60 + 80 = 140 → 100
    _, _, pan = snd.played[0]
    assert pan == 100
    print("  on_play pan combiné clamp +100 : OK")


def test_on_play_track_pan_clamps_negative():
    """Pan combiné < -100 est ramené à -100."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0
    router.set_track_pan(0, -70)
    router.on_play(0, 0, 1.0, -60)   # -60 + (-70) = -130 → -100
    _, _, pan = snd.played[0]
    assert pan == -100
    print("  on_play pan combiné clamp -100 : OK")


def test_on_play_track_pan_zero_unchanged():
    """Pan piste 0 (défaut) ne modifie pas le pan pad."""
    router, snd, _ = _make_router()
    router._track_slots[0] = 0
    router.on_play(0, 0, 1.0, 30)
    _, _, pan = snd.played[0]
    assert pan == 30
    print("  on_play pan piste 0 (défaut) → pan inchangé : OK")


def test_on_play_synth_track_volume_applied():
    """Volume piste s'applique aussi aux pistes SYNTH."""
    router, snd, _ = _make_router()
    fake = FakeSynthEngine()
    fake._loaded = True
    router._slot_synths[1] = fake
    router._track_slots[0] = 1       # SYNTH
    router.set_track_volume(0, 50)
    router.on_play(0, 0, 1.0, 0)
    assert len(fake._played) == 1
    _, vol, _ = fake._played[0]
    assert abs(vol - 0.5) < 1e-9
    print("  on_play SYNTH volume piste appliqué : OK")


# ---------------------------------------------------------------------------
# play_kit_pitched
# ---------------------------------------------------------------------------

@patch("track_router.SynthEngine", FakeSynthEngine)
def test_play_kit_pitched_no_wav_path_noop():
    router, _, _ = _make_router()
    called = []
    router.play_kit_pitched(0, 0, None, lambda p: called.append(p))
    assert called == []
    assert router._kit_synth is None
    print("  play_kit_pitched (wav_path vide) : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_play_kit_pitched_new_pad_calls_fallback():
    """Premier appel sur un pad → fallback immédiat + début de chargement."""
    router, _, _ = _make_router()
    called = []
    router.play_kit_pitched(0, 3, "/fake/3.wav", lambda p: called.append(p))
    assert called == [3], "Le fallback doit être appelé immédiatement"
    assert router._kb_kit_pad == 3
    assert router._kit_synth is not None
    print("  play_kit_pitched nouveau pad → fallback : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_play_kit_pitched_same_pad_loaded_plays_midi():
    """Même pad déjà chargé → joue la note MIDI et met à jour kb_last_midi."""
    router, _, _ = _make_router()
    fake_kit       = FakeSynthEngine()
    fake_kit._loaded = True
    router._kit_synth  = fake_kit
    router._kb_kit_pad = 2   # même pad que l'appel suivant
    router.play_kit_pitched(0, 2, "/fake/2.wav", lambda p: None)
    expected_midi = router.kb_notes[0]   # note_idx=0
    assert len(fake_kit._played) == 1
    assert fake_kit._played[0][0] == expected_midi
    assert router.kb_last_midi == expected_midi
    print("  play_kit_pitched même pad chargé → note MIDI + kb_last_midi : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_play_kit_pitched_same_pad_not_loaded_fallback():
    """Même pad mais kit non chargé → fallback sans jouer de note MIDI."""
    router, _, _ = _make_router()
    fake_kit       = FakeSynthEngine()   # _loaded = False
    router._kit_synth  = fake_kit
    router._kb_kit_pad = 5
    called = []
    router.play_kit_pitched(1, 5, "/fake/5.wav", lambda p: called.append(p))
    assert called == [5]
    assert fake_kit._played == []
    print("  play_kit_pitched même pad non chargé → fallback : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_play_kit_pitched_new_pad_resets_kit_pad():
    """Jouer un pad différent du précédent réinitialise _kb_kit_pad."""
    router, _, _ = _make_router()
    router._kb_kit_pad = 1
    fake_kit       = FakeSynthEngine()
    fake_kit._loaded = True
    router._kit_synth = fake_kit
    called = []
    router.play_kit_pitched(0, 4, "/fake/4.wav", lambda p: called.append(p))
    assert router._kb_kit_pad == 4
    assert called == [4], "Nouveau pad → fallback"
    print("  play_kit_pitched changement de pad → reset + fallback : OK")


# ---------------------------------------------------------------------------
# set_sustain (CC#64)
# ---------------------------------------------------------------------------

def test_set_sustain_on_propagates_to_slot_synths():
    router, _, _ = _make_router()
    e1 = FakeSynthEngine(); e2 = FakeSynthEngine()
    router._slot_synths = {1: e1, 2: e2}
    router.set_sustain(True)
    assert e1.sustain is True
    assert e2.sustain is True
    assert e1.release_sustain_called == 0
    assert e2.release_sustain_called == 0
    print("  set_sustain(True) → sustain=True sur tous les slots, pas de release : OK")


def test_set_sustain_off_calls_release_sustain():
    router, _, _ = _make_router()
    e1 = FakeSynthEngine(); e1.sustain = True
    router._slot_synths = {1: e1}
    router.set_sustain(False)
    assert e1.sustain is False
    assert e1.release_sustain_called == 1
    print("  set_sustain(False) → sustain=False + release_sustain appelé : OK")


def test_set_sustain_includes_preview_synth():
    router, _, _ = _make_router()
    preview = FakeSynthEngine()
    router._synth = preview
    router._slot_synths = {}
    router.set_sustain(True)
    assert preview.sustain is True
    print("  set_sustain → synth preview inclus : OK")


def test_set_sustain_no_duplicate_when_preview_is_slot():
    router, _, _ = _make_router()
    shared = FakeSynthEngine()
    router._slot_synths = {1: shared}
    router._synth = shared
    router.set_sustain(False)
    assert shared.release_sustain_called == 1, "release_sustain appelé une seule fois"
    print("  set_sustain → pas de doublon si preview == slot : OK")


def test_set_sustain_noop_when_no_synths():
    router, _, _ = _make_router()
    try:
        router.set_sustain(True)
        router.set_sustain(False)
        print("  set_sustain sans synths → no-op sans plantage : OK")
    except Exception as e:
        assert False, f"Exception inattendue : {e}"


# ---------------------------------------------------------------------------
# stop_all_synth_voices / stop_all_sounds / panic
# ---------------------------------------------------------------------------

def test_stop_all_synth_voices_calls_each_slot_synth():
    router, _, _ = _make_router()
    e1 = FakeSynthEngine(); e2 = FakeSynthEngine()
    router._slot_synths = {1: e1, 2: e2}
    router.stop_all_synth_voices()
    assert e1.stop_all_voices_called == 1
    assert e2.stop_all_voices_called == 1
    print("  stop_all_synth_voices → chaque slot synth appelé : OK")


def test_stop_all_synth_voices_includes_preview_synth():
    router, _, _ = _make_router()
    preview = FakeSynthEngine()
    router._synth = preview
    router._slot_synths = {}
    router.stop_all_synth_voices()
    assert preview.stop_all_voices_called == 1
    print("  stop_all_synth_voices → synth preview inclus : OK")


def test_stop_all_synth_voices_no_duplicate_when_preview_is_slot():
    router, _, _ = _make_router()
    shared = FakeSynthEngine()
    router._slot_synths = {1: shared}
    router._synth = shared   # même objet
    router.stop_all_synth_voices()
    assert shared.stop_all_voices_called == 1, "appelé une seule fois malgré double référence"
    print("  stop_all_synth_voices → pas de doublon si preview == slot : OK")


def test_stop_all_synth_voices_noop_when_empty():
    router, _, _ = _make_router()
    try:
        router.stop_all_synth_voices()
        print("  stop_all_synth_voices sans synths → no-op sans plantage : OK")
    except Exception as e:
        assert False, f"Exception inattendue : {e}"


def test_stop_all_sounds_calls_synth_voices_and_snd():
    router, snd, _ = _make_router()
    e1 = FakeSynthEngine()
    router._slot_synths = {1: e1}
    router.stop_all_sounds()
    assert e1.stop_all_voices_called == 1
    assert snd.stop_all_called == 1
    print("  stop_all_sounds → voix synthé + snd.stop_all : OK")


def test_stop_all_sounds_noop_when_empty():
    router, snd, _ = _make_router()
    try:
        router.stop_all_sounds()
        assert snd.stop_all_called == 1, "snd.stop_all toujours appelé"
        print("  stop_all_sounds sans synths → snd.stop_all appelé, pas de plantage : OK")
    except Exception as e:
        assert False, f"Exception inattendue : {e}"


def test_panic_calls_stop_all_sounds():
    router, snd, _ = _make_router()
    e1 = FakeSynthEngine()
    router._slot_synths = {1: e1}
    router.panic()
    assert e1.stop_all_voices_called == 1
    assert snd.stop_all_called == 1
    print("  panic → stop_all_sounds (voix synthé + snd.stop_all) : OK")


# ---------------------------------------------------------------------------
# reset_all_controls (TrackRouter)
# ---------------------------------------------------------------------------

def test_reset_all_controls_calls_each_slot_synth():
    router, _, _ = _make_router()
    e1 = FakeSynthEngine(); e2 = FakeSynthEngine()
    router._slot_synths = {1: e1, 2: e2}
    router.reset_all_controls()
    assert e1.reset_all_controls_called == 1
    assert e2.reset_all_controls_called == 1
    print("  reset_all_controls → chaque slot synth appelé : OK")


def test_reset_all_controls_includes_preview_synth():
    router, _, _ = _make_router()
    preview = FakeSynthEngine()
    router._synth = preview; router._slot_synths = {}
    router.reset_all_controls()
    assert preview.reset_all_controls_called == 1
    print("  reset_all_controls → synth preview inclus : OK")


def test_reset_all_controls_no_duplicate_when_preview_is_slot():
    router, _, _ = _make_router()
    shared = FakeSynthEngine()
    router._slot_synths = {1: shared}; router._synth = shared
    router.reset_all_controls()
    assert shared.reset_all_controls_called == 1
    print("  reset_all_controls → pas de doublon si preview == slot : OK")


def test_reset_all_controls_noop_when_empty():
    router, _, _ = _make_router()
    try:
        router.reset_all_controls()
        print("  reset_all_controls sans synths → no-op sans plantage : OK")
    except Exception as e:
        assert False, f"Exception inattendue : {e}"


def test_panic_calls_reset_all_controls():
    router, snd, _ = _make_router()
    e1 = FakeSynthEngine()
    router._slot_synths = {1: e1}
    router.panic()
    assert e1.stop_all_voices_called == 1
    assert snd.stop_all_called == 1
    assert e1.reset_all_controls_called == 1
    print("  panic → stop_all_sounds + reset_all_controls : OK")


# ---------------------------------------------------------------------------
# on_cc_tape / on_program_change_tape (Phase 7 étape 4h)
# ---------------------------------------------------------------------------

def test_on_cc_tape_120_stops_all_sounds():
    router, snd, _ = _make_router()
    e1 = FakeSynthEngine()
    router._slot_synths = {1: e1}
    router.on_cc_tape(0, 120, 127)
    assert e1.stop_all_voices_called == 1
    assert snd.stop_all_called == 1
    print("  on_cc_tape CC#120 → stop_all_sounds (effet global) : OK")


def test_on_cc_tape_121_resets_all_controls():
    router, _, _ = _make_router()
    e1 = FakeSynthEngine()
    router._slot_synths = {1: e1}
    router.on_cc_tape(0, 121, 0)
    assert e1.reset_all_controls_called == 1
    print("  on_cc_tape CC#121 → reset_all_controls (effet global) : OK")


def test_on_cc_tape_123_stops_all_synth_voices():
    router, _, _ = _make_router()
    e1 = FakeSynthEngine()
    router._slot_synths = {1: e1}
    router.on_cc_tape(0, 123, 0)
    assert e1.stop_all_voices_called == 1
    print("  on_cc_tape CC#123 → stop_all_synth_voices (effet global) : OK")


def test_on_cc_tape_64_sets_sustain():
    router, _, _ = _make_router()
    e1 = FakeSynthEngine()
    router._slot_synths = {1: e1}
    router.on_cc_tape(0, 64, 127)
    assert e1.sustain is True
    router.on_cc_tape(0, 64, 0)
    assert e1.sustain is False
    print("  on_cc_tape CC#64 → set_sustain On/Off (effet global) : OK")


def test_on_cc_tape_1_delegates_to_mod_wheel():
    router, _, _ = _make_router()
    e1 = FakeSynthEngine(); e1._loaded = True
    router._track_slots[0] = 1   # slot 1 = SYNTH "Piano"
    router._slot_synths    = {1: e1}
    router.on_cc_tape(0, 1, 80)
    assert e1.mod_wheel_value == 80
    print("  on_cc_tape CC#1 → délègue à on_mod_tape (mod wheel piste d'origine) : OK")


def test_on_cc_tape_7_sets_track_volume_of_origin_track():
    router, _, _ = _make_router()
    router.on_cc_tape(3, 7, 127)
    assert router._track_volumes[3] == 100
    assert router._track_volumes[0] == 100   # inchangé sur les autres pistes
    print("  on_cc_tape CC#7 → set_track_volume(track_idx) sur la piste d'origine : OK")


def test_on_cc_tape_10_sets_track_pan_of_origin_track():
    router, _, _ = _make_router()
    router.on_cc_tape(2, 10, 127)
    assert router._track_pans[2] == 100
    assert router._track_pans[0] == 0   # inchangé sur les autres pistes
    print("  on_cc_tape CC#10 → set_track_pan(track_idx) sur la piste d'origine : OK")


def test_on_cc_tape_track_effect_ignored_when_track_muted():
    """CC#7/10 (effet par piste) ignoré si la piste est mute — contrairement
    aux effets globaux (64/120/121/123), inconditionnels."""
    router, _, _ = _make_router()
    router.toggle_track_mute(0)
    router.on_cc_tape(0, 7, 127)
    assert router._track_volumes[0] == 100, "piste mute → set_track_volume non appliqué"
    print("  on_cc_tape : piste non audible ignorée pour l'effet par piste : OK")


def test_on_cc_tape_global_effect_applies_even_when_track_muted():
    router, _, _ = _make_router()
    e1 = FakeSynthEngine()
    router._slot_synths = {1: e1}
    router.toggle_track_mute(0)
    router.on_cc_tape(0, 64, 127)
    assert e1.sustain is True, "l'effet global (sustain) s'applique même piste mute"
    print("  on_cc_tape : effet global appliqué indépendamment du mute de la piste : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_on_program_change_tape_calls_assign_slot_modulo_16():
    router, _, _ = _make_router()
    router.on_program_change_tape(3, 20)   # 20 % 16 = 4
    assert router._track_slots[3] == 4
    print("  on_program_change_tape : assign_slot(track_idx, program % 16) : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_on_program_change_tape_program_127_wraps_to_slot_15():
    router, _, _ = _make_router()
    router.on_program_change_tape(0, 127)   # 127 % 16 = 15
    assert router._track_slots[0] == 15
    print("  on_program_change_tape : program=127 → slot 15 (modulo 16) : OK")


@patch("track_router.SynthEngine", FakeSynthEngine)
def test_on_program_change_tape_targets_origin_track_not_current():
    """on_program_change_tape cible track_idx (piste d'origine de l'événement),
    pas une notion de piste courante (qui n'existe pas au niveau TrackRouter)."""
    router, _, _ = _make_router()
    router.on_program_change_tape(5, 1)
    assert router._track_slots[5] == 1
    assert router._track_slots[0] == 0   # les autres pistes ne sont pas affectées
    print("  on_program_change_tape cible track_idx, pas une piste courante implicite : OK")


if __name__ == "__main__":
    print("=== test_track_router ===")
    test_initial_state()
    test_update_kb_notes_major()
    test_update_kb_notes_minor()
    test_precompute_async_noop_when_no_synth()
    test_precompute_async_noop_when_not_loaded()
    test_slot_for_track_defaults_to_zero()
    test_slot_name_follows_track_slots()
    test_assign_slot_kit_no_synth_created()
    test_assign_slot_synth_anchors_loaded_preview()
    test_assign_slot_synth_creates_engine_when_preview_absent()
    test_assign_slot_synth_idempotent()
    test_assign_slot_updates_track_slots()
    test_load_slot_preview_kit_is_noop()
    test_load_slot_preview_reuses_committed_engine()
    test_load_slot_preview_creates_preview_engine()
    test_load_slot_preview_does_not_clobber_committed()
    test_load_slot_preview_replaces_stale_committed_synth()
    test_reset_kit_pad()
    test_synth_ready_false_when_none()
    test_synth_ready_false_when_not_loaded()
    test_synth_ready_true_when_loaded()
    test_on_play_kit_dispatches_to_sound_manager()
    test_on_play_synth_uses_committed_engine()
    test_on_play_synth_silent_when_not_committed()
    test_on_play_synth_silent_when_not_loaded()
    test_on_play_two_synth_tracks_independent()
    test_initial_mute_solo_state()
    test_toggle_track_mute_on()
    test_toggle_track_mute_off()
    test_toggle_track_mute_twice_restores()
    test_unmute_all_tracks()
    test_unmute_all_tracks_noop_when_clear()
    test_toggle_track_solo_on()
    test_toggle_track_solo_off()
    test_toggle_track_solo_twice_restores()
    test_multiple_solos_independent()
    test_unsolo_all_tracks()
    test_audible_by_default()
    test_muted_track_not_audible()
    test_non_muted_tracks_still_audible()
    test_solo_makes_other_tracks_inaudible()
    test_mute_overrides_solo()
    test_multiple_solos_all_audible()
    test_on_play_muted_track_silent()
    test_on_play_solo_silences_other_tracks()
    test_on_play_after_unmute_all_plays()
    test_on_play_after_unsolo_all_plays()
    test_on_play_synth_muted_silent()
    test_initial_volume_pan_state()
    test_set_get_track_volume()
    test_set_track_volume_clamp_min()
    test_set_track_volume_clamp_max()
    test_set_track_volume_boundary_zero()
    test_set_track_volume_boundary_max()
    test_set_get_track_pan()
    test_set_track_pan_clamp_left()
    test_set_track_pan_clamp_right()
    test_set_track_pan_boundary_left()
    test_set_track_pan_boundary_right()
    test_on_play_track_volume_scales_vol_factor()
    test_on_play_track_volume_zero_silent()
    test_on_play_track_volume_combines_with_pad_vol()
    test_on_play_track_volume_100_unchanged()
    test_on_play_track_pan_offsets_pad_pan()
    test_on_play_track_pan_clamps_positive()
    test_on_play_track_pan_clamps_negative()
    test_on_play_track_pan_zero_unchanged()
    test_on_play_synth_track_volume_applied()
    test_play_kit_pitched_no_wav_path_noop()
    test_play_kit_pitched_new_pad_calls_fallback()
    test_play_kit_pitched_same_pad_loaded_plays_midi()
    test_play_kit_pitched_same_pad_not_loaded_fallback()
    test_play_kit_pitched_new_pad_resets_kit_pad()

    # Tests set_sustain (CC#64)
    test_set_sustain_on_propagates_to_slot_synths()
    test_set_sustain_off_calls_release_sustain()
    test_set_sustain_includes_preview_synth()
    test_set_sustain_no_duplicate_when_preview_is_slot()
    test_set_sustain_noop_when_no_synths()
    print("Tests set_sustain : OK")

    # Tests stop_all_synth_voices / stop_all_sounds / panic
    test_stop_all_synth_voices_calls_each_slot_synth()
    test_stop_all_synth_voices_includes_preview_synth()
    test_stop_all_synth_voices_no_duplicate_when_preview_is_slot()
    test_stop_all_synth_voices_noop_when_empty()
    test_stop_all_sounds_calls_synth_voices_and_snd()
    test_stop_all_sounds_noop_when_empty()
    test_panic_calls_stop_all_sounds()
    print("Tests stop_all / panic : OK")

    # Tests reset_all_controls (TrackRouter)
    test_reset_all_controls_calls_each_slot_synth()
    test_reset_all_controls_includes_preview_synth()
    test_reset_all_controls_no_duplicate_when_preview_is_slot()
    test_reset_all_controls_noop_when_empty()
    test_panic_calls_reset_all_controls()
    print("Tests reset_all_controls + panic complet : OK")

    # Tests préchargement / wait_loaded
    test_wait_loaded_empty_no_op()
    test_wait_loaded_clears_finished_threads()
    test_wait_loaded_waits_for_running_thread()
    test_ensure_slot_synth_appends_load_thread()
    test_load_slot_preview_appends_load_thread()
    test_multiple_load_threads_all_tracked()
    print("Tests wait_loaded / _load_threads : OK")

    test_on_cc_tape_120_stops_all_sounds()
    test_on_cc_tape_121_resets_all_controls()
    test_on_cc_tape_123_stops_all_synth_voices()
    test_on_cc_tape_64_sets_sustain()
    test_on_cc_tape_1_delegates_to_mod_wheel()
    test_on_cc_tape_7_sets_track_volume_of_origin_track()
    test_on_cc_tape_10_sets_track_pan_of_origin_track()
    test_on_cc_tape_track_effect_ignored_when_track_muted()
    test_on_cc_tape_global_effect_applies_even_when_track_muted()
    test_on_program_change_tape_calls_assign_slot_modulo_16()
    test_on_program_change_tape_program_127_wraps_to_slot_15()
    test_on_program_change_tape_targets_origin_track_not_current()
    print("Tests on_cc_tape / on_program_change_tape : OK")

    print("Tous les tests : OK")


# ---------------------------------------------------------------------------
# on_patch_tape — plus de bend par note (Phase 7 étape 7g1)
# ---------------------------------------------------------------------------

class _FakeBendEngine(FakeSynthEngine):
    """Moteur factice avec un état de Pitch Bend, et qui note la valeur du
    bend au moment de chaque play()."""
    def __init__(self):
        super().__init__()
        self._loaded              = True
        self.pitch_bend           = 0
        self.bend_at_play         = []

    @property
    def pitch_bend_semitones(self):
        return self.pitch_bend / 8192 * 2.0

    def apply_pitch_bend(self):
        pass

    def play(self, midi, vol=1.0, pan=0, duration_ms=0):
        super().play(midi, vol, pan, duration_ms)
        self.bend_at_play.append(self.pitch_bend)


def _patch_router():
    router, _, _ = _make_router()
    eng = _FakeBendEngine()
    router._slot_synths[1] = eng
    router._track_slots[0] = 1
    return router, eng


def test_on_patch_tape_takes_no_bend_argument():
    router, eng = _patch_router()
    with patch("track_router.threading.Timer"):
        router.on_patch_tape(0, 60, 100, 10)
    assert [m for m, _, _ in eng._played] == [60]
    with pytest.raises(TypeError):
        router.on_patch_tape(0, 60, 100, 10, 2048)


def test_on_patch_tape_plays_with_current_engine_bend_state():
    """La note joue avec l'état courant du moteur (posé par on_bend_tape) et
    ne le modifie pas — plus d'écrasement/restauration propre à la note."""
    router, eng = _patch_router()
    router.on_bend_tape(0, 3000)
    with patch("track_router.threading.Timer"):
        router.on_patch_tape(0, 64, 100, 10)
    assert eng.bend_at_play == [3000]
    assert eng.pitch_bend == 3000


def test_on_patch_tape_bend_state_persists_across_notes():
    """Comme en MIDI : l'état de bend vaut pour toutes les notes suivantes,
    jusqu'au prochain point (avant 7f1, chaque note imposait son propre bend)."""
    router, eng = _patch_router()
    router.on_bend_tape(0, -1500)
    with patch("track_router.threading.Timer"):
        router.on_patch_tape(0, 60, 100, 10)
        router.on_patch_tape(0, 62, 100, 10)
        router.on_bend_tape(0, 0)
        router.on_patch_tape(0, 64, 100, 10)
    assert eng.bend_at_play == [-1500, -1500, 0]
