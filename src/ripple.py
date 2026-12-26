#python3
"""
    File: src/ripple.py
    Mode Ripple, auto-décalage (Phase 9 étape 30c1, docs/DESIGN.md § Phase 9
    étape 30a1 R2, R3, R5-R8, R10, R12, R13), comme le Ripple Edit de Sonar.
    Sans wx ni player, portable C/C++, sur le modèle de time_remove.py et
    time_insert.py : les modes et leur lecture du .gvp, les pistes visées,
    la plage qu'un collage pousse, et deux plans calculés sans rien changer
    puis appliqués à un Pattern :
    - plan_cut / apply_cut : la plage [G, F[ est retirée et la suite des
      pistes visées recule de F − G (time_remove, close) ; quand elles
      sont toutes les pistes du pattern (« whole »), le pattern raccourcit
      de la longueur coupée, arrondie à la mesure entière, et les tempos,
      la boucle et les limiteurs d'après le point reculent aussi (R6, R8) ;
    - plan_push / apply_push : la suite des pistes visées à P ou après est
      poussée de n pas (time_insert) ; whole : comme Insérer des mesures
      vides (pattern allongé de n, tempos, boucle et limiteurs décalés) ;
      sinon le pattern ne s'allonge que pour garder la suite poussée (R6).
    La fenêtre, les refus de l'étape 28, l'Undo, le presse-papier et les
    limiteurs du TrackEditor appartiennent à l'appelant.

    Règles :
    - R2 : OFF (Désactivé, défaut), TRACK (Sur une piste : la piste
      courante), ALL (Sur toutes les pistes : les sélectionnées, sinon
      toutes) ; hors Ripple (OFF), Ctrl+D vise les pistes sélectionnées,
      sinon la courante ;
    - R6 : « whole » = les pistes visées sont toutes celles du pattern, ou
      le pattern n'a qu'une piste ;
    - R8, recul : une position avant G reste, une position dans [G, F[
      revient à G, une position à F ou après recule de F − G (début de
      boucle, fin exclue de la boucle, limiteur gauche, fin exclue du
      limiteur droit) ; une plage devenue vide est retirée (boucle : tout
      le pattern ; limiteurs : aucun) ; les tempos de la plage partent,
      celui qui joue à F revient à G (au tempo de départ si G = 0).
    Date: Thu, 24/12/2026
    Author: Coolbrother
"""
import math

from time_insert import apply_insert_time, plan_insert_time
from time_remove import apply_remove, plan_remove

OFF, TRACK, ALL = "off", "track", "all"
MODES = ((OFF, "Désactivé"), (TRACK, "Sur une piste"), (ALL, "Sur toutes les pistes"))
_IDS = tuple(m for m, _label in MODES)


def normalize(mode):
    """Mode valide depuis la clé « ripple » du .gvp (absente, inconnue :
    Désactivé, R3)."""
    return mode if mode in _IDS else OFF


def label(mode):
    """Libellé du mode pour le dialogue et les annonces."""
    return dict(MODES)[normalize(mode)]


def mode_index(mode):
    return _IDS.index(normalize(mode))


def targets(mode, cur_track, selected, num_tracks):
    """(pistes visées triées, whole) d'une commande dans le mode (R2, R6).
    selected : pistes sélectionnées (vide : aucune)."""
    sel = sorted({t for t in selected if 0 <= t < num_tracks})
    mode = normalize(mode)
    if mode == TRACK:
        tracks = [cur_track]
    elif mode == ALL:
        tracks = sel or list(range(num_tracks))
    else:
        tracks = sel or [cur_track]
    whole = num_tracks <= 1 or set(range(num_tracks)) <= set(tracks)
    return tracks, whole


def bar_round(steps, num_steps):
    """steps arrondi à la mesure entière supérieure (media, prise, R10,
    R11) ; au moins une mesure."""
    return max(1, math.ceil(steps / num_steps)) * num_steps


def shrunk_bars(total, removed, num_steps):
    """Mesures après le retrait de removed pas d'un pattern de total pas
    (R6) : la longueur coupée arrondie à la mesure entière, au moins une
    mesure ; aucune donnée reculée n'en sort."""
    return max(1, math.ceil((total - removed) / num_steps))


# ---------------------------------------------------------------------------
# Couper en Ripple (R5, R6, R8)
# ---------------------------------------------------------------------------

class CutPlan:
    """Résultat de plan_cut. remove : time_remove.RemovePlan (close) ;
    refused : son refus ; whole : toutes les pistes ; num_bars : longueur
    après ; tempo_changes : changements après (None : inchangés) ; bpm :
    nouveau tempo de départ (None : inchangé) ; loop : (début, fin) après ;
    limiters : (gauche, droit inclus) après ; shrunk : mesures retirées."""

    def __init__(self, remove):
        self.remove = remove
        self.whole = False
        self.num_bars = 1
        self.tempo_changes = None
        self.bpm = None
        self.loop = (None, None)
        self.limiters = (None, None)
        self.shrunk = 0

    @property
    def refused(self):
        return self.remove.refused


def _back(pos, g, f):
    """Position après le recul de [g, f[ (R8)."""
    if pos < g:
        return pos
    if pos < f:
        return g
    return pos - (f - g)


def _cut_tempos(pattern, g, f):
    """(changements après, nouveau tempo de départ ou None) : ceux de la
    plage partent, celui qui joue à F revient à G."""
    out, last = [], None
    for pos, bpm in pattern._tempo_changes:
        if pos < g:
            out.append((pos, bpm))
        elif pos < f:
            last = bpm
        else:
            out.append((pos - (f - g), bpm))
    if last is None:
        return out, None
    if g == 0:
        return out, last
    if not any(pos == g for pos, _bpm in out):
        out.append((g, last))
    return sorted(out), None


def plan_cut(pattern, left, end, tracks, *, whole, limiters=(None, None), clip_info=None,
             start_bpm=None):
    """Calcule la coupe de [left, end[ sur tracks, la suite reculée, sans
    rien changer. whole : toutes les pistes du pattern (targets) ;
    limiters : (gauche, droit inclus) du TrackEditor."""
    plan = CutPlan(plan_remove(pattern, left, end, tracks, close=True, clip_info=clip_info,
                               start_bpm=start_bpm))
    plan.whole = bool(whole)
    plan.num_bars = pattern._num_bars
    plan.loop = (pattern._loop_start, pattern._loop_end)
    plan.limiters = tuple(limiters)
    if plan.refused is not None or not plan.whole:
        return plan
    g, f = plan.remove.left, plan.remove.end
    ns = pattern._num_steps
    total = pattern._num_bars * ns
    plan.num_bars = shrunk_bars(total, f - g, ns)
    plan.shrunk = pattern._num_bars - plan.num_bars
    new_total = plan.num_bars * ns
    plan.tempo_changes, plan.bpm = _cut_tempos(pattern, g, f)
    plan.tempo_changes = [(p, b) for p, b in plan.tempo_changes if p < new_total]

    start, stop = pattern._loop_start, pattern._loop_end
    start = None if start is None else _back(start, g, f)
    stop = None if stop is None else _back(stop, g, f)
    if stop is not None and stop >= new_total:
        stop = None
    if start is not None and (start >= (new_total if stop is None else stop)):
        start = stop = None
    plan.loop = (start or None, stop)

    lim_l, lim_r = limiters
    lim_l = None if lim_l is None else _back(lim_l, g, f)
    lim_r = None if lim_r is None else _back(lim_r + 1, g, f) - 1
    if lim_r is not None and lim_r >= new_total:
        lim_r = None                                # au-delà de la fin : la fin
    if lim_l is not None and lim_l >= new_total:
        lim_l = lim_r = None
    if lim_l is not None and lim_r is not None and lim_r < lim_l:
        lim_l = lim_r = None
    if lim_r is not None and lim_r < 0:
        lim_l = lim_r = None
    plan.limiters = (lim_l, lim_r)
    return plan


def apply_cut(pattern, plan):
    """Applique plan (non refusé) : pistes, puis (whole) tempos, boucle et
    longueur. Les limiteurs (plan.limiters) et le tempo de départ du
    lecteur (plan.bpm) sont à poser par l'appelant. True si appliqué."""
    if not apply_remove(pattern, plan.remove):
        return False
    if plan.whole:
        with pattern._lock:
            if plan.bpm is not None:
                pattern._bpm = plan.bpm
            pattern.set_tempo_changes(plan.tempo_changes)
            pattern._loop_start, pattern._loop_end = plan.loop
            pattern.set_bar_count(plan.num_bars)
    return True


# ---------------------------------------------------------------------------
# Pousser en Ripple (R6, R7, R8, R10)
# ---------------------------------------------------------------------------

def plan_push(pattern, pos, steps, tracks, *, whole, limiters=(None, None), clip_info=None,
              start_bpm=None):
    """Calcule la poussée de steps pas à pos sur tracks (time_insert.
    InsertPlan), sans rien changer. whole : Insérer des mesures vides
    (pattern allongé de steps, tempos, boucle, limiteurs décalés) ; sinon
    le pattern ne s'allonge que pour garder la suite poussée."""
    return plan_insert_time(pattern, pos, steps, tracks, events=True, shift_tempos=whole,
                            shift_marks=whole, limiters=limiters, clip_info=clip_info,
                            start_bpm=start_bpm, grow=whole)


def apply_push(pattern, plan):
    """Applique un plan de plan_push (non refusé) ; les limiteurs
    (plan.limiters) sont à poser par l'appelant. True si appliqué."""
    return apply_insert_time(pattern, plan)


def track_paste_span(clipboard, dest_bar, num_steps, offset=None):
    """(position, longueur) poussées par Ctrl+V du presse-papier des pistes
    à la mesure dest_bar (R7) : la plage copiée, sinon ses mesures
    entières ; offset : collage au pas près (essai de 30d1), la position
    est offset, la longueur la même."""
    if offset is not None:
        steps = (clipboard.range[1] - clipboard.range[0] if clipboard.range is not None
                 else clipboard.num_bars * num_steps)
        return int(offset), steps
    first = dest_bar * num_steps
    if clipboard.range is not None:
        lo, hi = clipboard.range
        return first + lo, hi - lo
    return first, clipboard.num_bars * num_steps


def event_paste_span(clipboard, offset):
    """(position, longueur) poussées par Ctrl+V du presse-papier des
    événements au pas offset (R9) : sa longueur."""
    return int(offset), int(clipboard.length)
