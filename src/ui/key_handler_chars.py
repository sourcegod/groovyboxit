import wx
from tempo_map import format_bpm
from pattern import Pattern


class CharHandler:
    """Mixin KeyManager — touches caractères (sans modificateurs principaux, ou Shift seul)."""

    # Mute / Solo de la piste courante : X, Shift+X, S, Shift+S sur la liste
    # des pistes ; menu Piste quel que soit le focus (Phase 9 étape 3b3, § 3b2 A1)

    def track_mute_toggle(self):
        win  = self._win
        tidx = win._player._cur_track
        win._add_mix_undo(f"Mute piste {tidx + 1}")
        win._router.cut_all_notes()          # Phase 8 étape 6b1, § 6a N1
        muted = win._router.toggle_track_mute(tidx)
        win._refresh_track_list()
        win._show_status(f"Piste {tidx + 1}: Mute {'On' if muted else 'Off'}"
                         + win._quit_exclusive())        # N14

    def track_unmute_all(self):
        win = self._win
        if any(win._router._track_mutes):
            win._add_mix_undo("Démuter toutes les pistes")
        win._router.cut_all_notes()          # N1
        win._router.unmute_all_tracks()
        win._refresh_track_list()
        win._show_status("Toutes les Pistes: Démutées"
                         + win._quit_exclusive(("mute",)))  # N15

    def track_solo_toggle(self):
        win  = self._win
        tidx = win._player._cur_track
        win._add_mix_undo(f"Solo piste {tidx + 1}")
        win._router.cut_all_notes()          # N1
        soloed = win._router.toggle_track_solo(tidx)
        win._refresh_track_list()
        win._show_status(f"Piste {tidx + 1}: Solo {'On' if soloed else 'Off'}"
                         + win._quit_exclusive())        # N14

    def track_unsolo_all(self):
        win = self._win
        if any(win._router._track_solos):
            win._add_mix_undo("Désolo toutes les pistes")
        win._router.cut_all_notes()          # N1
        win._router.unsolo_all_tracks()
        win._refresh_track_list()
        win._show_status("Toutes les Pistes: Désolotées"
                         + win._quit_exclusive(("solo",)))  # N15

    def toggle_loop(self):
        """L (fenêtre principale, éditeur MIDI, Songs ; Transport > Boucle On /
        Off) : bascule la boucle, avec Undo (Phase 8 étape 16d2). En lecture,
        le lecteur est réveillé à la même position (Phase 9 étape 4c3, essai :
        Boucle Off pendant la lecture arrêtait le pattern à la fin de la
        boucle — le fil finissait sa passe avec l'ancienne fenêtre)."""
        win = self._win
        p   = win._player
        pat = p._pattern
        win._add_undo(f"Boucle: {'Off' if pat._looping else 'On'}")
        running = p.playing or p.clicking or p._note_repeat_active
        if running:
            p._resync_offset = p._current_offset()     # position gardée (19d1)
        pat._looping = not pat._looping
        if running:
            p._wakeup.set()                            # nouvelle fenêtre aussitôt
        win._show_status(f"Boucle: {'On' if pat._looping else 'Off'}")

    def set_loop_end_here(self):
        """Shift+L (fenêtre principale, éditeur MIDI, Songs) : fin de boucle à
        la position, EXCLUE (Phase 9 étape 4b1, § 4a B2) ; refusée si la
        boucle serait vide (au début de boucle ou avant), avec le bip
        d'alerte ; Undo si elle change (Phase 7 étape 15f1, D5)."""
        win  = self._win
        p    = win._player
        pat  = p._pattern
        step = int(p._current_offset())
        start = pat._loop_start or 0
        if step <= start:
            from .ui_beep import alert
            alert(win)
            win._show_status("Fin de boucle refusée : elle doit être après le début de boucle")
            return False
        total = pat._num_bars * pat._num_steps
        new_end = None if step >= total else step
        if new_end != pat._loop_end:                 # Undo, Phase 7 étape 15f1 (D5)
            win._add_undo(f"Fin de boucle: {p.position_str().split(' / ')[0]}")
        pat._loop_end = new_end
        win._pattern_list[win._cur_pattern_idx]._loop_end = pat._loop_end
        if p.playing or p.clicking or p._note_repeat_active:
            p._wakeup.set()
        win._show_status(f"Boucle fin: {p.position_str()}")
        return True

    def tap_tempo(self):
        """Une frappe de Tap Tempo (H hors des champs de saisie ; Transport >
        Métronome, quel que soit le focus, Phase 9 étape 3b3)."""
        win   = self._win
        metro = win._player._metro
        if metro.is_fresh_sequence():
            win._add_undo(f"Tap Tempo (BPM: {format_bpm(win._player.tempo_at())})")
        bpm = metro.tap()
        if bpm is not None:
            win._player.set_tempo_scaled(bpm)    # tous les tempos (19d3, § 19d2 R2)
            win._bpm_ctrl.SetValue(bpm)
            win._show_status(f"Tap Tempo: {bpm} BPM")

    def _handle_chars(self, event, ctx):
        win   = self._win
        key   = ctx.key
        ukey  = ctx.ukey
        ctrl  = ctx.ctrl
        shift = ctx.shift
        alt   = ctx.alt
        on_bpm          = ctx.on_bpm
        on_volume       = ctx.on_volume
        on_pan          = ctx.on_pan
        on_voice_spin   = ctx.on_voice_spin
        on_quant_list   = ctx.on_quant_list
        on_pattern_list = ctx.on_pattern_list
        on_track_list   = ctx.on_track_list

        # Shift+Z : Redo
        if not ctrl and shift and not alt and key == ord('Z'):
            win._redo_action()
            return True

        # Shift+V : coller en mélangeant (merge) à partir de la position courante
        if not ctrl and shift and not alt and key == ord('V'):
            if win._cur_track_frozen_refused("Coller"):      # piste gelée (16f1, G11)
                return True
            te  = win._track_editor
            cur = win._player._cur_track
            pat = win._player._pattern
            dest_bar = int(win._player._current_offset()) // pat._num_steps
            if te.has_clipboard():
                win._add_undo(f"Mélanger coller piste {cur + 1}, mesure {dest_bar + 1}")
            if te.paste(pat, cur, dest_bar=dest_bar, merge=True):
                win._refresh_grid()
                win._show_status(
                    f"Mélangé à partir de la Piste {cur + 1}, Mesure {dest_bar + 1}"
                )
            else:
                win._show_status("Presse-papier vide")
            return True

        # Shift+D : effacer la piste courante
        if not ctrl and shift and not alt and key == ord('D'):
            tidx = win._player._cur_track
            win._add_undo(f"Effacer piste {tidx + 1}")
            win._player._pattern.clear_track(tidx)
            win._refresh_grid()
            win._show_status(f"Piste {tidx + 1}: effacée")
            return True

        # Shift+H : diviser le pattern (Shift+F avant la Phase 9 étape 11d1, E9)
        if not ctrl and shift and not alt and key == ord('H'):
            win._add_undo("Diviser pattern")
            if win._player.halve_pattern():
                win._refresh_grid()
                win._show_status(f"Pattern divisé: {win._player._pattern._num_bars} mesures")
            else:
                win._show_status("Impossible de diviser (1 mesure minimum)")
            return True

        # Shift+Q : quantiser avec les derniers paramètres (sans dialog)
        if shift and not ctrl and key == ord('Q'):
            win._quantize_with_last_params()
            return True

        # Q : toggle Note Repeat
        if not ctrl and not shift and not alt and (ukey == ord('q') or key == ord('Q')):
            win._note_repeat = not win._note_repeat
            if win._note_repeat:
                mode = "Ternaire" if win._nr_ternary else "Binaire"
                win._show_status(
                    f"Note Repeat: ON — {mode} — {Pattern.QUANT_LIST[win._nr_rate_idx]}"
                )
            else:
                win._nr_cancel_release()
                win._nr_active_key = None
                win._nr_prev_key   = None
                win._nr_midi_note  = None
                win._player.stop_note_repeat()
                win._show_status("Note Repeat: OFF")
            return True

        # Shift+E : décocher toute la ligne
        if shift and not ctrl and key == ord('E'):
            win._add_undo(f"Décocher ligne {win._cur_row + 1}")
            for c in range(win.COLS):
                win._set_cell(win._cur_row, c, False)
            win._show_status(f"Ligne {win._cur_row + 1}: tout décoché")
            return True

        # U : afficher l'état du player et la position
        if not ctrl and not shift and not alt and (ukey == ord('u') or key == ord('U')):
            p = win._player
            if p.playing and getattr(p, 'recording', False):
                state = "Rec"
            elif p.playing:
                state = "Lecture"
            elif p._resume_offset is not None:
                state = "Pause"
            else:
                state = "Arrêt"
            win._show_status(f"{state}, Pos: {p.position_str()}")
            return True

        # E : bascule mode Erase
        if not ctrl and not shift and not alt and (ukey == ord('e') or key == ord('E')):
            if not win._player.erasing:
                win._take_begin(f"Erase piste {win._player._cur_track + 1}")
            now_erasing = win._midi_handler.toggle_erase()
            if now_erasing:
                win._show_status("Erase: On")
            elif win._player.replace_recording:
                win._show_status("Erase: Off — Replace Rec: On")
            elif win._player.recording:
                win._show_status("Erase: Off — Rec: On")
            else:
                win._show_status("Erase: Off")
            return True

        # X : mute pad ou piste
        if not ctrl and not shift and not alt and (ukey == ord('x') or key == ord('X')):
            if on_track_list:
                self.track_mute_toggle()
            else:
                win._add_mix_undo(f"Mute pad {win._cur_row + 1}")
                muted = win._player.voice_manager.toggle_mute(win._cur_row)
                win._refresh_voice_display(win._cur_row)
                win._show_status(f"Pad {win._cur_row + 1}: Mute {'On' if muted else 'Off'}")
            return True

        # Shift+X : démuter tous
        if not ctrl and shift and not alt and (ukey == ord('x') or key == ord('X')):
            if on_track_list:
                self.track_unmute_all()
            else:
                if win._player.voice_manager.any_mute():
                    win._add_mix_undo("Démuter tous les pads")
                win._player.voice_manager.set_mute_all(False)
                win._refresh_all_voice_display()
                win._show_status("Tous les Pads: Démutés")
            return True

        # S : solo pad ou piste
        if not ctrl and not shift and not alt and (ukey == ord('s') or key == ord('S')):
            if on_track_list:
                self.track_solo_toggle()
            else:
                win._add_mix_undo(f"Solo pad {win._cur_row + 1}")
                soloed = win._player.voice_manager.toggle_solo(win._cur_row)
                win._refresh_voice_display(win._cur_row)
                win._show_status(f"Pad {win._cur_row + 1}: Solo {'On' if soloed else 'Off'}")
            return True

        # Shift+S : désolo tous
        if not ctrl and shift and not alt and (ukey == ord('s') or key == ord('S')):
            if on_track_list:
                self.track_unsolo_all()
            else:
                if win._player.voice_manager.any_solo():
                    win._add_mix_undo("Désolo tous les pads")
                win._player.voice_manager.set_solo_all(False)
                win._refresh_all_voice_display()
                win._show_status("Tous les Pads: Désolotés")
            return True

        # H : Tap Tempo
        if not ctrl and not shift and not alt \
                and not on_bpm and not on_volume and not on_pan and not on_voice_spin \
                and (ukey == ord('h') or key == ord('H')):
            self.tap_tempo()
            return True

        # C : toggle click
        if ukey == ord('c') or (not ctrl and not shift and key == ord('C')):
            if win._player.clicking:
                win._player.stop_click()
                win._show_status("Click: Off")
            else:
                win._player.play_click()
                win._show_status("Click: On")
            return True

        # Space / P : play/pause  (Ctrl+Space réservé à handle_transport) ;
        # Shift+P est libre (pattern aléatoire retiré, Phase 9 étape 3b1, § 3a E8)
        if not ctrl and (ukey == ord(' ') or key == wx.WXK_SPACE
                         or (not shift and (ukey == ord('p') or key == ord('P')))):
            p = win._player
            # Espace pendant un enregistrement ou un décompte : l'enregistrement
            # s'arrête aussi (Phase 8 étape 14f1, essai : la prise audio et le
            # métronome lancé par Rec continuaient)
            if p.recording or (p._count_in > 0 and getattr(p, "_count_in_record", True)):
                counting = p._count_in > 0 and not p.playing
                p.stop_record()
                if counting:                            # décompte annulé
                    p.stop_all()
                    win._refresh_track_list()
                    win._show_status("Rec: Off (décompte annulé)")
                    return True
            elif p._count_in > 0:                      # décompte de lecture annulé (16b1, essai)
                p.stop_all()
                win._show_status("Décompte annulé")
                return True
                win._refresh_grid()
                win._refresh_track_list()
            if win._player.playing:
                win._player.pause_pattern()
                win._router.stop_all_synth_voices()
                win._show_status(f"Pause: {win._player.position_str()}")
            else:
                n = getattr(win._player, "count_in_play_bars", 0)
                win._player.play_with_count_in() if n else win._player.play_pattern()
                win._show_status(f"Décompte : {n} mesure{'s' if n > 1 else ''}..." if n
                                 else f"Play: {win._player.position_str()}")
            return True

        # V : stop all
        if ukey == ord('v') or (not ctrl and not shift and key == ord('V')):
            win._note_repeat   = False
            win._nr_active_key = None
            win._nr_prev_key   = None
            win._nr_midi_note  = None
            win._nr_cancel_release()
            win._player.stop_all()
            win._router.stop_all_synth_voices()
            win._show_status("Stop All")
            return True

        # Shift+R : remplacement
        if not ctrl and shift and not alt and (ukey == ord('r') or key == ord('R')):
            if win._player.replace_recording:
                win._player.stop_record()
                win._refresh_track_list()
                win._show_status("Replace Rec: Off")
            else:
                if win._cur_track_frozen_refused("Remplacement"):   # piste gelée (16f1, G11)
                    return True
                audio = win._cur_track_is_audio()            # prise audio (14f1)
                if audio and not win._audio_rec_prepare(replace=True):   # Remplacer (14g2)
                    return True
                win._take_begin(f"Remplacement piste {win._player._cur_track + 1}")
                win._player.start_replace_recording()
                win._refresh_track_list()
                track_idx = win._player._cur_track
                win._show_status(
                    f"Replace Rec: {win._audio_rec_note}" if audio else
                    f"Replace Rec: Piste {track_idx + 1} — {win._router.slot_name(track_idx)}"
                )
            return True

        # R : enregistrement
        if ukey == ord('r') or (not ctrl and not shift and not alt and key == ord('R')):
            if win._player.recording or win._player._count_in > 0:
                win._player.stop_record()
                win._refresh_grid()
                win._refresh_track_list()
                win._show_status("Rec: Off")
            else:
                mode = win._record_mode()                    # le mode des Options (16b1, O1)
                if win._cur_track_frozen_refused(mode.short):   # piste gelée (16f1, G11)
                    return True
                audio = win._cur_track_is_audio()            # prise audio (14f1)
                if audio and not win._audio_rec_prepare(replace=mode.replace,
                                                        mpc=mode.then_overdub):
                    return True
                title = "Remplacement" if mode.replace else "Enregistrement"
                win._take_begin(f"{title} piste {win._player._cur_track + 1}")
                if mode.replace:
                    win._player.start_replace_recording(then_overdub=mode.then_overdub)
                else:
                    win._player.record_pattern()
                win._refresh_track_list()
                track_idx = win._player._cur_track
                win._show_status(
                    f"{mode.short}: {win._audio_rec_note}" if audio else
                    f"{mode.short}: Piste {track_idx + 1} — {win._router.slot_name(track_idx)}"
                )
            return True

        # Touches 1-9 en mode Note Repeat
        if win._note_repeat and not ctrl and not shift and not alt \
                and not on_bpm and not on_volume and not on_pan and not on_voice_spin \
                and not on_quant_list and not on_pattern_list \
                and ord('1') <= key <= ord('9'):
            digit = key - ord('0')
            if digit == 9:
                win._nr_ternary = not win._nr_ternary
                mode = "Ternaire" if win._nr_ternary else "Binaire"
                win._show_status(f"Note Repeat: mode {mode}")
            elif win._nr_ternary and 1 <= digit <= 6:
                win._nr_rate_idx = win.NR_TERNARY[digit - 1]
                win._player.update_nr_rate(win._nr_rate_idx)
                win._show_status(f"NR: {Pattern.QUANT_LIST[win._nr_rate_idx]}")
            elif not win._nr_ternary and 1 <= digit <= 8:
                win._nr_rate_idx = win.NR_BINARY[digit - 1]
                win._player.update_nr_rate(win._nr_rate_idx)
                win._show_status(f"NR: {Pattern.QUANT_LIST[win._nr_rate_idx]}")
            return True

        # b / w : ±1 seconde
        if not ctrl and not shift and not alt \
                and not on_bpm and not on_volume and not on_pan and not on_voice_spin \
                and (ukey == ord('b') or key == ord('B')):
            win._player.move_by_seconds(-1)
            win._show_status(f"Temps: {win._player.time_str()}")
            return True
        if not ctrl and not shift and not alt \
                and not on_bpm and not on_volume and not on_pan and not on_voice_spin \
                and (ukey == ord('w') or key == ord('W')):
            win._player.move_by_seconds(+1)
            win._show_status(f"Temps: {win._player.time_str()}")
            return True

        # Shift+L : poser loop end à la position courante
        if not ctrl and shift and not alt \
                and not on_bpm and not on_volume and not on_pan and not on_voice_spin \
                and (ukey == ord('l') or key == ord('L')):
            self.set_loop_end_here()
            return True

        # l : toggle boucle
        if not ctrl and not shift and not alt \
                and not on_bpm and not on_volume and not on_pan and not on_voice_spin \
                and (ukey == ord('l') or key == ord('L')):
            self.toggle_loop()
            return True

        # g : GotoStart — G : GotoEnd
        if not ctrl and not shift and not alt \
                and not on_bpm and not on_volume and not on_pan and not on_voice_spin \
                and (ukey == ord('g') or key == ord('G')):
            win._player.goto_start()
            win._show_status(f"Début: {win._player.position_str()}")
            return True
        if not ctrl and shift and not alt \
                and not on_bpm and not on_volume and not on_pan and not on_voice_spin \
                and (ukey == ord('g') or key == ord('G')):
            win._player.goto_end()
            win._show_status(f"Fin: {win._player.position_str()}")
            return True

        # BPM / Volume
        if ukey == ord('(') or key == ord('(') or (not shift and not ctrl and key == ord('5')):
            win._set_tempo_undo(round(win._player.tempo_at()) + 5)   # 19d3, R2 ; Undo (4c8)
            win._update_bpm_display()
            win._show_status(f"BPM: {format_bpm(win._player.tempo_at())}")   # menu Métronome (3b3)
            return True
        if ukey == ord(')') or key == ord(')'):
            win._set_tempo_undo(round(win._player.tempo_at()) - 5)   # Undo (4c8)
            win._update_bpm_display()
            win._show_status(f"BPM: {format_bpm(win._player.tempo_at())}")   # menu Métronome (3b3)
            return True
        if ukey == ord('+') or key == ord('+'):
            win._set_master_volume_undo(win._player.volume + 1)
            win._show_status(f"Volume: {win.master_volume_text(win._player.volume)}")
            return True
        if ukey == ord('-') or key == ord('-') or (not shift and not ctrl and key == ord('6')):
            win._set_master_volume_undo(win._player.volume - 1)
            win._show_status(f"Volume: {win.master_volume_text(win._player.volume)}")
            return True

        # Shift+N : Traitement > Audio > Normaliser… (Phase 9 étape 6f1)
        if not ctrl and not alt and shift and key == ord('N'):
            win._menu_audio_dialog("normalize")
            return True

        # Shift+I : poser le limiteur gauche (In) au début du pattern
        if not ctrl and not alt and shift and key == ord('I'):
            pat         = win._player._pattern
            total_steps = pat._num_bars * pat._num_steps
            win._set_limiters_undo(0, win._track_editor._lim_right)       # Undo (3g4, U3)
            bbt = win._track_editor.fmt_bbt(0, pat._num_steps,
                      max(1, pat._num_steps // pat._num_beats), total_steps)
            win._show_status(f"Limiteur Gauche: {bbt}")
            return True

        # Shift+O : poser le limiteur droit (Out) à la fin du pattern
        if not ctrl and not alt and shift and key == ord('O'):
            pat         = win._player._pattern
            total_steps = pat._num_bars * pat._num_steps
            step        = total_steps - 1
            win._set_limiters_undo(win._track_editor._lim_left, step)    # Undo (3g4, U3)
            bbt = win._track_editor.fmt_bbt(total_steps, pat._num_steps,  # exclu (4d1)
                      max(1, pat._num_steps // pat._num_beats), total_steps)
            win._show_status(f"Limiteur Droit: {bbt}")
            return True

        # i : poser le limiteur gauche (In) à la position courante du playhead
        if not ctrl and not alt and not shift \
                and (ukey in (ord('i'), ord('I')) or key == ord('I')):
            pat  = win._player._pattern
            step = int(win._player._current_offset())
            win._set_limiters_undo(step, win._track_editor._lim_right)    # Undo (3g4, U3)
            bbt  = win._track_editor.fmt_bbt(step, pat._num_steps,
                       max(1, pat._num_steps // pat._num_beats),
                       pat._num_bars * pat._num_steps)
            win._show_status(f"Limiteur Gauche: {bbt}")
            return True

        # o : poser le limiteur droit (Out) à la position courante du playhead
        if not ctrl and not alt and not shift \
                and (ukey in (ord('o'), ord('O')) or key == ord('O')):
            win._right_limiter_here(int(win._player._current_offset()))   # exclu (4d1)
            return True

        return False
