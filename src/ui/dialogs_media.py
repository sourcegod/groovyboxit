#python3
"""
    File: src/ui/dialogs_media.py
    Dialogue de l'insertion d'un ou de plusieurs fichiers MIDI (Phase 9
    étape 21f1, docs/DESIGN.md § Phase 9 étape 21a1 M8, M12) : résumé des
    fichiers, case « Insérer aussi le tempo du fichier » (comme « Merge MIDI
    tempo map to project tempo map at insertion point » de Reaper), Ok /
    Annuler. Le focus va sur la case ; Entrée valide (bouton par défaut),
    Échap annule.
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import wx

from tempo_map import format_bpm


def midi_summary(media):
    """Résumé lu par Orca : « basse.mid : 2 pistes, 8 noires, 90 BPM » ;
    plusieurs fichiers : un par ligne."""
    lines = []
    for m in media:
        n = len(m.tracks)
        quarters = float(m.end)
        q = f"{quarters:g}"
        bpm = format_bpm(m.tempos[0][1]) if m.tempos else "120"
        changes = len(m.tempos) - 1
        line = (f"{m.name} : {n} piste{'s' if n > 1 else ''}, {q} noire{'s' if quarters > 1 else ''}, "
                f"{bpm} BPM")
        if changes > 0:
            line += f" puis {changes} changement{'s' if changes > 1 else ''} de tempo"
        lines.append(line)
    return "\n".join(lines)


class MidiInsertDialog(wx.Dialog):
    """Insérer un ou plusieurs fichiers MIDI : case du tempo, Ok / Annuler."""

    def __init__(self, parent, media, with_tempo=False):
        n = len(media)
        title = f"Insérer '{media[0].name}'" if n == 1 else f"Insérer {n} fichiers MIDI"
        super().__init__(parent, title=title)
        self._summary = wx.StaticText(self, label=midi_summary(media))
        label = "Insérer aussi le &tempo du fichier" if n == 1 else \
                "Insérer aussi le &tempo des fichiers"
        self._tempo = wx.CheckBox(self, label=label)
        self._tempo.SetValue(bool(with_tempo))

        ok_btn = wx.Button(self, wx.ID_OK, "Ok")
        ok_btn.SetDefault()
        btn_sizer = wx.StdDialogButtonSizer()
        btn_sizer.AddButton(ok_btn)
        btn_sizer.AddButton(wx.Button(self, wx.ID_CANCEL, "Annuler"))
        btn_sizer.Realize()

        vbox = wx.BoxSizer(wx.VERTICAL)
        vbox.Add(self._summary, 0, wx.ALL, 10)
        vbox.Add(self._tempo, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        vbox.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(vbox)
        self.Fit()
        self.Centre()
        self._tempo.SetFocus()

    def get_with_tempo(self):
        return self._tempo.GetValue()

    def get_summary(self):
        return self._summary.GetLabel()
