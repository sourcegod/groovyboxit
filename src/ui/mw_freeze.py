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
      dégel ;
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
import wx

from audio import audio_export
from audio import audio_takes
from pattern import TapeEvent, ETYPE_AUDIO, clip_payload
import track_freeze
from ui.mw_effects import tracks_text


def _mode(mono):
    return "mono" if mono else "stéréo"


def _of_tracks(tracks):
    """« de la piste 3 » / « des pistes 2, 5 »."""
    nums = ", ".join(str(t + 1) for t in tracks)
    return f"de la piste {nums}" if len(tracks) == 1 else f"des pistes {nums}"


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

    def _frozen_refused(self, tracks, action):
        """Vrai (avec bip et annonce « action : piste 3 gelée ») si une des
        pistes est gelée : ce qui changerait son contenu est refusé."""
        frozen = self._frozen_tracks(tracks)
        if not frozen:
            return False
        self._alert_beep()
        self._show_status(f"{action} : {tracks_text(frozen)} "
                          f"gelée{'s' if len(frozen) > 1 else ''}")
        return True

    def _cur_track_frozen_refused(self, action):
        return self._frozen_refused([self._player._cur_track], action)

    # ------------------------------------------------------------------
    # Portée et rendu
    # ------------------------------------------------------------------

    def _freeze_targets(self, action):
        """Pistes visées (G3), ou None (refus annoncé) : ligne Master, ou
        enregistrement en cours."""
        on_master = getattr(self, "_on_master_line", None)
        if on_master is not None and on_master():
            self._master_no_object()
            return None
        if self._track_count_refused(action):
            return None
        n = self._router.num_tracks
        tracks = self._track_editor.get_effective_tracks(self._player._cur_track)
        return [t for t in tracks if 0 <= t < n]

    def _render_tracks(self, tracks, pre_fader, mono, what):
        """Rend chaque piste dans un nouveau fichier (G5-G8) : ({piste:
        (chemin relatif, longueur)}, {piste: raison}) ; laissées : sortie
        MIDI externe (G4), rendu silencieux, écriture impossible."""
        p = self._player
        sr = self._audio_driver.samplerate
        done, left = {}, {}
        with wx.BusyCursor():
            for t in tracks:
                if self._router._track_midi_outs[t]:
                    left[t] = "sortie MIDI externe"
                    continue
                res = audio_export.render_track(p._pattern, p.tempo_map(), self._router,
                                                p.voice_manager, t, pre_fader=pre_fader,
                                                mono=mono, samplerate=sr)
                if audio_export.is_silent(res):
                    left[t] = "vide"
                    continue
                path, rel = audio_takes.next_take(self._project_path, self._cur_pattern_idx,
                                                  t, self._audio_dir, what=what)
                try:
                    audio_takes.write_take(path, res.data, sr,
                                           subtype=audio_takes.FLOAT_SUBTYPE)
                except (OSError, RuntimeError):
                    left[t] = "écriture impossible"
                    continue
                done[t] = (rel, len(res.data))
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
    def _clip_event(rel, length):
        return TapeEvent(ETYPE_AUDIO, payload=clip_payload(rel, 1.0, 0, length), time=0)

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
        done, left = self._render_tracks(targets, False, mono, audio_takes.RENDER)
        if not done:
            self._refuse_none_done(action, left)
            return []
        tracks = sorted(done)
        title = f"{action} {_of_tracks(tracks)}"
        self._add_undo(title)                          # store = état joué (flush)
        store = self._pattern_list[self._cur_pattern_idx]
        names = {t: store._track_names[t] or f"Track_{t + 1:02d}" for t in tracks}
        for t in reversed(tracks):                     # du bas : indices du haut gardés
            at = t + 1
            store.insert_tracks(at, 1, "audio")
            self._router.insert_tracks(at, 1, "audio")
            self._player._pattern.insert_tracks(at, 1, "audio")
            clip = self._clip_event(*done[t])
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
        msg = f"{action} : {tracks_text(new)} ; originales mutées : {tracks_text(muted)}"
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
        done, more = self._render_tracks(todo, True, mono, audio_takes.FREEZE)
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
    # Enregistrer sous (G8)
    # ------------------------------------------------------------------

    def _repoint_frozen(self, mapping):
        """Clips mis de côté repointés sur leurs copies, dans le routeur
        aussi (il fait foi en direct et sera recopié dans le store)."""
        frozen = getattr(self._router, "_track_frozen", None)
        if isinstance(frozen, list):
            frozen[:] = [track_freeze.repointed(s, mapping) for s in frozen]
