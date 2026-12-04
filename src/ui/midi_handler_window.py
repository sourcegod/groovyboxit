#python3
"""
    File: src/ui/midi_handler_window.py
    Gestion des événements MIDI entrants (note_on, note_off, vélocité, connexion).
    Date: Wed, 27/05/2026
    Author: Coolbrother
"""
import wx
from player.drum_player import DrumPlayer
from pattern import Pattern
from bend_log import bend_log
from rack import InstrumentType
from audio.synth_engine import midi_to_note_name
from midi.midi_constants import CC_NAMES
from midi.midi_parser import describe_program


def format_midi_status(kind, channel, **kwargs):
    """Formate un message MIDI entrant pour le statut live de l'éditeur MIDI
    (canal, type, val1, val2) — voir MidiHandler._notify_editor_midi."""
    ch = channel + 1
    if kind == "note_on":
        note, vel = kwargs["note"], kwargs["velocity"]
        return f"Note: On, Chan: {ch}, Pitch: {note} ({midi_to_note_name(note)}), Vel: {vel}"
    if kind == "note_off":
        note = kwargs["note"]
        return f"Note: Off, Chan: {ch}, Pitch: {note} ({midi_to_note_name(note)})"
    if kind == "cc":
        cc_num = kwargs["cc_num"]
        name   = CC_NAMES.get(cc_num)
        num    = f"{cc_num} ({name})" if name else str(cc_num)
        return f"CC, Chan: {ch}, Num: {num}, Val: {kwargs['value']}"
    if kind == "pitch_bend":
        return f"Pitch Bend, Chan: {ch}, Val: {kwargs['bend']:+d}"
    if kind == "program_change":
        program = kwargs["program"]
        # Canal 10 (0-indexé 9) = canal percussion standard GM.
        name = describe_program(program, is_drum=(channel == 9))
        num  = f"{program} ({name})" if name else str(program)
        return f"Program Change, Chan: {ch}, Program: {num}"
    return ""


class MidiHandler:
    """Traite les événements MIDI entrants pour MainWindow."""

    def __init__(self, win):
        self._win          = win
        self._erase_held    = set()   # notes MIDI tenues en mode Erase (pad mode)
        self._erase_held_kb = set()  # notes MIDI tenues en mode Erase (keyboard mode)
        # Touche du contrôleur → (moteur, note jouée) : le relâchement va là
        # où la note a été jouée, même après un changement de piste, de slot
        # ou de canal (Phase 8 étape 6b2, essai de l'utilisateur)
        self._live_held = {}

    def _live_play(self, note, played, vol, pan):
        """Joue une note tenue sur le moteur de préécoute et la retient."""
        engine = self._win._router.synth
        engine.play(played, vol, pan, 0)
        self._live_held[note] = (engine, played)

    def toggle_erase(self):
        """Bascule le mode Erase et vide les notes MIDI tenues."""
        self._erase_held.clear()
        self._erase_held_kb.clear()
        return self._win._player.toggle_erase()

    # ------------------------------------------------------------------
    # Vélocité
    # ------------------------------------------------------------------

    def on_vel_level_select(self, event):
        win          = self._win
        win._vel_level = win._vel_list.GetSelection()
        win._show_status(f"MIDI Vel: {win.VEL_LEVEL_LABELS[win._vel_level]}")

    def _apply_vel_level(self, velocity):
        """Quantifie velocity selon le niveau courant (0-127 → 1-127)."""
        win = self._win
        if win._vel_level == 0:
            return 127
        step = win._VEL_STEPS[win._vel_level]
        if step is None:
            return velocity
        return min(127, ((velocity - 1) // step + 1) * step)

    # ------------------------------------------------------------------
    # Helpers internes
    # ------------------------------------------------------------------

    def _midi_to_pad(self, note):
        """Mappe note MIDI → index pad (0-ROWS-1) chromatiquement depuis la note racine."""
        win = self._win
        return (note - win._kb_root_midi) % win.ROWS

    def _kb_play_idx(self, transposed_note):
        """Indice lecture dans kb_notes pour un pitch transposé.
        Si hors gamme, cherche l'équivalent octave le plus proche."""
        kb = self._win._router.kb_notes
        if transposed_note in kb:
            return kb.index(transposed_note)
        for step in (-12, 12, -24, 24, -36, 36):
            equiv = transposed_note + step
            if 0 <= equiv <= 127 and equiv in kb:
                return kb.index(equiv)
        return -1

    def _update_erase_range(self):
        """Recalcule _erase_active_pads selon les notes MIDI tenues (plage min→max)."""
        win = self._win
        if not self._erase_held:
            win._player._erase_active_pads.clear()
            return
        pads = [self._midi_to_pad(n) for n in self._erase_held]
        win._player._erase_active_pads = set(range(min(pads), max(pads) + 1))

    def _update_erase_midi_range(self):
        """Recalcule _erase_active_midi_notes selon les notes tenues (plage min→max).

        - mode keyboard : source = _erase_held_kb (notes transposées → patch_tape)
        - mode pad      : source = _erase_held    (notes MIDI brutes  → kit_tape)
        Exemple : tenir C2(36) et G2(43) → {36, 37, 38, 39, 40, 41, 42, 43}.
        """
        win    = self._win
        source = self._erase_held_kb if win._input_mode == "keyboard" else self._erase_held
        if not source:
            win._player._erase_active_midi_notes.clear()
            return
        notes = list(source)
        win._player._erase_active_midi_notes = set(range(min(notes), max(notes) + 1))

    # ------------------------------------------------------------------
    # Statut MIDI live (éditeur MIDI, Alt+4)
    # ------------------------------------------------------------------

    def _notify_editor_midi(self, kind, channel, **kwargs):
        """Répercute un message MIDI entrant vers le statut live de
        MidiEditorWindow si elle est ouverte (voir project_event_list_window_todo)."""
        ed = self._win._midi_editor_window
        if ed is not None:
            ed._set_midi_status(format_midi_status(kind, channel, **kwargs))

    # ------------------------------------------------------------------
    # Control Change
    # ------------------------------------------------------------------

    def on_pitch_bend(self, bend, channel):
        """Pitch Bend MIDI (-8192..+8191, 0=centre) — temps réel sur les voix actives.

        Capturé dans _tape (ETYPE_BEND) avant tout effet live, même sans
        synthé prêt — comme on_cc (Phase 7 étape 7d1)."""
        self._notify_editor_midi("pitch_bend", channel, bend=bend)
        win = self._win
        if win._player.recording:
            win._player.record_bend(bend, channel)
        if not win._router.synth_ready():
            win._show_status(f"Pitch Bend: {bend:+d}")
            return
        synth = win._router.synth
        synth.pitch_bend = bend
        synth.apply_pitch_bend()
        # Propager au moteur séquenceur du même slot s'il est distinct
        slot_idx     = win._router._synth_slot_idx
        slot_engine  = win._router._slot_synths.get(slot_idx) if slot_idx is not None else None
        if slot_engine is not None and slot_engine is not synth:
            slot_engine.pitch_bend = bend
            slot_engine.apply_pitch_bend()
        st = synth.pitch_bend_semitones
        bend_log(f"BEND_SET bend={bend} ({st:+.3f}st) synth_id={id(synth)} "
                  f"slot_engine_id={id(slot_engine) if slot_engine else 'same'}")
        win._show_status(f"Pitch Bend: {st:+.2f} st")

    def on_cc(self, cc_num, value, channel):
        """Control Change MIDI reçu — CC#1 = Mod, CC#7 = Volume, CC#10 = Pan, CC#64 = Sustain, CC#123 = All Notes Off.

        Capturé dans _tape (etype ETYPE_CC, Phase 7 étape 4f) indépendamment
        de l'effet live ci-dessous — y compris CC#1 (_mod_tape supprimé en
        étape 5h, CC#1 n'a plus qu'une seule copie, dans _tape)."""
        self._notify_editor_midi("cc", channel, cc_num=cc_num, value=value)
        win = self._win
        track = win._player._cur_track
        if win._player.recording:
            if cc_num in (0, 32):
                # Bank Select remis au canal courant de la piste, comme le
                # Program Change (Phase 7 étape 17f1, § 17e3 O7)
                win._player.record_cc(cc_num, value, win._router.track_channel_now(track))
            else:
                win._player.record_cc(cc_num, value, channel)
        if cc_num in (0, 32) and win._router._bank_slot_of(track) is not None:
            # piste Banque : banque du canal au prochain programme (son seul, Q2)
            win._router.bank_select(track, cc_num, value)
            win._show_status(f"Piste {track + 1}: Bank Select {'MSB' if cc_num == 0 else 'LSB'} {value}")
            return
        if cc_num == 120:                         # CC#120 : All Sounds Off
            win._router.stop_all_sounds()
            win._show_status("All Sounds Off")
            return
        if cc_num == 121:                          # CC#121 : Reset All Controllers
            win._router.reset_all_controls()
            win._show_status("Reset All Controllers")
            return
        if cc_num == 123:                          # CC#123 : All Notes Off
            win._router.stop_all_synth_voices()
            win._show_status("All Notes Off")
            return
        if cc_num == 64:                           # CC#64 : Sustain Pedal
            on = value >= 64
            win._router.set_sustain(on)
            win._show_status("Sustain: ON" if on else "Sustain: OFF")
            return
        if cc_num == 1:                            # CC#1 : Modulation Wheel
            if win._router.synth_ready():
                win._router.synth.set_mod_wheel(value)
                win._show_status(f"Mod Wheel: {value}")
        elif cc_num == 7:                          # CC#7 : Volume standard
            vol = round(value * 100 / 127)
            if win._track_list.HasFocus():
                track = win._player._cur_track
                win._set_track_volume_undo(track, vol)
                win._show_status(f"Piste {track + 1}: Volume {vol}")
            else:
                pad = win._cur_row
                win._set_pad_volume_undo(pad, vol)
                win._vol_ctrls[pad].SetValue(vol)
                win._show_status(f"Pad {pad + 1}: Volume {vol}")
        elif cc_num == 10:                         # CC#10 : Pan standard (0=gauche, 64=centre, 127=droite)
            pan = round((value - 64) * 100 / 63)
            if win._track_list.HasFocus():
                track = win._player._cur_track
                win._set_track_pan_undo(track, pan)
                win._show_status(f"Piste {track + 1}: Pan {pan}")
            else:
                pad = win._cur_row
                win._set_pad_pan_undo(pad, pan)
                win._pan_ctrls[pad].SetValue(pan)
                win._show_status(f"Pad {pad + 1}: Pan {pan}")

    # ------------------------------------------------------------------
    # Program Change
    # ------------------------------------------------------------------

    def on_program_change(self, program, channel):
        """Program Change MIDI reçu — capturé dans _tape (etype ETYPE_PGM,
        Phase 7 étape 4f) et réassigne provisoirement le slot du Rack de la
        piste courante (`program % 16`), en attendant le futur mode Rack
        Synth/GM 16 canaux (voir docs/DESIGN.md § Phase 7 étape 4a,
        décision 2 révisée — la position 2a « aucun effet live possible »
        était une simplification de développement, pas définitive)."""
        self._notify_editor_midi("program_change", channel, program=program)
        win = self._win
        track = win._player._cur_track
        if win._player.recording:
            # remis au canal courant de la piste (17f1, § 17e3 O7) : un
            # Program Change enregistré ne change pas la piste de canal
            win._player.record_program_change(program, win._router.track_channel_now(track))
        old_channel = win._router.track_channel_now(track)
        # notes de la piste coupées avant le changement de son (Phase 8
        # étape 6b1, § 6a N2) ; pas au rejeu du pattern (N3)
        win._router.cut_track_notes(track)
        is_bank = win._router.program_change(track, program)
        if win._router.rack_mode:
            # Mode Rack (Phase 8 étape 5d1, M3, M4, M16) : pas de pont ; la
            # piste passe sur le canal du Program Change (remis au canal de
            # la piste, O7), et le slot courant suit
            ch   = win._router.track_channel_now(track)
            name = win._router.bank_preset_name(track) if is_bank else None
            if ch != old_channel:
                win._follow_track_slot()
            win._show_status(f"Piste {track + 1}: Program Change {program} — canal {ch + 1}, "
                             f"{win._rack_channel_desc(ch)}"
                             + (f" — {name}" if name else
                                ("" if is_bank else " (programme sans effet sur ce slot)")))
        elif is_bank:                                      # piste sur banque (17d1, D18)
            name = win._router.bank_preset_name(track)
            win._show_status(f"Piste {track + 1}: Program Change {program}"
                             + (f" — {name}" if name else ""))
        else:
            win._show_status(f"Piste {track + 1}: Program Change → Slot {program % 16 + 1}")

    # ------------------------------------------------------------------
    # Note On
    # ------------------------------------------------------------------

    def on_note_on(self, note, velocity, channel):
        """Note On MIDI reçue — jouée et enregistrée/effacée si mode Rec/Erase actif."""
        self._notify_editor_midi("note_on", channel, note=note, velocity=velocity)
        win      = self._win
        velocity = self._apply_vel_level(velocity)
        slot     = win._rack.get_slot(win._cur_slot)
        if win._input_mode == "keyboard" and slot.plays_notes \
                and win._router.synth_ready():
            self._handle_keyboard_note_on(note, velocity, channel)
        elif win._input_mode == "keyboard" and slot.type == InstrumentType.KIT \
                and not (win._player.recording or win._player.erasing):
            self._handle_kit_pitched_note_on(note, velocity)
        else:
            pad_idx = self._midi_to_pad(note)
            self._handle_pad_note_on(note, velocity, slot, pad_idx, channel)

    def _handle_kit_pitched_note_on(self, note, velocity):
        """Kit en mode Clavier : le dernier pad joué, transposé à la note du
        contrôleur, comme au pavé (Phase 9 étape 12d3, demande de
        l'utilisateur), Note Repeat compris. Pas pendant l'enregistrement ni
        l'effacement : une piste de Kit ne garde que les notes du Kit."""
        win    = self._win
        offset = win._kb_root_midi - win.KB_INPUT_BASE
        midi   = max(0, min(127, note + offset))

        def play(_pad=None):
            win._play_kit_pitched(None, midi=midi, velocity=velocity)
        play()
        if win._note_repeat:
            win._nr_cancel_release()
            win._nr_active_key = None
            win._nr_midi_note  = note
            win._player.start_note_repeat(win._nr_rate_idx, lambda: 0, play_cb=play,
                                          record_cb=lambda: None)
            win._show_status(f"NR Keyboard: {midi_to_note_name(midi)}"
                             f" @ {Pattern.QUANT_LIST[win._nr_rate_idx]}")

    def _handle_keyboard_note_on(self, note, velocity, channel=0):
        win        = self._win
        offset     = win._kb_root_midi - win.KB_INPUT_BASE   # référence commune (9b2)
        transposed = max(0, min(127, note + offset))
        play_idx   = self._kb_play_idx(transposed)
        if win._player.erasing:
            self._erase_held_kb.add(transposed)
            self._update_erase_midi_range()   # plage [min_note, max_note] tenues
            result = win._player.erase_patch_tape_note(
                win._player._cur_track, transposed
            )
            if result is None and play_idx >= 0:
                result = win._player.erase_hit(play_idx)
            if result:
                bar_idx, step_idx = result
                if bar_idx == 0 and step_idx < win.COLS:
                    idx = play_idx if 0 <= play_idx < win.ROWS else 0
                    win._cells[idx][step_idx].SetValue(False)
        elif win._note_repeat:
            vol_factor = velocity / 127.0
            v   = win._player.voice_manager.get_voice(win._cur_row)
            pan = win._player._mix_pan(v.pan)
            self._live_play(note, transposed, vol_factor, pan)
            win._router.kb_last_midi = transposed
            dur = max(50, v.duration_ms)

            def record():
                """Note exacte du coup (12d3) : la case de grille de play_idx
                donnait une autre octave, ou rien au-dessus de la 16e note."""
                win._player.record_patch_note(transposed, velocity, dur, channel=channel)
            if win._player.recording:
                record()
            win._nr_cancel_release()
            win._nr_active_key = None
            win._nr_midi_note  = note
            # coups répétés de la durée de la note du pad, comme au pavé
            # (Phase 9 étape 12d3, essai : sans durée, la note tenue couvrait
            # les coups suivants) ; record_cb : une note, pas un pad — au-dessus
            # de la 16e note de la gamme, le lecteur cherchait un pad absent
            router = win._router
            def _nr_kb_play(_pad, t=transposed, vf=vol_factor, p=pan, d=dur):
                router.synth.play(t, vf, p, d)
            win._player.start_note_repeat(
                win._nr_rate_idx, lambda: 0, play_cb=_nr_kb_play, record_cb=record
            )
            win._show_status(
                f"NR Keyboard: {midi_to_note_name(transposed)}"
                f" @ {Pattern.QUANT_LIST[win._nr_rate_idx]}"
            )
        else:
            vol_factor = velocity / 127.0
            v   = win._player.voice_manager.get_voice(win._cur_row)
            pan = win._player._mix_pan(v.pan)
            self._live_play(note, transposed, vol_factor, pan)
            win._router.kb_last_midi = transposed
            if win._player.recording:
                synth = win._router.synth if win._router.synth_ready() else None
                bend = synth.pitch_bend if synth else 0
                bend_log(f"REC_READ note={transposed} synth_id={id(synth)} "
                          f"synth_ready={win._router.synth_ready()} bend_read={bend}")
                win._player.record_patch_note(transposed, velocity, bend=bend, channel=channel)

    def _handle_pad_note_on(self, note, velocity, slot, pad_idx, channel=0):
        win = self._win
        if win._player.erasing:
            prev_range = set(win._player._erase_active_pads)
            self._erase_held.add(note)
            self._update_erase_range()
            self._update_erase_midi_range()   # kit_tape auto-erase pendant la lecture
            for p in sorted(win._player._erase_active_pads - prev_range):
                result = win._player.erase_hit(p)
                if result:
                    bar_idx, step_idx = result
                    if bar_idx == 0 and step_idx < win.COLS:
                        win._cells[p][step_idx].SetValue(False)
        elif win._note_repeat:
            if slot.plays_notes and win._router.synth_ready() \
                    and pad_idx < len(win._router.kb_notes_input):
                vm     = win._player.voice_manager
                v      = vm.get_voice(pad_idx)
                vol    = min(1.0, vm.get_volume_factor(pad_idx) * velocity / 100.0)
                pan    = win._player._mix_pan(v.pan)
                midi_n = win._router.input_note(pad_idx)
                self._live_play(note, midi_n, vol, pan)
                win._router.kb_last_midi    = midi_n
                win._player.last_played_pad = pad_idx
                if win._player.recording:
                    bar_idx, step_idx = win._player.record_hit(pad_idx, velocity, channel=channel)
                    if bar_idx == 0 and step_idx < win.COLS:
                        win._cells[pad_idx][step_idx].SetValue(True)
                win._nr_cancel_release()
                win._nr_active_key = None
                win._nr_midi_note  = note
                _mn, _vol, _pan = midi_n, vol, pan
                router = win._router
                def _nr_pad_play(_pad, m=_mn, vv=_vol, p=_pan):
                    router.synth.play(m, vv, p, 0)
                win._player.start_note_repeat(
                    win._nr_rate_idx, lambda pi=pad_idx: pi, play_cb=_nr_pad_play
                )
            else:
                win._player.play_sound(pad_idx, velocity)
                win._player.last_played_pad = pad_idx
                if win._player.recording:
                    bar_idx, step_idx = win._player.record_hit(pad_idx, velocity, channel=channel)
                    if bar_idx == 0 and step_idx < win.COLS:
                        win._cells[pad_idx][step_idx].SetValue(True)
                win._nr_cancel_release()
                win._nr_active_key = None
                win._nr_midi_note  = note
                win._player.start_note_repeat(win._nr_rate_idx, lambda pi=pad_idx: pi)
            win._show_status(
                f"NR: Pad {pad_idx + 1} @ {Pattern.QUANT_LIST[win._nr_rate_idx]}"
            )
        elif slot.plays_notes and win._router.synth_ready() \
                and pad_idx < len(win._router.kb_notes_input):
            vm  = win._player.voice_manager
            v   = vm.get_voice(pad_idx)
            vol = min(1.0, vm.get_volume_factor(pad_idx) * velocity / 100.0)
            pan = win._player._mix_pan(v.pan)
            midi_n = win._router.input_note(pad_idx)
            self._live_play(note, midi_n, vol, pan)
            win._router.kb_last_midi    = midi_n
            win._player.last_played_pad = pad_idx
            win._debug_pad_status(pad_idx, note)
            if win._player.recording:
                bar_idx, step_idx = win._player.record_hit(pad_idx, velocity, channel=channel)
                if bar_idx == 0 and step_idx < win.COLS:
                    win._cells[pad_idx][step_idx].SetValue(True)
        elif slot.type == InstrumentType.KIT and win._snd.note_map:
            win._snd.play_note(note, velocity / 127.0)
            kit_pad = note - (win._snd.kit_base + win._snd.kit_offset)
            pad_idx = max(0, min(win.ROWS - 1, kit_pad))
            win._debug_pad_status(pad_idx, note)
            if win._player.recording:
                win._player.record_kit_note(note, velocity, channel=channel)
        else:
            win._player.play_sound(pad_idx, velocity)
            win._debug_pad_status(pad_idx, note)
            if win._player.recording:
                bar_idx, step_idx = win._player.record_hit(pad_idx, velocity, channel=channel)
                if bar_idx == 0 and step_idx < win.COLS:
                    win._cells[pad_idx][step_idx].SetValue(True)

    # ------------------------------------------------------------------
    # Note Off
    # ------------------------------------------------------------------

    def on_note_off(self, note, channel):
        """Note Off MIDI — coupe la note tenue (Synth) ou arrête l'effacement (Erase)."""
        self._notify_editor_midi("note_off", channel, note=note)
        win = self._win
        if win._note_repeat and win._nr_midi_note == note:
            win._player.stop_note_repeat()
            win._nr_midi_note = None
            mode = "Ternaire" if win._nr_ternary else "Binaire"
            win._show_status(
                f"Note Repeat: ON — {mode} — {Pattern.QUANT_LIST[win._nr_rate_idx]}"
            )
        slot = win._rack.get_slot(win._cur_slot)
        held = self._live_held.pop(note, None)
        if held is not None:                       # là où la note a été jouée (6b2)
            engine, played = held
            engine.stop(played)
            if win._input_mode == "keyboard":
                self._erase_held_kb.discard(played)
                self._update_erase_midi_range()
                if win._player.recording:
                    win._player.record_patch_note_off(played)
        elif win._router.synth_ready() and slot.plays_notes:
            if win._input_mode == "keyboard":
                offset     = win._kb_root_midi - win.KB_INPUT_BASE   # référence commune (9b2)
                transposed = max(0, min(127, note + offset))
                win._router.synth.stop(transposed)
                self._erase_held_kb.discard(transposed)
                self._update_erase_midi_range()   # recalcule la plage après relâchement
                if win._player.recording:
                    win._player.record_patch_note_off(transposed)
            else:
                pad_idx = self._midi_to_pad(note)
                if pad_idx < len(win._router.kb_notes_input):
                    win._router.synth.stop(win._router.input_note(pad_idx))
        self._erase_held.discard(note)
        self._update_erase_range()
        self._update_erase_midi_range()
