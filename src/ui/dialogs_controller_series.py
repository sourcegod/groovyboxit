#python3
"""
    File: src/ui/dialogs_controller_series.py
    Dialogue « Série de contrôleurs » (Phase 9 étape 26f1, docs/DESIGN.md
    § Phase 9 étape 26a1 S3, S5, Avancement 26d1), comme « Insert Series of
    Controllers » de Sonar, dans son ordre de Tab : Type, Contrôleur (grisé
    hors CC), Canal (liste, « Canal de chaque piste » en premier, avenant
    26f2), Valeur de départ, Valeur d'arrivée, Palier, Début
    (positions connues et champ), Fin (positions connues et champ), Courbe,
    Ok, Annuler.

    Accessibilité (recettes de 24d1 et 26b4) : chaque libellé créé juste
    avant son champ (wxGTK le relie au champ suivant, Orca lit ce nom) ;
    liste : libellé au-dessus ; champ : libellé à gauche, sur la même ligne ;
    pas de crochet de touches sur le dialogue (Entrée cassée sur les
    boutons) ; Entrée dans un champ = Ok (bouton par défaut), dans une liste
    = Ok aussi ; Ctrl+P par un crochet sur chaque champ ; une liste de
    positions remplit son champ, une frappe dans le champ remet la liste sur
    « Personnalisé » ; curseur GTK posé à l'arrivée du focus d'une liste.
    Date: Sun, 20/12/2026
    Author: Coolbrother
"""
import wx

import controller_series as cs
from .dialogs_temporal import CC_NUMBER_LABELS, BBTHelper
from .gtk_listbox import select_with_cursor

CUSTOM = "Personnalisé"
TYPES = ((cs.CC, "Contrôleur (CC)"), (cs.BEND, "Pitch Bend"), (cs.PGM, "Program Change"))
CURVES = ((cs.LINEAR, "Linéaire"), (cs.EXPONENTIAL, "Exponentielle (lente puis rapide)"),
          (cs.LOGARITHMIC, "Logarithmique (rapide puis lente)"))
# canal (avenant 26f2) : celui de chaque piste en premier, puis 1 à 16
EACH_TRACK = "Canal de chaque piste"
CHANNELS = [EACH_TRACK] + [f"Canal {c}" for c in range(1, 17)]
# valeurs de départ, d'arrivée et palier de chaque type (S3)
DEFAULTS = {cs.CC: (0, 127, 1), cs.BEND: (0, 8191, 1), cs.PGM: (0, 127, 1)}


class ControllerSeriesDialog(wx.Dialog):
    """Insertion > Série de contrôleurs…

    cur_step : position courante (pas) ; limiteurs (droit inclus) et boucle :
    positions connues. values : réglages gardés de la session (type, cc_num,
    curve, et par type v_from, v_to, step dans « ranges ») ; channel : canal
    choisi au départ, None (défaut) = « Canal de chaque piste », sinon 0-15
    (avenant 26f2). get_values() : type, cc_num, channel (None ou 0-15),
    v_from, v_to,
    step, start, end (pas, fin incluse), curve, ranges."""

    TITLE = "Série de contrôleurs"

    def __init__(self, parent, num_bars, num_beats, num_steps, cur_step, lim_left=None,
                 lim_right=None, loop_start=None, loop_end=None, channel=None, values=None,
                 on_play_toggle=None, bell=None):
        super().__init__(parent, title=self.TITLE,
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        v = {"type": cs.CC, "cc_num": 7, "curve": cs.LINEAR}
        v.update(values or {})
        self._ranges = dict(DEFAULTS)
        self._ranges.update(v.get("ranges") or {})
        self._on_play_toggle = on_play_toggle
        self._bell = bell
        total = num_bars * num_steps
        spb = max(1, num_steps // max(1, num_beats))
        self._bbt = BBTHelper(num_steps, spb, total + 1)      # jusqu'à la fin du pattern
        cur = max(0, min(int(cur_step), total))
        bar_end = min(total, (cur // num_steps + 1) * num_steps)
        self._positions = [
            ("Position courante", cur),
            ("Fin de la mesure courante", bar_end),
            ("Début du pattern", 0),
            ("Fin du pattern", total),
            ("Limiteur gauche", lim_left if lim_left is not None else 0),
            ("Limiteur droit", lim_right + 1 if lim_right is not None else total),
            ("Début de boucle", loop_start if loop_start is not None else 0),
            ("Fin de boucle", loop_end if loop_end is not None else total),
            (CUSTOM, None)]
        pos_labels = [label for label, _p in self._positions]

        self._labels = {}
        self._type_lb  = self._list("Type", [label for _k, label in TYPES], 70)
        self._cc_lb    = self._list("Contrôleur", CC_NUMBER_LABELS, 150)
        self._chan_lb  = self._list("Canal", CHANNELS, 150)
        self._from_sp  = self._spin("Valeur de départ", -8192, 8191)
        self._to_sp    = self._spin("Valeur d'arrivée", -8192, 8191)
        self._step_sp  = self._spin("Palier", 1, 16383)
        self._start_lb = self._list("Début", pos_labels, 150)
        self._start_tx = self._text("Début (bar:batt:tck)")
        self._end_lb   = self._list("Fin", pos_labels, 150)
        self._end_tx   = self._text("Fin (bar:batt:tck)")
        self._curve_lb = self._list("Courbe", [label for _k, label in CURVES], 70)

        self._ok_btn     = wx.Button(self, wx.ID_OK, "Ok")
        self._cancel_btn = wx.Button(self, wx.ID_CANCEL, "Annuler")
        self._ok_btn.SetDefault()
        buttons = wx.StdDialogButtonSizer()
        buttons.AddButton(self._ok_btn)
        buttons.AddButton(self._cancel_btn)
        buttons.Realize()

        columns = wx.BoxSizer(wx.HORIZONTAL)
        for group in ((self._type_lb, self._cc_lb, self._chan_lb, self._from_sp, self._to_sp,
                       self._step_sp),
                      (self._start_lb, self._start_tx, self._end_lb, self._end_tx,
                       self._curve_lb)):
            column = wx.BoxSizer(wx.VERTICAL)
            for w in group:
                if isinstance(w, wx.ListBox):            # liste : libellé au-dessus
                    column.Add(self._labels[w], 0, wx.BOTTOM, 2)
                    column.Add(w, 0, wx.EXPAND | wx.BOTTOM, 6)
                else:                                    # champ : libellé à gauche (26b4)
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
        self._kind = v["type"] if v["type"] in self._ranges else cs.CC
        self._type_lb.SetSelection([k for k, _l in TYPES].index(self._kind))
        self._cc_lb.SetSelection(max(0, min(127, v["cc_num"])))
        self._chan_lb.SetSelection(0 if channel is None else max(0, min(15, channel)) + 1)
        self._show_range(self._kind)
        curves = [k for k, _l in CURVES]
        self._curve_lb.SetSelection(curves.index(v["curve"]) if v["curve"] in curves else 0)
        limiters = lim_left is not None and lim_right is not None
        self._choose(self._start_lb, self._start_tx, 4 if limiters else 0)
        self._choose(self._end_lb, self._end_tx, 5 if limiters else 1)

        self._type_lb.Bind(wx.EVT_LISTBOX, self._on_type)
        self._start_lb.Bind(wx.EVT_LISTBOX, lambda e: self._on_pos_list(e, self._start_tx))
        self._end_lb.Bind(wx.EVT_LISTBOX, lambda e: self._on_pos_list(e, self._end_tx))
        self._start_tx.Bind(wx.EVT_TEXT, lambda e: self._to_custom(self._start_lb))
        self._end_tx.Bind(wx.EVT_TEXT, lambda e: self._to_custom(self._end_lb))
        for lb in (self._type_lb, self._cc_lb, self._chan_lb, self._start_lb, self._end_lb,
                   self._curve_lb):
            lb.Bind(wx.EVT_SET_FOCUS, self._show_list_cursor)
            lb.Bind(wx.EVT_LISTBOX_DCLICK, self._on_ok)       # Entrée dans une liste
        for w in self._labels:
            w.Bind(wx.EVT_CHAR_HOOK, self._on_field_key)
        self._ok_btn.Bind(wx.EVT_BUTTON, self._on_ok)
        self._update_enabled()
        self._type_lb.SetFocus()

    # ------------------------------------------------------------------
    # Construction : libellé créé juste avant chaque champ (lu par Orca)
    # ------------------------------------------------------------------

    def _named(self, name, make):
        label = wx.StaticText(self, label=f"{name} :")
        widget = make()
        widget.SetName(name)
        self._labels[widget] = label
        return widget

    def _list(self, name, choices, height):
        return self._named(name, lambda: wx.ListBox(
            self, choices=list(choices), style=wx.LB_SINGLE, size=(260, height)))

    def _spin(self, name, low, high):
        return self._named(name, lambda: wx.SpinCtrl(self, min=low, max=high, initial=0
                                                     if low <= 0 else low))

    def _text(self, name):
        return self._named(name, lambda: wx.TextCtrl(self, size=(120, -1)))

    # ------------------------------------------------------------------
    # Type et valeurs
    # ------------------------------------------------------------------

    def get_type(self):
        return TYPES[max(0, self._type_lb.GetSelection())][0]

    def _show_range(self, kind):
        """Bornes du type (S2) et ses valeurs gardées dans les trois champs."""
        lo, hi = cs.VALUE_RANGES[kind]
        v_from, v_to, step = self._ranges[kind]
        for sp, value in ((self._from_sp, v_from), (self._to_sp, v_to)):
            sp.SetRange(lo, hi)
            sp.SetValue(max(lo, min(hi, value)))
        self._step_sp.SetRange(1, hi - lo)
        self._step_sp.SetValue(max(1, min(hi - lo, step)))

    def _keep_range(self):
        self._ranges[self._kind] = (self._from_sp.GetValue(), self._to_sp.GetValue(),
                                    self._step_sp.GetValue())

    def _update_enabled(self):
        self._cc_lb.Enable(self.get_type() == cs.CC)

    def _on_type(self, event):
        """Autre type : valeurs du type quitté gardées, celles du nouveau
        type (bornes, valeurs gardées ou défauts) affichées."""
        event.Skip()
        kind = self.get_type()
        if kind != self._kind:
            self._keep_range()
            self._kind = kind
            self._show_range(kind)
        self._update_enabled()

    def _show_list_cursor(self, event):
        """Curseur GTK posé à l'arrivée du focus (§ 24d4, point 4)."""
        event.Skip()
        lb = event.GetEventObject()
        if lb.GetSelection() != wx.NOT_FOUND:
            select_with_cursor(lb, lb.GetSelection())

    # ------------------------------------------------------------------
    # Positions
    # ------------------------------------------------------------------

    def _choose(self, listbox, field, idx):
        listbox.SetSelection(idx)
        field.ChangeValue(self._bbt.fmt(self._positions[idx][1]))

    def _on_pos_list(self, event, field):
        event.Skip()
        value = self._positions[event.GetEventObject().GetSelection()][1]
        if value is not None:
            field.ChangeValue(self._bbt.fmt(value))

    @staticmethod
    def _to_custom(listbox):
        """Une frappe dans un champ : sa liste sur « Personnalisé »."""
        last = listbox.GetCount() - 1
        if listbox.GetSelection() != last:
            listbox.SetSelection(last)
            select_with_cursor(listbox, last)

    def _on_field_key(self, event):
        if event.ControlDown() and event.GetKeyCode() == ord("P"):
            if self._on_play_toggle:
                self._on_play_toggle()
            return
        event.Skip()

    def get_start(self):
        """Pas du début, ou None si le champ est invalide."""
        return self._bbt.parse(self._start_tx.GetValue())

    def get_end(self):
        """Pas de la fin (incluse), ou None si le champ est invalide."""
        return self._bbt.parse(self._end_tx.GetValue())

    # ------------------------------------------------------------------
    # Ok
    # ------------------------------------------------------------------

    def _on_ok(self, event=None):
        if self._validate():
            self.EndModal(wx.ID_OK)

    def _validate(self):
        start, end = self.get_start(), self.get_end()
        if start is None:
            return self._refuse("Début invalide : mesure:battement:tick, par exemple 1:1:1.",
                                self._start_tx)
        if end is None:
            return self._refuse("Fin invalide : mesure:battement:tick, par exemple 2:1:1.",
                                self._end_tx)
        if start >= end:                                  # S8 : le dialogue reste ouvert
            return self._refuse("La fin doit venir après le début.", self._end_tx)
        return True

    def _refuse(self, message, field):
        if self._bell is not None:
            self._bell()
        wx.MessageBox(message, self.TITLE, wx.OK | wx.ICON_WARNING, self)
        field.SetFocus()
        return False

    def get_channel(self):
        """None = canal de chaque piste, sinon 0-15."""
        sel = self._chan_lb.GetSelection()
        return None if sel in (wx.NOT_FOUND, 0) else sel - 1

    def get_values(self):
        self._keep_range()
        return {"type": self.get_type(), "cc_num": self._cc_lb.GetSelection(),
                "channel": self.get_channel(),
                "v_from": self._from_sp.GetValue(), "v_to": self._to_sp.GetValue(),
                "step": self._step_sp.GetValue(), "start": self.get_start(),
                "end": self.get_end(),
                "curve": CURVES[max(0, self._curve_lb.GetSelection())][0],
                "ranges": dict(self._ranges)}
