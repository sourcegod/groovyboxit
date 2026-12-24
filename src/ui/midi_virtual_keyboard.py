#python3
"""
    File: src/ui/midi_virtual_keyboard.py
    VirtualKeyboardMixin — clavier virtuel de MidiEditorWindow (Phase 6 étape 7f) :
    liste des 128 notes MIDI (« 36: C2 », 60 = C4 depuis la Phase 9 étape 29f2), lecture avec l'instrument (Pad/Kit/Patch) de
    la piste courante, raccourcis Haut/Bas (ListBox focus) et Alt+Numpad 2/8
    (global). Sert de source par défaut pour les insertions (étape 7g).
    Date: Fri, 24/07/2026
    Author: Coolbrother
"""
import wx
from audio.synth_engine import note_label
from rack import InstrumentType

# Une seule convention de noms, 60 = C4, libellé « 36: C2 » (Phase 9
# étape 29f2, § 29f1 Z2, Z3) : avant, le clavier virtuel et le filtre
# nommaient C0 = 0 et comptaient les notes à partir de 1 (60 = « 61: C5 »),
# une octave plus haut que la liste de l'éditeur (midi_display_name et
# midi_display_label retirés).


class VirtualKeyboardMixin:
    """Mixin MidiEditorWindow — clavier virtuel (étape 7f)."""

    def _build_vk_ui(self, panel, vbox):
        vk_label = wx.StaticText(panel, label="Clavier virtuel :")
        vbox.Add(vk_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 6)
        self._vk_lb = wx.ListBox(
            panel, choices=[note_label(i) for i in range(128)],
            style=wx.LB_SINGLE, size=(-1, 110)
        )
        vbox.Add(self._vk_lb, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        self._vk_lb.Bind(wx.EVT_LISTBOX, self._on_vk_listbox_select)
        # Entrée : sous GTK, la liste la prend (row-activated) avant
        # EVT_CHAR_HOOK ; Ctrl / Shift lus par wx.GetKeyState (Phase 9 étape
        # 29f2, § 29f1 Z4 ; recette de docs/accessibility_orca_gtk.md)
        self._vk_lb.Bind(wx.EVT_LISTBOX_DCLICK, self._on_vk_activate)
        self._vk_lb.SetSelection(self._vk_note)

    def _play_virtual_keyboard_note(self, midi):
        """Joue midi (note MIDI brute 0..127) avec l'instrument (Pad/Kit/Patch)
        de la piste courante. Silencieux si l'instrument ne supporte pas cette
        note (convention existante : SoundManager.play_note / bornes SYNTH)."""
        slot   = self._parent._rack.get_slot(self._parent._cur_slot)
        router = self._parent._router
        if slot.plays_notes:                         # synthé ou banque (17d1)
            if not router.synth_ready():
                router.load_slot_preview(self._parent._cur_slot)
                return
            router.synth.play(midi, maxtime_ms=500)
        elif slot.type == InstrumentType.KIT:
            if self._parent._snd.note_map:
                self._parent._snd.play_note(midi, 1.0)
            elif router.kit_synth and router.kit_synth.is_loaded():
                router.kit_synth.play(midi, maxtime_ms=500)

    def _on_vk_activate(self, evt=None):
        """Entrée sur le clavier virtuel : modificateurs lus au clavier."""
        self._vk_enter(wx.GetKeyState(wx.WXK_CONTROL), wx.GetKeyState(wx.WXK_SHIFT))

    def _vk_enter(self, ctrl, shift):
        """Entrée : insérer la note du clavier virtuel par la boîte
        d'insertion (Ctrl+Shift+N : note, durée, vélocité, gardées pour les
        insertions suivantes ; essai de 29f2 : pas l'édition de la ligne
        courante de la liste) ; Ctrl+Entrée : insérer sans avancer
        (Ctrl+U) ; Shift+Entrée : insérer puis avancer (Ctrl+I)."""
        if ctrl and not shift:
            self._quick_insert(False)
        elif shift and not ctrl:
            self._quick_insert(True)
        elif not ctrl:
            self._insert_dialog(follow=True)

    def _vk_move(self, delta):
        """Change la note du clavier virtuel de ±delta (demi-ton), borné 0..127,
        joue le résultat et l'annonce."""
        new_note = max(0, min(127, self._vk_note + delta))
        if new_note == self._vk_note:
            self._set_status("Clavier virtuel: déjà à la borne")
            return
        self._vk_note = new_note
        self._skip_vk_announce = True
        self._vk_lb.SetSelection(new_note)
        # SetSelection() seul ne déclenche pas toujours NAME_CHANGE côté AT-SPI ;
        # SetString() sur la ligne sélectionnée force Orca à l'annoncer
        # (cf. SPECS.md "Astuces d'accessibilité").
        self._vk_lb.SetString(new_note, note_label(new_note))
        self._play_virtual_keyboard_note(new_note)
        self._set_status(f"Clavier virtuel: ({note_label(new_note)})")

    def _on_vk_listbox_select(self, evt):
        idx = self._vk_lb.GetSelection()
        if idx == wx.NOT_FOUND:
            return
        self._vk_note = idx
        if self._skip_vk_announce:
            self._skip_vk_announce = False
            return
        self._play_virtual_keyboard_note(idx)
        self._set_status(f"Clavier virtuel: ({note_label(idx)})")
