#python3
"""
    File: tests/test_mediabrowser_preview.py
    Transport de la pré-écoute dans le navigateur de medias (Phase 9 étape
    22g1, tests de 22f1 ; docs/DESIGN.md § Phase 9 étape 22a1 P4, P10, P12,
    Avancement 22f1 et ses trois essais) :
    - dialogue avec une fausse pré-écoute (non affiché) : champs créés ou
      non, valeurs données et lues, Volume en liste, raccourcis depuis la
      liste et depuis chaque champ (crochets posés), ligne d'état qui garde
      ses flèches, Ctrl+Espace / Ctrl+P / Shift+W, ±1 / ±5 s, < / >, ( / ),
      Ctrl+B / Ctrl+L, refus (bip, annonce), Lecture automatique selon
      l'état retenu, fin annoncée, ligne d'état pas changée sous le focus,
      son gardé en changeant de dossier, arrêt à la fermeture, bouton Ok ;
    - vraie Preview : volume en rampe, transport_text, tempo des fichiers
      MIDI (MidiSource.set_rate, Preview.change_tempo), dialogue avec un
      vrai fichier ;
    - démonstration : réglages, assemblage de mediapreview, sortie ;
    - dialogue affiché (gui, Xvfb) : vraies touches GTK sur la liste, une
      case et la ligne d'état.
    Date: Mon, 14/12/2026
    Author: Coolbrother
"""
import io
import json
import os
import sys

import numpy as np
import pytest
import soundfile as sf
import wx

import mediabrowser.__main__ as demo
import mediapreview
from mediabrowser import dialog as dialog_mod
from mediabrowser.dialog import VOLUME_DB, MediaBrowserDialog, volume_line
from mediapreview import Preview
from mediapreview.core import PAUSED, PLAYING, STOPPED, TEMPO_MAX, TEMPO_MIN
from mediapreview.midi_source import DEFAULT_BPM, MidiSource, read_midi
from test_mediapreview_midi import FakeSynth, Q, SR, TPB, _mid, off, on, tempo

# ----------------------------------------------------------------------
# Outils
# ----------------------------------------------------------------------


class FakePreviewer:
    """Fausse pré-écoute : note les appels, états comme Preview."""

    def __init__(self):
        self.calls = []
        self.path, self.state, self.ended, self.error = None, STOPPED, False, None
        self.refuse_load = set()
        self.seek_ok = True
        self.seek_error = None
        self.tempo_result = 117
        self.tempo_error = None
        self.dropped = False                 # déchargé par l'hôte, chemin gardé

    @property
    def loaded(self):
        return self.path is not None and not self.dropped

    def _c(self, *what):
        self.calls.append(what)

    def load(self, path):
        self._c("load", os.path.basename(path))
        if os.path.basename(path) in self.refuse_load:
            self.error = "illisible"
            return False
        self.path, self.state, self.dropped = path, STOPPED, False
        return True

    def play(self):
        self._c("play")
        self.state = PLAYING
        return True

    def toggle(self):
        self._c("toggle")
        self.state = PAUSED if self.state == PLAYING else PLAYING
        return True

    def toggle_stop(self):
        self._c("toggle_stop")
        self.state = STOPPED if self.state == PLAYING else PLAYING
        return True

    def play_from_start(self):
        self._c("start")
        self.state = PLAYING
        return True

    def stop(self):
        self._c("stop")
        self.state = STOPPED
        return True

    def forward(self, seconds):
        self._c("forward", seconds)
        if self.seek_error:                  # comme Preview : erreur posée au refus seul
            self.error = self.seek_error
        return self.seek_ok

    def back(self, seconds):
        self._c("back", seconds)
        if self.seek_error:
            self.error = self.seek_error
        return self.seek_ok

    def set_loop(self, loop):
        self._c("loop", loop)

    def set_volume_db(self, db):
        self._c("volume", db)

    def change_tempo(self, delta):
        self._c("tempo", delta)
        self.error = self.tempo_error
        return self.tempo_result

    def transport_text(self):
        return "Aucun media" if self.path is None else f"{self.state}: {os.path.basename(self.path)}"


@pytest.fixture
def media(tmp_path):
    for name in ("a.wav", "b.wav", "c.mid", "notes.txt"):
        (tmp_path / name).write_bytes(b"")
    (tmp_path / "Sub").mkdir()
    (tmp_path / "Sub" / "d.wav").write_bytes(b"")
    return str(tmp_path)


@pytest.fixture
def make(media):
    made = []

    def make_dialog(previewer="fake", **kw):
        said, beeps = [], []
        if previewer == "fake":
            previewer = FakePreviewer()
        dlg = MediaBrowserDialog(None, start=kw.pop("start", media), previewer=previewer,
                                 announce=said.append, bell=lambda: beeps.append("bell"),
                                 select_beep=lambda: None, **kw)
        dlg.p, dlg.said, dlg.beeps = previewer, said, beeps
        made.append(dlg)
        return dlg

    yield make_dialog
    for dlg in made:
        dlg.Destroy()


def _row(dlg, name):
    return next(i for i, e in enumerate(dlg._entries) if e.name == name)


def _at(dlg, name):
    dlg._list.SetSelection(_row(dlg, name))


def _event(code, uni=None, shift=False, ctrl=False, alt=False):
    evt = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    evt.SetKeyCode(code)
    evt.SetUnicodeKey(code if uni is None else uni)
    evt.SetShiftDown(shift)
    evt.SetControlDown(ctrl)
    evt.SetAltDown(alt)
    evt.Skip(False)
    return evt


def _list_key(dlg, code, **kw):
    """Touche sur la liste ; vrai si laissée à GTK."""
    evt = _event(code, **kw)
    dlg._on_list_key(evt)
    return evt.GetSkipped()


def _field_key(dlg, field, code, **kw):
    """Touche envoyée au crochet posé sur le champ ; vrai si laissée."""
    evt = _event(code, **kw)
    evt.SetEventObject(field)
    field.GetEventHandler().ProcessEvent(evt)
    return evt.GetSkipped()


def _calls(dlg):
    calls, dlg.p.calls[:] = list(dlg.p.calls), []
    return calls


# ----------------------------------------------------------------------
# Champs et valeurs
# ----------------------------------------------------------------------

def test_without_previewer_no_fields_and_keys_beep(make, media):
    dlg = make(previewer=None)
    assert dlg._status is None and dlg._autoplay is None and dlg._volume is None
    assert (dlg.get_autoplay(), dlg.get_loop(), dlg.get_volume_db()) == (None, None, None)
    _at(dlg, "a.wav")
    for code, kw in ((wx.WXK_SPACE, {"ctrl": True}), (wx.WXK_SPACE, {}),
                     (ord("P"), {"ctrl": True}), (wx.WXK_RIGHT, {}), (wx.WXK_LEFT, {"ctrl": True}),
                     (ord(">"), {}), (ord("<"), {}), (ord("("), {}), (ord(")"), {}),
                     (ord("B"), {"ctrl": True}), (ord("L"), {"ctrl": True})):
        assert not _list_key(dlg, code, **kw), (code, kw)
    assert len(dlg.beeps) == 11 and dlg.said == []
    dlg.poll_preview()
    dlg.update_status()
    assert dlg.autoplay_now() is False and dlg._timer is None


def test_fields_given_values(make):
    dlg = make(autoplay=True, loop=True, volume_db=-6)
    assert dlg.get_autoplay() is True and dlg.get_loop() is True and dlg.get_volume_db() == -6
    assert dlg._volume.GetString(dlg._volume.GetSelection()) == "Volume −6 dB"
    assert ("loop", True) in dlg.p.calls and ("volume", -6) in dlg.p.calls
    assert dlg._status.GetValue() == "Aucun media" and dlg._timer.IsRunning()
    assert dlg._autoplay.GetLabel() == "Lecture &automatique (Ctrl+B)"
    assert dlg._loop.GetLabel() == "&Boucler (Ctrl+L)"
    dlg2 = make()
    assert (dlg2.get_autoplay(), dlg2.get_loop(), dlg2.get_volume_db()) == (False, False, 0)


@pytest.mark.parametrize("given, kept", [(-100, -40), (50, 12), (2.6, 3), (-40, -40), (12, 12)])
def test_volume_given_is_bounded(make, given, kept):
    dlg = make(volume_db=given)
    assert dlg.get_volume_db() == kept and ("volume", kept) in dlg.p.calls


def test_volume_lines():
    assert VOLUME_DB[0] == -40 and VOLUME_DB[-1] == 12 and len(VOLUME_DB) == 53
    assert [volume_line(d) for d in (-6, 0, 6, -40)] == ["Volume −6 dB", "Volume 0 dB",
                                                         "Volume +6 dB", "Volume −40 dB"]


def test_volume_change_applied(make):
    dlg = make()
    _calls(dlg)
    dlg._volume.SetSelection(VOLUME_DB.index(3))
    evt = wx.CommandEvent(wx.wxEVT_LISTBOX, dlg._volume.GetId())
    evt.SetEventObject(dlg._volume)
    dlg._volume.GetEventHandler().ProcessEvent(evt)
    assert _calls(dlg) == [("volume", 3)] and dlg.get_volume_db() == 3
    dlg._volume.SetSelection(wx.NOT_FOUND)
    dlg._volume_changed()
    assert _calls(dlg) == [] and dlg.get_volume_db() == 0


def test_loop_checkbox_event(make):
    dlg = make()
    _calls(dlg)
    dlg._loop.SetValue(True)
    evt = wx.CommandEvent(wx.wxEVT_CHECKBOX, dlg._loop.GetId())
    evt.SetEventObject(dlg._loop)
    dlg._loop.GetEventHandler().ProcessEvent(evt)
    assert _calls(dlg) == [("loop", True)]


def test_ok_button_present_or_not(make):
    dlg = make()
    assert dlg._ok_btn.GetLabel() == "&Ok"
    assert make(ok_label=None)._ok_btn is None


# ----------------------------------------------------------------------
# Lecture / Pause / Arrêt / début
# ----------------------------------------------------------------------

def test_space_play_pause_and_other_media(make):
    dlg = make()
    _calls(dlg)
    _at(dlg, "a.wav")
    assert not _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [("load", "a.wav"), ("play",)] and dlg._play_mode == PLAYING
    assert dlg._status.GetValue() == "playing: a.wav"
    _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [("toggle",)] and dlg._play_mode == PAUSED
    _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [("toggle",)] and dlg._play_mode == PLAYING
    _at(dlg, "c.mid")
    _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [("load", "c.mid"), ("play",)]
    assert dlg.beeps == []


def test_space_taken_on_list_left_to_fields(make):
    dlg = make()
    _at(dlg, "a.wav")
    _calls(dlg)
    assert _field_key(dlg, dlg._loop, wx.WXK_SPACE)          # case : Espace la coche (23d1 W2)
    assert _field_key(dlg, dlg._autoplay, wx.WXK_SPACE)
    assert _field_key(dlg, dlg._volume, wx.WXK_SPACE)
    assert _calls(dlg) == [] and dlg.beeps == []
    assert not _list_key(dlg, wx.WXK_SPACE)
    assert _calls(dlg) == [("load", "a.wav"), ("play",)]
    assert not _field_key(dlg, dlg._filter, wx.WXK_SPACE)    # listes déroulantes : Lecture / Pause (essai de 23d1)
    assert not _field_key(dlg, dlg._sort, wx.WXK_SPACE)
    assert _calls(dlg) == [("toggle",), ("toggle",)]


def test_ctrl_p_play_stop(make):
    dlg = make()
    _calls(dlg)
    _at(dlg, "b.wav")
    _list_key(dlg, ord("P"), ctrl=True)
    assert _calls(dlg) == [("load", "b.wav"), ("play",)]
    _list_key(dlg, ord("P"), ctrl=True)
    assert _calls(dlg) == [("toggle_stop",)] and dlg._play_mode == STOPPED


def test_ctrl_space_from_start(make):
    dlg = make()
    _calls(dlg)
    _at(dlg, "a.wav")
    assert not _list_key(dlg, wx.WXK_SPACE, ctrl=True)
    assert _calls(dlg) == [("load", "a.wav"), ("start",)] and dlg._play_mode == PLAYING
    _list_key(dlg, wx.WXK_SPACE, ctrl=True)
    assert _calls(dlg) == [("start",)]
    assert _list_key(dlg, wx.WXK_SPACE, ctrl=True, shift=True)     # laissé
    _list_key(dlg, ord("W"), shift=True)                     # Shift+W : recherche, plus « depuis le début »
    assert _calls(dlg) == []


def test_not_a_media_refused(make):
    dlg = make()
    for name in ("Sub", "notes.txt"):
        if name == "notes.txt":
            dlg.set_filter(len(dlg._filters) - 1)            # Tous les fichiers
        _at(dlg, name)
        for code, kw in ((wx.WXK_SPACE, {"ctrl": True}), (ord("P"), {"ctrl": True}),
                         (wx.WXK_SPACE, {})):
            assert not _list_key(dlg, code, **kw)
    assert dlg.p.calls[2:] == [] and len(dlg.beeps) == 6 and dlg.said == []


def test_load_refused_beeps_and_announces(make):
    dlg = make()
    dlg.p.refuse_load = {"c.mid"}
    _at(dlg, "c.mid")
    _list_key(dlg, wx.WXK_SPACE)
    assert dlg.beeps == ["bell"] and dlg.said == ["illisible"]
    assert _calls(dlg)[-1] == ("load", "c.mid") and dlg._play_mode == STOPPED


def test_same_media_not_reloaded_unless_unloaded(make):
    dlg = make()
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE, ctrl=True)
    dlg.p.dropped = True                                     # déchargé, même chemin
    _calls(dlg)
    _list_key(dlg, wx.WXK_SPACE, ctrl=True)
    assert _calls(dlg) == [("load", "a.wav"), ("start",)]


# ----------------------------------------------------------------------
# Sauts, < / >, tempo
# ----------------------------------------------------------------------

def test_seek_steps(make):
    dlg = make()
    _at(dlg, "a.wav")
    assert not _list_key(dlg, wx.WXK_RIGHT)
    assert dlg.beeps == ["bell"] and dlg.p.calls[2:] == []    # rien de chargé
    _list_key(dlg, wx.WXK_SPACE)
    _calls(dlg)
    _list_key(dlg, wx.WXK_RIGHT)
    _list_key(dlg, wx.WXK_RIGHT, ctrl=True)
    _list_key(dlg, wx.WXK_LEFT)
    _list_key(dlg, wx.WXK_LEFT, ctrl=True)
    assert _calls(dlg) == [("forward", 1.0), ("forward", 5.0), ("back", 1.0), ("back", 5.0)]
    assert _list_key(dlg, wx.WXK_RIGHT, shift=True)          # Shift : laissé
    assert dlg.beeps == ["bell"]


def test_seek_refused(make):
    dlg = make()
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE)
    dlg.p.seek_ok = False
    dlg.p.error = "ancienne erreur"                          # d'une commande d'avant
    _list_key(dlg, wx.WXK_RIGHT)
    assert dlg.beeps == ["bell"] and dlg.said == []          # au bout : bip seul
    dlg.p.seek_error = "saut impossible dans ce fichier"
    _list_key(dlg, wx.WXK_LEFT)
    assert dlg.beeps == ["bell"] * 2 and dlg.said == ["saut impossible dans ce fichier"]


def test_step_among_media_of_the_list(make):
    dlg = make()
    _at(dlg, "Sub")
    assert not _list_key(dlg, ord(">"))
    assert dlg._list.GetSelection() == _row(dlg, "a.wav")
    assert _calls(dlg)[-2:] == [("load", "a.wav"), ("start",)] and dlg._play_mode == PLAYING
    _list_key(dlg, ord("<"), uni=ord("<"), shift=True)       # > par Shift+<
    assert dlg._list.GetSelection() == _row(dlg, "b.wav")
    _list_key(dlg, ord(">"))
    assert dlg._list.GetSelection() == _row(dlg, "c.mid")
    assert not _list_key(dlg, ord(">"))
    assert dlg.beeps == ["bell"]                             # dernier media
    _list_key(dlg, ord("<"))
    _list_key(dlg, ord("<"))
    assert dlg._list.GetSelection() == _row(dlg, "a.wav")
    _list_key(dlg, ord("<"))
    assert dlg.beeps == ["bell"] * 2 and dlg._list.GetSelection() == _row(dlg, "a.wav")


def test_step_among_selected_media(make):
    dlg = make()
    dlg.toggle(_row(dlg, "a.wav"))
    dlg.toggle(_row(dlg, "c.mid"))
    dlg.toggle(_row(dlg, "Sub"))                             # dossier : pas parcouru
    _at(dlg, "a.wav")
    _list_key(dlg, ord(">"))
    assert dlg._list.GetSelection() == _row(dlg, "c.mid")
    _list_key(dlg, ord("<"))
    assert dlg._list.GetSelection() == _row(dlg, "a.wav")
    assert [c for c in dlg.p.calls if c[0] == "load"] == [("load", "c.mid"), ("load", "a.wav")]


def test_step_with_ctrl_is_left(make):
    dlg = make()
    _at(dlg, "a.wav")
    assert _list_key(dlg, ord("<"), ctrl=True) and _list_key(dlg, ord(">"), uni=ord(">"), ctrl=True)


def test_tempo_keys(make):
    dlg = make()
    _at(dlg, "c.mid")
    assert not _list_key(dlg, ord("5"), uni=ord("("))
    assert dlg.beeps == ["bell"]                             # rien de chargé
    _list_key(dlg, wx.WXK_SPACE)
    _calls(dlg)
    _list_key(dlg, ord("5"), uni=ord("("))                   # ( sur un clavier AZERTY
    _list_key(dlg, ord("("))
    _list_key(dlg, ord("5"))                                 # sans unicode : 5 = (
    _list_key(dlg, ord(")"), uni=ord(")"))
    assert _calls(dlg) == [("tempo", 5)] * 3 + [("tempo", -5)]
    assert dlg.said == ["BPM: 117"] * 4
    assert not _list_key(dlg, ord("5"), shift=True)          # Shift+5 : recherche de « 5 » (23d1)
    assert dlg.beeps == ["bell"] * 2 and _calls(dlg) == []   # aucun nom : bip, pas de tempo
    dlg.p.tempo_result, dlg.p.tempo_error = None, "tempo : fichiers MIDI seulement"
    _list_key(dlg, ord(")"), uni=ord(")"))
    assert dlg.beeps == ["bell"] * 3 and dlg.said[-1] == "tempo : fichiers MIDI seulement"


# ----------------------------------------------------------------------
# Cases, Lecture automatique, état retenu
# ----------------------------------------------------------------------

def test_ctrl_b_ctrl_l(make):
    dlg = make()
    _calls(dlg)
    assert not _list_key(dlg, ord("B"), ctrl=True)
    assert dlg.get_autoplay() is True and dlg.said == ["Lecture automatique : oui"]
    _list_key(dlg, ord("B"), ctrl=True)
    assert dlg.get_autoplay() is False and dlg.said[-1] == "Lecture automatique : non"
    _list_key(dlg, ord("L"), ctrl=True)
    assert dlg.get_loop() is True and dlg.said[-1] == "Boucler : oui"
    _list_key(dlg, ord("L"), ctrl=True)
    assert dlg.said[-1] == "Boucler : non" and _calls(dlg) == [("loop", True), ("loop", False)]
    assert _list_key(dlg, ord("B"), ctrl=True, shift=True)
    assert _list_key(dlg, ord("L"), ctrl=True, shift=True)
    assert _list_key(dlg, ord("Z"), ctrl=True)


def test_cursor_move_schedules_autoplay_only_when_checked(make):
    dlg = make()
    evt = wx.CommandEvent(wx.wxEVT_LISTBOX, dlg._list.GetId())
    evt.SetEventObject(dlg._list)
    dlg._list.GetEventHandler().ProcessEvent(evt)
    assert dlg._autoplay_call is None
    dlg._autoplay.SetValue(True)
    dlg._list.GetEventHandler().ProcessEvent(evt)
    first = dlg._autoplay_call
    assert first is not None and first.IsRunning()
    dlg._cursor_moved()                                      # nouveau mouvement : relancé
    assert not first.IsRunning() and dlg._autoplay_call.IsRunning()
    assert dialog_mod.AUTOPLAY_MS == 300


def test_autoplay_follows_the_kept_state(make):
    dlg = make(autoplay=True)
    _at(dlg, "a.wav")
    _calls(dlg)
    assert dlg._play_mode == PLAYING                         # cochée : jouée dès l'ouverture (22j1)
    assert dlg.autoplay_now() and _calls(dlg) == [("load", "a.wav"), ("start",)]
    _list_key(dlg, ord("P"), ctrl=True)                      # arrêt demandé
    _calls(dlg)
    _at(dlg, "b.wav")
    assert dlg.autoplay_now() is False and _calls(dlg) == []       # après un arrêt : rien
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE)                  # lecture
    _calls(dlg)
    assert dlg.autoplay_now() is False and _calls(dlg) == []       # déjà joué
    _at(dlg, "b.wav")
    assert dlg.autoplay_now() and _calls(dlg) == [("load", "b.wav"), ("start",)]
    _list_key(dlg, wx.WXK_SPACE)                  # pause
    _calls(dlg)
    _at(dlg, "c.mid")
    assert dlg.autoplay_now() and _calls(dlg) == [("load", "c.mid"), ("start",)]
    _at(dlg, "Sub")
    assert dlg.autoplay_now() is False and _calls(dlg) == []       # dossier : le son continue
    assert dlg.p.state == PLAYING and dlg._play_mode == PLAYING
    _at(dlg, "b.wav")
    dlg.autoplay_now()
    _list_key(dlg, ord("P"), ctrl=True)                      # arrêt
    _at(dlg, "a.wav")
    _calls(dlg)
    assert dlg.autoplay_now() is False and _calls(dlg) == []


def test_autoplay_on_same_media_paused_plays_it(make):
    dlg = make(autoplay=True)
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE)
    _list_key(dlg, wx.WXK_SPACE)                  # pause
    _calls(dlg)
    assert dlg.autoplay_now() and _calls(dlg) == [("start",)]


def test_end_announced_once_and_stops(make):
    dlg = make(autoplay=False)
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE)
    dlg.p.ended = True
    dlg.poll_preview()
    assert dlg.said == ["Fin"] and dlg.p.ended is False and dlg.p.state == STOPPED
    assert dlg._play_mode == STOPPED and dlg._status.GetValue() == "stopped: a.wav"
    dlg.poll_preview()
    assert dlg.said == ["Fin"]
    _at(dlg, "b.wav")
    assert dlg.autoplay_now() is False                       # après la fin : à l'arrêt


def test_autoplay_off_at_opening_waits_for_a_command(make):
    dlg = make(autoplay=False)
    _at(dlg, "a.wav")
    assert dlg._play_mode == STOPPED and dlg.autoplay_now() is False


def test_autoplay_checked_later_plays_with_the_arrows(make):
    dlg = make(autoplay=False)
    _list_key(dlg, ord("B"), ctrl=True)
    assert dlg._play_mode == PLAYING
    dlg2 = make(autoplay=False)
    dlg2._autoplay.SetValue(True)                            # Espace sur la case
    evt = wx.CommandEvent(wx.wxEVT_CHECKBOX, dlg2._autoplay.GetId())
    evt.SetEventObject(dlg2._autoplay)
    dlg2._autoplay.GetEventHandler().ProcessEvent(evt)
    assert dlg2._play_mode == PLAYING
    _at(dlg2, "b.wav")
    _calls(dlg2)
    assert dlg2.autoplay_now() and _calls(dlg2) == [("load", "b.wav"), ("start",)]


def test_unchecking_keeps_the_mode(make):
    dlg = make(autoplay=True)
    _list_key(dlg, ord("B"), ctrl=True)
    assert dlg._autoplay.GetValue() is False and dlg._play_mode == PLAYING
    _at(dlg, "a.wav")
    dlg._cursor_moved()
    assert dlg._autoplay_call is None                        # case décochée : rien de programmé


def test_end_with_autoplay_next_media_plays(make):
    dlg = make(autoplay=True)
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE)
    dlg.p.ended = True
    dlg.poll_preview()
    assert dlg.said == ["Fin"] and dlg.p.state == STOPPED and dlg._play_mode == PLAYING
    _at(dlg, "b.wav")
    _calls(dlg)
    assert dlg.autoplay_now() and _calls(dlg) == [("load", "b.wav"), ("start",)]


def test_status_not_changed_under_focus(make):
    dlg = make()
    _at(dlg, "a.wav")
    dlg._status.HasFocus = lambda: True
    _list_key(dlg, wx.WXK_SPACE)
    assert dlg._status.GetValue() == "Aucun media"           # Orca ne le relit pas
    evt = wx.FocusEvent(wx.wxEVT_SET_FOCUS, dlg._status.GetId())
    evt.SetEventObject(dlg._status)
    dlg._status.GetEventHandler().ProcessEvent(evt)          # relu en y entrant
    assert dlg._status.GetValue() == "playing: a.wav"
    dlg._status.HasFocus = lambda: False
    _list_key(dlg, wx.WXK_SPACE)
    assert dlg._status.GetValue() == "paused: a.wav"
    assert dialog_mod.STATUS_MS == 200


# ----------------------------------------------------------------------
# Raccourcis depuis chaque champ
# ----------------------------------------------------------------------

def _fields(dlg):
    return {"autoplay": dlg._autoplay, "loop": dlg._loop, "volume": dlg._volume,
            "filtre": dlg._filter, "tri": dlg._sort, "case": dlg._option}


@pytest.mark.parametrize("name", ["autoplay", "loop", "volume", "filtre", "tri", "case"])
def test_keys_from_every_field(make, name):
    dlg = make(option_label="&Un media par piste")
    field = _fields(dlg)[name]
    _at(dlg, "a.wav")
    _calls(dlg)
    assert not _field_key(dlg, field, wx.WXK_SPACE, ctrl=True)
    assert not _field_key(dlg, field, wx.WXK_RIGHT, ctrl=True)
    assert not _field_key(dlg, field, ord(">"), uni=ord(">"))
    assert not _field_key(dlg, field, ord("L"), ctrl=True)
    assert _calls(dlg) == [("load", "a.wav"), ("start",), ("forward", 5.0), ("load", "b.wav"),
                           ("start",), ("loop", True)]
    assert _field_key(dlg, field, ord("W"))                  # lettres : au champ
    assert _field_key(dlg, field, ord("W"), shift=True)
    # Espace : au champ, sauf les listes déroulantes (Lecture / Pause, essai de 23d1)
    assert _field_key(dlg, field, wx.WXK_SPACE) == (name not in ("filtre", "tri"))
    assert _field_key(dlg, field, ord("A"), ctrl=True)
    assert _field_key(dlg, field, wx.WXK_RIGHT, alt=True)
    assert _field_key(dlg, field, wx.WXK_DOWN)


def test_status_line_keeps_its_arrows(make):
    dlg = make()
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE)
    _calls(dlg)
    for code, kw in ((wx.WXK_RIGHT, {}), (wx.WXK_LEFT, {}), (wx.WXK_RIGHT, {"ctrl": True}),
                     (wx.WXK_LEFT, {"ctrl": True})):
        assert _field_key(dlg, dlg._status, code, **kw)
    assert not _field_key(dlg, dlg._status, wx.WXK_SPACE, ctrl=True)
    assert not _field_key(dlg, dlg._status, ord(">"))       # les autres touches : prises
    assert not _field_key(dlg, dlg._status, wx.WXK_SPACE)   # Espace aussi (23d1 W2)
    assert _calls(dlg) == [("start",), ("load", "b.wav"), ("start",), ("toggle",)]
    assert dlg.beeps == []


def test_buttons_have_no_key_hook(make):
    dlg = make(action_label="&Insérer")
    _at(dlg, "a.wav")
    for btn in (dlg._ok_btn, dlg._action_btn):
        assert _field_key(dlg, btn, wx.WXK_SPACE, ctrl=True)   # Entrée native gardée
    assert dlg.p.calls == [("loop", False), ("volume", 0)]


# ----------------------------------------------------------------------
# Dossiers, fermeture, Ok
# ----------------------------------------------------------------------

def test_folder_change_keeps_the_sound(make, media):
    dlg = make(autoplay=True)
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE)
    dlg._cursor_moved()
    pending = dlg._autoplay_call
    _calls(dlg)
    dlg.activate(_row(dlg, "Sub"))
    assert dlg.get_dir() == os.path.join(media, "Sub")
    assert _calls(dlg) == [] and dlg.p.state == PLAYING and dlg._play_mode == PLAYING
    assert not pending.IsRunning() and dlg._autoplay_call is None
    dlg.go_up()
    assert _calls(dlg) == [] and dlg._play_mode == PLAYING
    _at(dlg, "b.wav")
    assert dlg.autoplay_now() and _calls(dlg) == [("load", "b.wav"), ("start",)]


def test_validation_stops_the_preview(make):
    dlg = make(autoplay=True)
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE)
    dlg._cursor_moved()
    pending = dlg._autoplay_call
    _calls(dlg)
    assert dlg.activate(_row(dlg, "a.wav"))
    assert _calls(dlg) == [("stop",)] and not pending.IsRunning()
    assert dlg.get_mode() == MediaBrowserDialog.ENTER


def test_stop_preview_without_media_does_nothing(make):
    dlg = make()
    _calls(dlg)
    dlg.stop_preview()
    assert _calls(dlg) == []


def test_cancel_and_close_stop_the_preview(make):
    dlg = make()
    _at(dlg, "a.wav")
    _list_key(dlg, wx.WXK_SPACE)
    _calls(dlg)
    evt = wx.CommandEvent(wx.wxEVT_BUTTON, wx.ID_CANCEL)
    dlg._on_cancel(evt)
    assert _calls(dlg) == [("stop",)] and evt.GetSkipped()
    close = wx.CloseEvent(wx.wxEVT_CLOSE_WINDOW)
    dlg._on_cancel(close)
    assert _calls(dlg) == [("stop",)] and close.GetSkipped()


def test_destroy_stops_timer_and_preview(media):
    p = FakePreviewer()
    dlg = MediaBrowserDialog(None, start=media, previewer=p, bell=lambda: None)
    dlg._list.SetSelection(_row(dlg, "a.wav"))
    dlg.preview_toggle()
    timer = dlg._timer
    p.calls.clear()
    dlg.Destroy()
    assert p.calls == [("stop",)] and not timer.IsRunning()


def test_ok_button_acts_like_enter(make, media):
    dlg = make()
    _at(dlg, "Sub")
    evt = wx.CommandEvent(wx.wxEVT_BUTTON, dlg._ok_btn.GetId())
    evt.SetEventObject(dlg._ok_btn)
    dlg._ok_btn.GetEventHandler().ProcessEvent(evt)
    assert dlg.get_dir() == os.path.join(media, "Sub") and dlg.get_mode() is None
    dlg.go_up()
    _at(dlg, "b.wav")
    assert dlg.do_ok() and dlg.get_mode() == MediaBrowserDialog.ENTER
    assert [os.path.basename(p) for p in dlg.get_paths()] == ["b.wav"]


def test_ok_button_gives_the_focus_back_to_the_list(make):
    dlg = make()
    focus = []
    dlg._list.SetFocus = lambda: focus.append("liste")
    _at(dlg, "Sub")
    dlg.do_ok()                                              # dossier ouvert : focus rendu
    assert focus == ["liste"]
    _at(dlg, "d.wav")
    dlg.do_ok()                                              # validé : le dialogue se ferme
    assert focus == ["liste"] and dlg.get_mode() == MediaBrowserDialog.ENTER


def test_ok_button_on_nothing_beeps(make, tmp_path):
    empty = tmp_path / "vide"
    empty.mkdir()
    dlg = make(start=str(empty))
    assert dlg.do_ok() is False and dlg.beeps == ["bell"] and dlg.get_mode() is None


# ----------------------------------------------------------------------
# Vraie Preview : volume, ligne d'état, tempo
# ----------------------------------------------------------------------

@pytest.fixture
def wav(tmp_path):
    path = str(tmp_path / "un.wav")
    sf.write(path, np.full((SR * 3, 2), 0.5, dtype=np.float32), SR, subtype="FLOAT")
    return path


def test_volume_ramp_then_constant(wav):
    p = Preview(SR)
    p.load(wav)
    p.play()
    assert np.allclose(p.render(4), 0.5)
    p.set_volume_db(-6.0206)
    assert p.volume_db == pytest.approx(-6.0206)
    y = p.render(4)[:, 0]
    assert np.allclose(y, [0.5, 0.4375, 0.375, 0.3125], atol=1e-4)    # rampe sur le bloc
    assert np.allclose(p.render(3), 0.25, atol=1e-4)                   # puis constant
    p.set_volume_db(0)
    p.render(1)                                                        # bloc d'une image
    assert np.allclose(p.render(2), 0.5)
    p.set_volume_db(-120)
    p.render(10)
    assert np.abs(p.render(10)).max() < 1e-6
    p.close()


def test_volume_applies_to_mix_into(wav):
    p = Preview(SR)
    p.load(wav)
    p.play()
    p.set_volume_db(-6.0206)
    p.render(1)
    mix = np.full((5, 2), 0.1, dtype=np.float32)
    p.mix_into(mix)
    assert np.allclose(mix, 0.35, atol=1e-4)
    p.close()


def test_transport_text(wav):
    p = Preview(SR)
    assert p.transport_text() == "Aucun media"
    p.load(wav)
    assert p.transport_text() == "Stop: 0:00 / 0:03"
    p.play()
    p.seek(1.2)
    assert p.transport_text() == "Play: 0:01 / 0:03"
    p.pause()
    assert p.transport_text() == "Pause: 0:01 / 0:03"
    p._stream.frames = 0
    assert p.transport_text() == "Pause: 0:01"                # durée inconnue
    p.close()


def _midi(tmp_path, events, name="t.mid"):
    return _mid(tmp_path / name, events)


def test_read_midi_first_tempo_or_120(tmp_path):
    a = _midi(tmp_path, [(0, tempo(90)), (0, on(60)), (TPB, off(60)), (0, tempo(200))])
    _ev, frames, bpm = read_midi(a, SR)
    assert bpm == pytest.approx(90) and frames == SR * 2 // 3
    b = _midi(tmp_path, [(0, on(60)), (TPB, off(60))], name="b.mid")
    assert read_midi(b, SR)[2] == DEFAULT_BPM == 120.0


def test_set_rate_retimes_and_keeps_the_place(tmp_path):
    syn = FakeSynth()
    s = MidiSource(_midi(tmp_path, [(0, on(60)), (TPB, off(60)), (TPB, on(62)), (TPB, off(62))]),
                   syn)
    assert s.bpm == 120.0 and s.rate == 1.0 and s.frames == 3 * Q
    s.read(Q + Q // 2)                                       # au milieu de la 2e noire
    assert s.set_rate(2.0) and s.bpm == 240.0
    assert s.frames == 3 * Q // 2 and s.position == int(round((Q + Q // 2) / 2))
    assert [f for f, _m in s._events] == [0, Q // 2, Q, 3 * Q // 2]
    syn.log.clear()
    syn.frame = 0
    s.read(Q)
    assert [m[:3] for m in syn.messages()] == [("on", 0, 62), ("off", 0, 62)]
    assert syn.messages()[0][-1] == Q // 4                   # à sa nouvelle image
    assert s.set_rate(0) is False and s.set_rate(-1) is False and s.rate == 2.0


def test_set_rate_in_the_tail_keeps_it(tmp_path):
    s = MidiSource(_midi(tmp_path, [(0, on(60)), (TPB, off(60))]), FakeSynth())
    s.read(Q + 100)                                          # 100 images dans la queue
    s.set_rate(0.5)
    assert s.frames == 2 * Q and s._pos == 2 * Q + 100 and not s.finished


def test_set_rate_does_not_replay_events(tmp_path):
    syn = FakeSynth()
    s = MidiSource(_midi(tmp_path, [(0, on(60)), (TPB, off(60)), (TPB, on(62))]), syn)
    s.read(Q + 10)
    s.set_rate(0.5)                                          # place recalculée, rien rejoué
    syn.log.clear()
    s.read(10)
    assert syn.messages() == []


def test_preview_change_tempo(tmp_path, wav):
    p = Preview(SR, soundfont="gm.sf2", synth_factory=FakeSynth)
    assert p.tempo is None and p.change_tempo(5) is None and p.error is None
    p.load(wav)
    assert p.change_tempo(5) is None and p.error == "tempo : fichiers MIDI seulement"
    p.load(_midi(tmp_path, [(0, tempo(112.4)), (0, on(60)), (TPB * 8, off(60))]))
    assert p.tempo == pytest.approx(112.4, abs=1e-3)
    assert p.change_tempo(5) == 117 and p.tempo == pytest.approx(117)
    assert p.change_tempo(-10) == 107
    assert p._stream.rate == pytest.approx(107 / p._stream.base_bpm)
    assert (TEMPO_MIN, TEMPO_MAX) == (20, 300)
    p._stream.set_rate(298 / p._stream.base_bpm)
    assert p.change_tempo(5) is None and p.error == "tempo entre 20 et 300 BPM"
    assert p.change_tempo(2) == 300
    p._stream.set_rate(22 / p._stream.base_bpm)
    assert p.change_tempo(-5) is None and p.change_tempo(-2) == 20
    p.close()


def test_dialog_with_a_real_preview(tmp_path, wav, make):
    p = Preview(SR)
    dlg = make(previewer=p, start=str(tmp_path), volume_db=-6)
    assert p.volume_db == -6
    _at(dlg, "un.wav")
    _list_key(dlg, wx.WXK_SPACE)
    assert p.state == PLAYING and dlg._status.GetValue() == "Play: 0:00 / 0:03"
    _list_key(dlg, wx.WXK_RIGHT)
    _list_key(dlg, wx.WXK_RIGHT)
    assert p.position == pytest.approx(2.0, abs=0.01) and dlg.beeps == []
    _list_key(dlg, wx.WXK_RIGHT, ctrl=True)                  # au-delà : fin
    _list_key(dlg, wx.WXK_RIGHT)
    assert dlg.beeps == ["bell"]                             # déjà à la fin
    _list_key(dlg, ord("5"), uni=ord("("))
    assert dlg.said == ["tempo : fichiers MIDI seulement"]
    p.close()                                                # dialogue détruit par la fixture


# ----------------------------------------------------------------------
# Démonstration
# ----------------------------------------------------------------------

def test_settings_path_follows_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert demo.settings_path() == str(tmp_path / "mediabrowser" / "settings.json")
    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert demo.settings_path() == os.path.expanduser("~/.config/mediabrowser/settings.json")


def test_settings_load_and_save(tmp_path):
    path = str(tmp_path / "x" / "settings.json")
    base = {"sort": "name", "sort_descending": False, "filter": ""}
    assert demo.load_settings(path) == {"autoplay": False, "loop": False, "volume_db": 0, **base}
    demo.save_settings({"autoplay": True, "loop": False, "volume_db": -6}, path)
    assert demo.load_settings(path) == {"autoplay": True, "loop": False, "volume_db": -6, **base}
    with open(path, "w") as f:
        f.write("pas du json")
    assert demo.load_settings(path)["volume_db"] == 0
    with open(path, "w") as f:
        json.dump([1, 2], f)
    assert demo.load_settings(path)["autoplay"] is False
    with open(path, "w") as f:
        json.dump({"loop": True, "autre": 1}, f)
    assert demo.load_settings(path) == {"autoplay": False, "loop": True, "volume_db": 0, **base}


def test_save_settings_failure_is_silent(tmp_path):
    blocker = tmp_path / "fichier"
    blocker.write_text("x")
    demo.save_settings({"autoplay": True}, str(blocker / "sous" / "s.json"))   # pas d'erreur


class FakeOutput:
    made = []
    fail = None

    def __init__(self, render, samplerate, device=None):
        self.render, self.samplerate, self.device = render, samplerate, device
        self.started = self.stopped = False
        FakeOutput.made.append(self)

    def start(self):
        if FakeOutput.fail:
            raise OSError(FakeOutput.fail)
        self.started = True

    def stop(self):
        self.stopped = True


@pytest.fixture
def fake_output(monkeypatch):
    monkeypatch.setattr(FakeOutput, "made", [])
    monkeypatch.setattr(FakeOutput, "fail", None)
    monkeypatch.setattr(mediapreview, "SoundDeviceOutput", FakeOutput)
    monkeypatch.setattr(mediapreview, "find_soundfont", lambda: "/sys/gm.sf2")
    return FakeOutput


def test_make_previewer(fake_output):
    p, out = demo.make_previewer("mon.sf2", 3, io.StringIO())
    assert isinstance(p, Preview) and p.soundfont == "mon.sf2"
    assert out.started and out.device == 3 and out.render == p.render and out.samplerate == 44100
    p.close()
    p, out = demo.make_previewer(None, None, io.StringIO())
    assert p.soundfont == "/sys/gm.sf2"
    p.close()


def test_make_previewer_output_fails(fake_output, monkeypatch):
    fake_output.fail = "sortie audio impossible : aucun périphérique"
    closed = []
    monkeypatch.setattr(Preview, "close", lambda self: closed.append(self))
    text = io.StringIO()
    assert demo.make_previewer(None, None, text) == (None, None)
    assert text.getvalue() == "Pré-écoute indisponible : sortie audio impossible : aucun périphérique\n"
    assert len(closed) == 1


def test_make_previewer_without_mediapreview(monkeypatch):
    monkeypatch.setitem(sys.modules, "mediapreview", None)
    text = io.StringIO()
    assert demo.make_previewer(None, None, text) == (None, None)
    assert text.getvalue().startswith("Pré-écoute indisponible : ")


class FakeDialog:
    made = []
    results = []

    def __init__(self, parent, start, **kw):
        self.start, self.kw = start, kw
        self.r = FakeDialog.results.pop(0)
        FakeDialog.made.append(self)
        kw["announce"]("Fin")

    def ShowModal(self):
        return self.r[0]

    def get_dir(self):
        return "/m"

    def get_filter_label(self):
        return "MIDI"

    def get_sort(self):
        return "date", True

    def get_mode(self):
        return "enter"

    def get_paths(self):
        return ["/m/a.wav"]

    def get_autoplay(self):
        return self.r[1]

    def get_loop(self):
        return True

    def get_volume_db(self):
        return -6

    def Destroy(self):
        pass


def test_demo_with_preview_keeps_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(demo.wx, "App", lambda redirect: type("A", (), {"Destroy": lambda s: None})())
    monkeypatch.setattr(FakeDialog, "made", [])
    monkeypatch.setattr(FakeDialog, "results", [(wx.ID_OK, True), (wx.ID_CANCEL, False)])
    monkeypatch.setattr(demo, "MediaBrowserDialog", FakeDialog)
    settings = str(tmp_path / "s.json")
    demo.save_settings({"autoplay": True, "loop": False, "volume_db": 3}, settings)
    events = []

    class P:
        def close(self):
            events.append("preview closed")

    class O:
        def stop(self):
            events.append("output stopped")

    seen = []

    def factory(soundfont, device, out):
        seen.append((soundfont, device))
        return P(), O()

    text = io.StringIO()
    assert demo.main(["prog", "/d", "--soundfont", "f.sf2", "--device", "7"], out=text,
                     previewer_factory=factory, settings_file=settings) == 0
    assert seen == [("f.sf2", 7)]
    first, second = FakeDialog.made
    assert first.start == "/d" and first.kw["autoplay"] is True and first.kw["volume_db"] == 3
    assert first.kw["action_label"] is None and isinstance(first.kw["previewer"], P)
    assert first.kw["filter_label"] is None and first.kw["sort"] == "name"
    assert first.kw["descending"] is False
    assert second.start == "/m" and second.kw["filter_label"] == "MIDI"
    assert second.kw["sort"] == "date" and second.kw["descending"] is True
    assert second.kw["autoplay"] is True and second.kw["loop"] is True and second.kw["volume_db"] == -6
    assert demo.load_settings(settings) == {"autoplay": False, "loop": True, "volume_db": -6,
                                            "sort": "date", "sort_descending": True,
                                            "filter": "MIDI"}
    assert text.getvalue() == "Fin\nenter\n  /m/a.wav\nFin\n"
    assert events == ["output stopped", "preview closed"]


def test_demo_device_by_name(monkeypatch, tmp_path):
    monkeypatch.setattr(demo.wx, "App", lambda redirect: type("A", (), {"Destroy": lambda s: None})())
    monkeypatch.setattr(FakeDialog, "made", [])
    monkeypatch.setattr(FakeDialog, "results", [(wx.ID_CANCEL, False)])
    monkeypatch.setattr(demo, "MediaBrowserDialog", FakeDialog)
    seen = []
    demo.main(["prog", "--device", "pulse"], out=io.StringIO(),
              previewer_factory=lambda sf2, dev, out: seen.append(dev) or (None, None),
              settings_file=str(tmp_path / "s.json"))
    assert seen == ["pulse"]
    with open(tmp_path / "s.json") as f:                 # sans pré-écoute : tri et filtre seuls (23b1)
        assert json.load(f) == {"autoplay": False, "loop": False, "volume_db": 0,
                                "sort": "date", "sort_descending": True, "filter": "MIDI"}


# ----------------------------------------------------------------------
# Dialogue affiché : vraies touches GTK
# ----------------------------------------------------------------------

GDK_KEY_PRESS, SHIFT, CONTROL = 8, 1, 4
K_SPACE, K_RIGHT = 0x20, 0xff53


def _flush(n=10):
    for _ in range(n):
        wx.Yield()


@pytest.fixture
def shown(make):
    if "__WXGTK__" not in wx.PlatformInfo:
        pytest.skip("GTK seulement")
    dlg = make()
    dlg.Show()
    dlg._list.SetFocus()
    _flush()
    return dlg


def _gtk(ctrl):
    import ctypes
    return ctypes.c_void_p(int(ctrl.GetGtkWidget()))


@pytest.mark.gui
def test_real_keys_on_list_checkbox_and_status(shown):
    from gtk_keys import send_real_key
    from mediabrowser.gtk_cursor import _tree_view
    dlg = shown
    _at(dlg, "a.wav")
    send_real_key(_tree_view(dlg._list), GDK_KEY_PRESS, K_SPACE, CONTROL)
    _flush()
    assert ("load", "a.wav") in dlg.p.calls and dlg.p.state == PLAYING
    dlg._loop.SetFocus()
    _flush()
    _calls(dlg)
    send_real_key(_gtk(dlg._loop), GDK_KEY_PRESS, K_SPACE, CONTROL)   # Ctrl+Espace : début
    _flush()
    assert _calls(dlg) == [("start",)]
    dlg._status.SetFocus()
    _flush()
    send_real_key(_gtk(dlg._status), GDK_KEY_PRESS, K_RIGHT, 0)
    _flush()
    assert _calls(dlg) == []                                 # flèche laissée au texte
