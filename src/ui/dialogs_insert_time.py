#python3
"""
    File: src/ui/dialogs_insert_time.py
    Dialogue « Insérer des mesures vides » (Phase 9 étape 24d1,
    docs/DESIGN.md § Phase 9 étape 24a1 I2), comme « Insert Time/Measures »
    de Sonar, dans son ordre de Tab : positions connues et champ Position,
    Nombre (liste et champ), Unités, cases « Décaler », Ok / Annuler.

    Accessibilité : pas de crochet de touches sur le dialogue (Entrée
    cassée sur les boutons) ; Entrée dans un champ = bouton par défaut
    (Ok) ; Entrée dans une liste (« activate » de GTK) = Ok aussi ; Échap
    = Annuler (natif) ; Ctrl+P par un crochet sur chaque champ ; une liste
    remplit son champ, une frappe dans le champ remet la liste sur
    « Personnalisé » (curseur par select_with_cursor).
    Date: Sat, 19/12/2026
    Author: Coolbrother
"""
import wx

import time_insert
from .dialogs_temporal import BBTHelper
from .gtk_listbox import select_with_cursor

CUSTOM = "Personnalisé"
COUNTS = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32)
UNIT_LABELS = (("Mesures", time_insert.MEASURES), ("Battements", time_insert.BEATS),
               ("Ticks", time_insert.TICKS), ("Secondes", time_insert.SECONDS),
               ("Frames", time_insert.FRAMES))


class InsertTimeDialog(wx.Dialog):
    """Insertion > Insérer des mesures vides… ; get_position (pas, 0 à la
    fin du pattern), get_count, get_unit, get_events, get_shift_marks,
    get_shift_tempos."""

    TITLE = "Insérer des mesures vides"

    def __init__(self, parent, num_bars, num_beats, num_steps, cur_step,
                 lim_left=None, lim_right=None, loop_start=None, loop_end=None,
                 on_play_toggle=None, bell=None):
        super().__init__(parent, title=self.TITLE)
        total = num_bars * num_steps
        self._total = total
        self._on_play_toggle = on_play_toggle
        self._bell = bell
        spb = max(1, num_steps // max(1, num_beats))
        self._bbt = BBTHelper(num_steps, spb, total + 1)     # jusqu'à la fin du pattern
        cur = max(0, min(int(cur_step), total))
        self._positions = [
            ("Position courante", cur),
            ("Début du pattern", 0),
            ("Fin du pattern", total),
            ("Limiteur gauche", lim_left if lim_left is not None else 0),
            ("Limiteur droit", lim_right + 1 if lim_right is not None else total),
            ("Début de boucle", loop_start if loop_start is not None else 0),
            ("Fin de boucle", loop_end if loop_end is not None else total),
            (CUSTOM, None)]
        self._count_values = [str(n) for n in COUNTS] + [CUSTOM]

        pos_label = wx.StaticText(self, label="&Position d'insertion :")
        self._pos_list = wx.ListBox(self, choices=[label for label, _v in self._positions],
                                    style=wx.LB_SINGLE, size=(-1, 140))
        pos_field_label = wx.StaticText(self, label="Pos&ition (bar:beat:tick) :")
        self._pos_ctrl = wx.TextCtrl(self, size=(140, -1))
        count_label = wx.StaticText(self, label="&Nombre :")
        self._count_list = wx.ListBox(self, choices=self._count_values, style=wx.LB_SINGLE,
                                      size=(-1, 140))
        count_field_label = wx.StaticText(self, label="No&mbre à insérer :")
        self._count_ctrl = wx.TextCtrl(self, size=(80, -1))
        unit_label = wx.StaticText(self, label="&Unités :")
        self._unit_list = wx.ListBox(self, choices=[label for label, _u in UNIT_LABELS],
                                     style=wx.LB_SINGLE, size=(-1, 100))
        self._events_cb = wx.CheckBox(self, label="&Événements des pistes")
        self._marks_cb = wx.CheckBox(self, label="Décaler la &boucle et les limiteurs")
        self._tempos_cb = wx.CheckBox(self, label="Décaler les &tempos")
        self._events_cb.SetValue(True)

        self._ok_btn = wx.Button(self, wx.ID_OK, "Ok")
        self._cancel_btn = wx.Button(self, wx.ID_CANCEL, "Annuler")
        self._ok_btn.SetDefault()
        buttons = wx.StdDialogButtonSizer()
        buttons.AddButton(self._ok_btn)
        buttons.AddButton(self._cancel_btn)
        buttons.Realize()

        vbox = wx.BoxSizer(wx.VERTICAL)
        for w, flag in ((pos_label, 0), (self._pos_list, wx.EXPAND), (pos_field_label, 0),
                        (self._pos_ctrl, wx.EXPAND), (count_label, 0),
                        (self._count_list, wx.EXPAND), (count_field_label, 0),
                        (self._count_ctrl, wx.EXPAND), (unit_label, 0),
                        (self._unit_list, wx.EXPAND), (self._events_cb, 0),
                        (self._marks_cb, 0), (self._tempos_cb, 0)):
            vbox.Add(w, 0, flag | wx.LEFT | wx.RIGHT | wx.TOP, 6)
        vbox.Add(buttons, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(vbox)

        # valeurs de départ : position courante, 1, Mesures
        self._pos_ctrl.ChangeValue(self._bbt.fmt(cur))
        self._count_ctrl.ChangeValue("1")
        self._pos_list.SetSelection(0)
        self._count_list.SetSelection(0)
        self._unit_list.SetSelection(0)
        self.Fit()

        self._pos_list.Bind(wx.EVT_LISTBOX, self._on_pos_list)
        self._count_list.Bind(wx.EVT_LISTBOX, self._on_count_list)
        self._pos_ctrl.Bind(wx.EVT_TEXT, lambda e: self._to_custom(self._pos_list))
        self._count_ctrl.Bind(wx.EVT_TEXT, lambda e: self._to_custom(self._count_list))
        for lst in (self._pos_list, self._count_list, self._unit_list):
            lst.Bind(wx.EVT_LISTBOX_DCLICK, self._on_ok)        # Entrée dans une liste
        for w in (self._pos_list, self._pos_ctrl, self._count_list, self._count_ctrl,
                  self._unit_list, self._events_cb, self._marks_cb, self._tempos_cb):
            w.Bind(wx.EVT_CHAR_HOOK, self._on_field_key)
        self._ok_btn.Bind(wx.EVT_BUTTON, self._on_ok)
        self._pos_list.SetFocus()

    # ------------------------------------------------------------------
    # Listes et champs
    # ------------------------------------------------------------------

    def _on_pos_list(self, event=None):
        value = self._positions[self._pos_list.GetSelection()][1]
        if value is not None:
            self._pos_ctrl.ChangeValue(self._bbt.fmt(value))

    def _on_count_list(self, event=None):
        text = self._count_values[self._count_list.GetSelection()]
        if text != CUSTOM:
            self._count_ctrl.ChangeValue(text)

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

    # ------------------------------------------------------------------
    # Ok
    # ------------------------------------------------------------------

    def _on_ok(self, event=None):
        if self._validate():
            self.EndModal(wx.ID_OK)

    def _validate(self):
        if self.get_position() is None:
            return self._refuse("Position invalide : mesure:battement:tick, par exemple 3:1:1.")
        if self.get_count() is None:
            return self._refuse("Nombre à insérer invalide : un entier de 1 ou plus.")
        if not (self.get_events() or self.get_shift_marks() or self.get_shift_tempos()):
            return self._refuse("Rien à décaler : cocher au moins une case.")
        return True

    def _refuse(self, message):
        if self._bell is not None:
            self._bell()
        wx.MessageBox(message, self.TITLE, wx.OK | wx.ICON_WARNING, self)
        return False

    # ------------------------------------------------------------------
    # Valeurs
    # ------------------------------------------------------------------

    def get_position(self):
        """Pas du point d'insertion (0 … fin du pattern), ou None."""
        return self._bbt.parse(self._pos_ctrl.GetValue())

    def get_count(self):
        """Nombre entier ≥ 1, ou None."""
        try:
            n = int(self._count_ctrl.GetValue().strip())
        except ValueError:
            return None
        return n if n >= 1 else None

    def get_unit(self):
        return UNIT_LABELS[max(0, self._unit_list.GetSelection())][1]

    def get_unit_label(self, count=None):
        label = UNIT_LABELS[max(0, self._unit_list.GetSelection())][0].lower()
        return label[:-1] if count == 1 else label

    def get_events(self):
        return self._events_cb.GetValue()

    def get_shift_marks(self):
        return self._marks_cb.GetValue()

    def get_shift_tempos(self):
        return self._tempos_cb.GetValue()
