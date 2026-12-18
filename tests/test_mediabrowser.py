#python3
"""
    File: tests/test_mediabrowser.py
    Paquet autonome mediabrowser (Phase 9 étape 21c1, tests de 21b1 ;
    docs/DESIGN.md § Phase 9 étape 21a1 M2, M3, M12, Avancement 21b1) :
    - autonomie (aucun import de l'appli ; listing sans wx) ; exports ;
    - listing : tri naturel sans casse, type par extension, dossiers puis
      medias, cachés écartés, Tous les fichiers (FILE), lien vers un
      dossier, dossier illisible, is_empty, parent_dir, start_dir ;
    - MediaBrowserDialog (non affiché) : lignes, titre, dossier courant,
      « Dossier vide » / « Aucun fichier de ce type », Type de fichiers,
      sélection (Shift+Espace, Ctrl+A, Ctrl+Shift+A, dossiers compris,
      bips), medias rendus (sélection, sinon curseur), Entrée (dossier,
      media, autre fichier, ligne d'état), bouton d'action, Retour arrière,
      racine, dossier illisible, case, clavier de la liste (modificateurs,
      touches laissées à GTK), double clic et bouton par leurs événements ;
    - dialogue affiché (gui, Xvfb) : vraies touches GTK sur la liste
      (Entrée → EVT_LISTBOX_DCLICK, Shift+Espace, Retour arrière, Ctrl+A),
      ShowModal fermé par Entrée et par le bouton, curseur GTK ;
    - démonstration (python3 -m mediabrowser) avec un faux dialogue.
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import ast
import os

import pytest
import wx

import mediabrowser
from mediabrowser import listing
from mediabrowser.dialog import MediaBrowserDialog

PKG = os.path.join(os.path.dirname(__file__), "..", "src", "mediabrowser")


# ----------------------------------------------------------------------
# Autonomie
# ----------------------------------------------------------------------

# Lignes du filtre par défaut (Phase 9 étape 21f2 : formats audio après Audio)
MIDI_F, ALL_F = 7, 8

def _imports(name):
    tree = ast.parse(open(os.path.join(PKG, name), encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")[0], 0
        elif isinstance(node, ast.ImportFrom):
            yield (node.module or "").split(".")[0], node.level


def test_package_imports_nothing_from_the_app():
    allowed = {"wx", "ctypes", "os", "re", "sys", "mediabrowser", "",
               "argparse", "json",                    # démonstration de 22f1
               "shutil", "time", "urllib", "send2trash",   # fileops (22h1 ; send2trash facultatif)
               "subprocess",                          # listing : du (essai de 23b1)
               "fnmatch"}                             # Nom du fichier : motifs (23f1)
    for name in sorted(os.listdir(PKG)):
        if name.endswith(".py"):
            for root, level in _imports(name):
                ok = root in allowed or (root == "mediapreview" and name == "__main__.py")
                assert level > 0 or ok, (name, root)  # mediapreview : la démonstration seule (P12)


def test_listing_has_no_wx():
    assert {root for root, _l in _imports("listing.py")} <= {"os", "re", "shutil", "subprocess"}


def test_exports():
    for name in mediabrowser.__all__:
        assert hasattr(mediabrowser, name), name
    assert mediabrowser.MediaBrowserDialog is MediaBrowserDialog


# ----------------------------------------------------------------------
# listing (sans wx)
# ----------------------------------------------------------------------

def _tree(root, files=(), dirs=()):
    for d in dirs:
        os.makedirs(os.path.join(root, d), exist_ok=True)
    for f in files:
        path = os.path.join(root, f)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").close()
    return str(root)


def _names(entries):
    return [(e.name, e.kind) for e in entries]


def test_natural_key_orders_numbers_and_ignores_case():
    names = ["prise 10.wav", "Prise 2.wav", "prise 1.wav", "B.wav", "a.wav"]
    assert sorted(names, key=listing.natural_key) == \
        ["a.wav", "B.wav", "prise 1.wav", "Prise 2.wav", "prise 10.wav"]


def test_kind_of_by_extension_without_case():
    assert listing.kind_of("x.WAV") == listing.AUDIO
    assert listing.kind_of("x.Mid") == listing.MIDI
    assert listing.kind_of("x.mp3") == listing.AUDIO
    assert listing.kind_of("x.txt") is None
    assert listing.kind_of("wav") is None
    assert listing.kind_of("x.foo", {".foo": "bar"}) == "bar"


def test_list_dir_dirs_first_then_media_sorted(tmp_path):
    root = _tree(tmp_path, files=["prise 10.wav", "prise 2.wav", "b.MID", "notes.txt",
                                  "z.flac"], dirs=["Zed", "drums", "kit 2", "kit 10"])
    assert _names(listing.list_dir(root)) == [
        ("drums", "dir"), ("kit 2", "dir"), ("kit 10", "dir"), ("Zed", "dir"),
        ("b.MID", "midi"), ("prise 2.wav", "audio"), ("prise 10.wav", "audio"),
        ("z.flac", "audio")]


def test_list_dir_paths_are_full(tmp_path):
    root = _tree(tmp_path, files=["a.wav"], dirs=["d"])
    entries = listing.list_dir(root)
    assert [e.path for e in entries] == [os.path.join(root, "d"), os.path.join(root, "a.wav")]
    assert entries[0].is_dir and not entries[1].is_dir


def test_list_dir_skips_hidden(tmp_path):
    root = _tree(tmp_path, files=[".x.wav", "a.wav", ".cache/b.wav"], dirs=[".git"])
    assert _names(listing.list_dir(root)) == [("a.wav", "audio")]
    assert _names(listing.list_dir(root, all_files=True)) == [("a.wav", "audio")]


def test_list_dir_all_files_mixed_in_the_sort(tmp_path):
    root = _tree(tmp_path, files=["b.txt", "a.wav", "c.mid", "README"], dirs=["d"])
    assert _names(listing.list_dir(root, all_files=True)) == [
        ("d", "dir"), ("a.wav", "audio"), ("b.txt", "file"), ("c.mid", "midi"),
        ("README", "file")]


def test_list_dir_with_given_kinds(tmp_path):
    root = _tree(tmp_path, files=["a.wav", "b.mid"])
    assert _names(listing.list_dir(root, {".mid": "midi"})) == [("b.mid", "midi")]
    assert _names(listing.list_dir(root, {})) == []


def test_list_dir_follows_a_link_to_a_folder(tmp_path):
    root = _tree(tmp_path, dirs=["real"])
    os.symlink(os.path.join(root, "real"), os.path.join(root, "link"))
    assert _names(listing.list_dir(root)) == [("link", "dir"), ("real", "dir")]


def test_list_dir_missing_raises(tmp_path):
    with pytest.raises(OSError):
        listing.list_dir(str(tmp_path / "absent"))


def test_is_empty(tmp_path):
    root = _tree(tmp_path, files=[".hidden"])
    assert listing.is_empty(root)
    _tree(tmp_path, files=["notes.txt"])
    assert not listing.is_empty(root)
    os.makedirs(tmp_path / "sub")
    assert listing.is_empty(str(tmp_path / "sub"))
    with pytest.raises(OSError):
        listing.is_empty(str(tmp_path / "absent"))


def test_parent_dir(tmp_path):
    assert listing.parent_dir(str(tmp_path / "a")) == str(tmp_path)
    assert listing.parent_dir(str(tmp_path) + os.sep) == os.path.dirname(str(tmp_path))
    assert listing.parent_dir("/") is None


def test_start_dir(tmp_path):
    home = os.path.expanduser("~")
    assert listing.start_dir([None, "", str(tmp_path / "absent"), str(tmp_path)]) == str(tmp_path)
    assert listing.start_dir([str(tmp_path / "absent")]) == home
    assert listing.start_dir() == home


# ----------------------------------------------------------------------
# Dialogue (non affiché)
# ----------------------------------------------------------------------

@pytest.fixture
def media(tmp_path):
    return _tree(tmp_path, files=["prise 10.wav", "prise 2.wav", "b.MID", "notes.txt",
                                  "Drums/kick.flac", "Docs/a.txt"], dirs=["Vide"])


class Beeps:
    def __init__(self):
        self.calls = []

    def bell(self):
        self.calls.append("bell")

    def select(self):
        self.calls.append("select")


@pytest.fixture
def make(media):
    made = []

    def make_dialog(start=None, **kw):
        beeps = Beeps()
        dlg = MediaBrowserDialog(None, start=media if start is None else start,
                                 bell=beeps.bell, select_beep=beeps.select, **kw)
        dlg.beeps = beeps.calls
        made.append(dlg)
        return dlg

    yield make_dialog
    for dlg in made:
        dlg.Destroy()


ROOT_LINES = ["  Docs/", "  Drums/", "  Vide/",
              "  b.MID", "  prise 2.wav", "  prise 10.wav"]


def _row(dlg, name):
    return next(i for i, e in enumerate(dlg._entries) if e.name == name)


def _base(paths):
    return [os.path.basename(p) for p in paths]


def test_dialog_opens_the_start_folder(make, media):
    dlg = make(title="Insérer un media")
    assert dlg.lines() == ROOT_LINES
    assert dlg._list.GetStrings() == ROOT_LINES
    assert dlg.get_dir() == media
    assert dlg.GetTitle() == f"Insérer un media — {os.path.basename(media)}"
    assert dlg._dir_text.GetLabel() == f"Dossier courant : {media}"
    assert dlg._list.GetSelection() == 0
    assert dlg.get_mode() is None and dlg.get_paths() == [] and dlg.get_entries() == []


def test_dialog_missing_start_opens_home(make, tmp_path):
    dlg = make(start=str(tmp_path / "absent"))
    assert dlg.get_dir() == os.path.expanduser("~")


def test_dialog_default_beeps_are_wx_bell(media):
    dlg = MediaBrowserDialog(None, start=media)
    try:
        assert dlg._bell is wx.Bell and dlg._select_beep is wx.Bell
    finally:
        dlg.Destroy()


def test_empty_folder_and_no_match_lines(make, media):
    dlg = make()
    dlg.activate(_row(dlg, "Vide"))
    assert dlg.lines() == ["Dossier vide"] and dlg._list.GetStrings() == ["Dossier vide"]
    dlg.go_up()
    dlg.activate(_row(dlg, "Docs"))
    assert dlg.lines() == ["Aucun fichier de ce type"]
    dlg.set_filter(ALL_F)                                   # Tous les fichiers
    assert dlg.lines() == ["  a.txt"]


def test_filters_listed(make):
    dlg = make()
    assert dlg._filter.GetStrings() == ["Medias (Audio, MIDI)", "Audio",
                                        "AIFF (*.aif, *.aiff, *.aifc)", "FLAC (*.flac)",
                                        "MP3 (*.mp3)", "OGG (*.ogg, *.oga)",
                                        "WAV (*.wav, *.wave, *.w64, *.rf64)", "MIDI",
                                        "Tous les fichiers (*.*)"]
    assert dlg.get_filter() == 0


def test_filters_with_one_kind_and_unknown_kind(make):
    dlg = make(kinds={".wav": "audio"})
    assert dlg._filter.GetStrings() == ["Medias (Audio)", "Tous les fichiers (*.*)"]
    dlg2 = make(kinds={".wav": "audio", ".sfz": "sfz"})
    assert dlg2._filter.GetStrings() == ["Medias (Audio, sfz)", "Audio", "sfz",
                                         "Tous les fichiers (*.*)"]


# Formats audio du filtre (Phase 9 étape 21f2)

def test_audio_formats_constant_alphabetical_and_known():
    labels = [label for label, _e in listing.AUDIO_FORMATS]
    assert labels == sorted(labels) == ["AIFF", "FLAC", "MP3", "OGG", "WAV"]
    for _label, exts in listing.AUDIO_FORMATS:
        assert all(e in listing.AUDIO_EXTENSIONS for e in exts)
    assert ".au" in listing.AUDIO_EXTENSIONS and ".caf" in listing.AUDIO_EXTENSIONS
    assert not any(e in (".au", ".caf") for _l, ex in listing.AUDIO_FORMATS for e in ex)


def test_without_removes_extensions_and_empty_formats():
    kinds, formats = listing.without(listing.DEFAULT_KINDS, listing.AUDIO_FORMATS, (".MP3",))
    assert ".mp3" not in kinds and ".wav" in kinds and ".mid" in kinds
    assert [label for label, _e in formats] == ["AIFF", "FLAC", "OGG", "WAV"]
    assert ".mp3" in listing.DEFAULT_KINDS                       # rien changé en place
    kinds, formats = listing.without({".wav": "audio"}, (("WAV", (".wav", ".wave")),), [".wave"])
    assert kinds == {".wav": "audio"} and formats == (("WAV", (".wav",)),)


def test_formats_given_are_sorted_and_only_known_extensions(make):
    dlg = make(kinds={".wav": "audio", ".mp3": "audio", ".mid": "midi"},
               formats=(("WAV", (".wav", ".wave")), ("MP3", (".mp3",)), ("Opus", (".opus",))))
    assert dlg._filter.GetStrings() == ["Medias (Audio, MIDI)", "Audio", "MP3 (*.mp3)",
                                        "WAV (*.wav)", "MIDI", "Tous les fichiers (*.*)"]


def test_format_covering_its_whole_type_not_repeated(make):
    dlg = make(kinds={".wav": "audio", ".mid": "midi"}, formats=(("WAV", (".wav",)),))
    assert dlg._filter.GetStrings() == ["Medias (Audio, MIDI)", "Audio", "MIDI",
                                        "Tous les fichiers (*.*)"]
    dlg2 = make(formats=())
    assert dlg2._filter.GetStrings() == ["Medias (Audio, MIDI)", "Audio", "MIDI",
                                         "Tous les fichiers (*.*)"]


def test_format_filter_shows_only_its_files(make, tmp_path):
    folder = tmp_path / "formats"
    folder.mkdir()
    for name in ("a.mp3", "b.MP3", "c.wav", "d.flac", "e.mid"):
        (folder / name).write_bytes(b"")
    dlg = make(start=str(folder))
    labels = dlg._filter.GetStrings()
    dlg.set_filter(labels.index("MP3 (*.mp3)"))
    assert dlg.lines() == ["  a.mp3", "  b.MP3"]
    dlg.set_filter(labels.index("FLAC (*.flac)"))
    assert dlg.lines() == ["  d.flac"]
    dlg.set_filter(labels.index("Audio"))
    assert dlg.lines() == ["  a.mp3", "  b.MP3", "  c.wav", "  d.flac"]


def test_filter_index_given_and_bounded(make):
    assert make(filter_index=MIDI_F).lines() == ROOT_LINES[:3] + ["  b.MID"]
    assert make(filter_index=99).get_filter() == ALL_F
    assert make(filter_index=-4).get_filter() == 0


def test_set_filter_lists_each_type(make):
    dlg = make()
    dlg.set_filter(1)
    assert dlg.lines() == ROOT_LINES[:3] + ["  prise 2.wav", "  prise 10.wav"]
    assert dlg._filter.GetSelection() == 1
    dlg.set_filter(MIDI_F)
    assert dlg.lines() == ROOT_LINES[:3] + ["  b.MID"]
    dlg.set_filter(ALL_F)
    assert dlg.lines() == ROOT_LINES[:4] + ["  notes.txt", "  prise 2.wav", "  prise 10.wav"]
    assert dlg.get_filter() == ALL_F


def test_set_filter_keeps_selection_and_cursor_on_shown_rows(make):
    dlg = make()
    dlg.toggle(_row(dlg, "Drums"))
    dlg.toggle(_row(dlg, "b.MID"))
    dlg.toggle(_row(dlg, "prise 2.wav"))
    dlg._list.SetSelection(_row(dlg, "b.MID"))
    dlg.set_filter(MIDI_F)                                   # MIDI : prise 2.wav cachée
    assert _base(dlg.get_selected()) == ["Drums", "b.MID"]
    assert dlg._entries[dlg._list.GetSelection()].name == "b.MID"
    assert dlg.lines() == ["  Docs/", "* Drums/", "  Vide/", "* b.MID"]
    dlg.set_filter(0)                                   # prise 2.wav revient, non sélectionnée
    assert _base(dlg.get_selected()) == ["Drums", "b.MID"]


def test_set_filter_cursor_hidden_goes_to_first_row(make):
    dlg = make()
    dlg._list.SetSelection(_row(dlg, "prise 2.wav"))
    dlg.set_filter(MIDI_F)
    assert dlg._list.GetSelection() == 0


# --- sélection --------------------------------------------------------

def test_toggle_media_and_folder(make):
    dlg = make()
    assert dlg.toggle(_row(dlg, "prise 2.wav"))
    assert dlg.toggle(_row(dlg, "Docs"))
    assert dlg.lines()[0] == "* Docs/" and dlg.lines()[4] == "* prise 2.wav"
    assert dlg._list.GetString(0) == "* Docs/"
    assert _base(dlg.get_selected()) == ["Docs", "prise 2.wav"]
    assert dlg.beeps == ["select", "select"]
    assert dlg.toggle(_row(dlg, "Docs"))                # retiré : pas de bip
    assert dlg.lines()[0] == "  Docs/"
    assert dlg.beeps == ["select", "select"]
    assert _base(dlg.get_selected()) == ["prise 2.wav"]


def test_toggle_keeps_the_cursor(make):
    dlg = make()
    dlg._list.SetSelection(0)
    dlg.toggle(4)
    assert dlg._list.GetSelection() == 4


def test_toggle_on_status_line_beeps(make):
    dlg = make()
    dlg.activate(_row(dlg, "Vide"))
    assert not dlg.toggle(0) and not dlg.toggle(-1) and not dlg.toggle(7)
    assert dlg.beeps == ["bell"] * 3 and dlg.get_selected() == []


def test_select_all_and_clear(make):
    dlg = make()
    dlg._list.SetSelection(3)
    assert dlg.select_all()
    assert dlg.lines() == ["* " + line[2:] for line in ROOT_LINES]
    assert dlg._list.GetStrings() == dlg.lines()
    assert len(dlg.get_selected()) == 6 and dlg.beeps == ["select"]
    assert dlg._list.GetSelection() == 3
    assert dlg.clear_selection()
    assert dlg.lines() == ROOT_LINES and dlg._list.GetStrings() == ROOT_LINES
    assert dlg.get_selected() == [] and dlg._list.GetSelection() == 3


def test_select_all_on_empty_folder_beeps(make):
    dlg = make()
    dlg.activate(_row(dlg, "Vide"))
    assert not dlg.select_all() and dlg.beeps == ["bell"]
    assert dlg.lines() == ["Dossier vide"]


def test_changing_folder_clears_the_selection(make):
    dlg = make()
    dlg.select_all()
    dlg.activate(_row(dlg, "Drums"))
    assert dlg.get_selected() == [] and dlg.lines() == ["  kick.flac"]
    dlg.select_all()
    dlg.go_up()
    assert dlg.get_selected() == []


def test_selection_left_behind_does_not_come_back(make):
    dlg = make()
    dlg.toggle(_row(dlg, "b.MID"))
    dlg.activate(_row(dlg, "Drums"))
    dlg.go_up()                                         # retour : rien de sélectionné
    assert dlg.get_selected() == [] and dlg.lines() == ROOT_LINES
    assert dlg.activate(_row(dlg, "prise 2.wav"))
    assert _base(dlg.get_paths()) == ["prise 2.wav"]


# --- medias rendus, Entrée, bouton --------------------------------------

def test_enter_on_media_without_selection(make):
    dlg = make()
    assert dlg.activate(_row(dlg, "prise 10.wav"))
    assert dlg.get_mode() == MediaBrowserDialog.ENTER
    assert _base(dlg.get_paths()) == ["prise 10.wav"]
    assert [(e.name, e.kind) for e in dlg.get_entries()] == [("prise 10.wav", "audio")]


def test_enter_returns_selected_media_in_list_order_only(make):
    dlg = make()
    dlg.toggle(_row(dlg, "prise 10.wav"))
    dlg.toggle(_row(dlg, "Drums"))
    dlg.toggle(_row(dlg, "b.MID"))
    assert dlg.activate(_row(dlg, "prise 2.wav"))       # curseur hors sélection
    assert _base(dlg.get_paths()) == ["b.MID", "prise 10.wav"]


def test_selection_of_folders_only_uses_the_cursor_media(make):
    dlg = make()
    dlg.toggle(_row(dlg, "Docs"))
    assert dlg.activate(_row(dlg, "b.MID"))
    assert _base(dlg.get_paths()) == ["b.MID"]


def test_enter_on_folder_opens_it_even_selected(make, media):
    dlg = make()
    dlg.toggle(_row(dlg, "prise 2.wav"))
    dlg.toggle(_row(dlg, "Drums"))
    assert dlg.activate(_row(dlg, "Drums"))
    assert dlg.get_dir() == os.path.join(media, "Drums") and dlg.get_mode() is None


def test_enter_on_other_file_or_status_line_beeps(make):
    dlg = make(filter_index=ALL_F)
    assert not dlg.activate(_row(dlg, "notes.txt"))
    assert not dlg.activate(-1) and not dlg.activate(99)
    assert dlg.beeps == ["bell"] * 3 and dlg.get_mode() is None
    dlg.activate(_row(dlg, "Vide"))
    assert not dlg.activate(0) and dlg.get_mode() is None


def test_enter_on_other_file_with_media_selected(make):
    dlg = make(filter_index=ALL_F)
    dlg.toggle(_row(dlg, "notes.txt"))
    dlg.toggle(_row(dlg, "b.MID"))
    assert dlg.activate(_row(dlg, "notes.txt"))
    assert _base(dlg.get_paths()) == ["b.MID"]


def test_action_button(make):
    dlg = make()
    dlg._list.SetSelection(_row(dlg, "prise 2.wav"))
    assert dlg.do_action()
    assert dlg.get_mode() == MediaBrowserDialog.ACTION
    assert _base(dlg.get_paths()) == ["prise 2.wav"]
    dlg2 = make()
    dlg2.select_all()
    dlg2._list.SetSelection(0)
    assert dlg2.do_action() and _base(dlg2.get_paths()) == ["b.MID", "prise 2.wav",
                                                            "prise 10.wav"]


def test_action_without_media_beeps(make):
    dlg = make()
    dlg._list.SetSelection(0)                           # dossier
    assert not dlg.do_action()
    assert dlg.beeps == ["bell"] and dlg.get_mode() is None


def test_action_label_and_option(make):
    dlg = make()
    assert dlg._action_btn.GetLabel() == "&Insérer" and dlg._option is None
    assert dlg.get_option() is None
    dlg2 = make(action_label=None, option_label="&Un media par piste", option=True)
    assert dlg2._action_btn is None and dlg2._option.GetLabel() == "&Un media par piste"
    assert dlg2.get_option() is True
    dlg2._option.SetValue(False)
    assert dlg2.get_option() is False
    assert make(option_label="x").get_option() is False


# --- dossiers -----------------------------------------------------------

def test_go_up_puts_the_cursor_on_the_folder_left(make, media):
    dlg = make()
    dlg.activate(_row(dlg, "Drums"))
    assert dlg.go_up()
    assert dlg.get_dir() == media and dlg._list.GetSelection() == _row(dlg, "Drums")


def test_go_up_at_root_beeps(make):
    dlg = make(start="/")
    assert not dlg.go_up() and dlg.beeps == ["bell"] and dlg.get_dir() == "/"
    assert dlg.GetTitle() == "Medias — /"


def test_unreadable_folder_keeps_the_current_one(make, media):
    dlg = make()
    assert not dlg.open_dir(os.path.join(media, "absent"))
    assert dlg.beeps == ["bell"] and dlg.get_dir() == media and dlg.lines() == ROOT_LINES


def test_folder_removed_after_opening(make, media):
    dlg = make()
    dlg.toggle(_row(dlg, "b.MID"))
    os.rmdir(os.path.join(media, "Vide"))
    assert not dlg.activate(_row(dlg, "Vide"))
    assert dlg.get_dir() == media and _base(dlg.get_selected()) == ["b.MID"]


@pytest.mark.skipif(os.geteuid() == 0, reason="root lit tout")
def test_first_folder_unreadable(make, tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        dlg = make(start=str(locked))
        assert dlg.beeps == ["bell"] and dlg.get_dir() == str(locked)
        assert dlg.lines() == ["Dossier vide"]
    finally:
        locked.chmod(0o755)


# --- clavier de la liste -------------------------------------------------

def _key(dlg, code, shift=False, ctrl=False, alt=False):
    evt = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    evt.SetKeyCode(code)
    evt.SetShiftDown(shift)
    evt.SetControlDown(ctrl)
    evt.SetAltDown(alt)
    evt.Skip(False)
    dlg._on_list_key(evt)
    return evt.GetSkipped()


def test_keys_shift_space_ctrl_a_backspace(make, media):
    dlg = make()
    dlg._list.SetSelection(_row(dlg, "b.MID"))
    assert not _key(dlg, wx.WXK_SPACE, shift=True)
    assert _base(dlg.get_selected()) == ["b.MID"]
    assert not _key(dlg, ord("A"), ctrl=True)
    assert len(dlg.get_selected()) == 6
    assert not _key(dlg, ord("A"), ctrl=True, shift=True)
    assert dlg.get_selected() == []
    dlg.activate(_row(dlg, "Drums"))
    assert not _key(dlg, wx.WXK_BACK)
    assert dlg.get_dir() == media


def test_other_keys_left_to_gtk(make, media):
    dlg = make()
    dlg._list.SetSelection(_row(dlg, "b.MID"))
    for kw in ({"code": wx.WXK_SPACE, "ctrl": True, "shift": True},
               {"code": wx.WXK_SPACE, "alt": True, "shift": True},
               {"code": ord("A"), "ctrl": True, "alt": True}, {"code": ord("A"), "alt": True},
               {"code": wx.WXK_BACK, "shift": True}, {"code": wx.WXK_BACK, "ctrl": True},
               {"code": wx.WXK_BACK, "alt": True}, {"code": wx.WXK_DOWN},
               {"code": wx.WXK_RETURN}):
        code = kw.pop("code")
        assert _key(dlg, code, **kw), (code, kw)
    assert dlg.get_selected() == [] and dlg.get_dir() == media and dlg.beeps == []


def test_double_click_event_activates(make, media):
    dlg = make()
    dlg._list.SetSelection(_row(dlg, "Drums"))
    evt = wx.CommandEvent(wx.wxEVT_LISTBOX_DCLICK, dlg._list.GetId())
    evt.SetEventObject(dlg._list)
    dlg._list.GetEventHandler().ProcessEvent(evt)
    assert dlg.get_dir() == os.path.join(media, "Drums")


def test_button_event_does_the_action(make):
    dlg = make()
    dlg._list.SetSelection(_row(dlg, "b.MID"))
    evt = wx.CommandEvent(wx.wxEVT_BUTTON, dlg._action_btn.GetId())
    evt.SetEventObject(dlg._action_btn)
    dlg._action_btn.GetEventHandler().ProcessEvent(evt)
    assert dlg.get_mode() == MediaBrowserDialog.ACTION and _base(dlg.get_paths()) == ["b.MID"]


def test_filter_choice_event(make):
    dlg = make()
    dlg._filter.SetSelection(MIDI_F)
    evt = wx.CommandEvent(wx.wxEVT_CHOICE, dlg._filter.GetId())
    evt.SetEventObject(dlg._filter)
    evt.SetInt(MIDI_F)
    dlg._filter.GetEventHandler().ProcessEvent(evt)
    assert dlg.lines() == ROOT_LINES[:3] + ["  b.MID"]


# ----------------------------------------------------------------------
# Dialogue affiché : vraies touches GTK, ShowModal (gui)
# ----------------------------------------------------------------------

GDK_KEY_PRESS, SHIFT, CONTROL = 8, 1, 4
K_RETURN, K_SPACE, K_BACK, K_A = 0xff0d, 0x20, 0xff08, 0x61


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
def test_real_keys_on_the_list(shown, media):
    from gtk_keys import send_real_key
    dlg = shown
    dlg._list.SetSelection(_row(dlg, "b.MID"))
    send_real_key(dlg.tree, GDK_KEY_PRESS, K_SPACE, SHIFT)
    _flush()
    assert _base(dlg.get_selected()) == ["b.MID"]
    send_real_key(dlg.tree, GDK_KEY_PRESS, K_A, CONTROL)
    _flush()
    assert len(dlg.get_selected()) == 6
    send_real_key(dlg.tree, GDK_KEY_PRESS, K_A, CONTROL | SHIFT)
    _flush()
    assert dlg.get_selected() == []
    dlg._list.SetSelection(_row(dlg, "Drums"))
    send_real_key(dlg.tree, GDK_KEY_PRESS, K_RETURN)     # Entrée → EVT_LISTBOX_DCLICK
    _flush()
    assert dlg.get_dir() == os.path.join(media, "Drums")
    send_real_key(dlg.tree, GDK_KEY_PRESS, K_BACK)
    _flush()
    assert dlg.get_dir() == media and dlg._list.GetSelection() == _row(dlg, "Drums")


@pytest.mark.gui
def test_real_cursor_follows(shown):
    from ui.gtk_listbox import cursor_row
    dlg = shown
    dlg.activate(_row(dlg, "Drums"))
    dlg.go_up()
    assert cursor_row(dlg._list) == _row(dlg, "Drums")
    dlg._list.SetSelection(0)
    dlg.toggle(4)
    assert cursor_row(dlg._list) == 4


def _modal(dlg, action):
    """ShowModal borné : action lancée dans la boucle, garde-fou de 10 s."""
    wx.CallAfter(action)
    guard = wx.CallLater(10000, lambda: dlg.IsModal() and dlg.EndModal(-1))
    try:
        return dlg.ShowModal()
    finally:
        guard.Stop()


@pytest.mark.gui
def test_show_modal_closed_by_enter_on_a_media(make):
    from gtk_keys import send_real_key
    from mediabrowser.gtk_cursor import _tree_view
    dlg = make()

    def enter():
        dlg._list.SetSelection(_row(dlg, "prise 2.wav"))
        send_real_key(_tree_view(dlg._list), GDK_KEY_PRESS, K_RETURN)

    assert _modal(dlg, enter) == wx.ID_OK
    assert dlg.get_mode() == MediaBrowserDialog.ENTER and _base(dlg.get_paths()) == ["prise 2.wav"]


@pytest.mark.gui
def test_show_modal_closed_by_the_action(make):
    dlg = make()

    def action():
        dlg.toggle(_row(dlg, "b.MID"))
        dlg.do_action()

    assert _modal(dlg, action) == wx.ID_OK
    assert dlg.get_mode() == MediaBrowserDialog.ACTION and _base(dlg.get_paths()) == ["b.MID"]


@pytest.mark.gui
def test_show_modal_on_a_folder_stays_open(make, media):
    dlg = make()

    def enter_folder_then_cancel():
        dlg.activate(_row(dlg, "Drums"))
        wx.CallAfter(lambda: dlg.EndModal(wx.ID_CANCEL))

    assert _modal(dlg, enter_folder_then_cancel) == wx.ID_CANCEL
    assert dlg.get_dir() == os.path.join(media, "Drums") and dlg.get_mode() is None


# ----------------------------------------------------------------------
# Démonstration (python3 -m mediabrowser)
# ----------------------------------------------------------------------

def test_demo_loop(monkeypatch, capsys, media, tmp_path):
    # démonstration de 22f1 : Ok / Annuler, sans bouton d'action ni case
    import mediabrowser.__main__ as demo
    calls = []

    class FakeApp:
        def __init__(self, redirect):
            calls.append(("app", redirect))

        def Destroy(self):
            calls.append("app destroyed")

    class FakeDialog:
        results = [(wx.ID_OK, "enter", ["/m/a.wav", "/m/b.mid"], False, "MIDI", "/m"),
                   (wx.ID_CANCEL, None, [], True, "Audio", "/n")]

        def __init__(self, parent, start, title, action_label, filter_label, previewer,
                     **kw):
            calls.append((start, filter_label, action_label, previewer))
            self.r = FakeDialog.results.pop(0)

        def ShowModal(self):
            return self.r[0]

        def get_mode(self):
            return self.r[1]

        def get_paths(self):
            return self.r[2]

        def get_option(self):
            return self.r[3]

        def get_filter_label(self):
            return self.r[4]

        def get_sort(self):
            return "size", True

        def get_dir(self):
            return self.r[5]

        def Destroy(self):
            calls.append("destroyed")

    monkeypatch.setattr(demo.wx, "App", FakeApp)
    monkeypatch.setattr(demo, "MediaBrowserDialog", FakeDialog)
    assert demo.main(["prog", media], previewer_factory=lambda *a: (None, None),
                     settings_file=str(tmp_path / "s.json")) == 0
    assert calls == [("app", False), (media, None, None, None), "destroyed",
                     ("/m", "MIDI", None, None), "destroyed", "app destroyed"]
    assert capsys.readouterr().out == "enter\n  /m/a.wav\n  /m/b.mid\n"


def test_demo_without_folder_starts_at_none(monkeypatch):
    import mediabrowser.__main__ as demo
    seen = []

    class FakeDialog:
        def __init__(self, parent, start, **kw):
            seen.append(start)

        def ShowModal(self):
            return wx.ID_CANCEL

        def get_dir(self):
            return None

        get_option = get_filter_label = get_dir

        def get_sort(self):
            return "name", False

        def Destroy(self):
            pass

    monkeypatch.setattr(demo.wx, "App", lambda redirect: type("A", (), {"Destroy": lambda s: None})())
    monkeypatch.setattr(demo, "MediaBrowserDialog", FakeDialog)
    assert demo.main(["prog"], previewer_factory=lambda *a: (None, None)) == 0 and seen == [None]
