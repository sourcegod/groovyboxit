import os
import wx
from rack import InstrumentType
from project_manager import ProjectManager
from .dialogs import ExplorerDialog, PadPropertiesDialog, BankSlotDialog
from .dialogs_sfz import SfzSlotDialog, stored_source
from audio.sfz_sources import read_source


class PadMixin:
    """Méthodes MainWindow relatives aux pads, kits, voix et explorer."""

    def _on_pad_select(self, event):
        idx = self._pad_list.GetSelection()
        if idx < 0:
            return
        self._cur_row = idx

    def _on_pad_list_key_nav(self, event):
        idx = self._pad_list.GetSelection()
        if idx < 0:
            return
        self._cur_row = idx
        if self._autoplay:
            self._play(idx)

    def _on_pad_list_activate(self, event):
        if wx.GetKeyState(wx.WXK_ALT):
            self._pad_properties_dialog()
        else:
            self._play(self._cur_row)

    def _pad_label(self, pad_idx):
        name = self._player.voice_manager.get_name(pad_idx)
        if name:
            return f"Pad_{pad_idx + 1:02d} - {name}"
        return f"Pad_{pad_idx + 1:02d}"

    def _refresh_pad_list(self):
        sel = self._pad_list.GetSelection()
        self._pad_list.Set([self._pad_label(i) for i in range(self.ROWS)])
        self._pad_list.SetSelection(sel if sel != wx.NOT_FOUND else 0)

    def _pad_properties_dialog(self):
        pad_idx = self._cur_row
        vm      = self._player.voice_manager
        v       = vm.get_voice(pad_idx)
        orig    = dict(
            volume      = v.volume,
            pan         = v.pan,
            mute        = v.mute,
            solo        = v.solo,
            duration_ms = v.duration_ms,
        )
        # Undo avant le dialog, retiré si Annuler ou rien de changé (Phase 7
        # étape 13b1, D3, même schéma que TrackPropertiesDialog).
        self._add_undo(f"Propriétés pad {pad_idx + 1}")

        def apply(vol, pan, mute, solo, dur):
            vm.set_volume(pad_idx, vol)
            vm.set_pan(pad_idx, pan)
            vm.set_mute(pad_idx, mute)
            vm.set_solo(pad_idx, solo)
            vm.set_duration_ms(pad_idx, dur)
            self._refresh_voice_display(pad_idx)

        def play_pad():
            self._play(pad_idx)

        dlg = PadPropertiesDialog(
            self, pad_idx,
            orig['volume'], orig['pan'],
            orig['mute'], orig['solo'], orig['duration_ms'],
            on_change=apply, on_play=play_pad, on_play_toggle=self._play_toggle,
        )
        result = dlg.ShowModal()
        values = (dlg.get_volume(), dlg.get_pan(),
                  dlg.get_mute(), dlg.get_solo(), dlg.get_duration_ms())
        if result == wx.ID_OK and values != tuple(orig.values()):
            apply(*values)
            self._show_status(f"Pad {pad_idx + 1}: propriétés mises à jour")
        else:
            apply(*orig.values())
            self._pop_last_undo()
            if result == wx.ID_OK:
                self._show_status(f"Pad {pad_idx + 1}: propriétés inchangées")
            else:
                self._show_status(f"Pad {pad_idx + 1}: modifications annulées")
        dlg.Destroy()

    def _debug_pad_status(self, pad_idx, midi_note_in=None):
        slot = self._rack.get_slot(self._cur_slot)
        parts = [f"Pad {pad_idx + 1}"]
        if midi_note_in is not None:
            parts.append(f"MIDI in: {midi_note_in}")
        if slot.type == InstrumentType.KIT and self._snd.note_map:
            kit_note = midi_note_in if midi_note_in is not None \
                       else self._snd.kit_base + self._snd.kit_offset + pad_idx
            parts.append(f"kit_note: {kit_note}")
        parts.append(f"shift_pad: {self._shift_pad}")
        msg = " | ".join(parts)
        print(msg)
        self._show_status(msg)

    def _kit_status(self):
        base   = self._snd.kit_base + self._snd.kit_offset
        offset = self._snd.kit_offset
        sign   = f"+{offset}" if offset >= 0 else str(offset)
        return (f"Kit: {self._snd._kit_name} | "
                f"Pads 1-16 → notes {base}–{base + 15} | "
                f"shift: {sign}")

    def _shift_kit(self, delta):
        new_labels = self._snd.shift_kit(delta)
        for i, label in enumerate(new_labels):
            self._player.voice_manager.set_name(i, label)
        self._refresh_pad_list()
        msg = self._kit_status()
        print(msg)
        self._show_status(msg)

    def _load_kit_slot(self, slot_idx, rename=None):
        """Charge le kit du slot. rename : donne aux pads les libellés du
        kit ; par défaut, sauf en mode Rack, où les noms de pads tiennent
        ceux des pistes (Phase 8 étape 5d1, docs/DESIGN.md § 5a M12)."""
        if rename is None:
            rename = not getattr(self._router, "rack_mode", False)
        slot = self._rack.get_slot(slot_idx)
        if slot.type != InstrumentType.KIT:
            return
        kit_path = slot.config.get("kit", "")
        if kit_path and os.path.isfile(kit_path):
            try:
                labels, wav_paths = self._snd.load_kit(kit_path)
                for i, label in enumerate(labels if rename else []):
                    self._player.voice_manager.set_name(i, label)
                for i, group in enumerate(self._snd.mute_groups):
                    self._player.voice_manager.set_mute_group(i, group)
                self._refresh_pad_list()
                self._show_status(self._kit_status())
                return
            except Exception as e:
                self._show_status(f"Erreur kit JSON: {e}")
        self._snd.load_sounds()
        self._show_status("Kit: sons media par défaut")

    def _apply_rack_kit(self, tape):
        """Pattern en mode Rack (Phase 8 étape 5b1, docs/DESIGN.md § 5a M5,
        M6, M12) : charge le kit que jouent ses canaux (slot 10 d'abord),
        pour ses sons seulement — les noms de pads tiennent ceux des pistes —
        et dit dans la barre d'état quels autres kits l'entendent et quels
        canaux restent muets. Rien en mode normal."""
        msgs = self._rack_kit_messages(tape)
        if msgs:
            self._show_status(" — ".join(msgs))

    def _rack_kit_messages(self, tape):
        """Charge le kit d'un pattern en mode Rack (voir _apply_rack_kit) et
        rend les avertissements ([] en mode normal ou sans rien à dire) ;
        l'import MIDI les joint à son compte rendu (Phase 8 étape 5f1)."""
        if not self._router.rack_mode:
            return []
        report = self._router.rack_report(tape)
        msgs   = []
        kit_idx = report["kit"]
        if kit_idx is not None:
            path = self._rack.get_slot(kit_idx).config.get("kit", "")
            if path and os.path.isfile(path):
                if self._snd.kit_path != os.path.abspath(path):
                    try:
                        self._snd.load_kit(path)
                        for i, group in enumerate(self._snd.mute_groups):
                            self._player.voice_manager.set_mute_group(i, group)
                    except Exception as e:
                        msgs.append(f"Erreur kit JSON: {e}")
            elif self._snd.kit_path is not None:
                self._snd.load_sounds()               # sons media par défaut
        if report["other_kits"]:
            others = ", ".join(str(i + 1) for i in report["other_kits"])
            msgs.append(f"Mode Rack : un seul kit à la fois — slot{'s' if len(report['other_kits']) > 1 else ''} "
                        f"{others} joue{'nt' if len(report['other_kits']) > 1 else ''} "
                        f"le kit du slot {kit_idx + 1}")
        if report["muted"]:
            chans = ", ".join(str(c + 1) for c in report["muted"])
            plural = len(report["muted"]) > 1
            msgs.append(f"Mode Rack : {'canaux' if plural else 'canal'} {chans} "
                        f"muet{'s' if plural else ''} (slot vide, aucun slot Banque)")
        return msgs

    def _open_explorer(self):
        before = wx.Window.FindFocus()     # avant l'Explorateur (essai de 21f1, Media)
        dlg = ExplorerDialog(self)
        if dlg.ShowModal() != wx.ID_OK:
            dlg.Destroy()
            return
        choice = dlg.get_selection()
        dlg.Destroy()
        if choice == "Projects":
            self._explorer_projects()
        elif choice == "Preset":
            self._explorer_preset()
        elif choice == "Kit":
            self._explorer_kit()
        elif choice == "Patch":
            self._explorer_patch()
        elif choice == "Sound":
            self._explorer_sound()
        elif choice == "Banque":
            self._explorer_bank()
        elif choice == "SFZ":
            self._explorer_sfz()
        elif choice == "Media":
            self._insert_media_dialog(before)          # Phase 9 étape 21f1 (M1)

    def _explorer_dir(self, user_dir, app_sub=""):
        """Dossier de départ de l'Explorateur (Phase 8 étape 10f1, § 10a P8) :
        celui de l'utilisateur s'il existe, sinon celui de l'appli (projets
        de démonstration, ou sous-dossier app_sub des banques de l'appli),
        sinon le dossier personnel."""
        cfg = getattr(self, "_cfg", None)
        candidates = [user_dir]
        if cfg is not None:
            candidates.append(os.path.join(cfg.app_banks_dir, app_sub) if app_sub
                              else cfg.app_projects_dir)
        for path in candidates:
            if path and os.path.isdir(path):
                return path
        return os.path.expanduser("~")

    def _explorer_projects(self):
        projects_dir = self._explorer_dir(self._projects_dir)
        dlg = wx.FileDialog(self, "Ouvrir un projet…",
                            defaultDir=projects_dir,
                            wildcard=ProjectManager.WILDCARD,
                            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
        if dlg.ShowModal() == wx.ID_OK:
            self._project_path = dlg.GetPath()
            self._load_project()
            self._remember_project()                 # dernier projet (10f1, P5)
            self._show_status(self._project_loaded_msg())
        dlg.Destroy()

    def _explorer_preset(self):
        start = self._presets_dir if os.path.isdir(self._presets_dir) else os.path.expanduser("~")
        dlg = wx.FileDialog(self, "Choisir un preset (*.json)",
                            defaultDir=start,
                            wildcard="Preset JSON (*.json)|*.json",
                            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
        if dlg.ShowModal() == wx.ID_OK:
            self._preset_path = dlg.GetPath()
            self._load_preset()
            self._show_status(f"Preset: {os.path.basename(self._preset_path)}")
        dlg.Destroy()

    def _explorer_kit(self):
        start = self._explorer_dir(self._kits_dir, "KITS")
        dlg = wx.FileDialog(self, "Choisir un kit (*.json)",
                            defaultDir=start,
                            wildcard="Kit JSON (*.json)|*.json",
                            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
        if dlg.ShowModal() == wx.ID_OK:
            target    = self._listed_slot()           # slot visé dans la liste (5d3)
            json_path = dlg.GetPath()
            kit_name  = os.path.splitext(os.path.basename(json_path))[0]
            self._rack.set_slot(target, InstrumentType.KIT,
                                kit_name, {"kit": json_path})
            self._update_slot_list(target)
            self._apply_auto_input_mode()            # slot joué changé ? (9b1, K5)
            if target == self._cur_slot:             # le slot joué : sons chargés
                self._load_kit_slot(target)
            else:                                    # sinon la batterie ne change pas
                self._show_status(f"Slot {target + 1:02d}: kit {kit_name} (Ctrl+T pour assigner)")
        dlg.Destroy()

    def _explorer_patch(self):
        start = self._explorer_dir(self._patches_dir, "PATCHS")
        dlg = wx.FileDialog(self, "Choisir un patch (*.json)",
                            defaultDir=start,
                            wildcard="Patch JSON (*.json)|*.json",
                            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
        if dlg.ShowModal() == wx.ID_OK:
            target     = self._listed_slot()          # slot visé dans la liste (5d3)
            json_path  = dlg.GetPath()
            patch_name = os.path.splitext(os.path.basename(json_path))[0]
            self._rack.set_slot(target, InstrumentType.SYNTH,
                                patch_name, {"patch": json_path})
            self._update_slot_list(target)
            self._apply_auto_input_mode()            # slot joué changé ? (9b1, K5)
            self._router.reload_slot(target)         # pistes de ce slot : nouveau patch
            if target != self._cur_slot and self._rack.get_slot(self._cur_slot).plays_notes:
                self._router.load_slot_preview(self._cur_slot)   # le clavier garde son son
        dlg.Destroy()

    def _explorer_bank(self):
        """Slot courant en slot Banque : fichier et emplacement (Phase 7
        étape 17h1, docs/DESIGN.md § 17e2 R9). Undo posé avant, retiré si
        Annuler ou rien changé ; nom du slot = nom du fichier. Slot visé :
        celui de la liste (5d3) ; préécoute seulement si c'est le slot joué."""
        target = self._listed_slot()
        slot = self._rack.get_slot(target)
        files = self._rack.bank_files
        if slot.type == InstrumentType.BANK:
            bank_slot = slot.bank_slot()
        else:   # premier emplacement vide, sinon le premier
            bank_slot = next((i for i, f in enumerate(files) if f is None), 0)
        self._add_undo(f"Banque slot {target + 1:02d}")
        dlg = BankSlotDialog(self, target, files, bank_slot, self._gm_soundfont,
                             self._explorer_dir(self._soundfonts_dir,
                                                "sf2"))   # 10f1
        if dlg.ShowModal() != wx.ID_OK:
            dlg.Destroy()
            self._pop_last_undo()
            self._show_status("Banque : annulé")
            return
        bank_slot, path = dlg.get_bank_slot(), dlg.get_path()
        dlg.Destroy()
        name   = os.path.splitext(os.path.basename(path))[0] or f"Banque {bank_slot + 1}"
        config = {"bank_slot": bank_slot}
        if not path or (slot.type == InstrumentType.BANK and slot.config == config
                        and slot.name == name and files[bank_slot] == path):
            self._pop_last_undo()
            self._show_status("Banque : inchangé" if path else "Banque : aucun fichier")
            return
        others = (self._rack.get_slot(i) for i in range(self._rack.NUM_SLOTS)
                  if i != target)
        shared = [s.index + 1 for s in others
                  if s.type == InstrumentType.BANK and s.bank_slot() == bank_slot]
        replaced = files[bank_slot] not in (None, path)
        self._rack.set_bank_file(bank_slot, path)
        self._rack.set_slot(target, InstrumentType.BANK, name, config)
        self._update_slot_list(target)
        self._apply_auto_input_mode()                # slot joué changé ? (9b1, K5)
        self._router.sync_banks()
        if target == self._cur_slot:
            self._router.load_slot_preview(target)
        self._refresh_track_list()
        msg = f"Slot {target + 1:02d}: banque {name}, emplacement {bank_slot + 1}"
        if replaced and shared:
            msg += " — son changé aussi pour les slots " + ", ".join(f"{i:02d}" for i in shared)
        self._show_status(msg + self._engine_off_note(InstrumentType.BANK))

    def _engine_off_note(self, slot_type):
        """Fin de message quand le moteur d'un slot Banque ou Synth SFZ est
        coupé ou absent (Phase 8 étape 7h1, docs/DESIGN.md § 7a2 Z7) : le
        slot est gardé, mais muet."""
        if slot_type == InstrumentType.BANK and self._router.bank_engine is None:
            return " — FluidSynth désactivé ou absent : slot muet"
        if slot_type == InstrumentType.SFZ and self._router.sfz_engine is None:
            return " — sfizz désactivé ou absent : slot muet"
        return ""

    def _explorer_sfz(self):
        """Slot visé (celui de la liste, 5d3) en Synth SFZ : source de
        programmes et gain (Phase 8 étape 7h1, docs/DESIGN.md § 7a3 Z26 ;
        gain 7f2). Undo posé avant, retiré si Annuler ou rien changé ; nom
        du slot = nom de la source ; un slot déjà SFZ garde ses autres
        réglages (programme GM de l'export…)."""
        target = self._listed_slot()
        slot = self._rack.get_slot(target)
        is_sfz = slot.type == InstrumentType.SFZ
        current = self._router.sfz_path(slot) if is_sfz else None
        gain = slot.sfz_gain_db() if is_sfz else 0
        self._add_undo(f"SFZ slot {target + 1:02d}")
        sfz_dir = self._explorer_dir(self._sfz_dir, "sfz")   # 10f1
        dlg = SfzSlotDialog(self, target, sfz_dir, current, gain)
        if dlg.ShowModal() != wx.ID_OK or dlg.get_source() is None:
            dlg.Destroy()
            self._pop_last_undo()
            self._show_status("SFZ : annulé")
            return
        path, gain_db, entry = dlg.get_source(), dlg.get_gain_db(), dlg.get_entry()
        dlg.Destroy()
        stored = stored_source(path, self._sfz_dir)
        base = {k: v for k, v in slot.config.items() if k != "sfz_file"} if is_sfz else {}
        config = {**base, "sfz_source": stored, "sfz_gain_db": int(gain_db)}
        name = entry.name if entry else read_source(path).name
        if is_sfz and slot.config == config and slot.name == name:
            self._pop_last_undo()
            engine = self._router.sfz_engine
            if engine is not None and engine.source_stale(target):
                # Même source, contenu modifié (essai de 7j1) : relue
                self._router.sync_banks()
                if target == self._cur_slot:
                    self._router.load_slot_preview(target)
                self._refresh_track_list()
                count = len(engine.presets(target))
                self._show_status(f"Slot {target + 1:02d}: SFZ {name} relu, "
                                  f"{count} programme{'s' if count > 1 else ''}")
            else:
                self._show_status("SFZ : inchangé")
            return
        self._rack.set_slot(target, InstrumentType.SFZ, name, config)
        self._update_slot_list(target)
        self._apply_auto_input_mode()                # slot joué changé ? (9b1, K5)
        self._router.sync_banks()
        if target == self._cur_slot:
            self._router.load_slot_preview(target)
        self._refresh_track_list()
        count = entry.count if entry else len(read_source(path).programs)
        msg = (f"Slot {target + 1:02d}: SFZ {name}, {count} programme{'s' if count > 1 else ''}"
               + (f", gain {int(gain_db):+d} dB" if gain_db else ""))
        if target != self._cur_slot and self._router.slot_for_track(
                self._player._cur_track) != target:
            msg += " (Ctrl+T pour assigner)"
        self._show_status(msg + self._engine_off_note(InstrumentType.SFZ))

    def _explorer_sound(self):
        start = self._explorer_dir(self._samples_dir, "SAMPLES")
        dlg = wx.FileDialog(self, "Choisir un sample (*.wav)",
                            defaultDir=start,
                            wildcard="Fichiers WAV (*.wav)|*.wav",
                            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
        if dlg.ShowModal() == wx.ID_OK:
            wav_path  = dlg.GetPath()
            pad_name  = os.path.splitext(os.path.basename(wav_path))[0]
            pad_idx   = self._cur_row
            self._snd.load_pad_sound(pad_idx, wav_path)
            if pad_idx < len(self._snd.media_lst):
                self._snd.media_lst[pad_idx] = wav_path
            self._player.voice_manager.set_name(pad_idx, pad_name)
            self._refresh_pad_list()
            self._show_status(f"Pad {pad_idx + 1}: {pad_name}")
        dlg.Destroy()

    def _refresh_voice_display(self, pad_idx):
        vm = self._player.voice_manager
        v  = vm.get_voice(pad_idx)
        self._mute_btns[pad_idx].SetValue(v.mute)
        self._solo_btns[pad_idx].SetValue(v.solo)
        self._vol_ctrls[pad_idx].SetValue(v.volume)
        self._pan_ctrls[pad_idx].SetValue(v.pan)

    def _set_pad_volume_undo(self, pad_idx, vol):
        """Volume de pad avec Undo regroupé (Phase 7 étape 13b1, D1/D2) :
        rien n'est fait si la valeur ne change pas. Retourne le volume."""
        vm  = self._player.voice_manager
        vol = max(0, min(100, int(vol)))
        if vol != vm.get_voice(pad_idx).volume:
            self._add_mix_undo(f"Volume pad {pad_idx + 1}: {vol}", ("pad_volume", pad_idx))
            vm.set_volume(pad_idx, vol)
        return vol

    def _set_pad_pan_undo(self, pad_idx, pan):
        """Pan de pad avec Undo regroupé (Phase 7 étape 15b1, D1) :
        rien n'est fait si la valeur ne change pas. Retourne le pan."""
        vm  = self._player.voice_manager
        pan = max(-100, min(100, int(pan)))
        if pan != vm.get_pan(pad_idx):
            self._add_mix_undo(f"Pan pad {pad_idx + 1}: {pan}", ("pad_pan", pad_idx))
            vm.set_pan(pad_idx, pan)
        return pan

    def _on_vol_spin(self, pad_idx):
        val = self._set_pad_volume_undo(pad_idx, self._vol_ctrls[pad_idx].GetValue())
        self._show_status(f"Pad {pad_idx + 1}: Volume {val}")

    def _on_pan_spin(self, pad_idx):
        val = self._set_pad_pan_undo(pad_idx, self._pan_ctrls[pad_idx].GetValue())
        self._show_status(f"Pad {pad_idx + 1}: Pan {val}")

    def _refresh_all_voice_display(self):
        for r in range(self.ROWS):
            self._refresh_voice_display(r)

    def _on_mute_btn(self, pad_idx):
        self._add_mix_undo(f"Mute pad {pad_idx + 1}")
        muted = self._player.voice_manager.toggle_mute(pad_idx)
        self._mute_btns[pad_idx].SetValue(muted)
        self._show_status(f"Pad {pad_idx + 1}: Mute {'On' if muted else 'Off'}")

    def _on_solo_btn(self, pad_idx):
        self._add_mix_undo(f"Solo pad {pad_idx + 1}")
        soloed = self._player.voice_manager.toggle_solo(pad_idx)
        self._solo_btns[pad_idx].SetValue(soloed)
        self._show_status(f"Pad {pad_idx + 1}: Solo {'On' if soloed else 'Off'}")

    def _play_kit_pitched(self, note_idx, midi=None, velocity=100):
        """Dernier pad joué, transposé : note note_idx du pavé, ou note midi
        du contrôleur (Phase 9 étape 12d3)."""
        last    = self._player.last_played_pad
        pad_idx = last if last is not None else (self._cur_row + self._shift_pad)
        wav_path = self._snd.media_lst[pad_idx] if pad_idx < len(self._snd.media_lst) else None
        self._router.play_kit_pitched(
            note_idx, pad_idx, wav_path,
            self._player.play_sound if midi is None
            else lambda p: self._player.play_sound(p, velocity),
            midi=midi, volume=1.0 if midi is None else velocity / 127.0
        )
