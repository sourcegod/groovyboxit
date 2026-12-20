#python3
"""
    File: src/ui/mw_insert_event.py
    Mixin MainWindow — Insertion > Insérer un événement… (Ctrl+Shift+E,
    Phase 9 étape 26b4, docs/DESIGN.md § Avenant 26b4) : note, CC, Pitch
    Bend ou Program Change sur la piste MIDI courante ; un point d'Undo,
    annonce. Aussi depuis l'éditeur MIDI (parent=, status=, after=).
    Refus : ligne Master, piste audio, piste gelée, enregistrement.
    Date: Sun, 20/12/2026
    Author: Coolbrother
"""
import wx

from audio.synth_engine import midi_to_note_name
from midi.midi_editor import MidiEditor
from midi.midi_parser import describe_cc, describe_program
from pattern import ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH, Pattern
from .dialogs_insert_event import BEND, CC, NOTE, InsertEventDialog
from .midi_editor_dialogs import DRUM_CHANNEL

ACTION = "Insertion d'événement"


def sync_bank_after_edit(main, new_ev):
    """Program Change ou CC édité ou inséré sur une piste Banque (Phase 7
    étape 17h1, § 17e3 O3) : un Program Change d'entête (1.1.1) donne son
    canal à la piste ; puis poursuite, pour entendre aussitôt l'instrument."""
    router, track = main._router, new_ev["track"]
    if track >= router.num_tracks or router._chan_slot_of(track) is None:
        return
    if new_ev["type"] == "pgm" and new_ev["offset"] == 0:
        router.set_track_channel(track, new_ev["channel"])
    router.chase(main._player._pattern._tape, main._player._current_offset())
    main._refresh_track_list()


class InsertEventMixin:

    _insert_event_dialog_factory = InsertEventDialog         # remplacé en test
    _insert_event_last = None      # dernières valeurs insérées (session)

    def _insert_event_refused(self, track, on_list, status):
        """on_list : appel depuis la fenêtre principale (ligne Master possible)."""
        if on_list and self._on_master_line():
            self._master_no_object()
            return True
        if self._is_audio_track(track):
            self._alert_beep()
            (status or self._show_status)(f"{ACTION} impossible sur une piste audio")
            return True
        return (self._track_count_refused(ACTION, status=status)
                or self._frozen_refused([track], ACTION, status=status))

    def _insert_event_note_kind(self, track):
        """(etype, libellés) des notes de la piste, comme « Insérer une note »
        de l'éditeur : 128 notes (synthé, banque, SFZ, kit pitché), ou pads."""
        _idx, slot = self._router._eff_slot(track)
        notes = [f"{n:3d}  {midi_to_note_name(n)}" for n in range(128)]
        if slot.plays_notes:
            return ETYPE_PATCH, notes
        synth = self._router.kit_synth
        if self._snd.note_map or (synth and synth.is_loaded()):
            return ETYPE_KIT, notes
        return ETYPE_GRID, [f"{p + 1:3d}  {self._insert_event_pad_name(p)}"
                            for p in range(self._player._pattern._num_pads)]

    def _insert_event_pad_name(self, pad):
        name = self._player.voice_manager.get_name(pad) if pad < 16 else ""
        return name or f"Pad_{pad + 1:02d}"

    def _insert_event_dialog(self, parent=None, status=None, defaults=None, after=None):
        """Dialogue, puis insertion ; le nouvel événement, ou None. defaults :
        valeurs de départ de l'éditeur (note, vélocité). after(ev) : appelé
        avant l'annonce, rend un complément d'annonce."""
        p, pat = self._player, self._player._pattern
        say, track = status or self._show_status, p._cur_track
        if self._insert_event_refused(track, parent is None, status):
            return None
        etype, choices = self._insert_event_note_kind(track)
        pos = int(p._current_offset())
        values = {"dur_steps": max(1, round(Pattern.grid_step_size(
            p._grid_idx, pat._num_steps, pat.resolution())))}
        values.update(self._insert_event_last or {})
        values.update(defaults or {})
        if etype == ETYPE_GRID:
            values["note"] = p.last_played_pad or 0
        values["channel"] = self._router.track_channel_now(track)
        dlg = self._insert_event_dialog_factory(
            parent or self, pat._num_bars, pat._num_beats, pat._num_steps, pos, choices,
            note_label="Pad" if etype == ETYPE_GRID else "Note",
            with_dur=etype != ETYPE_GRID, values=values, bell=self._alert_beep)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                say(f"{ACTION} annulée")
                return None
            values = dlg.get_values()
        finally:
            dlg.Destroy()
        return self._insert_event(track, etype, values, say, after)

    def _insert_event(self, track, etype, v, say, after=None):
        p, pat, me = self._player, self._player._pattern, MidiEditor()
        bar, step = divmod(v["pos"], pat._num_steps)
        where = (pat, track, bar, step)
        kind, channel = v["type"], v["channel"]
        if kind == NOTE:
            name = self._insert_event_pad_name(v["note"]) if etype == ETYPE_GRID \
                else midi_to_note_name(v["note"])
            title, said = "note", f"Note {name} insérée, vélocité {v['vel']}"
        elif kind == CC:
            title = f"CC #{v['cc_num']}"
            name = describe_cc(v["cc_num"])
            said = f"{title}{' ' + name if name else ''} inséré, valeur {v['cc_value']}"
        elif kind == BEND:
            title, said = "Pitch Bend", f"Pitch Bend inséré, valeur {v['bend']:+d}"
        else:
            title = "Program Change"
            name = describe_program(v["program"], channel == DRUM_CHANNEL)
            said = f"{title} inséré, {v['program']}{' ' + name if name else ''}"

        self._add_undo(f"Insérer {title}")
        if kind == NOTE:
            dur = round(v["dur_steps"] * pat.ms_per_step_at(v["pos"]))
            new_ev = me.insert_note(pat, etype, track, bar, step, v["note"], vel=v["vel"],
                                    dur=dur, channel=channel)
        elif kind == CC:
            new_ev = me.insert_cc(*where, v["cc_num"], v["cc_value"], channel)
        elif kind == BEND:
            new_ev = me.insert_bend(*where, v["bend"], channel)
        else:
            new_ev = me.insert_pgm(*where, v["program"], channel)
        if new_ev is None:
            self._pop_last_undo()
            say(f"{ACTION} annulée (hors limites)")
            return None

        last = dict(v)
        del last["pos"], last["channel"]
        if etype == ETYPE_GRID:            # pad, pas une note
            del last["note"], last["dur_steps"]
        self._insert_event_last = {**(self._insert_event_last or {}), **last}
        p._compute_offsets()
        if p.playing:
            p._wakeup.set()
        if kind != NOTE:
            sync_bank_after_edit(self, new_ev)
        if self._midi_editor_window is not None:
            self._midi_editor_window.refresh()             # rafraîchit aussi la grille
        else:
            self._refresh_grid()
        more = after(new_ev) if after is not None else ""
        say(f"{said}, {self._tempo_pos_str(v['pos'])}{more or ''}")
        return new_ev
