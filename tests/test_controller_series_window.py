#python3
"""
    File: tests/test_controller_series_window.py
    Tests — Insertion > Série de contrôleurs… (Phase 9 étape 26g1, tests de
    26f1 et de l'avenant 26f2 ; docs/DESIGN.md § Phase 9 étape 26a1 S1 à
    S9, Avancement 26f1, Avenant 26f2) :
    - ControllerSeriesDialog seul : valeurs de départ (limiteurs ou
      position courante et fin de sa mesure), positions connues, champ ⇄
      liste (Personnalisé à la frappe), valeurs gardées par type et bornes,
      Contrôleur grisé hors CC, liste Canal (« Canal de chaque piste » en
      premier), réglages de la session, ordre de Tab (boutons dans l'ordre
      de GTK, Annuler puis Ok), libellés juste avant leurs champs, à gauche
      ou au-dessus, reliés dans GTK, refus (début, fin, fin avant le début)
      avec bip, message et focus, Ctrl+P, Entrée dans une liste, curseur ;
    - vraie fenêtre principale : menu, pistes visées (sélection, pistes
      audio laissées de côté), refus avant le dialogue (Master,
      enregistrement, audio, gelée), Annuler, refus du plan, un Undo sur le
      pattern gardé et le pattern joué, annonce (remplacés, canal),
      canal de chaque piste, entête de banque suivie, réglages gardés,
      lecture réveillée ;
    - vrai éditeur MIDI : dialogue posé sur l'éditeur, piste de l'éditeur
      seule, ligne d'état de l'éditeur, Master ignoré, liste rafraîchie.
    Date: Mon, 21/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import controller_series as cs
import ui.mw_controller_series as mw_cs
from pattern import ETYPE_BEND, ETYPE_CC, ETYPE_PGM, TapeEvent
from ui import menu_bar
from ui.dialogs_controller_series import (CHANNELS, CURVES, CUSTOM, DEFAULTS, EACH_TRACK,
                                          TYPES, ControllerSeriesDialog)
from ui.gtk_listbox import cursor_row
from ui.mw_controller_series import _channels_text, series_name
from test_add_tracks_window import _main_window, win, _store   # noqa: F401
from test_event_filter_channels import _links
from test_midi_editor_lists import ed, FakeCall, _all_mode   # noqa: F401

GTK = "__WXGTK__" in wx.PlatformInfo


@pytest.fixture(autouse=True)
def _no_message_box(monkeypatch):
    """Jamais de vraie boîte de message (bloquerait le passage) : notée."""
    shown = []
    monkeypatch.setattr(wx, "MessageBox", lambda m, *a, **k: shown.append(m))
    return shown


@pytest.fixture(autouse=True)
def _fresh_session(request, monkeypatch):
    """Fenêtre principale partagée : réglages de la série oubliés, canal 1
    pour toutes les pistes (le nouveau projet joue au canal 10)."""
    if "win" in request.fixturenames:
        w = request.getfixturevalue("win")
        monkeypatch.setattr(w, "_controller_series_last", None)
        monkeypatch.setattr(w._router, "track_channel_now", lambda t: 0)
        monkeypatch.setattr(w._track_editor, "_sel_tracks", set())


# ----------------------------------------------------------------------
# Le dialogue seul
# ----------------------------------------------------------------------

def _dialog(**kw):
    frame = wx.Frame(None)
    args = dict(num_bars=4, num_beats=4, num_steps=16, cur_step=21)
    args.update(kw)
    return frame, ControllerSeriesDialog(frame, **args)


@pytest.fixture
def made():
    dialogs = []

    def make(**kw):
        frame, d = _dialog(**kw)
        dialogs.append((frame, d))
        return d
    yield make
    for frame, d in dialogs:
        d.Destroy()
        frame.Destroy()


@pytest.fixture
def dlg(made):
    return made()


def _type(d, kind):
    d._type_lb.SetSelection([k for k, _l in TYPES].index(kind))
    d._on_type(wx.CommandEvent())


def test_lists_content():
    assert [label for _k, label in TYPES] == ["Contrôleur (CC)", "Pitch Bend", "Program Change"]
    assert [label for _k, label in CURVES] == [
        "Linéaire", "Exponentielle (lente puis rapide)", "Logarithmique (rapide puis lente)"]
    assert CHANNELS[0] == EACH_TRACK == "Canal de chaque piste"
    assert CHANNELS[1:] == [f"Canal {c}" for c in range(1, 17)]
    assert DEFAULTS == {cs.CC: (0, 127, 1), cs.BEND: (0, 8191, 1), cs.PGM: (0, 127, 1)}


def test_first_use_defaults(dlg):
    assert dlg.GetTitle() == "Série de contrôleurs"
    assert dlg.get_values() == {
        "type": cs.CC, "cc_num": 7, "channel": None, "v_from": 0, "v_to": 127, "step": 1,
        "start": 21, "end": 32, "curve": cs.LINEAR, "ranges": dict(DEFAULTS)}
    assert dlg._start_lb.GetStringSelection() == "Position courante"
    assert dlg._end_lb.GetStringSelection() == "Fin de la mesure courante"
    assert (dlg._start_tx.GetValue(), dlg._end_tx.GetValue()) == ("2:2:2", "3:1:1")
    assert dlg._cc_lb.GetStringSelection() == "7 - Channel Volume"
    assert wx.Window.FindFocus() in (dlg._type_lb, None)


def test_limiters_by_default(made):
    d = made(lim_left=8, lim_right=23)
    assert d._start_lb.GetStringSelection() == "Limiteur gauche"
    assert d._end_lb.GetStringSelection() == "Limiteur droit"
    assert (d.get_start(), d.get_end()) == (8, 24)


def test_one_limiter_only_ignored(made):
    d = made(lim_left=8)
    assert d._start_lb.GetStringSelection() == "Position courante"


def test_bar_end_at_the_pattern_end(made):
    d = made(cur_step=63)
    assert d.get_end() == 64 and d._end_tx.GetValue() == "5:1:1"


def test_current_position_at_the_pattern_end(made):
    """Position courante à la fin du pattern : la fin de sa mesure reste la
    fin du pattern, jamais au-delà."""
    d = made(cur_step=64)
    assert dict(d._positions)["Fin de la mesure courante"] == 64
    assert dict(d._positions)["Position courante"] == 64


def test_current_position_beyond_the_pattern_clamped(made):
    assert dict(made(cur_step=500)._positions)["Position courante"] == 64


@pytest.mark.parametrize("label, value", [
    ("Position courante", 21), ("Fin de la mesure courante", 32), ("Début du pattern", 0),
    ("Fin du pattern", 64), ("Limiteur gauche", 4), ("Limiteur droit", 13),
    ("Début de boucle", 16), ("Fin de boucle", 48)])
def test_known_positions(made, label, value):
    d = made(lim_left=4, lim_right=12, loop_start=16, loop_end=48)
    for lb, getter in ((d._start_lb, d.get_start), (d._end_lb, d.get_end)):
        lb.SetStringSelection(label)
        event = wx.CommandEvent(wx.wxEVT_LISTBOX)
        event.SetEventObject(lb)
        lb.GetEventHandler().ProcessEvent(event)
        assert getter() == value


def test_known_positions_without_marks(made):
    d = made()
    expected = {"Limiteur gauche": 0, "Limiteur droit": 64, "Début de boucle": 0,
                "Fin de boucle": 64}
    for label, value in expected.items():
        idx = [l for l, _v in d._positions].index(label)
        assert d._positions[idx][1] == value


def test_custom_keeps_the_field(dlg):
    dlg._start_lb.SetStringSelection(CUSTOM)
    event = wx.CommandEvent(wx.wxEVT_LISTBOX)
    event.SetEventObject(dlg._start_lb)
    dlg._start_lb.GetEventHandler().ProcessEvent(event)
    assert dlg._start_tx.GetValue() == "2:2:2"


def test_typing_selects_custom(dlg):
    dlg._end_tx.SetValue("3:3")
    assert dlg._end_lb.GetStringSelection() == CUSTOM and dlg.get_end() == 40
    dlg._start_tx.SetValue("1")
    assert dlg._start_lb.GetStringSelection() == CUSTOM and dlg.get_start() == 0


def test_position_beyond_the_pattern_clamped(dlg):
    dlg._end_tx.SetValue("99:1:1")
    assert dlg.get_end() == 64


def test_type_switch_keeps_values_per_type(dlg):
    dlg._from_sp.SetValue(20)
    dlg._to_sp.SetValue(100)
    dlg._step_sp.SetValue(5)
    _type(dlg, cs.BEND)
    assert (dlg._from_sp.GetValue(), dlg._to_sp.GetValue(), dlg._step_sp.GetValue()) == \
        (0, 8191, 1)
    assert (dlg._from_sp.GetMin(), dlg._from_sp.GetMax()) == (-8192, 8191)
    assert (dlg._step_sp.GetMin(), dlg._step_sp.GetMax()) == (1, 16383)
    assert not dlg._cc_lb.IsEnabled()
    dlg._to_sp.SetValue(-8192)
    _type(dlg, cs.PGM)
    assert (dlg._from_sp.GetMax(), dlg._step_sp.GetMax()) == (127, 127)
    _type(dlg, cs.CC)
    assert (dlg._from_sp.GetValue(), dlg._to_sp.GetValue(), dlg._step_sp.GetValue()) == \
        (20, 100, 5)
    assert dlg._cc_lb.IsEnabled()
    assert dlg.get_values()["ranges"] == {cs.CC: (20, 100, 5), cs.BEND: (0, -8192, 1),
                                          cs.PGM: (0, 127, 1)}


def test_same_type_event_changes_nothing(dlg):
    dlg._from_sp.SetValue(33)
    _type(dlg, cs.CC)
    assert dlg._from_sp.GetValue() == 33


def test_session_values_shown(made):
    d = made(values={"type": cs.BEND, "cc_num": 10, "curve": cs.LOGARITHMIC,
                     "ranges": {cs.BEND: (-100, 200, 50)}}, channel=4)
    v = d.get_values()
    assert (v["type"], v["cc_num"], v["curve"], v["channel"]) == (cs.BEND, 10, cs.LOGARITHMIC, 4)
    assert (v["v_from"], v["v_to"], v["step"]) == (-100, 200, 50)
    assert d._chan_lb.GetStringSelection() == "Canal 5"
    assert not d._cc_lb.IsEnabled()
    assert v["ranges"][cs.CC] == (0, 127, 1)


def test_session_values_out_of_range_clamped(made):
    d = made(values={"ranges": {cs.CC: (-5, 500, 900)}, "type": "x", "curve": "y"})
    v = d.get_values()
    assert (v["type"], v["curve"]) == (cs.CC, cs.LINEAR)
    assert (v["v_from"], v["v_to"], v["step"]) == (0, 127, 127)


def test_channel_list(dlg):
    assert dlg._chan_lb.GetSelection() == 0 and dlg.get_channel() is None
    dlg._chan_lb.SetSelection(16)
    assert dlg.get_channel() == 15 and dlg.get_values()["channel"] == 15
    dlg._chan_lb.SetSelection(wx.NOT_FOUND)
    assert dlg.get_channel() is None


def test_curve_chosen(dlg):
    dlg._curve_lb.SetSelection(2)
    assert dlg.get_values()["curve"] == cs.LOGARITHMIC


def test_tab_order_like_sonar_buttons_like_gtk(dlg):
    order = [w for w in dlg.GetChildren() if not isinstance(w, wx.StaticText)]
    names = [w.GetLabel() if isinstance(w, wx.Button) else w.GetName() for w in order]
    assert names[:-2] == ["Type", "Contrôleur", "Canal", "Valeur de départ",
                          "Valeur d'arrivée", "Palier", "Début", "Début (bar:batt:tck)", "Fin",
                          "Fin (bar:batt:tck)", "Courbe"]
    if GTK:
        assert names[-2:] == ["Annuler", "Ok"]                # règle commune (26f2)
    assert dlg.GetDefaultItem() is dlg._ok_btn or dlg._ok_btn.GetId() == wx.ID_OK


def test_each_label_just_before_its_field(dlg):
    children = list(dlg.GetChildren())
    assert len(dlg._labels) == 11
    for field, label in dlg._labels.items():
        assert children[children.index(field) - 1] is label
        assert label.GetLabel() == field.GetName() + " :"


def test_labels_left_of_fields_above_lists(dlg):
    for field, label in dlg._labels.items():
        lp, fp = label.GetPosition(), field.GetPosition()
        if isinstance(field, wx.ListBox):
            assert lp.y < fp.y, field.GetName()
        else:
            assert lp.x < fp.x and abs(lp.y - fp.y) < 20, field.GetName()


@pytest.mark.skipif(not GTK, reason="liens de libellés GTK")
def test_gtk_links(dlg):
    links = _links(dlg)
    assert links == {f"{w.GetName()} :": w.GetName() for w in dlg._labels}


@pytest.fixture
def refusals(dlg, monkeypatch, _no_message_box):
    bells, ended = [], []
    dlg._bell = lambda: bells.append(1)
    monkeypatch.setattr(dlg, "EndModal", ended.append)
    return _no_message_box, bells, ended


@pytest.mark.parametrize("start, end, message, field", [
    ("x", "3:1:1", "Début invalide", "_start_tx"),
    ("1:1:1", "", "Fin invalide", "_end_tx"),
    ("2:1:1", "2:1:1", "La fin doit venir après le début.", "_end_tx"),
    ("3:1:1", "2:1:1", "La fin doit venir après le début.", "_end_tx"),
])
def test_refused_dialog_stays_open(dlg, refusals, monkeypatch, start, end, message, field):
    msgs, bells, ended = refusals
    focused = []
    monkeypatch.setattr(getattr(dlg, field), "SetFocus", lambda: focused.append(field))
    dlg._start_tx.SetValue(start)
    dlg._end_tx.SetValue(end)
    dlg._on_ok()
    assert ended == [] and bells == [1] and msgs[0].startswith(message)
    assert focused == [field]


def test_ok_accepted(dlg, refusals):
    msgs, bells, ended = refusals
    dlg._on_ok()
    assert ended == [wx.ID_OK] and msgs == bells == []


def test_enter_in_a_list_is_ok(dlg, refusals):
    _msgs, _bells, ended = refusals
    for lb in (dlg._type_lb, dlg._cc_lb, dlg._chan_lb, dlg._start_lb, dlg._end_lb,
               dlg._curve_lb):
        event = wx.CommandEvent(wx.wxEVT_LISTBOX_DCLICK)
        event.SetEventObject(lb)
        lb.GetEventHandler().ProcessEvent(event)
    assert ended == [wx.ID_OK] * 6


class _Key:
    def __init__(self, code, ctrl=False):
        self.code, self.ctrl, self.skipped = code, ctrl, False

    def ControlDown(self): return self.ctrl
    def GetKeyCode(self):  return self.code
    def Skip(self):        self.skipped = True


def test_ctrl_p_plays(made):
    played = []
    d = made(on_play_toggle=lambda: played.append(1))
    event = _Key(ord("P"), ctrl=True)
    d._on_field_key(event)
    assert played == [1] and not event.skipped
    other = _Key(ord("P"))
    d._on_field_key(other)
    assert other.skipped and played == [1]


def test_ctrl_p_without_player(dlg):
    event = _Key(ord("P"), ctrl=True)
    dlg._on_field_key(event)
    assert not event.skipped


@pytest.mark.skipif(not GTK, reason="curseur GTK")
def test_list_cursor_on_focus(dlg):
    dlg._chan_lb.SetSelection(6)
    event = wx.FocusEvent(wx.wxEVT_SET_FOCUS)
    event.SetEventObject(dlg._chan_lb)
    dlg._show_list_cursor(event)
    assert cursor_row(dlg._chan_lb) == 6


# ----------------------------------------------------------------------
# Libellés de l'annonce
# ----------------------------------------------------------------------

def test_series_name():
    assert series_name(cs.CC, 7) == "CC 7 Channel Volume"
    assert series_name(cs.CC, 3) == "CC 3"
    assert series_name(cs.BEND, None) == "Pitch Bend"
    assert series_name(cs.PGM, None) == "Program Change"


class _Plan:
    def __init__(self, channels):
        self.channels = channels


def test_channels_text():
    assert _channels_text(_Plan({0: 2})) == "canal 3"
    assert _channels_text(_Plan({0: 2, 3: 2})) == "canal 3"
    assert _channels_text(_Plan({0: 2, 3: 9})) == "canal de chaque piste"


# ----------------------------------------------------------------------
# Menu
# ----------------------------------------------------------------------

def test_menu_item_after_insert_time():
    items = [i for t, _l, its in menu_bar.MENUS if t == "Insertion" for i in its
             if i is not menu_bar.SEP]
    texts = [i.text() for i in items]
    idx = texts.index("Série de contrôleurs…")
    assert texts[idx - 1] == "Insérer des mesures vides…"
    it = items[idx]
    assert it.call == "_controller_series_dialog" and it.accel is None
    assert set(it.windows) == {menu_bar.MAIN, menu_bar.MIDI}


# ----------------------------------------------------------------------
# Vraie fenêtre principale
# ----------------------------------------------------------------------

class Seen:
    """ShowModal du vrai dialogue remplacé : act(dlg), puis Ok par _on_ok
    (vraie validation) ou code rendu tel quel."""

    def __init__(self, monkeypatch, act=None, code=wx.ID_OK):
        self.dialogs = []
        seen = self

        def show(dlg):
            seen.dialogs.append(dlg)
            seen.parent, seen.first = dlg.GetParent(), dlg.get_values()
            if act is not None:
                act(dlg)
            if code != wx.ID_OK:
                return code
            ended = []
            dlg.EndModal = ended.append
            dlg._on_ok()
            return ended[0] if ended else wx.ID_CANCEL
        monkeypatch.setattr(ControllerSeriesDialog, "ShowModal", show)


def _undos(win):
    return len(win._undo.history_list())


def _cc(win, t=0, num=7, pattern=None):
    pat = pattern or win._player._pattern
    return [e for e in pat._tape[t] if e.etype == ETYPE_CC and e.payload["cc_num"] == num]


def _from_start(d, step=10):
    d._start_tx.SetValue("1:1:1")
    d._end_tx.SetValue("2:1:1")
    d._step_sp.SetValue(step)


def test_series_on_the_current_track(win, monkeypatch):
    win._player._go_to_offset(5.0)
    seen = Seen(monkeypatch, lambda d: d._step_sp.SetValue(10))
    undos = _undos(win)
    assert win._controller_series_dialog() is True
    assert seen.parent is win and seen.first["start"] == 5 and seen.first["end"] == 16
    events = _cc(win)
    assert [e.payload["value"] for e in events] == [0, 10, 20, 30, 40, 50, 60, 70, 80, 90,
                                                   100, 110, 120, 127]
    assert events[0].time == 5 and events[-1].time == 16 and {e.channel for e in events} == {0}
    assert _undos(win) == undos + 1
    assert win._undo.history_list()[0].title == "Insérer une série de CC 7 Channel Volume"
    assert win.statuses[-1] == ("Série de 14 CC 7 Channel Volume insérée de 1:2:2 à 2:1:1, "
                                "canal 1 : piste 1")


def test_store_and_live_both_changed_one_undo(win, monkeypatch):
    Seen(monkeypatch, _from_start)
    win._controller_series_dialog()
    assert len(_cc(win)) == 14 and len(_cc(win, pattern=_store(win))) == 14
    win._undo_action()
    assert _cc(win) == [] and _cc(win, pattern=_store(win)) == []


def test_replaced_announced(win, monkeypatch):
    live = win._player._pattern
    live._tape[0] += [TapeEvent(ETYPE_CC, channel=3, payload={"cc_num": 7, "value": 1},
                                time=4)]
    Seen(monkeypatch, _from_start)
    win._controller_series_dialog()
    assert win.statuses[-1].endswith(" ; 1 remplacé")
    Seen(monkeypatch, _from_start)
    win._controller_series_dialog()
    assert win.statuses[-1].endswith(" ; 14 remplacés")
    assert len(_cc(win)) == 14


def test_selected_tracks_audio_left_aside(win, monkeypatch):
    monkeypatch.setattr(win._track_editor, "_sel_tracks", {0, 1, 2})
    monkeypatch.setattr(win._router, "_track_kinds",
                        [k if t != 1 else "audio" for t, k in
                         enumerate(win._router._track_kinds)])
    Seen(monkeypatch, _from_start)
    win._controller_series_dialog()
    assert len(_cc(win, 0)) == len(_cc(win, 2)) == 14 and _cc(win, 1) == []
    assert win.statuses[-1].endswith("canal 1 : pistes 1, 3")


def test_each_track_its_channel(win, monkeypatch):
    monkeypatch.setattr(win._track_editor, "_sel_tracks", {0, 1})
    monkeypatch.setattr(win._router, "track_channel_now", lambda t: 4 if t == 0 else 6)
    seen = Seen(monkeypatch, _from_start)
    win._controller_series_dialog()
    assert seen.first["channel"] is None
    assert {e.channel for e in _cc(win, 0)} == {4} and {e.channel for e in _cc(win, 1)} == {6}
    assert ", canal de chaque piste : pistes 1 à 2" in win.statuses[-1]


def test_one_channel_chosen_for_every_track(win, monkeypatch):
    monkeypatch.setattr(win._track_editor, "_sel_tracks", {0, 1})
    monkeypatch.setattr(win._router, "track_channel_now", lambda t: 4 if t == 0 else 6)

    def act(d):
        _from_start(d)
        d._chan_lb.SetSelection(6)
    Seen(monkeypatch, act)
    win._controller_series_dialog()
    assert {e.channel for t in (0, 1) for e in _cc(win, t)} == {5}
    assert ", canal 6 : pistes 1 à 2" in win.statuses[-1]


def test_cancel(win, monkeypatch):
    Seen(monkeypatch, code=wx.ID_CANCEL)
    undos = _undos(win)
    assert win._controller_series_dialog() is False
    assert _cc(win) == [] and _undos(win) == undos
    assert win.statuses[-1] == "Série de contrôleurs annulée"


def test_plan_refused_nothing_done(win):
    undos = _undos(win)
    v = {"type": cs.CC, "cc_num": 7, "channel": None, "v_from": 0, "v_to": 127, "step": 1,
         "start": 4, "end": 4, "curve": cs.LINEAR}
    assert win._controller_series(v, [0], win.statuses.append) is False
    assert win.statuses[-1] == "Série de contrôleurs impossible : Début à la fin ou après"
    assert win.beeps and _undos(win) == undos and _cc(win) == []


def test_settings_remembered(win, monkeypatch):
    def act(d):
        _type(d, cs.BEND)
        d._from_sp.SetValue(-500)
        d._curve_lb.SetSelection(1)
        _from_start(d, step=100)
    Seen(monkeypatch, act)
    win._controller_series_dialog()
    assert win._controller_series_last["type"] == cs.BEND
    assert win._controller_series_last["ranges"][cs.BEND] == (-500, 8191, 100)
    assert set(win._controller_series_last) == {"type", "cc_num", "curve", "ranges"}
    seen = Seen(monkeypatch, code=wx.ID_CANCEL)
    win._controller_series_dialog()
    assert (seen.first["type"], seen.first["curve"], seen.first["v_from"], seen.first["step"]) \
        == (cs.BEND, cs.EXPONENTIAL, -500, 100)
    assert seen.first["channel"] is None                       # canal jamais gardé


def test_pitch_bend_series(win, monkeypatch):
    def act(d):
        _type(d, cs.BEND)
        _from_start(d, step=1000)
    Seen(monkeypatch, act)
    win._controller_series_dialog()
    bends = [e for e in win._player._pattern._tape[0] if e.etype == ETYPE_BEND]
    assert bends[0].payload["value"] == 0 and bends[-1].payload["value"] == 8191
    assert win.statuses[-1].startswith("Série de 10 Pitch Bend insérée")
    assert win._undo.history_list()[0].title == "Insérer une série de Pitch Bend"


def test_bank_header_followed_per_track(win, monkeypatch):
    synced = []
    monkeypatch.setattr(mw_cs, "sync_bank_after_edit",
                        lambda main, ev: synced.append((ev["type"], ev["track"],
                                                        ev["offset"], ev["channel"])))
    monkeypatch.setattr(win._track_editor, "_sel_tracks", {0, 2})
    monkeypatch.setattr(win._router, "track_channel_now", lambda t: t + 1)

    def act(d):
        _type(d, cs.PGM)
        _from_start(d, step=60)
    Seen(monkeypatch, act)
    win._controller_series_dialog()
    assert synced == [("pgm", 0, 0, 1), ("pgm", 2, 0, 3)]
    pgms = [e for e in win._player._pattern._tape[2] if e.etype == ETYPE_PGM]
    assert [e.payload["program"] for e in pgms] == [0, 60, 120, 127]


def test_bank_select_cc_followed(win, monkeypatch):
    synced = []
    monkeypatch.setattr(mw_cs, "sync_bank_after_edit",
                        lambda main, ev: synced.append(ev["type"]))

    def act(d):
        d._cc_lb.SetSelection(32)
        _from_start(d, step=100)
    Seen(monkeypatch, act)
    win._controller_series_dialog()
    assert synced == ["cc"]


@pytest.mark.parametrize("start", ["1:1:2", None])
def test_no_bank_follow_otherwise(win, monkeypatch, start):
    synced = []
    monkeypatch.setattr(mw_cs, "sync_bank_after_edit", lambda main, ev: synced.append(1))

    def act(d):
        if start is None:                                    # CC 7 depuis 1.1.1
            _from_start(d)
        else:                                                # Program Change après 1.1.1
            _type(d, cs.PGM)
            _from_start(d)
            d._start_tx.SetValue(start)
    Seen(monkeypatch, act)
    win._controller_series_dialog()
    assert synced == []


def test_playback_woken(win, monkeypatch):
    p = win._player
    monkeypatch.setattr(p, "playing", True, raising=False)
    p._wakeup.clear()
    Seen(monkeypatch, _from_start)
    win._controller_series_dialog()
    assert p._wakeup.is_set()


def test_offsets_recomputed(win, monkeypatch):
    calls = []
    monkeypatch.setattr(win._player, "_compute_offsets", lambda: calls.append(1))
    Seen(monkeypatch, _from_start)
    win._controller_series_dialog()
    assert calls


def _refused(win, monkeypatch, said):
    opened = []
    monkeypatch.setattr(ControllerSeriesDialog, "ShowModal", lambda d: opened.append(d))
    undos = _undos(win)
    assert win._controller_series_dialog() is False
    assert opened == [] and _undos(win) == undos
    assert win.statuses[-1] == said


def test_refused_on_the_master_line(win, monkeypatch):
    monkeypatch.setattr(win, "_on_master_line", lambda: True)
    _refused(win, monkeypatch, "Master : sans objet")
    assert win.beeps


def test_refused_while_recording(win, monkeypatch):
    win._player.recording = True
    _refused(win, monkeypatch, "Série de contrôleurs : impossible pendant l'enregistrement")


def test_refused_on_audio_tracks_only(win, monkeypatch):
    monkeypatch.setattr(win._router, "_track_kinds",
                        ["audio"] + list(win._router._track_kinds[1:]))
    _refused(win, monkeypatch, "Série de contrôleurs impossible sur une piste audio")
    assert win.beeps


def test_refused_on_a_frozen_track(win, monkeypatch):
    monkeypatch.setattr(win, "_frozen_tracks", lambda tracks: [0])
    _refused(win, monkeypatch, "Série de contrôleurs : piste 1 gelée")


def test_frozen_checked_on_midi_tracks_only(win, monkeypatch):
    asked = []
    monkeypatch.setattr(win, "_frozen_tracks", lambda tracks: asked.append(list(tracks)) or [])
    monkeypatch.setattr(win._track_editor, "_sel_tracks", {0, 1})
    monkeypatch.setattr(win._router, "_track_kinds",
                        [k if t != 1 else "audio" for t, k in
                         enumerate(win._router._track_kinds)])
    Seen(monkeypatch, code=wx.ID_CANCEL)
    win._controller_series_dialog()
    assert asked == [[0]]


# ----------------------------------------------------------------------
# Vrai éditeur MIDI
# ----------------------------------------------------------------------

def test_from_the_editor(ed, win, monkeypatch):
    _all_mode(ed)
    monkeypatch.setattr(win._track_editor, "_sel_tracks", {0, 1})
    seen = Seen(monkeypatch, _from_start)
    assert ed._controller_series_dialog() is True
    assert seen.parent is ed
    assert len(_cc(win, 0)) == 14 and _cc(win, 1) == []        # piste de l'éditeur seule
    assert ed.statuses[-1].startswith("Série de 14 CC 7 Channel Volume insérée de 1:1:1")
    assert ed.statuses[-1].endswith(": piste 1")
    assert sum(e["type"] == "cc" for e in ed._events) == 14    # liste rafraîchie


def test_editor_ignores_the_master_line(ed, win, monkeypatch):
    monkeypatch.setattr(win, "_on_master_line", lambda: True)
    seen = Seen(monkeypatch, code=wx.ID_CANCEL)
    ed._controller_series_dialog()
    assert len(seen.dialogs) == 1
    assert ed.statuses[-1] == "Série de contrôleurs annulée"


def test_editor_refused_on_an_audio_track(ed, win, monkeypatch):
    monkeypatch.setattr(win._router, "_track_kinds",
                        ["audio"] + list(win._router._track_kinds[1:]))
    monkeypatch.setattr(ControllerSeriesDialog, "ShowModal", lambda d: pytest.fail("ouvert"))
    assert ed._controller_series_dialog() is False
    assert ed.statuses[-1] == "Série de contrôleurs impossible sur une piste audio"
