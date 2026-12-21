#python3
"""
    File: src/ui/dialogs_insert_event.py
    Dialogue « Insérer un événement » (Phase 9 étape 26b4, docs/DESIGN.md
    § Avenant 26b4) : un seul dialogue, le Type d'événement en premier, puis
    les champs de chaque type ; ceux des autres types sont grisés (Tab les
    saute), comme dans le filtre d'événements. Ordre de Tab : type, note,
    vélocité, durée, contrôleur, valeur du CC, Pitch Bend, programme,
    canal, position, Annuler, Ok (ordre de GTK, Phase 9 étape 27b1).
    Date: Sun, 20/12/2026
    Author: Coolbrother
"""
import wx

from .dialogs_temporal import CC_NUMBER_LABELS
from .gtk_listbox import select_with_cursor
from .midi_editor_dialogs import DRUM_CHANNEL, _tab_order, program_labels

NOTE, CC, BEND, PGM = "note", "cc", "bend", "pgm"
TYPES = ((NOTE, "Note"), (CC, "Contrôleur (CC)"), (BEND, "Pitch Bend"),
         (PGM, "Program Change"))


class InsertEventDialog(wx.Dialog):
    """Insertion > Insérer un événement…

    cur_step : position de départ (pas). note_choices : libellés des notes ou
    des pads de la piste ; with_dur : False pour une note de grille (durée
    grisée, celle du pad). values : valeurs de départ (type, note, vel,
    dur_steps, cc_num, cc_value, bend, program, channel). get_values() : les
    mêmes clés, plus pos (pas)."""

    TITLE = "Insérer un événement"

    def __init__(self, parent, num_bars, num_beats, num_steps, cur_step, note_choices,
                 note_label="Note", with_dur=True, values=None, bell=None):
        super().__init__(parent, title=self.TITLE,
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        v = {"type": NOTE, "note": 60, "vel": 100, "dur_steps": 1, "cc_num": 7,
             "cc_value": 100, "bend": 0, "program": 0, "channel": 0}
        v.update(values or {})
        self._num_bars, self._num_beats, self._num_steps = num_bars, num_beats, num_steps
        self._spb = max(1, num_steps // max(1, num_beats))
        self._with_dur = with_dur
        self._bell = bell

        self._type_lb = self._list("Type d'événement", [label for _k, label in TYPES], 100)
        self._note_lb = self._list(note_label, note_choices, 150)
        self._vel_sp  = self._spin("Vélocité", 1, 127)
        self._dur_txt = self._text("Durée (mes:batt:tck)")
        self._cc_lb   = self._list("Contrôleur", CC_NUMBER_LABELS, 150)
        self._cc_sp   = self._spin("Valeur du CC (0..127)", 0, 127)
        self._bend_sp = self._spin("Pitch Bend (-8192..8191)", -8192, 8191)
        self._drums   = v["channel"] == DRUM_CHANNEL
        self._pgm_lb  = self._list("Program", program_labels(self._drums), 150)
        self._chan_sp = self._spin("Canal (1..16)", 1, 16)
        self._bar_sp  = self._spin("Bar", 1, num_bars)
        self._beat_sp = self._spin("Beat", 1, max(1, num_beats))
        self._tick_sp = self._spin("Tick", 1, self._spb)
        self._pos_txt = self._text("Position (bar:batt:tck)")

        ok_btn     = wx.Button(self, wx.ID_OK,     "Ok")
        cancel_btn = wx.Button(self, wx.ID_CANCEL, "Annuler")
        ok_btn.SetDefault()
        buttons = wx.StdDialogButtonSizer()
        buttons.AddButton(ok_btn)
        buttons.AddButton(cancel_btn)
        buttons.Realize()

        columns = wx.BoxSizer(wx.HORIZONTAL)
        for group in ((self._type_lb, self._note_lb, self._vel_sp, self._dur_txt),
                      (self._cc_lb, self._cc_sp, self._bend_sp),
                      (self._pgm_lb, self._chan_sp, self._bar_sp, self._beat_sp,
                       self._tick_sp, self._pos_txt)):
            column = wx.BoxSizer(wx.VERTICAL)
            for w in group:
                if isinstance(w, wx.ListBox):           # liste : libellé au-dessus
                    column.Add(self._labels[w], 0, wx.BOTTOM, 2)
                    column.Add(w, 0, wx.EXPAND | wx.BOTTOM, 6)
                else:
                    # champ : libellé juste à gauche, sur la même ligne, comme
                    # le filtre — Orca ne lit le nom d'un SpinCtrl que là
                    # (« Bouton de réglage » sinon, essai de 26b4)
                    row = wx.BoxSizer(wx.HORIZONTAL)
                    row.Add(self._labels[w], 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
                    row.Add(w, 0)
                    column.Add(row, 0, wx.BOTTOM, 6)
            columns.Add(column, 1, wx.EXPAND | wx.ALL, 6)
        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(columns, 1, wx.EXPAND)
        vbox.Add(buttons, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(vbox)
        self.Fit()

        # valeurs posées après Fit() : GTK réinitialise les SpinCtrl au layout
        self._type_lb.SetSelection([k for k, _l in TYPES].index(v["type"]))
        self._note_lb.SetSelection(max(0, min(len(note_choices) - 1, v["note"])))
        self._vel_sp.SetValue(v["vel"])
        self._dur_txt.ChangeValue(self._fmt(max(1, int(v["dur_steps"])), 0))
        self._cc_lb.SetSelection(v["cc_num"])
        self._cc_sp.SetValue(v["cc_value"])
        self._bend_sp.SetValue(v["bend"])
        self._pgm_lb.SetSelection(v["program"])
        self._chan_sp.SetValue(v["channel"] + 1)
        self._show_position(max(0, min(num_bars * num_steps - 1, int(cur_step))))

        self._type_lb.Bind(wx.EVT_LISTBOX, self._on_type)
        for lb in (self._type_lb, self._note_lb, self._cc_lb, self._pgm_lb):
            lb.Bind(wx.EVT_SET_FOCUS, self._show_list_cursor)
            lb.Bind(wx.EVT_LISTBOX_DCLICK, self._on_ok)      # Entrée dans une liste
        self._chan_sp.Bind(wx.EVT_SPINCTRL, self._on_channel)
        for sp in (self._bar_sp, self._beat_sp, self._tick_sp):
            sp.Bind(wx.EVT_SPINCTRL, self._on_pos_spin)
        self._pos_txt.Bind(wx.EVT_KILL_FOCUS, self._on_pos_leave)
        ok_btn.Bind(wx.EVT_BUTTON, self._on_ok)

        self._update_enabled()
        _tab_order(self._type_lb, self._note_lb, self._vel_sp, self._dur_txt,
                   self._cc_lb, self._cc_sp, self._bend_sp, self._pgm_lb, self._chan_sp,
                   self._bar_sp, self._beat_sp, self._tick_sp, self._pos_txt,
                   cancel_btn, ok_btn)                     # ordre de GTK (27b1)

    # ------------------------------------------------------------------
    # Construction : libellé créé avant chaque champ (lu par Orca)
    # ------------------------------------------------------------------

    def _named(self, name, make):
        if not hasattr(self, "_labels"):
            self._labels = {}
        label = wx.StaticText(self, label=f"{name} :")
        widget = make()
        widget.SetName(name)
        self._labels[widget] = label
        return widget

    def _list(self, name, choices, height):
        return self._named(name, lambda: wx.ListBox(
            self, choices=list(choices), style=wx.LB_SINGLE, size=(240, height)))

    def _spin(self, name, low, high):
        return self._named(name, lambda: wx.SpinCtrl(self, min=low, max=high, initial=low
                                                     if low > 0 else 0))

    def _text(self, name):
        return self._named(name, lambda: wx.TextCtrl(self))

    # ------------------------------------------------------------------
    # Type, canal, curseur des listes
    # ------------------------------------------------------------------

    def get_type(self):
        return TYPES[max(0, self._type_lb.GetSelection())][0]

    def _update_enabled(self):
        """Champs du type choisi actifs, les autres grisés."""
        kind = self.get_type()
        for widgets, on in (((self._note_lb, self._vel_sp), kind == NOTE),
                            ((self._dur_txt,), kind == NOTE and self._with_dur),
                            ((self._cc_lb, self._cc_sp), kind == CC),
                            ((self._bend_sp,), kind == BEND),
                            ((self._pgm_lb,), kind == PGM)):
            for w in widgets:
                w.Enable(on)

    def _on_type(self, event):
        event.Skip()
        self._update_enabled()

    def _on_channel(self, event):
        """Canal 10 ⇄ autre : noms des kits ou des instruments, même numéro."""
        event.Skip()
        drums = self._chan_sp.GetValue() - 1 == DRUM_CHANNEL
        if drums != self._drums:
            self._drums = drums
            sel = self._pgm_lb.GetSelection()
            self._pgm_lb.Set(program_labels(drums))
            self._pgm_lb.SetSelection(sel)

    def _show_list_cursor(self, event):
        """Curseur GTK posé à l'arrivée du focus (§ 24d4, point 4)."""
        event.Skip()
        lb = event.GetEventObject()
        if lb.GetSelection() != wx.NOT_FOUND:
            select_with_cursor(lb, lb.GetSelection())

    # ------------------------------------------------------------------
    # Position et durée
    # ------------------------------------------------------------------

    def _fmt(self, steps, first):
        """« mesure:battement:tick » ; first : 1 (position) ou 0 (durée)."""
        bar, rem = divmod(steps, self._num_steps)
        return f"{bar + first}:{rem // self._spb + first}:{rem % self._spb + first}"

    @staticmethod
    def _parts(text):
        try:
            parts = [int(p) for p in text.strip().split(":")]
        except ValueError:
            return None
        return parts if len(parts) == 3 else None

    def _show_position(self, pos):
        bar, rem = divmod(pos, self._num_steps)
        self._bar_sp.SetValue(bar + 1)
        self._beat_sp.SetValue(rem // self._spb + 1)
        self._tick_sp.SetValue(rem % self._spb + 1)
        self._sync_text()

    def _sync_text(self):
        self._pos_shown = ":".join(str(sp.GetValue()) for sp in
                                   (self._bar_sp, self._beat_sp, self._tick_sp))
        self._pos_txt.ChangeValue(self._pos_shown)

    def _on_pos_spin(self, event):
        event.Skip()
        self._sync_text()

    def _on_pos_leave(self, event):
        event.Skip()
        pos = self.get_position()
        if pos is not None:
            self._show_position(pos)

    def get_position(self):
        """Pas choisi, None si le champ bar:batt:tck est invalide ou hors du
        pattern. Le champ fait foi s'il a été modifié, sinon Bar / Beat / Tick."""
        if self._pos_txt.GetValue() != self._pos_shown:
            parts = self._parts(self._pos_txt.GetValue())
        else:
            parts = [sp.GetValue() for sp in (self._bar_sp, self._beat_sp, self._tick_sp)]
        if parts is None:
            return None
        bar, beat, tick = parts
        pos = (beat - 1) * self._spb + tick - 1
        if not (1 <= bar <= self._num_bars and 1 <= beat <= max(1, self._num_beats)
                and 1 <= tick <= self._spb and pos < self._num_steps):
            return None
        return (bar - 1) * self._num_steps + pos

    def get_dur_steps(self):
        """Durée en pas, None si invalide ou nulle."""
        parts = self._parts(self._dur_txt.GetValue())
        if parts is None or min(parts) < 0:
            return None
        return parts[0] * self._num_steps + parts[1] * self._spb + parts[2] or None

    # ------------------------------------------------------------------
    # Ok
    # ------------------------------------------------------------------

    def _on_ok(self, event=None):
        if self._validate():
            self.EndModal(wx.ID_OK)

    def _validate(self):
        if self.get_position() is None:
            return self._refuse("Position invalide ou hors du pattern : "
                                "mesure:battement:tick, par exemple 1:1:1.", self._pos_txt)
        if self._dur_txt.IsEnabled() and self.get_dur_steps() is None:
            return self._refuse("Durée invalide : mesures:battements:ticks, "
                                "par exemple 0:1:0.", self._dur_txt)
        return True

    def _refuse(self, message, field):
        if self._bell is not None:
            self._bell()
        wx.MessageBox(message, self.TITLE, wx.OK | wx.ICON_WARNING, self)
        field.SetFocus()
        return False

    def get_values(self):
        return {"type": self.get_type(), "note": self._note_lb.GetSelection(),
                "vel": self._vel_sp.GetValue(), "dur_steps": self.get_dur_steps() or 1,
                "cc_num": self._cc_lb.GetSelection(), "cc_value": self._cc_sp.GetValue(),
                "bend": self._bend_sp.GetValue(), "program": self._pgm_lb.GetSelection(),
                "channel": self._chan_sp.GetValue() - 1, "pos": self.get_position()}
