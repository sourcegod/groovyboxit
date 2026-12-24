#python3
"""
    File: tests/test_midi_editor_window.py
    Tests unitaires — MidiEditorWindow._toggle_track_solo/_toggle_track_mute
    (Phase 6 étape 7c). Utilise un objet factice (duck-typing) au lieu d'un
    vrai wx.Frame : ces méthodes sont de la pure orchestration (get_effective_tracks
    + TrackRouter.toggle_* + refresh + status), sans logique wx propre à tester.
    Date: Fri, 17/07/2026
    Author: Coolbrother
"""
import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import ui.midi_editor_window as mew
from track_editor import TrackEditor


class _FakeStatusCtrl:
    def __init__(self):
        self.last = None

    def SetString(self, idx, msg):
        self.last = msg


class _FakeRouter:
    def __init__(self, num_tracks=8):
        self._mutes = [False] * num_tracks
        self._solos = [False] * num_tracks

    cuts = 0                              # coupures des notes (Phase 8 étape 6b1)

    def cut_all_notes(self):
        self.cuts += 1

    def toggle_track_mute(self, track_idx):
        self._mutes[track_idx] = not self._mutes[track_idx]
        return self._mutes[track_idx]

    def toggle_track_solo(self, track_idx):
        self._solos[track_idx] = not self._solos[track_idx]
        return self._solos[track_idx]


class _FakePlayer:
    def __init__(self, cur_track=0):
        self._cur_track = cur_track


class _FakeParent:
    def __init__(self):
        self._track_editor = TrackEditor()
        self._player       = _FakePlayer()
        self._router       = _FakeRouter()
        self.refresh_calls = 0
        self.mix_undos     = []          # (titre, key) — Phase 7 étape 13b1

    def _refresh_track_list(self):
        self.refresh_calls += 1

    def _add_mix_undo(self, title, key=None):
        self.mix_undos.append((title, key))


class _FakeMidiEditorWindow:
    """Objet minimal exposant les vraies méthodes de MidiEditorWindow."""
    _set_status          = mew.MidiEditorWindow._set_status
    _set_midi_status     = mew.MidiEditorWindow._set_midi_status
    _toggle_track_solo   = mew.MidiEditorWindow._toggle_track_solo
    _toggle_track_mute   = mew.MidiEditorWindow._toggle_track_mute

    def __init__(self):
        self._parent           = _FakeParent()
        self._status_ctrl      = _FakeStatusCtrl()
        self._midi_status_ctrl = _FakeStatusCtrl()


# ---------------------------------------------------------------------------
# Solo — piste courante (pas de multi-sélection)
# ---------------------------------------------------------------------------

def test_toggle_solo_current_track_on():
    win = _FakeMidiEditorWindow()
    win._parent._player._cur_track = 2
    win._toggle_track_solo()
    assert win._parent._router._solos == [False, False, True, False, False, False, False, False]
    assert win._status_ctrl.last == "Piste 3: Solo On"
    assert win._parent.mix_undos == [("Solo piste 3", None)]
    assert win._parent.refresh_calls == 1


def test_toggle_solo_current_track_off_on_second_call():
    win = _FakeMidiEditorWindow()
    win._toggle_track_solo()
    win._toggle_track_solo()
    assert win._parent._router._solos[0] is False
    assert win._status_ctrl.last == "Piste 1: Solo Off"


# ---------------------------------------------------------------------------
# Solo — pistes sélectionnées (multi-sélection active)
# ---------------------------------------------------------------------------

def test_toggle_solo_multi_selection():
    win = _FakeMidiEditorWindow()
    te = win._parent._track_editor
    te.select_one(0)
    te.toggle_track(2)   # sélection = {0, 2}
    win._toggle_track_solo()
    assert win._parent._router._solos[0] is True
    assert win._parent._router._solos[2] is True
    assert win._parent._router._solos[1] is False
    assert win._status_ctrl.last == "Pistes 1, 3: Solo basculé"
    assert win._parent.mix_undos == [("Solo pistes 1, 3", None)]


# ---------------------------------------------------------------------------
# Mute — piste courante et multi-sélection
# ---------------------------------------------------------------------------

def test_toggle_mute_current_track_on():
    win = _FakeMidiEditorWindow()
    win._parent._player._cur_track = 1
    win._toggle_track_mute()
    assert win._parent._router._mutes[1] is True
    assert win._status_ctrl.last == "Piste 2: Mute On"
    assert win._parent.mix_undos == [("Mute piste 2", None)]
    assert win._parent.refresh_calls == 1


def test_toggle_mute_multi_selection():
    win = _FakeMidiEditorWindow()
    te = win._parent._track_editor
    te.select_one(1)
    te.toggle_track(3)   # sélection = {1, 3}
    win._toggle_track_mute()
    assert win._parent._router._mutes[1] is True
    assert win._parent._router._mutes[3] is True
    assert win._status_ctrl.last == "Pistes 2, 4: Mute basculé"
    assert win._parent.mix_undos == [("Mute pistes 2, 4", None)]


def test_toggle_mute_and_solo_are_independent():
    win = _FakeMidiEditorWindow()
    win._toggle_track_mute()
    win._toggle_track_solo()
    assert win._parent._router._mutes[0] is True
    assert win._parent._router._solos[0] is True
    # une entrée d'Undo par bascule, avant le changement (Phase 7 étape 13b1)
    assert win._parent.mix_undos == [("Mute piste 1", None), ("Solo piste 1", None)]


# ---------------------------------------------------------------------------
# _set_midi_status — statut MIDI live, distinct de _set_status
# ---------------------------------------------------------------------------

def test_set_midi_status_updates_dedicated_ctrl_not_status_ctrl():
    win = _FakeMidiEditorWindow()
    win._set_midi_status("Note On  Canal 1  Note 60 (C4)  Vel 100")
    assert win._midi_status_ctrl.last == "Note On  Canal 1  Note 60 (C4)  Vel 100"
    assert win._status_ctrl.last is None


# ---------------------------------------------------------------------------
# _event_label — Ctrl+1 (MODE_NOTES) garde l'ancien format ; Ctrl+2 (MODE_ALL)
# utilise le nouveau format "index: position, canal, type, numéro, val1, val2"
# (décidé avec l'utilisateur le 2026-09-15 : canal = numéro de piste, Bend
# inchangé, vélocité conservée en plus pour les notes — voir
# project_event_list_window_todo).
# ---------------------------------------------------------------------------

from rack import InstrumentType
from pattern import ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH
from audio.synth_engine import midi_to_note_name


class _FakeLabelPattern:
    def __init__(self, num_steps=16, num_beats=4):
        self._num_steps = num_steps
        self._num_beats = num_beats


class _FakeLabelPlayer:
    def __init__(self):
        self._pattern = _FakeLabelPattern()


class _FakeSlot:
    def __init__(self, type_):
        self.type = type_


class _FakeLabelRouter:
    """kb_notes_play : gamme de lecture du pattern ; la gamme du jeu en direct
    (kb_notes_input) est une octave plus bas, comme dans l'appli (base 36
    contre racine 48 par défaut) : l'éditeur doit nommer les notes jouées
    (Phase 8 étape 15c2)."""
    def __init__(self, slot_type=InstrumentType.SYNTH, kb_notes_play=None):
        self._kb_notes_play = list(kb_notes_play or [])
        self.kb_notes_input = [n - 12 for n in self._kb_notes_play]

    def playback_kb_notes(self):
        return list(self._kb_notes_play)

    def slot_for_track(self, track_idx):
        return 0


class _FakeLabelRack:
    def __init__(self, slot_type=InstrumentType.SYNTH):
        self._slot = _FakeSlot(slot_type)

    def get_slot(self, slot_idx):
        return self._slot


class _FakeLabelParent:
    def __init__(self, slot_type=InstrumentType.SYNTH, kb_notes_play=None):
        self._player = _FakeLabelPlayer()
        self._router = _FakeLabelRouter(slot_type, kb_notes_play)
        self._rack   = _FakeLabelRack(slot_type)


class _FakeEventLabelWindow:
    """Objet minimal exposant les vraies méthodes de formatage de MidiEditorWindow."""
    MODE_NOTES           = mew.MidiEditorWindow.MODE_NOTES
    MODE_ALL             = mew.MidiEditorWindow.MODE_ALL
    _event_label         = mew.MidiEditorWindow._event_label
    _event_label_notes   = mew.MidiEditorWindow._event_label_notes
    _event_label_all     = mew.MidiEditorWindow._event_label_all
    _note_text           = mew.MidiEditorWindow._note_text           # 29f2 (Z3)
    _event_note_name     = mew.MidiEditorWindow._event_note_name
    _bbt_str             = mew.MidiEditorWindow._bbt_str
    _pad_name            = lambda self, pad: f"Pad{pad+1:02d}"

    def __init__(self, view_mode=None, slot_type=InstrumentType.SYNTH, kb_notes_play=None):
        self._parent    = _FakeLabelParent(slot_type, kb_notes_play)
        self._view_mode = self.MODE_ALL if view_mode is None else view_mode

    def _grid_plays_notes(self, track_idx):
        return self._parent._rack.get_slot(0).type in (InstrumentType.SYNTH,
                                                       InstrumentType.BANK)

    def _grid_note_of(self, ev):
        kb = self._parent._router.playback_kb_notes()
        return kb[ev["pad"]] if ev["pad"] < len(kb) else None


def _note_ev(track=0, pad=60, vel=100, dur=500, etype=ETYPE_PATCH, channel=0):
    return {"type": "note", "etype": etype, "track": track, "bar": 0, "step": 0,
            "pad": pad, "vel": vel, "dur": dur, "channel": channel}


def test_event_label_mode_notes_keeps_old_format():
    win = _FakeEventLabelWindow(view_mode=mew.MidiEditorWindow.MODE_NOTES)
    ev  = {"type": "note", "etype": ETYPE_GRID, "track": 0, "bar": 0, "step": 0,
           "pad": 3, "vel": 100, "dur": 500}
    label = win._event_label(0, ev)
    assert label == win._event_label_notes(ev)
    assert "Canal" not in label   # ancien format : pas de champ "Canal"


def test_event_label_mode_all_uses_new_format():
    win = _FakeEventLabelWindow(view_mode=mew.MidiEditorWindow.MODE_ALL)
    ev  = _note_ev()
    assert win._event_label(0, ev) == win._event_label_all(0, ev)


def test_event_label_all_note_patch_format():
    win  = _FakeEventLabelWindow()
    ev   = _note_ev(track=0, pad=60, vel=100, dur=500, channel=0)
    assert win._event_label_all(0, ev) == \
        "  1: 1:1:1, Canal 1, Note, 60: C4, Durée 500ms, Vel 100"            # 29f2 (Z3)


def test_event_label_all_note_selected_marks_line():
    win = _FakeEventLabelWindow()
    ev  = _note_ev()
    assert win._event_label_all(0, ev, selected=True).startswith("* 1: ")


def test_event_label_all_note_canal_is_real_channel():
    """Canal = TapeEvent.channel réel (Phase 7 étape 1i), indépendant de la piste."""
    win = _FakeEventLabelWindow()
    ev  = _note_ev(track=4, channel=9)
    assert "Canal 10" in win._event_label_all(0, ev)

def test_event_label_all_note_canal_defaults_to_zero():
    win = _FakeEventLabelWindow()
    ev  = _note_ev(track=4)
    del ev["channel"]   # simule un event_info sans champ "channel" (défensif)
    assert "Canal 1" in win._event_label_all(0, ev)


def test_event_label_all_note_index_is_list_position():
    win = _FakeEventLabelWindow()
    ev  = _note_ev()
    assert win._event_label_all(3, ev).strip().startswith("4:")


def test_event_label_all_cc1_shows_modulation_wheel_name():
    """CC#1 (Mod Wheel) n'a plus de branche "mod" séparée depuis l'étape 5f :
    il s'affiche comme un CC générique, avec son nom standard MIDI 1.0."""
    win = _FakeEventLabelWindow()
    assert win._event_label_all(0, _cc_ev(cc_num=1, value=90, channel=2)) == \
        "  1: 1:1:1, Canal 3, CC, Numéro 1 (Modulation Wheel), Valeur 90"


def test_event_label_all_bend_format():
    """Phase 7 étape 6d1 : même format que les autres types (index, canal)."""
    win = _FakeEventLabelWindow()
    ev  = {"type": "bend", "track": 0, "bar": 0, "step": 0, "value": 500, "channel": 3}
    assert win._event_label_all(0, ev) == "  1: 1:1:1, Canal 4, Pitch Bend, Valeur +500"


def test_event_label_all_bend_negative_value():
    win = _FakeEventLabelWindow()
    ev  = {"type": "bend", "track": 0, "bar": 0, "step": 0, "value": -8192, "channel": 0}
    assert win._event_label_all(4, ev) == "  5: 1:1:1, Canal 1, Pitch Bend, Valeur -8192"


# ---------------------------------------------------------------------------
# Labels CC générique / Program Change (Phase 7 étape 4n)
# ---------------------------------------------------------------------------

def _cc_ev(track=0, cc_num=74, value=90, channel=0):
    return {"type": "cc", "track": track, "bar": 0, "step": 0,
            "cc_num": cc_num, "value": value, "channel": channel}


def _pgm_ev(track=0, program=41, channel=0):
    return {"type": "pgm", "track": track, "bar": 0, "step": 0,
            "program": program, "channel": channel}


def test_event_label_all_cc_known_controller_shows_name():
    win = _FakeEventLabelWindow()
    assert win._event_label_all(0, _cc_ev(cc_num=74, value=90)) == \
        "  1: 1:1:1, Canal 1, CC, Numéro 74 (Brightness), Valeur 90"


def test_event_label_all_cc_unknown_controller_shows_number_only():
    win = _FakeEventLabelWindow()
    assert win._event_label_all(0, _cc_ev(cc_num=3, value=10)) == \
        "  1: 1:1:1, Canal 1, CC, Numéro 3, Valeur 10"


def test_event_label_all_cc_uses_real_channel_not_track():
    """CC générique vit dans _tape : vrai canal, pas le numéro de piste en
    substitut comme pour mod/bend."""
    win = _FakeEventLabelWindow()
    assert "Canal 10" in win._event_label_all(0, _cc_ev(track=4, channel=9))


def test_event_label_all_cc_channel_defaults_to_zero():
    win = _FakeEventLabelWindow()
    ev  = _cc_ev(track=4)
    del ev["channel"]
    assert "Canal 1" in win._event_label_all(0, ev)


def test_event_label_all_cc_selected_marks_line():
    win = _FakeEventLabelWindow()
    assert win._event_label_all(0, _cc_ev(), selected=True).startswith("* 1: ")


def test_event_label_all_pgm_melodic_shows_gm_patch_name():
    win = _FakeEventLabelWindow()
    assert win._event_label_all(0, _pgm_ev(program=41)) == \
        "  1: 1:1:1, Canal 1, Program Change, Program 41 (Viola)"     # numéro réel


def test_event_label_all_pgm_channel_10_shows_gm2_drumkit_name():
    """Canal 10 (0-indexé 9) = percussion GM : table des kits GM2."""
    win = _FakeEventLabelWindow()
    assert win._event_label_all(0, _pgm_ev(program=25, channel=9)) == \
        "  1: 1:1:1, Canal 10, Program Change, Program 25 (TR-808 Kit)"


def test_event_label_all_pgm_unnamed_drumkit_shows_number_only():
    win = _FakeEventLabelWindow()
    assert win._event_label_all(0, _pgm_ev(program=1, channel=9)) == \
        "  1: 1:1:1, Canal 10, Program Change, Program 1"


def test_event_label_all_pgm_index_is_list_position():
    win = _FakeEventLabelWindow()
    assert win._event_label_all(3, _pgm_ev()).strip().startswith("4:")


def test_note_text_patch_is_number_and_name():
    """« 36: C2 » (Phase 9 étape 29f2, § 29f1 Z3)."""
    win = _FakeEventLabelWindow()
    assert win._note_text({"etype": ETYPE_PATCH, "pad": 36, "track": 0}) == "36: C2"


def test_note_text_kit_is_pad_and_name():
    win = _FakeEventLabelWindow()
    assert win._note_text({"etype": ETYPE_KIT, "pad": 3, "track": 0}) == "Pad 4: Pad04"


def test_note_text_grid_of_a_note_track_shows_the_note_and_the_pad():
    win = _FakeEventLabelWindow(slot_type=InstrumentType.SYNTH, kb_notes_play=[48, 50, 52])
    ev  = {"etype": ETYPE_GRID, "pad": 1, "track": 0}
    assert win._note_text(ev) == "50: D3  Pad 2"                 # jouée, pas 38 (jeu en direct)
    assert win._note_text(ev, sep=", ") == "50: D3, Pad 2"


def test_note_text_grid_of_a_bank_track_shows_the_note():
    """Banque (et SFZ) : la note jouée, plus le nom du pad (Z1)."""
    win = _FakeEventLabelWindow(slot_type=InstrumentType.BANK, kb_notes_play=[36, 38])
    ev  = {"etype": ETYPE_GRID, "pad": 0, "track": 0}
    assert win._note_text(ev) == "36: C2  Pad 1"
    assert win._event_note_name(ev) == "C2"


def test_note_text_grid_line_without_a_note():
    win = _FakeEventLabelWindow(slot_type=InstrumentType.SYNTH, kb_notes_play=[48])
    ev  = {"etype": ETYPE_GRID, "pad": 5, "track": 0}
    assert win._note_text(ev) == "Pad 6" and win._event_note_name(ev) == "Pad 6"


def test_note_text_grid_kit_is_the_pad():
    win = _FakeEventLabelWindow(slot_type=InstrumentType.KIT)
    ev  = {"etype": ETYPE_GRID, "pad": 2, "track": 0}
    assert win._note_text(ev) == "Pad 3: Pad03"


def test_note_text_unnamed_pad():
    win = _FakeEventLabelWindow(slot_type=InstrumentType.KIT)
    win._pad_name = lambda pad: f"Pad_{pad+1:02d}"
    assert win._note_text({"etype": ETYPE_GRID, "pad": 2, "track": 0}) == "Pad 3"


# ---------------------------------------------------------------------------
# _announce_event_selected — Shift+↑/↓ en liste plate (MODE_ALL) : nom/valeur
# + position + nombre d'événements sélectionnés (équivalent flat de
# _announce_note, sans regroupement par offset) — voir
# project_event_list_window_todo.
# ---------------------------------------------------------------------------

class _FakeAnnounceWindow:
    _announce_event_selected = mew.MidiEditorWindow._announce_event_selected
    _event_note_name         = mew.MidiEditorWindow._event_note_name
    _bbt_str                 = mew.MidiEditorWindow._bbt_str
    _set_status              = mew.MidiEditorWindow._set_status
    _sel_status_suffix       = mew.MidiEditorWindow._sel_status_suffix

    def __init__(self, events, selected_indices=()):
        self._events           = events
        self._selected_indices = set(selected_indices)
        self._status_ctrl      = _FakeStatusCtrl()
        self._parent           = _FakeLabelParent()


def test_announce_event_selected_note_shows_name_and_selection_count():
    ev  = _note_ev(pad=60, etype=ETYPE_PATCH)
    win = _FakeAnnounceWindow([ev], selected_indices={0})
    win._announce_event_selected(0)
    assert win._status_ctrl.last == f"({midi_to_note_name(60)})  1:1:1  [1 sél.]"


def test_announce_event_selected_note_no_suffix_when_nothing_selected():
    ev  = _note_ev(pad=60, etype=ETYPE_PATCH)
    win = _FakeAnnounceWindow([ev])
    win._announce_event_selected(0)
    assert win._status_ctrl.last == f"({midi_to_note_name(60)})  1:1:1"


def test_announce_event_selected_cc_shows_type_and_value():
    ev  = {"type": "mod", "track": 0, "bar": 0, "step": 0, "value": 64}
    win = _FakeAnnounceWindow([ev], selected_indices={0, 1})
    win._announce_event_selected(0)
    assert win._status_ctrl.last == "Mod:64  1:1:1  [2 sél.]"


# ---------------------------------------------------------------------------
# _select_move_up_flat / _select_move_down_flat — ancrage sur l'événement de
# départ (bug signalé : le tout premier événement, index 1, restait toujours
# désélectionné — la première pression de Shift+↓/↑ sautait directement sur
# l'événement suivant/précédent sans jamais sélectionner le point de départ).
# ---------------------------------------------------------------------------

class _FakeFlatEventLb:
    def SetSelection(self, idx):
        pass


class _FakeFlatPlayer:
    def __init__(self):
        self.offsets = []

    def _go_to_offset(self, offset):
        self.offsets.append(offset)


class _FakeFlatParent:
    def __init__(self):
        self._player = _FakeFlatPlayer()


class _FakeFlatMidiEditor:
    def __init__(self, cur_idx):
        self._cur_idx = cur_idx


class _FakeFlatSelectWindow:
    _select_move_up_flat   = mew.MidiEditorWindow._select_move_up_flat
    _select_move_down_flat = mew.MidiEditorWindow._select_move_down_flat
    _toggle_note_selection = mew.MidiEditorWindow._toggle_note_selection
    _navigate_to           = mew.MidiEditorWindow._navigate_to
    _select_move_flat      = mew.MidiEditorWindow._select_move_flat        # 25b3
    _extend_selection      = mew.MidiEditorWindow._extend_selection
    _apply_selection       = mew.MidiEditorWindow._apply_selection

    def _announce_later(self, fn, *args):        # annonce différée (25b2) : immédiate ici
        fn(*args)

    def __init__(self, n_events, cur_idx=0, selected=()):
        self._events                 = [{"offset": i} for i in range(n_events)]
        self._midi_editor            = _FakeFlatMidiEditor(cur_idx)
        self._selected_indices       = set(selected)
        self._event_lb               = _FakeFlatEventLb()
        self._parent                 = _FakeFlatParent()
        self._skip_listbox_announce  = False
        self.play_calls              = []

    def _play_single_at(self, idx):
        self.play_calls.append(idx)

    def _update_label(self, idx):
        pass

    def _sync_lims_from_selection(self):
        pass

    def _announce_event_selected(self, idx):
        pass


# wx.CallAfter (annonce Orca) exige un wx.App "courant" au sens de wx.GetApp()
# — la fixture session conftest.wx_app en crée un, mais d'autres fichiers de
# tests instancient/détruisent leur propre wx.App(False) localement, ce qui
# laisse wx.GetApp() à None selon l'ordre d'exécution complet de la suite.
# On neutralise CallAfter (exécution synchrone) pour rendre ces tests
# indépendants de cet état global fragile.
@pytest.fixture
def sync_call_after(monkeypatch):
    monkeypatch.setattr(mew.wx, "CallAfter", lambda fn, *a, **kw: fn(*a, **kw))


def test_select_move_down_flat_first_press_selects_current_without_moving(sync_call_after):
    win = _FakeFlatSelectWindow(n_events=3, cur_idx=0)
    win._select_move_down_flat()
    assert win._selected_indices == {0}
    assert win._midi_editor._cur_idx == 0
    assert win.play_calls == [0]


def test_select_move_down_flat_extends_after_anchor(sync_call_after):
    # modèle de la liste des pistes (25b3) : la 1re frappe prend la ligne du
    # curseur sans bouger, la 2e avance ; départ déjà sélectionné : la plage
    # désélectionne
    win = _FakeFlatSelectWindow(n_events=3, cur_idx=0, selected={0, 1})
    win._select_move_down_flat()
    assert win._selected_indices == {1} and win._midi_editor._cur_idx == 0
    win._select_move_down_flat()
    assert win._selected_indices == set()
    assert win._midi_editor._cur_idx == 1


def test_select_move_down_flat_repeated_selects_all_including_first(sync_call_after):
    win = _FakeFlatSelectWindow(n_events=3, cur_idx=0)
    win._select_move_down_flat()
    win._select_move_down_flat()
    win._select_move_down_flat()
    assert win._selected_indices == {0, 1, 2}


def test_select_move_up_flat_first_press_selects_current_without_moving(sync_call_after):
    win = _FakeFlatSelectWindow(n_events=3, cur_idx=2)
    win._select_move_up_flat()
    assert win._selected_indices == {2}
    assert win._midi_editor._cur_idx == 2


def test_select_move_up_flat_extends_after_anchor(sync_call_after):
    win = _FakeFlatSelectWindow(n_events=3, cur_idx=2, selected={0})
    win._select_move_up_flat()                  # 1re frappe : ligne du curseur (25b3)
    win._select_move_up_flat()
    assert win._selected_indices == {0, 1, 2}
    assert win._midi_editor._cur_idx == 1


# ---------------------------------------------------------------------------
# _dialog_note_choices — présélection du listbox « Note » dans le dialog
# d'édition (Entrée sur un événement). Doit refléter la même convention
# pad/note que _event_note_name/_event_pitch_number : bug signalé où GRID
# traitait "pad" comme une note MIDI brute (0-127) au lieu d'un index de pad,
# désynchronisant la présélection (ex. note affichée "A3" dans la liste, mais
# un autre item présélectionné dans le dialog) — voir project_event_list_window_todo.
# ---------------------------------------------------------------------------

class _FakeDialogPattern:
    def __init__(self, num_pads=16):
        self._num_pads = num_pads


class _FakeDialogChoicesWindow:
    _dialog_note_choices = mew.MidiEditorWindow._dialog_note_choices
    _note_text           = mew.MidiEditorWindow._note_text           # 29f2 (Z3)
    _pad_names_list      = mew.MidiEditorWindow._pad_names_list
    _pad_name            = lambda self, pad: f"Pad{pad+1:02d}"

    def __init__(self, slot_type=InstrumentType.SYNTH, kb_notes_play=None):
        self._parent = _FakeLabelParent(slot_type, kb_notes_play)
        self._slot_type, self._kb = slot_type, list(kb_notes_play or [])

    # Phase 9 étape 5b1 : piste à notes → 128 notes, note jouée présélectionnée
    def _grid_plays_notes(self, track_idx):
        return self._slot_type in (InstrumentType.SYNTH, InstrumentType.BANK,
                                   InstrumentType.SFZ)

    def _grid_note_of(self, ev):
        return self._kb[ev["pad"]] if ev["pad"] < len(self._kb) else None


def test_dialog_note_choices_patch_is_raw_midi_note():
    win = _FakeDialogChoicesWindow()
    ev  = {"etype": ETYPE_PATCH, "pad": 57, "track": 0}
    choices, sel = win._dialog_note_choices(ev, _FakeDialogPattern())
    assert sel == 57
    assert len(choices) == 128
    assert midi_to_note_name(57) in choices[57]


def test_dialog_note_choices_kit_is_pad_index():
    win = _FakeDialogChoicesWindow()
    ev  = {"etype": ETYPE_KIT, "pad": 3, "track": 0}
    choices, sel = win._dialog_note_choices(ev, _FakeDialogPattern())
    assert sel == 3
    assert len(choices) == 128
    assert "Pad04" in choices[3]


def test_dialog_note_choices_grid_synth_resolves_real_note():
    win = _FakeDialogChoicesWindow(slot_type=InstrumentType.SYNTH, kb_notes_play=[48, 50, 52])
    ev  = {"etype": ETYPE_GRID, "pad": 1, "track": 0}
    choices, sel = win._dialog_note_choices(ev, _FakeDialogPattern(num_pads=3))
    # Phase 9 étape 5b1 : 128 notes, la note jouée (15c2) présélectionnée
    assert len(choices) == 128 and sel == 50
    assert midi_to_note_name(50) in choices[50]


def test_dialog_note_choices_grid_kit_uses_pad_name():
    win = _FakeDialogChoicesWindow(slot_type=InstrumentType.KIT)
    ev  = {"etype": ETYPE_GRID, "pad": 2, "track": 0}
    choices, sel = win._dialog_note_choices(ev, _FakeDialogPattern(num_pads=16))
    assert sel == 2
    assert "Pad03" in choices[2]


def test_dialog_note_choices_grid_clamped_to_num_pads():
    win = _FakeDialogChoicesWindow(slot_type=InstrumentType.KIT)
    ev  = {"etype": ETYPE_GRID, "pad": 999, "track": 0}
    choices, sel = win._dialog_note_choices(ev, _FakeDialogPattern(num_pads=16))
    assert sel == 15
    assert len(choices) == 16


# ---------------------------------------------------------------------------
# Correctif accessibilité (2026-09-15) — Haut/Bas non annoncé par Orca sous
# SetSelection() programmatique (EVT_CHAR_HOOK) : MODE_ALL (Ctrl+2, liste
# plate) doit laisser GTK naviguer nativement (evt.Skip()) au lieu d'appeler
# _move_up_in_group/_move_down_in_group ; MODE_NOTES (Ctrl+1, piano roll)
# garde la navigation groupée programmatique (clamp dans l'accord, différent
# du pas-à-pas natif). Voir project_event_list_window_todo.
# ---------------------------------------------------------------------------

import wx


class _FakeNavKeyEvent:
    def __init__(self, key, ctrl=False, shift=False, alt=False):
        self._key   = key
        self._ctrl  = ctrl
        self._shift = shift
        self._alt   = alt
        self.skipped = False

    def GetKeyCode(self):    return self._key
    def GetUnicodeKey(self): return self._key
    def ControlDown(self):   return self._ctrl
    def ShiftDown(self):     return self._shift
    def AltDown(self):       return self._alt
    def Skip(self):          self.skipped = True


class _FakeVkLb:
    def __init__(self, has_focus=False, sel=1, count=3):
        self._has_focus, self._sel, self._count = has_focus, sel, count

    def HasFocus(self):
        return self._has_focus

    def GetSelection(self):                      # ligne du milieu : pas de borne (25b3)
        return self._sel

    def GetCount(self):
        return self._count


class _FakeNavWindow:
    """Objet minimal exposant _on_key ; suffisant pour atteindre la branche
    ↑/↓ sans dépendre des branches précédentes (Ctrl+1/2, ←/→, Shift+←/→
    court-circuitent toutes sur ctrl/shift/key avant de toucher self.*)."""
    MODE_NOTES = mew.MidiEditorWindow.MODE_NOTES
    MODE_ALL   = mew.MidiEditorWindow.MODE_ALL
    _on_key    = mew.MidiEditorWindow._on_key

    def __init__(self, view_mode, vk_focus=False):
        self._parent    = _FakeKeyParent()
        self._vk_lb     = _FakeVkLb(vk_focus)
        self._event_lb  = _FakeVkLb()
        self._view_mode = view_mode
        self.up_in_group_calls   = 0
        self.down_in_group_calls = 0

    def _move_up_in_group(self):
        self.up_in_group_calls += 1

    def _move_down_in_group(self):
        self.down_in_group_calls += 1


def test_on_key_up_mode_all_skips_native_navigation():
    win = _FakeNavWindow(view_mode=mew.MidiEditorWindow.MODE_ALL)
    evt = _FakeNavKeyEvent(key=wx.WXK_UP)
    win._on_key(evt)
    assert evt.skipped is True
    assert win.up_in_group_calls == 0


def test_on_key_down_mode_all_skips_native_navigation():
    win = _FakeNavWindow(view_mode=mew.MidiEditorWindow.MODE_ALL)
    evt = _FakeNavKeyEvent(key=wx.WXK_DOWN)
    win._on_key(evt)
    assert evt.skipped is True
    assert win.down_in_group_calls == 0


def test_on_key_up_mode_notes_uses_group_navigation_not_native():
    win = _FakeNavWindow(view_mode=mew.MidiEditorWindow.MODE_NOTES)
    evt = _FakeNavKeyEvent(key=wx.WXK_UP)
    win._on_key(evt)
    assert win.up_in_group_calls == 1
    assert evt.skipped is False


def test_on_key_down_mode_notes_uses_group_navigation_not_native():
    win = _FakeNavWindow(view_mode=mew.MidiEditorWindow.MODE_NOTES)
    evt = _FakeNavKeyEvent(key=wx.WXK_DOWN)
    win._on_key(evt)
    assert win.down_in_group_calls == 1
    assert evt.skipped is False


def test_on_key_up_virtual_keyboard_focus_always_skips_regardless_of_mode():
    win = _FakeNavWindow(view_mode=mew.MidiEditorWindow.MODE_NOTES, vk_focus=True)
    evt = _FakeNavKeyEvent(key=wx.WXK_UP)
    win._on_key(evt)
    assert evt.skipped is True
    assert win.up_in_group_calls == 0


# ---------------------------------------------------------------------------
# _on_listbox_select — MODE_ALL synchronise le playhead et joue la note
# (déclenché par la navigation native ci-dessus ou un clic) ; MODE_NOTES
# inchangé (pas de synchro/lecture depuis ce handler, comme avant ce
# correctif) ; le flag _skip_listbox_announce coupe tout court-circuit.
# ---------------------------------------------------------------------------

class _FakeSelectEventLb:
    def __init__(self, selection):
        self._selection = selection

    def GetSelection(self):
        return self._selection


class _FakeSelectMidiEditor:
    def __init__(self):
        self._cur_idx = None


class _FakeSelectPlayer:
    def __init__(self):
        self.offsets = []

    def _go_to_offset(self, offset):
        self.offsets.append(offset)


class _FakeSelectParent:
    def __init__(self):
        self._player = _FakeSelectPlayer()


class _FakeSelectWindow:
    MODE_NOTES = mew.MidiEditorWindow.MODE_NOTES
    MODE_ALL   = mew.MidiEditorWindow.MODE_ALL
    _on_listbox_select = mew.MidiEditorWindow._on_listbox_select

    def __init__(self, view_mode, events, selection, skip_announce=False):
        self._view_mode             = view_mode
        self._events                = events
        self._event_lb              = _FakeSelectEventLb(selection)
        self._midi_editor           = _FakeSelectMidiEditor()
        self._skip_listbox_announce = skip_announce
        self._parent                = _FakeSelectParent()
        self.play_calls             = []
        self.announce_calls         = []

    def _play_single_at(self, idx):
        self.play_calls.append(idx)

    def _announce_event(self, idx):
        self.announce_calls.append(idx)

    def _announce_later(self, fn, *args):        # annonce différée (25b2) : immédiate ici
        fn(*args)


def test_on_listbox_select_mode_all_syncs_playhead_and_plays_note():
    win = _FakeSelectWindow(mew.MidiEditorWindow.MODE_ALL,
                             events=[{"offset": 5}], selection=0)
    win._on_listbox_select(None)
    assert win._parent._player.offsets == [5.0]
    assert win.play_calls == [0]
    assert win.announce_calls == [0]
    assert win._midi_editor._cur_idx == 0


def test_on_listbox_select_mode_notes_does_not_sync_or_play():
    win = _FakeSelectWindow(mew.MidiEditorWindow.MODE_NOTES,
                             events=[{"offset": 5}], selection=0)
    win._on_listbox_select(None)
    assert win._parent._player.offsets == []
    assert win.play_calls == []
    assert win.announce_calls == [0]   # annonce déjà existante avant ce correctif


def test_on_listbox_select_skip_flag_suppresses_side_effects_and_resets():
    win = _FakeSelectWindow(mew.MidiEditorWindow.MODE_ALL,
                             events=[{"offset": 5}], selection=0, skip_announce=True)
    win._on_listbox_select(None)
    assert win._parent._player.offsets == []
    assert win.play_calls == []
    assert win.announce_calls == []
    assert win._skip_listbox_announce is False   # flag consommé
    assert win._midi_editor._cur_idx == 0        # _cur_idx mis à jour malgré tout


def test_on_listbox_select_not_found_returns_early():
    win = _FakeSelectWindow(mew.MidiEditorWindow.MODE_ALL,
                             events=[{"offset": 5}], selection=wx.NOT_FOUND)
    win._on_listbox_select(None)
    assert win._midi_editor._cur_idx is None
    assert win.play_calls == []
    assert win.announce_calls == []


# ---------------------------------------------------------------------------
# Grille courante (étape 7d) — _grid_idx vit sur le player, pas sur Pattern
# (régression : une version précédente lisait/écrivait _parent._player._pattern._grid_idx)
# ---------------------------------------------------------------------------

class _FakeGridPattern:
    def __init__(self, num_steps=16, num_beats=4, bpm=100):
        self._num_steps = num_steps
        self._num_beats = num_beats
        self._bpm       = bpm

    def resolution(self):                  # pas par ronde (Phase 7 étape 20b1)
        return self._num_steps * 4 / self._num_beats


class _FakeGridPlayer:
    def __init__(self, grid_idx):
        self._pattern  = _FakeGridPattern()
        self._grid_idx = grid_idx


class _FakeGridParent:
    def __init__(self, grid_idx):
        self._player     = _FakeGridPlayer(grid_idx)
        self.undo_titles = []

    def _add_undo(self, title):
        self.undo_titles.append(title)

    def _pop_last_undo(self):
        self.undo_titles.pop()


class _FakeGridWindow:
    """Objet minimal exposant les méthodes de grille de MidiEditorWindow."""
    _set_status       = mew.MidiEditorWindow._set_status
    _add_undo         = mew.MidiEditorWindow._add_undo
    _grid_value_steps = mew.MidiEditorWindow._grid_value_steps
    _grid_value_ms    = mew.MidiEditorWindow._grid_value_ms
    _show_grid_value  = mew.MidiEditorWindow._show_grid_value
    _change_grid_idx  = mew.MidiEditorWindow._change_grid_idx
    _SNAP_NOTE_NAMES  = mew.MidiEditorWindow._SNAP_NOTE_NAMES

    def __init__(self, grid_idx):
        self._parent      = _FakeGridParent(grid_idx)
        self._status_ctrl = _FakeStatusCtrl()


def test_grid_value_steps_reads_player_grid_idx_not_pattern():
    from pattern import Pattern
    win = _FakeGridWindow(grid_idx=10)   # "1/16"
    assert win._grid_value_steps() == Pattern.grid_step_size(10, 16)


def test_show_grid_value_reports_current_grid_and_note_name():
    win = _FakeGridWindow(grid_idx=10)   # "1/16" → snap 16 → Double croche
    win._show_grid_value()
    assert win._status_ctrl.last == "Grille: 1/16, Double croche"


def test_change_grid_idx_updates_player_not_pattern():
    win = _FakeGridWindow(grid_idx=10)
    win._change_grid_idx(1)
    assert win._parent._player._grid_idx == 11
    assert not hasattr(win._parent._player._pattern, "_grid_idx")
    assert win._parent.undo_titles == ["Grille : 1/16 → 1/24"]


def test_change_grid_idx_clamped_at_upper_bound():
    from pattern import Pattern
    win = _FakeGridWindow(grid_idx=len(Pattern.GRID_RESOLUTIONS) - 1)
    win._change_grid_idx(1)
    assert win._status_ctrl.last == "Grille: déjà à la borne"
    assert win._parent.undo_titles == []


def test_change_grid_idx_clamped_at_lower_bound():
    win = _FakeGridWindow(grid_idx=0)
    win._change_grid_idx(-1)
    assert win._status_ctrl.last == "Grille: déjà à la borne"
    assert win._parent.undo_titles == []


# ---------------------------------------------------------------------------
# Filtre d'événements MIDI (étape 8a-8/8a-10) — _apply_filter_result()
# ---------------------------------------------------------------------------

class _FakeFilterPlayer:
    def __init__(self):
        self._event_filter_state = None


class _FakeFilterParent:
    def __init__(self):
        self._player = _FakeFilterPlayer()


class _FakeFilterWindow:
    """Objet minimal exposant _apply_filter_result ; _refresh_labels et
    _sync_lims_from_selection sont des fakes (leur logique propre est déjà
    couverte par test_select_all/test_deselect_all)."""
    _set_status          = mew.MidiEditorWindow._set_status
    _apply_filter_result = mew.MidiEditorWindow._apply_filter_result

    def __init__(self):
        self._parent           = _FakeFilterParent()
        self._status_ctrl      = _FakeStatusCtrl()
        self._events           = [1, 2, 3, 4]   # contenu peu importe, seuls les indices comptent
        self._selected_indices = set()
        self.refresh_calls     = 0
        self.sync_calls        = 0

    def _refresh_labels(self):
        self.refresh_calls += 1

    def _sync_lims_from_selection(self):
        self.sync_calls += 1


def test_apply_filter_result_apply_replaces_selection():
    win = _FakeFilterWindow()
    win._selected_indices = {0}
    criteria = {"etype_filter": "note"}
    win._apply_filter_result("apply", {1, 2}, criteria)
    assert win._selected_indices == {1, 2}
    assert win.refresh_calls == 1
    assert win.sync_calls == 0            # limiteurs laissés (29c1, essai)
    assert win._parent._player._event_filter_state is criteria
    assert "2 événement" in win._status_ctrl.last


def test_apply_filter_result_add_unions_selection():
    win = _FakeFilterWindow()
    win._selected_indices = {0}
    win._apply_filter_result("add", {1, 2}, {"etype_filter": "note"})
    assert win._selected_indices == {0, 1, 2}


def test_apply_filter_result_remove_subtracts_selection():
    win = _FakeFilterWindow()
    win._selected_indices = {0, 1, 2}
    win._apply_filter_result("remove", {1}, {"etype_filter": "note"})
    assert win._selected_indices == {0, 2}


def test_apply_filter_result_reset_sel_clears_selection_no_persist():
    win = _FakeFilterWindow()
    win._selected_indices = {0, 1, 2}
    win._apply_filter_result("reset_sel", set(), None)
    assert win._selected_indices == set()
    assert win._parent._player._event_filter_state is None


def test_apply_filter_result_reset_sel_does_not_overwrite_persisted_state():
    win = _FakeFilterWindow()
    prev_state = {"etype_filter": "note"}
    win._parent._player._event_filter_state = prev_state
    win._apply_filter_result("reset_sel", set(), None)
    assert win._parent._player._event_filter_state is prev_state


def test_apply_filter_result_refreshes_and_leaves_the_limiters():
    """Le filtre sélectionne sans toucher aux limiteurs (Phase 9 étape 29c1,
    essai de l'utilisateur : avant, chaque sélection les déplaçait)."""
    win = _FakeFilterWindow()
    for action in ("apply", "add", "remove", "reset_sel"):
        win._apply_filter_result(action, set(), None)
    assert win.refresh_calls == 4
    assert win.sync_calls == 0


# ---------------------------------------------------------------------------
# Filtre d'événements MIDI — Alt+Shift+F dans _on_key (Ctrl+Shift+F avant
# la Phase 9 étape 11d1, § 11a E9)
# ---------------------------------------------------------------------------

class _FakeFilterKeyEvent:
    def __init__(self, key, ctrl=False, shift=False, alt=False):
        self._key   = key
        self._ctrl  = ctrl
        self._shift = shift
        self._alt   = alt
        self.skipped = False

    def GetKeyCode(self):    return self._key
    def GetUnicodeKey(self): return self._key
    def ControlDown(self):   return self._ctrl
    def ShiftDown(self):     return self._shift
    def AltDown(self):       return self._alt
    def Skip(self):          self.skipped = True


class _FakeKeyManager:
    def handle_transport(self, evt):
        return False   # aucune touche de transport dans ces tests


class _FakeKeyParent:
    def __init__(self):
        self._key_manager = _FakeKeyManager()


class _FakeKeyWindow:
    """Objet minimal exposant _on_key ; toutes les branches précédant
    Ctrl+Shift+F ne testent que evt.*Down()/GetKeyCode() (aucun attribut
    self.* requis avant notre bloc). Après notre bloc, seul le transport
    partagé (_parent._key_manager.handle_transport, stubé à False ici) est
    consulté avant evt.Skip()."""
    _on_key = mew.MidiEditorWindow._on_key

    def __init__(self):
        self._parent = _FakeKeyParent()
        self.filter_dialog_calls = 0

    def _filter_dialog(self):
        self.filter_dialog_calls += 1


def test_on_key_alt_shift_f_opens_filter_dialog():
    win = _FakeKeyWindow()
    evt = _FakeFilterKeyEvent(key=ord('F'), alt=True, shift=True)
    win._on_key(evt)
    assert win.filter_dialog_calls == 1
    assert evt.skipped is False


def test_on_key_ctrl_shift_f_no_longer_opens_filter_dialog():
    """Ctrl+Shift+F = Ajouter un effet… dans la fenêtre principale (11d1)."""
    win = _FakeKeyWindow()
    evt = _FakeFilterKeyEvent(key=ord('F'), ctrl=True, shift=True)
    win._on_key(evt)
    assert win.filter_dialog_calls == 0
    assert evt.skipped is True


def test_on_key_ctrl_f_without_shift_does_not_open_filter_dialog():
    """Ctrl+F (sans Shift) est un raccourci distinct (Paramètres des Effets,
    côté fenêtre principale) ; l'éditeur MIDI ne doit pas réagir à Ctrl+F."""
    win = _FakeKeyWindow()
    evt = _FakeFilterKeyEvent(key=ord('F'), ctrl=True, shift=False)
    win._on_key(evt)
    assert win.filter_dialog_calls == 0
    assert evt.skipped is True


# ---------------------------------------------------------------------------
# _delete_event — Suppr de tout type d'événement (Phase 7 étape 7c1)
# Vrai Pattern + vrai MidiEditor ; fenêtre factice qui reconstruit sa liste
# comme le mode Ctrl+2 (get_all_events) à chaque _refresh.
# ---------------------------------------------------------------------------

from pattern import Pattern, TapeEvent, ETYPE_CC, ETYPE_PGM, ETYPE_BEND
from midi.midi_editor import MidiEditor
from tape_test_utils import add_tape_at, tape_at


class _FakeDelPlayer:
    def __init__(self, pattern):
        self._pattern        = pattern
        self.offsets_computed = 0

    def _compute_offsets(self):
        self.offsets_computed += 1


class _FakeDelParent:
    def __init__(self, pattern):
        self._player    = _FakeDelPlayer(pattern)
        self.undo_labels = []

    def _pop_last_undo(self):
        self.undo_labels.pop()


class _FakeDeleteWindow:
    _delete_event     = mew.MidiEditorWindow._delete_event
    _deleted_name     = staticmethod(mew.MidiEditorWindow._deleted_name)
    _DELETABLE_TYPES  = mew.MidiEditorWindow._DELETABLE_TYPES

    def __init__(self, pattern, cur_idx=0, selected=()):
        self._parent           = _FakeDelParent(pattern)
        self._midi_editor      = MidiEditor()
        self._midi_editor._cur_idx = cur_idx
        self._selected_indices = set(selected)
        self.statuses          = []
        self._refresh()
        self._selected_indices = set(selected)   # _refresh vide la sélection

    def _refresh(self):
        self._events = self._midi_editor.get_all_events(self._parent._player._pattern, [0])
        self._selected_indices.clear()

    def _add_undo(self, label):
        self._parent.undo_labels.append(label)

    def _clear_selection(self):
        self._selected_indices.clear()

    def _set_status(self, msg):
        self.statuses.append(msg)


def _del_patch(note):
    return TapeEvent(ETYPE_PATCH, payload={"note": note, "vel": 100})


def _del_pattern():
    """Pas 2 : PATCH 72, Pitch Bend +500, PATCH 48 (accord + bend au même pas).
    Pas 5 : CC#7. Pas 8 : Program Change 41."""
    p = Pattern()
    add_tape_at(p, 0, 0, 2, _del_patch(72))
    add_tape_at(p, 0, 0, 2, TapeEvent(ETYPE_BEND, payload={"value": 500}))
    add_tape_at(p, 0, 0, 2, _del_patch(48))
    add_tape_at(p, 0, 0, 5, TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": 90}))
    add_tape_at(p, 0, 0, 8, TapeEvent(ETYPE_PGM, payload={"program": 41}))
    return p


def _idx_of(win, kind):
    return next(i for i, e in enumerate(win._events) if e["type"] == kind)


def test_delete_cursor_on_bend_removes_only_the_bend():
    p   = _del_pattern()
    win = _FakeDeleteWindow(p)
    win._midi_editor._cur_idx = _idx_of(win, "bend")
    win._delete_event()
    assert [e.etype for e in tape_at(p, 0, 0, 2)] == [ETYPE_PATCH, ETYPE_PATCH]
    assert win.statuses[-1] == "Pitch Bend supprimé"
    assert win._parent.undo_labels == ["Suppr Pitch Bend Tr1 B1:S3"]
    assert win._parent._player.offsets_computed == 1


def test_delete_cursor_on_cc_removes_only_the_cc():
    p   = _del_pattern()
    win = _FakeDeleteWindow(p)
    win._midi_editor._cur_idx = _idx_of(win, "cc")
    win._delete_event()
    assert tape_at(p, 0, 0, 5) == []
    assert len(win._events) == 5      # + tempo de départ (19f1)
    assert win.statuses[-1] == "CC#7 supprimé"
    assert win._parent.undo_labels == ["Suppr CC#7 Tr1 B1:S6"]


def test_delete_cursor_on_pgm_removes_only_the_pgm():
    p   = _del_pattern()
    win = _FakeDeleteWindow(p)
    win._midi_editor._cur_idx = _idx_of(win, "pgm")
    win._delete_event()
    assert tape_at(p, 0, 0, 8) == []
    assert len(win._events) == 5
    assert win.statuses[-1] == "Program Change supprimé"


def test_delete_cursor_on_note_removes_that_note_only():
    """Curseur sur une note, sans sélection : cette note seule (Phase 9 étape
    29c1, essai de l'utilisateur ; avant : l'accord entier) ; l'autre note
    et le bend du même pas restent."""
    p   = _del_pattern()
    win = _FakeDeleteWindow(p)
    i = _idx_of(win, "note")
    gone = win._events[i]["pad"]
    win._midi_editor._cur_idx = i
    win._delete_event()
    remaining = tape_at(p, 0, 0, 2)
    notes = [e.payload.get("note") for e in remaining if e.etype == ETYPE_PATCH]
    assert len(notes) == 1 and gone not in notes
    assert [(e.etype, e.payload.get("value")) for e in remaining
            if e.etype == ETYPE_BEND] == [(ETYPE_BEND, 500)]
    assert win.statuses[-1] == "Note supprimée"


def test_delete_chord_recorded_high_then_low_fully_removed():
    """Bug A vu depuis l'interface : accord 67 puis 60 dans _tape."""
    p = Pattern()
    add_tape_at(p, 0, 0, 0, _del_patch(67))
    add_tape_at(p, 0, 0, 0, _del_patch(60))
    win = _FakeDeleteWindow(p)
    win._midi_editor._cur_idx = _idx_of(win, "note")   # 0 = tempo de départ (19f1)
    gone = win._events[win._midi_editor._cur_idx]["pad"]
    win._delete_event()
    assert [e.payload["note"] for e in p._tape[0]] == [67 if gone == 60 else 60]
    assert win.statuses[-1] == "Note supprimée"


def test_delete_mixed_selection_removes_all_types():
    p   = _del_pattern()
    win = _FakeDeleteWindow(p)
    sel = {_idx_of(win, "bend"), _idx_of(win, "cc"), _idx_of(win, "pgm"),
           _idx_of(win, "note")}
    win._selected_indices = set(sel)
    win._delete_event()
    assert [e.etype for e in p._tape[0]] == [ETYPE_PATCH]
    assert win.statuses[-1] == "4 événement(s) supprimé(s)"
    assert win._parent.undo_labels == ["Suppr 4 événement(s) sélectionné(s)"]
    assert win._selected_indices == set()


def test_delete_selection_of_notes_only_keeps_note_messages():
    p   = _del_pattern()
    win = _FakeDeleteWindow(p)
    notes = {i for i, e in enumerate(win._events) if e["type"] == "note"}
    win._selected_indices = set(notes)
    win._delete_event()
    assert [e.etype for e in p._tape[0]] == [ETYPE_BEND, ETYPE_CC, ETYPE_PGM]
    assert win.statuses[-1] == "2 note(s) supprimée(s)"
    assert win._parent.undo_labels == ["Suppr 2 note(s) sélectionnée(s)"]


def test_delete_selection_of_bend_only():
    p   = _del_pattern()
    win = _FakeDeleteWindow(p)
    win._selected_indices = {_idx_of(win, "bend")}
    win._delete_event()
    assert ETYPE_BEND not in [e.etype for e in p._tape[0]]
    assert win.statuses[-1] == "1 événement(s) supprimé(s)"


def test_delete_failure_pops_undo():
    """Rien de supprimé (événement disparu entre-temps) → l'undo est retiré."""
    p   = _del_pattern()
    win = _FakeDeleteWindow(p)
    win._midi_editor._cur_idx = _idx_of(win, "cc")
    p._tape[0] = [e for e in p._tape[0] if e.etype != ETYPE_CC]
    win._delete_event()
    assert win._parent.undo_labels == []
    assert win.statuses == []


def test_delete_cursor_moves_back_after_single_event():
    p   = _del_pattern()
    win = _FakeDeleteWindow(p)
    i   = _idx_of(win, "pgm")
    win._midi_editor._cur_idx = i
    win._delete_event()
    assert win._midi_editor._cur_idx == i - 1


def test_delete_empty_pattern_deletes_nothing(monkeypatch):
    """Pattern vide : seule la ligne du tempo de départ (Phase 7 étape
    19f1), qui ne se supprime pas (bip, sans wx.App dans ce test)."""
    bells = []
    monkeypatch.setattr(wx, "Bell", lambda: bells.append(True))
    win = _FakeDeleteWindow(Pattern())
    win._delete_event()
    assert win.statuses == ["Le tempo de départ ne se supprime pas"]
    assert win._parent.undo_labels == [] and bells == [True]


# ---------------------------------------------------------------------------
# Notes coupées avant Mute / Solo (Phase 8 étape 6c1, tests de 6b1, § 6a N1)
# ---------------------------------------------------------------------------

def _record_cuts(win):
    router, seen = win._parent._router, []
    router.cut_all_notes = lambda: seen.append((list(router._mutes), list(router._solos)))
    return seen


def test_toggle_mute_cuts_all_notes_before_change():
    win = _FakeMidiEditorWindow()
    win._parent._player._cur_track = 1
    seen = _record_cuts(win)
    win._toggle_track_mute()
    assert len(seen) == 1 and seen[0][0][1] is False      # coupé avant la bascule
    assert win._parent._router._mutes[1] is True


def test_toggle_solo_multi_selection_cuts_once():
    win = _FakeMidiEditorWindow()
    te = win._parent._track_editor
    te.select_one(0)
    te.toggle_track(2)                                    # sélection = {0, 2}
    seen = _record_cuts(win)
    win._toggle_track_solo()
    assert len(seen) == 1                                 # une coupure pour deux pistes
    assert win._parent._router._solos[0] and win._parent._router._solos[2]


# ---------------------------------------------------------------------------
# Notes de grille jouées comme le lecteur (Phase 8 étape 15c3 ; correctif
# 15c2 : l'éditeur prenait la gamme du jeu en direct, base 36, et sonnait
# une octave plus bas)
# ---------------------------------------------------------------------------

from rack import Rack
from track_router import TrackRouter
from audio.sound_device_driver import Mixer
from audio.synth_engine import scale_midi_notes


class _OctSnd:
    pad_notes, gm_note_map = [], {}

    def __getattr__(self, name):
        return lambda *a, **k: None


def _oct_router(slot_type=InstrumentType.SYNTH, channel=0):
    rack = Rack()
    rack.set_slot(0, slot_type, "Instrument", {})
    r = TrackRouter(rack, "/fake", _OctSnd(), lambda m: None, driver=Mixer(44100),
                    schedule=lambda *a: None)
    r._track_slots[0] = 0
    r._track_channels[0] = r._track_cur_channels[0] = channel
    r.set_playback_kb("major", 48)                 # lecture : racine du pattern (do 3)
    r.update_kb_notes("major", 36)                 # jeu en direct : base 36 (do 2)
    return r


def test_grid_play_note_synth_uses_the_playback_scale():
    r = _oct_router()
    play = scale_midi_notes("major", 48, r.KB_NUMPAD_NOTES)
    assert r.grid_play_note(0, 0) == play[0] == 48
    assert r.grid_play_note(0, 2) == play[2]
    assert r.input_note(0) == 36                   # le jeu en direct garde sa base 36
    assert r.grid_play_note(0, 0) == r.input_note(0) + 12


def test_grid_play_note_out_of_the_scale():
    r = _oct_router()
    assert r.grid_play_note(0, len(r.playback_kb_notes())) is None


@pytest.mark.parametrize("slot_type", [InstrumentType.BANK, InstrumentType.SFZ])
def test_grid_play_note_bank_like_the_player(slot_type):
    r = _oct_router(slot_type, channel=0)
    assert r.grid_play_note(0, 3) == r.playback_kb_notes()[3]
    r._track_cur_channels[0] = 9                   # canal 10 : batterie, 36 + pad
    assert r.grid_play_note(0, 3) == r.DRUM_GRID_BASE + 3 == 39


def test_playback_kb_notes_is_a_copy():
    r = _oct_router()
    notes = r.playback_kb_notes()
    notes[0] = 0
    assert r.playback_kb_notes()[0] == 48


class _PreviewSynth:
    def __init__(self): self.played = []
    def play(self, midi, vol, maxtime_ms=0): self.played.append(midi)
    def stop(self, midi): pass


class _PreviewWindow:
    """Fenêtre minimale pour _play_event : vrai routeur, synthé d'écoute noté."""
    _play_event = mew.MidiEditorWindow._play_event

    def __init__(self, router):
        synth = _PreviewSynth()
        # le synthé d'écoute est une propriété du routeur : intermédiaire qui
        # garde la vraie grid_play_note
        proxy = SimpleNamespace(grid_play_note=router.grid_play_note, synth_ready=lambda: True,
                                synth=synth, load_slot_preview=lambda slot: None)
        self.synth = synth
        self._preview_midis = []
        self._parent = SimpleNamespace(_router=proxy, _rack=router._rack, _cur_slot=0,
                                       _player=SimpleNamespace(play_sound=lambda *a, **k: None))


from types import SimpleNamespace


def test_editor_preview_plays_the_note_of_the_player():
    """Gauche / Droite dans l'éditeur : la note du lecteur (do 3), plus
    celle du jeu en direct (do 2)."""
    r = _oct_router()
    win = _PreviewWindow(r)
    ev = {"type": "note", "etype": ETYPE_GRID, "track": 0, "pad": 0, "vel": 100, "dur": 300}
    assert win._play_event(ev) == 300
    assert win.synth.played == [48] and win._preview_midis == [48]


def test_editor_preview_bank_drum_channel():
    r = _oct_router(InstrumentType.BANK, channel=9)
    win = _PreviewWindow(r)
    win._play_event({"type": "note", "etype": ETYPE_GRID, "track": 0, "pad": 2, "vel": 90})
    assert win.synth.played == [38]


def test_editor_preview_out_of_scale_plays_nothing():
    r = _oct_router()
    win = _PreviewWindow(r)
    pad = len(r.playback_kb_notes())
    assert win._play_event({"type": "note", "etype": ETYPE_GRID, "track": 0, "pad": pad}) is None
    assert win.synth.played == []


def test_editor_preview_patch_note_unchanged():
    r = _oct_router()
    win = _PreviewWindow(r)
    win._play_event({"type": "note", "etype": ETYPE_PATCH, "track": 0, "pad": 61, "vel": 90})
    assert win.synth.played == [61]


def test_event_note_name_of_a_grid_note_is_the_played_note():
    win = _FakeEventLabelWindow(slot_type=InstrumentType.SYNTH, kb_notes_play=[48, 50, 52])
    ev = {"type": "note", "etype": ETYPE_GRID, "track": 0, "pad": 0, "bar": 0, "step": 0,
          "vel": 100, "dur": 500}
    assert win._event_note_name(ev) == midi_to_note_name(48)
    assert midi_to_note_name(48) in win._event_label_notes(ev)
    assert midi_to_note_name(36) not in win._event_label_notes(ev)


def test_select_flat_reverse_deselects_cursor_line_first(sync_call_after):
    # scénario de l'utilisateur (avenant 25b3) : Shift+Bas sur la 2e ligne,
    # puis 3e, 4e ; Shift+Haut désélectionne la 4e sans bouger, puis la 3e…
    win = _FakeFlatSelectWindow(n_events=6, cur_idx=1)
    for _ in range(3):
        win._select_move_down_flat()
    assert win._selected_indices == {1, 2, 3} and win._midi_editor._cur_idx == 3
    win._select_move_up_flat()
    assert win._selected_indices == {1, 2} and win._midi_editor._cur_idx == 3
    win._select_move_up_flat()
    assert win._selected_indices == {1} and win._midi_editor._cur_idx == 2
    win._select_move_up_flat()
    assert win._selected_indices == set() and win._midi_editor._cur_idx == 1
