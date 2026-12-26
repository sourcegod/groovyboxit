import wx

from midi.midi_constants import CC_NAMES, GM_PATCH_NAMES
from ui.gtk_listbox import select_with_cursor


class BBTHelper:
    """Conversion step ↔ bar:beat:tick, partagée par les dialogs temporels."""

    def __init__(self, num_steps, steps_per_beat, total_steps):
        self._num_steps      = num_steps
        self._steps_per_beat = steps_per_beat
        self._total_steps    = total_steps

    def fmt(self, step):
        """step 0-based → 'bar:beat:tick' 1-based."""
        step = max(0, min(step, self._total_steps - 1))
        bar  = step // self._num_steps
        rem  = step % self._num_steps
        beat = rem // self._steps_per_beat
        tick = rem % self._steps_per_beat
        return f"{bar + 1}:{beat + 1}:{tick + 1}"

    def parse(self, s):
        """'bar:beat:tick' | 'bar:beat' | 'bar' → step 0-based, ou None si invalide."""
        parts = s.strip().split(":")
        try:
            if len(parts) >= 3:
                off = ((int(parts[0]) - 1) * self._num_steps
                       + (int(parts[1]) - 1) * self._steps_per_beat
                       + (int(parts[2]) - 1))
            elif len(parts) == 2:
                off = ((int(parts[0]) - 1) * self._num_steps
                       + (int(parts[1]) - 1) * self._steps_per_beat)
            else:
                off = (int(parts[0]) - 1) * self._num_steps
            return int(max(0, min(self._total_steps - 1, off)))
        except (ValueError, IndexError):
            return None


class GotoDialog(wx.Dialog):
    """Boîte de dialogue 'Aller à' — unité + SpinCtrl + TextCtrl (bar:beat:tick)."""

    UNITS = ["Mesures", "Battements", "Ticks", "Temps (s)"]

    def __init__(self, parent, step_idx, num_bars, num_beats, num_steps, step_duration,
                 tempo_map=None):
        super().__init__(parent, title="Aller à")
        self._tempo_map      = tempo_map      # secondes par la carte de tempo (19d1)
        self._num_bars       = num_bars
        self._num_beats      = num_beats
        self._num_steps      = num_steps
        self._step_duration  = step_duration
        self._steps_per_beat = max(1, num_steps // num_beats)
        self._total_steps    = num_bars * num_steps
        self._cur_unit       = 0
        self._cur_step       = max(0, int(step_idx))

        # Champ de saisie en premier (essai de Phase 9 étape 30d1) : taper la
        # position et Entrée, sans Tab ; libellé créé avant son champ (Orca)
        self._hint_label = wx.StaticText(self, label="bar:beat:tick :")
        self._text       = wx.TextCtrl(self, size=(110, -1), style=wx.TE_PROCESS_ENTER)

        unit_label = wx.StaticText(self, label="Unité :")
        self._unit_list = wx.ListBox(self, choices=self.UNITS, style=wx.LB_SINGLE)
        self._unit_list.SetSelection(0)

        spin_label     = wx.StaticText(self, label="Valeur :")
        self._spin     = wx.SpinCtrl(self, min=1, max=max(1, num_bars), size=(90, -1))

        ok_btn     = wx.Button(self, wx.ID_OK, "Ok")
        cancel_btn = wx.Button(self, wx.ID_CANCEL, "Annuler")
        ok_btn.SetDefault()
        btn_sizer = wx.StdDialogButtonSizer()
        btn_sizer.AddButton(ok_btn)
        btn_sizer.AddButton(cancel_btn)
        btn_sizer.Realize()

        spin_row = wx.BoxSizer(wx.HORIZONTAL)
        spin_row.Add(spin_label,  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        spin_row.Add(self._spin, 0)

        text_row = wx.BoxSizer(wx.HORIZONTAL)
        text_row.Add(self._hint_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        text_row.Add(self._text,       1, wx.EXPAND)

        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(text_row,         0, wx.EXPAND | wx.ALL, 6)
        vbox.Add(unit_label,       0, wx.ALL, 6)
        vbox.Add(self._unit_list,  1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(spin_row,         0, wx.ALL, 6)
        vbox.Add(btn_sizer,        0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(vbox)

        self._unit_list.Bind(wx.EVT_LISTBOX,        self._on_unit_change)
        self._unit_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.EndModal(wx.ID_OK))
        self._spin.Bind(wx.EVT_SPINCTRL,            self._on_spin_change)
        self._spin.Bind(wx.EVT_KEY_DOWN,            self._on_spin_key)
        self._text.Bind(wx.EVT_TEXT_ENTER,          self._on_text_enter)
        self.Bind(wx.EVT_BUTTON, self._on_ok, id=wx.ID_OK)

        self.Fit()
        # GTK réinitialise SpinCtrl au layout : reposer range + valeurs après Fit()
        self._refresh_unit(0)
        self._text.SetFocus()
        self._text.SelectAll()

    # ------------------------------------------------------------------
    # Helpers internes
    # ------------------------------------------------------------------

    def _secs(self, step):
        if self._tempo_map is not None:
            return self._tempo_map.secs(step)
        return step * self._step_duration

    def _steps(self, secs):
        if self._tempo_map is not None:
            return self._tempo_map.steps(secs)
        return secs / max(self._step_duration, 1e-9)

    def _step_to_spin(self, unit, step):
        """step (0-based) → valeur SpinCtrl pour l'unité."""
        if unit == 0:   return step // self._num_steps + 1
        elif unit == 1: return step // self._steps_per_beat + 1
        elif unit == 2: return step + 1
        else:           return int(self._secs(step))

    def _step_to_text(self, unit, step):
        """step (0-based) → chaîne affichée dans le TextCtrl."""
        step = max(0, step)
        bar  = step // self._num_steps
        rem  = step % self._num_steps
        beat = rem // self._steps_per_beat
        tick = rem % self._steps_per_beat
        if unit == 3:
            return f"{self._secs(step):.1f}"
        return f"{bar + 1}:{beat + 1}:{tick + 1}"

    def _spin_range(self, unit):
        # Pas de borne supérieure liée au pattern : l'utilisateur peut saisir
        # une mesure au-delà de la fin pour positionner le collage.
        if unit == 0:   return (1, 9999)
        elif unit == 1: return (1, 9999 * max(1, self._num_beats))
        elif unit == 2: return (1, 9999 * max(1, self._num_steps))
        else:           return (0, 99999)

    def _refresh_unit(self, unit):
        """Met à jour range SpinCtrl, sa valeur et le TextCtrl depuis _cur_step."""
        mn, mx = self._spin_range(unit)
        self._spin.SetRange(mn, mx)
        self._spin.SetValue(self._step_to_spin(unit, self._cur_step))
        self._text.ChangeValue(self._step_to_text(unit, self._cur_step))
        hint = "secondes :" if unit == 3 else "bar:beat:tick :"
        self._hint_label.SetLabel(hint)

    def _parse_text(self, unit, s):
        """Parse la saisie libre → step_idx (0-based) ou None si invalide."""
        s = s.strip()
        parts = s.split(":")
        try:
            if unit == 3:
                off = self._steps(float(s))
            elif len(parts) == 3:
                bar, beat, tick = int(parts[0]) - 1, int(parts[1]) - 1, int(parts[2]) - 1
                off = bar * self._num_steps + beat * self._steps_per_beat + tick
            elif len(parts) == 2:
                bar, beat = int(parts[0]) - 1, int(parts[1]) - 1
                off = bar * self._num_steps + beat * self._steps_per_beat
            else:
                val = int(s)
                off = self.to_offset(unit, val, self._num_bars, self._num_beats,
                                     self._num_steps, self._step_duration, self._tempo_map)
            return int(max(0, off))
        except (ValueError, IndexError):
            return None

    # ------------------------------------------------------------------
    # Handlers événements
    # ------------------------------------------------------------------

    def _on_unit_change(self, event):
        new_unit = self._unit_list.GetSelection()
        if new_unit == wx.NOT_FOUND or new_unit == self._cur_unit:
            return
        self._cur_unit = new_unit
        self._refresh_unit(new_unit)

    def _on_spin_change(self, event):
        val = self._spin.GetValue()
        off = self.to_offset(self._cur_unit, val, self._num_bars, self._num_beats,
                             self._num_steps, self._step_duration, self._tempo_map)
        self._cur_step = int(max(0, off))
        self._text.ChangeValue(self._step_to_text(self._cur_unit, self._cur_step))

    def _on_spin_key(self, event):
        """Flèche Bas → augmente, Flèche Haut → diminue : même sens que tous les
        champs (gtk_spin, Phase 9 étape 19e1, S7 : gardé)."""
        key = event.GetKeyCode()
        mn, mx = self._spin_range(self._cur_unit)
        val = self._spin.GetValue()
        if key == wx.WXK_DOWN:
            self._spin.SetValue(min(mx, val + 1))
            self._on_spin_change(None)
        elif key == wx.WXK_UP:
            self._spin.SetValue(max(mn, val - 1))
            self._on_spin_change(None)
        else:
            event.Skip()

    def _on_ok(self, event):
        """Ok : la saisie du champ compte, comme avec Entrée (le champ a le
        focus en premier depuis 30d1)."""
        self._on_text_enter(event)

    def _on_text_enter(self, event):
        step = self._parse_text(self._cur_unit, self._text.GetValue())
        if step is not None:
            self._cur_step = step
            mn, mx = self._spin_range(self._cur_unit)
            self._spin.SetValue(
                max(mn, min(mx, self._step_to_spin(self._cur_unit, step)))
            )
        self.EndModal(wx.ID_OK)

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------

    @staticmethod
    def to_offset(unit_idx, value, num_bars, num_beats, num_steps, step_duration,
                  tempo_map=None):
        """Convertit (unité, valeur) → offset flottant 0-based, sans borne
        supérieure ; secondes par la carte de tempo si fournie (19d1)."""
        steps_per_beat = max(1, num_steps // num_beats)
        if unit_idx == 0:    off = (value - 1) * num_steps
        elif unit_idx == 1:  off = (value - 1) * steps_per_beat
        elif unit_idx == 2:  off = value - 1
        elif tempo_map is not None:
            off = tempo_map.steps(value)
        else:                off = value / max(step_duration, 1e-9)
        return float(max(0, off))

    def get_offset(self):
        """Retourne l'offset courant en pas (float, 0-based)."""
        return float(self._cur_step)


class TrackSelectDialog(wx.Dialog):
    """Sélection de pistes (checkboxes) + plage temporelle (bar:beat:tick)."""

    def __init__(self, parent, num_tracks, sel_tracks, track_labels,
                 num_bars, num_beats, num_steps, cur_step,
                 lim_left=None, lim_right=None):
        super().__init__(parent, title="Sélection de pistes")

        self._num_steps      = num_steps
        self._steps_per_beat = max(1, num_steps // num_beats)
        self._total_steps    = num_bars * num_steps
        self._bbt            = BBTHelper(num_steps, self._steps_per_beat, self._total_steps)
        # Fin de sélection = limiteur droit EXCLU (Phase 9 étape 4d1) : jusqu'à
        # la mesure qui suit la dernière
        self._bbt_end        = BBTHelper(num_steps, self._steps_per_beat, self._total_steps + 1)

        # --- Checkboxes pistes ---
        checks_box   = wx.StaticBox(self, label="Pistes")
        checks_sizer = wx.StaticBoxSizer(checks_box, wx.VERTICAL)
        self._checks = []
        for i in range(num_tracks):
            lbl = track_labels[i] if i < len(track_labels) else f"Track {i + 1:02d}"
            cb  = wx.CheckBox(self, label=lbl)
            cb.SetValue(i in sel_tracks)
            self._checks.append(cb)
            checks_sizer.Add(cb, 0, wx.LEFT | wx.TOP, 4)
        checks_sizer.AddSpacer(4)

        start_step = lim_left  if lim_left  is not None else cur_step
        end_step   = lim_right + 1 if lim_right is not None else self._total_steps   # 4d1

        # --- Champs BBT ---
        start_label = wx.StaticText(self, label="Début sélection :")
        self._start = wx.TextCtrl(self, size=(120, -1), style=wx.TE_PROCESS_ENTER)
        self._start.SetValue(self._bbt.fmt(start_step))

        end_label = wx.StaticText(self, label="Fin sélection :")
        self._end  = wx.TextCtrl(self, size=(120, -1), style=wx.TE_PROCESS_ENTER)
        self._end.SetValue(self._bbt_end.fmt(end_step))

        range_grid = wx.FlexGridSizer(rows=2, cols=2, vgap=6, hgap=8)
        range_grid.AddGrowableCol(1)
        range_grid.Add(start_label, 0, wx.ALIGN_CENTER_VERTICAL)
        range_grid.Add(self._start, 1, wx.EXPAND)
        range_grid.Add(end_label,   0, wx.ALIGN_CENTER_VERTICAL)
        range_grid.Add(self._end,   1, wx.EXPAND)

        # --- Boutons ---
        self._ok_btn     = wx.Button(self, wx.ID_OK, "Ok")
        self._cancel_btn = wx.Button(self, wx.ID_CANCEL, "Annuler")
        self._ok_btn.SetDefault()
        btn_sizer = wx.StdDialogButtonSizer()
        btn_sizer.AddButton(self._ok_btn)
        btn_sizer.AddButton(self._cancel_btn)
        btn_sizer.Realize()

        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(checks_sizer, 0, wx.EXPAND | wx.ALL, 8)
        vbox.Add(range_grid,   0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        vbox.Add(btn_sizer,    0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(vbox)
        self.Fit()

        # Ordre Tab manuel (même technique que MainWindow._tab_order)
        self._tab_order = self._checks + [self._start, self._end,
                                          self._ok_btn, self._cancel_btn]

        self._start.Bind(wx.EVT_TEXT_ENTER, lambda e: self.EndModal(wx.ID_OK))
        self._end.Bind(wx.EVT_TEXT_ENTER,   lambda e: self.EndModal(wx.ID_OK))
        self.Bind(wx.EVT_CHAR_HOOK, self._on_key)

        if self._checks:
            self._checks[0].SetFocus()

    # ------------------------------------------------------------------
    # Compatibilité tests (délèguent à BBTHelper)
    # ------------------------------------------------------------------

    def _fmt_bbt(self, step):
        return self._bbt.fmt(step)

    def _parse_bbt(self, s):
        return self._bbt.parse(s)

    # ------------------------------------------------------------------
    # Événements
    # ------------------------------------------------------------------

    def _on_key(self, event):
        key   = event.GetKeyCode()
        shift = event.ShiftDown()
        if key == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_CANCEL)
            return
        if key == wx.WXK_TAB:
            focused = wx.Window.FindFocus()
            order   = self._tab_order
            if focused in order:
                idx    = order.index(focused)
                target = order[idx - 1] if shift else order[(idx + 1) % len(order)]
            else:
                target = order[-1] if shift else order[0]
            wx.CallAfter(target.SetFocus)
            return
        event.Skip()

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------

    def get_sel_tracks(self):
        """Ensemble des indices de pistes cochées (0-based)."""
        return {i for i, cb in enumerate(self._checks) if cb.GetValue()}

    def get_start_step(self):
        """Step de début (0-based) ; 0 si saisie invalide."""
        v = self._bbt.parse(self._start.GetValue())
        return v if v is not None else 0

    def get_end_step(self):
        """Pas de fin EXCLU (4d1) ; la fin du pattern si saisie invalide."""
        v = self._bbt_end.parse(self._end.GetValue())
        return v if v is not None else self._total_steps


# ---------------------------------------------------------------------------

_LOOP_SOURCES = [
    "Position courante",
    "Début du pattern",
    "Fin du pattern",
    "Limiteur gauche",
    "Limiteur droit",
    "Personnalisé",
]
_SRC_CUR    = 0
_SRC_START  = 1
_SRC_END    = 2
_SRC_LIM_L  = 3
_SRC_LIM_R  = 4
_SRC_CUSTOM = 5


class LoopSelectDialog(wx.Dialog):
    """Définit la fenêtre de boucle du pattern (_loop_start/_loop_end/_loop_count).
    Base aussi du dialogue des limiteurs (LimiterSelectDialog, Phase 9 étape
    3g4) : titre, panneaux et sources en attributs de classe, valeurs de
    départ et options de boucle selon le dialogue."""

    TITLE        = "Points de boucle"
    PANELS       = ("Début de boucle", "Fin de boucle")
    LOOP_OPTIONS = True            # « Boucle Active » et « Répétitions »
    # Fin EXCLUE, comme dans Sonar (Phase 9 étape 4b1, § 4a B3) : quatre
    # mesures vont de 1:1:1 à 5:1:1 ; « Fin du pattern » = la mesure suivante
    END_EXCLUSIVE = True

    def __init__(self, parent,
                 num_bars, num_beats, num_steps,
                 cur_step, loop_start, loop_end, loop_count,
                 looping=True, lim_left=None, lim_right=None,
                 on_play_toggle=None):
        total = num_bars * num_steps
        # Sources (indices _SRC_*) : les limiteurs servent de repères ; la fin
        # (exclue) a les siennes : fin du pattern = total, limiteur droit + 1
        self._sources = list(zip(_LOOP_SOURCES, [
            None, 0, total - 1,
            lim_left if lim_left is not None else 0,
            min(lim_right + 1, total - 1) if lim_right is not None else total - 1,  # 4d1
            None]))
        self._end_sources = list(zip(_LOOP_SOURCES, [
            None, 0, total,
            lim_left if lim_left is not None else 0,
            lim_right + 1 if lim_right is not None else total, None]))
        self._lim_left, self._lim_right = lim_left, lim_right
        self._build(parent, num_bars, num_beats, num_steps, cur_step,
                    loop_start if loop_start is not None else 0,
                    loop_end if loop_end is not None else total,
                    loop_count, looping, on_play_toggle)

    def _build(self, parent, num_bars, num_beats, num_steps, cur_step,
               start_val, end_val, loop_count, looping, on_play_toggle):
        super().__init__(parent, title=self.TITLE)
        self._on_play_toggle = on_play_toggle

        self._num_steps      = num_steps
        self._steps_per_beat = max(1, num_steps // num_beats)
        self._total_steps    = num_bars * num_steps
        self._cur_step       = max(0, min(cur_step, self._total_steps - 1))
        if getattr(self, "_end_sources", None) is None:
            self._end_sources = list(self._sources)
        for sources in (self._sources, self._end_sources):
            sources[_SRC_CUR] = (sources[_SRC_CUR][0], self._cur_step)
        self._updating       = False   # évite les boucles de MAJ ListBox ↔ TextCtrl
        self._bbt            = BBTHelper(num_steps, self._steps_per_beat, self._total_steps)
        # champ Fin : jusqu'à la position après le dernier pas si elle est exclue
        self._bbt_end        = BBTHelper(num_steps, self._steps_per_beat,
                                         self._total_steps + (1 if self.END_EXCLUSIVE else 0))
        labels = [label for label, _step in self._sources]

        # --- Fenêtre Début ---
        start_box    = wx.StaticBox(self, label=self.PANELS[0])
        start_sizer  = wx.StaticBoxSizer(start_box, wx.VERTICAL)
        self._start_list = wx.ListBox(self, choices=labels, style=wx.LB_SINGLE,
                                      size=(-1, 110))
        start_label = wx.StaticText(self, label="Position (bar:beat:tick) :")
        self._start_ctrl = wx.TextCtrl(self, size=(140, -1), style=wx.TE_PROCESS_ENTER)
        start_sizer.Add(self._start_list,  1, wx.EXPAND | wx.ALL, 4)
        start_sizer.Add(start_label,       0, wx.LEFT | wx.RIGHT, 4)
        start_sizer.Add(self._start_ctrl,  0, wx.EXPAND | wx.ALL, 4)

        # --- Fenêtre Fin ---
        end_box   = wx.StaticBox(self, label=self.PANELS[1])
        end_sizer = wx.StaticBoxSizer(end_box, wx.VERTICAL)
        self._end_list = wx.ListBox(self, choices=labels, style=wx.LB_SINGLE,
                                    size=(-1, 110))
        end_label = wx.StaticText(self, label="Position (bar:beat:tick) :")
        self._end_ctrl = wx.TextCtrl(self, size=(140, -1), style=wx.TE_PROCESS_ENTER)
        end_sizer.Add(self._end_list,  1, wx.EXPAND | wx.ALL, 4)
        end_sizer.Add(end_label,       0, wx.LEFT | wx.RIGHT, 4)
        end_sizer.Add(self._end_ctrl,  0, wx.EXPAND | wx.ALL, 4)

        panels = wx.BoxSizer(wx.HORIZONTAL)
        panels.Add(start_sizer, 1, wx.EXPAND | wx.ALL, 6)
        panels.Add(end_sizer,   1, wx.EXPAND | wx.ALL, 6)

        # --- Boucle Active ---
        self._looping_cb = wx.CheckBox(self, label="Boucle Active")
        self._looping_cb.SetValue(looping)

        # --- Répétitions ---
        rep_label   = wx.StaticText(self, label="Répétitions (0 = infini) :")
        self._rep_spin = wx.SpinCtrl(self, min=0, max=999, initial=loop_count)

        rep_row = wx.BoxSizer(wx.HORIZONTAL)
        rep_row.Add(rep_label,      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        rep_row.Add(self._rep_spin, 0)

        # --- Boutons ---
        self._ok_btn     = wx.Button(self, wx.ID_OK,     "Ok")
        self._cancel_btn = wx.Button(self, wx.ID_CANCEL, "Annuler")
        self._ok_btn.SetDefault()
        btn_sizer = wx.StdDialogButtonSizer()
        btn_sizer.AddButton(self._ok_btn)
        btn_sizer.AddButton(self._cancel_btn)
        btn_sizer.Realize()

        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(panels,           0, wx.EXPAND)
        vbox.Add(self._looping_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        vbox.Add(rep_row,          0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        vbox.Add(btn_sizer,        0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(vbox)
        if not self.LOOP_OPTIONS:                      # dialogue des limiteurs
            for w in (self._looping_cb, rep_label, self._rep_spin):
                w.Hide()
        self._ok_btn.Bind(wx.EVT_BUTTON, self._on_ok)

        # Initialiser les valeurs
        self._start_ctrl.SetValue(self._bbt.fmt(start_val))
        self._end_ctrl.SetValue(self._bbt_end.fmt(end_val))
        self._start_list.SetSelection(self._step_to_source(start_val))
        self._end_list.SetSelection(self._step_to_source(end_val, self._end_sources))

        self.Fit()
        # GTK réinitialise SpinCtrl au layout ; réappliquer après Fit()
        self._rep_spin.SetValue(loop_count)

        # Liaisons
        self._start_list.Bind(wx.EVT_LISTBOX, self._on_start_source)
        self._end_list.Bind(wx.EVT_LISTBOX,   self._on_end_source)
        self._start_ctrl.Bind(wx.EVT_TEXT_ENTER, self._on_start_text)
        self._end_ctrl.Bind(wx.EVT_TEXT_ENTER,   self._on_end_text)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_key)

        self._start_list.SetFocus()

    # ------------------------------------------------------------------
    # Compatibilité tests (délèguent à BBTHelper)
    # ------------------------------------------------------------------

    def _fmt_bbt(self, step):
        return self._bbt.fmt(step)

    def _parse_bbt(self, s):
        return self._bbt.parse(s)

    # ------------------------------------------------------------------
    # Helpers source ↔ step
    # ------------------------------------------------------------------

    def _fmt_end(self, step):
        return self._bbt_end.fmt(step)

    def _step_to_source(self, step, sources=None):
        """Trouve l'indice de la première source qui vaut step, ou _SRC_CUSTOM."""
        for i, (_label, value) in enumerate(self._sources if sources is None else sources):
            if value is not None and value == step:
                return i
        return _SRC_CUSTOM

    def _source_to_step(self, src_idx, sources=None):
        """Retourne la valeur de step pour une source, ou None si Personnalisé."""
        sources = self._sources if sources is None else sources
        if 0 <= src_idx < len(sources):
            return sources[src_idx][1]
        return None

    # ------------------------------------------------------------------
    # Événements
    # ------------------------------------------------------------------

    def _on_start_source(self, event):
        src = self._start_list.GetSelection()
        if src == wx.NOT_FOUND or src == _SRC_CUSTOM or self._updating:
            return
        step = self._source_to_step(src)
        if step is not None:
            self._updating = True
            self._start_ctrl.SetValue(self._bbt.fmt(step))
            self._updating = False

    def _on_end_source(self, event):
        src = self._end_list.GetSelection()
        if src == wx.NOT_FOUND or src == _SRC_CUSTOM or self._updating:
            return
        step = self._source_to_step(src, self._end_sources)
        if step is not None:
            self._updating = True
            self._end_ctrl.SetValue(self._bbt_end.fmt(step))
            self._updating = False

    def _on_start_text(self, event):
        if self._updating:
            return
        self._updating = True
        self._start_list.SetSelection(_SRC_CUSTOM)
        self._updating = False

    def _on_end_text(self, event):
        if self._updating:
            return
        self._updating = True
        self._end_list.SetSelection(_SRC_CUSTOM)
        self._updating = False

    def _on_key(self, event):
        key  = event.GetKeyCode()
        ctrl = event.ControlDown()
        if key == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_CANCEL)
            return
        if ctrl and key == ord('P'):
            if self._on_play_toggle:
                self._on_play_toggle()
            return
        if key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            focused = wx.Window.FindFocus()
            if focused in (self._start_ctrl, self._end_ctrl):
                self._on_start_text(None)
                self._on_end_text(None)
            if self._validate():
                self.EndModal(wx.ID_OK)
            return
        event.Skip()

    def _on_ok(self, event):
        if self._validate():
            self.EndModal(wx.ID_OK)

    def _validate(self):
        """Ok permis ? Boucle (fin exclue, 4b1) : la fin doit être après le
        début ; le dialogue des limiteurs refuse gauche > droite."""
        if not self.END_EXCLUSIVE or self.get_end_step() > self.get_start_step():
            return True
        self._refuse("La fin de boucle doit être après son début.")
        return False

    def _refuse(self, message):
        from .ui_beep import alert                 # bip d'alerte de l'appli (3g4)
        alert(self)
        wx.MessageBox(message, self.TITLE, wx.OK | wx.ICON_WARNING, self)

    def get_start_step(self):
        """Pas de début (base 0), début du pattern si le champ est invalide."""
        v = self._bbt.parse(self._start_ctrl.GetValue())
        return v if v is not None else 0

    def get_end_step(self):
        """Pas de fin (base 0 ; exclu pour la boucle), fin du pattern si le
        champ est invalide."""
        v = self._bbt_end.parse(self._end_ctrl.GetValue())
        end = self._total_steps if self.END_EXCLUSIVE else self._total_steps - 1
        return v if v is not None else end

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------

    def get_looping(self):
        return self._looping_cb.GetValue()

    def get_loop_start(self):
        """None si début du pattern, sinon step 0-based."""
        v = self._bbt.parse(self._start_ctrl.GetValue())
        step = v if v is not None else 0
        return None if step == 0 else step

    def get_loop_end(self):
        """None si fin du pattern, sinon le pas de fin EXCLU (4b1)."""
        step = self.get_end_step()
        return None if step >= self._total_steps else step

    def get_loop_count(self):
        return self._rep_spin.GetValue()


class LimiterSelectDialog(LoopSelectDialog):
    """Sélection des limiteurs (Ctrl+Shift+I, Phase 9 étape 3g4, § 3g2 L2) :
    le dialogue des Points de boucle généralisé — panneaux Limiteur gauche /
    droit, la boucle pour repères, sans Boucle Active ni Répétitions ; Ok
    refusé si le gauche est après le droit."""

    TITLE        = "Sélection des limiteurs"
    PANELS       = ("Limiteur gauche", "Limiteur droit")
    LOOP_OPTIONS = False
    END_EXCLUSIVE = True           # limiteur droit exclu (Phase 9 étape 4d1)
    SOURCES      = ["Position courante", "Début du pattern", "Fin du pattern",
                    "Début de boucle", "Fin de boucle", "Personnalisé"]

    def __init__(self, parent, num_bars, num_beats, num_steps, cur_step,
                 lim_left, lim_right, loop_start=None, loop_end=None,
                 on_play_toggle=None):
        total = num_bars * num_steps
        self._sources = list(zip(self.SOURCES, [
            None, 0, total - 1,
            loop_start if loop_start is not None else 0,
            loop_end if loop_end is not None else total - 1, None]))
        # limiteur droit exclu (4d1) : mêmes positions que la boucle
        self._end_sources = list(zip(self.SOURCES, [
            None, 0, total,
            loop_start if loop_start is not None else 0,
            loop_end if loop_end is not None else total, None]))
        self._lim_left, self._lim_right = lim_left, lim_right
        self._build(parent, num_bars, num_beats, num_steps, cur_step,
                    lim_left if lim_left is not None else 0,
                    lim_right + 1 if lim_right is not None else total,
                    0, False, on_play_toggle)

    def _validate(self):
        if self.get_start_step() < self.get_end_step():
            return True
        self._refuse("Le limiteur droit doit être après le limiteur gauche.")
        return False


# ---------------------------------------------------------------------------

_EVT_TYPE_LABELS = [
    "Tous les événements",
    "Notes",
    "Pitch Bend",
    "Mod Wheel (CC1)",
    "CC générique",
    "Program Change",
    "Tempo",
    "(à venir) Poly Aftertouch",
    "(à venir) Channel Pressure",
    "(à venir) SysEx/Meta",
]
_TYPE_ALL   = 0
_TYPE_NOTE  = 1
_TYPE_BEND  = 2
_TYPE_MOD   = 3
_TYPE_CC    = 4
_TYPE_PGM   = 5
_TYPE_TEMPO = 6     # lignes Tempo de la liste des événements (Phase 7 étape 19f1)
_TYPES_TO_COME = {7, 8, 9}
_TYPE_KEY = {_TYPE_ALL: "all", _TYPE_NOTE: "note", _TYPE_BEND: "bend", _TYPE_MOD: "mod",
             _TYPE_CC: "cc", _TYPE_PGM: "pgm", _TYPE_TEMPO: "tempo"}

# Canal et numéros de CC (Phase 9 étape 26b1, § 26a1 F1 et F2) : canaux
# affichés de 1 à 16 (données 0-15) ; « 7 Channel Volume », « 3 » sans nom
CHANNEL_LABELS = ["Tous les canaux"] + [f"Canal {c}" for c in range(1, 17)]
# « 7 - Channel Volume », comme les programmes (demande à l'essai de 26b4)
CC_NUMBER_LABELS = [f"{n} - {CC_NAMES[n]}" if n in CC_NAMES else str(n) for n in range(128)]
# programmes affichés avec leur numéro réel 0-127, « 0 - Acoustic Grand
# Piano » comme les propriétés de la piste (demande à l'essai de 26b2)
PROGRAM_LABELS = [f"{p} - {name}" for p, name in enumerate(GM_PATCH_NAMES)]


def _list_value(listbox, default):
    """Ligne choisie d'une liste de 0 à 127, default sans choix."""
    sel = listbox.GetSelection()
    return default if sel == wx.NOT_FOUND else sel


def _channel_value(listbox):
    """Canal 0-15 choisi, None pour « Tous les canaux » ou sans choix."""
    sel = listbox.GetSelection()
    return None if sel in (wx.NOT_FOUND, 0) else sel - 1


class EventFilterDialog(wx.Dialog):
    """Filtre/sélection des événements de l'éditeur MIDI par type, note, vélocité,
    pitch bend et position (Ctrl+Shift+F).

    Le filtre EST le mécanisme de sélection : les boutons non-fermants
    (Appliquer/Ajouter/Supprimer/Réinitialiser la sélection) invoquent
    `on_action(action, matched)` pendant que le dialog reste ouvert, plutôt
    que de passer par le code de retour de ShowModal().
    """

    def __init__(self, parent, events, num_bars, num_beats, num_steps,
                 lim_left=None, lim_right=None, view_mode=0, state=None,
                 on_action=None):
        super().__init__(parent, title="Filtre d'événements MIDI")
        self._events    = events
        self._view_mode = view_mode   # MidiEditorWindow.MODE_NOTES(0)/MODE_ALL(1)
        self._on_action = on_action

        self._num_steps      = num_steps
        self._steps_per_beat = max(1, num_steps // num_beats)
        self._total_steps    = num_bars * num_steps
        self._bbt             = BBTHelper(num_steps, self._steps_per_beat, self._total_steps)

        state = state or {}
        default_pos_from = lim_left  if lim_left  is not None else 0
        default_pos_to   = lim_right if lim_right is not None else self._total_steps - 1

        # --- StaticBox Type d'événement ---
        type_box   = wx.StaticBox(self, label="Type d'événement")
        type_sizer = wx.StaticBoxSizer(type_box, wx.VERTICAL)
        self._type_lb = wx.ListBox(self, choices=_EVT_TYPE_LABELS, style=wx.LB_SINGLE,
                                   size=(-1, 150))
        type_sizer.Add(self._type_lb, 1, wx.EXPAND | wx.ALL, 4)

        # --- StaticBox Canal (Phase 9 étape 26b1, § 26a1 F1) : tous les
        # types ; affiché de 1 à 16 comme les propriétés de la piste ---
        chan_box   = wx.StaticBox(self, label="Canal")
        chan_sizer = wx.StaticBoxSizer(chan_box, wx.VERTICAL)
        self._channel_lb = wx.ListBox(self, choices=CHANNEL_LABELS, style=wx.LB_SINGLE,
                                      size=(-1, 110))
        self._channel_lb.SetName("Canal")
        chan_sizer.Add(self._channel_lb, 1, wx.EXPAND | wx.ALL, 4)

        # --- StaticBox Notes ---
        notes_box   = wx.StaticBox(self, label="Notes")
        notes_sizer = wx.StaticBoxSizer(notes_box, wx.VERTICAL)
        from audio.synth_engine import note_label        # 60 = C4 (29f2, Z2)
        note_choices = [note_label(i) for i in range(128)]

        note_lo_label = wx.StaticText(self, label="Note Bas :")
        self._note_lo_lb = wx.ListBox(self, choices=note_choices, style=wx.LB_SINGLE,
                                      size=(-1, 110))
        note_hi_label = wx.StaticText(self, label="Note Haut :")
        self._note_hi_lb = wx.ListBox(self, choices=note_choices, style=wx.LB_SINGLE,
                                      size=(-1, 110))
        note_panels = wx.BoxSizer(wx.HORIZONTAL)
        note_lo_col = wx.BoxSizer(wx.VERTICAL)
        note_lo_col.Add(note_lo_label,     0, wx.BOTTOM, 2)
        note_lo_col.Add(self._note_lo_lb,  1, wx.EXPAND)
        note_hi_col = wx.BoxSizer(wx.VERTICAL)
        note_hi_col.Add(note_hi_label,     0, wx.BOTTOM, 2)
        note_hi_col.Add(self._note_hi_lb,  1, wx.EXPAND)
        note_panels.Add(note_lo_col, 1, wx.EXPAND | wx.RIGHT, 4)
        note_panels.Add(note_hi_col, 1, wx.EXPAND | wx.LEFT, 4)

        vel_lo_label = wx.StaticText(self, label="Vélocité Bas :")
        self._vel_lo_spin = wx.SpinCtrl(self, min=0, max=127, size=(70, -1))
        vel_hi_label = wx.StaticText(self, label="Vélocité Haute :")
        self._vel_hi_spin = wx.SpinCtrl(self, min=0, max=127, size=(70, -1))
        vel_row = wx.BoxSizer(wx.HORIZONTAL)
        vel_row.Add(vel_lo_label,      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        vel_row.Add(self._vel_lo_spin, 0, wx.RIGHT, 12)
        vel_row.Add(vel_hi_label,      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        vel_row.Add(self._vel_hi_spin, 0)

        notes_sizer.Add(note_panels, 0, wx.EXPAND | wx.ALL, 4)
        notes_sizer.Add(vel_row,     0, wx.ALL, 4)

        # --- StaticBox Pitch Bend ---
        bend_box   = wx.StaticBox(self, label="Pitch Bend")
        bend_sizer = wx.StaticBoxSizer(bend_box, wx.VERTICAL)
        pitch_lo_label = wx.StaticText(self, label="Pitch Bas :")
        self._pitch_lo_spin = wx.SpinCtrl(self, min=-8192, max=8191, size=(90, -1))
        pitch_hi_label = wx.StaticText(self, label="Pitch Haut :")
        self._pitch_hi_spin = wx.SpinCtrl(self, min=-8192, max=8191, size=(90, -1))
        pitch_row = wx.BoxSizer(wx.HORIZONTAL)
        pitch_row.Add(pitch_lo_label,      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        pitch_row.Add(self._pitch_lo_spin, 0, wx.RIGHT, 12)
        pitch_row.Add(pitch_hi_label,      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        pitch_row.Add(self._pitch_hi_spin, 0)
        bend_sizer.Add(pitch_row, 0, wx.ALL, 4)

        # --- StaticBox CC générique (Phase 7 étape 4k) ---
        cc_box   = wx.StaticBox(self, label="CC générique")
        cc_sizer = wx.StaticBoxSizer(cc_box, wx.VERTICAL)
        # numéros avec leurs noms (Phase 9 étape 26b1, § 26a1 F2), en listes
        # comme Note Bas / Haut
        cc_num_lo_label = wx.StaticText(self, label="Numéro CC Bas :")
        self._cc_num_lo_lb = wx.ListBox(self, choices=CC_NUMBER_LABELS, style=wx.LB_SINGLE,
                                        size=(-1, 110))
        cc_num_hi_label = wx.StaticText(self, label="Numéro CC Haut :")
        self._cc_num_hi_lb = wx.ListBox(self, choices=CC_NUMBER_LABELS, style=wx.LB_SINGLE,
                                        size=(-1, 110))
        cc_val_lo_label = wx.StaticText(self, label="Valeur Bas :")
        self._cc_val_lo_spin = wx.SpinCtrl(self, min=0, max=127, size=(70, -1))
        cc_val_hi_label = wx.StaticText(self, label="Valeur Haut :")
        self._cc_val_hi_spin = wx.SpinCtrl(self, min=0, max=127, size=(70, -1))
        # Noms accessibles : un SpinCtrl seul n'annonce que sa valeur, jamais
        # le StaticText voisin (cf. feedback_accessibility_spinctrl).
        self._cc_num_lo_lb.SetName("Numéro CC Bas")
        self._cc_num_hi_lb.SetName("Numéro CC Haut")
        self._cc_val_lo_spin.SetName("Valeur CC Bas")
        self._cc_val_hi_spin.SetName("Valeur CC Haut")
        cc_num_row = wx.BoxSizer(wx.HORIZONTAL)
        cc_lo_col = wx.BoxSizer(wx.VERTICAL)
        cc_lo_col.Add(cc_num_lo_label,     0, wx.BOTTOM, 2)
        cc_lo_col.Add(self._cc_num_lo_lb,  1, wx.EXPAND)
        cc_hi_col = wx.BoxSizer(wx.VERTICAL)
        cc_hi_col.Add(cc_num_hi_label,     0, wx.BOTTOM, 2)
        cc_hi_col.Add(self._cc_num_hi_lb,  1, wx.EXPAND)
        cc_num_row.Add(cc_lo_col, 1, wx.EXPAND | wx.RIGHT, 4)
        cc_num_row.Add(cc_hi_col, 1, wx.EXPAND | wx.LEFT, 4)
        cc_val_row = wx.BoxSizer(wx.HORIZONTAL)
        cc_val_row.Add(cc_val_lo_label,       0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        cc_val_row.Add(self._cc_val_lo_spin,  0, wx.RIGHT, 12)
        cc_val_row.Add(cc_val_hi_label,       0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        cc_val_row.Add(self._cc_val_hi_spin,  0)
        cc_sizer.Add(cc_num_row, 0, wx.EXPAND | wx.ALL, 4)
        cc_sizer.Add(cc_val_row, 0, wx.ALL, 4)

        # --- StaticBox Program Change (Phase 7 étape 4k) ---
        pgm_box   = wx.StaticBox(self, label="Program Change")
        pgm_sizer = wx.StaticBoxSizer(pgm_box, wx.VERTICAL)
        # programmes en listes de 0 à 127 avec leurs noms GM, comme les
        # propriétés de la piste (Phase 9 étape 26b1, demande à l'essai ;
        # numéro réel du Program Change, demande à l'essai de 26b2)
        pgm_lo_label = wx.StaticText(self, label="Program Bas :")
        self._pgm_lo_lb = wx.ListBox(self, choices=PROGRAM_LABELS, style=wx.LB_SINGLE,
                                     size=(-1, 110))
        pgm_hi_label = wx.StaticText(self, label="Program Haut :")
        self._pgm_hi_lb = wx.ListBox(self, choices=PROGRAM_LABELS, style=wx.LB_SINGLE,
                                     size=(-1, 110))
        self._pgm_lo_lb.SetName("Program Bas")
        self._pgm_hi_lb.SetName("Program Haut")
        pgm_row = wx.BoxSizer(wx.HORIZONTAL)
        pgm_lo_col = wx.BoxSizer(wx.VERTICAL)
        pgm_lo_col.Add(pgm_lo_label,     0, wx.BOTTOM, 2)
        pgm_lo_col.Add(self._pgm_lo_lb,  1, wx.EXPAND)
        pgm_hi_col = wx.BoxSizer(wx.VERTICAL)
        pgm_hi_col.Add(pgm_hi_label,     0, wx.BOTTOM, 2)
        pgm_hi_col.Add(self._pgm_hi_lb,  1, wx.EXPAND)
        pgm_row.Add(pgm_lo_col, 1, wx.EXPAND | wx.RIGHT, 4)
        pgm_row.Add(pgm_hi_col, 1, wx.EXPAND | wx.LEFT, 4)
        pgm_sizer.Add(pgm_row, 0, wx.EXPAND | wx.ALL, 4)

        # --- StaticBox Position de la sélection ---
        pos_box   = wx.StaticBox(self, label="Position de la sélection")
        pos_sizer = wx.StaticBoxSizer(pos_box, wx.VERTICAL)
        pos_from_label = wx.StaticText(self, label="De :")
        self._pos_from_ctrl = wx.TextCtrl(self, size=(120, -1), style=wx.TE_PROCESS_ENTER)
        pos_to_label = wx.StaticText(self, label="A :")
        self._pos_to_ctrl = wx.TextCtrl(self, size=(120, -1), style=wx.TE_PROCESS_ENTER)
        pos_grid = wx.FlexGridSizer(rows=2, cols=2, vgap=4, hgap=8)
        pos_grid.Add(pos_from_label,      0, wx.ALIGN_CENTER_VERTICAL)
        pos_grid.Add(self._pos_from_ctrl, 0)
        pos_grid.Add(pos_to_label,        0, wx.ALIGN_CENTER_VERTICAL)
        pos_grid.Add(self._pos_to_ctrl,   0)
        pos_sizer.Add(pos_grid, 0, wx.ALL, 4)

        # --- Checkboxes ---
        self._active_cb = wx.CheckBox(self, label="Afficher les évènements qui passent le filtre")
        self._invert_cb = wx.CheckBox(self, label="Inverser la sélection")

        # --- Barre de statut interne ---
        self._status_ctrl = wx.ListBox(self, choices=[""], style=wx.LB_SINGLE)

        # --- Boutons ---
        # ordre de GTK (Phase 9 étape 27b1) : Appliquer, Annuler, Ok
        self._apply_btn  = wx.Button(self, wx.ID_APPLY,  "Appliquer")
        self._cancel_btn = wx.Button(self, wx.ID_CANCEL, "Annuler")
        self._ok_btn     = wx.Button(self, wx.ID_OK,     "Ok")
        self._ok_btn.SetDefault()
        row1 = wx.BoxSizer(wx.HORIZONTAL)
        row1.Add(self._apply_btn,  0, wx.RIGHT, 6)
        row1.Add(self._cancel_btn, 0, wx.RIGHT, 6)
        row1.Add(self._ok_btn,     0)

        self._add_btn        = wx.Button(self, wx.ID_ANY, "Ajouter à la sélection")
        self._remove_btn     = wx.Button(self, wx.ID_ANY, "Supprimer de la sélection")
        self._reset_sel_btn  = wx.Button(self, wx.ID_ANY, "Réinitialiser la sélection")
        self._clear_btn      = wx.Button(self, wx.ID_ANY, "Effacer le filtre")
        row2 = wx.BoxSizer(wx.HORIZONTAL)
        row2.Add(self._add_btn,       0, wx.RIGHT, 6)
        row2.Add(self._remove_btn,    0, wx.RIGHT, 6)
        row2.Add(self._reset_sel_btn, 0, wx.RIGHT, 6)
        row2.Add(self._clear_btn,     0)

        # --- Assemblage ---
        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(type_sizer,      0, wx.EXPAND | wx.ALL, 6)
        vbox.Add(chan_sizer,      0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(notes_sizer,     0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(bend_sizer,      0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(cc_sizer,        0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(pgm_sizer,       0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(pos_sizer,       0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(self._active_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(self._invert_cb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(self._status_ctrl, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(row1, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(row2, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        self.SetSizer(vbox)

        # --- Valeurs initiales ---
        self._last_valid_type = _TYPE_ALL
        self._apply_state(state, default_pos_from, default_pos_to)

        self.Fit()
        # GTK réinitialise SpinCtrl au layout : reposer les valeurs après Fit()
        self._apply_spin_values(state, default_pos_from, default_pos_to)
        self._update_group_enabled()

        # --- Tab order manuel (bug GTK/StaticBoxSizer, cf. TrackSelectDialog) ---
        self._tab_order_full = [
            self._type_lb, self._channel_lb,
            self._note_lo_lb, self._note_hi_lb, self._vel_lo_spin, self._vel_hi_spin,
            self._pitch_lo_spin, self._pitch_hi_spin,
            self._cc_num_lo_lb, self._cc_num_hi_lb,
            self._cc_val_lo_spin, self._cc_val_hi_spin,
            self._pgm_lo_lb, self._pgm_hi_lb,
            self._pos_from_ctrl, self._pos_to_ctrl,
            self._active_cb, self._invert_cb,
            self._apply_btn, self._cancel_btn, self._ok_btn,
            self._add_btn, self._remove_btn, self._reset_sel_btn, self._clear_btn,
        ]

        # --- Liaisons ---
        self._type_lb.Bind(wx.EVT_LISTBOX, self._on_type_change)
        # curseur GTK posé à l'arrivée du focus (recette de § Avenant 24d4,
        # point 4) : Orca lit la ligne choisie, pas la première
        for lb in (self._channel_lb, self._cc_num_lo_lb, self._cc_num_hi_lb,
                   self._pgm_lo_lb, self._pgm_hi_lb):
            lb.Bind(wx.EVT_SET_FOCUS, self._show_list_cursor)
        self._ok_btn.Bind(wx.EVT_BUTTON,    self._on_ok)
        self._apply_btn.Bind(wx.EVT_BUTTON, self._on_apply)
        self._add_btn.Bind(wx.EVT_BUTTON,       self._on_add)
        self._remove_btn.Bind(wx.EVT_BUTTON,    self._on_remove)
        self._reset_sel_btn.Bind(wx.EVT_BUTTON, self._on_reset_sel)
        self._clear_btn.Bind(wx.EVT_BUTTON,     self._on_clear_filter)
        self._pos_from_ctrl.Bind(wx.EVT_TEXT_ENTER, lambda e: None)
        self._pos_to_ctrl.Bind(wx.EVT_TEXT_ENTER,   lambda e: None)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_key)

        self._type_lb.SetFocus()

    def _show_list_cursor(self, event):
        event.Skip()
        lb = event.GetEventObject()
        if lb.GetSelection() != wx.NOT_FOUND:
            select_with_cursor(lb, lb.GetSelection())

    # ------------------------------------------------------------------
    # Compatibilité tests (délèguent à BBTHelper)
    # ------------------------------------------------------------------

    def _fmt_bbt(self, step):
        return self._bbt.fmt(step)

    def _parse_bbt(self, s):
        return self._bbt.parse(s)

    # ------------------------------------------------------------------
    # État initial / Effacer le filtre
    # ------------------------------------------------------------------

    def _apply_state(self, state, default_pos_from, default_pos_to):
        """Positionne les widgets non-SpinCtrl depuis `state` (ou défauts permissifs)."""
        type_idx = {"all": _TYPE_ALL, "note": _TYPE_NOTE, "bend": _TYPE_BEND,
                    "mod": _TYPE_MOD, "cc": _TYPE_CC, "pgm": _TYPE_PGM,
                    "tempo": _TYPE_TEMPO}.get(state.get("etype_filter", "all"), _TYPE_ALL)
        self._type_lb.SetSelection(type_idx)
        self._last_valid_type = type_idx

        self._active_cb.SetValue(state.get("active", True))
        self._invert_cb.SetValue(state.get("invert", False))
        channel = state.get("channel")
        self._channel_lb.SetSelection(0 if channel is None else channel + 1)   # F3

        pos_from = state.get("pos_from")
        pos_to   = state.get("pos_to")
        pos_from = default_pos_from if pos_from is None else pos_from
        pos_to   = default_pos_to   if pos_to   is None else pos_to
        self._pos_from_ctrl.SetValue(self._bbt.fmt(pos_from))
        self._pos_to_ctrl.SetValue(self._bbt.fmt(pos_to))

    def _apply_spin_values(self, state, default_pos_from, default_pos_to):
        """Repositionne les SpinCtrl (GTK les réinitialise à Fit())."""
        self._note_lo_lb.SetSelection(state.get("note_lo", 0))
        self._note_hi_lb.SetSelection(state.get("note_hi", 127))
        self._vel_lo_spin.SetValue(state.get("vel_lo", 0))
        self._vel_hi_spin.SetValue(state.get("vel_hi", 127))
        self._pitch_lo_spin.SetValue(state.get("bend_lo", -8192))
        self._pitch_hi_spin.SetValue(state.get("bend_hi", 8191))
        self._cc_num_lo_lb.SetSelection(state.get("cc_num_lo", 0))
        self._cc_num_hi_lb.SetSelection(state.get("cc_num_hi", 127))
        self._cc_val_lo_spin.SetValue(state.get("cc_val_lo", 0))
        self._cc_val_hi_spin.SetValue(state.get("cc_val_hi", 127))
        self._pgm_lo_lb.SetSelection(state.get("pgm_lo", 0))
        self._pgm_hi_lb.SetSelection(state.get("pgm_hi", 127))

    def _on_clear_filter(self, event):
        """Réinitialise tous les champs de critères à un état permissif (pas la sélection)."""
        self._type_lb.SetSelection(_TYPE_ALL)
        self._last_valid_type = _TYPE_ALL
        self._active_cb.SetValue(True)
        self._invert_cb.SetValue(False)
        self._channel_lb.SetSelection(0)
        self._note_lo_lb.SetSelection(0)
        self._note_hi_lb.SetSelection(127)
        self._vel_lo_spin.SetValue(0)
        self._vel_hi_spin.SetValue(127)
        self._pitch_lo_spin.SetValue(-8192)
        self._pitch_hi_spin.SetValue(8191)
        self._cc_num_lo_lb.SetSelection(0)
        self._cc_num_hi_lb.SetSelection(127)
        self._cc_val_lo_spin.SetValue(0)
        self._cc_val_hi_spin.SetValue(127)
        self._pgm_lo_lb.SetSelection(0)
        self._pgm_hi_lb.SetSelection(127)
        self._pos_from_ctrl.SetValue(self._bbt.fmt(0))
        self._pos_to_ctrl.SetValue(self._bbt.fmt(self._total_steps - 1))
        self._update_group_enabled()
        self._set_status("Filtre effacé")

    # ------------------------------------------------------------------
    # Activation conditionnelle des groupes selon le type
    # ------------------------------------------------------------------

    def _type_unavailable(self, idx):
        """True si idx est un type "à venir", ou Bend/Mod/CC/Program Change
        alors que le mode courant de l'éditeur (MODE_NOTES=0) ne les produit
        jamais (il ne liste que les notes GRID/KIT/PATCH)."""
        if idx in _TYPES_TO_COME:
            return True
        if self._view_mode == 0 and idx in (_TYPE_BEND, _TYPE_MOD, _TYPE_CC, _TYPE_PGM,
                                            _TYPE_TEMPO):
            return True
        return False

    def _update_group_enabled(self):
        sel = self._type_lb.GetSelection()
        notes_on = (sel == _TYPE_NOTE)
        bend_on  = (sel == _TYPE_BEND)
        cc_on    = (sel == _TYPE_CC)
        pgm_on   = (sel == _TYPE_PGM)
        for w in (self._note_lo_lb, self._note_hi_lb, self._vel_lo_spin, self._vel_hi_spin):
            w.Enable(notes_on)
        for w in (self._pitch_lo_spin, self._pitch_hi_spin):
            w.Enable(bend_on)
        for w in (self._cc_num_lo_lb, self._cc_num_hi_lb,
                  self._cc_val_lo_spin, self._cc_val_hi_spin):
            w.Enable(cc_on)
        for w in (self._pgm_lo_lb, self._pgm_hi_lb):
            w.Enable(pgm_on)

    def _on_type_change(self, event):
        idx = self._type_lb.GetSelection()
        if idx == wx.NOT_FOUND:
            return
        if self._type_unavailable(idx):
            self._type_lb.SetSelection(self._last_valid_type)
            # SetString force l'annonce lecteur d'écran (astuce déjà utilisée
            # pour le clavier virtuel, cf. VirtualKeyboardMixin/_vk_move).
            self._type_lb.SetString(self._last_valid_type,
                                    _EVT_TYPE_LABELS[self._last_valid_type])
            if idx in (_TYPE_BEND, _TYPE_MOD, _TYPE_CC, _TYPE_PGM, _TYPE_TEMPO) \
                    and self._view_mode == 0:
                self._set_status("Type indisponible en mode Notes — Ctrl+2 pour Tous les événements")
            else:
                self._set_status("Type indisponible pour le moment — sélection inchangée")
            return
        self._last_valid_type = idx
        self._update_group_enabled()

    # ------------------------------------------------------------------
    # Statut interne
    # ------------------------------------------------------------------

    def _set_status(self, msg):
        self._status_ctrl.SetString(0, msg)

    # ------------------------------------------------------------------
    # Critères / matching
    # ------------------------------------------------------------------

    def get_criteria(self):
        sel = self._type_lb.GetSelection()
        etype_filter = _TYPE_KEY.get(sel, "all")
        pos_from = self._bbt.parse(self._pos_from_ctrl.GetValue())
        pos_to   = self._bbt.parse(self._pos_to_ctrl.GetValue())
        return {
            "active":       self._active_cb.GetValue(),
            "invert":       self._invert_cb.GetValue(),
            "etype_filter": etype_filter,
            "note_lo":  self._note_lo_lb.GetSelection() if self._note_lo_lb.GetSelection() != wx.NOT_FOUND else 0,
            "note_hi":  self._note_hi_lb.GetSelection() if self._note_hi_lb.GetSelection() != wx.NOT_FOUND else 127,
            "vel_lo":   self._vel_lo_spin.GetValue(),
            "vel_hi":   self._vel_hi_spin.GetValue(),
            "bend_lo":  self._pitch_lo_spin.GetValue(),
            "bend_hi":  self._pitch_hi_spin.GetValue(),
            "cc_num_lo": _list_value(self._cc_num_lo_lb, 0),
            "cc_num_hi": _list_value(self._cc_num_hi_lb, 127),
            "channel":  _channel_value(self._channel_lb),
            "cc_val_lo": self._cc_val_lo_spin.GetValue(),
            "cc_val_hi": self._cc_val_hi_spin.GetValue(),
            "pgm_lo":   _list_value(self._pgm_lo_lb, 0),
            "pgm_hi":   _list_value(self._pgm_hi_lb, 127),
            "pos_from": pos_from if pos_from is not None else 0,
            "pos_to":   pos_to   if pos_to   is not None else self._total_steps - 1,
        }

    def _matched_indices(self):
        return self._matched_indices_for(self.get_criteria())

    def _matched_indices_for(self, criteria):
        from midi.midi_editor import MidiEditor
        return MidiEditor().filter_events(self._events, criteria)

    # ------------------------------------------------------------------
    # Boutons
    # ------------------------------------------------------------------

    def _on_ok(self, event):
        criteria = self.get_criteria()
        matched  = self._matched_indices_for(criteria)
        if self._on_action:
            self._on_action("apply", matched, criteria)
        self.EndModal(wx.ID_OK)

    def _on_apply(self, event):
        criteria = self.get_criteria()
        matched  = self._matched_indices_for(criteria)
        if self._on_action:
            self._on_action("apply", matched, criteria)
        self._set_status(f"Filtre appliqué : {len(matched)} événement(s)")

    def _on_add(self, event):
        criteria = self.get_criteria()
        matched  = self._matched_indices_for(criteria)
        if self._on_action:
            self._on_action("add", matched, criteria)
        self._set_status(f"Ajouté à la sélection : {len(matched)} événement(s)")

    def _on_remove(self, event):
        criteria = self.get_criteria()
        matched  = self._matched_indices_for(criteria)
        if self._on_action:
            self._on_action("remove", matched, criteria)
        self._set_status(f"Retiré de la sélection : {len(matched)} événement(s)")

    def _on_reset_sel(self, event):
        if self._on_action:
            self._on_action("reset_sel", set())
        self._set_status("Sélection réinitialisée")

    # ------------------------------------------------------------------
    # Clavier
    # ------------------------------------------------------------------

    def _on_key(self, event):
        key   = event.GetKeyCode()
        shift = event.ShiftDown()
        if key == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_CANCEL)
            return
        if key == wx.WXK_TAB:
            order = [w for w in self._tab_order_full if w.IsEnabled()]
            focused = wx.Window.FindFocus()
            if focused in order:
                idx    = order.index(focused)
                target = order[idx - 1] if shift else order[(idx + 1) % len(order)]
            else:
                target = order[-1] if shift else order[0]
            wx.CallAfter(target.SetFocus)
            return
        event.Skip()

