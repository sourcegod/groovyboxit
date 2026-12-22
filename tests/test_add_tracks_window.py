#python3
"""
    File: tests/test_add_tracks_window.py
    Ajout et suppression de pistes dans la fenêtre principale (Phase 9
    étape 15e1, tests de 15d1, docs/DESIGN.md § Phase 9 étape 15a, D3-D11) :
    - AddTracksDialog : lignes qui portent leur sens (« Piste MIDI »,
      « 3 pistes »), défauts, bornes, ordre des champs, Entrée sur une liste ;
    - Ctrl+Shift+T (vraie touche) : dialogue avec les derniers choix,
      Annuler sans rien changer ;
    - ajout : après la piste courante, la première devient courante, type
      et canal 1, réglages, noms et événements des pistes déplacées, Undo
      (titre, rétablissement), maximum des Préférences (alerte, places
      restantes), ligne Master après la dernière piste ;
    - suppression : Suppr (vraie touche) sur la liste des pistes, sélection,
      piste courante (suivante, sinon précédente), sélection vidée, Undo,
      dernière piste et toutes les pistes refusées, ligne Master sans
      objet, Ctrl+Suppr efface sans supprimer ;
    - Edition > Supprimer selon le focus, menu Piste (éléments, raccourcis) ;
    - refus pendant l'enregistrement ;
    - état de la fenêtre : Mute / Solo d'avant le mode exclusif décalés et
      mode réappliqué, monitoring F8 fermé, chaînes d'effets des pistes
      déplacées oubliées, bus des pistes disparues retirés du pilote ;
    - projet : nombre de pistes enregistré et relu ;
    - changement de projet (Phase 9 étape 15e3, tests de 15e2) : Ctrl+N et
      Ctrl+O vident la sélection de pistes ; Annuler à la question
      d'enregistrement et un fichier illisible la gardent.
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx
from conftest import main_thread_call_after

import track_effects
from app_config import AppConfig
from pattern import TapeEvent, ETYPE_GRID
from ui.dialogs_simple import AddTracksDialog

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


class FakeAddDialog:
    """Dialogue factice : réponse donnée, arguments notés (jamais de vraie
    boîte modale dans les tests)."""
    opened = []

    def __init__(self, parent, kind_idx=0, count=1):
        FakeAddDialog.opened.append((kind_idx, count))

    answer = (wx.ID_OK, "midi", 1)

    def ShowModal(self):     return FakeAddDialog.answer[0]
    def get_kind(self):      return FakeAddDialog.answer[1]
    def get_count(self):     return FakeAddDialog.answer[2]
    def Destroy(self):       pass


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
    monkeypatch.setattr(w, "_remember_project", lambda: None)
    monkeypatch.setattr(w, "_add_tracks_dialog_factory", FakeAddDialog)
    FakeAddDialog.opened = []
    FakeAddDialog.answer = (wx.ID_OK, "midi", 1)
    w._project_modified = False
    w._new_project()
    w._init_track_count()
    w._player._cur_track = 0
    w._track_editor.clear_selection()       # Ctrl+N la vide depuis 15e2 ; ceinture
    yield w
    w._player.recording = False
    w._exclusive = w._exclusive_saved = None
    w._project_modified = False
    w._new_project()
    w._router.wait_loaded()


def _key(win, monkeypatch, key, ukey=0, ctrl=False, shift=False, alt=False, focus=None):
    """Vraie touche par KeyManager.handle, focus sur la liste des pistes."""
    monkeypatch.setattr(wx.Window, "FindFocus",
                        staticmethod(lambda: focus or win._track_list))
    ev = FakeEvent(key, ukey, ctrl, shift, alt)
    win._key_manager.handle(ev)
    return ev


def _store(win):
    return win._pattern_list[win._cur_pattern_idx]


def _mark(win):
    """Repères : volume 10 + t, nom « P<t+1> » (store), une frappe sur le
    pad t (pattern joué) pour chaque piste."""
    store, live = _store(win), win._player._pattern
    for t in range(win._router.num_tracks):
        win._router._track_volumes[t] = 10 + t
        store._track_names[t] = f"P{t + 1}"
        live._tape[t].append(TapeEvent(ETYPE_GRID, payload={"pad": t % 16, "vel": 100},
                                       time=0))


def _names(win):
    return list(_store(win)._track_names)


def _aligned(win):
    n = win._router.num_tracks
    store, live = _store(win), win._player._pattern
    assert store._num_tracks == live._num_tracks == n
    assert len(live._tape) == len(store._tape) == n
    for name in win._router.TRACK_LISTS:
        assert len(getattr(win._router, name)) == n, name
    assert win._track_list.GetCount() == n + bool(win._master_shown)
    return n


def _max_tracks(monkeypatch, value):
    monkeypatch.setattr(AppConfig, "max_tracks", property(lambda self: value))


# ---------------------------------------------------------------------------
# AddTracksDialog
# ---------------------------------------------------------------------------

@pytest.fixture
def dialogs():
    made = []
    yield made
    for d in made:
        d.Destroy()


def _dialog(dialogs, *args):
    if wx.GetApp() is None:
        wx.App(False)
    d = AddTracksDialog(None, *args)
    dialogs.append(d)
    return d


def test_dialog_lines_carry_their_meaning(dialogs):
    """Orca ne lit pas le libellé d'une liste : chaque ligne porte son sens
    (essai de 15d1, comme « Canal 1 » des propriétés de la piste)."""
    d = _dialog(dialogs)
    assert d.GetTitle() == "Ajout de pistes"
    assert d._kind_lb.GetStrings() == ["Piste MIDI", "Piste audio"]
    counts = d._count.GetStrings()
    assert len(counts) == 99
    assert counts[:3] == ["1 piste", "2 pistes", "3 pistes"] and counts[-1] == "99 pistes"
    assert isinstance(d._count, wx.ListBox)            # plus de SpinCtrl (essai)


def test_dialog_defaults_midi_one_track(dialogs):
    d = _dialog(dialogs)
    assert (d.get_kind(), d.get_count()) == ("midi", 1)
    assert d._kind_lb.GetStringSelection() == "Piste MIDI"


@pytest.mark.parametrize("kind_idx, count, expected", [
    (1, 3, ("audio", 3)), (0, 99, ("midi", 99)), (5, 0, ("audio", 1)),
    (-1, 150, ("midi", 99))])
def test_dialog_given_choices_bounded(dialogs, kind_idx, count, expected):
    d = _dialog(dialogs, kind_idx, count)
    assert (d.get_kind(), d.get_count()) == expected


def test_dialog_order_label_before_each_list(dialogs):
    d = _dialog(dialogs)
    kids = list(d.GetChildren())
    i_kind, i_count = kids.index(d._kind_lb), kids.index(d._count)
    assert i_kind < i_count
    assert kids[i_kind - 1].GetLabel() == "Type de piste :"
    assert kids[i_count - 1].GetLabel() == "Nombre de pistes (1 à 99) :"
    ok = [k for k in kids if isinstance(k, wx.Button) and k.GetId() == wx.ID_OK]
    assert ok and kids.index(ok[0]) > i_count


@pytest.mark.parametrize("which", ["_kind_lb", "_count"])
def test_dialog_enter_on_a_list_validates(dialogs, monkeypatch, which):
    d = _dialog(dialogs)
    ended = []
    monkeypatch.setattr(d, "EndModal", ended.append)
    lb = getattr(d, which)
    ev = wx.CommandEvent(wx.wxEVT_LISTBOX_DCLICK, lb.GetId())
    ev.SetEventObject(lb)
    lb.GetEventHandler().ProcessEvent(ev)
    assert ended == [wx.ID_OK]


# ---------------------------------------------------------------------------
# Ctrl+Shift+T et dialogue
# ---------------------------------------------------------------------------

def test_ctrl_shift_t_opens_dialog_then_adds(win, monkeypatch):
    props = []                                         # jamais de vraie boîte modale
    monkeypatch.setattr(win, "_track_properties_dialog", lambda: props.append(1))
    FakeAddDialog.answer = (wx.ID_OK, "audio", 2)
    _key(win, monkeypatch, ord('T'), ctrl=True, shift=True)
    assert FakeAddDialog.opened == [(0, 1)]
    assert win._router.num_tracks == 18
    assert win._router._track_kinds[1:3] == ["audio", "audio"]
    assert props == []                                 # plus les Propriétés (D10)


def test_dialog_keeps_last_choices(win):
    FakeAddDialog.answer = (wx.ID_OK, "audio", 3)
    win._add_tracks_dialog()
    win._add_tracks_dialog()
    assert FakeAddDialog.opened == [(0, 1), (1, 3)]


def test_dialog_cancel_changes_nothing(win):
    FakeAddDialog.answer = (wx.ID_CANCEL, "audio", 5)
    before = win._undo.can_undo()
    win._add_tracks_dialog()
    assert win._router.num_tracks == 16
    assert win.statuses[-1] == "Ajout de pistes annulé"
    assert win._undo.can_undo() == before
    win._add_tracks_dialog()
    assert FakeAddDialog.opened[-1] == (0, 1)          # choix annulé pas gardé


def test_dialog_destroyed_even_if_show_fails(win, monkeypatch):
    destroyed = []

    class Broken(FakeAddDialog):
        def ShowModal(self):
            raise RuntimeError("boîte")

        def Destroy(self):
            destroyed.append(1)
    monkeypatch.setattr(win, "_add_tracks_dialog_factory", Broken)
    with pytest.raises(RuntimeError):
        win._add_tracks_dialog()
    assert destroyed == [1]


# ---------------------------------------------------------------------------
# Ajout (D3, D4, D5, D9)
# ---------------------------------------------------------------------------

def test_add_after_current_first_becomes_current(win):
    _mark(win)
    win._player._cur_track = 4
    assert win._add_tracks(3, "midi") == [5, 6, 7]
    assert _aligned(win) == 19
    assert win._player._cur_track == 5
    assert win._track_list.GetSelection() == 5
    assert _names(win)[3:9] == ["P4", "P5", "", "", "", "P6"]
    assert win.statuses[-1] == "Ajout de 3 pistes MIDI : pistes 6 à 8"


def test_added_tracks_settings_and_moved_ones_kept(win):
    _mark(win)
    win._router._track_channels[7] = 9
    win._player._cur_track = 1
    win._add_tracks(2, "audio")
    r, live = win._router, win._player._pattern
    assert r._track_kinds[2:4] == ["audio", "audio"]
    assert r._track_channels[2:4] == [0, 0] and r._track_volumes[2:4] == [100, 100]
    assert r._track_channels[9] == 9                   # piste 8 d'avant, canal gardé
    assert r._track_volumes[9] == 17
    assert [ev.payload["pad"] for ev in live._tape[9]] == [7]
    assert live._tape[2] == [] and live._tape[3] == []


def test_add_one_track_wording(win, monkeypatch):
    _max_tracks(monkeypatch, 16)
    win._add_tracks(1, "midi")
    assert win.statuses[-1] == ("Ajout d'une piste MIDI impossible : maximum 16 pistes, "
                                "aucune piste possible")
    _max_tracks(monkeypatch, 99)
    win._add_tracks(1, "audio")
    assert win.statuses[-1] == "Ajout d'une piste audio : piste 2"
    assert win._undo.last_entry().title == "Ajout d'une piste audio"


def test_add_after_last_track(win):
    win._player._cur_track = 15
    assert win._add_tracks(2) == [16, 17]
    assert win._player._cur_track == 16


def test_add_undo_restores_tracks_and_settings(win, monkeypatch):
    _mark(win)
    win._player._cur_track = 2
    win._add_tracks(4, "midi")
    assert win._undo.last_entry().title == "Ajout de 4 pistes MIDI"
    _key(win, monkeypatch, ord('Z'), ctrl=True)
    assert _aligned(win) == 16
    assert win._router._track_volumes[:4] == [10, 11, 12, 13]
    assert _names(win)[3] == "P4"
    assert win.statuses[-1].startswith("Undo: Ajout de 4 pistes MIDI")


def test_add_beyond_max_refused(win, monkeypatch):
    _max_tracks(monkeypatch, 20)
    before = win._undo.can_undo()
    assert win._add_tracks(10) == []
    assert win._router.num_tracks == 16 and win.beeps == [1]
    assert win.statuses[-1] == ("Ajout de 10 pistes MIDI impossible : maximum 20 pistes, "
                                "4 pistes possibles")
    assert win._undo.can_undo() == before


def test_add_up_to_max_allowed(win, monkeypatch):
    _max_tracks(monkeypatch, 20)
    assert win._add_tracks(4) == [1, 2, 3, 4]
    assert win._router.num_tracks == 20 and win.beeps == []


@pytest.mark.parametrize("top, room_text", [
    (17, "1 piste possible"), (16, "aucune piste possible"), (10, "aucune piste possible")])
def test_add_beyond_max_room_wording(win, monkeypatch, top, room_text):
    _max_tracks(monkeypatch, top)
    win._add_tracks(2)
    assert win.statuses[-1].endswith(room_text)


def test_add_moves_selection(win):
    win._track_editor._sel_tracks = {0, 5}
    win._player._cur_track = 2
    win._add_tracks(2)
    assert win._track_editor._sel_tracks == {0, 7}


def test_master_line_stays_after_last_track(win):
    win._toggle_master_shown()
    try:
        win._add_tracks(3)
        n = _aligned(win)
        assert win._track_list.GetString(n).startswith("Master - ")
    finally:
        win._toggle_master_shown()


# ---------------------------------------------------------------------------
# Suppression (D6, D7, D8, D9)
# ---------------------------------------------------------------------------

def test_delete_key_removes_current_track(win, monkeypatch):
    _mark(win)
    win._player._cur_track = 3
    _key(win, monkeypatch, wx.WXK_DELETE)
    assert _aligned(win) == 15
    assert _names(win)[2:5] == ["P3", "P5", "P6"]
    assert win._player._cur_track == 3                 # la suivante (P5)
    assert win._router._track_volumes[3] == 14
    assert [ev.payload["pad"] for ev in win._player._pattern._tape[3]] == [4]
    assert win._undo.last_entry().title == "Suppression de la piste 4"
    assert win.statuses[-1] == "Suppression de la piste 4 — piste courante : 4"


def test_delete_selected_tracks_clears_selection(win, monkeypatch):
    _mark(win)
    win._track_editor._sel_tracks = {1, 4}
    win._player._cur_track = 4
    _key(win, monkeypatch, wx.WXK_DELETE)
    assert _aligned(win) == 14
    assert "P2" not in _names(win) and "P5" not in _names(win)
    assert win._track_editor._sel_tracks == set()
    assert _names(win)[win._player._cur_track] == "P6"
    assert win._undo.last_entry().title == "Suppression des pistes 2, 5"


def test_delete_last_tracks_current_becomes_previous(win, monkeypatch):
    _mark(win)
    win._track_editor._sel_tracks = {13, 15}
    win._player._cur_track = 15
    _key(win, monkeypatch, wx.WXK_DELETE)
    assert _names(win)[win._player._cur_track] == "P15"   # précédente de la dernière
    assert win._player._cur_track == 13


def test_delete_undo_restores_tracks(win, monkeypatch):
    _mark(win)
    win._track_editor._sel_tracks = {0, 1}
    _key(win, monkeypatch, wx.WXK_DELETE)
    _key(win, monkeypatch, ord('Z'), ctrl=True)
    assert _aligned(win) == 16
    assert _names(win)[:2] == ["P1", "P2"] and win._router._track_volumes[:2] == [10, 11]
    assert [ev.payload["pad"] for ev in win._player._pattern._tape[1]] == [1]


def test_delete_all_tracks_refused(win, monkeypatch):
    win._track_editor._sel_tracks = set(range(16))
    _key(win, monkeypatch, wx.WXK_DELETE)
    assert win._router.num_tracks == 16 and win.beeps == [1]
    assert win.statuses[-1] == "Impossible de supprimer toutes les pistes"


def test_delete_last_track_refused(win, monkeypatch):
    win._track_editor._sel_tracks = set(range(1, 16))
    _key(win, monkeypatch, wx.WXK_DELETE)
    assert _aligned(win) == 1
    before = win._undo.last_entry().title
    _key(win, monkeypatch, wx.WXK_DELETE)
    assert win._router.num_tracks == 1 and win.beeps == [1]
    assert win.statuses[-1] == "Impossible de supprimer la dernière piste"
    assert win._undo.last_entry().title == before


def test_delete_on_master_line_no_object(win, monkeypatch):
    win._toggle_master_shown()
    try:
        win._track_list.SetSelection(win._router.num_tracks)
        _key(win, monkeypatch, wx.WXK_DELETE)
        assert win._router.num_tracks == 16
        assert win.statuses[-1] == "Master : sans objet"
        win.statuses.clear()
        win.beeps.clear()
        assert win._remove_tracks() == []              # par le menu aussi
        assert win._router.num_tracks == 16
        assert win.statuses == ["Master : sans objet"] and win.beeps == [1]
    finally:
        win._toggle_master_shown()


def test_ctrl_delete_erases_without_removing(win, monkeypatch):
    _mark(win)
    win._player._cur_track = 2
    _key(win, monkeypatch, wx.WXK_DELETE, ctrl=True)
    assert _aligned(win) == 16
    assert win._player._pattern._tape[2] == []
    assert _names(win)[2] == "P3"


# ---------------------------------------------------------------------------
# Menus
# ---------------------------------------------------------------------------

def _item(title, text):
    from ui import menu_bar
    items = [it for t, letter, its in menu_bar.MENUS if t == title
             for it in its if it is not None and hasattr(it, "accel")]
    return next(i for i in items if i.text() == text)


def test_track_menu_items():
    from ui import menu_bar
    add = _item("Piste", "Ajouter des pistes…")
    assert (add.accel, add.call, add.windows) == ("Ctrl+Shift+T", "_add_tracks_dialog",
                                                  (menu_bar.MAIN,))
    rem = _item("Piste", "Supprimer les pistes")
    assert (rem.accel, rem.call) == ("Suppr", "_remove_tracks")
    props = _item("Piste", "Propriétés de la piste…")
    assert props.accel is None and props.call == "_track_properties_dialog"


def test_edit_delete_removes_with_track_list_focus(win, monkeypatch):
    win._player._cur_track = 5
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: win._track_list))
    win._menu_delete()
    assert win._router.num_tracks == 15


def test_edit_delete_does_nothing_elsewhere(win, monkeypatch):
    """Hors de la liste des pistes, Supprimer la sélection ne supprime ni
    n'efface rien (Phase 9 étape 28d1, § 28a1 X7)."""
    _mark(win)
    win._player._cur_track = 5
    tape = list(win._player._pattern._tape[5])
    hist = len(win._undo.history_list())
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: win._pattern_listbox))
    win._menu_delete()
    assert win._router.num_tracks == 16 and win._player._pattern._tape[5] == tape
    assert len(win._undo.history_list()) == hist and win.beeps
    assert win.statuses[-1] == ("Supprimer la sélection : dans la liste des pistes ; "
                                "pour effacer le contenu, Ctrl+Suppr")


# ---------------------------------------------------------------------------
# Enregistrement
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("how", ["recording", "count_in", "audio"])
def test_refused_while_recording(win, monkeypatch, how):
    if how == "recording":
        win._player.recording = True
    elif how == "count_in":
        monkeypatch.setattr(win._player, "_count_in", 2)
    else:
        monkeypatch.setattr(win, "_audio_rec", {"track": 0})
    assert win._add_tracks(1) == []
    assert win.statuses[-1] == "Ajout de pistes : impossible pendant l'enregistrement"
    assert win._remove_tracks() == []
    assert win.statuses[-1] == "Suppression de pistes : impossible pendant l'enregistrement"
    win._add_tracks_dialog()
    assert FakeAddDialog.opened == []                  # pas de dialogue
    assert win._router.num_tracks == 16 and len(win.beeps) == 3


# ---------------------------------------------------------------------------
# État de la fenêtre (D11)
# ---------------------------------------------------------------------------

def test_exclusive_saved_shifted_and_mode_reapplied(win):
    r = win._router
    win._player._cur_track = 1
    win._exclusive_saved = ([t == 3 for t in range(16)], [t == 8 for t in range(16)])
    win._exclusive = "solo"
    win._add_tracks(2)
    mutes, solos = win._exclusive_saved
    assert len(mutes) == len(solos) == 18
    assert mutes[5] and solos[10] and not any(mutes[2:4] + solos[2:4])
    assert r._track_solos == [t == 2 for t in range(18)]   # solo exclusif sur la nouvelle
    win._remove_tracks()                               # retire la piste 3 (courante)
    mutes, solos = win._exclusive_saved
    assert len(mutes) == 17 and mutes[4] and solos[9]
    assert r._track_solos == [t == win._player._cur_track for t in range(17)]


def test_monitor_closed_on_add_and_remove(win, monkeypatch):
    closed = []
    monkeypatch.setattr(win, "_monitor", object())
    monkeypatch.setattr(win, "_monitor_close", lambda: closed.append(1))
    win._monitor_failed = (3, "x", "")
    win._add_tracks(1)
    assert closed == [1] and win._monitor_failed is None
    win._remove_tracks()
    assert closed == [1, 1]


def test_effect_chains_of_moved_tracks_forgotten(win):
    driver = win._audio_driver
    fx = track_effects.default()
    fx["effects"] = [track_effects.new_effect("amplifier")]
    win._router._track_effects[1] = fx
    win._router._track_effects[6] = track_effects.copy_list([fx])[0]
    win._sync_effects_chain()
    keep, moved = win._fx_chains[1], win._fx_chains[6]
    win._player._cur_track = 3
    win._add_tracks(1)
    assert win._fx_chains[1] is keep                   # avant la place : gardée
    assert win._fx_chains[7] is not moved              # déplacée : refaite
    assert driver.bus_chain(7) is win._fx_chains[7]
    assert driver.bus_chain(6) is None


def test_effect_chain_of_first_moved_track_forgotten(win):
    """La piste juste à la place d'insertion est la première déplacée."""
    fx = track_effects.default()
    fx["effects"] = [track_effects.new_effect("amplifier")]
    win._router._track_effects[4] = fx
    win._sync_effects_chain()
    old = win._fx_chains[4]
    win._player._cur_track = 3                         # insertion avant la piste 5 (indice 4)
    win._add_tracks(1)
    assert 4 not in win._fx_chains
    assert win._fx_chains[5] is not old
    assert win._audio_driver.bus_chain(4) is None


def test_buses_of_removed_tracks_leave_the_driver(win):
    driver = win._audio_driver
    win._sync_effects_chain()
    assert 15 in driver.bus_ids()
    win._track_editor._sel_tracks = {0, 1, 2}
    win._remove_tracks()
    ids = [b for b in driver.bus_ids() if isinstance(b, int)]
    assert max(ids) == 12 and 13 not in ids


# ---------------------------------------------------------------------------
# Projet
# ---------------------------------------------------------------------------

def test_track_count_saved_and_reopened(win, tmp_path):
    win._add_tracks(2, "audio")
    path = str(tmp_path / "plus.gvp")
    win._project_path = path
    win._save_project()
    win._new_project()
    assert win._router.num_tracks == 16
    win._project_path = path
    win._load_project()
    assert _aligned(win) == 18
    assert win._router._track_kinds[1:3] == ["audio", "audio"]


# ---------------------------------------------------------------------------
# Changement de projet : sélection vidée (Phase 9 étape 15e3, tests de 15e2)
# ---------------------------------------------------------------------------

class FakeSaveConfirm:
    answer = wx.ID_CANCEL

    def __init__(self, *args, **kwargs):
        pass

    def ShowModal(self):
        return FakeSaveConfirm.answer

    def Destroy(self):
        pass


def _select(win, tracks):
    win._track_editor._sel_tracks = set(tracks)
    win._refresh_track_list()


def test_ctrl_n_clears_track_selection(win):
    _select(win, {2, 5})
    win._project_modified = False
    win._new_project()
    assert win._track_editor._sel_tracks == set()


def test_ctrl_n_cancelled_keeps_selection(win, monkeypatch):
    import ui.dialogs
    monkeypatch.setattr(ui.dialogs, "SaveConfirmDialog", FakeSaveConfirm)
    FakeSaveConfirm.answer = wx.ID_CANCEL
    _select(win, {2, 5})
    win._project_modified = True
    win._new_project()
    assert win._track_editor._sel_tracks == {2, 5}
    win._project_modified = False


def test_ctrl_n_after_no_save_clears_selection(win, monkeypatch):
    import ui.dialogs
    monkeypatch.setattr(ui.dialogs, "SaveConfirmDialog", FakeSaveConfirm)
    FakeSaveConfirm.answer = wx.ID_NO
    _select(win, {1})
    win._project_modified = True
    win._new_project()
    assert win._track_editor._sel_tracks == set()


def test_ctrl_o_clears_track_selection(win, tmp_path):
    path = str(tmp_path / "autre.gvp")
    win._project_path = path
    win._save_project()
    _select(win, {0, 3, 7})
    win._project_path = path
    win._load_project()
    assert win._track_editor._sel_tracks == set()


def test_ctrl_o_unreadable_file_keeps_selection(win, tmp_path):
    path = tmp_path / "abime.gvp"
    path.write_text("{ pas du json", encoding="utf-8")
    _select(win, {4, 6})
    win._project_path = str(path)
    win._load_project()
    assert win.statuses[-1].startswith("ERREUR chargement")
    assert win._track_editor._sel_tracks == {4, 6}


def test_suppr_after_ctrl_n_removes_only_current(win, monkeypatch):
    """Le cas de 15e1 : une sélection d'un autre projet ne doit plus servir."""
    _select(win, {0, 7})
    win._project_modified = False
    win._new_project()
    win._player._cur_track = 3
    _key(win, monkeypatch, wx.WXK_DELETE)
    assert win._router.num_tracks == 15
    assert win._undo.last_entry().title == "Suppression de la piste 4"
