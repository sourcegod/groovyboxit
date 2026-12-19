#python3
"""
    File: tests/test_master_track.py
    Ligne Master de la fenêtre principale (Phase 9 étape 14g1, tests de
    14f1, docs/DESIGN.md § Phase 9 étape 14a, M1, M3, M4, M8) :
    - noms (« piste 3 » / « Master »), libellé de la liste des effets ;
    - affichage : cachée par défaut, Ctrl+F8 (vraie touche), case du menu
      Affichage, ligne après la dernière piste (16 ou 24), libellé,
      [Effets] / [Bypass], cachée alors que choisie ;
    - ligne choisie : la piste courante ne change pas (pads, bus du jeu en
      direct) ;
    - volume et pan globaux (Alt+flèches, Shift+Retour arrière, Ctrl+Haut,
      menus Mixer), avec Undo ; hors de la ligne Master : la piste ;
    - chaîne Master : ajout, F9, Ctrl+F9, Activer / retirer, au pilote
      (aucune chaîne sans effet), pistes intactes, Undo ;
    - sans objet : touches propres aux pistes (vraies touches), Entrée /
      Alt+Entrée, Appliquer les effets, Effets Pré-Fader ; touches gardées ;
    - projet : clé "master" du .gvp, Ctrl+N, Ctrl+O, projet d'avant 14f1,
      l'Undo rétablit la chaîne mais pas l'affichage.
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import os
import sys
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx
from conftest import main_thread_call_after

import effects
import track_effects
from track_effects import MASTER

pytestmark = pytest.mark.gui


class FakeEvent:
    def __init__(self, key=0, ukey=0, ctrl=False, shift=False, alt=False):
        self._key, self._ukey = key, ukey
        self._ctrl, self._shift, self._alt = ctrl, shift, alt
        self.skipped = False

    def GetKeyCode(self):    return self._key
    def GetUnicodeKey(self): return self._ukey
    def ControlDown(self):   return self._ctrl
    def ShiftDown(self):     return self._shift
    def AltDown(self):       return self._alt
    def Skip(self):          self.skipped = True


_APP = None


@pytest.fixture(scope="module")
def _main_window():
    global _APP
    if wx.GetApp() is None:
        _APP = wx.App(False)
    import ui.main_window as main_window
    w = main_window.MainWindow(no_fluidsynth=True, no_sfizz=True)
    w._router.wait_loaded()
    yield w
    w._router.wait_loaded()
    w._midi.close()
    w._audio_driver.close()
    w.Destroy()


@pytest.fixture
def win(_main_window, monkeypatch):
    import ui.main_window as main_window
    w = _main_window
    monkeypatch.setattr(main_window.wx, "CallAfter", main_thread_call_after())
    w.statuses, w.beeps = [], []
    monkeypatch.setattr(w, "_show_status", w.statuses.append)
    monkeypatch.setattr(w, "_alert_beep", lambda: w.beeps.append(1))
    # Ctrl+S des tests : pas de « dernier projet » dans les préférences de la
    # session (la fenêtre d'un autre fichier l'ouvrirait au démarrage)
    monkeypatch.setattr(w, "_remember_project", lambda: None)
    w._project_modified = False
    w._new_project()
    yield w
    w._project_modified = False
    w._new_project()
    w._router.wait_loaded()


def _show(win, on_line=True):
    """Master affichée, et sa ligne choisie si on_line."""
    if not win._master_shown:
        win._toggle_master_shown()
    if on_line:
        win._track_list.SetSelection(win._router.num_tracks)
    return win._router.num_tracks


def _key(win, monkeypatch, key, ukey=0, ctrl=False, shift=False, alt=False, focus=None):
    """Vraie touche par KeyManager.handle, focus sur la liste des pistes."""
    monkeypatch.setattr(wx.Window, "FindFocus",
                        staticmethod(lambda: focus or win._track_list))
    ev = FakeEvent(key, ukey, ctrl, shift, alt)
    win._key_manager.handle(ev)
    return ev


# ---------------------------------------------------------------------------
# Noms
# ---------------------------------------------------------------------------

def test_names():
    from ui.mw_effects import tracks_text
    from ui.dialogs_effects import _used_label
    assert track_effects.fx_name(2) == "piste 3"
    assert track_effects.fx_name(MASTER) == "Master"
    assert track_effects.fx_of(2) == "de la piste 3"
    assert track_effects.fx_of(MASTER) == "du Master"
    assert tracks_text([MASTER]) == "Master"
    assert tracks_text([1, 2]) == "pistes 2, 3"
    assert _used_label(MASTER) == "Effets du &Master :"
    assert _used_label(0) == "Effets de la &piste 1 :"


# ---------------------------------------------------------------------------
# Affichage (M3)
# ---------------------------------------------------------------------------

def test_hidden_by_default(win):
    assert win._master_shown is False
    assert win._track_list.GetCount() == 16
    assert not win._on_master_line()
    assert win._master_menu_shown() is False


def test_ctrl_f8_shows_then_hides(win, monkeypatch):
    _key(win, monkeypatch, wx.WXK_F8, ctrl=True)
    assert win._master_shown is True
    assert win._track_list.GetCount() == 17
    assert win._track_list.GetString(16) == "Master - Volume 100 - Pan 0"
    assert win.statuses[-1] == "Piste Master affichée"
    assert win._project_modified
    assert win._master_menu_shown() is True
    n_undo = win._undo.last_entry()
    _key(win, monkeypatch, wx.WXK_F8, ctrl=True)
    assert win._master_shown is False and win._track_list.GetCount() == 16
    assert win.statuses[-1] == "Piste Master cachée"
    assert win._undo.last_entry() is n_undo          # sans Undo


def test_plain_f8_is_not_the_master(win, monkeypatch):
    called = []
    monkeypatch.setattr(win, "_toggle_monitor", lambda: called.append(1))
    _key(win, monkeypatch, wx.WXK_F8)
    assert called == [1] and win._master_shown is False


def test_menu_item_in_affichage():
    from ui import menu_bar
    items = [it for title, letter, its in menu_bar.MENUS if title == "Affichage"
             for it in its if it is not None]
    it = next(i for i in items if i.text() == "Afficher la piste Master")
    assert it.accel == "Ctrl+F8" and it.check == "_master_menu_shown"
    assert it.windows == (menu_bar.MAIN,)


def test_line_after_last_track_with_24_tracks(win):
    pat = win._pattern_list[win._cur_pattern_idx]     # un nombre par pattern (Phase 9 étape 15b1)
    pat._extend_tracks(24)
    win._apply_pattern_from_store(pat)
    win._refresh_track_list()
    _show(win)
    assert win._track_list.GetCount() == 25
    assert win._track_list.GetString(24).startswith("Master - ")
    assert win._on_master_line()


def test_label_effects_and_bypass(win):
    _show(win)
    win._master_fx = {"effects": [track_effects.new_effect("amplifier")],
                      "active": True, "bypass": False}
    assert win._master_label() == "Master - Volume 100 - Pan 0 [Effets]"
    win._master_fx["bypass"] = True
    assert win._master_label().endswith("[Effets] [Bypass]")
    win._master_fx["bypass"], win._master_fx["active"] = False, False
    assert win._master_label().endswith("[Effets] [Bypass]")
    win._master_fx = track_effects.default()
    win._master_fx["bypass"] = True                  # chaîne vide : rien à dire
    assert win._master_label() == "Master - Volume 100 - Pan 0"


def test_hidden_while_chosen_goes_back_to_current_track(win):
    win._go_to_track(5)
    _show(win)
    win._toggle_master_shown()
    assert win._track_list.GetSelection() == 5
    assert win._player._cur_track == 5


def test_hidden_from_other_line_keeps_selection(win):
    _show(win, on_line=False)
    win._go_to_track(3)
    win._track_list.SetSelection(3)
    win._toggle_master_shown()
    assert win._track_list.GetSelection() == 3


def test_on_master_line_needs_the_line(win):
    _show(win, on_line=False)
    win._track_list.SetSelection(15)
    assert not win._on_master_line()
    win._track_list.SetSelection(16)
    assert win._on_master_line()


# ---------------------------------------------------------------------------
# Piste courante (M8)
# ---------------------------------------------------------------------------

def test_choosing_master_line_keeps_current_track(win):
    win._go_to_track(15)
    _show(win)
    win._skip_next_track_select = False
    win._on_track_select(None)
    assert win._player._cur_track == 15
    assert win.statuses[-1] == "Master - Volume 100 - Pan 0"
    win._sync_effects_chain()
    assert win._audio_driver.live_bus == 15          # pads sur la dernière vraie piste


def test_down_from_last_track_reaches_master_line(win, monkeypatch):
    win._go_to_track(15)
    _show(win, on_line=False)
    win._track_list.SetSelection(15)
    ev = _key(win, monkeypatch, wx.WXK_DOWN)
    assert ev.skipped                                # GTK descend, Orca lit la ligne
    assert win._player._cur_track == 15
    assert win.statuses[-1].startswith("Master - Volume")


def test_shift_down_selection_stops_before_master(win, monkeypatch):
    """Vraie touche Shift+Bas sur la dernière piste : la sélection ne
    descend pas sur la ligne Master."""
    _show(win, on_line=False)
    win._go_to_track(15)
    win._track_list.SetSelection(15)
    bells = []
    monkeypatch.setattr(wx, "Bell", lambda: bells.append(1))
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)      # 1re frappe : piste 16 sélectionnée (24d2)
    assert win._player._cur_track == 15 and bells == []
    assert win._track_editor._sel_tracks == {15}
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)
    assert win._player._cur_track == 15
    assert bells == [1]
    assert 16 not in win._track_editor._sel_tracks


def test_menu_next_track_stops_before_master(win):
    _show(win, on_line=False)
    win._go_to_track(15)
    win._menu_step_track(1)
    assert win._player._cur_track == 15
    assert win.statuses[-1] == "Piste 16: dernière piste"


# ---------------------------------------------------------------------------
# Volume et pan (M4)
# ---------------------------------------------------------------------------

def test_alt_arrows_on_master_line(win, monkeypatch):
    _show(win)
    vol0, tvol = win._player.volume, win._router.get_track_volume(0)
    _key(win, monkeypatch, wx.WXK_DOWN, alt=True)      # Bas augmente (19b1)
    assert win._player.volume == vol0 + 5
    assert win.statuses[-1].startswith(f"Master: Volume {vol0 + 5}")
    assert win._router.get_track_volume(0) == tvol
    assert win._undo.last_entry().title == f"Volume global: {vol0 + 5}"
    _key(win, monkeypatch, wx.WXK_RIGHT, alt=True)
    assert win._player.pan == 10
    assert win.statuses[-1] == "Master: Pan 10"
    assert win._audio_driver.master_pan == 10        # balance du mix (14b1)
    assert win._track_list.GetString(16) == f"Master - Volume {vol0 + 5} - Pan 10"
    _key(win, monkeypatch, wx.WXK_LEFT, alt=True)
    _key(win, monkeypatch, wx.WXK_UP, alt=True)
    assert (win._player.volume, win._player.pan) == (vol0, 0)


def test_alt_arrows_elsewhere_still_on_track(win, monkeypatch):
    _show(win, on_line=False)
    win._go_to_track(0)
    win._track_list.SetSelection(0)
    vol0 = win._player.volume
    _key(win, monkeypatch, wx.WXK_UP, alt=True)        # Haut diminue (19b1)
    assert win._router.get_track_volume(0) == 95
    assert win._player.volume == vol0


def test_shift_backspace_on_master_line(win, monkeypatch):
    _show(win)
    win._apply_master(150, -30)
    _key(win, monkeypatch, wx.WXK_BACK, shift=True)
    assert (win._player.volume, win._player.pan) == (100, 0)
    assert win.statuses[-1] == "Master: Volume 100, Pan 0 (centre)"
    assert win._undo.last_entry().title == "Volume et pan Master : 100 / 0"
    last = win._undo.last_entry()
    _key(win, monkeypatch, wx.WXK_BACK, shift=True)  # déjà là : rien
    assert win._undo.last_entry() is last


def test_ctrl_down_updates_master_line(win, monkeypatch):
    _show(win, on_line=False)
    vol0 = win._player.volume
    _key(win, monkeypatch, wx.WXK_DOWN, ctrl=True, focus=win._pad_list)   # 19b1
    assert win._track_list.GetString(16) == f"Master - Volume {vol0 + 1} - Pan 0"


def test_mixer_menu_set_track_volume_goes_to_master(win, monkeypatch):
    _show(win)
    called = []
    monkeypatch.setattr(win, "_menu_set_master_volume", lambda: called.append("vol"))
    monkeypatch.setattr(win, "_menu_set_master_pan", lambda: called.append("pan"))
    monkeypatch.setattr(win, "_menu_set_value", lambda *a: called.append("piste"))  # jamais de vraie boîte
    win._menu_set_track_volume()
    win._menu_set_track_pan()
    assert called == ["vol", "pan"]


# ---------------------------------------------------------------------------
# Chaîne Master (M1, M4, M5)
# ---------------------------------------------------------------------------

def test_no_effect_no_chain_at_driver(win):
    _show(win)
    win._sync_effects_chain()
    assert win._audio_driver.master_chain is None


def test_add_effect_on_master(win):
    _show(win)
    win._menu_add_effect("amplifier")
    assert [e["name"] for e in win._master_fx["effects"]] == ["amplifier"]
    assert all(not fx["effects"] for fx in win._router._track_effects)
    chain = win._audio_driver.master_chain
    assert isinstance(chain, effects.Chain)
    assert [d["name"] for d in chain.describe()] == ["amplifier"]
    assert win.statuses[-1] == "Effet ajouté : Amplifier, Master"
    assert win._undo.last_entry().title == "Effet ajouté : Amplifier, Master"
    assert win._track_list.GetString(16).endswith("[Effets]")
    assert win._fx_menu_active() is True


def test_effect_elsewhere_stays_on_track(win):
    _show(win, on_line=False)
    win._track_list.SetSelection(2)
    win._go_to_track(2)
    win._menu_add_effect("amplifier")
    assert win._master_fx["effects"] == []
    assert win._router._track_effects[2]["effects"][0]["name"] == "amplifier"
    assert win._audio_driver.master_chain is None


def test_f9_and_ctrl_f9_on_master(win, monkeypatch):
    _show(win)
    win._menu_add_effect("amplifier")
    chain = win._audio_driver.master_chain
    _key(win, monkeypatch, wx.WXK_F9)
    assert win._master_fx["bypass"] is True and chain.bypass
    assert win.statuses[-1] == "Chaîne Master : bypass"
    assert win._track_list.GetString(16).endswith("[Bypass]")
    assert win._fx_menu_chain_bypass() is True
    _key(win, monkeypatch, wx.WXK_F9)
    assert not chain.bypass
    _key(win, monkeypatch, wx.WXK_F9, ctrl=True)
    assert all(e["bypass"] for e in win._master_fx["effects"])
    assert win.statuses[-1] == "Effets Master : tous en bypass"
    assert win._fx_menu_all_bypass() is True
    assert all(not fx["bypass"] for fx in win._router._track_effects)


def test_toggle_effects_on_master(win):
    _show(win)
    win._menu_add_effect("amplifier")
    win._menu_toggle_effects()
    assert win._master_fx["active"] is False
    assert win.statuses[-1] == "Effets retirés : Master"
    assert win._audio_driver.master_chain.bypass


def test_undo_restores_master_chain(win):
    _show(win)
    win._menu_add_effect("amplifier")
    win._undo_action()
    assert win._master_fx["effects"] == []
    assert win._audio_driver.master_chain is None
    assert win._master_shown is True                 # l'affichage reste


def test_params_dialog_without_effect_on_master(win):
    _show(win)
    win._effect_params_dialog()
    assert win.statuses[-1] == "Aucun effet sur le Master (Ctrl+Shift+F pour en ajouter)"


def test_add_dialog_targets_master(win, monkeypatch):
    _show(win)
    seen = {}

    class _Dlg:
        def __init__(self, parent, t, orig, apply=None, on_params=None):
            seen["t"] = t
            apply({"effects": [track_effects.new_effect("distortion")],
                   "active": True, "bypass": False})

        def ShowModal(self): return wx.ID_OK
        def history(self):
            return [("Effet ajouté : Distortion, Master",
                     {"effects": [track_effects.new_effect("distortion")],
                      "active": True, "bypass": False})]
        def Destroy(self): pass

    monkeypatch.setattr(win, "_add_effect_dialog_class", _Dlg)
    win._add_effect_dialog()
    assert seen["t"] == MASTER
    assert win._master_fx["effects"][0]["name"] == "distortion"
    assert win.statuses[-1] == "Effets du Master : 1 changement"
    assert win._undo.last_entry().title == "Effet ajouté : Distortion, Master"


# ---------------------------------------------------------------------------
# Sans objet (M4)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("key,ukey,mods", [
    (wx.WXK_F2, 0, ""), (wx.WXK_F3, 0, ""), (wx.WXK_F4, 0, ""), (wx.WXK_F8, 0, ""),
    (wx.WXK_DELETE, 0, ""), (ord("X"), ord("x"), ""), (ord("S"), ord("s"), ""),
    (ord("X"), 0, ""), (ord("R"), ord("r"), ""), (ord("R"), ord("R"), "shift"),
    (ord("R"), 0, "ctrl"), (wx.WXK_SPACE, 0, "shift"), (wx.WXK_UP, 0, "shift"),
    (wx.WXK_DOWN, 0, "shift"),
])
def test_track_keys_refused_on_master_line(win, monkeypatch, key, ukey, mods):
    _show(win)
    before = (list(win._router._track_mutes), list(win._router._track_solos),
              win._player.recording, win._exclusive)
    _key(win, monkeypatch, key, ukey, ctrl="ctrl" in mods, shift="shift" in mods)
    assert win.beeps == [1]
    assert win.statuses[-1] == "Master : sans objet"
    assert (list(win._router._track_mutes), list(win._router._track_solos),
            win._player.recording, win._exclusive) == before


@pytest.mark.parametrize("key,ukey,mods", [
    (wx.WXK_F9, 0, ""), (wx.WXK_F9, 0, "ctrl"), (wx.WXK_F8, 0, "ctrl"),
    (wx.WXK_UP, 0, "alt"), (ord("R"), 0, "ctrl shift"), (ord("X"), ord("X"), "shift"),
    (ord("S"), ord("S"), "shift"),
])
def test_other_keys_allowed_on_master_line(win, key, ukey, mods):
    import types
    _show(win)
    ctx = types.SimpleNamespace(key=key, ukey=ukey, ctrl="ctrl" in mods,
                                shift="shift" in mods, alt="alt" in mods)
    assert win._key_manager._master_line_refused(ctx) is False


def test_track_keys_work_off_master_line(win, monkeypatch):
    _show(win, on_line=False)
    win._go_to_track(0)
    win._track_list.SetSelection(0)
    _key(win, monkeypatch, ord("X"), ord("x"))
    assert win._router._track_mutes[0] is True and win.beeps == []


@pytest.mark.parametrize("mod", [None, wx.WXK_ALT, wx.WXK_CONTROL])
def test_enter_refused_on_master_line(win, monkeypatch, mod):
    _show(win)
    called = []
    for name in ("_assign_track_slot", "_track_properties_dialog", "_track_select_dialog"):
        monkeypatch.setattr(win, name, lambda n=name: called.append(n))
    monkeypatch.setattr(wx, "GetKeyState", lambda k: k in (wx.WXK_RETURN, mod))
    win._on_track_list_activate(None)
    assert called == [] and win.beeps == [1]
    assert win.statuses[-1] == "Master : sans objet"


def test_enter_off_master_line_assigns_slot(win, monkeypatch):
    _show(win, on_line=False)
    win._go_to_track(0)
    win._track_list.SetSelection(0)
    called = []
    monkeypatch.setattr(win, "_assign_track_slot", lambda: called.append(1))
    monkeypatch.setattr(wx, "GetKeyState", lambda k: k == wx.WXK_RETURN)
    win._on_track_list_activate(None)
    assert called == [1]


def test_apply_effects_and_post_fader_no_object(win):
    _show(win)
    pf = list(win._router._track_post_fader)
    assert win._menu_apply_effects() == 0
    win._menu_toggle_post_fader()
    assert win.beeps == [1, 1]
    assert win.statuses[-1] == "Master : sans objet"
    assert win._router._track_post_fader == pf
    assert win._fx_menu_post_fader() is True       # chaîne avant le volume global (16b1)


def test_post_fader_check_master_line_then_track(win):
    """Case « Effets Pré-Fader » (Phase 9 étape 16c1, tests de 16b1) :
    cochée sur la ligne Master, quel que soit le réglage de la piste
    courante ; hors de la ligne, celui de la piste courante."""
    cur = win._player._cur_track
    win._router.set_post_fader(cur, False)         # piste courante en Post-Fader
    _show(win)
    assert win._fx_menu_post_fader() is True
    win._track_list.SetSelection(cur)              # retour sur la piste
    assert win._fx_menu_post_fader() is False
    win._router.set_post_fader(cur, True)
    assert win._fx_menu_post_fader() is True


# ---------------------------------------------------------------------------
# Projet (M1)
# ---------------------------------------------------------------------------

def test_saved_and_reopened(win, tmp_path):
    _show(win)
    win._menu_add_effect("delay")
    path = str(tmp_path / "m.gvp")
    win._project_path = path
    win._save_project()
    d = json.load(open(path))["master"]
    assert d["shown"] is True
    assert [e["name"] for e in d["effects"]["effects"]] == ["delay"]
    assert "volume" in d and "pan" in d
    win._project_modified = False
    win._new_project()
    assert win._master_shown is False and win._master_fx["effects"] == []
    assert win._track_list.GetCount() == 16
    assert win._audio_driver.master_chain is None
    win._project_path = path
    win._load_project()
    assert win._master_shown is True
    assert [e["name"] for e in win._master_fx["effects"]] == ["delay"]
    assert win._track_list.GetCount() == 17
    assert isinstance(win._audio_driver.master_chain, effects.Chain)


def test_project_before_14f1_hidden_without_effect(win, tmp_path):
    _show(win)
    win._menu_add_effect("delay")
    path = str(tmp_path / "old.gvp")
    win._project_path = path
    win._save_project()
    data = json.load(open(path))
    data["master"] = {"volume": 90, "pan": 0}
    json.dump(data, open(path, "w"))
    win._load_project()
    assert win._master_shown is False and win._master_fx["effects"] == []
    assert win._player.volume == 90
    assert win._audio_driver.master_chain is None


def test_undo_state_keeps_display(win):
    state = win._capture_state()                     # Master cachée
    _show(win)
    win._restore_state(state)
    assert win._master_shown is True
    assert state["master"]["shown"] is False


def test_apply_master_track_damaged_values(win):
    win._apply_master_track({"shown": "oui", "effects": "abîmé"})
    assert win._master_shown is False
    assert win._master_fx == track_effects.default()


def test_init_hidden_without_effect():
    """Démarrage sans projet : seul _init_master_track décide (pas de
    _apply_master_track sur ce chemin)."""
    from types import SimpleNamespace
    from ui.mw_master import MasterTrackMixin
    ns = SimpleNamespace()
    MasterTrackMixin._init_master_track(ns)
    assert ns._master_shown is False
    assert ns._master_fx == track_effects.default()


def test_apply_effects_on_master_with_effect_is_no_object(win):
    _show(win)
    win._menu_add_effect("amplifier")
    win.beeps.clear()
    assert win._menu_apply_effects() == 0
    assert win.beeps == [1]
    assert win.statuses[-1] == "Master : sans objet"
    assert win._master_fx["active"] is True          # chaîne pas retirée
