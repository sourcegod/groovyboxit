#python3
"""
    File: src/track_freeze.py
    Gel des pistes, côté données (Phase 9 étape 16d1, docs/DESIGN.md
    § Phase 9 étape 16a, G10, G12) : sans wx, sans Pattern.
    - une piste gelée garde, mis de côté, son contenu d'origine :
      {"kind", "slot", "channel", "midi_in", "midi_out", "audio_in",
      "effects", "post_fader", "events"} ; events : ses événements au
      format du .gvp, [time, etype, dur, channel, payload] ;
    - volume, pan, Mute, Solo et nom ne sont pas mis de côté : ils restent
      ceux de la piste, réglables pendant le gel (G10, G12) ;
    - None : piste non gelée ;
    - gardé par piste du pattern (clé "track_frozen" du .gvp) et dans le
      routeur (TrackRouter._track_frozen), comme les autres réglages ;
    - une description n'est jamais changée en place : copiée, ou remplacée
      (repointed), car elle peut être partagée avec l'état de l'Undo.
    Date: Mon, 07/12/2026
    Author: Coolbrother
"""
import copy

import track_effects

TRACK_AUDIO = "audio"

# Clé de la description → liste par piste (Pattern et TrackRouter)
SAVED_LISTS = {
    "kind":       "_track_kinds",
    "slot":       "_track_slots",
    "channel":    "_track_channels",
    "midi_in":    "_track_midi_ins",
    "midi_out":   "_track_midi_outs",
    "audio_in":   "_track_audio_ins",
    "effects":    "_track_effects",
    "post_fader": "_track_post_fader",
}


def frozen_values():
    """Réglages d'une piste gelée (G6, G10), par liste par piste : piste
    audio, sans effet (la chaîne est dans le rendu), Effets Pré-Fader (le
    volume et le pan viennent après le clip), ni entrée ni sortie MIDI, ni
    entrée audio. Slot et canal sont gardés (sans effet sur une piste
    audio)."""
    return {
        "_track_kinds": TRACK_AUDIO,
        "_track_effects": track_effects.default(),
        "_track_post_fader": True,
        "_track_midi_ins": "",
        "_track_midi_outs": "",
        "_track_audio_ins": "",
    }


def _event(value):
    """Un événement du .gvp [time, etype, dur, channel, payload] valide, ou
    None."""
    if not isinstance(value, (list, tuple)) or len(value) != 5:
        return None
    time, etype, dur, channel, payload = value
    if not isinstance(time, (int, float)) or isinstance(time, bool) \
            or not isinstance(etype, str) or not isinstance(payload, dict):
        return None
    return [time, etype, dur, channel, copy.deepcopy(payload)]


def normalize(saved):
    """Description d'une piste gelée lue du .gvp (copie), ou None : absente,
    abîmée, ou sans liste d'événements. Une clé de réglage manquante ou d'un
    mauvais type prend la valeur d'une piste neuve ; un événement abîmé est
    laissé."""
    if not isinstance(saved, dict) or not isinstance(saved.get("events"), list):
        return None
    out = {
        "kind":       saved.get("kind") if saved.get("kind") in ("midi", TRACK_AUDIO) else "midi",
        "slot":       _int(saved.get("slot"), 0),
        "channel":    _int(saved.get("channel"), 0),
        "midi_in":    _str(saved.get("midi_in")),
        "midi_out":   _str(saved.get("midi_out")),
        "audio_in":   _str(saved.get("audio_in")),
        "effects":    track_effects.normalize(saved.get("effects")),
        "post_fader": saved.get("post_fader") is not False,
    }
    out["events"] = [ev for ev in map(_event, saved["events"]) if ev is not None]
    return out


def _int(value, default):
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def _str(value):
    return value if isinstance(value, str) else ""


def normalize_list(lst, n):
    """Liste par piste lue du .gvp : n valeurs, None pour une piste non
    gelée ou une valeur abîmée."""
    lst = lst if isinstance(lst, list) else []
    out = [normalize(v) if v is not None else None for v in lst[:n]]
    return out + [None] * (n - len(out))


def copy_list(lst):
    """Copie profonde (to_dict : état de l'Undo, .gvp)."""
    return [copy.deepcopy(v) for v in lst]


def clip_files(saved):
    """Fichiers des clips audio mis de côté (G8 : « Enregistrer sous » les
    copie) ; [] pour une piste non gelée."""
    if not saved:
        return []
    return [ev[4].get("file", "") for ev in saved["events"]
            if ev[1] == "AUDIO" and ev[4].get("file")]


def repointed(saved, mapping):
    """Description dont les clips mis de côté pointent sur les fichiers
    copiés (mapping : ancien chemin relatif → nouveau) ; la même si rien ne
    change (jamais changée en place)."""
    if not saved:
        return saved
    changed = False
    events = []
    for ev in saved["events"]:
        rel = ev[4].get("file", "") if ev[1] == "AUDIO" else ""
        if rel in mapping and mapping[rel] != rel:
            ev = ev[:4] + [dict(ev[4], file=mapping[rel])]
            changed = True
        events.append(ev)
    return dict(saved, events=events) if changed else saved
