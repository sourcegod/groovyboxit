#python3
"""
    File: src/ui/mw_ripple.py
    Mixin MainWindow — mode Ripple, auto-décalage (Phase 9 étape 30d1,
    docs/DESIGN.md § Phase 9 étape 30a1 R2-R10) : le mode du pattern courant
    (gardé par le pattern du store, clé ripple du .gvp), le dialogue
    Ctrl+Shift+P (Options > Mode Ripple…), et les deux opérations que les
    commandes d'édition appellent (mw_edit_range, mw_media) :
    - _ripple_cut : coupe [G, F[ des pistes visées, la suite recule ; pour
      toutes les pistes, pattern raccourci, tempos, boucle et limiteurs
      reculés (ripple.plan_cut) ;
    - _ripple_push : la suite des pistes visées est poussée (ripple.plan_push),
      avant le collage ou le media.
    - _ripple_rec_begin / _ripple_rec_end : prise en Ripple (Phase 9 étape
      30e1, R11) — au départ, la suite des pistes visées est mise de côté
      (muette pendant la prise) ; à l'arrêt, elle revient poussée de la
      longueur enregistrée, au pas près ; un seul Undo (celui de la prise).
    Les données sont dans src/ripple.py ; refus, Undo et annonces restent à
    l'appelant.
    Date: Thu, 24/12/2026
    Author: Coolbrother
"""
import wx

import ripple
from time_insert import event_end
from .dialogs import RippleModeDialog
from .mw_effects import tracks_text


class RippleMixin:

    _ripple_dialog_factory = RippleModeDialog          # remplacé en test

    # ------------------------------------------------------------------
    # Mode du pattern (R3, R4)
    # ------------------------------------------------------------------

    def _ripple_store(self):
        return self._pattern_list[self._cur_pattern_idx]

    def _ripple_mode(self):
        """Mode Ripple du pattern courant (ripple.OFF, TRACK ou ALL)."""
        return ripple.normalize(getattr(self._ripple_store(), "_ripple", ripple.OFF))

    def _ripple_on(self):
        return self._ripple_mode() != ripple.OFF

    def _ripple_menu_label(self):
        """Libellé de l'élément Options > Mode Ripple, avec le mode du
        pattern (essai de 30d1 : sans indicateur, on ne savait plus dans quel
        mode on était) : « Mode Ripple (auto-décalage) : Sur une piste… »."""
        return f"Mode Ripple (auto-&décalage) : {ripple.label(self._ripple_mode())}…"

    def _ripple_mode_dialog(self, parent=None, status=None):
        """Ctrl+Shift+P : dialogue des trois états ; un changement fait un
        point d'Undo et marque le projet modifié. True si changé."""
        say = status or self._show_status
        old = self._ripple_mode()
        dlg = self._ripple_dialog_factory(parent or self, [lbl for _m, lbl in ripple.MODES],
                                          ripple.mode_index(old))
        try:
            ok = dlg.ShowModal() == wx.ID_OK
            idx = dlg.get_mode_idx()
        finally:
            dlg.Destroy()
        if not ok:
            say("Mode Ripple : annulé")
            return False
        new = ripple.MODES[max(0, min(idx, len(ripple.MODES) - 1))][0]
        if new == old:
            say(f"Mode Ripple inchangé : {ripple.label(new).lower()}")
            return False
        self._add_undo(f"Mode Ripple : {ripple.label(new).lower()}")
        self._ripple_store()._ripple = new
        self._pattern_cache_dirty.add(self._cur_pattern_idx)
        if hasattr(self, "_update_title"):
            self._update_title()
        say(f"Ripple : {ripple.label(new).lower()}")
        return True

    # ------------------------------------------------------------------
    # Pistes visées (R2, R6)
    # ------------------------------------------------------------------

    def _ripple_targets(self, mode=None):
        """(pistes visées, whole) dans le mode (None : celui du pattern) ;
        hors Ripple : la sélection, sinon la courante (Ctrl+D)."""
        p = self._player
        mode = self._ripple_mode() if mode is None else mode
        return ripple.targets(mode, p._cur_track, self._track_editor._sel_tracks,
                              p._pattern._num_tracks)

    def _ripple_where(self, tracks):
        """« toutes les pistes » quand ce sont toutes celles du pattern,
        sinon « pistes 1, 3 » (annonces des coupes qui reculent)."""
        n = self._player._pattern._num_tracks
        if n > 1 and set(range(n)) <= set(tracks):
            return "toutes les pistes"
        return tracks_text(tracks)

    def _ripple_prefix(self):
        """« Ripple, » devant l'annonce d'une commande décalée (R4)."""
        return "Ripple, " if self._ripple_on() else ""

    # ------------------------------------------------------------------
    # Couper (R5, R6, R8)
    # ------------------------------------------------------------------

    def _ripple_cut_plan(self, left, end, tracks, whole, clip_info=None):
        te, p = self._track_editor, self._player
        return ripple.plan_cut(p._pattern, left, end, tracks, whole=whole,
                               limiters=(te._lim_left, te._lim_right), clip_info=clip_info,
                               start_bpm=p.bpm)

    def _ripple_apply_cut(self, plan):
        """Applique un ripple.CutPlan au pattern joué ; toutes les pistes :
        tempo de départ, tempos, limiteurs, position ramenée dans le pattern
        raccourci."""
        te, p = self._track_editor, self._player
        live = p._pattern
        ripple.apply_cut(live, plan)
        if not plan.whole:
            return
        if plan.bpm is not None:
            p.set_bpm(plan.bpm)
        p._set_changes(plan.tempo_changes)
        te._lim_left, te._lim_right = plan.limiters
        p._loop_remaining = live._loop_count
        total = live._num_bars * live._num_steps
        if p._current_offset() >= total:
            p._go_to_offset(float(plan.remove.left if plan.remove.left < total else 0))
        self._ripple_length_changed()

    def _ripple_cut_details(self, plan):
        """Détails ajoutés à l'annonce d'une coupe en Ripple."""
        out = []
        if plan.shrunk:
            n = plan.shrunk
            out.append(f"pattern raccourci de {n} mesure{'s' if n > 1 else ''}")
        return "".join(f" ; {d}" for d in out)

    # ------------------------------------------------------------------
    # Pousser (R6, R7, R10)
    # ------------------------------------------------------------------

    def _ripple_push(self, pos, steps, tracks, whole, action, say, store=False):
        """Pousse la suite des pistes tracks de steps pas à pos, sur le
        pattern joué (store : aussi sur celui du store, Insérer un media) ;
        refusé : bip, annonce, None ; sinon le plan appliqué."""
        te, p = self._track_editor, self._player
        live = p._pattern
        live._bpm = p.bpm
        plan = ripple.plan_push(live, pos, steps, tracks, whole=whole,
                                limiters=(te._lim_left, te._lim_right),
                                clip_info=self._edit_clip_info(), start_bpm=p.bpm)
        if plan.refused is not None:
            self._alert_beep()
            say(f"{action} impossible : {plan.refused}")
            return None
        if store:
            ripple.apply_push(self._ripple_store(), plan)
        ripple.apply_push(live, plan)
        if plan.tempo_changes is not None:
            p._set_changes(plan.tempo_changes)
            if store:
                self._ripple_store()._tempo_changes = list(live._tempo_changes)
        if whole:
            te._lim_left, te._lim_right = plan.limiters
            p._loop_remaining = live._loop_count
        self._ripple_length_changed()
        return plan

    def _ripple_length_changed(self):
        """Longueur, tempos ou boucle changés : listes et affichages."""
        self._pattern_cache_dirty.add(self._cur_pattern_idx)
        if hasattr(self, "_refresh_pattern_listbox"):
            self._refresh_pattern_listbox()
        if hasattr(self, "_update_bpm_display"):
            self._update_bpm_display()

    # ------------------------------------------------------------------
    # Enregistrer (R11, Phase 9 étape 30e1)
    # ------------------------------------------------------------------

    def _ripple_rec_begin(self):
        """Au départ d'une prise (R, Shift+R, Ctrl+R), juste après
        _take_begin : en Ripple, la suite des pistes visées (la courante
        toujours comprise) est mise de côté ; boucle On : Off le temps de la
        prise, remise à l'arrêt (essai de 30e1 : penser à retirer la boucle
        n'était pas pratique ; avant : Ripple ignoré), le Mode MPC devient
        alors un simple Remplacer. Rend la fin de l'annonce du départ."""
        self._ripple_rec = None
        if not self._ripple_on():
            return ""
        p = self._player
        live = p._pattern
        looping = bool(live._looping)
        tracks, _whole = self._ripple_targets()
        tracks = sorted(set(tracks) | {p._cur_track})
        n = live._num_tracks
        whole = n <= 1 or set(range(n)) <= set(tracks)
        pos = int(p._current_offset())
        if looping:
            self._ripple_loop_off()
        self._ripple_rec = ripple.rec_set_aside(
            live, pos, tracks, whole=whole,
            clip_info=self._edit_clip_info(), start_bpm=p.bpm)
        self._ripple_rec.looping = looping
        p._ripple_take = True
        if p.playing:
            # lecture déjà en cours (essai de 30e1 : la suite d'une piste
            # audio s'entendait pendant la prise) : un clip qui sonne déjà
            # n'est pas arrêté en le retirant de la piste ; voix des pistes
            # visées coupées, passage refait (la 1re partie d'un clip qui
            # traverse le point reprend, comme Remplacer, 14g2)
            stop_clips = getattr(self._router, "stop_audio_clips", None)
            if stop_clips is not None:
                for t in self._ripple_rec.tracks:
                    stop_clips(t)
            p._wakeup.set()
        p._compute_offsets()
        self._refresh_grid()
        moved = self._ripple_rec.moved
        msg = " ; Ripple" + (", prise sans boucle" if looping else "")
        if moved:
            msg += f", suite mise de côté : {moved} événement{'s' if moved > 1 else ''}"
        return msg

    def _ripple_loop_off(self):
        """Boucle Off pour une prise en Ripple : compteur de boucle
        neutralisé ; lecture déjà en cours dans une zone de boucle : position
        recalée sur tout le pattern (sinon elle sautait au passage suivant) ;
        prise audio armée : sans fenêtre de boucle (un seul passage)."""
        p = self._player
        p._pattern._looping = False
        p._loop_remaining = 0
        take = p._audio_take
        if take is not None and take.get("anchor") is not None and take["anchor"][3] is not None:
            take["anchor"] = tuple(take["anchor"][:3]) + (None,)
        if p.playing:
            p._keep_position()
            p._wakeup.set()

    def _ripple_loop_back(self, aside):
        """Boucle remise à On à la fin de la prise si elle l'était : la
        lecture qui continue finit son passage puis reboucle."""
        if not getattr(aside, "looping", False):
            return
        live = self._player._pattern
        live._looping = True
        self._player._loop_remaining = live._loop_count

    def _ripple_rec_end(self):
        """À la fin de la prise (le lecteur n'enregistre plus) : la suite
        mise de côté revient, poussée au pas près de la longueur
        enregistrée (du départ à l'arrêt, ou à la fin de ce qui a été
        posé) ; rien d'enregistré : tout revient à sa place. Annonce ajoutée
        à la ligne d'état."""
        aside, self._ripple_rec = getattr(self, "_ripple_rec", None), None
        p = self._player
        p._ripple_take = False
        if aside is None:
            return None
        live = p._pattern
        self._ripple_loop_back(aside)
        recorded = ripple.rec_recorded(live, aside)
        lead = self._status_ctrl.GetString(0) if hasattr(self, "_status_ctrl") else ""
        lead = f"{lead} ; " if lead else ""
        if not any(recorded.values()):
            ripple.rec_restore(live, aside)
            self._ripple_rec_refresh()
            if aside.moved:
                self._show_status(f"{lead}Ripple : rien d'enregistré, la suite reste à sa place")
            return 0
        info = self._edit_clip_info()
        stop = p._current_offset() if p._current_offset() >= aside.pos else None
        steps = ripple.rec_length(live, aside, recorded, stop, info, p.bpm)
        ripple.rec_restore(live, aside)
        msg = ""
        if aside.pos < live._num_bars * live._num_steps and aside.moved + aside.clips_cut:
            before = live._num_bars
            plan = self._ripple_push(aside.pos, steps, aside.tracks, aside.whole,
                                     "Ripple", lambda m: None)
            if plan is None:
                msg = f"Ripple impossible : plus de {live.MAX_BARS} mesures, la suite reste à sa place"
            else:
                msg = f"Ripple, suite poussée de {steps} tick{'s' if steps > 1 else ''}"
                if live._num_bars > before:
                    msg += f" ; pattern allongé à {live._num_bars} mesures"
        end = max((event_end(ev, live, info, p.bpm) for evs in recorded.values() for ev in evs),
                  default=aside.pos)
        bars = live._num_bars
        ripple.rec_put_back(live, recorded, end)
        if live._num_bars > bars and "pattern allongé" not in msg:
            msg += f"{' ; ' if msg else ''}pattern à {live._num_bars} mesures"
        self._ripple_rec_refresh()
        if msg:
            self._show_status(f"{lead}{msg}")
        return steps

    def _ripple_rec_refresh(self):
        self._player._compute_offsets()
        self._ripple_length_changed()
        if hasattr(self, "_refresh_grid"):
            self._refresh_grid()
        if getattr(self, "_midi_editor_window", None) is not None:
            self._midi_editor_window.refresh()
