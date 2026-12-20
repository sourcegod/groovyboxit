#python3
"""
    File: src/ui/mw_controller_series.py
    Mixin MainWindow — Insertion > Série de contrôleurs… (Phase 9 étape
    26f1, docs/DESIGN.md § Phase 9 étape 26a1 S1 à S9), comme « Insert
    Series of Controllers » de Sonar : dialogue ControllerSeriesDialog, puis
    controller_series.plan_series / apply_series sur le pattern gardé et
    sur le pattern joué ; un point d'Undo ; annonce. Pistes : la sélection,
    sinon la courante, pistes audio laissées de côté ; refus : ligne
    Master, enregistrement, piste gelée, toutes les pistes audio. Depuis
    l'éditeur MIDI : parent=, status=, tracks= (piste de l'éditeur, comme
    l'étape 25). Canal (avenant 26f2) : celui de chaque piste par défaut,
    ou un canal choisi pour toutes. Entête de banque remplacée à 1.1.1 : banque suivie
    (sync_bank_after_edit, comme Insérer un événement).
    Date: Sun, 20/12/2026
    Author: Coolbrother
"""
import wx

import controller_series as cs
from midi.midi_parser import describe_cc
from .dialogs_controller_series import ControllerSeriesDialog
from .mw_insert_event import sync_bank_after_edit
from .mw_media import _tracks_text

ACTION = "Série de contrôleurs"


def series_name(kind, number):
    """« CC 7 Channel Volume », « Pitch Bend », « Program Change »."""
    if kind == cs.CC:
        name = describe_cc(number)
        return f"CC {number}{' ' + name if name else ''}"
    return "Pitch Bend" if kind == cs.BEND else "Program Change"


def _channels_text(plan):
    """« canal 3 » (un seul canal pour toutes les pistes), sinon « canal de
    chaque piste » (avenant 26f2)."""
    channels = set(plan.channels.values())
    if len(channels) == 1:
        return f"canal {channels.pop() + 1}"
    return "canal de chaque piste"


class ControllerSeriesMixin:

    _controller_series_dialog_factory = ControllerSeriesDialog   # remplacé en test
    _controller_series_last = None      # derniers réglages (session, S3)

    def _controller_series_tracks(self, tracks=None):
        """Pistes visées (S7) : tracks (éditeur), sinon la sélection, sinon
        la courante ; pistes audio laissées de côté (S8)."""
        if tracks is None:
            tracks = sorted(self._track_editor._sel_tracks) or [self._player._cur_track]
        return [t for t in tracks if not self._is_audio_track(t)]

    def _controller_series_refused(self, status=None, tracks=None):
        """Refus avant le dialogue (S8) : ligne Master (fenêtre principale),
        enregistrement, pistes toutes audio, piste gelée. Retourne les
        pistes visées, ou None si refusé."""
        say = status or self._show_status
        on_master = getattr(self, "_on_master_line", None)
        if tracks is None and on_master is not None and on_master():
            self._master_no_object()
            return None
        if self._track_count_refused(ACTION, status=status):
            return None
        midi_tracks = self._controller_series_tracks(tracks)
        if not midi_tracks:
            self._alert_beep()
            say(f"{ACTION} impossible sur une piste audio")
            return None
        if self._frozen_refused(midi_tracks, ACTION, status=status):
            return None
        return midi_tracks

    def _controller_series_dialog(self, parent=None, status=None, tracks=None):
        """Insertion > Série de contrôleurs… : dialogue, puis série ; True
        si quelque chose a été inséré. parent, status et tracks : appel
        depuis l'éditeur MIDI — dialogue posé sur l'éditeur, annonces sur sa
        ligne d'état, sa piste seule."""
        say = status or self._show_status
        midi_tracks = self._controller_series_refused(status=status, tracks=tracks)
        if midi_tracks is None:
            return False
        p, te = self._player, self._track_editor
        live = p._pattern
        dlg = self._controller_series_dialog_factory(
            parent or self, live._num_bars, live._num_beats, live._num_steps,
            int(p._current_offset()), te._lim_left, te._lim_right, live._loop_start,
            live._loop_end,            values=self._controller_series_last, on_play_toggle=self._play_toggle,
            bell=self._alert_beep)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                say(f"{ACTION} annulée")
                return False
            values = dlg.get_values()
        finally:
            dlg.Destroy()
        self._controller_series_last = {k: values[k] for k in ("type", "cc_num", "curve",
                                                               "ranges")}
        return self._controller_series(values, midi_tracks, say)

    def _controller_series(self, v, tracks, say):
        """Série v (valeurs du dialogue) sur tracks (S4 à S9)."""
        p = self._player
        live = p._pattern
        kind = v["type"]
        plan = cs.plan_series(live, kind, v["start"], v["end"], v["v_from"], v["v_to"],
                              tracks, number=v["cc_num"] if kind == cs.CC else None,
                              channel=v["channel"], curve=v["curve"], step=v["step"],
                              track_channels={t: self._router.track_channel_now(t)
                                              for t in tracks})
        if plan.refused is not None:
            self._alert_beep()
            say(f"{ACTION} impossible : {plan.refused}")
            return False

        name = series_name(kind, plan.number)
        self._add_undo(f"Insérer une série de {name}")     # un point d'Undo (S9)
        store = self._pattern_list[self._cur_pattern_idx]
        if store is not live:
            cs.apply_series(store, plan)
        cs.apply_series(live, plan)

        self._pattern_cache_dirty.add(self._cur_pattern_idx)
        p._compute_offsets()
        if p.playing:
            p._wakeup.set()
        if plan.header:                                    # entête de banque à 1.1.1
            ev_type = "pgm" if kind == cs.PGM else "cc"
            for t in plan.tracks:
                sync_bank_after_edit(self, {"type": ev_type, "track": t, "offset": 0,
                                            "channel": plan.channels[t]})
        if getattr(self, "_midi_editor_window", None) is not None:
            self._midi_editor_window.refresh()             # rafraîchit aussi la grille
        else:
            self._refresh_grid()
        say(self._controller_series_report(plan, name))
        return True

    def _controller_series_report(self, plan, name):
        """« Série de 128 CC 7 Channel Volume insérée de 1:1:1 à 2:1:1,
        canal 1 : piste 1 ; 3 remplacés » (S9)."""
        msg = (f"Série de {len(plan.points)} {name} insérée de "
               f"{self._tempo_pos_str(plan.start)} à {self._tempo_pos_str(plan.end)}, "
               f"{_channels_text(plan)} : {_tracks_text(plan.tracks)}")
        if plan.replaced:
            n = plan.replaced
            msg += f" ; {n} remplacé{'s' if n > 1 else ''}"
        return msg
