import wx
from audio.synth_engine import midi_to_note_name
from pattern import ETYPE_GRID, ETYPE_PATCH
from midi.midi_parser import describe_cc, describe_program
from ui.gtk_listbox import select_with_cursor

DRUM_CHANNEL = 9          # canal 10 : kits GM2


def program_labels(is_drum):
    """128 libellés « N - nom » des programmes, numéro réel 0-127 (Phase 9
    étape 26b3) : instruments GM, ou kits GM2 au canal 10 (« N » seul pour
    un kit sans nom), comme la liste Ctrl+2."""
    labels = []
    for p in range(128):
        name = describe_program(p, is_drum)
        labels.append(f"{p} - {name}" if name else str(p))
    return labels


def _tab_order(*widgets):
    """Ordre de Tab explicite des dialogues d'édition (Phase 9 étape 26b3) :
    widgets dans l'ordre (None ignorés), focus sur le premier."""
    order = [w for w in widgets if w is not None]
    # libellé de chaque champ : le StaticText qui le précède parmi les
    # enfants. wxGTK relie un libellé au champ qui le suit dans l'ordre de
    # Tab (lien que lit Orca) : déplacé sans lui, le champ perdait son nom
    # (« Bouton de réglage », essai de 26b4)
    children = list(order[0].GetParent().GetChildren())
    labels = {}
    for w in order:
        i = children.index(w)
        if i > 0 and isinstance(children[i - 1], wx.StaticText):
            labels[w] = children[i - 1]
    for prev, cur in zip(order, order[1:]):
        cur.MoveAfterInTabOrder(prev)
    for w, label in labels.items():
        label.MoveBeforeInTabOrder(w)
    order[0].SetFocus()


class _NoteEditDialog(wx.Dialog):
    """Dialog d'édition d'une note (pad/pitch, position, durée, vélocité)."""

    def __init__(self, parent, ev, pattern, pad_names, title="Éditer note"):
        from audio.synth_engine import midi_to_note_name
        etype     = ev.get("etype", ETYPE_GRID)
        super().__init__(parent, title=title,
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        num_bars  = pattern._num_bars
        num_steps = pattern._num_steps
        num_pads  = pattern._num_pads
        self._etype = etype

        # Sélecteur instrument : pad (GRID, index 0..num_pads-1) ou note MIDI
        # brute (KIT/PATCH, 0..127 — voir TrackRouter.on_kit_tape/on_patch_tape,
        # même convention que _MidiEventEditDialog).
        if etype == ETYPE_GRID:
            inst_lbl      = wx.StaticText(self, label="Pad :")
            self._inst_lb = wx.ListBox(self, choices=pad_names,
                                       style=wx.LB_SINGLE, size=(140, 200))
            self._inst_lb.SetSelection(min(max(ev["pad"], 0), num_pads - 1))
        else:
            inst_lbl      = wx.StaticText(self, label="Note :")
            note_choices  = [f"{i:3d}  {midi_to_note_name(i)}" for i in range(128)]
            self._inst_lb = wx.ListBox(self, choices=note_choices,
                                       style=wx.LB_SINGLE, size=(160, 200))
            self._inst_lb.SetSelection(min(max(ev["pad"], 0), 127))

        bar_lbl         = wx.StaticText(self, label="Mesure :")
        self._bar_ctrl  = wx.SpinCtrl(self, min=1, max=num_bars,
                                      initial=ev["bar"] + 1, size=(70, -1))
        step_lbl        = wx.StaticText(self, label="Pas :")
        self._step_ctrl = wx.SpinCtrl(self, min=1, max=num_steps,
                                      initial=ev["step"] + 1, size=(70, -1))

        # Durée : éditable pour les événements tape (KIT/PATCH), lecture seule pour GRID
        dur_lbl        = wx.StaticText(self, label="Durée (ms) :")
        self._dur_ctrl = wx.SpinCtrl(self, min=10, max=30000,
                                     initial=max(10, ev.get("dur", 500)), size=(80, -1))
        if etype == ETYPE_GRID:
            self._dur_ctrl.Enable(False)

        vel_lbl        = wx.StaticText(self, label="Vélocité :")
        self._vel_ctrl = wx.SpinCtrl(self, min=1, max=127,
                                     initial=max(1, ev["vel"]), size=(80, -1))

        # canal affiché de 1 à 16 (Phase 9 étape 26b1, § 26a1 F5)
        chan_lbl        = wx.StaticText(self, label="Canal (1..16) :")
        self._chan_ctrl = wx.SpinCtrl(self, min=1, max=16,
                                      initial=ev.get("channel", 0) + 1, size=(60, -1))
        self._chan_ctrl.SetName("Canal")

        ok_btn     = wx.Button(self, wx.ID_OK,     "Ok")
        cancel_btn = wx.Button(self, wx.ID_CANCEL, "Annuler")
        ok_btn.SetDefault()

        btn_sizer = wx.StdDialogButtonSizer()
        btn_sizer.AddButton(ok_btn)
        btn_sizer.AddButton(cancel_btn)
        btn_sizer.Realize()

        pos_hbox = wx.BoxSizer(wx.HORIZONTAL)
        pos_hbox.Add(bar_lbl,         0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        pos_hbox.Add(self._bar_ctrl,  0, wx.RIGHT, 12)
        pos_hbox.Add(step_lbl,        0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        pos_hbox.Add(self._step_ctrl, 0)

        right_vbox = wx.BoxSizer(wx.VERTICAL)
        right_vbox.Add(wx.StaticText(self, label="Position :"), 0, wx.BOTTOM, 2)
        right_vbox.Add(pos_hbox,       0, wx.BOTTOM, 10)
        right_vbox.Add(dur_lbl,        0, wx.BOTTOM, 2)
        right_vbox.Add(self._dur_ctrl, 0, wx.BOTTOM, 10)
        right_vbox.Add(vel_lbl,        0, wx.BOTTOM, 2)
        right_vbox.Add(self._vel_ctrl, 0, wx.BOTTOM, 10)
        right_vbox.Add(chan_lbl,       0, wx.BOTTOM, 2)
        right_vbox.Add(self._chan_ctrl, 0)

        left_vbox = wx.BoxSizer(wx.VERTICAL)
        left_vbox.Add(inst_lbl,       0, wx.BOTTOM, 2)
        left_vbox.Add(self._inst_lb,  1, wx.EXPAND)

        top_hbox = wx.BoxSizer(wx.HORIZONTAL)
        top_hbox.Add(left_vbox,  0, wx.EXPAND | wx.RIGHT, 12)
        top_hbox.Add(right_vbox, 1, wx.EXPAND)

        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(top_hbox,  1, wx.EXPAND | wx.ALL, 8)
        vbox.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(vbox)
        self.Fit()
        # ordre de Tab comme les autres dialogues d'édition (26b3) : note,
        # vélocité, durée, canal, position, Annuler, Ok (ordre de GTK, 27b1)
        _tab_order(self._inst_lb, self._vel_ctrl, self._dur_ctrl, self._chan_ctrl,
                   self._bar_ctrl, self._step_ctrl, cancel_btn, ok_btn)

    def get_inst(self):
        return self._inst_lb.GetSelection()

    def get_bar(self):
        return self._bar_ctrl.GetValue() - 1

    def get_step(self):
        return self._step_ctrl.GetValue() - 1

    def get_dur(self):
        return self._dur_ctrl.GetValue()

    def get_vel(self):
        return self._vel_ctrl.GetValue()

    def get_channel(self):
        """Canal 0..15 (affiché 1..16)."""
        return self._chan_ctrl.GetValue() - 1


class _MidiEventEditDialog(wx.Dialog):
    """Dialog d'édition MIDI : note (C0..G10), position BBT, durée BBT, vélocité."""

    def __init__(self, parent, ev, pattern):
        etype          = ev.get("etype", ETYPE_GRID)
        num_bars       = pattern._num_bars
        num_steps      = pattern._num_steps
        num_beats      = pattern._num_beats
        steps_per_beat = max(1, num_steps // num_beats)

        bar  = ev["bar"]
        step = ev["step"]
        beat = step // steps_per_beat
        tick = step % steps_per_beat

        # Tempo en vigueur au début de la note (Phase 7 étape 19d1, T5)
        ms_per_tick     = pattern.ms_per_step_at(bar * num_steps + step)
        dur_ms          = max(10, ev.get("dur", 500))
        dur_total_ticks = round(dur_ms / ms_per_tick)
        dur_bars        = dur_total_ticks // num_steps
        dur_rem         = dur_total_ticks % num_steps
        dur_beats       = dur_rem // steps_per_beat
        dur_ticks       = dur_rem % steps_per_beat

        self._steps_per_beat   = steps_per_beat
        self._num_steps        = num_steps
        self._num_bars         = num_bars
        self._num_beats        = num_beats
        self._ms_per_tick      = ms_per_tick
        self._etype            = etype
        self._updating         = False
        self._ev               = ev
        self._parent_window    = parent   # MidiEditorWindow

        super().__init__(parent, title="Éditer événement MIDI",
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)

        # --- Note / pad (choix selon etype — voir _dialog_note_choices) ---
        note_choices, sel = parent._dialog_note_choices(ev, pattern)
        note_lbl      = wx.StaticText(self, label="Pad :" if etype == ETYPE_GRID else "Note :")
        self._note_lb = wx.ListBox(self, choices=note_choices,
                                   style=wx.LB_SINGLE, size=(160, 240))
        self._note_lb.SetSelection(sel)
        self._note_lb.SetFirstItem(max(0, sel - 4))
        self._note_lb.Bind(wx.EVT_LISTBOX,       self._on_note_select)
        self._note_lb.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.EndModal(wx.ID_OK))

        # --- Position ---
        pos_lbl       = wx.StaticText(self, label="Position :")
        # chaque libellé créé juste avant son champ : wxGTK relie un libellé
        # au champ qui le suit (nom lu par Orca, essai de 26b4)
        bar_lbl       = wx.StaticText(self, label="Bar")
        self._bar_sp  = wx.SpinCtrl(self, min=1, max=num_bars,       initial=bar+1,  size=(55, -1))
        beat_lbl      = wx.StaticText(self, label="Beat")
        self._beat_sp = wx.SpinCtrl(self, min=1, max=num_beats,      initial=beat+1, size=(55, -1))
        tick_lbl      = wx.StaticText(self, label="Tick")
        self._tick_sp = wx.SpinCtrl(self, min=1, max=steps_per_beat, initial=tick+1, size=(55, -1))
        # Noms accessibles distincts (lecteur d'écran) : un SpinCtrl seul
        # n'annonce que sa valeur, jamais le StaticText voisin — voir
        # feedback_accessibility_spinctrl.
        self._bar_sp.SetName("Bar")
        self._beat_sp.SetName("Beat")
        self._tick_sp.SetName("Tick")
        bbt_lbl       = wx.StaticText(self, label="bar:batt:tck :")
        self._pos_txt = wx.TextCtrl(self, value=f"{bar+1}:{beat+1}:{tick+1}",
                                    size=(90, -1), style=wx.TE_PROCESS_ENTER)

        self._bar_sp.Bind(wx.EVT_SPINCTRL,   self._on_spin_change)
        self._beat_sp.Bind(wx.EVT_SPINCTRL,  self._on_spin_change)
        self._tick_sp.Bind(wx.EVT_SPINCTRL,  self._on_spin_change)
        self._pos_txt.Bind(wx.EVT_TEXT_ENTER, self._on_pos_confirm)
        self._pos_txt.Bind(wx.EVT_KILL_FOCUS, self._on_pos_confirm)

        # --- Durée BBT (désactivée pour GRID : dérive des réglages du pad) ---
        dur_lbl       = wx.StaticText(self, label="Durée (mes:batt:tck) :")
        self._dur_txt = wx.TextCtrl(self, value=f"{dur_bars}:{dur_beats}:{dur_ticks}",
                                    size=(90, -1))
        if etype == ETYPE_GRID:
            self._dur_txt.Enable(False)

        # --- Vélocité ---
        vel_lbl      = wx.StaticText(self, label="Vélocité :")
        self._vel_sp = wx.SpinCtrl(self, min=1, max=127,
                                   initial=max(1, ev.get("vel", 100)), size=(70, -1))

        # --- Canal MIDI ---
        chan_lbl      = wx.StaticText(self, label="Canal (1..16) :")   # 26b1, F5
        self._chan_sp = wx.SpinCtrl(self, min=1, max=16,
                                    initial=ev.get("channel", 0) + 1, size=(60, -1))
        self._chan_sp.SetName("Canal")

        # --- Boutons ---
        ok_btn     = wx.Button(self, wx.ID_OK,     "Ok")
        cancel_btn = wx.Button(self, wx.ID_CANCEL, "Annuler")
        ok_btn.SetDefault()
        btn_sizer = wx.StdDialogButtonSizer()
        btn_sizer.AddButton(ok_btn)
        btn_sizer.AddButton(cancel_btn)
        btn_sizer.Realize()

        # --- Layout ---
        spin_hbox = wx.BoxSizer(wx.HORIZONTAL)
        spin_hbox.Add(bar_lbl,        0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        spin_hbox.Add(self._bar_sp,   0, wx.RIGHT, 6)
        spin_hbox.Add(beat_lbl,       0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        spin_hbox.Add(self._beat_sp,  0, wx.RIGHT, 6)
        spin_hbox.Add(tick_lbl,       0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        spin_hbox.Add(self._tick_sp,  0)

        right_vbox = wx.BoxSizer(wx.VERTICAL)
        right_vbox.Add(pos_lbl,        0, wx.BOTTOM, 2)
        right_vbox.Add(spin_hbox,      0, wx.BOTTOM, 4)
        right_vbox.Add(bbt_lbl,        0, wx.BOTTOM, 2)
        right_vbox.Add(self._pos_txt,  0, wx.BOTTOM, 10)
        right_vbox.Add(dur_lbl,        0, wx.BOTTOM, 2)
        right_vbox.Add(self._dur_txt,  0, wx.BOTTOM, 10)
        right_vbox.Add(vel_lbl,        0, wx.BOTTOM, 2)
        right_vbox.Add(self._vel_sp,   0, wx.BOTTOM, 10)
        right_vbox.Add(chan_lbl,       0, wx.BOTTOM, 2)
        right_vbox.Add(self._chan_sp,  0)

        left_vbox = wx.BoxSizer(wx.VERTICAL)
        left_vbox.Add(note_lbl,       0, wx.BOTTOM, 2)
        left_vbox.Add(self._note_lb,  1, wx.EXPAND)

        top_hbox = wx.BoxSizer(wx.HORIZONTAL)
        top_hbox.Add(left_vbox,  0, wx.EXPAND | wx.RIGHT, 12)
        top_hbox.Add(right_vbox, 1, wx.EXPAND)

        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(top_hbox,  1, wx.EXPAND | wx.ALL, 8)
        vbox.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(vbox)
        self.Fit()
        _tab_order(self._note_lb, self._vel_sp, self._dur_txt, self._chan_sp,     # 26b3
                   self._bar_sp, self._beat_sp, self._tick_sp, self._pos_txt,
                   cancel_btn, ok_btn)                                    # 27b1

    def _on_spin_change(self, evt):
        if self._updating:
            return
        self._updating = True
        bar  = self._bar_sp.GetValue()
        beat = self._beat_sp.GetValue()
        tick = self._tick_sp.GetValue()
        self._pos_txt.ChangeValue(f"{bar}:{beat}:{tick}")
        self._updating = False

    def _on_pos_confirm(self, evt):
        if self._updating:
            evt.Skip()
            return
        self._updating = True
        parts = self._pos_txt.GetValue().strip().split(":")
        if len(parts) == 3:
            try:
                bar  = int(parts[0])
                beat = int(parts[1])
                tick = int(parts[2])
                if (1 <= bar  <= self._num_bars and
                        1 <= beat <= self._num_beats and
                        1 <= tick <= self._steps_per_beat):
                    self._bar_sp.SetValue(bar)
                    self._beat_sp.SetValue(beat)
                    self._tick_sp.SetValue(tick)
            except ValueError:
                pass
        self._updating = False
        evt.Skip()

    def _on_note_select(self, evt):
        """Preview de la note sélectionnée dans la liste."""
        idx = self._note_lb.GetSelection()
        if idx < 0:
            return
        temp = dict(self._ev)
        temp["pad"] = idx
        # note de grille d'une piste à notes : la liste est celle des 128
        # notes (Phase 9 étape 5b1) → préécoute de la note elle-même
        if self._etype == ETYPE_GRID and \
                self._parent_window._grid_plays_notes(self._ev["track"]):
            temp["etype"] = ETYPE_PATCH
        self._parent_window._play_event(temp)

    def get_note(self):
        return self._note_lb.GetSelection()

    def get_bar(self):
        return self._bar_sp.GetValue() - 1

    def get_step(self):
        beat = self._beat_sp.GetValue() - 1
        tick = self._tick_sp.GetValue() - 1
        return beat * self._steps_per_beat + tick

    def get_dur_ms(self):
        parts = self._dur_txt.GetValue().strip().split(":")
        if len(parts) == 3:
            try:
                bars  = int(parts[0])
                beats = int(parts[1])
                ticks = int(parts[2])
                total = bars * self._num_steps + beats * self._steps_per_beat + ticks
                return max(10, round(total * self._ms_per_tick))
            except ValueError:
                pass
        return 500

    def get_vel(self):
        return self._vel_sp.GetValue()

    def get_channel(self):
        """Canal 0..15 (affiché 1..16)."""
        return self._chan_sp.GetValue() - 1


class _CcEventEditDialog(wx.Dialog):
    """Dialog d'édition d'un événement non-note : position BBT + valeur.

    Types gérés : "bend" (ETYPE_BEND de _tape, Phase 7 étape 6d1) et,
    depuis la Phase 7 étape 4m, "cc" (CC générique de _tape — seule la valeur est éditable,
    pas cc_num ; couvre CC#1/Mod Wheel, qui n'a plus de type "mod" séparé
    depuis l'étape 5f) et "pgm" (Program Change de _tape).
    """

    def __init__(self, parent, ev, pattern):
        num_bars       = pattern._num_bars
        num_steps      = pattern._num_steps
        num_beats      = pattern._num_beats
        steps_per_beat = max(1, num_steps // num_beats)

        bar  = ev["bar"]
        step = ev["step"]
        beat = step // steps_per_beat
        tick = step % steps_per_beat

        self._steps_per_beat = steps_per_beat
        self._updating       = False

        # Titre, libellé, bornes et champ de valeur selon le type d'événement
        # (Phase 7 étape 4m : "cc" et "pgm" rejoignent "bend" ; le type "mod"
        # a disparu en 5f, CC#1/Mod Wheel passe par la branche "cc").
        kind = ev["type"]
        if kind == "bend":
            title, val_label, val_min, val_max = (
                "Éditer pitch bend", "Bend (-8192..8191) :", -8192, 8191)
            initial = ev["value"]
        elif kind == "cc":
            cc_num = ev.get("cc_num")
            name   = describe_cc(cc_num)
            title, val_label, val_min, val_max = (
                f"Éditer CC #{cc_num}" + (f" {name}" if name else ""),
                "Valeur du CC (0..127) :", 0, 127)
            initial = ev["value"]
        else:   # "pgm" — Program Change
            title, val_label, val_min, val_max = (
                "Éditer Program Change", "Program (0..127) :", 0, 127)
            initial = ev["program"]              # numéro réel 0-127
        super().__init__(parent, title=title,
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)

        # --- Position ---
        pos_lbl       = wx.StaticText(self, label="Position :")
        # chaque libellé créé juste avant son champ : wxGTK relie un libellé
        # au champ qui le suit (nom lu par Orca, essai de 26b4)
        bar_lbl       = wx.StaticText(self, label="Bar")
        self._bar_sp  = wx.SpinCtrl(self, min=1, max=num_bars,       initial=bar+1,  size=(55, -1))
        beat_lbl      = wx.StaticText(self, label="Beat")
        self._beat_sp = wx.SpinCtrl(self, min=1, max=num_beats,      initial=beat+1, size=(55, -1))
        tick_lbl      = wx.StaticText(self, label="Tick")
        self._tick_sp = wx.SpinCtrl(self, min=1, max=steps_per_beat, initial=tick+1, size=(55, -1))
        # Noms accessibles distincts (lecteur d'écran) : un SpinCtrl seul
        # n'annonce que sa valeur, jamais le StaticText voisin — voir
        # feedback_accessibility_spinctrl.
        self._bar_sp.SetName("Bar")
        self._beat_sp.SetName("Beat")
        self._tick_sp.SetName("Tick")
        bbt_lbl       = wx.StaticText(self, label="bar:batt:tck :")
        self._pos_txt = wx.TextCtrl(self, value=f"{bar+1}:{beat+1}:{tick+1}",
                                    size=(90, -1), style=wx.TE_PROCESS_ENTER)

        self._bar_sp.Bind(wx.EVT_SPINCTRL,   self._on_spin_change)
        self._beat_sp.Bind(wx.EVT_SPINCTRL,  self._on_spin_change)
        self._tick_sp.Bind(wx.EVT_SPINCTRL,  self._on_spin_change)
        self._pos_txt.Bind(wx.EVT_TEXT_ENTER, self._on_pos_confirm)
        self._pos_txt.Bind(wx.EVT_KILL_FOCUS, self._on_pos_confirm)

        # --- Contrôleur (CC) : liste des numéros avec leurs noms, comme le
        # filtre (Phase 9 étape 26b3, remarque à l'essai) ---
        self._cc_lb = None
        if kind == "cc":
            from ui.dialogs_temporal import CC_NUMBER_LABELS
            cc_lbl      = wx.StaticText(self, label="Contrôleur :")
            self._cc_lb = wx.ListBox(self, choices=CC_NUMBER_LABELS, style=wx.LB_SINGLE,
                                     size=(260, 160))
            self._cc_lb.SetSelection(max(0, min(127, ev.get("cc_num") or 0)))
            self._cc_lb.SetName("Contrôleur")
            self._cc_lb.Bind(wx.EVT_SET_FOCUS, self._on_list_focus)

        # --- Valeur --- (Program Change : liste nommée, 26b3)
        val_lbl      = wx.StaticText(self, label=val_label)
        self._val_sp = self._pgm_lb = None
        if kind == "pgm":
            self._pgm_lb = wx.ListBox(
                self, choices=program_labels(ev.get("channel", 0) == DRUM_CHANNEL),
                style=wx.LB_SINGLE, size=(260, 160))
            self._pgm_lb.SetSelection(max(0, min(127, initial)))
            self._pgm_lb.SetName("Program")
            self._pgm_lb.Bind(wx.EVT_SET_FOCUS, self._on_list_focus)
            val_ctrl = self._pgm_lb
        else:
            self._val_sp = wx.SpinCtrl(self, min=val_min, max=val_max,
                                       initial=initial, size=(90, -1))
            self._val_sp.SetName(val_label.rstrip(" :"))
            val_ctrl = self._val_sp

        # --- Canal (CC et Program Change, Phase 7 étape 17h1, § 17e3 O3) :
        # 1..16 ; un Program Change porte le canal où passe la piste ---
        self._chan_sp = None
        if kind in ("cc", "pgm"):
            chan_lbl      = wx.StaticText(self, label="Canal (1..16) :")
            self._chan_sp = wx.SpinCtrl(self, min=1, max=16,
                                        initial=ev.get("channel", 0) + 1, size=(90, -1))
            self._chan_sp.SetName("Canal")
            if kind == "pgm":     # canal 10 ⇄ autre : noms des kits ou des instruments
                self._chan_sp.Bind(wx.EVT_SPINCTRL, self._on_pgm_channel)

        # --- Boutons ---
        ok_btn     = wx.Button(self, wx.ID_OK,     "Ok")
        cancel_btn = wx.Button(self, wx.ID_CANCEL, "Annuler")
        ok_btn.SetDefault()
        btn_sizer = wx.StdDialogButtonSizer()
        btn_sizer.AddButton(ok_btn)
        btn_sizer.AddButton(cancel_btn)
        btn_sizer.Realize()

        # --- Layout ---
        spin_hbox = wx.BoxSizer(wx.HORIZONTAL)
        spin_hbox.Add(bar_lbl,        0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        spin_hbox.Add(self._bar_sp,   0, wx.RIGHT, 6)
        spin_hbox.Add(beat_lbl,       0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        spin_hbox.Add(self._beat_sp,  0, wx.RIGHT, 6)
        spin_hbox.Add(tick_lbl,       0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        spin_hbox.Add(self._tick_sp,  0)

        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(pos_lbl,        0, wx.ALL, 6)
        vbox.Add(spin_hbox,      0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        vbox.Add(bbt_lbl,        0, wx.LEFT | wx.RIGHT, 6)
        vbox.Add(self._pos_txt,  0, wx.ALL, 6)
        if self._cc_lb is not None:
            vbox.Add(cc_lbl,      0, wx.LEFT | wx.RIGHT, 6)
            vbox.Add(self._cc_lb, 0, wx.ALL, 6)
        vbox.Add(val_lbl,        0, wx.LEFT | wx.RIGHT, 6)
        vbox.Add(val_ctrl,       0, wx.ALL, 6)
        if self._chan_sp is not None:
            vbox.Add(chan_lbl,      0, wx.LEFT | wx.RIGHT, 6)
            vbox.Add(self._chan_sp, 0, wx.ALL, 6)
        vbox.Add(btn_sizer,      0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(vbox)
        self.Fit()

        # Ordre de Tab explicite (Phase 9 étape 26b3, remarque à l'essai) :
        # contrôleur ou programme, valeur, canal, position, Annuler, Ok
        # (ordre de GTK, 27b1) ; focus à l'ouverture sur le premier champ
        # (le contrôleur d'un CC)
        _tab_order(self._cc_lb, val_ctrl, self._chan_sp,
                   self._bar_sp, self._beat_sp, self._tick_sp, self._pos_txt,
                   cancel_btn, ok_btn)

    def _on_list_focus(self, evt):
        """Curseur GTK posé sur la ligne choisie à l'arrivée du focus
        (programme, contrôleur ; § 24d4)."""
        evt.Skip()
        lb = evt.GetEventObject()
        select_with_cursor(lb, lb.GetSelection())

    def _on_pgm_channel(self, evt):
        """Canal changé : libellés des kits (canal 10) ou des instruments,
        même numéro."""
        evt.Skip()
        sel = self._pgm_lb.GetSelection()
        self._pgm_lb.Set(program_labels(self._chan_sp.GetValue() - 1 == DRUM_CHANNEL))
        self._pgm_lb.SetSelection(sel)

    def _on_spin_change(self, evt):
        if self._updating:
            return
        self._updating = True
        bar  = self._bar_sp.GetValue()
        beat = self._beat_sp.GetValue()
        tick = self._tick_sp.GetValue()
        self._pos_txt.ChangeValue(f"{bar}:{beat}:{tick}")
        self._updating = False

    def _on_pos_confirm(self, evt):
        if self._updating:
            evt.Skip()
            return
        self._updating = True
        parts = self._pos_txt.GetValue().strip().split(":")
        if len(parts) == 3:
            try:
                bar  = int(parts[0])
                beat = int(parts[1])
                tick = int(parts[2])
                if (1 <= bar  <= self._bar_sp.GetMax() and
                        1 <= beat <= self._beat_sp.GetMax() and
                        1 <= tick <= self._steps_per_beat):
                    self._bar_sp.SetValue(bar)
                    self._beat_sp.SetValue(beat)
                    self._tick_sp.SetValue(tick)
            except ValueError:
                pass
        self._updating = False
        evt.Skip()

    def get_bar(self):
        return self._bar_sp.GetValue() - 1

    def get_step(self):
        beat = self._beat_sp.GetValue() - 1
        tick = self._tick_sp.GetValue() - 1
        return beat * self._steps_per_beat + tick

    def get_value(self):
        """Valeur ; programme 0..127 choisi dans la liste (26b3)."""
        if self._pgm_lb is not None:
            return self._pgm_lb.GetSelection()
        return self._val_sp.GetValue()

    def get_cc_num(self):
        """Numéro de contrôleur 0..127 choisi, None hors CC (26b3)."""
        return self._cc_lb.GetSelection() if self._cc_lb is not None else None

    def get_channel(self):
        """Canal 0..15 choisi, None sans champ canal (bend)."""
        return self._chan_sp.GetValue() - 1 if self._chan_sp is not None else None
