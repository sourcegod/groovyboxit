from audio.synth_engine import midi_to_note_name, note_label
from rack import InstrumentType
from pattern import ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH
from midi.midi_parser import describe_cc, describe_program
from tempo_map import format_bpm
from ui.gtk_listbox import select_with_cursor


class DisplayMixin:
    """MidiEditorWindow — formatage/affichage : noms de pad/note, labels
    d'événements, rafraîchissement de la ListBox et statuts."""

    def _pad_name(self, pad_idx):
        """Nom du pad du kit/drum (voice_manager ou label par défaut)."""
        vm   = self._parent._player.voice_manager
        name = vm.get_name(pad_idx) if pad_idx < 16 else ""
        return name if name else f"Pad_{pad_idx+1:02d}"

    def _event_note_name(self, ev):
        """Nom affiché pour un événement note selon son etype et le slot de sa piste.

        - etype PATCH : note MIDI brute (enregistrement live synth) → nom directement
        - etype KIT : index pad kit (enregistrement live kit) → nom du pad
        - etype GRID : index pad grille → MIDI (synth) ou nom pad (kit) selon slot
        """
        etype   = ev.get("etype", ETYPE_GRID)
        pad_val = ev["pad"]

        if etype == ETYPE_PATCH:
            return midi_to_note_name(pad_val)

        if etype == ETYPE_KIT:
            return self._pad_name(pad_val)

        # etype == ETYPE_GRID : note jouée sur une piste à notes (synthé,
        # banque, SFZ : Phase 9 étape 29f2, § 29f1 Z1 ; avant, seul le synthé
        # WAV la donnait, banque et SFZ montraient le pad), sinon le pad
        if self._grid_plays_notes(ev["track"]):
            note = self._grid_note_of(ev)
            return midi_to_note_name(note) if note is not None else f"Pad {pad_val + 1}"
        return self._pad_name(pad_val)

    # Notes de grille sur 128 notes (Phase 9 étape 5b1, § 5a) ----------

    def _grid_plays_notes(self, track_idx):
        """La piste joue-t-elle des notes (synthé, banque, SFZ) ? Ses notes de
        grille s'éditent alors sur 128 notes ; une piste de kit garde ses
        pads (§ 5a N3)."""
        _idx, slot = self._parent._router._eff_slot(track_idx)
        return slot.plays_notes

    def _grid_note_of(self, ev):
        """Note MIDI que joue une note de grille (comme le lecteur), ou None."""
        return self._parent._router.grid_play_note(ev["track"], ev["pad"])

    def _grid_pad_for_note(self, track_idx, note, num_pads):
        """Pad de grille qui joue `note` sur la piste, ou None (la note sort
        des notes de la grille : conversion, § 5a N1)."""
        router = self._parent._router
        for pad in range(num_pads):
            if router.grid_play_note(track_idx, pad) == note:
                return pad
        return None

    def _edit_grid_pitch(self, pat, ev, note, **changes):
        """Hauteur d'une note de grille changée en `note` (0..127) : la note
        reste une note de grille si un pad joue cette hauteur, sinon elle
        devient une note PATCH (§ 5a N1, N2). changes : new_vel, new_bar,
        new_step, new_channel."""
        pad = self._grid_pad_for_note(ev["track"], note, pat._num_pads)
        if pad is not None:
            return self._midi_editor.edit_grid_note(pat, ev, new_pad=pad, **changes)
        return self._midi_editor.convert_grid_to_patch(pat, ev, note, **changes)

    def _pad_names_list(self, num_pads, track_idx):
        """Liste des noms pour le dialog d'édition (notes ou pads selon le slot)."""
        slot_idx = self._parent._router.slot_for_track(track_idx)
        slot     = self._parent._rack.get_slot(slot_idx)
        if slot.type == InstrumentType.SYNTH:
            kb = self._parent._router.playback_kb_notes()   # notes jouées (15c2)
            return [midi_to_note_name(kb[i]) if i < len(kb) else f"Note_{i+1:02d}"
                    for i in range(num_pads)]
        return [self._pad_name(i) for i in range(num_pads)]

    def _dialog_note_choices(self, ev, pattern):
        """Choix + sélection initiale du listbox « Note » du dialog d'édition
        (Entrée) — même convention que _event_note_name/_note_text :
        GRID → pad["pad"] est un index de pad (résolu en note réelle pour un
        slot synthé, en nom de pad sinon), KIT/PATCH → pad["pad"] est déjà la
        valeur brute affichée directement (nom de pad pour KIT, note MIDI pour
        PATCH). Avant ce correctif, le dialog traitait toujours "pad" comme
        une note MIDI brute 0-127, ce qui désynchronisait la présélection
        pour GRID (bug signalé : la note affichée dans la liste, ex. « A3 »,
        ne correspondait pas à l'item présélectionné dans le dialog)."""
        etype   = ev.get("etype", ETYPE_GRID)
        pad_val = ev.get("pad", 0)
        if etype == ETYPE_GRID and self._grid_plays_notes(ev["track"]):
            # 128 notes, la note jouée présélectionnée (Phase 9 étape 5b1)
            note    = self._grid_note_of(ev)
            choices = [note_label(i) for i in range(128)]     # 29f2, Z3
            sel     = min(max(note if note is not None else 60, 0), 127)
        elif etype == ETYPE_GRID:
            num_pads  = pattern._num_pads
            names     = self._pad_names_list(num_pads, ev["track"])
            choices   = [f"{i+1:3d}  {name}" for i, name in enumerate(names)]
            sel       = min(max(pad_val, 0), num_pads - 1)
        elif etype == ETYPE_KIT:
            choices   = [self._note_text({"etype": ETYPE_KIT, "pad": i, "track": ev["track"]})
                         for i in range(128)]                              # 29f2, Z3
            sel       = min(max(pad_val, 0), 127)
        else:  # ETYPE_PATCH : note MIDI brute — même fonction de nommage
               # que _event_note_name (midi_to_note_name, C4=60), PAS
               # midi_display_name (C0=0, convention différente du clavier
               # virtuel) : sinon la note présélectionnée dans ce dialog
               # n'affiche pas le même nom que celui vu dans la liste des
               # événements (ex. MIDI 57 = "A3" dans la liste vs "A4" avec
               # midi_display_name — bug signalé).
            choices   = [note_label(i) for i in range(128)]  # 29f2, Z3
            sel       = min(max(pad_val, 0), 127)
        return choices, sel

    def _bbt_str(self, bar, step):
        """Formate (bar, step) en 'Bar:Beat:Tick' 1-based."""
        pat            = self._parent._player._pattern
        num_steps      = pat._num_steps
        num_beats      = pat._num_beats
        steps_per_beat = max(1, num_steps // num_beats)
        beat = step // steps_per_beat
        tick = step % steps_per_beat
        return f"{bar + 1}:{beat + 1}:{tick + 1}"

    def _update_mode_label(self):
        pat  = self._parent._player._pattern
        tidx = self._parent._player._cur_track
        n    = len(self._events)
        if self._view_mode == self.MODE_NOTES:
            track_name = getattr(self._parent, "_track_name", None)    # F2 (14f1)
            tname = (track_name(tidx) if track_name else "") or \
                self._parent._player.voice_manager.get_name(tidx)
            tstr  = f"Piste {tidx+1}" + (f" ({tname})" if tname else "")
            self._mode_label.SetLabel(
                f"Mode: Notes (Ctrl+1)  {tstr}  "
                f"Pat:{pat._num_bars}M×{pat._num_steps}P  {n} note(s)"
            )
        else:
            self._mode_label.SetLabel(
                f"Mode: Tous les événements (Ctrl+2)  "
                f"Pat:{pat._num_bars}M×{pat._num_steps}P  {n} événement(s)"
            )

    # Plage des limiteurs seule (Phase 9 étape 29e1, § 29a1 avenant Y13) --

    def _range_only_shown(self):
        """Case du menu Affichage : la liste ne montre que la plage des
        limiteurs."""
        return bool(getattr(self._parent, "_midi_editor_range_only", False))

    _LINE_KEYS = ("type", "track", "offset", "event_idx", "pad", "cc_num", "tempo_idx")

    def _toggle_range_only(self):
        """Ctrl+H : coche ou décoche la plage des limiteurs seule ; la
        liste est refaite, le curseur garde sa ligne si elle y est encore,
        sinon la plus proche ; annonce de la plage montrée."""
        cur = self._cursor_line()
        on = not self._range_only_shown()
        self._parent._midi_editor_range_only = on
        self._refresh()
        self._keep_cursor_line(cur)
        if not on:
            self._set_status("Tout le pattern")
            return
        te  = self._parent._track_editor
        pat = self._parent._player._pattern
        if te._lim_left is None and te._lim_right is None:
            self._set_status("Plage des limiteurs seule : tout le pattern (aucun limiteur)")
            return
        left = te._lim_left or 0
        end  = (te._lim_right + 1 if te._lim_right is not None
                else pat._num_bars * pat._num_steps)
        self._set_status(f"Plage des limiteurs seule : de {self._lim_bbt(left)} "
                         f"à {self._lim_bbt(end)}"
                         + ("" if self._events else ", liste vide"))

    def _cursor_line(self):
        """La ligne du curseur (ses clés), None si la liste est vide."""
        if not self._events:
            return None
        e = self._events[min(self._midi_editor._cur_idx, len(self._events) - 1)]
        return {k: e.get(k) for k in self._LINE_KEYS}

    def _keep_cursor_line(self, cur, playhead=True):
        """Après un _refresh : le curseur revient sur la ligne cur si elle
        est encore montrée, sinon sur la plus proche (Ctrl+H, 29e1).
        playhead=False : la position de lecture ne bouge pas (limiteurs,
        Phase 9 étape 30b1, R1)."""
        if not self._events or cur is None:
            return
        same = [i for i, e in enumerate(self._events)
                if all(e.get(k) == v for k, v in cur.items())]
        if same:
            idx = same[0]
        else:
            idx = min(range(len(self._events)),
                      key=lambda i: abs(self._events[i]["offset"] - cur["offset"]))
        if playhead:
            self._navigate_to(idx)
            return
        self._midi_editor._cur_idx = idx
        self._skip_listbox_announce = True
        select_with_cursor(self._event_lb, idx)
        self._skip_listbox_announce = False

    def _refresh_keep_line(self):
        """_refresh qui garde la ligne du curseur, sans bouger la position
        de lecture (i, o, Shift+I, Shift+O avec Ctrl+H coché : la liste
        refaite gardait l'index, le curseur tombait sur une autre note ;
        Phase 9 étape 30b1, R1)."""
        cur = self._cursor_line()
        self._refresh()
        self._keep_cursor_line(cur, playhead=False)

    def _pitch_of(self, e):
        """Hauteur d'une note de la liste : la note MIDI jouée pour une note
        de grille d'une piste à notes, sinon son numéro (note MIDI brute,
        pad de kit)."""
        if e.get("etype") == ETYPE_GRID and self._grid_plays_notes(e["track"]):
            note = self._grid_note_of(e)
            if note is not None:
                return note
        return e["pad"]

    def _sort_by_pitch(self):
        """Notes d'un même pas et d'une même piste rangées par la note
        jouée (Phase 9 étape 29d1, essai de l'utilisateur : une note insérée
        par Ctrl+U, note MIDI brute, passait après les notes de grille d'un
        accord, rangées par numéro de ligne) ; le reste garde son ordre
        (Tempo en tête, notes puis CC / Program Change / Pitch Bend)."""
        if not any(e.get("etype") == ETYPE_GRID for e in self._events):
            return
        notes = self._view_mode == self.MODE_NOTES
        self._events.sort(key=lambda e: (
            e["offset"],
            0 if notes else e["track"],
            0 if e["type"] == "note" else 1,
            self._pitch_of(e) if e["type"] == "note" else 0))

    def _refresh(self):
        pat   = self._parent._player._pattern
        track = self._parent._player._cur_track
        te    = self._parent._track_editor

        # tout le pattern, quels que soient les limiteurs (Phase 9 étape
        # 29c1, essai de l'utilisateur : après une coupe sur la plage, la
        # liste se vidait), sauf Affichage > Afficher seulement la plage des
        # limiteurs, Ctrl+H (29e1, Y13)
        lims = (te._lim_left, te._lim_right) if self._range_only_shown() else (None, None)
        me = self._midi_editor
        if self._view_mode == self.MODE_NOTES:
            self._events = me.get_note_events(pat, track, *lims)
        else:
            sel          = te.get_effective_tracks(track)
            self._events = me.get_all_events(pat, sel, *lims)
        self._sort_by_pitch()

        self._selected_indices.clear()
        labels = [self._event_label(i, e, False) for i, e in enumerate(self._events)]
        self._event_lb.Set(labels)
        if self._events:
            cur = min(me._cur_idx, len(self._events) - 1)
            me._cur_idx = cur
            self._skip_listbox_announce = True
            self._event_lb.SetSelection(cur)
        self._update_mode_label()
        # La grille de la fenêtre principale suit les éditions de l'éditeur
        # (Phase 9 étape 5b3, essai : après une conversion en note PATCH, la
        # case restait cochée alors que la note de grille n'existait plus)
        refresh_grid = getattr(self._parent, "_refresh_grid", None)
        if refresh_grid is not None:
            refresh_grid()

    def _note_text(self, e, sep="  "):
        """Note d'une ligne de la liste (Phase 9 étape 29f2, § 29f1 Z3) :
        « 36: C2 » (note de synthé), « 36: C2  Pad 8 » (note de grille d'une
        piste à notes : le pad distingue la grille du synthé ; sep : « , »
        en mode Tous), « Pad 2: Snare » (pad de kit), « Pad 8 » (ligne de
        grille hors de la gamme jouée)."""
        etype, pad = e.get("etype", ETYPE_GRID), e["pad"]
        if etype == ETYPE_PATCH:
            return note_label(pad)
        if etype == ETYPE_GRID and self._grid_plays_notes(e["track"]):
            note = self._grid_note_of(e)
            if note is None:
                return f"Pad {pad + 1}"
            return f"{note_label(note)}{sep}Pad {pad + 1}"
        name = self._pad_name(pad)
        if name == f"Pad_{pad + 1:02d}":                     # pad sans nom
            return f"Pad {pad + 1}"
        return f"Pad {pad + 1}: {name}"

    def _event_label(self, i, e, selected=False):
        """i = position (0-based) de l'événement dans self._events.

        MODE_NOTES (Ctrl+1, piano roll) : ancien format inchangé.
        MODE_ALL (Ctrl+2, liste plate) : nouveau format
        "index: position, canal, type, numéro, val1, val2"."""
        if self._view_mode == self.MODE_NOTES:
            return self._event_label_notes(e, selected)
        return self._event_label_all(i, e, selected)

    def _event_label_notes(self, e, selected=False):
        """Format historique du mode Notes (Ctrl+1) — inchangé."""
        mark = "* " if selected else "  "   # comme les pistes et le navigateur (25b4)
        if e["type"] == "note":
            name = self._note_text(e)                       # « 36: C2 » (29f2, Z3)
            bbt  = self._bbt_str(e["bar"], e["step"])
            if e["etype"] == ETYPE_GRID:
                return (f"{mark}{bbt}  Tr{e['track']+1:02d}  "
                        f"{name}  Vel:{e['vel']:3d}")
            else:
                return (f"{mark}{bbt}  Tr{e['track']+1:02d}  "
                        f"{name}  Vel:{e['vel']:3d}  "
                        f"Dur:{e['dur']}ms  [{e['etype']}]")
        elif e["type"] == "bend":
            bbt = self._bbt_str(e["bar"], e["step"])
            return f"{mark}{bbt}  Tr{e['track']+1:02d}  Bend:{e['value']:+d}"
        return str(e)

    def _event_label_all(self, i, e, selected=False):
        """Format du mode Tous les événements (Ctrl+2) — liste plate,
        "index: position, canal, type, numéro, val1, val2". i = position
        0-based dans self._events, affichée en index 1-based en tête de
        ligne. Canal : vrai TapeEvent.channel (0-15, Phase 7 étape 1i),
        affiché de 1 à 16 (Phase 9 étape 26b1, § 26a1 F5), pour
        tous les types — notes, CC générique/Program Change (Phase 7 étape
        4m) et Pitch Bend (ETYPE_BEND de _tape depuis l'étape 6d1, même
        format que les autres types). CC#1 (Mod Wheel) n'a plus de
        type "mod" séparé depuis l'étape 5f : il s'affiche comme un CC
        générique (branche "cc" ci-dessous, describe_cc(1) → "Modulation
        Wheel")."""
        mark = "* " if selected else "  "   # comme les pistes et le navigateur (25b4)
        bbt  = self._bbt_str(e["bar"], e["step"])
        if e["type"] == "note":
            canal  = e.get("channel", 0) + 1
            return (f"{mark}{i+1}: {bbt}, Canal {canal}, Note, "
                    f"{self._note_text(e, sep=', ')}, Durée {e['dur']}ms, Vel {e['vel']}")
        elif e["type"] == "bend":
            return (f"{mark}{i+1}: {bbt}, Canal {e.get('channel', 0) + 1}, Pitch Bend, "
                    f"Valeur {e['value']:+d}")
        elif e["type"] == "cc":
            # CC générique capturé dans _tape : vrai canal du TapeEvent, et
            # nom standard MIDI 1.0 du contrôleur quand il est répertorié
            # (même table que le statut MIDI live).
            cc_num = e["cc_num"]
            name   = describe_cc(cc_num)
            num    = f"{cc_num} ({name})" if name else str(cc_num)
            return (f"{mark}{i+1}: {bbt}, Canal {e.get('channel', 0) + 1}, CC, "
                    f"Numéro {num}, Valeur {e['value']}")
        elif e["type"] == "tempo":
            # Piste « Tempo » (Phase 7 étape 19f1, § 19a1 T9) : pas de canal
            depart = ", départ" if e.get("tempo_idx", -1) < 0 else ""
            return f"{mark}{i+1}: {bbt}, Tempo, {format_bpm(e['bpm'])} BPM{depart}"
        elif e["type"] == "pgm":
            # Canal 10 (0-indexé 9) = canal percussion standard GM : noms de
            # kits GM2 plutôt que patchs mélodiques GM1.
            program = e["program"]
            channel = e.get("channel", 0)
            name    = describe_program(program, is_drum=(channel == 9))
            prog    = f"{program} ({name})" if name else str(program)   # numéro réel 0-127
            return (f"{mark}{i+1}: {bbt}, Canal {channel + 1}, Program Change, "
                    f"Program {prog}")
        return str(e)

    def _update_label(self, idx):
        """Met à jour le label d'un seul item dans la ListBox."""
        if 0 <= idx < len(self._events):
            self._event_lb.SetString(
                idx, self._event_label(idx, self._events[idx], idx in self._selected_indices)
            )

    def _refresh_labels(self):
        """Remet à jour tous les labels (après changement de sélection globale)."""
        for i, e in enumerate(self._events):
            self._event_lb.SetString(i, self._event_label(i, e, i in self._selected_indices))

    def _set_status(self, msg):
        self._status_ctrl.SetString(0, msg)

    def _set_midi_status(self, msg):
        """Statut MIDI live — appelé depuis MidiHandler à chaque message entrant
        (Note On/Off, CC, Pitch Bend) tant que cette fenêtre est ouverte."""
        self._midi_status_ctrl.SetString(0, msg)
