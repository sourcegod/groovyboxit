#python3
"""
    File: src/ui/mw_edit_range.py
    Mixin MainWindow — édition d'une plage de pistes (Phase 9 étape 28d1,
    docs/DESIGN.md § Phase 9 étape 28a1 X6 à X10, X14) : Copier (Ctrl+C),
    Couper avec silence (Ctrl+X), Couper sans silence (Ctrl+D), Effacer sans
    presse-papier (Ctrl+Suppr), Coller (Ctrl+V) et Coller par fusion
    (Shift+V). Les données sont dans time_remove.py et TrackEditor ; ici :
    refus, un point d'Undo, annonces, taille des clips, clips collés dans un
    autre projet.
    - X8 : refus pendant la lecture et l'enregistrement, sans les arrêter ;
      sur la ligne Master ; sur une piste gelée (pas pour Copier) ;
    - X9 : la plage est annoncée, fin exclue comme les limiteurs ;
    - X14 : le presse-papier dure la session ; un clip copié retient son
      fichier en chemin absolu (src_path) ; collé dans un autre projet, le
      fichier est copié dans le dossier des prises de celui-ci.
    Date: Tue, 22/12/2026
    Author: Coolbrother
"""
import os

import ripple
from audio import audio_takes
from pattern import ETYPE_AUDIO, _is_header_event
from track_editor import EVENT_TYPES
from time_remove import apply_remove
from .mw_effects import tracks_text

COPY, CUT, CLOSE, ERASE, PASTE, MERGE = (
    "Copier", "Couper avec silence", "Couper sans silence", "Effacer sans presse-papier",
    "Coller", "Coller par fusion")
DELETE = "Supprimer"                                 # Suppr de l'éditeur en Ripple (30d1)
DONE = {CUT: "Coupé avec silence", CLOSE: "Coupé sans silence", ERASE: "Effacé",
        DELETE: "Supprimé"}
# en mode Ripple (Phase 9 étape 30d1, § 30a1 R4, R5) : la suite recule
RIPPLE_DONE = {CUT: "Ripple, coupé", CLOSE: "Ripple, coupé sans silence",
               ERASE: "Ripple, effacé", DELETE: "Ripple, supprimé"}


def _on(tracks):
    """« la piste 1 », « les pistes 1, 3 »."""
    return ("les " if len(tracks) > 1 else "la ") + tracks_text(tracks)


def _plural(n, word):
    return f"{n} {word}{'s' if n > 1 else ''}"


class EditRangeMixin:

    # ------------------------------------------------------------------
    # Refus (X8)
    # ------------------------------------------------------------------

    def _edit_busy_refused(self, action, say=None):
        """Lecture ou enregistrement en cours (décompte compris) : bip et
        annonce, rien n'est arrêté. say : ligne d'état (éditeur MIDI)."""
        p = self._player
        if p.recording or p._count_in > 0 or getattr(self, "_audio_rec", None) is not None:
            why = "pendant l'enregistrement"
        elif p.playing:
            why = "pendant la lecture"
        else:
            return False
        self._alert_beep()
        (say or self._show_status)(f"{action} : impossible {why}")
        return True

    def _edit_master_refused(self):
        on_master = getattr(self, "_on_master_line", None)
        if on_master is not None and on_master():
            self._master_no_object()
            return True
        return False

    def _edit_refused(self, action, tracks, frozen=True):
        """Ligne Master, lecture ou enregistrement, piste gelée parmi tracks."""
        if self._edit_master_refused() or self._edit_busy_refused(action):
            return True
        return frozen and self._frozen_refused(tracks, action)

    # ------------------------------------------------------------------
    # Plage, clips
    # ------------------------------------------------------------------

    def _edit_range_text(self, left, end):
        """« de 2:1:1 à 3:1:1 », fin exclue (X9, comme les limiteurs)."""
        return f"de {self._lim_bbt(left)} à {self._lim_bbt(end)}"

    def _edit_clip_info(self):
        router = getattr(self, "_router", None)
        if router is None or not hasattr(router, "clip_file_info"):
            return None
        return lambda payload: router.clip_file_info(payload.get("file", ""))

    def _edit_plan(self, action, close=False):
        """Plan de la plage des limiteurs sur les pistes visées, ou None
        (plage refusée : annoncée)."""
        te, p = self._track_editor, self._player
        plan = te.plan(p._pattern, p._cur_track, close=close, clip_info=self._edit_clip_info(),
                       start_bpm=p.bpm)
        if plan is None:
            self._alert_beep()
            self._show_status(f"{action} : limiteur gauche après le limiteur droit")
            return None
        if plan.refused is not None:
            self._alert_beep()
            self._show_status(f"{action} : {plan.refused}")
            return None
        return plan

    def _edit_mark_clips(self):
        """X14 : les clips du presse-papier retiennent leur fichier en chemin
        absolu, pour un collage dans un autre projet."""
        cb = self._track_editor._clipboard
        if cb is None:
            return
        for events in cb.tape.values():
            for ev in events:
                if ev.etype == ETYPE_AUDIO and ev.payload.get("file"):
                    ev.payload["src_path"] = os.path.abspath(
                        audio_takes.resolve(self._project_path, ev.payload["file"]))

    # ------------------------------------------------------------------
    # Copier, couper, effacer
    # ------------------------------------------------------------------

    def _edit_copy(self):
        """Ctrl+C : copie la plage (X4) ; permis sur une piste gelée et
        pendant la lecture (rien ne change)."""
        if self._edit_master_refused():
            return False
        plan = self._edit_plan(COPY)
        if plan is None:
            return False
        if plan.is_empty():
            self._alert_beep()                       # rien à copier (essai de 28d1)
            self._show_status(f"{COPY} : rien sur {_on(plan.asked)} "
                              f"{self._edit_range_text(plan.left, plan.end)}")
            return False
        self._track_editor._set_clipboard(self._player._pattern, plan)
        self._edit_mark_clips()
        self._show_status(f"Copié : {tracks_text(plan.asked)} "
                          f"{self._edit_range_text(plan.left, plan.end)}")
        return True

    def _edit_remove(self, action):
        """Ctrl+X (CUT), Ctrl+D (CLOSE), Ctrl+Suppr (ERASE) : X2, X3, X6 ;
        Ctrl+D, et les trois en mode Ripple : _edit_ripple_remove (30d1)."""
        if action == CLOSE or self._ripple_on():
            return self._edit_ripple_remove(action)
        te, p = self._track_editor, self._player
        tracks = te.get_effective_tracks(p._cur_track)
        if self._edit_refused(action, tracks):
            return None
        plan = self._edit_plan(action, close=(action == CLOSE))
        if plan is None:
            return None
        where = f"{tracks_text(plan.asked)} {self._edit_range_text(plan.left, plan.end)}"
        if plan.is_empty() and not plan.moved:
            self._alert_beep()                       # rien à copier (essai de 28d1)
            self._show_status(f"{action} : rien sur {_on(plan.asked)} "
                              f"{self._edit_range_text(plan.left, plan.end)}")
            return None
        self._add_undo(f"{action} {where}")
        te.commit(p._pattern, plan, to_clipboard=(action != ERASE))
        if action != ERASE and not plan.is_empty():
            self._edit_mark_clips()
        self._edit_refresh()
        self._show_status(self._edit_report(action, plan, where))
        return plan

    def _edit_ripple_remove(self, action):
        """Ctrl+D, et Ctrl+X / Ctrl+D / Ctrl+Suppr en mode Ripple (Phase 9
        étape 30d1, § 30a1 R5, R6, R8) : la plage des limiteurs des pistes
        visées (ripple.targets) est retirée, la suite recule ; toutes les
        pistes : pattern raccourci, tempos, boucle et limiteurs reculés."""
        te, p = self._track_editor, self._player
        tracks, whole = self._ripple_targets()
        if self._edit_refused(action, tracks):
            return None
        rng = te.range_of(p._pattern)
        if rng is None:
            self._alert_beep()
            self._show_status(f"{action} : limiteur gauche après le limiteur droit")
            return None
        plan = self._ripple_cut_plan(rng[0], rng[1], tracks, whole,
                                     clip_info=self._edit_clip_info())
        rp = plan.remove
        if rp.refused is not None:
            self._alert_beep()
            self._show_status(f"{action} : {rp.refused}")
            return None
        where = f"{self._ripple_where(rp.asked)} {self._edit_range_text(rp.left, rp.end)}"
        if rp.is_empty() and not rp.moved and not plan.shrunk:
            self._alert_beep()
            self._show_status(f"{action} : rien sur {_on(rp.asked)} "
                              f"{self._edit_range_text(rp.left, rp.end)}")
            return None
        self._add_undo(f"{self._ripple_prefix()}{action} {where}")
        if action != ERASE and not rp.is_empty():
            te._set_clipboard(p._pattern, rp)
        self._ripple_apply_cut(plan)
        if action != ERASE and not rp.is_empty():
            self._edit_mark_clips()
        self._edit_refresh()
        self._show_status(self._edit_report(action, rp, where)
                          + self._ripple_cut_details(plan))
        return plan

    def _edit_report(self, action, plan, where):
        """« Coupé sans silence : piste 1 de 2:1:1 à 3:1:1 ; suite reculée de
        16 ticks ; 1 note raccourcie ; 1 clip coupé » ; « Ripple, coupé : … »
        en mode Ripple (30d1)."""
        done = RIPPLE_DONE[action] if self._ripple_on() else DONE[action]
        msg = f"{done} : {where}"
        if plan.is_empty():
            msg += " ; rien dans la plage"
        details = []
        if plan.moved:
            details.append(f"suite reculée de {_plural(plan.steps, 'tick')}")
        if plan.notes_cut:
            details.append(f"{_plural(plan.notes_cut, 'note')} "
                           f"raccourcie{'s' if plan.notes_cut > 1 else ''}")
        if plan.clips_cut:
            details.append(f"{_plural(plan.clips_cut, 'clip')} "
                           f"coupé{'s' if plan.clips_cut > 1 else ''}")
        return msg + "".join(f" ; {d}" for d in details)

    def _edit_refresh(self):
        self._player._compute_offsets()
        self._refresh_grid()
        if getattr(self, "_midi_editor_window", None) is not None:
            self._midi_editor_window.refresh()

    # ------------------------------------------------------------------
    # Coller (X5, X14)
    # ------------------------------------------------------------------

    def _edit_paste_tracks(self):
        """Pistes d'arrivée du collage : celles du presse-papier des pistes à
        partir de la courante, ou celles des notes (éditeur MIDI)."""
        te, cur = self._track_editor, self._player._cur_track
        n = self._player._pattern._num_tracks
        if te.has_event_clipboard():
            rels = {e["rel_track"] for e in te._event_clipboard.events}
            return sorted(cur + r for r in rels if cur + r < n)
        if te.has_clipboard():
            return list(range(cur, min(n, cur + te._clipboard.num_tracks)))
        return [cur]

    def _edit_paste_refused(self, action):
        return self._edit_refused(action, self._edit_paste_tracks()) or \
            self._edit_kind_refused(action)

    def _edit_kind_refused(self, action, say=None, cur=None):
        """Clip audio vers une piste MIDI, ou événement MIDI vers une piste
        audio (essai de 28d1) : bip, annonce, rien n'est collé."""
        te = self._track_editor
        cur = self._player._cur_track if cur is None else cur
        kinds = getattr(self._router, "_track_kinds", [])
        audio = lambda t: 0 <= t < len(kinds) and kinds[t] == "audio"   # noqa: E731
        to_midi, to_audio = set(), set()
        if te.has_event_clipboard():                 # notes de l'éditeur MIDI
            to_audio = {cur + e["rel_track"] for e in te._event_clipboard.events
                        if audio(cur + e["rel_track"])}
        elif te.has_clipboard():
            for (rel, _bar, _step), events in te._clipboard.tape.items():
                t = cur + rel
                if t >= self._player._pattern._num_tracks:
                    continue
                for ev in events:
                    if ev.etype == ETYPE_AUDIO and not audio(t):
                        to_midi.add(t)
                    elif ev.etype != ETYPE_AUDIO and audio(t):
                        to_audio.add(t)
        if not (to_midi or to_audio):
            return False
        parts = []
        if to_midi:
            parts.append(f"clip audio sur {_on(sorted(to_midi))} MIDI"
                         if len(to_midi) == 1 else
                         f"clips audio sur {_on(sorted(to_midi))} MIDI")
        if to_audio:
            parts.append(f"événements MIDI sur {_on(sorted(to_audio))} audio")
        self._alert_beep()
        (say or self._show_status)(f"{action} impossible : " + " ; ".join(parts))
        return True

    def _edit_clip_payload(self):
        """Fonction de collage des clips (X14) : un clip d'un autre projet voit
        son fichier copié dans le dossier des prises du projet courant (une
        fois par fichier et par collage) ; None si aucun clip ne vient d'un
        autre projet. Lève OSError si la copie est impossible."""
        cb = self._track_editor._clipboard
        sources = {ev.payload["src_path"] for events in cb.tape.values() for ev in events
                   if ev.etype == ETYPE_AUDIO and ev.payload.get("src_path")}
        foreign = set()
        for ev in (e for events in cb.tape.values() for e in events):
            src = ev.payload.get("src_path") if ev.etype == ETYPE_AUDIO else None
            if src and os.path.abspath(audio_takes.resolve(
                    self._project_path, ev.payload.get("file", ""))) != src:
                foreign.add(src)
        if not sources:
            return None
        copied = {}
        for src in sorted(foreign):
            _path, rel, _frames, _sr = audio_takes.import_media(src, self._project_path,
                                                                self._audio_dir)
            copied[src] = rel
        self._edit_pasted_files = sorted(copied.values())

        def fix(payload):
            out = {k: v for k, v in payload.items() if k != "src_path"}
            if payload.get("src_path") in copied:
                out["file"] = copied[payload["src_path"]]
            return out
        return fix

    def _edit_paste(self, merge=False, offset=None, say=None):
        """Ctrl+V / Shift+V : presse-papier des événements (éditeur MIDI) à
        la position, sinon celui des pistes, au pas près de la position
        courante (essai de 30d1 ; avant : à sa mesure). offset, say : appel
        de l'éditeur MIDI (29c1), refus déjà faits, position de sa ligne, sa
        ligne d'état. Fenêtre principale (offset None) : la position va à la
        fin du collage, Ctrl+Z la ramène (essai de 30d1, _edit_paste_end)."""
        self._edit_paste_from = (float(self._player._current_offset())
                                 if offset is None else None)
        try:
            return self._edit_paste_body(merge, offset, say)
        finally:
            self._edit_paste_from = None

    def _edit_paste_end(self, end):
        """Après un collage de la fenêtre principale : position à la fin du
        collage (plusieurs Ctrl+V à la suite sans se déplacer, comme un
        media), celle d'avant gardée dans l'état d'Undo (Ctrl+Z l'y ramène,
        _restore_position) ; « ; position … » à ajouter à l'annonce, "" pour
        un collage de l'éditeur MIDI."""
        before = getattr(self, "_edit_paste_from", None)
        if before is None:
            return ""
        self._edit_paste_from = None
        end = float(max(0, int(end)))
        entry = self._undo.last_entry()
        if entry is not None:
            entry.state["position"] = before
            entry.state["position_after"] = end    # Shift+Z (_swap_positions)
        p = self._player
        p._go_to_offset(end)
        return f" ; position {p.position_str().split(' / ')[0]}"

    def _edit_paste_body(self, merge, offset, say):
        action = MERGE if merge else PASTE
        if say is None and self._edit_paste_refused(action):
            return False
        say = say or self._show_status
        te, p = self._track_editor, self._player
        cur, pat = p._cur_track, p._pattern
        cur_offset = int(p._current_offset()) if offset is None else int(offset)
        if te.has_event_clipboard():                 # copie de l'éditeur MIDI (29c1, Y7)
            return self._edit_paste_events(action, cur, cur_offset, merge, say)
        if not te.has_clipboard():
            self._alert_beep()                       # essai de 28d1
            say("Presse-papier vide")
            return False
        if self._edit_needs_project_name():
            return False
        self._edit_pasted_files = []
        try:
            clip_payload = self._edit_clip_payload()
        except Exception as e:                       # fichier illisible, disque plein…
            self._alert_beep()
            say(f"{action} : copie du clip impossible ({e})")
            return False
        where = f"Piste {cur + 1}, {self._lim_bbt(cur_offset)}"
        if not merge and self._ripple_on():
            return self._edit_ripple_paste(cur, cur_offset, where, clip_payload, say)
        before = pat._num_bars
        self._add_undo(f"{'Mélanger coller' if merge else 'Coller'} {where.lower()}")
        te.paste(pat, cur, merge=merge, clip_payload=clip_payload, offset=cur_offset)
        self._edit_refresh()
        done = "Mélangé" if merge else "Collé"
        msg = f"{done} à partir de la {where}"
        if pat._num_bars > before:
            self._ripple_length_changed()
            msg += f" ; pattern allongé à {pat._num_bars} mesures"
        if self._edit_pasted_files:
            n = len(self._edit_pasted_files)
            msg += f" ; {_plural(n, 'fichier')} audio copié{'s' if n > 1 else ''} dans le projet"
        msg += self._edit_paste_end(te.paste_span(pat, cur_offset)[1])
        say(msg)
        return True

    def _edit_ripple_push_tracks(self, arrival):
        """(pistes poussées, whole, collage limité à une piste) d'un Ctrl+V
        en Ripple (R7) : Sur une piste, la courante seule ; Sur toutes les
        pistes, les visées et celles d'arrivée."""
        n = self._player._pattern._num_tracks
        tracks, whole = self._ripple_targets()
        if self._ripple_mode() == ripple.TRACK:
            return tracks, whole, True
        push = sorted(set(tracks) | set(arrival))
        return push, whole or n <= 1 or set(range(n)) <= set(push), False

    def _edit_ripple_pasted(self, plan, before, steps, one, many):
        """Fin de l'annonce d'un collage en Ripple (plan True : au-delà de
        la fin, rien poussé)."""
        msg = "" if plan is True else f" ; suite poussée de {_plural(steps, 'tick')}"
        if self._player._pattern._num_bars > before:
            msg += f" ; pattern allongé à {self._player._pattern._num_bars} mesures"
        if one and many:
            msg += " ; première piste du presse-papier seule"
        return msg

    def _edit_ripple_paste(self, cur, offset, where, clip_payload, say):
        """Ctrl+V en mode Ripple (Phase 9 étape 30d1, § 30a1 R6, R7) : la
        suite des pistes visées est poussée de la longueur exacte de la
        plage copiée, puis le presse-papier est collé dans le trou, au pas
        près ; au-delà de la fin du pattern (essai) : rien à pousser, le
        pattern s'allonge jusqu'au bout du collage ; un Undo."""
        te, pat = self._track_editor, self._player._pattern
        cb = te._clipboard
        push, whole, one = self._edit_ripple_push_tracks(self._edit_paste_tracks())
        if self._frozen_refused(push, PASTE, status=say):
            return False
        pos, steps = ripple.track_paste_span(cb, 0, pat._num_steps, offset=offset)
        before = pat._num_bars
        self._add_undo(f"Ripple, coller {where.lower()}")
        plan = self._edit_ripple_push_or_grow(pos, steps, push, whole, say)
        if plan is None:
            self._pop_last_undo()
            return False
        te.paste(pat, cur, merge=False, clip_payload=clip_payload,
                 max_tracks=1 if one else None, offset=offset)
        self._ripple_length_changed()
        self._edit_refresh()
        msg = f"Ripple, collé à partir de la {where}"
        msg += self._edit_ripple_pasted(plan, before, steps, one, cb.num_tracks > 1)
        if self._edit_pasted_files:
            n = len(self._edit_pasted_files)
            msg += f" ; {_plural(n, 'fichier')} audio copié{'s' if n > 1 else ''} dans le projet"
        msg += self._edit_paste_end(pos + steps)
        say(msg)
        return True

    def _edit_ripple_push_or_grow(self, pos, steps, push, whole, say):
        """Poussée d'un collage en Ripple ; à la fin du pattern ou au-delà
        (essai de 30d1) : rien après, rien à pousser — True, le collage
        allonge le pattern. None si refusé, sinon le plan ou True."""
        pat = self._player._pattern
        if pos >= pat._num_bars * pat._num_steps:
            return True
        return self._ripple_push(pos, steps, push, whole, PASTE, say)

    def _edit_needs_project_name(self):
        """Clip d'un autre projet collé dans un projet sans nom : le nom est
        demandé d'abord, comme pour Insérer un media (X14). Vrai si annulé."""
        cb = self._track_editor._clipboard
        has_clip = any(ev.etype == ETYPE_AUDIO and ev.payload.get("src_path")
                       for events in cb.tape.values() for ev in events)
        needs = getattr(self, "_project_needs_name", None)
        if not has_clip or needs is None or not needs():
            return False
        self._show_status("Clip audio d'un autre projet : choisir le nom du projet")
        if not self._save_project_as():
            self._show_status(f"{PASTE} annulé : projet sans nom")
            return True
        return False

    # ------------------------------------------------------------------
    # Supprimer la sélection (X7)
    # ------------------------------------------------------------------

    def _edit_delete_elsewhere(self):
        """Suppr hors de la liste des pistes (élément du menu) : rien n'est
        supprimé ; pour effacer le contenu, Ctrl+Suppr."""
        self._alert_beep()
        self._show_status("Supprimer la sélection : dans la liste des pistes ; "
                          "pour effacer le contenu, Ctrl+Suppr")

    # ------------------------------------------------------------------
    # Éditeur MIDI (Phase 9 étape 29c1, docs/DESIGN.md § 29a1 Y1-Y9)
    # ------------------------------------------------------------------

    def _edit_paste_events(self, action, cur, offset, merge, say):
        """Colle le presse-papier des événements au pas offset (Y7) : Ctrl+V
        remplace la plage d'arrivée, Shift+V fusionne ; un point d'Undo."""
        te, pat = self._track_editor, self._player._pattern
        cb = te._event_clipboard
        where = f"{tracks_text([cur])} à {self._lim_bbt(int(offset))}"
        if not merge and self._ripple_on():
            return self._edit_ripple_paste_events(cur, offset, where, say)
        title = MERGE if merge else PASTE
        self._add_undo(f"{title} {_plural(len(cb.events), 'événement')}, {where}")
        if self._ripple_on():                        # Shift+V au-delà de la fin (essai de 30d1)
            pos, steps = ripple.event_paste_span(cb, offset)
            need = -(-(pos + steps) // pat._num_steps)
            if need > pat._num_bars:
                pat.set_bar_count(need)
                self._ripple_length_changed()
        n = te.paste_events(pat, cur, int(offset), merge=merge)
        if not n:
            self._pop_last_undo()
            self._alert_beep()
            say(f"{action} : hors du pattern")
            return False
        self._edit_refresh()
        pos, steps = ripple.event_paste_span(cb, offset)
        say(f"{'Mélangé' if merge else 'Collé'} : {_plural(n, 'événement')}, {where}"
            + self._edit_paste_end(pos + steps))
        return True

    def _edit_ripple_paste_events(self, cur, offset, where, say):
        """Ctrl+V du presse-papier des événements en mode Ripple (30d1,
        R7, R9) : la suite est poussée de sa longueur, puis il est collé."""
        te, pat = self._track_editor, self._player._pattern
        cb = te._event_clipboard
        arrival = [t for t in range(cur, cur + cb.num_tracks) if t < pat._num_tracks]
        push, whole, one = self._edit_ripple_push_tracks(arrival)
        if self._frozen_refused(push, PASTE, status=say):
            return False
        pos, steps = ripple.event_paste_span(cb, offset)
        before = pat._num_bars
        self._add_undo(f"Ripple, {PASTE.lower()} {_plural(len(cb.events), 'événement')}, {where}")
        plan = self._edit_ripple_push_or_grow(pos, steps, push, whole, say)
        if plan is None:
            self._pop_last_undo()
            return False
        need = -(-(pos + steps) // pat._num_steps)       # le collage tient dans le pattern
        if need > pat._num_bars:
            pat.set_bar_count(need)
        n = te.paste_events(pat, cur, int(offset), merge=False, max_tracks=1 if one else None)
        self._ripple_length_changed()
        self._edit_refresh()
        say(f"Ripple, collé : {_plural(n, 'événement')}, {where}"
            + self._edit_ripple_pasted(plan, before, steps, one, cb.num_tracks > 1)
            + self._edit_paste_end(pos + steps))
        return True

    def _edit_editor_tracks(self, ed):
        """Pistes de l'éditeur (Y1) : mode Notes, la courante ; mode Tous,
        les sélectionnées, sinon la courante."""
        cur = self._player._cur_track
        if ed._view_mode == ed.MODE_NOTES:
            return [cur]
        return list(self._track_editor.get_effective_tracks(cur))

    def _edit_audio_refused(self, action, tracks, say):
        """Piste audio parmi les pistes visées (Y8 : l'éditeur ne montre pas
        les clips)."""
        kinds = getattr(self._router, "_track_kinds", [])
        audio = [t for t in tracks if 0 <= t < len(kinds) and kinds[t] == "audio"]
        if not audio:
            return False
        self._alert_beep()
        say(f"{action} : {tracks_text(audio)} audio")
        return True

    @staticmethod
    def _edit_selected(ed):
        """Lignes sélectionnées de l'éditeur, sans les lignes Tempo ; None
        sans sélection."""
        if not ed._selected_indices:
            return None
        return [ed._events[i] for i in sorted(ed._selected_indices)
                if i < len(ed._events) and ed._events[i].get("type") in EVENT_TYPES]

    def _edit_editor(self, ed, action):
        """Ctrl+C, Ctrl+X, Ctrl+D, Ctrl+Suppr de l'éditeur MIDI (Y1-Y5, Y8,
        Y9) : la sélection, sinon la plage des limiteurs sur les pistes de
        l'éditeur ; annonces sur sa ligne d'état."""
        say, p = ed._set_status, self._player
        rippled = action == CLOSE or (action in (CUT, ERASE) and self._ripple_on())
        tracks, whole = self._edit_editor_targets(ed) if rippled else \
            (self._edit_editor_tracks(ed), False)
        if action != COPY and (self._edit_busy_refused(action, say)
                               or self._frozen_refused(tracks, action, status=say)):
            return None
        if self._edit_audio_refused(action, tracks, say):
            return None
        sel = self._edit_selected(ed)
        if sel is not None:
            if not sel:
                self._alert_beep()
                say(f"{action} : les lignes Tempo ne se copient pas")
                return None
            if rippled:
                return self._edit_editor_ripple_lines(ed, action, sel, tracks, whole, say)
            return self._edit_editor_selection(ed, action, sel, say)
        if rippled:
            rng = self._track_editor.range_of(p._pattern)
            if rng is None:
                self._alert_beep()
                say(f"{action} : limiteur gauche après le limiteur droit")
                return None
            return self._edit_editor_ripple_plan(
                ed, action, self._ripple_cut_plan(rng[0], rng[1], tracks, whole), say)
        plan = self._track_editor.plan(p._pattern, p._cur_track, close=(action == CLOSE),
                                       start_bpm=p.bpm, tracks=tracks)
        if plan is None or plan.refused is not None:
            self._alert_beep()
            say(f"{action} : " + ("limiteur gauche après le limiteur droit" if plan is None
                                  else plan.refused))
            return None
        return self._edit_editor_plan(ed, action, plan, say)

    def _edit_editor_plan(self, ed, action, plan, say, what=None):
        """Plage (Y2-Y4) : comme la fenêtre principale, presse-papier des
        événements (ancre au début de la plage)."""
        te, pat = self._track_editor, self._player._pattern
        where = f"{tracks_text(plan.asked)} {self._edit_range_text(plan.left, plan.end)}"
        if what:
            where = f"{what}, {where}"
        if plan.is_empty() and not plan.moved:
            self._alert_beep()
            say(f"{action} : rien sur {_on(plan.asked)} "
                f"{self._edit_range_text(plan.left, plan.end)}")
            return None
        if action == COPY:
            te.copy_plan_events(plan)
            say(f"Copié : {where}")
            return plan
        self._add_undo(f"{action} {where}")
        if action != ERASE:
            te.copy_plan_events(plan)
        apply_remove(pat, plan)
        self._edit_refresh()
        say(self._edit_report(action, plan, where))
        return plan

    def _edit_editor_selection(self, ed, action, sel, say):
        """Lignes sélectionnées (Y2-Y5) : Ctrl+C et Ctrl+X sur ces
        événements seuls ; Ctrl+D sur la plage qu'elles couvrent, refusé si
        un événement non sélectionné y commence (Y3)."""
        te, p = self._track_editor, self._player
        pat = p._pattern
        sel_tracks = sorted({e["track"] for e in sel})
        what = f"{_plural(len(sel), 'événement')}, {tracks_text(sel_tracks)}"
        if action == COPY:
            te.copy_events(sel, pattern=pat, tracks=sel_tracks)
            say(f"Copié : {what}")
            return sel
        self._add_undo(f"{action} {what}")
        if action != ERASE:
            te.copy_events(sel, pattern=pat, tracks=sel_tracks)
        deleted = ed._midi_editor.delete_events(pat, sel)
        if not deleted:
            self._pop_last_undo()
            self._alert_beep()
            say(f"{action} : rien de supprimé")
            return None
        self._edit_refresh()
        say(f"{DONE[action]} : {what}")
        return sel

    # ------------------------------------------------------------------
    # Éditeur MIDI en Ripple, et Ctrl+D (Phase 9 étape 30d1, § 30a1 R6, R9)
    # ------------------------------------------------------------------

    def _edit_editor_targets(self, ed):
        """(pistes, whole) d'une coupe qui recule dans l'éditeur : en
        Ripple, ripple.targets ; sinon (Ctrl+D) les pistes de l'éditeur,
        whole si ce sont toutes celles du pattern (ou une seule)."""
        if self._ripple_on():
            return self._ripple_targets()
        tracks = self._edit_editor_tracks(ed)
        n = self._player._pattern._num_tracks
        return tracks, n <= 1 or set(range(n)) <= set(tracks)

    def _edit_editor_ripple_lines(self, ed, action, sel, tracks, whole, say):
        """Lignes sélectionnées (ou ligne du curseur pour Suppr) : la plage
        qu'elles couvrent est retirée sur les pistes visées, la suite
        recule ; refusé si un événement non sélectionné y commence (Y3)."""
        te, pat = self._track_editor, self._player._pattern
        left = int(min(e["offset"] for e in sel))
        end = int(max(e["offset"] for e in sel)) + 1
        chosen = {id(te._tape_of(pat, e)) for e in sel}
        others = [ev for t in tracks if t < len(pat._tape) for ev in pat._tape[t]
                  if left <= ev.time < end and id(ev) not in chosen
                  and ev.etype != ETYPE_AUDIO and not _is_header_event(ev)]
        if others:
            self._alert_beep()
            say(f"{action} : {_plural(len(others), 'événement')} non "
                f"sélectionné{'s' if len(others) > 1 else ''} dans la plage")
            return None
        return self._edit_editor_ripple_plan(ed, action, self._ripple_cut_plan(
            left, end, tracks, whole), say, what=_plural(len(sel), "événement"))

    def _edit_editor_ripple_plan(self, ed, action, plan, say, what=None):
        """Applique un ripple.CutPlan depuis l'éditeur : presse-papier des
        événements (Ctrl+X, Ctrl+D), un Undo, annonce sur sa ligne d'état."""
        te, pat = self._track_editor, self._player._pattern
        rp = plan.remove
        if rp.refused is not None:
            self._alert_beep()
            say(f"{action} : {rp.refused}")
            return None
        where = f"{self._ripple_where(rp.asked)} {self._edit_range_text(rp.left, rp.end)}"
        if what:
            where = f"{what}, {where}"
        if rp.is_empty() and not rp.moved and not plan.shrunk:
            self._alert_beep()
            say(f"{action} : rien sur {_on(rp.asked)} "
                f"{self._edit_range_text(rp.left, rp.end)}")
            return None
        self._add_undo(f"{self._ripple_prefix()}{action} {where}")
        if action in (CUT, CLOSE) and not rp.is_empty():
            te.copy_plan_events(rp)
        self._ripple_apply_cut(plan)
        self._edit_refresh()
        say(self._edit_report(action, rp, where) + self._ripple_cut_details(plan))
        return plan

    def _edit_editor_delete(self, ed, sel):
        """Suppr de l'éditeur en mode Ripple (R9) : les lignes données (la
        sélection, sinon la ligne du curseur) ; refus comme Ctrl+Suppr."""
        say = ed._set_status
        tracks, whole = self._ripple_targets()
        if (self._edit_busy_refused(DELETE, say)
                or self._frozen_refused(tracks, DELETE, status=say)
                or self._edit_audio_refused(DELETE, tracks, say)):
            return None
        return self._edit_editor_ripple_lines(ed, DELETE, sel, tracks, whole, say)

    def _edit_editor_paste(self, ed, merge=False):
        """Ctrl+V / Shift+V de l'éditeur MIDI (Y7, Y8) : au pas de la ligne
        du curseur (liste vide : début de la plage visible) ; presse-papier
        des pistes : règles de la fenêtre principale, au pas de cette ligne
        (essai de 30d1 ; avant : à sa mesure)."""
        say, te, p = ed._set_status, self._track_editor, self._player
        action = MERGE if merge else PASTE
        cur, pat = p._cur_track, p._pattern
        if ed._events:
            offset = int(ed._events[min(ed._midi_editor._cur_idx, len(ed._events) - 1)]["offset"])
        else:
            offset = te._lim_left or 0
        if te.has_event_clipboard():
            n = te._event_clipboard.num_tracks
            arrival = list(range(cur, min(pat._num_tracks, cur + n)))
        elif te.has_clipboard():
            arrival = list(range(cur, min(pat._num_tracks, cur + te._clipboard.num_tracks)))
        else:
            self._alert_beep()
            say("Presse-papier vide")
            return False
        if (self._edit_busy_refused(action, say)
                or self._frozen_refused(arrival, action, status=say)
                or self._edit_kind_refused(action, say=say, cur=cur)):
            return False
        if te.has_event_clipboard():
            _pos, steps = ripple.event_paste_span(te._event_clipboard, offset)
            ok = self._edit_paste_events(action, cur, offset, merge, say)
        else:
            steps = te.paste_span(pat, offset)[1] - offset
            ok = self._edit_paste(merge, offset=offset, say=say)
        if ok:
            self._edit_editor_after_paste(ed, offset + steps)
        return ok

    @staticmethod
    def _edit_editor_after_paste(ed, end):
        """Curseur de l'éditeur après un collage (essai de 30d1) : la
        première ligne qui commence à la fin du collage ou après (en Ripple,
        la suite poussée), sinon la dernière ; la position de lecture la
        suit (_navigate_to)."""
        ed._refresh()
        if not ed._events:
            return
        after = [i for i, e in enumerate(ed._events) if e["offset"] >= end]
        ed._navigate_to(after[0] if after else len(ed._events) - 1)
