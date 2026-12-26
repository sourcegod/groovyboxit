#python3
"""
    File: src/time_insert.py
    Insérer des mesures vides (Phase 9 étape 24b1, docs/DESIGN.md § Phase 9
    étape 24a1 I3 à I9), comme « Insert Time/Measures » de Sonar. Sans wx ni
    player, portable C/C++ : steps_for convertit le nombre et l'unité du
    dialogue en pas ; plan_insert_time calcule tout sans rien changer (refus,
    longueur, tempos, boucle, limiteurs, comptes) ; apply_insert_time
    l'applique à un Pattern (le store, puis le pattern joué) ; la fenêtre,
    l'Undo et les limiteurs du TrackEditor appartiennent à l'UI.

    Règles :
    - I3 : Mesures × pas par mesure, Battements × pas par battement, Ticks
      = pas ; Secondes et Frames (30 par seconde) : durée convertie à la
      carte de tempo à partir du point, arrondie au pas, au moins 1 ;
    - I5 (case « Événements des pistes ») : sur les pistes visées, tout
      événement à P ou après est décalé de n pas ; une note commencée avant
      P et finie après est raccourcie jusqu'à P (durée en ms, fin trouvée
      par la carte de tempo : correctif de la Phase 9 étape 28b1, X11 ;
      un PATCH sans durée sonne 500 ms ; grille et kit sans durée propre
      ne sont jamais raccourcis) ; un clip audio qui
      traverse P est coupé en deux fenêtres du même fichier, la 2e à P + n ;
      entête de banque (Program Change, CC0, CC32 à 1.1.1) gardée à sa
      place quand P = 0 (réglage de la piste, pas de la musique) ;
    - I6 : tempos à P ou après + n (case « Tempos ») ; boucle et limiteurs
      (case « Boucle et limiteurs ») : début à P ou après, fin exclue après
      P, + n ; fins « fin du pattern » (None) gardées telles quelles sans
      la case (elles suivent la nouvelle fin) ;
    - I7 : pattern allongé en mesures entières, au plus MAX_BARS (sinon
      refusé, rien de changé) ; grow faux (mode Ripple sur une partie des
      pistes, Phase 9 étape 30c1, R6) : allongé seulement pour garder la
      suite poussée, jusqu'à la fin des clips audio poussés (30d1).
    Date: Sat, 19/12/2026
    Author: Coolbrother
"""
import math

from pattern import (ETYPE_AUDIO, ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH, Pattern, TapeEvent,
                     _is_header_event, clip_window)
from player.tape_events import DEFAULT_NOTE_MS

NOTE_ETYPES = (ETYPE_GRID, ETYPE_KIT, ETYPE_PATCH)     # durée en ms (X11)
MEASURES, BEATS, TICKS, SECONDS, FRAMES = "measures", "beats", "ticks", "seconds", "frames"
UNITS = (MEASURES, BEATS, TICKS, SECONDS, FRAMES)
FRAMES_PER_SECOND = 30                      # défaut de Sonar (I3)


def steps_for(pattern, unit, count, pos=0, start_bpm=None):
    """Pas à insérer pour count unités (I3) ; ValueError si l'unité est
    inconnue ou count < 1. Secondes / Frames : à la carte de tempo depuis
    pos, arrondi au pas, au moins 1."""
    count = float(count)
    if count < 1 or count != count:
        raise ValueError("nombre à insérer < 1")
    if unit == MEASURES:
        return int(round(count * pattern._num_steps))
    if unit == BEATS:
        return max(1, int(round(count * pattern.steps_per_beat())))
    if unit == TICKS:
        return int(round(count))
    if unit in (SECONDS, FRAMES):
        secs = count if unit == SECONDS else count / FRAMES_PER_SECOND
        tm = pattern.tempo_map(start_bpm)
        return max(1, int(round(tm.steps(tm.secs(pos) + secs) - pos)))
    raise ValueError("unité inconnue : %r" % (unit,))


class InsertPlan:
    """Résultat de plan_insert_time. refused : message (rien à faire), ou
    None. pos, steps, tracks, events, shift_tempos, shift_marks : demande ;
    num_bars : longueur après ; tempo_changes : changements après (None :
    inchangés) ; loop : (début, fin) après ; limiters : (gauche, droit)
    après ; moved / notes_cut / clips_cut : comptes pour l'annonce."""

    def __init__(self):
        self.refused = None
        self.pos = self.steps = 0
        self.tracks = []
        self.events = True
        self.shift_tempos = self.shift_marks = False
        self.num_bars = 1
        self.tempo_changes = None
        self.loop = (None, None)
        self.limiters = (None, None)
        self.moved = self.notes_cut = self.clips_cut = 0
        self.tempo_map = None
        self.clip_info = None


def _refuse(plan, message):
    plan.refused = message
    return plan


def plan_insert_time(pattern, pos, steps, tracks, *, events=True, shift_tempos=False,
                     shift_marks=False, limiters=(None, None), clip_info=None,
                     start_bpm=None, grow=True):
    """Calcule l'insertion de steps pas à pos (0 à la fin du pattern) sur
    les pistes tracks, sans rien changer. limiters : (gauche, droit) du
    TrackEditor, droit inclus (None : pas de limiteurs). clip_info(payload)
    -> (trames du fichier, taux) pour couper un clip ; None ou en erreur :
    le clip n'est pas coupé (décalé s'il commence à pos ou après)."""
    plan = InsertPlan()
    total = pattern._num_bars * pattern._num_steps
    plan.pos, plan.steps = int(pos), int(steps)
    plan.tracks = sorted({t for t in tracks if 0 <= t < len(pattern._tape)})
    plan.events, plan.shift_tempos, plan.shift_marks = bool(events), bool(shift_tempos), \
        bool(shift_marks)
    plan.clip_info = clip_info
    plan.tempo_map = pattern.tempo_map(start_bpm)
    if plan.steps < 1:
        return _refuse(plan, "Nombre à insérer nul")
    if not 0 <= plan.pos <= total:
        return _refuse(plan, "Position hors du pattern")
    if not (plan.events or plan.shift_tempos or plan.shift_marks):
        return _refuse(plan, "Rien à décaler")
    if plan.events and not plan.tracks:
        return _refuse(plan, "Aucune piste")
    if grow:
        plan.num_bars = math.ceil((total + plan.steps) / pattern._num_steps)
    else:                                   # Ripple (30c1, R6) : si besoin
        # fin de chaque événement poussé, clip audio compris (essai de
        # 30d1 : la fin d'un clip poussé au-delà du pattern était coupée)
        # aussi la 2e partie d'un clip coupé à P (2e essai : voix enregistrée
        # avant le point, la fin de sa 2e partie était coupée)
        last = max((e for t in plan.tracks for ev in pattern._tape[t]
                    for e in (_pushed_end(ev, plan),) if e is not None), default=None)
        need = 0 if last is None else math.ceil(last / pattern._num_steps)
        plan.num_bars = max(pattern._num_bars, need)
    if plan.num_bars > Pattern.MAX_BARS:
        return _refuse(plan, "Plus de %d mesures" % Pattern.MAX_BARS)

    p, n = plan.pos, plan.steps
    if plan.shift_tempos:
        plan.tempo_changes = [(t + n if t >= p else t, bpm) for t, bpm in pattern._tempo_changes]

    start, end = pattern._loop_start, pattern._loop_end
    lim_l, lim_r = limiters
    if plan.shift_marks:
        if start is not None and start >= p:
            start += n
        elif start is None and p == 0:
            start = n
        if end is None:
            end = total + n
        elif end > p:
            end += n
        if end >= plan.num_bars * pattern._num_steps:
            end = None
        if lim_l is not None and lim_l >= p:
            lim_l += n
        if lim_r is not None and lim_r + 1 > p:
            lim_r += n
    plan.loop = (start or None, end)
    plan.limiters = (lim_l, lim_r)

    if plan.events:
        for t in plan.tracks:
            _shift_track(pattern._tape[t], plan, count_only=True)
    return plan


def _pushed_end(ev, plan):
    """Fin (pas, exclue) de l'événement ev une fois poussé de plan.steps,
    ou None s'il ne bouge pas : le pas suivant son début ; un clip audio,
    la fin de sa fenêtre (durée du fichier par plan.clip_info, convertie à
    la carte de tempo ; sans information : son début). Un clip commencé
    avant plan.pos qui le traverse : la fin de sa 2e partie, repartie à
    plan.pos + plan.steps (2e essai de 30d1)."""
    if ev.time < plan.pos:
        if ev.etype != ETYPE_AUDIO:
            return None
        cut = _clip_split(ev, plan)
        if cut is None:
            return None
        frames, rate = plan.clip_info(ev.payload)
        _first, length = clip_window(ev.payload)
        length = max(0, int(frames) - _first) if length is None else length
        tm = plan.tempo_map
        start = plan.pos + plan.steps
        return max(start + 1, math.ceil(tm.steps(tm.secs(start) + (length - cut) / rate) - 1e-9))
    start = ev.time + plan.steps
    end = int(start) + 1
    if ev.etype != ETYPE_AUDIO or plan.clip_info is None:
        return end
    try:
        frames, rate = plan.clip_info(ev.payload)
    except Exception:
        return end
    first, length = clip_window(ev.payload)
    length = max(0, int(frames) - first) if length is None else length
    if length <= 0 or rate <= 0:
        return end
    tm = plan.tempo_map
    return max(end, math.ceil(tm.steps(tm.secs(start) + length / rate) - 1e-9))


def event_end(ev, pattern, clip_info=None, start_bpm=None):
    """Fin (pas, exclue) de l'événement ev à sa place : le pas suivant son
    début ; un clip audio, la fin de sa fenêtre (clip_info, carte de tempo
    de pattern). Prise en Ripple (Phase 9 étape 30e1, R11) : longueur de la
    prise."""
    probe = InsertPlan()
    probe.clip_info = clip_info
    probe.tempo_map = pattern.tempo_map(start_bpm)
    return _pushed_end(ev, probe)


def clip_head(ev, plan):
    """1re partie (jusqu'à plan.pos) du clip audio ev qui traverse plan.pos,
    sinon None (prise en Ripple, 30e1 : la 2e partie se tait pendant la
    prise)."""
    if ev.etype != ETYPE_AUDIO:
        return None
    first = _clip_split(ev, plan)
    if first is None:
        return None
    start, _length = clip_window(ev.payload)
    return TapeEvent(ev.etype, dur=ev.dur, channel=ev.channel,
                     payload=dict(ev.payload, start=start, length=first), time=ev.time)


def _clip_split(ev, plan):
    """Trames de la 1re partie si le clip ev traverse plan.pos, sinon None."""
    if plan.clip_info is None:
        return None
    try:
        frames, rate = plan.clip_info(ev.payload)
    except Exception:
        return None
    start, length = clip_window(ev.payload)
    length = max(0, int(frames) - start) if length is None else length
    if length < 2 or rate <= 0:
        return None
    tm = plan.tempo_map
    first = int(round(tm.secs_between(ev.time, plan.pos) * rate))
    return first if 0 < first < length else None


def note_ms(ev):
    """Durée jouée d'une note en millisecondes (X11, Phase 9 étape 28b1) :
    sa durée propre ; un PATCH sans durée sonne DEFAULT_NOTE_MS ; None pour
    ce qui n'a pas de durée connue des données (CC, Program Change, Pitch
    Bend, clips, grille et kit sans durée propre : leur durée vient de la
    voix ou du son, jamais raccourcie)."""
    if ev.etype not in NOTE_ETYPES:
        return None
    if ev.dur and ev.dur > 0:
        return ev.dur
    return DEFAULT_NOTE_MS if ev.etype == ETYPE_PATCH else None


def cut_note_ms(ev, pos, tempo_map):
    """Nouvelle durée en ms d'une note commencée avant pos et qui sonne
    encore après (fin calculée par la carte de tempo : dur est en ms, time
    en pas), au moins 1 ; None si elle n'est pas à raccourcir."""
    ms = note_ms(ev)
    if ms is None or ev.time >= pos:
        return None
    # Comparée arrondie à la ms (28b2) : 599,99999 ms de place pour une note
    # de 600 ms finie pile au point (calcul flottant de la carte de tempo)
    # ne la raccourcit pas
    cut = max(1, int(round(tempo_map.secs_between(ev.time, pos) * 1000.0)))
    return cut if cut < ms else None


def _shift_track(events, plan, count_only=False):
    """Nouvelle liste d'événements d'une piste (I5) ; count_only : comptes
    du plan seulement."""
    p, n = plan.pos, plan.steps
    out = []
    for ev in events:
        if ev.time >= p and not (p == 0 and _is_header_event(ev)):
            if count_only:
                plan.moved += 1
                continue
            out.append(TapeEvent(ev.etype, dur=ev.dur, channel=ev.channel,
                                 payload=ev.payload, time=ev.time + n))
        elif ev.etype == ETYPE_AUDIO:
            first = _clip_split(ev, plan)
            if first is None:
                out.append(ev)
                continue
            if count_only:
                plan.clips_cut += 1
                continue
            start, length = clip_window(ev.payload)
            if length is None:
                frames, _rate = plan.clip_info(ev.payload)
                length = int(frames) - start
            head = dict(ev.payload, start=start, length=first)
            tail = dict(ev.payload, start=start + first, length=length - first)
            out.append(TapeEvent(ev.etype, dur=ev.dur, channel=ev.channel,
                                 payload=head, time=ev.time))
            out.append(TapeEvent(ev.etype, dur=ev.dur, channel=ev.channel,
                                 payload=tail, time=p + n))
        elif (cut := cut_note_ms(ev, p, plan.tempo_map)) is not None:
            if count_only:
                plan.notes_cut += 1
                continue
            out.append(TapeEvent(ev.etype, dur=cut, channel=ev.channel,
                                 payload=ev.payload, time=ev.time))
        elif not count_only:
            out.append(ev)
    if count_only:
        return None
    out.sort(key=lambda ev: ev.time)
    return out


def apply_insert_time(pattern, plan):
    """Applique plan (non refusé) à pattern : événements des pistes visées,
    tempos, boucle, longueur. Les limiteurs (plan.limiters) sont à poser
    par l'appelant. Retourne True si quelque chose a été fait."""
    if plan.refused is not None:
        return False
    with pattern._lock:
        if plan.events:
            tape = [list(events) for events in pattern._tape]
            for t in plan.tracks:
                if t < len(tape):
                    tape[t] = _shift_track(tape[t], plan)
            pattern._tape = tape
        if plan.tempo_changes is not None:
            pattern.set_tempo_changes(plan.tempo_changes)
        pattern._loop_start, pattern._loop_end = plan.loop
        pattern.set_bar_count(max(pattern._num_bars, plan.num_bars))
    return True
