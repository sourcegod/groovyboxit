#python3
"""
    File: src/mediabrowser/__main__.py
    Démonstration du paquet mediabrowser : python3 -m mediabrowser [dossier]
    (depuis src/). Ouvre le navigateur (bouton « Insérer », case « Un media
    par piste ») ; à chaque validation, écrit le mode, la case et les
    medias choisis, puis le rouvre dans le même dossier, avec le même type
    de fichiers ;
    Annuler ou Échap termine.
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import sys

import wx

from mediabrowser import MediaBrowserDialog


def main(argv):
    app = wx.App(False)
    start = argv[1] if len(argv) > 1 else None
    option, filter_index = True, 0
    while True:
        dlg = MediaBrowserDialog(None, start=start, title="mediabrowser — démonstration",
                                 option_label="&Un media par piste",
                                 option=option, filter_index=filter_index)
        ok = dlg.ShowModal() == wx.ID_OK
        start, option, filter_index = dlg.get_dir(), dlg.get_option(), dlg.get_filter()
        if ok:
            print(f"{dlg.get_mode()} — un media par piste : {'oui' if option else 'non'}")
            for path in dlg.get_paths():
                print(f"  {path}")
            sys.stdout.flush()
        dlg.Destroy()
        if not ok:
            break
    app.Destroy()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
