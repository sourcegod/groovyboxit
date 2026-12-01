#python3
"""
    python3 -m effects --list
    python3 -m effects ENTREE.wav SORTIE.wav EFFET[:nom=valeur,…] [EFFET…]
                       [--block 256] [--tail SECONDES]
    Applique une chaîne d'effets de src/effects/ à un fichier audio, bloc
    par bloc comme en temps réel, et écrit le résultat en WAV float 32 bits
    (Phase 9 étape 11b1, docs/DESIGN.md § Phase 9 étape 11a, E2).
    Exemple : delay:time_ms=300,feedback=40 chorus:mix=60
    --tail ajoute du silence à la fin pour laisser sonner les queues
    (Delay, Chorus). Seul fichier du paquet à lire et écrire des fichiers
    (soundfile). À lancer depuis src/ : cd src && python3 -m effects …
    Date: Tue, 01/12/2026
    Author: Coolbrother
"""
import argparse
import sys

import numpy as np

import effects


def describe():
    """Texte de --list : chaque effet et ses paramètres."""
    lines = []
    for name in effects.names():
        t = effects.get(name)
        lines.append("%s — %s (%s)" % (name, t.label, t.kind))
        for p in t.params:
            if p["type"] == "choice":
                lines.append("    %s {%s} (défaut %s)"
                             % (p["name"], ",".join(p["choices"]), p["default"]))
            else:
                unit = (" " + p["unit"]) if p.get("unit") else ""
                lines.append("    %s %g..%g%s (défaut %g)"
                             % (p["name"], p["min"], p["max"], unit, p["default"]))
    return "\n".join(lines)


def parse_effect(text):
    """« delay:time_ms=300,mix=40 » → ("delay", {"time_ms": "300", …}) ;
    ValueError si mal formé ou effet inconnu."""
    name, _, rest = text.partition(":")
    if name not in effects.names():
        raise ValueError("effet inconnu : %s (python3 -m effects --list)" % name)
    params = {}
    for item in filter(None, rest.split(",")):
        key, sep, value = item.partition("=")
        if not sep:
            raise ValueError("%s : paramètre sans valeur : %s" % (name, item))
        params[key.strip()] = value.strip()
    return name, params


def run_chain(chain, data, block=256):
    """data (trames, canaux) traité bloc par bloc ; copie rendue."""
    out = np.array(data, dtype=np.float32, copy=True)
    for start in range(0, len(out), block):
        chain.process(out[start:start + block])
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv[0] in ("--list", "-l"):
        print(describe())
        return 0
    parser = argparse.ArgumentParser(prog="python3 -m effects",
                                     description="Chaîne d'effets appliquée à un fichier WAV")
    parser.add_argument("entree")
    parser.add_argument("sortie")
    parser.add_argument("effet", nargs="+")
    parser.add_argument("--block", type=int, default=256)
    parser.add_argument("--tail", type=float, default=0.0)
    args = parser.parse_args(argv)

    import soundfile as sf
    try:
        specs = [parse_effect(e) for e in args.effet]
        data, samplerate = sf.read(args.entree, dtype="float32", always_2d=True)
        chain = effects.Chain(samplerate, data.shape[1])
        desc = []
        for name, params in specs:
            typed = {}
            for p in effects.params_of(name):
                if p["name"] in params:
                    raw = params.pop(p["name"])
                    typed[p["name"]] = raw if p["type"] == "choice" else float(raw)
            typed.update(params)                         # inconnus : refusés ci-dessous
            desc.append({"name": name, "params": typed})
        chain.load(desc)                                 # sans fondu d'entrée
    except (ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if args.tail > 0:
        pad = np.zeros((int(args.tail * samplerate), data.shape[1]), dtype=np.float32)
        data = np.concatenate([data, pad])
    out = run_chain(chain, data, max(1, args.block))
    sf.write(args.sortie, out, samplerate, subtype="FLOAT")
    print("%s : %s → %s (%d échantillons, %d canaux)"
          % (" → ".join(effects.label_of(n) for n, _p in specs), args.entree,
             args.sortie, out.shape[0], out.shape[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
