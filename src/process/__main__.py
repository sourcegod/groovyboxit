#python3
"""
    python3 -m process --list
    python3 -m process TRAITEMENT ENTREE.wav SORTIE.wav [--PARAMÈTRE VALEUR…]
    Applique un traitement de src/process/ à un fichier audio et écrit le
    résultat en WAV float 32 bits (Phase 9 étape 6b1, docs/DESIGN.md
    § Phase 9 étape 6a, T1 et T4). Les options viennent de la description
    des paramètres (PARAMS) : --db 3 pour gain, --peak-db -1 pour
    normalize, --shape out_exp --curve 8 pour fade ; --list les donne toutes
    (y compris celles que le dialogue de l'appli ne montre pas, 7b1).
    Seul fichier du paquet à lire et écrire des fichiers (soundfile).
    À lancer depuis src/ : cd src && python3 -m process gain a.wav b.wav --db 3
    Date: Thu, 26/11/2026
    Author: Coolbrother
"""
import argparse
import sys

import process


def _option(name):
    return "--" + name.replace("_", "-")


def describe():
    """Texte de --list : chaque traitement et ses paramètres."""
    lines = []
    for name in process.names():
        lines.append("%s — %s" % (name, process.label_of(name)))
        for p in process.params_of(name):
            if p["type"] == "choice":
                lines.append("    %s {%s} (défaut %s)"
                             % (_option(p["name"]), ",".join(p["choices"]), p["default"]))
            else:
                unit = (" " + p["unit"]) if p.get("unit") else ""
                extra = "" if p.get("dialog", True) else ", Préférences de l'appli"
                lines.append("    %s %g..%g%s (défaut %g%s)"
                             % (_option(p["name"]), p["min"], p["max"], unit,
                                p["default"], extra))
    return "\n".join(lines)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv[0] in ("--list", "-l"):
        print(describe())
        return 0
    name = argv[0]
    if name in ("-h", "--help"):
        print(__doc__.strip().splitlines()[0])
        print(describe())
        return 0
    if name not in process.names():
        print("traitement inconnu : %s (python3 -m process --list)" % name, file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(prog="python3 -m process " + name,
                                     description=process.label_of(name))
    parser.add_argument("entree")
    parser.add_argument("sortie")
    for p in process.params_of(name):
        kw = {"dest": p["name"], "default": p["default"], "help": p["label"]}
        if p["type"] == "choice":
            kw["choices"] = p["choices"]
        else:
            kw["type"] = float if p["type"] == "float" else int
        parser.add_argument(_option(p["name"]), **kw)
    args = parser.parse_args(argv[1:])
    params = {p["name"]: getattr(args, p["name"]) for p in process.params_of(name)}

    import soundfile as sf
    try:
        params = process.check_params(name, params)
        data, samplerate = sf.read(args.entree, dtype="float32", always_2d=True)
    except (ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    out = process.run(name, data, samplerate, params)
    sf.write(args.sortie, out, samplerate, subtype="FLOAT")
    print("%s : %s → %s (%d échantillons, %d canaux)"
          % (process.label_of(name), args.entree, args.sortie, out.shape[0], out.shape[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
