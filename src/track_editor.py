#python3
"""
    File: src/track_editor.py
    Éditeur de pistes — sélection multi-pistes, copier/couper/coller/effacer.
    Le presse-papier survit aux changements de pattern (cross-pattern).
    Date: Mon, 15/06/2026
    Author: Coolbrother
"""
from pattern import (TapeEvent, ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH, ETYPE_AUDIO, ETYPE_CC,
                     ETYPE_PGM, ETYPE_BEND, _is_header_event)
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


# Types d'événements de l'éditeur MIDI pris par le presse-papier des
# événements (Phase 9 étape 29b1, § 29a1 Y6) : pas les lignes Tempo
EVENT_TYPES = ("note", "cc", "pgm", "bend")
_ETYPE_KIND = {ETYPE_GRID: "note", ETYPE_KIT: "note", ETYPE_PATCH: "note",
               ETYPE_CC: "cc", ETYPE_PGM: "pgm", ETYPE_BEND: "bend"}


class _EventClipboard:
    """Presse-papier d'événements MIDI individuels (multi-pistes, multi-offsets).

    Chaque entrée conserve rel_track (relatif à la première piste copiée) et
    rel_offset (relatif à l'ancre : début de la plage, ou premier événement
    copié), ce qui permet de recoller les événements sur n'importe quelle
    piste cible et à n'importe quelle position. Survit aux changements de
    pattern. Phase 9 étape 29b1 (§ 29a1 Y6) : tous les types MIDI ; chaque
    entrée garde une copie de l'événement (« tape » : durée propre, fraction
    de pas, payload entier) ; length = longueur de la plage copiée en pas
    (remplacée au collage), num_tracks = pistes couvertes.
    """
    def __init__(self, events, length=None, num_tracks=None):
        self.events = events   # liste de dicts avec rel_track, rel_offset + données
        if length is None:
            length = int(max((e["rel_offset"] for e in events), default=0)) + 1
        if num_tracks is None:
            num_tracks = max((e["rel_track"] for e in events), default=0) + 1
        self.length     = length
        self.num_tracks = num_tracks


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

    def plan(self, pattern, cur_track, close=False, clip_info=None, start_bpm=None,
             tracks=None):
        """Plan (time_remove.RemovePlan) de la plage des limiteurs sur les
        pistes visées, sans rien changer ; None si la plage est refusée.
        tracks : pistes visées (éditeur MIDI, § 29a1 Y1) ; None : la
        sélection, sinon cur_track."""
        rng = self.range_of(pattern)
        if rng is None:
            return None
        if tracks is None:
            tracks = self.get_effective_tracks(cur_track)
        return time_remove.plan_remove(pattern, rng[0], rng[1], list(tracks), close=close,
                                       clip_info=clip_info, start_bpm=start_bpm)

    def _set_clipboard(self, pattern, plan):
        num_bars, tape, rng = time_remove.clipboard_parts(pattern, plan)
        self._clipboard = _ClipboardData(len(plan.asked), num_bars, pattern._num_steps,
                                         tape, tracks=plan.asked, range=rng)
        self._event_clipboard = None        # un presse-papier à la fois (§ 29a1 Y6)

    def copy(self, pattern, cur_track, clip_info=None, start_bpm=None, tracks=None):
        """Copie la plage des limiteurs (tout le pattern sans limiteurs) des
        pistes visées (§ 28a1 X4) : événements qui y commencent, partie des
        clips comprise dans la plage, entête de banque si elle part du
        début. Retourne False si la plage est refusée (gauche après droit)."""
        plan = self.plan(pattern, cur_track, clip_info=clip_info, start_bpm=start_bpm,
                         tracks=tracks)
        if plan is None or plan.refused is not None:
            return False
        self._set_clipboard(pattern, plan)
        return True

    def remove(self, pattern, cur_track, close=False, to_clipboard=True, clip_info=None,
               start_bpm=None, tracks=None):
        """Couper avec silence (close False), Couper sans silence (close
        True), Effacer sans presse-papier (to_clipboard False) sur la plage
        des limiteurs (§ 28a1 X1-X4). Le presse-papier ne change pas si rien
        n'est dans la plage. Retourne le plan appliqué, ou None si la plage
        est refusée."""
        plan = self.plan(pattern, cur_track, close=close, clip_info=clip_info,
                         start_bpm=start_bpm, tracks=tracks)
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

    def paste(self, pattern, cur_track, dest_bar=0, merge=False, clip_payload=None,
              max_tracks=None, offset=None):
        """Colle le presse-papier à partir de cur_track et dest_bar.

        merge=False (défaut) : remplace les données existantes — la grille (GRID)
            est intégralement écrasée sur la zone de destination, la tape KIT/PATCH
            n'est remplacée que sur les clés présentes dans le presse-papier.
        merge=True  (Shift+V): mélange — max(vel) par pad sur la grille (GRID),
            union brute (concaténation) sur la tape KIT/PATCH.
        Étend le pattern si la zone de collage dépasse sa longueur actuelle.
        clip_payload(payload) -> payload : fichier d'un clip collé dans un
        autre projet (Phase 9 étape 28d1, § 28a1 X14) ; None : inchangé.
        max_tracks : pistes du presse-papier collées au plus (mode Ripple
        sur une piste : la première, Phase 9 étape 30c1, R7).
        offset : collage au pas près (Phase 9 étape 30d1, essai) — le début
        de la plage copiée (sinon de sa première mesure) arrive au pas
        offset, au lieu de dest_bar ; voir _paste_at.
        Retourne False si le presse-papier est vide.
        """
        if self._clipboard is None:
            return False
        if offset is not None:
            return self._paste_at(pattern, cur_track, int(offset), merge, clip_payload,
                                  max_tracks)
        cb = self._clipboard
        n_paste   = min(cb.num_tracks, pattern._num_tracks - cur_track)
        if max_tracks is not None:
            n_paste = min(n_paste, max_tracks)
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

    def paste_span(self, pattern, offset):
        """(début, fin) au pas près de ce que Ctrl+V colle à offset : la
        longueur de la plage copiée, sinon de ses mesures entières."""
        cb = self._clipboard
        if cb.range is not None:
            return int(offset), int(offset) + cb.range[1] - cb.range[0]
        return int(offset), int(offset) + cb.num_bars * pattern._num_steps

    def _paste_at(self, pattern, cur_track, offset, merge, clip_payload, max_tracks):
        """Collage au pas près (30d1, essai) : chaque événement garde son
        écart au début de la plage copiée ; Ctrl+V remplace ce qui commence
        dans [offset, offset + longueur[ (entêtes de banque gardés), Shift+V
        fusionne pas par pas ; pattern allongé à la mesure entière si le
        collage en sort."""
        cb = self._clipboard
        ns = pattern._num_steps
        n_paste = min(cb.num_tracks, pattern._num_tracks - cur_track)
        if max_tracks is not None:
            n_paste = min(n_paste, max_tracks)
        lo = cb.range[0] if cb.range is not None else 0
        start, end = self.paste_span(pattern, offset)
        needed_bars = -(-end // ns)
        if needed_bars > pattern._num_bars:
            pattern.resize(needed_bars, ns)
        with pattern._lock:
            if not merge:
                for t in range(cur_track, cur_track + n_paste):
                    if t < len(pattern._tape):
                        pattern._tape[t] = [ev for ev in pattern._tape[t]
                                            if _is_header_event(ev) or not start <= ev.time < end]
            for (rel_t, rel_bar, step), events in cb.tape.items():
                if rel_t >= n_paste or step >= ns:
                    continue
                time = start + rel_bar * ns + step - lo
                if time < 0:
                    continue
                abs_t = cur_track + rel_t
                pattern._ensure_track_count(abs_t + 1)
                track_list = pattern._tape[abs_t]
                incoming = [
                    TapeEvent(ev.etype, dur=ev.dur, channel=ev.channel,
                              payload=(clip_payload(ev.payload)
                                       if clip_payload is not None and ev.etype == ETYPE_AUDIO
                                       else ev.payload),
                              time=time + (ev.time - int(ev.time)))
                    for ev in events
                ]
                if merge:
                    existing = [ev for ev in track_list if int(ev.time) == time]
                    track_list[:] = [ev for ev in track_list if int(ev.time) != time]
                    track_list.extend(self._merge_events(existing, incoming))
                else:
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

    @staticmethod
    def _tape_of(pattern, e):
        """L'événement réel (TapeEvent) d'une ligne de l'éditeur MIDI, ou None
        (track, offset et event_idx : voir MidiEditor._events_by_time)."""
        if pattern is None or not 0 <= e.get("track", -1) < len(pattern._tape):
            return None
        same = [ev for ev in pattern._tape[e["track"]] if ev.time == e["offset"]]
        i = e.get("event_idx", 0)
        return same[i] if 0 <= i < len(same) else None

    @staticmethod
    def _entry(ev, track, rel_track, rel_offset):
        """Entrée du presse-papier des événements faite d'un TapeEvent : les
        champs des lignes de l'éditeur (export audio, refus) + sa copie."""
        p = ev.payload or {}
        e = {"type": _ETYPE_KIND[ev.etype], "etype": ev.etype, "track": track,
             "offset": ev.time, "channel": ev.channel, "dur": ev.dur,
             "rel_track": rel_track, "rel_offset": rel_offset,
             "tape": TapeEvent(ev.etype, dur=ev.dur, channel=ev.channel,
                               payload=dict(p), time=ev.time)}
        if ev.etype == ETYPE_GRID:
            e.update(pad=p.get("pad"), vel=p.get("vel"), dur_override=ev.dur)
        elif ev.etype in (ETYPE_KIT, ETYPE_PATCH):
            e.update(pad=p.get("note"), vel=p.get("vel"))
        elif ev.etype == ETYPE_CC:
            e.update(cc_num=p.get("cc_num"), value=p.get("value"))
        elif ev.etype == ETYPE_PGM:
            e.update(program=p.get("program"))
        else:
            e.update(value=p.get("value"))
        return e

    def copy_events(self, events, pattern=None, anchor=None, length=None, tracks=None):
        """Copie des lignes de l'éditeur MIDI dans le presse-papier
        d'événements (§ 29a1 Y6) : notes, CC, Program Change, Pitch Bend (pas
        les lignes Tempo).

        rel_track depuis la première des pistes (tracks, sinon celles des
        événements), rel_offset depuis anchor (début de la plage ; None : le
        premier événement) ; length : longueur de la plage en pas (None :
        jusqu'au dernier événement). pattern : l'événement réel est copié
        (durée propre, fraction de pas, payload) ; sans lui, les champs de
        la ligne. Vide le presse-papier des pistes. Retourne le nombre
        d'événements copiés (0 : presse-papier inchangé)."""
        kept = [e for e in events if e.get("type") in EVENT_TYPES]
        if not kept:
            return 0
        first_track = min(tracks) if tracks else min(e["track"] for e in kept)
        anchor = min(e["offset"] for e in kept) if anchor is None else anchor
        entries = []
        for e in kept:
            rel_t, rel_o = e["track"] - first_track, e["offset"] - anchor
            ev = self._tape_of(pattern, e)
            entries.append(self._entry(ev, e["track"], rel_t, rel_o) if ev is not None
                           else {**e, "rel_track": rel_t, "rel_offset": rel_o})
        num_tracks = (max(tracks) - first_track + 1) if tracks else None
        self._event_clipboard = _EventClipboard(entries, length=length, num_tracks=num_tracks)
        self._clipboard = None              # un presse-papier à la fois (§ 29a1 Y6)
        return len(entries)

    def copy_plan_events(self, plan):
        """Presse-papier d'événements fait d'un plan de time_remove (plage de
        l'éditeur MIDI, § 29a1 Y2, Y3) : ce qui commence dans [G, F[, ancre G,
        longueur F − G, pistes du plan ; clips audio laissés. Retourne le
        nombre d'événements copiés (0 : presse-papier inchangé)."""
        first = min(plan.asked) if plan.asked else 0
        entries = [self._entry(ev, t, t - first, ev.time - plan.left)
                   for t in plan.asked for ev in plan.copied.get(t, [])
                   if ev.etype in _ETYPE_KIND]
        if not entries:
            return 0
        self._event_clipboard = _EventClipboard(
            entries, length=plan.end - plan.left,
            num_tracks=(max(plan.asked) - first + 1) if plan.asked else 1)
        self._clipboard = None
        return len(entries)

    @staticmethod
    def _tape_from_entry(e, time):
        """TapeEvent à coller pour une entrée (copie de « tape », sinon les
        champs d'une ligne de l'éditeur : presse-papier d'avant)."""
        src = e.get("tape")
        if src is not None:
            return TapeEvent(src.etype, dur=src.dur, channel=src.channel,
                             payload=dict(src.payload or {}), time=time)
        etype, channel = e["etype"], e.get("channel", 0)
        if etype == ETYPE_GRID:
            return TapeEvent(etype, dur=e.get("dur_override", 0), channel=channel,
                             payload={"pad": e["pad"], "vel": e["vel"]}, time=time)
        if etype in (ETYPE_KIT, ETYPE_PATCH):
            return TapeEvent(etype, dur=e.get("dur", 0), channel=channel,
                             payload={"note": e["pad"], "vel": e["vel"]}, time=time)
        if etype == ETYPE_CC:
            payload = {"cc_num": e.get("cc_num"), "value": e.get("value")}
        elif etype == ETYPE_PGM:
            payload = {"program": e.get("program")}
        else:
            payload = {"value": e.get("value")}
        return TapeEvent(etype, channel=channel, payload=payload, time=time)

    def paste_events(self, pattern, target_track, target_offset, merge=False, max_tracks=None):
        """Colle le presse-papier d'événements à partir de (target_track,
        target_offset) : chaque événement sur target_track + rel_track, à
        target_offset + rel_offset (fraction de pas gardée).

        merge faux (Ctrl+V, § 29a1 Y7) : sur les pistes d'arrivée, tout ce qui
        commence dans [target_offset, target_offset + length[ est retiré
        (sauf l'entête de banque), puis le presse-papier est posé ; merge
        vrai (Shift+V) : rien n'est retiré, une note de grille déjà sur la
        même case garde la plus forte vélocité. Les événements hors du
        pattern, ou sur un pad hors de la grille, sont ignorés. max_tracks :
        pistes du presse-papier collées au plus (mode Ripple sur une piste,
        Phase 9 étape 30c1, R7). Retourne le nombre d'événements collés."""
        cb = self._event_clipboard
        if cb is None:
            return 0
        total = pattern._num_bars * pattern._num_steps
        n = pattern._num_tracks
        span = cb.num_tracks if max_tracks is None else min(cb.num_tracks, max_tracks)
        arrival = [t for t in _range(target_track, target_track + span) if t < n]

        # événements à poser d'abord : rien à poser, rien n'est retiré
        # (Phase 9 étape 29c2, correctif : Ctrl+V vidait la plage d'arrivée
        # sans rien coller, et sans Undo)
        todo = []
        for e in cb.events:
            if e["rel_track"] >= span:
                continue
            t, time = target_track + e["rel_track"], target_offset + e["rel_offset"]
            if t >= n or not 0 <= time < total:
                continue
            ev = self._tape_from_entry(e, time)
            if ev.etype == ETYPE_GRID:
                pad = ev.payload.get("pad")
                if pad is None or pad >= pattern._num_pads:
                    continue
            todo.append((t, ev))
        if not todo:
            return 0
        with pattern._lock:
            if not merge:
                lo, hi = target_offset, target_offset + cb.length
                for t in arrival:
                    if t < len(pattern._tape):
                        pattern._tape[t] = [ev for ev in pattern._tape[t]
                                            if _is_header_event(ev) or not lo <= ev.time < hi]
            for t, ev in todo:
                pattern._ensure_track_count(t + 1)
                track_list = pattern._tape[t]
                if ev.etype == ETYPE_GRID:
                    same = [x for x in track_list if x.etype == ETYPE_GRID and x.time == ev.time
                            and x.payload.get("pad") == ev.payload.get("pad")]
                    if same:
                        ev.payload["vel"] = max([ev.payload.get("vel", 0)]
                                                + [x.payload.get("vel", 0) for x in same])
                        gone = {id(x) for x in same}
                        track_list[:] = [x for x in track_list if id(x) not in gone]
                track_list.append(ev)
        return len(todo)

    def has_event_clipboard(self):
        return self._event_clipboard is not None
