#python3
"""
    File: src/track_editor.py
    Éditeur de pistes — sélection multi-pistes, copier/couper/coller/effacer.
    Le presse-papier survit aux changements de pattern (cross-pattern).
    Date: Mon, 15/06/2026
    Author: Coolbrother
"""
from pattern import TapeEvent, ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH, ETYPE_AUDIO, _is_header_event
import time_remove


_range = range


class _ClipboardData:
    """Données copiées depuis une sélection de pistes."""
    def __init__(self, num_tracks, num_bars, num_steps, tape, tracks=None, range=None):
        self.num_tracks = num_tracks   # nombre de pistes copiées
        self.num_bars   = num_bars     # mesures dans la source
        self.num_steps  = num_steps    # pas par mesure dans la source
        self.tape       = tape         # {(rel_track, bar, step): [TapeEvent]} — incl. etype ETYPE_GRID
        # Pistes d'origine (rel_track → piste), pour l'export audio du
        # presse-papier avec leurs instruments (Phase 8 étape 1h12, § 1h11
        # W14) ; None (presse-papier d'avant) : 0..num_tracks-1
        self.tracks     = list(tracks) if tracks is not None else list(_range(num_tracks))
        # Plage copiée (Phase 9 étape 28c1, § 28a1 X4, X5) : (début, fin
        # exclue) en pas depuis le début de la 1re mesure ; None : mesures
        # entières (presse-papier d'avant)
        self.range      = tuple(range) if range is not None else None


class _EventClipboard:
    """Presse-papier d'événements MIDI individuels (multi-pistes, multi-offsets).

    Chaque entrée conserve rel_track (relatif à la piste la plus basse copiée)
    et rel_offset (relatif à l'offset minimum copié), ce qui permet de recoller
    les événements sur n'importe quelle piste cible et à n'importe quelle position.
    Ce clipboard est indépendant du _ClipboardData piste-niveau et survit aux
    changements de pattern.
    """
    def __init__(self, events):
        self.events = events   # liste de dicts avec rel_track, rel_offset + données note


class TrackEditor:
    """Gestion de la sélection multi-pistes et des opérations presse-papier.

    La sélection est un ensemble d'indices de pistes (_sel_tracks).  Quand
    elle est vide, les opérations portent sur la seule piste courante.
    """

    def __init__(self):
        self._sel_tracks      = set()       # indices des pistes sélectionnées
        self._clipboard       = None        # _ClipboardData (niveau piste) ou None
        self._event_clipboard = None        # _EventClipboard (niveau note) ou None
        self._lim_left        = None        # limiteur gauche (step 0-based, ou None)
        self._lim_right       = None        # limiteur droit  (step 0-based, ou None)
        self._anchor          = None        # Shift+Haut/Bas : [sens, retrait, curseur, sélection] (25b4)

    # ------------------------------------------------------------------
    # Sélection de pistes
    # ------------------------------------------------------------------

    def select_one(self, track_idx):
        """Réinitialise la sélection sur une seule piste."""
        self._sel_tracks = {track_idx}

    def select_all(self, num_tracks):
        """Sélectionne toutes les pistes (0..num_tracks-1)."""
        self._sel_tracks = set(range(num_tracks))

    def clear_selection(self):
        """Efface la sélection multi-pistes."""
        self._sel_tracks.clear()

    def toggle_track(self, track_idx):
        """Ajoute ou retire une piste de la sélection."""
        if track_idx in self._sel_tracks:
            self._sel_tracks.discard(track_idx)
        else:
            self._sel_tracks.add(track_idx)

    def extend(self, cur_track, direction, num_tracks):
        """Shift+Haut / Shift+Bas (direction -1 / +1), modèle de l'éditeur
        MIDI (Phase 9 étape 25b4, § Avenant 25b3). La première frappe, ou un
        changement de sens, agit sur la piste du curseur sans bouger : la
        sélectionne, ou la désélectionne si elle l'était, et retient ce
        choix ; dans le même sens, le curseur avance et applique le même
        choix à la piste atteinte. La suite est oubliée si le curseur ou la
        sélection ont changé entre-temps (autre touche). Rend (piste du
        curseur, ok) ; ok faux : bout de la liste (bip)."""
        a = self._anchor
        if a is not None and (a[2] != cur_track or a[3] != self._sel_tracks):
            a = self._anchor = None
        if a is None or a[0] != direction:
            self._anchor = [direction, cur_track in self._sel_tracks, cur_track, None]
            target = cur_track
        else:
            target = cur_track + direction
            if not 0 <= target < num_tracks:
                return cur_track, False
        if self._anchor[1]:
            self._sel_tracks.discard(target)
        else:
            self._sel_tracks.add(target)
        self._anchor[2], self._anchor[3] = target, set(self._sel_tracks)
        return target, True

    def reset_anchor(self):
        """Plage de Shift+Haut / Shift+Bas oubliée (autre déplacement)."""
        self._anchor = None

    def has_multi_selection(self):
        return len(self._sel_tracks) > 1

    def is_selected(self, track_idx):
        return track_idx in self._sel_tracks

    def get_effective_tracks(self, cur_track):
        """Pistes actives pour les opérations (triées).

        Si aucune sélection explicite, retourne [cur_track].
        """
        if self._sel_tracks:
            return sorted(self._sel_tracks)
        return [cur_track]

    # ------------------------------------------------------------------
    # Limiteurs temporels (in/out points)
    # ------------------------------------------------------------------

    def set_lim_left(self, step):
        """Pose le limiteur gauche au step donné (0-based)."""
        self._lim_left = step

    def set_lim_right(self, step):
        """Pose le limiteur droit au step donné (0-based)."""
        self._lim_right = step

    def set_full_range(self, total_steps):
        """Étend les limiteurs à la plage complète du pattern."""
        self._lim_left  = 0
        self._lim_right = max(0, total_steps - 1)

    def reset_lims(self):
        """Réinitialise les deux limiteurs (état non défini)."""
        self._lim_left  = None
        self._lim_right = None

    @staticmethod
    def fmt_bbt(step, num_steps, steps_per_beat, total_steps):
        """Formate un step 0-based en 'bar:beat:tick' 1-based.

        Pas de borne supérieure : un step au-delà de total_steps s'affiche
        normalement (ex. step 64 dans un pattern de 64 → '5:1:1').
        """
        step = max(0, step)
        bar  = step // num_steps
        rem  = step % num_steps
        beat = rem // steps_per_beat
        tick = rem % steps_per_beat
        return f"{bar + 1}:{beat + 1}:{tick + 1}"

    # ------------------------------------------------------------------
    # Opérations presse-papier
    # ------------------------------------------------------------------

    def range_of(self, pattern):
        """Plage [G, F[ des limiteurs (§ 28a1 X1) : aucun limiteur, tout le
        pattern ; un seul, l'autre au début ou à la fin ; None si le gauche
        est après le droit."""
        total = pattern._num_bars * pattern._num_steps
        return time_remove.range_of(self._lim_left, self._lim_right, total)

    def plan(self, pattern, cur_track, close=False, clip_info=None, start_bpm=None):
        """Plan (time_remove.RemovePlan) de la plage des limiteurs sur les
        pistes visées, sans rien changer ; None si la plage est refusée."""
        rng = self.range_of(pattern)
        if rng is None:
            return None
        return time_remove.plan_remove(pattern, rng[0], rng[1],
                                       self.get_effective_tracks(cur_track), close=close,
                                       clip_info=clip_info, start_bpm=start_bpm)

    def _set_clipboard(self, pattern, plan):
        num_bars, tape, rng = time_remove.clipboard_parts(pattern, plan)
        self._clipboard = _ClipboardData(len(plan.asked), num_bars, pattern._num_steps,
                                         tape, tracks=plan.asked, range=rng)

    def copy(self, pattern, cur_track, clip_info=None, start_bpm=None):
        """Copie la plage des limiteurs (tout le pattern sans limiteurs) des
        pistes visées (§ 28a1 X4) : événements qui y commencent, partie des
        clips comprise dans la plage, entête de banque si elle part du
        début. Retourne False si la plage est refusée (gauche après droit)."""
        plan = self.plan(pattern, cur_track, clip_info=clip_info, start_bpm=start_bpm)
        if plan is None or plan.refused is not None:
            return False
        self._set_clipboard(pattern, plan)
        return True

    def remove(self, pattern, cur_track, close=False, to_clipboard=True, clip_info=None,
               start_bpm=None):
        """Couper avec silence (close False), Couper sans silence (close
        True), Effacer sans presse-papier (to_clipboard False) sur la plage
        des limiteurs (§ 28a1 X1-X4). Le presse-papier ne change pas si rien
        n'est dans la plage. Retourne le plan appliqué, ou None si la plage
        est refusée."""
        plan = self.plan(pattern, cur_track, close=close, clip_info=clip_info,
                         start_bpm=start_bpm)
        if plan is None or plan.refused is not None:
            return None
        self.commit(pattern, plan, to_clipboard)
        return plan

    def commit(self, pattern, plan, to_clipboard=True):
        """Applique un plan de self.plan (non refusé) : presse-papier (sauf
        rien dans la plage, ou to_clipboard faux), puis le pattern."""
        if to_clipboard and not plan.is_empty():
            self._set_clipboard(pattern, plan)
        time_remove.apply_remove(pattern, plan)

    def paste(self, pattern, cur_track, dest_bar=0, merge=False, clip_payload=None):
        """Colle le presse-papier à partir de cur_track et dest_bar.

        merge=False (défaut) : remplace les données existantes — la grille (GRID)
            est intégralement écrasée sur la zone de destination, la tape KIT/PATCH
            n'est remplacée que sur les clés présentes dans le presse-papier.
        merge=True  (Shift+V): mélange — max(vel) par pad sur la grille (GRID),
            union brute (concaténation) sur la tape KIT/PATCH.
        Étend le pattern si la zone de collage dépasse sa longueur actuelle.
        clip_payload(payload) -> payload : fichier d'un clip collé dans un
        autre projet (Phase 9 étape 28d1, § 28a1 X14) ; None : inchangé.
        Retourne False si le presse-papier est vide.
        """
        if self._clipboard is None:
            return False
        cb = self._clipboard
        n_paste   = min(cb.num_tracks, pattern._num_tracks - cur_track)
        num_steps = min(cb.num_steps, pattern._num_steps)

        needed_bars = dest_bar + cb.num_bars
        if needed_bars > pattern._num_bars:
            pattern.resize(needed_bars, pattern._num_steps)

        if not merge and cb.range is not None:
            # seule la plage copiée est remplacée, tout ce qui y commence (§ 28a1
            # X5 ; correctif 28d2 : avant, les notes de grille seules) ;
            # l'entête de banque de la piste d'arrivée reste
            first = dest_bar * pattern._num_steps
            lo, hi = first + cb.range[0], first + cb.range[1]
            with pattern._lock:
                for t in range(cur_track, cur_track + n_paste):
                    if t < len(pattern._tape):
                        pattern._tape[t] = [ev for ev in pattern._tape[t]
                                            if _is_header_event(ev) or not lo <= ev.time < hi]
        elif not merge:
            dst_tracks = range(cur_track, cur_track + n_paste)
            dst_bars   = range(dest_bar, min(dest_bar + cb.num_bars, pattern._num_bars))
            pattern.clear_grid_box(dst_tracks, dst_bars, range(num_steps))

        with pattern._lock:
            for (rel_t, rel_bar, step), events in cb.tape.items():
                if rel_t >= n_paste:
                    continue
                dst_bar = dest_bar + rel_bar
                if dst_bar >= pattern._num_bars or step >= pattern._num_steps:
                    continue
                abs_t = cur_track + rel_t
                time  = pattern._bar_step_to_time(dst_bar, step)
                pattern._ensure_track_count(abs_t + 1)
                track_list = pattern._tape[abs_t]
                # Recopie chaque événement du presse-papier à la position de destination
                # (son .time absolu d'origine, relatif à la source, n'est pas réutilisable
                # ici) — mais conserve sa fraction de pas (CC en temps flottant, Phase 7
                # étape 5d) : un CC à time=35.4 dans le presse-papier (bucket bar/step
                # tronqué à l'entier) redevient dst_time + 0.4, pas dst_time pile.
                incoming = [
                    TapeEvent(ev.etype, dur=ev.dur, channel=ev.channel,
                              payload=(clip_payload(ev.payload)
                                       if clip_payload is not None and ev.etype == ETYPE_AUDIO
                                       else ev.payload),
                              time=time + (ev.time - int(ev.time)))
                    for ev in events
                ]
                # Comparaison par pas entier (pas par égalité exacte de .time) : plusieurs
                # CC fractionnaires du même pas doivent tous être repérés comme "ce pas",
                # sinon un CC fractionnaire existant à destination survivrait au remplacement.
                if merge:
                    existing = [ev for ev in track_list if int(ev.time) == time]
                    track_list[:] = [ev for ev in track_list if int(ev.time) != time]
                    track_list.extend(self._merge_events(existing, incoming))
                else:
                    track_list[:] = [ev for ev in track_list if int(ev.time) != time]
                    track_list.extend(incoming)

        return True

    @staticmethod
    def _merge_events(existing, incoming):
        """Fusionne deux listes de TapeEvent au même (track, bar, step).

        GRID     : garde vel = max() par pad (reproduit le max() de l'ancienne grille dense).
        KIT/PATCH : union brute par concaténation (comportement historique, doublons possibles).
        """
        result   = [ev for ev in existing if ev.etype != ETYPE_GRID]
        g_by_pad = {ev.payload.get("pad"): ev for ev in existing if ev.etype == ETYPE_GRID}
        for ev in incoming:
            if ev.etype != ETYPE_GRID:
                result.append(ev)
                continue
            pad  = ev.payload.get("pad")
            prev = g_by_pad.get(pad)
            if prev is None or ev.payload.get("vel") > prev.payload.get("vel"):
                g_by_pad[pad] = ev
        result.extend(g_by_pad.values())
        return result

    def has_clipboard(self):
        return self._clipboard is not None

    # ------------------------------------------------------------------
    # Presse-papier événements (niveau note, multi-pistes)
    # ------------------------------------------------------------------

    def copy_events(self, events):
        """Copie une liste d'événements dans le presse-papier d'événements.

        Conserve rel_track (delta par rapport à la piste la plus basse) et
        rel_offset (delta par rapport à l'offset le plus petit). Retourne le
        nombre d'événements copiés.
        """
        notes = [e for e in events if e.get("type") == "note"]
        if not notes:
            return 0
        anchor_track  = min(e["track"]  for e in notes)
        anchor_offset = min(e["offset"] for e in notes)
        self._event_clipboard = _EventClipboard([
            {**e,
             "rel_track":  e["track"]  - anchor_track,
             "rel_offset": e["offset"] - anchor_offset}
            for e in notes
        ])
        return len(notes)

    def paste_events(self, pattern, target_track, target_offset):
        """Colle le presse-papier d'événements à partir de (target_track, target_offset).

        Chaque note est replacée sur target_track + rel_track, à l'offset
        target_offset + rel_offset. Les événements hors des limites du pattern
        sont ignorés. Retourne le nombre d'événements collés.
        """
        if self._event_clipboard is None:
            return 0
        ns     = pattern._num_steps
        pasted = 0
        for ev in self._event_clipboard.events:
            abs_track  = target_track  + ev["rel_track"]
            abs_offset = target_offset + ev["rel_offset"]
            bar, step  = divmod(abs_offset, ns)
            if abs_track >= pattern._num_tracks:
                continue
            if bar >= pattern._num_bars or step >= ns:
                continue
            channel = ev.get("channel", 0)
            if ev["etype"] == ETYPE_GRID:
                pad = ev["pad"]
                if pad < pattern._num_pads:
                    pattern.set_cell(abs_track, pad, bar, step, ev["vel"], channel=channel)
                    pasted += 1
            elif ev["etype"] in (ETYPE_KIT, ETYPE_PATCH):
                time    = pattern._bar_step_to_time(bar, step)
                payload = {"note": ev["pad"], "vel": ev["vel"]}
                te = TapeEvent(ev["etype"], dur=ev["dur"], channel=channel, payload=payload, time=time)
                with pattern._lock:
                    pattern._ensure_track_count(abs_track + 1)
                    pattern._tape[abs_track].append(te)
                pasted += 1
        return pasted

    def has_event_clipboard(self):
        return self._event_clipboard is not None
