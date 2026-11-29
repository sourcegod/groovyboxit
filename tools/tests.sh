#!/usr/bin/env bash
# Tests en trois niveaux (Phase 8 étape 17b1, docs/DESIGN.md § Phase 8 étape 17a T5).
#
#   tools/tests.sh -b, --basic [fichiers ou motifs pytest…]
#       les tests liés à la modification ; sans argument : les derniers en échec
#       (--lf), sinon rien.  À chaque petite modification.
#   tools/tests.sh -i, --intermediate [options pytest…]
#       toute la suite sauf les marques slow, audio et gui.  À chaque étape.
#   tools/tests.sh -a, --advanced [options pytest…]
#       toute la suite, avec le garde-fou des tests lents non marqués, en trois
#       passages : A tout sauf audio et menus GTK, en parallèle ; M les vrais
#       menus GTK (marque gtk_menus), seuls et en série ; B les tests audio.
#       Avant chaque commit et à chaque clôture.
#   tools/tests.sh -h, --help
#       cette aide (aussi sans argument).
#
# Les options qui suivent le niveau sont passées à pytest (par exemple -x
# pour s'arrêter au premier échec).  Anciennes formes encore acceptées :
# b / basique, i / intermediaire, a / avance (Phase 8 étape 20e2).
# Intermédiaire et Avancé tournent en parallèle, un processus par cœur
# PHYSIQUE (pytest-xdist, Phase 8 étapes 17c1, 17d2) ; les tests audio (temps
# réel) ne sont jamais mêlés aux autres : ils échouaient au hasard quand les
# tests qui calculent prenaient la machine.  TESTS_SERIE=1 force la série ;
# sans pytest-xdist installé, la série est prise d'office.
# Mémoire (Phase 8 étape 20e2) : un processus ne rend jamais la mémoire des
# fichiers qu'il a passés (vraies fenêtres principales, FluidSynth, sfizz :
# environ 300 Mo chacune) ; au niveau Avancé, 4 processus montaient à 2 Go
# chacun et la machine (7,8 Go) s'est bloquée.  Le nombre de processus est
# donc aussi borné par la mémoire disponible : (disponible − réserve) / coût
# d'un processus, au moins 1.  Réglages : TESTS_RESERVE_MO (1536),
# TESTS_MO_AVANCE (900), TESTS_MO_INTERMEDIAIRE (768).  Depuis 20e3, les
# fenêtres détruites sont vraiment supprimées après chaque test
# (tests/conftest.py) : ≈ 600 Mo par processus au lieu de 2 Go.
# Écran virtuel (Phase 9 étape 1d1) : les tests ouvrent de vrais menus GTK,
# qui prennent le clavier et la souris de tout le bureau ; la machine s'est
# gelée pendant un niveau Avancé.  Avec xvfb-run (paquet xvfb), toute la
# suite tourne sur un écran virtuel, loin du bureau ; TESTS_XVFB=0 l'évite.
# Menus GTK à part (Phase 9 étape 6g4) : tous les processus parallèles
# partagent cet écran ; un menu ouvert par l'un prend le clavier et la souris
# de tout l'écran, et les tests de menus échouaient au hasard selon les
# fenêtres des autres (« GDK_IS_WINDOW » faux).  Au niveau Avancé, les tests
# marqués gtk_menus passent donc seuls, en série, après le passage A.
set -u
cd "$(dirname "$0")/.." || exit 2

# Accessibilité coupée pour les tests (Phase 9 étape 1e1) : même sous Xvfb,
# chaque fenêtre de test se déclarait sur le bus d'accessibilité du bureau ;
# Orca recevait les événements de milliers de fenêtres et de menus et
# montait à 100 % du processeur (machine ralentie, peut-être le gel de 1d1).
export NO_AT_BRIDGE=1 GTK_A11Y=none

if [ "${TESTS_XVFB:-1}" != 0 ] && [ -z "${TESTS_XVFB_ACTIF:-}" ] \
        && command -v xvfb-run > /dev/null; then
    export TESTS_XVFB_ACTIF=1
    exec xvfb-run -a -s "-screen 0 1280x1024x24" "$0" "$@"
fi

usage() {
    sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'
}

# Cœurs physiques (les fils de l'hyperthreading partagent un cœur : 4 processus
# allaient aussi vite que 8, avec deux fois moins de travail, 17d2)
coeurs=$(python3 - <<'PY'
import os
try:
    ids = set()
    phys = core = None
    for line in open("/proc/cpuinfo"):
        key, _, val = line.partition(":")
        key = key.strip()
        if key == "physical id":
            phys = val.strip()
        elif key == "core id":
            core = val.strip()
        elif not line.strip() and core is not None:
            ids.add((phys, core))
            phys = core = None
    if core is not None:
        ids.add((phys, core))
    print(len(ids) or os.cpu_count() or 1)
except OSError:
    print(os.cpu_count() or 1)
PY
)

niveau="${1:-}"
[ $# -gt 0 ] && shift

# Processus permis par la mémoire disponible pour un coût par processus (Mo)
processus_memoire() {
    local cout=$1 dispo reserve=${TESTS_RESERVE_MO:-1536}
    dispo=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo 2>/dev/null)
    if [ -z "$dispo" ]; then
        echo "$coeurs"
        return
    fi
    local n=$(( (dispo - reserve) / cout ))
    [ "$n" -lt 1 ] && n=1
    [ "$n" -gt "$coeurs" ] && n=$coeurs
    echo "$n"
}

# niveau : options standard (-b / --basic…), anciennes formes acceptées
case "$niveau" in
    -b|--basic|basique|b)                         niveau=basique ;;
    -i|--intermediate|intermediaire|intermédiaire|i) niveau=intermediaire ;;
    -a|--advanced|avance|avancé|a)                niveau=avance ;;
    -h|--help|"")                                 usage; exit 0 ;;
    *)  echo "tests.sh : option inconnue : $niveau" >&2
        usage >&2
        exit 2 ;;
esac

case "$niveau" in
    avance)                           cout=${TESTS_MO_AVANCE:-900} ;;
    *)                                cout=${TESTS_MO_INTERMEDIAIRE:-768} ;;
esac
processus=$(processus_memoire "$cout")
dispo_mo=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo 2>/dev/null)

# options du parallèle : vide en série (ou un seul processus permis)
parallele=()
if [ "${TESTS_SERIE:-0}" != "1" ] && [ "$processus" -gt 1 ] \
        && python3 -c "import xdist" 2>/dev/null; then
    parallele=(-n "$processus" --dist worksteal)
fi
# passage B de l'Avancé (28 tests audio, peu de mémoire) : coût de l'Intermédiaire
parallele_b=("${parallele[@]}")
if [ ${#parallele[@]} -gt 0 ]; then
    parallele_b=(-n "$(processus_memoire "${TESTS_MO_INTERMEDIAIRE:-768}")" --dist worksteal)
fi

case "$niveau" in
    basique)
        if [ $# -gt 0 ]; then
            exec python3 -m pytest -q "$@"
        fi
        # derniers échecs qui existent encore (le cache de pytest garde aussi
        # ceux de tests renommés ou supprimés : --lf relancerait alors tout)
        mapfile -t echecs < <(python3 - <<'PY'
import json, subprocess, sys
try:
    failed = json.load(open(".pytest_cache/v/cache/lastfailed"))
except (OSError, ValueError):
    failed = {}
if failed:
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q",
                          "-p", "no:cacheprovider"], capture_output=True, text=True).stdout
    known = {l.strip() for l in out.splitlines() if "::" in l}
    for nid in failed:
        if nid in known:
            print(nid)
PY
)
        if [ ${#echecs[@]} -eq 0 ]; then
            echo "Aucun test en échec à relancer : donner des fichiers de tests,"
            echo "par exemple  tools/tests.sh -b tests/test_song.py"
            exit 0
        fi
        exec python3 -m pytest -q "${echecs[@]}"
        ;;
    intermediaire)
        exec python3 -m pytest -q "${parallele[@]}" -m "not slow and not audio and not gui" "$@"
        ;;
    avance)
        if [ ${#parallele[@]} -eq 0 ]; then         # série : un seul passage
            echo "=== Avancé en série (${dispo_mo:-?} Mo disponibles) ==="
            exec python3 -m pytest -q --slow-guard "$@"
        fi
        echo "=== Avancé, passage A : tout sauf audio, en parallèle ($processus processus ;" \
             "$coeurs cœurs, ${dispo_mo:-?} Mo disponibles) ==="
        python3 -m pytest -q "${parallele[@]}" --slow-guard -m "not audio and not gtk_menus" "$@"
        code_a=$?
        [ $code_a -eq 5 ] && code_a=0               # 5 : aucun test choisi (-k…)
        echo "=== Avancé, passage M : vrais menus GTK, seuls et en série (6g4) ==="
        python3 -m pytest -q --slow-guard -m "gtk_menus and not audio" "$@"
        code_m=$?
        [ $code_m -eq 5 ] && code_m=0
        echo "=== Avancé, passage B : tests audio (temps réel), entre eux (${parallele_b[1]} processus) ==="
        python3 -m pytest -q "${parallele_b[@]}" --slow-guard -m "audio" "$@"
        code_b=$?
        [ $code_b -eq 5 ] && code_b=0
        if [ $code_a -ne 0 ] || [ $code_m -ne 0 ] || [ $code_b -ne 0 ]; then
            echo "Avancé : ÉCHEC (passage A : code $code_a ; passage M : code $code_m ;" \
                 "passage B : code $code_b)"
            exit $(( code_a != 0 ? code_a : (code_m != 0 ? code_m : code_b) ))
        fi
        echo "Avancé : tout passe (passages A, M et B : code 0)"
        exit 0
        ;;
    *)
        usage
        exit 2
        ;;
esac
