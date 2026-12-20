import wx


class CtrlHandler:
    """Mixin KeyManager — groupe Ctrl+…"""

    def _handle_ctrl(self, event, ctx):
        win   = self._win
        key   = ctx.key
        shift = ctx.shift
        alt   = ctx.alt

        if not alt and key == ord('Z'):
            if shift:
                win._undo_history_dialog()
            else:
                win._undo_action()
            return True

        # Ctrl++ / Ctrl+- : Traitement > Audio > +3 dB / −3 dB (Phase 9 étape
        # 6d2) ; « + » du clavier principal (Shift+= en français : code « + »
        # ou « = »), « - » (touche 6 en français). Pas le pavé numérique
        # (6d3, demande de l'utilisateur) : Ctrl+« + » / « - » du pavé
        # reste aux pads (banques, octave d'entrée), comme avant
        pad = key in (wx.WXK_NUMPAD_ADD, wx.WXK_NUMPAD_SUBTRACT)
        if not alt and not pad and (ctx.ukey in (ord('+'), ord('='))
                                    or key in (ord('+'), ord('='))):
            win._menu_audio_direct("+3 dB")
            return True
        if not alt and not pad and (ctx.ukey == ord('-') or key == ord('-')
                                    or (not shift and key == ord('6'))):
            win._menu_audio_direct("−3 dB")
            return True

        if not shift and not alt and key == ord('N'):
            win._new_project()
            return True
        if not shift and not alt and key == ord('O'):
            win._open_project()
            return True
        if shift and not alt and key == ord('S'):
            win._save_project_as()
            return True
        if not shift and not alt and key == ord('S'):
            win._save_project()
            return True
        if shift and not alt and key == ord('A'):
            win._track_editor.clear_selection()
            win._set_limiters_undo(None, None)                  # Undo (3g4, U3)
            win._refresh_track_list()
            win._show_status("Sélection effacée | Limiteurs réinitialisés")
            return True
        if not shift and not alt and key == ord('A'):
            pat = win._player._pattern
            n   = pat._num_tracks
            win._track_editor.select_all(n)
            win._set_limiters_undo(0, pat._num_bars * pat._num_steps - 1,
                                   "Limiteurs : plage complète")   # Undo (3g4, U3)
            win._refresh_track_list()
            win._show_status(f"Toutes les pistes sélectionnées ({n}) | Plage complète")
            return True
        if not shift and not alt and key == ord('C'):
            te = win._track_editor
            cur = win._player._cur_track
            te.copy(win._player._pattern, cur)
            tracks = te.get_effective_tracks(cur)
            win._show_status(
                f"Copié: Piste{'s' if len(tracks) > 1 else ''} "
                f"{', '.join(str(i + 1) for i in tracks)}"
            )
            return True
        if not shift and not alt and key == ord('X'):
            te = win._track_editor
            cur = win._player._cur_track
            tracks = te.get_effective_tracks(cur)
            if win._frozen_refused(tracks, "Couper"):        # piste gelée (16g1, G11)
                return True
            win._add_undo(
                f"Effacer grille piste{'s' if len(tracks) > 1 else ''} "
                f"{', '.join(str(i + 1) for i in tracks)}"
            )
            te.erase_grid(win._player._pattern, cur)
            win._refresh_grid()
            win._show_status(
                f"Effacé (grille): Piste{'s' if len(tracks) > 1 else ''} "
                f"{', '.join(str(i + 1) for i in tracks)}"
            )
            return True
        if not shift and not alt and key == ord('V'):
            if win._cur_track_frozen_refused("Coller"):      # piste gelée (16f1, G11)
                return True
            te         = win._track_editor
            cur        = win._player._cur_track
            pat        = win._player._pattern
            cur_offset = int(win._player._current_offset())
            dest_bar   = cur_offset // pat._num_steps
            if te.has_event_clipboard():
                win._add_undo(f"Coller notes Tr{cur + 1} @{cur_offset}")
                n = te.paste_events(pat, cur, cur_offset)
                if n:
                    win._player._compute_offsets()
                    win._refresh_grid()
                    win._show_status(
                        f"{n} note(s) collée(s) — Piste {cur + 1}, Mesure {dest_bar + 1}"
                    )
                else:
                    win._pop_last_undo()
                    win._show_status("Coller: hors limites du pattern")
            elif te.has_clipboard():
                win._add_undo(f"Coller piste {cur + 1}, mesure {dest_bar + 1}")
                if te.paste(pat, cur, dest_bar=dest_bar):
                    win._refresh_grid()
                    win._show_status(
                        f"Collé à partir de la Piste {cur + 1}, Mesure {dest_bar + 1}"
                    )
                else:
                    win._pop_last_undo()
                    win._show_status("Presse-papier vide")
            else:
                win._show_status("Presse-papier vide")
            return True
        if shift and key == ord('W'):
            win._save_pattern_as()
            return True
        if shift and not alt and key == ord('T'):
            # Ajout de pistes (Phase 9 étape 15d1, § 15a D3, D10 : les
            # Propriétés de la piste restent sur Alt+Entrée)
            win._add_tracks_dialog()
            return True
        if not shift and not alt and key == ord('T'):
            win._assign_track_slot()
            return True
        if key == ord('W'):
            win._save_pattern()
            return True
        if not shift and not alt and key == ord('D'):
            te = win._track_editor
            cur = win._player._cur_track
            tracks = te.get_effective_tracks(cur)
            win._add_undo(
                f"Supprimer piste{'s' if len(tracks) > 1 else ''} "
                f"{', '.join(str(i + 1) for i in tracks)}"
            )
            te.cut(win._player._pattern, cur)
            win._refresh_grid()
            win._show_status(
                f"Supprimé: Piste{'s' if len(tracks) > 1 else ''} "
                f"{', '.join(str(i + 1) for i in tracks)}"
            )
            return True
        # Ctrl+F : Paramètres des Effets… ; Ctrl+H : Doubler le pattern
        # (Ctrl+F avant la Phase 9 étape 11d1, § 11a E9)
        if not shift and not alt and key == ord('F'):
            win._effect_params_dialog()
            return True
        if not shift and not alt and key == ord('H'):
            win._add_undo("Doubler pattern")
            if win._player.double_pattern():
                win._refresh_grid()
                win._show_status(f"Pattern doublé: {win._player._pattern._num_bars} mesures")
            else:
                win._show_status("Impossible de doubler (limite atteinte)")
            return True
        if shift and key == ord('E'):
            win._insert_event_dialog()      # 26b4 ; le motif : Traitement > Midi
            return True
        if not shift and key == ord('E'):
            win._apply_quant()
            return True
        if not shift and not alt and key == ord('1'):
            win._set_input_mode("pad")
            return True
        if not shift and not alt and key == ord('2'):
            win._set_input_mode("keyboard")
            return True
        if shift and key == ord('Q'):
            win._quantize_pattern_dialog()
            return True
        if not shift and not alt and key == ord('Q'):
            win._quantize_from_grid()
            return True
        if shift and not alt and key == ord('R'):
            win._open_record_options()      # Ctrl+Shift+R : Options de l'enregistrement (16b1)
            return True
        if not shift and not alt and key == ord('R'):
            mode = win._record_mode()       # le mode des Options (16b1, O1)
            if win._cur_track_frozen_refused(mode.short):   # piste gelée (16f1, G11)
                return True
            if win._cur_track_is_audio() and not win._audio_rec_prepare(
                    replace=mode.replace, mpc=mode.then_overdub):
                return True                 # prise audio (14f1)
            title = "Remplacement" if mode.replace else "Enregistrement"
            win._take_begin(f"{title} piste {win._player._cur_track + 1}")
            win._player.record_pattern_with_count_in(replace=mode.replace,
                                                     then_overdub=mode.then_overdub)
            n = win._player.count_in_bars
            win._refresh_track_list()
            win._show_status(
                f"Count-In: {n} mesure{'s' if n > 1 else ''}..." if n else f"{mode.short}: On"
            )
            return True
        # Ctrl+Bas augmente, Ctrl+Haut diminue, comme les champs (19b1)
        if not shift and not alt and key == wx.WXK_DOWN:
            vol = win._set_master_volume_undo(win._player.volume + 1)
            win._show_status(f"Volume Global: {win.master_volume_text(vol)}")
            return True
        if not shift and not alt and key == wx.WXK_UP:
            vol = win._set_master_volume_undo(win._player.volume - 1)
            win._show_status(f"Volume Global: {win.master_volume_text(vol)}")
            return True
        if not shift and not alt and key == wx.WXK_RIGHT:
            pan = win._set_master_pan_undo(win._player.pan + 1)
            win._show_status(f"Pan Global: {pan}")
            return True
        if not shift and not alt and key == wx.WXK_LEFT:
            pan = win._set_master_pan_undo(win._player.pan - 1)
            win._show_status(f"Pan Global: {pan}")
            return True
        if not shift and not alt and key == wx.WXK_F12:   # Ctrl+F12 : Panic
            win._player.stop_all()
            win._router.panic()
            win._show_status("Panic: All Sounds Off + Reset All Controllers")
            return True
        if not shift and not alt and key == wx.WXK_DELETE:
            te = win._track_editor
            cur = win._player._cur_track
            tracks = te.get_effective_tracks(cur)
            if win._frozen_refused(tracks, "Effacer"):       # piste gelée (16g1, G11)
                return True
            win._add_undo(
                f"Effacer piste{'s' if len(tracks) > 1 else ''} "
                f"{', '.join(str(i + 1) for i in tracks)}"
            )
            te.erase(win._player._pattern, cur)
            win._refresh_grid()
            win._show_status(
                f"Supprimé sans copie: Piste{'s' if len(tracks) > 1 else ''} "
                f"{', '.join(str(i + 1) for i in tracks)}"
            )
            return True
        if not shift and not alt and key == wx.WXK_HOME:   # Ctrl+Début : début absolu
            win._player.goto_start()
            win._show_status(f"Début: {win._player.position_str()}")
            return True
        if not shift and not alt and key == wx.WXK_END:    # Ctrl+Fin : fin absolue
            win._player.goto_end()
            win._show_status(f"Fin: {win._player.position_str()}")
            return True
        if shift and not alt and key == ord('G'):          # Ctrl+Shift+G : Grille
            win._grid_dialog()
            return True
        if shift and not alt and key == ord('I'):         # Ctrl+Shift+I : limiteurs (3g4, R2)
            win._limiter_select_dialog()
            return True
        if shift and not alt and key == ord('L'):         # Ctrl+Shift+L : dialog loop points
            win._loop_select_dialog()
            return True
        if shift and not alt and key == ord('F'):         # Ctrl+Shift+F : Ajouter un effet… (11d1, E9)
            win._add_effect_dialog()
            return True
        if not shift and not alt and key == ord('L'):     # Ctrl+L : loop start à la position courante
            p   = win._player
            pat = p._pattern
            step = int(p._current_offset())
            new_start = None if step == 0 else step
            if new_start != pat._loop_start:             # Undo, Phase 7 étape 15f1 (D5)
                win._add_undo(f"Début de boucle: {p.position_str().split(' / ')[0]}")
            pat._loop_start = new_start
            win._pattern_list[win._cur_pattern_idx]._loop_start = pat._loop_start
            if p.playing or p.clicking or p._note_repeat_active:
                p._wakeup.set()
            win._show_status(f"Boucle début: {win._player.position_str()}")
            return True
        if not shift and not alt and key == ord('G'):     # Ctrl+G : Aller à une position
            win._goto_dialog()
            return True
        if not shift and not alt and key == wx.WXK_SPACE:  # Ctrl+Space : jouer depuis le début
            win._player.goto_start()
            n = getattr(win._player, "count_in_play_bars", 0)    # décompte de lecture (16b1, essai)
            win._player.play_with_count_in() if n else win._player.play_pattern()
            win._show_status(f"Décompte : {n} mesure{'s' if n > 1 else ''}..." if n
                             else f"Play depuis début: {win._player.position_str()}")
            return True
        return False
