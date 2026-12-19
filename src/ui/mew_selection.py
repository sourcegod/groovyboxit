import wx
from tempo_map import format_bpm


class SelectionMixin:
    """MidiEditorWindow — sélection multiple d'événements."""

    def _sync_lims_from_selection(self):
        """Synchronise lim_left/right sur l'étendue des événements sélectionnés.
        Réinitialise les limiteurs si la sélection est vide."""
        te = self._parent._track_editor
        if not self._selected_indices:
            te.reset_lims()
            return
        offsets = [self._events[i]["offset"]
                   for i in self._selected_indices if i < len(self._events)]
        if offsets:
            te.set_lim_left(min(offsets))
            te.set_lim_right(max(offsets))

    def _toggle_group_selection(self, idx):
        """Toggle la sélection de tous les indices du groupe à idx."""
        group = self._midi_editor.group_indices(self._events, idx)
        if all(i in self._selected_indices for i in group):
            for i in group:
                self._selected_indices.discard(i)
        else:
            for i in group:
                self._selected_indices.add(i)
        for i in group:
            self._update_label(i)
        self._sync_lims_from_selection()

    def _toggle_note_selection(self, idx):
        """Toggle la sélection d'une seule note."""
        if idx in self._selected_indices:
            self._selected_indices.discard(idx)
        else:
            self._selected_indices.add(idx)
        self._update_label(idx)
        self._sync_lims_from_selection()

    def _select_all(self):
        self._selected_indices = set(range(len(self._events)))
        self._refresh_labels()
        self._sync_lims_from_selection()
        self._set_status(f"{len(self._selected_indices)} événement(s) sélectionné(s)")

    def _deselect_all(self):
        self._selected_indices.clear()
        self._refresh_labels()
        self._sync_lims_from_selection()   # reset_lims() implicite
        self._set_status("Sélection effacée")

    def _clear_selection(self):
        """Vide la sélection et synchronise les limiteurs sans message."""
        self._selected_indices.clear()
        self._sync_lims_from_selection()

    def _sel_status_suffix(self):
        n = len(self._selected_indices)
        return f"  [{n} sél.]" if n else ""

    # ------------------------------------------------------------------
    # Shift+flèches (Phase 9 étape 25b3, § Avenant 25b3, modèle demandé par
    # l'utilisateur) : à la 1re frappe, ou quand le sens change, l'unité du
    # curseur est sélectionnée (désélectionnée si elle l'était déjà) sans
    # bouger, et ce choix est retenu ; dans le même sens, le curseur avance
    # et applique le même choix à l'unité atteinte ; bip au bout. Unités :
    # groupes (Shift+Gauche / Droite, mode Notes), notes de l'accord
    # (Shift+Haut / Bas, mode Notes), événements (Shift+Haut / Bas, mode
    # Tous les événements). La suite est oubliée si le curseur ou la
    # sélection ont changé, ou sur une flèche sans Shift ; relâcher Shift
    # ne l'interrompt pas.
    # ------------------------------------------------------------------

    def _group_units(self):
        """Groupes d'événements au même offset, dans l'ordre du temps."""
        by_offset = {}
        for i, e in enumerate(self._events):
            by_offset.setdefault(e["offset"], []).append(i)
        return [by_offset[o] for o in sorted(by_offset)]

    def _extend_selection(self, kind, units, direction):
        """Shift+flèche (direction -1 / +1) ; rend l'indice du curseur, ou
        None (bip) au bout de la liste. Suite retenue dans _sel_anchor =
        [genre, sens, retrait, curseur, sélection]."""
        cur = self._midi_editor._cur_idx
        pos = next((k for k, unit in enumerate(units) if cur in unit), None)
        if pos is None:
            wx.Bell()
            return None
        a = getattr(self, "_sel_anchor", None)
        if a is not None and (a[0] != kind or a[3] != cur or a[4] != self._selected_indices):
            a = None
        if a is None or a[1] != direction:
            # 1re frappe ou sens changé : unité du curseur, sans bouger
            remove = all(i in self._selected_indices for i in units[pos])
            self._sel_anchor = [kind, direction, remove, cur, None]
            target = pos
        else:
            target = pos + direction
            if not 0 <= target < len(units):
                wx.Bell()
                return None
        unit = set(units[target])
        if self._sel_anchor[2]:
            new = set(self._selected_indices) - unit
        else:
            new = set(self._selected_indices) | unit
        return self._apply_selection(new, units[target][0])

    def _toggle_cursor_selection(self):
        """Shift+Espace (Phase 9 étape 25b3, comme la liste des pistes) :
        ajoute ou retire la ligne du curseur de la sélection, sans bouger ;
        libellé puis vrai curseur, Orca relit la ligne avec ou sans « * »."""
        if not self._events:
            wx.Bell()
            return
        cur = self._midi_editor._cur_idx
        new = set(self._selected_indices) ^ {cur}
        self._sel_anchor = None
        self._apply_selection(new, cur)
        if self._view_mode == self.MODE_ALL:
            self._announce_later(self._announce_event_selected, cur)
        else:
            self._announce_later(self._announce_note, cur)

    def _apply_selection(self, new, cursor):
        """Libellés des lignes changées, limiteurs, puis vrai curseur (Orca
        relit la ligne, même sans bouger : recette de l'Avenant 24d4)."""
        before = set(self._selected_indices)
        self._selected_indices.clear()
        self._selected_indices.update(new)
        for i in sorted(before ^ new):
            self._update_label(i)
        self._sync_lims_from_selection()
        self._navigate_to(cursor)
        a = getattr(self, "_sel_anchor", None)
        if a is not None:
            a[3], a[4] = cursor, set(self._selected_indices)
        return cursor

    def _select_move_right(self):
        """Shift+→ : plage de groupes vers la droite (mode Notes)."""
        self._select_move_groups(1)

    def _select_move_left(self):
        """Shift+← : plage de groupes vers la gauche (mode Notes)."""
        self._select_move_groups(-1)

    def _select_move_groups(self, direction):
        if not self._events:
            wx.Bell()
            return
        idx = self._extend_selection("groups", self._group_units(), direction)
        if idx is None:
            return
        group = self._midi_editor.group_indices(self._events, idx)
        self._group_entry = len(group) > 1
        self._play_group_at(idx)
        self._announce_later(self._announce_group, idx)

    def _select_move_down(self):
        """Shift+↓ : plage de notes de l'accord vers le bas (mode Notes)."""
        self._select_move_notes(1)

    def _select_move_up(self):
        """Shift+↑ : plage de notes de l'accord vers le haut (mode Notes)."""
        self._select_move_notes(-1)

    def _select_move_notes(self, direction):
        if not self._events:
            wx.Bell()
            return
        group = self._midi_editor.group_indices(self._events, self._midi_editor._cur_idx)
        if not group:
            return
        idx = self._extend_selection("notes", [[i] for i in group], direction)
        if idx is None:
            return
        self._group_entry = False
        self._play_single_at(idx)
        self._announce_later(self._announce_note, idx)

    def _announce_event_selected(self, idx):
        """Annonce Shift+↑/↓ en liste plate (MODE_ALL) : nom/valeur + position
        + nombre d'événements sélectionnés — équivalent flat de _announce_note."""
        if not self._events or idx >= len(self._events):
            return
        e   = self._events[idx]
        bbt = self._bbt_str(e["bar"], e["step"])
        suf = self._sel_status_suffix()
        if e["type"] == "note":
            name = self._event_note_name(e)
            self._set_status(f"({name})  {bbt}{suf}")
        elif e["type"] == "tempo":                       # 19f1, T9
            self._set_status(f"Tempo {format_bpm(e['bpm'])} BPM  {bbt}{suf}")
        else:
            self._set_status(f"{e['type'].capitalize()}:{e['value']}  {bbt}{suf}")

    def _select_move_up_flat(self):
        """Shift+↑ en liste plate (mode Tous les événements) : plage
        d'événements vers le haut, un à la fois."""
        self._select_move_flat(-1)

    def _select_move_down_flat(self):
        """Shift+↓ en liste plate (mode Tous les événements) : plage
        d'événements vers le bas, un à la fois."""
        self._select_move_flat(1)

    def _select_move_flat(self, direction):
        if not self._events:
            wx.Bell()
            return
        idx = self._extend_selection("flat", [[i] for i in range(len(self._events))], direction)
        if idx is None:
            return
        self._play_single_at(idx)
        self._announce_later(self._announce_event_selected, idx)
