#python3
"""
    File: src/controller_series.py
    Série de contrôleurs (Phase 9 étape 26d1, docs/DESIGN.md § Phase 9
    étape 26a1 S2 à S10), comme « Insert Series of Controllers » de Sonar.
    Sans wx ni player, portable C/C++ : series_points calcule les
    événements d'une série ; plan_series calcule tout sans rien changer
    (refus, points, événements remplacés) ; apply_series l'applique à un
    Pattern (le store, puis le pattern joué) ; la fenêtre, l'Undo,
    l'entête de banque et l'annonce appartiennent à l'UI.

    Règles :
    - S2 : Contrôleur (numéro 0 à 127, valeurs 0 à 127), Pitch Bend
      (−8192 à 8191), Program Change (0 à 127, numéro réel, décision de
      l'utilisateur en 26b3) ; canal 0 à 15 (affiché 1 à 16 par l'UI) ;
    - S3 : la valeur de départ peut dépasser celle d'arrivée (série
      décroissante) ; deux valeurs égales : un événement à chaque bout ;
      Palier (demande de l'utilisateur à l'essai de 26b1, défaut 1) :
      écart de valeur entre deux événements — 0, 10, 20… 120 puis 127
      exactement à la fin ; un palier plus grand que l'étendue : un
      événement à chaque bout ;
    - S4 : première valeur exactement au début, dernière exactement à la
      fin ; entre les deux, chaque valeur du palier au moment où la courbe
      l'atteint, posée au tick le plus proche (480 par noire, comme
      l'export MIDI), au plus un événement par tick : à un tick déjà pris,
      la valeur la plus avancée l'emporte, sauf la première et la
      dernière, toujours gardées ; positions flottantes, comme les CC
      enregistrés ;
    - S5 : courbes Linéaire, Exponentielle (lente puis rapide),
      Logarithmique (rapide puis lente, l'inverse de l'exponentielle) :
      progression y = (e^(k·x) − 1) / (e^k − 1), k = CURVE_K, x et y de 0
      à 1 ; dans les deux sens de la série ;
    - S6 : sur chaque piste visée, les événements du même type, même
      numéro (CC) entre le début et la fin inclus sont remplacés ; le
      canal n'est comparé que pour le Program Change et les CC 0 / 32 (les
      autres CC et le Pitch Bend sonnent sur le canal de la piste, quel
      que soit le leur, avenant 26f2) ;
    - canal (avenant 26f2) : un canal 0 à 15 pour toutes les pistes, ou
      None = celui de chaque piste (track_channels) ; l'entête de banque (1.1.1) aussi quand la série part de
      1.1.1 (comme Insérer un événement, 26b4 : l'UI suit la banque) ;
    - S8 : refus avant tout changement — type, courbe, numéro, canal,
      valeurs ou palier hors limites, début à la fin ou après, plage hors du
      pattern, aucune piste.
    Date: Sun, 20/12/2026
    Author: Coolbrother
"""
import math

from pattern import ETYPE_BEND, ETYPE_CC, ETYPE_PGM, TapeEvent

CC, BEND, PGM = "cc", "bend", "pgm"
KINDS = (CC, BEND, PGM)
ETYPES = {CC: ETYPE_CC, BEND: ETYPE_BEND, PGM: ETYPE_PGM}
VALUE_RANGES = {CC: (0, 127), BEND: (-8192, 8191), PGM: (0, 127)}

LINEAR, EXPONENTIAL, LOGARITHMIC = "linear", "exponential", "logarithmic"
CURVES = (LINEAR, EXPONENTIAL, LOGARITHMIC)
CURVE_K = 4.0                              # raideur des courbes (S5)

TICKS_PER_QUARTER = 480                    # PPQ de l'export MIDI (S4)


def tick_steps(pattern):
    """Taille d'un tick en pas : une noire compte TICKS_PER_QUARTER ticks."""
    return pattern.steps_per_quarter() / TICKS_PER_QUARTER


def curve_x(curve, y):
    """Avancée dans le temps (0 à 1) où la courbe atteint la progression y
    (0 à 1) des valeurs : inverse de la courbe (S5)."""
    if curve == LINEAR:
        return y
    span = math.exp(CURVE_K) - 1.0
    if curve == EXPONENTIAL:                # y = (e^(kx) − 1) / (e^k − 1)
        return math.log(1.0 + y * span) / CURVE_K
    if curve == LOGARITHMIC:                # inverse de l'exponentielle
        return (math.exp(CURVE_K * y) - 1.0) / span
    raise ValueError("courbe inconnue : %r" % (curve,))


def series_points(start, end, v_from, v_to, curve, tick, step=1):
    """[(position en pas, valeur)] d'une série de start à end (start < end),
    de v_from à v_to entiers, de step en step (palier ≥ 1, la dernière
    valeur toujours v_to), au plus un point par tick (S4)."""
    span = end - start
    n = abs(v_to - v_from)
    sign = 1 if v_to >= v_from else -1
    points = [(start, v_from)]
    last_idx = 0
    end_idx = span / tick                   # tick de la fin (pas forcément entier)
    for k in range(step, n, step):          # écarts du palier, avant la fin
        idx = round(curve_x(curve, k / n) * span / tick)
        if idx >= end_idx:                  # sur la fin : la dernière l'emporte
            break
        value = v_from + sign * k
        if idx == last_idx:
            if idx == 0:                    # la première reste au début
                continue
            points[-1] = (start + idx * tick, value)
        else:
            points.append((start + idx * tick, value))
            last_idx = idx
    points.append((end, v_to))
    return points


class SeriesPlan:
    """Résultat de plan_series. refused : message (rien à faire), ou None.
    kind, number (CC seulement, sinon None), channel (None : celui de
    chaque piste), start, end, v_from, v_to, step (palier), curve, tracks :
    demande ; channels : {piste: canal de la série} ; points :
    [(position, valeur)] ;
    replaced : événements remplacés, toutes pistes visées comprises ;
    header : la série remplace l'entête de banque d'une piste (1.1.1)."""

    def __init__(self):
        self.refused = None
        self.kind = CC
        self.number = None
        self.channel = 0
        self.start = self.end = 0
        self.v_from = self.v_to = 0
        self.step = 1
        self.curve = LINEAR
        self.tracks = []
        self.channels = {}
        self.points = []
        self.replaced = 0
        self.header = False


def _refuse(plan, message):
    plan.refused = message
    return plan


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def channel_matters(kind, number):
    """Le canal de l'événement compte à la lecture : Program Change et CC 0 /
    32 (piste Banque) ; les autres CC et le Pitch Bend sonnent sur le canal
    de la piste (TrackRouter, export MIDI)."""
    return kind == PGM or (kind == CC and number in (0, 32))


def _replaced(ev, plan, track):
    """ev, de la piste track, est remplacé par la série (S6) : même type,
    même numéro, dans la plage ; même canal si le canal compte (26f2)."""
    return (ev.etype == ETYPES[plan.kind]
            and plan.start <= ev.time <= plan.end
            and (plan.kind != CC or ev.payload.get("cc_num") == plan.number)
            and (not channel_matters(plan.kind, plan.number)
                 or ev.channel == plan.channels[track]))


def plan_series(pattern, kind, start, end, v_from, v_to, tracks, *, number=None,
                channel=0, curve=LINEAR, step=1, track_channels=None):
    """Calcule une série de kind (CC, BEND, PGM) de start à end (pas, fin
    incluse) sur les pistes tracks, sans rien changer. number : numéro du
    contrôleur (CC seulement) ; step : palier, écart de valeur entre deux
    événements (1 à l'étendue des valeurs du type) ; channel : canal de
    toutes les pistes, ou None = celui de chaque piste, donné par
    track_channels {piste: canal} (absent : 0)."""
    plan = SeriesPlan()
    plan.kind, plan.curve, plan.channel = kind, curve, channel
    if kind not in KINDS:
        return _refuse(plan, "Type d'événement inconnu")
    if curve not in CURVES:
        return _refuse(plan, "Courbe inconnue")
    if kind == CC:
        if not _is_int(number) or not 0 <= number <= 127:
            return _refuse(plan, "Numéro de contrôleur hors de 0 à 127")
        plan.number = number
    if channel is not None and (not _is_int(channel) or not 0 <= channel <= 15):
        return _refuse(plan, "Canal hors de 1 à 16")
    lo, hi = VALUE_RANGES[kind]
    if not (_is_int(v_from) and _is_int(v_to) and lo <= v_from <= hi and lo <= v_to <= hi):
        return _refuse(plan, "Valeurs hors de %d à %d" % (lo, hi))
    plan.v_from, plan.v_to = v_from, v_to
    if not _is_int(step) or not 1 <= step <= hi - lo:
        return _refuse(plan, "Palier hors de 1 à %d" % (hi - lo))
    plan.step = step
    total = pattern._num_bars * pattern._num_steps
    plan.start, plan.end = start, end
    if not start < end:
        return _refuse(plan, "Début à la fin ou après")
    if start < 0 or end > total:
        return _refuse(plan, "Plage hors du pattern")
    plan.tracks = sorted({t for t in tracks if 0 <= t < len(pattern._tape)})
    if not plan.tracks:
        return _refuse(plan, "Aucune piste")
    if channel is None:
        plan.channels = {t: (track_channels or {}).get(t, 0) for t in plan.tracks}
        if not all(_is_int(c) and 0 <= c <= 15 for c in plan.channels.values()):
            return _refuse(plan, "Canal hors de 1 à 16")
    else:
        plan.channels = {t: channel for t in plan.tracks}
    plan.points = series_points(start, end, v_from, v_to, curve, tick_steps(pattern), step)
    for t in plan.tracks:
        for ev in pattern._tape[t]:
            if _replaced(ev, plan, t):
                plan.replaced += 1
    plan.header = start == 0 and (kind == PGM or (kind == CC and plan.number in (0, 32)))
    return plan


def _payload(plan, value):
    if plan.kind == CC:
        return {"cc_num": plan.number, "value": value}
    if plan.kind == PGM:
        return {"program": value}
    return {"value": value}


def apply_series(pattern, plan):
    """Applique plan (non refusé) à pattern : événements remplacés retirés,
    série ajoutée à chaque piste visée, listes posées sous le verrou.
    Retourne True si quelque chose a été fait."""
    if plan.refused is not None:
        return False
    etype = ETYPES[plan.kind]
    with pattern._lock:
        tape = [list(events) for events in pattern._tape]
        for t in plan.tracks:
            if t >= len(tape):
                continue
            kept = [ev for ev in tape[t] if not _replaced(ev, plan, t)]
            channel = plan.channels.get(t, 0)
            kept.extend(TapeEvent(etype, channel=channel, payload=_payload(plan, value),
                                  time=pos) for pos, value in plan.points)
            kept.sort(key=lambda ev: ev.time)
            tape[t] = kept
        pattern._tape = tape
    return True
