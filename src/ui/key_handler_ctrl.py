import wx

from .key_handler_chars import _ripple_rec_begin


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
        # Copier, Couper avec / sans silence, Coller (Phase 9 étape 28d1,
        # docs/DESIGN.md § 28a1 X4-X9 : ui/mw_edit_range.py)
        if not shift and not alt and key == ord('C'):
            win._edit_copy()
            return True
        if not shift and not alt and key == ord('X'):
            win._edit_remove("Couper avec silence")
            return True
        if not shift and not alt and key == ord('V'):
            win._edit_paste()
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
            win._edit_remove("Couper sans silence")      # 28d1, X3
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
        if shift and not alt and key == ord('P'):
            win._ripple_mode_dialog()       # Ctrl+Shift+P : mode Ripple (Phase 9 étape 30d1, R4)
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
            rip = _ripple_rec_begin(win)   # mode Ripple (Phase 9 étape 30e1)
            win._player.record_pattern_with_count_in(replace=mode.replace,
                                                     then_overdub=mode.then_overdub)
            n = win._player.count_in_bars
            win._refresh_track_list()
            win._show_status(
                (f"Count-In: {n} mesure{'s' if n > 1 else ''}..." if n else f"{mode.short}: On")
                + rip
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
            win._edit_remove("Effacer sans presse-papier")   # 28d1, X6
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
