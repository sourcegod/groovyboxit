#python3
"""
    File: src/media_insert.py
    Insertion de medias (audio, MIDI) dans un pattern, à une position (Phase
    9 étape 21d1, docs/DESIGN.md § Phase 9 étape 21a1 M4 à M12). Sans wx ni
    player, portable C/C++ : plan_insert calcule tout (pistes visées,
    événements, tempos, longueur) sans rien changer ; apply_plan l'applique
    à un Pattern (le store, puis le pattern joué) ; le routeur, la fenêtre,
    l'Undo et la copie des fichiers audio appartiennent à l'UI.

    Règles :
    - M5 / M6 : on_current (Entrée) : le premier media va sur la piste
      courante s'il est de son type (MIDI : toutes ses pistes fusionnées,
      canal de la piste courante) ; sinon, et pour les suivants : nouvelles
      pistes (audio : une ; MIDI : une par piste du fichier, son canal) ;
    - M12 : separate (« Un media par piste ») : chaque media à la position ;
      sinon bout à bout, une chaîne par type depuis la position (audio sur
      une piste ; MIDI : la piste k de chaque fichier sur la même piste) ;
    - M7 : un clip audio dure la durée de son fichier (secondes → pas par
      la carte de tempo finale) ;
    - M8 : MIDI en noires → pas du pattern ; notes arrondies au pas, durées
      en ms au tempo final ; CC / Program Change / Pitch Bend au temps
      exact ; entête (CC0, CC32, Program Change) à la position ; CC7 / CC10
      d'entête : volume / pan d'une nouvelle piste, ignorés sur la piste
      courante ; with_tempo : les tempos du fichier remplacent ceux du
      pattern sur la durée du media, le tempo d'origine est remis après
      (séparés : le premier fichier MIDI seul) ;
    - M9 : pattern allongé jusqu'à la fin du media (au plus MAX_BARS, le
      reste coupé et compté).
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import math

from pattern import (Pattern, TapeEvent, ETYPE_PATCH, ETYPE_CC, ETYPE_PGM, ETYPE_BEND,
                     ETYPE_AUDIO, TRACK_AUDIO, TRACK_MIDI, clip_payload)
from tempo_map import TempoMap, normalize_changes

AUDIO, MIDI = TRACK_AUDIO, TRACK_MIDI


class AudioMedia:
    """Fichier audio déjà copié dans le projet : name (affiché), file (chemin
    relatif du clip), frames, samplerate."""

    kind = AUDIO

    def __init__(self, name, file, frames, samplerate):
        self.name, self.file = name, file
        self.frames, self.samplerate = int(frames), int(samplerate)

    def seconds(self):
        return self.frames / self.samplerate if self.samplerate > 0 else 0.0


class Lane:
    """Une piste visée : la courante (current) ou une nouvelle ; kind, name,
    channel ; volume / pan d'entête (nouvelle piste) ; events ajoutés."""

    def __init__(self, kind, name="", channel=0, current=False):
        self.kind, self.name, self.channel, self.current = kind, name, channel, current
        self.volume = self.pan = None
        self.events = []
        self.header_done = False
        self.header_media = None      # seul le premier media posé donne l'entête


class InsertPlan:
    """Résultat de plan_insert.

    current   : Lane de la piste courante, ou None
    new_lanes : nouvelles pistes, dans l'ordre (insérées après la courante)
    start_bpm, tempo_changes : carte de tempo finale (inchangée sans tempo)
    tempo_inserted : vrai si des tempos de fichier ont été insérés
    num_bars  : mesures du pattern après l'insertion
    lengthened : vrai si le pattern a été allongé ; cut : fin coupée (MAX_BARS)
    moved_notes, lost_events, mix_ignored (CC7 / CC10 sur la piste courante)
    signatures : signatures de fichiers MIDI différentes de celle du pattern
    """

    def __init__(self):
        self.current = None
        self.new_lanes = []
        self.start_bpm = None
        self.tempo_changes = None
        self.tempo_inserted = False
        self.num_bars = 1
        self.lengthened = False
        self.cut = False
        self.moved_notes = 0
        self.lost_events = 0
        self.mix_ignored = 0
        self.signatures = []
        self.end = 0.0                # fin du dernier media posé, en pas (Ripple, 30d1)

    def lanes(self):
        return ([self.current] if self.current is not None else []) + self.new_lanes

    def is_empty(self):
        return not any(lane.events for lane in self.lanes())


def _exact(x):
    """Entier si x l'est (positions de l'import), sinon float."""
    f = float(x)
    return int(f) if f == int(f) else f


def merge_tempos(start_bpm, changes, at, end, file_tempos):
    """Carte (tempo de départ, changements) où file_tempos ([(pas depuis
    at, bpm)], le premier en 0) remplace le tempo sur [at, end[ ; le tempo
    d'origine en vigueur à end y est remis. Changements normalisés."""
    orig = TempoMap(start_bpm, changes)
    after = orig.bpm_at(end)
    kept = [(p, b) for p, b in orig.changes if p < at or p >= end]
    new_start = orig.start_bpm
    new = []
    for p, b in file_tempos:
        pos = at + p
        if pos >= end:
            continue
        if pos <= 0:
            new_start = b
        else:
            new.append((pos, b))
    restore = [] if any(p == end for p, _b in kept) else [(end, after)]
    merged = sorted(kept + new + restore, key=lambda c: c[0])
    return new_start, normalize_changes(new_start, merged)


def plan_insert(pattern, media, pos, *, on_current, current_kind, current_channel=0,
                separate=True, with_tempo=False):
    """Plan de l'insertion des medias (AudioMedia, midi_import.MidiMedia)
    dans pattern à la position pos (pas) ; rien n'est changé."""
    plan = InsertPlan()
    num_steps = pattern._num_steps
    spq = pattern.steps_per_quarter()
    pos = max(0.0, float(pos))

    def current_lane():
        if plan.current is None:
            plan.current = Lane(current_kind, channel=current_channel, current=True)
        return plan.current

    def new_lane(kind, name, channel=0):
        lane = Lane(kind, name, channel)
        plan.new_lanes.append(lane)
        return lane

    # Pistes visées et positions MIDI (en pas, indépendantes du tempo)
    midi_places = []                 # (media, départ, [lane par piste du fichier])
    audio_items = []                 # (media, lane, départ ou None : chaîne)
    if separate:
        for i, m in enumerate(media):
            here = on_current and i == 0 and m.kind == current_kind
            if m.kind == MIDI:
                lanes = ([current_lane()] * len(m.tracks) if here else
                         [new_lane(MIDI, t.name or m.name, t.channel) for t in m.tracks])
                midi_places.append((m, pos, lanes))
            else:
                audio_items.append((m, current_lane() if here else new_lane(AUDIO, m.name), pos))
    else:
        audio_lane, midi_lanes, midi_pos = None, [], pos
        for m in media:
            if m.kind == MIDI:
                if on_current and current_kind == MIDI:
                    lanes = [current_lane()] * len(m.tracks)
                else:
                    for k in range(len(midi_lanes), len(m.tracks)):
                        t = m.tracks[k]
                        midi_lanes.append(new_lane(MIDI, t.name or m.name, t.channel))
                    lanes = midi_lanes[:len(m.tracks)]
                midi_places.append((m, midi_pos, lanes))
                midi_pos += float(m.end) * spq
            else:
                if audio_lane is None:
                    audio_lane = (current_lane() if on_current and current_kind == AUDIO
                                  else new_lane(AUDIO, m.name))
                audio_items.append((m, audio_lane, None))

    # Signatures différentes (annoncées)
    sig = (pattern._num_beats, pattern._denumerator)
    plan.signatures = [m.signature for m, _p, _l in midi_places if m.signature != sig]

    # Tempos (M8), avant les positions audio et les durées
    start_bpm, changes = pattern._bpm, list(pattern._tempo_changes)
    if with_tempo and midi_places:
        for m, at, _lanes in (midi_places[:1] if separate else midi_places):
            end = at + float(m.end) * spq
            file_tempos = [(float(q) * spq, b) for q, b in m.tempos]
            if end > at:
                start_bpm, changes = merge_tempos(start_bpm, changes, at, end, file_tempos)
                plan.tempo_inserted = True
    tmap = TempoMap(start_bpm, changes, spq)
    if plan.tempo_inserted:
        plan.start_bpm, plan.tempo_changes = start_bpm, changes

    # Clips audio (M7) : séparés à la position, sinon bout à bout
    ends = []
    chain = pos
    for m, lane, at in audio_items:
        start = chain if at is None else at
        end = tmap.steps(tmap.secs(start) + m.seconds())
        lane.events.append(TapeEvent(ETYPE_AUDIO, payload=clip_payload(m.file, 1.0, 0, m.frames),
                                     time=_exact(start)))
        ends.append(end)
        if at is None:
            chain = end

    # MIDI (M8)
    for m, at, lanes in midi_places:
        ends.append(at + float(m.end) * spq)
        for t, lane in zip(m.tracks, lanes):
            channel = lane.channel
            if lane.header_media is None:
                lane.header_media = m
            if lane.header_media is m and not lane.header_done:
                for kind, msg in sorted(t.header.items(), key=lambda kv: _HEADER_RANK[kv[0]]):
                    if kind == ("cc", 7) or kind == ("cc", 10):
                        if lane.current:
                            plan.mix_ignored += 1
                        elif kind == ("cc", 7):
                            lane.volume = max(0, min(100, round(msg.value * 100 / 127)))
                        else:
                            lane.pan = max(-100, min(100, round((msg.value - 64) * 100 / 63)))
                        continue
                    lane.events.append(_message_event(msg, channel, _exact(at)))
                lane.header_done = bool(t.header) or lane.header_done
            elif lane.current:
                plan.mix_ignored += sum(1 for k in t.header if k in (("cc", 7), ("cc", 10)))
            for q, msg in t.others:
                lane.events.append(_message_event(msg, channel, _exact(at + float(q) * spq)))
            for qs, qe, note, vel in t.notes:
                exact = at + float(qs) * spq
                step = int(exact + 0.5)
                if step != exact:
                    plan.moved_notes += 1
                secs = tmap.secs_between(exact, at + float(qe) * spq)
                lane.events.append(TapeEvent(ETYPE_PATCH, dur=max(1, round(secs * 1000.0)),
                                             channel=channel, time=step,
                                             payload={"note": note, "vel": vel}))

    # Longueur (M9)
    end = max(ends, default=0.0)
    plan.end = end
    need = max(pattern._num_bars, math.ceil(end / num_steps - 1e-9)) if num_steps else 1
    plan.cut = need > Pattern.MAX_BARS
    plan.num_bars = min(need, Pattern.MAX_BARS)
    plan.lengthened = plan.num_bars > pattern._num_bars
    total = plan.num_bars * num_steps
    for lane in plan.lanes():
        kept = [ev for ev in lane.events if ev.time < total]
        plan.lost_events += len(lane.events) - len(kept)
        lane.events = sorted(kept, key=lambda ev: ev.time)
    return plan


_HEADER_RANK = {("cc", 0): 0, ("cc", 32): 1, ("pgm", None): 2, ("cc", 7): 3, ("cc", 10): 4}


def _message_event(msg, channel, time):
    if msg.type == "control_change":
        return TapeEvent(ETYPE_CC, channel=channel, time=time,
                         payload={"cc_num": msg.control, "value": msg.value})
    if msg.type == "program_change":
        return TapeEvent(ETYPE_PGM, channel=channel, time=time, payload={"program": msg.program})
    return TapeEvent(ETYPE_BEND, channel=channel, time=time, payload={"value": msg.pitch})


def apply_plan(pattern, plan, cur, at=None):
    """Applique plan à pattern : événements de la piste courante cur
    ajoutés (rien de retiré), nouvelles pistes insérées à partir de at
    (défaut : juste après cur) avec nom, canal, volume, pan ; tempos et
    longueur. Retourne les indices des nouvelles pistes."""
    at = cur + 1 if at is None else at
    added = []
    for i, lane in enumerate(plan.new_lanes):
        t = pattern.insert_tracks(at + i, 1, lane.kind)[0]
        added.append(t)
        for name, value in (("_track_names", lane.name), ("_track_channels", lane.channel),
                            ("_track_volumes", lane.volume), ("_track_pans", lane.pan)):
            if value is not None:
                lst = list(getattr(pattern, name))
                lst[t] = value
                setattr(pattern, name, lst)
    with pattern._lock:
        tape = [list(events) for events in pattern._tape]
        if plan.current is not None:
            tape[cur] = sorted(tape[cur] + plan.current.events, key=lambda ev: ev.time)
        for t, lane in zip(added, plan.new_lanes):
            tape[t] = list(lane.events)
        pattern._tape = tape
    if plan.tempo_inserted:
        pattern._bpm = plan.start_bpm
        pattern._tempo_changes = list(plan.tempo_changes)
    pattern.set_bar_count(max(pattern._num_bars, plan.num_bars))
    return added
