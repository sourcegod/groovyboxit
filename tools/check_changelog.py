#!/usr/bin/env python3
"""
    File: tools/check_changelog.py
    Vérifie le fichier ./changeLog (Phase 9 étape 8h1, docs/DESIGN.md
    § Phase 9 étape 8a, C5) :
    - chaque tag git d'étape (`Phase_N_Etape_M_…` ou `vX.Y_Phase_N_Etape_M_…`)
      a son entrée `## Phase N étape M — …` ;
    - pas d'entrée en double ;
    - les entrées vont de la plus récente à la plus ancienne : phases
      décroissantes, étapes décroissantes dans une phase, les entrées sans
      numéro d'étape (`## Phase N — …` : Phase 1, spécifications) après
      les étapes numérotées de leur phase ;
    - chaque entrée est sous le titre de sa phase (`# Phase N — …`) ;
    - chaque entrée commence par sa ligne de repères (date AAAA-MM-JJ) ;
    - (Phase 9 étape 10c1, § 10a L4) une entrée d'étape taguée nomme son
      tag dans ses repères (`…`, l'un d'eux s'il y en a plusieurs) ; un
      tag nommé existe et est bien celui de l'étape — l'entrée la plus
      récente peut nommer un tag pas encore posé (écrit à la clôture) :
      simple note « tag à poser » ; aucun repère ne dit « clôture » (dernier
      commit inconnu, la forme d'avant les entrées sans commit).

    Les étapes sans tag (Phase 2 étape 3…) peuvent avoir leur entrée : seul
    le manque d'une entrée pour un tag est signalé. Sans aucun tag (pas de
    git) : rien n'est exigé des tags.

    Code de sortie : 0 si tout va bien, 1 sinon (problèmes listés).

    Usage:
        python3 tools/check_changelog.py
        python3 tools/check_changelog.py --root /autre/dépôt

    Date: Sun, 29/11/2026
    Author: Coolbrother
"""

import argparse
import os
import re
import subprocess
import sys

CHANGELOG = "changeLog"

TAG_RE   = re.compile(r"^(?:v\d+\.\d+_)?Phase_(\d+)_Etape_(\d+)_")
PHASE_RE = re.compile(r"^# Phase (\d+) — \S")
ENTRY_RE = re.compile(r"^## Phase (\d+)(?: étape (\d+))? — \S")
DATE_RE  = re.compile(r"^\d{4}-\d{2}-\d{2} · ")
NAME_RE  = re.compile(r"`([^`]+)`")


class Entry:
    """Entrée du changeLog : phase, étape (None sans numéro), ligne (1…),
    phase du titre `# Phase N` au-dessus (None s'il n'y en a pas),
    ligne de repères (première ligne non vide qui suit), repères entiers
    (ces lignes jusqu'à la ligne vide, réunies : ils tiennent parfois sur
    deux lignes)."""

    __slots__ = ("phase", "step", "line", "section", "marks", "marks_text")

    def __init__(self, phase, step, line, section, marks, marks_text=None):
        self.phase, self.step, self.line = phase, step, line
        self.section, self.marks = section, marks
        self.marks_text = marks if marks_text is None else marks_text

    def named_tags(self):
        """Noms entre accents graves des repères (les tags nommés)."""
        return NAME_RE.findall(self.marks_text)

    def label(self):
        return f"Phase {self.phase}" + (f" étape {self.step}" if self.step else "")


def entries(text):
    """Entrées du changeLog, dans l'ordre du fichier."""
    out = []
    section = None
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = PHASE_RE.match(line)
        if m:
            section = int(m.group(1))
            continue
        m = ENTRY_RE.match(line)
        if m:
            block = []
            for l in lines[i + 1:]:
                if l.strip():
                    block.append(l.strip())
                elif block:
                    break
            marks = block[0] if block else ""
            if not DATE_RE.match(marks):
                block = block[:1]
            step = int(m.group(2)) if m.group(2) else None
            out.append(Entry(int(m.group(1)), step, i + 1, section, marks, " ".join(block)))
    return out


def step_tags(names):
    """{(phase, étape): [tags]} des tags d'étape parmi names."""
    out = {}
    for name in names:
        m = TAG_RE.match(name)
        if m:
            out.setdefault((int(m.group(1)), int(m.group(2))), []).append(name)
    return out


def git_tags(root):
    """Tags du dépôt (git tag) ; [] si git manque ou échoue."""
    try:
        res = subprocess.run(["git", "-C", root, "tag"], capture_output=True,
                             text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return []
    return [t for t in res.stdout.splitlines() if t.strip()]


def _key(entry):
    """Clé d'ordre : plus grande = plus récente ; une entrée sans numéro
    d'étape vient après (plus ancienne que) les étapes de sa phase."""
    return (entry.phase, entry.step if entry.step is not None else 0)


def check(text, tags):
    """Problèmes du changeLog (liste de phrases ; vide = tout va bien)."""
    problems = []
    found = entries(text)
    seen = {}
    for e in found:
        if e.step is None:
            continue
        key = (e.phase, e.step)
        if key in seen:
            problems.append(f"ligne {e.line} : {e.label()} en double "
                            f"(déjà ligne {seen[key]})")
        else:
            seen[key] = e.line
    for (phase, step), names in sorted(step_tags(tags).items(), reverse=True):
        if (phase, step) not in seen:
            problems.append(f"Phase {phase} étape {step} : pas d'entrée "
                            f"(tag {', '.join(sorted(names))})")
    for prev, cur in zip(found, found[1:]):
        if _key(cur) > _key(prev) or (_key(cur) == _key(prev) and cur.step is not None):
            problems.append(f"ligne {cur.line} : {cur.label()} après {prev.label()} "
                            f"(ordre : la plus récente en haut)")
    for e in found:
        if e.section != e.phase:
            where = f"sous « # Phase {e.section} »" if e.section else "avant tout titre de phase"
            problems.append(f"ligne {e.line} : {e.label()} {where}")
        if not DATE_RE.match(e.marks):
            problems.append(f"ligne {e.line} : {e.label()} sans ligne de repères "
                            f"(« AAAA-MM-JJ · … »)")
            continue
        if "clôture" in e.marks_text:
            problems.append(f"ligne {e.line} : {e.label()} : « clôture » dans les repères "
                            f"(dernier commit inconnu : date et tag seulement)")
    problems += _tag_problems(found, tags)
    return problems


def _tag_problems(found, tags):
    """Tags des repères (L4) ; rien sans aucun tag (pas de git)."""
    if not tags:
        return []
    problems = []
    known = set(tags)
    by_step = step_tags(tags)
    for n, e in enumerate(found):
        named = e.named_tags()
        for name in named:
            m = TAG_RE.match(name)
            if m and (int(m.group(1)), int(m.group(2))) != (e.phase, e.step):
                problems.append(f"ligne {e.line} : {e.label()} nomme le tag {name} "
                                f"d'une autre étape")
            elif name not in known and not (n == 0 and m):    # plus récente : note
                problems.append(f"ligne {e.line} : {e.label()} nomme le tag {name}, "
                                f"qui n'existe pas")
        own = by_step.get((e.phase, e.step)) if e.step is not None else None
        if own and not set(own) & set(named):
            problems.append(f"ligne {e.line} : {e.label()} ne nomme pas son tag "
                            f"({', '.join(sorted(own))})")
    return problems


def notes(text, tags):
    """Remarques sans échec : le tag nommé par l'entrée la plus récente,
    pas encore posé (écrit à la clôture, posé ensuite par l'utilisateur)."""
    found = entries(text)
    if not tags or not found:
        return []
    first = found[0]
    return [f"{first.label()} : tag à poser : {name}" for name in first.named_tags()
            if name not in set(tags) and TAG_RE.match(name)
            and (int(TAG_RE.match(name).group(1)), int(TAG_RE.match(name).group(2)))
            == (first.phase, first.step)]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Vérifie que ./changeLog a une entrée par tag d'étape, dans l'ordre.")
    parser.add_argument("--root", default=os.path.join(os.path.dirname(__file__), ".."),
                        help="racine du dépôt (défaut : parent de tools/)")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)
    path = os.path.join(root, CHANGELOG)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        print(f"changeLog introuvable : {e}", file=sys.stderr)
        return 1
    tags = git_tags(root)
    problems = check(text, tags)
    if problems:
        print(f"changeLog : {len(problems)} problème(s)")
        for p in problems:
            print(f"  - {p}")
        return 1
    n_tags = sum(len(v) for v in step_tags(tags).values())
    print(f"changeLog à jour : {len(entries(text))} entrées, {n_tags} tags d'étape.")
    for note in notes(text, tags):
        print(f"  note : {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
