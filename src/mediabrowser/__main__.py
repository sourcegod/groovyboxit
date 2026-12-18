#python3
"""
    File: src/mediabrowser/__main__.py
    Démonstration du paquet mediabrowser : python3 -m mediabrowser [dossier]
    [--soundfont f.sf2] [--device n] (depuis src/). Ouvre le navigateur
    avec la pré-écoute du paquet mediapreview s'il est là (Phase 9 étape
    22f1, § 22a1 P10, P12 : c'est la démonstration qui assemble les deux
    paquets, mediabrowser ne l'importe pas) ; boutons Ok / Annuler. À
    chaque validation, écrit le mode et les medias choisis, puis le rouvre
    dans le même dossier, avec le même type de fichiers ; Annuler ou Échap
    termine. Les annonces de la pré-écoute (« Fin », refus) sont écrites
    dans le terminal. Lecture automatique, Boucler et le volume sont gardés
    dans ~/.config/mediabrowser/settings.json, avec le tri et le type de
    fichiers (Phase 9 étape 23b1, § 23a1 W7 ; le type par son libellé).
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import argparse
import json
import os
import sys

import wx

from mediabrowser import MediaBrowserDialog

SETTINGS_DEFAULTS = {"autoplay": False, "loop": False, "volume_db": 0,
                     "sort": "name", "sort_descending": False, "filter": ""}


def settings_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "mediabrowser", "settings.json")


def load_settings(path=None):
    """Réglages de la démonstration ; fichier absent ou illisible : défauts."""
    settings = dict(SETTINGS_DEFAULTS)
    try:
        with open(path or settings_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return settings
    if isinstance(data, dict):
        settings.update({k: data[k] for k in SETTINGS_DEFAULTS if k in data})
    return settings


def save_settings(settings, path=None):
    """Écrit les réglages ; échec (disque, droits) : sans rien dire."""
    path = path or settings_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2)
    except OSError:
        pass


def make_previewer(soundfont=None, device=None, out=None):
    """(Preview, sortie) du paquet mediapreview, ou (None, None) s'il manque
    ou si la sortie audio ne s'ouvre pas (raison écrite dans out)."""
    out = out or sys.stdout
    try:
        from mediapreview import Preview, SoundDeviceOutput, find_soundfont
    except ImportError as e:
        print(f"Pré-écoute indisponible : {e}", file=out)
        return None, None
    preview = Preview(soundfont=soundfont or find_soundfont())
    output = SoundDeviceOutput(preview.render, preview.samplerate, device=device)
    try:
        output.start()
    except OSError as e:
        print(f"Pré-écoute indisponible : {e}", file=out)
        preview.close()
        return None, None
    return preview, output


def main(argv, out=None, previewer_factory=make_previewer, settings_file=None):
    out = out or sys.stdout
    ap = argparse.ArgumentParser(prog="python3 -m mediabrowser")
    ap.add_argument("dossier", nargs="?", default=None)
    ap.add_argument("--soundfont", default=None, help="soundfont des fichiers MIDI")
    ap.add_argument("--device", default=None, help="sortie audio (numéro ou nom)")
    args = ap.parse_args(argv[1:])
    device = int(args.device) if args.device and args.device.isdigit() else args.device

    def announce(text):
        print(text, file=out)
        out.flush()

    app = wx.App(False)
    preview, output = previewer_factory(args.soundfont, device, out)
    settings = load_settings(settings_file)
    start = args.dossier
    while True:
        dlg = MediaBrowserDialog(None, start=start, title="mediabrowser — démonstration",
                                 action_label=None, filter_label=settings["filter"] or None,
                                 sort=settings["sort"],
                                 descending=bool(settings["sort_descending"]),
                                 previewer=preview, autoplay=settings["autoplay"],
                                 loop=settings["loop"], volume_db=settings["volume_db"],
                                 announce=announce)
        ok = dlg.ShowModal() == wx.ID_OK
        start = dlg.get_dir()
        sort, descending = dlg.get_sort()
        settings = dict(settings, sort=sort, sort_descending=descending,
                        filter=dlg.get_filter_label())
        if preview is not None:
            settings.update(autoplay=dlg.get_autoplay(), loop=dlg.get_loop(),
                            volume_db=dlg.get_volume_db())
        save_settings(settings, settings_file)
        if ok:
            print(dlg.get_mode(), file=out)
            for path in dlg.get_paths():
                print(f"  {path}", file=out)
            out.flush()
        dlg.Destroy()
        if not ok:
            break
    if output is not None:
        output.stop()
    if preview is not None:
        preview.close()
    app.Destroy()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
