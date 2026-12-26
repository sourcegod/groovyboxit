#python3
"""
    File: tests/test_ripple_window.py
    Mode Ripple dans la vraie fenêtre principale et le vrai éditeur MIDI
    (Phase 9 étape 30d2, tests de 30d1 ; docs/DESIGN.md § Phase 9 étape
    30a1 R2-R10, Avancement 30d1 et ses essais) :
    - dialogue RippleModeDialog : trois boutons radio, mode du pattern coché,
      Haut / Bas (et ceux du pavé) cochent le voisin, bip système aux deux
      bouts, touches avec modificateur laissées, Ok par défaut ;
    - Ctrl+Shift+P (fenêtre principale et éditeur) : mode du pattern, point
      d'Undo, annonces (annulé, inchangé) ; mode dans le libellé du menu
      Options (Item(text=), refresh_checks) ; Dupliquer le pattern le copie ;
    - Ctrl+X / Ctrl+Suppr en Ripple : la suite recule, Sur une piste la
      courante seule, Sur toutes les pistes pattern raccourci ; Ctrl+D hors
      Ripple avec toutes les pistes ;
    - Ctrl+V en Ripple : suite poussée de la longueur exacte, première piste
      du presse-papier seule Sur une piste, au-delà de la fin (pattern
      allongé), Shift+V sans poussée, presse-papier des événements ;
    - position à la fin du collage et du media, Ctrl+Z avant, Shift+Z après
      même si l'on a bougé entre-temps (position / position_after) ;
    - éditeur MIDI : Ctrl+X et Suppr en Ripple, refus d'un événement non
      sélectionné, curseur sur la suite après un collage ;
    - Insérer un media en Ripple : suite poussée de la longueur du media,
      rien à pousser à la fin ;
    - Ctrl+G : champ bar:beat:tick en premier, Ok lit le champ, position
      annoncée ; liste des patterns réécrite ligne à ligne.
    Date: Sat, 26/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import ripple
import ui.mew_navigation as mew_navigation
import ui.mw_patterns as mw_patterns
from menukeys.keys import key_event
from pattern import ETYPE_AUDIO, ETYPE_CC, ETYPE_PATCH, TapeEvent
from track_editor import _EventClipboard
from ui import menu_bar
from ui.dialogs_simple import RippleModeDialog
from ui.dialogs_temporal import GotoDialog
from test_add_tracks_window import _main_window, win, _key, _store      # noqa: F401
from test_media_insert_window import (FakeBrowser, FakeMidiDialog, SR,   # noqa: F401
                                      _audio_track, _clips, _wav, media)

pytestmark = pytest.mark.gui


def N(t, note=60, dur=100):
    return TapeEvent(ETYPE_PATCH, dur=dur, payload={"note": note, "vel": 100}, time=t)


def CC(t, value=90):
    return TapeEvent(ETYPE_CC, payload={"cc_num": 7, "value": value}, time=t)


KEYS = {
    "C": (ord('C'), dict(ctrl=True)),
    "X": (ord('X'), dict(ctrl=True)),
    "D": (ord('D'), dict(ctrl=True)),
    "Del": (wx.WXK_DELETE, dict(ctrl=True)),
    "V": (ord('V'), dict(ctrl=True)),
    "ShiftV": (ord('V'), dict(shift=True)),
    "P": (ord('P'), dict(ctrl=True, shift=True)),
}


def _press(win, mp, name):
    key, kw = KEYS[name]
    return _key(win, mp, key, focus=win._cells[0][0], **kw)


def _times(win, t=0):
    return sorted(e.time for e in win._player._pattern._tape[t])


def _lims(win, left, right):
    win._track_editor._lim_left, win._track_editor._lim_right = left, right


def _title(win):
    return win._undo.last_entry().title


def _mode(win, mode):
    _store(win)._ripple = mode


@pytest.fixture
def mw(win, monkeypatch):
    """Fenêtre prête : 2 mesures de 16 pas, toutes les pistes vides,
    presse-papiers vides, sans limiteurs, position au début, Ripple
    désactivé."""
    win._resize_live_pattern(2, 16)
    live = win._player._pattern
    for t in range(win._router.num_tracks):
        live._tape[t] = []
    _store(win).copy_from(live)
    _mode(win, ripple.OFF)
    te = win._track_editor
    te._clipboard = te._event_clipboard = None
    te._lim_left = te._lim_right = None
    te.clear_selection()
    p = win._player
    p._resume_offset = 0.0
    win.statuses.clear()
    win.beeps.clear()
    monkeypatch.setattr(win, "_save_project_as", lambda: False)
    yield win
    p.playing = p.recording = False
    p._resume_offset = 0.0
    te._clipboard = te._event_clipboard = None
    te._lim_left = te._lim_right = None
    _mode(win, ripple.OFF)


def _copy(win, mp, left, right, track=0):
    """Ctrl+C de [left, right] (limiteur droit inclus) sur la piste track,
    puis limiteurs retirés."""
    win._player._cur_track = track
    _lims(win, left, right)
    _press(win, mp, "C")
    _lims(win, None, None)


# ---------------------------------------------------------------------------
# Dialogue : boutons radio (R4, essais de 30d1)
# ---------------------------------------------------------------------------

LABELS = [lbl for _m, lbl in ripple.MODES]


@pytest.fixture
def dlg(win):
    bells = []
    d = RippleModeDialog(win, LABELS, 1, bell=lambda: bells.append(1))
    d.bells = bells
    yield d
    d.Destroy()


def _radio_key(d, key, **mods):
    ev = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
    ev.SetKeyCode(key)
    ev.SetControlDown(mods.get("ctrl", False))
    ev.SetShiftDown(mods.get("shift", False))
    ev.SetAltDown(mods.get("alt", False))
    rb = d._radios[d.get_mode_idx()]
    ev.SetEventObject(rb)
    rb.GetEventHandler().ProcessEvent(ev)


def test_dialog_three_radios_mode_checked(dlg):
    assert [rb.GetLabel() for rb in dlg._radios] == \
        ["Désactivé", "Sur une piste", "Sur toutes les pistes"]
    assert [rb.GetValue() for rb in dlg._radios] == [False, True, False]
    assert dlg.get_mode_idx() == 1
    assert dlg._radios[0].GetWindowStyle() & wx.RB_GROUP


@pytest.mark.parametrize("idx", [-3, 7])
def test_dialog_mode_index_bounded(win, idx):
    d = RippleModeDialog(win, LABELS, idx)
    try:
        assert d.get_mode_idx() == (0 if idx < 0 else 2)
    finally:
        d.Destroy()


def test_dialog_down_and_up_check_the_neighbour(dlg):
    assert dlg.step_mode(1) == 2 and dlg.get_mode_idx() == 2
    assert dlg.step_mode(-1) == 1 and dlg.get_mode_idx() == 1
    assert dlg.step_mode(-1) == 0 and dlg.get_mode_idx() == 0
    assert dlg.bells == []


def test_dialog_system_bell_at_both_ends(dlg):
    dlg.step_mode(-1)
    assert dlg.step_mode(-1) == 0 and dlg.get_mode_idx() == 0 and dlg.bells == [1]
    dlg.step_mode(1)
    dlg.step_mode(1)
    assert dlg.step_mode(1) == 2 and dlg.get_mode_idx() == 2 and dlg.bells == [1, 1]


def test_dialog_bell_is_the_system_bell_by_default(win):
    d = RippleModeDialog(win, LABELS, 0)
    try:
        assert d._bell is wx.Bell
    finally:
        d.Destroy()


@pytest.mark.parametrize("key, idx", [(wx.WXK_DOWN, 2), (wx.WXK_UP, 0),
                                      (wx.WXK_NUMPAD_DOWN, 2), (wx.WXK_NUMPAD_UP, 0)])
def test_dialog_arrow_keys_check(dlg, key, idx):
    _radio_key(dlg, key)
    assert dlg.get_mode_idx() == idx


@pytest.mark.parametrize("mods", [dict(ctrl=True), dict(shift=True), dict(alt=True)])
def test_dialog_arrow_with_a_modifier_left_alone(dlg, mods):
    _radio_key(dlg, wx.WXK_DOWN, **mods)
    assert dlg.get_mode_idx() == 1 and dlg.bells == []


def test_dialog_other_keys_left_alone(dlg):
    _radio_key(dlg, wx.WXK_RIGHT)
    _radio_key(dlg, ord('A'))
    assert dlg.get_mode_idx() == 1 and dlg.bells == []


def test_dialog_ok_is_the_default_button(dlg):
    ok = dlg.FindWindow(wx.ID_OK)
    assert dlg.GetDefaultItem().GetId() == wx.ID_OK and ok.GetLabel() == "Ok"
    assert dlg.FindWindow(wx.ID_CANCEL).GetLabel() == "Annuler"


# ---------------------------------------------------------------------------
# Ctrl+Shift+P, menu, Dupliquer le pattern (R3, R4)
# ---------------------------------------------------------------------------

class FakeRippleDialog:
    """Dialogue factice : réponse (code, index), arguments notés."""
    seen = []
    answer = (wx.ID_OK, 1)

    def __init__(self, parent, labels, mode_idx):
        FakeRippleDialog.seen.append((parent, list(labels), mode_idx))

    def ShowModal(self):
        return FakeRippleDialog.answer[0]

    def get_mode_idx(self):
        return FakeRippleDialog.answer[1]

    def Destroy(self):
        pass


@pytest.fixture
def fake_dlg(mw, monkeypatch):
    monkeypatch.setattr(mw, "_ripple_dialog_factory", FakeRippleDialog)
    monkeypatch.setattr(FakeRippleDialog, "seen", [])
    monkeypatch.setattr(FakeRippleDialog, "answer", (wx.ID_OK, 1))
    return FakeRippleDialog


def test_ctrl_shift_p_sets_the_mode_with_undo(mw, fake_dlg, monkeypatch):
    mw._project_modified = False
    n = len(mw._undo.history_list())
    _press(mw, monkeypatch, "P")
    assert fake_dlg.seen == [(mw, LABELS, 0)]
    assert _store(mw)._ripple == ripple.TRACK and mw._ripple_on()
    assert mw.statuses[-1] == "Ripple : sur une piste"
    assert len(mw._undo.history_list()) == n + 1
    assert _title(mw) == "Mode Ripple : sur une piste"
    assert mw._project_modified
    mw._undo_action()
    assert _store(mw)._ripple == ripple.OFF and not mw._ripple_on()
    mw._redo_action()
    assert _store(mw)._ripple == ripple.TRACK


def test_ctrl_shift_p_dialog_on_the_mode_of_the_pattern(mw, fake_dlg, monkeypatch):
    _mode(mw, ripple.ALL)
    fake_dlg.answer = (wx.ID_OK, 0)
    _press(mw, monkeypatch, "P")
    assert fake_dlg.seen[-1][2] == 2
    assert _store(mw)._ripple == ripple.OFF and mw.statuses[-1] == "Ripple : désactivé"


def test_ctrl_shift_p_cancel_and_unchanged(mw, fake_dlg, monkeypatch):
    n = len(mw._undo.history_list())
    fake_dlg.answer = (wx.ID_CANCEL, 2)
    _press(mw, monkeypatch, "P")
    assert mw.statuses[-1] == "Mode Ripple : annulé" and _store(mw)._ripple == ripple.OFF
    fake_dlg.answer = (wx.ID_OK, 0)
    _press(mw, monkeypatch, "P")
    assert mw.statuses[-1] == "Mode Ripple inchangé : désactivé"
    assert len(mw._undo.history_list()) == n


def test_ctrl_shift_p_index_out_of_range_bounded(mw, fake_dlg):
    fake_dlg.answer = (wx.ID_OK, 9)
    assert mw._ripple_mode_dialog() is True
    assert _store(mw)._ripple == ripple.ALL


def test_mode_kept_by_the_pattern_of_the_store(mw):
    _mode(mw, "track")
    assert mw._ripple_mode() == ripple.TRACK
    _mode(mw, "n'importe quoi")
    assert mw._ripple_mode() == ripple.OFF


def _menu_label(window):
    bar = window.GetMenuBar()
    mid = [m for m, it in window._menu_items.items()
           if getattr(it, "text_of", None) == "_ripple_menu_label"][0]
    return bar.FindItemById(mid).GetItemLabel()


def test_menu_label_says_the_mode(mw):
    assert mw._ripple_menu_label() == "Mode Ripple (auto-&décalage) : Désactivé…"
    menu_bar.refresh_checks(mw)
    assert _menu_label(mw) == "Mode Ripple (auto-&décalage) : Désactivé…"
    _mode(mw, ripple.ALL)
    menu_bar.refresh_checks(mw)
    assert _menu_label(mw) == "Mode Ripple (auto-&décalage) : Sur toutes les pistes…"


def test_menu_built_with_the_mode(mw, monkeypatch):
    """Menu construit : le libellé dit déjà le mode, avant tout
    rafraîchissement."""
    _mode(mw, ripple.TRACK)
    item = [it for it in mw._menu_items.values()
            if getattr(it, "text_of", None) == "_ripple_menu_label"][0]
    monkeypatch.setattr(mw, "_menu_items", {})
    monkeypatch.setattr(mw, "_menu_unavailable", set())
    menu = menu_bar._build_menu(mw, mw._menu_kind, [item])
    try:
        assert [mi.GetItemLabel() for mi in menu.GetMenuItems()] == \
            ["Mode Ripple (auto-&décalage) : Sur une piste…"]
    finally:
        menu.Destroy()


def test_item_label_text_method():
    class W:
        def lbl(self):
            return "Dit &l'état"

    item = menu_bar.Item("Fixe", windows=("main",), text="lbl")
    assert menu_bar.item_label(W(), "main", item) == "Dit &l'état"
    assert menu_bar.item_label(W(), "songs", item) == "Fixe" + menu_bar.UNAVAILABLE
    assert menu_bar.item_label(object(), "main", item) == "Fixe"
    plain = menu_bar.Item("Fixe", windows=("main",))
    assert plain.text_of is None and menu_bar.item_label(W(), "main", plain) == "Fixe"


def test_item_label_empty_text_keeps_the_fixed_label():
    class W:
        def lbl(self):
            return None

    item = menu_bar.Item("Fixe", windows=("main",), text="lbl")
    assert menu_bar.item_label(W(), "main", item) == "Fixe"


def test_duplicate_pattern_copies_the_mode(mw, monkeypatch):
    _mode(mw, ripple.TRACK)

    class FakeSave:
        def __init__(self, parent, idx, name):
            pass

        def ShowModal(self):
            return wx.ID_OK

        def get_selection(self):
            return 5

        def get_name(self):
            return "Copie"

        def Destroy(self):
            pass

    monkeypatch.setattr(mw_patterns, "SavePatternDialog", FakeSave)
    mw._pattern_list[5]._ripple = ripple.ALL
    mw._save_pattern_as()
    assert mw._pattern_list[5]._ripple == ripple.TRACK
    mw._undo_action()
    assert mw._pattern_list[5]._ripple == ripple.ALL


# ---------------------------------------------------------------------------
# Couper, effacer en Ripple ; Ctrl+D hors Ripple (R5, R6, R8)
# ---------------------------------------------------------------------------

def test_ctrl_x_track_closes_the_gap_of_the_current_track(mw, monkeypatch):
    _mode(mw, ripple.TRACK)
    live = mw._player._pattern
    live._tape[0] = [N(0), N(4), N(8), N(20)]
    live._tape[1] = [N(8), N(20)]
    _lims(mw, 4, 7)
    _press(mw, monkeypatch, "X")
    assert _times(mw, 0) == [0, 4, 16] and _times(mw, 1) == [8, 20]
    assert live._num_bars == 2
    assert mw.statuses[-1] == ("Ripple, coupé : piste 1 de 1:2:1 à 1:3:1 ; "
                               "suite reculée de 4 ticks")
    assert _title(mw).startswith("Ripple, ")
    assert mw._track_editor.has_clipboard()
    mw._undo_action()
    assert _times(mw, 0) == [0, 4, 8, 20]


def test_ctrl_del_track_closes_the_gap_without_clipboard(mw, monkeypatch):
    _mode(mw, ripple.TRACK)
    mw._player._pattern._tape[0] = [N(4), N(8)]
    _lims(mw, 4, 7)
    _press(mw, monkeypatch, "Del")
    assert _times(mw) == [4]
    assert mw.statuses[-1].startswith("Ripple, effacé : piste 1 de 1:2:1 à 1:3:1")
    assert not mw._track_editor.has_clipboard()


def test_ctrl_x_all_shrinks_the_pattern(mw, monkeypatch):
    _mode(mw, ripple.ALL)
    live = mw._player._pattern
    live._tape[0] = [N(0), N(20)]
    live._tape[1] = [N(18)]
    _lims(mw, 16, 31)
    mw._player._resume_offset = 24.0
    _press(mw, monkeypatch, "X")
    assert live._num_bars == 1
    assert _times(mw, 0) == [0] and _times(mw, 1) == []
    assert mw.statuses[-1].startswith("Ripple, coupé : toutes les pistes de 2:1:1 à 3:1:1")
    assert mw.statuses[-1].endswith(" ; pattern raccourci de 1 mesure")
    assert mw._player._current_offset() < 16                 # ramenée dans le pattern
    mw._undo_action()
    assert mw._player._pattern._num_bars == 2


def test_ctrl_x_all_cuts_empty_bars_at_the_end(mw, monkeypatch):
    _mode(mw, ripple.ALL)
    mw._player._pattern._tape[0] = [N(0)]
    _lims(mw, 16, 31)
    _press(mw, monkeypatch, "X")
    assert mw._player._pattern._num_bars == 1 and mw.beeps == []
    assert mw.statuses[-1].endswith("rien dans la plage ; pattern raccourci de 1 mesure")


def test_ctrl_x_track_nothing_in_the_range_beeps(mw, monkeypatch):
    _mode(mw, ripple.TRACK)
    mw._player._pattern._tape[0] = [N(0)]
    _lims(mw, 16, 31)
    n = len(mw._undo.history_list())
    _press(mw, monkeypatch, "X")
    assert mw.beeps == [1]
    assert mw.statuses[-1] == "Couper avec silence : rien sur la piste 1 de 2:1:1 à 3:1:1"
    assert len(mw._undo.history_list()) == n and mw._player._pattern._num_bars == 2


def test_ctrl_x_off_leaves_a_silence(mw, monkeypatch):
    mw._player._pattern._tape[0] = [N(4), N(8)]
    _lims(mw, 4, 7)
    _press(mw, monkeypatch, "X")
    assert _times(mw) == [8]
    assert mw.statuses[-1].startswith("Coupé avec silence")


def test_ctrl_d_off_with_all_tracks_shrinks_the_pattern(mw, monkeypatch):
    live = mw._player._pattern
    live._tape[0] = [N(0), N(20)]
    te = mw._track_editor
    te._sel_tracks.update(range(live._num_tracks))
    _lims(mw, 16, 31)
    _press(mw, monkeypatch, "D")
    assert live._num_bars == 1 and _times(mw) == [0]
    assert mw.statuses[-1].endswith(" ; pattern raccourci de 1 mesure")
    assert not mw.statuses[-1].startswith("Ripple")


def test_ctrl_d_off_on_one_track_keeps_the_length(mw, monkeypatch):
    mw._player._pattern._tape[0] = [N(0), N(20)]
    _lims(mw, 16, 19)
    _press(mw, monkeypatch, "D")
    assert mw._player._pattern._num_bars == 2 and _times(mw) == [0, 16]


# ---------------------------------------------------------------------------
# Coller en Ripple (R6, R7, essais de 30d1)
# ---------------------------------------------------------------------------

def test_ctrl_v_track_pushes_the_current_track(mw, monkeypatch):
    live = mw._player._pattern
    live._tape[0] = [N(4), N(10)]
    live._tape[1] = [N(10)]
    _copy(mw, monkeypatch, 4, 7)
    _mode(mw, ripple.TRACK)
    mw._player._resume_offset = 8.0
    _press(mw, monkeypatch, "V")
    assert _times(mw, 0) == [4, 8, 14]                   # 10 poussée de 4, collé à 8
    assert _times(mw, 1) == [10]                         # Sur une piste : rien d'autre
    assert live._num_bars == 2
    assert mw.statuses[-1] == ("Ripple, collé à partir de la Piste 1, 1:3:1 ; "
                               "suite poussée de 4 ticks ; position 1:4:1")
    assert _title(mw) == "Ripple, coller piste 1, 1:3:1"
    mw._undo_action()
    assert _times(mw, 0) == [4, 10] and mw._player._current_offset() == 8


def test_ctrl_v_track_pastes_the_first_track_of_the_clipboard_only(mw, monkeypatch):
    live = mw._player._pattern
    live._tape[0] = [N(4)]
    live._tape[1] = [N(5), N(12)]
    te = mw._track_editor
    te._sel_tracks.update({0, 1})
    _copy(mw, monkeypatch, 4, 7)
    te.clear_selection()
    _mode(mw, ripple.TRACK)
    mw._player._cur_track = 1
    mw._player._resume_offset = 8.0
    _press(mw, monkeypatch, "V")
    assert _times(mw, 1) == [5, 8, 16]                   # piste 1 du presse-papier
    assert _times(mw, 2) == []
    assert mw.statuses[-1].endswith("première piste du presse-papier seule ; position 1:4:1")


def test_ctrl_v_all_pushes_every_track_and_grows(mw, monkeypatch):
    live = mw._player._pattern
    live._tape[0] = [N(4)]
    live._tape[3] = [N(20)]
    _copy(mw, monkeypatch, 4, 7)
    _mode(mw, ripple.ALL)
    mw._player._resume_offset = 8.0
    live._tempo_changes = [(20, 140)]
    mw._player._set_changes(live._tempo_changes)
    _press(mw, monkeypatch, "V")
    assert _times(mw, 0) == [4, 8] and _times(mw, 3) == [24]
    assert live._num_bars == 3                           # toutes : comme des mesures insérées
    assert [t for t, _b in live._tempo_changes] == [24]  # le tempo suit
    mw._undo_action()
    assert mw._player._pattern._num_bars == 2


def test_ctrl_v_all_moves_the_limiters(mw, monkeypatch):
    mw._player._pattern._tape[0] = [N(4)]
    _copy(mw, monkeypatch, 4, 7)
    _mode(mw, ripple.ALL)
    _lims(mw, 20, 23)
    mw._player._resume_offset = 8.0
    _press(mw, monkeypatch, "V")
    te = mw._track_editor
    assert (te._lim_left, te._lim_right) == (24, 27)
    _mode(mw, ripple.TRACK)
    mw._player._resume_offset = 8.0
    _press(mw, monkeypatch, "V")                         # Sur une piste : limiteurs gardés
    assert (te._lim_left, te._lim_right) == (24, 27)


def test_ctrl_v_beyond_the_end_grows_the_pattern(mw, monkeypatch):
    mw._player._pattern._tape[0] = [N(4)]
    _copy(mw, monkeypatch, 4, 7)
    _mode(mw, ripple.TRACK)
    mw._player._resume_offset = 72.0                      # mesure 5 d'un pattern de 2
    _press(mw, monkeypatch, "V")
    live = mw._player._pattern
    assert live._num_bars == 5 and _times(mw) == [4, 72]
    msg = mw.statuses[-1]
    assert "suite poussée" not in msg
    assert msg == ("Ripple, collé à partir de la Piste 1, 5:3:1 ; "
                   "pattern allongé à 5 mesures ; position 5:4:1")


def test_ctrl_v_at_the_end_pushes_nothing(mw, monkeypatch):
    mw._player._pattern._tape[0] = [N(4)]
    _copy(mw, monkeypatch, 4, 7)
    _mode(mw, ripple.TRACK)
    mw._player._resume_offset = 32.0
    _press(mw, monkeypatch, "V")
    assert _times(mw) == [4, 32] and mw._player._pattern._num_bars == 3
    assert "suite poussée" not in mw.statuses[-1]


def test_ctrl_v_push_beyond_max_bars_refused(mw, monkeypatch):
    from pattern import Pattern
    mw._player._pattern._tape[0] = [N(4)]
    _copy(mw, monkeypatch, 4, 7)
    _mode(mw, ripple.ALL)
    monkeypatch.setattr(Pattern, "MAX_BARS", 2)
    n = len(mw._undo.history_list())
    mw._player._resume_offset = 8.0
    _press(mw, monkeypatch, "V")
    assert mw.beeps and mw.statuses[-1].startswith("Coller impossible : ")
    assert len(mw._undo.history_list()) == n and _times(mw) == [4]


def test_shift_v_in_ripple_merges_without_pushing(mw, monkeypatch):
    live = mw._player._pattern
    live._tape[0] = [N(4), N(10)]
    _copy(mw, monkeypatch, 4, 7)
    _mode(mw, ripple.TRACK)
    mw._player._resume_offset = 8.0
    _press(mw, monkeypatch, "ShiftV")
    assert _times(mw) == [4, 8, 10]                      # rien poussé
    assert mw.statuses[-1].startswith("Mélangé à partir de la Piste 1, 1:3:1")


def test_off_ctrl_v_replaces_without_pushing(mw, monkeypatch):
    live = mw._player._pattern
    live._tape[0] = [N(4), N(9), N(12)]
    _copy(mw, monkeypatch, 4, 7)
    mw._player._resume_offset = 8.0
    _press(mw, monkeypatch, "V")
    assert _times(mw) == [4, 8, 12]                      # 9 remplacé, 12 en place


def _event_clipboard(win, length=4):
    win._track_editor._event_clipboard = _EventClipboard(
        [{"rel_track": 0, "rel_offset": 0, "tape": N(0)},
         {"rel_track": 0, "rel_offset": 1.5, "tape": CC(1.5)}], length=length)


def test_event_clipboard_ctrl_v_in_ripple_pushes(mw, monkeypatch):
    mw._player._pattern._tape[0] = [N(10)]
    _event_clipboard(mw)
    _mode(mw, ripple.TRACK)
    mw._player._resume_offset = 8.0
    _press(mw, monkeypatch, "V")
    assert _times(mw) == [8, 9.5, 14]
    assert mw.statuses[-1] == ("Ripple, collé : 2 événements, piste 1 à 1:3:1 ; "
                               "suite poussée de 4 ticks ; position 1:4:1")
    assert mw._player._current_offset() == 12


def test_event_clipboard_ctrl_v_beyond_the_end(mw, monkeypatch):
    _event_clipboard(mw)
    _mode(mw, ripple.TRACK)
    mw._player._resume_offset = 46.0
    _press(mw, monkeypatch, "V")
    assert _times(mw) == [46, 47.5] and mw._player._pattern._num_bars == 4
    assert "pattern allongé à 4 mesures" in mw.statuses[-1]


def test_event_clipboard_shift_v_beyond_the_end_in_ripple(mw, monkeypatch):
    _event_clipboard(mw)
    _mode(mw, ripple.TRACK)
    mw._player._resume_offset = 40.0
    _press(mw, monkeypatch, "ShiftV")
    assert _times(mw) == [40, 41.5] and mw._player._pattern._num_bars == 3


def test_event_clipboard_shift_v_beyond_the_end_off_refused(mw, monkeypatch):
    _event_clipboard(mw)
    mw._player._resume_offset = 40.0
    n = len(mw._undo.history_list())
    _press(mw, monkeypatch, "ShiftV")
    assert _times(mw) == [] and mw._player._pattern._num_bars == 2
    assert mw.beeps and len(mw._undo.history_list()) == n


# ---------------------------------------------------------------------------
# Position après un collage : fin, Ctrl+Z avant, Shift+Z après (essais)
# ---------------------------------------------------------------------------

def test_two_ctrl_v_follow_each_other(mw, monkeypatch):
    mw._player._pattern._tape[0] = [N(4), N(6)]
    _copy(mw, monkeypatch, 4, 7)
    mw._player._resume_offset = 16.0
    _press(mw, monkeypatch, "V")
    _press(mw, monkeypatch, "V")
    assert _times(mw) == [4, 6, 16, 18, 20, 22]
    assert mw._player._current_offset() == 24
    assert mw.statuses[-1].endswith("; position 2:3:1")


def test_undo_and_redo_positions_even_after_moving(mw, monkeypatch):
    p = mw._player
    p._pattern._tape[0] = [N(4)]
    _copy(mw, monkeypatch, 4, 7)
    p._resume_offset = 18.0
    _press(mw, monkeypatch, "V")
    state = mw._undo.last_entry().state
    assert state["position"] == 18 and state["position_after"] == 22
    p._go_to_offset(27.0)                               # lecture puis pause
    mw._undo_action()
    assert p._current_offset() == 18
    p._go_to_offset(3.0)
    mw._redo_action()
    assert p._current_offset() == 22
    p._go_to_offset(9.0)
    mw._undo_action()
    assert p._current_offset() == 18


def test_merge_position_and_undo(mw, monkeypatch):
    p = mw._player
    p._pattern._tape[0] = [N(4)]
    _copy(mw, monkeypatch, 4, 7)
    p._resume_offset = 8.0
    _press(mw, monkeypatch, "ShiftV")
    assert p._current_offset() == 12 and mw.statuses[-1].endswith("; position 1:4:1")
    mw._undo_action()
    assert p._current_offset() == 8


def test_other_actions_keep_the_position_on_undo(mw, monkeypatch):
    p = mw._player
    p._pattern._tape[0] = [N(4), N(8)]
    _lims(mw, 4, 7)
    _press(mw, monkeypatch, "X")
    assert "position" not in mw._undo.last_entry().state
    p._go_to_offset(13.0)
    mw._undo_action()
    assert p._current_offset() == 13
    mw._redo_action()
    assert p._current_offset() == 13


def test_restore_position_ignores_bad_values(mw):
    p = mw._player
    p._go_to_offset(5.0)
    for state in ({}, {"position": None}, {"position": True}, {"position": "3"}, None):
        mw._restore_position(state)
        assert p._current_offset() == 5
    mw._restore_position({"position": -4})
    assert p._current_offset() == 0


def test_swap_positions(mw):
    cur = {}
    mw._swap_positions({"position": 4.0, "position_after": 9.0}, cur)
    assert cur == {"position": 9.0, "position_after": 4.0}
    mw._player._go_to_offset(7.0)
    cur = {}
    mw._swap_positions({"position": 4.0}, cur)           # sans position_after
    assert cur == {"position": 7.0, "position_after": 4.0}
    cur = {}
    mw._swap_positions({}, cur)
    assert cur == {}


# ---------------------------------------------------------------------------
# Éditeur MIDI (R9, essais de 30d1)
# ---------------------------------------------------------------------------

class _NoCall:
    def __init__(self, ms, fn, *args):
        pass

    def Stop(self):
        pass

    def IsRunning(self):
        return False


@pytest.fixture
def ed(mw, monkeypatch):
    """Vrai éditeur MIDI, mode Tous les événements ; piste 1 : notes aux
    pas 0, 4, 8, 12 et un CC à 5,5 ; piste 2 : notes à 20 et 22."""
    live = mw._player._pattern
    live._tape[0] = [N(0), N(4, 62), CC(5.5), N(8, 64), N(12, 65)]
    live._tape[1] = [N(20, 50), N(22, 51)]
    _store(mw).copy_from(live)
    monkeypatch.setattr(mew_navigation.wx, "CallLater", _NoCall)
    mw._midi_editor_view_mode = 1
    mw._open_midi_editor_window()
    e = mw._midi_editor_window
    e.statuses = []
    monkeypatch.setattr(e, "_set_status", e.statuses.append)
    yield e
    e.Destroy()
    mw._midi_editor_window = None
    mw._midi_editor_view_mode = 0


def _k(e, accel):
    e._on_key(key_event(accel))


def _row(e, offset, track=0, kind=None):
    return [i for i, x in enumerate(e._events) if x["offset"] == offset
            and x.get("track") == track and (kind is None or x["type"] == kind)][0]


def _select(e, *offsets, track=0):
    for off in offsets:
        e._navigate_to(_row(e, off, track))
        _k(e, "Shift+Espace")


def _cursor(e):
    return e._events[e._midi_editor._cur_idx]


def test_editor_ctrl_shift_p_status_on_its_line(ed, mw, fake_dlg):
    _k(ed, "Ctrl+Shift+P")
    assert fake_dlg.seen[-1][0] is ed
    assert ed.statuses[-1] == "Ripple : sur une piste" and mw._ripple_on()


def test_editor_menu_label_follows_the_main_window(ed, mw):
    assert ed._ripple_menu_label() == mw._ripple_menu_label()
    _mode(mw, ripple.TRACK)
    menu_bar.refresh_checks(ed)
    assert _menu_label(ed).startswith("Mode Ripple (auto-&décalage) : Sur une piste…")


def test_editor_ctrl_x_selection_in_ripple_closes_the_gap(ed, mw):
    _mode(mw, ripple.TRACK)
    _select(ed, 4, 5.5)
    _k(ed, "Ctrl+X")
    assert _times(mw, 0) == [0, 6, 10]                   # [4, 6[ retiré, la suite recule
    assert _times(mw, 1) == [20, 22]
    assert ed.statuses[-1].startswith("Ripple, coupé : 2 événements, piste 1 de 1:2:1")
    assert mw._track_editor.has_event_clipboard()


def test_editor_ctrl_x_refused_with_an_unselected_event(ed, mw):
    _mode(mw, ripple.TRACK)
    _select(ed, 4, 8)                                    # le CC de 5,5 pas sélectionné
    n = len(mw._undo.history_list())
    _k(ed, "Ctrl+X")
    assert mw.beeps and ed.statuses[-1] == "Couper avec silence : 1 événement non sélectionné dans la plage"
    assert len(mw._undo.history_list()) == n and _times(mw, 0) == [0, 4, 5.5, 8, 12]


def test_editor_delete_in_ripple_cursor_line(ed, mw):
    _mode(mw, ripple.TRACK)
    ed._navigate_to(_row(ed, 8))
    _k(ed, "Suppr")
    assert _times(mw, 0) == [0, 4, 5.5, 11]
    assert ed.statuses[-1].startswith("Ripple, supprimé : 1 événement, piste 1 de 1:3:1")


def test_editor_delete_off_ripple_leaves_the_rest(ed, mw):
    ed._navigate_to(_row(ed, 8))
    _k(ed, "Suppr")
    assert _times(mw, 0) == [0, 4, 5.5, 12]


def test_editor_ctrl_v_in_ripple_cursor_on_the_pushed_rest(ed, mw):
    _mode(mw, ripple.TRACK)
    _select(ed, 4, 5.5)
    _k(ed, "Ctrl+C")
    ed._selected_indices.clear()
    mw._player._cur_track = 1
    _k(ed, "Ctrl+1")                                     # mode Notes de la piste 2
    ed._navigate_to(_row(ed, 20, track=1))
    _k(ed, "Ctrl+V")
    assert _times(mw, 1) == [20, 21.5, 22, 24]           # collé 20 et le CC, suite à 22, 24
    assert _cursor(ed)["offset"] == 22
    _k(ed, "Ctrl+V")
    assert _cursor(ed)["offset"] == 24
    assert mw._player._current_offset() == 24            # la position suit le curseur


def test_editor_cursor_after_paste_off_ripple(ed, mw):
    _select(ed, 4)
    _k(ed, "Ctrl+C")
    ed._selected_indices.clear()
    ed._navigate_to(_row(ed, 0))
    _k(ed, "Ctrl+V")                                     # collé à 0, longueur 1
    assert _cursor(ed)["offset"] == 4                    # première ligne à 1 ou après
    ed._navigate_to(_row(ed, 12))
    _k(ed, "Ctrl+V")
    assert _cursor(ed)["offset"] == max(e["offset"] for e in ed._events)


def test_editor_paste_keeps_the_undo_position_unset(ed, mw):
    _select(ed, 4)
    _k(ed, "Ctrl+C")
    ed._selected_indices.clear()
    ed._navigate_to(_row(ed, 0))
    _k(ed, "Ctrl+V")
    assert "position" not in mw._undo.last_entry().state
    assert "; position" not in ed.statuses[-1]


def test_editor_paste_of_a_track_copy_keeps_the_undo_position_unset(ed, mw, monkeypatch):
    """Copie de la fenêtre principale collée depuis l'éditeur : à la ligne
    du curseur, la position de l'Undo n'est pas gardée."""
    _copy(mw, monkeypatch, 4, 7)
    ed._navigate_to(_row(ed, 8))
    _k(ed, "Ctrl+V")
    assert ed.statuses[-1].startswith("Collé à partir de la Piste 1, 1:3:1")
    assert "; position" not in ed.statuses[-1]
    assert "position" not in mw._undo.last_entry().state
    assert _cursor(ed)["offset"] == 12                   # ligne après la fin du collage


def test_editor_after_paste_empty_list(mw):
    class E:
        _events = []

        def _refresh(self):
            pass

        def _navigate_to(self, idx):
            raise AssertionError("liste vide")

    mw._edit_editor_after_paste(E(), 10)


# ---------------------------------------------------------------------------
# Insérer un media en Ripple (R10, essais)
# ---------------------------------------------------------------------------

def test_media_in_ripple_pushes_the_rest_by_its_length(win, media):
    _audio_track(win, 0)
    _store(win)._ripple = ripple.TRACK
    live = win._player._pattern
    live._tape[0] = [N(20)]
    _store(win).copy_from(live)
    win._player._resume_offset = 8.0
    win._insert_media([_wav(media / "a.wav", 0.6)])       # 0,6 s à 100 BPM = 4 pas
    assert [c.time for c in _clips(win, 0)] == [8]
    assert [e.time for e in live._tape[0] if e.etype == ETYPE_PATCH] == [24]
    assert [e.time for e in live._tape[2]] == [4]         # autre piste : rien
    assert "; Ripple, suite poussée de 4 ticks ; position 1:4:1" in win.statuses[-1]
    assert [e.time for e in _store(win)._tape[0] if e.etype == ETYPE_PATCH] == [24]  # store aussi
    win._undo_action()
    assert [e.time for e in win._player._pattern._tape[0]] == [20]
    assert win._player._current_offset() == 8
    _store(win)._ripple = ripple.OFF


def test_media_in_ripple_all_pushes_the_current_track_too(win, media):
    """Sur toutes les pistes, piste 4 seule sélectionnée : la piste
    courante, où le media est posé, est poussée aussi."""
    _audio_track(win, 0)
    _store(win)._ripple = ripple.ALL
    live = win._player._pattern
    live._tape[0] = [N(20)]
    live._tape[3] = [N(20)]
    _store(win).copy_from(live)
    win._track_editor._sel_tracks = {3}
    win._player._resume_offset = 8.0
    win._insert_media([_wav(media / "a.wav", 0.6)])
    assert [e.time for e in live._tape[0] if e.etype == ETYPE_PATCH] == [24]
    assert [e.time for e in live._tape[3]] == [24]
    assert [e.time for e in live._tape[2]] == [4]
    win._track_editor.clear_selection()
    _store(win)._ripple = ripple.OFF


def test_media_in_ripple_at_the_end_pushes_nothing(win, media):
    _audio_track(win, 0)
    _store(win)._ripple = ripple.TRACK
    win._player._resume_offset = 32.0
    win._insert_media([_wav(media / "a.wav", 0.6)])
    assert [c.time for c in _clips(win, 0)] == [32]
    assert "suite poussée" not in win.statuses[-1]
    _store(win)._ripple = ripple.OFF


def test_media_undo_and_redo_positions(win, media):
    _audio_track(win, 0)
    p = win._player
    p._resume_offset = 4.0
    win._insert_media([_wav(media / "a.wav", 0.6)])
    state = win._undo.last_entry().state
    assert state["position"] == 4 and state["position_after"] == 8
    p._go_to_offset(30.0)
    win._undo_action()
    assert p._current_offset() == 4
    p._go_to_offset(1.0)
    win._redo_action()
    assert p._current_offset() == 8


def test_media_in_ripple_pushed_clip_end_grows(win, media):
    """Clip déjà là, poussé : sa fin au-delà du pattern l'allonge (2e
    essai)."""
    _audio_track(win, 0)
    win._player._resume_offset = 16.0
    win._insert_media([_wav(media / "voix.wav", 2.4)])     # 16 pas : 16 à 32
    _store(win)._ripple = ripple.TRACK
    win._player._resume_offset = 8.0
    win._insert_media([_wav(media / "b.wav", 0.6)])        # 4 pas : voix à 20, fin 36
    live = win._player._pattern
    assert sorted(c.time for c in _clips(win, 0)) == [8, 20]
    assert live._num_bars == 3 == _store(win)._num_bars
    _store(win)._ripple = ripple.OFF


# ---------------------------------------------------------------------------
# Ctrl+G, liste des patterns (essais de 30d1)
# ---------------------------------------------------------------------------

def _goto(win, offset=0):
    p = win._player
    return GotoDialog(win, step_idx=offset, num_bars=2, num_beats=4, num_steps=16,
                      step_duration=p.step_duration, tempo_map=p.tempo_map())


def test_goto_text_field_first(win):
    d = _goto(win)
    try:
        kids = list(d.GetChildren())
        assert kids.index(d._hint_label) < kids.index(d._text) < kids.index(d._unit_list)
    finally:
        d.Destroy()


def test_goto_ok_reads_the_field(win, monkeypatch):
    d = _goto(win)
    try:
        ended = []
        monkeypatch.setattr(d, "EndModal", ended.append)
        d._text.SetValue("2:3:2")
        d._on_ok(None)
        assert ended == [wx.ID_OK] and d.get_offset() == 25
        d._text.SetValue("pas une position")
        d._on_ok(None)
        assert d.get_offset() == 25                      # saisie illisible : inchangé
    finally:
        d.Destroy()


def test_goto_ok_button_bound_to_on_ok(win, monkeypatch):
    d = _goto(win)
    try:
        ended = []
        monkeypatch.setattr(d, "EndModal", ended.append)
        d._text.SetValue("1:2:1")
        ev = wx.CommandEvent(wx.wxEVT_BUTTON, wx.ID_OK)
        ok = d.FindWindow(wx.ID_OK)
        ev.SetEventObject(ok)
        ok.GetEventHandler().ProcessEvent(ev)
        assert ended and d.get_offset() == 4
    finally:
        d.Destroy()


def test_goto_dialog_announces_the_position(mw, monkeypatch):
    class FakeGoto:
        def __init__(self, parent, **kw):
            pass

        def ShowModal(self):
            return wx.ID_OK

        def get_offset(self):
            return 20.0

        def Destroy(self):
            pass

    later = []
    monkeypatch.setattr(mw_patterns, "GotoDialog", FakeGoto)
    monkeypatch.setattr(mw_patterns.wx, "CallLater", lambda ms, fn: later.append((ms, fn)))
    mw._goto_dialog()
    assert mw._player._current_offset() == 20
    (ms, fn), = later
    assert ms == 250
    fn()
    assert mw.statuses[-1] == f"Position: {mw._player.position_str()}"
    assert mw.statuses[-1].startswith("Position: 2:2:1")


def test_pattern_listbox_rewrites_only_changed_lines(mw, monkeypatch):
    lb = mw._pattern_listbox
    mw._refresh_pattern_listbox()
    written, reset = [], []
    real = lb.SetString
    monkeypatch.setattr(lb, "SetString", lambda i, s: written.append(i) or real(i, s))
    monkeypatch.setattr(lb, "Set", lambda labels: reset.append(1))
    mw._refresh_pattern_listbox()
    assert written == [] and reset == []
    mw._pattern_list[7]._name = "Refrain"
    mw._refresh_pattern_listbox()
    assert written == [7] and reset == []
    assert lb.GetString(7) == mw._pattern_label(7)
