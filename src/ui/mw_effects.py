#python3
"""
    File: src/ui/mw_effects.py
    Menu Effets de la fenêtre principale (Phase 9 étape 11d1, docs/DESIGN.md
    § Phase 9 étape 11a, E4 à E6) :
    - Effets > Audio > Amplifier, Simple Delay, Distortion, Chorus : ajoute
      l'effet à la fin de la chaîne de la piste courante (Undo) ;
    - Appliquer les effets : chaîne appliquée / retirée des pistes
      sélectionnées, sinon de la piste courante (Undo) ;
    - F9 : bypass des effets des mêmes pistes, annoncé, sauvegardé, sans
      Undo propre (réglage d'écoute) ;
    - Ctrl+Shift+F : dialogue « Ajouter un effet… » (Phase 9 étape 11f1,
      E7) : chaque ajout ou suppression s'entend tout de suite ; Ok pose un
      point d'Undo par opération, dans l'ordre ; Annuler remet la chaîne ;
    - Ctrl+F (Paramètres des Effets…) : dialogue de la Phase 9 étape 11h1.
    La chaîne de chaque piste vit dans le routeur (TrackRouter._track_effects,
    recopiée dans le pattern) ; celle de la piste monitorée est jouée par
    l'InputMonitor (E5) : _sync_effects_chain la remet au niveau à chaque
    changement et à chaque rafraîchissement du monitoring.
    Date: Wed, 02/12/2026
    Author: Coolbrother
"""
import wx

import effects
import track_effects
from pattern import TRACK_AUDIO
from .dialogs_effects import AddEffectDialog

ONLY_MONITOR = "entendu seulement sur l'entrée monitorée pour l'instant"


def tracks_text(tracks):
    """« piste 2 », « pistes 2, 3 »."""
    nums = ", ".join(str(t + 1) for t in tracks)
    return ("pistes " if len(tracks) > 1 else "piste ") + nums


class EffectsMixin:

    def _init_effects(self):
        self._fx_chain = None           # effects.Chain jouée par le monitoring
        self._fx_chain_key = None       # (piste, taux, monitoring) de cette chaîne

    # ------------------------------------------------------------------
    # Données
    # ------------------------------------------------------------------

    def _track_fx(self, t):
        """Description de la chaîne de la piste t (lecture seule)."""
        return self._router._track_effects[t]

    def _set_track_fx(self, t, fx):
        """Nouvelle description (jamais modifiée sur place : état de l'Undo
        intact) ; chaîne entendue remise au niveau."""
        self._router._track_effects[t] = fx
        self._sync_effects_chain()

    def _fx_target_tracks(self):
        """Pistes sélectionnées, sinon la courante."""
        return self._track_editor.get_effective_tracks(self._player._cur_track)

    def _is_audio_track(self, t):
        kinds = self._router._track_kinds
        return 0 <= t < len(kinds) and kinds[t] == TRACK_AUDIO

    # ------------------------------------------------------------------
    # Chaîne entendue (monitoring)
    # ------------------------------------------------------------------

    def _sync_effects_chain(self):
        """Chaîne de la piste monitorée posée sur l'InputMonitor et mise au
        niveau de sa description ; une autre piste ou un autre monitoring :
        chaîne neuve (mémoires vides, E5). Paramètres refusés (fichier
        abîmé) : chaîne vide, message."""
        mon = getattr(self, "_monitor", None)
        if mon is None:
            self._fx_chain = self._fx_chain_key = None
            return
        t = self._player._cur_track
        key = (t, mon.samplerate, id(mon))
        if key != self._fx_chain_key or self._fx_chain is None:
            self._fx_chain = effects.Chain(mon.samplerate, 2)
            self._fx_chain_key = key
        try:
            track_effects.sync_chain(self._fx_chain, self._track_fx(t))
        except (ValueError, KeyError) as e:
            self._fx_chain.load([])
            self._show_status(f"Effets de la piste {t + 1} : {e}")
        if mon.chain is not self._fx_chain:
            mon.set_chain(self._fx_chain)

    # ------------------------------------------------------------------
    # Menu Effets
    # ------------------------------------------------------------------

    def _menu_add_effect(self, name):
        """Effets > Audio > un effet : ajouté à la fin de la chaîne de la
        piste courante, avec Undo."""
        t = self._player._cur_track
        label = effects.label_of(name)
        self._add_undo(f"Effet ajouté : {label}, piste {t + 1}")
        fx = track_effects.normalize(self._track_fx(t))
        fx["effects"].append(track_effects.new_effect(name))
        self._set_track_fx(t, fx)
        msg = f"Effet ajouté : {label}, piste {t + 1}"
        if not self._is_audio_track(t):
            msg += " — " + ONLY_MONITOR
        self._show_status(msg)

    def _menu_apply_effects(self):
        """Effets > Appliquer les effets : bascule appliquée / retirée de la
        chaîne des pistes visées (sur l'état de la piste courante), Undo."""
        tracks = self._fx_target_tracks()
        on = not self._track_fx(self._player._cur_track)["active"]
        word = "appliqués" if on else "retirés"
        self._add_undo(f"Effets {word} : {tracks_text(tracks)}")
        for t in tracks:
            fx = track_effects.normalize(self._track_fx(t))
            fx["active"] = on
            self._router._track_effects[t] = fx
        self._sync_effects_chain()
        self._show_status(f"Effets {word} : {tracks_text(tracks)}")

    def _toggle_effects_bypass(self):
        """F9 : bypass des effets des pistes visées (sur l'état de la piste
        courante) ; projet modifié, pas de point d'Undo (E6)."""
        tracks = self._fx_target_tracks()
        on = not self._track_fx(self._player._cur_track)["bypass"]
        for t in tracks:
            fx = track_effects.normalize(self._track_fx(t))
            fx["bypass"] = on
            self._router._track_effects[t] = fx
        self._sync_effects_chain()
        self._mark_modified()
        state = "bypass" if on else "actifs"
        self._show_status(f"Effets {tracks_text(tracks)} : {state}")

    _add_effect_dialog_class = AddEffectDialog       # remplacé en test

    def _add_effect_dialog(self):
        """Ctrl+Shift+F : dialogue « Ajouter un effet… » sur la piste
        courante (E7). Chaque changement est entendu tout de suite ; Ok :
        un point d'Undo par opération ; Annuler : chaîne de l'ouverture."""
        t = self._player._cur_track
        orig = track_effects.normalize(self._track_fx(t))
        dlg = self._add_effect_dialog_class(
            self, t, orig, apply=lambda fx: self._set_track_fx(t, fx),
            on_params=lambda i: "Paramètres… : dialogue à venir (Paramètres des effets, Ctrl+F)")
        try:
            ok = dlg.ShowModal() == wx.ID_OK
            history = dlg.history()
        finally:
            dlg.Destroy()
        if not ok or not history:
            self._set_track_fx(t, orig)
            self._show_status(f"Effets de la piste {t + 1} : rien de changé")
            return
        self._commit_fx_history(t, orig, history)
        n = len(history)
        msg = f"Effets de la piste {t + 1} : {n} changement{'s' if n > 1 else ''}"
        if not self._is_audio_track(t) and self._track_fx(t)["effects"]:
            msg += " — " + ONLY_MONITOR.replace("entendu", "entendus")
        self._show_status(msg)

    def _commit_fx_history(self, t, orig, history):
        """Un point d'Undo par opération du dialogue, dans l'ordre : chaque
        point garde la chaîne d'avant son opération ; la dernière description
        reste en place."""
        before = orig
        for title, after in history:
            self._router._track_effects[t] = before
            self._add_undo(title)
            before = after
        self._set_track_fx(t, before)

    def _effect_params_dialog(self):
        """Ctrl+F : dialogue « Paramètres des Effets… » (Phase 9 étape 11h1)."""
        t = self._player._cur_track
        fx = self._track_fx(t)
        names = ", ".join(effects.label_of(e["name"]) if e["name"] in effects.names()
                          else e["name"] for e in fx["effects"]) or "aucun"
        self._show_status(f"Paramètres des Effets… : dialogue à venir ; "
                          f"effets de la piste {t + 1} : {names}")
