import wx
from pattern import Pattern
import track_effects
from .dialogs import (
    GenRowDialog,
    GridDialog,
    GotoDialog,
    QuantizeDialog,
    SavePatternDialog,
    TrackSelectDialog,
    PatternPropertiesDialog,
    LoopSelectDialog,
    KeyboardHelpDialog,
)


class PatternMixin:
    """Méthodes MainWindow relatives aux patterns : grille, sauvegarde, dialogs."""

    def _refresh_grid(self):
        """Grille de la mesure 1 ; les colonnes au-delà des pas de la mesure
        (3/4 à 1/16 : 12) sont vides et grisées (Phase 7 étape 20d1, S10)."""
        cur_track = self._player._cur_track
        active    = min(self.COLS, self._player._pattern._num_steps)
        for r in range(self.ROWS):
            row = self._player._pattern.grid_row(cur_track, r, 0)
            for c in range(self.COLS):
                cell = self._cells[r][c]
                cell.Enable(c < active)
                cell.SetValue(bool(row[c]) if c < active else False)
        if getattr(self, "_cur_col", 0) >= active:     # curseur ramené dans la mesure
            self._cur_col = active - 1
        self._player._compute_offsets()

    def _on_pattern_select(self, event):
        self._switch_pattern(self._pattern_listbox.GetSelection())

    def _rename_pattern(self):
        """F2 : renomme le pattern courant via un TextEntryDialog."""
        idx = self._cur_pattern_idx
        old = self._pattern_list[idx]._name
        self._add_undo(f"Renommer pattern {idx + 1:02d}")
        dlg = wx.TextEntryDialog(self, f"Nom du pattern {idx + 1:02d}:", "Renommer", old)
        if dlg.ShowModal() == wx.ID_OK:
            name = dlg.GetValue().strip()
            if name == old:
                self._pop_last_undo()
            else:
                self._pattern_list[idx]._name = name
                self._player._pattern._name   = name
                self._refresh_pattern_listbox()
                self._show_status(f"Pattern {idx + 1:02d}: {name or '(sans nom)'}")
        else:
            self._pop_last_undo()
        dlg.Destroy()

    def _pattern_label(self, idx):
        pat = self._pattern_list[idx]
        if pat._name:
            return f"Pat_{idx + 1:02d} - {pat._name}"
        if pat.is_empty():
            return f"Pat_{idx + 1:02d} (Unused)"
        return f"Pat_{idx + 1:02d}"

    def _refresh_pattern_listbox(self):
        """Libellés de la liste des patterns ; seules les lignes changées
        sont réécrites (essai de Phase 9 étape 30d1 : refaire les 99 lignes
        à chaque Ctrl+V en Ripple pouvait faire taire l'annonce d'Orca dans
        la barre d'état, recette § 1.4 de docs/accessibility_orca_gtk.md)."""
        lb = self._pattern_listbox
        labels = [self._pattern_label(i) for i in range(99)]
        if lb.GetCount() != len(labels):
            sel = lb.GetSelection()
            lb.Set(labels)
            lb.SetSelection(sel if sel != wx.NOT_FOUND else 0)
            return
        for i, label in enumerate(labels):
            if lb.GetString(i) != label:
                lb.SetString(i, label)

    def _flush_pattern_to_store(self, pat):
        """Copie l'état courant du player + router dans l'objet Pattern du store."""
        live = self._player._pattern
        pat.copy_from(live)
        pat._bpm           = self._player.bpm
        pat._track_slots   = self._router._track_slots[:]
        pat._track_mutes   = self._router._track_mutes[:]
        pat._track_solos   = self._router._track_solos[:]
        pat._track_volumes = self._router._track_volumes[:]
        pat._track_pans    = self._router._track_pans[:]
        pat._track_channels = self._router._track_channels[:]
        pat._track_midi_outs = self._router._track_midi_outs[:]   # 12b1
        pat._track_midi_ins  = self._router._track_midi_ins[:]
        pat._track_kinds     = self._router._track_kinds[:]       # 14b1
        pat._track_audio_ins = self._router._track_audio_ins[:]
        pat._track_effects   = track_effects.copy_list(self._router._track_effects)  # 11d1
        pat._track_post_fader = self._router._track_post_fader[:]                    # 13d1
        pat._track_frozen     = self._router._track_frozen[:]                        # 16d1

    def _fit_router_tracks(self, pat):
        """Routeur au nombre de pistes du pattern pat (Phase 9 étape 15b1,
        § 15a D1 : un nombre par pattern, revient sur 14a2 P1) ; piste
        courante ramenée dans le pattern. Rien si le routeur ne suit pas de
        nombre de pistes (fakes des tests)."""
        if not hasattr(self._router, "set_num_tracks"):
            return
        n = pat._num_tracks
        self._router.set_num_tracks(n)
        if self._player._cur_track >= n:
            self._player._cur_track = n - 1

    def _apply_pattern_from_store(self, new):
        """Charge un Pattern du store dans le player et le router."""
        self._fit_router_tracks(new)                   # 15b1, D1
        live = self._player._pattern
        live.copy_from(new)
        self._player.set_bpm(new._bpm)
        self._bpm_ctrl.SetValue(int(round(new._bpm)))
        live._looping  = new._looping
        # Boucle du pattern chargé (Phase 9 étape 4c2) : copy_from ne la
        # recopie pas (lecture du song, export : sans boucle de pattern) ;
        # sans ces lignes, changer de pattern ou ouvrir un projet gardait
        # les points de boucle du pattern précédent
        live._loop_start = new._loop_start
        live._loop_end   = new._loop_end
        live._loop_count = new._loop_count
        self._player._loop_remaining = new._loop_count
        self._player.voice_manager.from_list(new._voices)
        self._router._track_slots[:]   = new._track_slots
        self._router._track_mutes[:]   = new._track_mutes
        self._router._track_solos[:]   = new._track_solos
        self._router._track_volumes[:] = new._track_volumes
        self._router._track_pans[:]    = new._track_pans
        self._router._track_channels[:] = new._track_channels
        self._router._track_midi_outs[:] = new._track_midi_outs   # 12b1, T8
        self._router._track_midi_ins[:]  = new._track_midi_ins
        self._router._track_kinds[:]     = new._track_kinds          # 14b1
        self._router._track_audio_ins[:] = new._track_audio_ins
        self._router._track_effects[:]   = track_effects.copy_list(new._track_effects)  # 11d1
        self._router._track_post_fader[:] = new._track_post_fader                       # 13d1
        self._router._track_frozen[:]     = new._track_frozen                           # 16d1
        self._router.rack_mode = new._rack_mode        # Phase 8 étape 5b1, M13
        self._router.set_playback_kb(new._kb_scale, new._kb_root_midi)
        self._set_kb_play_root(new._kb_root_midi)       # Phase 8 étape 9b2
        self._warn_track_midi_outs()                    # port absent : son interne (T10)
        # instruments des canaux de banque à la position courante (17f1, § 17e3 O4)
        self._router.chase(live._tape, self._player._current_offset())
        if new._rack_mode:
            self._apply_rack_kit(live._tape)            # M6, M12
        # voix en cours aux volumes et pans rétablis : Ctrl+Z d'Alt+Haut,
        # changement de pattern (Phase 8 étape 18c1, essai en vraie fenêtre)
        self._router.refresh_track_voices()

    def _play_toggle(self):
        """Bascule lecture / arrêt (utilisé comme callback par les dialogs de propriétés)."""
        if self._player.playing:
            self._player.stop_pattern()
        else:
            self._player.play_pattern()

    def _switch_pattern(self, idx):
        if getattr(self, "_ripple_rec", None) is not None and idx != self._cur_pattern_idx:
            # prise en Ripple (Phase 9 étape 30e1) : la suite mise de côté
            # appartient au pattern quitté ; la prise s'y arrête et la suite
            # revient décalée avant le changement
            self._player.stop_record()
            self._take_end_if_idle()
        cur = self._pattern_list[self._cur_pattern_idx]
        cur._voices = self._player.voice_manager.to_list()
        self._flush_pattern_to_store(cur)
        self._pattern_cache_dirty.add(self._cur_pattern_idx)  # ancien courant flushé
        changed = idx != self._cur_pattern_idx
        self._cur_pattern_idx = idx
        new = self._pattern_list[idx]
        was_rack = cur._rack_mode
        # clips audio de l'ancien pattern coupés (Phase 9 étape 4c2, essai :
        # ils continuaient sur le pattern suivant) ; ceux du nouveau
        # reprennent au rappel suivant, comme après un Undo (14f1)
        stop_clips = getattr(self._router, "stop_audio_clips", None)
        if stop_clips is not None and changed:
            stop_clips()
        self._apply_pattern_from_store(new)
        self._player._compute_offsets()
        if was_rack or new._rack_mode:              # slot courant du canal (5d1, M16)
            self._follow_track_slot()
        self._refresh_grid()
        self._refresh_all_voice_display()
        self._refresh_track_list()
        self._refresh_pad_list()
        self._show_status(f"Pattern {idx + 1:02d}"
                          + (" — mode Rack 16 canaux" if new._rack_mode else ""))
        if new._rack_mode:                          # avertissements après le titre (M6)
            self._apply_rack_kit(self._player._pattern._tape)

    def _save_pattern(self):
        self._add_undo(f"Sauvegarder pattern {self._cur_pattern_idx + 1:02d}")
        pat = self._pattern_list[self._cur_pattern_idx]
        self._flush_pattern_to_store(pat)
        self._refresh_pattern_listbox()
        self._show_status(f"Pattern {self._cur_pattern_idx + 1:02d} sauvegardé")

    def _save_pattern_as(self):
        cur_name = self._pattern_list[self._cur_pattern_idx]._name
        dlg = SavePatternDialog(self, self._cur_pattern_idx, cur_name)
        if dlg.ShowModal() == wx.ID_OK:
            idx  = dlg.get_selection()
            name = dlg.get_name()
            self._add_undo(f"Dupliquer pattern → {idx + 1:02d}")
            pat  = self._pattern_list[idx]
            pat._name = name
            self._flush_pattern_to_store(pat)
            # mode Ripple du pattern dupliqué (Phase 9 étape 30d1, § 30a1 R3)
            pat._ripple = getattr(self._pattern_list[self._cur_pattern_idx], "_ripple", "off")
            self._pattern_cache_dirty.add(idx)   # slot cible modifié hors du courant
            self._refresh_pattern_listbox()
            self._show_status(f"Pattern {idx + 1:02d} dupliqué")
        dlg.Destroy()

    def _on_quant_select(self, event):
        self._player.quant_idx = self._quant_list.GetSelection()
        self._apply_quant()

    def _apply_quant(self):
        row       = self._cur_row
        quant_idx = self._quant_list.GetSelection()
        self._player.quant_idx = quant_idx
        self._add_undo(f"Quant ligne {row + 1}")
        self._player.apply_quant_row(quant_idx, row)
        pad = self._player._pattern.grid_row(self._player._cur_track, row, 0)
        for c in range(self.COLS):
            self._cells[row][c].SetValue(bool(pad[c]))
        self._show_status(f"Ligne {row + 1}: {Pattern.QUANT_LIST[quant_idx]} coché")

    def _quantize_pattern(self):
        self._add_undo("Quantiser pattern")
        self._player.apply_quant_to_pattern(**self._player.quant_kwargs())   # 13d1
        self._refresh_grid()
        self._show_status(f"Pattern quantisé: {Pattern.QUANT_LIST[self._player.quant_idx]}")

    def _quantize_from_grid(self):
        p = self._player
        _, kind, val = Pattern.GRID_RESOLUTIONS[p._grid_idx]
        res = Pattern.QUANT_STEPS.index(val) if kind == "snaps" and val in Pattern.QUANT_STEPS else -1
        if res < 0:
            self._show_status("Ctrl+Q : résolution de grille incompatible")
            return
        self._add_undo("Quantiser pattern (grille)")
        p.apply_quant_to_pattern(
            res,
            **p.quant_kwargs(),             # 13d1 : doublons, vélocité (V9)
        )
        p._compute_offsets()
        self._refresh_grid()
        self._show_status(f"Pattern quantisé (grille) : {Pattern.QUANT_LIST[res]}")

    def _quantize_with_last_params(self):
        p = self._player
        res = p._quant_res_idx
        if res == -2:
            _, kind, val = Pattern.GRID_RESOLUTIONS[p._grid_idx]
            res = Pattern.QUANT_STEPS.index(val) if kind == "snaps" and val in Pattern.QUANT_STEPS else -1
        if res < 0:
            self._show_status("Shift+Q : aucune résolution de quantisation mémorisée")
            return
        self._add_undo("Quantiser pattern (derniers params)")
        p.apply_quant_to_pattern(
            res,
            **p.quant_kwargs(),             # 13d1 : doublons, vélocité (V9)
        )
        p._compute_offsets()
        self._refresh_grid()
        self._show_status(f"Pattern quantisé : {Pattern.QUANT_LIST[res]}")

    def _gen_row_dialog(self):
        dlg    = GenRowDialog(self, self._cur_row, self._player.quant_idx, self.ROWS)
        result = dlg.ShowModal()
        if result in (wx.ID_OK, wx.ID_APPLY):
            row       = dlg.get_row()
            quant_idx = dlg.get_quant_idx()
            self._player.quant_idx = quant_idx
            self._quant_list.SetSelection(quant_idx)
            if result == wx.ID_APPLY:
                self._add_undo(f"Générer ligne {row + 1}")
                self._player.apply_quant_row(quant_idx, row)
                pad = self._player._pattern.grid_row(self._player._cur_track, row, 0)
                for c in range(self.COLS):
                    self._cells[row][c].SetValue(bool(pad[c]))
                self._show_status(
                    f"Ligne {row + 1}: {Pattern.QUANT_LIST[quant_idx]} généré"
                )
            else:
                self._show_status(
                    f"Défaut: ligne {row + 1}, quant {Pattern.QUANT_LIST[quant_idx]}"
                )
        dlg.Destroy()

    def _goto_dialog(self):
        p   = self._player
        pat = p._pattern
        dlg = GotoDialog(
            self,
            step_idx      = int(p._current_offset()),
            num_bars      = pat._num_bars,
            num_beats     = pat._num_beats,
            num_steps     = pat._num_steps,
            step_duration = p.step_duration,
            tempo_map     = p.tempo_map(),          # 19d1
        )
        if dlg.ShowModal() == wx.ID_OK:
            p._go_to_offset(dlg.get_offset())
            # annonce de la position (essai de Phase 9 étape 30d1 : rien dans
            # la barre d'état après Ctrl+G), après le retour du focus
            wx.CallLater(250, lambda: self and self._show_status(f"Position: {p.position_str()}"))
        dlg.Destroy()

    def _loop_select_dialog(self):
        p   = self._player
        pat = p._pattern
        te  = self._track_editor
        dlg = LoopSelectDialog(
            self,
            num_bars       = pat._num_bars,
            num_beats      = pat._num_beats,
            num_steps      = pat._num_steps,
            cur_step       = int(p._current_offset()),
            loop_start     = pat._loop_start,
            loop_end       = pat._loop_end,
            loop_count     = pat._loop_count,
            looping        = pat._looping,
            lim_left       = te._lim_left,
            lim_right      = te._lim_right,
            on_play_toggle = self._play_toggle,
        )
        if dlg.ShowModal() == wx.ID_OK:
            ls      = dlg.get_loop_start()
            le      = dlg.get_loop_end()
            lc      = dlg.get_loop_count()
            looping = dlg.get_looping()
            # Undo seulement si une valeur change (Phase 7 étape 15f1, D5) :
            # le dialogue n'applique rien avant Ok, rien à retirer si Annuler.
            if (ls, le, lc, looping) != (pat._loop_start, pat._loop_end,
                                         pat._loop_count, pat._looping):
                self._add_undo("Boucle du pattern")
            pat._loop_start = ls
            pat._loop_end   = le
            pat._loop_count = lc
            pat._looping    = looping
            p._loop_remaining = lc
            saved = self._pattern_list[self._cur_pattern_idx]
            saved._loop_start = ls
            saved._loop_end   = le
            saved._loop_count = lc
            saved._looping    = looping
            if p.playing or p.clicking or p._note_repeat_active:
                p._wakeup.set()
            total = pat._num_bars * pat._num_steps
            start_str = dlg._fmt_bbt(ls if ls is not None else 0)
            end_str   = dlg._fmt_end(le if le is not None else total)     # exclue (4b1)
            rep_str   = f"{lc} fois" if lc else "infini"
            loop_str  = "On" if looping else "Off"
            self._show_status(
                f"Boucle [{loop_str}]: {start_str} → {end_str} | {rep_str}"
            )
        dlg.Destroy()

    def _track_select_dialog(self):
        p   = self._player
        pat = p._pattern
        track_labels = [
            f"Track {i + 1:02d} — {self._router.slot_name(i)}"
            for i in range(pat._num_tracks)
        ]
        te  = self._track_editor
        dlg = TrackSelectDialog(
            self,
            num_tracks   = pat._num_tracks,
            sel_tracks   = te._sel_tracks,
            track_labels = track_labels,
            num_bars     = pat._num_bars,
            num_beats    = pat._num_beats,
            num_steps    = pat._num_steps,
            cur_step     = int(p._current_offset()),
            lim_left     = te._lim_left,
            lim_right    = te._lim_right,
        )
        if dlg.ShowModal() == wx.ID_OK:
            new_sel = dlg.get_sel_tracks()
            te._sel_tracks = new_sel
            self._refresh_track_list()
            start = dlg.get_start_step()
            end   = dlg.get_end_step()                 # exclue (Phase 9 étape 4d1)
            if end < start:
                start, end = end, start
            end = max(end, start + 1)                  # au moins un pas
            self._set_limiters_undo(start, end - 1)    # Undo (Phase 9 étape 3g4, U3)
            sel = sorted(new_sel)
            msg_tracks = (
                f"Piste{'s' if len(sel) > 1 else ''} {', '.join(str(i+1) for i in sel)}"
                if sel else "Aucune piste"
            )
            self._show_status(
                f"Sélection : {msg_tracks} | {dlg._fmt_bbt(start)} → {dlg._bbt_end.fmt(end)}"
            )
        dlg.Destroy()

    def _show_keyboard_help(self):
        dlg = KeyboardHelpDialog(self)
        dlg.ShowModal()
        dlg.Destroy()

    def _grid_dialog(self):
        old_idx = self._player._grid_idx
        dlg = GridDialog(self, old_idx)
        if dlg.ShowModal() == wx.ID_OK:
            new_idx = dlg.get_grid_idx()
            if new_idx != old_idx:
                self._add_undo(f"Grille : {Pattern.GRID_LABELS[old_idx]} → {Pattern.GRID_LABELS[new_idx]}")
                self._player._grid_idx = new_idx
            label = Pattern.GRID_LABELS[self._player._grid_idx]
            self._show_status(f"Grille : {label}")
        dlg.Destroy()

    def _record_quantize_dialog(self, parent=None, status=None):
        """Alt+Shift+Q (Phase 8 étape 13d2) : réglages de la quantisation à
        l'enregistrement — même dialogue que Ctrl+Shift+Q en mode
        « enregistrement » : Ok mémorise, aucune note existante n'est
        touchée. Undo (demande de l'essai de 13d2) : posé avant le dialogue,
        retiré si Annuler ou rien de changé ; les réglages font partie de
        l'état gardé par l'Undo (quant_params « record »)."""
        p   = self._player
        say = status or self._show_status
        keys = ("_quant_in_recording", "_rq_res_idx", "_rq_force_idx", "_rq_swing_idx",
                "_rq_window_idx", "_rq_direction_idx", "_rq_dedupe", "_rq_velocity",
                "_rq_velocity_value")
        before = tuple(getattr(p, k) for k in keys)
        self._add_undo("Quantisation à l'enregistrement")
        dlg = QuantizeDialog(parent or self, record=True, enabled=p._quant_in_recording,
                             res_idx=p._rq_res_idx, force_idx=p._rq_force_idx,
                             swing_idx=p._rq_swing_idx, window_idx=p._rq_window_idx,
                             direction_idx=p._rq_direction_idx,
                             remove_duplicates=p._rq_dedupe,
                             quant_velocity=p._rq_velocity,
                             velocity_value=p._rq_velocity_value)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                self._pop_last_undo()
                say("Quantisation à l'enregistrement : inchangée")
                return
            p._quant_in_recording = dlg.get_enabled()
            p._rq_res_idx         = dlg.get_resolution()
            p._rq_force_idx       = dlg.get_force_idx()
            p._rq_swing_idx       = dlg.get_swing_idx()
            p._rq_window_idx      = dlg.get_window_idx()
            p._rq_direction_idx   = dlg.get_direction_idx()
            p._rq_dedupe          = dlg.get_remove_duplicates()
            p._rq_velocity        = dlg.get_quant_velocity()
            p._rq_velocity_value  = dlg.get_velocity_value()
        finally:
            dlg.Destroy()
        if tuple(getattr(p, k) for k in keys) == before:
            self._pop_last_undo()
            say("Quantisation à l'enregistrement : inchangée")
            return
        if not p._quant_in_recording:
            say("Quantisation à l'enregistrement : désactivée")
            return
        res = p._record_quant_res()
        label = Pattern.QUANT_LIST[res] if res >= 0 else "aucune résolution"
        say(f"Quantisation à l'enregistrement : {label}"
            + (", doublons enlevés" if p._rq_dedupe else "")
            + (f", vélocité {p._rq_velocity_value}" if p._rq_velocity else ""))

    def _quantize_pattern_dialog(self):
        p        = self._player
        old_snap = (p._quant_res_idx, p._quant_force_idx, p._quant_swing_idx,
                    p._quant_window_idx, p._quant_starts, p._quant_durations,
                    p._quant_direction_idx, p._quant_dedupe, p._quant_velocity,
                    p._quant_velocity_value)
        dlg = QuantizeDialog(self,
                             res_idx        = p._quant_res_idx,
                             force_idx      = p._quant_force_idx,
                             swing_idx      = p._quant_swing_idx,
                             window_idx     = p._quant_window_idx,
                             quant_starts   = p._quant_starts,
                             quant_durations= p._quant_durations,
                             direction_idx  = p._quant_direction_idx,
                             remove_duplicates = p._quant_dedupe,
                             quant_velocity    = p._quant_velocity,
                             velocity_value    = p._quant_velocity_value)
        result = dlg.ShowModal()
        if result in (wx.ID_OK, wx.ID_APPLY):
            p._quant_res_idx       = dlg.get_resolution()
            p._quant_force_idx     = dlg.get_force_idx()
            p._quant_swing_idx     = dlg.get_swing_idx()
            p._quant_window_idx    = dlg.get_window_idx()
            p._quant_starts        = dlg.get_quant_starts()
            p._quant_durations     = dlg.get_quant_durations()
            p._quant_direction_idx = dlg.get_direction_idx()
            p._quant_dedupe        = dlg.get_remove_duplicates()      # 13d1
            p._quant_velocity      = dlg.get_quant_velocity()
            p._quant_velocity_value = dlg.get_velocity_value()
            new_snap = (p._quant_res_idx, p._quant_force_idx, p._quant_swing_idx,
                        p._quant_window_idx, p._quant_starts, p._quant_durations,
                        p._quant_direction_idx)
            # Résoudre la résolution effective (Grille courante → QUANT_STEPS)
            res = p._quant_res_idx
            if res == -2:   # Grille courante
                _, kind, val = Pattern.GRID_RESOLUTIONS[p._grid_idx]
                res = Pattern.QUANT_STEPS.index(val) if kind == "snaps" and val in Pattern.QUANT_STEPS else -1
            if result == wx.ID_APPLY and res >= 0:
                self._add_undo("Quantiser pattern")
            elif result == wx.ID_OK and new_snap != old_snap:
                self._add_undo("Paramètres quantisation modifiés")
                self._player.apply_quant_to_pattern(
                    res,
                    **p.quant_kwargs(),             # 13d1 : doublons, vélocité (V9)
                )
                self._player._compute_offsets()
                self._refresh_grid()
                self._show_status(f"Pattern quantisé : {Pattern.QUANT_LIST[res]}")
            elif res >= 0:
                self._show_status(f"Quantisation mémorisée : {Pattern.QUANT_LIST[res]}")
            else:
                self._show_status("Quantisation : aucune résolution sélectionnée")
        dlg.Destroy()

    def _pattern_properties_dialog(self):
        pat  = self._pattern_list[self._cur_pattern_idx]
        live = self._player._pattern
        dlg  = PatternPropertiesDialog(
            self,
            self._cur_pattern_idx,
            pat._name,
            pat._start_bar,
            live._num_bars,
            live._num_steps,
            pat._looping,
            Pattern.MAX_BARS,
            Pattern.VALID_RESOLUTIONS,
            on_play_toggle=self._play_toggle,
            num_beats=live._num_beats,              # signature (Phase 7 étape 20d1)
            denominator=live._denumerator,
            tempo=self._player.bpm,                 # tempo de départ (20e3)
            on_tempo_change=self._preview_properties_tempo,
            on_signature_change=self._preview_properties_signature,
            rack_mode=live._rack_mode,              # Phase 8 étape 5d1, M2
        )
        # Tempos d'origine, rétablis avant l'Undo (Ok) ou à l'annulation :
        # le champ Tempo s'entend en direct (20e3)
        self._tempo_origin = (self._player.bpm, list(live._tempo_changes))
        self._sig_origin   = (live._num_beats, live._denumerator,
                              live._num_steps, live._num_bars)
        result = dlg.ShowModal()
        self._restore_properties_tempo()
        self._restore_properties_signature()
        if result == wx.ID_OK:
            name      = dlg.get_name()
            start_bar = dlg.get_start_bar()
            num_bars  = dlg.get_num_bars()
            num_steps = dlg.get_num_steps()
            num_beats = dlg.get_num_beats()
            den       = dlg.get_denominator()
            looping   = dlg.get_looping()
            action    = dlg.get_action()
            tempo     = dlg.get_tempo()
            rack_mode = dlg.get_rack_mode()
            rack_changed = rack_mode != live._rack_mode
            sig_label = f"{num_beats}/{den}, résolution 1/{dlg.get_resolution()}"
            pat._name      = name
            pat._start_bar = start_bar
            pat._looping   = looping
            live._looping  = looping
            if action == "Nouveau":
                self._add_undo(f"Nouveau pattern {self._cur_pattern_idx + 1:02d}")
                for p_ in (pat, live):              # pattern neuf dans la signature choisie
                    p_._num_beats, p_._denumerator = num_beats, den
                    p_.new_pattern(num_bars, num_steps)
                self._player._update_step_duration()
                self._player._compute_offsets()
                self._refresh_grid()
                self._show_status(f"Pattern {self._cur_pattern_idx + 1:02d}: nouveau — {sig_label}")
            elif action == "Doubler":
                self._add_undo(f"Doubler pattern {self._cur_pattern_idx + 1:02d}")
                if self._player.double_pattern():
                    pat.copy_from(live)
                    self._refresh_grid()
                    self._show_status(
                        f"Pattern {self._cur_pattern_idx + 1:02d}: doublé — {live._num_bars} mesures"
                    )
                else:
                    self._show_status("Impossible de doubler (limite atteinte)")
            elif action == "Diviser par 2":
                self._add_undo(f"Diviser pattern {self._cur_pattern_idx + 1:02d}")
                if self._player.halve_pattern():
                    pat.copy_from(live)
                    self._refresh_grid()
                    self._show_status(
                        f"Pattern {self._cur_pattern_idx + 1:02d}: divisé — {live._num_bars} mesures"
                    )
                else:
                    self._show_status("Impossible de diviser (1 mesure minimum)")
            else:
                same_size = (num_bars, num_steps, num_beats, den) == (
                    live._num_bars, live._num_steps, live._num_beats, live._denumerator)
                if rack_changed and same_size:      # seul le mode change (M2)
                    self._add_undo(f"Mode Rack pattern {self._cur_pattern_idx + 1:02d} : "
                                   + ("activé" if rack_mode else "désactivé"))
                else:
                    self._add_undo(f"Redimensionner pattern {self._cur_pattern_idx + 1:02d}")
                # Signature d'abord, notes gardées en place (S3, S7), puis
                # longueur et résolution (resize, comportement inchangé)
                if (num_beats, den) != (live._num_beats, live._denumerator):
                    live.set_signature(num_beats, den)
                self._resize_live_pattern(num_bars, num_steps)
                self._refresh_grid()
                self._show_status(f"Pattern {self._cur_pattern_idx + 1:02d}: mis à jour — {sig_label}")
            if tempo is not None:
                self._apply_properties_tempo(tempo, action)
            if rack_changed:                        # après l'Undo de l'action (M2)
                self._set_rack_mode(rack_mode)
            self._refresh_pattern_listbox()
        dlg.Destroy()

    def _set_rack_mode(self, on):
        """Mode Rack 16 canaux du pattern courant (Phase 8 étape 5d1,
        docs/DESIGN.md § 5a M2) : pattern du store et pattern joué, routeur,
        poursuite à la position courante, kit du pattern, slot courant et
        libellés des pistes."""
        pat  = self._pattern_list[self._cur_pattern_idx]
        live = self._player._pattern
        pat._rack_mode = live._rack_mode = bool(on)
        self._pattern_cache_dirty.add(self._cur_pattern_idx)
        self._router.stop_all_synth_voices()
        self._router.rack_mode = bool(on)
        self._router.chase(live._tape, self._player._current_offset())
        msg = (f"Pattern {self._cur_pattern_idx + 1:02d}: mode Rack 16 canaux "
               + ("activé — le canal N joue le slot N" if on else "désactivé"))
        self._show_status(msg)
        self._follow_track_slot()                   # slot, préécoute ou kit de la piste courante
        if on:
            self._apply_rack_kit(live._tape)        # kit du pattern, avertissements (M6)

    def _preview_properties_tempo(self, tempo):
        """Champ Tempo modifié, dialogue ouvert : tous les tempos d'origine
        dans la même proportion, entendus aussitôt (click et lecture)."""
        start, _changes = self._tempo_origin
        self._restore_properties_tempo()
        self._player.scale_tempos(tempo / start)

    def _restore_properties_tempo(self):
        """Tempos d'origine (avant l'ouverture du dialogue), position gardée."""
        start, changes = self._tempo_origin
        player = self._player
        if (player.bpm, player._pattern._tempo_changes) != (start, changes):
            player.set_bpm(start)
            player._pattern._tempo_changes = list(changes)

    def _preview_properties_signature(self, num_beats, denominator):
        """Signature modifiée, dialogue ouvert : appliquée aussitôt (notes en
        place, S3) ; le click et la grille suivent. Annuler la rétablit."""
        self._restore_properties_signature()
        if self._player._pattern.set_signature(num_beats, denominator):
            self._after_signature_preview()

    def _restore_properties_signature(self):
        """Signature, pas par mesure et mesures d'origine, remis tels quels
        (un aller-retour par set_signature pourrait ajouter une mesure)."""
        live = self._player._pattern
        if (live._num_beats, live._denumerator, live._num_steps, live._num_bars) \
                != self._sig_origin:
            (live._num_beats, live._denumerator,
             live._num_steps, live._num_bars) = self._sig_origin
            self._after_signature_preview()

    def _after_signature_preview(self):
        self._player._update_step_duration()
        self._player._compute_offsets()          # réveille le thread de lecture
        self._refresh_grid()

    def _apply_properties_tempo(self, tempo, action):
        """Champ Tempo des propriétés (Phase 7 étape 20e3, § 20e2 P1-P3) :
        « Nouveau » → tempo unique ; sinon tous les tempos dans la même
        proportion que le départ. Sous l'Undo déjà posé par l'action."""
        player = self._player
        if action == "Nouveau":
            player.set_bpm(tempo)
        else:
            player.scale_tempos(tempo / player.bpm)
        store = self._pattern_list[self._cur_pattern_idx]
        store._bpm = player.bpm
        store._tempo_changes = list(player._pattern._tempo_changes)
        if hasattr(self, "_update_bpm_display"):
            self._update_bpm_display()
        self._show_status(f"Pattern {self._cur_pattern_idx + 1:02d}: tempo {tempo} BPM"
                          + ("" if action == "Nouveau" else ", tous les tempos en proportion"))

    def _resize_live_pattern(self, num_bars, num_steps):
        live = self._player._pattern
        live.resize(num_bars, num_steps)
        self._player._update_step_duration()
        self._pattern_list[self._cur_pattern_idx].copy_from(live)
        self._player._compute_offsets()
