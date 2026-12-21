#python3
"""
    File: tests/test_insert_time_window.py
    Insérer des mesures vides dans l'appli et sélection des pistes par
    Shift+Haut / Shift+Bas (Phase 9 étape 24e1, tests de 24d1 et 24d2 ;
    docs/DESIGN.md § Phase 9 étape 24a1 I1, I2, I4, I8, Avancement 24d1,
    Avenant 24d2) :
    - InsertTimeDialog (vrai dialogue) : ordre de Tab comme Sonar, libellés
      avant leurs champs, valeurs de départ, positions connues (limiteurs,
      boucle, absents), listes qui remplissent les champs, frappe →
      Personnalisé, valeurs lues (position jusqu'à la fin du pattern,
      nombre, unités, singulier), refus (position, nombre, rien de coché)
      avec bip et message, Ok par le bouton et par Entrée dans une liste,
      Ctrl+P, vraies touches GTK ;
    - menu Insertion : élément après Insérer un media, fenêtre principale
      et éditeur MIDI (25b1) ;
    - InsertTimeMixin (vraie fenêtre, dialogue factice) : refus (Master,
      enregistrement, piste gelée — sauf sans « Événements » —, plus de 999
      mesures), annulé, pistes visées (sélection, sinon la courante), un
      point d'Undo qui rend tout, pattern gardé et pattern joué, tempos au
      player, limiteurs au TrackEditor, lecture arrêtée, taille des clips par
      le routeur, annonce (Secondes, notes, clips, longueur) ;
    - TrackEditor.extend et vraies touches Shift+Haut / Shift+Bas : 1re
      frappe sans bouger, avance, retour jusqu'à la piste de départ,
      sélection d'avant gardée, bips, plage oubliée (Haut / Bas, sélection
      changée), annonces.
    Date: Sat, 19/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

import time_insert
import ui.dialogs_insert_time as dit
from pattern import ETYPE_AUDIO, ETYPE_PATCH, TapeEvent
from track_editor import TrackEditor
from ui import menu_bar
from ui.dialogs_insert_time import InsertTimeDialog
from test_add_tracks_window import _main_window, win, _store, _key          # noqa: F401

pytestmark = pytest.mark.gui


def _note(time, dur=1, note=60):
    return TapeEvent(ETYPE_PATCH, dur=dur, payload={"note": note, "vel": 100}, time=time)


# ----------------------------------------------------------------------
# Dialogue
# ----------------------------------------------------------------------

@pytest.fixture
def make(win, monkeypatch):
    """Vrai InsertTimeDialog (4 mesures de 16 pas en 4/4) ; EndModal, bip,
    lecture et MessageBox notés ; détruits après le test."""
    made, log = [], {"end": [], "bells": 0, "plays": 0, "boxes": []}
    monkeypatch.setattr(dit.wx, "MessageBox", lambda msg, *a, **k: log["boxes"].append(msg))

    def factory(**kw):
        args = dict(num_bars=4, num_beats=4, num_steps=16, cur_step=20)
        args.update(kw)
        dlg = InsertTimeDialog(win, args.pop("num_bars"), args.pop("num_beats"),
                               args.pop("num_steps"), args.pop("cur_step"),
                               on_play_toggle=lambda: log.__setitem__("plays", log["plays"] + 1),
                               bell=lambda: log.__setitem__("bells", log["bells"] + 1), **args)
        dlg.EndModal = lambda rc: log["end"].append(rc)
        dlg.log = log
        made.append(dlg)
        return dlg
    yield factory
    for dlg in made:
        dlg.Destroy()


def _focusables(dlg):
    return [w for w in dlg.GetChildren() if w.AcceptsFocusFromKeyboard() and w.IsShown()]


def test_tab_order_like_sonar(make):
    dlg = make()
    got = _focusables(dlg)
    assert got[:8] == [dlg._pos_list, dlg._pos_ctrl, dlg._count_list, dlg._count_ctrl,
                       dlg._unit_list, dlg._events_cb, dlg._marks_cb, dlg._tempos_cb]
    assert set(got[8:]) == {dlg._ok_btn, dlg._cancel_btn}   # ordre de la plateforme (GTK : Annuler, Ok)


def test_labels_come_before_their_fields(make):
    dlg = make()
    children = list(dlg.GetChildren())
    for label, field in (("&Position d'insertion :", dlg._pos_list),
                         ("Pos&ition (bar:beat:tick) :", dlg._pos_ctrl),
                         ("&Nombre :", dlg._count_list), ("No&mbre à insérer :", dlg._count_ctrl),
                         ("&Unités :", dlg._unit_list)):
        i = children.index(field)
        assert isinstance(children[i - 1], wx.StaticText) and children[i - 1].GetLabel() == label
    assert dlg.GetTitle() == "Insérer des mesures vides"
    assert (dlg._events_cb.GetLabel(), dlg._marks_cb.GetLabel(), dlg._tempos_cb.GetLabel()) == (
        "&Événements des pistes", "Décaler la &boucle et les limiteurs", "Décaler les &tempos")
    assert dlg._ok_btn.GetId() == wx.ID_OK and dlg._cancel_btn.GetId() == wx.ID_CANCEL


def test_start_values(make):
    dlg = make()
    assert dlg._pos_list.GetSelection() == 0 and dlg._pos_ctrl.GetValue() == "2:2:1"
    assert dlg.get_position() == 20
    assert dlg._count_list.GetSelection() == 0 and dlg.get_count() == 1
    assert dlg.get_unit() == time_insert.MEASURES and dlg.get_unit_label(1) == "mesure"
    assert (dlg.get_events(), dlg.get_shift_marks(), dlg.get_shift_tempos()) == (True, False, False)
    assert dlg.GetDefaultItem() is dlg._ok_btn


def test_lists_content(make):
    dlg = make()
    assert dlg._pos_list.GetStrings() == [
        "Position courante", "Début du pattern", "Fin du pattern", "Limiteur gauche",
        "Limiteur droit", "Début de boucle", "Fin de boucle", "Personnalisé"]
    assert dlg._count_list.GetStrings() == ["1", "2", "3", "4", "6", "8", "12", "16", "24", "32",
                                            "Personnalisé"]
    assert dlg._unit_list.GetStrings() == ["Mesures", "Battements", "Ticks", "Secondes", "Frames"]


@pytest.mark.parametrize("row, kw, step", [
    (1, {}, 0), (2, {}, 64), (3, {"lim_left": 8, "lim_right": 23}, 8),
    (4, {"lim_left": 8, "lim_right": 23}, 24), (3, {}, 0), (4, {}, 64),
    (5, {"loop_start": 16, "loop_end": 48}, 16), (6, {"loop_start": 16, "loop_end": 48}, 48),
    (5, {}, 0), (6, {}, 64)])
def test_position_list_fills_the_field(make, row, kw, step):
    dlg = make(**kw)
    dlg._pos_list.SetSelection(row)
    dlg._on_pos_list()
    assert dlg.get_position() == step


def test_end_of_pattern_written_after_last_bar(make):
    dlg = make()
    dlg._pos_list.SetSelection(2)
    dlg._on_pos_list()
    assert dlg._pos_ctrl.GetValue() == "5:1:1"


def test_custom_row_leaves_the_field(make):
    dlg = make()
    dlg._pos_ctrl.ChangeValue("3:1:1")
    dlg._pos_list.SetSelection(7)
    dlg._on_pos_list()
    assert dlg._pos_ctrl.GetValue() == "3:1:1"


def test_count_list_fills_the_field(make):
    dlg = make()
    dlg._count_list.SetSelection(7)
    dlg._on_count_list()
    assert dlg.get_count() == 16
    dlg._count_ctrl.ChangeValue("5")
    dlg._count_list.SetSelection(10)
    dlg._on_count_list()
    assert dlg.get_count() == 5


@pytest.mark.parametrize("field, lst", [("_pos_ctrl", "_pos_list"), ("_count_ctrl", "_count_list")])
def test_typing_puts_the_list_on_custom(make, monkeypatch, field, lst):
    moved = []
    monkeypatch.setattr(dit, "select_with_cursor", lambda lb, i: moved.append(i))
    dlg = make()
    getattr(dlg, field).SetValue("3")                   # EVT_TEXT, comme une frappe
    listbox = getattr(dlg, lst)
    assert listbox.GetSelection() == listbox.GetCount() - 1 and moved == [listbox.GetCount() - 1]
    getattr(dlg, field).SetValue("4")
    assert moved == [listbox.GetCount() - 1]            # déjà sur Personnalisé


def test_list_choice_does_not_go_to_custom(make):
    dlg = make()
    dlg._pos_list.SetSelection(2)
    dlg._on_pos_list()
    assert dlg._pos_list.GetSelection() == 2


@pytest.mark.parametrize("text, step", [("3", 32), ("3:2", 36), ("3:2:3", 38), ("99", 64),
                                        ("1:1:1", 0), ("abc", None), ("", None)])
def test_position_parsing(make, text, step):
    dlg = make()
    dlg._pos_ctrl.ChangeValue(text)
    assert dlg.get_position() == step


@pytest.mark.parametrize("text, n", [("1", 1), (" 12 ", 12), ("0", None), ("-2", None),
                                     ("1.5", None), ("deux", None), ("", None)])
def test_count_parsing(make, text, n):
    dlg = make()
    dlg._count_ctrl.ChangeValue(text)
    assert dlg.get_count() == n


@pytest.mark.parametrize("row, unit, one, many", [
    (0, time_insert.MEASURES, "mesure", "mesures"), (1, time_insert.BEATS, "battement", "battements"),
    (2, time_insert.TICKS, "tick", "ticks"), (3, time_insert.SECONDS, "seconde", "secondes"),
    (4, time_insert.FRAMES, "frame", "frames")])
def test_units(make, row, unit, one, many):
    dlg = make()
    dlg._unit_list.SetSelection(row)
    assert dlg.get_unit() == unit
    assert (dlg.get_unit_label(1), dlg.get_unit_label(3)) == (one, many)


def test_ok_button_ends_with_ok(make):
    dlg = make()
    dlg._on_ok()
    assert dlg.log["end"] == [wx.ID_OK] and dlg.log["bells"] == 0


@pytest.mark.parametrize("lst", ["_pos_list", "_count_list", "_unit_list"])
def test_enter_in_a_list_is_ok(make, lst):
    dlg = make()
    listbox = getattr(dlg, lst)
    listbox.GetEventHandler().ProcessEvent(
        wx.CommandEvent(wx.wxEVT_LISTBOX_DCLICK, listbox.GetId()))
    assert dlg.log["end"] == [wx.ID_OK]


@pytest.mark.parametrize("setup, message", [
    (lambda d: d._pos_ctrl.ChangeValue("x"), "Position invalide"),
    (lambda d: d._count_ctrl.ChangeValue("0"), "Nombre à insérer invalide"),
    (lambda d: d._events_cb.SetValue(False), "Rien à décaler"),
])
def test_refusals_keep_the_dialog(make, setup, message):
    dlg = make()
    setup(dlg)
    dlg._on_ok()
    assert dlg.log["end"] == [] and dlg.log["bells"] == 1
    assert dlg.log["boxes"][0].startswith(message)


@pytest.mark.parametrize("box", ["_marks_cb", "_tempos_cb"])
def test_one_box_is_enough(make, box):
    dlg = make()
    dlg._events_cb.SetValue(False)
    getattr(dlg, box).SetValue(True)
    dlg._on_ok()
    assert dlg.log["end"] == [wx.ID_OK]


class _KeyEvent:
    def __init__(self, key, ctrl=False):
        self.key, self.ctrl, self.skipped = key, ctrl, False

    def GetKeyCode(self):
        return self.key

    def ControlDown(self):
        return self.ctrl

    def Skip(self):
        self.skipped = True


def test_ctrl_p_plays_from_any_field(make):
    dlg = make()
    ev = _KeyEvent(ord("P"), ctrl=True)
    dlg._on_field_key(ev)
    assert dlg.log["plays"] == 1 and not ev.skipped
    ev = _KeyEvent(ord("P"))
    dlg._on_field_key(ev)
    assert dlg.log["plays"] == 1 and ev.skipped
    ev = _KeyEvent(wx.WXK_RETURN)
    dlg._on_field_key(ev)
    assert ev.skipped


def test_no_key_hook_on_the_dialog(make):
    dlg = make()
    assert dlg.Unbind(wx.EVT_CHAR_HOOK) is False          # rien de lié au dialogue
    assert dlg._pos_ctrl.Unbind(wx.EVT_CHAR_HOOK) is True  # mais aux champs


def _flush(n=15):
    for _ in range(n):
        wx.Yield()


def test_real_keys_typing_and_enter(make):
    import ctypes
    from gtk_keys import send_real_key
    if "__WXGTK__" not in wx.PlatformInfo:
        pytest.skip("GTK seulement")
    dlg = make()
    dlg.Show()
    try:
        dlg._pos_ctrl.SetFocus()
        _flush()
        widget = ctypes.c_void_p(int(dlg._pos_ctrl.GetGtkWidget()))
        dlg._pos_ctrl.SelectAll()
        send_real_key(widget, 8, ord("3"), 0)
        _flush()
        assert dlg._pos_ctrl.GetValue() == "3" and dlg._pos_list.GetSelection() == 7
        assert dlg.get_position() == 32
        # Entrée = bouton par défaut seulement dans un dialogue modal (vérifié à
        # l'essai de 24d1) : non testable ici sans ShowModal
    finally:
        dlg.Hide()                     # destruction différée : ne pas garder une fenêtre active
        _flush()


# ----------------------------------------------------------------------
# Menu
# ----------------------------------------------------------------------

def _menu_items(title):
    return next(items for t, _letter, items in menu_bar.MENUS if t == title)


def test_menu_item_after_insert_media():
    items = [it for it in _menu_items("Insertion") if getattr(it, "label", None)]
    labels = [it.label for it in items]
    i = labels.index("Insérer un &media…")
    assert labels[i + 1] == "Insérer des me&sures vides…"
    item = items[i + 1]
    assert item.call == "_insert_time_dialog"
    assert item.windows == (menu_bar.MAIN, menu_bar.MIDI)     # éditeur MIDI aussi (25b1)
    assert item.accel is None


# ----------------------------------------------------------------------
# Appli
# ----------------------------------------------------------------------

class FakeDialog:
    """Dialogue factice : réponse donnée (classe), arguments notés."""
    seen = []
    answer = {}

    def __init__(self, parent, *args, **kw):
        FakeDialog.seen.append((args, kw))
        self.a = dict(dict(ok=True, pos=16, count=2, unit=time_insert.MEASURES, events=True,
                           marks=False, tempos=False), **FakeDialog.answer)

    def ShowModal(self):
        return wx.ID_OK if self.a["ok"] else wx.ID_CANCEL

    def get_position(self):      return self.a["pos"]
    def get_count(self):         return self.a["count"]
    def get_unit(self):          return self.a["unit"]
    def get_events(self):        return self.a["events"]
    def get_shift_marks(self):   return self.a["marks"]
    def get_shift_tempos(self):  return self.a["tempos"]

    def get_unit_label(self, count=None):
        label = dict((u, lab.lower()) for lab, u in dit.UNIT_LABELS)[self.a["unit"]]
        return label[:-1] if count == 1 else label

    def Destroy(self):
        pass


@pytest.fixture
def app(win, monkeypatch):
    """Vraie fenêtre, 4 mesures de 16 pas ; notes sur les pistes 1 et 2 ;
    dialogue factice."""
    win._resize_live_pattern(4, 16)
    live = win._player._pattern
    live._tape[0] = [_note(4), _note(12, dur=5000), _note(20)]   # ms (28b1)
    live._tape[1] = [_note(20)]
    _store(win).copy_from(live)
    monkeypatch.setattr(win, "_insert_time_dialog_factory", FakeDialog)
    monkeypatch.setattr(FakeDialog, "seen", [])
    monkeypatch.setattr(FakeDialog, "answer", {})
    win._player._cur_track = 0
    win._track_editor.clear_selection()
    win._track_editor._lim_left = win._track_editor._lim_right = None
    return win


def _times(pat, t):
    return [(ev.time, ev.dur) for ev in pat._tape[t]]


def test_dialog_arguments(app):
    te = app._track_editor
    te._lim_left, te._lim_right = 8, 23
    app._player._pattern._loop_start, app._player._pattern._loop_end = 16, 48
    FakeDialog.answer = {"ok": False}
    app._insert_time_dialog()
    args, kw = FakeDialog.seen[0]
    assert args == (4, 4, 16, int(app._player._current_offset()), 8, 23, 16, 48)
    assert kw["on_play_toggle"] == app._play_toggle and kw["bell"] == app._alert_beep


def test_cancel_changes_nothing(app):
    FakeDialog.answer = {"ok": False}
    hist = len(app._undo.history_list())
    assert app._insert_time_dialog() is False
    assert app.statuses[-1] == "Insertion de mesures vides annulée"
    assert len(app._undo.history_list()) == hist and _times(app._player._pattern, 0)[2] == (20, 1)


def _room_ms(app, start, end):
    """Durée en ms de start à end au tempo du player (notes raccourcies, 28b1)."""
    p = app._player
    return int(round(p._pattern.tempo_map(p.bpm).secs_between(start, end) * 1000))


def test_insert_on_current_track_store_and_live(app):
    assert app._insert_time_dialog() is True
    cut = _room_ms(app, 12, 16)
    for pat in (app._player._pattern, _store(app)):
        assert _times(pat, 0) == [(4, 1), (12, cut), (52, 1)]
        assert _times(pat, 1) == [(20, 1)]              # piste non visée
        assert pat._num_bars == 6
    assert app.statuses[-1] == ("2 mesures vides insérées à 2:1:1 : piste 1 ; "
                                "1 note raccourcie ; pattern de 6 mesures")


def test_insert_on_selected_tracks(app):
    app._track_editor._sel_tracks = {0, 1}
    app._insert_time_dialog()
    live = app._player._pattern
    assert _times(live, 0)[-1] == (52, 1) and _times(live, 1) == [(52, 1)]
    assert "pistes 1 à 2" in app.statuses[-1]


def test_one_undo_restores_everything(app):
    te = app._track_editor
    te._lim_left, te._lim_right = 16, 31
    app._player._set_changes([(32, 140)])
    _store(app)._tempo_changes = list(app._player._pattern._tempo_changes)
    FakeDialog.answer = {"marks": True, "tempos": True}
    hist = len(app._undo.history_list())
    app._insert_time_dialog()
    assert len(app._undo.history_list()) == hist + 1
    assert app._undo.history_list()[0].title == "Insérer 2 mesures vides"
    assert (te._lim_left, te._lim_right) == (48, 63)
    assert app._player._pattern._tempo_changes == [(64, 140)]
    app._undo_action()
    live = app._player._pattern
    assert _times(live, 0) == [(4, 1), (12, 5000), (20, 1)] and live._num_bars == 4
    assert live._tempo_changes == [(32, 140)]
    assert (te._lim_left, te._lim_right) == (16, 31)


def test_tempos_given_to_player_and_store(app, monkeypatch):
    app._player._set_changes([(32, 140)])
    calls = []
    real = app._player._set_changes
    monkeypatch.setattr(app._player, "_set_changes", lambda ch: (calls.append(list(ch)), real(ch)))
    FakeDialog.answer = {"tempos": True}
    app._insert_time_dialog()
    assert calls == [[(64, 140)]]                       # player prévenu (position gardée)
    assert app._player._pattern._tempo_changes == _store(app)._tempo_changes == [(64, 140)]


def test_loop_shifted_on_both_patterns(app):
    for pat in (app._player._pattern, _store(app)):
        pat._loop_start, pat._loop_end = 16, 48
    FakeDialog.answer = {"marks": True}
    app._insert_time_dialog()
    for pat in (app._player._pattern, _store(app)):
        assert (pat._loop_start, pat._loop_end) == (48, 80)


def test_playback_stopped_first(app, monkeypatch):
    order = []
    monkeypatch.setattr(app, "_stop_playback_for_render", lambda: order.append("stop"))
    real = app._add_undo
    monkeypatch.setattr(app, "_add_undo", lambda title: (order.append("undo"), real(title)))
    app._insert_time_dialog()
    assert order == ["stop", "undo"]


def test_refused_on_master_line(app, monkeypatch):
    monkeypatch.setattr(app, "_on_master_line", lambda: True)
    assert app._insert_time_dialog() is False
    assert FakeDialog.seen == [] and app.statuses[-1] == "Master : sans objet"


def test_refused_while_recording(app):
    app._player.recording = True
    assert app._insert_time_dialog() is False and FakeDialog.seen == []
    assert app.statuses[-1] == "Insertion de mesures vides : impossible pendant l'enregistrement"


def test_refused_on_frozen_track_but_not_without_events(app, monkeypatch):
    monkeypatch.setattr(app, "_frozen_tracks", lambda tracks: [t for t in tracks if t == 0])
    hist = len(app._undo.history_list())
    assert app._insert_time_dialog() is False
    assert app.statuses[-1] == "Insertion de mesures vides : piste 1 gelée"
    assert len(app._undo.history_list()) == hist and app.beeps
    FakeDialog.answer = {"events": False, "marks": True}
    assert app._insert_time_dialog() is True


def test_refused_past_max_bars(app):
    FakeDialog.answer = {"count": 996}
    hist = len(app._undo.history_list())
    assert app._insert_time_dialog() is False
    assert app.statuses[-1] == "Insertion de mesures vides impossible : Plus de 999 mesures"
    assert len(app._undo.history_list()) == hist and app._player._pattern._num_bars == 4


def test_seconds_announce_the_ticks(app):
    app._player.set_bpm(100)
    FakeDialog.answer = {"count": 2, "unit": time_insert.SECONDS}
    app._insert_time_dialog()
    assert app.statuses[-1].startswith("2 secondes vides insérées à 2:1:1 : piste 1 ; 13 ticks")


@pytest.mark.parametrize("unit, count, verb", [
    (time_insert.MEASURES, 1, "insérée"), (time_insert.MEASURES, 2, "insérées"),
    (time_insert.BEATS, 1, "inséré"), (time_insert.BEATS, 3, "insérés"),
    (time_insert.TICKS, 2, "insérés"), (time_insert.SECONDS, 1, "insérée"),
    (time_insert.FRAMES, 2, "insérées")])
def test_announce_agreement(app, unit, count, verb):
    FakeDialog.answer = {"count": count, "unit": unit}
    app._insert_time_dialog()
    assert app.statuses[-1].split(" à ")[0].endswith(verb)


def test_frames_announce_the_ticks(app):
    app._player.set_bpm(100)
    FakeDialog.answer = {"count": 30, "unit": time_insert.FRAMES}
    app._insert_time_dialog()
    assert "piste 1 ; 7 ticks" in app.statuses[-1]


def test_singular_announce(app):
    FakeDialog.answer = {"count": 1, "unit": time_insert.BEATS, "pos": 0}
    app._insert_time_dialog()
    assert app.statuses[-1] == "1 battement vide inséré à 1:1:1 : piste 1 ; pattern de 5 mesures"
    assert app._undo.history_list()[0].title == "Insérer 1 battement vide"


def test_announce_without_events(app):
    FakeDialog.answer = {"events": False, "marks": True}
    app._insert_time_dialog()
    assert app.statuses[-1] == "2 mesures vides insérées à 2:1:1 ; pattern de 6 mesures"


def test_clip_cut_with_router_file_info(app, monkeypatch):
    app._player.set_bpm(100)
    live = app._player._pattern
    live._tape[2] = [TapeEvent(ETYPE_AUDIO, payload={"file": "Audios/a.wav", "gain": 1.0},
                               time=8)]
    _store(app).copy_from(live)
    asked = []
    monkeypatch.setattr(app._router, "clip_file_info",
                        lambda rel: (asked.append(rel), (480000, 48000))[1])
    app._track_editor._sel_tracks = {2}
    app._insert_time_dialog()
    head, tail = app._player._pattern._tape[2]
    assert asked and set(asked) == {"Audios/a.wav"}
    assert head.payload["length"] == 57600 and tail.time == 48
    assert "1 clip coupé" in app.statuses[-1]


def test_clip_not_cut_when_file_missing(app, monkeypatch):
    live = app._player._pattern
    live._tape[2] = [TapeEvent(ETYPE_AUDIO, payload={"file": "x.wav", "gain": 1.0}, time=8)]
    monkeypatch.setattr(app._router, "clip_file_info", lambda rel: None)
    app._track_editor._sel_tracks = {2}
    app._insert_time_dialog()
    assert [ev.time for ev in app._player._pattern._tape[2]] == [8]


# ----------------------------------------------------------------------
# Sélection des pistes : TrackEditor.extend (24d2)
# ----------------------------------------------------------------------

def test_extend_first_press_selects_current_without_moving():
    te = TrackEditor()
    assert te.extend(2, 1, 8) == (2, True) and te._sel_tracks == {2}
    te = TrackEditor()
    assert te.extend(2, -1, 8) == (2, True) and te._sel_tracks == {2}


def test_extend_forward_then_back_to_nothing():
    te = TrackEditor()
    cur, steps = 2, []
    for d in (1, 1, -1, -1, -1):
        cur, ok = te.extend(cur, d, 8)
        steps.append((cur, ok, sorted(te._sel_tracks)))
    # sens changé : la piste du curseur, sans bouger (modèle de 25b4)
    assert steps == [(2, True, [2]), (3, True, [2, 3]), (3, True, [2]), (2, True, []),
                     (1, True, [])]


def test_extend_upwards_then_back():
    te = TrackEditor()
    cur = 5
    for d in (-1, -1, -1):
        cur, _ok = te.extend(cur, d, 8)
    assert cur == 3 and te._sel_tracks == {3, 4, 5}
    cur, _ok = te.extend(cur, 1, 8)                    # sens changé : 3 retirée sur place
    assert cur == 3 and te._sel_tracks == {4, 5}
    cur, _ok = te.extend(cur, 1, 8)
    assert cur == 4 and te._sel_tracks == {5}


def test_extend_keeps_the_selection_made_before():
    te = TrackEditor()
    te._sel_tracks = {0, 6}
    cur, _ = te.extend(2, -1, 8)
    cur, _ = te.extend(cur, -1, 8)
    assert te._sel_tracks == {0, 1, 2, 6}
    cur, _ = te.extend(cur, 1, 8)
    cur, _ = te.extend(cur, 1, 8)
    assert cur == 2 and te._sel_tracks == {0, 6}


def test_extend_start_already_selected_removes():
    te = TrackEditor()
    te._sel_tracks = {2, 3, 6}
    cur, _ = te.extend(2, 1, 8)                         # déjà sélectionnée : retirée
    assert cur == 2 and te._sel_tracks == {3, 6}
    cur, _ = te.extend(cur, 1, 8)
    assert cur == 3 and te._sel_tracks == {6}           # 6 (d'avant) gardée
    cur, _ = te.extend(cur, -1, 8)                      # sens changé : 3 rendue
    assert cur == 3 and te._sel_tracks == {3, 6}
    cur, _ = te.extend(cur, -1, 8)
    assert cur == 2 and te._sel_tracks == {2, 3, 6}


@pytest.mark.parametrize("cur, d", [(0, -1), (7, 1)])
def test_extend_bell_at_the_ends(cur, d):
    te = TrackEditor()
    assert te.extend(cur, d, 8) == (cur, True)
    assert te.extend(cur, d, 8) == (cur, False) and te._sel_tracks == {cur}


def test_extend_forgotten_when_cursor_moved():
    te = TrackEditor()
    te.extend(2, 1, 8)
    te.extend(2, 1, 8)                                  # {2, 3}, curseur 3
    assert te.extend(5, 1, 8) == (5, True)              # ailleurs : nouvelle plage
    assert te._sel_tracks == {2, 3, 5}


def test_extend_forgotten_when_selection_changed():
    te = TrackEditor()
    te.extend(2, 1, 8)
    te.extend(2, 1, 8)
    te.toggle_track(6)                                  # Ctrl+Entrée
    assert te.extend(3, -1, 8) == (3, True)             # nouvelle suite depuis 3 (retrait)
    assert te._sel_tracks == {2, 6}
    assert te.extend(3, -1, 8) == (2, True)
    assert te._sel_tracks == {6}


def test_reset_anchor():
    te = TrackEditor()
    te.extend(2, 1, 8)
    te.reset_anchor()
    assert te._anchor is None
    assert te.extend(2, -1, 8) == (2, True)


# ----------------------------------------------------------------------
# Sélection des pistes : touches de la fenêtre (24d2)
# ----------------------------------------------------------------------

@pytest.fixture
def tracks(win, monkeypatch):
    win._track_editor.clear_selection()
    win._track_editor.reset_anchor()
    win._go_to_track(2)
    win._track_list.SetSelection(2)
    bells = []
    monkeypatch.setattr(wx, "Bell", lambda: bells.append(1))
    win.bells = bells
    return win


def test_keys_shift_down_then_up(tracks, monkeypatch):
    win, te = tracks, tracks._track_editor
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)
    assert win._player._cur_track == 2 and te._sel_tracks == {2}
    assert win.statuses[-1] == "Sélection: Piste 3"
    assert win._track_list.GetString(2).startswith("* ")
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)
    assert win._player._cur_track == 3 and win._track_list.GetSelection() == 3
    assert win.statuses[-1] == "Sélection: Pistes 3, 4"
    _key(win, monkeypatch, wx.WXK_UP, shift=True)      # sens changé : 4 retirée sur place
    assert win._player._cur_track == 3 and te._sel_tracks == {2}
    assert win.statuses[-1] == "Sélection: Piste 3"
    _key(win, monkeypatch, wx.WXK_UP, shift=True)
    assert win._player._cur_track == 2
    assert te._sel_tracks == set() and win.statuses[-1] == "Sélection vide"
    assert not win._track_list.GetString(2).startswith("* ") and win.bells == []


def test_keys_plain_arrow_forgets_the_range(tracks, monkeypatch):
    win, te = tracks, tracks._track_editor
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)
    _key(win, monkeypatch, wx.WXK_DOWN, shift=True)     # {2, 3}
    _key(win, monkeypatch, wx.WXK_UP)                   # sans Shift : plage oubliée
    assert te._anchor is None
    win._go_to_track(2)
    win._track_list.SetSelection(2)
    _key(win, monkeypatch, wx.WXK_UP, shift=True)       # nouvelle suite depuis 2 (retrait)
    assert te._sel_tracks == {3}
    _key(win, monkeypatch, wx.WXK_UP, shift=True)
    assert win._player._cur_track == 1 and te._sel_tracks == {3}


def test_keys_bell_at_top(win, monkeypatch):
    win._track_editor.clear_selection()
    win._track_editor.reset_anchor()
    win._go_to_track(0)
    win._track_list.SetSelection(0)
    bells = []
    monkeypatch.setattr(wx, "Bell", lambda: bells.append(1))
    _key(win, monkeypatch, wx.WXK_UP, shift=True)
    assert bells == [] and win._track_editor._sel_tracks == {0}
    _key(win, monkeypatch, wx.WXK_UP, shift=True)
    assert bells == [1] and win._player._cur_track == 0
