#python3
"""
    File: tests/test_key_manager.py
    Tests unitaires de KeyManager : dispatch vers les groupes de touches.
    Date: Thu, 21/05/2026
    Author: Coolbrother
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import threading
import wx
import pytest
from unittest.mock import patch
from ui.key_manager import KeyManager
from track_editor import TrackEditor
from ui.mw_tracks import TrackMixin
from ui.mw_pads import PadMixin
from ui.mw_project import ProjectMixin
from ui.mw_tempo import TempoMixin


# ---------------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------------

class FakeWidget:
    """Stub générique pour les widgets wx (focalisable + méthodes simples)."""
    def SetValue(self, v):     pass
    def GetValue(self):        return 0
    def SetSelection(self, v): pass
    def GetSelection(self):    return 0
    def GetCount(self):        return 0


class FakeCell:
    def __init__(self, value=False):
        self.value = value
    def GetValue(self):       return self.value
    def SetValue(self, v):    self.value = v


class FakeVoice:
    def __init__(self, volume=100, pan=0):
        self.volume = volume
        self.pan    = pan


class FakeVoiceManager:
    def __init__(self):
        self._v    = [FakeVoice() for _ in range(16)]
        self.calls = []

    def get_voice(self, i):   return self._v[i]
    def get_pan(self, i):     return self._v[i].pan

    def set_volume(self, i, v):
        self.calls.append(('set_volume', i, v))
        self._v[i].volume = v

    def set_pan(self, i, v):
        self.calls.append(('set_pan', i, v))
        self._v[i].pan = v

    def toggle_mute(self, i):
        self.calls.append(('toggle_mute', i));  return True

    def toggle_solo(self, i):
        self.calls.append(('toggle_solo', i));  return True

    def set_mute_all(self, v): self.calls.append(('set_mute_all', v))
    def set_solo_all(self, v): self.calls.append(('set_solo_all', v))
    def any_mute(self):        return True
    def any_solo(self):        return True


class FakePattern:
    NUM_TRACKS = 8
    NUM_PADS   = 16

    def __init__(self):
        self._num_tracks = self.NUM_TRACKS
        self._num_pads   = self.NUM_PADS
        self._num_bars   = 2
        self._num_steps  = 16
        self._lock       = threading.RLock()
        self._curpattern = [
            [[[0] * 16 for _ in range(2)] for _ in range(self.NUM_PADS)]
            for _ in range(self.NUM_TRACKS)
        ]
        self._tape = {}
        self.calls = []

    def reset_pattern(self):            self.calls.append('reset_pattern')
    def build_pattern_01(self):         self.calls.append('build_pattern_01')
    def gen_pattern(self, t):           self.calls.append(('gen_pattern', t))
    def clear_track(self, track_idx):   self.calls.append(('clear_track', track_idx))

    def tempo_map(self, start_bpm=None):          # time_remove (Phase 9 étape 28c1)
        from tempo_map import TempoMap
        return TempoMap(start_bpm or 120)


class FakePlayer:
    def __init__(self):
        self._pattern            = FakePattern()
        self._cur_track          = 0
        self._count_in           = 0
        self._note_repeat_active = False
        self.voice_manager       = FakeVoiceManager()
        self.playing             = False
        self.recording           = False
        self.replace_recording   = False
        self.erasing             = False
        self.clicking            = False
        self.last_played_pad     = None
        self.count_in_bars       = 0
        self.bpm                 = 120
        self.volume              = 75
        self.pan                 = 0
        self.calls               = []

    def play_pattern(self):
        self.calls.append('play_pattern');    self.playing = True
    def pause_pattern(self):
        self.calls.append('pause_pattern');   self.playing = False
    def stop_pattern(self):
        self.calls.append('stop_pattern');    self.playing = False
    def stop_all(self):
        self.calls.append('stop_all');        self.playing = False
    def record_pattern(self):
        self.calls.append('record_pattern');  self.recording = True
    def stop_record(self):
        self.calls.append('stop_record');     self.recording = False
    def start_replace_recording(self, then_overdub=False):
        self.calls.append('start_replace_recording'); self.replace_recording = True
        self.then_overdub = then_overdub             # Mode MPC (Phase 8 étape 16d1)
    def play_click(self):
        self.calls.append('play_click');      self.clicking = True
    def stop_click(self):
        self.calls.append('stop_click');      self.clicking = False
    def toggle_erase(self):
        self.calls.append('toggle_erase');    self.erasing = not self.erasing; return self.erasing
    def double_pattern(self):
        self.calls.append('double_pattern');  return True
    def halve_pattern(self):
        self.calls.append('halve_pattern');   return True
    def record_pattern_with_count_in(self, bars=None, replace=False, then_overdub=False):
        self.calls.append('record_pattern_with_count_in')
        self.count_in_replace = replace
        self.then_overdub = then_overdub             # Mode MPC (16d1)
    def stop_note_repeat(self):
        self.calls.append('stop_note_repeat')
    def set_bpm(self, v):
        self.calls.append(('set_bpm', v));    self.bpm = v
    # Carte de tempo (Phase 7 étape 19d3, § 19d2 R2) : tempo unique ici
    def tempo_at(self, pos=None):
        return self.bpm
    def set_tempo_scaled(self, v, pos=None):
        self.calls.append(('set_tempo_scaled', v)); self.bpm = v
        return v
    def set_volume(self, v):
        self.calls.append(('set_volume', v)); self.volume = v
    def set_pan(self, v):
        self.calls.append(('set_pan', v));    self.pan = v
    def _compute_offsets(self):
        self.calls.append('_compute_offsets')
    def position_str(self):
        return "1:1:1"
    def goto_start(self):
        self.calls.append('goto_start')
    def goto_end(self):
        self.calls.append('goto_end')
    def _go_to_offset(self, offset):
        self.calls.append(('_go_to_offset', offset))
    def _current_offset(self):
        return 0.0
    def navigate_bar(self, d):
        self.calls.append(('navigate_bar', d))
    def move_by_beats(self, d):
        self.calls.append(('move_by_beats', d))
    def move_by_ticks(self, d):
        self.calls.append(('move_by_ticks', d))
    def move_by_seconds(self, d):
        self.calls.append(('move_by_seconds', d))


class FakeRouter:
    def __init__(self):
        self._track_volumes = [100] * 8
        self._track_pans    = [0]   * 8
        self._track_mutes   = [True] * 8   # Shift+X / Shift+S ont à faire
        self._track_solos   = [True] * 8
        self.calls          = []

    def get_track_volume(self, i): return self._track_volumes[i]
    def get_track_pan(self, i):    return self._track_pans[i]

    def set_track_volume(self, i, v):
        self.calls.append(('set_track_volume', i, v))
    def set_track_pan(self, i, v):
        self.calls.append(('set_track_pan', i, v))
    def toggle_track_mute(self, i):
        self.calls.append(('toggle_track_mute', i)); return True
    def toggle_track_solo(self, i):
        self.calls.append(('toggle_track_solo', i)); return True
    def unmute_all_tracks(self): self.calls.append('unmute_all_tracks')
    def unsolo_all_tracks(self): self.calls.append('unsolo_all_tracks')
    def slot_name(self, i):      return f"Slot_{i + 1}"
    def update_kb_notes(self, scale, root): self.calls.append(('update_kb_notes', scale, root))
    def update_input_kb(self, root):        self.calls.append(('update_input_kb', root))
    def stop_all_synth_voices(self):        self.calls.append('stop_all_synth_voices')


class _FakeSlot:
    type = None   # ni KIT ni SYNTH → branche else dans numpad+/-

class FakeRack:
    def get_slot(self, idx): return _FakeSlot()

class FakeSnd:
    note_map = {}   # vide → branche KIT ignorée dans numpad+/-

class FakeMidiHandler:
    def __init__(self, win):
        self._win = win
    def connect(self):         self._win.calls.append('_midi_connect')
    def toggle(self):          self._win.calls.append('_midi_toggle')
    def refresh_ports(self):   self._win.calls.append('_refresh_midi_ports')
    def toggle_erase(self):
        self._win.calls.append('_toggle_erase')
        return self._win._player.toggle_erase()


class FakeWindow:
    ROWS       = 16
    COLS       = 16
    NR_BINARY  = [0, 1, 3, 5, 7, 9, 11, 13]
    NR_TERNARY = [2, 4, 6, 8, 10, 12]

    def __init__(self):
        # Widgets (FakeWidget est unique par instance → FindFocus()==None ne matche pas)
        self._quant_list      = FakeWidget()
        self._pattern_listbox = FakeWidget()
        self._bpm_ctrl        = FakeWidget()
        self._volume_ctrl     = FakeWidget()
        self._pan_ctrl        = FakeWidget()
        self._mode_choice     = FakeWidget()
        self._scale_choice    = FakeWidget()
        self._slot_choice     = FakeWidget()
        self._track_list      = FakeWidget()
        self._pad_list        = FakeWidget()
        self._vel_list        = FakeWidget()
        self._status_ctrl     = FakeWidget()
        self._vol_ctrls       = [FakeWidget() for _ in range(16)]
        self._pan_ctrls       = [FakeWidget() for _ in range(16)]
        self._cells           = [[FakeCell() for _ in range(self.COLS)]
                                 for _ in range(self.ROWS)]
        # État clavier
        self._cur_row       = 0
        self._cur_col       = 0
        self._shift_pad     = 0
        self._input_mode    = "pad"
        self._note_repeat   = False
        self._nr_active_key = None
        self._nr_prev_key   = None
        self._nr_midi_note  = None
        self._nr_rate_idx   = 7
        self._nr_ternary    = False
        self._kb_root_midi  = 48
        self._kb_play_root  = 48
        self._kb_scale      = "major"
        self._cur_slot      = 0
        # Données
        self._player        = FakePlayer()
        self._router        = FakeRouter()
        self._rack          = FakeRack()
        self._snd           = FakeSnd()
        self._midi_handler  = FakeMidiHandler(self)
        self._track_editor  = TrackEditor()
        # Journal des appels sur FakeWindow elle-même
        self.calls = []

    # Méthodes enregistrées
    def _save_project(self):              self.calls.append('_save_project')
    def _save_project_as(self):           self.calls.append('_save_project_as')
    def _open_project(self):              self.calls.append('_open_project')
    def _new_project(self):               self.calls.append('_new_project')
    def _save_pattern(self):              self.calls.append('_save_pattern')
    def _save_pattern_as(self):           self.calls.append('_save_pattern_as')
    def _open_explorer(self):             self.calls.append('_open_explorer')
    def _show_keyboard_help(self):        self.calls.append('_show_keyboard_help')
    def _show_status(self, msg):          self.calls.append(('_show_status', msg))
    def _refresh_grid(self):              self.calls.append('_refresh_grid')
    def _refresh_voice_display(self, i):  self.calls.append(('_refresh_voice_display', i))
    def _refresh_all_voice_display(self): self.calls.append('_refresh_all_voice_display')
    def _refresh_track_list(self):        self.calls.append('_refresh_track_list')
    def _apply_quant(self):               self.calls.append('_apply_quant')
    def _insert_event_dialog(self):       self.calls.append('_insert_event_dialog')
    def _quantize_pattern(self):           self.calls.append('_quantize_pattern')
    def _quantize_pattern_dialog(self):    self.calls.append('_quantize_pattern_dialog')
    def _quantize_from_grid(self):         self.calls.append('_quantize_from_grid')
    def _quantize_with_last_params(self):  self.calls.append('_quantize_with_last_params')
    def _track_properties_dialog(self):   self.calls.append('_track_properties_dialog')
    def _add_tracks_dialog(self):         self.calls.append('_add_tracks_dialog')      # 15d1
    def _remove_tracks(self):             self.calls.append('_remove_tracks')          # 15d1
    frozen_tracks = ()                                                                  # 16f1
    def _frozen_refused(self, tracks, action):
        hit = [t for t in tracks if t in self.frozen_tracks]
        if hit:
            self.calls.append(('_frozen_refused', action, tuple(hit)))
        return bool(hit)
    def _cur_track_frozen_refused(self, action):
        return self._frozen_refused([self._player._cur_track], action)
    def _assign_track_slot(self):         self.calls.append('_assign_track_slot')
    def _move(self, dr, dc):              self.calls.append(('_move', dr, dc))
    def _on_tab_order(self, shift):       self.calls.append(('_on_tab_order', shift))
    def _on_track_select(self, ev):       self.calls.append('_on_track_select')
    def _play(self, idx):                 self.calls.append(('_play', idx))
    def _play_grid_row(self, idx):        self.calls.append(('_play_grid_row', idx))   # 5b3
    def _play_kit_pitched(self, idx):     self.calls.append(('_play_kit_pitched', idx))
    def _nr_arm_release(self):            self.calls.append('_nr_arm_release')
    def _nr_cancel_release(self):         self.calls.append('_nr_cancel_release')
    def _update_bpm_display(self):        self.calls.append('_update_bpm_display')
    def _add_undo(self, title):           self.calls.append(('_add_undo', title))
    def _add_mix_undo(self, title, key=None):
        self.calls.append(('_add_mix_undo', title, key))

    # Vraies méthodes de volume (Phase 7 étape 13b1) : bornes et « rien si inchangé »
    _set_track_volume_undo = TrackMixin._set_track_volume_undo
    _set_pad_volume_undo   = PadMixin._set_pad_volume_undo
    _set_track_pan_undo    = TrackMixin._set_track_pan_undo      # Phase 7 étape 15b1
    _set_pad_pan_undo      = PadMixin._set_pad_pan_undo
    _set_master_volume_undo = ProjectMixin._set_master_volume_undo   # Phase 7 étape 15d1
    MASTER_VOLUME_MAX  = ProjectMixin.MASTER_VOLUME_MAX                # Phase 8 étape 8c1
    master_volume_text = staticmethod(ProjectMixin.master_volume_text)
    _set_master_pan_undo    = ProjectMixin._set_master_pan_undo
    _set_tempo_undo         = TempoMixin._set_tempo_undo        # Phase 9 étape 4c8
    def _take_begin(self, title):
        # Noté avec l'état du player : la prise doit s'ouvrir AVANT le Rec/Erase
        self.calls.append(('_take_begin', title,
                           self._player.recording or self._player.erasing))
    # Options de l'enregistrement (Phase 8 étape 16b1) : mode suivi par R
    record_mode_id = "overdub"
    def _record_mode(self):
        import record_modes
        return record_modes.mode_of(self.record_mode_id)
    def _open_record_options(self, parent=None, status=None):
        self.calls.append('_open_record_options')

    # Prise audio (Phase 8 étape 14f1) : piste MIDI par défaut
    audio_track      = False
    audio_prepare_ok = True
    _audio_rec_note  = "Prise audio piste 1 — micro"
    def _cur_track_is_audio(self):        return self.audio_track
    def _audio_rec_prepare(self, replace=False, mpc=False):
        self.calls.append(('_audio_rec_prepare', self._player.recording))
        self.audio_replace = replace                 # Shift+R : Remplacer (14g2)
        self.audio_mpc = mpc                         # Mode MPC (16d1)
        return self.audio_prepare_ok
    def _undo_action(self):               self.calls.append('_undo_action')
    def _redo_action(self):               self.calls.append('_redo_action')
    def _undo_history_dialog(self):       self.calls.append('_undo_history_dialog')

    def _set_input_mode(self, mode):
        self.calls.append(('_set_input_mode', mode))
        self._input_mode = mode

    def _set_cell(self, r, c, val):
        self.calls.append(('_set_cell', r, c, val))
        self._cells[r][c].value = val


class FakeEvent:
    def __init__(self, key=0, ukey=0, ctrl=False, shift=False, alt=False):
        self._key   = key
        self._ukey  = ukey   # 0 simule GTK/EVT_CHAR_HOOK : GetUnicodeKey() non fiable
        self._ctrl  = ctrl
        self._shift = shift
        self._alt   = alt
        self.skipped = False

    def GetKeyCode(self):    return self._key
    def GetUnicodeKey(self): return self._ukey
    def ControlDown(self):   return self._ctrl
    def ShiftDown(self):     return self._shift
    def AltDown(self):       return self._alt
    def Skip(self):          self.skipped = True


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_km():
    app = wx.GetApp() or wx.App(False)  # wx.App de la session, jamais détruite (Phase 8 étape 17b1)
    win = FakeWindow()
    km  = KeyManager(win)
    return app, win, km


def teardown(app):
    pass                     # la wx.App de la session reste (17b1)


# ---------------------------------------------------------------------------
# F1 / touche inconnue
# ---------------------------------------------------------------------------

def test_f1_shows_keyboard_help():
    app, win, km = make_km()
    km.handle(FakeEvent(key=wx.WXK_F1))
    assert '_show_keyboard_help' in win.calls
    teardown(app)
    print("  F1 → _show_keyboard_help() : OK")

def test_unknown_key_skips_event():
    app, win, km = make_km()
    ev = FakeEvent(key=0)
    km.handle(ev)
    assert ev.skipped
    teardown(app)
    print("  Touche inconnue → event.Skip() : OK")


# ---------------------------------------------------------------------------
# Groupe Alt
# ---------------------------------------------------------------------------

def test_alt_x_opens_explorer():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('X'), alt=True))
    assert '_open_explorer' in win.calls
    teardown(app)
    print("  Alt+X → _open_explorer() : OK")

def test_alt_down_increments_pad_volume():
    # Alt+Bas augmente, Alt+Haut diminue (Phase 9 étape 19b1)
    app, win, km = make_km()
    win._cur_row = 3
    win._player.voice_manager.get_voice(3).volume = 50
    km.handle(FakeEvent(key=wx.WXK_DOWN, alt=True))
    assert ('set_volume', 3, 55) in win._player.voice_manager.calls
    assert ('_add_mix_undo', "Volume pad 4: 55", ("pad_volume", 3)) in win.calls
    teardown(app)
    print("  Alt+↓ → voice_manager.set_volume(row, vol+5) : OK")

def test_alt_up_decrements_pad_volume():
    app, win, km = make_km()
    win._cur_row = 0
    km.handle(FakeEvent(key=wx.WXK_UP, alt=True))
    assert ('set_volume', 0, 95) in win._player.voice_manager.calls
    assert ('_add_mix_undo', "Volume pad 1: 95", ("pad_volume", 0)) in win.calls
    teardown(app)
    print("  Alt+↑ → voice_manager.set_volume(row, vol-5) : OK")

def test_alt_left_decrements_pad_pan():
    app, win, km = make_km()
    win._cur_row = 2
    km.handle(FakeEvent(key=wx.WXK_LEFT, alt=True))
    assert ('set_pan', 2, -10) in win._player.voice_manager.calls
    assert ('_add_mix_undo', "Pan pad 3: -10", ("pad_pan", 2)) in win.calls
    teardown(app)
    print("  Alt+← → voice_manager.set_pan(row, pan-10) : OK")

def test_alt_right_increments_pad_pan():
    app, win, km = make_km()
    win._cur_row = 0
    km.handle(FakeEvent(key=wx.WXK_RIGHT, alt=True))
    assert ('set_pan', 0, 10) in win._player.voice_manager.calls
    assert ('_add_mix_undo', "Pan pad 1: 10", ("pad_pan", 0)) in win.calls
    teardown(app)
    print("  Alt+→ → voice_manager.set_pan(row, pan+10) : OK")

def test_alt_0_no_longer_resets_pad_pan():
    """Alt+0 libéré (Phase 8 étape 19b1, R3)."""
    app, win, km = make_km()
    win._cur_row = 1
    win._player.voice_manager.get_voice(1).pan = 30
    km.handle(FakeEvent(key=ord('0'), alt=True))
    assert not any(c[0] == 'set_pan' for c in win._player.voice_manager.calls)
    assert not any(c[0] == '_add_mix_undo' for c in win.calls)
    teardown(app)


def test_shift_backspace_resets_pad_through_handle():
    """Chemin complet : KeyManager.handle → remise du pad (Phase 8 étape 19c1)."""
    app, win, km = make_km()
    win._cur_row = 1
    v = win._player.voice_manager.get_voice(1)
    v.volume, v.pan = 40, 30
    ev = FakeEvent(key=wx.WXK_BACK, shift=True)
    km.handle(ev)
    calls = win._player.voice_manager.calls
    assert ('set_volume', 1, 100) in calls and ('set_pan', 1, 0) in calls
    assert ('_add_mix_undo', "Volume et pan pad 2 : 100 / 0", None) in win.calls
    assert not ev.skipped
    teardown(app)


# ---------------------------------------------------------------------------
# Groupe Ctrl
# ---------------------------------------------------------------------------

def test_ctrl_w_saves_pattern():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('W'), ctrl=True))
    assert '_save_pattern' in win.calls
    teardown(app)
    print("  Ctrl+W → _save_pattern() : OK")

def test_ctrl_shift_w_saves_pattern_as():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('W'), ctrl=True, shift=True))
    assert '_save_pattern_as' in win.calls
    teardown(app)
    print("  Ctrl+Shift+W → _save_pattern_as() : OK")

def test_ctrl_d_deletes_to_clipboard():
    from pattern import TapeEvent, ETYPE_PATCH
    app, win, km = make_km()
    pat = win._player._pattern
    pat._tape = [[TapeEvent(ETYPE_PATCH, dur=100, payload={"note": 60, "vel": 90}, time=3)]] + \
        [[] for _ in range(pat.NUM_TRACKS - 1)]
    km.handle(FakeEvent(key=ord('D'), ctrl=True))
    assert pat._tape[0] == []                       # plage = tout le pattern (28c1)
    assert '_refresh_grid' in win.calls
    assert win._track_editor.has_clipboard()
    teardown(app)
    print("  Ctrl+D → presse-papier + piste effacée + _refresh_grid() : OK")

def test_shift_delete_resets_pattern():
    app, win, km = make_km()
    km.handle(FakeEvent(key=wx.WXK_DELETE, shift=True))
    assert 'reset_pattern' in win._player._pattern.calls
    assert '_refresh_grid' in win.calls
    assert ('_add_undo', "Vider le pattern") in win.calls      # Phase 9 étape 3b1 (E7)
    teardown(app)
    print("  Shift+Suppr → reset_pattern() + _refresh_grid() : OK")

def test_ctrl_p_and_shift_p_are_free():
    """Phase 9 étape 3b1 (§ 3a E8) : pattern de démonstration et pattern
    aléatoire retirés ; Shift+P ne retombe pas sur Lecture (P seul)."""
    app, win, km = make_km()
    for ctrl, shift in ((True, False), (False, True)):
        ev = FakeEvent(key=ord('P'), ctrl=ctrl, shift=shift)
        km.handle(ev)
        assert ev.skipped
    assert win._player._pattern.calls == [] and win._player.calls == []
    assert not win._player.playing
    km.handle(FakeEvent(key=ord('P')))                  # P seul : lecture
    assert win._player.playing
    teardown(app)

def test_ctrl_h_doubles_pattern():
    """Ctrl+H (Ctrl+F avant la Phase 9 étape 11d1, § 11a E9)."""
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('H'), ctrl=True))
    assert 'double_pattern' in win._player.calls
    teardown(app)
    print("  Ctrl+H → double_pattern() : OK")

def test_ctrl_e_applies_quant():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('E'), ctrl=True))
    assert '_apply_quant' in win.calls
    teardown(app)
    print("  Ctrl+E → _apply_quant() : OK")

def test_ctrl_shift_e_opens_insert_event_dialog():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('E'), ctrl=True, shift=True))
    assert '_insert_event_dialog' in win.calls      # 26b4
    teardown(app)
    print("  Ctrl+Shift+E → _insert_event_dialog() : OK")

def test_ctrl_1_sets_pad_mode():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('1'), ctrl=True))
    assert ('_set_input_mode', 'pad') in win.calls
    teardown(app)
    print("  Ctrl+1 → _set_input_mode('pad') : OK")

def test_ctrl_2_sets_keyboard_mode():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('2'), ctrl=True))
    assert ('_set_input_mode', 'keyboard') in win.calls
    teardown(app)
    print("  Ctrl+2 → _set_input_mode('keyboard') : OK")

def test_ctrl_shift_q_opens_quantize_dialog():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('Q'), ctrl=True, shift=True))
    assert '_quantize_pattern_dialog' in win.calls
    teardown(app)
    print("  Ctrl+Shift+Q → _quantize_pattern_dialog() : OK")

def test_ctrl_t_assigns_track_slot():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('T'), ctrl=True))
    assert '_assign_track_slot' in win.calls
    teardown(app)
    print("  Ctrl+T → _assign_track_slot() : OK")

def test_ctrl_shift_t_opens_add_tracks():
    """Phase 9 étape 15d1 (§ 15a D10) : Ctrl+Shift+T = Ajout de pistes ;
    les Propriétés de la piste ne sont plus sur ce raccourci."""
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('T'), ctrl=True, shift=True))
    assert '_add_tracks_dialog' in win.calls
    assert '_track_properties_dialog' not in win.calls
    teardown(app)
    print("  Ctrl+Shift+T → _add_tracks_dialog() : OK")

def test_ctrl_r_starts_count_in():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('R'), ctrl=True))
    assert 'record_pattern_with_count_in' in win._player.calls
    assert ('_take_begin', 'Enregistrement piste 1', False) in win.calls
    teardown(app)
    print("  Ctrl+R → record_pattern_with_count_in() : OK")


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------

def test_tab_calls_on_tab_order():
    app, win, km = make_km()
    km.handle(FakeEvent(key=wx.WXK_TAB))
    assert ('_on_tab_order', False) in win.calls
    teardown(app)
    print("  Tab → _on_tab_order(False) : OK")

def test_shift_tab_calls_on_tab_order_shift():
    app, win, km = make_km()
    km.handle(FakeEvent(key=wx.WXK_TAB, shift=True))
    assert ('_on_tab_order', True) in win.calls
    teardown(app)
    print("  Shift+Tab → _on_tab_order(True) : OK")

def test_up_arrow_moves_grid():
    app, win, km = make_km()
    km.handle(FakeEvent(key=wx.WXK_UP))
    assert ('_move', -1, 0) in win.calls
    teardown(app)
    print("  ↑ → _move(-1, 0) : OK")

def test_down_arrow_moves_grid():
    app, win, km = make_km()
    km.handle(FakeEvent(key=wx.WXK_DOWN))
    assert ('_move', 1, 0) in win.calls
    teardown(app)
    print("  ↓ → _move(1, 0) : OK")

def test_left_arrow_moves_grid():
    app, win, km = make_km()
    km.handle(FakeEvent(key=wx.WXK_LEFT))
    assert ('_move', 0, -1) in win.calls
    teardown(app)
    print("  ← → _move(0, -1) : OK")

def test_right_arrow_moves_grid():
    app, win, km = make_km()
    km.handle(FakeEvent(key=wx.WXK_RIGHT))
    assert ('_move', 0, 1) in win.calls
    teardown(app)
    print("  → → _move(0, 1) : OK")

def test_enter_checks_false_cell():
    app, win, km = make_km()
    win._cur_row = 0;  win._cur_col = 0
    win._cells[0][0].value = False
    km.handle(FakeEvent(key=wx.WXK_RETURN))
    assert ('_set_cell', 0, 0, True) in win.calls
    teardown(app)
    print("  Entrée sur cellule False → _set_cell(0,0,True) : OK")

def test_shift_enter_unchecks_cell():
    app, win, km = make_km()
    win._cur_row = 1;  win._cur_col = 2
    km.handle(FakeEvent(key=wx.WXK_RETURN, shift=True))
    assert ('_set_cell', 1, 2, False) in win.calls
    teardown(app)
    print("  Shift+Entrée → _set_cell(row, col, False) : OK")


# ---------------------------------------------------------------------------
# Pavé numérique
# ---------------------------------------------------------------------------

def test_numpad0_stops_all():
    app, win, km = make_km()
    km.handle(FakeEvent(key=wx.WXK_NUMPAD0))
    assert 'stop_all' in win._player.calls
    teardown(app)
    print("  NumPad0 → stop_all() : OK")

def test_numpad_add_increments_shift_pad():
    app, win, km = make_km()
    win._shift_pad = 0
    km.handle(FakeEvent(key=wx.WXK_NUMPAD_ADD))
    assert win._shift_pad == 8
    teardown(app)
    print("  NumPad+ → _shift_pad 0→8 : OK")

def test_numpad_subtract_decrements_shift_pad():
    app, win, km = make_km()
    win._shift_pad = 8
    km.handle(FakeEvent(key=wx.WXK_NUMPAD_SUBTRACT))
    assert win._shift_pad == 0
    teardown(app)
    print("  NumPad- → _shift_pad 8→0 : OK")

def test_numpad_add_clamps_at_8():
    app, win, km = make_km()
    win._shift_pad = 8
    km.handle(FakeEvent(key=wx.WXK_NUMPAD_ADD))
    assert win._shift_pad == 8   # min(8, 8+8) = 8
    teardown(app)
    print("  NumPad+ bloqué à 8 (déjà au max) : OK")

def test_numpad_subtract_clamps_at_0():
    app, win, km = make_km()
    win._shift_pad = 0
    km.handle(FakeEvent(key=wx.WXK_NUMPAD_SUBTRACT))
    assert win._shift_pad == 0   # max(0, 0-8) = 0
    teardown(app)
    print("  NumPad- bloqué à 0 (déjà au min) : OK")


# ---------------------------------------------------------------------------
# Touches caractères
# ---------------------------------------------------------------------------

def test_space_plays_pattern():
    app, win, km = make_km()
    win._player.playing = False
    km.handle(FakeEvent(key=wx.WXK_SPACE))
    assert 'play_pattern' in win._player.calls
    teardown(app)
    print("  Space → play_pattern() (si stoppé) : OK")

def test_space_stops_playing_pattern():
    app, win, km = make_km()
    win._player.playing = True
    km.handle(FakeEvent(key=wx.WXK_SPACE))
    assert 'pause_pattern' in win._player.calls
    teardown(app)
    print("  Space → pause_pattern() (si en lecture) : OK")

def test_p_plays_pattern():
    app, win, km = make_km()
    win._player.playing = False
    km.handle(FakeEvent(key=ord('P')))
    assert 'play_pattern' in win._player.calls
    teardown(app)
    print("  P → play_pattern() : OK")

def test_v_stops_all():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('V')))
    assert 'stop_all' in win._player.calls
    teardown(app)
    print("  V → stop_all() : OK")

def test_r_starts_recording():
    app, win, km = make_km()
    win._player.recording = False
    km.handle(FakeEvent(key=ord('R')))
    assert 'record_pattern' in win._player.calls
    assert ('_take_begin', 'Enregistrement piste 1', False) in win.calls
    teardown(app)
    print("  R → record_pattern() (si non en rec) : OK")

def test_r_stops_recording():
    app, win, km = make_km()
    win._player.recording = True
    km.handle(FakeEvent(key=ord('R')))
    assert 'stop_record' in win._player.calls
    assert not any(c[0] == '_take_begin' for c in win.calls if isinstance(c, tuple))
    teardown(app)
    print("  R → stop_record() (si en rec) : OK")

def test_shift_r_starts_replace_recording():
    app, win, km = make_km()
    win._player.replace_recording = False
    km.handle(FakeEvent(key=ord('R'), shift=True))
    assert 'start_replace_recording' in win._player.calls
    assert ('_take_begin', 'Remplacement piste 1', False) in win.calls
    teardown(app)
    print("  Shift+R → start_replace_recording() : OK")

def test_shift_r_stops_replace_recording():
    app, win, km = make_km()
    win._player.replace_recording = True
    km.handle(FakeEvent(key=ord('R'), shift=True))
    assert 'stop_record' in win._player.calls
    assert not any(c[0] == '_take_begin' for c in win.calls if isinstance(c, tuple))
    teardown(app)
    print("  Shift+R (actif) → stop_record() : OK")

def test_q_enables_note_repeat():
    app, win, km = make_km()
    win._note_repeat = False
    km.handle(FakeEvent(key=ord('Q')))
    assert win._note_repeat is True
    teardown(app)
    print("  Q → _note_repeat = True : OK")

def test_q_disables_note_repeat():
    app, win, km = make_km()
    win._note_repeat = True
    km.handle(FakeEvent(key=ord('Q')))
    assert win._note_repeat is False
    assert 'stop_note_repeat' in win._player.calls
    teardown(app)
    print("  Q (NR actif) → _note_repeat = False + stop_note_repeat() : OK")

def test_c_plays_click():
    app, win, km = make_km()
    win._player.clicking = False
    km.handle(FakeEvent(key=ord('C')))
    assert 'play_click' in win._player.calls
    teardown(app)
    print("  C → play_click() : OK")

def test_c_stops_click():
    app, win, km = make_km()
    win._player.clicking = True
    km.handle(FakeEvent(key=ord('C')))
    assert 'stop_click' in win._player.calls
    teardown(app)
    print("  C (clicking) → stop_click() : OK")

def test_e_toggles_erase():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('E')))
    assert 'toggle_erase' in win._player.calls
    assert ('_take_begin', 'Erase piste 1', False) in win.calls
    teardown(app)
    print("  E → toggle_erase() + ouverture de prise : OK")

def test_e_turning_erase_off_opens_no_take():
    app, win, km = make_km()
    win._player.erasing = True
    km.handle(FakeEvent(key=ord('E')))
    assert win._player.erasing is False
    assert not any(c[0] == '_take_begin' for c in win.calls if isinstance(c, tuple))
    teardown(app)
    print("  E (Erase actif) → désactive sans ouvrir de prise : OK")

def test_x_toggles_pad_mute():
    app, win, km = make_km()
    win._cur_row = 3
    km.handle(FakeEvent(key=ord('X')))
    assert ('toggle_mute', 3) in win._player.voice_manager.calls
    assert ('_add_mix_undo', "Mute pad 4", None) in win.calls
    teardown(app)
    print("  X → toggle_mute(cur_row) : OK")

def test_s_toggles_pad_solo():
    app, win, km = make_km()
    win._cur_row = 2
    km.handle(FakeEvent(key=ord('S')))
    assert ('toggle_solo', 2) in win._player.voice_manager.calls
    assert ('_add_mix_undo', "Solo pad 3", None) in win.calls
    teardown(app)
    print("  S → toggle_solo(cur_row) : OK")

def test_shift_x_unmutes_all_pads():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('X'), shift=True))
    assert ('set_mute_all', False) in win._player.voice_manager.calls
    assert ('_add_mix_undo', "Démuter tous les pads", None) in win.calls
    teardown(app)
    print("  Shift+X → voice_manager.set_mute_all(False) : OK")

def test_shift_s_unsolos_all_pads():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('S'), shift=True))
    assert ('set_solo_all', False) in win._player.voice_manager.calls
    assert ('_add_mix_undo', "Désolo tous les pads", None) in win.calls
    teardown(app)
    print("  Shift+S → voice_manager.set_solo_all(False) : OK")

def test_shift_h_halves_pattern():
    """Shift+H (Shift+F avant la Phase 9 étape 11d1, § 11a E9)."""
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('H'), shift=True))
    assert 'halve_pattern' in win._player.calls
    teardown(app)
    print("  Shift+H → halve_pattern() : OK")

def test_ctrl_q_quantizes_from_grid():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('Q'), ctrl=True))
    assert '_quantize_from_grid' in win.calls
    teardown(app)
    print("  Ctrl+Q → _quantize_from_grid() : OK")

def test_shift_q_quantizes_with_last_params():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('Q'), shift=True))
    assert '_quantize_with_last_params' in win.calls
    teardown(app)
    print("  Shift+Q → _quantize_with_last_params() : OK")

def test_shift_e_unchecks_whole_row():
    app, win, km = make_km()
    win._cur_row = 0
    km.handle(FakeEvent(key=ord('E'), shift=True))
    assert all(('_set_cell', 0, c, False) in win.calls for c in range(win.COLS))
    teardown(app)
    print("  Shift+E → _set_cell(row, c, False) pour toutes les colonnes : OK")

def test_bpm_increase_via_key5():
    app, win, km = make_km()
    win._player.bpm = 120
    km.handle(FakeEvent(key=ord('5')))   # '5' AZERTY = '(' position US
    assert ('set_tempo_scaled', 125) in win._player.calls     # 19d3, R2
    assert ('_add_mix_undo', "BPM: 125", ("tempo",)) in win.calls   # Undo (4c8)
    teardown(app)
    print("  Touche '5' → tous les tempos à +5 depuis le tempo affiché : OK")

def test_volume_decrease_via_key6():
    app, win, km = make_km()
    win._player.volume = 75
    km.handle(FakeEvent(key=ord('6')))   # '6' AZERTY = '-' position US
    assert ('set_volume', 74) in win._player.calls
    assert ('_add_mix_undo', "Volume global: 74", ("master_volume",)) in win.calls
    teardown(app)
    print("  Touche '6' → set_volume(vol-1) : OK")

def test_shift_p_does_not_play():
    # Shift+P génère un pattern aléatoire, ne doit pas déclencher play/stop
    app, win, km = make_km()
    win._player.playing = False
    km.handle(FakeEvent(key=ord('P'), shift=True))
    assert 'play_pattern' not in win._player.calls
    assert 'stop_pattern' not in win._player.calls
    teardown(app)
    print("  Shift+P ne déclenche pas play/stop : OK")

def test_ctrl_w_does_not_save_project():
    # Ctrl+W → save_pattern, PAS save_project
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('W'), ctrl=True))
    assert '_save_project' not in win.calls
    assert '_save_pattern' in win.calls
    teardown(app)
    print("  Ctrl+W → _save_pattern() et non _save_project() : OK")

def test_ctrl_n_creates_new_project():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('N'), ctrl=True))
    assert '_new_project' in win.calls
    teardown(app)
    print("  Ctrl+N → _new_project() : OK")

def test_ctrl_o_opens_project():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('O'), ctrl=True))
    assert '_open_project' in win.calls
    teardown(app)
    print("  Ctrl+O → _open_project() : OK")

def test_ctrl_s_saves_project():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('S'), ctrl=True))
    assert '_save_project' in win.calls
    teardown(app)
    print("  Ctrl+S → _save_project() : OK")

def test_ctrl_shift_s_saves_project_as():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('S'), ctrl=True, shift=True))
    assert '_save_project_as' in win.calls
    teardown(app)
    print("  Ctrl+Shift+S → _save_project_as() : OK")


# ---------------------------------------------------------------------------
# Shift+D — effacer la piste courante
# ---------------------------------------------------------------------------

def test_shift_d_clears_current_track():
    app, win, km = make_km()
    win._player._cur_track = 0
    km.handle(FakeEvent(key=ord('D'), shift=True))
    assert ('clear_track', 0) in win._player._pattern.calls
    assert '_refresh_grid' in win.calls
    teardown(app)
    print("  Shift+D → clear_track(0) + _refresh_grid() : OK")

def test_shift_d_clears_correct_track():
    app, win, km = make_km()
    win._player._cur_track = 3
    km.handle(FakeEvent(key=ord('D'), shift=True))
    assert ('clear_track', 3) in win._player._pattern.calls
    teardown(app)
    print("  Shift+D piste 3 → clear_track(3) : OK")

def test_shift_d_does_not_reset_full_pattern():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('D'), shift=True))
    assert 'reset_pattern' not in win._player._pattern.calls
    teardown(app)
    print("  Shift+D n'appelle pas reset_pattern() : OK")




# ---------------------------------------------------------------------------
# Enter sur la grille — joue aussi la ligne
# ---------------------------------------------------------------------------

def test_enter_on_grid_plays_row():
    app, win, km = make_km()
    win._cur_row = 3; win._cur_col = 0
    km.handle(FakeEvent(key=wx.WXK_RETURN))
    # instrument de la piste, pas le jeu direct (Phase 9 étape 5b3)
    assert ('_play_grid_row', 3) in win.calls and ('_play', 3) not in win.calls
    teardown(app)

def test_shift_enter_on_grid_plays_row():
    app, win, km = make_km()
    win._cur_row = 5; win._cur_col = 2
    km.handle(FakeEvent(key=wx.WXK_RETURN, shift=True))
    assert ('_play_grid_row', 5) in win.calls                    # 5b3
    teardown(app)


# ---------------------------------------------------------------------------
# Enter sur les ListBox — branche pass (GTK gère via DCLICK)
# ---------------------------------------------------------------------------

def test_enter_on_track_list_no_set_cell():
    app, win, km = make_km()
    with patch('wx.Window.FindFocus', return_value=win._track_list):
        km.handle(FakeEvent(key=wx.WXK_RETURN))
    assert not any(isinstance(c, tuple) and c[0] == '_set_cell' for c in win.calls)
    assert not any(isinstance(c, tuple) and c[0] == '_play'     for c in win.calls)
    teardown(app)
    print("  Entrée sur track_list → pas de _set_cell ni _play (GTK gère) : OK")

def test_enter_on_slot_choice_no_set_cell():
    app, win, km = make_km()
    with patch('wx.Window.FindFocus', return_value=win._slot_choice):
        km.handle(FakeEvent(key=wx.WXK_RETURN))
    assert not any(isinstance(c, tuple) and c[0] == '_set_cell' for c in win.calls)
    teardown(app)
    print("  Entrée sur slot_choice → pas de _set_cell (GTK gère) : OK")

def test_midi_port_list_removed():
    # liste « MIDI: » de la fenêtre principale retirée (Phase 8 étape 11f1) :
    # le KeyManager ne la cherche plus
    app, win, km = make_km()
    assert not hasattr(win, "_midi_port_list")
    km.handle(FakeEvent(key=wx.WXK_RETURN))
    teardown(app)


# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Prise audio sur une piste audio, Espace pendant l'enregistrement (Phase 8
# étape 14f1)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("key, shift, ctrl, call, title", [
    (ord('R'), False, False, 'record_pattern', 'Enregistrement piste 1'),
    (ord('R'), True, False, 'start_replace_recording', 'Remplacement piste 1'),
    (ord('R'), False, True, 'record_pattern_with_count_in', 'Enregistrement piste 1'),
])
def test_rec_on_an_audio_track_prepares_the_take_first(key, shift, ctrl, call, title):
    app, win, km = make_km()
    win.audio_track = True
    km.handle(FakeEvent(key=key, shift=shift, ctrl=ctrl))
    assert call in win._player.calls
    i_prep = win.calls.index(('_audio_rec_prepare', False))
    i_take = win.calls.index(('_take_begin', title, False))
    assert i_prep < i_take                          # prise ouverte avant l'Undo
    assert win.audio_replace is shift               # Shift+R : Remplacer (14g2)
    if not ctrl:
        assert ('_show_status', ("Replace Rec: " if shift else "Rec: ") + win._audio_rec_note) in win.calls
    teardown(app)


@pytest.mark.parametrize("key, shift, ctrl", [
    (ord('R'), False, False), (ord('R'), True, False), (ord('R'), False, True)])
def test_rec_refused_when_the_take_cannot_open(key, shift, ctrl):
    app, win, km = make_km()
    win.audio_track = True
    win.audio_prepare_ok = False                    # Annuler au nom du projet, entrée refusée
    km.handle(FakeEvent(key=key, shift=shift, ctrl=ctrl))
    assert not {'record_pattern', 'start_replace_recording',
                'record_pattern_with_count_in'} & set(win._player.calls)
    assert not any(isinstance(c, tuple) and c[0] == '_take_begin' for c in win.calls)
    teardown(app)


def test_rec_on_a_midi_track_does_not_prepare_an_audio_take():
    app, win, km = make_km()
    km.handle(FakeEvent(key=ord('R')))
    assert 'record_pattern' in win._player.calls
    assert not any(isinstance(c, tuple) and c[0] == '_audio_rec_prepare' for c in win.calls)
    teardown(app)


def test_space_while_recording_stops_the_recording_then_pauses():
    app, win, km = make_km()
    win._player.playing = win._player.recording = True
    km.handle(FakeEvent(key=wx.WXK_SPACE))
    calls = win._player.calls
    assert calls.index('stop_record') < calls.index('pause_pattern')
    assert not win._player.recording and not win._player.playing
    teardown(app)


def test_space_during_the_count_in_cancels_everything():
    app, win, km = make_km()
    win._player._count_in = 1                      # décompte : la lecture ne tourne pas encore
    km.handle(FakeEvent(key=wx.WXK_SPACE))
    assert 'stop_record' in win._player.calls and 'stop_all' in win._player.calls
    assert 'play_pattern' not in win._player.calls
    assert ('_show_status', "Rec: Off (décompte annulé)") in win.calls
    teardown(app)


def test_space_without_recording_still_toggles_play():
    app, win, km = make_km()
    km.handle(FakeEvent(key=wx.WXK_SPACE))
    assert win._player.calls == ['play_pattern']
    teardown(app)

if __name__ == "__main__":
    print("=== test_key_manager ===")
    # F1 / touche inconnue
    test_f1_shows_keyboard_help()
    test_unknown_key_skips_event()
    # Alt
    test_alt_x_opens_explorer()
    test_alt_up_increments_pad_volume()
    test_alt_down_decrements_pad_volume()
    test_alt_left_decrements_pad_pan()
    test_alt_right_increments_pad_pan()
    test_alt_0_resets_pad_pan()
    # Ctrl
    test_ctrl_w_saves_pattern()
    test_ctrl_shift_w_saves_pattern_as()
    test_ctrl_d_deletes_to_clipboard()
    test_shift_delete_resets_pattern()
    test_ctrl_p_loads_demo_pattern()
    test_ctrl_f_doubles_pattern()
    test_ctrl_e_applies_quant()
    test_ctrl_shift_e_opens_insert_event_dialog()
    test_ctrl_1_sets_pad_mode()
    test_ctrl_2_sets_keyboard_mode()
    test_ctrl_shift_q_opens_quantize_dialog()
    test_ctrl_q_quantizes_from_grid()
    test_ctrl_t_assigns_track_slot()
    test_ctrl_shift_t_opens_track_properties()
    test_ctrl_r_starts_count_in()
    # Navigation
    test_tab_calls_on_tab_order()
    test_shift_tab_calls_on_tab_order_shift()
    test_up_arrow_moves_grid()
    test_down_arrow_moves_grid()
    test_left_arrow_moves_grid()
    test_right_arrow_moves_grid()
    test_enter_checks_false_cell()
    test_shift_enter_unchecks_cell()
    # NumPad
    test_numpad0_stops_all()
    test_numpad_add_increments_shift_pad()
    test_numpad_subtract_decrements_shift_pad()
    test_numpad_add_clamps_at_8()
    test_numpad_subtract_clamps_at_0()
    # Touches caractères
    test_space_plays_pattern()
    test_space_stops_playing_pattern()
    test_p_plays_pattern()
    test_v_stops_all()
    test_r_starts_recording()
    test_r_stops_recording()
    test_shift_r_starts_replace_recording()
    test_shift_r_stops_replace_recording()
    test_q_enables_note_repeat()
    test_q_disables_note_repeat()
    test_c_plays_click()
    test_c_stops_click()
    test_e_toggles_erase()
    test_x_toggles_pad_mute()
    test_s_toggles_pad_solo()
    test_shift_x_unmutes_all_pads()
    test_shift_s_unsolos_all_pads()
    test_shift_f_halves_pattern()
    test_shift_q_quantizes_with_last_params()
    test_shift_e_unchecks_whole_row()
    test_bpm_increase_via_key5()
    test_volume_decrease_via_key6()
    test_shift_p_does_not_play()
    test_ctrl_w_does_not_save_project()
    test_ctrl_n_creates_new_project()
    test_ctrl_o_opens_project()
    test_ctrl_s_saves_project()
    test_ctrl_shift_s_saves_project_as()
    # Shift+D — effacer la piste courante
    test_shift_d_clears_current_track()
    test_shift_d_clears_correct_track()
    test_shift_d_does_not_reset_full_pattern()
    # Enter sur la grille — joue aussi la ligne
    test_enter_on_grid_plays_row()
    test_shift_enter_on_grid_plays_row()
    # Enter sur les ListBox — branche pass
    test_enter_on_track_list_no_set_cell()
    test_enter_on_slot_choice_no_set_cell()
    test_midi_port_list_removed()
    print("Tous les tests : OK")
