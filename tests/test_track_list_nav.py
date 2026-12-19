#python3
"""
    File: tests/test_track_list_nav.py
    Navigation fluide dans la liste des pistes (Phase 9 étape 24e2, tests de
    24d4 ; docs/DESIGN.md § Avenant 24d4, recette des listes GTK lues par
    Orca) :
    - Haut / Bas (vraies touches par KeyManager) : piste courante changée
      tout de suite, le reste (_go_to_track) après TRACK_FOLLOW_MS sans
      autre mouvement, une seule fois après plusieurs frappes, avec la
      piste d'avant le défilement (Undo du mode exclusif) ; rien d'autre à
      l'écran pendant le défilement (ligne d'état, liste des slots) ;
    - suivi fait tout de suite : autre touche, Ctrl+flèche, perte du focus,
      ligne Master ; gardé pour Shift+Haut / Shift+Bas ; pendant
      l'enregistrement, refus sans délai ;
    - liste des slots : hors focus, sélection seule ; curseur GTK posé à
      son focus ;
    - Shift+Haut / Shift+Bas : libellés refaits puis vrai curseur GTK sur la
      piste atteinte, la piste suit après le délai.
    Date: Sat, 19/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import ui.key_handler_navigation as khn
import ui.mw_tracks as mw_tracks
from ui.gtk_listbox import cursor_row
from test_add_tracks_window import _main_window, win, _key          # noqa: F401

pytestmark = pytest.mark.gui


class FakeCall:
    """wx.CallLater factice : délai et fonction notés, lancée par fire()."""
    made = []

    def __init__(self, ms, fn, *args):
        self.ms, self.fn, self.args, self.stopped = ms, fn, args, False
        FakeCall.made.append(self)

    def Stop(self):
        self.stopped = True

    def fire(self):
        assert not self.stopped
        self.fn(*self.args)


@pytest.fixture
def nav(win, monkeypatch):
    """Fenêtre sur la piste 3 (indice 2) ; CallLater factice ; appels de
    _go_to_track notés (le vrai est fait)."""
    monkeypatch.setattr(FakeCall, "made", [])
    monkeypatch.setattr(mw_tracks.wx, "CallLater", FakeCall)
    win._track_follow = None
    win._go_to_track(2)
    win._track_list.SetSelection(2)
    win._track_editor.reset_anchor()
    win.gone = []
    real = win._go_to_track
    monkeypatch.setattr(win, "_go_to_track",
                        lambda idx, old=None: (win.gone.append((idx, old)), real(idx, old)))
    win.statuses.clear()
    bells = []
    monkeypatch.setattr(wx, "Bell", lambda: bells.append(1))
    win.bells = bells
    yield win
    win._track_follow = None


def _pending(win):
    return [c for c in FakeCall.made if not c.stopped]


def _down(win, monkeypatch, n=1, key=wx.WXK_DOWN):
    """Haut / Bas sans Shift : la touche est laissée à GTK (event.Skip), qui
    bouge la ligne ; ici, la ligne est posée à la main après chaque frappe."""
    for _ in range(n):
        ev = _key(win, monkeypatch, key)
        if ev.skipped:
            win._track_list.SetSelection(win._player._cur_track)
    return ev


def _said(win, start):
    return any(m.startswith(start) for m in win.statuses)


def test_down_moves_only_the_list(nav, monkeypatch):
    win = nav
    other = (win._slot_choice.GetSelection() + 1) % win._slot_choice.GetCount()
    win._router._track_slots[3] = other
    ev = _down(win, monkeypatch)
    assert win._player._cur_track == 3                  # tout de suite
    assert win.gone == [] and win.statuses == []        # rien d'autre à l'écran
    assert win._slot_choice.GetSelection() != other
    assert ev.skipped and win._skip_next_track_select   # curseur natif, EVT_LISTBOX bloqué
    (call,) = _pending(win)
    assert call.ms == mw_tracks.TRACK_FOLLOW_MS == 250
    call.fire()
    assert win.gone == [(3, 2)] and win._track_follow is None
    assert win._slot_choice.GetSelection() == other
    assert _said(win, "Piste 4 — ")


def test_several_presses_follow_once_from_the_start(nav, monkeypatch):
    win = nav
    _down(win, monkeypatch, 3)
    assert win._player._cur_track == 5
    calls = FakeCall.made
    assert len(calls) == 3 and [c.stopped for c in calls] == [True, True, False]
    calls[-1].fire()
    assert win.gone == [(5, 2)]


def test_up_then_down_back_to_start(nav, monkeypatch):
    win = nav
    _down(win, monkeypatch, key=wx.WXK_UP)
    _down(win, monkeypatch)
    assert win._player._cur_track == 2
    _pending(win)[0].fire()
    assert win.gone == [(2, 2)]


def test_exclusive_undo_names_the_reached_track(nav, monkeypatch):
    win = nav
    win._toggle_exclusive("solo")
    titles = []
    monkeypatch.setattr(win, "_add_mix_undo", lambda title, *a: titles.append(title))
    _down(win, monkeypatch, 2)
    assert titles == []
    _pending(win)[0].fire()
    assert titles == ["Solo exclusif : piste 5"]
    assert win._router._track_solos[4] and not win._router._track_solos[2]


def test_exclusive_not_reapplied_when_back_on_start(nav, monkeypatch):
    win = nav
    win._toggle_exclusive("mute")
    titles = []
    monkeypatch.setattr(win, "_add_mix_undo", lambda title, *a: titles.append(title))
    _down(win, monkeypatch)
    _down(win, monkeypatch, key=wx.WXK_UP)
    _pending(win)[0].fire()
    assert titles == []                                 # même piste : pas d'Undo


def test_other_key_follows_first(nav, monkeypatch):
    win = nav
    _down(win, monkeypatch)
    seen = []
    monkeypatch.setattr(win, "_toggle_exclusive", lambda mode: seen.append((mode, list(win.gone))))
    _key(win, monkeypatch, wx.WXK_F3)
    assert seen == [("mute", [(3, 2)])]                 # suivi fait avant la touche
    assert win._track_follow is None and _pending(win) == []


def test_ctrl_down_follows_first(nav, monkeypatch):
    win = nav
    _down(win, monkeypatch)
    _key(win, monkeypatch, wx.WXK_DOWN, ctrl=True)
    assert win.gone[:1] == [(3, 2)]


def test_shift_keeps_the_pending_follow(nav, monkeypatch):
    win = nav
    _down(win, monkeypatch)
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)     # 1re : piste 4 sélectionnée
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)     # curseur sur la piste 5
    assert win.gone == [] and win._player._cur_track == 4
    assert win._track_editor._sel_tracks == {3, 4}
    _pending(win)[0].fire()
    assert win.gone == [(4, 2)]
    assert _said(win, "Piste 5 — ")


def test_focus_loss_follows(nav, monkeypatch):
    win = nav
    _down(win, monkeypatch)

    class Ev:
        skipped = False

        def Skip(self):
            Ev.skipped = True
    win._on_track_list_leave(Ev())
    assert Ev.skipped and win.gone == [(3, 2)] and _pending(win) == []


def test_kill_focus_is_bound(nav, monkeypatch):
    win = nav
    _down(win, monkeypatch)
    win._track_list.GetEventHandler().ProcessEvent(
        wx.FocusEvent(wx.wxEVT_KILL_FOCUS, win._track_list.GetId()))
    assert win.gone == [(3, 2)]


def test_flush_without_pending_does_nothing(nav):
    nav._track_follow_flush()
    assert nav.gone == []


def test_master_line_follows_first(nav, monkeypatch):
    win = nav
    if not win._master_shown:
        win._toggle_master_shown()
    last = win._router.num_tracks - 1
    win._go_to_track(last - 1)
    win._track_list.SetSelection(last - 1)
    win.gone.clear()
    _down(win, monkeypatch)                             # dernière piste, en attente
    order = []
    real = win._go_to_master_line
    monkeypatch.setattr(win, "_go_to_master_line",
                        lambda: (order.append(list(win.gone)), real()))
    _down(win, monkeypatch)
    assert order == [[(last, last - 1)]] and _pending(win) == []
    win._toggle_master_shown()


def test_recording_refused_without_delay(nav, monkeypatch):
    win = nav
    win._player.recording = True
    _down(win, monkeypatch)
    assert FakeCall.made == [] and win.gone == [(3, None)]
    assert win._player._cur_track == 2
    assert win.statuses[-1] == "Changement de piste interdit pendant l'enregistrement"


def test_bell_at_the_end_without_follow(nav, monkeypatch):
    win = nav
    win._go_to_track(0)
    win._track_list.SetSelection(0)
    win.gone.clear()
    _down(win, monkeypatch, key=wx.WXK_UP)
    assert win.bells == [1] and FakeCall.made == []


def test_close_follows_first(nav, monkeypatch):
    win = nav
    _down(win, monkeypatch)
    class Stop(Exception):
        pass

    def stop():
        raise Stop
    with monkeypatch.context() as m, pytest.raises(Stop):    # rendu avant la fixture win
        m.setattr(win, "_take_end_if_idle", stop)
        win._on_close(None)
    assert win.gone == [(3, 2)]


# ----------------------------------------------------------------------
# Liste des slots
# ----------------------------------------------------------------------

def test_slot_list_out_of_focus_gets_selection_only(nav, monkeypatch):
    win = nav
    moved = []
    monkeypatch.setattr(mw_tracks, "select_with_cursor", lambda lb, i: moved.append((lb, i)))
    other = (win._slot_choice.GetSelection() + 2) % win._slot_choice.GetCount()
    win._router._track_slots[5] = other
    monkeypatch.setattr(win._slot_choice, "HasFocus", lambda: False)
    win._go_to_track(5)
    assert win._slot_choice.GetSelection() == other
    assert all(lb is not win._slot_choice for lb, _i in moved)


def test_slot_list_in_focus_moves_its_cursor(nav, monkeypatch):
    win = nav
    moved = []
    monkeypatch.setattr(mw_tracks, "select_with_cursor", lambda lb, i: moved.append((lb, i)))
    other = (win._slot_choice.GetSelection() + 2) % win._slot_choice.GetCount()
    win._router._track_slots[5] = other
    monkeypatch.setattr(win._slot_choice, "HasFocus", lambda: True)
    win._go_to_track(5)
    assert (win._slot_choice, other) in moved


def test_slot_cursor_set_on_focus(nav, monkeypatch):
    win = nav
    if "__WXGTK__" not in wx.PlatformInfo:
        pytest.skip("GTK seulement")
    n = win._slot_choice.GetCount()
    win._slot_choice.SetSelection(n - 1)
    assert cursor_row(win._slot_choice) != n - 1
    win._slot_choice.GetEventHandler().ProcessEvent(
        wx.FocusEvent(wx.wxEVT_SET_FOCUS, win._slot_choice.GetId()))
    assert cursor_row(win._slot_choice) == n - 1


# ----------------------------------------------------------------------
# Shift+Haut / Shift+Bas : vrai curseur GTK
# ----------------------------------------------------------------------

def test_shift_labels_then_gtk_cursor(nav, monkeypatch):
    win = nav
    order = []
    real_refresh, real_cursor = win._refresh_track_list, khn.select_with_cursor
    monkeypatch.setattr(win, "_refresh_track_list", lambda: (order.append("labels"), real_refresh()))
    monkeypatch.setattr(khn, "select_with_cursor",
                        lambda lb, i: (order.append(("cursor", i)), real_cursor(lb, i)))
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)
    assert order == ["labels", ("cursor", 2)]           # 1re frappe : même ligne relue
    assert FakeCall.made == []
    order.clear()
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)
    assert order == ["labels", ("cursor", 3)]
    assert win._player._cur_track == 3 and len(_pending(win)) == 1


def test_shift_moves_the_real_gtk_cursor(nav, monkeypatch):
    win = nav
    if "__WXGTK__" not in wx.PlatformInfo:
        pytest.skip("GTK seulement")
    for _ in range(3):
        _key(win, monkeypatch, wx.WXK_DOWN, shift=True)
    assert cursor_row(win._track_list) == 4 and win._track_list.GetSelection() == 4
    assert win._track_list.GetString(4).startswith("* ")
    _key(win, monkeypatch, wx.WXK_UP, shift=True)       # sens changé : sur place (25b4)
    assert cursor_row(win._track_list) == 4
    assert not win._track_list.GetString(4).startswith("* ")
    _key(win, monkeypatch, wx.WXK_UP, shift=True)
    assert cursor_row(win._track_list) == 3
    assert not win._track_list.GetString(3).startswith("* ")


def test_shift_bell_keeps_cursor(nav, monkeypatch):
    win = nav
    last = win._router.num_tracks - 1
    win._go_to_track(last)
    win._track_list.SetSelection(last)
    win._track_editor.reset_anchor()
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)
    assert win.bells == [1] and win._player._cur_track == last and FakeCall.made == []


def test_recording_started_while_pending_keeps_the_old_track(nav, monkeypatch):
    """Enregistrement lancé sans touche (transport MIDI) pendant l'attente :
    le refus rend la piste d'avant le défilement, liste comprise."""
    win = nav
    _down(win, monkeypatch, 2)
    win._player.recording = True
    _pending(win)[0].fire()
    assert win._player._cur_track == 2 and win._track_list.GetSelection() == 2
    assert win.statuses[-1] == "Changement de piste interdit pendant l'enregistrement"


def test_slot_focus_event_skipped(nav):
    class Ev:
        skipped = False

        def Skip(self):
            Ev.skipped = True
    nav._show_slot_cursor(Ev())
    assert Ev.skipped                                   # focus laissé à GTK
