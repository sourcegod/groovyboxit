#python3
"""
    File: tests/test_buttons_order.py
    Tests — ordre des boutons de GTK dans tous les dialogues (Phase 9 étape
    27c1, tests de 27b1 ; docs/DESIGN.md § Phase 9 étape 27a1 B1 à B5,
    Avancement 27b1) : ordre de Tab réel des boutons (liste des enfants)
    — Annuler, Ok dans les dialogues d'édition de l'éditeur MIDI, Insérer
    un événement, Insérer des mesures vides, la Série de contrôleurs et le
    renommage du navigateur ; Appliquer, Annuler, Ok dans le filtre
    d'événements (rangée et Tab maison) ; Insérer, Annuler, Ok dans le
    navigateur des medias (avec ou sans Ok et action) ; dialogues à choix
    inchangés ; Ok bouton par défaut, Annuler = Échap ; boutons en dernier
    dans l'ordre de Tab ; libellés toujours reliés à leur champ.
    Date: Mon, 21/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest
import wx

from mediabrowser.dialog import MediaBrowserDialog
from mediabrowser.filedialogs import CollisionDialog, RenameDialog
from pattern import ETYPE_PATCH, Pattern
from ui.dialogs import EventFilterDialog
from ui.dialogs_controller_series import ControllerSeriesDialog
from ui.dialogs_insert_event import InsertEventDialog
from ui.dialogs_insert_time import InsertTimeDialog
from ui.dialogs_simple import SaveConfirmDialog
from ui.midi_editor_dialogs import _CcEventEditDialog, _MidiEventEditDialog, _NoteEditDialog
from test_add_tracks_window import _main_window, win   # noqa: F401  (wx.App)

GTK = "__WXGTK__" in wx.PlatformInfo
pytestmark = pytest.mark.skipif(not GTK, reason="ordre de GTK")


@pytest.fixture
def frame(win):
    f = wx.Frame(None)
    f._dialog_note_choices = lambda ev, pat: ([str(n) for n in range(128)], 60)
    made = []
    f.made = made
    yield f
    for d in made:
        d.Destroy()
    f.Destroy()


def _pattern():
    p = Pattern()
    p.resize(2, 16)
    return p


def _note():
    return {"type": "note", "track": 0, "bar": 0, "step": 0, "offset": 0, "pad": 60,
            "vel": 100, "dur": 500, "channel": 0, "etype": ETYPE_PATCH, "event_idx": 0}


def _ev(kind):
    ev = {"type": kind, "track": 0, "bar": 0, "step": 0, "offset": 0, "channel": 0,
          "event_idx": 0}
    ev.update({"cc": {"cc_num": 7, "value": 1}, "pgm": {"program": 4},
               "bend": {"value": 0}}[kind])
    return ev


MAKERS = {
    "note": lambda f: _MidiEventEditDialog(f, _note(), _pattern()),
    "note de grille": lambda f: _NoteEditDialog(f, _note(), _pattern(), ["a"] * 16),
    "CC": lambda f: _CcEventEditDialog(f, _ev("cc"), _pattern()),
    "Pitch Bend": lambda f: _CcEventEditDialog(f, _ev("bend"), _pattern()),
    "Program Change": lambda f: _CcEventEditDialog(f, _ev("pgm"), _pattern()),
    "Insérer un événement": lambda f: InsertEventDialog(f, 2, 4, 16, 0, ["a", "b"]),
    "Insérer des mesures vides": lambda f: InsertTimeDialog(f, 2, 4, 16, 0),
    "Série de contrôleurs": lambda f: ControllerSeriesDialog(f, 2, 4, 16, 0),
    "Renommer": lambda f: RenameDialog(f, "nom"),
}


def _make(frame, make):
    d = make(frame)
    frame.made.append(d)
    return d


def _buttons(d):
    return [w for w in d.GetChildren() if isinstance(w, wx.Button)]


def _labels(d):
    return [b.GetLabel() for b in _buttons(d)]


@pytest.mark.parametrize("name", list(MAKERS))
def test_cancel_then_ok(frame, name):
    d = _make(frame, MAKERS[name])
    assert _labels(d) == ["Annuler", "Ok"]


@pytest.mark.parametrize("name", list(MAKERS))
def test_buttons_last_in_tab_order(frame, name):
    """Les boutons ferment l'ordre de Tab : aucun champ après Ok."""
    d = _make(frame, MAKERS[name])
    tabbable = [w for w in d.GetChildren() if not isinstance(w, wx.StaticText)]
    assert [b.GetLabel() for b in tabbable[-2:]] == ["Annuler", "Ok"]


@pytest.mark.parametrize("name", list(MAKERS))
def test_ok_default_cancel_escape(frame, name):
    d = _make(frame, MAKERS[name])
    cancel, ok = _buttons(d)
    assert ok.GetId() == wx.ID_OK and cancel.GetId() == wx.ID_CANCEL
    assert d.GetEscapeId() in (wx.ID_ANY, wx.ID_CANCEL)        # Échap = Annuler
    default = d.GetDefaultItem()
    assert default is None or default is ok


@pytest.mark.parametrize("name", ["note", "note de grille", "CC", "Pitch Bend",
                                  "Program Change", "Insérer un événement"])
def test_ok_is_the_default_button(frame, name):
    d = _make(frame, MAKERS[name])
    assert d.GetDefaultItem() is _buttons(d)[1]


@pytest.mark.parametrize("name", ["note", "note de grille", "CC", "Program Change",
                                  "Insérer un événement"])
def test_labels_still_just_before_their_fields(frame, name):
    """_tab_order déplace les boutons sans détacher un libellé de son champ."""
    d = _make(frame, MAKERS[name])
    children = list(d.GetChildren())
    for i, w in enumerate(children):
        if isinstance(w, wx.StaticText) and i + 1 < len(children):
            assert not isinstance(children[i + 1], wx.Button), w.GetLabel()


# ----------------------------------------------------------------------
# Filtre d'événements : Appliquer, Annuler, Ok (rangée et Tab maison)
# ----------------------------------------------------------------------

@pytest.fixture
def flt(frame):
    return _make(frame, lambda f: EventFilterDialog(f, [], 2, 4, 16))


def test_filter_buttons_order(flt):
    assert _labels(flt)[:3] == ["Appliquer", "Annuler", "Ok"]
    assert _labels(flt)[3:] == ["Ajouter à la sélection", "Supprimer de la sélection",
                                "Réinitialiser la sélection", "Effacer le filtre"]
    buttons = [w for w in flt._tab_order_full if isinstance(w, wx.Button)]
    assert [b.GetLabel() for b in buttons] == _labels(flt)
    assert flt.GetDefaultItem() is flt._ok_btn


def test_filter_buttons_left_to_right(flt):
    xs = [b.GetPosition().x for b in (flt._apply_btn, flt._cancel_btn, flt._ok_btn)]
    assert xs == sorted(xs)


class _Key:
    def __init__(self, key, shift=False):
        self.key, self.shift = key, shift

    def GetKeyCode(self): return self.key
    def ShiftDown(self):  return self.shift
    def Skip(self):       pass


@pytest.mark.parametrize("start, shift, target", [
    ("_cancel_btn", False, "_ok_btn"), ("_apply_btn", False, "_cancel_btn"),
    ("_ok_btn", False, "_add_btn"), ("_ok_btn", True, "_cancel_btn"),
    ("_invert_cb", False, "_apply_btn"),
])
def test_filter_tab_goes_through_the_buttons(flt, monkeypatch, start, shift, target):
    monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: getattr(flt, start)))
    called = []
    monkeypatch.setattr(wx, "CallAfter", lambda fn, *a: called.append(fn))
    flt._on_key(_Key(wx.WXK_TAB, shift))
    assert called == [getattr(flt, target).SetFocus]


# ----------------------------------------------------------------------
# Navigateur des medias : Insérer, Annuler, Ok
# ----------------------------------------------------------------------

def _browser(frame, tmp_path, **kw):
    return _make(frame, lambda f: MediaBrowserDialog(f, start=str(tmp_path),
                                                     file_commands=False, **kw))


def test_browser_action_cancel_ok(frame, tmp_path):
    d = _browser(frame, tmp_path)
    assert _labels(d) == ["&Insérer", "Annuler", "&Ok"]
    xs = [b.GetPosition().x for b in _buttons(d)]
    assert xs == sorted(xs)
    assert d._action_btn is _buttons(d)[0] and d._ok_btn is _buttons(d)[2]


def test_browser_without_ok(frame, tmp_path):
    d = _browser(frame, tmp_path, ok_label=None)
    assert _labels(d) == ["&Insérer", "Annuler"] and d._ok_btn is None


def test_browser_without_action(frame, tmp_path):
    d = _browser(frame, tmp_path, action_label=None)
    assert _labels(d) == ["Annuler", "&Ok"] and d._action_btn is None


def test_browser_buttons_after_the_fields(frame, tmp_path):
    d = _browser(frame, tmp_path, option_label="Option")
    tabbable = [w for w in d.GetChildren() if not isinstance(w, wx.StaticText)]
    assert [w.GetLabel() for w in tabbable[-3:]] == ["&Insérer", "Annuler", "&Ok"]


# ----------------------------------------------------------------------
# Dialogues à choix : inchangés (B5)
# ----------------------------------------------------------------------

def test_save_confirm_gtk_order(frame):
    d = _make(frame, lambda f: SaveConfirmDialog(f, "Enregistrer ?", "Projet"))
    assert _labels(d) == ["Non", "Annuler", "Oui"]


def test_collision_unchanged(frame):
    d = _make(frame, lambda f: CollisionDialog(f, "a.wav", "/tmp"))
    assert _labels(d) == ["&Remplacer", "&Garder les deux", "&Ignorer", "Annuler"]
