#python3
"""
    File: src/mediapreview/__main__.py
    Démonstration du paquet mediapreview (Phase 9 étape 22b1) :
        python3 -m mediapreview fichier [--device n] [--loop] [--samplerate 48000]
                                [--soundfont f.sf2]
    Fichier MIDI : soundfont donnée, sinon une soundfont GM du système
    (find_soundfont).
    Commandes (une ligne, puis Entrée) : Entrée seule = Lecture / Pause ;
    s = Arrêt ; d = depuis le début ; + / - = avancer / reculer de 5 s ;
    l = boucle oui / non ; q = quitter. L'état est affiché après chaque
    commande, puis le prompt « -> » (essai de 22d1 : voir ce que l'on tape).
"""
import argparse
import sys

from . import Preview, SoundDeviceOutput, find_soundfont


PROMPT = "-> "


def main(argv=None, inp=None, out=None, output_factory=SoundDeviceOutput, prompt=None):
    """prompt : texte avant chaque commande (None : PROMPT si l'entrée est
    un terminal, rien sinon)."""
    inp = inp or sys.stdin
    out = out or sys.stdout
    if prompt is None:
        isatty = getattr(inp, "isatty", None)
        prompt = PROMPT if isatty is not None and isatty() else ""
    ap = argparse.ArgumentParser(prog="python3 -m mediapreview")
    ap.add_argument("fichier")
    ap.add_argument("--device", default=None, help="sortie audio (nom ou numéro)")
    ap.add_argument("--samplerate", type=int, default=44100)
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--soundfont", default=None, help="soundfont des fichiers MIDI")
    args = ap.parse_args(argv)
    device = int(args.device) if args.device and args.device.isdigit() else args.device
    p = Preview(samplerate=args.samplerate, soundfont=args.soundfont or find_soundfont())
    p.set_loop(args.loop)
    if not p.load(args.fichier):
        print(f"Fichier illisible : {p.error}", file=out)
        return 1
    output = output_factory(p.render, args.samplerate, device=device)
    try:
        output.start()
    except OSError as e:
        print(str(e), file=out)
        p.close()
        return 1
    p.play()
    print("Entrée : Lecture / Pause ; s : Arrêt ; d : début ; + / - : 5 s ; "
          "l : boucle ; q : quitter", file=out)
    print(p.status_text(), file=out)

    def ask():
        if prompt:
            out.write(prompt)
            out.flush()
    ask()
    try:
        for line in inp:
            cmd = line.strip()
            if cmd == "q":
                break
            if cmd == "":
                p.toggle()
            elif cmd == "s":
                p.stop()
            elif cmd == "d":
                p.play_from_start()
            elif cmd == "+":
                if not p.forward():
                    print("(déjà à la fin" + (f" : {p.error}" if not p.seekable else "") + ")",
                          file=out)
            elif cmd == "-":
                if not p.back():
                    print("(déjà au début)", file=out)
            elif cmd == "l":
                p.set_loop(not p.loop)
                print("Boucle : " + ("oui" if p.loop else "non"), file=out)
            if p.ended:
                print("Fin", file=out)
                p.ended = False
            print(p.status_text(), file=out)
            ask()
    finally:
        output.stop()
        p.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
