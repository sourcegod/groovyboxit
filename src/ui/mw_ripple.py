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
    Les données sont dans src/ripple.py ; refus, Undo et annonces restent à
    l'appelant.
    Date: Thu, 24/12/2026
    Author: Coolbrother
"""
import wx

import ripple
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
