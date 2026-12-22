#python3
"""
    File: src/time_remove.py
    Couper avec silence (Ctrl+X), Couper sans silence (Ctrl+D), Effacer sans
    presse-papier (Ctrl+Suppr) et copier (Ctrl+C) une plage de pistes (Phase
    9 étape 28c1, docs/DESIGN.md § Phase 9 étape 28a1 X1 à X5, X12). Sans wx
    ni player, portable C/C++, sur le modèle de time_insert.py : range_of
    donne la plage des limiteurs ; plan_remove calcule tout sans rien changer
    (ce qui reste, ce qui part, ce qui va au presse-papier, comptes) ;
    apply_remove l'applique à un Pattern (le pattern joué, puis le gardé si
    l'appelant le veut) ; la fenêtre, les refus, l'Undo et le presse-papier
    du TrackEditor appartiennent à l'appelant.

    Règles :
    - X1 : plage [G, F[, F exclue (pas du limiteur droit + 1) ; aucun
      limiteur : tout le pattern ; un seul : l'autre vaut le début ou la fin
      du pattern ; gauche après droit : refusé ;
    - X2 : effacé, tout événement qui commence dans la plage ; note
      commencée avant G et qui sonne après : raccourcie jusqu'à G (durée en
      ms, time_insert.cut_note_ms) ; note commencée dans la plage : effacée
      en entier ; clip à cheval sur G ou F : coupé en fenêtres du même
      fichier, les parties avant G et après F restent à leur place ; entête
      de banque à 1.1.1 gardée ;
    - X3 (close) : puis tout ce qui est à F ou après recule de F − G, sur
      les pistes visées ; longueur du pattern, tempos, boucle inchangés ;
    - X4 : presse-papier = ce qui est dans la plage (événements qui y
      commencent, partie des clips entre G et F, entête de banque si G = 0),
      en (piste relative, mesure relative, pas) depuis la mesure de G, avec
      la plage elle-même (range) relative au début de cette mesure.
    Date: Tue, 22/12/2026
    Author: Coolbrother
"""
from pattern import ETYPE_AUDIO, TapeEvent, _is_header_event, clip_window
from time_insert import cut_note_ms


class RemovePlan:
    """Résultat de plan_remove. refused : message, ou None. left, end : la
    plage [G, F[ en pas ; close : Couper sans silence ; steps : recul (F − G
    si close, sinon 0) ; tracks : pistes visées (dans le pattern) ; asked :
    pistes demandées, triées (numéros relatifs du presse-papier) ; tapes : {piste : nouvelle
    liste} ; copied : {piste : [événements de la plage, aux temps absolus]} ;
    removed / notes_cut / clips_cut / moved : comptes pour l'annonce."""

    def __init__(self):
        self.refused = None
        self.left = self.end = 0
        self.close = False
        self.steps = 0
        self.tracks = []
        self.asked = []
        self.tapes = {}
        self.copied = {}
        self.removed = self.notes_cut = self.clips_cut = self.moved = 0
        self.tempo_map = None
        self.clip_info = None

    def is_empty(self):
        """Rien dans la plage (rien d'effacé ni de copié, aucune note ni
        aucun clip coupé)."""
        return not (self.removed or self.notes_cut or self.clips_cut
                    or any(self.copied.values()))


def range_of(lim_left, lim_right, total):
    """Plage [G, F[ des limiteurs (X1) : aucun : (0, total) ; un seul :
    l'autre au début ou à la fin du pattern ; None si gauche après droit."""
    left = 0 if lim_left is None else max(0, int(lim_left))
    end = total if lim_right is None else int(lim_right) + 1
    if left >= end:
        return None
    return left, end


def plan_remove(pattern, left, end, tracks, *, close=False, clip_info=None, start_bpm=None):
    """Calcule l'effacement de [left, end[ sur les pistes tracks, sans rien
    changer. close : la suite recule (Couper sans silence). clip_info(payload)
    -> (trames du fichier, taux) pour couper un clip ; None ou en erreur : un
    clip n'est ni coupé ni copié en partie (effacé s'il commence dans la
    plage, gardé sinon)."""
    plan = RemovePlan()
    plan.left, plan.end, plan.close = int(left), int(end), bool(close)
    plan.asked = sorted(set(tracks))
    plan.tracks = [t for t in plan.asked if 0 <= t < len(pattern._tape)]
    plan.clip_info = clip_info
    plan.tempo_map = pattern.tempo_map(start_bpm)
    if plan.left < 0 or plan.end <= plan.left:
        plan.refused = "Plage vide"
        return plan
    if not plan.tracks:
        plan.refused = "Aucune piste"
        return plan
    plan.steps = plan.end - plan.left if plan.close else 0
    with pattern._lock:
        for t in plan.tracks:
            kept, copied = _remove_track(list(pattern._tape[t]), plan)
            plan.tapes[t] = kept
            plan.copied[t] = copied
    return plan


def _clip_frames(ev, plan):
    """(début, longueur, taux) de la fenêtre du clip, en trames du fichier,
    ou None (clip_info absent ou en erreur, clip vide)."""
    if plan.clip_info is None:
        return None
    try:
        frames, rate = plan.clip_info(ev.payload)
    except Exception:
        return None
    start, length = clip_window(ev.payload)
    if length is None:
        length = int(frames) - start
    if length < 1 or rate <= 0:
        return None
    return start, int(length), rate


def _frame_at(ev, pos, rate, plan):
    """Trame du clip ev (depuis le début de sa fenêtre) jouée à la position
    pos, par la carte de tempo (clips à vitesse réelle)."""
    return int(round(plan.tempo_map.secs_between(ev.time, pos) * rate))


def _window(ev, start, length, time):
    return TapeEvent(ev.etype, dur=ev.dur, channel=ev.channel,
                     payload=dict(ev.payload, start=start, length=length), time=time)


def _remove_clip(ev, plan, kept, copied):
    """Clip ev (X2, X4) : parties gardées dans kept, partie de la plage dans
    copied."""
    g, f = plan.left, plan.end
    win = _clip_frames(ev, plan)
    if win is None:                             # sans taille : pris en entier
        if g <= ev.time < f:
            copied.append(ev)
            plan.removed += 1
        else:
            kept.append(ev)
        return
    start, length, rate = win
    first = _frame_at(ev, g, rate, plan) if ev.time < g else 0
    last = _frame_at(ev, f, rate, plan) if ev.time < f else 0
    first, last = max(0, min(first, length)), max(0, min(last, length))
    if ev.time >= f or (ev.time < g and first >= length):
        kept.append(ev)                         # après la plage, ou fini avant
        return
    if ev.time < g:
        kept.append(_window(ev, start, first, ev.time))
    if last < length:
        kept.append(_window(ev, start + last, length - last, f))
    if last > first:
        copied.append(_window(ev, start + first, last - first, max(ev.time, g)))
    if ev.time < g or last < length:
        plan.clips_cut += 1
    else:
        plan.removed += 1


def _remove_track(events, plan):
    """(nouvelle liste triée, événements de la plage) d'une piste."""
    g, f, n = plan.left, plan.end, plan.steps
    kept, copied = [], []
    for ev in events:
        if ev.etype == ETYPE_AUDIO:
            _remove_clip(ev, plan, kept, copied)
        elif g <= ev.time < f:
            copied.append(ev)
            if g == 0 and _is_header_event(ev):
                kept.append(ev)                 # réglage de la piste : gardé
            else:
                plan.removed += 1
        elif ev.time < g and (cut := cut_note_ms(ev, g, plan.tempo_map)) is not None:
            plan.notes_cut += 1
            kept.append(TapeEvent(ev.etype, dur=cut, channel=ev.channel,
                                  payload=ev.payload, time=ev.time))
        else:
            kept.append(ev)
    if n:
        moved = []
        for ev in kept:
            if ev.time >= f:
                plan.moved += 1
                moved.append(TapeEvent(ev.etype, dur=ev.dur, channel=ev.channel,
                                       payload=ev.payload, time=ev.time - n))
            else:
                moved.append(ev)
        kept = moved
    kept.sort(key=lambda ev: ev.time)
    copied.sort(key=lambda ev: ev.time)
    return kept, copied


def apply_remove(pattern, plan):
    """Applique plan (non refusé) à pattern : nouvelles listes des pistes
    visées, posées sous le verrou (jamais changées en place : elles peuvent
    être partagées avec l'état de l'Undo). Retourne True si appliqué."""
    if plan.refused is not None:
        return False
    with pattern._lock:
        tape = [list(events) for events in pattern._tape]
        for t, events in plan.tapes.items():
            if t < len(tape):
                tape[t] = list(events)
        pattern._tape = tape
    return True


def clipboard_parts(pattern, plan):
    """Contenu du presse-papier (X4) : (num_bars, tape, range) — tape en
    {(piste relative, mesure relative, pas) : [événements]} depuis la mesure
    de G ; range = (G, F) relatifs au début de cette mesure ; num_bars :
    mesures entières couvertes par la plage. Les événements sont des copies
    (temps absolus gardés : la fraction de pas sert au collage)."""
    ns = pattern._num_steps
    start_bar = plan.left // ns
    base = start_bar * ns
    num_bars = max(1, -(-(plan.end - base) // ns))
    tape = {}
    for rel, t in enumerate(plan.asked):
        for ev in plan.copied.get(t, []):
            bar, step = divmod(int(ev.time) - base, ns)
            tape.setdefault((rel, bar, step), []).append(
                TapeEvent(ev.etype, dur=ev.dur, channel=ev.channel,
                          payload=dict(ev.payload), time=ev.time))
    return num_bars, tape, (plan.left - base, plan.end - base)
