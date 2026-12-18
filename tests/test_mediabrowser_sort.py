#python3
"""
    File: tests/test_mediabrowser_sort.py
    Tri, F5 et réglages gardés du navigateur de medias (Phase 9 étape 23c1,
    tests de 23b1 ; docs/DESIGN.md § Phase 9 étape 23a1 W5-W7, Avancement
    23b1) :
    - listing (sans wx) : sort_entries (Nom, Date, Taille, Extension,
      croissant / décroissant, dossiers en tête, égalités par nom, critère
      inconnu), Entry.size / mtime, list_dir(sort=), taille des dossiers
      seulement par Taille, fichier illisible ; dir_sizes (du, sous-dossiers
      et cachés, liens non suivis, repli Python sans du, du en échec, chemin
      oublié par du), size_text ;
    - MediaBrowserDialog (non affiché) : liste Trier par (8 lignes, donnée,
      inconnue, bornée), set_sort (ordre, sélection et curseur gardés), son
      événement, tailles montrées par Taille seulement ; filtre par son
      libellé ; F5 (reload : fichiers ajoutés / retirés, sélection, curseur
      sur le même nom sinon la même ligne, annonce, dossier disparu), F5 par
      la liste et par les champs, modificateurs laissés ; reannounce
      (programmé au changement de dossier seulement, remplacé, arrêté à la
      destruction, sans focus ou avec moins de deux lignes : rien) ;
      disposition (Trier par avant la liste) ;
    - dialogue affiché (gui) : reannounce sans événement wx, vraie touche
      F5 sur la liste.
    Date: Fri, 18/12/2026
    Author: Coolbrother
"""
import os
import subprocess

import pytest
import wx

from mediabrowser import listing
from mediabrowser.dialog import MediaBrowserDialog, REANNOUNCE_MS

T0 = 1_700_000_000        # dates fixes (secondes)


def _write(path, size=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"x" * size)


def _names(entries):
    return [e.name for e in entries]


def _e(name, kind=listing.AUDIO, size=0, mtime=0.0):
    return listing.Entry(name, "/x/" + name, kind, size, mtime)


# ----------------------------------------------------------------------
# listing : sort_entries
# ----------------------------------------------------------------------

ENTRIES = [
    _e("b.wav", size=300, mtime=T0 + 3),
    _e("prise 10.mid", listing.MIDI, size=100, mtime=T0 + 1),
    _e("prise 2.flac", size=200, mtime=T0 + 2),
    _e("Zeta", listing.DIR, size=50, mtime=T0 + 1),
    _e("alpha", listing.DIR, size=500, mtime=T0 + 2),
]


def test_sorts_constant():
    assert listing.SORTS == (("name", "Nom"), ("size", "Taille"), ("date", "Date"),
                             ("ext", "Extension"))


def test_sort_by_name_dirs_first_and_follow_direction():
    assert _names(listing.sort_entries(ENTRIES)) == [
        "alpha", "Zeta", "b.wav", "prise 2.flac", "prise 10.mid"]
    assert _names(listing.sort_entries(ENTRIES, listing.NAME, True)) == [
        "Zeta", "alpha", "prise 10.mid", "prise 2.flac", "b.wav"]


def test_sort_by_date_dirs_follow():
    assert _names(listing.sort_entries(ENTRIES, listing.DATE)) == [
        "Zeta", "alpha", "prise 10.mid", "prise 2.flac", "b.wav"]
    assert _names(listing.sort_entries(ENTRIES, listing.DATE, True)) == [
        "alpha", "Zeta", "b.wav", "prise 2.flac", "prise 10.mid"]


def test_sort_by_size_dirs_follow():
    assert _names(listing.sort_entries(ENTRIES, listing.SIZE)) == [
        "Zeta", "alpha", "prise 10.mid", "prise 2.flac", "b.wav"]
    assert _names(listing.sort_entries(ENTRIES, listing.SIZE, True)) == [
        "alpha", "Zeta", "b.wav", "prise 2.flac", "prise 10.mid"]


def test_sort_by_extension_dirs_stay_by_name():
    assert _names(listing.sort_entries(ENTRIES, listing.EXT)) == [
        "alpha", "Zeta", "prise 2.flac", "prise 10.mid", "b.wav"]
    assert _names(listing.sort_entries(ENTRIES, listing.EXT, True)) == [
        "alpha", "Zeta", "b.wav", "prise 10.mid", "prise 2.flac"]


def test_ties_by_natural_name_in_the_direction():
    same = [_e("prise 10.wav", size=5, mtime=T0), _e("Prise 2.WAV", size=5, mtime=T0),
            _e("a.wav", size=5, mtime=T0)]
    for sort in (listing.SIZE, listing.DATE, listing.EXT):
        assert _names(listing.sort_entries(same, sort)) == [
            "a.wav", "Prise 2.WAV", "prise 10.wav"], sort
        assert _names(listing.sort_entries(same, sort, True)) == [
            "prise 10.wav", "Prise 2.WAV", "a.wav"], sort


def test_extension_without_case_and_no_extension_first():
    entries = [_e("b.WAV"), _e("a.mid"), _e("README", listing.FILE), _e("c.Flac")]
    assert _names(listing.sort_entries(entries, listing.EXT)) == [
        "README", "c.Flac", "a.mid", "b.WAV"]
    assert listing.extension("X.WaV") == ".wav" and listing.extension("README") == ""


def test_unknown_sort_is_by_name_and_new_list():
    result = listing.sort_entries(ENTRIES, "autre")
    assert _names(result) == _names(listing.sort_entries(ENTRIES))
    assert result is not ENTRIES and _names(ENTRIES)[0] == "b.wav"      # liste donnée intacte


# ----------------------------------------------------------------------
# listing : list_dir, tailles et dates
# ----------------------------------------------------------------------

@pytest.fixture
def sized(tmp_path):
    """small/ (1 Ko), big/ (40 Ko dont un sous-dossier et un caché),
    a.wav (3 Ko), b.mid (1 Ko), c.flac (2 Ko) ; dates : c, a, b."""
    root = str(tmp_path)
    _write(os.path.join(root, "small", "x.wav"), 1024)
    _write(os.path.join(root, "big", "y.wav"), 20 * 1024)
    _write(os.path.join(root, "big", "sub", "z.bin"), 10 * 1024)
    _write(os.path.join(root, "big", ".cache"), 10 * 1024)
    for name, size, t in (("a.wav", 3072, T0 + 2), ("b.mid", 1024, T0 + 3),
                          ("c.flac", 2048, T0 + 1)):
        path = os.path.join(root, name)
        _write(path, size)
        os.utime(path, (t, t))
    os.utime(os.path.join(root, "small"), (T0 + 5, T0 + 5))
    os.utime(os.path.join(root, "big"), (T0 + 4, T0 + 4))
    return root


def test_list_dir_entry_size_and_date(sized):
    entries = {e.name: e for e in listing.list_dir(sized)}
    assert (entries["a.wav"].size, entries["a.wav"].mtime) == (3072, T0 + 2)
    assert entries["big"].mtime == T0 + 4
    assert entries["big"].size == 0 and entries["small"].size == 0      # pas par Taille


def test_entry_defaults():
    e = listing.Entry("a.wav", "/a.wav", listing.AUDIO)
    assert (e.size, e.mtime) == (0, 0.0)


def test_list_dir_sorts(sized):
    assert _names(listing.list_dir(sized)) == ["big", "small", "a.wav", "b.mid", "c.flac"]
    assert _names(listing.list_dir(sized, sort=listing.SIZE)) == [
        "small", "big", "b.mid", "c.flac", "a.wav"]
    assert _names(listing.list_dir(sized, sort=listing.SIZE, descending=True)) == [
        "big", "small", "a.wav", "c.flac", "b.mid"]
    assert _names(listing.list_dir(sized, sort=listing.DATE)) == [
        "big", "small", "c.flac", "a.wav", "b.mid"]
    assert _names(listing.list_dir(sized, sort=listing.EXT, descending=True)) == [
        "big", "small", "a.wav", "b.mid", "c.flac"]


def test_list_dir_folder_sizes_only_by_size(sized, monkeypatch):
    seen = []
    real = listing.dir_sizes
    monkeypatch.setattr(listing, "dir_sizes", lambda paths: seen.append(list(paths)) or real(paths))
    for sort in (listing.NAME, listing.DATE, listing.EXT):
        listing.list_dir(sized, sort=sort)
    assert seen == []
    entries = {e.name: e for e in listing.list_dir(sized, sort=listing.SIZE)}
    assert sorted(os.path.basename(p) for p in seen[0]) == ["big", "small"]
    assert entries["big"].size >= 40 * 1024 and entries["small"].size >= 1024
    assert entries["a.wav"].size == 3072


def test_list_dir_unreadable_file_has_zero_size_and_date(tmp_path):
    os.symlink(str(tmp_path / "absent.wav"), str(tmp_path / "broken.wav"))
    (e,) = listing.list_dir(str(tmp_path))
    assert e.name == "broken.wav" and (e.size, e.mtime) == (0, 0.0)


# --- dir_sizes ----------------------------------------------------------

def test_dir_sizes_by_du_counts_subfolders_and_hidden(sized):
    big, small = os.path.join(sized, "big"), os.path.join(sized, "small")
    sizes = listing.dir_sizes([big, small])
    assert set(sizes) == {big, small}
    assert 40 * 1024 <= sizes[big] < 60 * 1024
    assert 1024 <= sizes[small] < 20 * 1024
    assert listing.dir_sizes([]) == {}


def test_dir_sizes_one_du_call_for_all(sized, monkeypatch):
    calls = []
    real = subprocess.run
    monkeypatch.setattr(listing.subprocess, "run",
                        lambda args, **kw: calls.append(args) or real(args, **kw))
    paths = [os.path.join(sized, "big"), os.path.join(sized, "small")]
    listing.dir_sizes(paths)
    assert len(calls) == 1 and calls[0][1:] == ["-s", "-b", "--", *paths]


def test_dir_sizes_links_not_followed(tmp_path):
    _write(str(tmp_path / "data" / "huge.bin"), 100 * 1024)
    os.makedirs(tmp_path / "d")
    os.symlink(str(tmp_path / "data"), str(tmp_path / "d" / "link"))
    os.symlink(str(tmp_path / "data" / "huge.bin"), str(tmp_path / "d" / "f"))
    d = str(tmp_path / "d")
    assert listing.dir_sizes([d])[d] < 50 * 1024
    assert listing._walk_size(d) == 0


def test_dir_sizes_without_du_walks(sized, monkeypatch):
    monkeypatch.setattr(listing.shutil, "which", lambda name: None)
    big = os.path.join(sized, "big")
    assert listing.dir_sizes([big]) == {big: 40 * 1024}


def test_dir_sizes_du_failing_walks(sized, monkeypatch):
    def boom(*a, **kw):
        raise OSError("du")
    monkeypatch.setattr(listing.subprocess, "run", boom)
    small = os.path.join(sized, "small")
    assert listing.dir_sizes([small]) == {small: 1024}


def test_dir_sizes_path_missing_from_du_output_walks(sized, monkeypatch):
    big, small = os.path.join(sized, "big"), os.path.join(sized, "small")

    class Done:
        stdout = f"999\t{big}\nabc\t{small}\n\n12\t\n"

    monkeypatch.setattr(listing.subprocess, "run", lambda *a, **kw: Done())
    assert listing.dir_sizes([big, small]) == {big: 999, small: 1024}


def test_du_output_with_tab_in_name(tmp_path, monkeypatch):
    odd = str(tmp_path / "a\tb")

    class Done:
        stdout = f"77\t{odd}\n"

    monkeypatch.setattr(listing.subprocess, "run", lambda *a, **kw: Done())
    assert listing.dir_sizes([odd]) == {odd: 77}


@pytest.mark.skipif(os.geteuid() == 0, reason="root lit tout")
def test_walk_size_skips_unreadable(tmp_path):
    _write(str(tmp_path / "d" / "ok.bin"), 10)
    _write(str(tmp_path / "d" / "locked" / "no.bin"), 1000)
    os.chmod(tmp_path / "d" / "locked", 0)
    try:
        assert listing._walk_size(str(tmp_path / "d")) == 10
        assert listing._walk_size(str(tmp_path / "absent")) == 0
    finally:
        os.chmod(tmp_path / "d" / "locked", 0o755)


def test_size_text():
    assert listing.size_text(0) == "0 o"
    assert listing.size_text(1023) == "1023 o"
    assert listing.size_text(1024) == "1,0 Ko"
    assert listing.size_text(1536) == "1,5 Ko"
    assert listing.size_text(99.94 * 1024 ** 2) == "99,9 Mo"
    assert listing.size_text(150 * 1024 ** 2) == "150 Mo"
    assert listing.size_text(5.2 * 1024 ** 3) == "5,2 Go"
    assert listing.size_text(3 * 1024 ** 4) == "3,0 To"
    assert listing.size_text(2048 * 1024 ** 4) == "2048 To"          # pas d'unité au-delà


# ----------------------------------------------------------------------
# Dialogue (non affiché)
# ----------------------------------------------------------------------

class Beeps:
    def __init__(self):
        self.calls = []

    def bell(self):
        self.calls.append("bell")

    def select(self):
        self.calls.append("select")


@pytest.fixture
def make(sized):
    made = []

    def make_dialog(start=None, **kw):
        beeps = Beeps()
        said = []
        dlg = MediaBrowserDialog(None, start=sized if start is None else start,
                                 bell=beeps.bell, select_beep=beeps.select,
                                 announce=said.append, **kw)
        dlg.beeps, dlg.said = beeps.calls, said
        made.append(dlg)
        return dlg

    yield make_dialog
    for dlg in made:
        dlg.Destroy()


def _row(dlg, name):
    return next(i for i, e in enumerate(dlg._entries) if e.name == name)


def _cursor_name(dlg):
    return dlg._entries[dlg._list.GetSelection()].name


def _base(paths):
    return [os.path.basename(p) for p in paths]


SORT_LINES = ["Nom (croissant)", "Nom (décroissant)", "Taille (croissant)",
              "Taille (décroissant)", "Date (croissant)", "Date (décroissant)",
              "Extension (croissant)", "Extension (décroissant)"]


def test_sort_choice_lines_and_default(make):
    dlg = make()
    assert dlg._sort.GetStrings() == SORT_LINES
    assert dlg._sort.GetSelection() == 0 and dlg.get_sort() == ("name", False)


@pytest.mark.parametrize("sort, desc, row", [("size", True, 3), ("date", False, 4),
                                             ("ext", True, 7), ("name", True, 1),
                                             ("autre", False, 0), ("autre", True, 0)])
def test_sort_given(make, sort, desc, row):
    dlg = make(sort=sort, descending=desc)
    assert dlg._sort.GetSelection() == row
    assert dlg.get_sort() == ((sort, desc) if row else ("name", False))


def test_sort_given_lists_in_that_order(make):
    dlg = make(sort="date")
    assert [e.name for e in dlg._entries] == ["big", "small", "c.flac", "a.wav", "b.mid"]


def test_set_sort_reorders_keeping_selection_and_cursor(make):
    dlg = make()
    dlg.toggle(_row(dlg, "c.flac"))
    dlg._list.SetSelection(_row(dlg, "a.wav"))
    assert dlg.set_sort(5)                            # Date (décroissant)
    assert [e.name for e in dlg._entries] == ["small", "big", "b.mid", "a.wav", "c.flac"]
    assert _cursor_name(dlg) == "a.wav"
    assert _base(dlg.get_selected()) == ["c.flac"]
    assert dlg._list.GetStrings()[_row(dlg, "c.flac")] == "* c.flac"
    assert dlg.get_sort() == ("date", True)


def test_set_sort_bounded(make):
    dlg = make()
    dlg.set_sort(99)
    assert dlg._sort.GetSelection() == 7
    dlg.set_sort(-3)
    assert dlg._sort.GetSelection() == 0


def test_sort_choice_event(make):
    dlg = make()
    dlg._sort.SetSelection(2)
    evt = wx.CommandEvent(wx.wxEVT_CHOICE, dlg._sort.GetId())
    evt.SetEventObject(dlg._sort)
    evt.SetInt(2)
    dlg._sort.GetEventHandler().ProcessEvent(evt)
    assert [e.name for e in dlg._entries][:2] == ["small", "big"]


def test_sizes_shown_by_size_only(make):
    dlg = make(sort="size", descending=True)
    lines = dlg.lines()
    assert lines[0].startswith("  big/ (") and lines[0].endswith(" Ko)")
    assert lines[2:] == ["  a.wav (3,0 Ko)", "  c.flac (2,0 Ko)", "  b.mid (1,0 Ko)"]
    dlg.toggle(_row(dlg, "a.wav"))
    assert dlg._list.GetString(_row(dlg, "a.wav")) == "* a.wav (3,0 Ko)"
    dlg.set_sort(0)
    assert dlg.lines() == ["  big/", "  small/", "* a.wav", "  b.mid", "  c.flac"]


# --- filtre par son libellé ------------------------------------------------

def test_filter_label_given(make):
    dlg = make(filter_label="MIDI")
    assert dlg.get_filter_label() == "MIDI" and [e.name for e in dlg._entries][-1] == "b.mid"
    assert len(dlg._entries) == 3


def test_filter_label_wins_over_index(make):
    assert make(filter_label="MIDI", filter_index=0).get_filter_label() == "MIDI"


def test_filter_label_unknown_or_none_uses_index(make):
    assert make(filter_label="Rien", filter_index=1).get_filter() == 1
    assert make(filter_label=None, filter_index=1).get_filter() == 1
    assert make(filter_label="").get_filter() == 0


def test_get_filter_label_follows_the_choice(make):
    dlg = make()
    assert dlg.get_filter_label() == "Medias (Audio, MIDI)"
    dlg.set_filter(len(dlg._filters) - 1)
    assert dlg.get_filter_label() == MediaBrowserDialog.ALL_FILES


# --- F5 -------------------------------------------------------------------

def test_reload_shows_new_and_removed_files(make, sized):
    dlg = make()
    dlg.toggle(_row(dlg, "a.wav"))
    dlg.toggle(_row(dlg, "c.flac"))
    dlg._list.SetSelection(_row(dlg, "b.mid"))
    _write(os.path.join(sized, "0.wav"), 1)
    os.remove(os.path.join(sized, "c.flac"))
    assert dlg.reload()
    assert [e.name for e in dlg._entries] == ["big", "small", "0.wav", "a.wav", "b.mid"]
    assert _base(dlg.get_selected()) == ["a.wav"]
    assert _cursor_name(dlg) == "b.mid"
    assert dlg.said == ["Liste relue : 5 éléments"]


def test_reload_cursor_file_gone_keeps_the_row(make, sized):
    dlg = make()
    dlg._list.SetSelection(_row(dlg, "a.wav"))          # ligne 2
    os.remove(os.path.join(sized, "a.wav"))
    dlg.reload()
    assert dlg._list.GetSelection() == 2 and _cursor_name(dlg) == "b.mid"
    dlg._list.SetSelection(_row(dlg, "c.flac"))         # dernière ligne
    os.remove(os.path.join(sized, "c.flac"))
    dlg.reload()
    assert _cursor_name(dlg) == "b.mid"                 # bornée


def test_reload_singular_and_empty(make, tmp_path):
    d = tmp_path / "one"
    _write(str(d / "a.wav"))
    dlg = make(start=str(d))
    dlg.reload()
    os.remove(d / "a.wav")
    dlg.reload()
    assert dlg.said == ["Liste relue : 1 élément", "Liste relue : 0 élément"]
    assert dlg.lines() == [MediaBrowserDialog.EMPTY_DIR]


def test_reload_folder_gone_beeps(make, tmp_path):
    d = tmp_path / "gone"
    _write(str(d / "a.wav"))
    dlg = make(start=str(d))
    os.remove(d / "a.wav")
    os.rmdir(d)
    assert not dlg.reload()
    assert dlg.beeps == ["bell"] and dlg.said == [] and dlg.lines() == ["  a.wav"]


def _event(code, shift=False, ctrl=False, alt=False):
    evt = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    evt.SetKeyCode(code)
    evt.SetShiftDown(shift)
    evt.SetControlDown(ctrl)
    evt.SetAltDown(alt)
    evt.Skip(False)
    return evt


def _list_key(dlg, code, **kw):
    evt = _event(code, **kw)
    dlg._on_list_key(evt)
    return evt.GetSkipped()


def _field_key(field, code, **kw):
    evt = _event(code, **kw)
    evt.SetEventObject(field)
    field.GetEventHandler().ProcessEvent(evt)
    return evt.GetSkipped()


def test_f5_on_the_list(make):
    dlg = make()
    assert not _list_key(dlg, wx.WXK_F5)
    assert dlg.said == ["Liste relue : 5 éléments"]
    for kw in ({"ctrl": True}, {"shift": True}, {"alt": True}):
        assert _list_key(dlg, wx.WXK_F5, **kw), kw
    assert len(dlg.said) == 1


def test_f5_from_the_fields(make):
    dlg = make(option_label="&Case")
    for field in (dlg._sort, dlg._filter, dlg._option):
        assert not _field_key(field, wx.WXK_F5)
    assert len(dlg.said) == 3
    for kw in ({"ctrl": True}, {"shift": True}, {"alt": True}):
        assert _field_key(dlg._sort, wx.WXK_F5, **kw), kw
    assert len(dlg.said) == 3


# --- reannounce -------------------------------------------------------------

def test_reannounce_scheduled_on_folder_change_only(make):
    dlg = make()
    assert dlg._reannounce_call is None                 # première ouverture
    dlg.reload()
    dlg.set_sort(2)
    dlg.set_filter(1)
    assert dlg._reannounce_call is None
    dlg.activate(_row(dlg, "big"))
    first = dlg._reannounce_call
    assert first is not None and first.IsRunning()
    assert first.GetInterval() == REANNOUNCE_MS == 250
    dlg.go_up()
    assert dlg._reannounce_call is not first and not first.IsRunning()


def test_reannounce_stopped_on_destroy(make):
    dlg = make()
    dlg.activate(_row(dlg, "big"))
    call = dlg._reannounce_call
    dlg._shutdown()
    assert dlg._reannounce_call is None and not call.IsRunning()


def test_reannounce_needs_focus_and_two_rows(make, sized, monkeypatch):
    dlg = make()
    focus = [False]
    monkeypatch.setattr(dlg._list, "HasFocus", lambda: focus[0])
    dlg._list.SetSelection(_row(dlg, "a.wav"))
    assert not dlg.reannounce()                          # pas de focus
    focus[0] = True
    dlg._list.SetSelection(_row(dlg, "c.flac"))
    assert dlg.reannounce() and _cursor_name(dlg) == "c.flac"
    dlg._list.SetSelection(0)
    assert dlg.reannounce() and dlg._list.GetSelection() == 0
    dlg.open_dir(os.path.join(sized, "small"))           # une seule ligne
    assert not dlg.reannounce() and dlg._reannounce_call is None


# --- disposition -----------------------------------------------------------

def test_sort_row_before_the_list(make):
    dlg = make()
    kids = list(dlg.GetChildren())
    i = kids.index(dlg._sort)
    assert kids[i - 1].GetLabel() == "T&rier par :" and kids[i + 1] is dlg._list
    items = [it.GetWindow() or it.GetSizer() for it in dlg.GetSizer().GetChildren()]
    row = items[items.index(dlg._list) - 1]
    assert isinstance(row, wx.Sizer) and row.GetItem(dlg._sort) is not None
    assert items[0] is dlg._dir_text


# ----------------------------------------------------------------------
# Dialogue affiché (gui)
# ----------------------------------------------------------------------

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
def test_real_reannounce_without_wx_event(shown):
    from ui.gtk_listbox import cursor_row
    dlg = shown
    events = []
    dlg._list.Bind(wx.EVT_LISTBOX, lambda e: events.append(e.GetSelection()))
    dlg._list.SetFocus()
    _flush()
    dlg._list.SetSelection(_row(dlg, "a.wav"))
    assert dlg.reannounce()
    _flush()
    assert cursor_row(dlg._list) == _row(dlg, "a.wav") and events == []


@pytest.mark.gui
def test_real_f5_key(shown, sized):
    from gtk_keys import send_real_key
    dlg = shown
    _write(os.path.join(sized, "0.wav"), 1)
    send_real_key(dlg.tree, 8, 0xffc2, 0)                 # GDK_KEY_PRESS, F5
    _flush()
    assert dlg.said == ["Liste relue : 6 éléments"] and _row(dlg, "0.wav") == 2
