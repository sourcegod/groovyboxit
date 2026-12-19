#python3
"""
    File: src/ui/mw_freeze.py
    Mixin MainWindow — rendu et gel des pistes (Phase 9 étape 16f1,
    docs/DESIGN.md § Phase 9 étape 16a, G2-G14), d'après le sous-menu
    « Faire un rendu / Geler les pistes » de Reaper :
    - Piste > Rendu / Gel des pistes : rendu en pistes stems mono ou
      stéréo (une piste audio juste après chacune, originales mutées),
      gel en mono ou en stéréo (la piste devient, à sa place, une piste
      audio jouant le clip de son rendu ; son contenu est mis de côté),
      dégel, rendu en une seule piste (Phase 9 étape 18d1 : les sources
      mélangées dans une nouvelle piste audio ou une piste audio existante,
      contenu remplacé) ;
    - rendu en tâche de fond (Phase 9 étape 20d1, § 20a1 T3) : lecture
      arrêtée, audio.render_job.RenderJob dans un fil, dialogue
      d'avancement bloquant (Annuler / Échap) ; annulé ou en erreur : rien
      de changé, fichiers commencés supprimés ;
    - zone de temps (Phase 9 étape 20f1, § 20a1 T4) : limiteurs posés →
      stems et rendu en une seule piste de la zone seule (droit exclu),
      résonance gardée, clip au début de la zone ; le gel rend toujours
      tout le pattern ;
    - portée : pistes sélectionnées, sinon la courante, du pattern courant ;
      ligne Master sans objet ; refus pendant l'enregistrement ; pistes
      laissées : sortie MIDI externe, rendu silencieux, déjà gelée ;
    - fichiers WAV float 32 dans le dossier des prises, jamais effacés ;
    - un point d'Undo par commande ;
    - piste gelée verrouillée (G11) : _frozen_refused, appelé par ce qui
      changerait son contenu.
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import os

import wx

from audio import audio_export
from audio import audio_takes
from audio.render_job import RenderJob, DONE, FAILED
from pattern import TapeEvent, ETYPE_AUDIO, clip_payload
import track_freeze
from ui.mw_effects import tracks_text
from ui.dialogs import RenderSingleTrackDialog, RenderProgressDialog


def _mode(mono):
    return "mono" if mono else "stéréo"


def _of_tracks(tracks):
    """« de la piste 3 » / « des pistes 2, 5 »."""
    nums = ", ".join(str(t + 1) for t in tracks)
    return f"de la piste {nums}" if len(tracks) == 1 else f"des pistes {nums}"


def _remove_files(paths):
    """Fichiers d'un rendu annulé ou en erreur, supprimés (absents : rien)."""
    for path in paths:
        try:
            os.remove(path)
        except OSError:
            pass


def _left_text(left):
    """Pistes laissées, par raison : « piste 4 vide ; piste 2 : sortie MIDI
    externe »."""
    by = {}
    for t, why in sorted(left.items()):
        by.setdefault(why, []).append(t)
    parts = []
    for why, tracks in by.items():
        if why == "vide":
            parts.append(f"{tracks_text(tracks)} vide{'s' if len(tracks) > 1 else ''}")
        elif why == "déjà gelée":
            parts.append(f"{tracks_text(tracks)} déjà gelée{'s' if len(tracks) > 1 else ''}")
        else:
            parts.append(f"{tracks_text(tracks)} : {why}")
    return " ; ".join(parts)


class TrackFreezeMixin:

    # ------------------------------------------------------------------
    # Verrou des pistes gelées (G11)
    # ------------------------------------------------------------------

    def _frozen_tracks(self, tracks):
        frozen = getattr(self._router, "_track_frozen", None)
        if not isinstance(frozen, list):
            return []
        return [t for t in tracks if isinstance(t, int) and 0 <= t < len(frozen)
                and frozen[t] is not None]

    def _frozen_refused(self, tracks, action, status=None):
        """Vrai (avec bip et annonce « action : piste 3 gelée ») si une des
        pistes est gelée : ce qui changerait son contenu est refusé ;
        status : ligne d'état d'une autre fenêtre (éditeur MIDI, 25b1)."""
        frozen = self._frozen_tracks(tracks)
        if not frozen:
            return False
        self._alert_beep()
        (status or self._show_status)(f"{action} : {tracks_text(frozen)} "
                                      f"gelée{'s' if len(frozen) > 1 else ''}")
        return True

    def _cur_track_frozen_refused(self, action):
        return self._frozen_refused([self._player._cur_track], action)

    # ------------------------------------------------------------------
    # Portée et rendu
    # ------------------------------------------------------------------

    def _freeze_targets(self, action):
        """Pistes visées (G3), ou None (refus annoncé) : ligne Master, ou
        enregistrement en cours. Retient le widget qui a le focus (liste des
        pistes, grille…), rendu après le rendu (essai de 20d1 : sans lui, le
        focus revenait sur la grille, les dialogues fermés)."""
        self._render_focus_before = wx.Window.FindFocus()
        on_master = getattr(self, "_on_master_line", None)
        if on_master is not None and on_master():
            self._master_no_object()
            return None
        if self._track_count_refused(action):
            return None
        n = self._router.num_tracks
        tracks = self._track_editor.get_effective_tracks(self._player._cur_track)
        return [t for t in tracks if 0 <= t < n]

    # ------------------------------------------------------------------
    # Tâche de fond (Phase 9 étape 20d1, § 20a1 T3)
    # ------------------------------------------------------------------

    _render_progress_factory = RenderProgressDialog            # remplacé en test

    def _stop_playback_for_render(self):
        """Lecture en cours arrêtée avant le rendu, position gardée (comme
        Espace) : le dialogue bloquant ne laisse pas l'arrêter."""
        if self._player.playing:
            self._player.pause_pattern()
            self._router.stop_all_synth_voices()

    def _run_render_job(self, action, work, discard=None):
        """Travail work(progress, cancelled) dans un fil, sous le dialogue
        d'avancement bloquant. Retourne son résultat, ou None : annulé
        (« action annulé ») ou en erreur (« action : erreur de rendu »),
        avec bip ; le focus est rendu ensuite (lecteur d'écran)."""
        self._stop_playback_for_render()
        job = RenderJob(work, discard=discard)
        dlg = self._render_progress_factory(self, action, job)
        try:
            dlg.ShowModal()
        finally:
            dlg.Destroy()
        job.wait()                                 # le dialogue attend déjà la fin
        reader_refocus = getattr(self, "_reader_refocus", None)

        def refocus():
            if reader_refocus:
                reader_refocus(self, getattr(self, "_render_focus_before", None))
        if job.state == DONE:
            refocus()
            return job.result
        self._alert_beep()
        if job.state == FAILED:
            self._show_status(f"{action} : erreur de rendu ({job.error})")
        else:
            self._show_status(f"{action} annulé")
        refocus()
        return None

    # ------------------------------------------------------------------
    # Zone de temps (Phase 9 étape 20f1, § 20a1 T4)
    # ------------------------------------------------------------------

    def _render_zone(self):
        """Zone entre les limiteurs, (gauche, droit) en pas (droit compris
        en interne, exclu pour l'utilisateur : 4d1), ou None : aucun
        limiteur, zone vide, ou tout le pattern. Limiteur absent : début /
        fin du pattern, comme Alt+Fin."""
        te = self._track_editor
        if te._lim_left is None and te._lim_right is None:
            return None
        pat = self._player._pattern
        total = pat._num_bars * pat._num_steps
        left = te._lim_left if te._lim_left is not None else 0
        right = te._lim_right if te._lim_right is not None else total - 1
        if left > right or (left <= 0 and right >= total - 1):
            return None
        return (left, right)

    def _zone_text(self, zone):
        """« de 2:1:1 à 4:1:1 » (droit exclu), précédé d'une espace ; vide
        sans zone."""
        if zone is None:
            return ""
        return f" de {self._lim_bbt(zone[0])} à {self._lim_end_bbt(zone[1])}"

    def _render_tracks(self, tracks, pre_fader, mono, what, action, zone=None):
        """Rend chaque piste dans un nouveau fichier (G5-G8), en tâche de
        fond, de la zone seule si zone (20f1) : ({piste: (chemin relatif,
        longueur)}, {piste: raison}), ou
        None si annulé ou en erreur (annoncé, fichiers supprimés) ;
        laissées : sortie MIDI externe (G4), rendu silencieux, écriture
        impossible."""
        p = self._player
        sr = self._audio_driver.samplerate
        left = {t: "sortie MIDI externe" for t in tracks if self._router._track_midi_outs[t]}
        todo = [t for t in tracks if t not in left]
        if not todo:
            return {}, left
        # tout ce que lit le fil est pris ici, dans le fil de l'UI
        pattern, tempo_map, router, vm = p._pattern, p.tempo_map(), self._router, p.voice_manager
        project, pat_idx, audio_dir = self._project_path, self._cur_pattern_idx, self._audio_dir
        window = None if zone is None else audio_export.selection_window(*zone)

        def work(progress, cancelled):
            done, more, written = {}, {}, []
            n = len(todo)
            try:
                for k, t in enumerate(todo):
                    res = audio_export.render_track(
                        pattern, tempo_map, router, vm, t, pre_fader=pre_fader, mono=mono,
                        samplerate=sr, progress=lambda f, k=k: progress((k + f) / n),
                        cancelled=cancelled, window=window)
                    if cancelled():
                        raise audio_export.RenderCancelled()
                    if audio_export.is_silent(res):
                        more[t] = "vide"
                        continue
                    path, rel = audio_takes.next_take(project, pat_idx, t, audio_dir, what=what)
                    try:
                        audio_takes.write_take(path, res.data, sr,
                                               subtype=audio_takes.FLOAT_SUBTYPE)
                    except (OSError, RuntimeError):
                        more[t] = "écriture impossible"
                        continue
                    written.append(path)
                    done[t] = (rel, len(res.data))
                    progress((k + 1) / n)
            except BaseException:
                _remove_files(written)
                raise
            return done, more, written

        result = self._run_render_job(action, work, discard=lambda r: _remove_files(r[2]))
        if result is None:
            return None
        done, more, _written = result
        left.update(more)
        return done, left

    def _refuse_none_done(self, action, left):
        self._alert_beep()
        self._show_status(f"{action} : aucune piste — {_left_text(left)}" if left
                          else f"{action} : aucune piste")

    def _set_live_track(self, store, t):
        """Piste t du pattern joué et du routeur au niveau du store."""
        live = self._player._pattern
        with live._lock:
            tape = list(live._tape)
            tape[t] = list(store._tape[t])
            live._tape = tape
        self._router.set_track_values(t, store.track_values(t))

    @staticmethod
    def _clip_event(rel, length, at=0):
        """Clip du fichier rendu, au pas at (début de la zone, 20f1)."""
        return TapeEvent(ETYPE_AUDIO, payload=clip_payload(rel, 1.0, 0, length), time=at)

    # ------------------------------------------------------------------
    # Rendu en stems (G9)
    # ------------------------------------------------------------------

    def _render_stems(self, mono=False):
        """Rendu en pistes stems (post-fader) : une piste audio juste après
        chacune, « nom (rendu) », un clip au début du pattern ; originales
        mutées. Retourne les indices des nouvelles pistes ([] si refusé)."""
        action = f"Rendu en stems {_mode(mono)}"
        targets = self._freeze_targets(action)
        if not targets:
            return []
        count, top = self._router.num_tracks, self._cfg.max_tracks
        if count + len(targets) > top:
            room = max(0, top - count)
            self._alert_beep()
            self._show_status(
                f"{action} impossible : maximum {top} pistes, "
                + (f"{room} piste{'s' if room > 1 else ''} possible{'s' if room > 1 else ''}"
                   if room else "aucune piste possible"))
            return []
        zone = self._render_zone()                     # 20f1
        at_step, zone_txt = (zone[0] if zone else 0), self._zone_text(zone)
        rendered = self._render_tracks(targets, False, mono, audio_takes.RENDER, action, zone)
        if rendered is None:                           # annulé ou en erreur (20d1)
            return []
        done, left = rendered
        if not done:
            self._refuse_none_done(action, left)
            return []
        tracks = sorted(done)
        title = f"{action} {_of_tracks(tracks)}{zone_txt}"
        self._add_undo(title)                          # store = état joué (flush)
        store = self._pattern_list[self._cur_pattern_idx]
        names = {t: store._track_names[t] or f"Track_{t + 1:02d}" for t in tracks}
        for t in reversed(tracks):                     # du bas : indices du haut gardés
            at = t + 1
            store.insert_tracks(at, 1, "audio")
            self._router.insert_tracks(at, 1, "audio")
            self._player._pattern.insert_tracks(at, 1, "audio")
            clip = self._clip_event(*done[t], at=at_step)
            store._tape[at] = [clip]
            live = self._player._pattern
            with live._lock:
                live._tape[at] = [clip]
            store._track_names = list(store._track_names)
            store._track_names[at] = f"{names[t]} (rendu)"
            store._track_mutes = list(store._track_mutes)
            store._track_mutes[t] = True
            self._router.set_track_values(t, {"_track_mutes": True})
            self._shift_window_tracks(lambda u, at=at: u + 1 if u >= at else u, at,
                                      inserted=(at, 1))
        self._track_editor.clear_selection()
        new = [t + 1 + i for i, t in enumerate(tracks)]
        self._after_track_count_change(new[0])
        # annonce aux numéros d'après l'insertion (essai provisoire de 16f1 :
        # « piste 6 vide » désignait l'ancienne piste 6, devenue la 8)
        moved = lambda u: u + sum(1 for t in tracks if t < u)
        muted = [t + i for i, t in enumerate(tracks)]
        left = {moved(u): why for u, why in left.items()}
        msg = (f"{action}{zone_txt} : {tracks_text(new)} ; "
               f"originales mutées : {tracks_text(muted)}")
        self._show_status(msg + (f" ; laissées : {_left_text(left)}" if left else ""))
        return new

    # ------------------------------------------------------------------
    # Gel et dégel (G10, G12)
    # ------------------------------------------------------------------

    def _freeze_tracks(self, mono=False):
        """Gèle les pistes visées (pré-fader) : chacune devient une piste
        audio jouant le clip de son rendu, son contenu mis de côté. Retourne
        les pistes gelées ([] si refusé)."""
        action = f"Gel {_mode(mono)}"
        targets = self._freeze_targets(action)
        if not targets:
            return []
        left = {t: "déjà gelée" for t in self._frozen_tracks(targets)}
        todo = [t for t in targets if t not in left]
        rendered = self._render_tracks(todo, True, mono, audio_takes.FREEZE, action)
        if rendered is None:                           # annulé ou en erreur (20d1)
            return []
        done, more = rendered
        left.update(more)
        if not done:
            self._refuse_none_done(action, left)
            return []
        tracks = sorted(done)
        title = f"{action} {_of_tracks(tracks)}"
        self._add_undo(title)                          # store = état joué (flush)
        store = self._pattern_list[self._cur_pattern_idx]
        for t in tracks:
            store.freeze_track(t, self._clip_event(*done[t]))
            self._set_live_track(store, t)
        self._after_track_count_change(self._player._cur_track)
        self._show_status(title + (f" ; laissées : {_left_text(left)}" if left else ""))
        return tracks

    def _unfreeze_tracks(self):
        """Dégèle les pistes visées : leur contenu mis de côté revient ;
        volume, pan, Mute, Solo et nom restent ceux du moment ; le fichier du
        gel reste. Retourne les pistes dégelées ([] si refusé)."""
        action = "Dégel"
        targets = self._freeze_targets(action)
        if not targets:
            return []
        tracks = self._frozen_tracks(targets)
        others = [t for t in targets if t not in tracks]
        if not tracks:
            self._alert_beep()
            self._show_status(f"{action} : {tracks_text(others)} non "
                              f"gelée{'s' if len(others) > 1 else ''}")
            return []
        title = f"{action} {_of_tracks(tracks)}"
        self._add_undo(title)
        store = self._pattern_list[self._cur_pattern_idx]
        for t in tracks:
            store.unfreeze_track(t)
            self._set_live_track(store, t)
        self._after_track_count_change(self._player._cur_track)
        note = (f" ; {tracks_text(others)} non gelée{'s' if len(others) > 1 else ''}"
                if others else "")
        self._show_status(title + note)
        return tracks

    # ------------------------------------------------------------------
    # Rendu en une seule piste (Phase 9 étape 18d1, § 18a R1-R10)
    # ------------------------------------------------------------------

    _render_single_dialog_factory = RenderSingleTrackDialog     # remplacé en test

    def _track_title(self, t):
        """« Piste 5 - Voix » (nom F2), sinon « Piste 5 »."""
        name = self._track_name(t)
        return f"Piste {t + 1}" + (f" - {name}" if name else "")

    def _single_why_left(self, t):
        """Raison qui laisse la piste t hors du rendu, ou None : sortie MIDI
        externe, piste sans événement."""
        if self._router._track_midi_outs[t]:
            return "sortie MIDI externe"
        if not self._player._pattern._tape[t]:
            return "vide"
        return None

    def _single_destinations(self):
        """Pistes audio permises comme destination (R3) : ni MIDI, ni
        gelée ; le dialogue retire les sources."""
        kinds = self._router._track_kinds
        frozen = set(self._frozen_tracks(range(len(kinds))))
        return [t for t, k in enumerate(kinds) if k == "audio" and t not in frozen]

    def _render_single_track(self):
        """Piste > Rendu / Gel des pistes > Rendu en une seule piste… : les
        sources (sélection, sinon piste courante, changeables dans le
        dialogue) mélangées post-fader dans une piste audio existante, dont
        le contenu est remplacé, ou dans une nouvelle piste audio, juste
        après la dernière source ; originales mutées au choix ; un point
        d'Undo. Retourne l'indice de la piste de destination (None si refusé
        ou annulé)."""
        action = "Rendu en une seule piste"
        targets = self._freeze_targets(action)
        if not targets:
            return None
        left = {t: why for t in targets if (why := self._single_why_left(t))}
        chosen = [t for t in targets if t not in left]
        if not chosen:
            self._refuse_none_done(action, left)
            return None
        n = self._router.num_tracks
        tracks = [(t, self._track_title(t)) for t in range(n) if not self._single_why_left(t)]
        audio = [(t, self._track_title(t)) for t in self._single_destinations()]
        dlg = self._render_single_dialog_factory(self, tracks, chosen, audio)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                self._show_status(f"{action} annulé")
                return None
            sources = [t for t in dlg.get_sources() if 0 <= t < n]
            dest, mono, mute = dlg.get_destination(), dlg.get_mono(), dlg.get_mute()
        finally:
            dlg.Destroy()
        if not sources:
            self._refuse_none_done(action, left)
            return None
        left = {t: why for t, why in left.items() if t not in sources}
        new = dest is None or dest in sources or not 0 <= dest < n
        if new:
            count, top = self._router.num_tracks, self._cfg.max_tracks
            if count + 1 > top:
                self._alert_beep()
                self._show_status(f"{action} impossible : maximum {top} pistes, "
                                  "aucune piste possible")
                return None
            dest = sources[-1] + 1                     # juste après la dernière source
        live = self._player._pattern
        p = self._player
        sr = self._audio_driver.samplerate
        zone = self._render_zone()                     # 20f1
        window = None if zone is None else audio_export.selection_window(*zone)
        zone_txt = self._zone_text(zone)
        # tout ce que lit le fil est pris ici, dans le fil de l'UI (20d1)
        tempo_map, router, vm = p.tempo_map(), self._router, p.voice_manager
        project, pat_idx, audio_dir = self._project_path, self._cur_pattern_idx, self._audio_dir

        def work(progress, cancelled):
            res = audio_export.render_tracks(live, tempo_map, router, vm, sources, mono=mono,
                                             samplerate=sr, progress=progress,
                                             cancelled=cancelled, window=window)
            if cancelled():
                raise audio_export.RenderCancelled()
            if audio_export.is_silent(res):
                return ("silent",)
            path, rel = audio_takes.next_take(project, pat_idx, dest, audio_dir,
                                              what=audio_takes.RENDER)
            try:
                audio_takes.write_take(path, res.data, sr, subtype=audio_takes.FLOAT_SUBTYPE)
            except (OSError, RuntimeError):
                _remove_files([path])
                return ("write",)
            return ("ok", rel, len(res.data), path)

        def discard(result):
            if result[0] == "ok":
                _remove_files([result[3]])

        result = self._run_render_job(action, work, discard=discard)
        if result is None:                             # annulé ou en erreur (20d1)
            return None
        if result[0] == "silent":
            self._alert_beep()
            self._show_status(f"{action} : rendu silencieux, rien de fait")
            return None
        if result[0] == "write":
            self._alert_beep()
            self._show_status(f"{action} : écriture du fichier impossible")
            return None
        _ok, rel, length, _path = result
        where = "une nouvelle piste" if new else f"la piste {dest + 1}"
        title = f"Rendu {_of_tracks(sources)}{zone_txt} dans {where}"
        self._add_undo(title)                          # store = état joué (flush)
        store = self._pattern_list[self._cur_pattern_idx]
        clip = self._clip_event(rel, length, at=zone[0] if zone else 0)
        if new:
            store.insert_tracks(dest, 1, "audio")
            self._router.insert_tracks(dest, 1, "audio")
            live.insert_tracks(dest, 1, "audio")
            names = list(store._track_names)
            if len(sources) == 1:
                t = sources[0]
                names[dest] = f"{store._track_names[t] or f'Track_{t + 1:02d}'} (rendu)"
            else:
                names[dest] = f"Rendu des pistes {', '.join(str(t + 1) for t in sources)}"
            store._track_names = names
            self._shift_window_tracks(lambda u: u + 1 if u >= dest else u, dest,
                                      inserted=(dest, 1))
        store._tape = [list(lst) for lst in store._tape]
        store._tape[dest] = [clip]                     # contenu remplacé (R8)
        with live._lock:
            tape = list(live._tape)
            tape[dest] = [clip]
            live._tape = tape
        if mute:
            store._track_mutes = list(store._track_mutes)
            for t in sources:
                store._track_mutes[t] = True
                self._router.set_track_values(t, {"_track_mutes": True})
        self._track_editor.clear_selection()
        self._after_track_count_change(dest)
        if new:                                        # numéros d'après l'insertion
            left = {u + 1 if u >= dest else u: why for u, why in left.items()}
        msg = f"Rendu {_of_tracks(sources)}{zone_txt} dans la piste {dest + 1}"
        if mute:
            msg += " ; originales mutées"
        self._show_status(msg + (f" ; laissées : {_left_text(left)}" if left else ""))
        return dest

    # ------------------------------------------------------------------
    # Enregistrer sous (G8)
    # ------------------------------------------------------------------

    def _repoint_frozen(self, mapping):
        """Clips mis de côté repointés sur leurs copies, dans le routeur
        aussi (il fait foi en direct et sera recopié dans le store)."""
        frozen = getattr(self._router, "_track_frozen", None)
        if isinstance(frozen, list):
            frozen[:] = [track_freeze.repointed(s, mapping) for s in frozen]
