#python3
"""
    File: tests/test_audio_preview.py
    Préécoute et dialogue des traitements audio (Phase 9 étape 6g1, tests
    de 6f1, docs/DESIGN.md § Phase 9 étape 6a T5, T6 et essais de 6f1) :
    - audio/audio_preview.StemPlayer : stems alignés ajoutés au mixage, fin,
      gains en direct avec rampe, lecture en boucle ;
    - ui/dialogs_audio_process.AudioProcessDialog (préécoute factice) :
      champs construits à partir de la description des paramètres, libellés,
      valeurs de départ, get_params ; Ctrl+P / F2, Ctrl+B, F3 / F4 exclusifs
      sans déplacer le focus, Ctrl+L, F5, autres touches laissées passer,
      fin de la préécoute, fermeture.
    Date: Sun, 29/11/2026
    Author: Coolbrother
"""
import numpy as np
import pytest
import wx

from audio import audio_preview
from audio.audio_preview import StemPlayer
from process import gain
from ui.dialogs_audio_process import AudioProcessDialog

SR = 44100
RAMP = int(audio_preview.RAMP_MS / 1000 * SR)


def _ones(n, value=1.0):
    return np.full((n, 2), value, np.float32)


# ----------------------------------------------------------------------
# StemPlayer
# ----------------------------------------------------------------------

def test_stems_added_to_the_mix_aligned():
    a = np.arange(8, dtype=np.float32)[:, None].repeat(2, 1)
    sp = StemPlayer({"a": a, "b": _ones(8, 10.0)}, SR, {"b": 0.5})
    mix = _ones(4, 100.0)
    sp(mix)
    assert mix[:, 0].tolist() == [105, 106, 107, 108]               # ajoutés, pas écrasés
    mix = np.zeros((4, 2), np.float32)
    sp(mix)
    assert mix[:, 1].tolist() == [9, 10, 11, 12] and sp.pos == 8 and sp.finished


def test_shorter_stem_stops_longest_sets_the_end():
    sp = StemPlayer({"a": _ones(3), "b": _ones(10, 2.0)}, SR)
    assert sp.length == 10 and sp.seconds() == 0.0
    mix = np.zeros((6, 2), np.float32)
    sp(mix)
    assert mix[:, 0].tolist() == [3, 3, 3, 2, 2, 2] and not sp.finished
    mix = np.zeros((6, 2), np.float32)
    sp(mix)
    assert mix[:, 0].tolist() == [2, 2, 2, 2, 0, 0] and sp.finished
    mix = np.zeros((6, 2), np.float32)
    sp(mix)
    assert not mix.any() and sp.pos == 12                          # fini : plus rien, arrêté
    assert sp.seconds() == pytest.approx(12 / SR)


def test_gain_change_ramps_without_jump():
    sp = StemPlayer({"a": _ones(4 * RAMP)}, SR, {"a": 0.0})
    sp.set_gain("a", 1.0)
    assert sp.gain("a") == 1.0
    out = []
    for _ in range(4):
        mix = np.zeros((RAMP // 2 + 1, 2), np.float32)              # rampe sur plusieurs blocs
        sp(mix)
        out.append(mix[:, 0])
    g = np.concatenate(out)
    assert g[0] == pytest.approx(1 / RAMP) and g[RAMP - 1] == pytest.approx(1.0)
    assert np.all(np.diff(g[:RAMP]) > 0) and np.all(g[RAMP:] == 1.0)
    assert np.max(np.diff(g)) <= 1.0 / RAMP + 1e-6                  # pas de saut


def test_gain_change_midway_and_same_value():
    sp = StemPlayer({"a": _ones(4 * RAMP)}, SR)
    sp.set_gain("a", 0.0)
    sp(np.zeros((RAMP // 2, 2), np.float32))                        # à mi-rampe
    sp.set_gain("a", 1.0)                                           # repart du gain courant
    mix = np.zeros((RAMP, 2), np.float32)
    sp(mix)
    g = 1.0 - (RAMP // 2) / RAMP                                    # gain courant à mi-rampe
    assert mix[0, 0] == pytest.approx(g + (1.0 - g) / RAMP, abs=1e-5)
    assert mix[-1, 0] == pytest.approx(1.0)
    sp.set_gain("a", 1.0)                                           # même valeur : rien
    assert sp._left["a"] == 0


def test_silent_stem_costs_nothing_and_adds_nothing():
    sp = StemPlayer({"a": _ones(10, 5.0)}, SR, {"a": 0.0})
    mix = np.zeros((10, 2), np.float32)
    sp(mix)
    assert not mix.any()


def test_loop_wraps_inside_a_block():
    d = np.arange(10, dtype=np.float32)[:, None].repeat(2, 1)
    sp = StemPlayer({"a": d}, SR, loop=True)
    mix = np.zeros((25, 2), np.float32)
    sp(mix)
    assert mix[:, 0].tolist() == list(range(10)) * 2 + list(range(5))
    assert (sp.pos, sp.laps, sp.finished) == (5, 2, False)
    for _ in range(100):
        sp(np.zeros((7, 2), np.float32))
    assert not sp.finished and sp.laps == 72


def test_loop_keeps_ramps_across_the_return():
    sp = StemPlayer({"a": _ones(RAMP // 4)}, SR, loop=True)
    sp.set_gain("a", 0.0)
    mix = np.zeros((RAMP, 2), np.float32)
    sp(mix)
    assert np.all(np.diff(mix[:, 0]) < 0)                          # la rampe continue
    assert mix[-1, 0] == pytest.approx(0.0, abs=1e-6)


def test_empty_stems():
    sp = StemPlayer({}, SR, loop=True)
    assert sp.length == 0 and sp.finished and not sp.loop
    sp(np.zeros((4, 2), np.float32))


# ----------------------------------------------------------------------
# Dialogue
# ----------------------------------------------------------------------

class _Preview:
    """Préécoute factice : note les appels."""

    def __init__(self):
        self.calls = []
        self.playing = False
        self.alive = True

    def toggle(self, params):
        self.playing = not self.playing
        self.calls.append(("toggle", params))
        return "en boucle, 5,0 s" if self.playing else "arrêtée"

    def set_states(self, *states):
        self.calls.append(("states", states))

    looping = True                      # case « Boucle du pattern » (11h2)

    def toggle_loop(self, params):
        self.calls.append(("loop", params))
        self.looping = not self.looping
        return "Boucle : Off"

    def reset_mute_solo(self, params):
        self.calls.append(("f5", params))
        return "Mute et Solo des pistes réinitialisés"

    def poll(self):
        return self.alive

    def close(self):
        self.calls.append(("close",))


@pytest.fixture
def dialog():
    made = []

    def make(name, values=None, preview="default"):
        pv = _Preview() if preview == "default" else preview
        dlg = AudioProcessDialog(None, name, values, pv)
        made.append(dlg)
        return dlg, pv
    yield make
    for d in made:
        if d:
            d.Destroy()


def _key(code, ctrl=False, shift=False, alt=False):
    evt = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    evt.SetKeyCode(code)
    evt.SetControlDown(ctrl)
    evt.SetRawControlDown(ctrl)
    evt.SetShiftDown(shift)
    evt.SetAltDown(alt)
    return evt


def _label_before(dlg, ctrl):
    """Texte du StaticText créé juste avant le champ (Orca)."""
    kids = list(dlg.GetChildren())
    prev = kids[kids.index(ctrl) - 1]
    assert isinstance(prev, wx.StaticText)
    return prev.GetLabel()


def test_gain_dialog_fields(dialog):
    dlg, _ = dialog("gain")
    assert dlg.GetTitle() == "Gain"
    spin = dlg._fields["db"]
    assert isinstance(spin, wx.SpinCtrlDouble)
    assert (spin.GetMin(), spin.GetMax(), spin.GetIncrement(), spin.GetDigits()) == (-60, 24, 0.1, 1)
    assert _label_before(dlg, spin) == "Gain, en dB (−60 à 24) :"
    assert spin.GetName() == "Gain, en dB (−60 à 24)"
    assert dlg.get_params() == {"db": 0.0}


def test_normalize_dialog_defaults_and_values(dialog):
    dlg, _ = dialog("normalize")
    assert _label_before(dlg, dlg._fields["peak_db"]) == "Crête visée, en dBFS (−60 à 0) :"
    assert dlg.get_params() == {"peak_db": -0.1}
    dlg2, _ = dialog("normalize", {"peak_db": -3.0})                # derniers réglages
    assert dlg2.get_params() == {"peak_db": -3.0}


def test_fade_dialog_type_list(dialog):
    dlg, _ = dialog("fade", {"shape": "out_exp"})
    lst = dlg._fields["shape"]
    assert isinstance(lst, wx.ListBox) and _label_before(dlg, lst) == "Type :"
    assert lst.GetStrings()[0] == "Fade In linéaire" and lst.GetCount() == 6
    assert lst.GetStringSelection() == "Fade Out exponentiel"
    lst.SetSelection(5)
    assert dlg.get_params() == {"shape": "out_invexp"}


def test_int_param_gets_a_spinctrl(dialog, monkeypatch):
    monkeypatch.setattr(gain, "PARAMS", [{"name": "n", "label": "Passes", "type": "int",
                                          "min": 1, "max": 8, "step": 1, "default": 2,
                                          "unit": ""}])
    dlg, _ = dialog("gain")
    assert type(dlg._fields["n"]) is wx.SpinCtrl
    assert _label_before(dlg, dlg._fields["n"]) == "Passes (1 à 8) :"
    assert dlg.get_params() == {"n": 2}


@pytest.mark.parametrize("evt", [lambda: _key(ord("P"), ctrl=True), lambda: _key(wx.WXK_F2)])
def test_ctrl_p_or_f2_toggles_the_preview(dialog, evt):
    dlg, pv = dialog("gain", {"db": 3.0})
    dlg._on_char_hook(evt())
    assert ("toggle", {"db": 3.0}) in pv.calls
    assert dlg._state.GetValue() == "en boucle, 5,0 s"
    assert dlg._play.GetLabel() == "&Arrêter la préécoute (Ctrl+P ou F2)"
    assert dlg._timer.IsRunning()
    dlg._on_char_hook(evt())
    assert dlg._state.GetValue() == "arrêtée" and not dlg._timer.IsRunning()
    assert dlg._play.GetLabel() == "&Préécouter (Ctrl+P ou F2)"


def test_states_sent_before_each_preview(dialog):
    dlg, pv = dialog("gain")
    dlg._bypass.SetValue(True)
    dlg.toggle_preview()
    assert pv.calls[0] == ("states", (True, False, False))


def test_bypass_mute_solo_keys_keep_the_focus(dialog, monkeypatch):
    dlg, pv = dialog("gain")
    focused = []
    for box in (dlg._bypass, dlg._mute, dlg._solo):
        monkeypatch.setattr(box, "SetFocus", lambda b=box: focused.append(b))
    dlg._on_char_hook(_key(ord("B"), ctrl=True))
    assert dlg.states() == (True, False, False) and pv.calls[-1] == ("states", (True, False, False))
    dlg._on_char_hook(_key(wx.WXK_F3))
    assert dlg.states() == (True, True, False)
    dlg._on_char_hook(_key(wx.WXK_F4))                              # exclusifs
    assert dlg.states() == (True, False, True)
    dlg._on_char_hook(_key(wx.WXK_F4))
    assert dlg.states() == (True, False, False) and pv.calls[-1] == ("states", (True, False, False))
    assert focused == []                                            # focus en place (essai 6f1)


def test_mute_and_solo_boxes_exclusive_when_clicked(dialog):
    dlg, pv = dialog("gain")
    dlg._mute.SetValue(True)
    dlg._exclusive(dlg._mute)
    dlg._solo.SetValue(True)
    dlg._exclusive(dlg._solo)
    assert dlg.states() == (False, False, True)


def test_ctrl_l_and_f5(dialog):
    dlg, pv = dialog("gain", {"db": 2.0})
    dlg._on_char_hook(_key(ord("L"), ctrl=True))
    assert ("loop", {"db": 2.0}) in pv.calls and dlg._state.GetValue() == "Boucle : Off"
    dlg._mute.SetValue(True)
    dlg._on_char_hook(_key(wx.WXK_F5))
    assert ("f5", {"db": 2.0}) in pv.calls and dlg.states() == (False, False, False)
    assert dlg._state.GetValue() == "Mute et Solo des pistes réinitialisés"


@pytest.mark.parametrize("evt", [
    lambda: _key(ord("P")), lambda: _key(ord("B")), lambda: _key(ord("P"), ctrl=True, shift=True),
    lambda: _key(wx.WXK_F3, shift=True), lambda: _key(wx.WXK_F2, alt=True),
    lambda: _key(wx.WXK_RETURN), lambda: _key(wx.WXK_ESCAPE), lambda: _key(wx.WXK_TAB),
    lambda: _key(ord("L")), lambda: _key(wx.WXK_F5, ctrl=True),
])
def test_other_keys_pass_through(dialog, evt):
    dlg, pv = dialog("gain")
    e = evt()
    dlg._on_char_hook(e)
    assert e.GetSkipped() and pv.calls == []


def test_end_of_preview_is_shown(dialog):
    dlg, pv = dialog("gain")
    dlg.toggle_preview()
    pv.alive, pv.playing = False, False
    dlg._poll()
    assert dlg._state.GetValue() == "terminée" and not dlg._timer.IsRunning()


def test_destroy_closes_the_preview(dialog):
    """La destruction d'un dialogue est différée au repos de la boucle, que
    pytest ne fait pas tourner : le gestionnaire reçoit l'événement tel
    que wx l'envoie."""
    dlg, pv = dialog("gain")
    dlg.toggle_preview()
    other = wx.WindowDestroyEvent(dlg._play)                        # un enfant : ignoré
    dlg._on_destroy(other)
    assert ("close",) not in pv.calls
    dlg._on_destroy(wx.WindowDestroyEvent(dlg))
    assert ("close",) in pv.calls and not dlg._timer.IsRunning()


def test_without_preview_controls_hidden(dialog):
    dlg, _ = dialog("gain", preview=None)
    assert not dlg._play.IsShown() and not dlg._bypass.IsShown()
    dlg._on_char_hook(_key(ord("P"), ctrl=True))                    # sans effet
    dlg.toggle_loop()
    dlg.reset_mute_solo()
    assert dlg.get_params() == {"db": 0.0}


# ----------------------------------------------------------------------
# Paramètres hors dialogue (Phase 9 étape 7c1, tests de 7b1)
# ----------------------------------------------------------------------

def test_fade_dialog_hides_the_curve(dialog):
    dlg, _ = dialog("fade", {"shape": "in_exp", "curve": 9.0})
    assert list(dlg._fields) == ["shape"]
    assert dlg.get_params() == {"shape": "in_exp"}                  # raideur : Préférences
    names = [c.GetName() for c in dlg.GetChildren()]
    assert not any("Raideur" in n for n in names)


def test_hidden_param_never_built(dialog, monkeypatch):
    monkeypatch.setattr(gain, "PARAMS", [
        {"name": "db", "label": "Gain", "type": "float", "min": -60.0, "max": 24.0,
         "step": 0.1, "default": 0.0, "unit": "dB"},
        {"name": "secret", "label": "Réglage caché", "type": "int", "min": 0, "max": 3,
         "step": 1, "default": 1, "unit": "", "dialog": False}])
    dlg, _ = dialog("gain")
    assert list(dlg._fields) == ["db"] and dlg.get_params() == {"db": 0.0}
    assert not any(isinstance(c, wx.StaticText) and "caché" in c.GetLabel()
                   for c in dlg.GetChildren())


# ----------------------------------------------------------------------
# Case « Boucle du pattern » (Phase 9 étape 11i1, tests de l'avenant 11h2)
# ----------------------------------------------------------------------

def test_loop_box_shows_the_loop_state(dialog):
    dlg, pv = dialog("gain")
    assert isinstance(dlg._loop, wx.CheckBox)
    assert dlg._loop.GetLabel() == "B&oucle du pattern (Ctrl+L)" and dlg._loop.GetValue()
    kids = list(dlg.GetChildren())
    assert kids.index(dlg._loop) == kids.index(dlg._solo) + 1
    pv2 = _Preview()
    pv2.looping = False
    dlg2, _ = dialog("gain", preview=pv2)
    assert not dlg2._loop.GetValue()


def test_ctrl_l_updates_the_loop_box(dialog):
    dlg, pv = dialog("gain")
    dlg._on_char_hook(_key(ord("L"), ctrl=True))
    assert not dlg._loop.GetValue() and pv.calls[-1][0] == "loop"
    dlg.toggle_loop()
    assert dlg._loop.GetValue()


def test_loop_box_click_toggles_the_loop(dialog):
    dlg, pv = dialog("gain", {"db": 1.0})
    dlg._loop.SetValue(False)
    dlg._loop.GetEventHandler().ProcessEvent(
        wx.CommandEvent(wx.wxEVT_CHECKBOX, dlg._loop.GetId()))
    assert ("loop", {"db": 1.0}) in pv.calls and pv.looping is False
    assert not dlg._loop.GetValue()


def test_loop_box_hidden_without_preview(dialog):
    dlg, _ = dialog("gain", preview=None)
    assert not dlg._loop.IsShown() and not dlg._loop.GetValue()


def test_loop_box_with_a_preview_without_looping(dialog):
    class _Old(_Preview):
        pass
    pv = _Old()
    del _Preview.looping
    try:
        dlg, _ = dialog("gain", preview=pv)
        assert not dlg._loop.GetValue()
    finally:
        _Preview.looping = True
