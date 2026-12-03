#python3
"""
    File: src/ui/dialogs_audio_process.py
    Dialogue d'un traitement audio du menu Traitement > Audio (Phase 9
    étape 6f1, docs/DESIGN.md § Phase 9 étape 6a, T5, T6) : Gain…,
    Normaliser…, Fondu / Enveloppe…. Construit à partir de la description
    des paramètres du paquet process (T1) :
    - choix énuméré → liste (« Type : », en tête) ; nombre réel → champ à
      virgule (SpinCtrlDouble, au pas de la description) ; entier → SpinCtrl ;
    - Ctrl+P ou F2 : préécouter / arrêter ; Ctrl+B : case Bypass (original ou
      résultat, à la même position) ; F3 / F4 : cases « Pistes visées
      muettes » / « en solo » (bascules exclusives, états propres au
      dialogue, rien de changé dans le pattern ni dans l'Undo) ; le focus
      reste en place (essai de 6f1) ; préécoute en boucle ;
    - Ctrl+L ou case « Boucle du pattern » (avenant 11h2 : la case montre
      l'état) : boucle du pattern On / Off ; F5 : Mutes / Solos du pattern
      retirés (comme dans la fenêtre principale, avec Undo ; préécoute
      relancée si elle jouait) ;
    - Ok applique, Annuler ou Échap ferme ; la préécoute s'arrête ;
      Annuler défait aussi la boucle et F5 du dialogue (11h2, la fenêtre).
    preview : objet de la fenêtre (mw_audio_process.AudioPreview) — toggle(
    params) → message, set_states(bypass, mute, solo), playing, poll(),
    close() ; None : pas de préécoute (tests).
    Accessibilité : libellé créé AVANT son champ (Orca), Entrée valide
    (bouton par défaut ; champ : EVT_TEXT_ENTER ; liste : EVT_LISTBOX_DCLICK),
    le clavier du dialogue ne prend que ses propres touches.
    Date: Sat, 28/11/2026
    Author: Coolbrother
"""
import wx

import process
from .gtk_listbox import select_with_cursor

POLL_MS = 200           # fin de la préécoute surveillée


class AudioProcessDialog(wx.Dialog):
    """Paramètres du traitement name ; values : valeurs de départ (dernières
    utilisées). get_params."""

    def __init__(self, parent, name, values=None, preview=None):
        super().__init__(parent, title=process.label_of(name))
        self._name, self._preview = name, preview
        self._desc = process.dialog_params(name)        # sans "dialog": False (7b1)
        values = dict(process.defaults(name), **(values or {}))
        self._fields = {}
        box = wx.BoxSizer(wx.VERTICAL)
        first = None
        for p in self._desc:
            ctrl = self._field(p, values[p["name"]], box)
            self._fields[p["name"]] = ctrl
            first = first or ctrl
        self._play = wx.Button(self, label="&Préécouter (Ctrl+P ou F2)")
        self._play.Bind(wx.EVT_BUTTON, lambda e: self.toggle_preview())
        self._bypass = wx.CheckBox(self, label="&Bypass : original (Ctrl+B)")
        self._mute = wx.CheckBox(self, label="Pistes visées &muettes (F3)")
        self._solo = wx.CheckBox(self, label="Pistes visées en &solo (F4)")
        # Boucle du pattern (avenant 11h2, essai de 11h1) : une case montre
        # l'état, comme les autres ; Ctrl+L ou la case la basculent
        self._loop = wx.CheckBox(self, label="B&oucle du pattern (Ctrl+L)")
        self._loop.Bind(wx.EVT_CHECKBOX, lambda e: self.toggle_loop())
        self._bypass.Bind(wx.EVT_CHECKBOX, lambda e: self._states_changed())
        self._mute.Bind(wx.EVT_CHECKBOX, lambda e: self._exclusive(self._mute))
        self._solo.Bind(wx.EVT_CHECKBOX, lambda e: self._exclusive(self._solo))
        state_lbl = wx.StaticText(self, label="Préécoute :")
        self._state = wx.TextCtrl(self, style=wx.TE_READONLY, size=(360, -1),
                                  value="arrêtée")
        self._state.SetName("Préécoute")
        shown = (self._play, self._bypass, self._mute, self._solo, self._loop,
                 state_lbl, self._state)
        for w in shown:
            box.Add(w, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 6)
        if preview is None:
            for w in shown:
                w.Hide()
        else:
            self._loop.SetValue(bool(getattr(preview, "looping", False)))
        sizer = wx.StdDialogButtonSizer()
        ok = wx.Button(self, wx.ID_OK, "OK")
        ok.SetDefault()
        sizer.AddButton(ok)
        sizer.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        sizer.Realize()
        box.Add(sizer, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizerAndFit(box)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        self.Bind(wx.EVT_WINDOW_DESTROY, self._on_destroy)
        self._timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, lambda e: self._poll(), self._timer)
        (first or ok).SetFocus()

    # ------------------------------------------------------------------
    # Champs
    # ------------------------------------------------------------------

    def _field(self, p, value, box):
        """Champ d'un paramètre, son libellé créé avant lui (Orca)."""
        if p["type"] == "choice":
            text = f"{p['label']} :"
            lbl = wx.StaticText(self, label=text)
            ctrl = wx.ListBox(self, choices=p["labels"], style=wx.LB_SINGLE, size=(360, 150))
            select_with_cursor(ctrl, p["choices"].index(value))
            ctrl.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.EndModal(wx.ID_OK))
        else:
            unit = f", en {p['unit']}" if p.get("unit") else ""
            text = f"{p['label']}{unit} ({self._num(p['min'])} à {self._num(p['max'])}) :"
            lbl = wx.StaticText(self, label=text)
            if p["type"] == "float":
                digits = max(0, len(f"{p['step']:g}".partition(".")[2]))
                ctrl = wx.SpinCtrlDouble(self, min=p["min"], max=p["max"], initial=value,
                                         inc=p["step"], style=wx.SP_ARROW_KEYS | wx.TE_PROCESS_ENTER)
                ctrl.SetDigits(digits)
            else:
                ctrl = wx.SpinCtrl(self, min=p["min"], max=p["max"], initial=int(value),
                                   style=wx.SP_ARROW_KEYS | wx.TE_PROCESS_ENTER)
            ctrl.Bind(wx.EVT_TEXT_ENTER, lambda e: self.EndModal(wx.ID_OK))
        ctrl.SetName(text.rstrip(" :"))
        box.Add(lbl, 0, wx.LEFT | wx.RIGHT | wx.TOP, 6)
        box.Add(ctrl, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
        return ctrl

    @staticmethod
    def _num(v):
        return f"{v:g}".replace(".", ",").replace("-", "−")

    def get_params(self):
        """Paramètres choisis {nom: valeur}."""
        out = {}
        for p in self._desc:
            ctrl = self._fields[p["name"]]
            if p["type"] == "choice":
                out[p["name"]] = p["choices"][max(0, ctrl.GetSelection())]
            elif p["type"] == "float":
                out[p["name"]] = round(float(ctrl.GetValue()), 6)
            else:
                out[p["name"]] = int(ctrl.GetValue())
        return out

    # ------------------------------------------------------------------
    # Préécoute
    # ------------------------------------------------------------------

    def states(self):
        """(bypass, muettes, solo) des cases."""
        return self._bypass.GetValue(), self._mute.GetValue(), self._solo.GetValue()

    def toggle_preview(self):
        """Ctrl+P : préécouter avec les réglages du moment, ou arrêter."""
        if self._preview is None:
            return
        self._preview.set_states(*self.states())
        msg = self._preview.toggle(self.get_params())
        self._show_state(msg)
        if self._preview.playing:
            self._timer.Start(POLL_MS)
        else:
            self._timer.Stop()

    def _show_state(self, msg):
        playing = self._preview is not None and self._preview.playing
        self._play.SetLabel("&Arrêter la préécoute (Ctrl+P ou F2)" if playing
                            else "&Préécouter (Ctrl+P ou F2)")
        if msg:
            self._state.SetValue(msg)

    def _poll(self):
        if self._preview is not None and not self._preview.poll():
            self._timer.Stop()
            self._show_state("terminée")

    def _exclusive(self, box):
        other = self._solo if box is self._mute else self._mute
        if box.GetValue():
            other.SetValue(False)
        self._states_changed()

    def _states_changed(self):
        if self._preview is not None:
            self._preview.set_states(*self.states())

    def toggle_box(self, box):
        """Ctrl+B, F3, F4 : bascule la case ; le focus reste où il est (essai
        de 6f1 : la préécoute fait entendre le changement)."""
        box.SetValue(not box.GetValue())
        if box is self._bypass:
            self._states_changed()
        else:
            self._exclusive(box)

    def toggle_loop(self):
        """Ctrl+L : boucle du pattern On / Off (avec Undo), préécoute relancée
        si elle jouait."""
        if self._preview is None:
            return
        self._preview.set_states(*self.states())
        self._show_state(self._preview.toggle_loop(self.get_params()))
        self._loop.SetValue(bool(getattr(self._preview, "looping", False)))
        self._sync_timer()

    def reset_mute_solo(self):
        """F5 : Mutes / Solos du pattern retirés (avec Undo), cases F3 / F4
        décochées, préécoute relancée si elle jouait."""
        if self._preview is None:
            return
        self._mute.SetValue(False)
        self._solo.SetValue(False)
        self._preview.set_states(*self.states())
        self._show_state(self._preview.reset_mute_solo(self.get_params()))
        self._sync_timer()

    def _sync_timer(self):
        if self._preview is not None and self._preview.playing:
            self._timer.Start(POLL_MS)
        else:
            self._timer.Stop()

    def _on_char_hook(self, event):
        """Ctrl+P / F2, Ctrl+B, F3, F4, Ctrl+L, F5 ; toute autre touche suit
        son chemin."""
        key = event.GetKeyCode()
        ctrl = event.ControlDown()
        plain = not (event.AltDown() or event.ShiftDown())
        if (ctrl and plain and key == ord("P")) or (not ctrl and plain and key == wx.WXK_F2):
            self.toggle_preview()          # F2 aussi : F2 / F3 / F4 d'une main (essai de 6f1)
        elif ctrl and plain and key == ord("B"):
            self.toggle_box(self._bypass)
        elif not ctrl and plain and key in (wx.WXK_F3, wx.WXK_F4):
            self.toggle_box(self._mute if key == wx.WXK_F3 else self._solo)
        elif ctrl and plain and key == ord("L"):
            self.toggle_loop()
        elif not ctrl and plain and key == wx.WXK_F5:
            self.reset_mute_solo()
        else:
            event.Skip()

    def _on_destroy(self, event):
        if event.GetEventObject() is self:
            self._timer.Stop()
            if self._preview is not None:
                self._preview.close()
        event.Skip()
