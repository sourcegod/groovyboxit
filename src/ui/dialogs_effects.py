#python3
"""
    File: src/ui/dialogs_effects.py
    Dialogues des effets en temps réel : « Paramètres des Effets… »
    (EffectParamsDialog, Ctrl+F, Phase 9 étape 11h1 : voir sa docstring) et
    dialogue « Ajouter un effet… » (Ctrl+Shift+F, Phase 9 étape 11f1,
    docs/DESIGN.md § Phase 9 étape 11a, E7), comme dans Reaper ; interface
    provisoire :
    - liste des effets disponibles (registre du paquet effects, genre
      audio) ; Ajouter (bouton, Entrée ou double-clic sur la liste) met
      l'effet à la fin de la chaîne de la piste ;
    - liste des effets de la piste ; Supprimer (bouton ou Suppr sur la
      liste) ; Paramètres… (bouton, Entrée ou double-clic sur la liste :
      dialogue « Paramètres des Effets… », 11h1 ; son Ok compte pour une
      opération) ;
    - chaque ajout ou suppression s'entend tout de suite : apply(fx) reçoit
      la nouvelle description de la piste ;
    - Ok : history() donne les opérations dans l'ordre (titre, description
      après l'opération), la fenêtre pose un point d'Undo pour chacune ;
      Annuler ou Échap : la fenêtre remet la chaîne de l'ouverture.
    Accessibilité : libellé créé AVANT son champ (Orca) ; le résultat de
    chaque action s'écrit dans une ligne « Dernière action » (le focus ne
    bouge pas) ; lignes des listes changées sur place (Orca suit) ; Entrée
    hors de la liste des disponibles valide (Ok, bouton par défaut).
    Date: Wed, 02/12/2026
    Author: Coolbrother
"""
import wx

import effects
import track_effects
from .gtk_listbox import select_with_cursor


def _used_label(track):
    """Libellé de la liste des effets du dialogue d'ajout : « Effets de la
    &piste 3 : », ou « Effets du &Master : » (Phase 9 étape 14f1)."""
    if track == track_effects.MASTER:
        return "Effets du &Master :"
    return f"Effets de la &piste {track + 1} :"


def effect_label(name):
    """Libellé d'un effet ; son nom s'il est inconnu du registre."""
    return effects.label_of(name) if name in effects.names() else f"{name} (inconnu)"


class AddEffectDialog(wx.Dialog):
    """Chaîne de la piste track (fx : description de l'ouverture). apply :
    appelé à chaque changement avec la nouvelle description ; on_params :
    appelé par Paramètres… avec la position de l'effet choisi et la
    description courante, rend la nouvelle description ou None."""

    def __init__(self, parent, track, fx, apply=None, on_params=None, kind="audio"):
        super().__init__(parent, title=f"Ajouter un effet — {track_effects.fx_name(track)}")
        self._track = track
        self._fx = track_effects.normalize(fx)
        self._apply, self._on_params = apply, on_params
        self._names = effects.names(kind)
        self._history = []

        avail_lbl = wx.StaticText(self, label="Effets &disponibles :")
        self._avail = wx.ListBox(self, choices=[effects.label_of(n) for n in self._names],
                                 style=wx.LB_SINGLE, size=(320, 140))
        self._avail.SetName("Effets disponibles")
        add_btn = wx.Button(self, label="&Ajouter")
        used_lbl = wx.StaticText(self, label=_used_label(track))
        self._used = wx.ListBox(self, choices=[], style=wx.LB_SINGLE, size=(320, 140))
        self._used.SetName(f"Effets {track_effects.fx_of(track)}")
        remove_btn = wx.Button(self, label="&Supprimer")
        params_btn = wx.Button(self, label="Pa&ramètres…")
        note_lbl = wx.StaticText(self, label="Dernière action :")
        self._note = wx.TextCtrl(self, style=wx.TE_READONLY, size=(320, -1), value="aucune")
        self._note.SetName("Dernière action")

        sizer = wx.StdDialogButtonSizer()
        ok = wx.Button(self, wx.ID_OK, "OK")
        ok.SetDefault()
        sizer.AddButton(ok)
        sizer.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        sizer.Realize()

        box = wx.BoxSizer(wx.VERTICAL)
        for w in (avail_lbl, self._avail, add_btn, used_lbl, self._used):
            box.Add(w, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 6)
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(remove_btn, 0, wx.RIGHT, 6)
        row.Add(params_btn, 0)
        box.Add(row, 0, wx.LEFT | wx.RIGHT | wx.TOP, 6)
        for w in (note_lbl, self._note):
            box.Add(w, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 6)
        box.Add(sizer, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizerAndFit(box)

        add_btn.Bind(wx.EVT_BUTTON, lambda e: self.add_selected())
        self._avail.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.add_selected())
        remove_btn.Bind(wx.EVT_BUTTON, lambda e: self.remove_selected())
        params_btn.Bind(wx.EVT_BUTTON, lambda e: self.open_params())
        self._used.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.open_params())
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)

        if self._names:
            select_with_cursor(self._avail, 0)
        self._refresh(0 if self._fx["effects"] else None)
        self._avail.SetFocus()

    # ------------------------------------------------------------------
    # État
    # ------------------------------------------------------------------

    def fx(self):
        """Description courante de la piste (copie)."""
        return track_effects.normalize(self._fx)

    def history(self):
        """Opérations dans l'ordre : [(titre d'Undo, description après)]."""
        return list(self._history)

    def note(self):
        return self._note.GetValue()

    def _labels(self):
        return [effect_label(e["name"]) for e in self._fx["effects"]]

    def _refresh(self, select=None):
        """Lignes de la liste de la piste changées sur place (SetString,
        Append, Delete : Orca suit le changement)."""
        labels = self._labels()
        while self._used.GetCount() > len(labels):
            self._used.Delete(self._used.GetCount() - 1)
        while self._used.GetCount() < len(labels):
            self._used.Append("")
        for i, text in enumerate(labels):
            if self._used.GetString(i) != text:
                self._used.SetString(i, text)
        if select is not None and labels:
            select_with_cursor(self._used, max(0, min(len(labels) - 1, select)))

    def _changed(self, title, note):
        self._history.append((title, self.fx()))
        self._note.SetValue(note)
        if self._apply is not None:
            self._apply(self.fx())

    def selected_effect(self):
        i = self._used.GetSelection()
        return i if 0 <= i < len(self._fx["effects"]) else None

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def add(self, name):
        """Ajoute l'effet name à la fin de la chaîne ; rend sa position."""
        self._fx["effects"].append(track_effects.new_effect(name))
        index = len(self._fx["effects"]) - 1
        self._refresh(index)
        label = effects.label_of(name)
        self._changed(f"Effet ajouté : {label}, {track_effects.fx_name(self._track)}",
                      f"Ajouté : {label}, position {index + 1}")
        return index

    def add_selected(self):
        sel = self._avail.GetSelection()
        if 0 <= sel < len(self._names):
            return self.add(self._names[sel])
        return None

    def remove_selected(self):
        """Retire l'effet choisi dans la liste de la piste ; rend son nom."""
        i = self.selected_effect()
        if i is None:
            self._note.SetValue("Aucun effet à supprimer")
            return None
        effect = self._fx["effects"].pop(i)
        count = len(self._fx["effects"])
        self._refresh(min(i, count - 1) if count else None)
        label = effect_label(effect["name"])
        self._changed(f"Effet supprimé : {label}, {track_effects.fx_name(self._track)}",
                      f"Supprimé : {label}")
        return effect["name"]

    def open_params(self):
        """Paramètres… : on_params(position de l'effet choisi, description
        courante) ouvre « Paramètres des Effets… » et rend la description
        gardée par son Ok, ou None (Annuler, rien de changé) ; gardée, elle
        compte pour une opération (un point d'Undo à l'Ok de ce dialogue)
        (Phase 9 étape 11h1)."""
        i = self.selected_effect()
        if i is None:
            self._note.SetValue("Aucun effet choisi")
            return
        if self._on_params is None:
            return
        new = self._on_params(i, self.fx())
        if new is None:
            self._note.SetValue("Paramètres inchangés")
            if self._apply is not None:
                self._apply(self.fx())              # Annuler : ce dialogue fait foi
            return
        self._fx = track_effects.normalize(new)
        self._refresh(i)
        self._changed(f"Paramètres des effets, {track_effects.fx_name(self._track)}",
                      f"Paramètres changés : {effect_label(self._fx['effects'][i]['name'])}")

    def _on_char_hook(self, event):
        """Suppr sur la liste de la piste : Supprimer ; toute autre touche
        suit son chemin (Entrée de la liste des disponibles : double-clic)."""
        if event.GetKeyCode() in (wx.WXK_DELETE, wx.WXK_NUMPAD_DELETE) \
                and not (event.ControlDown() or event.AltDown() or event.ShiftDown()) \
                and wx.Window.FindFocus() is self._used:
            self.remove_selected()
            return
        event.Skip()


def number_text(v):
    """Nombre écrit à la française : « 0,8 », « −6 »."""
    return f"{v:g}".replace(".", ",").replace("-", "−")


def step_digits(p):
    """Chiffres après la virgule du pas d'un paramètre (0,05 → 2)."""
    return max(0, len(f"{p['step']:g}".partition(".")[2]))


def value_text(p, value):
    """Valeur d'un paramètre pour la liste : « 350 ms », « Saturation
    douce (tanh) »."""
    if p["type"] == "choice":
        return p["labels"][p["choices"].index(value)] if value in p["choices"] else str(value)
    unit = f" {p['unit']}" if p.get("unit") else ""
    return number_text(value) + unit


class EffectParamsDialog(wx.Dialog):
    """« Paramètres des Effets… » (Ctrl+F, Phase 9 étape 11h1,
    docs/DESIGN.md § Phase 9 étape 11a, E8) : chaîne de la piste track (fx :
    description de l'ouverture), effet index choisi au départ.
    - liste des effets de la piste (« (bypass) » après un effet contourné),
      liste des paramètres de l'effet choisi (« Temps : 350 ms ») ;
    - « Valeur » : SpinCtrlDouble au pas, aux bornes et au nom du paramètre
      (un choix — type de Distortion — : liste déroulante à sa place) ;
      « Valeur en texte » la reprend, saisie + Entrée la renvoie ;
    - chaque changement s'entend tout de suite : apply(fx) ;
    - Ctrl+B : bypass de l'effet choisi ; F9 : bypass de toute la chaîne
      (cases) ; Ctrl+P ou F2 : lecture / arrêt du pattern ; Ctrl+L : case
      « Boucle du pattern » (état de la boucle, actions["looping"]() ; essai
      de 11h1 : une case montre l'état, un bouton non) ; F3 / F4 : Mute / Solo exclusifs ; F5 : Mute et Solo
      réinitialisés (actions de la fenêtre : actions[nom]() → message) ;
    - Ok : la fenêtre pose un seul point d'Undo ; Annuler : description de
      l'ouverture rétablie par la fenêtre ;
    - note (Phase 9 étape 12d1, B2) : écrite dans « État » à l'ouverture
      (canal de banque partagé avec d'autres pistes).
    Accessibilité : libellé créé AVANT son champ (Orca) ; messages dans
    « État » (le focus ne bouge pas) ; Entrée dans « Valeur » valide (Ok)."""

    def __init__(self, parent, track, fx, index=0, apply=None, actions=None, note=""):
        super().__init__(parent, title=f"Paramètres des effets — {track_effects.fx_name(track)}")
        self._track = track
        self._fx = track_effects.normalize(fx)
        self._apply = apply
        self._actions = actions or {}
        self._desc = []                 # paramètres de l'effet choisi

        fx_lbl = wx.StaticText(self, label=f"&Effets {track_effects.fx_of(track)} :")
        self._effects = wx.ListBox(self, choices=[], style=wx.LB_SINGLE, size=(340, 110))
        self._effects.SetName(f"Effets {track_effects.fx_of(track)}")
        par_lbl = wx.StaticText(self, label="&Paramètres :")
        self._params = wx.ListBox(self, choices=[], style=wx.LB_SINGLE, size=(340, 120))
        self._params.SetName("Paramètres")
        val_lbl = wx.StaticText(self, label="&Valeur :")
        self._spin = wx.SpinCtrlDouble(self, min=0, max=1, initial=0, inc=1,
                                       style=wx.SP_ARROW_KEYS | wx.TE_PROCESS_ENTER)
        self._choice = wx.Choice(self, choices=[])
        txt_lbl = wx.StaticText(self, label="Valeur en &texte :")
        self._text = wx.TextCtrl(self, style=wx.TE_PROCESS_ENTER, size=(200, -1))
        self._text.SetName("Valeur en texte")
        self._bypass = wx.CheckBox(self, label="&Bypass de l'effet (Ctrl+B)")
        self._chain_bypass = wx.CheckBox(self, label="Bypass de la &chaîne (F9)")
        self._play = wx.Button(self, label="&Lecture / Arrêt (Ctrl+P ou F2)")
        self._loop = wx.CheckBox(self, label="B&oucle du pattern (Ctrl+L)")
        state_lbl = wx.StaticText(self, label="État :")
        self._state = wx.TextCtrl(self, style=wx.TE_READONLY, size=(340, -1), value="")
        self._state.SetName("État")

        sizer = wx.StdDialogButtonSizer()
        ok = wx.Button(self, wx.ID_OK, "OK")
        ok.SetDefault()
        sizer.AddButton(ok)
        sizer.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        sizer.Realize()

        box = wx.BoxSizer(wx.VERTICAL)
        for w in (fx_lbl, self._effects, par_lbl, self._params, val_lbl, self._spin,
                  self._choice, txt_lbl, self._text, self._bypass, self._chain_bypass,
                  self._play, self._loop, state_lbl, self._state):
            box.Add(w, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 6)
        box.Add(sizer, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(box)

        self._effects.Bind(wx.EVT_LISTBOX, lambda e: self.select_effect(self._effects.GetSelection()))
        self._params.Bind(wx.EVT_LISTBOX, lambda e: self.select_param(self._params.GetSelection()))
        self._params.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self._value_widget().SetFocus())
        self._spin.Bind(wx.EVT_SPINCTRLDOUBLE, lambda e: self._on_spin())
        self._spin.Bind(wx.EVT_TEXT_ENTER, lambda e: self.EndModal(wx.ID_OK))
        self._choice.Bind(wx.EVT_CHOICE, lambda e: self._on_choice())
        self._text.Bind(wx.EVT_TEXT_ENTER, lambda e: self.apply_text())
        self._bypass.Bind(wx.EVT_CHECKBOX, lambda e: self._set_effect_bypass(self._bypass.GetValue()))
        self._chain_bypass.Bind(wx.EVT_CHECKBOX,
                                lambda e: self._set_chain_bypass(self._chain_bypass.GetValue()))
        self._play.Bind(wx.EVT_BUTTON, lambda e: self.action("play"))
        self._loop.Bind(wx.EVT_CHECKBOX, lambda e: self.action("loop"))
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)

        self._chain_bypass.SetValue(self._fx["bypass"])
        self._sync_loop()
        self._refresh_effects()
        count = len(self._fx["effects"])
        self.select_effect(max(0, min(count - 1, index)) if count else None)
        if note:                        # canal de banque partagé (Phase 9 étape 12d1, B2)
            self._state.SetValue(note)
        self.Fit()
        self._effects.SetFocus()

    # ------------------------------------------------------------------
    # État
    # ------------------------------------------------------------------

    def fx(self):
        return track_effects.normalize(self._fx)

    def state(self):
        return self._state.GetValue()

    def effect_index(self):
        i = self._effects.GetSelection()
        return i if 0 <= i < len(self._fx["effects"]) else None

    def param_index(self):
        i = self._params.GetSelection()
        return i if 0 <= i < len(self._desc) else None

    def _effect(self):
        i = self.effect_index()
        return None if i is None else self._fx["effects"][i]

    def _effect_line(self, e):
        return effect_label(e["name"]) + (" (bypass)" if e["bypass"] else "")

    def _param_line(self, p):
        return f"{p['label']} : {value_text(p, self._effect()['params'].get(p['name']))}"

    @staticmethod
    def _set_lines(listbox, lines):
        """Lignes changées sur place (Orca suit le changement)."""
        while listbox.GetCount() > len(lines):
            listbox.Delete(listbox.GetCount() - 1)
        while listbox.GetCount() < len(lines):
            listbox.Append("")
        for i, text in enumerate(lines):
            if listbox.GetString(i) != text:
                listbox.SetString(i, text)

    def _refresh_effects(self):
        self._set_lines(self._effects, [self._effect_line(e) for e in self._fx["effects"]])

    def _changed(self, msg=None):
        if msg is not None:
            self._state.SetValue(msg)
        if self._apply is not None:
            self._apply(self.fx())

    # ------------------------------------------------------------------
    # Choix de l'effet et du paramètre
    # ------------------------------------------------------------------

    def select_effect(self, index):
        """Effet choisi : ses paramètres listés, le premier choisi."""
        if index is not None and 0 <= index < len(self._fx["effects"]):
            select_with_cursor(self._effects, index)
            e = self._fx["effects"][index]
            known = e["name"] in effects.names()
            self._desc = effects.params_of(e["name"]) if known else []
            self._bypass.Enable(True)
            self._bypass.SetValue(e["bypass"])
            if not known:
                self._state.SetValue(f"{effect_label(e['name'])} : paramètres figés")
        else:
            self._desc = []
            self._bypass.Enable(False)
            self._bypass.SetValue(False)
            self._state.SetValue("Aucun effet sur la piste")
        self._set_lines(self._params, [self._param_line(p) for p in self._desc])
        self.select_param(0 if self._desc else None)

    def select_param(self, index):
        """Paramètre choisi : « Valeur » à ses bornes, son pas et son nom."""
        p = self._desc[index] if index is not None and 0 <= index < len(self._desc) else None
        numeric = p is None or p["type"] != "choice"
        self._spin.Show(numeric)
        self._choice.Show(not numeric)
        self._text.Enable(p is not None and numeric)
        self._spin.Enable(p is not None)
        if p is None:
            self._text.SetValue("")
            self.Layout()
            return
        select_with_cursor(self._params, index)
        value = self._effect()["params"].get(p["name"], p["default"])
        if numeric:
            self._spin.SetDigits(step_digits(p))
            self._spin.SetRange(p["min"], p["max"])
            self._spin.SetIncrement(p["step"])
            self._spin.SetValue(value)
            unit = f", en {p['unit']}" if p.get("unit") else ""
            self._spin.SetName(f"{p['label']}{unit} ({number_text(p['min'])} à "
                               f"{number_text(p['max'])})")
            self._text.SetValue(number_text(value))
        else:
            self._choice.Set(p["labels"])
            self._choice.SetSelection(p["choices"].index(value))
            self._choice.SetName(p["label"])
            self._text.SetValue("")
        self.Layout()

    def _value_widget(self):
        p = self._cur_param()
        return self._choice if p is not None and p["type"] == "choice" else self._spin

    def _cur_param(self):
        i = self.param_index()
        return None if i is None else self._desc[i]

    # ------------------------------------------------------------------
    # Changements
    # ------------------------------------------------------------------

    def set_value(self, value):
        """Valeur du paramètre choisi (vérifiée) : liste, champs et son mis à
        jour ; rend la valeur gardée. ValueError si refusée."""
        p, e = self._cur_param(), self._effect()
        if p is None:
            raise ValueError("Aucun paramètre choisi")
        if p["type"] == "float":                     # au pas affiché par « Valeur »
            value = round(float(value), step_digits(p))
        value = effects.check_value(e["name"], p["name"], value)
        e["params"][p["name"]] = value
        i = self.param_index()
        self._params.SetString(i, self._param_line(p))
        if p["type"] == "choice":
            self._choice.SetSelection(p["choices"].index(value))
        else:
            if abs(self._spin.GetValue() - value) > 1e-9:
                self._spin.SetValue(value)
            self._text.SetValue(number_text(value))
        self._changed(f"{p['label']} : {value_text(p, value)}")
        return value

    def _on_spin(self):
        p = self._cur_param()
        if p is not None:
            value = round(float(self._spin.GetValue()), 6)
            self.set_value(int(value) if p["type"] == "int" else value)

    def _on_choice(self):
        p = self._cur_param()
        i = self._choice.GetSelection()
        if p is not None and 0 <= i < len(p["choices"]):
            self.set_value(p["choices"][i])

    def apply_text(self):
        """Entrée dans « Valeur en texte » : la valeur saisie (virgule ou
        point) renvoyée au paramètre ; refusée : bip et message."""
        raw = self._text.GetValue().strip().replace(",", ".").replace("−", "-")
        try:
            return self.set_value(float(raw))
        except ValueError as exc:
            wx.Bell()
            p = self._cur_param()
            if p is not None and p["type"] != "choice":
                self._state.SetValue(f"Valeur refusée : de {number_text(p['min'])} "
                                     f"à {number_text(p['max'])}")
            else:
                self._state.SetValue(str(exc))
            return None

    def _set_effect_bypass(self, flag):
        e = self._effect()
        if e is None:
            return
        e["bypass"] = bool(flag)
        self._bypass.SetValue(e["bypass"])
        self._effects.SetString(self.effect_index(), self._effect_line(e))
        self._changed(f"{effect_label(e['name'])} : {'bypass' if flag else 'actif'}")

    def _set_chain_bypass(self, flag):
        self._fx["bypass"] = bool(flag)
        self._chain_bypass.SetValue(self._fx["bypass"])
        self._changed(f"Effets {track_effects.fx_of(self._track)} : "
                      f"{'bypass' if flag else 'actifs'}")

    def toggle_effect_bypass(self):
        """Ctrl+B : bypass de l'effet choisi seulement."""
        e = self._effect()
        if e is not None:
            self._set_effect_bypass(not e["bypass"])

    def toggle_chain_bypass(self):
        """F9 : bypass de toute la chaîne."""
        self._set_chain_bypass(not self._fx["bypass"])

    def _sync_loop(self):
        """Case « Boucle du pattern » à l'état de la boucle (actions
        ["looping"]() ; sans elle, case grisée)."""
        looping = self._actions.get("looping")
        self._loop.Enable(looping is not None)
        self._loop.SetValue(bool(looping()) if looping is not None else False)

    def action(self, name):
        """Action de la fenêtre (lecture, boucle, Mute / Solo) ; son message
        dans « État »."""
        fn = self._actions.get(name)
        if fn is None:
            return
        msg = fn()
        if msg:
            self._state.SetValue(msg)
        if name == "loop":
            self._sync_loop()

    def _on_char_hook(self, event):
        """Ctrl+B, F9, Ctrl+P / F2, Ctrl+L, F3, F4, F5 ; toute autre touche
        suit son chemin."""
        key = event.GetKeyCode()
        ctrl = event.ControlDown()
        plain = not (event.AltDown() or event.ShiftDown())
        if not plain:
            event.Skip()
        elif ctrl and key == ord("B"):
            self.toggle_effect_bypass()
        elif ctrl and key == ord("P") or not ctrl and key == wx.WXK_F2:
            self.action("play")
        elif ctrl and key == ord("L"):
            self.action("loop")
        elif not ctrl and key == wx.WXK_F9:
            self.toggle_chain_bypass()
        elif not ctrl and key in (wx.WXK_F3, wx.WXK_F4, wx.WXK_F5):
            self.action({wx.WXK_F3: "mute", wx.WXK_F4: "solo", wx.WXK_F5: "reset"}[key])
        else:
            event.Skip()
