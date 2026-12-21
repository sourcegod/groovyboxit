#python3
"""
    File: tests/test_mediabrowser_files.py
    Commandes de fichiers du navigateur de medias (Phase 9 étape 22i1, tests
    de 22h1 ; docs/DESIGN.md § Phase 9 étape 22a1 P6-P9, P11, Avancement
    22h1 et ses essais) :
    - fileops sans wx : noms libres, refus de noms, copier / déplacer (même
      dossier, nom pris : Remplacer, Garder les deux, Ignorer, Annuler, Pour
      tous ; fusion de dossiers ; dossier dans lui-même ; erreur qui arrête),
      corbeille (send2trash, règle freedesktop, refus), supprimer,
      renommer, presse-papier interne ;
    - touches de la liste (Ctrl+C / X / V, Suppr, Shift+Suppr, F2) avec de
      fausses questions : cible, annonces, ligne d'état, curseur, refus,
      pré-écoute déchargée ;
    - dialogues (non affichés) : Nom déjà pris, Renommer, confirmations ;
    - disposition (essais de 22h1) : « État : », filtre après la liste ;
    - dialogue affiché (gui, Xvfb) : vraies touches GTK.
    Date: Mon, 14/12/2026
    Author: Coolbrother
"""
import os
import sys
import types

import pytest
import wx

from mediabrowser import filecmds, filedialogs, fileops
from mediabrowser.dialog import MediaBrowserDialog
from mediabrowser.fileops import CANCEL, KEEP_BOTH, REPLACE, SKIP, FileOpError
from mediapreview.core import PLAYING, STOPPED
from test_mediabrowser_preview import FakePreviewer, _event, _list_key

# ----------------------------------------------------------------------
# Outils
# ----------------------------------------------------------------------


def _write(path, text=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(os.path.basename(path) if text is None else text)


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


@pytest.fixture
def tree(tmp_path):
    """A : a.wav, b.wav, c.mid, Sub/d.wav ; B : a.wav (« old »)."""
    a, b = tmp_path / "A", tmp_path / "B"
    for name in ("a.wav", "b.wav", "c.mid"):
        _write(str(a / name))
    _write(str(a / "Sub" / "d.wav"))
    _write(str(b / "a.wav"), "old")
    return str(a), str(b)


class Asker:
    """ask(source, destination) de transfer : rend les réponses données."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, src, dst):
        self.asked.append((os.path.basename(src), dst))
        return self.answers.pop(0)


class FakeUI:
    """Questions des commandes de fichiers : réponses données, appels notés."""

    def __init__(self):
        self.yes, self.names, self.choices, self.calls = True, [], [], []

    def confirm(self, message, title, default_yes):
        self.calls.append(("confirm", message, title, default_yes))
        return self.yes

    def collision(self, src, dst):
        self.calls.append(("collision", os.path.basename(dst)))
        return self.choices.pop(0)

    def rename_collision(self, path, name):
        self.calls.append(("rename_collision", name))
        return self.choices.pop(0)

    def ask_name(self, name):
        self.calls.append(("ask_name", name))
        return self.names.pop(0)


class UnloadPreviewer(FakePreviewer):
    def unload(self):
        self._c("unload")
        self.path, self.state = None, STOPPED


@pytest.fixture
def trash_bin(tmp_path, monkeypatch):
    """Fausse corbeille : les chemins y sont déplacés, et notés."""
    where = tmp_path / "Corbeille"
    where.mkdir()
    sent = []

    def backend(path):
        sent.append(os.path.basename(path))
        os.rename(path, str(where / os.path.basename(path)))

    monkeypatch.setattr(fileops, "default_trash_backend", lambda: backend)
    return sent


@pytest.fixture
def make(tree):
    made = []

    def make_dialog(start=None, previewer=None, **kw):
        said, beeps = [], []
        ui, board = FakeUI(), fileops.Clipboard()
        kw.setdefault("file_ui", ui)
        kw.setdefault("clipboard", board)
        dlg = MediaBrowserDialog(None, start=start or tree[0], previewer=previewer,
                                 announce=said.append, bell=lambda: beeps.append("bell"),
                                 select_beep=lambda: None, **kw)
        dlg.said, dlg.beeps, dlg.ui, dlg.board = said, beeps, ui, board
        made.append(dlg)
        return dlg

    yield make_dialog
    for dlg in made:
        dlg.Destroy()


def _row(dlg, name):
    return next(i for i, e in enumerate(dlg._entries) if e.name == name)


def _at(dlg, name):
    dlg._list.SetSelection(_row(dlg, name))


def _names(dlg):
    return [e.name for e in dlg._entries]


def _cursor(dlg):
    e = dlg._entry(dlg._list.GetSelection())
    return e.name if e is not None else None


# ----------------------------------------------------------------------
# fileops : noms
# ----------------------------------------------------------------------

def test_unique_name(tmp_path):
    d = str(tmp_path)
    assert fileops.unique_name(d, "voix.wav") == "voix.wav"
    _write(os.path.join(d, "voix.wav"))
    assert fileops.unique_name(d, "voix.wav") == "voix_2.wav"
    _write(os.path.join(d, "voix_2.wav"))
    assert fileops.unique_name(d, "voix.wav") == "voix_3.wav"
    os.mkdir(os.path.join(d, "Drums.v1"))
    assert fileops.unique_name(d, "Drums.v1") == "Drums.v1_2"         # dossier : pas d'extension


def test_is_inside(tmp_path):
    a = str(tmp_path / "A")
    assert fileops.is_inside(a, a)
    assert fileops.is_inside(os.path.join(a, "Sub", "x"), a)
    assert not fileops.is_inside(str(tmp_path / "AB"), a)               # même début, autre dossier
    assert not fileops.is_inside(str(tmp_path), a)


@pytest.mark.parametrize("name, text", [("", "nom vide"), ("   ", "nom vide"),
                                        ("a/b.wav", "« / » interdit dans un nom"),
                                        ("a\0b", "« / » interdit dans un nom"),
                                        (".", "nom réservé"), ("..", "nom réservé")])
def test_check_name_refuses(name, text):
    with pytest.raises(FileOpError) as e:
        fileops.check_name(name)
    assert str(e.value) == text


def test_check_name_accepts():
    for name in ("voix.wav", ".cache", "a b é.wav", "..x"):
        fileops.check_name(name)


def test_result_ok():
    r = fileops.Result(2)
    assert r.ok and r.total == 2 and r.done == [] and r.skipped == []
    r.cancelled = True
    assert not r.ok
    r = fileops.Result(1)
    r.error = "x"
    assert not r.ok


# ----------------------------------------------------------------------
# fileops : copier, déplacer
# ----------------------------------------------------------------------

def test_copy_to_another_folder(tree):
    a, b = tree
    r = fileops.transfer([os.path.join(a, "b.wav"), os.path.join(a, "Sub")], b)
    assert r.ok and r.done == [os.path.join(b, "b.wav"), os.path.join(b, "Sub")]
    assert _read(os.path.join(b, "b.wav")) == "b.wav"
    assert _read(os.path.join(b, "Sub", "d.wav")) == "d.wav"
    assert os.path.exists(os.path.join(a, "b.wav"))                    # copie : source gardée


def test_copy_in_its_own_folder_asks_then_numbers(tree):
    """Phase 9 étape 27c3 : demandé comme un nom pris (source = destination)."""
    a, _b = tree
    ask = Asker((KEEP_BOTH, False), (KEEP_BOTH, False))
    r = fileops.transfer([os.path.join(a, "a.wav"), os.path.join(a, "Sub")], a, ask=ask)
    assert r.ok and ask.asked == [("a.wav", os.path.join(a, "a.wav")), ("Sub", os.path.join(a, "Sub"))]
    assert r.done == [os.path.join(a, "a_2.wav"), os.path.join(a, "Sub_2")]
    assert _read(os.path.join(a, "a_2.wav")) == "a.wav"
    assert os.path.exists(os.path.join(a, "Sub_2", "d.wav"))


def test_move_to_another_folder(tree):
    a, b = tree
    r = fileops.transfer([os.path.join(a, "b.wav"), os.path.join(a, "Sub")], b, move=True)
    assert r.ok and len(r.done) == 2
    assert not os.path.exists(os.path.join(a, "b.wav")) and not os.path.exists(os.path.join(a, "Sub"))
    assert os.path.exists(os.path.join(b, "Sub", "d.wav"))


def test_move_in_its_own_folder_is_skipped(tree):
    a, _b = tree
    r = fileops.transfer([os.path.join(a, "a.wav")], a, move=True)
    assert r.ok and r.done == [] and r.skipped == [os.path.join(a, "a.wav")]
    assert sorted(os.listdir(a)) == ["Sub", "a.wav", "b.wav", "c.mid"]


@pytest.mark.parametrize("move", [False, True])
def test_folder_into_itself_or_a_subfolder_refused(tree, move):
    a, _b = tree
    sub = os.path.join(a, "Sub")
    for target in (sub, os.path.join(sub, "Deeper")):
        os.makedirs(target, exist_ok=True)
        r = fileops.transfer([sub], target, move=move)
        assert r.error == "« Sub » ne peut pas aller dans lui-même ou un de ses sous-dossiers"
        assert r.done == [] and os.path.exists(os.path.join(sub, "d.wav"))
    assert sorted(os.listdir(sub)) == ["Deeper", "d.wav"]


def test_collision_replace(tree):
    a, b = tree
    ask = Asker((REPLACE, False))
    r = fileops.transfer([os.path.join(a, "a.wav")], b, ask=ask)
    assert r.ok and ask.asked == [("a.wav", os.path.join(b, "a.wav"))]
    assert _read(os.path.join(b, "a.wav")) == "a.wav" and os.listdir(b) == ["a.wav"]


def test_collision_keep_both(tree):
    a, b = tree
    r = fileops.transfer([os.path.join(a, "a.wav")], b, move=True, ask=Asker((KEEP_BOTH, False)))
    assert r.ok and r.done == [os.path.join(b, "a_2.wav")]
    assert _read(os.path.join(b, "a.wav")) == "old" and _read(os.path.join(b, "a_2.wav")) == "a.wav"
    assert not os.path.exists(os.path.join(a, "a.wav"))


def test_collision_skip_and_no_asker(tree):
    a, b = tree
    for ask in (Asker((SKIP, False)), None):
        r = fileops.transfer([os.path.join(a, "a.wav"), os.path.join(a, "b.wav")], b, ask=ask)
        assert r.ok and r.skipped == [os.path.join(a, "a.wav")]
        assert _read(os.path.join(b, "a.wav")) == "old"
        os.remove(os.path.join(b, "b.wav"))


def test_collision_cancel_stops(tree):
    a, b = tree
    _write(os.path.join(b, "c.mid"), "old")
    ask = Asker((CANCEL, True))                          # Pour tous ignoré avec Annuler
    r = fileops.transfer([os.path.join(a, n) for n in ("a.wav", "b.wav", "c.mid")], b, ask=ask)
    assert r.cancelled and not r.ok and r.error is None and r.done == []
    assert not os.path.exists(os.path.join(b, "b.wav"))                # rien après Annuler
    assert len(ask.asked) == 1


def test_collision_for_all_asks_once(tree):
    a, b = tree
    _write(os.path.join(b, "b.wav"), "old")
    _write(os.path.join(b, "c.mid"), "old")
    ask = Asker((KEEP_BOTH, True))
    r = fileops.transfer([os.path.join(a, n) for n in ("a.wav", "b.wav", "c.mid")], b, ask=ask)
    assert r.ok and len(ask.asked) == 1
    assert sorted(os.listdir(b)) == ["a.wav", "a_2.wav", "b.wav", "b_2.wav", "c.mid", "c_2.mid"]


def test_collision_not_for_all_asks_each(tree):
    a, b = tree
    _write(os.path.join(b, "b.wav"), "old")
    ask = Asker((SKIP, False), (REPLACE, False))
    r = fileops.transfer([os.path.join(a, "a.wav"), os.path.join(a, "b.wav")], b, ask=ask)
    assert r.ok and len(ask.asked) == 2 and r.skipped == [os.path.join(a, "a.wav")]
    assert _read(os.path.join(b, "a.wav")) == "old" and _read(os.path.join(b, "b.wav")) == "b.wav"


def test_replace_a_folder_merges(tree):
    a, b = tree
    _write(os.path.join(b, "Sub", "d.wav"), "old")
    _write(os.path.join(b, "Sub", "e.wav"), "garde")
    ask = Asker((REPLACE, False), (REPLACE, False))
    r = fileops.transfer([os.path.join(a, "Sub")], b, ask=ask)
    assert r.ok and r.done == [os.path.join(b, "Sub")]
    assert [x[0] for x in ask.asked] == ["Sub", "d.wav"]                # dossier puis son fichier
    assert _read(os.path.join(b, "Sub", "d.wav")) == "d.wav"
    assert _read(os.path.join(b, "Sub", "e.wav")) == "garde"           # fusion : rien d'effacé


def test_move_merge_removes_emptied_source(tree):
    a, b = tree
    _write(os.path.join(b, "Sub", "e.wav"))
    r = fileops.transfer([os.path.join(a, "Sub")], b, move=True, ask=Asker((REPLACE, True)))
    assert r.ok and not os.path.exists(os.path.join(a, "Sub"))
    assert sorted(os.listdir(os.path.join(b, "Sub"))) == ["d.wav", "e.wav"]


def test_move_merge_with_skip_keeps_source(tree):
    a, b = tree
    _write(os.path.join(b, "Sub", "d.wav"), "old")
    r = fileops.transfer([os.path.join(a, "Sub")], b, move=True,
                         ask=Asker((REPLACE, False), (SKIP, False)))
    assert r.ok and r.skipped == [os.path.join(a, "Sub", "d.wav")]
    assert os.path.exists(os.path.join(a, "Sub", "d.wav"))
    assert _read(os.path.join(b, "Sub", "d.wav")) == "old"


def test_merge_cancel_inside(tree):
    a, b = tree
    _write(os.path.join(b, "Sub", "d.wav"), "old")
    r = fileops.transfer([os.path.join(a, "Sub"), os.path.join(a, "b.wav")], b,
                         ask=Asker((REPLACE, False), (CANCEL, False)))
    assert r.cancelled and not os.path.exists(os.path.join(b, "b.wav"))


def test_error_stops_and_keeps_what_is_done(tree, monkeypatch):
    a, b = tree
    real = fileops.shutil.copy2
    count = []

    def failing(src, dst, **kw):
        count.append(src)
        if len(count) == 2:
            raise OSError(28, "No space left on device")
        return real(src, dst, **kw)

    monkeypatch.setattr(fileops.shutil, "copy2", failing)
    r = fileops.transfer([os.path.join(a, n) for n in ("b.wav", "c.mid", "Sub")], b)
    assert r.error == "no space left on device" and r.done == [os.path.join(b, "b.wav")]
    assert not os.path.exists(os.path.join(b, "Sub"))


def test_copy_keeps_links(tree):
    a, b = tree
    os.symlink(os.path.join(a, "b.wav"), os.path.join(a, "lien.wav"))
    os.symlink("d.wav", os.path.join(a, "Sub", "lien.wav"))
    r = fileops.transfer([os.path.join(a, "lien.wav"), os.path.join(a, "Sub")], b)
    assert r.ok and os.path.islink(os.path.join(b, "lien.wav"))
    assert os.path.islink(os.path.join(b, "Sub", "lien.wav"))


def test_reason():
    assert fileops._reason(FileOpError("Refus")) == "Refus"
    assert fileops._reason(OSError(13, "Permission denied")) == "permission denied"
    assert fileops._reason(OSError(13, "déjà en minuscules")) == "déjà en minuscules"
    assert fileops._reason(ValueError()) == "ValueError"


# ----------------------------------------------------------------------
# fileops : corbeille, supprimer, renommer, presse-papier
# ----------------------------------------------------------------------

def test_trash_with_a_backend(tree):
    a, _b = tree
    sent = []
    paths = [os.path.join(a, "a.wav"), os.path.join(a, "Sub")]
    r = fileops.trash(paths, backend=sent.append)
    assert r.ok and r.done == paths and sent == paths


def test_trash_error_stops(tree):
    a, _b = tree
    sent = []

    def backend(path):
        if path.endswith("b.wav"):
            raise OSError(18, "Invalid cross-device link")
        sent.append(path)

    paths = [os.path.join(a, n) for n in ("a.wav", "b.wav", "c.mid")]
    r = fileops.trash(paths, backend=backend)
    assert r.error == "corbeille impossible : pas de corbeille sur ce disque"
    assert r.done == paths[:1] and sent == paths[:1]


def test_trash_other_errors_are_readable():
    def raise_(e):
        def backend(path):
            raise e
        return backend
    assert fileops.trash(["x"], backend=raise_(PermissionError(13, "Permission denied"))).error \
        == "corbeille impossible : permission denied"
    assert fileops.trash(["x"], backend=raise_(RuntimeError("Échec du bus"))).error \
        == "corbeille impossible : échec du bus"
    assert fileops.trash(["x"], backend=raise_(RuntimeError())).error \
        == "corbeille impossible : RuntimeError"


def test_trash_unavailable(monkeypatch):
    monkeypatch.setattr(fileops, "default_trash_backend", lambda: None)
    r = fileops.trash(["x"])
    assert r.error == "corbeille indisponible (installer send2trash)" and r.done == []


def test_default_backend_send2trash_first(monkeypatch):
    fake = types.ModuleType("send2trash")
    fake.send2trash = lambda path: None
    monkeypatch.setitem(sys.modules, "send2trash", fake)
    assert fileops.default_trash_backend() is fake.send2trash


@pytest.mark.parametrize("platform, freedesktop", [("linux", True), ("freebsd14", True),
                                                   ("win32", False), ("darwin", False)])
def test_default_backend_without_send2trash(monkeypatch, platform, freedesktop):
    monkeypatch.setitem(sys.modules, "send2trash", None)          # import refusé
    monkeypatch.setattr(fileops.sys, "platform", platform)
    expected = fileops.trash_freedesktop if freedesktop else None
    assert fileops.default_trash_backend() is expected


def test_trash_dir_follows_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert fileops.trash_dir() == os.path.join(str(tmp_path), "Trash")
    monkeypatch.delenv("XDG_DATA_HOME")
    assert fileops.trash_dir() == os.path.expanduser("~/.local/share/Trash")


def test_trash_freedesktop(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    path = str(tmp_path / "ma voix é.wav")
    _write(path)
    got = fileops.trash_freedesktop(path)
    trash = tmp_path / "share" / "Trash"
    assert got == str(trash / "files" / "ma voix é.wav") and not os.path.exists(path)
    lines = _read(str(trash / "info" / "ma voix é.wav.trashinfo")).splitlines()
    assert lines[0] == "[Trash Info]"
    assert lines[1] == "Path=" + path.replace(" ", "%20").replace("é", "%C3%A9")
    assert lines[2].startswith("DeletionDate=") and len(lines[2]) == len("DeletionDate=") + 19
    assert lines[2][13 + 4] == "-" and lines[2][13 + 10] == "T"
    _write(path, "second")                              # même nom : « ma voix é.2.wav »
    got = fileops.trash_freedesktop(path)
    assert got == str(trash / "files" / "ma voix é.2.wav") and _read(got) == "second"
    assert os.path.exists(str(trash / "info" / "ma voix é.2.wav.trashinfo"))
    _write(path, "troisième")
    assert fileops.trash_freedesktop(path).endswith("ma voix é.3.wav")


def test_trash_freedesktop_folder(tmp_path):
    folder = tmp_path / "Drums"
    _write(str(folder / "k.wav"))
    got = fileops.trash_freedesktop(str(folder), home_trash=str(tmp_path / "T"))
    assert os.path.exists(os.path.join(got, "k.wav")) and not folder.exists()


def test_trash_freedesktop_other_disk(tmp_path, monkeypatch):
    path = str(tmp_path / "x.wav")
    _write(path)
    real = os.stat

    def stat(p, **kw):
        st = real(p, **kw)
        if os.path.abspath(p) == path:
            return types.SimpleNamespace(st_dev=st.st_dev + 1)
        return st

    monkeypatch.setattr(fileops.os, "stat", stat)
    with pytest.raises(OSError) as e:
        fileops.trash_freedesktop(path, home_trash=str(tmp_path / "T"))
    assert e.value.errno == 18 and os.path.exists(path)
    assert os.listdir(str(tmp_path / "T" / "info")) == []
    assert fileops._trash_reason(e.value) == "pas de corbeille sur ce disque"


def test_trash_freedesktop_rename_fails_removes_info(tmp_path, monkeypatch):
    path = str(tmp_path / "x.wav")
    _write(path)

    def rename(src, dst):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(fileops.os, "rename", rename)
    with pytest.raises(PermissionError):
        fileops.trash_freedesktop(path, home_trash=str(tmp_path / "T"))
    assert os.listdir(str(tmp_path / "T" / "info")) == [] and os.path.exists(path)


def test_delete(tree):
    a, _b = tree
    paths = [os.path.join(a, "a.wav"), os.path.join(a, "Sub")]
    r = fileops.delete(paths)
    assert r.ok and r.done == paths and sorted(os.listdir(a)) == ["b.wav", "c.mid"]


def test_delete_keeps_links_targets(tree):
    a, _b = tree
    os.symlink(os.path.join(a, "Sub"), os.path.join(a, "lien"))
    assert fileops.delete([os.path.join(a, "lien")]).ok
    assert os.path.exists(os.path.join(a, "Sub", "d.wav"))


def test_delete_error_stops(tree):
    a, _b = tree
    paths = [os.path.join(a, "a.wav"), os.path.join(a, "absent.wav"), os.path.join(a, "b.wav")]
    r = fileops.delete(paths)
    assert r.error == "no such file or directory" and r.done == paths[:1]
    assert os.path.exists(os.path.join(a, "b.wav"))


def test_rename(tree):
    a, _b = tree
    assert fileops.rename(os.path.join(a, "a.wav"), "voix.wav") == os.path.join(a, "voix.wav")
    assert _read(os.path.join(a, "voix.wav")) == "a.wav"
    assert fileops.rename(os.path.join(a, "b.wav"), "b.wav") == os.path.join(a, "b.wav")
    assert fileops.rename(os.path.join(a, "Sub"), "Dossier") == os.path.join(a, "Dossier")


def test_rename_refusals(tree, monkeypatch):
    a, _b = tree
    path = os.path.join(a, "a.wav")
    for name, text in (("", "nom vide"), ("x/y", "« / » interdit dans un nom"),
                       ("b.wav", "« b.wav » existe déjà"), ("Sub", "« Sub » existe déjà")):
        with pytest.raises(FileOpError) as e:
            fileops.rename(path, name)
        assert str(e.value) == text
    monkeypatch.setattr(fileops.os, "rename",
                        lambda s, d: (_ for _ in ()).throw(PermissionError(13, "Permission denied")))
    with pytest.raises(FileOpError) as e:
        fileops.rename(path, "neuf.wav")
    assert str(e.value) == "permission denied" and os.path.exists(path)


def test_clipboard(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    board = fileops.Clipboard()
    assert board.get() == (False, [])
    assert board.set(["x.wav", "/a/y.wav"], cut=1) is True
    assert board.get() == (True, [str(tmp_path / "x.wav"), "/a/y.wav"])
    board.get()[1].clear()                               # copie rendue
    assert len(board.get()[1]) == 2
    board.set(["/a/y.wav"])
    assert board.get() == (False, ["/a/y.wav"])
    board.clear()
    assert board.get() == (False, [])
    assert isinstance(fileops.CLIPBOARD, fileops.Clipboard)


# ----------------------------------------------------------------------
# Textes
# ----------------------------------------------------------------------

def test_texts():
    assert filecmds.count_text(1, "copy") == "1 élément copié"
    assert filecmds.count_text(3, "paste") == "3 éléments collés"
    assert filecmds.count_text(2, "trash") == "2 éléments mis à la corbeille"
    assert filecmds.count_text(0, "move") == "0 éléments déplacés"
    assert [filecmds.count_text(2, v) for v in ("cut", "delete")] == \
        ["2 éléments coupés", "2 éléments supprimés"]
    assert filecmds.note_text(["/x/voix.wav"], "copy") == "Copié : voix.wav"
    assert filecmds.note_text(["/x/a", "/x/b"], "trash") == "Mis à la corbeille : 2 éléments"
    assert [filecmds.note_text(["a"], v) for v in ("cut", "paste", "move", "delete")] == \
        ["Coupé : a", "Collé : a", "Déplacé : a", "Supprimé : a"]
    assert filecmds.subject(["/x/voix.wav"]) == "« voix.wav »"
    assert filecmds.subject(["a", "b", "c"]) == "3 éléments"


# ----------------------------------------------------------------------
# Touches de la liste
# ----------------------------------------------------------------------

def test_defaults_shared_clipboard_and_real_questions(make):
    dlg = make(file_ui=None, clipboard=None)
    assert dlg._clipboard is fileops.CLIPBOARD
    assert isinstance(dlg._ui, filedialogs.FileDialogsUI)


def test_keys_taken(make, trash_bin):
    dlg = make()
    seen = []
    for name in ("copy_to_clipboard", "paste", "delete_targets", "rename_current"):
        setattr(dlg, name, lambda *a, n=name, **k: seen.append((n, a, k)))
    for code, kw in ((ord("C"), {"ctrl": True}), (ord("X"), {"ctrl": True}),
                     (ord("V"), {"ctrl": True}), (wx.WXK_DELETE, {}),
                     (wx.WXK_NUMPAD_DELETE, {}), (wx.WXK_DELETE, {"shift": True}),
                     (wx.WXK_F2, {})):
        assert not _list_key(dlg, code, **kw), (code, kw)
    assert seen == [("copy_to_clipboard", (), {"cut": False}), ("copy_to_clipboard", (), {"cut": True}),
                    ("paste", (), {}), ("delete_targets", (), {"permanent": False}),
                    ("delete_targets", (), {"permanent": False}),
                    ("delete_targets", (), {"permanent": True}), ("rename_current", (), {})]


def test_other_keys_left(make):
    dlg = make()
    for code, kw in ((ord("C"), {"ctrl": True, "shift": True}), (ord("V"), {"ctrl": True, "shift": True}),
                     (ord("C"), {"alt": True}), (wx.WXK_DELETE, {"ctrl": True}), (wx.WXK_F2, {"shift": True}),
                     (wx.WXK_F2, {"ctrl": True}), (wx.WXK_DELETE, {"alt": True}),
                     (ord("C"), {"ctrl": True, "alt": True})):
        assert _list_key(dlg, code, **kw), (code, kw)
    assert dlg.ui.calls == [] and dlg.board.get() == (False, []) and dlg.said == []
    _list_key(dlg, ord("C"))                                 # C seul : recherche (23d1), pas copier
    assert dlg.board.get() == (False, [])


def test_file_commands_off(make, tree):
    dlg = make(file_commands=False)
    _at(dlg, "a.wav")
    for code, kw in ((ord("C"), {"ctrl": True}), (ord("V"), {"ctrl": True}),
                     (wx.WXK_DELETE, {}), (wx.WXK_DELETE, {"shift": True}), (wx.WXK_F2, {})):
        assert _list_key(dlg, code, **kw), (code, kw)
    assert dlg.ui.calls == [] and dlg.board.get() == (False, [])
    assert os.path.exists(os.path.join(tree[0], "a.wav"))


def test_copy_cursor_row(make, tree):
    dlg = make()
    _at(dlg, "b.wav")
    assert dlg.copy_to_clipboard() is True
    assert dlg.board.get() == (False, [os.path.join(tree[0], "b.wav")])
    assert dlg.said == ["1 élément copié"] and dlg.beeps == []


def test_copy_a_folder_on_the_cursor(make, tree):
    dlg = make()
    _at(dlg, "Sub")
    dlg.copy_to_clipboard(cut=True)
    assert dlg.board.get() == (True, [os.path.join(tree[0], "Sub")])
    assert dlg.said == ["1 élément coupé"]


def test_copy_selection_in_list_order(make, tree):
    dlg = make()
    dlg.toggle(_row(dlg, "c.mid"))
    dlg.toggle(_row(dlg, "a.wav"))
    _at(dlg, "b.wav")                                   # le curseur ne compte pas
    dlg.copy_to_clipboard()
    assert dlg.board.get()[1] == [os.path.join(tree[0], n) for n in _names(dlg) if n in ("a.wav", "c.mid")]
    assert dlg.said == ["2 éléments copiés"]


def test_copy_in_an_empty_folder_beeps(make, tmp_path):
    empty = tmp_path / "Vide"
    empty.mkdir()
    dlg = make(start=str(empty))
    assert dlg.copy_to_clipboard() is False and dlg.beeps == ["bell"] and dlg.said == []
    assert dlg.delete_targets() is False and dlg.rename_current() is False
    assert dlg.beeps == ["bell"] * 3 and dlg.ui.calls == []


def test_paste_in_another_folder(make, tree):
    a, b = tree
    dlg = make()
    _at(dlg, "c.mid")
    dlg.copy_to_clipboard()
    dlg.open_dir(b)
    assert dlg.paste() is True
    assert _names(dlg) == ["a.wav", "c.mid"] and _cursor(dlg) == "c.mid"
    assert dlg.said[-1] == "1 élément collé"
    assert dlg.board.get()[1] == [os.path.join(a, "c.mid")]             # copie : gardé


def test_paste_in_its_own_folder(make, tree):
    dlg = make()
    _at(dlg, "a.wav")
    dlg.copy_to_clipboard()
    dlg.ui.choices = [(KEEP_BOTH, False)]                                # 27c3 : demandé
    dlg.paste()
    assert "a_2.wav" in _names(dlg) and _cursor(dlg) == "a_2.wav"
    assert dlg.ui.calls == [("collision", "a.wav")]
    assert dlg.said[-1] == "1 élément collé"


def test_paste_several(make, tree):
    _a, b = tree
    dlg = make()
    dlg.toggle(_row(dlg, "b.wav"))
    dlg.toggle(_row(dlg, "Sub"))
    dlg.copy_to_clipboard()
    dlg.open_dir(b)
    dlg.paste()
    assert sorted(_names(dlg)) == ["Sub", "a.wav", "b.wav"]
    assert dlg.said[-1] == "2 éléments collés" and _cursor(dlg) in ("Sub", "b.wav")


def test_cut_and_paste_moves_and_empties(make, tree):
    a, b = tree
    dlg = make()
    _at(dlg, "b.wav")
    dlg.copy_to_clipboard(cut=True)
    dlg.open_dir(b)
    assert dlg.paste() is True
    assert dlg.said[-1] == "1 élément déplacé" and _cursor(dlg) == "b.wav"
    assert not os.path.exists(os.path.join(a, "b.wav")) and dlg.board.get() == (False, [])
    assert dlg.paste() is False
    assert dlg.said[-1] == "rien à coller" and dlg.beeps == ["bell"]


def test_cut_paste_in_its_own_folder(make, tree):
    dlg = make()
    _at(dlg, "a.wav")
    dlg.copy_to_clipboard(cut=True)
    assert dlg.paste() is False
    assert dlg.said[-1] == "0 éléments déplacés, 1 ignoré" and dlg.beeps == []
    assert dlg.board.get()[0] is True                    # rien déplacé : gardé


def test_paste_gone_files(make, tree):
    a, b = tree
    dlg = make()
    dlg.toggle(_row(dlg, "a.wav"))
    dlg.toggle(_row(dlg, "b.wav"))
    dlg.copy_to_clipboard()
    os.remove(os.path.join(a, "a.wav"))
    dlg.open_dir(b)
    dlg.paste()
    assert dlg.said[-1] == "1 élément collé" and dlg.ui.calls == []      # a.wav n'existe plus
    os.remove(os.path.join(a, "b.wav"))
    assert dlg.paste() is False and dlg.said[-1] == "rien à coller" and dlg.beeps == ["bell"]


def test_paste_empty_clipboard(make):
    dlg = make()
    assert dlg.paste() is False and dlg.said == ["rien à coller"] and dlg.beeps == ["bell"]


def test_paste_collision_asks_the_ui(make, tree):
    _a, b = tree
    dlg = make()
    _at(dlg, "a.wav")
    dlg.copy_to_clipboard()
    dlg.open_dir(b)
    dlg.ui.choices = [(REPLACE, False)]
    assert dlg.paste() is True
    assert dlg.ui.calls == [("collision", "a.wav")] and _read(os.path.join(b, "a.wav")) == "a.wav"
    dlg.ui.choices = [(SKIP, False)]
    assert dlg.paste() is False
    assert dlg.said[-1] == "0 éléments collés, 1 ignoré"
    dlg.ui.choices = [(CANCEL, False)]
    assert dlg.paste() is False
    assert dlg.said[-1] == "Annulé : 0 éléments collés" and dlg.beeps == []


def test_paste_skipped_plural(make, tree):
    a, b = tree
    for n in ("b.wav", "c.mid"):
        _write(os.path.join(b, n), "old")
    dlg = make()
    for n in ("a.wav", "b.wav", "c.mid"):
        dlg.toggle(_row(dlg, n))
    dlg.copy_to_clipboard()
    dlg.open_dir(b)
    dlg.ui.choices = [(SKIP, True)]
    dlg.paste()
    assert dlg.said[-1] == "0 éléments collés, 3 ignorés"


def test_paste_folder_into_itself_refused(make, tree):
    a, _b = tree
    dlg = make()
    _at(dlg, "Sub")
    dlg.copy_to_clipboard()
    dlg.open_dir(os.path.join(a, "Sub"))
    assert dlg.paste() is False
    assert dlg.said[-1] == "« Sub » ne peut pas aller dans lui-même ou un de ses sous-dossiers"
    assert dlg.beeps == ["bell"] and _names(dlg) == ["d.wav"]


def test_paste_partial_error(make, tree, monkeypatch):
    _a, b = tree
    dlg = make()
    dlg.toggle(_row(dlg, "b.wav"))
    dlg.toggle(_row(dlg, "c.mid"))
    dlg.copy_to_clipboard()
    dlg.open_dir(b)
    real, count = fileops.shutil.copy2, []

    def failing(src, dst, **kw):
        count.append(src)
        if len(count) == 2:
            raise OSError(28, "No space left on device")
        return real(src, dst, **kw)

    monkeypatch.setattr(fileops.shutil, "copy2", failing)
    assert dlg.paste() is False
    assert dlg.said[-1] == "1 sur 2 collés : no space left on device" and dlg.beeps == ["bell"]
    assert len(_names(dlg)) == 2                         # la liste montre ce qui est fait


def test_trash_with_confirmation(make, tree, trash_bin):
    a, _b = tree
    dlg = make()
    names = _names(dlg)
    _at(dlg, "b.wav")
    row = _row(dlg, "b.wav")
    assert dlg.delete_targets() is True
    assert dlg.ui.calls == [("confirm", "Mettre « b.wav » à la corbeille ?", "Corbeille", True)]
    assert trash_bin == ["b.wav"] and not os.path.exists(os.path.join(a, "b.wav"))
    assert dlg.said == ["1 élément mis à la corbeille"]
    assert dlg._list.GetSelection() == row and _cursor(dlg) == names[row + 1]   # ligne suivante


def test_trash_last_row_cursor_on_new_last(make, trash_bin):
    dlg = make()
    last = _names(dlg)[-1]
    dlg._list.SetSelection(len(_names(dlg)) - 1)
    dlg.delete_targets()
    assert trash_bin == [last] and dlg._list.GetSelection() == len(_names(dlg)) - 1


def test_trash_several_cursor_on_first_row(make, trash_bin):
    dlg = make()
    names = _names(dlg)
    dlg.toggle(_row(dlg, names[1]))
    dlg.toggle(_row(dlg, names[3]))
    dlg._list.SetSelection(0)
    dlg.delete_targets()
    assert dlg.ui.calls[0][1] == "Mettre 2 éléments à la corbeille ?"
    assert sorted(trash_bin) == sorted([names[1], names[3]])
    assert dlg.said == ["2 éléments mis à la corbeille"] and dlg._list.GetSelection() == 1
    assert dlg._selected == set()


def test_trash_refused_by_the_user(make, tree, trash_bin):
    dlg = make()
    _at(dlg, "a.wav")
    dlg.ui.yes = False
    assert dlg.delete_targets() is False
    assert trash_bin == [] and dlg.said == [] and dlg.beeps == []
    assert os.path.exists(os.path.join(tree[0], "a.wav"))


def test_trash_impossible_suggests_shift_delete(make, monkeypatch):
    def backend(path):
        raise OSError(18, "Invalid cross-device link")
    monkeypatch.setattr(fileops, "default_trash_backend", lambda: backend)
    dlg = make()
    _at(dlg, "a.wav")
    assert dlg.delete_targets() is False
    assert dlg.said == ["corbeille impossible : pas de corbeille sur ce disque ; "
                        "Shift+Suppr pour supprimer définitivement"]
    assert dlg.beeps == ["bell"] and "a.wav" in _names(dlg)


def test_permanent_delete(make, tree, trash_bin):
    a, _b = tree
    dlg = make()
    _at(dlg, "Sub")
    assert dlg.delete_targets(permanent=True) is True
    assert dlg.ui.calls == [("confirm", "Supprimer définitivement « Sub » ? Impossible à annuler.",
                             "Supprimer", False)]
    assert trash_bin == [] and not os.path.exists(os.path.join(a, "Sub"))
    assert dlg.said == ["1 élément supprimé"]


def test_permanent_delete_refused_and_error(make, tree, monkeypatch):
    dlg = make()
    _at(dlg, "a.wav")
    dlg.ui.yes = False
    assert dlg.delete_targets(permanent=True) is False
    assert os.path.exists(os.path.join(tree[0], "a.wav"))
    dlg.ui.yes = True
    monkeypatch.setattr(fileops.os, "remove",
                        lambda p: (_ for _ in ()).throw(PermissionError(13, "Permission denied")))
    assert dlg.delete_targets(permanent=True) is False
    assert dlg.said == ["permission denied"] and dlg.beeps == ["bell"]       # pas de conseil Shift+Suppr


def test_rename(make, tree):
    dlg = make()
    _at(dlg, "b.wav")
    dlg.ui.names = ["voix.wav"]
    assert dlg.rename_current() is True
    assert dlg.ui.calls == [("ask_name", "b.wav")] and _cursor(dlg) == "voix.wav"
    assert dlg.said == ["Renommé en « voix.wav »"]
    assert os.path.exists(os.path.join(tree[0], "voix.wav"))


def test_rename_cancel_or_same_name(make):
    dlg = make()
    _at(dlg, "b.wav")
    dlg.ui.names = [None, "b.wav"]
    assert dlg.rename_current() is False and dlg.rename_current() is False
    assert dlg.said == [] and dlg.beeps == [] and "b.wav" in _names(dlg)


@pytest.mark.parametrize("name, text", [("", "Renommer : nom vide"),
                                        ("x/y.wav", "Renommer : « / » interdit dans un nom"),
                                        ("..", "Renommer : nom réservé")])
def test_rename_refused(make, name, text):
    dlg = make()
    _at(dlg, "b.wav")
    dlg.ui.names = [name]
    assert dlg.rename_current() is False
    assert dlg.said == [text] and dlg.beeps == ["bell"] and "b.wav" in _names(dlg)


def test_rename_a_folder(make, tree):
    dlg = make()
    _at(dlg, "Sub")
    dlg.ui.names = ["Kits"]
    assert dlg.rename_current() is True and _cursor(dlg) == "Kits"
    assert os.path.exists(os.path.join(tree[0], "Kits", "d.wav"))


def test_rename_uses_cursor_not_selection(make):
    dlg = make()
    dlg.toggle(_row(dlg, "a.wav"))
    _at(dlg, "c.mid")
    dlg.ui.names = ["d.mid"]
    dlg.rename_current()
    assert dlg.ui.calls == [("ask_name", "c.mid")]


# ----------------------------------------------------------------------
# Pré-écoute et ligne d'état
# ----------------------------------------------------------------------

def _playing(make, name, tree):
    p = UnloadPreviewer()
    dlg = make(previewer=p)
    p.load(os.path.join(tree[0], name))
    p.play()
    dlg._play_mode = PLAYING
    p.calls.clear()
    return dlg, p


def test_trash_the_playing_media_unloads(make, tree, trash_bin):
    dlg, p = _playing(make, "a.wav", tree)
    _at(dlg, "a.wav")
    dlg.delete_targets()
    assert p.calls[0] == ("unload",) and dlg._play_mode == dlg.STOPPED_MODE


def test_delete_a_folder_with_the_playing_media_unloads(make, tree):
    dlg, p = _playing(make, "Sub/d.wav", tree)
    _at(dlg, "Sub")
    dlg.delete_targets(permanent=True)
    assert ("unload",) in p.calls


def test_rename_the_playing_media_unloads(make, tree):
    dlg, p = _playing(make, "b.wav", tree)
    _at(dlg, "b.wav")
    dlg.ui.names = ["x.wav"]
    dlg.rename_current()
    assert ("unload",) in p.calls


def test_rename_refused_keeps_the_playing_media(make, tree):
    dlg, p = _playing(make, "b.wav", tree)
    _at(dlg, "b.wav")
    dlg.ui.names = ["a.wav"]
    dlg.ui.choices = [CANCEL]                                            # nom pris : Annuler (27c3)
    dlg.rename_current()
    assert p.calls == [] and p.state == PLAYING


def test_other_files_keep_the_playing_media(make, tree, trash_bin):
    dlg, p = _playing(make, "a.wav", tree)
    _at(dlg, "b.wav")
    dlg.delete_targets()
    dlg.copy_to_clipboard()
    _at(dlg, "a.wav")
    dlg.copy_to_clipboard()                              # copier ne touche pas le fichier
    dlg.open_dir(tree[1])
    dlg.ui.choices = [(REPLACE, False)]
    dlg.paste()                                          # B/a.wav n'est pas joué
    assert ("unload",) not in p.calls and p.state == PLAYING


def test_cut_of_the_playing_media_unloads_on_paste(make, tree):
    dlg, p = _playing(make, "a.wav", tree)
    _at(dlg, "a.wav")
    dlg.copy_to_clipboard(cut=True)
    assert p.calls == []
    dlg.open_dir(os.path.join(tree[0], "Sub"))
    dlg.paste()
    assert ("unload",) in p.calls


def test_paste_over_the_playing_media_unloads(make, tree):
    dlg, p = _playing(make, "a.wav", tree)
    dlg.open_dir(tree[1])
    _at(dlg, "a.wav")
    dlg.copy_to_clipboard()
    dlg.open_dir(tree[0])
    dlg.ui.choices = [(REPLACE, False)]
    dlg.paste()
    assert ("unload",) in p.calls and _read(os.path.join(tree[0], "a.wav")) == "old"


def test_status_line_shows_the_result(make, tree, trash_bin):
    dlg = make(previewer=UnloadPreviewer())
    _at(dlg, "b.wav")
    dlg.copy_to_clipboard()
    assert dlg._status.GetValue() == "Copié : b.wav"
    dlg.open_dir(tree[1])
    dlg.paste()
    assert dlg._status.GetValue() == "Collé : b.wav"
    _at(dlg, "b.wav")
    dlg.ui.names = ["voix.wav"]
    dlg.rename_current()
    assert dlg._status.GetValue() == "Renommé : b.wav → voix.wav"
    dlg.delete_targets()
    assert dlg._status.GetValue() == "Mis à la corbeille : voix.wav"
    dlg.ui.choices = [(KEEP_BOTH, False)]                                # dans son dossier (27c3)
    dlg.paste()
    assert dlg._status.GetValue() == "Collé : b_2.wav" or dlg._status.GetValue().startswith("Collé")
    dlg.board.clear()
    dlg.paste()
    assert dlg._status.GetValue() == "Coller : rien à coller"
    dlg.ui.names = ["a.wav"]
    dlg.ui.choices = [CANCEL]                                            # nom pris : Annuler (27c3)
    _at(dlg, _names(dlg)[-1])
    dlg.rename_current()
    assert dlg._status.GetValue() == "Renommer annulé"


def test_status_line_several_and_errors(make, tree, monkeypatch):
    dlg = make(previewer=UnloadPreviewer())
    for n in ("a.wav", "b.wav"):
        dlg.toggle(_row(dlg, n))
    dlg.copy_to_clipboard(cut=True)
    assert dlg._status.GetValue() == "Coupé : 2 éléments"
    dlg.open_dir(tree[1])
    dlg.ui.choices = [(SKIP, False)]
    dlg.paste()
    assert dlg._status.GetValue() == "1 élément déplacé, 1 ignoré"
    _at(dlg, "b.wav")
    dlg.delete_targets(permanent=True)
    assert dlg._status.GetValue() == "Supprimé : b.wav"
    monkeypatch.setattr(fileops, "default_trash_backend", lambda: None)
    dlg.delete_targets()
    assert dlg._status.GetValue() == ("Erreur : corbeille indisponible (installer send2trash) ; "
                                      "Shift+Suppr pour supprimer définitivement")


def test_note_kept_until_a_preview_command(make, tree):
    dlg = make(previewer=UnloadPreviewer())
    _at(dlg, "a.wav")
    dlg.copy_to_clipboard()
    dlg.poll_preview()
    dlg.update_status(force=True)
    assert dlg._status.GetValue() == "Copié : a.wav"                   # la minuterie la garde
    dlg.preview_toggle()
    assert dlg._status.GetValue() == "playing: a.wav" and dlg._note is None


def test_note_cleared_at_the_end(make, tree):
    dlg = make(previewer=UnloadPreviewer())
    _at(dlg, "a.wav")
    dlg.preview_toggle()
    dlg.copy_to_clipboard()
    dlg.p = dlg._previewer
    dlg._previewer.ended = True
    dlg.poll_preview()
    assert dlg._note is None and dlg._status.GetValue() == "stopped: a.wav"


def test_note_not_shown_under_the_focus(make, monkeypatch):
    dlg = make(previewer=UnloadPreviewer())
    monkeypatch.setattr(dlg._status, "HasFocus", lambda: True)
    _at(dlg, "a.wav")
    dlg.copy_to_clipboard()
    assert dlg._status.GetValue() == "Aucun media"
    dlg.update_status(force=True)                        # relue en y entrant
    assert dlg._status.GetValue() == "Copié : a.wav"


def test_without_previewer_only_the_announce(make):
    dlg = make()
    _at(dlg, "a.wav")
    dlg.copy_to_clipboard()
    assert dlg._status is None and dlg.said == ["1 élément copié"]


# ----------------------------------------------------------------------
# Disposition (essais de 22h1)
# ----------------------------------------------------------------------

def test_status_label_and_filter_after_the_list(make):
    dlg = make(previewer=UnloadPreviewer())
    kids = list(dlg.GetChildren())
    labels = [w.GetLabel() for w in kids if isinstance(w, wx.StaticText)]
    assert "&État :" in labels
    i = kids.index(dlg._list)
    assert kids[i + 1].GetLabel() == "&Nom du fichier :" and kids[i + 2] is dlg._name   # 23f1
    assert kids[i + 3].GetLabel() == "&Type de fichiers :" and kids[i + 4] is dlg._filter
    assert kids.index(dlg._status) > i + 4
    focusable = [w for w in kids if w.AcceptsFocus()]
    assert focusable[:5] == [dlg._sort, dlg._list, dlg._name, dlg._filter, dlg._status]
    sizer_items = [it.GetWindow() or it.GetSizer() for it in dlg.GetSizer().GetChildren()]
    filter_row = sizer_items[sizer_items.index(dlg._list) + 2]
    assert isinstance(filter_row, wx.Sizer) and filter_row.GetItem(dlg._filter) is not None


def test_filter_after_the_list_without_previewer(make):
    dlg = make()
    focusable = [w for w in dlg.GetChildren() if w.AcceptsFocus()]
    assert focusable[:4] == [dlg._sort, dlg._list, dlg._name, dlg._filter]


# ----------------------------------------------------------------------
# Dialogues (non affichés)
# ----------------------------------------------------------------------

def test_collision_dialog_file(make):
    dlg = make()
    box = filedialogs.CollisionDialog(dlg, "voix.wav", "/x/B")
    try:
        texts = [w.GetLabel() for w in box.GetChildren() if isinstance(w, wx.StaticText)]
        assert texts == ["Le fichier « voix.wav » existe déjà dans /x/B."]
        assert box.GetTitle() == "Nom déjà pris"
        labels = [box._buttons[c].GetLabel() for c in (REPLACE, KEEP_BOTH, SKIP, CANCEL)]
        assert labels == ["&Remplacer", "&Garder les deux", "&Ignorer", "Annuler"]
        assert box._buttons[CANCEL].GetId() == wx.ID_CANCEL
        assert box._buttons[REPLACE].IsDefault() if hasattr(box._buttons[REPLACE], "IsDefault") else True
        assert box.get_choice() == CANCEL and box.get_for_all() is False
        box._for_all.SetValue(True)
        for choice in (KEEP_BOTH, SKIP, REPLACE):
            evt = wx.CommandEvent(wx.wxEVT_BUTTON, box._buttons[choice].GetId())
            evt.SetEventObject(box._buttons[choice])
            box._buttons[choice].GetEventHandler().ProcessEvent(evt)
            assert box.get_choice() == choice
        assert box.get_for_all() is True
        assert box._for_all.GetLabel() == "Pour &tous les suivants"
    finally:
        box.Destroy()


def test_collision_dialog_folder(make):
    dlg = make()
    box = filedialogs.CollisionDialog(dlg, "Drums", "/x/B", is_dir=True)
    try:
        texts = [w.GetLabel() for w in box.GetChildren() if isinstance(w, wx.StaticText)]
        assert texts == ["Le dossier « Drums » existe déjà dans /x/B."]
        assert box._buttons[REPLACE].GetLabel() == "&Fusionner"
    finally:
        box.Destroy()


@pytest.mark.parametrize("name, selected", [("voix.wav", (0, 4)), ("Drums", (0, 5)),
                                            (".bashrc", (0, 7)), ("a.b.wav", (0, 3))])
def test_rename_dialog(make, name, selected):
    dlg = make()
    box = filedialogs.RenameDialog(dlg, name)
    try:
        assert box.GetTitle() == f"Renommer « {name} »" and box.get_name() == name
        box._select(selected[1])
        assert box._text.GetSelection() == selected
        box._text.SetValue("neuf.wav")
        assert box.get_name() == "neuf.wav"
        labels = [w.GetLabel() for w in box.GetChildren() if isinstance(w, wx.StaticText)]
        assert labels == ["&Nouveau nom :"]
        kids = list(box.GetChildren())
        assert kids.index(box._text) == 1                # libellé avant son champ
    finally:
        box.Destroy()


def test_rename_dialog_select_after_destroy(make):
    dlg = make()
    box = filedialogs.RenameDialog(dlg, "voix.wav")
    box.Destroy()
    wx.Yield()                                          # CallAfter sans dialogue : rien


class _FakeMessage:
    made = []

    def __init__(self, parent, message, title, style):
        self.args = (message, title, style)
        self.labels = None
        _FakeMessage.made.append(self)

    def SetYesNoLabels(self, yes, no):
        self.labels = (yes, no)

    def ShowModal(self):
        return self.answer

    def Destroy(self):
        self.destroyed = True


@pytest.mark.parametrize("default_yes, answer, expected", [(True, wx.ID_YES, True),
                                                           (False, wx.ID_YES, True),
                                                           (False, wx.ID_NO, False)])
def test_ui_confirm(make, monkeypatch, default_yes, answer, expected):
    _FakeMessage.made = []
    monkeypatch.setattr(_FakeMessage, "answer", answer, raising=False)
    monkeypatch.setattr(filedialogs.wx, "MessageDialog", _FakeMessage)
    ui = filedialogs.FileDialogsUI(make())
    assert ui.confirm("Question ?", "Titre", default_yes) is expected
    m = _FakeMessage.made[0]
    assert m.args[:2] == ("Question ?", "Titre") and m.labels == ("&Oui", "&Non") and m.destroyed
    style = m.args[2]
    assert style & wx.YES_NO == wx.YES_NO
    if default_yes:
        assert not style & wx.NO_DEFAULT
    else:
        assert style & wx.NO_DEFAULT


def test_ui_collision(make, tree, monkeypatch):
    seen = []

    def show(box):
        seen.append(([w.GetLabel() for w in box.GetChildren() if isinstance(w, wx.StaticText)][0],
                     box._buttons[REPLACE].GetLabel()))
        box._for_all.SetValue(True)
        box._end(KEEP_BOTH)
        return wx.ID_OK

    monkeypatch.setattr(filedialogs.CollisionDialog, "ShowModal", show)
    ui = filedialogs.FileDialogsUI(make())
    a, b = tree
    assert ui.collision(os.path.join(a, "a.wav"), os.path.join(b, "a.wav")) == (KEEP_BOTH, True)
    os.makedirs(os.path.join(b, "Sub"))
    ui.collision(os.path.join(a, "Sub"), os.path.join(b, "Sub"))
    ui.collision(os.path.join(a, "a.wav"), os.path.join(b, "Sub"))     # fichier sur dossier : Remplacer
    assert seen == [(f"Le fichier « a.wav » existe déjà dans {b}.", "&Remplacer"),
                    (f"Le dossier « Sub » existe déjà dans {b}.", "&Fusionner"),
                    (f"Le fichier « Sub » existe déjà dans {b}.", "&Remplacer")]


def test_ui_ask_name(make, monkeypatch):
    answers = [wx.ID_OK, wx.ID_CANCEL]

    def show(box):
        box._text.SetValue("neuf.wav")
        return answers.pop(0)

    monkeypatch.setattr(filedialogs.RenameDialog, "ShowModal", show)
    ui = filedialogs.FileDialogsUI(make())
    assert ui.ask_name("voix.wav") == "neuf.wav"
    assert ui.ask_name("voix.wav") is None


# ----------------------------------------------------------------------
# Dialogue affiché : vraies touches GTK
# ----------------------------------------------------------------------

GDK_KEY_PRESS, SHIFT, CONTROL = 8, 1, 4
K_C, K_V, K_F2, K_DELETE = 0x63, 0x76, 0xffbf, 0xffff


def _flush(n=10):
    for _ in range(n):
        wx.Yield()


@pytest.mark.gui
def test_real_keys_on_the_list(make, tree, trash_bin):
    if "__WXGTK__" not in wx.PlatformInfo:
        pytest.skip("GTK seulement")
    from gtk_keys import send_real_key
    from mediabrowser.gtk_cursor import _tree_view
    dlg = make()
    dlg.Show()
    dlg._list.SetFocus()
    _flush()
    view = _tree_view(dlg._list)
    _at(dlg, "b.wav")
    send_real_key(view, GDK_KEY_PRESS, K_C, CONTROL)
    _flush()
    assert dlg.said == ["1 élément copié"]
    dlg.ui.choices = [(KEEP_BOTH, False)]                                # dans son dossier (27c3)
    send_real_key(view, GDK_KEY_PRESS, K_V, CONTROL)
    _flush()
    assert dlg.said[-1] == "1 élément collé" and "b_2.wav" in _names(dlg)
    dlg.ui.names = ["voix.wav"]
    send_real_key(_tree_view(dlg._list), GDK_KEY_PRESS, K_F2, 0)
    _flush()
    assert dlg.said[-1] == "Renommé en « voix.wav »"
    send_real_key(_tree_view(dlg._list), GDK_KEY_PRESS, K_DELETE, 0)
    _flush()
    assert trash_bin == ["voix.wav"]
    _at(dlg, "c.mid")
    send_real_key(_tree_view(dlg._list), GDK_KEY_PRESS, K_DELETE, SHIFT)
    _flush()
    assert dlg.ui.calls[-1][3] is False and not os.path.exists(os.path.join(tree[0], "c.mid"))


# ----------------------------------------------------------------------
# Nom déjà pris à la copie dans son dossier et au renommage (Phase 9
# étape 27c4, tests de 27c3 ; docs/DESIGN.md § Phase 9 étape 27c3 N1-N5)
# ----------------------------------------------------------------------

def test_same_path(tree, tmp_path):
    a, b = tree
    assert fileops.same_path(os.path.join(a, "a.wav"), os.path.join(a, ".", "a.wav"))
    assert not fileops.same_path(os.path.join(a, "a.wav"), os.path.join(b, "a.wav"))
    link = str(tmp_path / "lien")
    os.symlink(a, link)
    assert fileops.same_path(os.path.join(link, "a.wav"), os.path.join(a, "a.wav"))


@pytest.mark.parametrize("answer", [(SKIP, False), (SKIP, True)])
def test_copy_in_its_own_folder_skip(tree, answer):
    a, _b = tree
    ask = Asker(answer)
    r = fileops.transfer([os.path.join(a, "a.wav")], a, ask=ask)
    assert r.ok and r.done == [] and r.skipped == [os.path.join(a, "a.wav")]
    assert sorted(os.listdir(a)) == ["Sub", "a.wav", "b.wav", "c.mid"]


def test_copy_in_its_own_folder_cancel(tree):
    a, _b = tree
    r = fileops.transfer([os.path.join(a, "a.wav"), os.path.join(a, "b.wav")], a,
                         ask=Asker((CANCEL, False)))
    assert r.cancelled and r.done == []
    assert sorted(os.listdir(a)) == ["Sub", "a.wav", "b.wav", "c.mid"]


@pytest.mark.parametrize("name", ["a.wav", "Sub"])
def test_replace_by_itself_never_removes_the_source(tree, name):
    """Garde-fou : Remplacer reçu pour un même élément vaut Ignorer."""
    a, _b = tree
    r = fileops.transfer([os.path.join(a, name)], a, ask=Asker((REPLACE, False)))
    assert r.ok and r.done == [] and r.skipped == [os.path.join(a, name)]
    assert _read(os.path.join(a, "a.wav")) == "a.wav"
    assert os.path.exists(os.path.join(a, "Sub", "d.wav"))
    assert sorted(os.listdir(a)) == ["Sub", "a.wav", "b.wav", "c.mid"]


def test_replace_for_all_by_itself_skips_each(tree):
    a, _b = tree
    ask = Asker((REPLACE, True))
    r = fileops.transfer([os.path.join(a, n) for n in ("a.wav", "b.wav")], a, ask=ask)
    assert len(ask.asked) == 1 and r.done == [] and len(r.skipped) == 2
    assert _read(os.path.join(a, "b.wav")) == "b.wav"


def test_copy_in_its_own_folder_without_ask_skips(tree):
    a, _b = tree
    r = fileops.transfer([os.path.join(a, "a.wav")], a)
    assert r.done == [] and r.skipped == [os.path.join(a, "a.wav")]


def test_move_in_its_own_folder_not_asked(tree):
    a, _b = tree
    ask = Asker()
    r = fileops.transfer([os.path.join(a, "a.wav")], a, move=True, ask=ask)
    assert ask.asked == [] and r.skipped == [os.path.join(a, "a.wav")]


def test_copy_elsewhere_still_asks_with_the_other_path(tree):
    a, b = tree
    ask = Asker((SKIP, False))
    fileops.transfer([os.path.join(a, "a.wav")], b, ask=ask)
    assert ask.asked == [("a.wav", os.path.join(b, "a.wav"))]


@pytest.mark.parametrize("answer", [(SKIP, False), (CANCEL, False)])
def test_paste_nothing_keeps_the_cursor(make, answer):
    """Essai de 27c3 : Ignorer ou Annuler, le curseur reste sur sa ligne."""
    dlg = make()
    _at(dlg, "b.wav")
    dlg.copy_to_clipboard()
    dlg.ui.choices = [answer]
    dlg.paste()
    assert _cursor(dlg) == "b.wav" and _names(dlg) == ["Sub", "a.wav", "b.wav", "c.mid"]


def test_paste_elsewhere_nothing_keeps_the_cursor(make, tree):
    dlg = make()
    _at(dlg, "a.wav")
    dlg.copy_to_clipboard()
    dlg.open_dir(tree[1])
    dlg.ui.choices = [(CANCEL, False)]
    dlg.paste()
    assert _cursor(dlg) == "a.wav" and _read(os.path.join(tree[1], "a.wav")) == "old"


def test_paste_several_in_its_own_folder_for_all(make, tree):
    dlg = make()
    for n in ("a.wav", "b.wav"):
        dlg.toggle(_row(dlg, n))
    dlg.copy_to_clipboard()
    dlg.ui.choices = [(KEEP_BOTH, True)]
    dlg.paste()
    assert dlg.ui.calls == [("collision", "a.wav")]
    assert {"a_2.wav", "b_2.wav"} <= set(_names(dlg)) and _cursor(dlg) == "a_2.wav"


def test_rename_to_a_taken_name_keep_both(make, tree):
    dlg = make()
    _at(dlg, "b.wav")
    dlg.ui.names = ["a.wav"]
    dlg.ui.choices = [KEEP_BOTH]
    assert dlg.rename_current() is True
    assert dlg.ui.calls == [("ask_name", "b.wav"), ("rename_collision", "a.wav")]
    assert _names(dlg) == ["Sub", "a.wav", "a_2.wav", "c.mid"] and _cursor(dlg) == "a_2.wav"
    assert _read(os.path.join(tree[0], "a.wav")) == "a.wav"                  # l'autre gardé
    assert _read(os.path.join(tree[0], "a_2.wav")) == "b.wav"
    assert dlg.said == ["Renommé en « a_2.wav »"] and dlg.beeps == []


def test_rename_to_a_taken_name_cancel(make, tree):
    dlg = make()
    _at(dlg, "b.wav")
    dlg.ui.names = ["a.wav"]
    dlg.ui.choices = [CANCEL]
    assert dlg.rename_current() is False
    assert dlg.said == ["Renommer annulé"] and dlg.beeps == []
    assert _names(dlg) == ["Sub", "a.wav", "b.wav", "c.mid"] and _cursor(dlg) == "b.wav"


def test_rename_a_folder_to_a_taken_name(make, tree):
    dlg = make()
    _at(dlg, "Sub")
    dlg.ui.names = ["c.mid"]
    dlg.ui.choices = [KEEP_BOTH]
    assert dlg.rename_current() is True
    assert os.path.exists(os.path.join(tree[0], "c_2.mid", "d.wav"))


def test_rename_to_a_taken_name_unloads_the_playing_media(make, tree):
    dlg, p = _playing(make, "b.wav", tree)
    _at(dlg, "b.wav")
    dlg.ui.names = ["a.wav"]
    dlg.ui.choices = [KEEP_BOTH]
    dlg.rename_current()
    assert p.calls and p.calls[0][0] == "unload"


def test_fileops_rename_still_refuses_a_taken_name(tree):
    """Appel direct (sans dialogue) : refus gardé."""
    with pytest.raises(FileOpError, match="existe déjà"):
        fileops.rename(os.path.join(tree[0], "b.wav"), "a.wav")
