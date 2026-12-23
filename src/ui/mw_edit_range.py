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

from audio import audio_takes
from pattern import ETYPE_AUDIO, _is_header_event
from track_editor import EVENT_TYPES
from time_remove import plan_remove, apply_remove
from .mw_effects import tracks_text

COPY, CUT, CLOSE, ERASE, PASTE, MERGE = (
    "Copier", "Couper avec silence", "Couper sans silence", "Effacer sans presse-papier",
    "Coller", "Coller par fusion")
DONE = {CUT: "Coupé avec silence", CLOSE: "Coupé sans silence", ERASE: "Effacé"}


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
        """Ctrl+X (CUT), Ctrl+D (CLOSE), Ctrl+Suppr (ERASE) : X2, X3, X6."""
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

    def _edit_report(self, action, plan, where):
        """« Coupé sans silence : piste 1 de 2:1:1 à 3:1:1 ; suite reculée de
        16 ticks ; 1 note raccourcie ; 1 clip coupé »."""
        msg = f"{DONE[action]} : {where}"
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
        la position, sinon celui des pistes, à la mesure de la position
        courante. offset, say : appel de l'éditeur MIDI (29c1), refus déjà
        faits, position de sa ligne, sa ligne d'état."""
        action = MERGE if merge else PASTE
        if say is None and self._edit_paste_refused(action):
            return False
        say = say or self._show_status
        te, p = self._track_editor, self._player
        cur, pat = p._cur_track, p._pattern
        cur_offset = int(p._current_offset()) if offset is None else int(offset)
        dest_bar = cur_offset // pat._num_steps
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
        title = (f"Mélanger coller piste {cur + 1}, mesure {dest_bar + 1}" if merge
                 else f"Coller piste {cur + 1}, mesure {dest_bar + 1}")
        self._add_undo(title)
        te.paste(pat, cur, dest_bar=dest_bar, merge=merge, clip_payload=clip_payload)
        self._edit_refresh()
        done = "Mélangé" if merge else "Collé"
        msg = f"{done} à partir de la Piste {cur + 1}, Mesure {dest_bar + 1}"
        if self._edit_pasted_files:
            n = len(self._edit_pasted_files)
            msg += f" ; {_plural(n, 'fichier')} audio copié{'s' if n > 1 else ''} dans le projet"
        say(msg)
        return True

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
        title = MERGE if merge else PASTE
        self._add_undo(f"{title} {_plural(len(cb.events), 'événement')}, {where}")
        n = te.paste_events(pat, cur, int(offset), merge=merge)
        if not n:
            self._pop_last_undo()
            self._alert_beep()
            say(f"{action} : hors du pattern")
            return False
        self._edit_refresh()
        say(f"{'Mélangé' if merge else 'Collé'} : {_plural(n, 'événement')}, {where}")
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
        tracks = self._edit_editor_tracks(ed)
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
            return self._edit_editor_selection(ed, action, sel, say)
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
        if action == CLOSE:
            left = int(min(e["offset"] for e in sel))
            end = int(max(e["offset"] for e in sel)) + 1
            tracks = self._edit_editor_tracks(ed)
            chosen = {id(te._tape_of(pat, e)) for e in sel}
            others = [ev for t in tracks if t < len(pat._tape) for ev in pat._tape[t]
                      if left <= ev.time < end and id(ev) not in chosen
                      and ev.etype != ETYPE_AUDIO and not _is_header_event(ev)]
            if others:
                self._alert_beep()
                say(f"{action} : {_plural(len(others), 'événement')} non "
                    f"sélectionné{'s' if len(others) > 1 else ''} dans la plage")
                return None
            plan = plan_remove(pat, left, end, tracks, close=True, start_bpm=p.bpm)
            return self._edit_editor_plan(ed, action, plan, say,
                                          what=_plural(len(sel), "événement"))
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

    def _edit_editor_paste(self, ed, merge=False):
        """Ctrl+V / Shift+V de l'éditeur MIDI (Y7, Y8) : au pas de la ligne
        du curseur (liste vide : début de la plage visible) ; presse-papier
        des pistes : règles de la fenêtre principale, à la mesure de cette
        ligne."""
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
            return self._edit_paste_events(action, cur, offset, merge, say)
        return self._edit_paste(merge, offset=offset, say=say)
