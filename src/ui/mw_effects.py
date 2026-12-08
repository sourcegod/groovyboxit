#python3
"""
    File: src/ui/mw_effects.py
    Menu Effets de la fenêtre principale (Phase 9 étape 11d1, docs/DESIGN.md
    § Phase 9 étape 11a, E4 à E6) :
    - Effets > Audio > Amplifier, Simple Delay, Distortion, Chorus : ajoute
      l'effet à la fin de la chaîne de la piste courante (Undo) ;
    - Appliquer les effets (Phase 9 étape 12h1) : chaîne gravée dans les
      clips des pistes audio visées, puis retirée (Undo) ; Activer / retirer
      les effets : chaîne appliquée / retirée des pistes sélectionnées, sinon
      de la piste courante (Undo) ;
    - F9 : Bypass de la chaîne des mêmes pistes ; Ctrl+F9 : Bypass des
      effets, chacun de ceux de la chaîne (Phase 9 étape 12i3) ; annoncés,
      sauvegardés, sans Undo propre (réglages d'écoute) ;
    - Activer / retirer, Bypass de la chaîne et Bypass des effets : cases à
      cocher du menu, à l'état de la piste courante (12i3) ;
    - Ctrl+Shift+F : dialogue « Ajouter un effet… » (Phase 9 étape 11f1,
      E7) : chaque ajout ou suppression s'entend tout de suite ; Ok pose un
      point d'Undo par opération, dans l'ordre ; Annuler remet la chaîne ;
    - Ctrl+F : dialogue « Paramètres des Effets… » (Phase 9 étape 11h1,
      E8) : entendu tout de suite, un seul point d'Undo à l'Ok ; aussi
      ouvert par Paramètres… du dialogue d'ajout (une opération de plus).
    La chaîne de chaque piste vit dans le routeur (TrackRouter._track_effects,
    recopiée dans le pattern) ; depuis la Phase 9 étape 12d1, chaque piste a
    son bus au pilote, avec sa chaîne (tout ce que joue la piste y passe :
    clips, Kit, Wave, canal de banque, entrée monitorée) ;
    _sync_effects_chain les remet au niveau à chaque changement et à chaque
    rafraîchissement du monitoring.
    Date: Wed, 02/12/2026
    Author: Coolbrother
"""
import wx

import effects
import track_effects
from audio import audio_process, audio_takes
from pattern import ETYPE_AUDIO, TRACK_AUDIO, TapeEvent
from .mw_audio_process import clips_text
from .dialogs_effects import AddEffectDialog, EffectParamsDialog

MASTER = track_effects.MASTER
fx_name, fx_of = track_effects.fx_name, track_effects.fx_of


def tracks_text(tracks):
    """« piste 2 », « pistes 2, 3 » ; « Master » (Phase 9 étape 14f1)."""
    if list(tracks) == [MASTER]:
        return "Master"
    nums = ", ".join(str(t + 1) for t in tracks)
    return ("pistes " if len(tracks) > 1 else "piste ") + nums


class EffectsMixin:

    def _init_effects(self):
        self._fx_chains = {}            # piste → effects.Chain (posée sur son bus)
        self._fx_rate = None            # taux du pilote de ces chaînes
        self._fx_failed = {}            # piste → description refusée (annoncée une fois)

    @property
    def _fx_chain(self):
        """Chaîne de la piste courante (celle qu'on entend au monitoring)."""
        return self._fx_chains.get(self._player._cur_track)

    # ------------------------------------------------------------------
    # Données
    # ------------------------------------------------------------------

    def _fx_target(self):
        """Cible des effets : MASTER quand la ligne Master est choisie dans
        la liste des pistes (Phase 9 étape 14f1, § 14a M4), sinon la piste
        courante."""
        on_master = getattr(self, "_on_master_line", None)
        return MASTER if on_master is not None and on_master() else self._player._cur_track

    def _track_fx(self, t):
        """Description de la chaîne de la piste t, ou de la Master
        (lecture seule)."""
        if t == MASTER:
            return self._master_fx
        return self._router._track_effects[t]

    def _store_fx(self, t, fx):
        """Range la description de la piste t (ou de la Master), sans
        remise au niveau des chaînes."""
        if t == MASTER:
            self._master_fx = fx
        else:
            self._router._track_effects[t] = fx

    def _set_track_fx(self, t, fx):
        """Nouvelle description (jamais modifiée sur place : état de l'Undo
        intact) ; chaînes entendues remises au niveau."""
        self._store_fx(t, fx)
        self._sync_effects_chain()

    def _fx_target_tracks(self):
        """Pistes sélectionnées, sinon la courante ; [MASTER] sur la ligne
        Master (14f1)."""
        if self._fx_target() == MASTER:
            return [MASTER]
        return self._track_editor.get_effective_tracks(self._player._cur_track)

    def _fx_frozen_refused(self, action, tracks=None):
        """Piste gelée parmi les pistes visées (Phase 9 étape 16f1, § 16a
        G11) : bip, annonce, vrai ; sa chaîne est dans son rendu."""
        refused = getattr(self, "_frozen_refused", None)
        if refused is None:
            return False
        tracks = self._fx_target_tracks() if tracks is None else tracks
        return refused([t for t in tracks if t != MASTER], action)

    def _is_audio_track(self, t):
        kinds = self._router._track_kinds
        return 0 <= t < len(kinds) and kinds[t] == TRACK_AUDIO

    # ------------------------------------------------------------------
    # Bus des pistes (Phase 9 étape 12d1, § 12a B1, B2)
    # ------------------------------------------------------------------

    def _sync_effects_chain(self):
        """Bus et chaînes des pistes remis au niveau (_sync_effect_buses),
        étage de volume des bus (Pré / Post-Fader, Phase 9 étape 13d1), puis
        cases à cocher des menus (Phase 9 étape 12i3)."""
        self._sync_effect_buses()
        driver = getattr(self, "_audio_driver", None)
        sync_gains = getattr(self._router, "sync_bus_gains", None)
        if driver is not None and hasattr(driver, "set_bus") and sync_gains is not None:
            sync_gains(driver)                       # Pré / Post-Fader (13d1)
        refresh = getattr(self, "_refresh_master_line", None)
        if refresh is not None:                      # [Effets] / [Bypass] (14f1)
            refresh()
        if getattr(self, "_menu_items", None):
            from . import menu_bar
            menu_bar.refresh_checks(self)

    def _fx_menu_active(self):
        """Case « Activer / retirer les effets » : la piste courante a des
        effets et sa chaîne est appliquée (Phase 9 étape 12i4, essai de
        12i3 : cochée sur une piste sans effet, la chaîne vide étant active
        par défaut)."""
        fx = self._track_fx(self._fx_target())
        return bool(fx["effects"]) and bool(fx["active"])

    def _fx_menu_chain_bypass(self):
        """Case « Bypass de la chaîne » (F9)."""
        return bool(self._track_fx(self._fx_target())["bypass"])

    def _fx_menu_all_bypass(self):
        """Case « Bypass des effets » (Ctrl+F9) : la piste courante a des
        effets, tous en bypass."""
        fx = self._track_fx(self._fx_target())
        return bool(fx["effects"]) and all(e["bypass"] for e in fx["effects"])

    def _sync_effect_buses(self):
        """Un bus par piste au pilote, avec sa chaîne mise au niveau de sa
        description (une chaîne par piste, gardée tant que le taux du pilote
        ne change pas : mémoires et queues continuent) ; canaux des moteurs
        de banque vers le bus de la première piste qui les joue (B2).
        Appelée à chaque changement et à chaque rafraîchissement du
        monitoring (Undo, changement de piste ou de pattern). Description
        refusée (fichier abîmé) : chaîne vide, message une seule fois."""
        driver = getattr(self, "_audio_driver", None)
        if driver is None or not hasattr(driver, "set_bus"):
            return
        driver.live_bus = self._player._cur_track        # jeu en direct (pavé, contrôleur)
        rate = driver.samplerate
        if rate != self._fx_rate:
            self._fx_chains, self._fx_rate, self._fx_failed = {}, rate, {}
        buses = set(driver.bus_ids())
        for t, fx in enumerate(self._router._track_effects):
            chain = self._fx_chains.get(t)
            if chain is None and fx["effects"]:
                chain = self._fx_chains[t] = effects.Chain(rate, 2)
            if chain is not None and self._fx_failed.get(t) is not fx:
                try:
                    track_effects.sync_chain(chain, fx)
                    self._fx_failed.pop(t, None)
                except (ValueError, KeyError) as e:
                    chain.load([])
                    self._fx_failed[t] = fx
                    self._show_status(f"Effets de la piste {t + 1} : {e}")
            if t not in buses or driver.bus_chain(t) is not chain:
                driver.set_bus(t, chain=chain)
        # bus des pistes qui n'existent plus (pistes supprimées, pattern plus
        # court : Phase 9 étape 15d1, § 15a D11) ; ses voix vont au mix
        n = len(self._router._track_effects)
        if hasattr(driver, "remove_bus"):
            for b in [b for b in buses if isinstance(b, int) and b >= n]:
                driver.remove_bus(b)
                self._fx_chains.pop(b, None)
        self._sync_master_chain(driver, rate)           # chaîne Master (14f1)
        owner = getattr(self._router, "channel_owner", None)
        if owner is not None:
            for c in range(16):
                t = owner(c)
                if driver.channel_bus(c) != t:
                    driver.set_channel_bus(c, t)

    def _sync_master_chain(self, driver, rate):
        """Chaîne Master au pilote (Phase 9 étape 14f1, § 14a M1, M5) : une
        effects.Chain gardée tant que le taux ne change pas, posée tant que
        la Master a des effets ; sans effet : aucune (étage neutre, rien de
        plus à calculer). Description refusée : chaîne vide, annoncée une
        fois."""
        if not hasattr(driver, "set_master_chain"):
            return
        fx = getattr(self, "_master_fx", None)
        if fx is None:
            return
        chain = self._fx_chains.get(MASTER)
        if chain is None and fx["effects"]:
            chain = self._fx_chains[MASTER] = effects.Chain(rate, 2)
        if chain is not None and self._fx_failed.get(MASTER) is not fx:
            try:
                track_effects.sync_chain(chain, fx)
                self._fx_failed.pop(MASTER, None)
            except (ValueError, KeyError) as e:
                chain.load([])
                self._fx_failed[MASTER] = fx
                self._show_status(f"Effets du Master : {e}")
        want = chain if fx["effects"] else None
        if driver.master_chain is not want:
            driver.set_master_chain(want)

    def _shared_channel_note(self, t):
        """B2 : « Canal 3 partagé avec la piste 5 : … » pour une piste de
        banque dont le canal est joué par d'autres pistes ; "" sinon."""
        if t == MASTER:
            return ""
        router = self._router
        tracks_of = getattr(router, "channel_tracks", None)
        if tracks_of is None or not hasattr(router, "_track_cur_channels"):
            return ""
        c = router._track_cur_channels[t]
        tracks = tracks_of(c)
        if t not in tracks or len(tracks) < 2:
            return ""
        others = tracks_text([o for o in tracks if o != t])
        if tracks[0] == t:
            return (f"Canal {c + 1} partagé avec la {others} : la chaîne de cette piste "
                    f"s'applique à tout le canal")
        return (f"Canal {c + 1} partagé avec la {others} : c'est la chaîne de la piste "
                f"{tracks[0] + 1} qui s'applique, pas celle-ci")

    # ------------------------------------------------------------------
    # Menu Effets
    # ------------------------------------------------------------------

    def _menu_add_effect(self, name):
        """Effets > Audio > un effet : ajouté à la fin de la chaîne de la
        piste courante, avec Undo."""
        t = self._fx_target()
        label = effects.label_of(name)
        if self._fx_frozen_refused("Ajouter un effet", [t]):
            return
        self._add_undo(f"Effet ajouté : {label}, {fx_name(t)}")
        fx = track_effects.normalize(self._track_fx(t))
        fx["effects"].append(track_effects.new_effect(name))
        self._set_track_fx(t, fx)
        self._show_status(f"Effet ajouté : {label}, {fx_name(t)}")

    def _menu_toggle_effects(self):
        """Effets > Activer / retirer les effets : bascule appliquée / retirée
        de la chaîne des pistes visées (sur l'état de la piste courante), Undo
        (« Appliquer les effets » de 11d1, Phase 9 étape 12h1, B7). Depuis
        12i4 : seules les pistes qui ont des effets ; état pris sur la piste
        courante si elle en a, sinon sur la première ; aucune : bip, rien
        de changé."""
        if self._fx_frozen_refused("Activer / retirer les effets"):
            return
        targets = self._fx_target_tracks()
        tracks = [t for t in targets if self._track_fx(t)["effects"]]
        if not tracks:                       # rien à activer ni retirer (12i4)
            self._alert_beep()
            self._show_status(f"Activer / retirer les effets : aucun effet, "
                              f"{tracks_text(targets)}")
            return
        cur = self._fx_target()
        on = not (self._track_fx(cur)["active"] if cur in tracks
                  else self._track_fx(tracks[0])["active"])
        word = "activés" if on else "retirés"
        self._add_undo(f"Effets {word} : {tracks_text(tracks)}")
        for t in tracks:
            fx = track_effects.normalize(self._track_fx(t))
            fx["active"] = on
            self._store_fx(t, fx)
        self._sync_effects_chain()
        self._show_status(f"Effets {word} : {tracks_text(tracks)}")

    def _fx_heard_effects(self, t):
        """Vrai si la piste t a des effets qu'on entend (chaîne appliquée,
        sans Bypass, au moins un effet sans bypass propre)."""
        fx = self._track_fx(t)
        return track_effects.heard(fx) and any(not e["bypass"] for e in fx["effects"])

    def _menu_apply_effects(self):
        """Effets > Appliquer les effets (Phase 9 étape 12h1, B5, B6) : la
        chaîne des pistes audio visées gravée dans leurs clips, comme un
        Traitement — entre les limiteurs s'ils sont posés, nouveau fichier par
        clip, un seul point d'Undo —, puis retirée (pas d'effets entendus
        deux fois). Piste MIDI ou de synthé : à faire avec Geler les pistes.
        Retourne le nombre de clips."""
        title = "Appliquer les effets"
        if self._fx_target() == MASTER:                # pas de clips (14f1, M4)
            self._master_no_object()
            return 0
        if getattr(self, "_audio_rec", None) is not None:
            self._alert_beep()
            self._show_status(f"{title} : impossible pendant une prise audio")
            return 0
        if self._fx_frozen_refused(title):
            return 0
        tracks = [t for t in self._fx_target_tracks() if self._fx_heard_effects(t)]
        audio = [t for t in tracks if self._is_audio_track(t)]
        others = [t for t in tracks if t not in audio]
        if not audio:
            self._alert_beep()
            self._show_status(
                f"{title} : {tracks_text(others)} non audio — à faire avec Geler les pistes"
                if others else f"{title} : aucun effet entendu sur les pistes visées")
            return 0
        pat = self._player._pattern
        with pat._lock:
            clips = [c for t in audio for c in pat.audio_clips(t)]
        a, b = self._audio_process_range()
        jobs, missing = audio_process.clip_jobs(
            clips, self._player.tempo_map().secs,
            lambda rel: audio_takes.resolve(self._project_path, rel), a, b)
        if not jobs:
            self._alert_beep()
            self._show_status(f"{title} : aucun clip audio à traiter"
                              + (f" ({len(missing)} fichier(s) introuvable(s))" if missing else ""))
            return 0
        pidx = self._cur_pattern_idx

        def next_file(job):
            return audio_takes.next_take(self._project_path, pidx, job.track, self._audio_dir)
        try:
            done, count = audio_process.effects_changes(
                jobs, {t: self._track_fx(t) for t in audio}, next_file,
                self._audio_process_options().subtype)
        except (ValueError, RuntimeError, OSError) as e:
            self._alert_beep()
            self._show_status(f"ERREUR {title} : {e}")
            return 0
        done_tracks = sorted({j.track for j in jobs})
        self._add_undo(f"Effets appliqués aux clips : {tracks_text(done_tracks)}")
        with pat._lock:
            audio_process.apply_changes(
                pat._tape, done, lambda p, t: TapeEvent(ETYPE_AUDIO, payload=p, time=t))
        for t in done_tracks:                      # gravés : chaîne retirée (B5)
            fx = track_effects.normalize(self._track_fx(t))
            fx["active"] = False
            self._router._track_effects[t] = fx
        self._sync_effects_chain()
        self._player._wakeup.set()
        self._update_title()
        self._refresh_track_list()
        msg = (f"Effets appliqués : {clips_text(count)}, {tracks_text(done_tracks)} ; "
               + ("effets retirés des pistes" if len(done_tracks) > 1
                  else "effets retirés de la piste"))
        if others:
            msg += f" ; {tracks_text(others)} non audio : à faire avec Geler les pistes"
        if missing:
            msg += f" ; {len(missing)} fichier(s) introuvable(s)"
        self._show_status(msg)
        return count

    def _fx_menu_post_fader(self):
        """Case « Effets Pré-Fader » du menu Mixer (Phase 9 étape 13d1,
        renommée en 16b1, § 16a G1) : cochée si les effets de la piste
        courante viennent avant son volume — drapeau interne post_fader vrai
        (le volume vient après la chaîne), ce que Reaper appelle pré-fader.
        Ligne Master : cochée, sa chaîne est avant le volume global (M5)."""
        post = getattr(self._router, "post_fader", None)
        if self._fx_target() == MASTER:                # chaîne avant le volume (M5)
            return True
        return bool(post and post(self._player._cur_track))

    def _menu_toggle_post_fader(self):
        """Mixer > Effets Pré-Fader (Phase 9 étape 13d1, § 13a F3 ; mots de
        Reaper depuis 16b1, § 16a G1) : chaîne d'effets des pistes visées
        avant leur volume et leur pan (Pré-Fader, drapeau post_fader vrai)
        ou après (Post-Fader, drapeau faux), sur l'état de la piste
        courante ; avec Undo."""
        if self._fx_target() == MASTER:                # chaîne fixe (14f1, M5)
            self._master_no_object()
            return
        if self._fx_frozen_refused("Effets Pré-Fader"):   # volume par le bus (16e1)
            return
        tracks = self._fx_target_tracks()
        on = not self._fx_menu_post_fader()
        word = "Pré-Fader" if on else "Post-Fader"
        self._add_undo(f"Effets {word} : {tracks_text(tracks)}")
        for t in tracks:
            self._router.set_post_fader(t, on)
        self._sync_effects_chain()
        self._show_status(f"Effets {tracks_text(tracks)} : {word}")

    def _toggle_effects_bypass(self):
        """F9 : Bypass de la chaîne des pistes visées (sur l'état de la piste
        courante) ; projet modifié, pas de point d'Undo (E6)."""
        if self._fx_frozen_refused("Bypass de la chaîne"):
            return
        tracks = self._fx_target_tracks()
        on = not self._track_fx(self._fx_target())["bypass"]
        for t in tracks:
            fx = track_effects.normalize(self._track_fx(t))
            fx["bypass"] = on
            self._store_fx(t, fx)
        self._sync_effects_chain()
        self._mark_modified()
        state = "bypass" if on else "active"
        self._show_status(f"Chaîne {tracks_text(tracks)} : {state}")

    def _toggle_all_effects_bypass(self):
        """Ctrl+F9 : Bypass des effets (Phase 9 étape 12i3) — chacun des effets
        de la chaîne des pistes visées passe en bypass, ou tous redeviennent
        actifs s'ils l'étaient tous sur la piste courante ; Bypass de la
        chaîne inchangé. Projet modifié, pas de point d'Undo (comme F9).
        Aucun effet sur les pistes visées : bip."""
        if self._fx_frozen_refused("Bypass des effets"):
            return
        tracks = [t for t in self._fx_target_tracks() if self._track_fx(t)["effects"]]
        if not tracks:
            self._alert_beep()
            self._show_status(f"Bypass des effets : aucun effet, "
                              f"{tracks_text(self._fx_target_tracks())}")
            return
        on = not self._fx_menu_all_bypass()
        for t in tracks:
            fx = track_effects.normalize(self._track_fx(t))
            for e in fx["effects"]:
                e["bypass"] = on
            self._store_fx(t, fx)
        self._sync_effects_chain()
        self._mark_modified()
        state = "tous en bypass" if on else "tous actifs"
        self._show_status(f"Effets {tracks_text(tracks)} : {state}")

    _add_effect_dialog_class = AddEffectDialog       # remplacé en test

    def _add_effect_dialog(self):
        """Ctrl+Shift+F : dialogue « Ajouter un effet… » sur la piste
        courante (E7). Chaque changement est entendu tout de suite ; Ok :
        un point d'Undo par opération ; Annuler : chaîne de l'ouverture."""
        t = self._fx_target()
        if self._fx_frozen_refused("Ajouter un effet", [t]):
            return
        orig = track_effects.normalize(self._track_fx(t))
        mark = self._fx_actions_mark()
        dlg = self._add_effect_dialog_class(
            self, t, orig, apply=lambda fx: self._set_track_fx(t, fx),
            on_params=lambda i, fx: self._run_params_dialog(dlg, t, fx, i, orig))
        try:
            ok = dlg.ShowModal() == wx.ID_OK
            history = dlg.history()
        finally:
            dlg.Destroy()
        if not ok:
            self._fx_actions_revert(mark)           # actions d'un dialogue des paramètres
        if not ok or not history:
            self._set_track_fx(t, orig)
            self._show_status(f"Effets {fx_of(t)} : rien de changé")
            return
        self._commit_fx_history(t, orig, history)
        n = len(history)
        self._show_status(f"Effets {fx_of(t)} : {n} changement{'s' if n > 1 else ''}")

    def _commit_fx_history(self, t, orig, history):
        """Un point d'Undo par opération du dialogue, dans l'ordre : chaque
        point garde la chaîne d'avant son opération ; la dernière description
        reste en place."""
        before = orig
        for title, after in history:
            self._store_fx(t, before)
            self._add_undo(title)
            before = after
        self._set_track_fx(t, before)

    _params_dialog_class = EffectParamsDialog        # remplacé en test

    def _effect_params_dialog(self):
        """Ctrl+F : dialogue « Paramètres des Effets… » sur la piste courante
        (E8) : chaque changement est entendu tout de suite ; Ok : un seul
        point d'Undo ; Annuler : paramètres et bypass de l'ouverture."""
        t = self._fx_target()
        if self._fx_frozen_refused("Paramètres des effets", [t]):
            return
        orig = track_effects.normalize(self._track_fx(t))
        if not orig["effects"]:
            where = "le Master" if t == MASTER else fx_name(t).replace("piste", "la piste")
            self._show_status(f"Aucun effet sur {where} (Ctrl+Shift+F pour en ajouter)")
            return
        new = self._run_params_dialog(self, t, orig, 0, orig)
        if new is None:
            self._show_status(f"Paramètres des effets {fx_of(t)} : rien de changé")
            return
        self._commit_fx_history(t, orig, [(f"Paramètres des effets, {fx_name(t)}", new)])
        self._show_status(f"Paramètres des effets {fx_of(t)} : gardés")

    def _run_params_dialog(self, parent, t, fx, index, undo_fx):
        """Dialogue des paramètres sur fx, effet index : rend la description
        gardée par Ok si elle a changé, sinon None (fx rétabli, entendu).
        undo_fx : chaîne de la piste dans les points d'Undo que posent les
        actions du dialogue (boucle, Mute / Solo), pour qu'un Ctrl+Z ne
        ramène jamais des paramètres non gardés."""
        mark = self._fx_actions_mark()
        dlg = self._params_dialog_class(
            parent, t, fx, index, apply=lambda new: self._set_track_fx(t, new),
            actions=self._fx_dialog_actions(t, undo_fx),
            note=self._shared_channel_note(t))                 # canal partagé (12d1, B2)
        try:
            ok = dlg.ShowModal() == wx.ID_OK
            new = dlg.fx()
        finally:
            dlg.Destroy()
        if not ok:
            self._fx_actions_revert(mark)           # boucle, Mute / Solo, lecture
        if not ok or new == track_effects.normalize(fx):
            self._set_track_fx(t, fx)
            return None
        return new

    def _fx_actions_mark(self):
        """Repère pris à l'ouverture d'un dialogue d'effets ou de traitement :
        dernière entrée d'Undo (None sans historique). Le regroupement des
        Undo de mixage est coupé : une action du dialogue pose toujours sa
        propre entrée."""
        self._mix_undo_last = None
        undo = getattr(self, "_undo", None)
        return None if undo is None else (undo.last_entry(),)

    def _fx_actions_revert(self, mark):
        """Annuler d'un dialogue d'effets ou de traitement (essai de 11h1) :
        les actions faites dans le dialogue (boucle, Mute / Solo exclusifs,
        F5) sont défaites — leurs points d'Undo retirés, l'état d'avant la
        première rétabli — ; la lecture s'arrête si elle joue (avenant
        11h2, demande de l'utilisateur), même lancée avant le dialogue."""
        if getattr(self._player, "playing", False):
            self._play_toggle()
        if mark is None:
            return
        (top,) = mark
        oldest = None
        while self._undo.last_entry() is not None and self._undo.last_entry() is not top:
            oldest = self._undo.last_entry()
            self._undo.pop_last()
        if oldest is not None:
            self._restore_state(oldest.state)
            self._update_title()

    def _fx_dialog_actions(self, t, undo_fx):
        """Actions du dialogue des paramètres, comme dans la fenêtre :
        lecture / arrêt (Ctrl+P, F2), boucle (Ctrl+L), Mute / Solo exclusifs
        (F3 / F4), Mute et Solo réinitialisés (F5) ; chacune rend son
        message. Pendant l'action, la piste reprend undo_fx (points d'Undo
        sans les réglages en cours), puis les réglages en cours."""
        def run(fn, text):
            def action():
                live = self._track_fx(t)
                self._store_fx(t, undo_fx)
                try:
                    fn()
                finally:
                    self._store_fx(t, live)
                return text()
            return action
        p = self._player
        on = lambda flag: "activé" if flag else "désactivé"
        return {
            "play": run(lambda: self._play_toggle(), lambda: "Lecture" if p.playing else "Arrêt"),
            "loop": run(lambda: self._key_manager.toggle_loop(),
                        lambda: f"Boucle : {'On' if p._pattern._looping else 'Off'}"),
            "mute": run(lambda: self._toggle_exclusive("mute"),
                        lambda: f"Mute exclusif {on(self._exclusive == 'mute')}"),
            "solo": run(lambda: self._toggle_exclusive("solo"),
                        lambda: f"Solo exclusif {on(self._exclusive == 'solo')}"),
            "reset": run(lambda: self._reset_mute_solo(), lambda: "Mute et Solo des pistes réinitialisés"),
            "looping": lambda: p._pattern._looping,          # case Boucle (essai de 11h1)
        }
