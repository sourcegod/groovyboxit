import wx

from . import menu_bar
from .gtk_listbox import select_with_cursor


class KeymapMixin:
    """MidiEditorWindow — dispatch clavier (_on_key)."""

    def _switch_view_mode(self, mode, message):
        """Ctrl+1 / Ctrl+2. La sélection de l'autre mode est effacée avec
        les limiteurs qu'elle avait posés (Phase 9 étape 25b3, régression
        vue à l'essai) : sinon la nouvelle liste, bornée par ces limiteurs,
        ne montrait plus que les événements sélectionnés. Sans sélection,
        les limiteurs posés par l'utilisateur sont gardés."""
        cleared = bool(self._selected_indices)
        if cleared:
            self._clear_selection()
        self._sel_anchor = None
        self._view_mode = mode
        self._parent._midi_editor_view_mode = mode
        self._refresh()
        self._set_status(message + (", sélection effacée" if cleared else ""))
        # vrai curseur GTK sur la ligne courante de la nouvelle liste, après
        # un court délai (liste refaite d'abord) : Orca la lit sans attendre
        # une flèche (essai de 26b4 ; posé tout de suite, rien n'était lu)
        wx.CallLater(self.MODE_CURSOR_MS, self._show_mode_cursor, mode)

    MODE_CURSOR_MS = 200

    def _show_mode_cursor(self, mode):
        if not self or self._view_mode != mode or not self._events:
            return                         # fenêtre fermée, ou autre mode depuis
        self._skip_listbox_announce = True
        select_with_cursor(self._event_lb, min(self._midi_editor._cur_idx,
                                               len(self._events) - 1))
        self._skip_listbox_announce = False

    def _on_key(self, evt):
        key   = evt.GetKeyCode()
        ukey  = evt.GetUnicodeKey()
        ctrl  = evt.ControlDown()
        shift = evt.ShiftDown()
        alt   = evt.AltDown()

        # Barre de menus (Phase 9 étape 1d1) : Alt+lettre d'un menu, F10 —
        # en tête, car plusieurs raccourcis ci-dessous ne regardent pas Alt
        # (R, o…) ; Alt+I : menu Insertion (Phase 9 étape 29d1, Y12)
        if menu_bar.handle_key(self, evt):
            return

        if key == wx.WXK_ESCAPE:
            self.Close()
            return

        # flèche sans Shift : plage de Shift+flèche oubliée (Phase 9 étape 25b3)
        if not shift and key in (wx.WXK_UP, wx.WXK_DOWN, wx.WXK_LEFT, wx.WXK_RIGHT):
            self._sel_anchor = None

        # Alt+Shift+P : Préférences (Phase 8 étape 10d1, même raccourci que
        # la fenêtre principale), avant les autres usages de P
        if not ctrl and shift and alt and (ukey in (ord('p'), ord('P')) or key == ord('P')):
            self._parent._open_preferences(parent=self, status=self._set_status)
            return

        # Ctrl+Shift+R : Options de l'enregistrement (Phase 8 étape 16b1)
        if ctrl and shift and not alt and key == ord('R'):
            self._parent._open_record_options(parent=self, status=self._set_status)
            return

        # Ctrl+Shift+P : mode Ripple du pattern (Phase 9 étape 30d1, § 30a1 R4)
        if ctrl and shift and not alt and key == ord('P'):
            self._parent._ripple_mode_dialog(parent=self, status=self._set_status)
            return

        # Ctrl+1 : mode notes de la piste courante
        if ctrl and not shift and (ukey == ord('1') or key == ord('1')):
            self._switch_view_mode(self.MODE_NOTES, "Mode : Notes de la piste courante")
            return

        # Ctrl+2 : mode tous les événements
        if ctrl and not shift and (ukey == ord('2') or key == ord('2')):
            self._switch_view_mode(self.MODE_ALL, "Mode : Tous les événements MIDI")
            return

        # ←/→ : navigation entre groupes temporels — MODE_NOTES uniquement ;
        # en MODE_ALL (liste plate, Ctrl+2) la navigation se fait au ↑/↓ seul.
        if not ctrl and not shift and key == wx.WXK_LEFT:
            if self._view_mode == self.MODE_NOTES:
                self._move_left()
            return
        if not ctrl and not shift and key == wx.WXK_RIGHT:
            if self._view_mode == self.MODE_NOTES:
                self._move_right()
            return

        # Shift+←/→ : navigation + sélection du groupe
        if not ctrl and shift and key == wx.WXK_LEFT:
            self._select_move_left()
            return
        if not ctrl and shift and key == wx.WXK_RIGHT:
            self._select_move_right()
            return

        # ↑/↓ : MODE_NOTES = navigation dans l'accord courant (groupée) ;
        # MODE_ALL = navigation événement par événement dans la liste plate
        # (sans regroupement), met à jour l'index affiché en tête de ligne.
        # MODE_ALL : liste plate == exactement la navigation native d'une
        # ListBox (une ligne à la fois), donc on laisse GTK naviguer
        # nativement (evt.Skip()) plutôt que d'appeler SetSelection() par
        # programme — un SetSelection() programmatique sous EVT_CHAR_HOOK
        # (niveau fenêtre) n'est PAS annoncé par Orca pour cette ListBox,
        # même combiné à SetString() (essayé et écarté, cf. mémoire
        # accessibilité), alors que la navigation native déclenche
        # EVT_LISTBOX ET l'annonce Orca correctement (même trick que le
        # clavier virtuel 7f, _on_vk_listbox_select). MODE_NOTES garde la
        # navigation groupée par accord (SetSelection() programmatique
        # nécessaire ici car le comportement diffère du pas-à-pas natif :
        # Haut/Bas reste dans l'accord, Gauche/Droite change de groupe) —
        # annoncée via le canal de secours _set_status (cf. SPECS.md
        # accessibilité).
        # Bip aux bornes des listes natives (Phase 9 étape 25b3, comme la
        # liste des pistes) : GTK ne bouge pas et reste muet.
        if not ctrl and not shift and key in (wx.WXK_UP, wx.WXK_DOWN):
            native = self._vk_lb.HasFocus() or self._view_mode == self.MODE_ALL
            if native:
                lb = self._vk_lb if self._vk_lb.HasFocus() else self._event_lb
                cur, n = lb.GetSelection(), lb.GetCount()
                if (key == wx.WXK_UP and cur <= 0) or (key == wx.WXK_DOWN and cur >= n - 1):
                    wx.Bell()
                else:
                    evt.Skip()
            elif key == wx.WXK_UP:
                self._move_up_in_group()
            else:
                self._move_down_in_group()
            return

        # Shift+↑/↓ : navigation + sélection — MODE_NOTES = regroupée par
        # accord (_select_move_up/down) ; MODE_ALL = liste plate, un
        # événement à la fois (_select_move_up_flat/down_flat).
        if not ctrl and shift and key == wx.WXK_UP:
            if self._view_mode == self.MODE_ALL:
                self._select_move_up_flat()
            else:
                self._select_move_up()
            return
        if not ctrl and shift and key == wx.WXK_DOWN:
            if self._view_mode == self.MODE_ALL:
                self._select_move_down_flat()
            else:
                self._select_move_down()
            return

        # Shift+Espace : ajouter / retirer la ligne du curseur (Phase 9
        # étape 25b3, comme la liste des pistes), avant le transport partagé
        # (Espace = lecture) ; le clavier virtuel garde sa touche
        if (not ctrl and shift and not alt and key == wx.WXK_SPACE
                and not self._vk_lb.HasFocus()):
            self._toggle_cursor_selection()
            return

        # Ctrl+A : sélectionner tout
        if ctrl and not shift and (ukey == ord('a') or ukey == ord('A')):
            self._select_all()
            return

        # Ctrl+Shift+A : désélectionner tout
        if ctrl and shift and (ukey == ord('a') or ukey == ord('A')):
            self._deselect_all()
            return

        # Ctrl+C : copier
        if ctrl and not shift and (ukey == ord('c') or ukey == ord('C')):
            self._copy_events()
            return

        # Ctrl+X : couper
        if ctrl and not shift and (ukey == ord('x') or ukey == ord('X')):
            self._cut_events()
            return

        # Ctrl+V : coller (remplace) ; Shift+V : coller par fusion (29c1, Y7)
        if ctrl and not shift and (ukey == ord('v') or ukey == ord('V')):
            self._paste_events()
            return
        if not ctrl and shift and not alt and (ukey in (ord('v'), ord('V')) or key == ord('V')):
            self._paste_events(merge=True)
            return

        # Ctrl+H : plage des limiteurs seule (Phase 9 étape 29e1, Y13)
        if ctrl and not shift and not alt and (ukey in (ord('h'), ord('H')) or key == ord('H')):
            self._toggle_range_only()
            return

        # Ctrl+D : couper sans silence ; Ctrl+Suppr : effacer sans
        # presse-papier (Phase 9 étape 29c1, § 29a1 Y3, Y4)
        if ctrl and not shift and not alt and (ukey in (ord('d'), ord('D')) or key == ord('D')):
            self._close_events()
            return
        if ctrl and not shift and not alt and key == wx.WXK_DELETE:
            self._erase_events()
            return

        # Ctrl+Z : annuler
        if ctrl and not shift and (ukey == ord('z') or ukey == ord('Z')):
            self._undo_action()
            return

        # Shift+Z : refaire
        if not ctrl and shift and (ukey == ord('z') or ukey == ord('Z')):
            self._redo_action()
            return

        # Ctrl+Shift+Z : historique undo
        if ctrl and shift and (ukey == ord('z') or ukey == ord('Z')):
            self._undo_history_dialog()
            return

        # Entrée sur le clavier virtuel (Phase 9 étape 29f2, § 29f1 Z4) : si
        # GTK la laisse passer jusqu'ici, elle est prise sans Skip, donc sans
        # « row-activated » ensuite (pas de double insertion)
        if (not alt and key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER)
                and self._vk_lb.HasFocus()):
            self._vk_enter(ctrl, shift)
            return

        # Entrée : éditer la note sélectionnée
        if not ctrl and not shift and key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self._edit_note_dialog()
            return

        # Suppr / Backspace : supprimer l'événement sélectionné
        if not ctrl and key in (wx.WXK_DELETE, wx.WXK_BACK):
            self._delete_event()
            return

        # D : dupliquer (accord empilé) + avancer le playhead d'une grille
        # Shift+D : dupliquer sans bouger le playhead (étape 7i)
        if not ctrl and not shift and (ukey == ord('d') or key == ord('D')):
            self._duplicate_event(True)
            return
        if not ctrl and shift and (ukey == ord('d') or key == ord('D')):
            self._duplicate_event(False)
            return

        # Ctrl+I : insérer une note (instrument de la piste) + avancer le
        # playhead d'une grille. Ctrl+U : insérer sans avancer (Alt+I jusqu'à
        # la Phase 9 étape 29d1, Y12 ; Shift+I est pris par le limiteur gauche).
        # Ctrl+Shift+N : dialog note/durée/vélocité (étape 7i ; Ctrl+Shift+I
        # jusqu'à la Phase 9 étape 3g4, § 3g3 R1). Ctrl+Shift+I : Sélection
        # des limiteurs, comme dans la fenêtre principale (R2).
        if ctrl and shift and (ukey in (ord('n'), ord('N')) or key == ord('N')):
            self._insert_dialog()
            return
        # Ctrl+Shift+E : insérer un événement (Phase 9 étape 26b4)
        if ctrl and shift and not alt and (ukey in (ord('e'), ord('E')) or key == ord('E')):
            self._insert_event_dialog()
            return
        if ctrl and shift and (ukey == ord('i') or key == ord('I')):
            if self._parent._limiter_select_dialog(parent=self, status=self._set_status):
                self._refresh_keep_line()               # 30b1, R1
            return
        if ctrl and not shift and (ukey == ord('i') or key == ord('I')):
            self._quick_insert(True)
            return
        if ctrl and not shift and not alt and (ukey in (ord('u'), ord('U')) or key == ord('U')):
            self._quick_insert(False)
            return

        # A : insérer une note entre l'événement courant et le suivant,
        # curseur sur la nouvelle note (étape 7n)
        if not ctrl and not shift and not alt and (ukey == ord('a') or key == ord('A')):
            self._insert_between()
            return

        # Numpad 1/3 : raccourcir/rallonger la durée (KIT/PATCH uniquement)
        if not ctrl and not shift and key == wx.WXK_NUMPAD1:
            self._numpad_shorten()
            return
        if not ctrl and not shift and key == wx.WXK_NUMPAD3:
            self._numpad_lengthen()
            return

        # Numpad 4/6 : reculer/avancer d'une valeur de la grille courante
        if not ctrl and not shift and key == wx.WXK_NUMPAD4:
            self._numpad_move(-1)
            return
        if not ctrl and not shift and key == wx.WXK_NUMPAD6:
            self._numpad_move(1)
            return

        # Numpad 7/9 : vélocité -1/+1
        if not ctrl and not shift and key == wx.WXK_NUMPAD7:
            self._numpad_velocity(-1)
            return
        if not ctrl and not shift and key == wx.WXK_NUMPAD9:
            self._numpad_velocity(1)
            return

        # Numpad 2/8 : ±1 demi-ton ; Ctrl+Numpad 2/8 : ±1 octave
        if not shift and not alt and key == wx.WXK_NUMPAD2:
            self._numpad_pitch(-12 if ctrl else -1)
            return
        if not shift and not alt and key == wx.WXK_NUMPAD8:
            self._numpad_pitch(12 if ctrl else 1)
            return

        # Alt+Numpad 2/8 : ±1 demi-ton sur le clavier virtuel (7f) — raccourci
        # global, utilisable même si la ListBox du clavier virtuel n'a pas le focus.
        # (Shift+Numpad2/8 est impossible à distinguer de Shift+Flèche Bas/Haut :
        # avec Verr. Num actif, Maj+pavé numérique est traduit en touche de
        # navigation au niveau clavier/X11, avant même d'atteindre l'appli.)
        if not ctrl and not shift and alt and key == wx.WXK_NUMPAD2:
            self._vk_move(-1)
            return
        if not ctrl and not shift and alt and key == wx.WXK_NUMPAD8:
            self._vk_move(1)
            return

        # Numpad 0 (aussi Verr. Num éteint) : jouer la sélection, sinon la
        # note ou l'accord du curseur, sans bouger (Phase 9 étape 29f2)
        if not ctrl and not shift and not alt and key in (wx.WXK_NUMPAD0, wx.WXK_NUMPAD_INSERT):
            self._play_current()
            return

        # Numpad 5 : position courante ; Ctrl+Numpad 5 : valeur de grille courante
        if not shift and key == wx.WXK_NUMPAD5:
            if ctrl:
                self._show_grid_value()
            else:
                self._show_cursor_position()
            return

        # Numpad - / + : diminuer/augmenter la valeur de la grille courante
        if not ctrl and not shift and key == wx.WXK_NUMPAD_SUBTRACT:
            self._change_grid_idx(-1)
            return
        if not ctrl and not shift and key == wx.WXK_NUMPAD_ADD:
            self._change_grid_idx(1)
            return

        # R : rafraîchir
        if not ctrl and not shift and (ukey == ord('r') or key == ord('R')):
            self._refresh()
            self._set_status("Rafraîchi")
            return

        # S : solo piste(s)
        if not ctrl and not shift and (ukey == ord('s') or key == ord('S')):
            self._toggle_track_solo()
            return

        # X : mute piste(s)
        if not ctrl and not shift and (ukey == ord('x') or key == ord('X')):
            self._toggle_track_mute()
            return

        # i : limiteur gauche à la position du playhead
        if not ctrl and not shift and (ukey == ord('i') or ukey == ord('I')):
            step = int(self._parent._player._current_offset())
            self._set_lim_left(step)
            return

        # o : limiteur droit à la position du playhead
        if not ctrl and not shift and (ukey == ord('o') or ukey == ord('O')):
            step = int(self._parent._player._current_offset())
            if self._parent._right_limiter_here(            # exclu (Phase 9 étape 4d1)
                    step, status=lambda m: wx.CallAfter(self._set_status, m)):
                self._refresh_keep_line()               # 30b1, R1
            return

        # Alt+Shift+T : dialogue Tempo (même raccourci que la fenêtre
        # principale, Phase 7 étape 19f1) ; la liste est rafraîchie après
        if not ctrl and shift and alt and (ukey in (ord('t'), ord('T')) or key == ord('T')):
            self._parent._tempo_dialog(parent=self)
            self._refresh()
            return

        # Alt+Shift+I : import MIDI dans le pattern courant (même raccourci que
        # la fenêtre principale, Phase 7 étape 18d1) ; testé avant Shift+I,
        # qui ne regarde pas Alt
        if not ctrl and shift and alt and (ukey in (ord('i'), ord('I')) or key == ord('I')):
            self._parent._import_midi(parent=self, status=self._set_status)
            self._refresh()
            return

        # Shift+I : limiteur gauche au début du pattern
        if not ctrl and shift and (ukey == ord('i') or ukey == ord('I')):
            self._set_lim_left(0)
            return

        # Shift+O : limiteur droit à la fin du pattern
        if not ctrl and shift and (ukey == ord('o') or ukey == ord('O')):
            pat  = self._parent._player._pattern
            step = pat._num_bars * pat._num_steps - 1
            self._set_lim_right(step)
            return

        # Home : premier événement de la liste filtrée
        if not ctrl and not shift and key == wx.WXK_HOME:
            self._go_first_event()
            return

        # End : dernier événement de la liste filtrée
        if not ctrl and not shift and key == wx.WXK_END:
            self._go_last_event()
            return

        # Ctrl+Home : réinitialise les limiteurs + premier événement
        if ctrl and not shift and key == wx.WXK_HOME:
            self._reset_lims()
            self._go_first_event()
            return

        # Ctrl+End : réinitialise les limiteurs + dernier événement
        if ctrl and not shift and key == wx.WXK_END:
            self._reset_lims()
            self._go_last_event()
            return

        # Ctrl+Shift+Q : boite de quantisation (même dialog que le pattern)
        if ctrl and shift and (ukey == ord('q') or ukey == ord('Q')):
            self._quantize_dialog()
            return

        # Ctrl+Q : quantiser depuis la grille courante (sans dialog)
        if ctrl and not shift and (ukey == ord('q') or ukey == ord('Q')):
            self._quantize_from_grid()
            return

        # Alt+Shift+Q : quantisation à l'enregistrement (Phase 8 étape 13d2),
        # avant Shift+Q ; le dialogue s'ouvre sur l'éditeur
        if not ctrl and shift and alt and (ukey == ord('q') or ukey == ord('Q')):
            self._parent._record_quantize_dialog(parent=self, status=self._set_status)
            return

        # Shift+Q : quantiser avec les derniers paramètres (sans dialog)
        if not ctrl and shift and (ukey == ord('q') or ukey == ord('Q')):
            self._quantize_with_last_params()
            return

        # Ctrl+Shift+G : boite de résolution de grille (même raccourci que la
        # fenêtre principale) — avant le transport partagé, qui a sa propre
        # version (obsolète) de Ctrl+G/Ctrl+Shift+G.
        if ctrl and shift and (ukey == ord('g') or ukey == ord('G')):
            self._grid_dialog()
            return

        # Ctrl+G : boite "Aller à" (même raccourci que la fenêtre principale)
        if ctrl and not shift and (ukey == ord('g') or ukey == ord('G')):
            self._goto_dialog()
            return

        # Alt+Shift+F : boite de filtre d'événements (même raccourci que la
        # fenêtre principale ; Ctrl+Shift+F avant la Phase 9 étape 11d1)
        if not ctrl and shift and alt and (ukey in (ord('f'), ord('F')) or key == ord('F')):
            self._filter_dialog()
            return

        # Alt+Shift+E : export MIDI du pattern ou du song (même raccourci que
        # la fenêtre principale, Phase 8 étape 4b1) ; dialogs et statut ici
        if not ctrl and shift and alt and (ukey in (ord('e'), ord('E')) or key == ord('E')):
            self._parent._export_midi_choose(parent=self, status=self._set_status)
            return

        # Alt+Shift+W : export audio WAV (même dialogue que la fenêtre
        # principale, Phase 8 étape 15b1) ; dialogs et statut ici ; source
        # Presse-papier = celui des notes de cette fenêtre (§ 1h11 W13)
        if not ctrl and shift and alt and (ukey in (ord('w'), ord('W')) or key == ord('W')):
            self._parent._export_audio_choose(parent=self, status=self._set_status,
                                              editor=True)
            return

        # Transport partagé (Space/P, V, G, Shift+G, PageUp/Down…)
        if self._parent._key_manager.handle_transport(evt):
            pat   = self._parent._player._pattern
            step  = int(self._parent._player._current_offset())
            ns    = pat._num_steps
            spb   = max(1, ns // pat._num_beats)
            total = pat._num_bars * ns
            bbt   = self._parent._track_editor.fmt_bbt(step, ns, spb, total)
            wx.CallAfter(self._set_status, f"Position: {bbt}")
            return

        evt.Skip()
