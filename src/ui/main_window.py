import os
import threading
import wx
from audio.sound_manager import SoundManager
from audio.sound_device_driver import SoundDeviceDriver, SdSound
from audio.mixer_buses import play_on_master        # bips sans effets (12d1)
from devices import audio_device as audio_devices
from audio import audio_takes, audio_beep
from player.drum_player import DrumPlayer
from pattern import Pattern
from rack import Rack, InstrumentType
from song import Song
from audio.synth_engine import midi_to_note_name, SCALE_NAMES, SCALE_LABELS
from track_router import TrackRouter
from app_config import AppConfig
from audio.engines.fluidsynth_engine import FluidSynthEngine, FluidSynthUnavailable
from audio.engines.sfizz_engine import SfzEngine, SfizzUnavailable
from audio import sound_cache
from ui.dialogs import (
    KeyboardHelpDialog,
    GenRowDialog,
    GotoDialog,
    QuantizeDialog,
    SavePatternDialog,
    SaveSongDialog,
    TrackPropertiesDialog,
    TrackSelectDialog,
    PatternPropertiesDialog,
    PadPropertiesDialog,
    ExplorerDialog,
    LoopSelectDialog,
    SaveConfirmDialog,
)
from ui.key_manager import KeyManager
from ui.midi_handler_window import MidiHandler
from ui.song_window import SongWindow
from ui.mw_patterns    import PatternMixin
from ui.mw_songs       import SongMixin
from ui.mw_project     import ProjectMixin
from ui.mw_tracks      import TrackMixin
from ui.mw_pads        import PadMixin
from ui.mw_midi_editor import MidiEditorMixin
from ui.mw_tempo       import TempoMixin
from ui.mw_devices     import DevicesMixin
from ui.mw_audio_rec   import AudioRecMixin
from ui.mw_audio_monitor import AudioMonitorMixin
from ui.mw_audio_process import AudioProcessMixin
from ui.mw_effects import EffectsMixin
from ui.mw_master import MasterTrackMixin
from ui.mw_add_tracks import TrackCountMixin
from ui.mw_freeze import TrackFreezeMixin
from ui.mw_record_options import RecordOptionsMixin
from ui import menu_bar
from ui.menu_bar import MenuBarMixin
from ui.mw_menu_actions import MainMenuActions
from ui.mw_limiters import LimitersMixin
from ui.mw_media import MediaInsertMixin
from ui.mw_insert_time import InsertTimeMixin
from ui.mw_insert_event import InsertEventMixin
from ui.mw_controller_series import ControllerSeriesMixin
from ui.mw_edit_range import EditRangeMixin
from ui.mw_ripple import RippleMixin
from midi.midi_manager import MidiManager
from track_editor import TrackEditor
from project_manager import ProjectManager
from undo_manager import UndoManager


class _LoadingDialog(wx.Dialog):
    """Fenêtre modale 'Chargement…' affichée pendant le préchargement des sons."""

    def __init__(self, parent, router):
        super().__init__(parent, title="GroovyboxIt",
                         style=wx.CAPTION | wx.STAY_ON_TOP)
        self._router = router
        label = wx.StaticText(self, label="Chargement, veuillez patienter…")
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.ALL | wx.ALIGN_CENTER, 24)
        self.SetSizer(sizer)
        self.Fit()
        self.Centre()
        self._timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self._on_tick, self._timer)
        self._timer.Start(100)

    def _on_tick(self, _event):
        if all(not t.is_alive() for t in self._router._load_threads):
            self._timer.Stop()
            self.EndModal(wx.ID_OK)


class MainWindow(PatternMixin, SongMixin, ProjectMixin, TrackMixin, PadMixin,
                 MidiEditorMixin, TempoMixin, DevicesMixin, AudioRecMixin,
                 AudioMonitorMixin, AudioProcessMixin, EffectsMixin, MasterTrackMixin, TrackCountMixin, TrackFreezeMixin, MediaInsertMixin, InsertTimeMixin, InsertEventMixin, ControllerSeriesMixin, EditRangeMixin, RippleMixin, RecordOptionsMixin, LimitersMixin, MainMenuActions, MenuBarMixin,
                 wx.Frame):
    ROWS = 16
    COLS = 16
    NR_BINARY  = [0, 1, 3, 5, 7, 9, 11, 13]
    NR_TERNARY = [2, 4, 6,  8, 10, 12]

    VEL_LEVEL_LABELS = [
        "Level_01 - Full Level",
        "Level_02 - 4 Levels",
        "Level_03 - 8 Levels",
        "Level_04 - 16 Levels",
        "Level_05 - No Level",
    ]
    _VEL_STEPS = [None, 32, 16, 8, None]

    def __init__(self, no_fluidsynth=False, no_sfizz=False):
        """no_fluidsynth / no_sfizz : options --no-fluidsynth et --no-sfizz
        de la ligne de commande (Phase 8 étape 7b1, docs/DESIGN.md § 7a2 Z7,
        Z14), qui priment sur les clés "fluidsynth" et "sfizz" de
        config.json."""
        super().__init__(None, title="GroovyboxIt")
        self._no_fluidsynth = no_fluidsynth
        self._no_sfizz      = no_sfizz
        self._engine_notes  = []    # messages de démarrage des moteurs (Z14)
        self._device_notes  = []    # périphériques introuvables ou refusés (11b1)
        self._cur_row = 0
        self._cur_col = 0
        self._cells = []
        self._shift_pad = 0
        self._autoplay  = True
        self._note_repeat      = False
        self._nr_active_key    = None
        self._nr_prev_key      = None
        self._nr_release_timer = None
        self._nr_rate_idx      = 7
        self._nr_ternary       = False
        self._nr_midi_note     = None
        self._kb_scale     = "chromatic"
        # Racines du clavier (Phase 8 étape 9b2) : do 2 (36), la note du pad 1
        # et de la touche la plus grave d'un contrôleur, comme pour un kit
        self._kb_play_root = self.KB_INPUT_BASE
        self._kb_root_midi = self.KB_INPUT_BASE
        self._input_mode       = "pad"
        # Mode d'office selon le slot joué (Phase 8 étape 9b1, § 9a K4, K5) :
        # dernière paire (slot, type) vue, et fin d'annonce en attente (K6)
        self._auto_mode_key    = None
        self._mode_note        = ""
        self._vel_level        = 4
        self._init_sound()
        self._synths_dir  = os.path.join(self._base_dir, "synths")
        cfg = self._cfg
        self._autoplay     = cfg.autoplay       # Préférences (Phase 8 étape 10f1)
        self._patches_dir  = cfg.patches_dir
        self._samples_dir  = cfg.samples_dir
        self._kits_dir     = cfg.kits_dir
        self._presets_dir  = cfg.presets_dir
        self._projects_dir = cfg.projects_dir
        self._exports_dir  = cfg.exports_dir
        self._soundfonts_dir = cfg.soundfonts_dir     # slot Banque (17h1, D7)
        self._gm_soundfont   = cfg.gm_soundfont
        sound_cache.init(cfg.sound_cache_dir)
        self._master_defaults = (cfg.master_volume, cfg.master_pan)   # 15d1 D3
        self._rack = Rack()
        self._rack.set_slot(0, InstrumentType.KIT, "TR-707",
                            {"kit": os.path.join(self._kits_dir, "tr_707.json")})
        self._rack.set_slot(1, InstrumentType.SYNTH, "Acoustic Guitar 1",
                            {"patch": os.path.join(self._patches_dir, "accoustic_guitar_1.json")})
        self._rack.set_slot(2, InstrumentType.SYNTH, "Piano 1",
                            {"patch": os.path.join(self._patches_dir, "piano_01.json")})
        self._rack.set_slot(3, InstrumentType.SYNTH, "Organ B3 Basic Fast",
                            {"patch": os.path.join(self._patches_dir, "organ_b3_basic_fast.json")})
        self._rack.set_slot(4, InstrumentType.KIT, "Kit GM",
                            {"kit": os.path.join(self._kits_dir, "gm.json")})
        self._cur_slot = 0
        self._exclusive = None      # Mute / Solo exclusif : None, "mute", "solo" (6d1)
        self._exclusive_saved = None  # (mutes, solos) d'avant le mode, rétablis en le quittant (6d2)
        self._router = TrackRouter(
            self._rack, self._synths_dir, self._snd,
            lambda msg: wx.CallAfter(self._show_status, msg),
            driver=self._audio_driver,
            bank_engine=self._bank_engine,                 # 17d1
            sfz_engine=self._sfz_engine, sfz_dir=self._sfz_dir,   # Phase 8 étape 7d1
            cur_track=lambda: self._player._cur_track,
        )
        self._player._on_play_start_cb  = self._router.chase      # 17f1, § 17e3 O4
        self._player._on_play_stop_cb   = self._on_play_stopped      # 18d3, § 18d2 P2 ; 19d1
        self._player._on_stopped_move_cb = self._update_bpm_display  # 19d1, § 19a1 T7
        self._player._on_tempo_cb = lambda bpm: wx.CallAfter(        # 19d3, § 19d2 R2
            self._bpm_ctrl.SetValue, int(round(bpm)))
        self._player._on_track_play_cb = self._router.on_play
        self._player._on_kit_tape_cb    = self._router.on_kit_tape
        self._player._on_patch_tape_cb  = self._router.on_patch_tape
        self._player._on_audio_clip_cb  = self._router.on_audio_clip      # 14d1
        self._player._clip_duration_cb  = self._router.clip_duration_secs
        self._player._on_seek_cb        = self._router.stop_audio_clips    # PageUp/Down… (14d1)
        self._player._on_bend_tape_cb   = self._router.on_bend_tape
        self._player._on_cc_tape_cb              = self._router.on_cc_tape
        self._player._on_program_change_tape_cb  = self._router.on_program_change_tape
        self._router.update_kb_notes(self._kb_scale, self._kb_play_root)
        self._pattern_list = [Pattern() for _ in range(99)]
        self._cur_pattern_idx = 0
        self._song_list = [Song(i) for i in range(Song.MAX_SONGS)]
        self._cur_song_idx = 0
        self._song_window         = None
        self._midi_editor_window  = None
        self._midi_editor_view_mode = 0   # dernier mode utilisé (0=notes piste, 1=tous)
        # Affichage > Afficher seulement la plage des limiteurs (Ctrl+H de
        # l'éditeur MIDI, Phase 9 étape 29e1, Y13) : gardé pour la session
        self._midi_editor_range_only = False
        self._pre_song_pattern_idx = 0
        self._player._pattern_list_ref     = self._pattern_list
        self._player._on_song_advance_cb   = lambda idx: wx.CallAfter(self._on_song_advance, idx)
        self._player._on_song_cross_nav_cb = self._on_song_cross_nav
        self._project_path     = self._resolve_project_path()
        self._undo             = UndoManager()   # avant tout accès à _project_modified (16d1)
        self._take             = None   # prise live ouverte (mw_project._take_begin)
        self._ripple_rec       = None   # suite mise de côté par une prise en Ripple (30e1)
        self._midi_handler = MidiHandler(self)
        self._midi = MidiManager(
            on_note_on        = lambda n, v, c:  wx.CallAfter(self._midi_handler.on_note_on, n, v, c),
            on_note_off       = lambda n, c:     wx.CallAfter(self._midi_handler.on_note_off, n, c),
            on_status         = lambda msg:      wx.CallAfter(self._show_status, msg),
            on_cc             = lambda cc, v, c: wx.CallAfter(self._midi_handler.on_cc, cc, v, c),
            on_pitch_bend     = lambda b, c:     wx.CallAfter(self._midi_handler.on_pitch_bend, b, c),
            on_program_change = lambda p, c:     wx.CallAfter(self._midi_handler.on_program_change, p, c),
        )
        # entrées et sorties MIDI cochées dans les Préférences (Phase 8 étape 11d1)
        self._midi_outs = {}
        _opened, notes = self._open_midi_devices()
        self._device_notes.extend(notes)
        # sortie MIDI externe des pistes : ports ouverts ci-dessus (12b1, T1)
        self._router.midi_out_lookup = lambda name: self._midi_outs.get(name)
        # clips audio : fichiers relatifs au dossier du .gvp (Phase 8 étape 14d1)
        self._router.audio_resolver = lambda rel: audio_takes.resolve(self._project_path, rel)
        # entrée MIDI de la piste courante : filtre du jeu en direct (12d1, T9)
        self._midi.port_filter = self._midi_port_accepted
        self._track_editor = TrackEditor()
        self._pattern_cache       = [None] * len(self._pattern_list)
        self._pattern_cache_dirty = set(range(len(self._pattern_list)))
        self._skip_next_track_select = False
        self._build_ui()
        self._apply_master(*self._master_defaults)   # appliqué au pilote dès le lancement (15a2)
        self._update_title()
        self._load_kit_slot(0)
        self._load_project()
        self._router.load_slot_preview(1)
        self._key_manager = KeyManager(self)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        menu_bar.install(self, menu_bar.MAIN)      # barre de menus (Phase 9 étape 1b1)
        self.Bind(wx.EVT_CLOSE, self._on_close)
        self.Centre()
        self._started = True        # avertissements suivants : boîte tout de suite (12b1)
        notes = self._device_notes + self._engine_notes
        if notes:                   # moteurs coupés ou absents (Phase 8 étape 7b1, Z14)
            wx.CallAfter(self._show_status, " ; ".join(notes))
        if self._device_notes:      # boîte bloquante, lue par Orca (11b1)
            wx.CallAfter(self._show_device_notes)

    def _show_device_notes(self, notes=None):
        """Périphériques introuvables ou refusés (Phase 8 étape 11b1, demande
        de l'utilisateur) : une boîte de message bloquante avec un bouton Ok
        et un bip, mieux vue par un lecteur d'écran que la barre d'état. Au
        démarrage (notes = _device_notes), et par Shift+F12 /
        Ctrl+Shift+F12 (11d1) : parent = la fenêtre active (éditeur MIDI,
        fenêtre Songs), pour que le focus y revienne."""
        notes = self._device_notes if notes is None else notes
        n = len(notes)
        title = "Périphérique introuvable" if n == 1 else f"{n} périphériques introuvables"
        focus = wx.Window.FindFocus()
        parent = wx.GetTopLevelParent(focus) if focus is not None else None
        dlg = wx.MessageDialog(parent or self, "\n".join(notes), title,
                               wx.OK | wx.ICON_WARNING)
        self._alert_beep()
        try:
            dlg.ShowModal()
        finally:
            dlg.Destroy()

    def _beep(self, notes):
        """Bip audio_beep (onde carrée) joué par le pilote audio de l'appli (sortie ouverte,
        quelle qu'elle soit) : wx.Bell() dépend du bureau et reste souvent
        muet. Rien si le pilote manque ; wx.Bell() si le pilote refuse."""
        driver = getattr(self, "_audio_driver", None)
        if driver is None:
            return
        try:
            audio_beep.play(notes, driver.samplerate,
                            player=lambda data, sr: play_on_master(driver, SdSound(data, sr)))
        except Exception:
            wx.Bell()

    def _alert_beep(self):
        """Bip des alertes et des questions (Phase 8 étape 20b1, B0 : montant)."""
        self._beep(audio_beep.ALERT)

    def _confirm_beep(self):
        """Bip de confirmation (départ du test de l'entrée ; B0 : descendant)."""
        self._beep(audio_beep.CONFIRM)

    def wait_loaded(self):
        """Affiche 'Chargement…' et bloque jusqu'à ce que tous les sons soient prêts."""
        if any(t.is_alive() for t in self._router._load_threads):
            dlg = _LoadingDialog(self, self._router)
            dlg.ShowModal()
            dlg.Destroy()
        self._router.wait_loaded()

    def _init_sound(self):
        ui_dir = os.path.dirname(os.path.abspath(__file__))
        self._base_dir = os.path.dirname(os.path.dirname(ui_dir))
        base_dir = self._base_dir
        cfg = AppConfig(base_dir)
        self._cfg = cfg       # config + préférences (Phase 8 étape 10b1)
        media_dir = cfg.media_dir
        media_lst = [os.path.join(media_dir, f"{i}.wav") for i in range(1, 17)]
        # limiteur du mix à l'écoute (Phase 8 étape 8c1, L3) ; sortie
        # principale des Préférences (Phase 8 étape 11b1, H2, H16)
        self._audio_driver = self._open_audio_driver(cfg)
        self._init_bank_engine(cfg)
        self._init_sfz_engine(cfg)
        self._snd = SoundManager(media_lst, cfg.click1_file, cfg.click2_file,
                                 driver=self._audio_driver)
        self._player = DrumPlayer(self._snd)
        self._player._on_recorded_cb = lambda pad, bar, step: wx.CallAfter(
            self._on_nr_recorded, pad, bar, step
        )
        self._player._on_replaced_cb = lambda pad, bar, step: wx.CallAfter(
            self._on_note_replaced, pad, bar, step
        )
        self._player._on_count_in_done_cb = lambda: wx.CallAfter(self._on_count_in_done)
        self._init_audio_rec()                        # prise audio (Phase 8 étape 14f1)
        self._init_master_track()                     # piste Master (Phase 9 étape 14f1)
        self._init_effects()                          # effets en temps réel (Phase 9 étape 11d1)
        self._init_audio_monitor()                    # monitoring de l'entrée (20d1)
        self._init_track_count()                      # ajout de pistes (Phase 9 étape 15d1)
        self._player._on_mpc_overdub_cb = lambda: wx.CallAfter(self._on_mpc_overdub)   # 16d1

    def _open_audio_driver(self, cfg):
        """Pilote audio sur la sortie principale (11b1) : le périphérique
        enregistré s'il est là, sinon le défaut (annoncé au démarrage) ; un
        périphérique refusé par PortAudio → le défaut, annoncé aussi."""
        hostapi = cfg.audio_hostapi or audio_devices.default_hostapi()
        device, note = audio_devices.resolve_output(cfg.audio_main_output, hostapi)
        if note:
            self._device_notes.append(note)
        try:
            return SoundDeviceDriver(limiter=cfg.live_limiter_enabled, device=device)
        except Exception as e:                      # PortAudioError, ValueError
            if device is None:
                raise
            self._device_notes.append(f"Sortie audio refusée : {cfg.audio_main_output} ({e}). "
                                      f"Sortie par défaut utilisée.")
            return SoundDeviceDriver(limiter=cfg.live_limiter_enabled)

    def _init_bank_engine(self, cfg):
        """Moteur de banque FluidSynth branché au pilote audio (Phase 7
        étape 17b1) ; None s'il est coupé (--no-fluidsynth, clé "fluidsynth"
        de config.json, Phase 8 étape 7b1) ou si libfluidsynth est absente —
        les slots Banque restent alors muets."""
        self._bank_engine = None
        if self._no_fluidsynth or not cfg.fluidsynth_enabled:
            src = "--no-fluidsynth" if self._no_fluidsynth else "config.json"
            self._engine_notes.append(f"FluidSynth désactivé ({src}) : slots Banque muets")
            return
        try:
            self._bank_engine = FluidSynthEngine(
                samplerate=self._audio_driver.samplerate,
                bank_select=cfg.midi_bank_select,
                gain=cfg.fluidsynth_gain)
        except FluidSynthUnavailable:
            self._engine_notes.append("libfluidsynth introuvable : slots Banque muets")
            return
        # sortie par canal : chaque canal au bus de sa piste (Phase 9 étape 12d1)
        self._audio_driver.add_channel_source(self._bank_engine.render)

    def _init_sfz_engine(self, cfg):
        """Moteur sfizz des slots Synth SFZ branché au pilote audio (Phase 8
        étape 7b1, docs/DESIGN.md § 7a2 Z8, Z14) ; None s'il est coupé
        (--no-sfizz, clé "sfizz" de config.json) ou si libsfizz est absente
        — les slots Synth SFZ restent alors muets."""
        self._sfz_engine = None
        self._sfz_dir    = cfg.sfz_dir
        if self._no_sfizz or not cfg.sfizz_enabled:
            src = "--no-sfizz" if self._no_sfizz else "config.json"
            self._engine_notes.append(f"sfizz désactivé ({src}) : slots Synth SFZ muets")
            return
        try:
            self._sfz_engine = SfzEngine(
                samplerate=self._audio_driver.samplerate,
                gain=cfg.sfizz_gain,
                status_cb=lambda msg: wx.CallAfter(self._show_status, msg))
        except SfizzUnavailable:
            self._engine_notes.append("libsfizz introuvable : slots Synth SFZ muets")
            return
        self._audio_driver.add_channel_source(self._sfz_engine.render)   # 12d1

    def _build_ui(self):
        panel = wx.Panel(self)

        self._status_ctrl = wx.ListBox(
            panel,
            choices=["ShiftPad: 1/8"],
            style=wx.LB_SINGLE,
        )

        bpm_label = wx.StaticText(panel, label="BPM:")
        self._bpm_ctrl = wx.SpinCtrl(panel, min=1, max=600, initial=self._player.bpm, size=(80, -1))
        self._bpm_ctrl.Bind(wx.EVT_SPINCTRL, self._on_bpm_spin)

        vol_label = wx.StaticText(panel, label="Vol:")
        self._volume_ctrl = wx.SpinCtrl(panel, min=0, max=self.MASTER_VOLUME_MAX,
                                        initial=self._player.volume, size=(70, -1))
        self._volume_ctrl.Bind(wx.EVT_SPINCTRL, self._on_volume_spin)

        pan_label = wx.StaticText(panel, label="Pan:")
        self._pan_ctrl = wx.SpinCtrl(panel, min=-100, max=100, initial=self._player.pan, size=(70, -1))
        self._pan_ctrl.Bind(wx.EVT_SPINCTRL, self._on_pan_spin)

        quant_label = wx.StaticText(panel, label="Quant:")
        self._quant_list = wx.ListBox(
            panel,
            choices=Pattern.QUANT_LABELS,
            style=wx.LB_SINGLE,
        )
        self._quant_list.SetSelection(self._player.quant_idx)
        self._quant_list.Bind(wx.EVT_LISTBOX,        self._on_quant_select)
        self._quant_list.Bind(wx.EVT_LISTBOX_DCLICK, self._on_listbox_play_activate)

        pattern_label = wx.StaticText(panel, label="Pat:")
        self._pattern_listbox = wx.ListBox(
            panel,
            choices=[self._pattern_label(i) for i in range(99)],
            style=wx.LB_SINGLE,
        )
        self._pattern_listbox.SetSelection(0)
        self._pattern_listbox.Bind(wx.EVT_LISTBOX,        self._on_pattern_select)
        self._pattern_listbox.Bind(wx.EVT_LISTBOX_DCLICK, self._on_pattern_list_activate)

        hbox = wx.BoxSizer(wx.HORIZONTAL)
        hbox.Add(self._status_ctrl, 1, wx.EXPAND | wx.RIGHT, 4)
        hbox.Add(bpm_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox.Add(self._bpm_ctrl, 0, wx.EXPAND | wx.RIGHT, 8)
        hbox.Add(vol_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox.Add(self._volume_ctrl, 0, wx.EXPAND | wx.RIGHT, 8)
        hbox.Add(pan_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox.Add(self._pan_ctrl, 0, wx.EXPAND | wx.RIGHT, 8)
        hbox.Add(quant_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox.Add(self._quant_list, 0, wx.EXPAND | wx.RIGHT, 8)
        hbox.Add(pattern_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox.Add(self._pattern_listbox, 0, wx.EXPAND)

        mode_label = wx.StaticText(panel, label="Mode:")
        self._mode_choice = wx.ListBox(panel, choices=["Mode: Pad", "Mode: Keyboard"], style=wx.LB_SINGLE)
        self._mode_choice.SetSelection(0)
        self._mode_choice.Bind(wx.EVT_LISTBOX,        self._on_mode_choice)
        self._mode_choice.Bind(wx.EVT_LISTBOX_DCLICK, self._on_listbox_play_activate)

        scale_label = wx.StaticText(panel, label="Gamme:")
        self._scale_choice = wx.ListBox(panel, choices=SCALE_LABELS, style=wx.LB_SINGLE)
        self._scale_choice.SetSelection(SCALE_NAMES.index(self._kb_scale))
        self._scale_choice.Bind(wx.EVT_LISTBOX,        self._on_scale_choice)
        self._scale_choice.Bind(wx.EVT_LISTBOX_DCLICK, self._on_listbox_play_activate)

        slot_label = wx.StaticText(panel, label="Slot:")
        self._slot_choice = wx.ListBox(panel, choices=self._rack.labels(), style=wx.LB_SINGLE)
        self._slot_choice.SetSelection(0)
        self._slot_choice.Bind(wx.EVT_LISTBOX,        self._on_slot_choice)
        self._slot_choice.Bind(wx.EVT_LISTBOX_DCLICK, self._on_slot_list_activate)
        self._slot_choice.Bind(wx.EVT_SET_FOCUS,      self._show_slot_cursor)    # 24d4

        hbox2 = wx.BoxSizer(wx.HORIZONTAL)
        hbox2.Add(mode_label,         0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox2.Add(self._mode_choice,  0, wx.EXPAND | wx.RIGHT, 8)
        hbox2.Add(scale_label,        0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox2.Add(self._scale_choice, 0, wx.EXPAND | wx.RIGHT, 8)
        hbox2.Add(slot_label,         0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox2.Add(self._slot_choice,  0, wx.EXPAND)

        track_label = wx.StaticText(panel, label="Piste:")
        self._track_list = wx.ListBox(
            panel,
            choices=[self._track_label(i) for i in range(self._player._pattern._num_tracks)],
            style=wx.LB_SINGLE,
        )
        self._track_list.SetSelection(0)
        self._track_list.Bind(wx.EVT_LISTBOX,        self._on_track_select)
        self._track_list.Bind(wx.EVT_LISTBOX_DCLICK, self._on_track_list_activate)
        self._track_list.Bind(wx.EVT_KILL_FOCUS,     self._on_track_list_leave)   # 24d4

        pad_label = wx.StaticText(panel, label="Pad:")
        self._pad_list = wx.ListBox(
            panel,
            choices=[self._pad_label(i) for i in range(self.ROWS)],
            style=wx.LB_SINGLE,
        )
        self._pad_list.SetSelection(0)
        self._pad_list.Bind(wx.EVT_LISTBOX,        self._on_pad_select)
        self._pad_list.Bind(wx.EVT_LISTBOX_DCLICK, self._on_pad_list_activate)

        vel_label = wx.StaticText(panel, label="Vel:")
        self._vel_list = wx.ListBox(
            panel,
            choices=self.VEL_LEVEL_LABELS,
            style=wx.LB_SINGLE,
        )
        self._vel_list.SetSelection(self._vel_level)
        self._vel_list.Bind(wx.EVT_LISTBOX, self._midi_handler.on_vel_level_select)

        # Liste « MIDI: » retirée (Phase 8 étape 11f1, § 11a H7) : les entrées
        # et sorties MIDI se cochent dans les Préférences, onglet Matériel

        hbox3 = wx.BoxSizer(wx.HORIZONTAL)
        hbox3.Add(track_label,           0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox3.Add(self._track_list,      0, wx.EXPAND | wx.RIGHT, 8)
        hbox3.Add(pad_label,             0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox3.Add(self._pad_list,        0, wx.EXPAND | wx.RIGHT, 8)
        hbox3.Add(vel_label,             0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        hbox3.Add(self._vel_list,        0, wx.EXPAND)

        self._mute_btns = []
        self._solo_btns = []
        self._vol_ctrls = []
        self._pan_ctrls = []
        voice_grid = wx.FlexGridSizer(self.ROWS, 4, 2, 2)
        for r in range(self.ROWS):
            m_btn   = wx.ToggleButton(panel, label="M", size=(26, -1))
            s_btn   = wx.ToggleButton(panel, label="S", size=(26, -1))
            vol_sp  = wx.SpinCtrl(panel, min=0,    max=100,  initial=100, size=(60, -1))
            pan_sp  = wx.SpinCtrl(panel, min=-100, max=100,  initial=0,   size=(68, -1))
            m_btn.Bind(wx.EVT_TOGGLEBUTTON, lambda e, r=r: self._on_mute_btn(r))
            s_btn.Bind(wx.EVT_TOGGLEBUTTON, lambda e, r=r: self._on_solo_btn(r))
            vol_sp.Bind(wx.EVT_SPINCTRL, lambda e, r=r: self._on_vol_spin(r))
            pan_sp.Bind(wx.EVT_SPINCTRL, lambda e, r=r: self._on_pan_spin(r))
            voice_grid.Add(m_btn,  0, wx.EXPAND)
            voice_grid.Add(s_btn,  0, wx.EXPAND)
            voice_grid.Add(vol_sp, 0, wx.EXPAND)
            voice_grid.Add(pan_sp, 0, wx.EXPAND)
            self._mute_btns.append(m_btn)
            self._solo_btns.append(s_btn)
            self._vol_ctrls.append(vol_sp)
            self._pan_ctrls.append(pan_sp)

        grid = wx.GridSizer(self.ROWS, self.COLS, 2, 2)
        for r in range(self.ROWS):
            row = []
            for c in range(self.COLS):
                cb = wx.CheckBox(panel, label=f"Pad{r + 1}/{c + 1}")
                cb.Bind(wx.EVT_CHECKBOX, lambda e, r=r, c=c: self._on_checkbox(r, c))
                cb.Bind(wx.EVT_SET_FOCUS, lambda e, r=r, c=c: self._set_cursor(r, c))
                grid.Add(cb, 0, wx.EXPAND)
                row.append(cb)
            self._cells.append(row)

        content_hbox = wx.BoxSizer(wx.HORIZONTAL)
        content_hbox.Add(voice_grid, 0, wx.EXPAND | wx.RIGHT, 4)
        content_hbox.Add(grid,       1, wx.EXPAND)

        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(hbox,         0, wx.EXPAND | wx.ALL, 4)
        vbox.Add(hbox2,        0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 4)
        vbox.Add(hbox3,        0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 4)
        vbox.Add(content_hbox, 1, wx.EXPAND)
        panel.SetSizer(vbox)

        self._tab_order = [
            self._status_ctrl,
            self._bpm_ctrl,
            self._volume_ctrl,
            self._pan_ctrl,
            self._quant_list,
            self._pattern_listbox,
            self._mode_choice,
            self._scale_choice,
            self._slot_choice,
            self._track_list,
            self._pad_list,
            self._vel_list,
        ]

        self.Fit()
        self._cells[0][0].SetFocus()

    def _set_cursor(self, row, col):
        self._cur_row = row
        self._cur_col = col
        self._pad_list.SetSelection(row)

    def _active_cols(self):
        """Colonnes de la grille dans la mesure 1 : les pas de la mesure, 16
        au plus (Phase 7 étape 20d1, § 20a1 S10 : 12 en 3/4 à 1/16)."""
        return min(self.COLS, self._player._pattern._num_steps)

    def _set_cell(self, row, col, value):
        if col >= self._active_cols():         # hors de la mesure (20d1)
            wx.Bell()
            return
        refused = getattr(self, "_cur_track_frozen_refused", None)
        if refused is not None and refused("Grille"):     # piste gelée (16g1, G11)
            self._cells[row][col].SetValue(bool(self._player._pattern.get_cell(
                self._player._cur_track, row, 0, col)))
            return
        self._cells[row][col].SetValue(bool(value))
        self._player._pattern.set_cell(
            self._player._cur_track, row, 0, col, 100 if value else 0
        )
        self._player.float_offsets[row] = [
            float(c) for c in range(self._active_cols())
            if self._player._pattern.get_cell(self._player._cur_track, row, 0, c)
        ]

    def _on_checkbox(self, row, col):
        if col >= self._active_cols():         # hors de la mesure (20d1)
            self._cells[row][col].SetValue(False)
            return
        self._add_undo(f"Cellule {row + 1}/{col + 1}")
        self._player._pattern.set_cell(
            self._player._cur_track, row, 0, col,
            100 if self._cells[row][col].GetValue() else 0,
        )
        self._player.float_offsets[row] = [
            float(c) for c in range(self._active_cols())
            if self._player._pattern.get_cell(self._player._cur_track, row, 0, c)
        ]

    def _on_bpm_spin(self, event):
        bpm = self._set_tempo_undo(self._bpm_ctrl.GetValue())   # Undo (4c8)
        self._show_status(f"BPM: {bpm}")

    def _on_volume_spin(self, event):
        vol = self._set_master_volume_undo(self._volume_ctrl.GetValue())
        self._show_status(f"Volume: {self.master_volume_text(vol)}")

    def _on_pan_spin(self, event):
        pan = self._set_master_pan_undo(self._pan_ctrl.GetValue())
        self._show_status(f"Pan Global: {pan}")

    def _on_close(self, event):
        self._track_follow_flush()                   # 24d4
        self._take_end_if_idle()
        if self._project_modified:
            dlg = SaveConfirmDialog(
                self,
                "Le projet a été modifié.\nEnregistrer avant de quitter ?",
                "Quitter",
            )
            resp = dlg.ShowModal()
            dlg.Destroy()
            if resp == wx.ID_CANCEL:
                event.Veto()
                return
            if resp == wx.ID_YES:
                self._save_project()
        self._midi.close()
        if hasattr(self, "_monitor_stop_all"):        # monitoring (20d1)
            self._monitor_stop_all()
        if hasattr(self, "_media_preview_close"):     # pré-écoute du navigateur (22j1)
            self._media_preview_close()
        self._audio_driver.close()
        if self._bank_engine is not None:
            self._bank_engine.close()
        if self._sfz_engine is not None:
            self._sfz_engine.close()
        event.Skip()

    def _update_bpm_display(self):
        """Tempo en vigueur à la position courante, arrondi (Phase 7 étape
        19d1, § 19d2 R1, R2)."""
        self._bpm_ctrl.SetValue(int(round(self._player.tempo_at())))

    def _on_play_stopped(self):
        """Fin de lecture (thread du player possible) : contrôleurs des banques
        à zéro (18d3), tempo de la position affiché (19d1, T7)."""
        self._router.on_play_stop()
        wx.CallAfter(self._update_bpm_display)

    def _on_nr_recorded(self, pad_idx, bar_idx, step_idx):
        if bar_idx == 0 and step_idx < self.COLS:
            self._cells[pad_idx][step_idx].SetValue(True)

    def _on_note_replaced(self, pad_idx, bar_idx, step_idx):
        if bar_idx == 0 and step_idx < self.COLS:
            self._cells[pad_idx][step_idx].SetValue(False)

    def _on_count_in_done(self):
        self._refresh_track_list()
        if not self._player._count_in_record:            # décompte de lecture (16b1, essai)
            self._show_status(f"Play: {self._player.position_str()}")
            return
        track_idx = self._player._cur_track
        self._show_status(f"{self._record_mode().short}: Piste {track_idx + 1} — "
                          f"{self._router.slot_name(track_idx)}")

    def _set_input_mode(self, mode, announce=True):
        """Mode Pad ou Keyboard (Ctrl+1 / Ctrl+2, liste « Mode »). announce :
        annonce et pré-calcul d'un synthé WAV ; False pour le passage
        d'office (Phase 8 étape 9b1, K6), qui n'a rien à pré-calculer."""
        modes = ["pad", "keyboard"]
        if mode not in modes:
            return
        self._input_mode = mode
        self._mode_choice.SetSelection(modes.index(mode))
        if mode == "keyboard":
            self._router.update_kb_notes(self._kb_scale, self._kb_play_root)
            self._router.update_input_kb(self._kb_root_midi)
            if not announce:
                return
            self._show_status(
                f"Mode: Keyboard — {self._kb_scale} @ {midi_to_note_name(self._kb_root_midi)}"
            )
            if self._router.synth_ready():
                engine = self._router.synth
                def _precache():
                    engine.precompute(list(range(36, 97)), duration_ms=0)
                threading.Thread(target=_precache, daemon=True).start()
        elif announce:
            self._show_status("Mode: Pad")

    # Mode d'office selon le slot joué (Phase 8 étape 9b1, docs/DESIGN.md
    # § 9a K1-K7) : Banque et Synth SFZ → Clavier, Kit → Pad, autres slots
    # → mode inchangé ; seulement quand le slot joué ou son type change, pour
    # garder un choix manuel fait sur le même slot (K4).
    # Référence commune du pavé et du contrôleur (Phase 8 étape 9b2, essai de
    # 9b1) : la note 36 (do 2) est le pad 1 d'un kit et la touche la plus
    # grave du contrôleur ; en mode Clavier, le contrôleur est transposé de
    # (racine d'entrée − 36) : sans transposition au départ, et NumPad + / −
    # déplacent ensemble le pavé et le contrôleur.
    KB_INPUT_BASE = 36

    def _set_kb_play_root(self, root):
        """Racine de lecture du clavier = celle du pattern joué (Phase 8 étape
        9b2) : une note du contrôleur ou du pavé s'enregistre sur la case de
        grille qui la rejouera (36 pour un nouveau pattern, 48 pour un ancien).
        L'octave d'entrée (_kb_root_midi, NumPad + / −) n'est pas touchée."""
        if root == self._kb_play_root:
            return
        self._kb_play_root = root
        self._router.update_kb_notes(self._kb_scale, root)
        self._router.update_input_kb(self._kb_root_midi)

    AUTO_MODES = {InstrumentType.BANK: "keyboard", InstrumentType.SFZ: "keyboard",
                  InstrumentType.KIT: "pad"}
    MODE_NOTES = {"keyboard": " — Mode Clavier", "pad": " — Mode Pad"}

    def _apply_auto_input_mode(self):
        """À appeler après tout changement du slot joué ou de son contenu.
        Retourne le mode choisi d'office, ou None."""
        if self._player.recording or self._player._count_in > 0:
            return None                       # pas pendant l'enregistrement
        slot = self._rack.get_slot(self._cur_slot)
        key = (self._cur_slot, slot.type)
        if key == self._auto_mode_key:
            return None                       # même slot : choix manuel gardé (K4)
        self._auto_mode_key = key
        mode = self.AUTO_MODES.get(slot.type)
        if mode is None or mode == self._input_mode:
            return None
        self._set_input_mode(mode, announce=False)
        # Annonce (K6) : ajoutée à chaque message de la même action (le
        # dernier, celui qu'Orca lit, la porte toujours : un kit chargé écrit
        # le sien après celui de la piste) ; sinon à la ligne d'état en
        # cours ; oubliée une fois l'action finie
        self._mode_note = self.MODE_NOTES[mode]
        wx.CallAfter(self._flush_mode_note)
        return mode

    def _flush_mode_note(self):
        note, self._mode_note = self._mode_note, ""
        if note:
            current = self._status_ctrl.GetString(0)
            if not current.endswith(note):
                self._status_ctrl.SetString(0, current + note)

    def _on_mode_choice(self, event):
        modes = ["pad", "keyboard"]
        self._set_input_mode(modes[self._mode_choice.GetSelection()])

    def _on_scale_choice(self, event):
        self._kb_scale = SCALE_NAMES[self._scale_choice.GetSelection()]
        self._router.update_kb_notes(self._kb_scale, self._kb_play_root)
        self._router.update_input_kb(self._kb_root_midi)
        self._show_status(
            f"Gamme: {self._kb_scale} @ {midi_to_note_name(self._kb_root_midi)}"
        )

    def _show_status(self, msg):
        note = getattr(self, "_mode_note", "")
        if note and not msg.endswith(note):   # passage d'office annoncé avec (K6)
            msg += note
        self._status_ctrl.SetString(0, msg)

    def _move(self, dr, dc):
        r = max(0, min(self.ROWS - 1, self._cur_row + dr))
        c = max(0, min(self._active_cols() - 1, self._cur_col + dc))     # mesure (20d1)
        if r == self._cur_row and c == self._cur_col:
            wx.Bell()
        else:
            if dr != 0 and self._autoplay:
                self._play_grid_row(r)                 # instrument de la piste (5b3)
        self._cells[r][c].SetFocus()

    def _play_grid_row(self, row):
        """Écoute d'une rangée de la grille (Haut / Bas, Entrée, Entrée du
        pavé) : jouée comme le lecteur la jouera sur la piste courante —
        synthé, banque, SFZ, kit, mode Rack, port externe —, volume, pan et
        durée du pad compris ; même muette (Phase 9 étape 5b3, § 5b2 G1, G3 :
        elle jouait toujours le kit chargé). Le jeu direct garde _play."""
        vm  = self._player.voice_manager
        vol = min(1.0, vm.get_volume_factor(row))
        pan = max(-100, min(100, self._player.pan + vm.get_pan(row)))
        self._router.on_play(self._player._cur_track, row, vol, pan,
                             vm.get_duration_ms(row), audition=True)

    def _play(self, idx):
        driver = getattr(self, "_audio_driver", None)
        if driver is not None and hasattr(driver, "live_bus"):
            driver.live_bus = self._player._cur_track     # bus de la piste (12d1)
        slot = self._rack.get_slot(self._cur_slot)
        if self._input_mode == "keyboard" and slot.plays_notes \
                and self._router.synth_ready() and idx < len(self._router.kb_notes_input):
            midi = self._router.kb_notes_input[idx]
            self._router.synth.play(midi)
            self._router.kb_last_midi = midi
        else:
            self._player.play_sound(idx)

    def _play_pad(self, idx):
        """Pad joué en mode Pad comme au pavé hors Note Repeat (Phase 9 étape
        12d2) : sur un slot qui joue des notes, la note du pad au synthé
        (durée du pad, puis arrêt) ; sinon le son du pad (_play). Sert au
        premier coup et aux coups répétés de Note Repeat (appelé aussi par
        le fil du lecteur)."""
        slot = self._rack.get_slot(self._cur_slot)
        router = self._router
        if slot.plays_notes and router.synth_ready() and idx < len(router.kb_notes_input):
            driver = getattr(self, "_audio_driver", None)
            if driver is not None and hasattr(driver, "live_bus"):
                driver.live_bus = self._player._cur_track
            midi = router.input_note(idx)
            v = self._player.voice_manager.get_voice(idx)
            dur = max(50, v.duration_ms)
            router.synth.play(midi, v.volume / 100.0, v.pan, dur)
            threading.Timer(dur / 1000.0, router.synth.stop, [midi]).start()
            router.kb_last_midi = midi
            return
        self._play(idx)

    def _play_kb_note(self, i):
        """Note i du clavier du pavé (mode Clavier) : la note au synthé du slot
        s'il joue des notes (rend son numéro MIDI), sinon la note du Kit
        transposée (rend None). Premier coup et coups répétés de Note Repeat
        en mode Clavier (Phase 9 étape 12d3 ; appelé aussi par le fil du
        lecteur)."""
        driver = getattr(self, "_audio_driver", None)
        if driver is not None and hasattr(driver, "live_bus"):
            driver.live_bus = self._player._cur_track
        slot = self._rack.get_slot(self._cur_slot)
        router = self._router
        if not slot.plays_notes:
            self._play_kit_pitched(i)
            return None
        if not router.synth_ready() or i >= len(router.kb_notes_input):
            return None
        midi = router.kb_notes_input[i]
        v = self._player.voice_manager.get_voice(i)
        router.synth.play(midi, v.volume / 100.0, v.pan, v.duration_ms)
        router.kb_last_midi = midi
        return midi

    def _nr_arm_release(self):
        if self._nr_release_timer:
            self._nr_release_timer.cancel()
        self._nr_release_timer = threading.Timer(
            0.050, lambda: wx.CallAfter(setattr, self, '_nr_active_key', None)
        )
        self._nr_release_timer.start()

    def _nr_cancel_release(self):
        if self._nr_release_timer:
            self._nr_release_timer.cancel()
            self._nr_release_timer = None

    def _on_tab_order(self, shift):
        focused = wx.Window.FindFocus()
        order   = self._tab_order
        if focused in order:
            idx = order.index(focused)
            if shift:
                target = self._cells[self._cur_row][self._cur_col] if idx == 0 \
                         else order[idx - 1]
            else:
                target = self._cells[self._cur_row][self._cur_col] if idx == len(order) - 1 \
                         else order[idx + 1]
        else:
            target = order[0] if not shift else order[-1]
        target.SetFocus()

    def _on_char_hook(self, event):
        focused = wx.Window.FindFocus()
        if focused and focused.GetTopLevelParent() is not self:
            event.Skip()
            return
        self._key_manager.handle(event)
        self._take_end_if_idle()

    def _on_menu_key(self, event):
        """Raccourci d'un élément de menu choisi dans une autre fenêtre
        (éditeur MIDI, Songs : Fichier, Phase 9 étape 1d1) : le clavier de
        la fenêtre principale, sans le test du focus de _on_char_hook."""
        self._key_manager.handle(event)
        self._take_end_if_idle()
