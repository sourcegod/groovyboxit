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

def _entry(phase, step=None, title="Titre", marks=True):
    head = f"## Phase {phase}" + (f" étape {step}" if step else "") + f" — {title}"
    lines = [head, ""]
    if marks:
        lines.append("2026-11-29 · tag `x` · commits a … b")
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
