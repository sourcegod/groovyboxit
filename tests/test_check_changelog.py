#python3
"""
    File: tests/test_check_changelog.py
    Tests de tools/check_changelog.py (Phase 9 étape 8i1, tests de 8h1,
    docs/DESIGN.md § Phase 9 étape 8a C5) : lecture des entrées (avec ou
    sans numéro d'étape, phase du titre, ligne de repères), tags d'étape
    (Phase_N_Etape_M, vX.Y_Phase_N_Etape_M), problèmes signalés (tag sans
    entrée, doublon, ordre, mauvaise phase, repères absents), étape sans
    tag permise ; main sur un faux dépôt git (--root), codes de sortie ; le
    vrai changeLog du dépôt.
    Phase 9 étape 10d1 (tests de 10c1, § 10a L4) : repères sur deux lignes,
    « clôture » refusé, étape taguée qui nomme son tag (l'un d'eux), tag
    d'une autre étape, tag inexistant, entrée la plus récente et son tag à
    poser (note, main), sans aucun tag rien d'exigé.
    Date: Sun, 29/11/2026
    Author: Coolbrother
"""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import check_changelog as cc

ROOT = os.path.join(os.path.dirname(__file__), "..")


# ---------------------------------------------------------------------------
# Faux changeLog
# ---------------------------------------------------------------------------

TAG_OF = {(3, 2): "Phase_3_Etape_2_X_Complet", (3, 1): "Phase_3_Etape_1_Complet",
          (2, 2): "v1.0_Phase_2_Etape_2_Complet", (2, 1): "v0.9_Phase_2_Etape_1_Complet"}


def _entry(phase, step=None, title="Titre", marks=True, tag=None):
    """Entrée ; tag : celui de TAG_OF par défaut (« sans tag » s'il n'y en
    a pas), "" pour aucun nom dans les repères."""
    head = f"## Phase {phase}" + (f" étape {step}" if step else "") + f" — {title}"
    lines = [head, ""]
    if tag is None:
        tag = TAG_OF.get((phase, step))
    if marks:
        lines.append(f"2026-11-29 · tag `{tag}` · commits a … b" if tag
                     else "2026-11-29 · sans tag · commits a … b")
    lines += ["", "### Ajouté", "- Quelque chose.", ""]
    return "\n".join(lines)


def _log(*phases):
    """phases : (numéro, [étapes, None = sans numéro]) dans l'ordre voulu."""
    parts = ["# changeLog — GroovyboxIt", "", "En-tête.", ""]
    for phase, steps in phases:
        parts += [f"# Phase {phase} — Nom", ""]
        parts += [_entry(phase, s) for s in steps]
    return "\n".join(parts) + "\n"


GOOD = _log((3, [2, 1]), (2, [3, 2, 1, None]), (1, [None, None]))
TAGS = ["Phase_3_Etape_2_X_Complet", "Phase_3_Etape_1_Complet",
        "v1.0_Phase_2_Etape_2_Complet", "v0.9_Phase_2_Etape_1_Complet",
        "v0.1_Simple_Interface", "v0.4_Specs"]


# ---------------------------------------------------------------------------
# Lecture
# ---------------------------------------------------------------------------

def test_entries_read():
    found = cc.entries(GOOD)
    assert [(e.phase, e.step, e.section) for e in found] == [
        (3, 2, 3), (3, 1, 3), (2, 3, 2), (2, 2, 2), (2, 1, 2), (2, None, 2),
        (1, None, 1), (1, None, 1)]
    assert all(e.marks.startswith("2026-11-29 · ") for e in found)
    assert found[0].line == GOOD.splitlines().index("## Phase 3 étape 2 — Titre") + 1
    assert [e.label() for e in found[4:6]] == ["Phase 2 étape 1", "Phase 2"]


def test_headings_need_the_dash_and_a_title():
    text = "# Phase 1 — A\n\n## Phase 1 étape 1 Titre\n\n## Phase 1 étape 2 — \n\n### Phase 1\n"
    assert cc.entries(text) == []


def test_entry_before_any_phase_title():
    (e,) = cc.entries(_entry(4, 1))
    assert e.section is None


def test_step_tags():
    got = cc.step_tags(TAGS + ["Phase_8_Etape_14_A_Complet", "Phase_8_Etape_14_B_Complet",
                               "Phase_X_Etape_1", "phase_1_etape_1_x"])
    assert got == {(3, 2): ["Phase_3_Etape_2_X_Complet"], (3, 1): ["Phase_3_Etape_1_Complet"],
                   (2, 2): ["v1.0_Phase_2_Etape_2_Complet"],
                   (2, 1): ["v0.9_Phase_2_Etape_1_Complet"],
                   (8, 14): ["Phase_8_Etape_14_A_Complet", "Phase_8_Etape_14_B_Complet"]}


# ---------------------------------------------------------------------------
# Problèmes
# ---------------------------------------------------------------------------

def test_good_changelog_has_no_problem():
    assert cc.check(GOOD, TAGS) == []


def test_step_without_tag_is_allowed():
    """Phase 2 étape 3 sans tag : son entrée est permise."""
    assert (2, 3) not in cc.step_tags(TAGS)
    assert (2, 3) in [(e.phase, e.step) for e in cc.entries(GOOD)]
    assert cc.check(GOOD, TAGS) == []


def test_tag_without_entry():
    text = _log((3, [2]), (2, [2, 1]))
    assert cc.check(text, TAGS) == ["Phase 3 étape 1 : pas d'entrée (tag Phase_3_Etape_1_Complet)"]


def test_two_tags_without_entry_named_together():
    text = _log((8, [13]))
    p = cc.check(text, ["Phase_8_Etape_14_A_Complet", "Phase_8_Etape_14_B_Complet"])
    assert p == ["Phase 8 étape 14 : pas d'entrée (tag Phase_8_Etape_14_A_Complet, "
                 "Phase_8_Etape_14_B_Complet)"]


def test_duplicate():
    text = _log((3, [2, 2, 1]))
    p = cc.check(text, [])
    assert p[0].endswith("Phase 3 étape 2 en double (déjà ligne %d)"
                         % cc.entries(text)[0].line)
    assert any("ordre" in x for x in p)


@pytest.mark.parametrize("phases, where", [
    (((3, [1, 2]),), "Phase 3 étape 2 après Phase 3 étape 1"),
    (((2, [1]), (3, [1])), "Phase 3 étape 1 après Phase 2 étape 1"),
    (((2, [None, 1]),), "Phase 2 étape 1 après Phase 2"),
])
def test_order_newest_first(phases, where):
    text = _log(*phases)
    assert any(where in x and "la plus récente en haut" in x for x in cc.check(text, []))


def test_unnumbered_entries_may_follow_each_other():
    assert cc.check(_log((1, [None, None, None])), []) == []


def test_entry_under_the_wrong_phase():
    text = GOOD.replace("# Phase 2 — Nom", "# Phase 3 — Autre", 1)
    p = cc.check(text, TAGS)
    assert len(p) == 4 and all("sous « # Phase 3 »" in x for x in p)
    p = cc.check(_entry(4, 1), [])
    assert p == ["ligne 1 : Phase 4 étape 1 avant tout titre de phase"]


def test_marks_line_required():
    text = "# Phase 2 — Nom\n\n" + _entry(2, 1, marks=False)
    p = cc.check(text, [])
    assert p == ["ligne 3 : Phase 2 étape 1 sans ligne de repères (« AAAA-MM-JJ · … »)"]
    bad = GOOD.replace("2026-11-29 · tag", "29/11/2026 · tag", 1)
    assert len(cc.check(bad, TAGS)) == 1


# ---------------------------------------------------------------------------
# Tags des repères (Phase 9 étape 10d1, tests de 10c1, § 10a L4)
# ---------------------------------------------------------------------------

def _first(text):
    return cc.entries(text)[0]


def test_marks_on_two_lines_are_read_whole():
    text = ("# Phase 8 — Nom\n\n## Phase 8 étape 14 — Titre\n\n"
            "2026-11-16 · tags `Phase_8_Etape_14_A_Complet`,\n"
            "`Phase_8_Etape_14_B_Complet` · commits a … b\n\n### Ajouté\n- `pas_un_tag`\n")
    e = _first(text)
    assert e.marks == "2026-11-16 · tags `Phase_8_Etape_14_A_Complet`,"
    assert e.marks_text.endswith("`Phase_8_Etape_14_B_Complet` · commits a … b")
    assert e.named_tags() == ["Phase_8_Etape_14_A_Complet", "Phase_8_Etape_14_B_Complet"]
    assert cc.check(text, ["Phase_8_Etape_14_A_Complet", "Phase_8_Etape_14_B_Complet"]) == []


def test_without_marks_line_the_body_is_not_read_as_marks():
    text = "# Phase 2 — Nom\n\n## Phase 2 étape 1 — T\n\n### Ajouté\n- `v0.9_Phase_2_Etape_1_Complet`\n"
    e = _first(text)
    assert e.marks == "### Ajouté" and e.named_tags() == []


def test_closure_word_is_refused_in_the_marks():
    text = GOOD.replace("tag `Phase_3_Etape_1_Complet` · commits a … b",
                        "tag `Phase_3_Etape_1_Complet` · commits a … clôture 1j1", 1)
    p = cc.check(text, TAGS)
    assert len(p) == 1 and "Phase 3 étape 1 : « clôture » dans les repères" in p[0]
    two = GOOD.replace("tag `Phase_3_Etape_1_Complet` · commits a … b",
                       "tag `Phase_3_Etape_1_Complet` ·\ncommits a … clôture 1j1", 1)
    assert len(cc.check(two, TAGS)) == 1                     # aussi sur la 2e ligne


def test_new_marks_without_commits_are_fine():
    text = GOOD.replace("tag `Phase_3_Etape_2_X_Complet` · commits a … b",
                        "tag `Phase_3_Etape_2_X_Complet`", 1)
    assert cc.check(text, TAGS) == []


def test_tagged_step_must_name_its_tag():
    text = _log((3, [2, 1]), (2, [2, 1]))
    text = text.replace("tag `Phase_3_Etape_1_Complet`", "sans tag", 1)
    p = cc.check(text, TAGS)
    assert p == ["ligne %d : Phase 3 étape 1 ne nomme pas son tag (Phase_3_Etape_1_Complet)"
                 % cc.entries(text)[1].line]


def test_one_of_several_tags_is_enough():
    text = "# Phase 8 — N\n\n" + _entry(8, 14, tag="Phase_8_Etape_14_B_Complet")
    assert cc.check(text, ["Phase_8_Etape_14_A_Complet", "Phase_8_Etape_14_B_Complet"]) == []


def test_tag_of_another_step():
    text = GOOD.replace("tag `Phase_3_Etape_1_Complet`", "tag `Phase_3_Etape_2_X_Complet`", 1)
    p = cc.check(text, TAGS)
    assert any("Phase 3 étape 1 nomme le tag Phase_3_Etape_2_X_Complet d'une autre étape" in x
               for x in p)
    assert any("Phase 3 étape 1 ne nomme pas son tag" in x for x in p) and len(p) == 2


@pytest.mark.parametrize("old, new", [
    ("tag `Phase_3_Etape_1_Complet`", "tag `Phase_3_Etape_1_Complet` · `Phase_3_Etape_1_Bis`"),
    ("tag `Phase_3_Etape_1_Complet`", "tag `Phase_3_Etape_1_Complet` · `v0.9_Foo`"),
])
def test_older_entry_naming_a_missing_tag(old, new):
    p = cc.check(GOOD.replace(old, new, 1), TAGS)
    assert len(p) == 1 and "qui n'existe pas" in p[0] and "Phase 3 étape 1" in p[0]


def _newest(tag):
    """GOOD avec une entrée Phase 3 étape 3 en tête, qui nomme tag."""
    return GOOD.replace("# Phase 3 — Nom\n\n", "# Phase 3 — Nom\n\n" + _entry(3, 3, tag=tag), 1)


def test_newest_entry_may_name_its_tag_not_yet_set():
    text = _newest("Phase_3_Etape_3_Nouveau_Complet")
    assert cc.check(text, TAGS) == []
    assert cc.notes(text, TAGS) == ["Phase 3 étape 3 : tag à poser : Phase_3_Etape_3_Nouveau_Complet"]
    assert cc.notes(text, TAGS + ["Phase_3_Etape_3_Nouveau_Complet"]) == []     # posé


@pytest.mark.parametrize("tag, why", [
    ("faute_de_frappe", "qui n'existe pas"),                 # pas un tag d'étape
    ("Phase_3_Etape_4_Complet", "d'une autre étape"),
])
def test_newest_entry_naming_a_wrong_tag(tag, why):
    text = _newest(tag)
    p = cc.check(text, TAGS)
    assert len(p) == 1 and why in p[0] and "Phase 3 étape 3" in p[0]
    assert cc.notes(text, TAGS) == []


def test_without_any_tag_nothing_is_required_of_the_tags():
    text = _newest("Phase_3_Etape_3_X").replace("tag `Phase_3_Etape_1_Complet`", "tag `x`", 1)
    assert cc.check(text, []) == [] and cc.notes(text, []) == []


def test_notes_without_entries():
    assert cc.notes("# changeLog\n", TAGS) == []


# ---------------------------------------------------------------------------
# main sur un faux dépôt git
# ---------------------------------------------------------------------------

def _git(root, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, env=env)


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    (tmp_path / "changeLog").write_text(GOOD, encoding="utf-8")
    _git(tmp_path, "add", "changeLog")
    _git(tmp_path, "commit", "-q", "-m", "x")
    for t in TAGS:
        _git(tmp_path, "tag", t)
    return tmp_path


def test_git_tags(repo):
    assert sorted(cc.git_tags(str(repo))) == sorted(TAGS)
    assert cc.git_tags(str(repo / "absent")) == []


def test_main_ok(repo, capsys):
    assert cc.main(["--root", str(repo)]) == 0
    assert capsys.readouterr().out == "changeLog à jour : 8 entrées, 4 tags d'étape.\n"


def test_main_reports_problems(repo, capsys):
    _git(repo, "tag", "Phase_4_Etape_1_Nouveau")
    assert cc.main(["--root", str(repo)]) == 1
    out = capsys.readouterr().out
    assert out.startswith("changeLog : 1 problème(s)\n")
    assert "  - Phase 4 étape 1 : pas d'entrée (tag Phase_4_Etape_1_Nouveau)" in out


def test_main_prints_the_tag_to_set(repo, capsys):
    (repo / "changeLog").write_text(_newest("Phase_3_Etape_3_Nouveau_Complet"), encoding="utf-8")
    assert cc.main(["--root", str(repo)]) == 0
    assert capsys.readouterr().out == (
        "changeLog à jour : 9 entrées, 4 tags d'étape.\n"
        "  note : Phase 3 étape 3 : tag à poser : Phase_3_Etape_3_Nouveau_Complet\n")


def test_main_without_changelog(tmp_path, capsys):
    assert cc.main(["--root", str(tmp_path)]) == 1
    assert "changeLog introuvable" in capsys.readouterr().err


def test_main_without_git(tmp_path, capsys):
    (tmp_path / "changeLog").write_text(GOOD, encoding="utf-8")
    assert cc.main(["--root", str(tmp_path)]) == 0                  # pas de tags : rien à exiger
    assert "0 tags d'étape" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Le vrai changeLog
# ---------------------------------------------------------------------------

def test_real_changelog_is_up_to_date():
    text = open(os.path.join(ROOT, "changeLog"), encoding="utf-8").read()
    tags = cc.git_tags(ROOT)
    assert cc.check(text, tags) == []
    found = cc.entries(text)
    assert len(found) >= 112 and found[0].phase >= 9
    assert (found[-1].phase, found[-1].step) == (1, None)
    assert not any("clôture" in e.marks_text for e in found)    # Phase 9 étape 10b1
