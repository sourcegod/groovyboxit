#python3
"""
    File: tests/test_mediabrowser_keys.py
    Touches du navigateur de medias (Phase 9 étape 23e1, tests de 23d1 ;
    docs/DESIGN.md § Phase 9 étape 23a1 W2-W4, Avancement 23d1) :
    - Espace : Lecture / Pause sur la liste, la ligne d'état, Trier par et
      Type de fichiers ; laissé aux cases, au Volume, à la case de l'hôte et
      aux boutons ; Ctrl+Espace : depuis le début partout ; sans
      pré-écoute : bip ;
    - Shift+Haut / Shift+Bas (extend_selection) : première frappe sur la
      ligne du curseur sans bouger, avance dans le sens retenu, retour qui
      désélectionne jusqu'à la ligne de départ comprise, nouvelle plage
      ensuite, sélection d'avant gardée, bips (bout de liste, ligne d'état,
      select_beep à l'ajout seulement), ancre oubliée par une autre touche
      (pas par un modificateur), par un changement de dossier, par la
      recherche ; Lecture automatique quand le curseur bouge ; Ctrl / Alt
      laissés ;
    - recherche (search) : lettre avec ou sans Shift, Shift+chiffre (5 seul
      reste le tempo), sans casse, après le curseur puis depuis le début,
      même lettre répétée, début allongé à moins de SEARCH_DELAY, délai
      dépassé, rien trouvé (bip), dossier vide, Ctrl / Alt laissés, lettres
      des autres champs laissées, Lecture automatique ;
    - dialogue affiché (gui) : vraies touches GTK Shift+Bas, lettre, Espace
      sur une liste déroulante.
    Date: Fri, 18/12/2026
    Author: Coolbrother
"""
import os

import pytest
import wx

from mediabrowser import dialog as dialog_mod
from mediabrowser.dialog import MediaBrowserDialog
from mediapreview.core import PAUSED, PLAYING
from test_mediabrowser_preview import FakePreviewer


@pytest.fixture
def media(tmp_path):
    """Drums/, a.wav, b.wav, Delta.wav, dz.mid, e.wav, 1 kick.wav."""
    (tmp_path / "Drums").mkdir()
    for name in ("a.wav", "b.wav", "Delta.wav", "dz.mid", "e.wav", "1 kick.wav"):
        (tmp_path / name).write_bytes(b"")
    return str(tmp_path)


@pytest.fixture
def make(media):
    made = []

    def make_dialog(previewer="fake", **kw):
        said, beeps = [], []
        if previewer == "fake":
            previewer = FakePreviewer()
        dlg = MediaBrowserDialog(None, start=kw.pop("start", media), previewer=previewer,
                                 announce=said.append, bell=lambda: beeps.append("bell"),
                                 select_beep=lambda: beeps.append("select"), **kw)
        dlg.p, dlg.said, dlg.beeps = previewer, said, beeps
        made.append(dlg)
        return dlg

    yield make_dialog
    for dlg in made:
        dlg.Destroy()


NAMES = ["Drums", "1 kick.wav", "a.wav", "b.wav", "Delta.wav", "dz.mid", "e.wav"]


def _row(dlg, name):
    return next(i for i, e in enumerate(dlg._entries) if e.name == name)


def _at(dlg, name):
    dlg._list.SetSelection(_row(dlg, name))


def _cur(dlg):
    return dlg._entries[dlg._list.GetSelection()].name


def _sel(dlg):
    return [os.path.basename(p) for p in dlg.get_selected()]


def _event(code, uni=None, shift=False, ctrl=False, alt=False):
    evt = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    evt.SetKeyCode(code)
    evt.SetUnicodeKey(code if uni is None else uni)
    evt.SetShiftDown(shift)
    evt.SetControlDown(ctrl)
    evt.SetAltDown(alt)
    evt.Skip(False)
    return evt


def _list_key(dlg, code, **kw):
    """Touche sur la liste ; vrai si laissée à GTK."""
    evt = _event(code, **kw)
    dlg._on_list_key(evt)
    return evt.GetSkipped()


def _field_key(field, code, **kw):
    evt = _event(code, **kw)
    evt.SetEventObject(field)
    field.GetEventHandler().ProcessEvent(evt)
    return evt.GetSkipped()


def _calls(dlg):
    calls, dlg.p.calls[:] = list(dlg.p.calls), []
    return calls


def _down(dlg):
    return _list_key(dlg, wx.WXK_DOWN, shift=True)


def _up(dlg):
    return _list_key(dlg, wx.WXK_UP, shift=True)


def test_names_order(make):
    assert [e.name for e in make()._entries] == NAMES


# ----------------------------------------------------------------------
# Espace et Ctrl+Espace
# ----------------------------------------------------------------------

def test_space_on_the_list_play_pause(make):
    dlg = make()
    _at(dlg, "a.wav")
    _calls(dlg)
    assert not _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [("load", "a.wav"), ("play",)] and dlg._play_mode == PLAYING
    _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [("toggle",)] and dlg._play_mode == PAUSED
    assert dlg.get_selected() == []                          # Espace seul ne sélectionne pas


@pytest.mark.parametrize("name", ["status", "sort", "filter"])
def test_space_on_status_and_choices(make, name):
    dlg = make()
    field = {"status": dlg._status, "sort": dlg._sort, "filter": dlg._filter}[name]
    _at(dlg, "b.wav")
    _calls(dlg)
    assert not _field_key(field, wx.WXK_SPACE)
    assert _calls(dlg) == [("load", "b.wav"), ("play",)]
    assert not _field_key(field, wx.WXK_SPACE, ctrl=True)
    assert _calls(dlg) == [("start",)]
    assert _field_key(field, wx.WXK_SPACE, alt=True)
    assert _field_key(field, wx.WXK_SPACE, shift=True)
    assert _calls(dlg) == []


@pytest.mark.parametrize("name", ["autoplay", "loop", "volume", "option"])
def test_space_left_to_checkboxes_volume_and_option(make, name):
    dlg = make(option_label="&Un media par piste")
    field = {"autoplay": dlg._autoplay, "loop": dlg._loop, "volume": dlg._volume,
             "option": dlg._option}[name]
    _at(dlg, "a.wav")
    _calls(dlg)
    assert _field_key(field, wx.WXK_SPACE)
    assert _calls(dlg) == []
    assert not _field_key(field, wx.WXK_SPACE, ctrl=True)    # Ctrl+Espace : pris partout
    assert _calls(dlg) == [("load", "a.wav"), ("start",)]


def test_ctrl_space_from_start_on_the_list(make):
    dlg = make()
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE)
    _calls(dlg)
    assert not _list_key(dlg, wx.WXK_SPACE, ctrl=True)
    assert _calls(dlg) == [("start",)]


def test_space_without_previewer_beeps(make):
    dlg = make(previewer=None)
    _at(dlg, "a.wav")
    assert not _list_key(dlg, wx.WXK_SPACE)
    assert not _field_key(dlg._sort, wx.WXK_SPACE)
    assert not _field_key(dlg._filter, wx.WXK_SPACE)
    assert dlg.beeps == ["bell"] * 3 and dlg.get_selected() == []


# ----------------------------------------------------------------------
# Shift+Haut / Shift+Bas
# ----------------------------------------------------------------------

def test_first_shift_down_selects_the_current_line_without_moving(make):
    dlg = make()
    _at(dlg, "a.wav")
    assert not _down(dlg)
    assert _cur(dlg) == "a.wav" and _sel(dlg) == ["a.wav"]
    assert dlg._list.GetString(_row(dlg, "a.wav")) == "* a.wav"
    assert dlg.beeps == []                        # sans bip (25b4)


def test_shift_down_extends_then_shift_up_shrinks_to_nothing(make):
    dlg = make()
    _at(dlg, "Drums")                                        # première ligne
    _down(dlg)
    _down(dlg)
    _down(dlg)
    assert _sel(dlg) == ["Drums", "1 kick.wav", "a.wav"] and _cur(dlg) == "a.wav"
    assert dlg.beeps == []
    _up(dlg)                                                 # sens changé : a.wav retirée sur place (25b4)
    assert _sel(dlg) == ["Drums", "1 kick.wav"] and _cur(dlg) == "a.wav"
    _up(dlg)
    assert _sel(dlg) == ["Drums"] and _cur(dlg) == "1 kick.wav"
    assert dlg.extend_selection(-1)                          # Drums atteinte et retirée
    assert _sel(dlg) == [] and _cur(dlg) == "Drums"
    assert dlg._list.GetString(0) == "  Drums/"
    assert dlg.beeps == []                                   # ni en retirant


def test_each_change_of_sense_acts_on_the_cursor_line(make):
    dlg = make()
    _at(dlg, "b.wav")
    _down(dlg)                                               # b sélectionnée, sans bouger
    _up(dlg)                                                 # sens changé : b retirée, sans bouger
    assert _sel(dlg) == [] and _cur(dlg) == "b.wav"
    _up(dlg)                                                 # même sens : a atteinte, retrait
    assert _sel(dlg) == [] and _cur(dlg) == "a.wav"
    _down(dlg)                                               # sens changé : a sélectionnée
    assert _sel(dlg) == ["a.wav"] and _cur(dlg) == "a.wav"
    _down(dlg)
    assert _sel(dlg) == ["a.wav", "b.wav"] and _cur(dlg) == "b.wav"


def test_starting_upward_from_the_middle(make):
    dlg = make()
    _at(dlg, "Delta.wav")
    _up(dlg)
    _up(dlg)
    _up(dlg)
    assert _sel(dlg) == ["a.wav", "b.wav", "Delta.wav"] and _cur(dlg) == "a.wav"
    _down(dlg)
    assert _sel(dlg) == ["b.wav", "Delta.wav"]


def test_selection_before_the_range_is_kept(make):
    dlg = make()
    for name in ("e.wav", "a.wav", "b.wav"):
        dlg.toggle(_row(dlg, name))
    _at(dlg, "a.wav")
    _down(dlg)                                               # a.wav déjà sélectionnée : retirée
    assert _sel(dlg) == ["b.wav", "e.wav"] and _cur(dlg) == "a.wav"
    _down(dlg)
    assert _sel(dlg) == ["e.wav"] and _cur(dlg) == "b.wav"   # e.wav (d'avant) gardée
    _up(dlg)                                                 # sens changé : b rendue
    assert _sel(dlg) == ["b.wav", "e.wav"] and _cur(dlg) == "b.wav"


def test_removing_a_line_does_not_beep(make):
    dlg = make()
    dlg.toggle(_row(dlg, "a.wav"))
    _at(dlg, "a.wav")
    dlg.beeps.clear()
    assert dlg.extend_selection(+1)                          # déjà sélectionnée : retirée
    assert dlg.beeps == [] and _sel(dlg) == []
    assert dlg.extend_selection(-1)                          # sens changé : rendue
    assert dlg.beeps == [] and _sel(dlg) == ["a.wav"]


def test_bounds_beep(make):
    dlg = make()
    _at(dlg, "e.wav")                                        # dernière ligne
    _down(dlg)
    dlg.beeps.clear()
    assert dlg.extend_selection(+1) is False and dlg.beeps == ["bell"]
    assert _cur(dlg) == "e.wav" and _sel(dlg) == ["e.wav"]
    _at(dlg, "Drums")
    dlg._anchor = None
    _up(dlg)
    assert dlg.extend_selection(-1) is False and dlg.beeps == ["bell", "bell"]


def test_status_line_beeps(make, tmp_path):
    empty = tmp_path / "vide"
    empty.mkdir()
    dlg = make(start=str(empty))
    assert dlg.extend_selection(+1) is False and dlg.beeps == ["bell"]
    assert dlg._anchor is None


def test_other_key_forgets_the_anchor_but_not_a_modifier(make):
    dlg = make()
    _at(dlg, "a.wav")
    _down(dlg)
    _down(dlg)                                               # a, b ; curseur sur b
    assert _list_key(dlg, wx.WXK_SHIFT, shift=True)          # Shift seul : ancre gardée
    assert dlg._anchor is not None
    assert _list_key(dlg, wx.WXK_DOWN)                       # flèche seule : laissée, ancre oubliée
    assert dlg._anchor is None
    _at(dlg, "Delta.wav")
    _down(dlg)                                               # nouvelle plage sur la ligne du curseur
    assert _sel(dlg) == ["a.wav", "b.wav", "Delta.wav"] and _cur(dlg) == "Delta.wav"


@pytest.mark.parametrize("code, kw", [(wx.WXK_SPACE, {"shift": True}), (ord("A"), {"ctrl": True}),
                                      (wx.WXK_F5, {}), (ord("A"), {})])
def test_keys_that_forget_the_anchor(make, code, kw):
    dlg = make()
    _at(dlg, "a.wav")
    _down(dlg)
    _list_key(dlg, code, **kw)
    assert dlg._anchor is None


def test_folder_change_forgets_the_anchor(make, media):
    dlg = make()
    _at(dlg, "a.wav")
    _down(dlg)
    dlg.open_dir(os.path.join(media, "Drums"))
    assert dlg._anchor is None
    dlg.go_up()
    assert dlg._anchor is None


def test_shift_arrows_with_ctrl_or_alt_left(make):
    dlg = make()
    _at(dlg, "a.wav")
    for code in (wx.WXK_DOWN, wx.WXK_UP):
        assert _list_key(dlg, code, shift=True, ctrl=True)
        assert _list_key(dlg, code, shift=True, alt=True)
    assert dlg.get_selected() == [] and dlg.beeps == []


def test_autoplay_when_the_cursor_moves_only(make):
    dlg = make(autoplay=True)
    _at(dlg, "a.wav")
    _down(dlg)                                               # sans bouger : rien de programmé
    assert dlg._autoplay_call is None
    _down(dlg)
    assert dlg._autoplay_call is not None and dlg._autoplay_call.IsRunning()
    dlg._autoplay_call.Stop()
    dlg._autoplay_call = None
    _up(dlg)                                                 # sens changé : sans bouger
    assert dlg._autoplay_call is None
    _up(dlg)
    assert dlg._autoplay_call is not None


# ----------------------------------------------------------------------
# Recherche par lettre
# ----------------------------------------------------------------------

def test_search_char():
    sc = MediaBrowserDialog._search_char
    assert sc(ord("D"), False) == "d" and sc(ord("D"), True) == "d"
    assert sc(ord("5"), True) == "5" and sc(ord("5"), False) is None
    assert sc(ord("0"), True) == "0" and sc(ord("9"), True) == "9"
    assert sc(wx.WXK_SPACE, False) is None and sc(ord("("), False) is None
    assert sc(ord("@"), True) is None and sc(ord("["), True) is None


def test_letter_goes_to_the_next_name_after_the_cursor(make):
    dlg = make()
    _at(dlg, "Drums")
    assert not _list_key(dlg, ord("D"))
    assert _cur(dlg) == "Delta.wav"                          # après le curseur, sans casse
    dlg._search_time = -10                                   # délai dépassé
    _list_key(dlg, ord("D"), shift=True)                     # avec Shift aussi
    assert _cur(dlg) == "dz.mid"
    dlg._search_time = -10
    _list_key(dlg, ord("D"))
    assert _cur(dlg) == "Drums"                              # reprend au début
    assert dlg.beeps == [] and dlg.get_selected() == []


def test_same_letter_repeated_cycles(make):
    dlg = make()
    _at(dlg, "a.wav")
    assert dlg.search("d", now=100.0) and _cur(dlg) == "Delta.wav"
    assert dlg.search("d", now=100.5) and _cur(dlg) == "dz.mid"
    assert dlg.search("d", now=101.0) and _cur(dlg) == "Drums"
    assert dlg.search("d", now=101.2) and _cur(dlg) == "Delta.wav"


def test_letters_within_the_delay_extend_the_start(make):
    dlg = make()
    _at(dlg, "a.wav")
    dlg.search("d", now=100.0)
    assert _cur(dlg) == "Delta.wav"
    assert dlg.search("r", now=100.9) and _cur(dlg) == "Drums"        # « dr »
    dlg.search("d", now=200.0)
    dlg.search("z", now=200.5)
    assert _cur(dlg) == "dz.mid"
    assert dlg.search(".", now=200.8) and _cur(dlg) == "dz.mid"       # « dz. » : reste dessus


def test_extended_start_keeps_the_current_line_if_it_matches(make, tmp_path):
    for name in ("Delta.wav", "dex.wav", "a.wav"):
        (tmp_path / "x" / name).parent.mkdir(exist_ok=True)
        (tmp_path / "x" / name).write_bytes(b"")
    dlg = make(start=str(tmp_path / "x"))
    _at(dlg, "a.wav")
    dlg.search("d", now=1.0)
    assert _cur(dlg) == "Delta.wav"
    assert dlg.search("e", now=1.5) and _cur(dlg) == "Delta.wav"      # « de » : pas dex.wav
    assert dlg.search("x", now=1.8) and _cur(dlg) == "dex.wav"


def test_delay_passed_starts_again(make):
    dlg = make()
    _at(dlg, "a.wav")
    dlg.search("d", now=100.0)
    assert dlg.search("e", now=101.01) and _cur(dlg) == "e.wav"       # pas « de »
    assert dialog_mod.SEARCH_DELAY == 1.0
    dlg.search("d", now=300.0)
    assert dlg.search("e", now=301.0) and _cur(dlg) == "Delta.wav"    # « de » à 1 s pile


def test_not_found_beeps_and_keeps_the_cursor(make):
    dlg = make()
    _at(dlg, "b.wav")
    assert dlg.search("q", now=10.0) is False
    assert dlg.beeps == ["bell"] and _cur(dlg) == "b.wav"
    assert dlg.search("x", now=10.5) is False                # « qx »
    assert dlg.beeps == ["bell"] * 2


def test_search_in_an_empty_folder_beeps(make, tmp_path):
    empty = tmp_path / "vide"
    empty.mkdir()
    dlg = make(start=str(empty))
    assert dlg.search("a", now=1.0) is False and dlg.beeps == ["bell"]


def test_shift_digit_searches_plain_5_is_tempo(make):
    dlg = make()
    _at(dlg, "Drums")
    assert not _list_key(dlg, ord("1"), shift=True)
    assert _cur(dlg) == "1 kick.wav"
    _calls(dlg)
    _list_key(dlg, ord("5"))                                 # « ( » en AZERTY : tempo (bip, rien de chargé)
    assert _cur(dlg) == "1 kick.wav" and dlg.beeps == ["bell"] and _calls(dlg) == []
    assert _list_key(dlg, ord("1"))                          # chiffre seul : laissé


def test_ctrl_or_alt_letter_is_not_a_search(make):
    dlg = make()
    _at(dlg, "Drums")
    assert _list_key(dlg, ord("D"), alt=True)
    assert _list_key(dlg, ord("D"), ctrl=True)
    assert _cur(dlg) == "Drums" and dlg.beeps == []


@pytest.mark.parametrize("name", ["autoplay", "loop", "volume", "sort", "filter", "status"])
def test_letters_in_other_fields_left(make, name):
    dlg = make()
    field = {"autoplay": dlg._autoplay, "loop": dlg._loop, "volume": dlg._volume,
             "sort": dlg._sort, "filter": dlg._filter, "status": dlg._status}[name]
    _at(dlg, "Drums")
    assert _field_key(field, ord("D")) and _field_key(field, ord("D"), shift=True)
    assert _cur(dlg) == "Drums"


def test_search_forgets_the_anchor_and_schedules_autoplay(make):
    dlg = make(autoplay=True)
    _at(dlg, "a.wav")
    _down(dlg)
    _list_key(dlg, ord("E"))
    assert dlg._anchor is None and _cur(dlg) == "e.wav"
    assert dlg._autoplay_call is not None and dlg._autoplay_call.IsRunning()


def test_search_uses_the_monotonic_clock(make, monkeypatch):
    dlg = make()
    _at(dlg, "a.wav")
    clock = [50.0]
    monkeypatch.setattr(dialog_mod.time, "monotonic", lambda: clock[0])
    _list_key(dlg, ord("D"))
    clock[0] = 50.4
    _list_key(dlg, ord("R"))
    assert _cur(dlg) == "Drums" and dlg._search_time == 50.4


# ----------------------------------------------------------------------
# Dialogue affiché (gui)
# ----------------------------------------------------------------------

GDK_KEY_PRESS, SHIFT = 8, 1
K_DOWN, K_D, K_SPACE = 0xff54, 0x64, 0x20


def _flush(n=10):
    for _ in range(n):
        wx.Yield()


@pytest.fixture
def shown(make):
    from mediabrowser.gtk_cursor import _tree_view
    if "__WXGTK__" not in wx.PlatformInfo:
        pytest.skip("GTK seulement")
    dlg = make()
    dlg.Show()
    dlg._list.SetFocus()
    _flush()
    tree = _tree_view(dlg._list)
    if tree is None:
        pytest.skip("GtkTreeView introuvable")
    dlg.tree = tree
    return dlg


@pytest.mark.gui
def test_real_shift_down_and_letter(shown):
    from gtk_keys import send_real_key
    from ui.gtk_listbox import cursor_row
    dlg = shown
    _at(dlg, "a.wav")
    send_real_key(dlg.tree, GDK_KEY_PRESS, K_DOWN, SHIFT)
    _flush()
    send_real_key(dlg.tree, GDK_KEY_PRESS, K_DOWN, SHIFT)
    _flush()
    assert _sel(dlg) == ["a.wav", "b.wav"] and cursor_row(dlg._list) == _row(dlg, "b.wav")
    send_real_key(dlg.tree, GDK_KEY_PRESS, K_D, 0)
    _flush()
    assert _cur(dlg) == "Delta.wav" and cursor_row(dlg._list) == _row(dlg, "Delta.wav")


@pytest.mark.gui
def test_real_space_on_a_choice(shown):
    import ctypes
    from gtk_keys import send_real_key
    dlg = shown
    _at(dlg, "b.wav")
    dlg._sort.SetFocus()
    _flush()
    _calls(dlg)
    send_real_key(ctypes.c_void_p(int(dlg._sort.GetGtkWidget())), GDK_KEY_PRESS, K_SPACE, 0)
    _flush()
    assert _calls(dlg) == [("load", "b.wav"), ("play",)]
