import wx


class DeleteClipboardMixin:
    """MidiEditorWindow — suppression, limiteurs et presse-papier d'événements."""

    # Types supprimables depuis l'interface (Phase 7 étape 7b1 : CC, Program
    # Change et Pitch Bend rejoignent les notes).
    _DELETABLE_TYPES = ("note", "cc", "pgm", "bend", "tempo")     # tempo : 19f1

    @staticmethod
    def _deleted_name(e):
        """Nom d'un événement non-note pour les messages de suppression."""
        if e["type"] == "cc":
            return f"CC#{e.get('cc_num')}"
        if e["type"] == "pgm":
            return "Program Change"
        if e["type"] == "tempo":
            return "Tempo"
        return "Pitch Bend"

    def _delete_event(self):
        if not self._events:
            return
        pat = self._parent._player._pattern
        cur = self._midi_editor._cur_idx

        # Mode Ripple (Phase 9 étape 30d1, § 30a1 R9) : la sélection, sinon
        # la ligne du curseur ; la plage qu'elles couvrent est retirée et la
        # suite recule (les lignes Tempo gardent leur Suppr)
        ripple_on = getattr(self._parent, "_ripple_on", None)
        if ripple_on is not None and ripple_on():
            if self._selected_indices:
                lines = [self._events[i] for i in sorted(self._selected_indices)
                         if i < len(self._events)
                         and self._events[i].get("type") in ("note", "cc", "pgm", "bend")]
            else:
                line = self._events[min(cur, len(self._events) - 1)]
                lines = [line] if line.get("type") in ("note", "cc", "pgm", "bend") else []
            if lines:
                self._parent._edit_editor_delete(self, lines)
                return

        if self._selected_indices:
            # Supprimer tous les événements sélectionnés, quel que soit leur
            # type (notes, CC, Program Change, Pitch Bend)
            targets = [self._events[i] for i in sorted(self._selected_indices)
                       if self._events[i].get("type") in self._DELETABLE_TYPES]
            if not targets:
                self._set_status("Aucun événement sélectionné supprimable")
                return
            only_notes = all(e["type"] == "note" for e in targets)
            if only_notes:
                self._add_undo(f"Suppr {len(targets)} note(s) sélectionnée(s)")
            else:
                self._add_undo(f"Suppr {len(targets)} événement(s) sélectionné(s)")
            deleted = self._midi_editor.delete_events(pat, targets)
            if deleted:
                self._parent._player._compute_offsets()
                if any(e["type"] == "tempo" for e in targets):     # 19f1
                    self._parent._update_bpm_display()
                self._clear_selection()
                self._midi_editor._cur_idx = max(0, cur - deleted)
                self._refresh()
                if only_notes:
                    self._set_status(f"{deleted} note(s) supprimée(s)")
                else:
                    self._set_status(f"{deleted} événement(s) supprimé(s)")
            else:
                self._parent._pop_last_undo()
            return

        cur_ev = self._events[min(cur, len(self._events) - 1)]
        if cur_ev.get("type") == "tempo":
            # Ligne Tempo (19f1, T9) : Undo et position par la fenêtre
            # principale ; le départ ne se supprime pas
            if cur_ev.get("tempo_idx", -1) < 0:
                wx.Bell()
                self._set_status("Le tempo de départ ne se supprime pas")
                return
            if self._parent._tempo_delete(cur_ev["tempo_idx"]):
                self._midi_editor._cur_idx = max(0, cur - 1)
                self._refresh()
                self._set_status("Tempo supprimé")
            return
        if cur_ev.get("type") in ("cc", "pgm", "bend"):
            # CC / Program Change / Pitch Bend sous le curseur : cet
            # événement seul (comme Entrée, qui édite la ligne courante)
            name = self._deleted_name(cur_ev)
            self._add_undo(
                f"Suppr {name} Tr{cur_ev['track']+1} B{cur_ev['bar']+1}:S{cur_ev['step']+1}"
            )
            if self._midi_editor.delete_events(pat, [cur_ev]):
                self._parent._player._compute_offsets()
                self._midi_editor._cur_idx = max(0, cur - 1)
                self._refresh()
                self._set_status(f"{name} supprimé")
            else:
                self._parent._pop_last_undo()
            return

        # Note sous le curseur : cette note seule (Phase 9 étape 29c1, essai
        # de l'utilisateur ; avant : l'accord entier du curseur)
        if cur_ev.get("type") != "note":
            self._set_status("Suppression non disponible pour ce type")
            return
        self._add_undo(
            f"Suppr note Tr{cur_ev['track']+1} B{cur_ev['bar']+1}:S{cur_ev['step']+1}"
        )
        if self._midi_editor.delete_events(pat, [cur_ev]):
            self._parent._player._compute_offsets()
            self._midi_editor._cur_idx = max(0, min(cur, len(self._events) - 2))
            self._refresh()
            self._set_status("Note supprimée")
        else:
            self._parent._pop_last_undo()

    # ------------------------------------------------------------------
    # Limiteurs (délégation vers TrackEditor du parent)
    # ------------------------------------------------------------------

    def _lim_bbt(self, step):
        pat   = self._parent._player._pattern
        ns    = pat._num_steps
        spb   = max(1, ns // pat._num_beats)
        total = pat._num_bars * ns
        return self._parent._track_editor.fmt_bbt(step, ns, spb, total)

    # Une entrée d'Undo par commande (Phase 9 étape 3g4, § 3g2 U3)
    def _set_lim_left(self, step):
        te = self._parent._track_editor
        self._parent._set_limiters_undo(step, te._lim_right)
        self._refresh_keep_line()                       # 30b1, R1
        wx.CallAfter(self._set_status, f"Limiteur Gauche: {self._lim_bbt(step)}")

    def _set_lim_right(self, step):
        te = self._parent._track_editor
        self._parent._set_limiters_undo(te._lim_left, step)
        self._refresh_keep_line()                       # 30b1, R1
        wx.CallAfter(self._set_status, f"Limiteur Droit: {self._lim_bbt(step + 1)}")   # 4d1

    def _reset_lims(self):
        self._parent._set_limiters_undo(None, None)
        self._refresh_keep_line()                       # 30b1, R1
        wx.CallAfter(self._set_status, "Limiteurs réinitialisés")

    def _go_first_event(self):
        if self._events:
            self._navigate_to(0)
            wx.CallAfter(self._announce_group, 0)

    def _go_last_event(self):
        if self._events:
            last = len(self._events) - 1
            self._navigate_to(last)
            wx.CallAfter(self._announce_group, last)

    # ------------------------------------------------------------------
    # Presse-papier événements
    # ------------------------------------------------------------------

    # Copier, Couper avec / sans silence, Effacer sans presse-papier, Coller
    # (Phase 9 étape 29c1, docs/DESIGN.md § 29a1 Y1-Y9) : la sélection, sinon
    # la plage des limiteurs sur les pistes de l'éditeur ; logique commune
    # dans la fenêtre principale (ui/mw_edit_range.py), annonces ici

    def _copy_events(self):
        return self._parent._edit_editor(self, "Copier")

    def _cut_events(self):
        return self._parent._edit_editor(self, "Couper avec silence")

    def _close_events(self):
        return self._parent._edit_editor(self, "Couper sans silence")

    def _erase_events(self):
        return self._parent._edit_editor(self, "Effacer sans presse-papier")

    def _paste_events(self, merge=False):
        return self._parent._edit_editor_paste(self, merge=merge)
