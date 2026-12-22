#python3
"""
    File: tests/test_freeze_window.py
    Rendu et gel des pistes dans la fenêtre principale (Phase 9 étape 16g1,
    tests de 16f1, docs/DESIGN.md § Phase 9 étape 16a G2-G14) — vraie
    fenêtre, projet dans un dossier temporaire :
    - menu Piste > Rendu / Gel des pistes : à la fin du menu, six
      éléments (rendu en une seule piste : 18d1), sans raccourci, ce qu'ils appellent ;
    - gel : piste audio jouant le clip de son rendu, fichier float 32 du
      dossier des prises, mono ou stéréo, libellé « [Gelée] », volume gardé,
      même son qu'avant, Undo ; pistes laissées (vide, sortie MIDI externe,
      déjà gelée) ; ligne Master ; enregistrement ;
    - dégel : contenu rendu, mix du moment gardé, Ctrl+Z revient au gel,
      piste non gelée ;
    - stems : une piste audio juste après chacune, nom, originales mutées,
      sélection vidée, piste courante, annonce aux numéros d'après
      l'insertion, Undo, maximum des Préférences, mono, piste gelée ;
    - verrou : enregistrement (R, Shift+R, Ctrl+R), coller (Ctrl+V,
      Shift+V), couper (Ctrl+X), effacer (Ctrl+Suppr, Edition > Supprimer),
      grille, Propriétés, éditeur MIDI, effets (dont Effets Pré-Fader),
      traitements audio ; une autre piste reste libre ;
    - projet : enregistré et relu, Enregistrer sous copie les clips mis de
      côté.
    Date: Tue, 08/12/2026
    Author: Coolbrother
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np
import pytest
import soundfile as sf
import wx

import track_effects
from audio import audio_export
from pattern import TapeEvent, ETYPE_AUDIO, ETYPE_GRID
from ui import menu_bar
from test_add_tracks_window import (_main_window, win, _key, _store, _aligned,   # noqa: F401
                                    _max_tracks)

pytestmark = pytest.mark.gui


@pytest.fixture
def proj(win, tmp_path, monkeypatch):
    """Projet dans tmp_path ; pistes 2 et 4 (indices 1 et 3) jouent une
    frappe ; piste 2 avec un écho et à volume 60."""
    monkeypatch.setattr(win, "_project_path", str(tmp_path / "p.gvp"))
    monkeypatch.setattr(win, "_audio_dir", "")
    live = win._player._pattern
    for t in (1, 3):
        live._tape[t].append(TapeEvent(ETYPE_GRID, payload={"pad": 1, "vel": 100}, time=2))
    fx = track_effects.default()
    fx["effects"] = [track_effects.new_effect("delay")]
    win._router._track_effects[1] = fx
    win._router._track_volumes[1] = 60
    win._sync_effects_chain()
    win._player._cur_track = 1
    return tmp_path


def _audios(tmp_path):
    folder = tmp_path / "Audios"
    return sorted(os.listdir(folder)) if folder.is_dir() else []


def _heard(win, track):
    """La piste telle qu'on l'entend, en régime établi."""
    p = win._player
    return audio_export.render_pattern(p._pattern, p.tempo_map(), win._router,
                                       p.voice_manager, end=audio_export.END_LOOP,
                                       tracks=[track])


def _sub_items():
    piste = dict((ti, items) for ti, _l, items in menu_bar.MENUS)["Piste"]
    return piste


# ---------------------------------------------------------------------------
# Menu (G2)
# ---------------------------------------------------------------------------

def test_submenu_is_the_last_of_the_track_menu():
    items = [it for it in _sub_items() if it is not None]
    sub = items[-1]
    assert isinstance(sub, menu_bar.Submenu) and sub.label == "Rendu / &Gel des pistes"
    assert [(it.label, it.call, it.args, it.accel) for it in sub.items] == [
        ("Rendu en pistes stems M&ono (muter les originaux)", "_render_stems", (True,), None),
        ("Rendu en pistes stems S&téréo (muter les originaux)", "_render_stems", (False,), None),
        ("Rendu en une seule &piste…", "_render_single_track", (), None),     # 18d1
        ("&Geler les pistes en Mono", "_freeze_tracks", (True,), None),
        ("Geler les pistes en &Stéréo", "_freeze_tracks", (False,), None),
        ("&Dégeler les pistes", "_unfreeze_tracks", (), None)]


def test_menu_items_run_in_the_window(win, proj):
    sub = [it for it in _sub_items() if it is not None][-1]
    menu_bar.run(win, sub.items[4])                       # Geler en Stéréo
    assert win._router.is_frozen(1)
    menu_bar.run(win, sub.items[5])                       # Dégeler
    assert not win._router.is_frozen(1)


# ---------------------------------------------------------------------------
# Gel (G5-G8, G10, G13)
# ---------------------------------------------------------------------------

def test_freeze_the_current_track(win, proj):
    assert win._freeze_tracks() == [1]
    assert win.statuses[-1] == "Gel stéréo de la piste 2" and win.beeps == []
    assert win._undo.last_entry().title == "Gel stéréo de la piste 2"
    r, store, live = win._router, _store(win), win._player._pattern
    assert r.is_frozen(1) and store.is_frozen(1) and r._track_kinds[1] == "audio"
    assert r._track_effects[1] == track_effects.default() and r._track_volumes[1] == 60
    assert store._track_frozen[1]["effects"]["effects"][0]["name"] == "delay"
    clips = [e for e in live._tape[1] if e.etype == ETYPE_AUDIO]
    assert [c.payload["file"] for c in clips] == ["Audios/p_pattern01_piste02_gel_001.wav"]
    assert [e.payload for e in store._tape[1]] == [clips[0].payload]
    _aligned(win)


def test_freeze_file_is_float_stereo_or_mono(win, proj):
    win._freeze_tracks()
    win._player._cur_track = 3
    win._freeze_tracks(mono=True)
    assert win.statuses[-1] == "Gel mono de la piste 4"
    a = sf.info(str(proj / "Audios" / "p_pattern01_piste02_gel_001.wav"))
    b = sf.info(str(proj / "Audios" / "p_pattern01_piste04_gel_001.wav"))
    assert (a.subtype, a.channels, b.subtype, b.channels) == ("FLOAT", 2, "FLOAT", 1)
    n = round(win._player.tempo_map().secs(16) * a.samplerate)
    assert a.frames == b.frames == n                       # la longueur du pattern


def test_frozen_track_label(win, proj):
    win._freeze_tracks()
    assert win._track_list.GetString(1).endswith("- Audio 1 [Gelée]")
    assert "[Gelée]" not in win._track_list.GetString(3)


def test_frozen_track_sounds_the_same(win, proj):
    before = _heard(win, 1)
    win._freeze_tracks()
    after = _heard(win, 1)
    assert before.data.any() and np.allclose(after.data, before.data, atol=2e-4)


def test_selected_tracks_and_left_ones(win, proj):
    win._track_editor._sel_tracks = {1, 3, 5}
    assert win._freeze_tracks() == [1, 3]
    assert win.statuses[-1] == "Gel stéréo des pistes 2, 4 ; laissées : piste 6 vide"
    assert not win._router.is_frozen(5)


def test_external_midi_out_and_already_frozen_are_left(win, proj):
    win._freeze_tracks()
    win._router._track_midi_outs[3] = "Synthé externe"
    win._track_editor._sel_tracks = {1, 3}
    assert win._freeze_tracks() == []
    assert win.beeps == [1]
    assert win.statuses[-1] == ("Gel stéréo : aucune piste — piste 2 déjà gelée ; "
                                "piste 4 : sortie MIDI externe")


def test_empty_track_refused_without_undo(win, proj):
    win._player._cur_track = 6
    entries = win._undo.last_entry()
    assert win._freeze_tracks(mono=True) == []
    assert win.statuses[-1] == "Gel mono : aucune piste — piste 7 vide" and win.beeps == [1]
    assert win._undo.last_entry() is entries and _audios(proj) == []


def test_master_line_no_object(win, proj):
    win._toggle_master_shown()
    win._track_list.SetSelection(win._router.num_tracks)
    for run in (win._freeze_tracks, win._unfreeze_tracks, win._render_stems):
        assert run() == []
        assert win.statuses[-1] == "Master : sans objet"
    win._toggle_master_shown()


@pytest.mark.parametrize("state", ["recording", "count_in"])
def test_refused_while_recording(win, proj, state):
    if state == "recording":
        win._player.recording = True
    else:
        win._player._count_in = 2
    try:
        assert win._freeze_tracks() == [] and win._render_stems() == []
        assert win._unfreeze_tracks() == []
        assert win.statuses[-1] == "Dégel : impossible pendant l'enregistrement"
        assert not win._router.is_frozen(1) and _audios(proj) == []
    finally:
        win._player.recording, win._player._count_in = False, 0


def test_undo_of_freeze(win, proj):
    win._freeze_tracks()
    win._undo_action()
    r = win._router
    assert not r.is_frozen(1) and r._track_kinds[1] == "midi"
    assert r._track_effects[1]["effects"][0]["name"] == "delay"
    assert [e.etype for e in win._player._pattern._tape[1]] == [ETYPE_GRID]
    assert "[Gelée]" not in win._track_list.GetString(1)
    assert _audios(proj) == ["p_pattern01_piste02_gel_001.wav"]    # fichier gardé


# ---------------------------------------------------------------------------
# Dégel (G12)
# ---------------------------------------------------------------------------

def test_unfreeze_restores_the_content(win, proj):
    win._freeze_tracks()
    win._router._track_volumes[1] = 30                     # réglé pendant le gel
    assert win._unfreeze_tracks() == [1]
    assert win.statuses[-1] == "Dégel de la piste 2"
    r = win._router
    assert r._track_kinds[1] == "midi" and r._track_volumes[1] == 30
    assert r._track_effects[1]["effects"][0]["name"] == "delay"
    assert [e.etype for e in win._player._pattern._tape[1]] == [ETYPE_GRID]
    assert not _store(win).is_frozen(1)
    assert _audios(proj) == ["p_pattern01_piste02_gel_001.wav"]    # fichier gardé
    _aligned(win)


def test_undo_of_unfreeze_comes_back_frozen(win, proj):
    win._freeze_tracks()
    win._unfreeze_tracks()
    assert win._undo.last_entry().title == "Dégel de la piste 2"
    win._undo_action()
    assert win._router.is_frozen(1) and win._track_list.GetString(1).endswith("[Gelée]")


def test_unfreeze_a_track_not_frozen(win, proj):
    win._player._cur_track = 4
    assert win._unfreeze_tracks() == []
    assert win.statuses[-1] == "Dégel : piste 5 non gelée" and win.beeps == [1]


def test_unfreeze_selected_with_one_not_frozen(win, proj):
    win._track_editor._sel_tracks = {1, 3}
    win._freeze_tracks()
    win._track_editor._sel_tracks = {1, 3, 4}
    assert win._unfreeze_tracks() == [1, 3]
    assert win.statuses[-1] == "Dégel des pistes 2, 4 ; piste 5 non gelée"


# ---------------------------------------------------------------------------
# Rendu en stems (G9)
# ---------------------------------------------------------------------------

def test_stems_after_each_track(win, proj):
    _store(win)._track_names[1] = "Batterie"
    win._track_editor._sel_tracks = {1, 3}
    assert win._render_stems() == [2, 5]
    r, store = win._router, _store(win)
    assert r.num_tracks == 18 and _aligned(win) == 18
    assert store._track_names[2] == "Batterie (rendu)" and store._track_names[5] == "Track_04 (rendu)"
    assert [r._track_kinds[t] for t in (1, 2, 4, 5)] == ["midi", "audio", "midi", "audio"]
    assert [r._track_mutes[t] for t in (1, 2, 4, 5)] == [True, False, True, False]
    assert [store._track_mutes[t] for t in (1, 2, 4, 5)] == [True, False, True, False]
    assert (r._track_volumes[2], r._track_pans[2]) == (100, 0)
    assert r._track_effects[2] == track_effects.default()
    clips = [e.payload["file"] for e in win._player._pattern._tape[2]]
    assert clips == ["Audios/p_pattern01_piste02_rendu_001.wav"]
    assert win._player._cur_track == 2 and win._track_editor._sel_tracks == set()
    assert win.statuses[-1] == ("Rendu en stems stéréo : pistes 3, 6 ; originales mutées : "
                                "pistes 2, 5")
    assert win._undo.last_entry().title == "Rendu en stems stéréo des pistes 2, 4"


def test_stem_is_post_fader(win, proj):
    win._track_editor._sel_tracks = {1}
    heard = _heard(win, 1)
    win._render_stems()
    stem = _heard(win, 2)                                  # volume 100, sans effet
    assert np.allclose(stem.data, heard.data, atol=2e-4)


def test_stems_left_numbers_after_insertion(win, proj):
    win._track_editor._sel_tracks = {1, 3, 5}
    assert win._render_stems(mono=True) == [2, 5]
    assert win.statuses[-1] == ("Rendu en stems mono : pistes 3, 6 ; originales mutées : "
                                "pistes 2, 5 ; laissées : piste 8 vide")
    info = sf.info(str(proj / "Audios" / "p_pattern01_piste02_rendu_001.wav"))
    assert info.channels == 1 and info.subtype == "FLOAT"


def test_undo_of_stems(win, proj):
    win._track_editor._sel_tracks = {1, 3}
    win._render_stems()
    win._undo_action()
    r = win._router
    assert r.num_tracks == 16 and _aligned(win) == 16
    assert r._track_mutes[1] is False and r._track_kinds[2] == "midi"


def test_stems_over_the_maximum(win, proj, monkeypatch):
    _max_tracks(monkeypatch, 17)
    win._track_editor._sel_tracks = {1, 3}
    assert win._render_stems() == []
    assert win.statuses[-1] == ("Rendu en stems stéréo impossible : maximum 17 pistes, "
                                "1 piste possible")
    assert win.beeps == [1] and _audios(proj) == [] and win._router.num_tracks == 16


def test_stem_of_a_frozen_track(win, proj):
    win._freeze_tracks()
    assert win._render_stems() == [2]
    assert win._router.is_frozen(1) and not win._router.is_frozen(2)


def test_stems_of_empty_tracks_refused(win, proj):
    win._player._cur_track = 7
    assert win._render_stems() == []
    assert win.statuses[-1] == "Rendu en stems stéréo : aucune piste — piste 8 vide"
    assert win._router.num_tracks == 16


# ---------------------------------------------------------------------------
# Verrou des pistes gelées (G11)
# ---------------------------------------------------------------------------

@pytest.fixture
def frozen(win, proj):
    win._freeze_tracks()
    win.statuses.clear()
    win.beeps.clear()
    tape = list(win._player._pattern._tape[1])
    return lambda: (win._player._pattern._tape[1] == tape and win._router.is_frozen(1))


def _refused(win, action, track=2):
    assert win.statuses[-1] == f"{action} : piste {track} gelée" and win.beeps


@pytest.mark.parametrize("key, kw, action", [
    (ord('R'), dict(ukey=ord('r')), "Rec"),
    (ord('R'), dict(shift=True), "Remplacement"),
    (ord('R'), dict(ctrl=True), "Rec"),
    (ord('V'), dict(ctrl=True), "Coller"),
    (ord('V'), dict(shift=True), "Coller par fusion"),
    (ord('X'), dict(ctrl=True), "Couper avec silence"),           # 28d1
    (ord('D'), dict(ctrl=True), "Couper sans silence"),           # 28d1 (X8)
    (wx.WXK_DELETE, dict(ctrl=True), "Effacer sans presse-papier"),
])
def test_keys_refused_on_a_frozen_track(win, frozen, monkeypatch, key, kw, action):
    _key(win, monkeypatch, key, **kw)
    _refused(win, action)
    assert frozen() and not win._player.recording and win._player._count_in == 0


def test_copy_allowed_on_a_frozen_track(win, frozen, monkeypatch):
    """Ctrl+C reste permis sur une piste gelée (Phase 9 étape 28d3, § 28a1
    X8) : rien ne change, le presse-papier se remplit."""
    win._track_editor._clipboard = None
    _key(win, monkeypatch, ord('C'), ctrl=True)
    assert win.statuses[-1].startswith("Copié : piste 2 de ")
    assert not win.beeps and win._track_editor.has_clipboard() and frozen()


def test_edit_delete_refused(win, frozen):
    win._edit_remove("Effacer sans presse-papier")
    _refused(win, "Effacer sans presse-papier")
    assert frozen()


def test_grid_refused_and_cell_kept(win, frozen):
    win._set_cell(0, 0, True)
    _refused(win, "Grille")
    assert frozen() and win._cells[0][0].GetValue() is False


@pytest.mark.parametrize("run, action", [
    (lambda w: w._track_properties_dialog(), "Propriétés de la piste"),
    (lambda w: w._open_midi_editor_window(), "Éditeur MIDI"),
    (lambda w: w._menu_add_effect("amplifier"), "Ajouter un effet"),
    (lambda w: w._add_effect_dialog(), "Ajouter un effet"),
    (lambda w: w._effect_params_dialog(), "Paramètres des effets"),
    (lambda w: w._menu_toggle_effects(), "Activer / retirer les effets"),
    (lambda w: w._menu_apply_effects(), "Appliquer les effets"),
    (lambda w: w._menu_toggle_post_fader(), "Effets Pré-Fader"),
    (lambda w: w._toggle_effects_bypass(), "Bypass de la chaîne"),
    (lambda w: w._toggle_all_effects_bypass(), "Bypass des effets"),
    (lambda w: w._menu_audio_direct("Inverser"), "Inverser"),
    (lambda w: w._menu_audio_dialog("gain"), "Gain"),
])
def test_commands_refused_on_a_frozen_track(win, frozen, run, action):
    fx = track_effects.copy_list(win._router._track_effects)
    pf = list(win._router._track_post_fader)
    run(win)
    assert win.statuses[-1].startswith(action) and win.statuses[-1].endswith("piste 2 gelée")
    assert frozen() and win._router._track_effects == fx and win._router._track_post_fader == pf
    assert win._midi_editor_window is None or not win._midi_editor_window.IsShown()


def test_selection_with_a_frozen_track_is_refused(win, frozen):
    win._track_editor._sel_tracks = {1, 3}
    win._menu_toggle_post_fader()
    assert win.statuses[-1] == "Effets Pré-Fader : piste 2 gelée"
    assert win._router._track_post_fader[3] is True


def test_another_track_stays_free(win, frozen):
    win._player._cur_track = 3
    win._menu_add_effect("amplifier")
    assert win._router._track_effects[3]["effects"][0]["name"] == "amplifier"
    win._set_cell(0, 0, True)
    assert win._cells[0][0].GetValue() is True


def test_volume_pan_mute_solo_name_stay_free(win, frozen):
    win._menu_track_mute()
    assert win._router._track_mutes[1] is True
    win._router._track_volumes[1] = 20
    assert win._router.bus_fader(1)[0] == pytest.approx(0)          # muette
    win._menu_track_mute()
    assert win._router.bus_fader(1)[0] == pytest.approx(0.04)       # GM, type d'origine


# ---------------------------------------------------------------------------
# Projet (G8)
# ---------------------------------------------------------------------------

def test_saved_and_reopened(win, proj):
    win._freeze_tracks()
    win._save_project()
    text = open(win._project_path, encoding="utf-8").read()
    assert '"track_frozen"' in text and "p_pattern01_piste02_gel_001.wav" in text
    win._router._track_frozen[1] = None
    win._load_project()
    assert win._router.is_frozen(1) and win._track_list.GetString(1).endswith("[Gelée]")
    assert win._unfreeze_tracks() == [1] and win._router._track_kinds[1] == "midi"


def test_save_as_copies_the_clips_put_aside(win, proj):
    take = proj / "Audios" / "p_pattern01_piste06_take_001.wav"
    take.parent.mkdir(exist_ok=True)
    sf.write(str(take), np.full(4410, 0.25, np.float32), 44100)
    r, live = win._router, win._player._pattern
    r._track_kinds[5] = "audio"
    live._tape[5] = [TapeEvent(ETYPE_AUDIO, payload={"file": "Audios/" + take.name, "gain": 1.0},
                               time=0)]
    win._player._cur_track = 5
    assert win._freeze_tracks() == [5]
    new = proj / "Neuf" / "Chanson.gvp"
    new.parent.mkdir()
    win._move_takes(win._project_path, str(new))
    rel = "Audios/Chanson_pattern01_piste06_take_001.wav"
    assert (new.parent / rel).is_file()
    assert r._track_frozen[5]["events"][0][4]["file"] == rel
    assert _store(win)._track_frozen[5]["events"][0][4]["file"] == rel



def test_selection_out_of_the_pattern_ignored(win, proj):
    win._track_editor._sel_tracks = {1, 40}
    assert win._freeze_tracks() == [1]
    assert win.statuses[-1] == "Gel stéréo de la piste 2"


def test_frozen_track_not_first_of_the_selection(win, proj):
    win._player._cur_track = 3
    win._freeze_tracks()
    win._track_editor._sel_tracks = {1, 3}
    win._player._cur_track = 1
    win._menu_toggle_post_fader()
    assert win.statuses[-1] == "Effets Pré-Fader : piste 4 gelée"
    assert win._router._track_post_fader[1] is True


def test_save_as_copies_the_clips_put_aside_in_another_pattern(win, proj):
    take = proj / "Audios" / "p_pattern02_piste01_take_001.wav"
    take.parent.mkdir(exist_ok=True)
    sf.write(str(take), np.full(4410, 0.25, np.float32), 44100)
    other = win._pattern_list[1]
    other._track_kinds = list(other._track_kinds)
    other._track_kinds[0] = "audio"
    other._tape[0] = [TapeEvent(ETYPE_AUDIO, payload={"file": "Audios/" + take.name,
                                                      "gain": 1.0}, time=0)]
    gel = TapeEvent(ETYPE_AUDIO, payload={"file": "Audios/gel.wav", "gain": 1.0}, time=0)
    other.freeze_track(0, gel)
    new = proj / "Neuf" / "Chanson.gvp"
    new.parent.mkdir()
    win._move_takes(win._project_path, str(new))
    rel = "Audios/Chanson_pattern02_piste01_take_001.wav"
    assert (new.parent / rel).is_file()
    assert other._track_frozen[0]["events"][0][4]["file"] == rel
