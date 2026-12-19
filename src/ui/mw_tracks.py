import wx
from rack import InstrumentType
from audio.sfz_sources import display_name
from pattern import Pattern, bank_header, with_bank_header, TRACK_AUDIO
from .dialogs import TrackPropertiesDialog
from .gtk_listbox import select_with_cursor

# Haut / Bas dans la liste des pistes (Phase 9 étape 24d4, comme la liste du
# navigateur de medias) : la liste bouge seule, la piste suit après ce délai
# sans autre mouvement (grille, slot, son, ligne d'état)
TRACK_FOLLOW_MS = 250


class TrackMixin:
    """Méthodes MainWindow relatives aux pistes (tracks), slots et sélection."""

    def _listed_slot(self):
        """Slot sélectionné dans la liste des slots : cible de Ctrl+T, Entrée
        et de l'Explorateur. Il peut différer du slot joué (_cur_slot, celui
        de la piste courante) : parcourir la liste ne charge rien (Phase 8
        étape 5d3, essai de l'utilisateur). _cur_slot si la liste n'en dit
        rien."""
        try:
            sel = self._slot_choice.GetSelection()
        except AttributeError:
            sel = None
        if isinstance(sel, int) and 0 <= sel < self._rack.NUM_SLOTS:
            return sel
        return self._cur_slot

    def _assign_track_slot(self):
        track_idx = self._player._cur_track
        slot_idx  = self._listed_slot()
        if self._router.rack_mode:                  # Phase 8 étape 5d1, M7
            self._assign_rack_channel(track_idx, slot_idx)
            return
        r = self._router
        channel = r.channel_after_slot(track_idx, slot_idx, r.get_track_channel(track_idx))
        if slot_idx == r.slot_for_track(track_idx) and channel == r.get_track_channel(track_idx):
            slot = self._rack.get_slot(slot_idx)
            self._show_status(f"Piste {track_idx + 1}: déjà sur Slot_{slot_idx + 1:02d} "
                              f"({slot.name}), canal {channel + 1}")
            return
        # Undo (Phase 8 étape 5d5, essai de l'utilisateur) : slot et canal de
        # la piste sont dans l'état capturé ; l'Undo recharge le slot joué
        self._add_undo(f"Piste {track_idx + 1} → Slot_{slot_idx + 1:02d}")
        r.cut_track_notes(track_idx)                 # Phase 8 étape 6b1, § 6a N2
        # Choix de l'utilisateur : règle du canal (kit → 10, Phase 7 étape 10f1)
        r.assign_slot_by_user(track_idx, slot_idx)
        # Le slot assigné devient le slot joué, chargé maintenant (5d3)
        self._follow_track_slot()
        slot = self._rack.get_slot(slot_idx)
        self._show_status(
            f"Piste {track_idx + 1} → Slot_{slot_idx + 1:02d} ({slot.name}), "
            f"canal {self._router.get_track_channel(track_idx) + 1}"
            + self._engine_off_note(slot.type)        # moteur coupé (7h1)
        )

    # ------------------------------------------------------------------
    # Mode Rack 16 canaux (Phase 8 étape 5d1, docs/DESIGN.md § 5a M7, M14,
    # M16) : canal et slot ne font qu'un
    # ------------------------------------------------------------------

    def _rack_channel_desc(self, channel):
        """Ce que joue un canal en mode Rack : « Slot_03 Piano WAV »,
        « Slot_04 vide → banque GM (Slot_06 FluidR3) » ou « Slot_04 vide,
        muet »."""
        r    = self._router
        slot = self._rack.get_slot(channel)
        if not slot.is_empty:
            return f"Slot_{channel + 1:02d} {slot.name}"
        fallback = r.fallback_bank_idx()
        if fallback is None:
            return f"Slot_{channel + 1:02d} vide, muet"
        return (f"Slot_{channel + 1:02d} vide → banque GM "
                f"(Slot_{fallback + 1:02d} {self._rack.get_slot(fallback).name})")

    def _assign_rack_channel(self, tidx, channel):
        """Ctrl+T en mode Rack (M7) : la piste passe au canal du slot
        choisi ; son entête, s'il existe, est réécrit sur ce canal (O3),
        programme et banque gardés. Undo posé si le canal change."""
        r = self._router
        if channel == r.get_track_channel(tidx) and channel == r.track_channel_now(tidx):
            self._show_status(f"Piste {tidx + 1}: déjà au canal {channel + 1} — "
                              f"{self._rack_channel_desc(channel)}")
            return
        self._add_undo(f"Piste {tidx + 1} → canal {channel + 1}")
        r.cut_track_notes(tidx)                      # Phase 8 étape 6b1, § 6a N2
        live = self._player._pattern
        with live._lock:
            header = bank_header(live._tape[tidx]) if tidx < len(live._tape) else None
            if header is not None:
                live._tape[tidx] = with_bank_header(live._tape[tidx], channel, *header[1:])
        r.set_track_channel(tidx, channel)
        r.chase(live._tape, self._player._current_offset())
        self._follow_track_slot()
        self._show_status(f"Piste {tidx + 1} → canal {channel + 1} — "
                          f"{self._rack_channel_desc(channel)}")

    def _follow_track_slot(self):
        """Le slot courant suit le slot effectif de la piste courante (M16) :
        liste des slots, préécoute ou kit (sans renommer les pads), libellés
        des pistes."""
        idx = self._router.slot_for_track(self._player._cur_track)
        self._cur_slot = idx
        select_with_cursor(self._slot_choice, idx)
        self._apply_auto_input_mode()                # Phase 8 étape 9b1 (K5)
        slot = self._rack.get_slot(idx)
        if slot.plays_notes:
            self._router.load_slot_preview(idx)
        elif slot.type == InstrumentType.KIT:
            self._load_kit_slot(idx)
        self._refresh_track_list()

    def _set_track_volume_undo(self, tidx, vol):
        """Volume de piste avec Undo regroupé (Phase 7 étape 13b1, D1/D2) :
        rien n'est fait si la valeur ne change pas. Retourne le volume."""
        vol = max(0, min(100, vol))
        if vol != self._router.get_track_volume(tidx):
            self._add_mix_undo(f"Volume piste {tidx + 1}: {vol}", ("track_volume", tidx))
            self._router.set_track_volume(tidx, vol)
        return vol

    def _set_track_pan_undo(self, tidx, pan):
        """Pan de piste avec Undo regroupé (Phase 7 étape 15b1, D1) :
        rien n'est fait si la valeur ne change pas. Retourne le pan."""
        pan = max(-100, min(100, pan))
        if pan != self._router.get_track_pan(tidx):
            self._add_mix_undo(f"Pan piste {tidx + 1}: {pan}", ("track_pan", tidx))
            self._router.set_track_pan(tidx, pan)
        return pan

    def _slot_gm_tuning(self, slot_idx):
        """(transposition, gain_db) GM du slot pour TrackPropertiesDialog
        (Phase 7 étape 12h1, docs/DESIGN.md § 12a2 D6) : transposition pour
        un synthé seulement, gain pour tout slot non vide sauf une banque,
        dont le programme est réel (17h1, § 17e2 R8) ; None sinon."""
        slot = self._rack.get_slot(slot_idx)
        transpose = slot.gm_transpose() if slot.type == InstrumentType.SYNTH else None
        gain_db   = None if slot.is_empty or slot.type == InstrumentType.BANK \
            else slot.gm_gain_db()
        return transpose, gain_db

    def _bank_info(self, slot_idx, channel, msb=None, lsb=None, instruments=None):
        """Banque d'un slot pour TrackPropertiesDialog (Phase 7 étape 17h1,
        § 17e3 O5) : None hors slot Banque. MSB None : instrument du canal
        (le canal impose son instrument), lu dans instruments (état des 16
        canaux à l'ouverture du dialogue) ou, à défaut, dans le routeur ;
        sinon noms de la banque demandée, programme inchangé (None).
        Slot Synth SFZ (Phase 8 étape 7h1, § 7a3 Z24) : programmes de sa
        source, "sfz" vrai (MSB / LSB sans objet, grisés)."""
        slot_type = self._rack.get_slot(slot_idx).type
        if slot_type not in (InstrumentType.BANK, InstrumentType.SFZ):
            return None
        r = self._router
        program = None
        if msb is None:
            program, msb, lsb = instruments[channel] if instruments is not None \
                else r.channel_instrument(channel)
        engine = r.bank_engine
        return {"names": r.program_names(slot_idx, channel, msb, lsb),
                "program": program, "msb": msb, "lsb": lsb,
                "drums": channel == Pattern.KIT_CHANNEL,
                "gs": engine is None or engine.bank_select == "gs",
                "sfz": slot_type == InstrumentType.SFZ}

    def _track_properties_dialog(self):
        refused = getattr(self, "_cur_track_frozen_refused", None)
        if refused is not None and refused("Propriétés de la piste"):   # 16f1, G11
            return
        tidx = self._player._cur_track
        rack_mode = self._router.rack_mode
        orig = dict(
            slot    = self._router.slot_for_track(tidx),
            volume  = self._router.get_track_volume(tidx),
            pan     = self._router.get_track_pan(tidx),
            mute    = self._router._track_mutes[tidx],
            solo    = self._router._track_solos[tidx],
            channel = self._router.get_track_channel(tidx),
        )
        # Mode Rack (Phase 8 étape 5d1, M15) : le slot choisi est le canal ;
        # programme et réglages GM sont ceux du slot que joue le canal
        played = self._router.rack_slot_idx(orig['channel']) if rack_mode else orig['slot']
        if rack_mode:
            orig['slot'] = orig['channel']
        orig['program'] = self._rack.get_slot(played).gm_program()
        orig['transpose'], orig['gain_db'] = self._slot_gm_tuning(played)   # 12a2 D6
        orig['msb'] = orig['lsb'] = None
        if self._rack.get_slot(played).type in (InstrumentType.BANK, InstrumentType.SFZ):
            # instrument du canal de la piste (17h1, § 17e3 O5 ; SFZ : 7h1)
            orig['program'], orig['msb'], orig['lsb'] = \
                self._router.channel_instrument(self._router.track_channel_now(tidx))
        orig_key = (orig['channel'], orig['program'], orig['msb'], orig['lsb'])
        # Piste temporaire (17f2) : copie des pistes à l'ouverture ; chaque
        # changement repart de la copie et y écrit l'entête, que le bouclage
        # rejoue ; Annuler remet la copie.
        live = self._player._pattern
        with live._lock:
            saved_tape = [list(events) for events in live._tape]
        bank_state = {"last": orig_key, "others": []}
        # Instrument des 16 canaux à l'ouverture (correctif de l'essai de
        # 17h1) : un canal que la piste quitte garde son instrument, même si
        # elle seule le définissait — sans cela, la poursuite le remettait
        # à l'état GM par défaut (piano) et le retour de la piste sur son
        # canal d'origine imposait ce piano.
        instruments = [self._router.channel_instrument(c) for c in range(16)]
        # config d'origine de chaque slot dont le programme a été changé,
        # pour Annuler (Phase 7 étape 10h3) ; set_gm_program remplace config
        saved_configs = {}
        # Undo avant le dialog, retiré si Annuler ou rien de changé (Phase 7
        # étape 10f1, même schéma que F2) ; le retrait rétablit l'état
        # « modifié » (16d1).
        self._add_undo(f"Propriétés piste {tidx + 1}")

        # Dernier son appliqué (slot, canal, programme, banque) : ses
        # notes sont coupées avant un changement (Phase 8 étape 6b1, § 6a N2)
        last_sound = [(orig['slot'], orig['channel'], orig['program'], orig['msb'], orig['lsb'])]

        def apply(slot, vol, pan, mute, solo, channel, program, transpose, gain_db,
                  msb=None, lsb=None):
            r = self._router
            if (mute, solo) != (r._track_mutes[tidx], r._track_solos[tidx]):
                r.cut_all_notes()                    # Mute / Solo (N1)
            sound = (slot, channel, program, msb, lsb)
            if sound != last_sound[0]:
                r.cut_track_notes(tidx)              # slot, canal, programme (N2)
                last_sound[0] = sound
            was_bank = self._router._chan_slot_of(tidx) is not None    # banque ou SFZ (7h1)
            if rack_mode:                            # slot = canal, _track_slots intact (M9)
                slot = self._router.rack_slot_idx(channel)
            elif slot != self._router.slot_for_track(tidx):
                self._router.assign_slot(tidx, slot)
                self._cur_slot = slot
                self._slot_choice.SetSelection(slot)
                self._apply_auto_input_mode()        # Phase 8 étape 9b1 (K5)
            self._router.set_track_volume(tidx, vol)
            self._router.set_track_pan(tidx, pan)
            self._router._track_mutes[tidx] = mute
            self._router._track_solos[tidx] = solo
            self._router.set_track_channel(tidx, channel)
            if rack_mode:
                self._follow_track_slot()
            slot_obj = self._rack.get_slot(slot)
            is_bank  = slot_obj.type in (InstrumentType.BANK, InstrumentType.SFZ)
            if is_bank or was_bank:
                self._apply_bank_header(tidx, live, saved_tape, bank_state, orig_key,
                                        is_bank, slot, channel, program, msb, lsb)
            elif program is not None and slot_obj.gm_program() != program:
                saved_configs.setdefault(slot, slot_obj.config)
                slot_obj.set_gm_program(program)
            if transpose is not None and slot_obj.gm_transpose() != transpose:
                saved_configs.setdefault(slot, slot_obj.config)
                slot_obj.set_gm_transpose(transpose)
            if gain_db is not None and slot_obj.gm_gain_db() != gain_db:
                saved_configs.setdefault(slot, slot_obj.config)
                slot_obj.set_gm_gain_db(gain_db)
            self._refresh_track_list()

        def slot_program(slot):
            slot_obj = self._rack.get_slot(slot)
            kind = {InstrumentType.SYNTH: "synth", InstrumentType.KIT: "kit"}.get(slot_obj.type)
            return kind, slot_obj.gm_program()

        # Entrée et sortie MIDI de la piste (Phase 8 étape 12d1, § 12a T7) :
        # ports cochés dans les Préférences, effet immédiat, Annuler les remet
        orig_ports = (self._router._track_midi_ins[tidx], self._router._track_midi_outs[tidx])
        cfg = getattr(self, "_cfg", None)
        midi_ports = None if cfg is None else dict(
            inputs=cfg.midi_inputs,
            outputs=[n for n in cfg.midi_outputs if n != cfg.MIDI_SYNTH_OUTPUT],
            midi_in=orig_ports[0], midi_out=orig_ports[1])

        def apply_ports(midi_in, midi_out):
            r = self._router
            if midi_out != r._track_midi_outs[tidx]:
                r.cut_track_notes(tidx)              # notes de l'ancienne sortie (N2)
                r._track_midi_outs[tidx] = midi_out
                if r._ext_port(tidx) is not None:
                    r.ext_mix(tidx)                  # volume et pan sur le port
                self._warn_track_midi_outs()         # port absent : son interne (T10)
            r._track_midi_ins[tidx] = midi_in

        # Type de piste et entrée audio (Phase 8 étape 14b1, § 14a A2, A8)
        r0 = self._router
        orig_kind = (r0._track_kinds[tidx], r0._track_audio_ins[tidx])

        def apply_kind(kind, audio_in):
            r = self._router
            if kind != r._track_kinds[tidx]:
                r.cut_track_notes(tidx)              # notes en cours de la piste
                r._track_kinds[tidx] = kind
            r._track_audio_ins[tidx] = audio_in

        dlg    = TrackPropertiesDialog(
            self, tidx, self._rack,
            orig['slot'], orig['volume'], orig['pan'], orig['mute'], orig['solo'],
            on_change=apply, on_play_toggle=self._play_toggle,
            channel=orig['channel'],
            channel_after_slot=lambda slot, ch: self._router.channel_after_slot(tidx, slot, ch),
            slot_program=slot_program,
            slot_gm_tuning=self._slot_gm_tuning,
            bank_info=lambda slot, ch, msb=None, lsb=None:
                self._bank_info(slot, ch, msb, lsb, instruments),
            rack_slot_of=self._router.rack_slot_idx if rack_mode else None,
            channel_labels=[f"Canal {c + 1} — {self._rack_channel_desc(c)}" for c in range(16)]
                           if rack_mode else None,
            midi_ports=midi_ports, on_ports_change=apply_ports,
            track_kind=orig_kind[0],
            audio_inputs=cfg.audio_inputs if cfg is not None else [],
            audio_in=orig_kind[1], on_kind_change=apply_kind,
        )
        result = dlg.ShowModal()
        values = (dlg.get_slot_idx(), dlg.get_volume(), dlg.get_pan(),
                  dlg.get_mute(), dlg.get_solo(), dlg.get_channel(), dlg.get_program(),
                  dlg.get_transpose(), dlg.get_gain_db(), dlg.get_msb(), dlg.get_lsb())
        ports = orig_ports if midi_ports is None else (dlg.get_midi_in(), dlg.get_midi_out())
        kind = (dlg.get_track_kind(), dlg.get_audio_in())
        if kind[0] is None:                          # dialogue sans les listes (tests)
            kind = orig_kind
        if result == wx.ID_OK and (values != tuple(orig.values()) or ports != orig_ports
                                   or kind != orig_kind):
            apply(*values)
            apply_ports(*ports)
            apply_kind(*kind)
            others = bank_state["others"]
            self._show_status(f"Piste {tidx + 1}: propriétés mises à jour" + (
                "; entête mis à jour aussi sur les pistes "
                + ", ".join(str(t + 1) for t in others) if others else ""))
        else:
            apply(*orig.values())
            apply_ports(*orig_ports)
            apply_kind(*orig_kind)
            for slot, config in saved_configs.items():
                self._rack.get_slot(slot).config = config
            self._pop_last_undo()
            if result == wx.ID_OK:
                self._show_status(f"Piste {tidx + 1}: propriétés inchangées")
            else:
                self._show_status(f"Piste {tidx + 1}: modifications annulées")
        dlg.Destroy()

    def _apply_bank_header(self, tidx, live, saved_tape, state, orig_key,
                           is_bank, slot, channel, program, msb, lsb):
        """Propriétés de piste (Alt+Entrée) sur une piste Banque, en direct (Phase 7 étape 17h1,
        docs/DESIGN.md § 17e3 O5, précision 17f2). Repart des pistes copiées
        à l'ouverture ; si canal, programme ou banque diffèrent de
        l'origine, écrit l'entête (CC0, CC32, Program Change à 1.1.1) de la
        piste et des autres pistes Banque dont l'entête est sur ce canal ;
        puis poursuite à la position courante, pour que le moteur suive les
        pistes. Note d'aperçu à chaque nouvel instrument ou canal (D16)."""
        r = self._router
        key = (channel, program, msb, lsb)
        others = []
        with live._lock:
            for t, events in enumerate(saved_tape):
                live._tape[t] = list(events)
            if is_bank and program is not None and key != orig_key:
                live._tape[tidx] = with_bank_header(saved_tape[tidx], channel, program, msb, lsb)
                for t, events in enumerate(saved_tape):
                    if t == tidx or t >= r.num_tracks or r._chan_slot_of(t) is None:
                        continue
                    header = bank_header(events)
                    if header is not None and header[0] == channel \
                            and header != (channel, program, msb, lsb):
                        live._tape[t] = with_bank_header(events, channel, program, msb, lsb)
                        others.append(t)
        state["others"] = others
        r.chase(live._tape, self._player._current_offset())
        changed = key != state["last"]
        state["last"] = key
        if is_bank and changed and r.bank_slot_ready(slot):
            note = r.DRUM_GRID_BASE if channel == Pattern.KIT_CHANNEL else 60
            engine = r._engine_of(self._rack.get_slot(slot))     # banque ou sfizz (7h1)
            self._preview_note_when_ready(engine, channel, note, state, key)

    # Note d'aperçu d'un programme SFZ (essai de 7h1) : le programme choisi se
    # charge en arrière-plan ; la note attend qu'il soit en place (au plus
    # PREVIEW_WAIT_MS), sinon elle serait jouée, ou retenue puis annulée par
    # sa propre fin. Un aperçu dépassé (autre programme choisi) est abandonné.
    PREVIEW_POLL_MS = 40
    PREVIEW_WAIT_MS = 5000

    def _preview_note_when_ready(self, engine, channel, note, state, key, waited=0):
        if engine is None or state.get("last") != key:
            return
        ready = getattr(engine, "channel_ready", None)
        if ready is None or ready(channel) or waited >= self.PREVIEW_WAIT_MS:
            self._router.bank_note(channel, note, 100, 400, engine)
            return
        wx.CallLater(self.PREVIEW_POLL_MS, self._preview_note_when_ready,
                     engine, channel, note, state, key, waited + self.PREVIEW_POLL_MS)

    def _track_name(self, idx):
        """Nom de piste donné par F2 (Phase 8 étape 14f1, essai), "" sinon."""
        names = getattr(self._pattern_list[self._cur_pattern_idx], "_track_names", [])
        return names[idx] if 0 <= idx < len(names) else ""

    def _rename_track(self):
        """F2 : renomme la piste courante via un TextEntryDialog. Le nom est
        celui de la piste (par pattern, .gvp), à part du nom des pads (Phase 8
        étape 14f1, essai : F2 proposait et changeait le nom du pad de même
        numéro)."""
        idx = self._player._cur_track
        old = self._track_name(idx)
        self._add_undo(f"Renommer piste {idx + 1}")
        dlg = wx.TextEntryDialog(self, f"Nom de la piste {idx + 1}:", "Renommer", old)
        if dlg.ShowModal() == wx.ID_OK:
            name = dlg.GetValue().strip()
            if name == old:
                self._pop_last_undo()
            else:
                cur = self._pattern_list[self._cur_pattern_idx]
                names = list(cur._track_names)      # nouvelle liste : état de l'Undo intact
                names += [""] * (idx + 1 - len(names))
                names[idx] = name
                cur._track_names = names
                self._refresh_track_list()
                self._show_status(f"Piste {idx + 1}: {name or '(sans nom)'}")
        else:
            self._pop_last_undo()
        dlg.Destroy()

    def _track_label(self, idx):
        slot_idx  = self._router.slot_for_track(idx)
        # piste sur slot Banque : nom du preset de la piste (17f1, § 17e2 R7) ;
        # sur un Synth SFZ, nom du programme sans son préfixe numérique
        # (Phase 8 étape 7f2 : « Acoustic Grand Piano », pas « 001-… »)
        preset    = self._router.bank_preset_name(idx)
        if preset and self._rack.get_slot(slot_idx).type == InstrumentType.SFZ:
            preset = display_name(preset)
        slot_name = preset or self._router.slot_name(idx)
        prefix    = "* " if self._track_editor.is_selected(idx) else "  "
        kinds = self._router._track_kinds
        audio = kinds[idx] == TRACK_AUDIO
        # nom de la piste (F2, 14f1) ; sinon, pour une piste MIDI, le nom du
        # pad de même numéro comme avant ; rien pour une piste audio
        track_name = self._track_name(idx) or \
            ("" if audio else self._player.voice_manager.get_name(idx))
        head = f"{prefix}Track_{idx + 1:02d}" + (f" ({track_name})" if track_name else "")
        if audio:                                   # piste audio (14f1, essai) : « Audio N »
            rank = sum(1 for k in kinds[:idx + 1] if k == TRACK_AUDIO)
            label = f"{head} - Audio {rank}"
            frozen = getattr(self, "_frozen_tracks", None)   # piste gelée (16f1, G11)
            if frozen is not None and frozen([idx]):
                label += " [Gelée]"
        elif self._router.rack_mode:                # M14 : canal → ce qu'il joue
            ch = self._router.track_channel_now(idx)
            label = f"{head} - Canal {ch + 1} → {self._rack_channel_desc(ch)}" + (
                f" - {preset}" if preset else "")
        else:
            label = f"{head} - Slot_{slot_idx + 1:02d} - {slot_name}"
        if self._player._cur_track == idx and self._player.recording:
            label += " [REC]"
        if self._router._track_mutes[idx]:
            label += " [M]"
        if self._router._track_solos[idx]:
            label += " [S]"
        return label

    def _refresh_track_list(self):
        """Libellés des pistes ; liste refaite si le nombre de pistes du
        projet a changé (Phase 9 étape 14d1, § 14a2 P4 : Ctrl+N, Ctrl+O,
        Undo), piste courante gardée ou ramenée à la dernière."""
        n = getattr(self._router, "num_tracks", self._track_list.GetCount())
        master = getattr(self, "_master_shown", False)     # ligne Master (14f1, M3)
        labels = lambda: [self._track_label(i) for i in range(n)] + (
            [self._master_label()] if master else [])
        if self._track_list.GetCount() != n + master:
            if self._player._cur_track >= n:
                self._player._cur_track = n - 1
            self._track_list.Set(labels())
            from ui.gtk_listbox import select_with_cursor
            select_with_cursor(self._track_list, self._player._cur_track)
            return
        for i, label in enumerate(labels()):
            self._track_list.SetString(i, label)

    def _on_track_list_activate(self, event):
        on_master = getattr(self, "_on_master_line", None)
        if on_master is not None and on_master() and wx.GetKeyState(wx.WXK_RETURN):
            self._master_no_object()                   # Entrée, Alt+Entrée (14f1, M4)
            return
        if wx.GetKeyState(wx.WXK_RETURN) and wx.GetKeyState(wx.WXK_CONTROL):
            self._track_select_dialog()
        elif wx.GetKeyState(wx.WXK_RETURN) and wx.GetKeyState(wx.WXK_ALT):
            self._track_properties_dialog()
        elif wx.GetKeyState(wx.WXK_RETURN):
            self._assign_track_slot()
        else:
            self._play(self._cur_row)

    def _on_pattern_list_activate(self, event):
        if wx.GetKeyState(wx.WXK_ALT):
            self._pattern_properties_dialog()
        else:
            self._play(self._cur_row)

    def _on_listbox_play_activate(self, event):
        self._play(self._cur_row)

    def _on_slot_list_activate(self, event):
        self._assign_track_slot()

    def _on_track_select(self, event):
        idx = self._track_list.GetSelection()
        if idx < 0:
            return
        if self._skip_next_track_select:
            self._skip_next_track_select = False
            return
        if getattr(self, "_master_shown", False) and idx == self._router.num_tracks:
            self._go_to_master_line()                  # pas une piste (14f1, M8)
            return
        if self._player.recording or self._player._count_in > 0:
            self._track_list.SetSelection(self._player._cur_track)
            self._show_status("Changement de piste interdit pendant l'enregistrement")
            return
        self._track_editor.clear_selection()
        self._refresh_track_list()
        self._go_to_track(idx)

    # ------------------------------------------------------------------
    # Mute / Solo exclusifs (Phase 8 étape 6d1, docs/DESIGN.md § 6a N4-N6,
    # N10-N15) : F3 / F4 ; seule la piste courante est en Mute (Solo), et
    # la navigation l'y met. Les drapeaux Mute / Solo sont vraiment écrits.
    # ------------------------------------------------------------------

    EXCLUSIVE_NAMES = {"mute": "Mute", "solo": "Solo"}

    def _toggle_exclusive(self, mode):
        """F3 (mode "mute") / F4 (mode "solo") : active le mode, ou le
        quitte s'il est déjà actif ; F4 en Mute exclusif passe en Solo
        exclusif (N10). Activer pose un Undo et l'applique (N12). Quitter
        rétablit les Mute / Solo d'avant l'activation, avec Undo : une
        vraie bascule (Phase 8 étape 6d2, essai de l'utilisateur ; révise
        N4, où l'état restait)."""
        name = self.EXCLUSIVE_NAMES[mode]
        if self._player.recording or self._player._count_in > 0:
            self._show_status(f"{name} exclusif : impossible pendant l'enregistrement")
            return
        r = self._router
        if getattr(self, "_exclusive", None) == mode:
            self._add_mix_undo(f"{name} exclusif : Off")
            r.cut_all_notes()
            saved = getattr(self, "_exclusive_saved", None)
            if saved is not None:
                r._track_mutes, r._track_solos = list(saved[0]), list(saved[1])
            self._exclusive = self._exclusive_saved = None
            self._refresh_track_list()
            self._show_status(f"{name} exclusif : Off — Mute et Solo d'avant rétablis")
            return
        t = self._player._cur_track
        # Undo AVANT de noter le mode (Phase 8 étape 18c3, essai : Ctrl+Z du
        # premier F4 laissait le mode actif, et F4 le quittait)
        self._add_mix_undo(f"{name} exclusif : piste {t + 1}")
        if getattr(self, "_exclusive", None) is None:   # état d'avant le mode
            self._exclusive_saved = (list(r._track_mutes), list(r._track_solos))
        self._exclusive = mode
        self._apply_exclusive(t)
        self._show_status(f"{name} exclusif : On — piste {t + 1}")

    def _apply_exclusive(self, t):
        """Solo exclusif : solo de t seul, t démutée ; Mute exclusif : mute
        de t seul, aucun solo (N11). Toutes les notes coupées avant (N1)."""
        r = self._router
        r.cut_all_notes()
        n = len(r._track_mutes)
        if self._exclusive == "solo":
            r._track_solos = [i == t for i in range(n)]
            r._track_mutes[t] = False
        else:
            r._track_mutes = [i == t for i in range(n)]
            r._track_solos = [False] * n
        self._refresh_track_list()

    def _quit_exclusive(self, modes=("mute", "solo")):
        """Quitte le mode exclusif s'il est parmi modes (X, S, Shift+X,
        Shift+S : N14, N15) ; retourne la fin d'annonce, ou ""."""
        mode = getattr(self, "_exclusive", None)
        if mode is None or mode not in modes:
            return ""
        self._exclusive = self._exclusive_saved = None
        return f" — {self.EXCLUSIVE_NAMES[mode]} exclusif : Off"

    def _reset_mute_solo(self):
        """F5 : tous les Mute et Solo de piste retirés, et le mode exclusif
        quitté — Shift+X et Shift+S à la fois (Phase 8 étape 6d2). Undo
        s'il y a quelque chose à défaire ; toutes les notes coupées."""
        r = self._router
        if any(r._track_mutes) or any(r._track_solos):
            self._add_mix_undo("Réinitialiser Mute / Solo")
        r.cut_all_notes()
        r.unmute_all_tracks()
        r.unsolo_all_tracks()
        quit_ = self._quit_exclusive()
        self._refresh_track_list()
        self._show_status("Toutes les Pistes: Mute et Solo réinitialisés" + quit_)

    def _track_nav(self, idx):
        """Haut / Bas dans la liste des pistes (24d4) : la piste courante
        change tout de suite (les touches suivantes la visent), le reste
        (_go_to_track) après TRACK_FOLLOW_MS sans autre mouvement ; rien
        d'autre ne touche l'écran pendant que la liste défile, Orca lit
        chaque ligne."""
        pending = getattr(self, "_track_follow", None)
        if pending is None:
            self._track_follow_from = self._player._cur_track
        else:
            pending.Stop()
        self._player._cur_track = idx
        self._track_follow = wx.CallLater(TRACK_FOLLOW_MS, self._track_follow_now)

    def _track_follow_now(self):
        """Fin du défilement : la piste courante est suivie (_go_to_track)."""
        self._track_follow = None
        idx = self._player._cur_track
        old, self._player._cur_track = self._track_follow_from, self._track_follow_from
        self._go_to_track(idx, old)

    def _track_follow_flush(self):
        """Suivi en attente fait tout de suite (avant une commande qui en a
        besoin, ou à la fermeture)."""
        pending = getattr(self, "_track_follow", None)
        if pending is not None:
            pending.Stop()
            self._track_follow_now()

    def _on_track_list_leave(self, event):
        """Focus quitté (Tab, souris, menu) : suivi en attente fait (24d4)."""
        event.Skip()
        self._track_follow_flush()

    def _show_slot_cursor(self, event=None):
        """Curseur de la liste des slots posé quand elle reçoit le focus
        (24d4) : posé pendant la navigation dans les pistes, il détournait
        Orca de la liste des pistes."""
        if event is not None:
            event.Skip()
        select_with_cursor(self._slot_choice, self._slot_choice.GetSelection())

    def _go_to_track(self, idx, old=None):
        from rack import InstrumentType
        if self._player.recording or self._player._count_in > 0:
            self._track_list.SetSelection(self._player._cur_track)
            self._show_status("Changement de piste interdit pendant l'enregistrement")
            return
        old = self._player._cur_track if old is None else old
        self._player._cur_track = idx
        self._cur_slot = self._router.slot_for_track(idx)
        if self._slot_choice.HasFocus():
            select_with_cursor(self._slot_choice, self._cur_slot)
        else:                                        # curseur posé au focus (24d4)
            self._slot_choice.SetSelection(self._cur_slot)
        self._apply_auto_input_mode()                # Phase 8 étape 9b1 (K5)
        self._router.reset_kit_pad()
        self._refresh_grid()
        slot = self._rack.get_slot(self._cur_slot)
        status = f"Piste {idx + 1} — {slot.name}"
        mode = getattr(self, "_exclusive", None)
        if mode is not None and idx != old:          # la navigation suit (N5, N11, N12)
            name = self.EXCLUSIVE_NAMES[mode]
            self._add_mix_undo(f"{name} exclusif : piste {idx + 1}", ("exclusive", mode))
            self._apply_exclusive(idx)
            status += f" — {name} exclusif"
        self._show_status(status)
        if slot.plays_notes:                        # synthé ou banque (17d1)
            self._router.load_slot_preview(self._cur_slot)
        elif slot.type == InstrumentType.KIT:
            self._load_kit_slot(self._cur_slot)     # mode Rack : sans renommer (M12)
        if self._midi_editor_window is not None:
            self._midi_editor_window.refresh()

    def _on_slot_choice(self, event):
        """Curseur sur un slot de la liste : son nom seulement. Rien n'est
        chargé — un kit remplacerait la batterie du pattern (essai de
        l'utilisateur, Phase 8 étape 5d3) ; Ctrl+T ou Entrée l'assigne et le
        charge."""
        idx  = self._listed_slot()
        slot = self._rack.get_slot(idx)
        if slot.is_empty:
            self._show_status(f"Slot {idx + 1:02d}: vide — Alt+X pour charger")
        else:
            self._show_status(f"Slot {idx + 1:02d}: {slot.name} (Ctrl+T pour assigner)")

    def _update_slot_list(self, listed=None):
        """Libellés de la liste des slots ; la sélection reste sur listed
        (slot visé par l'Explorateur), sinon sur le slot joué."""
        self._slot_choice.Set(self._rack.labels())
        select_with_cursor(self._slot_choice, self._cur_slot if listed is None else listed)
