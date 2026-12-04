#python3
"""
    File: tests/test_track_buses.py
    Bus des pistes dans l'appli et Note Repeat (Phase 9 étape 12e1, tests de
    12d1, 12d2 et 12d3, docs/DESIGN.md § Phase 9 étape 12a, B1, B2) :
    - Mixer.voice_bus (contexte propre au fil), live_bus (jeu en direct),
      MASTER et play_on_master (bips, sons de test, métronome : sans effets) ;
    - TrackRouter : voix du Kit, de la Wave et des clips dans le bus de leur
      piste ; channel_tracks / channel_owner (canal de banque partagé) ;
    - EffectsMixin : table des canaux, bus du jeu en direct, taux changé,
      description refusée annoncée une fois, note du canal partagé ;
    - Note Repeat : pad comme hors Note Repeat, mode Clavier au pavé et au
      contrôleur, notes aiguës, coups enregistrés à leur note ; Kit transposé
      au contrôleur (pas en enregistrement ni en effacement).
    Date: Fri, 04/12/2026
    Author: Coolbrother
"""
import os
import sys
import threading
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import pytest
import wx

import track_effects as tfx
from audio.mixer_buses import MASTER, play_on_master
from audio.sound_device_driver import Mixer, SdSound
from audio.sound_manager import SoundManager
from player.drum_player import DrumPlayer
from rack import InstrumentType
from ui import main_window, midi_handler_window as mhw
from ui.main_window import MainWindow
from ui.mw_pads import PadMixin
from test_bank_slot import _fake_timer_and_synth, _make_router as bank_router   # noqa: F401
from test_playback_loop import _make_player as make_player
from test_track_effects import _fx, _on, win                                    # noqa: F401

SR = 44100


def _sound(n=4000):
    return SdSound(np.full((n, 2), 0.1, np.float32), SR)


def _bus_of(mixer, fn):
    """Bus des voix lancées par fn()."""
    before = {id(v) for v in mixer._voices}
    fn()
    return [v.bus for v in mixer._voices if id(v) not in before]


# ----------------------------------------------------------------------
# Mixer : bus des voix lancées sans bus
# ----------------------------------------------------------------------

def test_voice_bus_context_nests_and_ends():
    m = Mixer(SR)
    play = lambda **kw: _bus_of(m, lambda: m.play(_sound(), **kw))      # noqa: E731
    assert play() == [None]
    with m.voice_bus(2):
        assert play() == [2] and play(bus=7) == [7]
        with m.voice_bus(5):
            assert play() == [5]
        assert play() == [2]
    assert play() == [None]


def test_voice_bus_ends_after_an_error():
    m = Mixer(SR)
    with pytest.raises(RuntimeError):
        with m.voice_bus(2):
            raise RuntimeError("boum")
    assert m.default_voice_bus() is None


def test_voice_bus_belongs_to_its_thread():
    m = Mixer(SR)
    m.live_bus = 9
    seen = []
    with m.voice_bus(2):
        t = threading.Thread(target=lambda: seen.append(m.default_voice_bus()))
        t.start()
        t.join()
        assert m.default_voice_bus() == 2
    assert seen == [9]                       # l'autre fil : jeu en direct


def test_live_bus_takes_voices_without_context_only():
    m = Mixer(SR)
    m.live_bus = 4
    assert _bus_of(m, lambda: m.play(_sound())) == [4]
    with m.voice_bus(1):
        assert _bus_of(m, lambda: m.play(_sound())) == [1]
    with m.voice_bus(None):                  # contexte « aucun bus » : mix général
        assert _bus_of(m, lambda: m.play(_sound())) == [None]


def test_play_on_master_never_takes_a_track_bus():
    m = Mixer(SR)
    m.live_bus = 0
    m.set_bus(0, chain=_silencer())
    assert _bus_of(m, lambda: play_on_master(m, _sound(), 1.0)) == [MASTER]
    out = np.zeros((64, 2), np.float32)
    m.mix(out)
    assert np.allclose(out, 0.1)             # sans les effets de la piste 1


def test_play_on_master_with_a_driver_without_buses():
    got = []
    play_on_master(SimpleNamespace(play=lambda *a: got.append(a)), "son", 0.5)
    assert got == [("son", 0.5)]


def _silencer():
    import effects
    chain = effects.Chain(SR, 2)
    chain.load([{"name": "amplifier", "params": {"db": -60}}])
    return chain


def test_metronome_goes_to_the_master():
    m = Mixer(SR)
    m.live_bus = 3
    snd = SimpleNamespace(_driver=m, sound_click1=_sound(10), sound_click2=_sound(20))
    assert _bus_of(m, lambda: SoundManager.play_metronome(snd, 0)) == [MASTER]
    assert len(m._voices[-1].data) == 10
    assert _bus_of(m, lambda: SoundManager.play_metronome(snd, 1)) == [MASTER]
    assert len(m._voices[-1].data) == 20


def test_alert_beep_goes_to_the_master():
    m = Mixer(SR)
    m.live_bus = 3
    w = SimpleNamespace(_audio_driver=m)
    assert _bus_of(m, lambda: MainWindow._beep(w, main_window.audio_beep.ALERT)) == [MASTER]


# ----------------------------------------------------------------------
# Routeur : voix des pistes, canaux de banque
# ----------------------------------------------------------------------

class _MixSnd:
    """Gestionnaire de sons qui joue sur un vrai Mixer."""

    def __init__(self, mixer):
        self._driver = mixer

    def play_sound(self, idx, vol=1.0, pan=0):
        return self._driver.play(_sound(), vol, pan)

    def play_note(self, note, vol=1.0, pan=0):
        return self._driver.play(_sound(), vol, pan)

    def kit_note_of_gm(self, note):
        return note


class _MixSynth:
    def __init__(self, mixer):
        self._driver = mixer
        self.pitch_bend = self.pitch_bend_semitones = 0

    def is_loaded(self):
        return True

    def play(self, midi, vol=1.0, pan=0, dur=500):
        return self._driver.play(_sound(), vol, pan)

    def stop(self, midi):
        pass


@pytest.fixture
def routed(monkeypatch):
    """Routeur (Kit au slot 0, synthé au slot 1) sur un vrai Mixer."""
    import test_track_router as ttr
    monkeypatch.setattr("track_router.SynthEngine", ttr.FakeSynthEngine)
    router, _snd, _st = ttr._make_router()
    m = Mixer(SR)
    m.live_bus = 15                          # jamais pris par une piste
    router._snd, router._driver = _MixSnd(m), m
    router._schedule = lambda *a: None
    router._slot_synths[1] = _MixSynth(m)
    router._track_slots[6] = 1
    return router, m


def test_kit_and_synth_voices_in_their_track_bus(routed):
    r, m = routed
    assert _bus_of(m, lambda: r.on_play(2, 0, 1.0, 0, 200)) == [2]
    assert _bus_of(m, lambda: r.on_kit_tape(3, 38, 100, 200)) == [3]
    assert _bus_of(m, lambda: r.on_patch_tape(4, 38, 100, 200)) == [4]       # Kit, note GM
    assert _bus_of(m, lambda: r.on_play(6, 0, 1.0, 0, 200)) == [6]           # synthé
    assert _bus_of(m, lambda: r.on_patch_tape(6, 60, 100, 200)) == [6]
    assert m.default_voice_bus() == 15       # contexte refermé


def test_audio_clip_in_its_track_bus(routed, monkeypatch):
    r, m = routed
    r._track_kinds[5] = "audio"
    monkeypatch.setattr(r, "clip_sound", lambda *a: _sound())
    assert _bus_of(m, lambda: r.on_audio_clip(5, "a.wav", clip_id=1)) == [5]


def test_mixer_without_buses_still_plays(routed):
    r, _m = routed
    with r._on_bus(None, 3), r._on_bus(object(), 3):
        pass


def test_channel_owner_is_the_first_bank_track():
    r = bank_router()[0]
    bank = next(i for i in range(16) if r._rack.get_slot(i).type == InstrumentType.BANK)
    other = next(i for i in range(16) if r._rack.get_slot(i).type != InstrumentType.BANK)
    r._track_slots[:] = [other] * 16
    r._track_cur_channels[:] = [2] * 16
    assert r.channel_tracks(2) == [] and r.channel_owner(2) is None
    r._track_slots[4] = r._track_slots[7] = bank
    assert r.channel_tracks(2) == [4, 7] and r.channel_owner(2) == 4
    r._track_cur_channels[4] = 3
    assert r.channel_owner(2) == 7 and r.channel_owner(3) == 4


# ----------------------------------------------------------------------
# EffectsMixin : bus du pilote
# ----------------------------------------------------------------------

def _share(win, table):
    """Faux canaux : table = {canal: pistes}."""
    win._router.channel_tracks = lambda c: table.get(c, [])
    win._router.channel_owner = lambda c: (table.get(c) or [None])[0]
    win._router._track_cur_channels = [next((c for c, ts in table.items() if t in ts), 15)
                                       for t in range(16)]


def test_sync_makes_one_bus_per_track_and_maps_the_channels(win):           # noqa: F811
    win._router._track_effects[3] = _fx("delay")
    _share(win, {2: [1, 4], 5: [3]})
    win._player._cur_track = 6
    win._sync_effects_chain()
    d = win._audio_driver
    assert sorted(d.bus_ids()) == list(range(16)) and d.live_bus == 6
    assert d.bus_chain(3).names() == ["delay"] and d.bus_chain(0) is None
    assert d.channel_bus(2) == 1 and d.channel_bus(5) == 3 and d.channel_bus(0) is None
    _share(win, {2: [4]})
    win._sync_effects_chain()
    assert d.channel_bus(2) == 4 and d.channel_bus(5) is None


def test_sync_rebuilds_the_chains_at_a_new_rate(win):                       # noqa: F811
    win._router._track_effects[0] = _fx("delay")
    win._sync_effects_chain()
    first = win._fx_chain
    win._audio_driver = Mixer(48000)
    win._sync_effects_chain()
    assert win._fx_chain is not first and win._fx_chain.samplerate == 48000
    assert win._audio_driver.bus_chain(0) is win._fx_chain


def test_refused_description_announced_once_then_repaired(win):             # noqa: F811
    bad = tfx.default()
    bad["effects"].append({"name": "delay", "params": {"mix": 500}, "bypass": False})
    win._router._track_effects[0] = bad
    for _ in range(3):
        win._sync_effects_chain()
    assert len([s for s in win.statuses if "mix hors de" in s]) == 1
    win._set_track_fx(0, _fx("chorus"))
    assert win._fx_chain.names() == ["chorus"]


def test_sync_without_driver_or_buses(win):                                 # noqa: F811
    for driver in (None, SimpleNamespace(samplerate=SR)):
        win._audio_driver = driver
        win._sync_effects_chain()


def test_monitored_input_heard_once(win):                                   # noqa: F811
    """Dans le bus de la piste, plus dans le mix général."""
    _on(win)
    d = win._audio_driver
    assert win._monitor.render in d._buses[0].sources
    assert win._monitor.render not in d._render_sources


def test_chains_follow_an_undo_without_monitoring(win):                     # noqa: F811
    win.IsBeingDeleted = lambda: False
    win._menu_add_effect("delay")
    win._router._track_effects[0] = tfx.default()            # Ctrl+Z : routeur rétabli
    win._on_monitor_tick(None)
    assert win._monitor is None and win._fx_chain.names() == []


def test_shared_channel_note(win):                                          # noqa: F811
    assert win._shared_channel_note(1) == ""
    _share(win, {2: [1, 4], 5: [3]})
    assert "Canal 3 partagé avec la piste 5 : la chaîne de cette piste" in \
        win._shared_channel_note(1)
    assert "c'est la chaîne de la piste 2 qui s'applique, pas celle-ci" in \
        win._shared_channel_note(4)
    assert win._shared_channel_note(3) == "" and win._shared_channel_note(0) == ""


def test_shared_channel_note_given_to_the_params_dialog(win):               # noqa: F811
    win._router._track_effects[0] = _fx("delay")
    _share(win, {0: [0, 2]})
    win._key_manager = SimpleNamespace(toggle_loop=lambda: None)
    seen = []

    class P:
        def __init__(self, *a, note="", **kw):
            seen.append(note)

        def ShowModal(self):
            return wx.ID_CANCEL

        def fx(self):
            return _fx("delay")

        def Destroy(self):
            pass
    win._params_dialog_class = P
    win._effect_params_dialog()
    assert seen == [win._shared_channel_note(0)] and "Canal 1 partagé" in seen[0]


def test_params_dialog_shows_the_note():
    from ui.dialogs_effects import EffectParamsDialog
    app = wx.GetApp() or wx.App(False)                                      # noqa: F841
    frame = wx.Frame(None)
    d = EffectParamsDialog(frame, 0, _fx("delay"), note="Canal 3 partagé")
    try:
        assert d.state() == "Canal 3 partagé"
    finally:
        d.Destroy()
        frame.Destroy()


# ----------------------------------------------------------------------
# Lecteur : Note Repeat d'une note
# ----------------------------------------------------------------------

def _nr_player():
    pl = make_player()
    pl._play_thread = SimpleNamespace(is_alive=lambda: True)
    return pl


def test_note_repeat_of_a_note_ignores_the_pads():
    pl, played, recorded = _nr_player(), [], []
    pl.voice_manager.is_audible = lambda pad: pytest.fail("un pad a été regardé")
    pl._record_nr_hit = lambda *a: pytest.fail("enregistré sur une case de pad")
    DrumPlayer.start_note_repeat(pl, 4, lambda: 99, played.append,
                                 lambda: recorded.append(1))
    pl._dispatch_event(pl.NR_EVENT, 0, 100, 0.0)
    assert played == [99] and recorded == []
    pl.recording = True
    pl._dispatch_event(pl.NR_EVENT, 0, 100, 0.0)
    assert len(played) == 2 and recorded == [1]


def test_stop_note_repeat_forgets_the_note():
    pl = _nr_player()
    DrumPlayer.start_note_repeat(pl, 4, None, print, print)
    pl.playing = True
    DrumPlayer.stop_note_repeat(pl)
    assert pl._nr_play_cb is None and pl._nr_record_cb is None


# ----------------------------------------------------------------------
# Fenêtre : pad et note joués par Note Repeat
# ----------------------------------------------------------------------

class _Synth:
    def __init__(self):
        self.played, self.stopped = [], []

    def play(self, *a):
        self.played.append(a)

    def stop(self, midi):
        self.stopped.append(midi)


class _W:
    """Fenêtre factice : slot courant synthé ou Kit, mode, journal."""
    ROWS, COLS, KB_INPUT_BASE = 16, 16, 36
    _play_pad = MainWindow._play_pad
    _play_kb_note = MainWindow._play_kb_note

    def __init__(self, kit=False, mode="pad"):
        self.synth, self.log = _Synth(), []
        self.slot = SimpleNamespace(plays_notes=not kit, type=InstrumentType.KIT if kit
                                    else InstrumentType.SYNTH)
        self._rack = SimpleNamespace(get_slot=lambda i: self.slot)
        self._router = SimpleNamespace(
            synth=self.synth, synth_ready=lambda: True, kb_last_midi=None,
            kb_notes=list(range(36, 61)), kb_notes_input=list(range(48, 64)),
            input_note=lambda i: 48 + i)
        voice = SimpleNamespace(volume=50, pan=10, duration_ms=200)
        self._player = SimpleNamespace(
            _cur_track=3, recording=False, erasing=False, _note_repeat_active=False,
            voice_manager=SimpleNamespace(get_voice=lambda i: voice), _mix_pan=lambda p: p,
            start_note_repeat=self._start, stop_note_repeat=lambda: self.log.append("stop"),
            record_patch_note=lambda *a, **k: self.log.append(("patch",) + a),
            record_hit=lambda *a, **k: (self.log.append(("case", a[0])), (1, 0))[1])
        self._audio_driver = Mixer(SR)
        self._input_mode, self._note_repeat, self._nr_ternary = mode, True, False
        self._nr_active_key = self._nr_prev_key = self._nr_midi_note = None
        self._nr_rate_idx, self._cur_slot, self._cur_row, self._shift_pad = 4, 0, 2, 0
        self._kb_root_midi, self._midi_editor_window = 48, None
        self.repeat = None

    def _start(self, rate, get_pad=None, play_cb=None, record_cb=None):
        self.repeat = (get_pad, play_cb, record_cb)

    def _play(self, i):
        self.log.append(("pad", i))

    def _play_kit_pitched(self, i, midi=None, velocity=100):
        self.log.append(("kit", i, midi, velocity))

    def _nr_arm_release(self):
        self.log.append("arm")

    def _nr_cancel_release(self):
        pass

    def _show_status(self, msg):
        self.status = msg


def test_play_pad_plays_the_synth_note_then_stops_it(monkeypatch):
    timers = []
    monkeypatch.setattr(main_window.threading, "Timer",
                        lambda s, fn, a: timers.append((s, fn, a)) or
                        SimpleNamespace(start=lambda: fn(*a)))
    w = _W()
    w._play_pad(3)
    assert w.synth.played == [(51, 0.5, 10, 200)] and w.synth.stopped == [51]
    assert timers[0][0] == pytest.approx(0.2) and w._router.kb_last_midi == 51
    assert w._audio_driver.live_bus == 3 and w.log == []


def test_play_pad_on_a_kit_or_without_synth():
    w = _W(kit=True)
    w._play_pad(3)
    w2 = _W()
    w2._router.synth_ready = lambda: False
    w2._play_pad(4)
    assert w.log == [("pad", 3)] and w2.log == [("pad", 4)]


def test_play_kb_note():
    w = _W()
    assert w._play_kb_note(2) == 50 and w.synth.played == [(50, 0.5, 10, 200)]
    assert w._audio_driver.live_bus == 3 and w._play_kb_note(99) is None
    kit = _W(kit=True)
    assert kit._play_kb_note(2) is None and kit.log == [("kit", 2, None, 100)]


# -- Pavé ------------------------------------------------------------------------

def _numpad(w, key):
    from ui.key_handler_numpad import NumpadHandler
    h = NumpadHandler()
    h._win = w
    return h._handle_numpad(None, SimpleNamespace(key=key, ctrl=False, shift=False, alt=False,
                                                  ukey=0))


def test_numpad_pad_mode_repeats_like_the_first_hit():
    w = _W()
    w._play_pad = lambda i: w.log.append(("play_pad", i))
    assert _numpad(w, wx.WXK_NUMPAD4)
    assert ("play_pad", 3) in w.log
    get_pad, play_cb, record_cb = w.repeat
    assert get_pad() == 3 and play_cb == w._play_pad and record_cb is None


def test_numpad_keyboard_mode_repeats_the_note():
    w = _W(mode="keyboard")
    _numpad(w, wx.WXK_NUMPAD3)
    assert w.synth.played == [(50, 0.5, 10, 200)] and w.status.startswith("NR: ")
    _get, play_cb, record_cb = w.repeat
    play_cb(None)
    assert len(w.synth.played) == 2
    record_cb()
    assert w.log[-1] == ("patch", 50, 100, 200)


def test_numpad_keyboard_mode_held_then_pressed_again_stops():
    w = _W(mode="keyboard")
    _numpad(w, wx.WXK_NUMPAD3)
    _numpad(w, wx.WXK_NUMPAD3)                       # tenue : pas de nouveau coup
    assert len(w.synth.played) == 1 and w.log.count("arm") == 2
    w._nr_active_key, w._player._note_repeat_active = None, True     # relâchée
    _numpad(w, wx.WXK_NUMPAD3)
    assert "stop" in w.log and len(w.synth.played) == 1 and w._nr_prev_key is None


def test_numpad_keyboard_mode_records_the_first_note_only_on_a_synth():
    w = _W(mode="keyboard")
    w._player.recording = True
    _numpad(w, wx.WXK_NUMPAD1)
    assert ("patch", 48, 100, 200) in w.log
    kit = _W(kit=True, mode="keyboard")
    kit._player.recording = True
    _numpad(kit, wx.WXK_NUMPAD1)
    kit.repeat[2]()
    assert not [e for e in kit.log if e[0] in ("patch", "case")]


# -- Contrôleur MIDI ---------------------------------------------------------------

def _controller(w):
    h = mhw.MidiHandler(w)
    h._notify_editor_midi = lambda *a, **k: None
    h._apply_vel_level = lambda v: v
    return h


@pytest.mark.parametrize("note", [36, 64, 65, 100])
def test_controller_repeats_every_note(note):
    """Au-dessus de la 16e note de la gamme, rien ne se répétait."""
    w = _W(mode="keyboard")
    _controller(w).on_note_on(note, 127, 5)
    midi = note + 12
    assert w.synth.played == [(midi, 1.0, 10, 0)]           # tenue jusqu'au relâchement
    _get, play_cb, record_cb = w.repeat
    play_cb(0)
    assert w.synth.played[-1] == (midi, 1.0, 10, 200)       # durée de la note du pad
    record_cb()
    assert w.log == [("patch", midi, 127, 200)]             # note exacte, pas une case


def test_controller_records_the_first_repeated_note():
    w = _W(mode="keyboard")
    w._player.recording = True
    _controller(w).on_note_on(70, 90, 0)
    assert w.log == [("patch", 82, 90, 200)]


def test_controller_transposes_the_kit_in_keyboard_mode():
    w = _W(kit=True, mode="keyboard")
    w._note_repeat = False
    _controller(w).on_note_on(40, 90, 0)
    assert w.log == [("kit", None, 52, 90)] and w.repeat is None
    w._note_repeat = True
    _controller(w).on_note_on(41, 90, 0)
    assert w._nr_midi_note == 41
    w.repeat[1](0)
    w.repeat[2]()                                            # rien à enregistrer
    assert w.log[-2:] == [("kit", None, 53, 90)] * 2


@pytest.mark.parametrize("state", ["recording", "erasing", "pad"])
def test_controller_keeps_the_kit_sounds_otherwise(state):
    w = _W(kit=True, mode="pad" if state == "pad" else "keyboard")
    if state != "pad":
        setattr(w._player, state, True)
    h = _controller(w)
    seen = []
    h._handle_pad_note_on = lambda note, *a: seen.append(note)
    h.on_note_on(40, 90, 0)
    assert seen == [40] and w.log == []


# -- Kit transposé -------------------------------------------------------------------

def test_kit_pitched_at_a_midi_note(routed):
    r, _m = routed
    r._kit_synth, r._kb_kit_pad = _Synth(), 2
    r._kit_synth.is_loaded = lambda: True
    r.play_kit_pitched(None, 2, "/x.wav", None, midi=71, volume=0.5)
    r.play_kit_pitched(0, 2, "/x.wav", None)
    assert r._kit_synth.played == [(71, 0.5), (r.kb_notes_input[0],)]


def test_window_kit_pitched_passes_note_and_velocity():
    got, sounds = [], []
    w = SimpleNamespace(
        _player=SimpleNamespace(last_played_pad=1, play_sound=lambda *a: sounds.append(a)),
        _snd=SimpleNamespace(media_lst=["a", "b"]),
        _router=SimpleNamespace(play_kit_pitched=lambda *a, **k: got.append((a, k))))
    PadMixin._play_kit_pitched(w, None, midi=70, velocity=127)
    (note_idx, pad, wav, fallback), kw = got[0]
    assert (note_idx, pad, wav, kw) == (None, 1, "b", {"midi": 70, "volume": 1.0})
    fallback(1)
    assert sounds == [(1, 127)]
    PadMixin._play_kit_pitched(w, 3)
    assert got[1][0][0] == 3 and got[1][1] == {"midi": None, "volume": 1.0}
