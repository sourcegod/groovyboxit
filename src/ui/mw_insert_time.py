#python3
"""
    File: src/ui/mw_insert_time.py
    Mixin MainWindow — Insertion > Insérer des mesures vides… (Phase 9 étape
    24d1, docs/DESIGN.md § Phase 9 étape 24a1 I1 à I8), comme « Insert
    Time/Measures » de Sonar : dialogue InsertTimeDialog, puis
    time_insert.plan_insert_time / apply_insert_time sur le pattern gardé
    et sur le pattern joué ; limiteurs du TrackEditor ; un point d'Undo ;
    annonce. Pistes : la sélection, sinon la courante ; refus : ligne
    Master, enregistrement, piste gelée, plus de 999 mesures ; lecture
    arrêtée d'abord, position gardée. Depuis l'éditeur MIDI (Phase 9 étape
    25b1, § 25a1 E1-E6) : parent=, status=, tracks= (piste de l'éditeur).
    Date: Sat, 19/12/2026
    Author: Coolbrother
"""
import wx

import time_insert
from .dialogs_insert_time import InsertTimeDialog
from .mw_media import _tracks_text

ACTION = "Insertion de mesures vides"
# unités au masculin (le reste au féminin : mesure, seconde, frame) — 24d3
MASCULINE = (time_insert.BEATS, time_insert.TICKS)


class InsertTimeMixin:

    _insert_time_dialog_factory = InsertTimeDialog          # remplacé en test

    def _insert_time_tracks(self):
        """Pistes visées (I4) : la sélection, sinon la piste courante."""
        sel = sorted(self._track_editor._sel_tracks)
        return sel or [self._player._cur_track]

    def _insert_time_refused(self, status=None, tracks=None):
        """Ligne Master (fenêtre principale seule : tracks donné = piste de
        l'éditeur, une vraie piste, E4), enregistrement."""
        on_master = getattr(self, "_on_master_line", None)
        if tracks is None and on_master is not None and on_master():
            self._master_no_object()
            return True
        return self._track_count_refused(ACTION, status=status)

    def _insert_time_dialog(self, parent=None, status=None, tracks=None):
        """Insertion > Insérer des mesures vides… : dialogue, puis
        insertion ; True si quelque chose a été inséré. parent, status et
        tracks : appel depuis l'éditeur MIDI (25b1) — dialogue posé sur
        l'éditeur, annonces sur sa ligne d'état, sa piste seule."""
        say = status or self._show_status
        if self._insert_time_refused(status=status, tracks=tracks):
            return False
        p, te = self._player, self._track_editor
        live = p._pattern
        dlg = self._insert_time_dialog_factory(
            parent or self, live._num_bars, live._num_beats, live._num_steps,
            int(p._current_offset()), te._lim_left, te._lim_right,
            live._loop_start, live._loop_end, on_play_toggle=self._play_toggle,
            bell=self._alert_beep)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                say(f"{ACTION} annulée")
                return False
            values = dict(pos=dlg.get_position(), count=dlg.get_count(), unit=dlg.get_unit(),
                          unit_label=dlg.get_unit_label(dlg.get_count()),
                          events=dlg.get_events(), marks=dlg.get_shift_marks(),
                          tempos=dlg.get_shift_tempos())
        finally:
            dlg.Destroy()
        return self._insert_time(**values, tracks=tracks, status=status)

    def _insert_time(self, pos, count, unit, unit_label, events=True, marks=False,
                     tempos=False, tracks=None, status=None):
        """Insère count unités au pas pos (I5 à I8) ; tracks : pistes visées
        (None : sélection, sinon la courante) ; status : ligne d'état."""
        p, te = self._player, self._track_editor
        live = p._pattern
        say = status or self._show_status
        tracks = self._insert_time_tracks() if tracks is None else list(tracks)
        if events and self._frozen_refused(tracks, ACTION, status=status):
            return False
        self._stop_playback_for_render()               # position gardée
        live._bpm = p.bpm                              # tempo de départ du player
        steps = time_insert.steps_for(live, unit, count, pos, start_bpm=p.bpm)
        router = getattr(self, "_router", None)
        clip_info = None
        if router is not None and hasattr(router, "clip_file_info"):
            clip_info = lambda payload: router.clip_file_info(payload.get("file", ""))   # noqa: E731
        plan = time_insert.plan_insert_time(
            live, pos, steps, tracks, events=events, shift_tempos=tempos, shift_marks=marks,
            limiters=(te._lim_left, te._lim_right), clip_info=clip_info, start_bpm=p.bpm)
        if plan.refused is not None:
            self._alert_beep()
            say(f"{ACTION} impossible : {plan.refused}")
            return False

        title = f"Insérer {count} {unit_label} vide{'s' if count > 1 else ''}"
        self._add_undo(title)                          # un point d'Undo (I8)
        store = self._pattern_list[self._cur_pattern_idx]
        time_insert.apply_insert_time(store, plan)
        time_insert.apply_insert_time(live, plan)
        if plan.tempo_changes is not None:
            p._set_changes(plan.tempo_changes)
            store._tempo_changes = list(live._tempo_changes)
        te._lim_left, te._lim_right = plan.limiters
        p._loop_remaining = live._loop_count

        self._pattern_cache_dirty.add(self._cur_pattern_idx)
        p._compute_offsets()
        if router is not None:
            router.chase(live._tape, p._current_offset())
        self._refresh_grid()
        if hasattr(self, "_refresh_pattern_listbox"):
            self._refresh_pattern_listbox()
        if hasattr(self, "_update_bpm_display"):
            self._update_bpm_display()
        if getattr(self, "_midi_editor_window", None) is not None:
            self._midi_editor_window.refresh()
        say(self._insert_time_report(plan, count, unit_label, unit))
        return True

    def _insert_time_report(self, plan, count, unit_label, unit):
        """« 2 mesures vides insérées à 3:1:1 : pistes 1, 3 ; pattern de 10
        mesures » (+ ticks obtenus pour Secondes / Frames, coupes)."""
        what = f"{count} {unit_label} vide{'s' if count > 1 else ''}"
        verb = "inséré" + ("" if unit in MASCULINE else "e") + ("s" if count > 1 else "")
        msg = f"{what} {verb} à {self._tempo_pos_str(plan.pos)}"
        if plan.events:
            msg += f" : {_tracks_text(plan.tracks)}"
        details = []
        if unit in (time_insert.SECONDS, time_insert.FRAMES):
            details.append(f"{plan.steps} tick{'s' if plan.steps > 1 else ''}")
        if plan.notes_cut:
            n = plan.notes_cut
            details.append(f"{n} note{'s' if n > 1 else ''} raccourcie{'s' if n > 1 else ''}")
        if plan.clips_cut:
            n = plan.clips_cut
            details.append(f"{n} clip{'s' if n > 1 else ''} coupé{'s' if n > 1 else ''}")
        details.append(f"pattern de {plan.num_bars} mesure{'s' if plan.num_bars > 1 else ''}")
        return msg + " ; " + " ; ".join(details)
