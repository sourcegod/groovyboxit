#python3
"""
    File: src/ui/mw_master.py
    Piste Master de la fenêtre principale (Phase 9 étape 14f1, docs/DESIGN.md
    § Phase 9 étape 14a, M1, M3, M4, M8 ; comme la piste Master de Reaper) :
    - Affichage > « Afficher la piste Master » (case à cocher, Ctrl+F8) :
      une ligne de plus après la dernière piste, quel que soit leur nombre
      (§ 14a2) : « Master - Volume 100 - Pan 0 », « [Effets] » si sa chaîne a
      des effets, « [Bypass] » si elle est contournée ;
    - la Master n'est pas une piste : elle ne joue rien ; volume et pan de
      sa ligne = volume et pan globaux ; sa chaîne d'effets passe avant eux
      (Mixer, étage Master de 14b1) ;
    - ligne Master choisie dans la liste : touches de volume, de pan et
      d'effets sur la Master ; touches propres aux pistes : bip, « Master :
      sans objet » ; la piste courante reste la dernière vraie piste (les
      pads et le contrôleur y jouent, M8) ;
    - une par projet : clé "master" du .gvp (avec le volume et le pan
      globaux) : "shown", "effects" ; chaîne Master dans l'Undo, affichage
      sans Undo (réglage d'écoute, projet modifié).
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import track_effects

MASTER = track_effects.MASTER


class MasterTrackMixin:

    def _init_master_track(self):
        self._master_shown = False
        self._master_fx    = track_effects.default()

    # ------------------------------------------------------------------
    # Ligne Master de la liste des pistes
    # ------------------------------------------------------------------

    def _master_index(self):
        """Ligne de la Master : après la dernière piste."""
        return self._router.num_tracks

    def _on_master_line(self):
        """Vrai si la ligne Master est affichée et choisie dans la liste."""
        return bool(getattr(self, "_master_shown", False)) and \
            self._track_list.GetSelection() == self._master_index()

    def _master_label(self):
        """« Master - Volume 100 - Pan 0 [Effets] [Bypass] »."""
        label = f"Master - Volume {self._player.volume} - Pan {self._player.pan}"
        fx = self._master_fx
        if fx["effects"]:
            label += " [Effets]"
        if fx["effects"] and not track_effects.heard(fx):
            label += " [Bypass]"
        return label

    def _refresh_master_line(self):
        """Libellé de la ligne Master remis à jour (volume, pan, effets)."""
        if getattr(self, "_master_shown", False) and \
                self._track_list.GetCount() > self._master_index():
            self._track_list.SetString(self._master_index(), self._master_label())

    def _master_menu_shown(self):
        """Case « Afficher la piste Master » du menu Affichage."""
        return bool(self._master_shown)

    def _toggle_master_shown(self):
        """Ctrl+F8 : affiche ou cache la ligne Master (M3) ; projet modifié,
        sans Undo. Cachée alors qu'elle était choisie : retour à la piste
        courante."""
        on_master = self._on_master_line()
        self._master_shown = not self._master_shown
        self._refresh_track_list()
        if on_master:
            from .gtk_listbox import select_with_cursor
            select_with_cursor(self._track_list, self._player._cur_track)
        self._mark_modified()
        if getattr(self, "_menu_items", None):
            from . import menu_bar
            menu_bar.refresh_checks(self)
        self._show_status("Piste Master " + ("affichée" if self._master_shown else "cachée"))

    def _go_to_master_line(self):
        """Arrivée sur la ligne Master : la piste courante ne change pas
        (M8) ; la barre d'état reprend la ligne."""
        self._show_status(self._master_label())

    def _master_no_object(self):
        """Touche propre aux pistes sur la ligne Master : bip et annonce."""
        self._alert_beep()
        self._show_status("Master : sans objet")

    # ------------------------------------------------------------------
    # Volume et pan de la ligne Master = volume et pan globaux (M4)
    # ------------------------------------------------------------------

    def _master_volume_step(self, delta):
        vol = self._set_master_volume_undo(self._player.volume + delta)
        self._show_status(f"Master: Volume {self.master_volume_text(vol)}")

    def _master_pan_step(self, delta):
        pan = self._set_master_pan_undo(self._player.pan + delta)
        self._show_status(f"Master: Pan {pan}")

    def _master_line_reset(self):
        """Shift+Retour arrière sur la ligne Master : volume 100, pan 0,
        une entrée d'Undo, rien si déjà là."""
        if (self._player.volume, self._player.pan) != (100, 0):
            self._add_mix_undo("Volume et pan Master : 100 / 0")
            self._apply_master(100, 0)
        self._show_status("Master: Volume 100, Pan 0 (centre)")

    # ------------------------------------------------------------------
    # Données : clé "master" du .gvp, état de l'Undo (M1)
    # ------------------------------------------------------------------

    def _master_track_dict(self):
        return {"shown": bool(self._master_shown),
                "effects": track_effects.normalize(self._master_fx)}

    def _apply_master_track(self, d, shown=True):
        """Chaîne Master (et, si shown, l'affichage) d'une clé "master" ;
        clés absentes (projet d'avant 14f1) : cachée, sans effet."""
        d = d if isinstance(d, dict) else {}
        self._master_fx = track_effects.normalize(d.get("effects"))
        if shown:
            self._master_shown = d.get("shown") is True
        self._sync_effects_chain()
