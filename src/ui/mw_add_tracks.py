#python3
"""
    File: src/ui/mw_add_tracks.py
    Ajout et suppression de pistes dans la fenêtre principale (Phase 9 étape
    15d1, docs/DESIGN.md § Phase 9 étape 15a, D3-D11) : dialogue « Ajout de
    pistes » (Ctrl+Shift+T, menu Piste), Suppr sur la liste des pistes,
    alertes au minimum et au maximum (préférence max_tracks), piste
    courante, un point d'Undo par opération, état de la fenêtre décalé avec
    les pistes (sélection, Mute / Solo d'avant le mode exclusif, monitoring
    F8, chaînes d'effets). Les données (pattern du store, pattern joué,
    routeur) sont décalées par leurs insert_tracks / remove_tracks (15b1).
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import wx

from .dialogs import AddTracksDialog

KIND_NAMES = {"midi": "MIDI", "audio": "audio"}


def removed_text(tracks):
    """« de la piste 4 » / « des pistes 2, 5 » (numéros à partir de 1)."""
    nums = ", ".join(str(t + 1) for t in tracks)
    return f"de la piste {nums}" if len(tracks) == 1 else f"des pistes {nums}"


def adding_text(n, kind):
    """« Ajout d'une piste MIDI » / « Ajout de 3 pistes audio » (titre de
    l'Undo et début des annonces, § 15a D9)."""
    name = KIND_NAMES.get(kind, kind)
    return f"Ajout d'une piste {name}" if n == 1 else f"Ajout de {n} pistes {name}"


class TrackCountMixin:
    """Mixin MainWindow : nombre de pistes du pattern courant."""

    _add_tracks_dialog_factory = AddTracksDialog      # remplacé en test

    def _init_track_count(self):
        self._add_tracks_kind_idx = 0                 # dernier choix du dialogue
        self._add_tracks_count    = 1

    # ------------------------------------------------------------------
    # Refus communs
    # ------------------------------------------------------------------

    def _track_count_refused(self, action, status=None):
        """Vrai (avec bip et annonce) pendant un enregistrement : la piste
        enregistrée ne doit pas changer de numéro ; status : ligne d'état
        d'une autre fenêtre (éditeur MIDI, 25b1)."""
        p = self._player
        if p.recording or p._count_in > 0 or getattr(self, "_audio_rec", None) is not None:
            self._alert_beep()
            (status or self._show_status)(f"{action} : impossible pendant l'enregistrement")
            return True
        return False

    # ------------------------------------------------------------------
    # Ajout (D3, D4, D5)
    # ------------------------------------------------------------------

    def _add_tracks_dialog(self):
        """Ctrl+Shift+T, Piste > Ajouter des pistes… : dialogue, puis ajout
        après la piste courante. Le dialogue garde ses derniers choix."""
        if self._track_count_refused("Ajout de pistes"):
            return
        dlg = self._add_tracks_dialog_factory(self, getattr(self, "_add_tracks_kind_idx", 0),
                                              getattr(self, "_add_tracks_count", 1))
        try:
            if dlg.ShowModal() != wx.ID_OK:
                self._show_status("Ajout de pistes annulé")
                return
            kind, n = dlg.get_kind(), dlg.get_count()
        finally:
            dlg.Destroy()
        self._add_tracks_kind_idx = AddTracksDialog.KINDS.index(kind)
        self._add_tracks_count = n
        self._add_tracks(n, kind)

    def _add_tracks(self, n, kind="midi"):
        """Insère n pistes de type kind après la piste courante ; la première
        ajoutée devient la piste courante (D4). Au-delà du maximum des
        Préférences : alerte, rien d'ajouté (D3). Retourne les indices
        ajoutés ([] si refusé)."""
        if self._track_count_refused("Ajout de pistes"):
            return []
        count, top = self._router.num_tracks, self._cfg.max_tracks
        if count + n > top:
            room = max(0, top - count)
            self._alert_beep()
            self._show_status(
                f"{adding_text(n, kind)} impossible : maximum {top} pistes, "
                + (f"{room} piste{'s' if room > 1 else ''} possible{'s' if room > 1 else ''}"
                   if room else "aucune piste possible"))
            return []
        at = min(self._player._cur_track + 1, count)
        title = adding_text(n, kind)
        self._add_undo(title)                          # store = état joué (flush)
        store = self._pattern_list[self._cur_pattern_idx]
        store.insert_tracks(at, n, kind)
        self._router.insert_tracks(at, n, kind)        # listes plus longues d'abord
        self._player._pattern.insert_tracks(at, n, kind)
        added = list(range(at, at + n))
        sel = self._track_editor._sel_tracks
        self._track_editor._sel_tracks = {t + n if t >= at else t for t in sel}
        self._shift_window_tracks(lambda t: t + n if t >= at else t, at, inserted=(at, n))
        self._after_track_count_change(at)
        first, last = added[0] + 1, added[-1] + 1
        where = f"piste {first}" if n == 1 else f"pistes {first} à {last}"
        self._show_status(f"{title} : {where}")
        return added

    # ------------------------------------------------------------------
    # Suppression (D6, D7, D8)
    # ------------------------------------------------------------------

    def _remove_tracks(self):
        """Suppr sur la liste des pistes, Piste > Supprimer les pistes :
        retire les pistes sélectionnées, ou la courante, sans confirmation
        (l'Undo suffit). Toutes, ou la dernière : alerte, rien de retiré
        (D7). Retourne les indices retirés ([] si refusé)."""
        on_master = getattr(self, "_on_master_line", None)
        if on_master is not None and on_master():
            self._master_no_object()
            return []
        if self._track_count_refused("Suppression de pistes"):
            return []
        count = self._router.num_tracks
        cur = self._player._cur_track
        gone = sorted(t for t in self._track_editor.get_effective_tracks(cur) if t < count)
        if len(gone) >= count:
            self._alert_beep()
            self._show_status("Impossible de supprimer la dernière piste" if count == 1
                              else "Impossible de supprimer toutes les pistes")
            return []
        title = f"Suppression {removed_text(gone)}"
        self._add_undo(title)
        store = self._pattern_list[self._cur_pattern_idx]
        store.remove_tracks(gone)
        self._player._pattern.remove_tracks(gone)      # tape plus courte d'abord
        self._router.remove_tracks(gone)
        drop = set(gone)
        kept = [t for t in range(count) if t not in drop]
        new_index = {t: i for i, t in enumerate(kept)}
        after = [t for t in kept if t > gone[-1]]
        target = after[0] if after else max(t for t in kept if t < gone[-1])
        self._player._cur_track = new_index[target]    # D8
        self._track_editor._sel_tracks = set()         # sélection vidée (D8)
        self._shift_window_tracks(new_index.get, gone[0], removed=gone)
        self._after_track_count_change(new_index[target])
        self._show_status(f"{title} — piste courante : {new_index[target] + 1}")
        return gone

    # ------------------------------------------------------------------
    # État de la fenêtre (D11)
    # ------------------------------------------------------------------

    def _shift_window_tracks(self, new_of, first, inserted=None, removed=None):
        """Décale l'état de la fenêtre indexé par piste : new_of(ancien
        indice) → nouvel indice ou None (piste retirée) ; first : première
        piste déplacée ou retirée."""
        saved = getattr(self, "_exclusive_saved", None)
        if saved is not None:                          # Mute / Solo d'avant le mode
            lists, drop = [], set(removed or ())
            for old in saved:
                if inserted is not None:
                    at, n = inserted
                    lists.append(list(old[:at]) + [False] * n + list(old[at:]))
                else:
                    lists.append([v for t, v in enumerate(old) if t not in drop])
            self._exclusive_saved = (lists[0], lists[1])
        if getattr(self, "_monitor", None) is not None:   # F8 : rouvert au top suivant
            self._monitor_close()
        self._monitor_failed = None
        for name in ("_fx_chains", "_fx_failed"):      # chaînes refaites (notes coupées)
            d = getattr(self, name, None)
            if isinstance(d, dict):
                for t in [t for t in d if isinstance(t, int) and t >= first]:
                    del d[t]

    def _after_track_count_change(self, cur):
        """Après un ajout ou une suppression : pattern à resérialiser, piste
        courante cur suivie (slot, grille, éditeur MIDI), mode exclusif
        réappliqué, liste des pistes refaite, bus et instruments à jour."""
        self._pattern_cache_dirty.add(self._cur_pattern_idx)
        self._player._cur_track = cur
        self._refresh_track_list()
        self._go_to_track(cur)                         # même piste : pas d'Undo exclusif
        if getattr(self, "_exclusive", None) is not None:
            self._apply_exclusive(cur)
        self._player._compute_offsets()
        self._router.chase(self._player._pattern._tape, self._player._current_offset())
        sync = getattr(self, "_sync_effects_chain", None)
        if sync is not None:
            sync()
        self._refresh_track_list()
