#python3
"""
    File: tests/test_mediabrowser_name.py
    Champ « Nom du fichier » et touches hors d'un media du navigateur de
    medias (Phase 9 étape 23g1, tests de 23f1 et 23f2 ; docs/DESIGN.md §
    Phase 9 étape 23a1 W8, Avancement 23f1, Avenant 23f2) :
    - go_to_name : texte vide, « .. » (et à la racine), chemins (relatif,
      absolu, « ~ », vers un fichier, absent, illisible), nom exact d'un
      dossier (sans casse, avant un début de nom), nom exact d'un fichier,
      début de nom (depuis le haut), motifs * ? [ (sans casse, dossiers
      compris, sélection remplacée, annonce au singulier et au pluriel,
      rien), rien trouvé (texte gardé), champ vidé seulement à l'ouverture
      d'un dossier, focus rendu à la liste, curseur sans validation,
      ancre oubliée, Lecture automatique ; Entrée par EVT_TEXT_ENTER ;
    - crochet du champ : touches laissées au texte, F5 et Ctrl de
      pré-écoute pris, modificateurs en plus laissés ; disposition ;
    - avenant 23f2 : Espace et Ctrl+P sur un dossier, un autre fichier ou
      la ligne d'état agissent sur le media chargé qui joue ou est en
      pause ; à l'arrêt, rien de chargé, media déchargé : bip ;
      Ctrl+Espace : bip ; depuis les champs ; Lecture automatique ensuite ;
    - dialogue affiché (gui) : vraies touches GTK dans le champ (lettres,
      Entrée qui ne ferme pas le dialogue).
    Date: Fri, 18/12/2026
    Author: Coolbrother
"""
import os

import pytest
import wx

from mediabrowser.dialog import MediaBrowserDialog
from mediapreview.core import PAUSED, PLAYING, STOPPED
from test_mediabrowser_preview import FakePreviewer


@pytest.fixture
def media(tmp_path):
    """Drums/ (kick.wav, Deep/), Delta/, a.wav, ab.wav, b.MID, voix 1.wav,
    voix 2.wav, notes.txt."""
    root = tmp_path / "root"
    (root / "Drums" / "Deep").mkdir(parents=True)
    (root / "Drums" / "kick.wav").write_bytes(b"")
    (root / "Delta").mkdir()
    for name in ("a.wav", "ab.wav", "b.MID", "voix 1.wav", "voix 2.wav", "notes.txt"):
        (root / name).write_bytes(b"")
    return str(root)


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
        dlg.focused = []
        dlg._list.SetFocus = lambda: dlg.focused.append("list")
        made.append(dlg)
        return dlg

    yield make_dialog
    for dlg in made:
        dlg.Destroy()


NAMES = ["Delta", "Drums", "a.wav", "ab.wav", "b.MID", "voix 1.wav", "voix 2.wav"]


def _row(dlg, name):
    return next(i for i, e in enumerate(dlg._entries) if e.name == name)


def _at(dlg, name):
    dlg._list.SetSelection(_row(dlg, name))


def _cur(dlg):
    return dlg._entries[dlg._list.GetSelection()].name


def _sel(dlg):
    return [os.path.basename(p) for p in dlg.get_selected()]


def _calls(dlg):
    calls, dlg.p.calls[:] = list(dlg.p.calls), []
    return calls


def _event(code, shift=False, ctrl=False, alt=False):
    evt = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    evt.SetKeyCode(code)
    evt.SetUnicodeKey(code)
    evt.SetShiftDown(shift)
    evt.SetControlDown(ctrl)
    evt.SetAltDown(alt)
    evt.Skip(False)
    return evt


def _field_key(field, code, **kw):
    evt = _event(code, **kw)
    evt.SetEventObject(field)
    field.GetEventHandler().ProcessEvent(evt)
    return evt.GetSkipped()


def _list_key(dlg, code, **kw):
    evt = _event(code, **kw)
    dlg._on_list_key(evt)
    return evt.GetSkipped()


def test_names_order(make):
    assert [e.name for e in make()._entries] == NAMES


# ----------------------------------------------------------------------
# Disposition
# ----------------------------------------------------------------------

def test_name_field_after_the_list(make):
    dlg = make()
    kids = list(dlg.GetChildren())
    i = kids.index(dlg._name)
    assert kids[i - 1].GetLabel() == "&Nom du fichier :" and kids[i - 2] is dlg._list
    assert dlg._name.HasFlag(wx.TE_PROCESS_ENTER) and dlg._name.GetValue() == ""
    items = [it.GetWindow() or it.GetSizer() for it in dlg.GetSizer().GetChildren()]
    row = items[items.index(dlg._list) + 1]
    assert isinstance(row, wx.Sizer) and row.GetItem(dlg._name) is not None


# ----------------------------------------------------------------------
# go_to_name : dossiers et chemins
# ----------------------------------------------------------------------

def test_empty_text_beeps(make):
    dlg = make()
    for text in ("", "   "):
        assert dlg.go_to_name(text) is False
    assert dlg.beeps == ["bell"] * 2 and dlg.said == [] and dlg.focused == []


def test_dot_dot_goes_up_and_clears(make, media):
    dlg = make(start=os.path.join(media, "Drums"))
    dlg._name.ChangeValue("..")
    assert dlg.go_to_name(" .. ")
    assert dlg.get_dir() == media and _cur(dlg) == "Drums"
    assert dlg._name.GetValue() == "" and dlg.focused == ["list"]


def test_dot_dot_at_the_root_beeps(make):
    dlg = make(start="/")
    dlg._name.ChangeValue("..")
    assert dlg.go_to_name("..") is False
    assert dlg.beeps == ["bell"] and dlg._name.GetValue() == ".." and dlg.focused == []


def test_folder_by_exact_name_without_case(make, media):
    dlg = make()
    dlg._name.ChangeValue("drums")
    assert dlg.go_to_name("drums")
    assert dlg.get_dir() == os.path.join(media, "Drums")
    assert dlg._name.GetValue() == "" and dlg.focused == ["list"]
    assert dlg.get_mode() is None


def test_exact_folder_wins_over_a_start_of_name(make, media):
    os.makedirs(os.path.join(media, "Delta 2"))
    dlg = make(descending=True)                              # Delta 2 avant Delta
    assert [e.name for e in dlg._entries][:3] == ["Drums", "Delta 2", "Delta"]
    assert dlg.go_to_name("delta")
    assert dlg.get_dir() == os.path.join(media, "Delta")


@pytest.mark.parametrize("text", ["Drums/Deep", "Drums/Deep/", "./Drums/Deep"])
def test_relative_path_to_a_folder(make, media, text):
    dlg = make()
    assert dlg.go_to_name(text)
    assert dlg.get_dir() == os.path.join(media, "Drums", "Deep")
    assert dlg._name.GetValue() == "" and dlg.focused == ["list"]


def test_absolute_path_and_parent_path(make, media, tmp_path):
    dlg = make(start=os.path.join(media, "Drums"))
    assert dlg.go_to_name(str(tmp_path))
    assert dlg.get_dir() == str(tmp_path)
    assert dlg.go_to_name("root/Drums/..")
    assert dlg.get_dir() == media                            # chemin normalisé


def test_tilde_path(make, media, monkeypatch):
    monkeypatch.setenv("HOME", media)
    dlg = make(start=os.path.join(media, "Drums"))
    assert dlg.go_to_name("~")
    assert dlg.get_dir() == media
    assert dlg.go_to_name("~/Delta")
    assert dlg.get_dir() == os.path.join(media, "Delta")


@pytest.mark.parametrize("text", ["Drums/kick.wav", "Drums/absent", "~/rien/du/tout"])
def test_path_not_to_a_folder_is_missing(make, media, text, monkeypatch):
    monkeypatch.setenv("HOME", media)
    dlg = make()
    dlg._name.ChangeValue(text)
    assert dlg.go_to_name(text) is False
    assert dlg.get_dir() == media and dlg.beeps == ["bell"]
    assert dlg.said == [f"Aucun fichier : {text}"] and dlg._name.GetValue() == text


@pytest.mark.skipif(os.geteuid() == 0, reason="root lit tout")
def test_unreadable_folder(make, media):
    locked = os.path.join(media, "Delta")
    os.chmod(locked, 0)
    try:
        dlg = make()
        dlg._name.ChangeValue("Delta")
        assert dlg.go_to_name("Delta") is False              # par son nom : bip d'open_dir
        assert dlg.get_dir() == media and dlg._name.GetValue() == "Delta"
        assert dlg.go_to_name("./Delta") is False             # par un chemin : annoncé
        assert dlg.said == ["Aucun fichier : ./Delta"] and dlg.focused == []
    finally:
        os.chmod(locked, 0o755)


# ----------------------------------------------------------------------
# go_to_name : fichiers
# ----------------------------------------------------------------------

def test_file_by_exact_name_moves_the_cursor_only(make):
    dlg = make()
    dlg._name.ChangeValue("B.mid")
    assert dlg.go_to_name("B.mid")
    assert _cur(dlg) == "b.MID" and dlg.get_mode() is None
    assert dlg._name.GetValue() == "B.mid" and dlg.focused == ["list"]
    assert dlg.get_selected() == [] and dlg.beeps == []


def test_start_of_name_from_the_top(make):
    dlg = make()
    _at(dlg, "voix 2.wav")
    assert dlg.go_to_name("A")
    assert _cur(dlg) == "a.wav"                              # depuis le haut, pas après le curseur
    assert dlg.go_to_name("voix")
    assert _cur(dlg) == "voix 1.wav"
    assert dlg.go_to_name("de")
    assert _cur(dlg) == "Delta" and dlg.get_dir().endswith("root")   # début de nom : pas ouvert


def test_exact_file_name_wins_over_a_start_of_name(make, media):
    open(os.path.join(media, "a.wav.flac"), "wb").close()
    dlg = make(descending=True)                              # a.wav.flac avant a.wav
    assert _row(dlg, "a.wav.flac") < _row(dlg, "a.wav")
    assert dlg.go_to_name("A.WAV") and _cur(dlg) == "a.wav"


def test_missing_name_beeps_and_keeps_the_text(make):
    dlg = make()
    _at(dlg, "ab.wav")
    dlg._name.ChangeValue("zzz")
    assert dlg.go_to_name("zzz") is False
    assert dlg.beeps == ["bell"] and dlg.said == ["Aucun fichier : zzz"]
    assert _cur(dlg) == "ab.wav" and dlg._name.GetValue() == "zzz" and dlg.focused == []


def test_found_file_forgets_the_anchor_and_schedules_autoplay(make):
    dlg = make(autoplay=True)
    _at(dlg, "a.wav")
    dlg.extend_selection(+1)
    assert dlg.go_to_name("voix 2")
    assert dlg._anchor is None
    assert dlg._autoplay_call is not None and dlg._autoplay_call.IsRunning()


def test_text_enter_event(make):
    dlg = make()
    dlg._name.ChangeValue("voix 2")
    evt = wx.CommandEvent(wx.wxEVT_TEXT_ENTER, dlg._name.GetId())
    evt.SetEventObject(dlg._name)
    dlg._name.GetEventHandler().ProcessEvent(evt)
    assert _cur(dlg) == "voix 2.wav"


# ----------------------------------------------------------------------
# go_to_name : motifs
# ----------------------------------------------------------------------

def test_pattern_selects_matching_lines(make):
    dlg = make()
    dlg.toggle(_row(dlg, "b.MID"))                           # remplacée par le motif
    dlg.beeps.clear()
    _at(dlg, "Drums")
    dlg._name.ChangeValue("*.WAV")
    assert dlg.go_to_name("*.WAV")
    assert _sel(dlg) == ["a.wav", "ab.wav", "voix 1.wav", "voix 2.wav"]
    assert _cur(dlg) == "a.wav" and dlg.said == ["4 éléments sélectionnés"]
    assert dlg.beeps == ["select"] and dlg.focused == ["list"]
    assert dlg._list.GetString(_row(dlg, "a.wav")) == "* a.wav"
    assert dlg._list.GetString(_row(dlg, "b.MID")) == "  b.MID"
    assert dlg._name.GetValue() == "*.WAV"


@pytest.mark.parametrize("pattern, names", [
    ("voix ?.wav", ["voix 1.wav", "voix 2.wav"]),
    ("[ab]*", ["a.wav", "ab.wav", "b.MID"]),
    ("d*", ["Delta", "Drums"]),                              # dossiers compris
    ("*.mid", ["b.MID"]),                                    # sans casse
])
def test_pattern_kinds(make, pattern, names):
    dlg = make()
    assert dlg.go_to_name(pattern) and _sel(dlg) == names and _cur(dlg) == names[0]


def test_pattern_singular_announce(make):
    dlg = make()
    assert dlg.go_to_name("*.MID")
    assert dlg.said == ["1 élément sélectionné"]


def test_pattern_without_match(make):
    dlg = make()
    dlg.toggle(_row(dlg, "a.wav"))
    dlg.beeps.clear()
    _at(dlg, "ab.wav")
    assert dlg.go_to_name("*.XYZ") is False
    assert dlg.beeps == ["bell"] and dlg.said == ["Aucun fichier : *.xyz"]
    assert _sel(dlg) == ["a.wav"] and _cur(dlg) == "ab.wav"


def test_pattern_forgets_the_anchor_and_schedules_autoplay(make):
    dlg = make(autoplay=True)
    _at(dlg, "a.wav")
    dlg.extend_selection(+1)
    assert dlg.go_to_name("voix*")
    assert dlg._anchor is None and _sel(dlg) == ["voix 1.wav", "voix 2.wav"]
    assert dlg._autoplay_call is not None and dlg._autoplay_call.IsRunning()


# ----------------------------------------------------------------------
# Crochet du champ
# ----------------------------------------------------------------------

@pytest.mark.parametrize("code, kw", [
    (ord("A"), {}), (ord("A"), {"shift": True}), (wx.WXK_SPACE, {}), (wx.WXK_LEFT, {}),
    (wx.WXK_RIGHT, {"ctrl": True}), (wx.WXK_LEFT, {"ctrl": True}), (wx.WXK_BACK, {}),
    (wx.WXK_DELETE, {}), (wx.WXK_F2, {}), (ord("<"), {}), (ord("("), {}),
    (ord("A"), {"ctrl": True}), (ord("C"), {"ctrl": True}), (ord("V"), {"ctrl": True}),
    (wx.WXK_SPACE, {"shift": True}), (wx.WXK_SPACE, {"ctrl": True, "shift": True}),
    (ord("P"), {"ctrl": True, "alt": True}), (wx.WXK_F5, {"shift": True}),
    (wx.WXK_F5, {"ctrl": True}), (wx.WXK_RETURN, {})])
def test_name_field_keys_left_to_the_text(make, code, kw):
    dlg = make()
    _at(dlg, "a.wav")
    _calls(dlg)
    assert _field_key(dlg._name, code, **kw)
    assert _calls(dlg) == [] and dlg.said == [] and dlg.beeps == []


def test_name_field_keys_taken(make):
    dlg = make()
    _at(dlg, "a.wav")
    _calls(dlg)
    assert not _field_key(dlg._name, wx.WXK_SPACE, ctrl=True)
    assert _calls(dlg) == [("load", "a.wav"), ("start",)]
    assert not _field_key(dlg._name, ord("P"), ctrl=True)
    assert _calls(dlg) == [("toggle_stop",)]
    assert not _field_key(dlg._name, ord("B"), ctrl=True)
    assert not _field_key(dlg._name, ord("L"), ctrl=True)
    assert dlg.get_autoplay() is True and dlg.get_loop() is True
    assert not _field_key(dlg._name, wx.WXK_F5)
    assert dlg.said[-1] == "Liste relue : 7 éléments"


# ----------------------------------------------------------------------
# Avenant 23f2 : Espace et Ctrl+P hors d'un media
# ----------------------------------------------------------------------

def _playing(dlg, name="a.wav"):
    _at(dlg, name)
    _list_key(dlg, wx.WXK_SPACE)
    assert dlg.p.state == PLAYING
    _calls(dlg)


def test_space_on_a_folder_pauses_and_resumes(make):
    dlg = make()
    _playing(dlg)
    _at(dlg, "Drums")
    assert not _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [("toggle",)] and dlg.p.state == PAUSED and dlg._play_mode == PAUSED
    _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [("toggle",)] and dlg.p.state == PLAYING
    assert dlg.beeps == [] and dlg.get_selected() == []


def test_ctrl_p_on_a_folder_stops_then_beeps(make):
    dlg = make()
    _playing(dlg)
    _at(dlg, "Delta")
    assert not _list_key(dlg, ord("P"), ctrl=True)
    assert _calls(dlg) == [("stop",)] and dlg.p.state == STOPPED and dlg._play_mode == STOPPED
    _list_key(dlg, ord("P"), ctrl=True)
    _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [] and dlg.beeps == ["bell"] * 2


def test_ctrl_p_stops_a_paused_media(make):
    dlg = make()
    _playing(dlg)
    _list_key(dlg, wx.WXK_SPACE)                             # pause
    _at(dlg, "Drums")
    _calls(dlg)
    _list_key(dlg, ord("P"), ctrl=True)
    assert _calls(dlg) == [("stop",)] and dlg.p.state == STOPPED


def test_other_file_and_empty_folder(make, media):
    dlg = make()
    dlg.set_filter(len(dlg._filters) - 1)                    # Tous les fichiers
    _playing(dlg)
    _at(dlg, "notes.txt")
    _list_key(dlg, wx.WXK_SPACE)
    assert dlg.p.state == PAUSED
    dlg.open_dir(os.path.join(media, "Drums", "Deep"))       # dossier vide : ligne d'état
    assert dlg.lines() == [MediaBrowserDialog.EMPTY_DIR]
    _list_key(dlg, wx.WXK_SPACE)
    assert dlg.p.state == PLAYING
    _list_key(dlg, ord("P"), ctrl=True)
    assert dlg.p.state == STOPPED and dlg.beeps == []


def test_nothing_loaded_or_unloaded_beeps(make):
    dlg = make()
    _at(dlg, "Drums")
    _list_key(dlg, wx.WXK_SPACE)
    _list_key(dlg, ord("P"), ctrl=True)
    assert dlg.beeps == ["bell"] * 2
    _playing(dlg)
    dlg.p.dropped = True                                     # déchargé par l'hôte
    _at(dlg, "Drums")
    _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [] and dlg.beeps == ["bell"] * 3


def test_ctrl_space_on_a_folder_still_beeps(make):
    dlg = make()
    _playing(dlg)
    _at(dlg, "Drums")
    _list_key(dlg, wx.WXK_SPACE, ctrl=True)
    assert _calls(dlg) == [] and dlg.beeps == ["bell"] and dlg.p.state == PLAYING


def test_media_at_the_cursor_still_takes_space(make):
    dlg = make()
    _playing(dlg, "a.wav")
    _at(dlg, "ab.wav")                                       # autre media : chargé et joué
    _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [("load", "ab.wav"), ("play",)]


def test_from_the_fields(make):
    dlg = make()
    _playing(dlg)
    _at(dlg, "Drums")
    assert not _field_key(dlg._status, wx.WXK_SPACE)
    assert not _field_key(dlg._sort, wx.WXK_SPACE)
    assert _calls(dlg) == [("toggle",), ("toggle",)]
    assert not _field_key(dlg._name, ord("P"), ctrl=True)
    assert not _field_key(dlg._loop, ord("P"), ctrl=True)
    assert _calls(dlg) == [("stop",)] and dlg.beeps == ["bell"]


def test_autoplay_after_a_stop_on_a_folder(make):
    dlg = make(autoplay=True)
    _playing(dlg)
    _at(dlg, "Drums")
    _list_key(dlg, ord("P"), ctrl=True)
    _at(dlg, "ab.wav")
    _calls(dlg)
    assert dlg.autoplay_now() is False and _calls(dlg) == []


# ----------------------------------------------------------------------
# Dialogue affiché (gui)
# ----------------------------------------------------------------------

def _flush(n=15):
    for _ in range(n):
        wx.Yield()


@pytest.mark.gui
def test_real_keys_in_the_name_field(make):
    import ctypes
    from gtk_keys import send_real_key
    if "__WXGTK__" not in wx.PlatformInfo:
        pytest.skip("GTK seulement")
    dlg = make()
    del dlg._list.SetFocus                                   # vrai focus
    dlg.Show()
    try:
        dlg._name.SetFocus()
        _flush()
        widget = ctypes.c_void_p(int(dlg._name.GetGtkWidget()))
        for ch in "vo":
            send_real_key(widget, 8, ord(ch), 0)
            _flush()
        assert dlg._name.GetValue() == "vo"
        send_real_key(widget, 8, 0xff0d, 0)                  # Entrée
        _flush()
        assert _cur(dlg) == "voix 1.wav" and dlg._list.HasFocus()
        assert dlg.get_mode() is None and dlg.IsShown()      # aucun bouton activé
    finally:
        dlg.Hide()                    # caché tout de suite : la destruction attend un temps mort,
        _flush()                      # et une fenêtre restée active volait le focus des tests suivants
